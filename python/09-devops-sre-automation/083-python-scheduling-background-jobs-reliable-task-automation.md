# Chapter 083 — Python Scheduling, Background Jobs and Reliable Task Automation

## Local exercise

Schedule daily reminders from a supplied date. Calling the scheduler twice for the same date should produce one reminder per recipient.

## Avoid duplicate reminders

```python
from datetime import date

planned = set()

def schedule(day, people):
    for person in people:
        planned.add((day, person))

today = date(2026, 4, 1)
schedule(today, ["Ada", "Bo"])
schedule(today, ["Ada", "Bo"])
print(len(planned))
```

Expected output

```text
2
```

A set keeps only one copy of each date and recipient pair. Try a second day. This is a plan in memory. A scheduled program running again after a restart would need persistent records. ([1][doc-1], [2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/datetime.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/083-scheduling-background-jobs-reliable-task-automation-sre-dbre-lab.md) · [Next example](084-python-configuration-management-secrets-environment-automation.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Chapter 083/120**

## Mission and learning outcomes
Design, implement and operate reliable recurring jobs for SRE/DBRE workflows. Compare Python `sched`, `asyncio` timers, operating-system cron, Kubernetes CronJobs and APScheduler. Implement persistent run records, idempotency, bounded retries, lease-based coordination, missed-run policy, graceful shutdown, metrics, fault injection and operational runbooks. ([3][doc-3], [4][doc-4])

## Reference architecture
```text
schedule (cron / APScheduler / external controller)
     -> durable job definition -> admission policy
     -> lease / unique run key -> worker -> bounded retry
     -> transactional result + run ledger -> metrics / alerts
     -> reconcile missed / stuck runs -> operator runbook
```
The scheduler triggers work; the job's correctness depends on persistence, ownership, fencing, idempotency and the transaction boundary. A timer alone cannot guarantee exactly-once effects. ([3][doc-3])

Sources [5][doc-5], [4][doc-4]

## 1. Python sched
`sched.scheduler(timefunc=time.monotonic, delayfunc=time.sleep)` runs callbacks from an in-process priority queue. `enter(delay, priority, action)` schedules a callback; `cancel(event)` cancels it before execution; `run(blocking=False)` processes due callbacks. It has no durable job store, automatic retries or leader election. It is appropriate for short-lived local orchestration and deterministic clock-injected tests, not durable production schedules. ([3][doc-3], [6][doc-6])

## 2. asyncio scheduling
`asyncio.sleep`, `loop.call_later` and `asyncio.create_task` coordinate nonblocking tasks. Retain task references and await cancellation during shutdown. A semaphore limits concurrent work. Use `time.monotonic()` for elapsed-time deadlines and `datetime.now(timezone.utc)` for recorded timestamps. A process restart loses in-memory schedules; persist intended due times elsewhere. Never block the event loop with synchronous database I/O or `time.sleep`. ([7][doc-7], [8][doc-8], [9][doc-9])

## 3. Cron and timezone correctness
A five-field cron expression represents minute, hour, day of month, month and day of week, but dialect semantics vary. Cron expressions do not imply durable replay or single execution. Configure an explicit IANA timezone; test DST spring gaps and fall repeats, leap days and month boundaries. Linux cron, Kubernetes CronJob and APScheduler may differ in day-field logic, missed execution behavior and concurrency. In Kubernetes, `concurrencyPolicy: Forbid` is not an exactly-once guarantee and jobs can occasionally be created more than once or missed; application idempotency remains mandatory. ([10][doc-10], [11][doc-11], [12][doc-12])

Sources [13][doc-13] · Product documentation [14][doc-14]

## 4. APScheduler
APScheduler supplies interval, date and cron-style triggers and configurable job stores/executors. **Major-version warning:** APScheduler 3.x uses `BackgroundScheduler`, `BlockingScheduler`, `add_job`, `max_instances`, `misfire_grace_time` and `coalesce`. APScheduler 4.x has a substantially different task/schedule API. The companion lab explicitly pins the APScheduler 3.x major line. Do not copy 3.x code into a 4.x installation. A persistent job store stores scheduling metadata, not business idempotency. APScheduler 3.x does not support sharing a persistent job store between scheduler processes. Run one scheduler for that store. For example, a traditional crontab can match either restricted day field, whereas APScheduler 3.x CronTrigger requires all supplied fields to match. Kubernetes `Forbid` only coordinates jobs from the same CronJob. ([11][doc-11])

Sources [4][doc-4], [15][doc-15]

## 5. Persistence and missed runs
Store stable `job_id`, scheduled due time, run key, status, attempts, started/completed times, last error class and output checksum. Define a missed-run policy: skip, coalesce, replay within a bounded catch-up window or escalate. Unlimited catch-up can overload PostgreSQL, Kafka, Elasticsearch or cloud APIs after an outage. Persist a watermark for reconciliation; distinguish a missed trigger from a job that started but did not commit. ()

Sources [4][doc-4], [5][doc-5], [13][doc-13] · Product documentation [16][doc-16]

## 6. Locks, leases and fencing
A lease must have a finite expiry, an owner identity and an incrementing fencing token. A crashed worker may resume after its lease expires; a fencing token only prevents stale writes when the protected resource checks it. Database row locks and advisory locks are alternatives, each with connection and transaction lifetime implications. The lab uses SQLite's transactional uniqueness and an expiry timestamp for a **single-host educational lease**. It is not a distributed exactly-once or fencing implementation. For production, consider PostgreSQL transactional job claims, conditional updates, durable queues and service-specific idempotency keys.

Sources [5][doc-5], [17][doc-17], [13][doc-13], [18][doc-18]

## 7. Retries and ambiguous completion
Retry only transient failures, with capped exponential backoff, jitter, maximum attempts and a total deadline. Never assume an exception means the external operation did not complete. Reconcile external effects by a stable operation key before replay. Poison jobs should move to a dead-letter or failed state with an escalation owner. Retrying non-idempotent backups, deletes, failovers or billing operations can cause severe harm.

Sources [6][doc-6], [19][doc-19], [20][doc-20]

## 8. SRE/DBRE applications
- PostgreSQL: backup verification, vacuum/analyze advisory checks, replication lag audits and migration preflight.
- Elasticsearch/OpenSearch: read-only shard size and index lifecycle audits; owner-approved maintenance.
- MongoDB: replication status and storage pressure checks.
- Kafka/MSK: consumer lag sampling and broker health.
- Kubernetes: CronJob observability, restart-loop audits and SLO reporting.
- Snowflake: query credit/cost summaries with bounded catch-up.
Schedule checks during safe windows and do not perform destructive maintenance automatically.

Sources [20][doc-20], [13][doc-13] · Product documentation [21][doc-21], [22][doc-22], [23][doc-23], [24][doc-24], [25][doc-25]

## 9. Observability and SLOs
Record `job_scheduled_total`, `job_started_total`, `job_success_total`, `job_failed_total`, `job_retry_total`, `job_missed_total`, `job_duration_seconds`, lease contention, backlog age and last-success timestamp. Alert on missed deadlines, stuck leases, excessive retry counts and prolonged time since success. Label metrics with low-cardinality job type rather than arbitrary run IDs. Correlate logs with run ID and trace ID; redact secrets. ([26][doc-26], [27][doc-27])

## 10. Incident simulation catalogue
1. Duplicate schedule trigger; 2. Worker crash after claim; 3. Crash after side effect before ACK; 4. Lease expiry; 5. Stale worker resumes; 6. Clock skew; 7. DST skipped time; 8. DST repeated time; 9. APScheduler misfire; 10. Coalesced backlog; 11. Overlapping job executions; 12. PostgreSQL unavailable; 13. Deadlock/serialization retry; 14. Network timeout; 15. HTTP 429; 16. Persistent 503; 17. Poison job; 18. Unbounded catch-up; 19. Disk full; 20. Graceful shutdown; 21. Job store corruption; 22. Scheduler upgrade mismatch; 23. CronJob duplicate pod; 24. Missing owner/alert route.

Sources [13][doc-13], [4][doc-4], [28][doc-28]

## 11. Troubleshooting
| Signal | Root-cause candidates | Response |
|---|---|---|
| No recent success | scheduler stopped, missed trigger, worker crash | Inspect last-success watermark and due backlog |
| Duplicate effects | missing idempotency, lease expired | Reconcile by stable key; add conditional writes |
| Jobs stuck running | worker lost, lease not expired | Check heartbeat and safe lease recovery |
| Burst after outage | unbounded catch-up | Coalesce or throttle with explicit policy |
| Unexpected run time | timezone or DST | Compare UTC due time and trigger configuration |
| High DB connections | excessive workers | Cap executor and connection pools |
| Repeated failures | poison payload, permission denied | Stop retries, quarantine and escalate |

Sources [4][doc-4], [12][doc-12], [13][doc-13]

## 12. Production runbooks
**Missed schedule:** check UTC due time, scheduler health and last-success marker; replay only within approved catch-up window.

**Duplicate job:** freeze unsafe writers, identify stable run key, reconcile committed side effects, fix idempotency and concurrency. ([28][doc-28])

**Lease stuck:** inspect owner heartbeat and expiry; reclaim only when safe; protect downstream effects with fencing or conditional operations.

**Retry storm:** reduce concurrency, disable unbounded retries, inspect dependency rate limits and escalate.

**Upgrade/rollback:** snapshot job definitions and state, test scheduler-version compatibility and DST behavior, roll back code without corrupting durable run history.

Sources [13][doc-13], [15][doc-15]

## 13. Lab and assessment
[Complete Chapter 083 Lab](labs/083-scheduling-background-jobs-reliable-task-automation-sre-dbre-lab.md) provides executable `sched`, `asyncio`, APScheduler 3.x, SQLite run ledger, idempotent claims, bounded retry, recovery, automated tests, incident drills, runbooks and a 100-point assessment.

Sources [29][doc-29], [4][doc-4], [5][doc-5]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [datetime — Basic date and time types][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Python 3.12 — [sched — Event scheduler][doc-3]
4. APScheduler — [User guide][doc-4]
5. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-5]
6. Python 3.12 — [time — Time access and conversions][doc-6]
7. Python 3.12 — [Coroutines and Tasks][doc-7]
8. Python 3 — [Synchronization Primitives][doc-8]
9. Python 3.12 — [Event Loop][doc-9]
10. Python 3.12 — [zoneinfo — IANA time zone support][doc-10]
11. APScheduler — [apscheduler.triggers.cron][doc-11]
12. Linux man-pages — [crontab(5) - Linux manual page][doc-12]
13. Kubernetes — [CronJob][doc-13]
14. Kubernetes — [Logging Architecture][doc-14]
15. APScheduler — [Frequently Asked Questions][doc-15]
16. Elastic — [Elasticsearch Python client][doc-16]
17. SQLite — [Transaction][doc-17]
18. Python 3.12 — [uuid — UUID objects according to RFC 4122][doc-18]
19. AWS Boto3 — [Retries][doc-19]
20. Google SRE — [Google SRE - Google Automation For Reliability][doc-20]
21. OpenSearch — [Cluster Health API][doc-21]
22. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-22]
23. Apache Kafka 4.1 — [Monitoring][doc-23]
24. MongoDB — [serverStatus (database command) - Database Manual - MongoDB Docs][doc-24]
25. Snowflake — [QUERY\_HISTORY view][doc-25]
26. Prometheus — [Instrumentation][doc-26]
27. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-27]
28. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-28]
29. Python 3.12 — [unittest — Unit testing framework][doc-29]

### Additional reading for the chapter and lab

30. Python 3.12 — [venv — Creation of virtual environments][doc-30]
31. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-31]
32. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-32]
33. GitHub — [Secure use reference - GitHub Docs][doc-33]

[doc-1]: https://docs.python.org/3.12/library/datetime.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.python.org/3.12/library/sched.html
[doc-4]: https://apscheduler.readthedocs.io/en/3.x/userguide.html
[doc-5]: https://docs.python.org/3.12/library/sqlite3.html
[doc-6]: https://docs.python.org/3.12/library/time.html
[doc-7]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-8]: https://docs.python.org/3/library/asyncio-sync.html
[doc-9]: https://docs.python.org/3.12/library/asyncio-eventloop.html
[doc-10]: https://docs.python.org/3.12/library/zoneinfo.html
[doc-11]: https://apscheduler.readthedocs.io/en/3.x/modules/triggers/cron.html
[doc-12]: https://man7.org/linux/man-pages/man5/crontab.5.html
[doc-13]: https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/
[doc-14]: https://kubernetes.io/docs/concepts/cluster-administration/logging/
[doc-15]: https://apscheduler.readthedocs.io/en/3.x/faq.html
[doc-16]: https://www.elastic.co/docs/reference/elasticsearch/clients/python
[doc-17]: https://www.sqlite.org/lang_transaction.html
[doc-18]: https://docs.python.org/3.12/library/uuid.html
[doc-19]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-20]: https://sre.google/sre-book/automation-at-google/
[doc-21]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-22]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-23]: https://kafka.apache.org/41/operations/monitoring/
[doc-24]: https://www.mongodb.com/docs/manual/reference/command/serverStatus/
[doc-25]: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
[doc-26]: https://prometheus.io/docs/practices/instrumentation/
[doc-27]: https://sre.google/workbook/implementing-slos/
[doc-28]: https://sre.google/sre-book/managing-incidents/
[doc-29]: https://docs.python.org/3.12/library/unittest.html
[doc-30]: https://docs.python.org/3.12/library/venv.html
[doc-31]: https://docs.python.org/3.12/library/contextlib.html
[doc-32]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-33]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 082](082-python-operating-system-process-service-automation.md) · [Part 9 directory](../README.md#part-9) · [Next · 084](084-python-configuration-management-secrets-environment-automation.md)
