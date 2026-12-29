# Reading planner

This is the finished project from [Chapter 030](../030-functions-modules-packaging-production-ready-sre-cli-capstone.md). It calculates a daily page target from the number of pages left and the days available. It reads no files and uses only the standard library at runtime.

## Run from this folder

Use Python 3.10 or newer. Replace `python` with `py -3` on Windows or `python3` on macOS or Linux if needed.

```bash
python -m readclub --help
python -m readclub 31 --days 5
python -m unittest -v test_readclub
```

Expect `Read 7 pages per day for 5 days.` and three passing tests. Without `--days`, the program uses the READCLUB_DAYS environment variable if present and seven days otherwise. Negative pages and nonpositive durations produce a usage message and exit code 2.

## Trace the calculation

1. [arguments.py](readclub/arguments.py) reads the command and converts numbers.
2. [settings.py](readclub/settings.py) selects the duration and checks its range.
3. [goals.py](readclub/goals.py) rounds the daily target up using integer arithmetic.
4. [__main__.py](readclub/__main__.py) connects these functions and prints the result.
5. [test_readclub.py](test_readclub.py) checks rounding, an environment override and an invalid duration.

For the optional installation exercise, follow Chapter 030 from the wheel build step. This copy already contains version 0.2.0 and the console entry point.
