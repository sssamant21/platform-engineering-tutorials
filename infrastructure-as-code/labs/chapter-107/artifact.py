"""Check a temporary saved plan against a separate training receipt."""

from hashlib import sha256
from pathlib import Path


def checksum(path):
    h = sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def matches(path, engine, proposal_digest, receipt):
    try:
        if (
            engine not in ("terraform", "tofu")
            or type(proposal_digest) is not str
            or len(proposal_digest) != 64
            or any(x not in "0123456789abcdef" for x in proposal_digest)
            or Path(path).stat().st_size == 0
        ):
            return False
        return receipt == dict(
            engine=engine, proposal_digest=proposal_digest, plan_sha256=checksum(path)
        )
    except (OSError, TypeError, ValueError):
        return False
