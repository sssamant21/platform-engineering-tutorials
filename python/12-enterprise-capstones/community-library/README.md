# Community library

Can a book be returned twice if a message arrives again after a restore? Build a small library that remembers what happened.

## Run the example

Use Python 3.11 or later. Open a terminal in this folder. On Windows replace `python3` with `py -3`. Everything comes with Python.

```sh
python3 library.py
python3 -m unittest -v
```

Expect these seven lines and 12 passing tests.

```text
Starting copies 2
After borrowing 1
First return accepted True
Replay accepted False
Replay after restore accepted False
Restored copies 2
All records match
```

## Follow a copy of Atlas

Start with `main` in [library.py](library.py). Trace one title through the three tables.

| Step | Books owned | Open loans | Available |
|---|---:|---:|---:|
| Add Atlas | 2 | 0 | 2 |
| Lend a copy to M1 | 2 | 1 | 1 |
| Receive return R1 | 2 | 0 | 2 |
| Receive R1 again | 2 | 0 | 2 |
| Restore and replay R1 | 2 | 0 | 2 |

1. `books` stores the number owned. `loans` records each checkout. `returns` links one return event to one loan.
2. `available` subtracts open loans from copies owned. The SQL keeps the book even when there are no open loans. The `NOT EXISTS` clause excludes loans that already have a return.
3. `borrow` checks the number available before writing. `return_book` returns False for a repeated event on the same loan. Reusing its ID for another loan raises an error.
4. `copy_database` uses SQLite’s backup API. The program closes the backup, opens it again and copies it into a fresh database. It runs `PRAGMA integrity_check` for database structure and `PRAGMA foreign_key_check` for broken references. An intact database can still contain incorrect business data, so it compares every row and repeats the last event after recovery.
5. Find `test_storage_failure` in [test_library.py](test_library.py). A temporary database trigger forces the return to fail. The exception reaches the caller, and the before and after snapshots must match.

## Try a change

Borrow the second copy before the first return. Predict the number available. Return both loans using different event IDs, then run the restore check. Try a third checkout while both copies are out and expect `ValueError`.

Use a fresh connection for setup and an empty, separate destination for each copy. The database context manager commits or rolls back a pending transaction. The surrounding `closing` block closes the connection. Discard the temporary destination if verification fails.

This is a single-user exercise with fictional data. The examples in Chapters 111–119 are independent practice. This project combines the borrowing, replay and recovery rules. The temporary backup disappears when the demonstration exits. A shared application would also need concurrent checkout protection, durable backups and access controls.

[Chapter 120](../120-enterprise-python-final-sre-devops-dbre-capstone-operational-assessment.md) · [Course directory](../../README.md)
