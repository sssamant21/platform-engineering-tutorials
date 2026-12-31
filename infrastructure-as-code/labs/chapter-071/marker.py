import sys
from pathlib import Path

DATA = b"chapter071-local-only\n"


def operate(root, action):
    folder = root / "sandbox"
    path = folder / "marker.txt"
    if folder.is_symlink() or path.is_symlink():
        raise ValueError("linked path")
    if action == "create":
        folder.mkdir(mode=0o700, exist_ok=True)
        with path.open("xb") as f:
            f.write(DATA)
        print(path.relative_to(root))
    elif action == "delete":
        if not path.is_file() or path.stat().st_nlink != 1 or path.read_bytes() != DATA:
            raise ValueError("missing or unexpected marker")
        path.unlink()
    else:
        raise ValueError("unknown action")


if __name__ == "__main__":
    operate(Path.cwd(), sys.argv[1])
