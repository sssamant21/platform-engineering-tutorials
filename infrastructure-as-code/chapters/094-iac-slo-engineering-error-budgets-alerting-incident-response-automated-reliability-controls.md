# Chapter 094 — IaC SLO Engineering, Error Budgets, Alerting, Incident Response and Automated Reliability Controls

[← 093](093-iac-incident-correlation-root-cause-analysis-change-failure-detection-reliability-engineering.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 094](../labs/chapter-094/) · [095 →](095-enterprise-iac-observability-drift-slo-incident-response-reliability-acceptance-capstone.md)

**Part 19 — Observability and Drift · Chapter 094/120 · SRE / DevOps / DBRE**

> **Evidence boundary:** The Python labs are executable offline exercises using synthetic data. They do not execute Terraform/OpenTofu, query Prometheus, send Alertmanager notifications, control Kubernetes, or restore a database. Native integrations, live paging and RPO/RTO acceptance require authorized staging tests.

## 1. Outcomes

A staging rollout has used 20% of its 30-day error budget. In the last five minutes, 15 of 1,000 payments failed. Would you expand the rollout?

First check the one-hour window. A five-minute burn of 15 times the permitted rate is serious, but the fast page requires both windows. During the investigation, hold expansion if the canary is harming users. In the [lab](../labs/chapter-094/README.md), calculate the remaining budget, trigger both page paths, break the telemetry feed and verify the proposed change decision.

## 2. Enterprise architecture

| Responsibility | Inputs and outputs | Failure response |
|---|---|---|
| Service owner | Defines eligibility, failure criteria, scope and objective | Reject ambiguous denominators |
| Telemetry team | Collects request outcomes, source timestamps and coverage | Report missing or stale observations |
| SRE | Reviews alert conditions, routing and notification receipts | Escalate a failed delivery through an independent channel |
| Platform team | Binds the decision to a reviewed revision, plan, run and target | Block a mismatched or unreviewed release |
| DBRE | Checks recovery point, consistency and application readiness | Quarantine stateful changes until recovery is demonstrated |
| Incident commander | Coordinates containment, exceptions and handoff | Record decision owner, scope, expiry and restart conditions |

Separate the evidence producer from the release decision. Preserve raw observations under access control. Keep credentials and state out of logs, and keep high-cardinality run IDs out of metric labels. Correlate through restricted event records. A green CI job establishes only the checks it actually performed.

## 3. SLI and SLO engineering

### 3.1 Define the population before the target

A service level indicator (SLI) measures behavior. A service level objective (SLO) sets a target over a defined window. For this exercise, count one terminal outcome for each eligible payments request at the service boundary. Include timeouts and server failures. Exclude health probes and avoid counting internal retries as separate user requests. Record how client retries and partial results are treated.

| Indicator | Numerator | Denominator |
|---|---|---|
| Request availability | Successful eligible requests | Eligible requests |
| Latency compliance | Eligible requests completing successfully within the threshold | Eligible requests including timeouts |
| Deployment success | Approved attempts that reached verified readiness | Eligible approved attempts |
| Change failure rate | Deployments requiring immediate intervention | Distinct eligible production deployments |
| Drift scan freshness | Checks completed by deadline | Scheduled checks due |
| Telemetry coverage | Fresh observations | Expected observations |

Aggregate counts before computing ratios. Averaging instance percentages gives a lightly loaded instance the same weight as a busy one. Use histogram buckets or request records for latency compliance. Averages of p95 values do not give the fleet p95. Monitor scan completion and actual change detection delay separately.

### 3.2 Calculate the request budget

For target S, eligible requests N and bad outcomes B, the budget is N × (1 − S). Subtract B to find the remaining allowance. Divide B by the allowance to get consumption. For any trailing window, divide its bad fraction by (1 − S) to obtain its burn rate.

At 99.9% over one million requests, 1,000 failures are allowed. With 200 failures, availability is 99.98%, consumption is 20% and 800 remain. At exactly 1,000 failures the objective is still met, but no allowance remains. The lab holds discretionary changes at that boundary. Keep negative remaining values visible after a breach.

The window lengths and burn multipliers below follow the multiwindow method in [The Site Reliability Workbook, Chapter 5](https://sre.google/workbook/alerting-on-slos/). Validate these settings against your traffic before paging responders.

A continuous time-based 99.9% objective permits 43.2 minutes of downtime in 30 days. A request objective depends on traffic. If traffic is uniform, 14.4 times normal burn for one hour consumes about 2% of a 30-day budget. Six times normal for six hours consumes about 5%. Use actual counts when demand varies.

### 3.3 Choose a response

These are example thresholds for a 30-day objective. Each pair uses the same service, environment, population and end time. Each window needs at least 100 requests. Adjust that floor after examining traffic and the cost of missed incidents.

| Condition | Response |
|---|---|
| 5m and 1h both at least 14.4× | PAGE |
| 30m and 6h both at least 6× | PAGE |
| No page, complete data, 6h and 3d both at least 1× | TICKET |
| No page and any required window missing, stale or too sparse | UNKNOWN |
| Complete data below these conditions | OK |

A confirmed page takes priority. An unrelated missing window also triggers a telemetry alert in Prometheus. A stale feed cannot establish a valid page from stale values. A low-volume service needs independent probes and an escalation path for critical single failures. Investigate direct reports of impact regardless of thresholds.

### 3.4 Read the Prometheus rule

The [rule group](../labs/chapter-094/rules.yml) consumes three custom gauges from one ledger exporter. For each window, publish the computed burn, eligible request count and Unix window end together. The exporter must calculate all windows from one consistent snapshot and advance the end timestamp only after collecting complete data.

~~~promql
(iac:burn{window="5m"} >= 14.4)
and ignoring(window)
(iac:burn{window="1h"} >= 14.4)
~~~

The expression matches service and environment while allowing the window labels to differ. The rules reject future or older-than-five-minute observations, require same-scrape inputs and retain the latest common end among valid samples. A mismatched older window drops out. The rule group expects staging payments only. Enumerate each expected target independently in a fleet and monitor evaluator health outside this rule group.

The [routing example](../labs/chapter-094/alertmanager.yml) exercises receiver selection only. Its receivers contain no notification integrations. Never deploy it as a working paging configuration. Test real delivery, acknowledgement, escalation and resolution using authorized staging contacts before relying on an alert.

## 4. Safe reliability automation

| Decision | Conditions | Operator action |
|---|---|---|
| QUARANTINE | Invalid input, unavailable telemetry, missing state preservation, high or critical risk, destructive or database operation | Stop automation and request specialist review |
| HOLD | Page, ticket, exhausted budget, critical incident, unhealthy SLO, missing approval, production target or medium risk | Resolve the blocker or follow an independently reviewed exception process |
| PROCEED | Approved low-risk nonproduction change with valid evidence, healthy service and remaining budget | Recommend a limited canary |

The outer gate rejects inconsistent records before issuing advice. No decision invokes apply, rollback or destroy. In production, compare canary and control over equivalent traffic and duration. Check application errors, latency, replication and saturation. Stop expansion on regression. A rollback requires a compatible revision and an assessment of state and schema changes. Bound retry attempts and record cooldown and ownership to prevent repeated reversals.

For incident response, record first impact, detection, notification, acknowledgement, mitigation and verified recovery separately. The recovery point objective limits acceptable data loss. The recovery time objective limits service interruption. Compare the last verified transaction with outage onset and check the first sustained successful application response. A completed backup alone cannot establish either result.

## 5. Hands-on labs

### Lab A — Run the gate

From the repository root, use Bash and Python 3.10+ and keep the same shell for subsequent steps.

~~~bash
cd infrastructure-as-code/labs/chapter-094
bash run-preflight.sh
~~~

Expect a synthetic pass, deliberate rejection of the unsafe record and 138 passing tests. The gate returns 0 for acceptance, 1 for rejection and 2 for invalid invocation or unreadable primary input. The negative check requires 1. The offline wrapper checks 34 control declarations and cross-checks the observation, burn and change fixtures. These records cannot authenticate themselves.

### Lab B — Recalculate the budget

~~~bash
python3 - <<'LAB'
from reliability_gate import ROOT, read
from slo_math import calculate
o = read(ROOT / 'observations.json')
errors, m = calculate(o['period_requests'], o['period_bad'], windows=o['windows'])
assert not errors and m['remaining_bad'] == 800
print(m['burn_rates'])
LAB
~~~

The healthy fixture has zero bad requests in five minutes and 25 in 50,000 over six hours. The six-hour burn is 0.5×. For trailing windows ending together, both successful and failed counts must be nondecreasing as the window grows.

### Lab C — Reproduce the opening incident

~~~bash
python3 - <<'LAB'
from slo_math import calculate
from alert_policy import classify
from change_gate import decide
from reliability_gate import ROOT, read
windows = {'5m':[1000,15], '30m':[5000,75], '1h':[10000,150],
           '6h':[50000,150], '3d':[250000,150]}
errors, m = calculate(1000000, 200, windows=windows)
assert not errors
alert = classify(m['burn_rates'], {k:v[0] for k,v in windows.items()})
decision = decide(read(ROOT / 'change-safe.json'), alert=alert,
                  budget_exhausted=m['exhausted'])
assert (alert, decision) == ('PAGE', 'HOLD')
print(alert, decision)
LAB
~~~

Both fast windows burn at 15×. The remaining 800 requests do not justify expanding this canary. Compare old and new revisions, check database health and notify incident command.

### Lab D — Challenge the evidence

~~~bash
python3 -m unittest test_integration.Gate.test_exhausted test_integration.Gate.test_forged_burn test_integration.Gate.test_recovery test_integration.Alerts.test_missing
~~~

At simulated minute 100 the observation is two minutes old. A test alert fired at 80 and arrived at 81. A separate recovery record shows a verified data point at 5, outage at 10 and readiness at 40. The five-minute data gap and 30-minute interruption are synthetic. The lab uses integer minutes and whole percentage points for summary claims. Production decisions should use unrounded counts and timestamps.

### Lab E — Test alerts and routes

With promtool and amtool on PATH, run the native checks separately.

~~~bash
bash run-rules.sh
~~~

Expect six valid rules, 16 scenarios and five route matches. The DBRE match requires both team=dbre and severity=page. Test an unmatched label set to verify the fallback. The local exercise sends no notifications.

### Lab F — Authorized staging drill

Establish baseline traffic and a rollback owner. Inject bounded failures into an isolated canary, record both window values and verify that promotion stops. Check the alert receipt independently. Interrupt the test exporter and verify the unknown state. Restore the feed, verify readiness and retire owned test resources. For a database exercise, use an isolated restore target, reconcile transaction IDs and time application probes. Attach measured results to the [assessment](../labs/chapter-094/acceptance.md).

## 6. Sixty production incident simulations

| # | Scenario | First action |
|---|---|---|
| 1 | Terraform apply duration breaches deployment SLO | Separate queue, lock and provider time before extending the rollout. |
| 2 | OpenTofu state lock contention exhausts change window | Identify the current writer and defer conflicting work until the lease clears. |
| 3 | Provider 429 errors drive deployment failure rate | Inspect retry volume and provider quotas before reducing concurrency. |
| 4 | Terraform plan replacement exceeds blast-radius policy | Hold the plan and enumerate replacements and dependent objects. |
| 5 | Pulumi preview fails to detect downstream outage | Compare provider results with independent application probes. |
| 6 | CloudFormation rollback stalls after timeout | Identify the blocking stack event and check rollback permissions. |
| 7 | Azure Bicep what-if reports unsafe resource deletion | Inspect effective deletion scope and dependencies before deployment. |
| 8 | GCP API quota causes partial deployment | Inventory completed operations and reconcile quota before retrying. |
| 9 | Ansible rollout causes 5xx spike | Pause the next batch and compare error rates by host revision. |
| 10 | GitHub Actions OIDC token expires mid-deployment | Establish which operations completed before renewing the job identity. |
| 11 | GitLab CI job retries double-count change attempts | Deduplicate replayed events by deployment identity and recompute the cohort. |
| 12 | Prometheus scrape target disappears during outage | Check discovery and scrape errors and confirm impact through independent probes. |
| 13 | OpenTelemetry collector drops deployment spans | Inspect refused spans and queue saturation and preserve source logs. |
| 14 | SLO dashboard silently uses stale series | Compare the producer timestamp with the panel refresh time. |
| 15 | Error budget calculation uses wrong denominator | Reconstruct eligible requests using the documented exclusions. |
| 16 | Burn-rate alert fires on one low-volume error | Check request count, impact and synthetic probes before changing thresholds. |
| 17 | Critical burn-rate alert never reaches on-call | Trace the firing event through routing, receiver delivery and acknowledgement. |
| 18 | Alertmanager inhibition suppresses DBRE incident | Inspect source and target matchers and restore necessary DBRE escalation. |
| 19 | Paging route points to off-duty responder | Verify the current schedule and test the secondary escalation path. |
| 20 | Canary analysis ignores database latency | Check query latency, waits and replication against the control group. |
| 21 | Progressive rollout advances despite SLO failure | Pause expansion and inspect the exact decision and evidence consumed. |
| 22 | Rollback trigger references outdated revision | Match the proposed rollback digest to the last verified compatible release. |
| 23 | Automatic rollback attempts destructive database change | Block the rollback and require DBRE review of schema and restore safety. |
| 24 | State backend loses consistency during recovery | Stop competing writers and preserve backend versions and lineage. |
| 25 | Terraform force-unlock collides with active apply | Locate the active writer and prevent additional state changes. |
| 26 | Policy-as-code evaluation becomes unavailable | Block promotion until a trusted policy decision is available. |
| 27 | OPA deny enforcement is downgraded to audit | Exercise a known denial and verify the actual admission mode. |
| 28 | Sentinel override lacks independent approval | Suspend the exception and obtain an independent review of scope and expiry. |
| 29 | AWS IAM role trust expands to untrusted repo | Restrict trust and investigate sessions issued to unexpected repositories. |
| 30 | Azure Policy assignment stops enforcing encryption | Verify assignment scope, enforcement mode and actual storage properties. |
| 31 | GCP Org Policy exception expires unnoticed | Reevaluate the effective constraint and revoke stale waivers. |
| 32 | EKS workload fails readiness after IaC change | Inspect probe failures and compare endpoints across revisions. |
| 33 | AKS CNI regression causes pod network errors | Test DNS and service connectivity from affected and unaffected node pools. |
| 34 | GKE autoscaler hits regional quota | Check pending pods and available regional capacity before rescheduling. |
| 35 | Argo CD application stuck OutOfSync | Compare the desired revision and live diff before initiating sync. |
| 36 | Flux controller loops on invalid desired state | Correct the protected source and verify a stable reconciliation cycle. |
| 37 | Kubernetes admission webhook latency breaches SLO | Check webhook dependency latency and timeouts before adjusting limits. |
| 38 | PostgreSQL replication lag consumes RPO budget | Compare durable replay positions and recoverable transactions with outage risk. |
| 39 | Aurora failover exceeds RTO | Measure promotion, client reconnect and application readiness separately. |
| 40 | RDS backup retention falls below recovery policy | Confirm the required retention window and test a permitted restore point. |
| 41 | MongoDB primary election exceeds availability objective | Check voting majority, election logs and client write availability. |
| 42 | MongoDB oplog window threatens recovery point | Compare retained history with the oldest operation needed for recovery. |
| 43 | Redis eviction storm raises latency | Compare memory limits, policy and cache miss rates against baseline. |
| 44 | Redis failover creates connection failures | Inspect client topology refresh and reconnect behavior by version. |
| 45 | Kafka MSK ISR loss threatens durability | Identify affected partitions and producer acknowledgements before changing guarantees. |
| 46 | Kafka consumer lag exceeds freshness SLO | Measure event age and compare arrival rate with processing capacity. |
| 47 | Elasticsearch shard relocation saturates IOPS | Compare relocation traffic with disk latency and search rejections. |
| 48 | OpenSearch snapshot fails during DR drill | Check repository access and validate the last usable snapshot separately. |
| 49 | Snowflake warehouse queue breaches query SLO | Distinguish provisioning delay from workload contention before resizing. |
| 50 | Snowflake CDC task falls behind freshness objective | Reconcile source and target watermarks and identify missing rows. |
| 51 | Cross-region DR restores wrong encryption key | Stop cutover and verify key identity, region and restore grants. |
| 52 | SLO burn rate rises after harmless scheduled maintenance | Verify real user impact and apply only exclusions agreed before the event. |
| 53 | Low-traffic service has statistically unstable SLI | Inspect absolute failures and supplement sparse observations with independent probes. |
| 54 | Multi-window alert uses mismatched time windows | Align target, end timestamps and denominator across the intended pair. |
| 55 | Reliability gate accepts missing metric as zero | Reject the result and distinguish missing samples from a genuine zero. |
| 56 | Synthetic telemetry fixture falsely certifies live health | Withdraw the claim and require independently collected staging evidence. |
| 57 | Remediation controller repeatedly toggles resources | Stop the loop and inspect cooldown, retry limits and competing controllers. |
| 58 | Unmanaged cloud resources inflate monthly spend | Trace the owner and lease before proposing resource retirement. |
| 59 | Incident evidence timestamps conflict across sources | Preserve original offsets and flag any ambiguous event ordering. |
| 60 | Post-incident corrective action misses deadline | Escalate to the accountable owner and set a verified completion milestone. |

## 7. Twelve production runbooks

**R1 — Incident command**

Declare impact, affected targets and severity. Assign operations and communications leads and publish the next update time.

**R2 — SLI integrity**

Reconcile eligible counts with the request ledger. Verify freshness, duplicates and service scope before trusting the ratio.

**R3 — Budget pressure**

Calculate remaining allowance and both page pairs. Hold discretionary releases at exhaustion and document any approved exception.

**R4 — Delivery failure**

Check silences, inhibition and receiver errors. Use an independent escalation path and confirm the responder received the test.

**R5 — IaC change**

Match plan digest, run, account and approval. Re-plan following any state change and review destructive actions separately.

**R6 — Backend contention**

Identify active leases and competing writers. Preserve versions and verify a single writer before resuming.

**R7 — Canary regression**

Stop expansion and compare equivalent traffic. Validate rollback compatibility and observe sustained recovery before resuming.

**R8 — Kubernetes and GitOps**

Match controller revision to desired state. Verify admission, readiness and traffic after resolving any conflict.

**R9 — Cloud identity**

Confirm effective access and audit unexpected sessions. Test authorized access and expected denials after containment.

**R10 — Database recovery**

Restore to isolation, reconcile committed data and verify client access. Report measured gaps and missed objectives to DBRE.

**R11 — Data pipeline**

Trace broker durability, search availability and analytical freshness separately. Reconcile missing events before resuming consumers.

**R12 — Closure**

Confirm sustained SLI recovery, resolve notifications, remove owned resources and record follow-up owners, deadlines and evidence.

## 8. Troubleshooting

| Symptom | Check | Response |
|---|---|---|
| False SLO green | missing series, staleness, denominator | UNKNOWN; restore telemetry |
| Burn-rate noise | low request volume, short windows | sample floor, paired windows |
| Alert not delivered | route, receiver, inhibition, silence | test escalation end to end |
| CI green, customer errors | missing canary/DBRE signal | block promotion |
| Repeated rollbacks | controller retry loop, state version | circuit breaker and human review |
| Terraform state locked | active runner, backend lease | preserve evidence; coordinated recovery |
| Database RTO breach | KMS, WAL/oplog, storage, application readiness | DBRE DR command |
| Emergency exception abused | approval, TTL, compensating controls | security review and expiry |

## 9. 100-point assessment

| Domain | Points |
|---|---:|
| Enterprise architecture and SLI definitions | 15 |
| Error-budget mathematics and SLO policies | 20 |
| Multi-window alerting and delivery | 20 |
| Offline labs, negative tests and safe automation | 20 |
| DBRE recovery and incident game days | 15 |
| Runbooks, audit and independent acceptance | 10 |
| **Total** | **100** |

**Pass >=85 with zero critical failures.** Critical failures include wrong-target changes, false-green missing telemetry, undelivered critical alerts, unsafe destructive auto-remediation, unapproved rollback, or missed DBRE RPO/RTO. Operational acceptance requires native evidence, executed drills and SRE/DBRE/security sign-off.

> **Operational check.** For a multiwindow alert, require the long and short windows in each pair to breach together. Join independent fast and slow pairs with OR. [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/).

## Official references

- [Google SRE on implementing SLOs](https://sre.google/workbook/implementing-slos/)
- [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Example error budget policy](https://sre.google/workbook/error-budget-policy/)
- [Canary releases](https://sre.google/workbook/canarying-releases/)
- [Incident management](https://sre.google/sre-book/managing-incidents/)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Vector matching](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Alertmanager routing](https://prometheus.io/docs/alerting/latest/configuration/)
- [Prometheus alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Collector resiliency](https://opentelemetry.io/docs/collector/resiliency/)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)

[← 093](093-iac-incident-correlation-root-cause-analysis-change-failure-detection-reliability-engineering.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 094](../labs/chapter-094/) · [095 →](095-enterprise-iac-observability-drift-slo-incident-response-reliability-acceptance-capstone.md)
