# Chapter 002 — Installing Python and creating a virtual environment

**Part 01 — Python Fundamentals | Level: Beginner | Lab: 45–75 minutes**

## Use the same Python each time

If Chapter 001 ran successfully on a supported interpreter such as Python 3.12, keep that installation for Part 1. If you need to install Python, follow section 1 first. Create reading.py from Chapter 001 before running it. For the reading project, work in the existing `reading` folder and skip the commands that create and enter `python-ch02`. The separate health-check lab uses that second folder.

A virtual environment gives a project its own installed packages. Create it once in your project folder. No additional packages are needed for the reading log. ([1][doc-1])

| Task | Windows PowerShell | macOS or Linux |
|---|---|---|
| Create | `py -3 -m venv .venv` | `python3 -m venv .venv` |
| Run the log | `.\.venv\Scripts\python.exe reading.py` | `./.venv/bin/python reading.py` |
| Check isolation | `.\.venv\Scripts\python.exe -c "import sys; print(sys.prefix != sys.base_prefix)"` | `./.venv/bin/python -c "import sys; print(sys.prefix != sys.base_prefix)"` |

Expect `My reading log` and `True`. These paths are relative to the project folder. After reopening the terminal, return to that folder first. In later examples, replace `python` with that path if you have not activated the environment. You can now continue to Chapter 003 with any editor.

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/library/venv.html) · [Next chapter](003-python-syntax-variables-basic-data-types.md)

Sources [2][doc-2]

## Learning objectives
Install and verify a supported Python 3 interpreter; distinguish interpreter, pip, and virtual environments; optionally configure an editor and version control; create a reproducible local project; diagnose PATH, activation, and dependency problems.

## Optional lab layout
```text
Terminal or editor
       |
       v
Project directory -- .venv/ (local, untracked)
       |               |
       |               +-- Python interpreter
       |               +-- pip + installed packages
       |
       +-- src/healthcheck.py
       +-- tests/test_healthcheck.py
       +-- pyproject.toml
       +-- .gitignore
       +-- README.md
```
The layout shows the finished project. The lab creates only the files it needs. The README and project metadata are optional.

A virtual environment isolates Python packages for one project. It is not a security boundary, a container, or a replacement for an OS-level dependency manager. ([1][doc-1], [3][doc-3])

## 1. Install Python
Use an organization-approved supported Python 3 release. Python 3.10 is the syntax minimum for Part 1 and has reached end of life. A version check alone cannot establish support status. Choose **Python 3.12** for the full route because later lessons require 3.11+; check package compatibility and security support before choosing a release. ([4][doc-4], [5][doc-5])

### Windows 11 / PowerShell
Download Python from [Python.org](https://www.python.org/downloads/) or use an approved Windows package manager. During installation, select the launcher and PATH integration when offered. Reopen PowerShell.

```powershell
py -0p
py -3 --version
py -3 -m pip --version
Get-Command py, python -ErrorAction SilentlyContinue
```

The listing shows installed interpreters. `py -3` may select a different minor version. With 3.12 installed, use `py -3.12 -m venv .venv` to select it explicitly. On macOS or Linux, use `python3.12 -m venv .venv` if available.

The Windows launcher `py` is optional on some installations; if absent, use the installed `python` command. If `python` opens the Microsoft Store, check Windows App Execution Aliases and your PATH configuration. ([6][doc-6], [7][doc-7])

### Ubuntu / Debian
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
python3 --version
python3 -m pip --version
```
Other Linux distributions have different package names and package managers. Avoid replacing the distribution's system Python. ([8][doc-8], [9][doc-9])

### macOS
Install Python 3 via an approved package manager or python.org. Verify with `python3 --version`. Do not overwrite Apple's system-managed Python. ([10][doc-10])

## 2. Create an isolated project
```powershell
# PowerShell, from a writable workspace
mkdir python-ch02
cd python-ch02
py -3 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip --version
```
PowerShell activation (optional): `.\.venv\Scripts\Activate.ps1`. If execution policy blocks activation, **do not weaken machine-wide policy**; invoke the virtual environment interpreter by its full path. ([1][doc-1], [5][doc-5])

Linux/macOS:
```bash
mkdir python-ch02 && cd python-ch02
python3 -m venv .venv
./.venv/bin/python --version
./.venv/bin/python -m pip --version
source .venv/bin/activate  # optional
```
Prefer `python -m pip` with the intended interpreter to prevent installing into the wrong environment. Avoid `sudo pip install`. ()

Product documentation [11][doc-11]

## 3. Optional VS Code configuration
Install Visual Studio Code and the official Python extension. Open the **project directory** in VS Code. Run **Python: Select Interpreter** from the command palette and choose `.venv`'s Python. Start Python in the integrated terminal, then enter the following at its interactive prompt. ([12][doc-12])
```python
import sys
print(sys.executable)
```
The interpreter path should point to your project's `.venv`. VS Code debugger and terminal can use different interpreters if configured separately; verify both.

Sources [2][doc-2]

## 4. Optional Git setup
```bash
git --version
git init
```
Create `.gitignore`:
```gitignore
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
.env
.vscode/
```
Never commit access tokens, passwords, service-account keys or `.env` files. A virtual environment should be recreated from dependency metadata, not committed.

Sources [3][doc-3], [13][doc-13], [14][doc-14]

## 5. Dependencies and reproducibility
For this chapter, the example uses **only Python's standard library**. No third-party dependencies are required. For a real application, document supported Python versions in `pyproject.toml`, use lockfiles or fully resolved constraints appropriate to your dependency manager, scan dependencies, and test upgrades in CI. A `requirements.txt` containing unpinned ranges is not a complete reproducibility guarantee.

Example minimal `pyproject.toml`: ([15][doc-15], [5][doc-5])
```toml
[project]
name = "python-ch02-healthcheck"
version = "0.1.0"
requires-python = ">=3.10"
description = "Read-only Python environment verification lab"
```

## 6. Interpreter, pip and import diagnostics
```python
import sys
import site
print("Executable:", sys.executable)
print("Version:", sys.version)
print("Site packages:", site.getsitepackages())
```
`sys.executable` identifies the running interpreter. If VS Code and the shell disagree, reselect the interpreter and reopen the terminal. ([2][doc-2], [16][doc-16])

## 7. Common troubleshooting
| Symptom | Likely cause | Fix |
|---|---|---|
| `py` not recognized | Launcher not installed | Use `python` or install launcher |
| `python` not found | PATH missing | Reopen shell; verify installation |
| `ensurepip` or `venv` missing | Distro package missing | Install `python3-venv` |
| Activation blocked on Windows | PowerShell policy | Run `.venv\Scripts\python.exe` directly |
| Module not found | Wrong interpreter | Inspect `sys.executable`; install with `-m pip` |
| Permission denied | Protected directory | Work in user-owned directory |
| Git author identity missing | Local Git config unset | In the project, run `git config user.name "Your Name"` and `git config user.email "you@example.org"` with your own details |

Sources [1][doc-1], [2][doc-2], [3][doc-3]

## 8. Optional production considerations
- Pin and audit third-party dependencies; keep runtime versions supported.
- Use CI to run tests across supported Python versions.
- Avoid global package installation and privilege escalation.
- Store credentials in approved secret managers, never in source.
- Use least-privilege automation identities.
- Verify package origin and integrity when introducing dependencies.

Sources [4][doc-4], [5][doc-5], [17][doc-17]

## 9. Optional hands-on lab
Complete [Chapter 002 Lab](labs/002-python-development-environment-lab.md) and record command output without secrets. ([1][doc-1], [18][doc-18])

## Acceptance criteria
1. Interpreter is a supported Python release such as 3.12.
2. `.venv` exists and `sys.executable` points into it.
3. If used, VS Code selects the project interpreter.
4. If you chose the lab, the standard-library health check and unit test pass.
5. If used, Git ignores `.venv` and `.env`.

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [venv — Creation of virtual environments][doc-1]
2. Python 3.12 — [sys — System-specific parameters and functions][doc-2]
3. Git — [Git - gitignore Documentation][doc-3]
4. Python Developer’s Guide — [Status of Python versions][doc-4]
5. Python Packaging Authority — [Install packages in a virtual environment using pip and venv - Python Packaging User Guide][doc-5]
6. Python 3.12 — [Using Python on Windows][doc-6]
7. Python 3 — [Using Python on Windows][doc-7]
8. Ubuntu — [How to set up a development environment for Python on Ubuntu - Ubuntu for Developers][doc-8]
9. Debian — [Chapter 8. The Debian package management tools][doc-9]
10. Python 3.12 — [Using Python on a Mac][doc-10]
11. pip — [pip install - pip documentation v26.3.1][doc-11]
12. Microsoft VS Code — [Python environments in VS Code][doc-12]
13. Git — [Git - git-init Documentation][doc-13]
14. Git — [Git - git-add Documentation][doc-14]
15. Python Packaging Authority — [Writing your pyproject.toml - Python Packaging User Guide][doc-15]
16. Python 3.12 — [site — Site-specific configuration hook][doc-16]
17. OWASP — [Logging - OWASP Cheat Sheet Series][doc-17]
18. Python 3.12 — [unittest — Unit testing framework][doc-18]

### Additional reading for the chapter and lab

19. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-19]
20. Python 3.12 — [compileall — Byte-compile Python libraries][doc-20]
21. Git — [Git - git-status Documentation][doc-21]
22. Git — [Git - git-check-ignore Documentation][doc-22]
23. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-23]
24. Python — [Download Python][doc-24]

[doc-1]: https://docs.python.org/3.12/library/venv.html
[doc-2]: https://docs.python.org/3.12/library/sys.html
[doc-3]: https://git-scm.com/docs/gitignore
[doc-4]: https://devguide.python.org/versions/
[doc-5]: https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/
[doc-6]: https://docs.python.org/3.12/using/windows.html
[doc-7]: https://docs.python.org/3/using/windows.html
[doc-8]: https://documentation.ubuntu.com/ubuntu-for-developers/howto/python-setup/
[doc-9]: https://www.debian.org/doc/manuals/debian-faq/pkgtools.en.html
[doc-10]: https://docs.python.org/3.12/using/mac.html
[doc-11]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-12]: https://code.visualstudio.com/docs/python/environments
[doc-13]: https://git-scm.com/docs/git-init
[doc-14]: https://git-scm.com/docs/git-add
[doc-15]: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/
[doc-16]: https://docs.python.org/3.12/library/site.html
[doc-17]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-18]: https://docs.python.org/3.12/library/unittest.html
[doc-19]: https://docs.python.org/3.12/library/pathlib.html
[doc-20]: https://docs.python.org/3.12/library/compileall.html
[doc-21]: https://git-scm.com/docs/git-status
[doc-22]: https://git-scm.com/docs/git-check-ignore
[doc-23]: https://docs.python.org/3.12/library/argparse.html
[doc-24]: https://www.python.org/downloads/

---

[Previous · 001](001-introduction-to-python.md) · [Part 1 directory](../README.md#part-1) · [Next · 003](003-python-syntax-variables-basic-data-types.md)
