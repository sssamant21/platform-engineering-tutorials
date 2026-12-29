# Chapter 001 — Introduction to Python and Real-World Applications

## Start a reading log

Imagine you want to answer “How many pages did I read this week?” You will start with a title, add page counts, and finish with a report that catches mistakes. Each chapter has a small example you can run by itself. The engineering labs are optional.

Create a folder called `reading` somewhere you can write. Use a plain-text editor and save the following as `reading.py`. Check the filename ends in `.py`.

```python
print("My reading log")
```

In a terminal opened in that folder, run `python reading.py`. On Windows try `py -3 reading.py` and on macOS or Linux try `python3 reading.py`. If you see a `>>>` prompt, you are inside Python. Enter `exit()` before running a terminal command. If you need to install Python, go to [Chapter 002](002-python-installation-vscode-git-virtual-environments.md) and return here.

You should see `My reading log`. The quotes tell Python where the text starts and ends. They are absent from the output. Change the title, save and rerun. If the output stays the same, check which file you saved and which folder the terminal is using.

The default line ending for print is a newline. ([1][doc-1]) The interpreter can run a script supplied by filename. ([2][doc-2])

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/tutorial/interpreter.html) · [Next chapter](002-python-installation-vscode-git-virtual-environments.md)

## Learning objectives
Explain what Python is, how the interpreter executes programs, why virtual environments matter, and how to use Python to solve everyday problems. Execute a basic Python program and interpret its output.

## 1. What is Python?
Python is a general-purpose, high-level programming language used for automation, web services, data processing, testing, and infrastructure tooling. It emphasizes readable code and has an extensive standard library.

A Python source file (`.py`) is processed by the Python interpreter. CPython commonly compiles source into bytecode and executes that bytecode in its virtual machine; the details vary by Python implementation.

CPython bytecode details can change between releases. ([3][doc-3])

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

The top-level module has the name `__main__`. ([4][doc-4]) An aware datetime carries usable time zone information. ([5][doc-5])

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

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [Using the Python Interpreter][doc-2]
3. Python 3.12 — [dis — Disassembler for Python bytecode][doc-3]
4. Python 3.12 — [\_\_main\_\_ — Top-level code environment][doc-4]
5. Python 3.12 — [datetime — Basic date and time types][doc-5]

### Additional reading for the chapter and lab

6. Python 3.12 — [Glossary][doc-6]
7. OWASP — [Logging - OWASP Cheat Sheet Series][doc-7]
8. Python Packaging Authority — [Install packages in a virtual environment using pip and venv - Python Packaging User Guide][doc-8]
9. Python 3.12 — [Built-in Exceptions][doc-9]
10. Python 3.12 — [venv — Creation of virtual environments][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [platform — Access to underlying platform’s identifying data][doc-12]
13. Python Developer’s Guide — [Status of Python versions][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [json — JSON encoder and decoder][doc-15]
16. Python 3.12 — [py\_compile — Compile Python source files][doc-16]
17. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-17]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-3]: https://docs.python.org/3.12/library/dis.html
[doc-4]: https://docs.python.org/3.12/library/__main__.html
[doc-5]: https://docs.python.org/3.12/library/datetime.html
[doc-6]: https://docs.python.org/3.12/glossary.html
[doc-7]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-8]: https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/
[doc-9]: https://docs.python.org/3.12/library/exceptions.html
[doc-10]: https://docs.python.org/3.12/library/venv.html
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/platform.html
[doc-13]: https://devguide.python.org/versions/
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/json.html
[doc-16]: https://docs.python.org/3.12/library/py_compile.html
[doc-17]: https://docs.python.org/3.12/library/pathlib.html

---

[Part 1 directory](../README.md#part-1) · [Next · 002](002-python-installation-vscode-git-virtual-environments.md)
