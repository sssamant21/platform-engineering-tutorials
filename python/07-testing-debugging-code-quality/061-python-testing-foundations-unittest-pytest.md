# Chapter 061 — Python Testing Foundations with unittest and pytest

## Test a boundary

```python
import unittest
case = unittest.TestCase()
case.assertEqual("".split(), [])
print("passed")
```

Expected output is `passed`.

Make the expectation fail. Move the assertion into a test method.

TestCase.assertEqual checks two values for equality. ([1][doc-1])

## Does the exact target count?

A reader finishes two books and their goal is two. Write the expected answer before looking at the comparison.

Save this block as `test_example.py`.

```python
import unittest

def reached(count, target):
    return count >= target

class GoalTests(unittest.TestCase):
    def test_exact_target(self):
        self.assertTrue(reached(2, 2))

if __name__ == "__main__":
    unittest.main()
```

Run `python test_example.py`. Look for one test and `OK`. Change `>=` to `>` and read the failure. The equality case distinguishes these two rules. Restore the original comparison before moving on.

A unittest.TestCase groups test methods and their setup and cleanup. ([1][doc-1])

[Reference for this lesson](https://docs.python.org/3.12/library/unittest.html) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/062-python-mocking-test-doubles-dependency-injection.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+ | 6–8 hours**

## Learning objectives
Design testable SRE/DBRE code; write assertions; distinguish unit, integration, contract and acceptance tests; use `unittest.TestCase`, pytest functions, fixtures and parameterization; isolate external dependencies with mocks; measure coverage and build safe CI quality gates.

## 1. Test pyramid for operational automation
**Unit tests** validate pure functions, thresholds, parsing and edge cases without live infrastructure. **Integration tests** validate adapters, serialization and persistence in isolated environments. **Contract tests** validate producer/consumer schemas and error handling. **Acceptance tests** exercise rollback, idempotency, safety and incident recovery. Never run destructive infrastructure tests against production by default.

## 2. Assertions and boundary testing

Save `telemetry_tests_lab.py` from the linked lab beside each of these examples.
```python
from telemetry_tests_lab import Sample, classify

assert classify(Sample("pg", "postgresql", 30)).severity == "warning"
```
An assertion is appropriate for test code, not for validating untrusted production input: `python -O` can remove `assert` statements. Production validation should raise explicit exceptions. Test exact boundaries (29.99, 30, 119.99, 120), malformed data, duplicates, empty input and resource caps.

## 3. unittest
`unittest` ships with Python. It supports `TestCase`, `assertEqual`, `assertRaises`, `setUp`, `tearDown`, `subTest`, test discovery and `unittest.mock`.

```python
import unittest
from telemetry_tests_lab import Sample, classify

class TestThreshold(unittest.TestCase):
    def test_warning(self):
        self.assertEqual(classify(Sample("pg","postgresql",30)).severity, "warning")

if __name__ == "__main__":
    unittest.main()
```

Run `python -m unittest discover -v -p 'test_unittest_*.py'` from the lab directory. A `subTest` reports multiple cases in one test method but is not the same as pytest parameterization.

Test discovery loads tests from importable modules. ([1][doc-1])

## 4. pytest
pytest uses simple test functions and plain `assert` with assertion introspection. Install and pin it in your project's development dependencies. Run `python -m pytest -q`. pytest can collect `unittest.TestCase` suites alongside pytest functions.

pytest can collect unittest.TestCase tests. ([2][doc-2])

## 5. Fixtures and dependency isolation
A pytest fixture is a reusable setup function decorated with `@pytest.fixture`; scope can be function, class, module, package or session. Prefer function scope for mutable test data. For cleanup, use `yield` fixtures so teardown runs even when a test fails. Use `tmp_path` for isolated files and `monkeypatch` for temporary environment changes.

If setup raises before `yield`, pytest skips the code after that yield. Protect each acquired resource immediately with a context manager or a registered finalizer. A successfully yielded fixture still gets its teardown when the test fails.

The tmp_path fixture supplies a temporary directory for each test. ([3][doc-3]) A yield fixture can run teardown code after the test. ([4][doc-4])

pytest restores changes made through monkeypatch after the test or fixture. ([5][doc-5])

## 6. Parameterization
`@pytest.mark.parametrize` expands input/output tables into separate test cases. It is ideal for threshold boundaries, invalid schemas, OS variations and configuration matrices. Keep case IDs descriptive in larger suites.

Parametrization runs one test with multiple input sets. ([6][doc-6])

## 7. Mocking
Use `unittest.mock.Mock`, `AsyncMock`, `patch` or pytest's `monkeypatch` to replace network clients, clocks, randomness and error paths. **Patch where the dependency is looked up**, not where it was originally defined. Assert both outcomes and interactions (for example, `assert_called_once_with`). Over-mocking implementation details makes tests brittle; prefer dependency injection for operational adapters.

Mock objects can stand in for dependencies in tests. ([7][doc-7])

## 8. Coverage
Coverage answers which code ran, not whether the tests are meaningful. With optional `pytest-cov`:
```bash
python -m pip install pytest pytest-cov
python -m pytest -q --cov=telemetry_tests_lab --cov-branch --cov-report=term-missing
```
Aim for high coverage of safety-critical branches and failure paths. Avoid inventing a passing percentage without execution. Combine coverage with mutation testing, boundary cases and incident simulations.

Branch coverage checks possible execution paths between lines. ([8][doc-8]) pytest-cov accepts coverage options on the pytest command line. ([9][doc-9])

pip install can read a requirements file. ([10][doc-10])

## 9. CI quality gates
Recommended stages: compile and lint, deterministic unit tests, pytest tests, branch coverage, dependency vulnerability scanning, isolated integration tests, manual approval for any production-impacting actions. Pin dependencies and isolate secrets. Treat flaky tests as defects, not as candidates for unconditional retries.

## 10. SRE/DBRE lab architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka telemetry
  -> Reader dependency injection
  -> strict schema validation
  -> deterministic alert classifier
  -> sanitized JSON summary
  -> unittest + pytest + mocks + parameterized boundaries
  -> optional coverage reporting
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

All values and thresholds are synthetic. No real database, cluster or broker connections.

Kafka exposes consumer lag metrics for monitoring. ([11][doc-11]) PostgreSQL reports backend state and waits through pg_stat_activity. ([12][doc-12])

Additional replicas may increase search throughput depending on available resources. ([13][doc-13])

## 11. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| Tests not discovered | Naming or working directory | Use `test_*.py` and explicit discovery |
| ImportError | Wrong interpreter or path | Run from project root with python -m |
| Mock not applied | Wrong patch target | Patch lookup site |
| Flaky tests | Shared state, clock, sleeps | Isolate fixtures, fake clock |
| Coverage low | Uncovered error branches | Add negative and boundary cases |
| CI differs from local | Python/dependency drift | Pin versions and environment |
| Secrets in test output | Unsafe fixture/logging | Synthetic credentials and redaction |

## 12. Production runbooks
**CI regression:** identify first failing commit, reproduce in pinned environment, quarantine unsafe deployment and roll back changes.

**Flaky test incident:** capture failure seeds and environment, remove timing dependencies and repair isolation before restoring gate.

**Mock drift:** compare adapter contract with production API, add contract tests and update fake behavior.

**Coverage regression:** inspect missed branches, prioritize safety-critical validation and failure handling, and enforce reviewed thresholds.

**Rollback:** restore known-good tests and code, rerun all gates and document exceptions with approval.

## 13. Hands-on lab
[Chapter 061 — Testing Foundations SRE/DBRE Lab](labs/061-testing-foundations-unittest-pytest-sre-dbre-lab.md) provides complete source, unittest and pytest suites, fixtures, parameterization, mocks, coverage commands, incident simulations and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [unittest — Unit testing framework][doc-1]
2. pytest — [How to use unittest-based tests with pytest][doc-2]
3. pytest — [How to use temporary directories and files in tests][doc-3]
4. pytest — [How to use fixtures][doc-4]
5. pytest — [How to monkeypatch/mock modules and environments][doc-5]
6. pytest — [How to parametrize fixtures and test functions][doc-6]
7. Python 3.12 — [unittest.mock — mock object library][doc-7]
8. Coverage.py — [Branch coverage measurement][doc-8]
9. pytest-cov — [Configuration - pytest-cov 7.1.0 documentation][doc-9]
10. pip — [pip install - pip documentation v26.3.1][doc-10]
11. Apache Kafka 4.1 — [Monitoring][doc-11]
12. PostgreSQL current — [The Cumulative Statistics System][doc-12]
13. Elastic — [Tune Elasticsearch for search speed][doc-13]

### Additional reading for the chapter and lab

14. Python 3.12 — [Built-in Types][doc-14]
15. Testcontainers for Python — [testcontainers-python][doc-15]
16. Python 3.12 — [Simple statements][doc-16]
17. pytest — [How to write and report assertions in tests][doc-17]
18. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-18]
19. GitHub — [Secure use reference - GitHub Docs][doc-19]
20. Python 3.12 — [json — JSON encoder and decoder][doc-20]
21. pytest — [How to invoke pytest][doc-21]
22. Python 3.12 — [math — Mathematical functions][doc-22]
23. Python 3.12 — [re — Regular expression operations][doc-23]

[doc-1]: https://docs.python.org/3.12/library/unittest.html
[doc-2]: https://docs.pytest.org/en/stable/how-to/unittest.html
[doc-3]: https://docs.pytest.org/en/stable/how-to/tmp_path.html
[doc-4]: https://docs.pytest.org/en/stable/how-to/fixtures.html
[doc-5]: https://docs.pytest.org/en/stable/how-to/monkeypatch.html
[doc-6]: https://docs.pytest.org/en/stable/how-to/parametrize.html
[doc-7]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-8]: https://coverage.readthedocs.io/en/latest/branch.html
[doc-9]: https://pytest-cov.readthedocs.io/en/latest/config.html
[doc-10]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-11]: https://kafka.apache.org/41/operations/monitoring/
[doc-12]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-13]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-14]: https://docs.python.org/3.12/library/stdtypes.html
[doc-15]: https://testcontainers-python.readthedocs.io/en/latest/
[doc-16]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-17]: https://docs.pytest.org/en/stable/how-to/assert.html
[doc-18]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-19]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-20]: https://docs.python.org/3.12/library/json.html
[doc-21]: https://docs.pytest.org/en/stable/how-to/usage.html
[doc-22]: https://docs.python.org/3.12/library/math.html
[doc-23]: https://docs.python.org/3.12/library/re.html

---

[Previous · 060](../06-advanced-python-typing-concurrency/060-advanced-python-concurrency-capstone.md) · [Part 7 directory](../README.md#part-7) · [Next · 062](062-python-mocking-test-doubles-dependency-injection.md)
