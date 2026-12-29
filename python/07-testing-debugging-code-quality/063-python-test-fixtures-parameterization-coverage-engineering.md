# Chapter 063 — Python Test Fixtures, Parameterization and Coverage Engineering

## Check multiple inputs

```python
cases = [(" a ", "a"), ("", ""), ("b", "b")]
for raw, expected in cases:
    assert raw.strip() == expected
print(len(cases))
```

Expected output is `3`.

Add a tab-only string and give the case a descriptive name. ([1][doc-1], [2][doc-2])

## Give each test a fresh list

A fixture is a function that supplies a test with data or resources. pytest matches the parameter name `books` to the fixture below. ([3][doc-3], [4][doc-4])

Save this block as `test_example.py`. Run `python -m pytest -q test_example.py` after the [one-time setup](reading-goal/README.md).

```python
import pytest

@pytest.fixture
def books():
    return ["Atlas"]

@pytest.mark.parametrize("extra, expected", [([], False), (["Poems"], True)])
def test_goal(books, extra, expected):
    books.extend(extra)
    assert (len(books) >= 2) is expected
```

Expect two passes. Each case starts with a new list because the default fixture scope is one test invocation. Add a third case for three books. Run the project’s coverage command to see which decisions your tests exercise.

[Reference for this lesson](https://docs.pytest.org/en/stable/how-to/parametrize.html) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/064-python-property-based-testing-hypothesis.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+ | 6–8 hours**

## Learning objectives
Engineer isolated pytest fixtures, choose fixture scopes, use yield-based teardown, temporary paths, monkeypatching and parameterization, measure line and branch coverage with coverage.py/pytest-cov, and enforce meaningful quality gates for SRE/DBRE automation.

## 1. Fixture lifecycle and scope
A pytest fixture is a dependency injected into tests by name. The supported scopes are function, class, module, package and session. **Function** scope is the safest default for mutable state. Module and session scope can reduce setup cost but risk cross-test pollution. Shared scoped fixtures should return immutable data or defensive copies. ([3][doc-3])

```python
import pytest

@pytest.fixture
def sample():
    return {"value": 45}

def test_sample(sample):
    assert sample["value"] == 45
```

## 2. Yield fixtures and cleanup
`yield` fixtures run setup before yielding and teardown afterward, including after test failures. Prefer `try/finally` inside complex fixtures and register cleanup immediately after acquiring each resource. Teardown code **after** a yield will not execute if setup fails before reaching the yield. For database integration tests, create disposable resources and explicitly roll back or delete them. ([3][doc-3], [5][doc-5])

## 3. tmp_path and filesystem safety
`tmp_path` supplies a unique `pathlib.Path` for each test. Use it instead of fixed shared filenames, which can cause parallel CI collisions and accidental deletion. Never direct test cleanup at production paths. The lab reads bounded local JSON fixtures and rejects malformed/nonfinite data.

Sources [6][doc-6], [7][doc-7]

## 4. monkeypatch
The built-in `monkeypatch` fixture temporarily changes environment variables, module attributes, dictionaries and current directories, restoring state at teardown. Patch the dependency's lookup site. Avoid patching global builtins or pytest internals, which can destabilize the runner. ([8][doc-8])

## 5. Parameterization
`@pytest.mark.parametrize` expands boundary tables into separate test cases. Cover healthy/warning/critical boundaries for PostgreSQL replication lag, Elasticsearch search latency and Kafka consumer lag. Test invalid units, booleans, NaN, Infinity, negative numbers, duplicates and oversized inputs. Prefer descriptive `ids` for large matrices. ([4][doc-4])

pytest passes parameter objects without copying them. Here `books.extend(extra)` mutates the fresh fixture list. Mutating `extra` itself could affect another case that reused that object.

## 6. coverage.py and pytest-cov
`coverage.py` instruments executed lines and branches. Branch measurement compares observed line-to-line transitions with possible destinations. Exercising both exits from each decision need not exercise every combination of decisions. The combined percentage includes executable statements and possible branch destinations. ([9][doc-9])

```bash
python -m pip install pytest pytest-cov 'coverage>=7.2'
python -m pytest -q --cov=telemetry_quality --cov-branch --cov-report=term-missing --cov-report=xml --cov-fail-under=90
python -m coverage report -m
```

`--cov-fail-under=90` enforces an overall percentage threshold for the measured scope; it does **not** prove that every safety-critical branch was exercised. Avoid claiming a passing coverage score without executing the suite. ([10][doc-10])

Product documentation [11][doc-11]

## 7. Coverage configuration
A small optional `.coveragerc` file:
```ini
[run]
branch = True
source = telemetry_quality

[report]
show_missing = True
fail_under = 90
exclude_also =
    if __name__ == .__main__.:
```

Do not exclude complex validation or exception branches just to raise coverage. Document intentional exclusions and review them in code review.

Sources [12][doc-12], [10][doc-10]

## 8. Test engineering and CI
Recommended gates: syntax, formatting/linting, pytest collection, deterministic unit tests, branch coverage, isolated integration tests, dependency scanning and manual approval for production-affecting actions. Pin development dependencies and keep test fixtures synthetic. Coverage should be measured in the same interpreter/environment used by CI. A low or flaky result blocks promotion; do not rerun until green without root-cause analysis.

Sources [13][doc-13], [14][doc-14]

## 9. SRE/DBRE architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka JSON fixtures
       -> tmp_path and monkeypatch isolation
       -> strict validation and alert classification
       -> parameterized pytest safety cases
       -> coverage.py branch measurement
       -> CI quality threshold and sanitized report
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

All thresholds are synthetic, not production SLO recommendations.

Sources [15][doc-15], [3][doc-3] · Product documentation [16][doc-16], [17][doc-17], [18][doc-18]

## 10. Troubleshooting
| Symptom | Likely cause | Recovery |
|---|---|---|
| Fixture not found | Incorrect conftest scope | Inspect fixture discovery and imports |
| Test order dependence | Shared mutable scoped fixture | Use function scope or copy data |
| Teardown leak | Setup fails before yield | Register cleanup immediately |
| tmp_path test fails | File not created or wrong encoding | Verify path and UTF-8 |
| monkeypatch ineffective | Wrong lookup target | Patch module reference |
| Branch coverage low | Missing negative paths | Add rejected-input and boundary cases |
| CI coverage differs | Different test selection or interpreter | Pin versions and coverage configuration |
| Coverage gate fails | Threshold unmet | Add meaningful tests; review omissions |

Sources [3][doc-3], [9][doc-9]

## 11. Production runbooks
**Coverage regression:** identify missing branches and changed code, prioritize safety-critical paths, block unsafe deployment and add tests.

**Flaky fixture incident:** reproduce with random test order, isolate state and resources, remove shared filesystem paths.

**Unsafe cleanup:** stop test execution, inspect paths and permissions, restore affected data from verified backups if necessary, and replace cleanup with tmp_path isolation.

**CI environment drift:** compare Python, pytest and coverage versions, lock dependencies and rerun in a clean environment. ([8][doc-8])

**Rollback:** restore known-good code and tests, rerun quality gates, record approval and monitor deployment.

Sources [12][doc-12]

## 12. Hands-on lab
[Chapter 063 — Fixtures, Parameterization and Coverage SRE/DBRE Lab](labs/063-fixtures-parameterization-coverage-sre-dbre-lab.md) provides complete Python code, pytest tests, coverage commands, CI workflow, incident simulations and a 100-point assessment.

Sources [10][doc-10], [3][doc-3]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Simple statements][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. pytest — [How to use fixtures][doc-3]
4. pytest — [How to parametrize fixtures and test functions][doc-4]
5. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-5]
6. pytest — [How to use temporary directories and files in tests][doc-6]
7. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-7]
8. pytest — [How to monkeypatch/mock modules and environments][doc-8]
9. Coverage.py — [Branch coverage measurement][doc-9]
10. pytest-cov — [Configuration - pytest-cov 7.1.0 documentation][doc-10]
11. pip — [pip install - pip documentation v26.3.1][doc-11]
12. Coverage.py — [Configuration reference][doc-12]
13. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-13]
14. GitHub — [Secure use reference - GitHub Docs][doc-14]
15. Python 3.12 — [json — JSON encoder and decoder][doc-15]
16. Elastic — [Tune Elasticsearch for search speed][doc-16]
17. PostgreSQL current — [The Cumulative Statistics System][doc-17]
18. Apache Kafka 4.1 — [Monitoring][doc-18]

### Additional reading for the chapter and lab

19. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-19]
20. Python 3.12 — [math — Mathematical functions][doc-20]
21. pytest — [How to capture stdout/stderr output][doc-21]
22. pip — [Secure installs - pip documentation v26.3.1][doc-22]
23. Python 3.12 — [venv — Creation of virtual environments][doc-23]
24. pytest — [How to invoke pytest][doc-24]

[doc-1]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.pytest.org/en/stable/how-to/fixtures.html
[doc-4]: https://docs.pytest.org/en/stable/how-to/parametrize.html
[doc-5]: https://docs.python.org/3.12/library/contextlib.html
[doc-6]: https://docs.pytest.org/en/stable/how-to/tmp_path.html
[doc-7]: https://docs.python.org/3.12/library/pathlib.html
[doc-8]: https://docs.pytest.org/en/stable/how-to/monkeypatch.html
[doc-9]: https://coverage.readthedocs.io/en/latest/branch.html
[doc-10]: https://pytest-cov.readthedocs.io/en/latest/config.html
[doc-11]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-12]: https://coverage.readthedocs.io/en/latest/config.html
[doc-13]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-14]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-15]: https://docs.python.org/3.12/library/json.html
[doc-16]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-17]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-18]: https://kafka.apache.org/41/operations/monitoring/
[doc-19]: https://docs.python.org/3.12/library/argparse.html
[doc-20]: https://docs.python.org/3.12/library/math.html
[doc-21]: https://docs.pytest.org/en/stable/how-to/capture-stdout-stderr.html
[doc-22]: https://pip.pypa.io/en/stable/topics/secure-installs/
[doc-23]: https://docs.python.org/3.12/library/venv.html
[doc-24]: https://docs.pytest.org/en/stable/how-to/usage.html

---

[Previous · 062](062-python-mocking-test-doubles-dependency-injection.md) · [Part 7 directory](../README.md#part-7) · [Next · 064](064-python-property-based-testing-hypothesis.md)
