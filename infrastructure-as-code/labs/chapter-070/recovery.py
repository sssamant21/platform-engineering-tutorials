"""Tabletop only. All four timestamps use the same UTC clock."""

from datetime import datetime
from pathlib import Path
import sys
from multicloud_gate import parse

RPO = 300
RTO = 1800


def assess(record):
    fields = [
        "recovered_through",
        "last_acknowledged",
        "outage_started",
        "service_ready",
    ]
    if (
        not isinstance(record, dict)
        or set(record) != set(fields) | {"data_reconciled"}
        or record["data_reconciled"] is not True
    ):
        raise ValueError("incomplete recovery evidence")
    recovered, last, start, ready = [
        datetime.strptime(record[k], "%Y-%m-%dT%H:%M:%SZ") for k in fields
    ]
    if not recovered <= last == start <= ready:
        raise ValueError("scenario requires writes to stop at outage onset")
    loss = int((last - recovered).total_seconds())
    downtime = int((ready - start).total_seconds())
    return loss, downtime, loss <= RPO, downtime <= RTO


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    try:
        loss, down, rpo, rto = assess(parse(Path(sys.argv[1]).read_text()))
    except (OSError, ValueError, TypeError, RecursionError):
        raise SystemExit(2)
    print(f"Recovery exercise: gap={loss}s RPO_met={rpo} outage={down}s RTO_met={rto}")
    raise SystemExit(0 if rpo and rto else 1)
