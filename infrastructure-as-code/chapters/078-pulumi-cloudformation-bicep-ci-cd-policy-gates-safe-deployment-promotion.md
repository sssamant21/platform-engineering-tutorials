# Chapter 078 — Pulumi, CloudFormation and Bicep CI/CD Pipelines, Policy Gates and Safe Deployment Promotion

[← 077](077-terraform-opentofu-ci-cd-pipelines-plan-apply-controls-state-safe-delivery.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 078](../labs/chapter-078/) · [079 →](079-ansible-kubernetes-gitops-ci-cd-automation-environment-promotion-production-change-controls.md)

**Part 16 — IaC CI/CD · Chapter 078/120 · Enterprise SRE/DevOps/DBRE**

## Learning outcomes and prerequisites

The Pulumi preview succeeds. CloudFormation reports a conditional replacement for a database. Azure what-if leaves a network dependency unresolved. Can this release advance? By the end of the chapter you will be able to explain which evidence is missing, test the decision and preserve the state of a partially completed rollout.

Use Bash and Python 3.12 for the offline lab. The optional local tool exercise requires Linux x86-64, venv, curl, tar, sha256sum and network access for installation. No cloud account is required.

## 1. Reference architecture

A release can coordinate three independent operations. Each has its own target, credentials, review evidence and recovery procedure. A controller records progress for each operation. It cannot roll back three platforms as one transaction.

| Phase | Who acts | Evidence required to proceed |
|---|---|---|
| Source validation | Isolated CI worker | Reviewed revision, dependencies and test results |
| Preview | Trusted job for each target | Complete proposed operations, input versions, target and diagnostics |
| Policy and approval | Independent reviewers | Decision tied to the exact evidence and an expiry |
| Recovery check | DBRE and service owner | Tested restore, acceptable replication health and a cutover plan |
| Revalidation | Release controller | Matching identity, inputs, scope, policy and current target state |
| Canary | Authorized deployer | Bounded change, observed health and a recovery owner |
| Promotion and audit | Release owner | Fresh authorization, working audit capture and final per-target results |

Plan execution order from dependencies. If an application needs a new network path, validate routing, DNS and access from the workload before directing traffic to it. Do not infer connectivity from a successful template deployment.

## 2. Tool-specific review boundaries

### Pulumi

Confirm the backend URL, organization where applicable, project, stack, provider versions and effective cloud identity. The Automation API runs the Pulumi CLI. Preview executes the program, so use trusted code and a controlled runner. Review operations and resource URNs, replacements, aliases, unknown inputs and mandatory policy results. Inspect the current checkpoint and lock owner after an interrupted update.

A preview JSON file records an observation. Passing review does not cause a later update to replay that file. Recheck the program and inputs immediately before update. Require policy enforcement during the update as well as the preview.

### AWS CloudFormation

Creating a change set writes AWS metadata. Creating one for a new stack can leave a stack in REVIEW_IN_PROGRESS. For an existing stack, record the account, region, stack ID, change set ID, parameters, capabilities and execution role. Wait for creation to finish, collect all result pages and inspect nested changes where relevant. Confirm CREATE_COMPLETE and AVAILABLE before considering execution. Reject an obsolete change set.

Review each action and the replacement impact of modifications. The Replacement field can be True, False or Conditional. Inspect property details and RequiresRecreation when the impact is uncertain. A conditional database replacement requires an explicit recovery and migration decision. Termination protection guards stack deletion and cannot establish that an update will preserve every resource.

Execute only the approved change set ID in the intended account and region. Recheck state and approvals if anything changes. For StackSets, also review accounts or organizational units, regions, concurrency and failure tolerance.

### Azure Bicep

Local compilation produces an ARM template. Azure what-if evaluates proposed changes at a specific deployment scope and requires deployment-level permissions. Bind review to the tenant, subscription, scope, deployment mode, compiled artifact and effective parameter versions. Inspect diagnostics and resource-level and property-level changes. An ignored or unresolved resource can leave a gap in the assessment.

In incremental mode, resources omitted from the template normally remain, but properties omitted from a declared resource may reset to defaults. Review complete-mode deletion separately. For deployment stacks, inspect the configured action when resources become unmanaged. A what-if result is evidence for a subsequent deployment, not an executable change set.

**Opening decision.** Stop the release. Resolve the CloudFormation replacement risk and obtain complete Azure network evidence. A successful Pulumi preview cannot satisfy either requirement.

## 3. Security, policy and authorization

An approved preview is specific to the tool and target. The local ARM check compares the workspace name, resource type, API version, location expression, SKU and retention against the reviewed example. Run a separate Azure what-if at the intended scope before any deployment decision.

Separate pull-request validation from privileged delivery. Restrict federated trust by issuer, subject, audience and release context. Verify the actual principal and target after obtaining credentials. Serialize jobs that touch the same resources and recheck the approved revision after obtaining the release slot.

Keep the reviewed source, tool and policy versions, parameters, target identities, artifact digests, timestamps and ticket together in a protected release record. Verify the approver independently. A digest detects a mismatch only if the expected value is trusted. Compromise of both the evidence and its reference permits substitution.

Retain restricted native evidence alongside any summary. A common summary must preserve uncertainty, incomplete pages, policy failures and unknown operations. Avoid placing raw state, secret values or unrestricted preview logs in tickets.

## 4. Stateful SRE and DBRE safety

| Workload | Verify before release | Stop signal |
|---|---|---|
| PostgreSQL, RDS or Aurora | Point-in-time recovery (PITR), tested restore, endpoint cutover and connections | Backup gap, unexpected replacement or replay lag |
| MongoDB | Voting majority, oplog window and restore evidence | Maintenance risks quorum |
| Redis | Persistence, reconnect behavior and cache warming | Failover errors or rising p99 latency |
| Kafka or MSK | In-sync replicas and reassignment capacity | Under-replicated partitions |
| OpenSearch or Elasticsearch | Disk headroom, shard recovery and query latency | Storage saturation or rejected searches |
| EKS or AKS | Eviction limits, spare nodes and volume topology | Blocked drain or unavailable storage |

Infrastructure rollback does not recover lost transactions. Require a separate restore rehearsal and application consistency checks. For changes that affect every client at once, evaluate a parallel environment and controlled cutover before promising a canary.

## 5. Hands-on labs

### Lab A — Inspect a three-tool review

From the repository root, run the standard-library preflight.

~~~bash
cd infrastructure-as-code/labs/chapter-078
bash run-preflight.sh
~~~

Expect 65 passing tests, a safe fixture pass and an intentional denial of the unsafe fixture. A denial returns 1. An evidence or policy parsing error returns 2. The [gate](../labs/chapter-078/governance_gate.py) compares a [synthetic review bundle](../labs/chapter-078/fixtures/review.json) with an exact allowlist. The bundle is a simplified exercise, separate from the local tool examples. It contains no native API responses or verified signatures.

Stay in the lab directory. Recompute the digest after changing the CloudFormation replacement decision.

~~~bash
python3 - <<'PY'
import hashlib, json, tempfile
from pathlib import Path
from governance_gate import BUNDLE, validate
record = json.loads(Path("fixtures/safe.json").read_bytes())
policy = json.loads(Path("policy.json").read_bytes())
data = json.loads(BUNDLE.read_bytes())
data["previews"]["cloudformation"]["replacement"] = "Conditional"
with tempfile.TemporaryDirectory() as tmp:
    changed = Path(tmp) / "changed.json"
    changed.write_text(json.dumps(data))
    record["preview_digest"] = "sha256:" + hashlib.sha256(changed.read_bytes()).hexdigest()
    result = validate(record, policy, changed)
    if result != ["unreviewed cloudformation preview"]:
        raise SystemExit("Unexpected policy result")
    print(result)
PY
~~~

The digest matches the modified bytes. The operation still fails review. The other tests exercise Pulumi deletes and unknowns, incomplete CloudFormation pagination, Azure scope changes and unresolved what-if results. This lab intentionally denies all deviations from one approved example. A production adapter must interpret the full native schema.

### Lab B — Expire an approval during a canary

The [simulator](../labs/chapter-078/pipeline.py) requires a stable review ID, explicit Boolean decisions and nondecreasing timestamps. The example grants a 900-second review window beginning at preview. A real release would use a trusted clock and organization-specific expiry rules.

~~~bash
python3 - <<'PY'
from pipeline import Promotion, STAGES
p = Promotion()
for stage in STAGES:
    try:
        p.advance(stage, True, review="release-A", now=910 if stage == "promote" else 10)
    except PermissionError:
        print("Stopped at", stage)
        break
if not p.stopped or "canary" not in p.completed or "promote" in p.completed:
    raise SystemExit("Unexpected promotion result")
PY
~~~

At exactly 900 seconds the review expires. The canary has already run. Preserve its status, refresh evidence and obtain new approval before expanding the release. Audit readiness is checked before promotion. A failed final audit leaves promotion recorded and requires reconciliation.

### Lab C — Run local tool checks

Review [the setup script](../labs/chapter-078/run-native.sh) and [the runner](../labs/chapter-078/native.py) before running them. Installation pins direct Python packages and verifies the Pulumi and Bicep binary downloads. For production also lock transitive dependencies and verify provenance.

~~~bash
bash run-native.sh
~~~

| Tool | Local success criteria | Still requires a live environment |
|---|---|---|
| Pulumi | Two expected create operations for a stack root and synthetic component, empty checkpoint after preview | Real provider identity, permissions, state and update |
| CloudFormation | cfn-lint accepts the log group and rejects an invalid property | Service validation, change set, IAM and rollback |
| Bicep | Compiler emits one workspace with 30-day retention and rejects a type mismatch | What-if, Azure Policy, RBAC and deployment |

Pulumi creates a temporary local stack and uses a disposable passphrase. Neither update nor destroy runs. The AWS and Azure examples are never submitted for deployment. See [preview procedures](../labs/chapter-078/preview-commands.md) for the different authorization requirements.

### Lab D — CI and GitOps handoff

The [GitHub Actions](../labs/chapter-078/github-actions.yml.example) and [GitLab CI](../labs/chapter-078/gitlab-ci.yml.example) examples run only the offline preflight. Their example filenames keep them inactive. The GitHub checkout action is pinned and checkout credentials are not persisted. The runner label and Python image tag remain mutable. Verify the execution environment before granting deployment authority.

A VPC change, a Pulumi-managed cluster add-on and a Bicep network change precede an Argo CD application release. Assign one writer for each managed field. If PITR verification fails during the canary, stop expansion and pause the application handoff. Record the last verified restore point, canary traffic, database health, stack status and owners. Determine which changes already took effect. Require a new recovery decision before resuming.

## 6. Production incident simulations

| # | Scenario | Containment |
|---|---|---|
| 1 | Pulumi stack mismatch | Compare expected backend, project and stack before retrying |
| 2 | Pulumi secret provider key unavailable | Preserve ciphertext and verify authorized key recovery access |
| 3 | Pulumi partial update | Compare checkpoints with live provider inventory |
| 4 | Pulumi concurrent operation | Find the active operation owner before considering cancellation |
| 5 | CloudFormation change set stale | Discard obsolete approval and review a fresh change set |
| 6 | CloudFormation rollback failed | Preserve stack events and identify the first failed dependency |
| 7 | CloudFormation stack UPDATE_ROLLBACK_FAILED | Resolve the blocking resource before an approved continue-rollback |
| 8 | CloudFormation termination protection blocks action | Keep protection enabled and investigate the intended deletion |
| 9 | CloudFormation StackSet targets wrong OU | Stop expansion and check account and region targeting |
| 10 | CloudFormation drift not reviewed | Compare supported resource drift with the proposed changes |
| 11 | Bicep wrong tenant | Reauthenticate against the intended tenant |
| 12 | Bicep wrong subscription | Verify the effective subscription and principal |
| 13 | Bicep wrong deployment scope | Rebuild the review at the intended deployment scope |
| 14 | Bicep what-if false assurance | Resolve ignored resources and incomplete diagnostics |
| 15 | Azure deployment stack deletion risk | Inspect the action on unmanage and affected resource list |
| 16 | Azure policy deny | Identify the denying policy and correct the template |
| 17 | OIDC token audience mismatch | Deny credential exchange and check issuer and audience |
| 18 | Long-lived secret in CI logs | Revoke the exposed credential and restrict logs |
| 19 | Tampered Pulumi provider plugin | Quarantine the plugin and verify its approved origin |
| 20 | Unpinned GitHub Action | Replace the mutable reference with a reviewed full commit |
| 21 | Runner compromise | Isolate the worker and revoke exposed credentials |
| 22 | Plan artifact wrong commit | Invalidate approval and regenerate from the reviewed source |
| 23 | Approval bypass | Block execution and inspect the protected environment |
| 24 | Missing state checkpoint | Verify backup integrity before recovering state |
| 25 | Database replacement in change set | Block execution and review data migration and recovery |
| 26 | RDS PITR restore gap | Restore backup continuity and repeat a point-in-time restore |
| 27 | PostgreSQL replication lag | Measure replay position and defer cutover |
| 28 | MongoDB election during promotion | Preserve a voting majority and check replication |
| 29 | Redis failover p99 regression | Check client reconnection and backend load |
| 30 | MSK under-replicated partitions | Stop broker changes and restore replication health |
| 31 | OpenSearch disk saturation | Review queue depth and storage headroom |
| 32 | EKS PDB blocked rollout | Check spare capacity and disruption budgets |
| 33 | AKS node drain disruption | Pause drains and restore workload availability |
| 34 | GitOps dual ownership | Stop the second writer and reconcile the approved revision |
| 35 | Canary error-budget burn | Halt traffic expansion and compare baseline metrics |
| 36 | Missing audit evidence | Preserve operation IDs and reconstruct actual changes |

## 7. Production runbooks

**R1 — Target preflight** — Verify project, stack, backend, AWS account, Azure tenant/subscription and deployment scope before any privileged operation.

**R2 — Identity and provenance** — Validate OIDC audience/subject, scoped roles, protected runner, source signature and pinned artifacts.

**R3 — Pulumi preview** — Review resource replacements, secrets handling, policy findings and state locks and preserve operation logs.

**R4 — CloudFormation change set** — Confirm exact stack, change set, region, parameters, capabilities, deletes and rollback policy.

**R5 — Bicep what-if** — Validate subscription, resource group, deployment scope, policy findings and destructive changes.

**R6 — Approval** — Require independent SRE/security/DBRE approval bound to digest, target, source commit and ticket.

**R7 — Stateful DBRE** — Check PITR, backups, replica lag, quorum, RPO/RTO and actual restore drill before change.

**R8 — Partial deployment** — Stop subsequent promotions, capture checkpoints, inspect real resource state and never assume automatic rollback.

**R9 — Canary SLO** — Pause on p99, availability, lag or error-budget breach and coordinate forward fix or rollback.

**R10 — Audit and handover** — Archive immutable evidence, service health, ownership, state backup and post-change review.

## 8. Troubleshooting matrix

| Symptom | Diagnose | Safe response |
|---|---|---|
| Pulumi update locked | active operation and backend | identify owner and do not blindly unlock |
| CloudFormation rollback failed | stack events, dependencies | freeze, follow documented continue-rollback plan |
| Bicep what-if noisy | API default properties and scope | inspect actual change and policy |
| Wrong provider identity | cloud account/subscription and OIDC claims | abort and revoke session |
| Partial cross-cloud promotion | tool status, dependency and health | freeze other environments, reconcile actual state |
| Database latency spikes | p99, replication, storage metrics | stop promotion, assess data consistency |
| GitOps drift loop | resource owner and reconciliation | eliminate dual writers |

## 9. 100-point final assessment

| Domain | Points |
|---|---:|
| Multi-tool architecture and preview semantics | 20 |
| CI/CD identity, provenance and policy enforcement | 20 |
| State, change-set and Azure deployment safety | 20 |
| Executable negative-path tests and evidence | 15 |
| SRE/DBRE incidents, recovery and runbooks | 15 |
| SLO, GitOps handoff and audit | 10 |
| **Total** | **100** |

Pass with at least 85 points and zero critical findings. Wrong targets, unauthorized destructive changes, leaked secrets, approval bypass, untested database recovery and failed service objectives block acceptance. Local results cannot establish production readiness.

> **Operational check.** CloudFormation validates some failure conditions when creating a change set. Runtime failures such as custom resource errors remain possible. [CloudFormation change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html).

## 10. Official references

- [Pulumi preview](https://www.pulumi.com/docs/iac/cli/commands/pulumi_preview/)
- [Pulumi Python SDK and Automation API](https://www.pulumi.com/docs/reference/pkg/python/pulumi/)
- [State and backends](https://www.pulumi.com/docs/iac/concepts/state-and-backends/)
- [Pulumi policies](https://www.pulumi.com/docs/discovery-governance/concepts/policy-as-code/)
- [CloudFormation change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html)
- [ResourceChange and replacement](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_ResourceChange.html)
- [DescribeChangeSet](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_DescribeChangeSet.html)
- [Continuing an update rollback](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-continueupdaterollback.html)
- [Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [ARM deployment modes](https://learn.microsoft.com/en-us/azure/azure-resource-manager/templates/deployment-modes)
- [Bicep CLI](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/bicep-cli)
- [Azure deployment stacks](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deployment-stacks)
- [CloudFormation lint](https://github.com/aws-cloudformation/cfn-lint)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [GitLab deployment approvals](https://docs.gitlab.com/ci/environments/deployment_approvals/)

[← 077](077-terraform-opentofu-ci-cd-pipelines-plan-apply-controls-state-safe-delivery.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 078](../labs/chapter-078/) · [079 →](079-ansible-kubernetes-gitops-ci-cd-automation-environment-promotion-production-change-controls.md)
