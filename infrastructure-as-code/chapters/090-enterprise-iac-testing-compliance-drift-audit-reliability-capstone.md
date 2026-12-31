# Chapter 090 — Enterprise IaC Testing, Compliance, Drift and Audit Reliability Capstone

[← 089](089-iac-continuous-compliance-monitoring-drift-detection-remediation-audit-automation.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 090](../labs/chapter-090/) · [091 →](091-iac-observability-architecture-telemetry-slos-operational-dashboards.md)

**Part 18 — Testing and Compliance · Chapter 090/120 · SRE / DevOps / DBRE**

## 1. Objectives and acceptance contract

A pipeline reports all checks green. The recovery summary says service returned in 29 minutes. The incident log records an outage at minute 60 and recovery at minute 90. Would you promote the release?

**Hold promotion.** Both durations fit the exercise's 60-minute limit, but the records disagree. Ask the recovery lead to reconcile the timestamps and provide a fresh, independently reviewed report. In this [offline lab](../labs/chapter-090/README.md) you will reproduce that denial, classify drift, verify a restore and decide which evidence still needs an operator.

## 2. Enterprise reference architecture

| Boundary | Producer | Independent check |
|---|---|---|
| Release | Build runner records source, target, run and artifact digest | Release controller verifies provenance against protected policy |
| Test | Isolated runner emits named results and deny cases | Reviewer checks required layers, failures, skips and target |
| Reconciliation | Platform owner records observed drift and proposed action | Security reviewer authorizes scope before mutation. SRE checks service health afterwards |
| Recovery | DBRE records transaction boundary and service probes | Application owner reconciles balances and successful requests |
| Closure | Cleanup worker inventories owned resources and revokes access | Auditor verifies signed records, archive retention and remaining resources |

The exercise pins a release digest and a three-event audit checkpoint in the same repository as the fixtures. Anyone who can replace the verifier can replace those pins. For deployment, keep the verifier and policy under separate change control, verify authenticated producer identities and obtain a trusted checkpoint outside the job. Treat missing evidence as a blocked decision.

## 3. Detailed theory — four layers of assurance

Reconcile the restore against the recovery point before measuring loss. The two restored rows total 350. The source has one later commit worth 75. A restore that includes that third row would violate this exercise’s expected snapshot boundary. Record its ID separately and evaluate the time gap against the recovery objective using independent timestamps.

### 3.1 Test correctness (Chapter 086)

Static lint, syntax and schema validation catch malformed configuration but not real cloud behavior. Unit tests and policy tests validate intended properties and negative paths. Plan assertions detect replace/delete and privilege expansion. Integration tests verify actual resource attributes. SLO and recovery tests demonstrate operating behavior. Each layer has an explicit owner, versioned tools, negative tests, pass/fail threshold and evidence retention.

### 3.2 Integration isolation (Chapter 087)

Each test run must use a unique ID, separate state key, dedicated identity, tagged cloud resources, cost cap, TTL, approved region and teardown owner. Terratest exercises provider outputs and APIs. Molecule verifies converge, idempotence and role behavior. Testcontainers or disposable VMs may validate local services but cannot substitute for managed-cloud identity, KMS, replication or provider behavior. On test failure, preserve evidence and quarantine the lease. Never delete unowned resources.

### 3.3 Compliance and evidence (Chapter 088)

Map each internal control to risk, framework, native enforcement, owner, observation frequency, exception rules and evidence. NIST/CIS/SOC 2 examples are **illustrative mappings**, not regulatory determinations. A control is effective only when independently tested in the assessed scope and period. Protect artifact hashes, signatures, trusted timestamps, native cloud audit logs, K8s admission decisions, policy bundle versions, approvals and retention. Self-declared JSON cannot authenticate itself.

### 3.4 Drift and remediation (Chapter 089)

Distinguish configuration drift, policy drift, identity drift, data-plane drift and evidence drift. A refresh-only plan proposes updating state and outputs to match observed changes. A normal plan proposes actions to converge toward configuration. CloudFormation drift and Azure what-if have resource/property limitations. GitOps controllers may overwrite emergency hotfixes. Classify exposure, data sensitivity, production impact and destructive actions. Use low-risk automation only with an explicit allowlist. Never automatically delete databases, PVCs, state or keys.

## 4. Cross-platform validation matrix

| Technology | Native tests | Critical negative scenario | Production acceptance |
|---|---|---|---|
| Terraform/OpenTofu | fmt, validate, test, reviewed plan, isolated apply | database replace / state mismatch | immutable plan, target and state audit |
| Terratest | Go integration, cloud API, cleanup inventory | wrong account, orphan | scoped credentials and zero owned orphans |
| Ansible/Molecule | syntax, lint, converge, idempotence, verify | prod inventory, privilege escalation | isolated driver and no unauthorized change |
| Pulumi/CFN/Bicep | preview/change set/what-if + native resource check | IAM expansion | provider-native assertion |
| OPA/Sentinel | allow/deny unit tests, enforced binding | advisory or bypass | verified deployed policy mode |
| EKS/AKS/GKE | RBAC, PSA/admission, CNI, CSI, audit | cluster-admin, fail-open webhook | native admission and SLO |
| Argo CD/Flux | source, scope, drift, reconciliation | wrong repo/cluster | approved Git revision |
| PostgreSQL/Aurora/RDS | PITR, KMS, replica and failover | missing WAL, destructive replace | measured RPO/RTO and consistency |
| MongoDB | quorum, TLS, snapshot/restore | primary loss, stale backup | consistent restored data |
| Redis | ACL, persistence, failover | stale client ACL | reconnect and integrity |
| Kafka/MSK | IAM/ACL, ISR, lag, broker failover | ISR shortfall | durability and lag SLO |
| Elasticsearch/OpenSearch | shard health, snapshots, IOPS and query latency | snapshot failure | verified restore and query SLO |
| Snowflake | grants, masking, CDC reconciliation | privilege drift / missing rows | data correctness and least privilege |

## 5. Hands-on capstone labs

### 5.1 Run both decisions

Start at the repository root with Bash and Python 3.10+ including SQLite. Keep the same shell for all steps. No cloud credentials are needed.

~~~bash
cd infrastructure-as-code/labs/chapter-090
bash run-preflight.sh
~~~

Expect a synthetic pass, deliberate REJECT lines for the unsafe example, 146 passing tests and a restore summary. Exit 0 from the gate accepts the sample. Exit 1 denies the submission. Exit 2 indicates a usage or input-read problem. Only 1 satisfies the negative fixture check.

### 5.2 Trace the evidence

Inspect the 40 control claims in fixtures/safe.json. The coverage report models 12 unique assertion IDs across 11 layers and 20 negative tests. Those are fixture values. The local suite tests the verifier itself. A declared layer needs a passing result, and each supporting record must match the same run and artifact. The ordered audit events cover coverage, operations and the drift case.

~~~bash
python3 - <<'LAB'
from capstone_gate import ROOT, read, validate, POLICY
e = read((ROOT / 'safe.json').read_bytes())
assert validate(e, POLICY) == []
assert validate(dict(e, rto_minutes=29), POLICY) == ['operations mismatch']
assert validate(e, POLICY, now=125)
print('Duration mismatch and stale evidence blocked')
LAB
~~~

The fixture uses a fixed clock at hour 100. Collection at hour 99 gives age 1. At hour 125 the report is 26 hours old, beyond the 24-hour limit. Separately, the lease spans minutes 10–55 and costs USD 10. The exercise permits 120 minutes and USD 25. In a real run, use a trusted clock and confirm inventory completeness even when the remaining resource list is empty.

### 5.3 Decide whether to reconcile

~~~bash
python3 - <<'LAB'
from capstone_gate import ROOT, read
from drift_decision import decide
from reconciliation import Case, STAGES
f = read((ROOT / 'case.json').read_bytes())['finding']
assert decide(f) == 'review'
assert decide(dict(f, environment='production', database=True)) == 'quarantine'
case = Case()
for stage in STAGES[:2]:
    case.advance(stage, passed=True)
try:
    case.advance('approved', passed=True)
except PermissionError:
    assert case.quarantined
else:
    raise AssertionError('missing approval accepted')
LAB
~~~

Quarantine stops automation. Preserve the observation, identify the owner and open a new reviewed case. For an approved action, compare fresh state with desired state and check service indicators before closure. The local state machine models these transitions. A recorded reviewer name alone cannot establish identity.

### 5.4 Restore and reconcile a ledger

~~~bash
python3 restore_lab.py
python3 -m unittest test_integration.Integration.test_wrong_balance
~~~

Rows 1 and 2 total 350. The source commits row 3 for 75 after the backup, bringing its total to 425. The separate restored database passes SQLite integrity checks and returns exactly 350. Row 3 is outside the snapshot. A structurally valid database with a wrong balance still fails reconciliation.

The operations fixture uses a **separate simulated timeline**. The recovered point at minute 55 precedes the outage at minute 60 by five minutes. Service returns 30 minutes after the outage. Compare those gaps with the recovery point objective (15 minutes) and recovery time objective (60 minutes). The SQLite run measures neither production objective.

### 5.5 Challenge the audit trail

~~~bash
python3 -m unittest test_integration.Integration.test_truncation test_integration.Integration.test_record_hash
~~~

The first test removes the last event. The second moves both lease timestamps by one minute, preserving duration. The gate rejects both. Preserve the original records and request a fresh collection if this occurs during review.

### 5.6 Prepare the live assessment

Use an approved isolated target. Record account, region, state key, revision and lease before provisioning. Capture native plan and policy decisions, including a known denial. Verify a canary against baseline latency and errors. Stop expansion on regression and follow the service rollback plan. Restore to a separate endpoint, check transaction IDs against the source and time the first sustained successful application probes. Inventory residual resources and revoke the lease. Attach redacted evidence to the [assessment](../labs/chapter-090/acceptance.md).

## 6. Production incident simulation catalog

| # | Scenario | First response |
|---|---|---|
| 1 | OIDC trust grants production account access | Suspend the job and restrict trust to the approved subject and audience. Review issued sessions. |
| 2 | Terraform plan replaces PostgreSQL cluster | Block apply and compare replacement attributes with the state address and recovery plan. |
| 3 | OpenTofu remote state backend loses encryption | Pause writers and verify encryption, key access and historical state exposure. |
| 4 | Pulumi stack drifts after manual cloud change | Capture the live diff and establish whether the manual change was authorized before refresh. |
| 5 | CloudFormation stack drift skips unsupported property | Mark the property unknown and compare the service API response with the template. |
| 6 | Bicep what-if underreports RBAC impact | Enumerate effective role assignments and inherited scope before approval. |
| 7 | Ansible inventory points to production | Stop execution and inspect resolved inventory against the lab allowlist. |
| 8 | Terratest destroys shared VPC | Halt teardown and inventory affected routes, attachments and service dependencies. |
| 9 | Molecule converge changes privileged host | Isolate the driver and inspect privileged changes against the host baseline. |
| 10 | Kubernetes admission policy set to audit | Verify enforcement mode using an authorized negative admission test. |
| 11 | Gatekeeper webhook fails open | Inspect webhook availability and failure policy before testing a denied request. |
| 12 | Kyverno exception wildcard expands | Suspend the exception and enumerate affected namespaces and rules. |
| 13 | Argo CD Application targets wrong cluster | Pause sync and verify destination server, namespace and project permissions. |
| 14 | Flux controller reconciles stale source | Check observed source revision and artifact digest before resuming reconciliation. |
| 15 | AWS Config recorder disabled | Restore recording and identify resource types missing during the gap. |
| 16 | Azure Policy exemption expires | Review affected resources and require a new decision before extending the exemption. |
| 17 | GCP org policy inheritance changes | Compare effective policy at parent and project scopes. |
| 18 | CloudTrail evidence delivery fails | Check trail delivery status and reconcile missing time intervals against independent logs. |
| 19 | Azure Activity Log sink permissions revoked | Restore least-privilege sink access and verify a fresh event arrives. |
| 20 | GCP audit log retention reduced | Preserve remaining logs and compare bucket retention with the approved schedule. |
| 21 | IAM permission boundary removed | Suspend affected automation and evaluate effective grants before restoring the boundary. |
| 22 | Workload identity audience wildcard | Restrict token audience and review workloads that obtained sessions. |
| 23 | Secrets appear in Terraform state | Restrict state versions and rotate exposed secrets with their owners. |
| 24 | CI logs leak ephemeral credentials | Restrict log access, invalidate sessions and check for credential use. |
| 25 | Unsigned artifact promoted to production | Stop rollout and verify the deployed digest against trusted signed provenance. |
| 26 | SBOM excludes vulnerable provider | Rebuild the inventory from locked dependencies and rescan the provider. |
| 27 | Policy bundle digest changes after approval | Invalidate approval and review the new bundle digest and rule diff. |
| 28 | OPA negative test is skipped | Require the named deny case to execute and assert the expected reason. |
| 29 | Sentinel policy advisory rather than enforced | Check enforcement level and verify a violating run cannot proceed. |
| 30 | Drift scanner observes stale inventory | Reject stale results and collect a complete timestamped inventory. |
| 31 | Alert suppression hides critical drift | Review silence scope and replay a test alert to the on-call route. |
| 32 | Auto-remediation deletes persistent volume | Stop deletion and inspect reclaim policy, volume identity and recovery points. |
| 33 | Break-glass role remains enabled | Expire emergency grants and review active sessions and actions. |
| 34 | Evidence hash chain mismatch | Preserve both copies and compare against the external checkpoint. |
| 35 | Evidence timestamp outside audit period | Check clock skew and recollect records within the review interval. |
| 36 | Audit archive becomes publicly accessible | Restrict archive access and investigate object reads and integrity. |
| 37 | Exception approved by same owner | Route the case to a reviewer outside the ownership group. |
| 38 | Expired exception stays marked accepted | Revoke the stale waiver and reevaluate affected workloads. |
| 39 | SLO regression after network reconciliation | Pause rollout and compare latency and errors with the previous network revision. |
| 40 | Kubernetes DNS denied by NetworkPolicy | Inspect DNS endpoints and test permitted UDP and TCP resolution from the affected namespace. |
| 41 | PVC snapshot exists but cannot restore | Check snapshot readiness, driver events and storage class on a separate restore target. |
| 42 | RDS PITR misses required WAL | Check the latest restorable time and test an available point in isolation. |
| 43 | Aurora failover exceeds RTO | Break down detection, endpoint recovery and client reconnect delays. |
| 44 | PostgreSQL migration lock exceeds SLO | Pause migration and inspect blockers with the database owner before intervention. |
| 45 | MongoDB replica set loses quorum | Preserve surviving members and restore connectivity before considering reconfiguration. |
| 46 | MongoDB backup lacks consistent snapshot | Verify snapshot coordination and replay boundaries across members or shards. |
| 47 | Redis ACL rotation disconnects workers | Check client reconnect failures and stage overlapping credentials under the rotation plan. |
| 48 | Redis persistence disabled by drift | Protect the current dataset and validate persistence settings before restarting. |
| 49 | Kafka ISR below required minimum | Check replica lag and broker health before changing write guarantees. |
| 50 | MSK IAM ACL mismatch | Identify the authentication method and verify its corresponding authorization mechanism. |
| 51 | OpenSearch snapshot repository unavailable | Check repository permissions, connectivity and the latest usable snapshot. |
| 52 | Elasticsearch shard count exceeds capacity | Pause shard growth and review allocation, disk headroom and recovery load. |
| 53 | Snowflake role becomes ACCOUNTADMIN | Restrict unexpected grants and review inherited roles and query history. |
| 54 | Snowflake CDC pipeline misses rows | Compare source offsets with target keys before an idempotent replay. |
| 55 | Multi-region failover creates split brain | Fence competing writers and reconcile divergent transactions before reopening writes. |
| 56 | KMS key revoked before restore | Check key status and authorized restore grants, then repeat isolated decryption. |
| 57 | Cloud API throttling hides drift | Mark inventory incomplete and retry with bounded backoff and pagination. |
| 58 | Ephemeral test account exceeds cost budget | Stop provisioning and reconcile billed resources with the lease owner. |
| 59 | Cleanup removes resources outside lease | Disable the cleanup job and compare deleted IDs with the ownership manifest. |
| 60 | Recovery acceptance signed without live restore | Withdraw acceptance and request a witnessed restore with transaction and timing evidence. |

## 7. Production runbooks

Record the trigger, owner, affected IDs, containment action and verification result. Keep the release on hold until the relevant owner confirms recovery.

**R1 — Incident command** — severity, blast radius, owner and containment.

**R2 — Supply chain/OIDC** — freeze promotion, revoke identities, verify provenance.

**R3 — Terraform/OpenTofu** — preserve state, inspect plan/delete/replace and backup.

**R4 — Pulumi/CFN/Bicep** — validate preview, change sets and actual cloud attributes.

**R5 — Terratest/Molecule** — isolate account, driver, credentials and teardown.

**R6 — Kubernetes/GitOps** — admission, RBAC, DNS, AppProject/Flux source and rollback.

**R7 — Cloud IAM/policy** — verify AWS/Azure/GCP org controls, deny paths and audit.

**R8 — Audit** — hash, trusted signer, timestamp, retention and independent recollection.

**R9 — PostgreSQL/RDS/Aurora** — PITR, WAL, KMS, consistency, measured RPO/RTO.

**R10 — MongoDB/Redis/Kafka/OpenSearch** — quorum, ACL, ISR, snapshot and failover.

**R11 — Cost/cleanup** — TTL, owner tags, orphans and zero-owned-resource proof.

**R12 — Acceptance** — SLO, independent approvals, exceptions and corrective action.

## 8. Troubleshooting

| Failure | Investigation | Recovery |
|---|---|---|
| Tests green but production insecure | scanner scope, policy mode, native resource attributes | block promotion and verify real deny path |
| Terratest/Molecule flakiness | isolation, driver, eventual consistency, quotas | unique lease, bounded retries, evidence |
| Terraform replacement unexpected | state/provider/plan diff | halt, review backup and DBRE impact |
| Drift scan empty | read-only identity, inventory coverage, stale observation | restore recorder, scope and freshness |
| GitOps rollback reverted | controller source-of-truth | reconcile protected Git commit |
| Audit hash mismatch | canonicalization, tampering, trust anchor | quarantine, recollect independently |
| DB backup cannot restore | KMS, WAL/oplog, chain, permissions | DR runbook and measured retest |
| Cleanup incomplete | owner tags, finalizers, state locks | controlled, ownership-verified cleanup |

## 9. Final 100-point reliability assessment

| Domain | Points | Required evidence |
|---|---:|---|
| Architecture, trust boundaries and threat model | 15 | approved design, exact target |
| Multi-tool testing and isolated integration | 20 | native Terratest/Molecule/cloud logs |
| Policy, compliance and negative controls | 20 | enforced OPA/Sentinel/cloud/K8s evidence |
| Drift classification and safe remediation | 15 | incident/PR/rollback/SLO |
| DBRE restore, data integrity and RPO/RTO | 20 | real recovery drill |
| Audit chain, retention, cleanup and handoff | 10 | independently verified archive and signatures |
| **Total** | **100** | **Production acceptance pending** |

**Pass >=85 and zero critical failures.** Automatic failure for wrong production target, secret exposure, fail-open critical policy, unapproved destructive reconciliation, tampered evidence, unverified database restore, exceeded RPO/RTO or SLO regression. A synthetic fixture cannot earn native operational credit.

## 10. Part 18 completion and next chapter

Part 18 covers Chapters 086–090. Local exercises demonstrate selected controls. Live integration, managed recovery and independent acceptance remain open.

> **Operational check.** Make an empty policy test suite a failing outcome. Require discovery evidence before promotion. [OPA testing](https://www.openpolicyagent.org/docs/policy-testing).

## Official references

- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [Terratest cleanup](https://terratest.gruntwork.io/docs/testing-best-practices/cleanup/)
- [Molecule workflow](https://docs.ansible.com/projects/molecule/workflow/)
- [OPA testing](https://www.openpolicyagent.org/docs/policy-testing)
- [Sentinel enforcement](https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement/manage-policy-sets)
- [CloudFormation drift](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html)
- [Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Kubernetes dry-run](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [NIST control assessment](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [Python SQLite backups](https://docs.python.org/3/library/sqlite3.html)
- [SQLite integrity checks](https://www.sqlite.org/pragma.html)
- [Google SRE canaries](https://sre.google/workbook/canarying-releases/)

[← 089](089-iac-continuous-compliance-monitoring-drift-detection-remediation-audit-automation.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 090](../labs/chapter-090/) · [091 →](091-iac-observability-architecture-telemetry-slos-operational-dashboards.md)
