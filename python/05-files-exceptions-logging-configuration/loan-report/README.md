# Which books are overdue?

Work in this directory with Python 3.10 or later. Use `py -3` on Windows or `python3` on macOS and Linux. No packages are required.

Open [loans.csv](loans.csv) first. Each row represents a copy still on loan. A borrower has the entire due day to return it. Predict which rows will appear on March 1, then run [report.py](report.py).

```sh
python3 report.py loans.csv --as-of 2024-03-01
```

```json
[{"id": "BK-012", "title": "Birds, Volume 1", "days_late": 2}]
```

February 29 counts. Poems is due today and Atlas is due tomorrow. The date is a local calendar day chosen by the reader. This snapshot cannot reconstruct past returns.

1. Follow `main` from the command arguments to the open file. The `with` block closes the file even on an error.
2. In `overdue`, the CSV reader keeps the quoted comma inside the title. Each copy needs its own ID. A set tracks IDs even for books due in the future.
3. Trace `parse_day`. The pattern checks the spelling and Python checks the calendar. A bad row stops the report before it prints any JSON. Record numbers count the header as 1 and skip blank lines.
4. Change the day to March 2. Expect two books, three days and one day late. Add `--verbose` or set `LOAN_VERBOSE=1` to send the count to standard error while keeping standard output valid JSON.
5. In a copy of the fixture, repeat the first ID on the second loan. Expect exit code 2 and a message about record 3. Correct it and run the [tests](test_report.py).

```sh
python3 -m unittest -v test_report
```

For practice, sort the results by `days_late` in descending order. Reverse the input rows to prove the sort works. This exercise keeps results and IDs in memory for small, trusted files.

[Return to Chapter 050](../050-files-exceptions-logging-configuration-production-capstone.md)
