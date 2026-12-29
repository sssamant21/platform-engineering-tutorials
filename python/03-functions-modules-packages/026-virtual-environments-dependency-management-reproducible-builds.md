# Chapter 026 — Virtual Environments, Dependency Management and Reproducible Builds

## Identify the interpreter

```python
import sys
print(bool(sys.executable))
```

Expected output is `True`.

In a local CPython installation, inspect sys.executable before and after creating a virtual environment.

Python may report an empty string or None if the executable path is unavailable. ([1][doc-1])

## Give the project its own interpreter

Open a terminal in reading-project, the folder containing readclub. Create the environment once. The two columns show equivalent commands. Choose one column.

| Task | Windows PowerShell | macOS or Linux |
|---|---|---|
| Create | `py -3 -m venv .venv` | `python3 -m venv .venv` |
| Check pip | `.\.venv\Scripts\python.exe -m pip --version` | `./.venv/bin/python -m pip --version` |
| Run | `.\.venv\Scripts\python.exe -m readclub` | `./.venv/bin/python -m readclub` |

Expect 7 as before. In Chapters 027–030, use the path in the last row wherever you see python, or activate this environment first. Activation changes shell command lookup. It is optional.

Save as `check_env.py` beside the readclub folder and run it with the new interpreter.

```python
import sys
from pathlib import Path

print(sys.prefix != sys.base_prefix)
print(Path(sys.prefix).resolve() == Path(".venv").resolve())
```

```text
True
True
```

The first check detects a virtual environment. The second checks that it is this project's environment when run from the project root. If only the first is true, check your working folder and interpreter path. Keep the environment out of version control. Recreate it from documented inputs on another computer.

In a virtual environment, sys.prefix differs from sys.base_prefix. ([2][doc-2])

[Python reference](https://docs.python.org/3.12/library/venv.html) · [Building wheels](https://pip.pypa.io/en/stable/cli/pip_wheel/) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/027-python-packaging-publishing-artifact-supply-chain-security.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages | Python 3.10+ | 2–3 hours**

## Learning objectives
Isolate Python dependencies with `venv`; understand interpreters, pip and build backends; distinguish direct from transitive dependencies; use constraints, pinned versions and hash-verified installs; build wheels; validate provenance; and design a safe, repeatable SRE automation release pipeline.

## 1. Why this matters to SRE/DBRE
A shared workstation or CI runner can execute multiple operational tools. Installing packages into the system interpreter risks version conflicts and unauthorized changes. Reproducibility helps avoid "works on my laptop" failures during incidents, while supply-chain controls reduce the risk of compromised dependencies.

A virtual environment isolates site-packages and executable scripts, **not** the operating system, network, filesystem or Python interpreter implementation. It is not a security sandbox.

## 2. Interpreter and environment anatomy
```text
project/
  pyproject.toml
  requirements.in
  requirements.lock.txt
  src/
  tests/
  .venv/
    pyvenv.cfg
    bin/python        (Linux/macOS)
    Scripts/python.exe (Windows)
```

`python -m venv .venv` creates an environment tied to the chosen interpreter. Recreate rather than relocate it: environments can contain absolute paths and are not portable artifacts.

## 3. Windows/PowerShell and Linux/WSL
**Windows PowerShell**
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip --version
```

**Linux/macOS/WSL**
```bash
python3 -m venv .venv
./.venv/bin/python --version
./.venv/bin/python -m pip --version
```

Activation is optional: calling the environment's interpreter directly is often safer in automation. Do not disable execution policies globally to activate a virtual environment. Windows and WSL environments are distinct; create one in each runtime.

Calling a virtual environment’s interpreter by path works without activation. ([2][doc-2])

## 4. pip, direct dependencies and transitive dependencies
`pyproject.toml` declares project metadata and direct dependencies. A resolver selects transitive dependencies consistent with constraints. `pip freeze` records installed packages but does not distinguish direct from transitive packages, nor does it inherently record hashes, platform markers or artifact provenance.

| Mechanism | Purpose | Caveat |
|---|---|---|
| `pyproject.toml` | Project metadata and direct requirements | Ranges alone are not a lock |
| `requirements.in` | Human-maintained direct requirements | Needs resolution |
| Fully pinned requirements | Fixed versions | Platform differences remain |
| `--require-hashes` | Verify downloaded artifacts | All installed requirements must be pinned and hashed |
| Constraints file | Restrict resolver choices | Does not cause installation by itself |
| `pip check` | Detect installed dependency conflicts | Does not prove runtime correctness |
| Wheelhouse | Local artifact set | Must match Python ABI and platform |

On Python 3.12 a fresh `venv` normally includes pip. Provision setuptools explicitly when building without isolation. On this Python version `python -m pip freeze` omits pip by default. Use `--all` for an inventory that includes it. A snapshot describes one environment. A lock file records a resolved dependency selection for the supported targets. Use `python -m pip check` to detect missing or incompatible declared requirements and run the application tests separately.

pip freeze reports installed packages in requirements format. ([3][doc-3]) pip check tests installed dependency compatibility. ([4][doc-4])

## 5. Locking strategies
Pip's requirements format is widely used but is not a universal, cross-platform lock standard. Use a project-approved resolver/lock workflow (for example pip-tools or uv) with reviewed versions and hashes. For strict pip hash checking, every requirement—including transitives—must have hashes for all artifacts used in the target matrix.

**Do not invent hashes or copy example digests into production.** Generate them from verified downloaded artifacts. A `--hash=sha256:...` line is meaningful only for the exact artifact bytes.

`--no-deps` skips installing or resolving project dependencies. An isolated build may still download build requirements. For this local example, preinstall the backend and its requirements, then use `python -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir dist .`. Check that the environment has the required tools before going offline. These pip options do not sandbox the build backend.

Hash-checking mode requires hashes for all requirements. ([5][doc-5]) pip wheel builds wheel archives. ([6][doc-6])

## 6. Deterministic offline-first lab
The accompanying lab intentionally uses **zero third-party runtime dependencies**. It builds a local wheel, prints a SHA-256 digest and compares it with an expected value you supply. Installing the wheel in the smoke-test environment works offline. Preparing the build tools can require an index. Chapter 027 creates the manifest file.

hashlib provides SHA-256 digests. ([7][doc-7])

## 7. Build isolation and wheels
A build frontend such as pip normally sets up an isolated build environment, installs build requirements and invokes the backend declared in pyproject.toml. With --no-build-isolation you must supply the build tools yourself. CI should use a controlled package index and pin/approve build tooling. A wheel is a distribution artifact; it is not a standalone executable or an isolation boundary. Build artifacts should be tested after installation into a fresh environment, not only from the source checkout.

Pip normally isolates build dependencies. ([8][doc-8]) A wheel is a built distribution in a ZIP-based format. ([9][doc-9])

## 8. Security controls
- Prefer organization-approved indexes and internal mirrors.
- Prevent dependency confusion by reviewing index configuration and namespace ownership.
- Verify package hashes, signatures or attestations when available.
- Run dependency and license scanning in CI.
- Use least-privilege build runners and short-lived credentials.
- Never execute unknown `setup.py` or install unreviewed packages on production hosts.
- Never commit `.venv/`, tokens, credentials, `pip.conf` with secrets, or private wheelhouse contents without review.
- Review SBOM/provenance generation, immutable releases and rollback processes.

Hash matching proves artifact integrity relative to an expected digest; it does **not** by itself establish that the artifact's author is trustworthy.

## 9. CI/CD release architecture
```text
reviewed source + metadata
          |
          v
controlled Python + build backend
          |
          v
unit tests / lint / security scans
          |
          v
wheel build + SHA-256 manifest
          |
          v
fresh venv install + smoke tests
          |
          v
artifact registry / approved promotion
```

Build once, test that exact wheel, and promote the same immutable artifact. Avoid rebuilding separately in staging and production.

## 10. Production SRE use cases
- Reproducible Elasticsearch maintenance CLI.
- PostgreSQL read-only diagnostic utilities.
- Kubernetes inventory tools with pinned client dependencies.
- Kafka metadata checkers deployed via CI artifacts.
- Snowflake metadata audit tools requiring controlled SDK versions.

PostgreSQL reports backend state and waits through pg_stat_activity. ([10][doc-10])

## 11. Troubleshooting
| Symptom | Likely cause | Safe response |
|---|---|---|
| Wrong pip installs | Multiple interpreters | Use `python -m pip` from venv |
| `externally-managed-environment` | OS-managed Python | Create venv; do not bypass OS guardrails |
| Wheel incompatible | Python/ABI/platform mismatch | Rebuild for target matrix |
| Hash mismatch | Changed/corrupt artifact | Stop; investigate provenance |
| Resolver conflict | Incompatible requirements | Inspect direct/transitive constraints |
| SSL/proxy error | Trust store or network policy | Use approved CA/proxy; do not disable TLS verification |
| Windows activation blocked | Script policy | Invoke `.venv\Scripts\python.exe` directly |
| Offline install fails | Missing wheel or dependency | Prepare a complete reviewed wheelhouse |
| Unexpected global package | Venv not active | Check `sys.prefix` and `sys.base_prefix` |

Pip can install packages into a virtual environment. ([11][doc-11])

## 12. Acceptance
- Separate environments for development and fresh-wheel smoke testing.
- Zero accidental global pip installs.
- Artifact checksum verified before installation.
- Offline installation succeeds with no network.
- Unit tests pass and installed wheel is importable outside source tree.
- Document Python version, artifact hash and build provenance.
- No production changes.

[Chapter 026 — Reproducible SRE Wheel Build Lab](labs/026-reproducible-sre-wheel-build-lab.md)

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [sys — System-specific parameters and functions][doc-1]
2. Python 3.12 — [venv — Creation of virtual environments][doc-2]
3. pip — [pip freeze - pip documentation v26.3.1][doc-3]
4. pip — [pip check - pip documentation v26.3.1][doc-4]
5. pip — [Secure installs - pip documentation v26.3.1][doc-5]
6. pip — [pip wheel - pip documentation v26.3.1][doc-6]
7. Python 3.12 — [hashlib — Secure hashes and message digests][doc-7]
8. pip — [Build System Interface - pip documentation v26.3.1][doc-8]
9. Python Packaging Authority — [Wheel distribution format - Python Packaging User Guide][doc-9]
10. PostgreSQL current — [The Cumulative Statistics System][doc-10]
11. pip — [User Guide - pip documentation v26.3.1][doc-11]

### Additional reading for the chapter and lab

12. Python 3.12 — [Using Python on Windows][doc-12]
13. Python Packaging Authority — [pylock.toml Specification - Python Packaging User Guide][doc-13]
14. pip — [pip install - pip documentation v26.3.1][doc-14]
15. pip — [Repeatable Installs - pip documentation v26.3.1][doc-15]
16. GitHub — [Secure use reference - GitHub Docs][doc-16]
17. Python Packaging Authority — [Install packages in a virtual environment using pip and venv - Python Packaging User Guide][doc-17]
18. Elastic — [Stack monitoring][doc-18]
19. Apache Kafka 4.1 — [Design][doc-19]
20. Snowflake — [Overview of warehouses][doc-20]
21. Kubernetes — [The Kubernetes API][doc-21]
22. Python Packaging Authority — [Writing your pyproject.toml - Python Packaging User Guide][doc-22]
23. Setuptools — [Package Discovery and Namespace Packages][doc-23]
24. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-24]
25. Python 3.12 — [json — JSON encoder and decoder][doc-25]
26. Python 3.12 — [unittest — Unit testing framework][doc-26]

[doc-1]: https://docs.python.org/3.12/library/sys.html
[doc-2]: https://docs.python.org/3.12/library/venv.html
[doc-3]: https://pip.pypa.io/en/stable/cli/pip_freeze/
[doc-4]: https://pip.pypa.io/en/stable/cli/pip_check/
[doc-5]: https://pip.pypa.io/en/stable/topics/secure-installs/
[doc-6]: https://pip.pypa.io/en/stable/cli/pip_wheel/
[doc-7]: https://docs.python.org/3.12/library/hashlib.html
[doc-8]: https://pip.pypa.io/en/stable/reference/build-system/
[doc-9]: https://packaging.python.org/en/latest/specifications/binary-distribution-format/
[doc-10]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-11]: https://pip.pypa.io/en/stable/user_guide/
[doc-12]: https://docs.python.org/3.12/using/windows.html
[doc-13]: https://packaging.python.org/en/latest/specifications/pylock-toml/
[doc-14]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-15]: https://pip.pypa.io/en/stable/topics/repeatable-installs/
[doc-16]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-17]: https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/
[doc-18]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-19]: https://kafka.apache.org/41/design/design/
[doc-20]: https://docs.snowflake.com/en/user-guide/warehouses-overview
[doc-21]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-22]: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/
[doc-23]: https://setuptools.pypa.io/en/latest/userguide/package_discovery.html
[doc-24]: https://docs.python.org/3.12/library/argparse.html
[doc-25]: https://docs.python.org/3.12/library/json.html
[doc-26]: https://docs.python.org/3.12/library/unittest.html

---

[Previous · 025](025-python-modules-imports-package-organization.md) · [Part 3 directory](../README.md#part-3) · [Next · 027](027-python-packaging-publishing-artifact-supply-chain-security.md)
