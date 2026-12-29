"""Check a reading goal using one nonblank line per completed book."""

import logging
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)


def reached(count: int, target: int) -> bool:
    if type(count) is not int or count < 0:
        raise ValueError("count must be a nonnegative integer")
    if type(target) is not int or target < 1:
        raise ValueError("target must be a positive integer")
    return count >= target


def check_file(path: Path, target: int, notify: Callable[[str], None]) -> bool:
    with path.open(encoding="utf-8") as books:
        count = sum(1 for line in books if line.strip())
    success = reached(count, target)
    log.info("Completed %d books", count)
    if success:
        notify("Goal reached")
    return success
