# Chapter 001 — Introduction to Python and Real-World Applications

## Start a reading log

Imagine you want to answer “How many pages did I read this week?” You will start with a title, add page counts, and finish with a report that catches mistakes. Each chapter has a small example you can run by itself. The engineering labs are optional.

Create a folder called `reading` somewhere you can write. Use a plain-text editor and save the following as `reading.py`. Check the filename ends in `.py`.

```python
print("My reading log")
```

In a terminal opened in that folder, run `python reading.py`. On Windows try `py -3 reading.py` and on macOS or Linux try `python3 reading.py`. If you see a `>>>` prompt, you are inside Python. Enter `exit()` before running a terminal command. If you need to install Python, go to [Chapter 002](002-python-installation-vscode-git-virtual-environments.md) and return here.

You should see `My reading log`. The quotes tell Python where the text starts and ends. They are absent from the output. Change the title, save and rerun. If the output stays the same, check which file you saved and which folder the terminal is using.

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/tutorial/interpreter.html) · [Next chapter](002-python-installation-vscode-git-virtual-environments.md)

## Learning objectives
Explain what Python is, how the interpreter executes programs, why virtual environments matter, and how to use Python to solve everyday problems. Execute a basic Python program and interpret its output.

## 1. What is Python?
Python is a general-purpose, high-level programming language used for automation, web services, data processing, testing, and infrastructure tooling. It emphasizes readable code and has an extensive standard library.

A Python source file (`.py`) is processed by the Python interpreter. CPython commonly compiles source into bytecode and executes that bytecode in its virtual machine; the details vary by Python implementation.

## 2. What can you build?

A reading log adds up pages, a quiz checks answers and a photo organizer groups files by date. Each program takes input, applies rules and returns a result.

Start with one line in `hello.py`.

```python
print("Hello, Python!")
```

Run `python hello.py`. The output is `Hello, Python!` without the quotes. Change the greeting and run it again. If you need an interpreter, follow the [setup guide](002-python-installation-vscode-git-virtual-environments.md).

## 3. Optional extension — Add a timestamp
Replace the contents of `hello.py`:

```python
from datetime import datetime, timezone

def main() -> None:
    print("Hello, Python!")
    print(f"UTC time: {datetime.now(timezone.utc).isoformat()}")

if __name__ == "__main__":
    main()
```

Run with `python hello.py` on systems where `python` points to Python 3; on Windows `py -3 hello.py` may be appropriate.

Expected: the greeting and an ISO 8601 UTC timestamp. The timestamp changes on each run.

## 4. Understanding the code
- `from ... import ...` imports library symbols.
- `def main() -> None` declares a function and return annotation.
- `print()` writes text to standard output.
- `if __name__ == "__main__"` calls main when this file is the top-level program, including execution with python -m. An ordinary import skips the call.
- `datetime.now(timezone.utc)` produces a timezone-aware UTC datetime.

## 5. Operational considerations
Python is well suited to automation, but scripts need explicit timeouts, safe retries, structured logs, exception handling, dependency pinning and testing before production use. Avoid running privileged maintenance commands as a learning exercise.

## 6. Troubleshooting
| Symptom | Likely cause | Resolution |
|---|---|---|
| python not found | Interpreter missing or not on PATH | Install Python 3 and reopen terminal |
| SyntaxError | Typo or wrong interpreter | Check source and `python --version` |
| ModuleNotFoundError | Wrong environment or missing package | Check interpreter and active environment |
| IndentationError | Misaligned whitespace | Use consistent four-space indentation |

## 7. Exercises
1. Change the greeting to include your name.
2. Print the Python interpreter version using `sys.version`.
3. Explain the difference between source code and runtime output.
4. Complete the [hands-on lab](labs/001-introduction-lab.md).

## Acceptance criteria
- Python 3 runs successfully.
- The first program prints `My reading log`. The separate `hello.py` prints `Hello, Python!`. Its timestamp extension also prints a UTC offset.
- Explain how editing, saving and running a file differ. For the extension, explain imports and the entry point.
- Optional extension — the lab's system information script passes the supplied checks.

**Next** · [Set up Python](002-python-installation-vscode-git-virtual-environments.md) or [start with variables](003-python-syntax-variables-basic-data-types.md).
