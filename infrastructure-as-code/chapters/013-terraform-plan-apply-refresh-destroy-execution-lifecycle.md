# Chapter 013 — Terraform Plan, Apply, Refresh, Destroy and Execution Lifecycle

[← 012](012-terraform-resource-blocks-data-sources-meta-arguments-dependency-graph.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 013](../labs/chapter-013/) · [014 →](014-terraform-state-inspection-drift-detection-resource-address-management.md)

**Part 03 — Terraform Language and Workflow** | **Audience:** SRE / DBRE / DevOps / Platform Engineering | **Level:** Intermediate | **Core lab cost:** $0

> **Status:** [See course evidence](../STATUS.md).

## Learning objectives

- Describe configuration, state, provider refresh, dependency graph, plan, apply, and destroy as distinct lifecycle stages.
- Explain saved plans, state locks, plan exit codes, speculative vs non-speculative plans, and approval boundaries.
- Distinguish normal planning from refresh-only planning, and explain why `terraform refresh` is discouraged in favor of reviewed refresh-only plans.
- Compare changed inputs with external drift and practice reviewed destruction in a no-cloud lab.
- Implement automated, fail-closed plan JSON policy checks and negative tests.
- Apply production SRE/DBRE change controls to RDS, PostgreSQL, Elasticsearch, EKS, AKS, Redis, Snowflake and Kafka.

## 1. Execution lifecycle architecture

~~~text
Git / reviewed HCL + pinned CLI and providers
                  |
        init (backend, modules, providers)
                  |
          fmt / validate / policy
                  |
    plan: load state, refresh remote objects,
          evaluate config and dependencies
                  |
       proposed change + plan artifact
                  |
    peer / service owner / DBRE approval
                  |
      apply saved plan under state lock
                  |
   verify actual resources, SLOs, data, cost
                  |
       reconcile drift and audit evidence
~~~

Terraform maintains a mapping between resource addresses and real-world objects in state. The configuration expresses desired state; the provider reads and mutates infrastructure. Refresh during a normal plan observes remote objects and may discover drift. A **plan** is not a backup, a guarantee of zero downtime, or proof that the cloud API will accept an operation.

**Plan modes:** normal planning compares desired configuration and refreshed state; `-refresh-only` proposes updating state/output values to reflect actual remote objects without changing infrastructure; `-destroy` proposes removal of managed resources. `-refresh=false` skips ordinary remote refresh and can produce misleading plans. Use it only when justified, not to hide drift.

**Deprecated workflow:** `terraform refresh` is effectively an auto-approved refresh-only apply in current Terraform workflows; prefer saving a refresh-only plan and reviewing it. Running `terraform apply -refresh-only` separately generates a new plan. To execute the exact reviewed artifact, pass the saved filename to apply. Refresh-only can still update state and outputs, so review before apply.

## 2. Command contract

| Command | Purpose | Important guardrail |
|---|---|---|
| `terraform init` | Initialize backend, modules and providers | Confirm backend identity before state access |
| `terraform fmt -check` | Verify formatting | Not a safety scan |
| `terraform validate` | Validate HCL/provider schemas | Not a cloud plan |
| `terraform plan` | Preview changes | Review resource actions and unknowns |
| `terraform plan -out=FILE` | Write opaque saved plan | Treat as sensitive artifact |
| `terraform show -json FILE` | Inspect machine-readable plan | JSON can contain sensitive values |
| `terraform apply FILE` | Execute saved plan | Ensure same trusted artifact and environment |
| `terraform plan -detailed-exitcode` | CI no-change/change/error gate | 0=no changes, 1=error, 2=changes |
| `terraform plan -refresh-only` | Preview state-only reconciliation | Review state/output changes |
| `terraform plan -destroy` | Preview deletions | Requires owner and recovery approval |
| `terraform destroy` | Remove managed resources | Destructive; never casual in prod |
| `terraform state list` | List tracked resource addresses | Does not validate health |
| `terraform force-unlock` | Unlock a stale state lock | Only your own stale lock after automatic unlock fails. Confirm backend, lock ID and stopped writer |

A plan without `-out` is speculative. It cannot later be passed to apply. A saved plan is executable without another confirmation prompt. Saved plans capture configuration, variable values, and prior state context and can include secrets. Never commit them, publish them as unrestricted CI artifacts, or display raw JSON in public logs. The saved plan should be produced and applied within the same controlled environment and identity boundary. Do not reuse plans after out-of-band infrastructure changes or provider/toolchain drift.

## 3. Graph, state locks and concurrent execution

Capture the detailed plan status in the same shell. In the Bash examples below, the command on the left of `||` can return 2 under `set -e` and the next line checks the expected result. Stop on status 1 and inspect the error before continuing.

A normal plan computes a dependency graph, evaluates provider reads and proposes resource changes. Apply follows dependency ordering but may execute independent operations concurrently. `-parallelism` controls concurrency, not a guarantee of a safe database migration. State locking prevents simultaneous writers only when the backend supports and correctly configures it. The lock is not held across a human review between plan and apply. Serialize deployments per state. A state change can invalidate the saved plan. Out-of-band changes may go undetected until a fresh plan. Never bypass locking as a routine workaround.

`terraform plan -target=...` is an exceptional recovery tool, not an ordinary deployment strategy: targeting can omit dependent changes and leave partial configuration convergence. Prefer full plans and approved migration workflows.

## 4. Lab structure and prerequisites

~~~text
labs/chapter-013/
  versions.tf               # local-only CLI constraint
  variables.tf              # typed environment and workload inputs
  main.tf                   # built-in terraform_data resources
  outputs.tf                # safe lab outputs
  plan-policy.json          # educational policy settings
  plan_policy.py            # Terraform plan JSON policy validator
  test_plan_policy.py       # automated negative/positive tests
  sample-plan.json          # synthetic plan for offline tests
  run-lab.sh                # local lifecycle script
  .gitignore                # sensitive/local artifact exclusions
~~~

Install Terraform >=1.5 or an approved compatible OpenTofu, Python 3.9+, and Git. Run on Linux/WSL2/macOS; PowerShell users may run individual commands. No cloud credentials, external provider or cloud charges are required. Start in a fresh, private checkout with no state or input overrides. Use Bash and run one command at a time. Keep one engine throughout. If using OpenTofu, substitute `tofu` for the CLI name and check JSON compatibility before proceeding. Stop on unexpected errors.

The optional `bash run-lab.sh` wrapper runs the Python checks and produces a baseline plan without applying. Set `IAC_CLI=tofu` for OpenTofu. Use the wrapper in the lab directory as an alternative to generating the initial plan manually. Do not overwrite an existing plan or apply any artifact from a failed run.

## 5. Lab A — Baseline plan, saved apply and idempotence

~~~bash
cd infrastructure-as-code/labs/chapter-013
umask 077
terraform fmt -check
terraform init -input=false
terraform validate
terraform plan -out=chapter013.tfplan
~~~

Review the new baseline plan, whether produced manually or by the wrapper. Enable pipeline failure propagation and stop if either command fails.

~~~bash
set -o pipefail
terraform show -no-color chapter013.tfplan
terraform show -json chapter013.tfplan | python3 plan_policy.py - plan-policy.json
~~~

Expect exactly two creates for `terraform_data.workload` and `terraform_data.audit` with no deletions or replacements. Check the lab target and two replicas. Approve only this result. The next command executes immediately. JSON output is suitable only for these synthetic values.

~~~bash
terraform apply chapter013.tfplan
terraform output -json
terraform state list
rc=0
terraform plan -detailed-exitcode || rc=$?
echo "plan_exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expected: `terraform_data.workload` and `terraform_data.audit` created. After apply, `-detailed-exitcode` returns **0**. Exit **1** is an error; exit **2** means a change is proposed. In Bash, inspect `$?` immediately after the plan; in PowerShell use `$LASTEXITCODE`. Avoid `set -e` when intentionally inspecting exit code 2 unless handled explicitly.

**State caveat:** This is local state, not a production backend. The `terraform_data` resource is built in and has no external cloud object to refresh.

## 6. Lab B — Compare changed inputs with external drift

Change `var.replicas` without editing the canonical files:

~~~bash
rc=0
terraform plan -var='replicas=4' -detailed-exitcode || rc=$?
echo "plan_exit=$rc"
[[ "$rc" == 2 ]] || exit 1
terraform plan -var='replicas=4' -out=replicas4.tfplan
terraform show -no-color replicas4.tfplan
~~~

Expected status is **2**. The workload input changes from two to four replicas. The audit resource also consumes the workload output, so inspect both resources for in-place updates and unknown values. No running workload is resized. Do not apply this preview. Run `terraform plan -detailed-exitcode` again without the override and expect 0. This is a temporary input change. External drift would involve a change outside Terraform while the intended inputs stayed fixed.

## 7. Lab C — Refresh-only semantics

~~~bash
terraform plan -refresh-only
terraform plan -refresh-only -out=refresh-only.tfplan
terraform show -no-color refresh-only.tfplan
~~~

Expected in this built-in-resource lab: normally no externally observable drift. This exercise demonstrates syntax and review flow, **not** a realistic remote drift test. For production, refresh-only can change tracked state/output values, and requires state protection, approval and audit evidence. Do not apply the preview in this exercise. Accepting refreshed state does not update the source configuration. A later normal plan can still propose reverting an external change.

## 8. Lab D — Plan JSON policy and automated tests

Run the synthetic checks first. The sample describes two creates. It is a reduced fixture, not a captured production plan.

~~~bash
python3 plan_policy.py sample-plan.json plan-policy.json
python3 -m unittest -v test_plan_policy.py
~~~

Then check the actual baseline after Lab A. Keep the shell in the initialized directory.

~~~bash
set -o pipefail
terraform plan -out=policy.tfplan
terraform show -json policy.tfplan | python3 plan_policy.py - plan-policy.json
~~~

Expect PASS for a matching lab plan. The standard input marker `-` avoids writing a second plaintext file. Protect the saved plan itself and avoid exposing JSON in CI logs.

| Check | Exercise rule |
|---|---|
| Scope | Require format 1.x, matching environment input, both named managed resources and both expected output records |
| Actions | Accept only individual create, update or no-op actions. Reject deletes and both replacement orders, including `["create","delete"]` |
| Strict mode | With `require_no_changes=true`, all resource and output actions must be no-op |
| Status | Reject reported errors, incomplete plans and reported non-applicable changes. A no-change plan can have `applyable=false` |
| Production simulation | Any create or update, including an output-only change, requires the approval flag. Deletion remains prohibited |

The exercise deliberately rejects reads, moves, imports and reported drift for separate review. Optional status fields vary by CLI version. The checker does not authenticate approval, verify the cloud account or backend, evaluate unknown values, inspect every JSON field or establish recoverability. A matching input can be mislabeled. Before production use, independently check trusted target and approval evidence, plan identity and applicable CLI status fields. A policy PASS alone never authorizes apply.

## 9. Lab E — Destroy preview and cleanup

~~~bash
terraform plan -destroy -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

This separate teardown exercise is limited to the private disposable lab. The normal policy intentionally rejects deletion. Leave it unchanged. Confirm exactly two destroys, the workload and audit records, with no other actions. Stop if the directory, state or scope is uncertain. After reviewing that exact saved plan, run the following.

~~~bash
terraform apply cleanup.tfplan
terraform state list
~~~

Expect an empty list. Remove the lab’s saved plans and protect remaining state backups. Check `git status --short --ignored` to include ignored artifacts. Never commit state or plan files.

## 10. CI preflight and promotion pattern

~~~text
PR:
  fmt -> init -backend=false -> validate -> unit tests
  -> authenticated plan in isolated nonprod backend
  -> plan JSON policy -> reviewer approval

Production:
  protected runner + short-lived workload identity
  -> verify account/subscription/project and backend key
  -> generate saved plan -> DBRE/owner approval
  -> apply exact approved plan -> verify health, data and SLO
~~~

Use immutable runner images and provider lockfiles, restrictive plan artifact permissions and short retention. For production databases, backup validity and restore rehearsal are separate acceptance gates. If the plan changes after approval, regenerate and reapprove; do not apply a different artifact under the old approval.

## 11. Production SRE/DBRE scenarios

**RDS/Aurora:** A provider change proposes replacement of a production instance. Stop apply; inspect `delete` actions in plan JSON; validate snapshots, PITR, replication, RPO/RTO, maintenance window and DBRE-approved cutover. Git revert cannot restore deleted data.

**PostgreSQL:** Parameter-group change may require restart. Review pending-reboot flags, connection drain, HA topology, backups, replication lag and application smoke tests.

**Elasticsearch/OpenSearch:** Emergency IOPS increase is detected as drift during plan. Do not let an automatic apply undo an incident mitigation. Stabilize query latency and queueing, then reconcile configuration through an approved PR.

**EKS:** Node-group replacement may violate PDBs and AZ capacity. Review surge capacity, drain ordering, cluster health and staged rollout.

**AKS:** A plan produced under the wrong subscription or backend can affect another environment. Verify tenant/subscription, role and state key before planning and again before applying.

**Redis:** Replica topology or instance class change may disrupt failover. Validate HA, memory headroom, client retry behavior and failover testing.

**Snowflake:** Grant changes can remove access even without resource deletion. Plan JSON deletion-only policies are insufficient; add domain-specific access tests and data-owner approval.

**Kafka/MSK:** Broker replacement and networking changes can threaten quorum and client availability. Review partition replication, broker maintenance and recovery paths.

## 12. Troubleshooting matrix

| Symptom | Diagnosis | Safe response |
|---|---|---|
| `plan -detailed-exitcode` exits 2 | Desired change or drift | Review diff; do not treat as error |
| `plan` exits 1 | Syntax/provider/backend error | Inspect sanitized logs |
| Saved plan rejected | State changed or plan is incompatible | Replan and reapprove |
| Lock acquisition failed | Concurrent writer/stale lock | Identify owner; never force unlock blindly |
| Unexpected destroy | Replacement or removed address | Halt; assess state and backups |
| Refresh-only shows drift | Out-of-band changes | Validate actual infra; review state-only update |
| Provider auth error | Wrong role/token/scope | Verify intended identity, never use prod personal creds |
| CI passes but apply fails | API quota, IAM, drift, unknown values | Preserve evidence and recover |
| Policy flags replacement | `delete` + `create` actions | Require explicit DBRE/owner approval |
| Sensitive plan artifact exposed | Unrestricted CI/logging | Contain, rotate credentials and audit |

## 13. Operational runbooks

**Routine IaC change:** verify Git SHA, toolchain, provider lockfile, backend and cloud identity → fmt/validate/tests → plan → policy review → assess data/cost/replacement → obtain owner/DBRE approval → apply approved plan → verify SLO and data → archive sanitized evidence.

**Unexpected destructive plan:** stop pipeline → identify resource address and `delete` actions → inspect drift/provider/schema → verify backups and restore tests → DBRE/owner decision → regenerate plan; never use `-target` to conceal deletion.

**State lock incident:** identify active CI writer and lock owner → wait/coordinate → verify writer stopped → only then consider documented, approved unlock → run fresh plan and integrity checks.

**Emergency drift:** record incident mitigation → temporarily halt conflicting automation → restore SLO → assess desired vs actual → reconcile code/state under change control → close RCA/COA.

**Failed apply / partial changes:** freeze concurrent writers → inspect state and actual infrastructure → restore service before reapplying → generate fresh plan → use provider-specific recovery or backup/restore → document incident.

## 14. Acceptance criteria

- [ ] fmt/init/validate and baseline saved plan succeed.
- [ ] Apply creates two local resources; second plan exits 0.
- [ ] Changed replica input produces exit 2.
- [ ] Refresh-only plan inspected without modifying remote resources.
- [ ] Python policy and automated negative tests pass.
- [ ] Destroy preview reviewed and local state emptied.
- [ ] No plan, state, credentials or JSON plan artifact committed.
- [ ] Production runbooks cover backups, approvals, monitoring and rollback.

## 15. Knowledge check

What does normal plan refresh? Why is refresh-only not equivalent to restoring desired infrastructure? What do exit codes 0/1/2 mean? What is saved in a plan file? Why are state locks important? Why is `-target` unsuitable for routine CI? How do replacement actions appear in plan JSON? What must be reapproved after a stale plan? Why can an update be destructive for Snowflake grants? Why does Git revert not restore an RDS database?

### Official references

- [Plan modes and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Saved plan application](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Refresh deprecation](https://developer.hashicorp.com/terraform/cli/commands/refresh)
- [Destroy planning](https://developer.hashicorp.com/terraform/cli/commands/destroy)
- [JSON export](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Plan JSON structure](https://developer.hashicorp.com/terraform/internals/json-format)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Built-in resource behavior](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [OpenTofu planning](https://opentofu.org/docs/cli/commands/plan/)

> **Operational check.** Use a refresh-only plan to inspect state updates before accepting them. The legacy refresh command applies them automatically. [Refresh deprecation](https://developer.hashicorp.com/terraform/cli/commands/refresh).

[← 012](012-terraform-resource-blocks-data-sources-meta-arguments-dependency-graph.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 013](../labs/chapter-013/) · [014 →](014-terraform-state-inspection-drift-detection-resource-address-management.md)
