"""Single-user drift exercise. Run in a fresh, private directory."""
import argparse
import os
from pathlib import Path
import stat
import tempfile

DESIRED = "owner=sre-platform\nmanaged_by=python-reconciler\n"
TARGET = Path("iac-chapter-003-python/desired.txt")


class LabParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage()
        self.exit(1, f"ERROR: {message}\n")


def reconcile(path: Path, apply: bool = False) -> int:
    # This is a guardrail for a trusted workspace, not isolation from other writers.
    if path != TARGET or path.parent.is_symlink() or path.is_symlink():
        raise ValueError(f"Use {TARGET} in a private workspace without symlinks")
    try:
        info = path.lstat()
    except FileNotFoundError:
        actual = None
    else:
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Expected a regular file with one link")
        actual = path.read_bytes()
    if actual == DESIRED.encode():
        print("IN_SYNC")
        return 0
    print("DRIFT: file missing or content differs")
    if not apply:
        return 2

    path.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        staging.write_bytes(DESIRED.encode())
        os.replace(staging, path)
    finally:
        staging.unlink(missing_ok=True)
    print("RECONCILED")
    return 0


def main():
    parser = LabParser(allow_abbrev=False)
    parser.add_argument("--path", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        return reconcile(args.path, args.apply)
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
