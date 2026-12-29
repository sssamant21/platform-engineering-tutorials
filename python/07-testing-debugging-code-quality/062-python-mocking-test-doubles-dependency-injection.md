# Chapter 062 — Python Mocking, Test Doubles and Dependency Injection

## Replace an external call

```python
from unittest.mock import Mock
lookup = Mock(return_value="available")
print(lookup("Atlas"))
lookup.assert_called_once_with("Atlas")
```

Expected output is `available`.

Change the expected title to see a call assertion fail.

A mock can supply a fixed return value. ([1][doc-1])

## Check whether a message would be sent

Pass in a function so the test can record a call without delivering a real message.

Save this block as `test_example.py`. Run `python -m pytest -q test_example.py` after the [one-time setup](reading-goal/README.md).

```python
from unittest.mock import Mock

def celebrate(count, notify):
    if count >= 2:
        notify("Goal reached")

def test_celebration():
    notify = Mock()
    celebrate(1, notify)
    notify.assert_not_called()
    celebrate(2, notify)
    notify.assert_called_once_with("Goal reached")
```

The same mock remembers both steps. Add another call with two books and predict why the last assertion fails. This checks how the function uses its collaborator. A real delivery service would need its own integration test.

[Reference for this lesson](https://docs.python.org/3.12/library/unittest.mock.html) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/063-python-test-fixtures-parameterization-coverage-engineering.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+ | 6–8 hours**

## Objectives
Design testable SRE/DBRE adapters; distinguish stubs, fakes, spies and mocks; use `unittest.mock.Mock`, `MagicMock`, `AsyncMock`, `patch` and `side_effect`; inject clients and clocks; simulate transient failures without sleeping; and validate safe retry/deadline policies.

## 1. Why operational automation needs test doubles
Real PostgreSQL, Elasticsearch and Kafka connections make unit tests slow, fragile and potentially destructive. Dependency injection lets tests replace network clients, clocks and retry policies with deterministic objects. A mock verifies interactions; a stub returns configured values; a fake implements lightweight working behavior; a spy records calls. The distinction is conceptual rather than enforced by Python types.

Mock objects can stand in for dependencies in tests. ([1][doc-1]) PostgreSQL reports backend state and waits through pg_stat_activity. ([2][doc-2])

## 2. Dependency inversion and Protocol
```python
from typing import Protocol
class Client(Protocol):
    async def read(self, engine: str, service: str) -> dict[str, object]: ...
```
Pass `Client` and `Clock` as arguments instead of constructing live SDK clients inside business logic. The lab uses structural Protocol typing, an in-memory `FakeClient`, and a `FakeClock`. Python type hints do not validate runtime inputs.

A protocol can describe a structural interface. ([3][doc-3])

## 3. Mock and MagicMock
`Mock` records call arguments and can supply `return_value`, `side_effect` and `spec`. Use `spec_set` or `autospec` where practical to catch invalid attribute access. `MagicMock` supplies magic methods, such as `__enter__` and `__exit__`, for testing context managers. Do not use a mock as a substitute for real integration contract testing.

A spec limits attribute lookup. A spec set also limits assignment. Use `create_autospec` to check call signatures. When an async mock is called, a coroutine is created. The await assertion checks that the caller actually awaited it.

A mock spec limits which attributes the mock exposes. ([1][doc-1])

## 4. AsyncMock
Async methods require await-aware doubles:
```python
import asyncio
from unittest.mock import AsyncMock

async def main():
    read = AsyncMock(return_value={"value": 45})
    result = await read("postgresql", "pg-replica")
    read.assert_awaited_once_with("postgresql", "pg-replica")
    assert result["value"] == 45

asyncio.run(main())
```
A plain `Mock` is not a reliable substitute for an awaited coroutine. Inspect `await_count`, `await_args_list` and `assert_awaited_once_with` for asynchronous interactions.

## 5. patch and lookup sites
Patch **where the name is looked up**, not where it was originally declared. For example, if `my_module` imports `from clock import monotonic`, patch `my_module.monotonic`. Use context-manager or decorator scope so patches are restored even when assertions fail. Avoid global patches leaking into other tests.

Patch the name where the code under test looks it up. ([1][doc-1])

## 6. side_effect and failure injection
`side_effect` can raise an exception, call a function or return a sequence of outcomes. The lab scripts a transient failure followed by success to verify retry counts. For async clients, use `AsyncMock(side_effect=[TransientReadError(...), reading])`. Never retry permanent validation errors or uncertain non-idempotent writes.

A mock can use successive side effects to return values or raise exceptions. ([1][doc-1])

## 7. Fake clocks and deadlines
Wall-clock sleeps make tests slow and flaky. Inject a monotonic clock and a sleep abstraction; a fake advances simulated time immediately. This is useful for deterministic backoff assertions. **Important limitation:** fake time cannot interrupt a hung awaited network operation. Production code still needs real I/O timeouts, cooperative cancellation and an overall deadline enforced by the runtime or driver.

A monotonic clock cannot go backwards. ([4][doc-4]) Awaiting asyncio.sleep suspends the current task so other tasks can run. ([5][doc-5])

## 8. Retry and testability contracts
The lab uses at most five attempts, exponential backoff, strict schema validation, source identity checks and a synthetic deadline. Backoff is capped by validated input but does not include jitter, which real distributed clients should use. No production network I/O is performed.

## 9. Architecture
```text
test runner
   |---- Mock / MagicMock / AsyncMock / patch
   |---- FakeClock (monotonic + sleep)
   |---- FakeClient (stateful scripted responses)
   v
fetch_with_retry(Client, Clock)
   -> schema and source identity validation
   -> bounded retry / deadline checks
   -> deterministic SRE/DBRE alert classifier
   -> sanitized JSON report
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

These thresholds and telemetry readings are synthetic training data.

Kafka exposes consumer lag metrics for monitoring. ([6][doc-6]) Additional replicas may increase search throughput depending on available resources. ([7][doc-7])

## 10. Troubleshooting
| Symptom | Cause | Remedy |
|---|---|---|
| Patch has no effect | Wrong lookup target | Patch importing module's symbol |
| Mock unexpectedly accepts typo | No spec/autospec | Use spec_set or autospec |
| Async test fails on await | Mock instead of AsyncMock | Use await-aware double |
| Retry test takes seconds | Real clock and sleep | Inject fake monotonic clock |
| Flaky test order | Shared fake state | New fixture per test |
| False green test | Mock behavior differs from SDK | Add isolated contract tests |
| Deadline not enforced | Fake time only | Add real driver/async timeout |
| Credentials in logs | Unsanitized mock exception | Redact errors and fixtures |

An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([5][doc-5])

## 11. Production runbooks
**Mock drift:** compare fake responses with provider schemas in isolated contract tests, update fake and rerun safety checks.

**Retry incident:** inspect attempts and error taxonomy, stop unsafe retries, enforce rate limits and total deadlines.

**Clock-dependent flakes:** replace sleeps with fake monotonic time and deterministic scheduling.

**Credential leak:** remove unsafe fixture/logging, rotate exposed credentials if real, and add redaction tests.

**Rollback:** restore prior client adapter and test double, rerun deterministic and integration gates, then resume deployments.

## 12. Lab
[Chapter 062 — Mocking and Dependency Injection SRE/DBRE Lab](labs/062-mocking-test-doubles-dependency-injection-sre-dbre-lab.md) provides complete executable code, automated tests, fake clocks, fake clients, interaction assertions, failure simulations and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [unittest.mock — mock object library][doc-1]
2. PostgreSQL current — [The Cumulative Statistics System][doc-2]
3. Python 3.12 — [typing — Support for type hints][doc-3]
4. Python 3.12 — [time — Time access and conversions][doc-4]
5. Python 3.12 — [Coroutines and Tasks][doc-5]
6. Apache Kafka 4.1 — [Monitoring][doc-6]
7. Elastic — [Tune Elasticsearch for search speed][doc-7]

### Additional reading for the chapter and lab

8. pytest — [How to invoke pytest][doc-8]
9. Python 3.12 — [unittest — Unit testing framework][doc-9]
10. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-10]

[doc-1]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-2]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-3]: https://docs.python.org/3.12/library/typing.html
[doc-4]: https://docs.python.org/3.12/library/time.html
[doc-5]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-6]: https://kafka.apache.org/41/operations/monitoring/
[doc-7]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-8]: https://docs.pytest.org/en/stable/how-to/usage.html
[doc-9]: https://docs.python.org/3.12/library/unittest.html
[doc-10]: https://docs.python.org/3.12/library/argparse.html

---

[Previous · 061](061-python-testing-foundations-unittest-pytest.md) · [Part 7 directory](../README.md#part-7) · [Next · 063](063-python-test-fixtures-parameterization-coverage-engineering.md)
