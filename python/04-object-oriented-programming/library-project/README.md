# A lending library

This [Chapter 040 project](../040-object-oriented-sre-dbre-production-capstone.md) tracks two books and their loans. It runs in memory and needs only Python 3.10 or newer.

## Run the example

Open a terminal in the folder containing [library_demo.py](library_demo.py) and [test_library_demo.py](test_library_demo.py). On Windows you can substitute `py -3` for `python`. On macOS or Linux you can use `python3`.

```bash
python library_demo.py
python -m unittest -v test_library_demo
```

Expect 16 passing tests. The program uses a fixed date so the results stay the same every time.

| Step | Available copies | Active loans |
|---|---|---|
| Open the library | Atlas, Poems | None |
| Borrow Atlas | Poems | Atlas |
| Read Poems in the library | None | Atlas, Poems |
| Leave the reading room | Poems | Atlas |
| Return Atlas | Atlas, Poems | None |

## Read the code

Start at `main()`. Follow `borrow()` to see why due-date validation happens before the library changes its records. Then inspect `reading_room()` and its `finally` block. The context releases only the loan it created.

Try swapping `ShortLoan()` for `StandardLoan()` in `main()`. The due date moves from January 2 to January 13, 2027. Availability stays the same.

This example assumes a single user, valid date objects and trusted policies. Each run starts a new catalog. There is no database or login.
