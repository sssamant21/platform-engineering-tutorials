# Chapter 091 — IaC Observability Architecture, Telemetry, SLOs and Operational Dashboards

[← 090](090-enterprise-iac-testing-compliance-drift-audit-reliability-capstone.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 091](../labs/chapter-091/) · [092 →](092-iac-drift-observability-state-reconciliation-change-intelligence-automated-detection.md)

**Part 19 — Observability and Drift · Chapter 091/120 · Enterprise SRE/DevOps/DBRE**

## 1. Outcomes

The deployment chart reads 0% failures. Did all deployments succeed, did nobody deploy, or did the exporter stop reporting? You will distinguish those cases, calculate an event budget, test an alert and decide when to hold a rollout. The [lab](../labs/chapter-091/README.md) uses local Python and Prometheus rule tests. Access to a production account is unnecessary.

## 2. Reference architecture

| Source | Collection and storage | Decision |
|---|---|---|
| CI runner and deployment ledger | Export cumulative terminal counts and a snapshot timestamp for Prometheus | Can we calculate a failure ratio? |
| Plan, policy and apply stages | Send sanitized events and spans through an authenticated OpenTelemetry Collector | Which stage changed and how long did it take? |
| Cloud audit and GitOps controllers | Preserve independent audit events and compare observed and desired revisions | Did the approved change reach its target? |
| Application probes and database checks | Retain latency, consistency, replication and recovery measurements | Can we expand the release safely? |

Join evidence by run ID, change ID, artifact digest and target in access-controlled records. Use bounded dimensions such as environment and outcome for metrics. Exclude raw SQL, credentials, state and regulated values at source. Allowlist exported attributes and restrict access to the remaining identifiers. Assign an independent monitor to check the collection path itself.

## 3. Telemetry design and data contracts

### 3.1 Metrics

| Metric | Type | Purpose | Safe labels |
|---|---|---|---|
| `iac_pipeline_runs_total` | counter | one terminal outcome per eligible attempt | environment, tool, outcome |
| `iac_pipeline_duration_seconds` | histogram | p50/p95/p99 deployment latency | environment, tool, stage |
| `iac_plan_destructive_changes_total` | counter | planned deletes/replacements | environment, risk |
| `iac_state_lock_wait_seconds` | histogram | contention | backend, environment |
| `iac_policy_denials_total` | counter | rejected unsafe changes | policy_family, environment |
| `iac_drift_findings` | gauge | open classified drift | environment, severity |
| `iac_drift_detection_age_seconds` | gauge | observation staleness | environment |
| `iac_gitops_reconcile_duration_seconds` | histogram | reconciliation latency | cluster, controller |
| `iac_resource_orphans` | gauge | leaked test resources | account_tier, owner_team |
| `iac_observability_export_failures_total` | counter | missing telemetry | exporter, outcome |
| `iac_dbre_restore_duration_seconds` | histogram | actual recovery duration | engine, environment |
| `iac_change_slo_breaches_total` | counter | regressions after rollout | service, environment |

Do not attach `resource_id`, `trace_id`, `commit_sha`, `query` or arbitrary tag maps as Prometheus labels. Estimate the maximum combinations for each family, including target dimensions and histogram expansion. Validate histogram buckets against realistic latency distributions and avoid interpreting average latency as tail latency.

### 3.2 Logs, traces and events

Emit structured JSON events for `plan_started`, `policy_denied`, `apply_started`, `apply_failed`, `reconcile_completed`, `drift_detected`, `restore_verified`, `rollback_completed`. Include UTC timestamp, actor class, protected source revision, immutable artifact digest, approved change, target, outcome, sanitized error class and evidence URI. Trace CI stages, provider calls, admission, reconciliation and post-deployment health checks with bounded sampling. Retain **all failures and security-relevant audit events** according to policy. Do not depend on sampled traces for legal evidence.

### 3.3 Data quality and missing telemetry

A missing metric is **unknown**, not healthy. Track collector uptime, export queue, dropped spans, scrape coverage, ingestion delay, log source gaps and dashboard freshness. Separate control-plane failures from application/data-plane symptoms.

## 4. SLIs, SLOs and error budgets

Define SLI denominator and window precisely. Illustrative objectives (calibrate with measured baseline and business criticality):

| SLI | Illustrative SLO | Measurement |
|---|---|---|
| Safe deployment success | >=99.0% over 30 days | successful approved deployments / eligible attempts |
| Critical drift detection freshness | >=99.5% within 15 min | on-time checks / scheduled checks |
| Policy enforcement availability | >=99.9% | successful policy decisions / requests |
| IaC pipeline p95 | <=20 min | histogram quantile with sufficient samples |
| GitOps reconciliation p95 | <=5 min | controller reconciliation latency |
| DBRE backup restore RTO | <=60 min | **measured** full recovery |
| DBRE RPO | <=15 min | measured recovered-data age |
| Telemetry ingestion freshness | >=99% within 5 min | on-time observed batches / expected batches |

For the lab, count each approved apply attempt once at completion, including failures. A retry is a new attempt. Exclude pre-apply policy denials and cancellations before dispatch. Monitor stuck or missing completions separately against the dispatch ledger. A policy denial can be a correct decision. A successful apply still needs application verification.

Over 30 days, 30 failures in 10,000 attempts give 99.7% success. At a 99% target the allowance is 100, so 70 remain. At 99.9% the same workload would exceed its allowance of 10. Never round up a fractional event budget when deciding compliance.

For an availability SLO of 99.9% across 30 days, the approximate time budget is **43.2 minutes** if measured continuously. For request-based SLIs use counts, not time. Burn-rate = observed error fraction / permitted error fraction. Use short/long window multi-window alerts, separate ticket vs page, avoid paging for low-impact planned changes, and route DBRE restore/replication alerts to database responders.

## 5. Dashboards and alerting

Start the on-call view with environment, time range, latest source timestamp and sample count. Display the following states explicitly.

| Observation | Display | Action |
|---|---|---|
| Fresh complete counters, positive traffic and no failures | 0% failed | Check service health before expanding |
| Fresh complete counters, no attempts | Idle | Compare against scheduled work |
| Missing inputs, short history or stale snapshot | Unknown | Check collection and pause decisions dependent on it |
| Query error | Error | Investigate data-source health and access |
| Sustained high burn | Failure ratio and affected environment | Inspect the change timeline and contact the release owner |

Show the pipeline, state lock, policy, drift, GitOps, DBRE, SLO and audit sections together. Link to the change record and [runbooks](../labs/chapter-091/runbook.md). For DBRE, align deployment markers with replication lag, storage latency, rejected requests and successful application probes. Verify rollback safety with the database owner. Configure Grafana-managed alert No Data and Error behavior explicitly and test notification policies. A panel refresh timestamp alone cannot prove the data is current.

## 6. Prometheus and OpenTelemetry integration

The [rules](../labs/chapter-091/rules.yml) assume one stable exporter per environment for job `iac`, a one-minute scrape interval, both success and failed counters initialized to zero, and one `iac_snapshot_timestamp_seconds` gauge. Advance the gauge only after refreshing the underlying ledger, including idle periods. For multiple tools, aggregate at the source for this lab. A sharded production exporter needs expected-target inventory and a separate completeness check.

`iac:fresh` checks cardinality, scrape timestamps and producer time against a 90-second limit. The recording rules apply rate to each counter before aggregation so Prometheus can account for resets. They require at least five or sixty samples respectively at the assumed cadence. Query the five-minute ratio with the recorded rates.

~~~promql
iac:failed_5m / (iac:success_5m + iac:failed_5m)
  and ((iac:success_5m + iac:failed_5m) > 0)
~~~

With no denominator the expression returns no series. Inspect freshness, sample coverage and both rates to distinguish idle from unknown. The missing-input alert watches the expected prod environment. Enumerate every expected environment in a fleet. Monitor rule evaluation failures separately.

The window lengths and burn multipliers below follow the multiwindow method in [The Site Reliability Workbook, Chapter 5](https://sre.google/workbook/alerting-on-slos/). Validate these settings against your traffic before paging responders.

For a 99% objective, 14.4 times the permitted 1% failure fraction is 14.4%. The example alerts when **both** five-minute and one-hour ratios exceed 0.144 and the estimated five-minute volume is at least 20 attempts. At steady traffic, one hour at this burn consumes 2% of a 30-day budget. Rates extrapolate and can yield fractional counts. Use the ledger for exact accounting. Sparse pipelines need a separate failed-change notification and service probes because the volume guard can suppress every page.

For a classic histogram, retain the bucket boundary and separate stages. Check observation count and bucket resolution before interpreting p95.

~~~promql
histogram_quantile(0.95,
  sum by (le, environment, stage) (rate(iac_pipeline_duration_seconds_bucket[15m]))
)
~~~

For OTLP, authenticate both ends, bound queues and retries, monitor refused and dropped telemetry, and verify that an independent audit path still records failures during collector overload. Test redaction before export with synthetic markers.

## 7. Hands-on labs

### Lab A — Verify the evidence

Start at the repository root with Bash and Python 3.10+. Continue in the same shell.

~~~bash
cd infrastructure-as-code/labs/chapter-091
bash run-preflight.sh
~~~

Expect a synthetic pass, explicit rejections and 120 passing tests. The script requires exit 1 for the unsafe fixture. A malformed input returning 2 fails the exercise. The gate checks 30 declared controls, 12 metric families, the dashboard subject and ages against simulated minute 100. The separate snapshot gauge belongs to the Prometheus exercise.

### Lab B — Recalculate the budget

~~~bash
python3 - <<'LAB'
from slo_engine import assess
errors, result = assess(10000, 30, objective=0.99, window_total=100, window_errors=20)
assert not errors and result['remaining_errors'] == 70
assert result['burn_rate'] == 20
print(result)
LAB
~~~

The short window is a subset of the period. It burns at 20 times the permitted rate. Obtain the long-window result and volume before declaring a page.

### Lab C — Budget a classic histogram

~~~bash
python3 - <<'LAB'
from cardinality_gate import assess
errors, count = assess({'environment':3, 'tool':4}, targets=2, finite_buckets=7)
assert not errors and count == 240
assert assess({'trace_id':1})[0]
print(count)
LAB
~~~

Each of 24 label combinations produces seven finite buckets, the positive infinity bucket, sum and count. This estimate excludes optional created series, extra labels and churn. Compare it with observed series before rollout.

### Lab D — Break a dashboard and test alerts

~~~bash
python3 - <<'LAB'
from dashboard_gate import assess
from telemetry_gate import read, DASH
report = read(DASH)
assert not assess(report)
report['panel_minutes']['dbre'] = 94
assert assess(report)
print('Stale DBRE section blocked')
LAB
~~~

The oldest section is six minutes old despite a summary claiming two. The report models dashboard coverage. It cannot verify Grafana rendering or alert delivery.

With promtool on PATH (tested with 2.53.3), run the native suite separately.

~~~bash
promtool check rules rules.yml
promtool test rules rules.test.yml
~~~

Expect nine valid rules and a successful test run. Inspect [the 14 cases](../labs/chapter-091/rules.test.yml). Compare the brief spike with sustained failure, then compare idle with absent. Only absent should fire the missing-input alert in that pair.

### Lab E — Authorized native staging validation (not executed)

Deploy a pinned OpenTelemetry Collector and Prometheus/Grafana in isolated staging. Instrument CI pipelines and Terraform/OpenTofu wrappers without exposing plan/state secrets. Induce a failed policy test, state-lock contention, GitOps drift and safe test-only DB restore. Verify trace correlation, metric cardinality, ingestion delay, alert routing, measured RPO/RTO and audit retention. Roll back the staging changes and obtain SRE/DBRE/security approval.

## 8. Production incident simulations

| # | Scenario | First action |
|---|---|---|
| 1 | Terraform apply latency exceeds deployment SLO | Separate queue, lock and provider latency by stage and check recent changes. |
| 2 | Terraform plan reports unexpected destructive action | Stop apply and identify replacement paths in the reviewed plan. |
| 3 | OpenTofu state lock wait spikes | Find the owning run and confirm writer status before any unlock. |
| 4 | State backend read latency degrades | Compare backend latency with object-store errors and network timings. |
| 5 | Terraform provider API returns 429 | Reduce concurrency and respect provider retry guidance. |
| 6 | Provider authentication expires during apply | Pause retries and reconcile completed resources before renewing access. |
| 7 | Pulumi preview disagrees with deployed resources | Compare live resource properties with stack state and approved code. |
| 8 | CloudFormation stack update stalls | Read stack events to locate the waiting resource and timeout. |
| 9 | Azure Bicep what-if omits changed property | Query the missing property through the resource API. |
| 10 | Ansible playbook fails halfway through fleet | Pause the next batch and inventory changed versus untouched hosts. |
| 11 | Terratest ephemeral environment leaks resources | Compare the lease manifest with tagged resources before cleanup. |
| 12 | Molecule idempotence regression | Diff changed tasks on a second converge against the same inputs. |
| 13 | GitHub Actions runner queue saturates | Separate queued jobs by runner label and available capacity. |
| 14 | GitLab pipeline artifact upload fails | Verify storage quota, job credentials and artifact integrity before promotion. |
| 15 | OIDC token audience mismatch | Compare expected audience with redacted identity claims. |
| 16 | Policy evaluation latency breaches budget | Separate bundle loading, external lookups and evaluation latency. |
| 17 | OPA decision logs stop flowing | Compare decision counts with received events and inspect the export queue. |
| 18 | Sentinel deny rate suddenly drops | Check enforcement mode and run a known denial in staging. |
| 19 | AWS CloudTrail ingestion lag increases | Compare event and delivery timestamps with trail delivery errors. |
| 20 | Azure Activity Log export stops | Check diagnostic settings and destination access using a recent event. |
| 21 | GCP Audit Log sink fails | Inspect sink filters and the destination writer identity. |
| 22 | AWS Config recorder disabled | Determine which resource classes and intervals are uncovered. |
| 23 | Azure Policy assignment scope changes | Diff inherited assignments and affected exclusions. |
| 24 | GCP Org Policy constraint bypass | Compare effective constraints at organization, folder and project levels. |
| 25 | EKS Kubernetes audit logs disabled | Record the audit gap and inspect control-plane log configuration changes. |
| 26 | AKS workload identity errors surge | Verify service account subject and federated credential binding. |
| 27 | GKE node pool reconciliation fails | Inspect node pool operation errors, quota and subnet capacity. |
| 28 | Argo CD application stays OutOfSync | Compare desired revision with live differences before retrying sync. |
| 29 | Flux source controller reconciliation loops | Inspect source readiness, fetch errors and observed artifact revision. |
| 30 | Kubernetes admission webhook times out | Check endpoint health, certificate validity and timeout behavior. |
| 31 | Prometheus metrics endpoint disappears | Compare target discovery, scrape errors and the last successful sample. |
| 32 | OpenTelemetry collector memory limit hit | Check refused telemetry and processor memory against container limits. |
| 33 | OTLP exporter returns backpressure | Inspect downstream saturation and queue growth before increasing retries. |
| 34 | Metric cardinality explosion from resource IDs | Contain the emitting job and remove resource IDs at instrumentation. |
| 35 | Tracing samples omit failed deployments | Recover the event from independent logs and review sampling decisions. |
| 36 | Dashboard shows stale telemetry as healthy | Compare panel timestamps with the source heartbeat and disable stale success indicators. |
| 37 | Alert rule fires during planned maintenance | Confirm the window, scope and real user impact before silencing. |
| 38 | Alert routing sends DBRE incident to wrong team | Trace route matchers with a test event and contact DBRE directly. |
| 39 | SLO burn-rate alert remains suppressed | Check silence expiry, inhibition and whether both windows still breach. |
| 40 | Drift detection misses unmanaged resources | Compare independent inventory with managed state and declared exclusions. |
| 41 | Drift scanner has stale credentials | Verify read access and rerun a complete scan after credential renewal. |
| 42 | Remediation controller performs repeated rollbacks | Pause the loop and identify competing sources of desired state. |
| 43 | Auto-remediation attempts database replacement | Block the replacement and require DBRE review of recovery evidence. |
| 44 | PostgreSQL replication lag exceeds SLO | Compare write, send and replay progress against application read freshness. |
| 45 | Aurora latest restorable point falls behind RPO | Compare latest restorable time with the outage boundary and test an isolated restore. |
| 46 | RDS storage IOPS saturates | Correlate queue depth and latency with provisioned IOPS and workload. |
| 47 | MongoDB replication majority unavailable | Check voting members and connectivity before attempting topology changes. |
| 48 | MongoDB oplog window shrinks | Compare the oldest retained operation with the slowest secondary. |
| 49 | Redis failover increases client errors | Check topology discovery, reconnect delays and write retry safety. |
| 50 | Redis eviction spikes after configuration drift | Compare eviction policy and memory ceilings with working-set growth. |
| 51 | Kafka/MSK ISR drops below minimum | Identify under-replicated partitions and broker health before changing durability settings. |
| 52 | Kafka consumer lag increases after IaC update | Separate changes in input rate, processing rate and rebalances. |
| 53 | Elasticsearch search thread pool rejects requests | Correlate per-node rejections with shard fan-out and slow queries. |
| 54 | OpenSearch shard allocation stalls | Inspect allocation explanations, disk watermarks and recovery bandwidth. |
| 55 | Snowflake warehouse queue time increases | Separate warehouse provisioning delay from concurrency queues. |
| 56 | Snowflake CDC reconciliation diverges | Compare source offsets and target keys before replaying records. |
| 57 | Multi-region failover RTO exceeds objective | Break down detection, fencing, promotion and client recovery time. |
| 58 | Evidence retention expires prematurely | Preserve remaining records and compare lifecycle settings with retention requirements. |
| 59 | FinOps budget alarm misses orphan resources | Reconcile untagged billed inventory against leases and alarm scope. |
| 60 | Incident timeline has inconsistent timestamps | Normalize timestamps to UTC and preserve original clock offsets. |

## 9. Production runbooks

**R1 — Deployment failure**

Freeze expansion. Match the failed run to the approved digest and actual target. Resume after a reviewed diff and healthy probes.

**R2 — State contention**

Identify the lock owner and active writer. Serialize competing jobs. Verify the next plan against current state.

**R3 — Cloud audit**

Compare native events with archive arrivals. Restore delivery and reconcile the gap by event ID.

**R4 — OpenTelemetry**

Inspect refused records, queue depth and downstream availability. Send a sanitized canary and verify arrival without sensitive fields.

**R5 — Prometheus**

Check target discovery, scrape timestamps and rule health. Confirm both terminal counters and the ledger heartbeat before using the ratio.

**R6 — SLO alerts**

Recompute both windows and volume. Check routing and silences. Verify delivery and resolution with the on-call owner.

**R7 — Kubernetes and GitOps**

Compare desired revision, controller conditions and admission events. Verify workload readiness and a service request after reconciliation.

**R8 — PostgreSQL and Aurora**

Restore to an isolated target. Compare recovered transaction time with outage time, then time successful application recovery. Escalate either missed objective.

**R9 — MongoDB, Redis and Kafka**

Check voting majority, client reconnects and in-sync replicas respectively. Verify acknowledged writes and downstream reads before closure.

**R10 — Search and Snowflake**

Isolate shard pressure or warehouse queuing. Compare representative query latency and result completeness with the baseline.

**R11 — Drift**

Confirm a fresh complete scan and authorized target. Obtain review for any corrective change. Re-scan and verify service health.

**R12 — Handoff**

Record the UTC timeline, impact, evidence gaps, remaining budget and responsible owners. Require independent review before closing recovery claims.

## 10. Troubleshooting

| Symptom | Investigation | Response |
|---|---|---|
| No traces for failed deploy | sampling, exporter errors, missing span context | preserve logs; fix propagation/export |
| Prometheus OOM | series cardinality and scrape churn | remove unbounded labels, enforce budgets |
| Green dashboard, stale data | last sample timestamp, collector outage | mark UNKNOWN and page telemetry owner |
| Alert fatigue | thresholds, burn windows, route labels | calibrate against SLO and incident history |
| Terraform plan slow | lock, API 429, refresh latency | inspect state/provider spans and quotas |
| GitOps OutOfSync | revision, permissions, controller errors | reconcile approved source |
| DBRE restore SLA fails | KMS, backup age, WAL/oplog, bandwidth | invoke DR and measure real RPO/RTO |
| Sensitive data in telemetry | log fields, spans, exporters | revoke, redact, contain and audit |

## 11. 100-point acceptance

| Domain | Points |
|---|---:|
| Enterprise observability architecture and trust | 15 |
| Metrics/logs/traces/events and correlation | 20 |
| SLIs/SLOs, burn-rate alerts and error budgets | 20 |
| Offline labs, negative tests and cardinality | 20 |
| DBRE recovery and cross-platform dashboards | 15 |
| Incident runbooks, audit and sign-off | 10 |
| **Total** | **100** |

**Pass >=85 with zero critical failures.** Critical: telemetry leakage, stale dashboards falsely marked healthy, missing audit, unapproved destructive remediation, fabricated restore evidence, RPO/RTO failure or uncontrolled series explosion. Production acceptance requires native evidence and independent SRE/DBRE/security sign-off.

> **Operational check.** Calculate rate on each counter series before aggregating. Otherwise resets in individual series can be hidden. [PromQL functions and resets](https://prometheus.io/docs/prometheus/latest/querying/functions/).

## Official references

- [PromQL functions and resets](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Vector operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Instrumentation](https://prometheus.io/docs/practices/instrumentation/)
- [Histograms](https://prometheus.io/docs/practices/histograms/)
- [Google SRE burn-rate alerts](https://sre.google/workbook/alerting-on-slos/)
- [Collector resiliency](https://opentelemetry.io/docs/collector/resiliency/)
- [Sensitive attributes](https://opentelemetry.io/docs/security/handling-sensitive-data/)
- [Grafana No Data and Error states](https://grafana.com/docs/grafana/latest/alerting/fundamentals/alert-rule-evaluation/nodata-and-error-states/)
- [PromQL staleness](https://prometheus.io/docs/prometheus/latest/querying/basics/)

[← 090](090-enterprise-iac-testing-compliance-drift-audit-reliability-capstone.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 091](../labs/chapter-091/) · [092 →](092-iac-drift-observability-state-reconciliation-change-intelligence-automated-detection.md)
