"""Read-only DNS and TLS diagnostics for an approved registry hostname."""
import re
import socket
import ssl
import sys

LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.ASCII | re.I)


def valid_host(host):
    if not isinstance(host, str) or not 1 <= len(host) <= 253:
        return False
    parts = host.split(".")
    return (len(parts) >= 2 and not parts[-1].isdigit()
            and all(LABEL.fullmatch(part) for part in parts))


def diagnose(host, resolver=socket.getaddrinfo, connector=socket.create_connection, context_factory=ssl.create_default_context):
    if not valid_host(host):
        return False, "invalid hostname"
    try:
        addresses = resolver(host, 443, type=socket.SOCK_STREAM)
        if not addresses:
            return False, "DNS returned no addresses"
        print(f"DNS OK: {host}")
        with connector((host, 443), timeout=5) as sock:
            with context_factory().wrap_socket(sock, server_hostname=host) as tls:
                print(f"TLS OK: {tls.version()} certificate verified")
        return True, "DNS/TLS succeeded"
    except (OSError, UnicodeError) as exc:
        return False, type(exc).__name__

def main(argv):
    if len(argv) != 2:
        print("Usage: python3 network_diagnostics.py registry.terraform.io")
        return 1
    ok, message = diagnose(argv[1])
    print(("PASS: " if ok else "FAIL: ") + message)
    return 0 if ok else 1

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
