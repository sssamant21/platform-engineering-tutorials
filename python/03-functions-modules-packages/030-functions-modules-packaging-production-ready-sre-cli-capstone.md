# Chapter 030 — Project — A Reading Planner Command

## Build a word counter

```python
import argparse

def count(text):
    return len(text.split())

parser = argparse.ArgumentParser()
parser.add_argument("text")
print(count(parser.parse_args(["a short story"]).text))
```

Expected output is `3`.

Move count to a module, add a test for blank text and use parse_args() for real input.

Without a separator, str.split treats runs of whitespace as one separator. ([1][doc-1]) ArgumentParser parses command-line arguments with parse_args. ([2][doc-2])

## Project — Run your daily reading planner

Use the reading-project folder from Chapters 025–029 or [open the completed project](reading-project/README.md) to run the final version immediately. Check that readclub contains `__init__.py`, `goals.py`, `settings.py` and `arguments.py`. Replace `readclub/__main__.py` with the following code.

```python
import os
from .arguments import make_parser
from .goals import daily_goal
from .settings import get_days

def main(argv=None, environ=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    options = os.environ if environ is None else environ
    try:
        days = get_days(options, override=args.days)
        goal = daily_goal(args.pages, days=days)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Read {goal} pages per day for {days} days.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
```

Run from the project root. For the first case, leave READCLUB_DAYS unset. With 31 pages and five days, 7 is the daily target. Stop when you finish the book. The last day may be shorter.

| Command | Expected behavior | Exit |
|---|---|---:|
| `python -m readclub 31` | Read 5 pages per day for 7 days. | 0 |
| `python -m readclub 31 --days 5` | Read 7 pages per day for 5 days. | 0 |
| `python -m readclub --help` | Show usage and options | 0 |
| `python -m readclub 31 --days 0` | Reject the duration | 2 |
| `python -m readclub -1` | Reject the page count | 2 |
| `python -m readclub five` | Reject nonnumeric input | 2 |

Save `test_readclub.py` in the project root. Run `python -m unittest -v test_readclub`.

```python
from contextlib import redirect_stdout
from io import StringIO
import unittest
from readclub.__main__ import main
from readclub.goals import daily_goal

class ReadingTests(unittest.TestCase):
    def test_rounding(self):
        self.assertEqual(daily_goal(30, days=5), 6)
        self.assertEqual(daily_goal(31, days=5), 7)
        self.assertEqual(daily_goal(0), 0)

    def test_environment(self):
        output = StringIO()
        with redirect_stdout(output):
            code = main(["31"], {"READCLUB_DAYS": "5"})
        self.assertEqual(code, 0)
        self.assertEqual(output.getvalue(), "Read 7 pages per day for 5 days.\n")

    def test_invalid_duration(self):
        with self.assertRaises(ValueError):
            daily_goal(31, days=0)
```


### Install the finished command

In the Chapter 027 pyproject.toml, change the version to 0.2.0. Append these lines at the end.

```toml
[project.scripts]
readclub = "readclub.__main__:main"
```

```bash
python -m pip wheel --no-deps --wheel-dir dist .
python -m pip install --no-index --no-deps dist/reading_club_demo-0.2.0-py3-none-any.whl
```

Move outside the project and run `readclub 31 --days 5` in the activated environment. Without activation, use the full path to `.venv/bin/readclub` or `.venv\Scripts\readclub.exe`. Compare its output with `python -m readclub 31 --days 5`. Both should print the same goal. If you still see just 7, check the installed version and interpreter.

The module guard calls `main()` when Python executes the package with `-m`. The installed console script imports `main` and uses its return value as the exit status. Test both routes with `31 --days 0` as well. Each should write a usage error to standard error, print no goal to standard output and exit with status 2. The optional lab below defines additional status codes for its own commands.

The general project is complete when the tests pass, invalid requests produce no goal, and both installed entry points work outside the checkout.

The assertRaises context checks that the expected exception occurs. ([3][doc-3]) The top-level module has the name `__main__`. ([4][doc-4])

os.environ maps environment variable names to values. ([5][doc-5]) pip wheel builds wheel archives. ([6][doc-6])

[Python reference](https://docs.python.org/3.12/library/__main__.html) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/031-python-classes-objects-encapsulation.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages (final capstone) | Python 3.10+ | 4–6 hours**

## Objectives and acceptance contract

The following optional project is separate from readclub. Its check and batch commands classify local examples only. The plan command always previews, even when a nonproduction configuration permits dry_run=false.

Integrate the skills from Chapters 021–029: functions and contracts, closures and callbacks, functional composition, decorators and timing, modules/imports, isolated environments, wheel packaging, layered configuration, safe secret references, and operational CLI design.

**Deliverable:** a fully local, read-only `srekit` command that classifies synthetic latency/error-rate records, prints deterministic JSON, validates configuration, supports an explicit maintenance **plan** without an executor, provides operational exit codes, and can be installed from a wheel into a fresh virtual environment.

This is a **production-oriented reference architecture**, not a production-connected administration client. No network calls, live credentials, production changes or registry uploads occur.

json.loads decodes a JSON document into Python values. ([7][doc-7])

## Architecture

```text
operator / GitLab CI / scheduled job
               |
               v
        srekit.cli (argparse)
           |         |
           v         v
    config.py      cli.py  ──> synthetic JSON file
           \         /
            v       v
       policy.py / models.py
                 |
                 v
         report.py (pure)
                 |
                 v
      deterministic JSON / exit code

instrument.py: optional monotonic measurement decorator
```

Dependency direction is inward: CLI and file adapters depend on pure domain logic, not vice versa. Importing the modules does not read configuration or start the CLI. Use dependency injection for file paths, environment mappings, and clock functions in future integrations.

A Python module can define functions and variables for import. ([8][doc-8])

## 1. Package structure

```text
srekit-capstone/
├── pyproject.toml
├── config.json
├── sample.json
├── src/srekit/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── config.py
│   ├── models.py
│   ├── policy.py
│   ├── report.py
│   └── instrument.py
└── tests/
    ├── test_core.py
    └── test_cli.py
```

The `src/` layout reduces the chance of accidentally importing the source tree instead of the installed package.

A src layout separates importable code from the repository root. ([9][doc-9])

## 2. Contracts

**Input record:** `{"service":"api","latency_ms":180,"errors":1,"requests":100}`. No extra fields, duplicate service IDs, negative counts, nonfinite latency, boolean counts or zero requests are allowed.

**Classification:** default warning latency 200 ms and critical latency 500 ms; warning error rate 2% and critical error rate 10%. Thresholds are inclusive. Overall severity is the maximum of latency and error severities.

**Output:** JSON with `schema_version: 1`, sorted service results and aggregate counts. Configuration output masks the secret reference. Service names are reproduced as supplied. Only use synthetic data.

**Exit codes:**
| Code | Meaning |
|---|---|
| 0 | Healthy report or valid dry-run plan |
| 2 | Invalid CLI arguments, configuration or record schema |
| 3 | At least one service is warning or critical |
| 4 | Unsafe execution request explicitly blocked |
| 5 | Input file could not be read or parsed |

Errors go to stderr; successful JSON goes to stdout. No partial JSON should be emitted on validation failure.

By default, invalid command-line arguments cause the parser to exit with status 2. ([2][doc-2]) Invalid JSON can raise JSONDecodeError. ([7][doc-7])

## 3. Configuration and secret handling

Precedence: safe defaults → reviewed JSON configuration file → explicit `SREKIT_` environment overrides → CLI overrides. Only documented keys are accepted. The default environment is **staging**. The lab refuses non-dry-run production configuration and rejects `--execute` for maintenance planning.

The configuration contains a **secret reference**, never a secret value. Secret managers, workload identity, rotation, and credential transport belong in separately reviewed adapters. Environment variables are not a secure vault. Do not log raw config, `os.environ`, headers or stack traces containing credentials.

Secret management includes rotation and access control. ([10][doc-10])

## 4. Instrumentation and performance

Use `time.perf_counter()` for monotonic elapsed-time measurement. A `functools.wraps` decorator preserves function metadata. Instrumentation should be opt-in and avoid high-cardinality labels or exposing request payloads. For production systems, send metrics to approved telemetry backends, not stdout when JSON is promised.

The performance counter measures elapsed intervals including sleep. ([11][doc-11])

## 5. Packaging and supply chain

Use `pyproject.toml` with a controlled build backend and a `[project.scripts]` entry point. Build and test an immutable wheel, record its SHA-256 from a trusted build, and install the exact artifact into a clean venv with `--no-index --no-deps`. Hash verification checks integrity against a trusted expected digest; it does not prove publisher identity.

A production release pipeline should add pinned build tools, dependency scans, SBOM/provenance attestations, signatures or trusted publishing, change approval, and a rollback artifact. The lab uses no third-party **runtime** dependencies, but build tooling may need provisioning.

Pip normally isolates build dependencies. ([12][doc-12])

## 6. CI/CD reference workflow

```text
PR review
 → static compile / tests
 → configuration and safety checks
 → wheel build
 → SHA-256 + artifact metadata
 → fresh-venv install
 → CLI smoke tests
 → approved release gate
```

Do not use an unreviewed wheel, dynamically fetch packages on production hosts, or rebuild between staging and production.

GitHub recommends pinning third-party actions to full commit SHAs. ([13][doc-13])

## 7. SRE/DBRE scenarios

- PostgreSQL: evaluate synthetic replication-lag or query-latency samples before adding a read-only metrics adapter.
- Elasticsearch: classify synthetic search latency while avoiding write/index-delete privileges.
- Kafka: assess synthetic consumer-lag and error metrics with a future domain-specific policy.
- Kubernetes: render a dry-run inventory plan, never mutate workloads.
- Snowflake: build a sanitized report from synthetic query-duration data.

Do not mistake a synthetic `healthy` result for a real service health check.

Kafka exposes consumer lag metrics for monitoring. ([14][doc-14]) Additional replicas may increase search throughput depending on available resources. ([15][doc-15])

## 8. Failure-mode and troubleshooting matrix

| Symptom | Root cause | Runbook |
|---|---|---|
| `ModuleNotFoundError` | Wrong venv / package not installed | Check interpreter and install wheel |
| Relative-import error | Running `cli.py` directly | Use `python -m srekit` |
| `nan` or `inf` accepted | Missing finite validation | Reject at schema boundary |
| Duplicate service in report | Missing uniqueness check | Fail entire batch |
| Exit 0 on degraded service | Lost status-to-exit mapping | Assert exit 3 in tests |
| CLI JSON polluted by logs | Debug output to stdout | Send diagnostics to stderr |
| Secret reference printed | Raw configuration serialization | Use sanitized summary |
| Production execution possible | Planner wired to mutating executor | Remove executor; block `--execute` |
| Wheel fails on clean host | Build/import leakage | Fresh-venv install outside checkout |
| Dependency/hash mismatch | Artifact drift or compromised build | Stop promotion; investigate provenance |

## 9. Production operational runbooks

**Preflight:** confirm interpreter, artifact digest, package version, approved config source, staging profile, file schema and read-only identity. Run unit tests before promotion.

**Degraded classification:** capture JSON and exit 3, verify source data and thresholds, correlate with authoritative metrics, and escalate using service SLOs. Do not initiate remediation based solely on synthetic data.

**Configuration failure:** exit 2, stop job, inspect sanitized config and precedence, correct approved inputs, rerun tests, and preserve an audit record.

**Artifact integrity failure:** quarantine the artifact, preserve expected and observed hashes, examine builder provenance and CI logs, and restore a previously approved version.

**Unsafe action request:** exit 4, record blocked operation, require separate reviewed workflow with least privilege and rollback. This lab intentionally provides no executor.

Pinning versions and recording hashes can improve repeatability. ([16][doc-16])

## 10. Capstone lab

[Chapter 030 — Packaged SRE CLI Capstone Lab](labs/030-production-ready-sre-cli-capstone-lab.md) contains complete code for every file, synthetic fixtures, unit tests, build/install commands, failure injection, and a 100-point acceptance assessment.

## 11. 100-point assessment

| Area | Points |
|---|---:|
| Package architecture and clean imports | 15 |
| Strict schema and domain policy | 20 |
| Layered configuration and redaction | 15 |
| CLI contracts, JSON and exit codes | 15 |
| Dry-run safety and blocked execution | 10 |
| Unit tests and failure injection | 15 |
| Wheel install, provenance and runbooks | 10 |
| **Total** | **100** |

Passing target: **85/100**, with **all safety-critical checks mandatory**: no real mutations, no secret leakage, blocked execution, strict input validation and clean installation. Local execution evidence is required; publication alone is not a test pass.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-2]
3. Python 3.12 — [unittest — Unit testing framework][doc-3]
4. Python 3.12 — [\_\_main\_\_ — Top-level code environment][doc-4]
5. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-5]
6. pip — [pip wheel - pip documentation v26.3.1][doc-6]
7. Python 3.12 — [json — JSON encoder and decoder][doc-7]
8. Python 3.12 — [Modules][doc-8]
9. Python Packaging Authority — [src layout vs flat layout - Python Packaging User Guide][doc-9]
10. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-10]
11. Python 3.12 — [time — Time access and conversions][doc-11]
12. pip — [Build System Interface - pip documentation v26.3.1][doc-12]
13. GitHub — [Secure use reference - GitHub Docs][doc-13]
14. Apache Kafka 4.1 — [Monitoring][doc-14]
15. Elastic — [Tune Elasticsearch for search speed][doc-15]
16. pip — [Repeatable Installs - pip documentation v26.3.1][doc-16]

### Additional reading for the chapter and lab

17. Python Packaging Authority — [Entry points specification - Python Packaging User Guide][doc-17]
18. pip — [pip install - pip documentation v26.3.1][doc-18]
19. GitLab — [CI/CD pipelines][doc-19]
20. Python Packaging Authority — [Writing your pyproject.toml - Python Packaging User Guide][doc-20]
21. Python 3.12 — [typing — Support for type hints][doc-21]
22. Python 3.12 — [logging — Logging facility for Python][doc-22]
23. pip — [Secure installs - pip documentation v26.3.1][doc-23]
24. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-24]
25. Snowflake — [QUERY\_HISTORY view][doc-25]
26. Kubernetes — [The Kubernetes API][doc-26]
27. Python 3.12 — [Built-in Exceptions][doc-27]
28. OWASP — [Logging - OWASP Cheat Sheet Series][doc-28]
29. Setuptools — [Package Discovery and Namespace Packages][doc-29]
30. Python 3.12 — [venv — Creation of virtual environments][doc-30]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.python.org/3.12/library/argparse.html
[doc-3]: https://docs.python.org/3.12/library/unittest.html
[doc-4]: https://docs.python.org/3.12/library/__main__.html
[doc-5]: https://docs.python.org/3.12/library/os.html
[doc-6]: https://pip.pypa.io/en/stable/cli/pip_wheel/
[doc-7]: https://docs.python.org/3.12/library/json.html
[doc-8]: https://docs.python.org/3.12/tutorial/modules.html
[doc-9]: https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/
[doc-10]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-11]: https://docs.python.org/3.12/library/time.html
[doc-12]: https://pip.pypa.io/en/stable/reference/build-system/
[doc-13]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-14]: https://kafka.apache.org/41/operations/monitoring/
[doc-15]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-16]: https://pip.pypa.io/en/stable/topics/repeatable-installs/
[doc-17]: https://packaging.python.org/en/latest/specifications/entry-points/
[doc-18]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-19]: https://docs.gitlab.com/ci/pipelines/
[doc-20]: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/
[doc-21]: https://docs.python.org/3.12/library/typing.html
[doc-22]: https://docs.python.org/3.12/library/logging.html
[doc-23]: https://pip.pypa.io/en/stable/topics/secure-installs/
[doc-24]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-25]: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
[doc-26]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-27]: https://docs.python.org/3.12/library/exceptions.html
[doc-28]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-29]: https://setuptools.pypa.io/en/latest/userguide/package_discovery.html
[doc-30]: https://docs.python.org/3.12/library/venv.html

---

[Previous · 029](029-python-cli-design-argparse-operational-user-experience.md) · [Part 3 directory](../README.md#part-3) · [Next · 031](../04-object-oriented-programming/031-python-classes-objects-encapsulation.md)
