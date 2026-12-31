# Chapter 089 — IaC Continuous Compliance Monitoring, Drift Detection, Remediation and Audit Automation

[← 088](088-iac-compliance-testing-audit-evidence-control-mapping-continuous-assurance.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 089](../labs/chapter-089/) · [090 →](090-enterprise-iac-testing-compliance-drift-audit-reliability-capstone.md)

**Part 18 — Testing and Compliance · Chapter 089/120 · Enterprise SRE/DevOps/DBRE**

## 1. Learning outcomes

A database is supposed to be private with 14 days of backups. The inventory now shows public access and seven days of backups. Identify the changed fields, verify the observation and decide who can authorize a repair. Then use Terraform and OpenTofu to explore why a changed plan does not necessarily indicate an external resource modification.

## 2. Reference architecture

| Stage | Required input | Stop condition |
|---|---|---|
| Establish intent | Reviewed source, resource ID, owner, target and policy revision | Unknown or conflicting owner |
| Observe | Inventory, event time, collection time and collector scope | Missing pages, failed reads or stale data |
| Compare | Normalized values from the same target | Ambiguous identity or unsupported field |
| Decide | Risk, incident context and applicable exception | Unapproved change or unresolved critical impact |
| Repair | Fresh plan, independent authorization and rollback conditions | Changed plan, target or service health |
| Verify | New observation, service probes and recovery checks | Persistent difference or failed SLO |
| Close | Protected receipts, owner and retest record | Incomplete audit history |

Use event notifications for speed and periodic complete inventory for coverage. Separate read-only observation from remediation. A failed collection leaves the result unknown. Never equate an empty response caused by insufficient permissions with a clean inventory.

Do not confuse **configuration drift** (live state differs from desired), **policy drift** (enforcement changes), **security drift** (identity/network exposure), **data-plane drift** (database health/capacity), and **evidence drift** (logs stale or unverifiable). Drift may also be intentional emergency repair. Classify and preserve evidence before reverting.

## 3. Detection strategies and limitations

Classify the changed field before opening a remediation ticket. The marker exercise changes a local file that feeds an output. The refresh-only plan records an output difference with no provider drift. The normal plan proposes one managed update. Preserve both observations and identify the owner of the input before deciding what to change.

| Layer | Native method | Evidence and caveat |
|---|---|---|
| Terraform/OpenTofu | reviewed `plan -refresh-only` and normal plan | refresh-only can report state and output differences. A normal plan proposes convergence. Keep apply out of discovery jobs |
| Pulumi | `pulumi refresh --preview-only` where supported, preview, stack history | validate pinned CLI/provider and stack |
| CloudFormation | `detect-stack-drift` / describe drift | check supported types, explicitly configured properties and nested stacks separately |
| Azure Bicep | ARM what-if plus Azure Policy/resource graph | verify effective properties and investigate unresolved values |
| AWS | Config, CloudTrail, IAM Access Analyzer, inventory | recording scope and delivery lag matter |
| Azure | Azure Policy, Activity Logs, Defender, Resource Graph | exemptions and assignment scope matter |
| GCP | Org Policy, Cloud Asset Inventory, Audit Logs | feed latency and permission gaps matter |
| Kubernetes | server-side diff, audit, Gatekeeper/Kyverno, RBAC checks | controllers can revert manual changes |
| GitOps | Argo CD sync and health, Flux reconciliation status | Git source may itself be compromised |
| DBRE | backup status, replication, PITR, ACL, KMS, SLO, snapshot/restore | green backups do not prove restorable data |

Schedule discovery according to risk (e.g., identity/network changes more frequently than low-impact tags). Measure **detection latency**, **mean time to acknowledge**, **time to remediate**, **false-positive rate**, **unmonitored scope**, **stale evidence**, **orphan resources**, **exception age** and **SLO impact**.

## 4. Drift classification, priority and safety

Normalize every finding to resource ID, account/tenant/project, region/cluster, desired and observed values, change source, timestamp, owner, environment, policy version and evidence hash. Critical examples: wildcard cloud IAM, public database endpoint, disabled audit, expired exception, missing backup, destructive DB replacement or KMS recovery failure.

**Never auto-remediate blindly** — resource delete/replace, stateful storage, database schema, network isolation, identity revocation, KMS changes and GitOps pruning require an approved plan, rollback, impact analysis, restore validation and DBRE/SRE sign-off. A low-risk tag repair can be automated only under explicit allowlist, ownership verification, least-privilege identity, idempotence and canary/SLO gates.

## 5. Reconciliation state machine and incident ownership

Record detection and classification before seeking approval. Recheck authorization and the most recent observation before remediation. After the change, repeat the comparison and service checks. Close only after independent verification.

The lab state machine checks order, explicit success and approval at both approval and remediation. A failed stage quarantines that case. It does not read provider APIs or invoke the risk engine. An operator must supply those decisions. Recollect evidence and start a new reviewed case after a failure.

A refresh-only apply can update recorded state without repairing a resource. Avoid applying it just to silence an alert. Determine whether to restore the approved configuration, adopt an authorized emergency change into source or investigate further.

## 6. Continuous compliance and audit evidence

Attach each decision to a control catalog (NIST/CIS/SOC 2 mappings are illustrative), rule bundle version, immutable source revision, deployment target, observed native telemetry, change ticket, exception ID, approver, timestamp, artifact digest and remediation outcome. Store encrypted, access-controlled, versioned/object-locked evidence with explicit retention. **SHA-256 detects modifications only relative to an independently trusted expected digest. It does not authenticate a collector.** Validate signing identity and timestamps in a real system.

An exception must be resource-scoped, owner-assigned, independently approved, justified, compensated and time-limited. Expiry automatically reopens risk. It does not authorize destructive remediation.

## 7. SRE/DBRE operating playbook

- **PostgreSQL/Aurora/RDS** — compare encryption, backup retention, replication lag, PITR/WAL and actual restore RPO/RTO. Stop unsafe plan replacement.
- **MongoDB** — inspect replica quorum, backup/restore, TLS and role drift. Validate consistent recovery.
- **Redis** — verify ACL, persistence, failover and client reconnection.
- **Kafka/MSK** — verify ACL, ISR, replication, lag and broker identity.
- **OpenSearch/Elasticsearch** — verify snapshots, shard placement, storage IOPS, index lifecycle and latency SLO.
- **Snowflake** — inspect grants, masking, retention, warehouse and CDC reconciliation.
- **EKS/AKS/GKE** — check workload identity, RBAC, admission, network policies, CSI and audit sinks.

Use read-only discovery first. Measure RPO/RTO with isolated recovery tests, not metadata claims. For regulated workloads, use approved synthetic or de-identified data.

## 8. Executable hands-on labs

### Lab A — Compare a synthetic database

From the repository root use Bash and Python 3.10+. Remain in the [lab directory](../labs/chapter-089/) for all exercises.

~~~bash
cd infrastructure-as-code/labs/chapter-089
bash run-preflight.sh
~~~

The safe evidence passes, the wrong target fails and 111 Python tests run. Exit 1 is an explicit denial. Exit 2 for an invalid command or primary input parsing error fails preflight. The synthetic clock reads minute 1000 and the observation occurred at minute 998. Age must match the record and remain at most 15 minutes.

~~~bash
python3 - <<'LAB'
from drift_gate import ROOT, read
from risk_engine import compare
desired = read((ROOT / "desired.json").read_bytes())["database"]
live = read((ROOT / "observed.json").read_bytes())["database"]
assert not compare(desired, live)
changed = dict(live, exposure="public", backup_days=7)
assert compare(desired, changed) == ["backup_days", "exposure"]
assert compare(desired, dict(live, owner="unknown")) == ["unknown scope"]
LAB
~~~

For the opening incident, contain the exposure through the approved incident path and preserve the original observation. Have DBRE check the recoverable history before changing retention. A shorter retention window alone cannot establish the actual recovery point.

### Lab B — Risk and approval

The exercise adds points for environment (0, 10 or 25), exposure (0, 10 or 30), data impact (0, 10 or 25), destructive intent (30) and missing approval (20). It caps the result at 100. The integrated gate blocks scores at or above 70 and independently blocks destructive or unapproved actions. It also blocks every unresolved configuration difference regardless of score.

~~~bash
python3 - <<'LAB'
from risk_engine import assess
from drift_gate import ROOT, read
risk = read((ROOT / "risk-safe.json").read_bytes())
assert assess(risk) == ([], 20)
assert assess(dict(risk, exposure="public", approved=False)) == ([], 70)
assert assess(dict(risk, exposure="unknown"))[1] is None
LAB
~~~

### Lab C — Approval lost before remediation

~~~bash
python3 - <<'LAB'
from remediation import Case, STAGES
case = Case()
for stage in STAGES[:3]:
    case.advance(stage, passed=True, independent_approval=True)
try:
    case.advance("remediating", passed=True, independent_approval=False)
except PermissionError:
    print("Authorization lost. Hold the change.")
assert case.quarantined and case.stages[-1] == "approved"
LAB
~~~

### Lab D — Audit checkpoint

~~~bash
python3 - <<'LAB'
from audit_chain import assess
from drift_gate import ROOT, HEAD, read
events = read((ROOT / "audit.json").read_bytes())
assert not assess(events, expected_head=HEAD, expected_count=2)
assert assess(events[:1], expected_head=HEAD, expected_count=2)
LAB
~~~

Each digest includes the prior digest and event payload. The gate binds the baseline, observation and risk record to a fixed local checkpoint. The 30 control declarations and reported exception and recovery metrics still require independent verification. A person who can replace the verifier can replace its checkpoint.

### Lab E — Native local plan comparison

Use Terraform 1.11.4 or OpenTofu 1.9.1 on PATH. The [runner](../labs/chapter-089/run-local.sh) applies and destroys one built-in terraform_data resource per run in a temporary directory. No external providers or cloud credentials are required. Run the commands for the engines installed.

~~~bash
bash run-local.sh terraform
bash run-local.sh tofu
~~~

| Step | Expected result |
|---|---|
| Apply the local baseline and plan again | No difference, exit 0 |
| Change the input file and plan refresh-only | Root output changes, exit 2, no remote resource drift |
| Run a normal plan | One proposed update to terraform_data.record, exit 2 |
| Restore the original input without applying either preview | No difference, exit 0 |
| Destroy the local record | State listing succeeds and is empty |

These exit codes require `-detailed-exitcode`. Exit 1 signals an error. The runner inspects plan JSON because exit 2 by itself cannot explain a change. A provider-backed test is still needed to observe an externally modified cloud resource.

### Lab F — Staging plan

Authorize a reversible test change on a dedicated nonproduction resource. Record identity, target and baseline before making it. Observe both the event feed and scheduled scan, measure detection delay and verify the exact delta. Restore through the owning workflow after review. Recheck inventory, service probes and audit receipts. Attach logs and any coverage gaps to the [acceptance record](../labs/chapter-089/acceptance.md).

## 9. Production incident simulations

| # | Scenario | First action |
|---|---|---|
| 1 | AWS security group opens database port to internet | Restrict ingress through incident controls and inspect database access logs. |
| 2 | Azure NSG rule permits unrestricted inbound traffic | Check effective rules at both subnet and interface before correction. |
| 3 | GCP firewall allows SSH from all sources | Review affected instances and narrow administrative access. |
| 4 | Unexpected unencrypted RDS replacement | Stop cutover and verify encryption of both old and new instances. |
| 5 | Aurora backup retention reduced | Check earliest recoverable time before restoring retention. |
| 6 | PostgreSQL PITR gap exceeds RPO | Identify missing WAL segments and rehearse the latest valid restore. |
| 7 | MongoDB backup policy removed | Reinstate backup scheduling and verify the last usable copy. |
| 8 | Redis ACL widened to all commands | Review effective command and key scopes before narrowing grants. |
| 9 | MSK topic ACL allows anonymous read | Inspect authentication and effective topic permissions. |
| 10 | Kafka min.insync.replicas lowered | Check replication health and producer acknowledgements before correction. |
| 11 | OpenSearch snapshot policy disabled | Restore the schedule and verify repository access. |
| 12 | Elasticsearch shard allocation disabled | Confirm maintenance intent before changing allocation settings. |
| 13 | Snowflake role granted ACCOUNTADMIN | Revoke excessive grants through review and inspect recent queries. |
| 14 | EKS audit logs disabled | Restore required logging and quantify the missing interval. |
| 15 | AKS workload identity binding widened | Compare issuer, audience and subject with the intended workload. |
| 16 | GKE node service account elevated | Review inherited IAM permissions and affected node pools. |
| 17 | Kubernetes ClusterRoleBinding adds cluster-admin | Identify binding subjects and replace unnecessary grants. |
| 18 | Kyverno enforcement changed to Audit | Test a known denial after restoring intended enforcement. |
| 19 | Gatekeeper webhook failure policy Ignore | Inspect admitted requests and restore webhook availability. |
| 20 | Argo CD Application source branch changed | Pause affected sync and verify the intended revision. |
| 21 | Flux Kustomization pruning enabled unexpectedly | Inventory deletion candidates and suspend affected reconciliation. |
| 22 | Terraform remote state lock lost | Stop competing writers and compare state versions with live IDs. |
| 23 | OpenTofu provider lockfile changed | Invalidate prior previews and verify provider checksums. |
| 24 | Pulumi stack drift ignored | Reconcile stack history with provider observations before update. |
| 25 | CloudFormation stack drift reported | Check supported properties and inspect each affected physical resource. |
| 26 | Bicep deployment overwritten outside Git | Compare the effective deployment scope with reviewed parameters. |
| 27 | Ansible host inventory changed to production | Stop execution and identify hosts already changed. |
| 28 | GitHub OIDC trust subject wildcard | Restrict federation and trace sessions issued under the previous policy. |
| 29 | GitLab protected environment removed | Restore protection and review deployments since removal. |
| 30 | S3 audit evidence bucket public | Restrict reads and inspect access to historical versions. |
| 31 | CloudTrail delivery delayed | Check delivery status and leave the missing interval open. |
| 32 | Azure Activity Log export fails | Verify the export destination and restore delivery permissions. |
| 33 | GCP log sink writer loses permission | Repair writer access and verify arrival of a known event. |
| 34 | Scanner misses newly created resources | Reconcile discovery scope with independent resource inventory. |
| 35 | CSPM findings backlog exceeds SLA | Prioritize exposed assets and assign owners to overdue findings. |
| 36 | Exception expires before remediation | Reopen the finding and re-evaluate its compensating controls. |
| 37 | Emergency break-glass role persists | End emergency access and review session activity. |
| 38 | Drift auto-remediation destroys persistent volume | Halt automation and preserve snapshots and recovery metadata. |
| 39 | Controller reconciles against stale plan | Invalidate the plan and obtain a fresh observation and approval. |
| 40 | Cloud API rate limit creates false-negative | Mark coverage unknown and retry with bounded backoff. |
| 41 | KMS key rotation blocks backup restore | Identify the key version and test decryption under the restore role. |
| 42 | Certificate rotation causes admission failure | Check the serving certificate and trusted CA bundle. |
| 43 | FinOps tag removed from RDS | Recover ownership from provider records and correct attribution. |
| 44 | Unexpected object retention change | Verify retention mode, version and effective expiration. |
| 45 | Unapproved region introduced | Identify regional resources and review residency constraints. |
| 46 | Immutable artifact digest mismatches deployment | Quarantine the release and compare registry and deployment receipts. |
| 47 | SLO breaches after automated rollback | Freeze automation and compare service probes with the previous baseline. |
| 48 | NetworkPolicy blocks monitoring agents | Restore narrowly scoped telemetry paths and validate delivery. |
| 49 | Prometheus alert silence remains active | Review silence scope and verify notification routing. |
| 50 | Cost budget exceeds limit after drift | Identify changed cost drivers and stop unauthorized expansion. |
| 51 | Ephemeral resource TTL sweep targets prod | Disable the sweep and reconcile account and run ownership. |
| 52 | StatefulSet volume expansion pending | Inspect PVC conditions, driver support and filesystem expansion. |
| 53 | GitOps controller loses repository access | Restore scoped access and confirm the observed revision. |
| 54 | Audit record timestamps out of order | Reconcile clock offsets and preserve original event order. |
| 55 | Evidence manifest hash mismatch | Quarantine the manifest and compare with a protected checkpoint. |
| 56 | Control owner no longer active | Reassign ownership and review pending exceptions. |
| 57 | Policy exception lacks independent approver | Suspend reliance on the exception until independent review. |
| 58 | RPO metric based on stale backup | Recalculate from a verified recovered commit. |
| 59 | RTO excludes restore validation | Include validation and application probes in downtime. |
| 60 | Cross-region replication lag unobserved | Restore regional telemetry and treat lag as unknown until observed. |

## 10. Production runbooks

Use the [incident checklist](../labs/chapter-089/runbook.md) to record the target, last valid observation, responsible operator, disposition and evidence of recovery.

**R1 — Drift triage** — verify resource, target, desired state, owner and freshness.

**R2 — Unsafe automation** — quarantine, preserve plan, require independent approval.

**R3 — Cloud drift** — AWS Config/CloudTrail, Azure Policy/Activity Logs, GCP Org Policy/Audit Logs.

**R4 — IaC state** — inspect lock, backend, provider, refresh-only and normal plan.

**R5 — Kubernetes** — verify RBAC, admission, CNI and audit scope.

**R6 — GitOps** — verify source revision, Argo CD/Flux ownership and reconciliation.

**R7 — Identity** — revoke wildcard OIDC, investigate IAM and rotate secrets.

**R8 — PostgreSQL/Aurora** — verify PITR, KMS, WAL, RPO/RTO and rollback.

**R9 — MongoDB/Redis/Kafka/OpenSearch** — verify quorum, ACL, ISR, snapshots and recovery.

**R10 — Exception** — independent approver, compensating control, expiry and remediation.

**R11 — Audit** — preserve native source, trusted signature, chain and retention.

**R12 — Closure** — verify SLO, no orphan, native control enforcement and signed handoff.

## 11. Troubleshooting

| Symptom | Likely cause | Recovery |
|---|---|---|
| No drift findings despite cloud changes | missing permissions, recorder disabled, wrong scope | validate read-only identity, recorder coverage and timestamps |
| Terraform plan unexpectedly replaces DB | provider/schema drift, state mismatch | halt. Inspect diff and backups. DBRE approval |
| GitOps keeps reverting hotfix | desired Git revision unchanged | reconcile approved source. Preserve emergency record |
| OPA/Sentinel passes but unsafe change deploys | advisory mode, wrong policy set | inspect deployed enforcement and negative test |
| False-positive drift | computed values, eventual consistency | bounded retry, documented suppression and native verification |
| Audit evidence hash fails | changed payload or canonicalization | quarantine. Recollect from trusted source |
| Remediation causes SLO breach | unintended network/identity impact | halt and rollback with canary/SLO |
| Exception never closes | missing expiry/owner | assign accountable owner, time-bound approval |

## 12. 100-point acceptance

| Domain | Points |
|---|---:|
| Detection architecture and trust boundaries | 15 |
| Multi-cloud, Terraform/OpenTofu and GitOps drift coverage | 20 |
| Classification, approval and safe remediation | 20 |
| Offline labs, negative tests and evidence chain | 20 |
| DBRE restore, RPO/RTO and SLO assurance | 15 |
| Audit retention, incident runbooks and sign-off | 10 |
| **Total** | **100** |

**Pass >=85 and zero critical failures.** Critical includes production target confusion, unapproved destructive automation, fail-open policy, tampered audit, missing DB restore, exceeded RPO/RTO or SLO regression. Publication and synthetic tests do not establish operational or regulatory acceptance.

> **Operational check.** For `kubectl diff`, 0 means no difference, 1 means a difference and values above 1 signal errors. [Terraform](https://developer.hashicorp.com/terraform/cli/commands/plan) with `-detailed-exitcode` uses 2 for changes and 1 for errors. Decode the tool status before applying a shared policy. [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/).

## 13. Official references

- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [Pulumi refresh](https://www.pulumi.com/docs/iac/cli/commands/pulumi_refresh/)
- [CloudFormation drift detection](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html)
- [Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Flux reconciliation](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [AWS Config evaluation](https://docs.aws.amazon.com/config/latest/developerguide/evaluate-config.html)
- [Cloud Asset Inventory feeds](https://docs.cloud.google.com/asset-inventory/docs/monitor-asset-changes)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)

[← 088](088-iac-compliance-testing-audit-evidence-control-mapping-continuous-assurance.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 089](../labs/chapter-089/) · [090 →](090-enterprise-iac-testing-compliance-drift-audit-reliability-capstone.md)
