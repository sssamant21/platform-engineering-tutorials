# Chapter 076 — Infrastructure as Code CI/CD Foundations, Pipeline Architecture and GitOps Integration

[← 075](075-pulumi-enterprise-platform-automation-multi-cloud-sre-dbre-reliability-capstone.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 076](../labs/chapter-076/) · [077 →](077-terraform-opentofu-ci-cd-pipelines-plan-apply-controls-state-safe-delivery.md)

**Part 16 — IaC CI/CD · Chapter 076/120 · SRE/DevOps/DBRE**

## Learning outcomes

A pull request passes every test. While it waits for approval, the proposed network change is regenerated and a CI job patches an application that Argo CD manages. Should the release proceed? This chapter shows how to check the exact change, stop a stale approval and resolve competing writers.

Part 16 begins with a local lab using Python 3.12, Bash and the Python standard library. No account, cluster or infrastructure credentials are required.

## 1. Enterprise delivery architecture

Continuous integration (CI) checks a proposed change. Continuous delivery (CD) prepares reviewed changes for release. Continuous deployment can automate release after the required checks pass. GitOps describes how a controller obtains and reconciles versioned desired state. A team can use CI for validation, a protected job for provisioning and a GitOps controller for application delivery.

| Step | Responsible actor | Required result |
|---|---|---|
| Validate a pull request | Isolated CI worker | Formatting, tests and security checks pass without deployment credentials |
| Prepare a proposal | Trusted planning job | Target, source revision, dependencies, configuration and proposed operations recorded |
| Approve | Authorized reviewer | Decision bound to the exact proposal and a validity window |
| Recheck and execute | Scoped release identity | Verify evidence and target after obtaining the deployment slot |
| Observe | SRE and DBRE | Canary meets service and data safety criteria |
| Promote and reconcile | Designated owner for each resource | Confirm intended revision, actual health and audit evidence |

An untrusted pull request can modify test scripts. Isolate its runner from privileged caches, writable backend state, protected secrets and deployment credentials. Treat a privileged preview as code execution. Never promote arbitrary pull-request artifacts into an authenticated deployment job.

## 2. Core design decisions

**Identity.** Use short-lived credentials where supported. For OpenID Connect (OIDC), constrain issuer, audience and subject to the intended repository and release context. Verify the resulting cloud principal and target. A valid token alone cannot establish that the account, subscription, project, region or stack is correct.

**Artifact integrity.** Pin dependencies, check provenance and record the reviewed revision. Keep plans and state in restricted storage with encryption, retention and access logging. A digest detects changed bytes only when the expected digest comes from a trusted record. An attacker able to replace both files can recompute it. Require independent authorization bound to the target, plan, policy version and expiry.

**Concurrency.** Serialize releases that share a target, including writers outside the primary CI system. A GitLab resource group coordinates participating jobs within its project. Backend locking depends on the backend and operation. Do not assume a lock survives the wait for human approval. Recheck drift, approvals and revision after acquiring the deployment slot. Supersede stale work instead of applying it out of order.

| Tool | Review artifact or mode | Important limitation |
|---|---|---|
| Terraform and OpenTofu | Speculative plan or saved plan | An ordinary apply can generate a different plan. Protect saved plans as sensitive and reject stale inputs |
| Pulumi | Preview for a specific backend and stack | Running the program can have side effects. A preview alone does not bind a later update |
| CloudFormation | Change set for the intended stack | Review replacements and removals. Execution can still fail on permissions, quotas or service constraints |
| Bicep | ARM what-if at the chosen scope | Review unresolved or ignored changes before deployment |
| Ansible | Check mode and optional diff | Modules vary in support. A task with `check_mode: false` can make changes even under `--check`. Diffs can expose secrets |

## 3. IaC pipelines and GitOps

In the single-field Argo CD simulation, test a live edit against the same Git revision with self-healing first disabled and then enabled. If CI also writes that field, stop and resolve ownership before forcing reconciliation. Review pruning separately because it can delete resources.

Assign one intended writer per managed field. Record exceptions when controllers cooperate on the same object. The example below uses Argo CD for an application and an autoscaler for its replica count.

| Resource or field | Intended writer | How CI contributes |
|---|---|---|
| Network, cluster and workload identity | Approved infrastructure workflow | Validate and review the infrastructure proposal |
| Deployment container image | Argo CD | Propose a reviewed change to the image digest in Git |
| Deployment replica count with autoscaling | Horizontal Pod Autoscaler | Validate the scaling policy and avoid repeatedly setting a fixed count |
| Custom resource status | Responsible operator | Check readiness without writing the status field |

An Argo CD application can report drift without automatically correcting it. For an already-synced single source, live-only drift normally needs automated sync with self-healing enabled for automatic repair. A new revision, manual sync or another source can still cause reconciliation. Flux Kustomizations normally detect and correct drift during reconciliation. Check suspension, exclusions and controller health before predicting the outcome.

## 4. Production DBRE guardrails

Review recovery evidence before authorizing stateful changes and recheck it before a canary. Define thresholds and stop conditions with the service owners. A replacement that affects every client at once may need a parallel migration and cutover instead of a canary.

| System | Evidence before change | Reason to pause |
|---|---|---|
| PostgreSQL or Aurora | Restore rehearsal, recovery window, replica lag, connection and storage headroom | Recovery gap or unexpected primary replacement |
| MongoDB | Voting majority, replication progress, oplog window and backup | Maintenance would remove quorum |
| Redis | Persistence, reconnect behavior and cache warm-up plan | Failover errors or a backend load surge |
| Kafka or MSK | In-sync replicas, broker capacity and reassignment status | Replica set falls below the approved safety margin |
| Elasticsearch or OpenSearch | Disk headroom, shard allocation, indexing load and search latency | Rising rejections or insufficient recovery capacity |
| Kubernetes | Disruption budgets, replacement capacity and volume topology | Blocked drain or unavailable storage |

## 5. Lab A — Validate a synthetic plan

From the repository root, run the complete preflight.

~~~bash
cd infrastructure-as-code/labs/chapter-076
bash run-preflight.sh
~~~

Expect a safe fixture pass, an intentional denial and 61 passing tests. The wrapper requires the unsafe fixture to return 1. A malformed evidence file returning 2 cannot accidentally satisfy the negative test.

The [gate](../labs/chapter-076/gate.py) checks an exact policy baseline, target fields, Boolean controls and stage order. It computes the digest of [plan.json](../labs/chapter-076/fixtures/plan.json), compares the source revision and permits only the sample network update. The revision is synthetic. The fixture summarizes a completed exercise, including the audit. Do not use it as advance proof of a future health check.

Stay in the lab directory. Change a temporary copy and recompute its digest to test the independent operation check.

~~~bash
python3 - <<'PY'
import hashlib, json, tempfile
from pathlib import Path
from gate import PLAN, validate
evidence = json.loads(Path("fixtures/safe.json").read_text())
policy = json.loads(Path("policy.json").read_text())
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / "plan.json"
    proposal = json.loads(PLAN.read_bytes())
    proposal["changes"][0]["action"] = "delete"
    copy.write_text(json.dumps(proposal))
    evidence["plan_digest"] = "sha256:" + hashlib.sha256(copy.read_bytes()).hexdigest()
    issues = validate(evidence, policy, copy)
    if issues != ["unapproved lab proposal"]:
        raise SystemExit("Unexpected decision")
    print(issues)
PY
~~~

The digest matches the altered bytes. The proposal still fails because it requests deletion. This is a small synthetic format. Native plans, signatures, cloud identities and real approvals need separate verification.

## 6. Lab B — Stop a stale release

The [simulator](../labs/chapter-076/pipeline.py) requires an explicit Boolean decision and a stable review ID at every stage. The ID stands for a release record that production systems must independently authenticate. A completed canary may have changed resources even if a later step fails.

~~~bash
python3 - <<'PY'
from gate import STAGES
from pipeline import Delivery
for failure in ("canary", "slo", "audit_ready", "audit", None):
    delivery = Delivery()
    for stage in STAGES:
        review = "B" if failure == stage == "canary" else "A"
        try:
            delivery.advance(stage, passed=stage != failure or stage == "canary", review=review)
        except PermissionError:
            break
    print(failure, delivery.halted, "promote" in delivery.completed)
PY
~~~

| Scenario | Halted | Promotion recorded | Response |
|---|---|---|---|
| Review changes at canary | Yes | No | Regenerate and reapprove the proposal |
| Service level objective (SLO) check fails | Yes | No | Inspect the canary and decide how to recover |
| Audit capture unavailable before promotion | Yes | No | Restore the evidence path |
| Final audit fails | Yes | Yes | Preserve the actual deployment and reconcile missing records |
| No failure | No | Yes | Verify the handover |

Every denial ends the run. Inspect partial changes before starting a fresh one. A failed job does not demonstrate rollback.

## 7. Lab C — Inspect the CI examples

The [GitHub Actions](../labs/chapter-076/github-actions.yml.example) and [GitLab CI](../labs/chapter-076/gitlab-ci.yml.example) templates run only the offline preflight. Their example filenames keep them inactive. Both job commands assume the repository root.

- GitHub listens for pull requests, requests read-only repository contents, pins checkout to a full commit and disables persisted checkout credentials.
- GitLab includes validation for merge request pipelines and the default branch. An integrated project should review workflow rules to avoid duplicate pipelines.
- The GitLab image tag and GitHub hosted runner label can change. For production, verify the runner supply chain and use an approved image digest where supported. The fixture's runner flag is a simulated declaration.

Local syntax and command checks cannot confirm hosted triggers, runner permissions, federation or deployment protection. Configure those independently on the CI platform.

## 8. Lab D — Diagnose a GitOps conflict

A GitLab job writes image v2 directly to a Deployment. Git still declares v1. Compare four outcomes for a single image field. Assume one source revision already synced, a healthy Argo CD controller and no sync window restriction.

~~~bash
python3 - <<'PY'
from pipeline import reconcile
for writers, heal, git in [
    (("ci", "argocd"), True, "v1"),
    (("argocd",), False, "v1"),
    (("argocd",), True, "v1"),
    (("argocd",), True, "v2"),
]:
    print(reconcile(git, "v2", writers=writers, auto_sync=True, self_heal=heal))
PY
~~~

Expect `ownership-conflict`, `review-drift`, `reconcile-from-git` and `in-sync`. With Git at v1, automatic repair would restore v1. If v2 is the intended emergency fix, stop the competing job, document the exception and reconcile the reviewed Git revision before resuming automation. Confirm rollout health and the running image digest. The function models decisions only and never contacts a cluster.

## 9. Production SRE/DBRE incident simulations

| Incident | Signal | First containment |
|---|---|---|
| Wrong AWS account | caller mismatch | stop pipeline |
| Wrong Azure subscription | scope mismatch | revoke session |
| Wrong GCP project | project mismatch | block |
| Wrong Pulumi stack | stack mismatch | abort |
| Wrong Terraform workspace | workspace mismatch | halt |
| OIDC trust misconfiguration | claims denied | fix trust safely |
| CI static token leaked | secret scan | rotate |
| Compromised runner | suspicious jobs | quarantine |
| Tampered provider plugin | digest mismatch | block |
| Unpinned action changed | provenance drift | pin |
| Remote state lock contention | lock error | identify owner |
| Lost state checkpoint | backend error | freeze writers and verify backup |
| Stale plan artifact | digest/commit mismatch | regenerate |
| Approval bypass | unsigned change | reject |
| Policy engine unavailable | enforcement gap | fail closed |
| Terraform replacement of RDS | destructive plan | DBRE gate |
| PostgreSQL PITR gap | restore test | stop |
| Aurora replica lag | replication alert | pause |
| MongoDB primary stepdown | election alarm | preserve quorum |
| Redis failover regression | p99 spike | halt |
| MSK ISR shrink | under-replicated partitions | freeze |
| OpenSearch IOPS saturation | latency/disk queue | capacity review |
| EKS PDB blocks rollout | eviction failures | stop |
| AKS node drain disruption | unavailable pods | pause |
| GitOps reconciliation loop | drift alert | resolve ownership |
| CRD operator version skew | controller errors | halt |
| Cloud API rate limiting | 429 responses | bounded retry |
| Partial infrastructure apply | resource mismatch | preserve state |
| Backup checksum failure | integrity alarm | block |
| Canary SLO breach | error-budget burn | stop promotion |
| Cost spike | budget alarm | owner review |
| Audit artifact missing | compliance gap | reject acceptance |

## 10. Production runbooks

**R1 PR preflight** — verify source provenance, dependency pins, static/unit/security checks.

**R2 Identity** — verify OIDC audience, subject, scoped role and expiry and revoke leaked credentials.

**R3 Backend locking** — identify active operation and checkpoint and never force unlock blindly.

**R4 Plan approval** — verify target, signed digest, deletes/replacements, drift and change ticket.

**R5 Stateful recovery** — verify backups, PITR, quorum, replica lag, RPO/RTO and restore drill.

**R6 GitOps drift** — compare desired Git, actual state and controller health and resolve ownership.

**R7 Partial apply** — freeze, preserve state/logs, assess resources and coordinate recovery.

**R8 Canary SLO** — stop promotion on error-budget burn, investigate telemetry and choose safe rollback.

**R9 Supply chain** — quarantine runner/artifacts, rotate identities and rebuild pinned inputs.

**R10 Handover** — archive plan, approvals, state evidence, health checks and incident timeline.

## 11. 100-point acceptance

| Domain | Points |
|---|---:|
| Architecture and stage separation | 20 |
| Identity, secrets and supply chain | 20 |
| Plan, approval and state governance | 20 |
| Offline executable tests | 15 |
| SRE/DBRE incidents and recovery | 15 |
| Audit, SLO, GitOps and handover | 10 |
| **Total** | **100** |

Pass >=85/100 with **zero critical findings**. Critical findings include a wrong cloud target, unauthorized destructive apply, credential leak, missing backup/restore evidence, bypassed approval or failed SLO. Offline test results alone do not constitute operational acceptance.

**Validation scope** — 44 gate tests and 17 pipeline and GitOps tests passed locally. GitHub Actions lint, GitLab schema validation and both offline job commands passed. Hosted CI, native plans, cloud changes, live reconciliation and recovery drills remain open.

> **Operational check.** Argo CD automatic synchronization and self-healing are separate settings. Check both before expecting live drift to be repaired. [Argo CD automated sync and self-healing](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/).

## 12. Official references

- [OpenGitOps principles](https://opengitops.dev/)
- [Argo CD automated sync and self-healing](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Flux Kustomization reconciliation](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [Pulumi preview](https://www.pulumi.com/docs/iac/cli/commands/pulumi_preview/)
- [CloudFormation change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html)
- [Azure Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Ansible check and diff modes](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [GitHub Actions OIDC](https://docs.github.com/en/actions/concepts/security/openid-connect)
- [GitLab CI syntax](https://docs.gitlab.com/ci/yaml/)
- [GitLab resource groups](https://docs.gitlab.com/ci/resource_groups/)
- [GitLab deployment approvals](https://docs.gitlab.com/ci/environments/deployment_approvals/)
- [GitHub checkout action](https://github.com/actions/checkout)

[← 075](075-pulumi-enterprise-platform-automation-multi-cloud-sre-dbre-reliability-capstone.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 076](../labs/chapter-076/) · [077 →](077-terraform-opentofu-ci-cd-pipelines-plan-apply-controls-state-safe-delivery.md)
