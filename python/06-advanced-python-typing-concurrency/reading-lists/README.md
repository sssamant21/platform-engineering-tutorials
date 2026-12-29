# Count titles in a reading club

Each member keeps a text file with one title per line. Count every nonblank entry, including repeats. Look at [Ada’s list](lists/ada.txt) and [Bo’s list](lists/bo.txt) and predict the total before running the program.

Use Python 3.11 or later from this directory. On Windows use `py -3` in place of `python3`. No extra packages are needed.

```sh
python3 count_titles.py lists
python3 count_titles.py lists --workers 2
```

Both commands should print the same report.

```text
ada.txt 2
bo.txt 1
Total 3
```

## Trace the program

1. In [count_titles.py](count_titles.py), start with `count_titles`. The generator yields one for each nonblank line. The file closes when the block ends, even if decoding fails.
2. Follow `summarize` with one worker. It reads the files one at a time. Use this as the reference result.
3. Follow the other branch. The pool lets two reads overlap. Each worker owns its file and returns a number. Only the caller assembles the report, so there is no shared total to lock.
4. The paths are sorted before submission. `map` yields results in input order even if Bo’s file finishes first. The program collects every row before printing so a failed read cannot produce a partial report.

## Try a change

Copy the sample folder. Add an empty `cy.txt` in the copy, run both commands against that folder and look for `cy.txt 0`. Add a title and check that the total becomes four. Run `python3 -m unittest -v` against the original [test cases](test_count_titles.py).

## Choose an approach

For these two tiny files, start with one worker. Thread creation can cost more than the time saved. Try threads when independent reads spend time waiting. For expensive calculations in pure Python, compare a process pool on representative data. For an asynchronous data source, consider tasks and a bounded queue.

Use a small trusted directory. This example includes regular files ending in lowercase `.txt` directly inside it. Paths and results stay in memory. A worker limit controls active threads and does not bound the number of submitted jobs.

[Back to Chapter 060](../060-advanced-python-concurrency-capstone.md)
