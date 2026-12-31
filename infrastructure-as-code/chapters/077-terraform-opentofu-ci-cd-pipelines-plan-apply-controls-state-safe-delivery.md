# Chapter 077 — Terraform and OpenTofu CI/CD Pipelines, Plan/Apply Controls and State-Safe Delivery

[← 076](076-iac-ci-cd-foundations-pipeline-architecture-gitops-integration.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 077](../labs/chapter-077/) · [078 →](078-pulumi-cloudformation-bicep-ci-cd-policy-gates-safe-deployment-promotion.md)

**Part 16 — IaC CI/CD · Chapter 077/120 · SRE/DevOps/DBRE**

## Learning objectives

Two jobs produce saved plans against the same state. Both pass review. Job A applies first. Should job B run? This chapter tests that race with Terraform and OpenTofu and shows why an unchanged artifact can still be unsafe to apply.

Use Python 3.12 and Bash for the offline tests. The optional native exercise runs Linux x86-64 binaries in separate temporary directories and writes local state for a built-in `terraform_data` resource. No cloud credentials are needed.

## 1. Enterprise delivery architecture

| Phase | Action | Evidence to keep |
|---|---|---|
| Unprivileged CI | Check formatting, tests and dependencies on isolated workers | Source revision, dependency inventory and test results |
| Trusted planning | Verify identity and backend, initialize the working directory, validate and generate a saved plan | Tool version, workspace, target, configuration revision and plan digest |
| Independent review | Inspect proposed operations, policy findings and database risks | Signed approval bound to that exact proposal and expiry |
| Release | Acquire the deployment slot and revalidate the approved inputs before applying | Actual caller, artifact digest, operation ID and outcome |
| Verification | Check application health, replication, backups and audit capture | Metrics, service-owner decision and any recovery actions |

A saved plan can contain configuration and sensitive values. Restrict access to the binary, JSON rendering, logs and any temporary copies. Use encryption, a short retention policy and a trusted approval record separate from the artifact. A checksum stored next to a replaceable plan cannot establish who authorized it.

## 2. Terraform and OpenTofu execution semantics

Run `fmt -check` before initialization. Use `init` before `validate` so required modules and provider schemas are available. A validation-only job can initialize with the backend disabled. A job planning against real state needs the intended backend and verified workspace.

The dependency lock file records provider selections and checksums. Pin remote modules separately. The flag `-lockfile=readonly` prevents automatic updates to dependency selections. It does not make state read-only or acquire a deployment lock. The native lab uses only a built-in resource, so it cannot test external provider installation.

### Interpret the plan exit code

The following meanings require `plan -detailed-exitcode`. Capture the status directly. A shell using `set -e` can otherwise terminate on a valid change.

| Code | Meaning | Pipeline action |
|---|---|---|
| 0 | Successful plan with no changes | Record the result and skip apply |
| 1 | Planning error | Stop and diagnose the cause |
| 2 | Successful plan with changes | Review the exact saved artifact |
| Other | Unexpected execution failure | Stop and investigate the runner |

Use `plan -out=review.tfplan` to save the executable proposal. Render a separate review view with `show -json review.tfplan`. Inspect affected addresses, action sequences, unknown values, replacements and deletions. Both `["delete","create"]` and `["create","delete"]` represent replacement. The latter can still interrupt clients or destroy data. Treat incomplete or unsupported decisions as unresolved.

Passing the saved binary to `apply review.tfplan` authorizes execution without the ordinary interactive approval prompt. Running plain `apply` can produce a different proposal. Keep the same engine, version, provider selections and target throughout each run. Generate a fresh plan and obtain a new approval when any reviewed input changes. Do not exchange binary plans between Terraform and OpenTofu.

## 3. State and backend reliability

The initial plan exercise uses JSON format 1.2. Terraform 1.14.4 emits complete and applyable flags. OpenTofu 1.11.4 omits them for this example. The checker verifies engine-specific status, validation results, the unindexed resource identity, expected unknown values and the sole output. Recheck the contract before changing versions.

Three controls address different failure modes.

| Control | What it detects or prevents | What remains possible |
|---|---|---|
| Artifact verification | Changed bytes relative to a trusted digest | The correct bytes can describe an obsolete change |
| Backend lock | Overlapping access by cooperating operations on a supported backend | Another operation may finish while approval is pending |
| Saved-plan state check | A change to the state generation since planning | External infrastructure may change without a state write |

A lock normally ends with the operation. Do not assume the review period is locked. Reconfirm identity, state assumptions and drift after the job obtains the release slot. If the state has changed, discard the old proposal and repeat planning and review. A refresh-only operation updates recorded observations when applied. Review it separately from infrastructure remediation.

Protect state with backend access controls, encryption, version history and tested recovery. OpenTofu also supports configurable state and plan encryption. Verify the chosen configuration, key access and recovery path. This lab uses disposable local files without that feature. Never bypass a lock to make a blocked pipeline green. Establish who owns it and whether that operation is still active.

## 4. Enterprise CI/CD and GitOps boundaries

Use protected deployment environments, independent reviewers and short-lived workload identity. Verify issuer, subject, audience, effective role and cloud account. A workspace name alone cannot establish a security boundary. Restrict state and provider permissions separately.

Serialize jobs for the same target with a GitLab resource group or equivalent CI control. Coordinate writers outside that CI project as well. Assign clear responsibility for infrastructure and application fields. For example, Terraform can provision the cluster while Argo CD reconciles the application image from Git. A deployment job directly patching the same image creates competing writers.

## 5. DBRE safeguards

| Platform | Change hazard | Required gate |
|---|---|---|
| PostgreSQL/RDS/Aurora | replacement, reboot, PITR gap | restore test, lag, DBRE approval |
| MongoDB | quorum loss, replica reconfiguration | elections, oplog, backup |
| Redis | failover or data-loss window | persistence, clients, latency |
| Kafka/MSK | ISR shrink, broker replacement | replication and availability |
| Elasticsearch/OpenSearch | disk/IOPS pressure, reindex | shard size, storage and SLO |
| EKS/AKS/GKE | disruptive rollout | PDBs, topology, storage |

For a stateful resource, verify recovery coverage before approving the change and reconfirm it immediately before execution. If the plan replaces a primary database, stop until the owner has a tested migration, cutover and recovery path. Restoring infrastructure state cannot recover database transactions.

## 6. Executable hands-on labs

### Lab A — Check synthetic evidence

From the repository root, run the offline suite.

~~~bash
cd infrastructure-as-code/labs/chapter-077
bash run-preflight.sh
~~~

Expect a pass for the safe fixture, an intentional denial for the unsafe fixture and 85 passing tests. The wrapper distinguishes a policy denial (1) from an input error (2). The [gate](../labs/chapter-077/gate.py) compares the entire policy with a fixed baseline, checks the declared target and verifies the digest and contents of [proposal.json](../labs/chapter-077/fixtures/proposal.json).

The proposal is a teaching fixture with a synthetic revision. Its digest covers the JSON file only. The fixture represents completed evidence, including health and audit. Never treat such declarations as advance proof of a successful deployment. Lab C separately checks real binary plan files.

### Lab B — Invalidate an approval

Stay in the lab directory. Model a changed review record between approval and apply.

~~~bash
python3 - <<'PY'
from pipeline import Pipeline, STAGES
p = Pipeline()
for stage in STAGES:
    try:
        p.advance(stage, True, review="B" if stage == "revalidate" else "A")
    except PermissionError:
        print("Stopped at", stage)
        break
if not p.halted or "apply" in p.completed:
    raise SystemExit("Unexpected authorization")
PY
~~~

The simulator stops at revalidation. Every stage requires an explicit Boolean decision. The review string models a stable release record and cannot authenticate a human signature. A failed health check after apply stops further delivery but leaves the completed apply recorded.

### Lab C — Verify actual saved plans

Review [run-native.sh](../labs/chapter-077/run-native.sh), [native.py](../labs/chapter-077/native.py) and [the HCL example](../labs/chapter-077/examples/main.tf) first. The installer needs curl, unzip, sha256sum, network access and an executable temporary filesystem. It downloads Terraform 1.14.4 and OpenTofu 1.11.4 and checks their pinned archive digests. Run only reviewed code.

~~~bash
bash run-native.sh
~~~

If those exact binaries are already available on PATH, the alternative command is `bash run-preflight.sh --native`. The runner uses a private working directory and home for each tool. It verifies the example file, creates a local lab workspace and omits inherited cloud credentials and CLI overrides.

| Experiment | Required observation |
|---|---|
| Supply the invalid environment prod | Input validation fails with exit 1 |
| Save two proposals before either is applied | Both plans return 2 and describe one metadata creation |
| Change a copy of the binary | Digest verification rejects the copy without applying it |
| Apply the first verified saved plan | The environment output equals lab |
| Attempt the sibling plan against the advanced state | The CLI rejects it as stale |
| Plan an explicit replacement | The narrow lab policy detects and rejects the replacement without applying it |
| Hold a Linux file lock on the local state | Planning times out with a state lock error |
| Release the lock and plan again | Exit 0 and unchanged state bytes |

**Answer to the opening question.** Job B must stop. The saved file still matches its digest, but job A advanced the state. The controlled stale attempt in this lab tests the CLI safeguard. In a release pipeline, invalidate known stale approvals before invoking apply.

The JSON check allows exactly one known creation for the reviewed example. It is deliberately narrow and cannot evaluate arbitrary provider schemas. No external provider, remote backend or shared cloud resource participates. The runner deletes its temporary files on exit.

### Lab D — Inspect CI templates

The [GitHub Actions](../labs/chapter-077/github-actions.yml.example) and [GitLab CI](../labs/chapter-077/gitlab-ci.yml.example) examples run the offline suite only. Their filenames keep them inactive. GitHub checkout uses a full commit and disables persisted credentials. The hosted runner label and GitLab Python image tag are mutable. Pin or otherwise verify the runner environment before granting deployment authority.

### Lab E — Incident game day

A reviewed Aurora plan shows a replacement, PostgreSQL point-in-time recovery has a gap and a different job holds the state lock. Stop the release and identify the lock owner. Preserve restricted evidence, confirm the recovery window, rehearse restoration and ask DBRE to review the replacement trigger. After resolving the lock and recovery issues, plan again against the current target. Require a new approval before scheduling any cutover.

## 7. Production SRE/DBRE incident scenarios

| # | Scenario | Immediate containment |
|---|---|---|
| 1 | Wrong AWS account | Compare caller account and assumed role with the approved target |
| 2 | Wrong Azure subscription | Confirm tenant and subscription before requesting a new session |
| 3 | Wrong GCP project | Verify the principal and provider project override |
| 4 | Incorrect Terraform workspace | Compare the active workspace and expected state key |
| 5 | Backend URL mismatch | Isolate the working directory and verify backend configuration |
| 6 | OIDC audience mismatch | Reject the exchange and inspect trust conditions |
| 7 | Leaked CI static token | Revoke the token and restrict affected logs |
| 8 | Compromised runner | Isolate the worker and invalidate exposed credentials |
| 9 | Tampered provider plugin | Quarantine the binary and verify the approved checksum |
| 10 | Unpinned GitHub Action | Review the dependency and pin a verified full commit |
| 11 | Concurrent state lock | Identify the lock owner and wait for a confirmed outcome |
| 12 | Force unlock during active apply | Stop competing writers and compare checkpoint history |
| 13 | Missing state backup | Block changes until recovery evidence is available |
| 14 | Corrupt state snapshot | Preserve the snapshot and test a known-good version in isolation |
| 15 | Stale plan artifact | Discard the proposal and plan against current state |
| 16 | Plan bound to wrong commit | Reject the artifact and rebuild from the approved revision |
| 17 | Plan target changed | Verify identity and generate a new target-specific plan |
| 18 | Plan digest mismatch | Quarantine the artifact and verify the trusted digest source |
| 19 | Policy engine outage | Deny apply until policy evaluation succeeds |
| 20 | Approval bypass | Freeze the job and audit approval history |
| 21 | Unauthorized destroy | Block execution and inspect deletion scope |
| 22 | RDS instance replacement | Check replacement triggers and require a tested migration |
| 23 | Aurora parameter reboot | Review downtime and failover capacity before scheduling |
| 24 | PostgreSQL PITR gap | Restore recovery coverage and repeat the restore drill |
| 25 | MongoDB election instability | Preserve a voting majority and inspect replication progress |
| 26 | Redis failover regression | Check client reconnection and latency before retrying |
| 27 | Kafka/MSK ISR shrink | Halt broker changes and restore replica availability |
| 28 | OpenSearch storage IOPS bottleneck | Review queue depth, storage capacity and shard activity |
| 29 | EKS PDB eviction failure | Check spare capacity and the disruption budget |
| 30 | AKS node drain disruption | Pause drains until workloads regain availability |
| 31 | GitOps controller ownership conflict | Stop the competing writer and reconcile desired state |
| 32 | Cloud API rate limiting | Bound retries and inspect existing operations first |
| 33 | Partial apply | Preserve the checkpoint and compare live inventory |
| 34 | Canary SLO breach | Halt promotion and assess customer impact |
| 35 | Missing audit trail | Record actual changes and rebuild the evidence trail |
| 36 | FinOps budget spike | Verify the planned resources and cost owner |

## 8. Production runbooks

**R1 — PR provenance and provider pin validation.** Record change ticket and source revision and fail closed on missing provenance.

**R2 — OIDC account/tenant/project identity verification.** Verify workload identity, least privilege and expiry before any privileged job.

**R3 — Backend encryption and state lock triage.** Identify active operation and preserve state and never force-unlock blindly.

**R4 — Saved plan creation and digest verification.** Inspect creates/deletes/replacements and verify encrypted plan digest and target.

**R5 — Protected approval and separation of duties.** Confirm independent approvals and immutable plan binding.

**R6 — Stateful DBRE backup/PITR/restore evidence.** Verify PITR, backup checksum, replica quorum, RPO/RTO and restore drill.

**R7 — Partial apply and checkpoint preservation.** Freeze pipeline, capture events, assess actual resource state and recovery.

**R8 — GitOps drift and controller ownership.** Compare Git desired state and controller health and resolve ownership.

**R9 — Canary SLO and rollback decision.** Stop promotion on SLO regression and coordinate rollback/forward-fix.

**R10 — Post-deployment audit and handover.** Archive change, plan, execution, state, metrics and owner acceptance.


## 9. Troubleshooting and failure taxonomy

With detailed exit codes enabled, a plan error returns 1 and a change returns 2. Backend lock conflicts demand owner investigation, not disabling locking. Provider checksum failures demand dependency quarantine. Unexpected resource replacement requires graph, lifecycle, provider and DBRE review. A partial apply is not automatically rolled back. A successful pipeline does not prove service reliability or recoverability.

## 10. 100-point acceptance assessment

| Domain | Points |
|---|---:|
| Pipeline architecture and plan/apply separation | 20 |
| Identity, supply chain and artifact integrity | 20 |
| State locking, backend recovery and drift | 20 |
| Offline lab and automated negative tests | 15 |
| SRE/DBRE incident recovery and runbooks | 15 |
| GitOps, SLO and audit handover | 10 |
| **Total** | **100** |

Pass with at least 85 points and zero critical findings. Wrong targets, unauthorized destruction or replacement, exposed secrets, missing recovery evidence, bypassed approval and failed service objectives block acceptance.

**Validation scope** — Offline tests and disposable local plan/apply rehearsals passed. Shared backend locking, provider credentials, production policy enforcement, hosted CI, database restoration and live service health remain open.

> **Operational check.** A plan exit code of 2 indicates changes only when detailed exit codes are enabled. Preserve the command status through the pipeline. [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan).

## 11. Official references

- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform apply](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Terraform init](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Terraform JSON format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Terraform built-in data resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [OpenTofu apply](https://opentofu.org/docs/cli/commands/apply/)
- [OpenTofu init](https://opentofu.org/docs/cli/commands/init/)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [OpenTofu JSON format](https://opentofu.org/docs/internals/json-format/)
- [OpenTofu built-in data resource](https://opentofu.org/docs/language/resources/tf-data/)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [GitLab resource groups](https://docs.gitlab.com/ci/resource_groups/)
- [Terraform dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [OpenTofu state and plan encryption](https://opentofu.org/docs/language/state/encryption/)

[← 076](076-iac-ci-cd-foundations-pipeline-architecture-gitops-integration.md) · [Part 16](../README.md#part-16) · [Contents](../README.md) · [Lab 077](../labs/chapter-077/) · [078 →](078-pulumi-cloudformation-bicep-ci-cd-policy-gates-safe-deployment-promotion.md)
