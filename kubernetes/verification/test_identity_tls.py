"""Run only on reviewed tutorials. Mock API responses and temporary localhost TLS."""
import contextlib
import io
import re
import socket
import ssl
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def example(n):
    path = next((Path(__file__).resolve().parents[1] / 'chapters').glob(f'0{n}-*.md'))
    source, = re.findall(r'^```python\n(.*?)^```', path.read_text(encoding="utf8"), re.M | re.S)
    env = {"__name__": "test"}
    exec(compile(source, str(path), "exec"), env)
    return env


def check(fn, error=None):
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            fn()
        except (SystemExit, ssl.SSLCertVerificationError, ValueError) as exc:
            if error is None or not isinstance(exc, error):
                raise
        else:
            assert error is None, error


api = example(42)
api["account_uid"] = "initial"
groups = ["system:authenticated", "system:serviceaccounts", "system:serviceaccounts:ch042"]
user = dict(username=api["EXPECTED"], uid="initial", groups=groups)


def request(token, method, path, expected, payload=None):
    calls.append((token, method, path.split("/")[-1], expected))
    if method == "POST":
        assert payload["kind"] == "SelfSubjectReview"
        return {"status": {"userInfo": identity}}
    return {"data": {"mode": mode}}


api["request"] = request
for change, mode in [({}, "lab"), (dict(uid="replaced"), "lab"), (dict(username="wrong"), "lab"),
                     (dict(groups=groups[:2]), "lab"), ({}, "wrong")]:
    calls = []
    identity = {**user, **change}
    check(lambda: api["verify"]("sample"), SystemExit if change or mode != "lab" else None)
identity, mode = user, "lab"
for changed in (True, False):
    calls = []
    api["read_token"] = lambda: "new" if changed else "old"
    with patch("time.sleep"), patch("time.monotonic", side_effect=range(0, 2000, 15)):
        check(lambda: api["observe_rotation"]("old"), None if changed else SystemExit)
    assert calls == ([("new", "POST", "selfsubjectreviews", (200, 201)),
                      ("new", "GET", "app-settings", 200),
                      ("new", "GET", "other-settings", 403)] if changed else [])
print("5 identity/configuration and 2 simulated refresh cases passed")


def issue(folder, name, san=True, expired=False):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "lab.test")])
    now = datetime.now(timezone.utc)
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(now - timedelta(days=2))
               .not_valid_after(now + timedelta(days=-1 if expired else 1)))
    if san:
        builder = builder.add_extension(x509.SubjectAlternativeName([x509.DNSName("lab.test")]), False)
    pem = serialization.Encoding.PEM
    cert = Path(folder) / (name + ".crt")
    priv = Path(folder) / (name + ".key")
    cert.write_bytes(builder.sign(key, hashes.SHA256()).public_bytes(pem))
    priv.write_bytes(key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, priv)
    return ctx, str(cert)


verify = example(49)["verify"]
with tempfile.TemporaryDirectory() as folder:
    valid, ca = issue(folder, "valid")
    cn, cn_ca = issue(folder, "cn", san=False)
    expired, old_ca = issue(folder, "old", expired=True)
    for ctx, trust, name, ok in [(valid, ca, "lab.test", True), (valid, ca, "other.test", False),
                                 (valid, cn_ca, "lab.test", False), (cn, cn_ca, "lab.test", False),
                                 (expired, old_ca, "lab.test", False)]:
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(5)
            def serve():
                with listener.accept()[0] as client:
                    with contextlib.suppress(ssl.SSLError):
                        ctx.wrap_socket(client, server_side=True).close()
            worker = threading.Thread(target=serve)
            worker.start()
            check(lambda: verify(*listener.getsockname(), name, trust), None if ok else ssl.SSLCertVerificationError)
            worker.join()
    for host, port, trust in [("https://bad", 443, ca), ("127.0.0.1", 0, ca), ("127.0.0.1", 443, "")]:
        check(lambda: verify(host, port, "lab.test", trust), ValueError)
print("5 loopback TLS handshakes and 3 input checks passed")

readonly = example(43)["root_readonly"]
root = "20 1 0:1 / / ro,nosuid - overlay overlay rw"
for lines, result in [([root], True), ([], False), ([root, root], False),
                      ([root.replace("ro,", "rw,")], False), ([root.replace("ro,", "rw,ro,")], False)]:
    assert readonly(lines) == result
print("5 root mount parser cases passed")
