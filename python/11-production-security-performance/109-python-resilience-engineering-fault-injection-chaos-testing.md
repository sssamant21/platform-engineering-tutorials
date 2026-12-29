# Chapter 109 — Python Resilience Engineering, Fault Injection and Chaos Testing

## Local exercise

Make a fake reader fail twice then succeed. Bound attempts at three and verify that repeated timeouts stop at the limit.

## Stop after three attempts

```python
from unittest.mock import Mock

def read(fetch):
    for attempt in range(3):
        try:
            return fetch()
        except TimeoutError:
            if attempt == 2:
                raise

reader = Mock(side_effect=[TimeoutError(), TimeoutError(), "Atlas"])
print(read(reader), reader.call_count)
unavailable = Mock(side_effect=TimeoutError())
try:
    read(unavailable)
except TimeoutError:
    print("stopped", unavailable.call_count)
```

Expected output

```text
Atlas 3
stopped 3
```

The fake reader times out on every call in the second case. Only a temporary timeout is retried. Change the failure to ValueError and it propagates immediately. Use this pattern for safe repeatable reads.

A mock can use successive side effects to return values or raise exceptions. ([1][doc-1]) ValueError represents an inappropriate value of an otherwise acceptable type. ([2][doc-2])

[Python reference · unittest.mock](https://docs.python.org/3.12/library/unittest.mock.html)

[Course directory](../README.md) · [Extended lab](labs/109-resilience-engineering-fault-injection-chaos-sre-dbre-lab.md) · [Next example](110-python-production-security-performance-reliability-capstone.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 109/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/109-resilience-engineering-fault-injection-chaos-sre-dbre-lab.md) · [Executable project](labs/109/README.md)

## Learning objectives

Engineer Python services to survive partial failure using bounded retries, exponential backoff with jitter, deadlines, circuit breakers, bulkheads, load shedding and graceful degradation. Design fault injection and chaos experiments with SLO/error-budget controls, approvals, blast-radius limits, observability and rollback. Validate behavior using deterministic offline tests and production-style SRE/DBRE incident exercises.

## Architecture

```text
HTTP / Kafka / CronJob -> admission + queue limits -> request deadline
                               |
                       retry policy (safe ops)
                       exp backoff + jitter
                               |
                    circuit breaker / bulkhead
                               |
                 PostgreSQL / Elasticsearch / MongoDB
                               |
             telemetry: rate, errors, p95/p99, saturation
                               |
         error budget + chaos gate + rollback / incident review
```

## 1. Resilience engineering foundations

A resilient system degrades gracefully when dependencies fail, recovers without amplifying an outage and protects data integrity. Classify transient failures, permanent errors, timeouts, overload, network partitions, stale reads, unavailable storage and dependency corruption. Distinguish resilience from availability: a successful retry that takes 90 seconds may violate user latency SLOs.

Failure modes include retry storms, thundering herds, queue amplification, cascading timeouts, resource leaks, duplicated writes, partial commits, failover split brain and noisy neighbors. Favor bounded work, observability and explicit service contracts over hidden retries.

Unbounded retries can increase load on an already overloaded service. ([3][doc-3])

## 2. Retries, exponential backoff and jitter

Use retries only for transient, retryable failures and **idempotent operations** or writes protected by idempotency keys and server-side deduplication. Typical schedule: `min(cap, base * 2**attempt)`, with randomized jitter. Full jitter chooses a random delay between zero and the capped exponential delay; equal jitter and decorrelated jitter are alternatives. The offline lab implements a deterministic bounded jitter variant for reproducibility, **not cryptographic randomness or a production retry library**.

Budget retries by maximum attempts, end-to-end deadline, downstream capacity and error budget. Honor server `Retry-After` when applicable, including 429/503 semantics. Do not retry authentication failures, validation errors or non-idempotent DB writes blindly.

Jitter spreads retries over time. ([4][doc-4]) A 429 response can include Retry-After. ([5][doc-5])

Retry-After can specify a date or a delay in seconds. ([6][doc-6])

## 3. Timeout design and deadline propagation

Define connection, TLS handshake, read, write, pool-acquisition and total request deadlines. Ensure nested retries fit the overall deadline, including backoff, scheduling and cleanup. Propagate deadlines across HTTP/gRPC and async boundaries. Local cancellation does not guarantee remote transaction rollback; verify remote operation outcomes before retrying a write.

Two retries mean three attempts. At 100 ms for connection and 200 ms for reading per attempt, the planned work takes 900 ms. Add waits of 100 and 200 ms and the total reaches 1,200 ms, exceeding a one-second budget. The simulator takes total backoff separately and assumes zero attempt duration unless supplied to `retry_plan`. Real clients must also budget pool waits, DNS, TLS, writes and cleanup against a monotonic deadline.

A monotonic clock cannot go backwards. ([7][doc-7])

## 4. Circuit breakers

A circuit breaker transitions from **closed** (requests permitted) to **open** (fail fast after threshold) to **half-open** (limited probe requests after reset interval). Count failures by dependency and failure class, not indiscriminately. Ensure half-open probe concurrency is bounded and breaker state is thread-safe in production. Use observability to detect flapping and ensure recovery does not trigger a surge.

The teaching simulator models state transitions sequentially; it does not implement concurrent half-open probe admission, distributed state or actual network requests.

A half-open circuit permits limited attempts to test recovery. ([8][doc-8])

## 5. Bulkheads and backpressure

Partition worker pools, semaphores, queues and connection budgets by dependency or priority. For example, isolate PostgreSQL writes from Elasticsearch read fanout so one slow dependency cannot exhaust all Python threads. Bound active tasks and queue depth, reject excess requests predictably, and preserve critical traffic. Backpressure is preferable to an unbounded backlog.

Bulkheads isolate resource pools to limit cascading failures. ([9][doc-9])

## 6. Fault injection and chaos engineering

Chaos experiments start with a steady-state hypothesis, defined blast radius, observation window, approved target, rollback and abort criteria. Begin with unit tests and synthetic faults, then isolated staging. Examples: delayed database responses, 429/503 bursts, packet loss, pod restarts, DNS resolution failure, Kafka consumer rebalance, storage latency and injected OOM. **Never inject faults into production without explicit authorization, risk assessment and controls.**

Use tooling such as Toxiproxy, Chaos Mesh or LitmusChaos only in approved environments with access control and audit logs. The executable lab **does not inject real faults**, even when its gate says `simulation-authorized`.

Chaos experiments should minimize the blast radius. ([10][doc-10])

## 7. SLO/error-budget guardrails

Before experiments, check service health, baseline p95/p99, error ratio, queue saturation, backup/restore readiness, active incidents and remaining error budget. Define abort triggers: elevated errors, budget burn, data inconsistency, critical dependency impact or inability to restore. Require change ticket, owner, independent approval and clear rollback steps. The offline policy gate intentionally refuses production chaos and experiments with no approval, unhealthy baseline, no rollback, exhausted budget or blast radius over 5%.

An SLO leaves an error budget for events that miss the target. ([11][doc-11])

## 8. Python implementation patterns

Use `asyncio.wait_for` or modern `asyncio.timeout` with explicit cancellation cleanup, bounded `asyncio.Semaphore` for concurrency and well-maintained retry/circuit-breaker libraries where appropriate. Validate exception classes and retry budgets. For threads, guard shared breaker state with locks; for processes, understand per-process state divergence. Instrument attempts, timeouts, rejected calls, breaker transitions and downstream latency with low-cardinality metrics.

An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([12][doc-12]) An asyncio semaphore limits concurrent acquisitions. ([13][doc-13])

Task cancellation delivers CancelledError at a cancellation opportunity. ([14][doc-14])

## 9. SRE/DBRE incident scenarios

| Failure | Investigation and mitigation |
|---|---|
| PostgreSQL connection pool exhausted | Bound per-replica pools; inspect `pg_stat_activity` and queue wait |
| PostgreSQL transaction timeout | Check commit outcome before retrying a write |
| Elasticsearch 429 and search rejections | Reduce fanout/page size; apply bounded jittered backoff |
| Elasticsearch storage latency | Correlate shard search latency with disk IOPS and queue depth |
| MongoDB primary stepdown | Respect driver retry semantics and write concern |
| Kafka consumer lag/rebalance | Bound inflight work; preserve ordering and offset semantics |
| Kubernetes pod eviction/OOM | Inspect limits, retries, readiness and PDBs |
| DNS/TLS dependency failure | Classify as network/config error before retrying |
| Redis cache outage | Protect source database from cache stampede |
| Multi-region failover | Enforce fencing and split-brain prevention |

Kafka exposes consumer lag metrics for monitoring. ([15][doc-15]) Elasticsearch thread pools can queue work before execution. ([16][doc-16])

A replica set elects a new primary when an election succeeds. ([17][doc-17]) An incident commander coordinates the response. ([18][doc-18])

## 10. Troubleshooting and production runbooks

**Retry storm:** identify error rate, request amplification, downstream 429/503 and synchronized retry timing; cap attempts, add jitter, shed load and restore upstream capacity.

**Circuit breaker stuck open:** inspect failure-class policy, reset timer, probe behavior and underlying dependency; avoid force-closing before recovery.

**Database write uncertainty:** query transaction/idempotency outcome, preserve audit evidence, avoid duplicate execution and escalate consistency risk.

**Bulkhead saturation:** compare active/queued/rejected work by dependency; protect critical pools, shed low-priority work and adjust limits from measurements.

**Chaos experiment abort:** stop injection, restore healthy routing/pods, validate data consistency, monitor SLO recovery and document the experiment.

**Kubernetes cascade:** inspect rollout, readiness, HPA, CPU throttling, PDB and node pressure; roll back and reduce load amplification.

## 11. Hands-on lab

The [complete SRE/DBRE lab](labs/109-resilience-engineering-fault-injection-chaos-sre-dbre-lab.md) and [offline Python project](labs/109/README.md) implement retry/backoff/jitter policies, breaker state transitions, bulkhead admission, deadline calculations, SLO budgets, simulated chaos approval gates, synthetic incident response and automated tests.

**Validation boundary:** This project is an offline deterministic simulator. It makes no network calls, creates no cloud resources, injects no faults and performs no production mutations. The local simulator tests passed on Linux. See the course status for remaining integration and independent review work.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [unittest.mock — mock object library][doc-1]
2. Python 3.12 — [Built-in Exceptions][doc-2]
3. Google SRE — [Google SRE - Cascading Failures: Reducing System Outage][doc-3]
4. AWS Builders’ Library — [Timeouts, retries, and backoff with jitter][doc-4]
5. RFC Editor — [RFC 6585 · Additional HTTP status codes][doc-5]
6. RFC Editor — [RFC 9110: HTTP Semantics][doc-6]
7. Python 3.12 — [time — Time access and conversions][doc-7]
8. Microsoft Learn — [Circuit Breaker Pattern - Azure Architecture Center][doc-8]
9. Microsoft Learn — [Bulkhead Pattern - Azure Architecture Center][doc-9]
10. Principles of Chaos Engineering — [PRINCIPLES OF CHAOS ENGINEERING - Principles of chaos engineering][doc-10]
11. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-11]
12. Python 3.12 — [Coroutines and Tasks][doc-12]
13. Python 3.12 — [Synchronization Primitives][doc-13]
14. Python 3 — [Coroutines and tasks][doc-14]
15. Apache Kafka 4.1 — [Monitoring][doc-15]
16. Elastic — [Thread pool settings][doc-16]
17. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-17]
18. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-18]

### Additional reading for the chapter and lab

19. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-19]
20. Python 3.12 — [random — Generate pseudo-random numbers][doc-20]
21. Python 3.12 — [Queues][doc-21]
22. Python 3.12 — [queue — A synchronized queue class][doc-22]
23. AWS — [Stop conditions for AWS FIS - AWS Fault Injection Service][doc-23]
24. Google SRE — [Google SRE - Error Budget Policy for Service Reliability][doc-24]
25. PostgreSQL current — [Connections and Authentication][doc-25]
26. Redis — [INFO][doc-26]
27. Kubernetes — [Disruptions][doc-27]
28. Python 3.12 — [unittest — Unit testing framework][doc-28]
29. Python 3.12 — [venv — Creation of virtual environments][doc-29]
30. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-30]
31. GitHub — [Secure use reference - GitHub Docs][doc-31]

[doc-1]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-2]: https://docs.python.org/3.12/library/exceptions.html
[doc-3]: https://sre.google/sre-book/addressing-cascading-failures/
[doc-4]: https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
[doc-5]: https://www.rfc-editor.org/rfc/rfc6585.html
[doc-6]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-7]: https://docs.python.org/3.12/library/time.html
[doc-8]: https://learn.microsoft.com/en-gb/azure/architecture/patterns/circuit-breaker
[doc-9]: https://learn.microsoft.com/en-us/azure/architecture/patterns/bulkhead
[doc-10]: https://principlesofchaos.org/
[doc-11]: https://sre.google/workbook/implementing-slos/
[doc-12]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-13]: https://docs.python.org/3.12/library/asyncio-sync.html
[doc-14]: https://docs.python.org/3/library/asyncio-task.html
[doc-15]: https://kafka.apache.org/41/operations/monitoring/
[doc-16]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-17]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-18]: https://sre.google/sre-book/managing-incidents/
[doc-19]: https://sre.google/sre-book/handling-overload/
[doc-20]: https://docs.python.org/3.12/library/random.html
[doc-21]: https://docs.python.org/3.12/library/asyncio-queue.html
[doc-22]: https://docs.python.org/3.12/library/queue.html
[doc-23]: https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html
[doc-24]: https://sre.google/workbook/error-budget-policy/
[doc-25]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-26]: https://redis.io/docs/latest/commands/info/
[doc-27]: https://kubernetes.io/docs/concepts/workloads/pods/disruptions/
[doc-28]: https://docs.python.org/3.12/library/unittest.html
[doc-29]: https://docs.python.org/3.12/library/venv.html
[doc-30]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-31]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 108](108-python-production-observability-tracing-reliability-engineering.md) · [Part 11 directory](../README.md#part-11) · [Next · 110](110-python-production-security-performance-reliability-capstone.md)
