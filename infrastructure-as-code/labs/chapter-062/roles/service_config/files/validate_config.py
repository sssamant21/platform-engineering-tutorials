"""Validate only the exact, nonsecret Chapter 062 demo format."""

from pathlib import Path
import re
import sys


def valid(raw):
    match = re.fullmatch(
        rb"# Managed by Chapter 062 role\n"
        rb"service_name=[a-z][a-z0-9-]{0,62}\n"
        rb"service_port=([1-9][0-9]{3,4})\n"
        rb"service_owner=platform-sre-dbre\n",
        raw,
    )
    return match is not None and 1024 <= int(match[1]) <= 65535


def matches(raw, name, port):
    if not valid(raw):
        return False
    fields = raw.decode("ascii").splitlines()
    return fields[1:3] == [f"service_name={name}", f"service_port={port}"]


if __name__ == "__main__":
    if len(sys.argv) != 4 or not matches(
        Path(sys.argv[1]).read_bytes(), sys.argv[2], sys.argv[3]
    ):
        sys.exit("INVALID_DEMO_CONFIGURATION")
