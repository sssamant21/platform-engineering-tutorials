"""Count nonblank lines in small UTF-8 reading lists."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def count_titles(path: Path) -> int:
    with path.open(encoding="utf-8") as source:
        return sum(1 for line in source if line.strip())


def summarize(folder: Path, workers: int = 1) -> list[tuple[str, int]]:
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError("choose 1 to 4 workers")
    paths = sorted(p for p in folder.iterdir() if p.suffix == ".txt" and p.is_file())
    if workers == 1:
        return [(path.name, count_titles(path)) for path in paths]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        counts = pool.map(count_titles, paths)
        return [(path.name, count) for path, count in zip(paths, counts, strict=True)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    try:
        rows = summarize(args.folder, args.workers)
    except (OSError, UnicodeError) as error:
        parser.error(str(error))
    for name, count in rows:
        print(name, count)
    print("Total", sum(count for name, count in rows))


if __name__ == "__main__":
    main()
