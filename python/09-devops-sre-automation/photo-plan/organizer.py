"""Plan a small photo archive in memory without changing any files."""

from datetime import date
from pathlib import PurePosixPath


def plan(photos: list[tuple[str, str]]) -> dict[str, str]:
    moves = {}
    sources = set()
    destinations = set()
    for source, taken in photos:
        # Input uses relative paths with forward slashes on every platform.
        if not isinstance(source, str) or "\\" in source or ":" in source:
            raise ValueError("expected a relative photo path")
        path = PurePosixPath(source)
        if path.is_absolute() or ".." in path.parts or str(path) != source:
            raise ValueError("expected a simple relative path")
        if path.suffix.lower() not in {".jpg", ".png"}:
            raise ValueError("expected a JPG or PNG photo")
        if not isinstance(taken, str) or not taken:
            raise ValueError("missing date")
        day = date.fromisoformat(taken)
        if day.isoformat() != taken:
            raise ValueError("use YYYY-MM-DD")
        target = f"{taken[:7]}/{path.name}"
        if source in sources or target in destinations:
            raise ValueError("duplicate source or destination")
        sources.add(source)
        destinations.add(target)
        if source != target:
            moves[source] = target
    if sources.intersection(moves.values()):
        raise ValueError("a destination is already occupied")
    return moves


def preview(photos: list[tuple[str, str]]) -> list[tuple[str, str]]:
    moves = plan(photos)
    return [(moves.get(source, source), day) for source, day in photos]


if __name__ == "__main__":
    sample = [("lake.jpg", "2024-02-29"), ("park.png", "2024-03-01")]
    for old, new in plan(sample).items():
        print(old, "->", new)
    print("Remaining moves after simulation:", len(plan(preview(sample))))
