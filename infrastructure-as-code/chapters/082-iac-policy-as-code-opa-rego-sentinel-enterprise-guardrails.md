# Chapter 082 — IaC Policy as Code, OPA/Rego, Sentinel and Enterprise Guardrails

[← 081](081-infrastructure-as-code-security-foundations-threat-modeling-identity-secrets-management.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 082](../labs/chapter-082/) · [083 →](083-iac-security-scanning-supply-chain-integrity-secrets-detection-continuous-compliance.md)

**Part 17 — Security and Policy · Chapter 082/120 · SRE/DevOps/DBRE**

## Outcomes and scope

A proposed database update changes the storage configuration. The summary says zero deletes, but one resource lists create followed by delete. Should the pipeline continue? By the end of this chapter you will be able to resolve that conflict, test the decision in three engines and explain what still requires independent evidence.

## 1. Enterprise policy architecture

| Stage | Decision | Evidence to retain |
|---|---|---|
| Source review | Is the change authorized and the policy independently maintained? | Commit, ticket, review and policy revision |
| Protected preview | Does this operation affect the expected target? | Principal, target, tool version, protected plan and digest |
| Policy evaluation | Is the input complete and every action permitted? | Schema version, verified bundle revision, decision and reason codes |
| Release | Are approval, state protection, restore readiness and service health current? | Approved artifact identity, backup evidence and canary measurements |
| Runtime | Did the resulting resources match the intent? | Provider events, admission decisions, drift findings and service probes |

Preventive controls block changes before execution. Detective controls report observed violations. Keep independent cloud and admission controls in place because a direct API request may bypass CI. Reconciliation can reverse emergency changes. Coordinate the controller owner and restore Git to the approved state before resuming.

### Trust boundaries

Untrusted PR authors must not control policy bundles, privileged runner images, protected approvals, OIDC claims or production exception registries. Policy data may include credentials, database endpoints and private network structure. Terraform `show -json`, Pulumi exports and Kubernetes diffs may reveal sensitive values. Restrict access, retention and logging.

## 2. OPA and Rego fundamentals

Open Policy Agent (OPA) evaluates a query against policy and data. In the [Rego v1 example](../labs/chapter-082/examples/guardrails.rego), `input` is a normalized staging preview. The decision defaults to false. A single allow rule requires six fields, including a nonempty list of action sequences. The explicit length check matters because `every` succeeds for an empty collection.

| Resource actions | Staging decision | Reason |
|---|---|---|
| `["update"]` | Eligible | One reviewed action type |
| `["delete"]` | Deny | Destruction |
| `["delete","create"]` | Deny | Replacement |
| `["create","delete"]` | Deny | Replacement with the new object created first |
| Empty, absent or unknown | Deny | The lab requires explicit supported actions |

Each resource contributes one sequence. A single denied sequence blocks the preview even when the aggregate destructive count is zero. A permitted update still requires attribute checks for encryption, public access and backup retention in a production adapter.

**CLI behavior.** A successful query can return false. Even `opa eval --fail` accepts a defined false result. The [shell wrapper](../labs/chapter-082/check-staging.sh) requires the expected Boolean decision from this rule and stops on undefined results or errors. Keep the policy and query under independent review. Adding another allow rule can broaden access.

## 3. Sentinel policy lifecycle

Require a typed decision from each engine. OPA raw output can render both a Boolean and a string as the same text. The wrapper now reads structured JSON and accepts exactly one Boolean result. It returns 0 for approval, 1 for denial and 2 for an invalid result or execution error. The comparison checks Sentinel’s exit status independently.

The [Sentinel example](../labs/chapter-082/examples/staging.sentinel) takes the same synthetic preview through a parameter. It checks types, required flags and every action sequence. A condition such as `length(resource_changes) >= 0` accepts every collection, including one containing a database deletion.

A hosted Terraform workflow can import `tfplan/v2`. Inspect each applicable resource change and its action sequence. Account for unknown values, absent fields, incomplete plans and unsupported formats before producing a decision. The local parameter exercise does not implement that import.

Attach the policy set to the intended workspaces. Advisory policies report failures. Soft-mandatory policies may allow an authorized override. For hard-mandatory policies, verify the execution mode and override settings. HCP Terraform policy evaluations can enable overrides even for hard-mandatory policies. Test the effective configuration with a denied plan and inspect who may override it.

The Sentinel CLI returns 0 for pass, 1 for failure, 2 for undefined and 3 for error. A negative test should require an explicit failure. A production gate should stop for all three nonzero outcomes.

## 4. Policy mapping across tools

| Platform | Policy surface | Important limitation |
|---|---|---|
| Terraform/OpenTofu | validated plan JSON with OPA, hosted Terraform imports for Sentinel | plan/state can contain secrets |
| Pulumi | policy packs / CrossGuard, OPA adapter | preview is not an immutable apply guarantee |
| CloudFormation | Guard, hooks, SCP, Config | stack rollback cannot restore deleted data |
| Bicep/Azure | Azure Policy, what-if, RBAC | what-if can be incomplete. Require expiry by policy |
| Ansible | ansible-lint, inventory checks, custom rules | check mode is not fully side-effect free |
| Kubernetes | Gatekeeper, Kyverno, ValidatingAdmissionPolicy | webhook failurePolicy and timeout are critical |
| Argo CD/Flux | PR gates, admission, AppProject/RBAC | controller permissions can bypass CI |
| AWS/Azure/GCP | org policies, IAM boundaries, audit | organizational guardrails need separate ownership |

## 5. Enterprise guardrail catalog

- **Identity and provenance** — Verify account, subscription, project, cluster, workload identity, approved artifact and policy bundle. Refresh decisions after changes to any of them.
- **Data protection** — Require restricted encrypted state, supported locking, recoverable keys, private access and tested backup retention. Protect the plan JSON as strictly as state.
- **Change safety** — Review destruction, replacement, ownership transfers and public exposure. Block missing evidence for protected attributes.
- **Operations** — Require an owner, cost center, classification, audit destination, recovery evidence and service thresholds. Stop when health data is missing or stale.

### Exceptions and break-glass

Exceptions require an exact control ID, scope, affected resource, ticket, business reason, independent approver, compensating control and expiry. Never allow a blanket production exemption, indefinite waiver, self-approval or policy-bundle modification by the same deployment principal. Break-glass use must be logged, time-bound, reviewed and followed by reconciliation.

## 6. SRE/DBRE production scenarios

**PostgreSQL/RDS/Aurora** — deny instance deletion/replacement, unencrypted storage, backup-retention reduction and unsafe parameter changes without DBRE approval. **MongoDB** — deny quorum loss, backup removal and exposed administrative endpoints. **Redis** — protect persistence, ACLs and failover readiness. **Kafka/MSK** — enforce TLS, IAM/SASL and ISR safeguards. **OpenSearch/Elasticsearch** — enforce snapshot and shard/IOPS review. **Snowflake** — enforce restricted network/role changes. **EKS/AKS/GKE** — enforce namespace RBAC, PDB, CSI snapshots, admission and GitOps ownership.

Policy may block urgent remediation. Design a documented emergency override path with a second approver, compensating safeguards and post-incident audit. Do not silently switch production enforcement to advisory.

## 7. Executable hands-on labs

### Lab 1 — Offline release envelope

Start at the repository root with Bash and Python 3.10+. Remain in the lab directory for later commands.

~~~bash
cd infrastructure-as-code/labs/chapter-082
bash run-preflight.sh
~~~

The safe envelope passes. The unsafe envelope fails for an AWS account mismatch, a declared deletion and absent policy enforcement. The script requires an explicit denial (exit 1). An input parsing error (exit 2) fails preflight. The suite then runs 97 tests.

The outer lab envelope checks 19 declarations, a ticket, exact targets and the preview file digest. The inner staging preview is the object shared by the three evaluators. A digest cannot establish who produced the preview. Boolean claims cannot establish that a restore or an identity check succeeded.

### Lab 2 — Cross-engine comparison

Install both CLIs on PATH for this exercise. Local validation used OPA 1.23.3 and Sentinel 0.40.0. The CI examples run Python preflight only.

~~~bash
opa check --strict examples/*.rego
opa test --fail-on-empty examples/*.rego
bash check-staging.sh examples/opa-input.json
sentinel apply -param "candidate=$(cat examples/opa-input.json)" examples/staging.sentinel
python3 compare_engines.py
~~~

Expect six passing Rego tests and 33 shared cases with two approvals and 31 denials. Each evaluator must match the expected result. The comparison rejects tool errors masquerading as denials. Use synthetic data only because command arguments may be visible to other processes.

### Lab 3 — Exception lifecycle

The registry exercise permits one staging owner-tag record for db-lab with a named requester and independent approver. Its UTC expiry must be in the future and at most 24 hours away. This limits remaining validity. In production also check original issuance, authorization and renewal history.

~~~bash
python3 - <<'LAB'
from datetime import timedelta
from exceptions import assess
from test_exceptions import SAFE, NOW
assert not assess([SAFE], NOW)
assert assess([SAFE], NOW + timedelta(hours=24))
assert assess([dict(SAFE, control_id="deny_destroy")], NOW)
LAB
~~~

A well-formed registry entry grants no authority. The release envelope rejects all waivers. A production service must independently bind any approved exemption to the exact policy, identity, resource, environment, time and change.

### Lab 4 — Promotion after an audit failure

~~~bash
python3 - <<'LAB'
from promotion import Promotion, STAGES
p = Promotion()
for stage in STAGES[:-1]:
    p.advance(stage, True)
try:
    p.advance("audit", False)
except PermissionError:
    print("Last completed stage", p.completed[-1])
assert p.halted and p.completed[-1] == "promote"
LAB
~~~

Promotion already occurred. Freeze further changes, check provider events and recover the missing receipt before deciding whether to repair. The simulator records decisions in memory. Real recovery requires durable evidence.

### Lab 5 — Stateful incident tabletop

An RDS replacement has no recent point-in-time restore evidence. An Azure exemption has expired and a Kubernetes admission webhook is unreachable. Record three separate blockers. Reject the replacement even if the aggregate count is zero, verify Azure enforcement at the relevant scope and test admission with a known denial after recovery. Require an independently reviewed preview, isolated restore evidence and healthy probes before resuming.

## 8. Production incident simulations

| # | Incident | Containment |
|---|---|---|
| 1 | OPA unavailable during deploy | Hold promotion and replay positive and negative probes after recovery. |
| 2 | Policy bundle signature invalid | Quarantine the bundle and verify its source, signing key and revision. |
| 3 | Rego rule accidentally permits all | Disable the affected release path and rerun previously denied cases. |
| 4 | Sentinel advisory mode on production | Inspect policy enforcement and override rights before resuming. |
| 5 | Sentinel policy set unattached | Attach the set to intended workspaces and repeat a denied run. |
| 6 | Wrong workspace policy scope | Inventory affected workspaces and check project inheritance. |
| 7 | Terraform plan JSON secret exposed | Restrict artifacts and rotate credentials exposed through the plan. |
| 8 | OpenTofu provider schema change | Block normalization until the changed fields have contract tests. |
| 9 | CloudFormation delete bypass | Inspect stack deletion events, retention settings and independent backups. |
| 10 | Azure Bicep policy exemption expired | Check effective assignment and require a new reviewed exemption if needed. |
| 11 | Pulumi policy pack version drift | Recover the approved pack version and repeat preview. |
| 12 | Kubernetes admission fail-open | Inspect requests admitted during the outage and restore enforcement. |
| 13 | Gatekeeper webhook timeout | Check endpoints, certificates and API server connectivity. |
| 14 | Kyverno background audit only | Confirm admission mode and test a violating resource at admission. |
| 15 | GitOps bypass via direct kubectl | Review direct API permissions and reconcile the live diff into Git. |
| 16 | GitOps prune protected namespace | Pause affected reconciliation and inspect dependent objects and volumes. |
| 17 | IAM policy privilege escalation | Restrict the changed grants and inspect sessions issued under them. |
| 18 | S3 state backend public access | Block public reads and inventory exposed state versions. |
| 19 | Unencrypted RDS volume | Stop provisioning and review encrypted migration and restore options. |
| 20 | PostgreSQL cluster replacement | Hold replacement and verify restore, replication and cutover plans. |
| 21 | Aurora backup retention reduced | Confirm recoverable history before accepting any shorter window. |
| 22 | MongoDB backup disabled | Restore backup scheduling and verify the latest usable recovery point. |
| 23 | Redis persistence disabled | Check durability requirements and establish a tested recovery copy. |
| 24 | MSK broker encryption disabled | Inspect broker and client encryption settings before rollout. |
| 25 | OpenSearch snapshots missing | Verify repository access and restore a representative index in isolation. |
| 26 | Snowflake network policy weakened | Restrict the new access paths and audit recent logins. |
| 27 | Unapproved wildcard CIDR | Remove broad ingress and confirm approved source ranges. |
| 28 | Production resource without tags | Identify the service owner and correct classification before release. |
| 29 | Missing owner on exception | Suspend the record until accountability is established. |
| 30 | Exception expiration ignored | Invalidate cached decisions and review use after expiry. |
| 31 | Exception approval self-signed | Require separate requester and reviewer identities. |
| 32 | Change ticket mismatched | Rebind the approved ticket to the exact change and target. |
| 33 | Artifact digest mismatch | Quarantine the artifact and rebuild from the approved revision. |
| 34 | Wrong AWS account | Check caller identity and the target account before replanning. |
| 35 | Wrong Azure subscription | Verify tenant and subscription against the approved deployment scope. |
| 36 | Wrong GCP project | Verify the resource project and impersonated principal. |
| 37 | Wrong Kubernetes context | Check API endpoint, namespace and effective service account. |
| 38 | Plan destroy not reviewed | Inspect both replacement orders and the deletion list. |
| 39 | State lock disabled | Stop concurrent writers and verify state lineage before continuing. |
| 40 | Provider download unverified | Quarantine provider caches and verify trusted checksums. |
| 41 | Cost threshold bypass | Recompute projected spend and obtain FinOps review. |
| 42 | SLO canary unhealthy | Stop traffic expansion and compare the control group with the canary. |
| 43 | Emergency break-glass abused | Contain active sessions and reconcile actions with access approvals. |
| 44 | Audit log tampering | Preserve independent event copies and investigate evidence gaps. |
| 45 | DR restore evidence missing | Require a fresh isolated restore and business-level verification. |

## 9. Production runbooks

Record the owner, affected targets, timeline and supporting evidence in the incident ticket. Use the [standalone checklist](../labs/chapter-082/runbook.md) during the exercise.

**R1 — OPA unavailable** — freeze privileged promotion, verify bundle and service health, do not fail open. Verify a healthy decision endpoint and retain a denial receipt.

**R2 — Rego regression** — isolate changed rule, replay deny cases, restore signed known-good bundle. Compare the restored decision matrix with the approved baseline.

**R3 — Sentinel bypass** — inspect policy-set attachment, advisory/soft/hard mandatory and overrides. Record the workspace, evaluation mode and effective override permissions.

**R4 — Bundle tampering** — quarantine the bundle, verify trust roots and investigate signer compromise before key rotation. Confirm the approved revision is active on each evaluator.

**R5 — Sensitive plan exposure** — restrict artifacts, revoke access, rotate secrets, audit state. Inventory downloads and review log retention before closing exposure.

**R6 — CloudFormation** — block destructive change sets, inspect stack policies and recovery. Reconcile retained physical resources against stack events.

**R7 — Azure Policy** — validate scope, exemption owner, expiration and RBAC. Verify the assignment applies after revocation or expiry.

**R8 — Pulumi** — pin policy pack, verify stack target and partial update recovery. Compare provider state with the stack before retrying an interrupted update.

**R9 — Kubernetes admission** — verify failurePolicy, webhook availability, Gatekeeper/Kyverno enforcement. Replay an allowed request and a denied request against matching resources.

**R10 — GitOps drift** — verify controller owner and PR-based change authority. Confirm one writer per field and verify the observed revision.

**R11 — DBRE** — stop destructive changes. Verify PITR, backup, restore, lag/quorum, RPO/RTO. Reconcile restored records and measure both recovery objectives.

**R12 — Emergency override** — independent approval, narrow scope, expiry, compensating controls, audit. Review every use and confirm access ends at expiry.

## 10. Troubleshooting

| Symptom | Investigation | Safe action |
|---|---|---|
| OPA unexpectedly allows | default rule, input schema, bundle version | disable deployment and test deny cases |
| OPA unexpectedly denies | missing input, wrong path, bundle mismatch | correct data. Never bypass silently |
| Sentinel reports but does not block | advisory/soft mandatory, workspace attachment | verify enforcement level and override rules |
| Admission webhook times out | failurePolicy, API server, webhook pods | halt risky changes. Restore admission safely |
| Exception still effective after expiry | clock, scope, registry sync | revoke and audit exception |
| Database replacement proposed | plan actions, dependency graph | block. Require DBRE and restore evidence |
| Policy gate exposes secrets | logs, plan JSON, artifact retention | quarantine, rotate and redact |
| GitOps repeatedly reverts changes | resource ownership, reconciliation | restore single writer and protected Git flow |

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Policy architecture and trust boundaries | 15 |
| OPA/Rego and Sentinel design | 20 |
| Cloud, Kubernetes and GitOps guardrails | 20 |
| Executable labs and negative automated tests | 15 |
| Stateful SRE/DBRE recovery and incident response | 15 |
| Exception governance, audit and rollout SLO | 15 |
| **Total** | **100** |

**Pass >=85**, zero critical failures, independently verified native policy results, signed security/SRE/DBRE approval and tested restore evidence. Critical failures include production allow-all, wrong target, destructive database change, unencrypted exposed state, indefinite exemption, unsigned artifact or failed SLO. **Publication is not production certification.**

> **Operational check.** Use opa test with --fail-on-empty so a discovery mistake cannot produce a passing empty suite. [OPA testing](https://www.openpolicyagent.org/docs/policy-testing).

## 12. Official references

- [OPA CLI](https://www.openpolicyagent.org/docs/cli)
- [OPA testing](https://www.openpolicyagent.org/docs/policy-testing)
- [OPA bundles](https://www.openpolicyagent.org/docs/management-bundles)
- [Sentinel CLI decisions](https://developer.hashicorp.com/sentinel/docs/commands/apply)
- [Sentinel configuration](https://developer.hashicorp.com/sentinel/docs/configuration)
- [HCP Terraform policy sets and overrides](https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement/manage-policy-sets)
- [Sentinel tfplan/v2](https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement/import-reference/tfplan-v2)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Terraform show](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Kubernetes admission webhooks](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [Azure Policy exemptions](https://learn.microsoft.com/en-us/azure/governance/policy/concepts/exemption-structure)
- [CloudFormation Guard](https://docs.aws.amazon.com/cfn-guard/latest/ug/what-is-guard.html)
- [Pulumi policies](https://www.pulumi.com/docs/discovery-governance/concepts/policy-as-code/)

[← 081](081-infrastructure-as-code-security-foundations-threat-modeling-identity-secrets-management.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 082](../labs/chapter-082/) · [083 →](083-iac-security-scanning-supply-chain-integrity-secrets-detection-continuous-compliance.md)
