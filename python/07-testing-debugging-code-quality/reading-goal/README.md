# When does a reader reach a goal?

A reader finishes two books. Their goal is two. Should they receive a message? The rule is **at least** the target. Each nonblank line counts once, including repeated titles. Each successful check calls the supplied function once. The tests supply a mock, so no message leaves your computer.

## Run the working version

Use Python 3.11 or later. Open a terminal in this directory. Create a virtual environment once.

| Platform | Create | Activate |
|---|---|---|
| Windows PowerShell | `py -3 -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

```sh
python -m pip install -r requirements.txt
python -m pytest -q
```

Expect 11 passing tests. Start with `test_boundary` in [test_goal.py](test_goal.py). Each pair supplies a count and its expected answer. Then find the comparison in [goal.py](goal.py).

## Reproduce a bug and fix it

1. In a practice copy, change `count >= target` to `count > target`. Keep the tests unchanged.
2. Run `python -m pytest -q -k boundary`. Exactly one of the three cases should fail. For two books, the actual result is False and the expected result is True.
3. Inspect the values with `python -m pytest -x --pdb -k boundary`. Enter `p count` and `p expected`, then `q` to leave the debugger.
4. Restore `>=`. Run the whole suite with the coverage command below. The equality case now protects against this bug returning.

```sh
python -m pytest -q --cov=goal --cov-branch --cov-report=term-missing
```

## Read the evidence

- The parameterized tests check the boundary and reject invalid counts. Python treats Booleans as a kind of integer, so the explicit type check matters.
- Hypothesis generates targets and extra books. Finishing more books should never undo success. Keep the exact equality example even with generated data.
- The fixture creates a real temporary file. The mock records calls, and `caplog` captures a count without logging titles. Try a file containing only spaces. Expect no notification.
- Coverage reports which statements and branches ran. A test can execute a comparison and still miss a wrong answer. The deliberate bug checks whether the assertions notice.

[Return to Chapter 070](../070-testing-debugging-code-quality-capstone.md)
