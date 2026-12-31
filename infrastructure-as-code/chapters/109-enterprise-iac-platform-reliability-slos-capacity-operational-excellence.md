# Chapter 109 — Enterprise IaC Platform Reliability, SLOs, Capacity and Operational Excellence

[← 108](108-enterprise-iac-multi-tenancy-governance-rbac-policy-enforcement-at-scale.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 109](../labs/chapter-109/) · [110 →](110-enterprise-iac-platform-engineering-governance-reliability-acceptance-capstone.md)

**Part 22 — Enterprise Platforms · Chapter 109/120 · Enterprise SRE/DBRE**

> **Verification boundary:** The included Python evaluator uses synthetic SLI inputs. It neither queries Prometheus nor deploys infrastructure. Authored tests, live recovery, operational acceptance and production SLO evidence must be independently verified.

## 1. Objectives and prerequisites
Operate an enterprise IaC platform as a production service, with measurable reliability across self-service portals, service catalogs, Terraform/OpenTofu plan/apply pipelines, state backends, policy-as-code, GitOps reconciliation, Kubernetes clusters and DBRE provisioning. Define SLIs/SLOs, error budgets, capacity forecasts, toil reduction, incident management, disaster recovery and operational acceptance.

Prerequisites: Chapters 106–108, Prometheus/OpenTelemetry, Kubernetes, GitOps, Terraform/OpenTofu state, incident command, SRE SLOs, DBRE backup and recovery.

## 2. Reliability architecture
| Stage | What the user experiences | Evidence to collect |
|---|---|---|
| Portal and identity | Can I submit a valid request? | External probe and accepted request ID |
| Policy and queue | Is the decision timely and is a worker available? | Decision, queue age and reserved slots |
| Execution and state | Did one authorized change complete? | Plan digest, lock owner, state version and provider events |
| Delivery and recovery | Is the service usable and recoverable? | GitOps health, application probe and isolated restore result |

Follow one request across these boundaries. A green CI job can still leave an unhealthy workload.

The platform is a dependency of delivery pipelines and recovery operations. A broken state backend or policy engine can block incident remediation even when existing applications continue serving traffic. Track **platform availability** separately from **application availability**.

## 3. Service-level indicators and objectives

| User journey | SLI | Illustrative SLO |
|---|---|---|
| Catalog discovery | successful catalog responses / valid requests | 99.9% / 30 days |
| Template generation | successful template runs / valid requests | 99.5% / 30 days |
| Plan pipeline | valid plans completing within 10 min | 99% / 30 days |
| Apply pipeline | approved applies succeeding without platform error | 99% / 30 days |
| State backend | successful state operations / valid operations | 99.99% / 30 days |
| Policy service | valid policy decisions within 2 sec | 99.9% / 30 days |
| GitOps | desired-state convergence within 10 min | 99% / 30 days |
| DBRE provisioning | requests provisioned and verified within tier target | tier-specific |

All targets are examples requiring business approval and baselines. Exclude user-invalid requests from platform error rate, but **do not** silently exclude policy engine outages, runner starvation, state errors or missing audit records.

### Define the population before calculating availability

For catalog requests, count each eligible logical request once at the gateway, including timeouts. Classify a correct response within the agreed deadline as good. Count other eligible outcomes as bad. Deduplicate internal retries. Reconcile gateway counts with an independent probe and request ledger so an upstream outage cannot disappear from the report. Define how requests crossing the window boundary are finalized. A timely, correct policy denial can be a good policy decision even when no resource is created.

For plans, measure from acceptance through queue wait to a successful plan. Use all eligible plans as the denominator and count missed deadlines as failures. A p95 over completed jobs alone misses jobs that never finish. Track unfinished work and the age of the oldest queued request separately.

### Error budget

For a 30-day window with N eligible requests and objective S expressed as a fraction, budget B = N × (1 − S). With F failures, the remaining budget is B − F and the window burn rate is F / B when B is positive. Only whole failures can occur. Compare against the unrounded budget before rounding for display.

| Eligible requests | Objective | Failures | Availability | Remaining | Routine change review |
|---:|---:|---:|---:|---:|---|
| 100,000 | 99.9% | 20 | 99.98% | 80 | Eligible if other checks pass |
| 100,000 | 99.9% | 100 | 99.90% | 0 | Hold, objective met exactly |
| 100,000 | 99.9% | 101 | 99.899% | −1 | Hold, objective missed |

This lab requires positive headroom for routine changes. A 100% target always requires a separate review because its budget is zero and burn is undefined. Keep an audited emergency process for authorized security and recovery changes. With zero requests, report insufficient traffic and inspect independent probes.

## 4. Observability implementation

Propagate trace context across asynchronous steps. Correlate request, change, plan and run identifiers in restricted logs or traces. Avoid these high-cardinality values in metric labels. Keep secrets, state contents and sensitive inputs out of telemetry.

The lab expects one catalog population. Initialize both good and bad counters at zero for each exporter and increment exactly one per eligible outcome. Filter by the same journey and eligibility on both sides. Apply rate before aggregating so individual counter resets are visible. The [recording rules](../labs/chapter-109/rules.yml) compute the bad fraction for five minutes and one hour. After loading the rules, graph availability with this query.

```promql
100 * (1 - catalog:bad_ratio_5m)
```

At one successful request per minute, both success and total rates are about 0.0167/s. Clamping the denominator to 1 would report about 1.67% success instead of 100%. These rules leave idle intervals empty. A separate alert detects a globally absent outcome over five minutes. CatalogOutcomeIncomplete checks each observed label set except outcome. Both counters need enough samples for a rate in the last five minutes. If either is missing or too sparse, both ratios are withheld and the fast page cannot fire. Treat the ticket as an evidence gap and check independent service probes immediately. This check cannot establish a complete hour of history. Check expected exporter inventory, scrape health and freshness separately. A single working exporter can mask another exporter going offline.

The window lengths and burn multipliers below follow the multiwindow method in [The Site Reliability Workbook, Chapter 5](https://sre.google/workbook/alerting-on-slos/). Validate these settings against your traffic before paging responders.

For a 99.9% objective, the fast page requires both windows to exceed 14.4 × 0.001 = 1.44% bad requests. At steady traffic that rate consumes about 2% of a 30-day budget in one hour. A newly started rule can evaluate with partial history. Verify coverage before trusting it. Evaluate slow burns separately, for example 6× over both six hours and 30 minutes. At low volumes inspect counts and synthetic probes before paging. The lab includes a fast page and two telemetry tickets. A missing outcome can trigger both tickets. Group related notifications in the receiver.

Compute the 30-day report from reconciled events. Averaging five-minute percentages gives quiet and busy periods equal weight. For classic histograms, preserve the bucket boundary when aggregating a single journey.

```promql
histogram_quantile(
  0.95,
  sum by (le) (rate(platform_provision_duration_seconds_bucket{journey="provision"}[5m]))
)
```

Place buckets around the deadline. The percentile is an estimate. Use an explicit deadline bucket and eligible request counts for a threshold SLI, accounting for timeouts outside the histogram.

## 5. Capacity and performance engineering
- Forecast plan/apply arrivals, concurrency, runner slots, queue wait, API throttling and state backend throughput.
- Segment workload by environment, tenant, region, template and database complexity.
- Reserve incident-response capacity and avoid letting bulk developer requests starve emergency recovery.
- Use autoscaling runners with concurrency limits, budget controls, ephemeral credentials and cleanup.
- Rate-limit expensive cloud APIs and provider retries with jitter; avoid thundering herds.
- Capacity-test control-plane dependencies including identity provider, artifact registry, policy service, backend locks and GitOps controllers.
- Model N-1 resilience and regional failover capacity; reserve DBRE recovery IOPS and network bandwidth.

### Worked example for runner capacity

One slot processes one job at a time. At 120 jobs/hour and 180 seconds of mean occupied time per job, average demand is 120 × 180 / 3,600 = 6 busy slots. At 75% target utilization, provide at least 8 ordinary slots. Reserve 2 additional slots for recovery and allow for losing a 4-slot worker. The minimum is **14 installed slots**. Round up to 16 if every worker has four slots.

At 121 jobs/hour the model needs 15 slots before worker rounding. Replay a burst and a worker loss together. Verify queue deadlines, emergency dispatch and provider throttling. This average-load estimate cannot predict tail latency or guarantee recovery. For a regional loss, substitute the entire lost pool and include redirected demand.

## 6. Reliability guardrails and change safety
Require pinned modules/providers, reviewed plans, policy pass, cost estimation, scoped credentials, immutable audit events and state locking. For critical changes use staged rollouts, maintenance windows, canary deployments, SLO gates, abort conditions and rollback. Never bypass security policy or DBRE recovery requirements solely to improve deployment success metrics.

## 7. Lab A — Offline platform reliability evaluator

From the repository root, use Python 3.10 or later. The [example](../labs/chapter-109/example.py) supplies synthetic data to the [evaluator](../labs/chapter-109/reliability_gate.py). No credentials are required.

```bash
cd infrastructure-as-code/labs/chapter-109
python3 example.py
```

Expect REVIEW_READY with 80 requests remaining and 0.2× burn, then NO_GO with only budget_headroom failed, followed by a minimum of 14 slots. The script prints examples and exits normally even for the expected denial. Never use its exit code to authorize a deployment.

The example uses a 30-day report no more than five minutes old. Its age describes report freshness, not the age of the last restore drill. Verify drill dates against the service tier separately. Runner capacity percent means utilization of usable slots. The queue, utilization and latency limits are inclusive. Managed databases require both a verified database restore and DBRE approval.

The evaluator rejects malformed values with ValueError. Missing required constructor inputs raise TypeError. Block automated promotion on either exception. For valid inputs, examine the decision and every failed check. The caller supplies thresholds and assertions here. A real service must load approved targets and database scope independently, verify evidence provenance and enforce the decision outside the requesting job.

## 8. Lab B — Automated negative tests

Stay in the lab directory. Run the Python tests, then use Prometheus promtool (retested with 2.53.3) to evaluate synthetic series locally.

```bash
python3 -m unittest discover -p 'test_*.py' -v
promtool check rules rules.yml
promtool test rules rules.test.yml
```

Expect 18 Python tests, six rules and twelve rule scenarios. Inspect [boundary tests](../labs/chapter-109/test_boundaries.py) and [series fixtures](../labs/chapter-109/rules.test.yml). Explain why a brief burst can raise the five-minute ratio without firing the page. Compare an idle exporter with a missing exporter. The former produces flat counters and the latter requires a telemetry investigation.

## 9. Lab C — Platform SLO and capacity dashboard (manual)
1. Deploy a disposable staging portal and CI workflow with synthetic service requests.
2. Instrument request success, duration, queue depth, runner utilization, state backend latency and policy decisions.
3. Generate controlled low-volume synthetic requests and record baselines; avoid production load.
4. Define recording rules, 30-day SLO dashboards and multiwindow burn-rate alerts.
5. Test a staging policy engine outage and verify fail-closed behavior with a visible alert.
6. Saturate staging runners within approved limits; measure queue wait and safe shedding.
7. Recover the service, measure detection/mitigation time and validate audit continuity.
8. Archive dashboards, traces, alerts, incident timeline and corrective actions.

## 10. Lab D — DBRE and IaC state recovery rehearsal (manual)
1. Establish a disposable staging Terraform/OpenTofu backend with versioning, encryption and locking.
2. Disable automatic runs. Preserve the current state and verify snapshot integrity, lineage, serial and resource identities. Restore a copy into a separate backend with a separate lock. A copied state can still reference the original resources. Restrict credentials to read-only staging scope, review provider and external data access and inspect the plan without applying it.
3. Interrupt a disposable runner. Fence the prior writer and reconcile provider events, state versions and lock ownership before planning again. Never blindly replay an interrupted apply or force-unlock an active writer. Stop on ambiguous ownership.
4. Provision a synthetic database via an approved module; verify credentials, backup and restore.
5. Simulate database provisioning failure; confirm the portal reports an actionable error without leaking secrets.
6. For PostgreSQL, restore a base backup and replay archived WAL to an agreed point in isolation. Use committed markers on both sides of the target to verify inclusion and exclusion. Confirm application reads, integrity and DBRE approval. A state restore alone cannot recover database rows.
7. Compare elapsed time from disruption to verified service recovery with the RTO. Compare the gap from the latest recovered committed marker to disruption with the RPO, recording marker frequency and any uncertainty. Record rollback outcomes and sanitized evidence.

## 11. Troubleshooting scenarios

| Failure | Signal | Safe response |
|---|---|---|
| Portal unavailable | synthetic probe | fail over or restore |
| Catalog stale | metadata age | reconcile owners |
| OIDC outage | authentication errors | incident escalation |
| Policy service timeout | missing decision | fail closed |
| CI runner saturation | queue depth | scale within limits |
| Queue starvation | wait histogram | reserve priority capacity |
| Cloud API throttling | 429 events | backoff and jitter |
| State backend unavailable | backend errors | recover isolated backend |
| State lock contention | lock wait | identify owner |
| Corrupt state snapshot | checksum mismatch | use verified version |
| Plan/apply mismatch | hash mismatch | stop apply |
| Provider regression | error spike | halt rollout and check state compatibility before reverting |
| GitOps reconciliation stalled | sync age | investigate controller |
| Kubernetes admission failure | deny events | correct policy |
| Secret store outage | auth/decrypt errors | invoke recovery runbook |
| Database provisioning stuck | workflow timeout | DBRE escalation |
| Backup freshness breached | missing recovery point | block acceptance |
| SLO telemetry absent | scrape gaps | restore instrumentation |
| Error budget exhausted | remaining budget ≤ 0 | review change risk |
| Audit events missing | evidence gap | halt privileged workflow |

## 12. Production runbooks

**RB-01 Platform incident command:** classify impact, appoint commander, communicate and preserve evidence.

**RB-02 Portal recovery:** validate SSO, catalog DB, ingress, dependencies and failover.

**RB-03 CI runner outage:** inspect capacity, job queues, identity and retry idempotency.

**RB-04 State backend incident:** preserve locks, validate snapshots, restore isolated state and review plans.

**RB-05 Policy service outage:** deny privileged operations until authoritative policy decisions recover.

**RB-06 GitOps recovery:** inspect controllers, projects, permissions, sync status and desired-state drift.

**RB-07 Capacity saturation:** throttle noncritical workloads, protect recovery capacity and scale safely.

**RB-08 DBRE provisioning incident:** validate backup, PITR, credentials, data integrity and service SLO.

**RB-09 Error budget breach:** assess customer impact, pause risky changes and document exceptions.

**RB-10 Operational review:** score controls, archive SLO evidence, assign remediation owners and repeat drill.

## 13. Enterprise acceptance assessment (100 points)

| Domain | Points |
|---|---:|
| Service catalog and platform ownership | 10 |
| SLI/SLO definitions and accurate measurement | 15 |
| Error budget policy and alerting | 10 |
| Capacity forecasting and runner resilience | 15 |
| IaC state availability and restore | 15 |
| Policy and identity service reliability | 10 |
| GitOps and Kubernetes recovery | 10 |
| DBRE provisioning and backup validation | 5 |
| Incident response, rollback and audit | 10 |
| **Total** | **100** |

**Acceptance:** 90+ points and mandatory proof of representative SLO measurement, state restore, policy fail-closed behavior, incident recovery, complete audit trail, and DBRE restore evidence for managed databases. Missing mandatory evidence means **NO-GO**, regardless of score.

### Operational review

Assign an owner and due date to every failed control. Track weekly manual intervention hours, repeated incident types and time spent waiting for approvals. Automate one frequent, reversible task and compare before and after for toil, failure rate and recovery time. Keep independent approval for privileged changes.

## 14. Cleanup and next chapter
Remove only approved staging resources, preserve SLO baselines, runbooks, test reports and audit evidence. Publication of this chapter is not production acceptance.

> **Operational check.** When aggregating classic histogram buckets for histogram_quantile, retain the le label. [Prometheus query functions](https://prometheus.io/docs/prometheus/latest/querying/functions/).

## 15. Official references

- [PromQL grouping and set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Google SRE — Implementing SLOs](https://sre.google/workbook/implementing-slos/)
- [Google SRE — Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Google SRE — Example error budget policy](https://sre.google/workbook/error-budget-policy/)
- [Prometheus query functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus rule unit tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Prometheus instrumentation practices](https://prometheus.io/docs/practices/instrumentation/)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [OpenTelemetry context propagation](https://opentelemetry.io/docs/concepts/context-propagation/)
- [Google SRE — Handling overload](https://sre.google/sre-book/handling-overload/)

[← 108](108-enterprise-iac-multi-tenancy-governance-rbac-policy-enforcement-at-scale.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 109](../labs/chapter-109/) · [110 →](110-enterprise-iac-platform-engineering-governance-reliability-acceptance-capstone.md)
