"""Recover two known demo files in a temporary workspace. Never write to source."""

import hashlib
import os
from pathlib import Path
import stat
import tempfile

NAMES = ("canary_a.conf", "canary_b.conf")


def expected(name):
    return f"# Chapter 065 local capstone\nhost={name[:-5]}\nservice=chapter065-demo\nport=18065\n".encode()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_pair(folder):
    require(
        folder.resolve() == folder.absolute() and folder.is_dir(), "unsafe directory"
    )
    require(
        {p.name for p in folder.iterdir()} == set(NAMES),
        "unexpected file set or open incident",
    )
    result = {}
    for name in NAMES:
        path = folder / name
        info = path.lstat()
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o640,
            "unsafe file or mode",
        )
        require(info.st_size == len(expected(name)), "unexpected size")
        result[name] = path.read_bytes()
    return result


def hashes(pair):
    return {n: hashlib.sha256(data).hexdigest() for n, data in pair.items()}


def write_pair(folder, pair):
    folder.mkdir(mode=0o700)
    for name in NAMES:
        p = folder / name
        with p.open("xb") as stream:
            stream.write(pair[name])
        p.chmod(0o640)


def snapshot(source, backup):
    pair = read_pair(source)
    require(pair == {n: expected(n) for n in NAMES}, "unexpected source content")
    manifest = hashes(pair)
    write_pair(backup, pair)
    require(hashes(read_pair(backup)) == manifest, "backup mismatch")
    return manifest


def recover(backup, target, manifest):
    pair = read_pair(backup)
    require(hashes(pair) == manifest, "backup mismatch")
    write_pair(target, pair)
    require(hashes(read_pair(target)) == manifest, "restore mismatch")


def drill(source):
    with tempfile.TemporaryDirectory(prefix="recovery065-") as d:
        root = Path(d)
        backup = root / "backup"
        manifest = snapshot(source, backup)
        damaged = root / "working"
        write_pair(damaged, read_pair(backup))
        (damaged / NAMES[0]).write_bytes(b"drift")
        (damaged / NAMES[1]).unlink()
        require(
            (damaged / NAMES[0]).read_bytes() != expected(NAMES[0])
            and not (damaged / NAMES[1]).exists(),
            "fault injection",
        )
        recover(backup, root / "restored", manifest)
        require(hashes(read_pair(source)) == manifest, "source changed")
        print("RESTORE_VERIFIED", manifest)


if __name__ == "__main__":
    require(os.geteuid() != 0, "Use a regular account")
    drill(Path(__file__).resolve().parent / "sandbox")
