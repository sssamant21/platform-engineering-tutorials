# Chapter 095 — Enterprise IaC Observability, Drift, SLO and Incident Response Reliability Acceptance Capstone

[← 094](094-iac-slo-engineering-error-budgets-alerting-incident-response-automated-reliability-controls.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 095](../labs/chapter-095/) · [096 →](096-iac-cost-observability-cloud-billing-data-tagging-finops-fundamentals.md)

**Part 19 — Observability and Drift · Chapter 095/120 · Final capstone for Part 19**

## 1. Mission and learning outcomes

Payments failed after a staging rollout. The service is responding again. The database is larger than the approved configuration, an unfamiliar bucket appears in inventory, and the release summary says 80% of the request budget remains. Should the next change proceed?

**Hold the rollout while the discrepancies are investigated.** In this [capstone](../labs/chapter-095/README.md), reconstruct the event, compare the initial inventory with a follow-up scan, recalculate the budget and verify recovery. Finish by identifying which production decisions still need independent evidence.

## 2. Enterprise architecture

| Evidence producer | Record | Independent check |
|---|---|---|
| Release pipeline | Approved revision, plan digest, run, ticket and target | Compare with protected build provenance and provider audit |
| Inventory service | Desired, managed and observed snapshots | Confirm scope, all pages, collection time and unsupported properties |
| Monitoring service | Request counts, source time and alert windows | Compare with application records and independent probes |
| Incident commander | Timeline, page receipt and competing explanations | Review source logs, ordering uncertainty and mitigation effects |
| DBRE | Recovered commit boundary, balances and readiness | Have the application owner verify transactions and service behavior |
| Cleanup owner | Lease, remaining IDs and revoked access | Recollect inventory and check subsequent billing |

Use separate deployment, inventory, remediation and audit roles. Protect state history, restrict raw artifacts and redact exported data. The local gate expects six records describing the same run, service, environment, ticket, revision and artifact. A shared identifier helps join records. It cannot establish who produced them or whether they are authentic.

## 3. Acceptance domains and detailed theory

### 3.1 Telemetry architecture and quality

Collect metrics, logs, traces and audit events with a shared change identity, environment, owner and source revision. Preserve both event time and ingestion time. Bound clock skew. Avoid unbounded metric labels (resource IDs, trace IDs, user IDs). Track collector drops, scrape failures, log redaction, retention, alert-route ownership and native provider audit coverage. Missing telemetry is an alertable incident.

### 3.2 Three-way drift and reconciliation

Compare reviewed desired configuration, managed resource bindings and independent observation. Verify identity, region, permissions, pagination and freshness before declaring a resource missing. Retain the original finding and collect a new scan after approved resolution.

A larger database can be an emergency mitigation. Confirm current capacity requirements before reverting it. Trace the bucket through ownership records and audit events. Disappearance from one scan cannot establish safe disposal. Document whether the owner adopted, moved or retired the resource. The example rescan models the resulting inventory only.

### 3.3 Change intelligence and incident RCA

Normalize source commit, immutable plan digest, cloud actor, change ticket, dependency topology, affected service, incident onset and SLO change. Rank candidate causes. Never infer causation from temporal overlap alone. Seek independent provider audit, observed configuration and rollback/counterfactual evidence, while documenting alternatives and contradictory observations.

### 3.4 SLOs, error budgets and alert delivery

The example uses one million eligible payments requests in 30 days. Count terminal outcomes once at the service boundary, including timeouts. Exclude synthetic probes consistently. With 200 failures, availability is 99.98%. The 99.9% target permits 1,000 failures. Consumption is 20%, leaving 800.

The window lengths and burn multipliers below follow the multiwindow method in [The Site Reliability Workbook, Chapter 5](https://sre.google/workbook/alerting-on-slos/). Validate these settings against your traffic before paging responders.

Burn rate divides the window failure fraction by 0.001. Require matching populations, a common end time and at least 100 requests in each window. The example pages at 14.4× in both 5m and 1h, or 6× in both 30m and 6h. It opens a ticket at 1× in both 6h and 3d when no page takes priority. Unknown inputs block the release. A valid page can still fire alongside a missing-input alert. Low traffic requires complementary probes.

At exactly 1,000 failures the objective is met with no allowance left. This exercise blocks a discretionary change at that boundary. A healthy long-term budget cannot override a fast burn, unresolved incident or failed data check.

### 3.5 Stateful DBRE acceptance

For PostgreSQL/RDS/Aurora verify WAL/PITR, replication, KMS, restore consistency and measured application-ready RPO/RTO. For MongoDB verify replica elections, oplog continuity and restore. For Redis verify ACL, persistence, failover and cache recovery. For Kafka/MSK verify ISR, durable acknowledgments and consumer lag. For Elasticsearch/OpenSearch verify snapshot restores and shard health. For Snowflake verify grants, CDC and data correctness. A completed backup job alone is not a successful restore.

### 3.6 Reliability controls and incident command

Automated controllers may classify, alert and propose non-destructive mitigations. Require human authorization for production rollback and high-risk changes. Circuit-break repeated actions. Preserve immutable evidence and last-known-good state. Document RACI: incident commander owns coordination; SRE owns service SLO; DBRE owns data safety and recovery. Security owns identity/audit risk. Change authority owns release approval.

## 4. Native checks for authorized staging

Verify the account, project, subscription, workspace, region and cluster before each command. Use reviewed code, pinned tools and appropriately scoped identities. Protect plans, diffs and logs as potentially sensitive artifacts. The following checks are independent procedures for their respective environments.

| Tool | Check | Interpretation |
|---|---|---|
| Terraform and OpenTofu | Run `plan -refresh-only -detailed-exitcode` and then `plan -detailed-exitcode` with the selected CLI | Capture each status immediately. 0 means no difference in that mode, 1 means error and 2 means a difference. Inspect replacements in either order and verify unmanaged objects separately |
| Pulumi | `pulumi refresh --preview-only --diff` | Inspect managed drift without persisting a refresh. Compare desired updates separately |
| CloudFormation | `aws cloudformation detect-stack-drift --stack-name disposable-staging-stack` | Poll the returned detection ID with `describe-stack-drift-detection-status`. Inspect resource details, nested stacks and unchecked properties |
| Bicep | `az deployment group what-if --resource-group disposable-staging-rg --template-file main.bicep` | Use a separately authorized deployment identity. Check unresolved values against native APIs |
| GitOps | `argocd app diff disposable-staging-app` or `flux get kustomizations -A` | Compare revision, health, destination and ownership. Check whether self-healing could revert an emergency fix |

## 5. Executable capstone labs

### Lab A — Establish a baseline

Start at the repository root with Bash and Python 3.10+ including SQLite. Use the same shell for the following commands.

~~~bash
cd infrastructure-as-code/labs/chapter-095
bash run-preflight.sh
~~~

Expect a synthetic pass, explicit rejection of the unsafe fixture and 158 passing tests. An unreadable primary file returns 2 and fails the negative check, which requires 1. The gate checks 36 declarations against a fixed offline target. The scenario inside the records models staging payments. No command in the lab applies infrastructure changes.

### Lab B — Compare the evidence before and after review

~~~bash
python3 - <<'LAB'
from acceptance_gate import ROOT, record
from drift_assess import assess
for name in ['drift', 'rescan']:
    errors, findings = assess(**record(ROOT, name))
    assert not errors
    print(name, findings)
LAB
~~~

The first scan shows a database mismatch and the unmanaged bucket. The rescan has no findings. The capstone requires both records, a complete follow-up inventory, no remaining leased resources and revoked test access. It rejects an empty replacement baseline.

### Lab C — Reconstruct the incident

~~~bash
python3 - <<'LAB'
from acceptance_gate import ROOT, record
from incident_assess import candidates
errors, ranked = candidates(**record(ROOT, 'incident'))
assert not errors and len(ranked) == 1
assert ranked[0]['causal_proof'] is False
print(ranked)
for row in record(ROOT, 'recovery')['events']:
    print(row['timestamp'], row['stage'])
LAB
~~~

Change A preceded impact by five minutes. B was closer in time but belonged to another service. The simple ranker filters by service and environment in a 60-minute lookback. Review shared infrastructure and cross-service dependencies separately. Compare database waits and errors across affected and unaffected revisions. Keep the cause open if the mechanism remains unconfirmed.

| UTC on 19 October 2026 | Evidence | Decision |
|---|---|---|
| 19:55 | Deployment and independently modeled recovered watermark | Check both sources |
| 20:00 | Outage begins | Start service recovery timing |
| 20:01–20:02 | Page sent and receipt recorded | One-minute delivery, separate from human acknowledgement |
| 20:20 | Data verified | Await application readiness |
| 20:30 | Service ready | Interruption of 30 minutes, within the 60-minute objective |
| 20:40 | Stability verified and inventory sampled | Ten-minute observation complete |
| 20:41–20:42 | Telemetry sampled and gate evaluated | Telemetry age one minute, inventory age two minutes |

The modeled recovered point precedes the outage by five minutes, within the 15-minute recovery point objective. Check actual committed transactions during a live drill.

### Lab D — Challenge the release decision

~~~bash
python3 - <<'LAB'
from acceptance_gate import ROOT, read, validate, POLICY
e = read(ROOT / 'safe.json')
assert validate(e, POLICY) == []
assert validate(dict(e, rto_minutes=20), POLICY) == ['observation mismatch']
print('Premature recovery claim rejected')
LAB
python3 -m unittest test_integration.Gate.test_exhausted test_integration.Gate.test_fast_page test_integration.Gate.test_slow_page test_integration.Gate.test_ticket
~~~

The data check at minute 20 cannot substitute for service readiness at minute 30. The gate also recalculates consumption and trailing rates from counts. This fixture format uses integer minutes and whole percentage points. Retain full precision in production.

A low-risk approved staging change can reach PROPOSAL_ONLY. Production, an active incident or missing approval produces HOLD. Destructive, stateful, high-risk or untrusted input produces QUARANTINE. All outcomes are advisory.

### Lab E — Verify the alert path

Install promtool, amtool and the upstream Alertmanager binary on PATH. The local checks used promtool 2.53.3 and Alertmanager tools 0.28.1. Run in a disposable environment that allows loopback sockets.

~~~bash
bash run-rules.sh
python3 delivery_lab.py
~~~

The [rules](../labs/chapter-095/rules.yml) expect precomputed burn, count and window-end gauges from one ledger exporter. Six rules are checked against 16 synthetic cases. Five route tests verify receiver selection. The Python drill starts an isolated Alertmanager and an HTTP receiver on loopback, injects a synthetic firing alert directly into the API, checks the receiver and run marker and shuts down both services. This bypasses the live Prometheus sender. The checked-in routing file has empty receivers and must stay out of production.

### Lab F — Verify restored data

~~~bash
python3 restore_lab.py
python3 -m unittest test_integration.Gate.test_same_total_wrong_rows test_integration.Gate.test_integrity
~~~

The temporary SQLite snapshot contains payments of 100 and 250 cents. Payment 3 for 75 cents was committed after the snapshot and is absent on restore. The test rejects 101 and 249 cents even though the total is still 350. Check IDs and amounts alongside structural integrity. This local drill does not measure the simulated recovery times or demonstrate managed database recovery.

## 6. Production-style staging game day (requires live execution)

1. Create a disposable cloud account/project/resource group, GitOps cluster and isolated database with owner, TTL, budget and cleanup lease.
2. Pin source commit, plan digest, backend state version, IAM/OIDC identity, approved ticket and policy version.
3. Configure OTel collector, Prometheus, Alertmanager, audit sinks and read-only cloud inventory. Validate source freshness, pagination and cardinality.
4. Deploy a reversible IaC change and observe native plan/apply, provider audit, application SLI and database telemetry.
5. Inject benign tag drift, a stale scanner, missing audit records and a competing change candidate. Verify UNKNOWN/quarantine, correct incident correlation and no automatic destructive reconciliation.
6. Inject controlled application error-rate degradation. Validate 5m/1h and 30m/6h alert behavior, page delivery, ownership, escalation and change freeze.
7. Execute an approved canary rollback. Preserve state and ensure customer SLO recovery.
8. Restore a **disposable** database backup. Measure RPO, RTO, data consistency and application readiness. Do not simulate a restore and call it complete.
9. Check provider costs, orphan resources, exception expiry, audit immutability, owner sign-off and cleanup evidence.
10. Submit 100-point assessment with independent SRE/DBRE/security reviewers and residual-risk record.

## 7. Sixty SRE/DBRE incident simulations

| # | Incident | First containment |
|---|---|---|
| 1 | Terraform production plan introduces destructive database replacement | Block apply and review replacement paths, dependent storage and the last usable restore. |
| 2 | OpenTofu remote state serial rolls backward | Freeze writers and compare lineage, serial and backend version history. |
| 3 | Terraform lock remains after interrupted apply | Confirm the owning job has stopped before any approved lock recovery. |
| 4 | Provider throttling causes partial resource discovery | Mark inventory unknown and repeat all pages with bounded retries. |
| 5 | AWS IAM trust policy expands outside protected Git | Review new principals and sessions against the protected trust policy. |
| 6 | Azure Policy assignment changes to audit-only | Test a known denial and examine assignment scope and exemptions. |
| 7 | GCP Org Policy exception silently expires | Reevaluate effective constraints and remove stale waivers. |
| 8 | CloudFormation drift detection omits unsupported resource | Read unsupported properties through the service API and document coverage gaps. |
| 9 | Bicep what-if flags unsafe storage deletion | Verify storage ownership, retention and recovery before any deletion. |
| 10 | Pulumi preview misses manually created resource | Compare stack bindings with an independent account inventory. |
| 11 | Ansible rollout alters TLS on critical hosts | Stop the next batch and check certificate chains from representative clients. |
| 12 | CI OIDC subject admits untrusted branches | Restrict subjects and audit sessions issued to unexpected workflows. |
| 13 | Immutable plan digest differs at apply time | Invalidate approval and rebuild the plan against the intended target. |
| 14 | GitOps sync overrides approved emergency mitigation | Coordinate a protected source update with the incident commander. |
| 15 | Argo CD reconciles to wrong cluster | Pause expansion and verify destination server, namespace and project permissions. |
| 16 | Flux source artifact digest changes unexpectedly | Compare source revision and digest with the approved artifact. |
| 17 | Kubernetes admission webhook fails open | Inspect failure policy and exercise a controlled denial. |
| 18 | EKS pod networking breaks during node replacement | Compare CNI events and pod reachability across old and new nodes. |
| 19 | AKS workload identity permission regresses | Trace the service account subject to its federated identity and effective grants. |
| 20 | GKE controller loses cloud API permissions | Inspect the denied operation and restore only required permissions. |
| 21 | Prometheus metrics go stale during outage | Mark stale data unknown and verify impact through independent probes. |
| 22 | OTel exporter drops spans from deployments | Check exporter failures and queue depth and preserve deployment logs. |
| 23 | Grafana shows false-green panel after scrape failure | Check the source heartbeat and prevent stale panels from authorizing changes. |
| 24 | Alertmanager critical route is silenced | Inspect silences and inhibition and contact the responder independently. |
| 25 | Multi-window burn alert has wrong denominator | Reconcile eligible request counts and end times for both windows. |
| 26 | Change failure rate double-counts retries | Deduplicate notifications by actual deployment identity. |
| 27 | SLO budget is exhausted before deployment | Hold discretionary rollout and identify a reviewed reliability intervention. |
| 28 | Canary analysis excludes database query errors | Include database timeouts and compare canary errors with control traffic. |
| 29 | Remediation controller loops on drift | Stop repeated actions and identify competing field owners. |
| 30 | Rollback pipeline targets wrong environment | Block rollback and match target identity to the approved artifact. |
| 31 | PostgreSQL WAL archive stalls | Check archive errors, remaining disk space and the last recoverable transaction. |
| 32 | Aurora cross-AZ failover exceeds RTO | Separate promotion delay from DNS, reconnect and application recovery. |
| 33 | RDS PITR retention is reduced below policy | Inspect the earliest and latest restorable times and test a permitted point. |
| 34 | MongoDB primary election exceeds SLO | Check voting majority and client discovery before changing membership. |
| 35 | MongoDB oplog gap blocks recovery | Locate the missing operation range and select a consistent recovery chain. |
| 36 | Redis ACL change causes authentication errors | Identify stale client credentials and test scoped access after rotation. |
| 37 | Redis eviction spike causes p99 latency breach | Compare eviction policy, memory pressure and cache miss rate. |
| 38 | Kafka ISR falls below durability threshold | Check under-replicated partitions and actual producer acknowledgements. |
| 39 | MSK broker rotation causes lag and rebalance storm | Pause further rotation and inspect leadership changes and consumer stability. |
| 40 | Elasticsearch shards breach high disk watermark | Inspect per-node free space and relocation capacity before moving shards. |
| 41 | OpenSearch snapshot repository loses access | Verify repository access and exercise an isolated snapshot restore. |
| 42 | Snowflake warehouse resizing raises queue latency | Compare queue delay with concurrency and workload demand. |
| 43 | Snowflake CDC pipeline silently stalls | Reconcile task history and watermarks against source transactions. |
| 44 | KMS key rotation prevents database restore | Identify the original key version and verify restore grants. |
| 45 | DR cross-region fencing fails | Fence competing writers and reconcile divergent commits before routing. |
| 46 | CloudTrail delivery gap hides IAM mutation | Preserve independent IAM records and identify the missing delivery interval. |
| 47 | Azure Activity Log export is delayed | Compare source event and ingestion times before reconstructing the timeline. |
| 48 | GCP Cloud Asset Inventory is incomplete | Check project coverage and export completion against the expected scope. |
| 49 | Drift scanner ignores paginated inventory | Reject partial results and verify the terminal continuation token. |
| 50 | Evidence bundle digest is tampered | Quarantine the records and obtain a trusted independent copy. |
| 51 | Clock skew changes incident ordering | Preserve original offsets and mark uncertain ordering explicitly. |
| 52 | Correlation model mistakes coincidence for causation | Test competing explanations against control cohorts and dependency evidence. |
| 53 | Policy exception lacks owner or expiry | Suspend the waiver until ownership and an expiry are recorded. |
| 54 | Service owner cannot be paged | Escalate through the backup schedule and verify acknowledgement. |
| 55 | Emergency change bypasses independent approval | Contain the change and obtain an independent review of scope and impact. |
| 56 | Ephemeral test cluster leaks expensive resources | Reconcile lease IDs against provider inventory and subsequent charges. |
| 57 | Audit retention falls below requirement | Preserve current records and document the retention gap for review. |
| 58 | Recovery reports RPO without data consistency | Reconcile restored IDs and amounts against the source watermark. |
| 59 | Production SLO recovers but data corruption remains | Keep the incident open and contain affected writes pending reconciliation. |
| 60 | Postmortem corrective action has no accountable owner | Assign an owner, deadline and reproducible verification test. |

## 8. Twelve production runbooks

**R1 — Incident command**

Declare scope and first impact. Assign operations and communications owners and publish the next update time.

**R2 — Change provenance**

Compare revision, artifact, account and approval with provider audit. Stop on any unexplained difference.

**R3 — Inventory gap**

Check read permissions, expected regions and pagination. Recollect a complete scan before classifying missing objects.

**R4 — State recovery**

Pause competing writers. Preserve state versions, verify lineage and review a fresh plan before resuming.

**R5 — Telemetry loss**

Verify source and scrape times and collector queues. Confirm a fresh canary signal reaches the dashboard.

**R6 — Burn escalation**

Recalculate both alert pairs from the same request population. Confirm receiver delivery and human acknowledgement independently.

**R7 — GitOps conflict**

Identify the owning controller and desired revision. Verify stable convergence after an approved source correction.

**R8 — Policy regression**

Review exceptions and effective grants. Repeat positive and negative controls before reopening promotion.

**R9 — Data recovery**

Restore to isolation, reconcile committed rows and test application access. Report both objectives and measured gaps.

**R10 — Canary failure**

Stop rollout expansion. Compare errors and saturation by revision and verify state compatibility before rollback.

**R11 — Cleanup**

Match resources to the lease manifest, revoke temporary access and confirm residual inventory and costs.

**R12 — Handoff**

Preserve evidence, contradictory observations and residual risks. Obtain independent decisions and track every corrective action through verification.

## 9. Troubleshooting and failure interpretation

| Symptom | Likely issue | Required response |
|---|---|---|
| Green pipeline, failing service | deployment-only success criterion | verify customer SLO and DBRE |
| Zero drift with partial inventory | API pagination or permissions | UNKNOWN, restore coverage |
| Incorrect incident cause | coincident change / skew | competing hypotheses and audit |
| Alert rule works, page absent | routing, inhibition or silence | test real notification |
| SLO budget seems too large | wrong denominator/window | recompute from eligible requests |
| Terraform state conflict | concurrent writer/backend lock | preserve version, coordinate owner |
| Restore appears successful | unverified data/application readiness | measure actual RPO/RTO |
| Reconciliation causes churn | two controllers or bad desired state | freeze and review ownership |
| Evidence digest mismatch | tampering or serialization mismatch | quarantine and recollect |
| Lab fixture passes | synthetic self-report | do not claim native acceptance |

## 10. Final 100-point enterprise reliability acceptance

| Category | Points | Evidence required |
|---|---:|---|
| Enterprise architecture, IAM and provenance | 15 | reviewed design, least privilege, immutable target |
| Native telemetry and complete three-way drift | 20 | fresh OTel/Prometheus, provider inventory and drift |
| Change intelligence and incident RCA | 15 | auditable timeline, alternatives and cause validation |
| SLO, burn-rate alerting and real paging | 20 | correct denominators, windows and delivered page |
| Offline lab tests and remediation safety | 15 | passing tests, negative cases, no destructive action |
| DBRE restore, RPO/RTO and data correctness | 10 | actual isolated restore and measured evidence |
| Audit, cleanup, runbooks and sign-off | 5 | retained evidence, zero orphans, independent review |
| **Total** | **100** | |

**Passing threshold:** >=85/100 **and zero critical failures**. Automatic failure: wrong target, missing/false-green telemetry, critical policy/identity drift, unapproved destructive action, undelivered critical page, unverified data integrity, missed RPO/RTO or forged evidence. A passing offline lab is not a 100-point production pass.

## 11. Completion and handoff

Part 19 content spans **091 telemetry and dashboards, 092 drift, 093 incident RCA, 094 SLO/error budgets, 095 enterprise reliability capstone**. The local checks cover the teaching examples. Record live evidence and reviewer decisions in the [assessment](../labs/chapter-095/acceptance.md).

> **Operational check.** CloudFormation reports drift only for supported properties set in the template or supplied parameters. Keep uncovered properties visible. [CloudFormation drift detection](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html).

## Official references

- [Terraform planning](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu planning](https://opentofu.org/docs/cli/commands/plan/)
- [CloudFormation drift detection](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html)
- [Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Pulumi refresh](https://www.pulumi.com/docs/iac/cli/commands/pulumi_refresh/)
- [Google SRE alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Incident command](https://sre.google/sre-book/managing-incidents/)
- [Blameless postmortems](https://sre.google/sre-book/postmortem-culture/)
- [OpenTelemetry collector resiliency](https://opentelemetry.io/docs/collector/resiliency/)
- [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Alertmanager routing](https://prometheus.io/docs/alerting/latest/configuration/)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [AWS restore validation](https://docs.aws.amazon.com/aws-backup/latest/devguide/restore-testing-validation.html)
- [Argo CD automated synchronization](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)

[← 094](094-iac-slo-engineering-error-budgets-alerting-incident-response-automated-reliability-controls.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 095](../labs/chapter-095/) · [096 →](096-iac-cost-observability-cloud-billing-data-tagging-finops-fundamentals.md)
