# Chapter 093 — IaC Incident Correlation, Root Cause Analysis, Change Failure Detection and Reliability Engineering

[← 092](092-iac-drift-observability-state-reconciliation-change-intelligence-automated-detection.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 093](../labs/chapter-093/) · [094 →](094-iac-slo-engineering-error-budgets-alerting-incident-response-automated-reliability-controls.md)

**Part 19 — Observability and Drift · Chapter 093/120 · SRE / DevOps / DBRE**

## 1. Learning objectives

At 20:00 UTC, payments start failing in staging. A payments rollout finished five minutes earlier. A billing change touched the same PostgreSQL dependency one minute earlier. An unrelated Redis change landed between them. Which investigation should start first, and what would justify a rollback?

In the [offline lab](../labs/chapter-093/README.md), reconstruct the timeline, rank competing explanations and check recovery against application and data evidence. Then calculate the change failure rate for an earlier, closed cohort. The current incident remains unattributed.

## 2. Enterprise reference architecture

| Source | Evidence to retain | Question |
|---|---|---|
| Protected Git and CI | Revision, run, ticket, approved plan digest, target | Which change was authorized? |
| Deployment and provider audit | Principal, operation, affected resource, result | What actually changed? |
| IaC backend and GitOps | State version, controller revision, reconciliation status | Did another writer modify the same object? |
| OpenTelemetry and service probes | Trace context, errors, latency, observed time | Where did requests start failing? |
| Database and recovery logs | Locks, replication, recovered commits, readiness probes | Was data consistent when service resumed? |

Use stable incident, deployment and event IDs. Record UTC event time separately from collector observation time. Retain original timestamps, offsets and source identity before normalizing. An event can arrive late or out of sequence. Preserve the raw stream and build a separate ordered view.

Restrict raw plans, state, logs and traces. Keep credentials, SQL text and sensitive payloads out of incident summaries. Use bounded service and environment labels for metrics. Verify audit sources independently because an upstream correlation ID can be supplied by an untrusted caller.

## 3. From correlation to an incident finding

### 3.1 Establish impact first

The incident commander assigns operations and communications leads. Record the first affected request, error fraction, affected users, region and current mitigation. Compare an affected cohort with a healthy cohort under similar load. Pause rollout expansion if impact is growing. Scope any controller suspension to the affected resources and assign an owner and restart condition.

### 3.2 Test competing explanations

| Hypothesis | Discriminating check | Evidence that would weaken it |
|---|---|---|
| Payments rollout changed connection behavior | Compare pool settings, connection errors and traces by revision | Old and new revisions fail equally before the rollout reaches them |
| Billing change caused database contention | Match billing sessions to PostgreSQL blockers and payment waits | Billing uses a different cluster or waits began after the payment errors |
| Traffic surge exhausted capacity | Compare request mix, queue depth and saturation across revisions | Stable demand and spare capacity during the failure |
| Telemetry failed | Compare independent synthetic probes with exporter health | Probes and application records independently confirm failed payments |

The ranking exercise matches a dependency name. Confirm the actual cluster, tenant and network path before treating it as shared infrastructure. Trace a mechanism from an observed change through the dependency to affected requests. A recovery following rollback is stronger evidence when no other intervention occurred. Record concurrent actions and residual uncertainty.

### 3.3 Decide on mitigation

For a reversible application change, verify the previous version against the current schema and use a limited rollout with stop conditions. If a rollback could replace storage, invalidate credentials or introduce a second writer, escalate to the relevant owner. Preserve state versions and recovery evidence. A ranking score never grants permission to mutate resources.

### 3.4 Separate deployment failures from request failures

Calculate availability by dividing successful requests by eligible requests. Subtract the integer failure count before dividing to preserve a rare success at high volume.

To calculate [DORA’s change fail rate](https://dora.dev/guides/dora-metrics/), start with the eligible production deployments. What fraction forced the team to intervene immediately, for example by rolling back or issuing a hotfix? Record the service, reporting window, attribution policy and review cutoff. Exclude pre-deployment failures. Collapse repeated notifications for the same deployment upstream. A distinct production deployment gets its own identity. Mark unresolved classifications as pending and report the incomplete cohort.

In this exercise, the staging deployment ledger covers 19 September through 18 October 2026 UTC, ending at midnight on 19 October. One of 50 deployments required intervention, giving **2%**. The 20:00 incident on 19 October falls outside this cohort. It cannot change that result. The staging value illustrates the calculation and carries no production performance claim.

The same period has 5 failed requests out of 10,000. Availability is 99.95%. At a 99.9% request objective the allowance is 10 failures, so 5 remain. A deployment can affect thousands of requests. Keep these denominators separate.

### 3.5 Measure recovery

| UTC | Event | Interpretation |
|---|---|---|
| 19:55 | Payments deployment recorded | Candidate A. The restored transaction watermark independently has this timestamp |
| 20:00 | First impact | Start the outage clock |
| 20:02 | Detection | Two minutes to detect |
| 20:09 | Mitigation recorded | Nine minutes elapsed. Recovery remains unconfirmed |
| 20:22 | Data verified | Reconcile transaction IDs and balances |
| 20:30 | Application ready | Thirty minutes to restore service |
| 20:40 | Stability verified | Ten further minutes of observation |

The simulated recovered point is five minutes before impact, inside the 15-minute recovery point objective. Application recovery took 30 minutes against a 60-minute recovery time objective. The fixture fields `rpo_minutes` and `rto_minutes` contain observed gaps. The policy holds the objectives. A successful restore job alone cannot establish transaction completeness or application readiness.

## 4. Practical SLO and incident signals

Track deployment outcomes, request errors, latency, database wait time, replication lag, controller revision, collector freshness and missing audit sources. Link dashboards to restricted incident records through the run ID. Use multi-window request burn alerts for user impact and a separate signal for missing telemetry.

The [recording rule](../labs/chapter-093/rules.yml) assumes one stable ledger exporter per environment and service, one-minute scrapes and two initialized counters. Increment the total once for each finalized deployment and the failed counter once for each failed member of the same cohort. Use the recorded series to inspect the rolling one-hour fraction.

~~~promql
iac:deployment_failure_ratio_1h{environment="prod",service="payments"}
~~~

The rule calculates rates before aggregation, checks scrape freshness and requires 60 samples per counter and positive activity. With no result, check the exporter, source heartbeat, sample coverage and deployment volume before classifying the period as idle. A fresh scrape can still expose stale source data. Investigate ratios outside zero to one as instrumentation errors. Use the finalized ledger for exact historical counts because rates extrapolate across scrape boundaries.

## 5. Hands-on labs

### Lab A — Run the incident gate

Start at the repository root with Python 3.10+ and Bash. Keep the same shell for subsequent steps.

~~~bash
cd infrastructure-as-code/labs/chapter-093
bash run-preflight.sh
~~~

Expect a synthetic pass, deliberate rejection of the unsafe fixture and 131 passing tests. Exit 1 means rejection. Exit 2 means invalid invocation or unreadable primary input and fails the negative check. The gate checks 32 declarations and cross-checks the timeline, candidates, recovery report and period. The offline wrapper describes a simulated staging target. The fixed evaluation time is 20:42 UTC.

### Lab B — Rank competing changes

~~~bash
python3 - <<'LAB'
from incident_gate import ROOT, read
from correlate import rank
data = read(ROOT / 'correlation.json')
errors, candidates = rank(**data)
assert not errors
print([(c['change_id'], c['score']) for c in candidates])
assert all(c['causal_proof'] is False for c in candidates)
LAB
~~~

The default window includes onset and the previous 60 minutes. Candidates must match the environment and either service or an explicitly named dependency. The lab gives three baseline points for eligibility, three for service, two for dependency and one for complete evidence. Ties use proximity and then change ID. A scores 9. C scores 5 and warrants further investigation. B is unrelated. The weights are illustrative and have no probabilistic interpretation.

### Lab C — Challenge recovery evidence

~~~bash
python3 - <<'LAB'
from incident_gate import ROOT, read, validate, POLICY
summary = read(ROOT / 'safe.json')
assert validate(summary, POLICY) == []
assert 'recovery timeline mismatch' in validate(dict(summary, rto_minutes=22), POLICY)
print('Database-only recovery claim rejected')
LAB
python3 -m unittest test_integration.Gate.test_clock_overlap test_integration.Gate.test_short_stability
~~~

The seven-stage timeline models this specific exercise. The change ID on each event identifies the investigation thread. With source errors bounded by five seconds each, two events up to ten seconds apart can have ambiguous order. The gate checks that separation for the primary deployment and onset. It also checks a two-minute ingestion limit. Production systems should preserve late events for replay and flag uncertainty.

### Lab D — Verify the two denominators

~~~bash
python3 - <<'LAB'
from incident_gate import ROOT, read
from reliability import assess
p = read(ROOT / 'period.json')
errors, metrics = assess(p['changes'], p['total_requests'], p['failed_requests'])
assert not errors
assert metrics['change_failure_rate'] == 0.02
assert metrics['error_budget_remaining'] == 5
print(metrics)
LAB
~~~

The calculator rejects duplicate deployment IDs and empty denominators. Resolve duplicates at the source before re-running it.

### Lab E — Exercise Prometheus locally

With promtool available on PATH, run the following separately from the Python preflight.

~~~bash
promtool check rules rules.yml
promtool test rules rules.test.yml
~~~

Expect one valid rule and eight passing scenarios. Compare the no-deployment case with successful deployments and an initialized failure counter. Only the latter returns zero.

### Lab F — Staging game day and postmortem

In an authorized isolated environment, record a baseline, deploy a reversible canary and a separate unrelated change, then inject a bounded failure into the canary. Verify trace continuity, independent probes, page delivery and recovery. Stop on unexpected scope or data impact. For a database exercise use a separate restore target, compare committed transactions and time application readiness. Remove owned test resources and verify the final inventory.

Write a short postmortem. Start with impact and the evidence-backed UTC timeline. State which hypotheses remain open, what mitigated impact and which controls failed to detect it. For this fixture, the defensible conclusion is that A and C merit investigation and the causal mechanism remains unknown. Assign a named owner, deadline and verification test to each corrective action.

## 6. Production SRE/DBRE incident simulations

| # | Scenario | First investigation |
|---|---|---|
| 1 | Terraform apply changes a production subnet route | Compare effective route tables and reachability from affected and unaffected subnets. |
| 2 | OpenTofu provider update causes unintended replacement | Hold rollout and compare provider locks, replacement paths and pre-change plans. |
| 3 | Remote state backend loses locking | Stop concurrent writers and preserve backend versions before restoring serialization. |
| 4 | Terraform plan is approved for wrong AWS account | Invalidate the plan and independently verify account, role and workspace. |
| 5 | Pulumi stack refresh reports deleted resources | Confirm object IDs and provider scope before accepting any refresh. |
| 6 | CloudFormation rollback gets stuck | Identify the failing logical resource in stack events and verify rollback permissions. |
| 7 | Azure Bicep deployment removes NSG rule | Inspect effective subnet and NIC rules against the approved deployment. |
| 8 | GCP IAM policy binding expands permissions | Determine inherited access and investigate activity by newly authorized principals. |
| 9 | Ansible playbook changes fleet DNS settings | Pause the next batch and compare resolver configuration and DNS probes by host. |
| 10 | Terratest teardown deletes a shared resource | Halt teardown and map missing resources to consumers and lease ownership. |
| 11 | Molecule test misses privilege escalation | Check the driver identity and add a negative privilege assertion. |
| 12 | GitLab runner credentials expire mid-deploy | Reconcile completed operations with provider audit before retrying the job. |
| 13 | GitHub Actions OIDC subject is too broad | Review subject restrictions and sessions issued to unexpected workflows. |
| 14 | CI artifact digest differs from reviewed plan | Stop promotion and compare the build artifact with the signed approval record. |
| 15 | Policy bundle changed between plan and apply | Require policy reevaluation and approval against the deployed bundle digest. |
| 16 | OPA admission webhook fails open | Check the webhook failure policy and test a known denial in isolation. |
| 17 | Sentinel policy runs in advisory mode | Verify the active policy set and whether a violating run could proceed. |
| 18 | AWS Config recorder stops reporting drift | Identify recorder gaps and compare live inventory with the last successful scan. |
| 19 | Azure Activity Log exporter loses access | Restore the destination grant and confirm a fresh exported event. |
| 20 | GCP audit log sink stops delivering | Check sink filters, writer identity and delivery errors for the affected project. |
| 21 | OpenTelemetry traces lack change ID | Use deployment logs to locate the lost propagation boundary. |
| 22 | Prometheus cardinality spike obscures incident | Identify high-growth labels and verify scrape coverage before interpreting gaps. |
| 23 | Alertmanager routes DBRE alerts to wrong team | Trace the label match and verify a test notification reaches DBRE. |
| 24 | Grafana dashboard shows stale green panels | Compare source timestamps with current time and mark stale panels unknown. |
| 25 | Argo CD sync overwrites emergency fix | Identify the controlling revision and coordinate a reviewed emergency change in Git. |
| 26 | Flux reconciliation loops after invalid commit | Inspect source status and correct the invalid revision before resuming reconciliation. |
| 27 | Kubernetes admission rejects valid rollout | Identify the rejecting policy and reproduce with a safe server-side dry run. |
| 28 | EKS node drain stalls on PodDisruptionBudget | Check healthy replicas and allowed disruptions before attempting another drain. |
| 29 | AKS CNI update breaks pod networking | Compare network paths by node pool and test DNS and service connectivity. |
| 30 | GKE service account permissions regress | Identify the workload principal and compare effective grants before and after rollout. |
| 31 | PostgreSQL WAL archive fails after IaC change | Check archive errors, last successful WAL segment and available disk headroom. |
| 32 | Aurora failover exceeds RTO | Separate promotion time from DNS convergence, client reconnect and successful requests. |
| 33 | RDS storage IOPS throttles after resizing | Compare latency and queue depth against provisioned IOPS and throughput. |
| 34 | MongoDB replica election stalls | Check voter reachability, election logs and majority availability. |
| 35 | MongoDB backup restore has missing oplog entries | Find the first missing operation and verify the latest consistent recovery point. |
| 36 | Redis ACL rotation disconnects clients | Compare client credential versions and reconnect failures by rollout group. |
| 37 | Redis maxmemory eviction policy changes | Check memory pressure, evictions and hit ratio against the prior configuration. |
| 38 | Kafka ISR falls below minimum | Identify under-replicated partitions and affected producers before changing durability settings. |
| 39 | MSK broker replacement increases consumer lag | Compare partition leadership changes, fetch errors and consumer throughput. |
| 40 | OpenSearch snapshot repository is inaccessible | Check repository permissions and verify the last independently usable snapshot. |
| 41 | Elasticsearch shard relocation saturates disks | Compare recovery throughput, disk latency and search rejections across nodes. |
| 42 | Snowflake warehouse queue grows after downsizing | Separate provisioning delay from workload queueing and compare credits consumed. |
| 43 | Snowflake CDC task silently stops | Check task history, source watermarks and target row reconciliation. |
| 44 | Cross-region failover creates dual primaries | Fence competing writers and preserve divergent transactions before rerouting clients. |
| 45 | KMS key permissions block DR restore | Verify the restore identity and key grants against the intended recovery region. |
| 46 | Unmanaged security group allows public database ingress | Contain exposure and review connection records for the affected database. |
| 47 | IAM role trust policy changes outside Git | Record effective trust and investigate newly permitted sessions. |
| 48 | Drift detector misses resource pagination | Recollect the complete scope and validate the final continuation token. |
| 49 | Remediation controller retries destructive action | Suspend the affected action and inspect the plan before permitting any retry. |
| 50 | Deployment failure rate increases after provider upgrade | Compare matched deployment cohorts by provider version, service and traffic. |
| 51 | SLO burn rate alert is suppressed | Inspect silences, inhibition and notification routes and verify with a test page. |
| 52 | Incident timeline uses inconsistent clock offsets | Keep original offsets and mark any overlapping uncertainty intervals. |
| 53 | Correlation engine joins unrelated changes | Recheck environment, service identity and actual dependency topology. |
| 54 | Causal attribution assumes temporal coincidence | Document a competing mechanism and seek independent evidence that discriminates between them. |
| 55 | Change ticket links to wrong Git commit | Invalidate approval and match the deployment to its actual protected revision. |
| 56 | Backup RPO calculated from stale metadata | Reconcile restored transactions against an independent commit watermark. |
| 57 | RTO excludes application readiness | Restart the calculation from first impact through successful application requests. |
| 58 | Ephemeral test environment exceeds budget | Stop provisioning and reconcile billed resources with lease owners. |
| 59 | Evidence signature verification is skipped | Quarantine unverified artifacts and retrieve the trusted verification record. |
| 60 | Post-incident corrective action lacks owner | Assign an accountable owner, due date and reproducible acceptance check. |

## 7. Production runbooks

**R1 — Incident command**

Declare severity and name the commander, operations lead and communications lead. Publish affected services and the next update time.

**R2 — Change identity**

Match ticket, run, digest and target with provider audit. Hold any release whose identity cannot be established.

**R3 — State integrity**

Preserve backend versions and identify active writers. Check lineage and serial before reviewing a fresh plan.

**R4 — Partial deployment**

Compare completed stack operations or changed hosts with intended scope. Resume only after identifying a safe restart boundary.

**R5 — Telemetry loss**

Compare source and observation times. Restore the collector and reconcile gaps against independent records.

**R6 — User impact**

Confirm traffic, errors, saturation and remaining budget. Verify the responder receives the alert and subsequent resolution.

**R7 — GitOps conflict**

Identify the controller and source revision. Coordinate changes through the owner and verify stable convergence and readiness.

**R8 — Identity incident**

Limit affected access with security. Verify authorized access and negative checks after containment.

**R9 — Database recovery**

Restore to isolation. Reconcile transaction boundaries and balances, then verify application reads and writes before declaring readiness.

**R10 — Data services**

Validate MongoDB majority, Redis client access, Kafka replication, search completeness or Snowflake watermarks as applicable. Reconcile downstream consumers.

**R11 — Mitigation**

Record competing explanations and an expected measurable effect. Canary the approved intervention and halt expansion on regression.

**R12 — Closure**

Verify sustained recovery and record residual risks. Schedule an independent review and track corrective actions through their verification tests.

## 8. Troubleshooting decision table

| Symptom | Possible cause | Response |
|---|---|---|
| Incident has no matching change | missing audit, unknown resource, delayed telemetry | mark UNKNOWN and expand inventory |
| Many matching changes | overlapping deploys and broad correlation window | use topology, audit and symptoms |
| False causal conclusion | temporal coincidence | test alternative hypotheses |
| CI green but service unhealthy | post-deploy checks absent | inspect SLO and DBRE signals |
| Terraform rollback unsafe | stateful replacement, stale state | halt and involve DBRE/state owner |
| Timeline ordering inconsistent | clock skew or ingestion delay | preserve event and ingestion time |
| Missing traces | collector/exporter failure | use independent logs and audit |
| Restore exceeds RTO | KMS, WAL/oplog, dependencies | execute approved DR runbook |

## 9. 100-point assessment

| Domain | Points |
|---|---:|
| Architecture, threat model and event provenance | 15 |
| Multi-tool change correlation and native telemetry | 20 |
| Root-cause hypotheses, alternatives and timeline | 20 |
| Offline labs, negative tests and reliability metrics | 20 |
| DBRE recovery, SLO and incident game day | 15 |
| Runbooks, audit and blameless postmortem | 10 |
| **Total** | **100** |

**Pass >=85 with zero critical failures.** Critical: unsupported causal certainty, unapproved destructive rollback, wrong target, tampered evidence, hidden telemetry gap, failed DBRE restore, or SLO/RPO/RTO breach. Operational acceptance requires executed native integrations, measured recovery and SRE/DBRE/security sign-off.

> **Operational check.** Use the incident review to document contributing conditions and concrete preventive actions. Avoid attributing the incident to an individual. [Blameless postmortems](https://sre.google/sre-book/postmortem-culture/).

## Official references

- [DORA delivery metrics](https://dora.dev/guides/dora-metrics/)
- [Google SRE troubleshooting](https://sre.google/sre-book/effective-troubleshooting/)
- [Incident command](https://sre.google/sre-book/managing-incidents/)
- [Blameless postmortems](https://sre.google/sre-book/postmortem-culture/)
- [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [OpenTelemetry timestamps](https://opentelemetry.io/docs/specs/otel/logs/data-model/)
- [Context propagation](https://opentelemetry.io/docs/concepts/context-propagation/)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [PromQL operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [AWS restore validation](https://docs.aws.amazon.com/aws-backup/latest/devguide/restore-testing-validation.html)

[← 092](092-iac-drift-observability-state-reconciliation-change-intelligence-automated-detection.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 093](../labs/chapter-093/) · [094 →](094-iac-slo-engineering-error-budgets-alerting-incident-response-automated-reliability-controls.md)
