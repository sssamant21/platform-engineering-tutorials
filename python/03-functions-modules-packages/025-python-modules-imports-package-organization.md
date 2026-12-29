# Chapter 025 — Python Modules, Imports and Package Organization

## Use a module

```python
import statistics
print(statistics.median([2, 8, 4]))
```

Expected output is `4`.

The module supplies a namespace. Compare importing median directly.

The median is the middle value or the mean of the middle pair. ([1][doc-1])

## Create a small package

Create a new folder named reading-project. Inside it create a folder named readclub with an empty `__init__.py`. Run commands from reading-project. Keep this project through Chapter 030. The [completed planner](reading-project/README.md) shows the final file layout. Use the Python interpreter you set up in Chapter 002.

Save as `readclub/goals.py`.

```python
def daily_goal(pages, *, days=7):
    if type(pages) is not int or type(days) is not int:
        raise TypeError("Use whole numbers")
    if pages < 0 or days < 1:
        raise ValueError("Check pages and days")
    return (pages + days - 1) // days
```

Save as `readclub/__main__.py`.

```python
from .goals import daily_goal

if __name__ == "__main__":
    print(daily_goal(31, days=5))
```

Run `python -m readclub`. Expect 7. The dot in .goals means “look inside this package.” The -m option gives Python that package context. Running the file directly by its path can break relative imports.

Try `python -c "import readclub.goals"`. A clean import prints nothing. Then run `python -c "from readclub.goals import daily_goal; print(daily_goal(31))"` and expect 5. This separates reusable code from program startup.

The top-level module has the name `__main__`. ([2][doc-2])

[Python reference](https://docs.python.org/3.12/tutorial/modules.html) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/026-virtual-environments-dependency-management-reproducible-builds.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages | Python 3.10+ | 2–3 hours**

## Outcomes
Understand modules versus packages, absolute and relative imports, `sys.path`, `__name__`, `__init__.py`, `__main__.py`, package boundaries, CLI entry points, editable installs, `pyproject.toml`, import side effects, namespace collisions, test discovery and packaging a reusable read-only SRE tool.

## 1. Why packaging matters for SRE/DBRE
A single-file script is convenient for experiments, but copied scripts diverge across teams and environments. A package gives versionable interfaces, repeatable installation, isolated tests, explicit dependency boundaries and a consistent CLI. Treat package distribution as software supply chain: pin trusted sources, review artifacts and do not install unreviewed dependencies on production hosts.

## 2. Module, package and distribution
- **Module:** a unit of code with its own namespace, often a file such as `policy.py`. Built-in and extension modules also exist.
- **Regular package:** directory with `__init__.py`, containing modules/subpackages.
- **Distribution:** an installable wheel/sdist, described by packaging metadata; distribution names can differ from import names.
- **Namespace package:** a package without `__init__.py` supported by Python's import system; useful for coordinated namespaces, but regular packages are simpler for this lab.

```text
sre-probe-kit/
  pyproject.toml
  src/
    sre_probe_kit/
      __init__.py
      __main__.py
      cli.py
      models.py
      policy.py
      reporting.py
  tests/
    test_policy.py
    test_cli.py
```

The **src layout** reduces accidental imports from the repository root and helps tests exercise the installed package.

The planner is a regular package. Its empty `__init__.py` runs when the package first loads. Python also supports namespace packages whose portions can span directories without that file. To run the planner from source, start in the directory containing `readclub` and use `python -m readclub`. Running `readclub/__main__.py` by file path loses the package context needed by its relative imports.

A distribution name can differ from the import name. ([3][doc-3])

## 3. Import mechanics and sys.path

Install the optional lab package first. The next two blocks use that installed package.
```python
import sre_probe_kit.policy
from sre_probe_kit.policy import classify
```
Python resolves modules using import finders and search paths including `sys.path`. The current working directory or script directory may be present, so files named `json.py`, `typing.py`, `logging.py` or `requests.py` can shadow standard or third-party modules. Inspect `module.__file__` when debugging. Avoid changing `sys.path` inside production application code to make imports work.

Imports cache module objects in `sys.modules` within a process. Repeated imports do not rerun normal top-level code; however, import-time side effects can still create hidden coupling, and explicit reload has additional caveats.

Imports check the module cache in sys.modules. ([4][doc-4])

## 4. Absolute and relative imports
Inside the lab package, save this example as `src/sre_probe_kit/check_imports.py` in the editable installation and run `python -m sre_probe_kit.check_imports`. No output indicates both imports succeeded.
```python
from .policy import classify
from .reporting import build_report
```
These are explicit relative imports. For application code, absolute imports are often easier to navigate; relative imports are useful within a cohesive package. Avoid `from module import *`, which hides names and makes review harder.

Running `python src/sre_probe_kit/cli.py` may break relative imports because that file is treated as a script without package context. Use `python -m sre_probe_kit` after installing the package, or the declared console entry point.

## 5. __init__, __main__ and entry points
- `__init__.py` initializes a regular package and can expose a small public API.
- `__main__.py` supports `python -m sre_probe_kit`.
- A `[project.scripts]` entry in `pyproject.toml` creates an installed CLI command.
- `if __name__ == "__main__":` prevents CLI execution during normal imports.

Avoid file I/O, cloud SDK clients, credential discovery or network calls during import. Keep startup logic in `main()`.

## 6. Public APIs and dependency direction
```text
CLI adapter (argparse, files)
       |
       v
reporting (aggregation)
       |
       v
policy + models (pure validation)
```
Low-level policy modules should not import CLI code. Circular imports often indicate poor boundaries; move shared types and contracts into a small foundational module.

`__all__` documents intended wildcard-export names but is not a security boundary. Python module internals are not private access controls.

A Python module can define functions and variables for import. ([5][doc-5])

## 7. Packaging with pyproject.toml
Use a modern PEP 517 build backend and declare supported Python versions. The lab uses setuptools with an explicit `src` package directory. Install in a virtual environment using `python -m pip install -e .` for development; a regular wheel install is more representative of deployment. Editable installs are for development, not immutable production releases.

## 8. Reproducibility and security
- Use an isolated virtual environment.
- Keep dependencies minimal; this lab has no runtime third-party dependencies.
- Pin and review build tooling in controlled CI; consider an approved internal index.
- Build wheels in CI, scan and attest artifacts where available.
- Avoid printing raw environment variables or credentials in diagnostics.
- Use `python -m pip` to target the intended interpreter.
- Do not rely on `PYTHONPATH` hacks or copying source folders into production images.

## 9. Testing imports and execution paths
Test from outside the package's source directory after installation. Exercise `python -m sre_probe_kit` and the console script. Unit tests should import public interfaces and assert import itself performs no external I/O. Use `python -m unittest discover -s tests -v`.

Test discovery loads tests from importable modules. ([6][doc-6])

## 10. Operational use cases
- Reusable PostgreSQL replication-lag classifier consumed by a CLI and scheduled report.
- Elasticsearch slow-query analysis library shared across SRE workstations.
- Kubernetes read-only inventory package with a separately reviewed API adapter.
- Kafka consumer-lag diagnostics with a pure policy core.
- Snowflake metadata audit reporting with independent configuration and I/O layers.

Kafka exposes consumer lag metrics for monitoring. ([7][doc-7]) PostgreSQL reports backend state and waits through pg_stat_activity. ([8][doc-8])

The API server exposes Kubernetes resources over HTTP. ([9][doc-9]) Additional replicas may increase search throughput depending on available resources. ([10][doc-10])

## 11. Troubleshooting and runbooks

| Symptom | Likely cause | Resolution |
|---|---|---|
| `ModuleNotFoundError` | Package not installed in active interpreter | Activate venv; `python -m pip install -e .` |
| Relative import failure | Executed module file as script | Use `python -m sre_probe_kit` |
| Standard library import acts strangely | Local filename shadows module | Rename and clear stale caches |
| Circular import | Inverted dependency direction | Move common contracts to models |
| CLI command missing | Environment or entry point not installed | Check venv and reinstall |
| Tests pass only from repository root | Source-tree import leakage | Use src layout and installed-package tests |
| Unexpected import side effect | Work executed at module top level | Move work into main or explicit factory |
| Different Python version | Multiple interpreters | Check `python -V` and `python -m pip -V` |

## 12. Hands-on lab
[Chapter 025 — Packaged SRE Health Classifier Lab](labs/025-packaged-sre-health-classifier-lab.md) provides a complete installable package, JSON CLI, deterministic reporting, unit tests, negative-path validation, and local cleanup.

## 13. Review and acceptance
Explain the difference between module, package and distribution; why src layout matters; when to use `-m`; how to avoid circular imports; and how to build an artifact that does not execute cloud calls on import.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [statistics — Mathematical statistics functions][doc-1]
2. Python 3.12 — [\_\_main\_\_ — Top-level code environment][doc-2]
3. Python Packaging Authority — [Distribution package vs. import package - Python Packaging User Guide][doc-3]
4. Python 3.12 — [The import system][doc-4]
5. Python 3.12 — [Modules][doc-5]
6. Python 3.12 — [unittest — Unit testing framework][doc-6]
7. Apache Kafka 4.1 — [Monitoring][doc-7]
8. PostgreSQL current — [The Cumulative Statistics System][doc-8]
9. Kubernetes — [The Kubernetes API][doc-9]
10. Elastic — [Tune Elasticsearch for search speed][doc-10]

### Additional reading for the chapter and lab

11. Python 3.12 — [Command line and environment][doc-11]
12. Python 3.12 — [sys — System-specific parameters and functions][doc-12]
13. Python Packaging Authority — [Entry points specification - Python Packaging User Guide][doc-13]
14. Python Packaging Authority — [Writing your pyproject.toml - Python Packaging User Guide][doc-14]
15. Setuptools — [Package Discovery and Namespace Packages][doc-15]
16. pip — [Secure installs - pip documentation v26.3.1][doc-16]
17. pip — [Repeatable Installs - pip documentation v26.3.1][doc-17]
18. Python Packaging Authority — [src layout vs flat layout - Python Packaging User Guide][doc-18]
19. Snowflake — [Overview of warehouses][doc-19]
20. pip — [pip install - pip documentation v26.3.1][doc-20]
21. pip — [Build System Interface - pip documentation v26.3.1][doc-21]
22. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-22]
23. Python 3.12 — [json — JSON encoder and decoder][doc-23]
24. Python 3.12 — [venv — Creation of virtual environments][doc-24]

[doc-1]: https://docs.python.org/3.12/library/statistics.html
[doc-2]: https://docs.python.org/3.12/library/__main__.html
[doc-3]: https://packaging.python.org/en/latest/discussions/distribution-package-vs-import-package/
[doc-4]: https://docs.python.org/3.12/reference/import.html
[doc-5]: https://docs.python.org/3.12/tutorial/modules.html
[doc-6]: https://docs.python.org/3.12/library/unittest.html
[doc-7]: https://kafka.apache.org/41/operations/monitoring/
[doc-8]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-9]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-10]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-11]: https://docs.python.org/3.12/using/cmdline.html
[doc-12]: https://docs.python.org/3.12/library/sys.html
[doc-13]: https://packaging.python.org/en/latest/specifications/entry-points/
[doc-14]: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/
[doc-15]: https://setuptools.pypa.io/en/latest/userguide/package_discovery.html
[doc-16]: https://pip.pypa.io/en/stable/topics/secure-installs/
[doc-17]: https://pip.pypa.io/en/stable/topics/repeatable-installs/
[doc-18]: https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/
[doc-19]: https://docs.snowflake.com/en/user-guide/warehouses-overview
[doc-20]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-21]: https://pip.pypa.io/en/stable/reference/build-system/
[doc-22]: https://docs.python.org/3.12/library/argparse.html
[doc-23]: https://docs.python.org/3.12/library/json.html
[doc-24]: https://docs.python.org/3.12/library/venv.html

---

[Previous · 024](024-decorators-functools-reusable-operational-instrumentation.md) · [Part 3 directory](../README.md#part-3) · [Next · 026](026-virtual-environments-dependency-management-reproducible-builds.md)
