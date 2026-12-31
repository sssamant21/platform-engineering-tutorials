"""Offline scheduling advice for one service. Never starts an experiment."""

from replay import utc
from datetime import timedelta


def status(history, as_of):
    """Input is an oldest-first sequence of (validation time, review decision)."""
    if type(history) is not list:
        return "INVALID"
    try:
        now = utc(as_of)
        if not history:
            return "REQUEST_REVIEW"
        previous = None
        for row in history:
            if type(row) not in (tuple, list) or len(row) != 2:
                return "INVALID"
            stamp, outcome = row
            current = utc(stamp)
            if (
                current > now
                or (previous and current <= previous)
                or outcome not in ("NO_GO", "REVIEW_READY")
            ):
                return "INVALID"
            previous = current
    except ValueError:
        return "INVALID"
    if outcome == "NO_GO":
        return "REMEDIATE"
    return "REQUEST_REVIEW" if now - current >= timedelta(days=7) else "CURRENT"
