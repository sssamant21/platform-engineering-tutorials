# Chapter 089 — Python Reliability Engineering, SLO Automation and Operational Readiness

## Local exercise

Calculate the fraction of orders delivered on time. For 19 of 20 expect 95%. For zero orders report insufficient data.

## Measure on-time delivery

```python
from statistics import mean

def on_time(outcomes):
    outcomes = list(outcomes)
    if any(type(item) is not bool for item in outcomes):
        raise ValueError("Use True or False")
    if not outcomes:
        return "insufficient data"
    return f"{mean(outcomes):.0%}"

print(on_time([True] * 19 + [False]))
print(on_time([]))
```

Expected output

```text
95%
insufficient data
```

For this list, True contributes one and False contributes zero. The mean is 19 divided by 20. Empty input has no denominator. Rounding is for display only. Compare the original fraction when making a decision.

The arithmetic mean divides the sum by the number of values. ([1][doc-1]) Empty containers and numeric zero are false in a Boolean context. ([2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/statistics.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/089-slo-reliability-operational-readiness-sre-dbre-lab.md) · [Next example](090-python-devops-sre-automation-production-capstone.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Chapter 089/120 | Python 3.11+**

[Hands-on lab](labs/089-slo-reliability-operational-readiness-sre-dbre-lab.md) · [Executable Python project](labs/089/README.md)

## Learning objectives

Define reliable SLIs and SLOs, compute error budgets, detect fast and slow burn, evaluate operational readiness, gate unsafe releases, test missing-data behavior, and respond to incidents using deterministic Python automation. The chapter emphasizes safe read-only evaluation and explicit human approval for operational changes.

## 1. Reliability engineering architecture

```text
requests / probes / telemetry -> validated SLI events
    -> windowed availability and latency aggregators
    -> objective target + rolling error budget
    -> short/long window burn rates
    -> policy engine: readiness and deployment gate
    -> alert evidence / runbook / incident commander
    -> manual remediation / controlled rollout
```

An SLO is a user-centric objective, not a promise of zero failures. Define service boundary, eligible requests, exclusions, target, measurement window and ownership. Do not silently exclude failed requests from the denominator.

An SLO leaves an error budget for events that miss the target. ([3][doc-3])

## 2. Service-level indicators

**Availability SLI** = good eligible requests / total eligible requests. Classify eligible, good and bad outcomes using explicit policy. A 5xx response is generally bad; an intentional client 4xx may or may not be eligible depending on the service contract. Missing telemetry is unknown, **not healthy**.

**Latency SLI** = eligible requests that succeed within the latency threshold / all eligible requests. A percentile such as p99 is useful diagnostically but the threshold-based good-event ratio maps directly to error budgets. Select threshold based on user experience, not arbitrary infrastructure utilization.

**Freshness SLI** for pipelines = expected datasets/partitions delivered before deadline / eligible expected deliveries. For DBRE workloads, combine availability with data correctness, lag, recovery point and restore confidence.

A service level indicator measures a selected aspect of service quality. ([3][doc-3])

## 3. Error budgets

For SLO target `T` and `N` eligible requests, permitted bad events = `N × (1 - T)`. Actual bad events = `N - good`. Remaining budget = permitted - actual. The fractional remaining budget = `(permitted - actual)/permitted`. A negative number indicates budget overspend. For `T=0.999` and `N=100000`, budget is about 100 bad requests. If 150 are bad, budget is exhausted by 50. In a low-traffic service, fractional budgets can be smaller than one event; establish minimum sample thresholds and time-based monitoring policies before paging.

**Burn rate** = observed bad-event fraction / allowed bad-event fraction. Burn rate 1 consumes the budget at the planned rate; burn rate 14.4 means roughly 14.4 times the allowed rate. The lab implements two-window burn evaluation with a minimum-event gate. It is an educational model, not a complete Prometheus multiwindow, multi-burn alert design.

Burn rate describes how quickly a service consumes its error budget. ([4][doc-4])

## 4. Alerting and operational gates

A fast-burn alert should require a high burn rate in both a short and a longer corroborating window to avoid noise. A slow-burn alert uses lower burn thresholds across longer windows. Production systems commonly combine 1h/5m, 6h/30m, and 3d/6h windows; tune for SLO period, traffic and response capacity. Use Alertmanager grouping, routing and inhibition, not one alert per request.

A release gate should evaluate: recent burn, remaining budget, monitoring health, rollback plan, deployment ownership, current incident severity and dependency status. Fail closed on missing evidence, but allow explicit, auditable emergency override by authorized personnel. A Python CLI flag is **not** an authentication mechanism.

For a 30-day period with steady traffic, one hour at 14.4× uses about 14.4 ÷ 720 = 2% of the period budget. With uneven traffic, use actual event counts. The last five minutes are inside the hour, so never add the two windows. The lab uses [start, end) and the CLI sets a teaching threshold of 2×. One failure in 100 at 99% gives 1× and zero remaining budget. Chapter 089 checks fast burn, while Chapter 090 also blocks at zero budget.

Multiple alert windows can help detect both fast and slow budget consumption. ([4][doc-4]) Alertmanager groups and routes alerts. ([5][doc-5])

## 5. Readiness dimensions

- **Observability:** SLI source healthy, scrape freshness, traces, logs and paging route tested.
- **Resilience:** tested backup/restore, HA and DR procedures with realistic RPO/RTO.
- **Capacity:** headroom, workload baselines, storage growth, queue depth and autoscaling limits.
- **Change management:** immutable artifacts, rollback plan, staged rollout, approval and audit.
- **Security:** least-privilege identities, secrets, TLS and change permissions.
- **Operations:** ownership, runbooks, escalation, incident response, maintenance windows and SLO review.

Readiness is not the same as Kubernetes readiness probes. A green Pod can coexist with severe database lag or an exhausted error budget.

Readiness probes control whether Pods receive regular Service traffic. ([6][doc-6])

## 6. Production SRE/DBRE scenarios

| Service | Relevant SLI and guardrails |
|---|---|
| PostgreSQL | successful transactions, query latency, replica lag, restore tests, WAL growth |
| Elasticsearch/OpenSearch | search success/latency, rejection rate, disk IOPS and shard allocation |
| MongoDB | read/write success, election stability, replication lag, restore point |
| Kafka/MSK | produce/fetch success, consumer freshness, ISR and partition availability |
| Snowflake | pipeline freshness, task success, warehouse queueing, credits |
| Kubernetes | workload availability, API error rate, Pod readiness, node pressure |

Do not use host CPU as a direct substitute for user-visible service reliability. Correlate infrastructure saturation with SLI degradation.

Kafka orders records within a partition. ([7][doc-7]) Google’s four golden signals are latency, traffic, errors and saturation. ([8][doc-8])

## 7. Common failure modes

1. Wrong denominator; 2. success-only instrumentation; 3. stale metrics; 4. missing telemetry treated as zero failures; 5. no-traffic window; 6. low-volume false alarms; 7. window boundary errors; 8. late-arriving events; 9. duplicated events; 10. counter resets; 11. 4xx classification mismatch; 12. latency threshold drift; 13. timezone confusion; 14. negative budget; 15. fast burn; 16. slow burn; 17. simultaneous alerts; 18. alert routing failure; 19. error-budget policy bypass; 20. rollback unavailable; 21. backup restore not tested; 22. database quorum risk; 23. storage IOPS saturation; 24. cross-region dependency failure; 25. maintenance exclusion misuse; 26. false green readiness; 27. capacity forecasting error; 28. unauthorized release override; 29. collector outage; 30. deployment-induced SLO regression.

## 8. Troubleshooting matrix

| Symptom | Investigation | Response |
|---|---|---|
| SLO shows 100% during outage | denominator and missing samples | Correct instrumentation; fail closed |
| Error budget unexpectedly negative | eligibility, window, duplicate events | Recompute from source of truth |
| Fast burn after deployment | release timeline, dependencies, 5xx | Pause rollout; consider approved rollback |
| Slow burn without incidents | background failures, latency, retries | Investigate systemic degradation |
| Readiness green but restore untested | backup/DR evidence | Block high-risk change until tested |
| High disk with good SLI | storage trend, IOPS, capacity | Plan capacity; avoid unnecessary paging |
| Burn alert storm | thresholds, dedup, routing | Tune sustained windows and grouping |

## 9. Operational runbooks

**SLO breach:** validate telemetry and eligibility, quantify impact, identify recent changes, assign incident commander, mitigate, record timeline and postmortem.

**Release gate blocked:** collect fresh evidence, confirm budget, investigate active incidents, verify rollback and escalate; never bypass via unreviewed script changes.

**Missing telemetry:** treat reliability as unknown, restore instrumentation and scrape health before declaring recovery.

**Database saturation:** check lag, quorum, storage latency, queue depth and backups; avoid blind restart or destructive cleanup.

**Error-budget policy:** slow or freeze nonessential releases while budget is exhausted; document exceptions with independent approval.

An incident commander coordinates the response. ([9][doc-9]) Google illustrates how a team can tie release decisions to its error budget. ([10][doc-10])

## 10. Executable lab and assessment

The [Chapter 089 lab](labs/089-slo-reliability-operational-readiness-sre-dbre-lab.md) contains actual standalone Python code and offline tests for SLI windows, budgets, burn rates, readiness gates and incident scenarios. The 100-point assessment requires tests and an operator-reviewed runbook. No live cloud or database mutation is part of this chapter.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [statistics — Mathematical statistics functions][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-3]
4. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-4]
5. Prometheus — [Alertmanager][doc-5]
6. Kubernetes — [Liveness, Readiness, and Startup Probes][doc-6]
7. Apache Kafka 4.1 — [Design][doc-7]
8. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-8]
9. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-9]
10. Google SRE — [Google SRE - Error Budget Policy for Service Reliability][doc-10]

### Additional reading for the chapter and lab

11. Python 3.12 — [string — Common string operations][doc-11]
12. Python 3.12 — [decimal — Decimal fixed-point and floating-point arithmetic][doc-12]
13. Prometheus — [Alerting rules][doc-13]
14. Elastic — [Thread pool settings][doc-14]
15. OpenSearch — [Cluster Health API][doc-15]
16. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-16]
17. MongoDB — [replSetGetStatus (database command) - Database Manual - MongoDB Docs][doc-17]
18. Snowflake — [WAREHOUSE\_LOAD\_HISTORY][doc-18]
19. Prometheus — [Query functions][doc-19]
20. Python 3.12 — [unittest — Unit testing framework][doc-20]
21. Google SRE — [Google SRE - Defining slo: service level objective meaning][doc-21]
22. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-22]
23. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-23]
24. GitHub — [Secure use reference - GitHub Docs][doc-24]

[doc-1]: https://docs.python.org/3.12/library/statistics.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://sre.google/workbook/implementing-slos/
[doc-4]: https://sre.google/workbook/alerting-on-slos/
[doc-5]: https://prometheus.io/docs/alerting/latest/alertmanager/
[doc-6]: https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
[doc-7]: https://kafka.apache.org/41/design/design/
[doc-8]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-9]: https://sre.google/sre-book/managing-incidents/
[doc-10]: https://sre.google/workbook/error-budget-policy/
[doc-11]: https://docs.python.org/3.12/library/string.html
[doc-12]: https://docs.python.org/3.12/library/decimal.html
[doc-13]: https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/
[doc-14]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-15]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-16]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-17]: https://www.mongodb.com/docs/manual/reference/command/replSetGetStatus/
[doc-18]: https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history
[doc-19]: https://prometheus.io/docs/prometheus/latest/querying/functions/
[doc-20]: https://docs.python.org/3.12/library/unittest.html
[doc-21]: https://sre.google/sre-book/service-level-objectives/
[doc-22]: https://docs.python.org/3.12/library/argparse.html
[doc-23]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-24]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 088](088-python-incident-response-diagnostics-automated-remediation.md) · [Part 9 directory](../README.md#part-9) · [Next · 090](090-python-devops-sre-automation-production-capstone.md)
