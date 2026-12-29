"""Report overdue books from a small local CSV of current loans."""
import argparse
import csv
from datetime import date
import json
import logging
import os
from pathlib import Path
import re


def parse_day(text):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError("expected YYYY-MM-DD")
    return date.fromisoformat(text)


def overdue(source, today):
    reader = csv.DictReader(source, strict=True)
    if reader.fieldnames != ["id", "title", "due"]:
        raise ValueError("expected header id,title,due")

    seen = set()
    results = []
    for number, row in enumerate(reader, start=2):
        if None in row or None in row.values():
            raise ValueError(f"record {number} needs three fields")
        code = row["id"]
        if not re.fullmatch(r"BK-[0-9]{3}", code) or not row["title"].strip():
            raise ValueError(f"record {number} needs a book ID and title")
        if code in seen:
            raise ValueError(f"record {number} repeats a book ID")
        seen.add(code)

        try:
            due = parse_day(row["due"])
        except ValueError as exc:
            raise ValueError(f"record {number} needs a valid due date") from exc
        if due < today:
            results.append({"id": code, "title": row["title"],
                            "days_late": (today - due).days})
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--as-of", required=True, help="local day YYYY-MM-DD")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    if args.verbose or os.getenv("LOAN_VERBOSE") == "1":
        logging.basicConfig(level=logging.INFO)
    try:
        today = parse_day(args.as_of)
        with args.file.open(encoding="utf-8-sig", newline="") as source:
            results = overdue(source, today)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    logging.info("Overdue books: %d", len(results))
    print(json.dumps(results))


if __name__ == "__main__":
    main()
