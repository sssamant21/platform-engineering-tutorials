# Chapter 043 — Python Exceptions, Custom Errors and Resilient Failure Handling

## Handle an invalid count

```python
try:
    count = int("many")
except ValueError:
    print("Enter a whole number")
```

Expected output is `Enter a whole number`.

Catch the specific conversion error. Add an else branch for success. ([1][doc-1])

## Explain a bad date

Give the reader a record number while keeping the original exception available for debugging.

```python
from datetime import date

class LoanError(ValueError):
    pass

def read_due(text, number):
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise LoanError(f"Check the date in record {number}") from exc

try:
    print(read_due("2023-02-29", 2))
except LoanError as error:
    print(error)
```

Expected output

```text
Check the date in record 2
```

The inner function adds context. Its caller decides how to display the error. Change 2023 to 2024 and the date prints successfully. ([2][doc-2])

[Python reference · exceptions](https://docs.python.org/3.12/library/exceptions.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/044-python-logging-structured-logs-operational-observability.md)

Sources [3][doc-3]

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+ | 4–5 hours**

## Learning objectives

Design explicit exception hierarchies, preserve root causes with exception chaining, classify retryable and permanent failures, enforce retry budgets and deadlines, apply exponential backoff, avoid unsafe retries, and implement deterministic SRE/DBRE resilience tests.

## 1. Exception hierarchy and semantics

Python exceptions derive from `BaseException`; application failures normally derive from `Exception`. Do not broadly catch `BaseException`, which includes process termination and interrupts. Catch only exceptions you can meaningfully handle. Keep error messages sanitized: never embed passwords, access tokens, patient information, or raw connection strings. ([1][doc-1])

```python
class OperationalError(Exception):
    pass

class TransientError(OperationalError):
    pass

class PermanentError(OperationalError):
    pass

class DeadlineExceeded(OperationalError):
    pass
```

An explicit hierarchy supports stable classification and actionable runbooks. Preserve machine-readable fields (service, category, attempts) separately from the human-readable message.

Sources [4][doc-4]

## 2. try, except, else, finally

`except` handles matching exceptions raised in the `try` suite. `else` runs only if control reaches the end of that suite without an exception, `return`, `break` or `continue`. An exception raised inside `else` bypasses the preceding handlers. `finally` runs when control leaves the statement, including during a return. Prefer `with` for resource ownership. A `return` inside `finally` can accidentally suppress an exception—avoid it. ([5][doc-5])

## 3. Exception chaining

```python
class OperationalError(Exception):
    pass

def parse_config(text):
    try:
        return int(text)
    except ValueError as exc:
        raise OperationalError("invalid operational configuration") from exc

try:
    parse_config("many")
except OperationalError as error:
    print(error)
```

Chaining preserves the original traceback for diagnostics. The public error should avoid exposing raw sensitive inputs. Use `raise` (not `raise exc`) when re-raising an unchanged exception. ([3][doc-3], [6][doc-6])

## 4. Error taxonomy

| Category | Examples | Retry? |
|---|---|---|
| Transient | Short-lived service overload, retryable connection reset | Bounded and conditional |
| Permanent | Invalid schema, unauthorized, bad configuration | No |
| Timeout | Request exceeded a deadline | Depends on idempotency and remaining budget |
| Exhausted | Attempts consumed | No further automatic retries |

HTTP 429/503 and throttling may be retryable if the API contract permits. A timeout does not prove a write failed; it may have completed remotely.

Sources [1][doc-1], [7][doc-7], [8][doc-8]

## 5. Exponential backoff and budgets

For retry number `n`, bounded exponential backoff is `min(max_delay, base_delay × 2^(n-1))`. Production systems should add randomized jitter, respect `Retry-After`, limit concurrency, and enforce **one overall deadline**. A retry count alone is not a time budget. ([9][doc-9])

The lab uses a **virtual clock** and deterministic backoff to make tests reproducible; it is not a real wall-clock timeout or cancellation mechanism.

The initial call is attempt 1. With three attempts, the default policy can schedule at most two waits, 0.1 and 0.2 seconds. A delay that would reach the deadline exactly is rejected. The simulated clock advances only during those waits. The report records a failed outcome when retries run out, while the CLI still exits successfully for a valid batch.

Sources [7][doc-7]

## 6. Idempotency and safe retry design

Retries of reads are often safer than retries of writes, but even reads can overload dependencies. For mutation operations, use a server-supported idempotency key, transaction semantics or a reconciliation strategy. Do not retry index deletion, backups, failovers, schema changes, or Kubernetes mutations without explicit approval and documented safety guarantees. ([7][doc-7])

Product documentation [10][doc-10]

## 7. Architecture

```text
synthetic scenario JSON
        |
 schema/allowlist validation
        |
   SyntheticProbe
        |
  RetryPolicy + VirtualClock
        |
  classified Outcome
        |
 deterministic JSON report
```

The lab simulates PostgreSQL replication checks, Elasticsearch search checks, Kafka consumer checks, and Redis cache checks. It makes no network calls or infrastructure changes.

Sources [6][doc-6], [9][doc-9] · Product documentation [11][doc-11], [12][doc-12], [13][doc-13], [14][doc-14]

## 8. Failure handling pitfalls

- Swallowing exceptions makes incidents appear healthy.
- Retrying validation failures wastes time and can amplify outages.
- Unbounded retries can cause cascading failure and retry storms.
- Treating all timeouts as safe-to-retry can duplicate writes.
- Logging entire exception objects can expose secrets.
- A virtual-clock deadline does not stop a blocked production network call.
- Shared retry budgets should be enforced across nested calls; avoid multiplicative retries.
- Circuit breakers and bulkheads can complement—but not replace—timeouts and bounded retries.

Sources [1][doc-1], [6][doc-6]

## 9. Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| Retry storm | Unbounded or nested retries | Set attempt/time budgets, jitter, load shedding |
| Authentication errors retried | Incorrect classification | Mark permanent |
| Deadline exceeded | Slow dependency or backoff | Inspect latency, remaining budget |
| Duplicate writes | Non-idempotent retry | Stop writes, reconcile state, use idempotency keys |
| Root cause missing | Exception replaced without chaining | Use `raise ... from exc` |
| Error marked healthy | Broad catch and default success | Fail closed |
| Backoff tests flaky | Real sleeping | Inject virtual clock |
| Secrets in error logs | Unsanitized exception text | Redact and allowlist fields |

Sources [6][doc-6]

## 10. Production runbooks

**Transient dependency incident:** establish impact and SLOs, check saturation and throttling, cap retry rate, verify jitter and deadlines, disable aggressive retries if they amplify load.

**Permanent error incident:** stop retries, verify schema/permissions/configuration, preserve sanitized evidence, repair through approved change and validate before replay.

**Timeout incident:** determine whether the operation may have completed remotely; reconcile state before retrying mutations, check end-to-end deadline and upstream/downstream timeout alignment.

**Retry exhaustion:** surface degraded status, preserve attempts and failure category, escalate through on-call policy; do not hide failures.

**Deployment rollback:** use a synthetic replay fixture, confirm retry budgets and nonretryable cases, deploy behind controlled rollout, revert on elevated error rate or latency.

Sources [1][doc-1], [7][doc-7]

## 11. Hands-on lab

[Chapter 043 — Resilient SRE/DBRE Probe and Retry Lab](labs/043-resilient-sre-dbre-probe-retry-lab.md) includes a complete offline Python implementation, virtual clock, JSON CLI, **46 automated tests**, failure injection and runbooks. All 46 tests were executed successfully in the authoring Linux sandbox.

Sources [15][doc-15]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Built-in Exceptions][doc-1]
2. Python 3.12 — [datetime — Basic date and time types][doc-2]
3. Python 3.12 — [Simple statements][doc-3]
4. Python 3.12 — [enum — Support for enumerations][doc-4]
5. Python 3.12 — [Compound statements][doc-5]
6. Python 3.12 — [Errors and Exceptions][doc-6]
7. RFC Editor — [RFC 9110: HTTP Semantics][doc-7]
8. RFC Editor — [RFC 6585: Additional HTTP Status Codes][doc-8]
9. Python 3.12 — [time — Time access and conversions][doc-9]
10. Kubernetes — [The Kubernetes API][doc-10]
11. Elastic — [Stack monitoring][doc-11]
12. PostgreSQL current — [The Cumulative Statistics System][doc-12]
13. Apache Kafka 4.1 — [Design][doc-13]
14. Redis — [INFO][doc-14]
15. Python 3.12 — [unittest — Unit testing framework][doc-15]

### Additional reading for the chapter and lab

16. Python 3.12 — [dataclasses — Data Classes][doc-16]
17. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-17]
18. Python 3.12 — [sys — System-specific parameters and functions][doc-18]
19. Python 3.12 — [json — JSON encoder and decoder][doc-19]
20. Python 3.12 — [venv — Creation of virtual environments][doc-20]
21. Python 3.12 — [py\_compile — Compile Python source files][doc-21]

[doc-1]: https://docs.python.org/3.12/library/exceptions.html
[doc-2]: https://docs.python.org/3.12/library/datetime.html
[doc-3]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-4]: https://docs.python.org/3.12/library/enum.html
[doc-5]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-6]: https://docs.python.org/3.12/tutorial/errors.html
[doc-7]: https://www.rfc-editor.org/rfc/rfc9110
[doc-8]: https://www.rfc-editor.org/rfc/rfc6585
[doc-9]: https://docs.python.org/3.12/library/time.html
[doc-10]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-11]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-12]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-13]: https://kafka.apache.org/41/design/design/
[doc-14]: https://redis.io/docs/latest/commands/info/
[doc-15]: https://docs.python.org/3.12/library/unittest.html
[doc-16]: https://docs.python.org/3.12/library/dataclasses.html
[doc-17]: https://docs.python.org/3.12/library/argparse.html
[doc-18]: https://docs.python.org/3.12/library/sys.html
[doc-19]: https://docs.python.org/3.12/library/json.html
[doc-20]: https://docs.python.org/3.12/library/venv.html
[doc-21]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 042](042-file-formats-csv-json-structured-data-processing.md) · [Part 5 directory](../README.md#part-5) · [Next · 044](044-python-logging-structured-logs-operational-observability.md)
