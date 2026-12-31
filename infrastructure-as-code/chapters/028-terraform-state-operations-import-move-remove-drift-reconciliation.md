# Chapter 028 — Terraform State Operations, Import, Move, Remove and Drift Reconciliation

[← 027](027-terraform-remote-backends-state-locking-encryption-access-control.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 028](../labs/chapter-028/) · [029 →](029-terraform-state-migration-backup-restore-disaster-recovery.md)

**Part 06 — State and Remote Backends** · **Audience:** SRE/DBRE/Platform Engineering · **Lab:** local, no cloud credentials · **Status:** [See course evidence](../STATUS.md).

## Learning outcomes

Safely inspect Terraform state; distinguish state addresses from remote object IDs; migrate addresses using `moved` blocks and `terraform state mv`; adopt existing objects through import blocks or `terraform import`; remove bindings with `removed` blocks or `terraform state rm`; detect and reconcile drift; prevent orphaned resources, duplicate ownership and destructive recovery. Build a no-cloud operational lab, a state-operation change policy, automated tests and production runbooks.

## 1. Operational architecture

~~~text
 Git revision + verified identity/backend + change ticket
                         |
       freeze writers + protect a state backup
                         |
         inspect addresses and real objects
                         |
    choose: moved / import / removed / reconcile
                         |
      fresh plan JSON -> destructive-action gate
                         |
       SRE/DBRE owner approval + apply
                         |
       resource identity, health and SLO checks
                         |
               audit + backup evidence
~~~

Terraform state is the mapping between configuration addresses and managed objects. A Terraform address such as `module.database.terraform_data.record` is not a cloud object ID. Terraform normally takes and releases a supported backend lock for each operation. Coordinate writers separately across the review window. State operations can change Terraform's knowledge of resources without changing real infrastructure; they require a different risk review from an ordinary application deployment.

## 2. Core operations and risk boundaries

| Operation | Meaning | Critical caution |
|---|---|---|
| `terraform state list` | list addresses | output may expose infrastructure topology |
| `terraform state show ADDRESS` | inspect a bound object | may reveal sensitive attributes |
| `terraform state pull` | retrieve raw state | treat as secret; never commit |
| `moved block` | declarative address migration | validate same object, one-to-one mapping and compatible types |
| `terraform state mv` | imperative address move | backup, lock and coordinate with Git changes |
| `import block` | declarative import of existing object | must verify object identity, ownership and desired config |
| `terraform import ADDRESS ID` | imperative import | does not generate full desired configuration |
| `removed block with destroy = false` | declaratively forget object without destroying it | object becomes unmanaged; ownership handoff required |
| `terraform state rm ADDRESS` | forget a binding | does **not** destroy remote object |
| `terraform plan -refresh-only` | inspect drift and state refresh | review resulting state changes before apply |
| `terraform plan` | compare desired configuration and refreshed state | classify unauthorized vs intentional drift |

`moved` blocks support resource and module address migrations, subject to Terraform version and resource compatibility. `removed` blocks require a compatible modern Terraform version (Terraform >=1.7). Do not infer that a successful import means the configuration accurately models all remote settings. Never import the same remote object into multiple active Terraform states.

## 3. State safety invariants

In the pure move exercise, inspect the old address, new address and the complete before and after values. The same ID with different inputs is insufficient for this no-op policy. The checker rejects unresolved values, contradictory no-ops, and reuse of a moved object ID for a second import. Real migrations that include updates need separate review.

- Verify environment, cloud account/subscription/project, backend key, workspace, state lineage and current owner before changing bindings.
- Require exclusive locking, a versioned encrypted state backup and a tested recovery path.
- Require a one-to-one mapping between old/new addresses; detect duplicate target addresses and conflicting ownership.
- Distinguish **forget** from **destroy**. A forget operation is a deliberate handoff and requires an owner and inventory record.
- Replan after any state mutation; never apply a stale saved plan.
- Protect state and plan JSON from disclosure. Sensitive markings do not remove secrets from state.
- Drift can be caused by legitimate autoscaling, cloud defaults, manual emergency changes or unauthorized modifications. Classify it before remediation.

## 4. Lab files

~~~text
labs/chapter-028/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  examples/moved.tf.example
  examples/import.tf.example
  examples/removed.tf.example
  examples/state-commands.sh.example
  dev-move.json
  state-ops-policy.json
  sample-operations-safe.json
  sample-operations-unsafe.json
  sample-safe-plan.json
  sample-destructive-plan.json
  state_ops_policy.py
  test_state_ops_policy.py
  run-preflight.sh
  .gitignore
~~~

The executable core uses built-in `terraform_data`, not a real database, AWS instance or Kubernetes cluster. Example files are deliberately excluded from automatic Terraform loading and are for isolated exercises. Python evaluates educational operation manifests and Terraform-style plan action summaries; it does **not** execute `state mv`, `state rm` or cloud API calls.

## 5. Lab A — Establish a safe baseline

Use Terraform 1.7 or later, Python 3.9 or later and Bash. Run these blocks in order in a private disposable directory on encrypted local storage. Set TMPDIR appropriately before starting. Use a clean environment without injected CLI arguments, workspace overrides or shared TF_DATA_DIR. Keep the terminal private and disable tracing.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-028
src=$PWD
terraform version
bash run-preflight.sh
lab=$(mktemp -d)
echo "$lab"
cp versions.tf variables.tf main.tf outputs.tf dev-move.json state_ops_policy.py state-ops-policy.json "$lab/"
cp environments/dev.tfvars "$lab/input.tfvars"
cd "$lab"
terraform init -input=false
terraform validate
[[ "$(terraform workspace show)" == default ]] || exit 1
terraform plan -input=false -var-file=input.tfvars -out=baseline.tfplan
terraform show -no-color baseline.tfplan
~~~

Require exactly three dev creates, terraform_data.network, terraform_data.database and terraform_data.application. The state-operation checker is for later binding changes. Review this baseline manually. Applying a saved plan skips interactive confirmation.

~~~bash
terraform apply baseline.tfplan
terraform state list
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode
~~~

Expect exit 0. Exit 1 means error and 2 means changes. Stop if the baseline differs. Never switch this state to prod inputs.

## 6. Lab B — Declarative moved block

Continue with the populated dev state. An empty copy cannot demonstrate a move. Confirm the local backend, exclusive use of this private directory, normal locking and an approved backup location. Freeze other writers. This exercise reads the application output to compare its database ID before and after the move.

~~~bash
before_id=$(terraform output -json application_contract | python3 -c 'import json,sys; print(json.load(sys.stdin)["database_id"])')
[[ -n "$before_id" ]] || exit 1
cp terraform.tfstate before-move.tfstate
cmp terraform.tfstate before-move.tfstate
terraform state mv -dry-run terraform_data.database terraform_data.primary_database
python3 - <<'PYLAB'
from pathlib import Path
for filename in ("main.tf", "outputs.tf"):
    path = Path(filename)
    text = path.read_text()
    text = text.replace('resource "terraform_data" "database" {',
                        'resource "terraform_data" "primary_database" {')
    path.write_text(text.replace("terraform_data.database.", "terraform_data.primary_database."))
PYLAB
cp "$src/examples/moved.tf.example" moved.tf
terraform validate
terraform plan -input=false -var-file=input.tfvars -out=move.tfplan
terraform show -no-color move.tfplan
~~~

The moved block records the old and new addresses.

~~~hcl
moved {
  from = terraform_data.database
  to   = terraform_data.primary_database
}
~~~

Expect a move with no creates, updates or destroys. Inspect the private backup and confirm the ticket, owner and writer coordination. A successful byte comparison alone does not establish recovery readiness. Only after verification, set state_backup_verified and exclusive_lock_verified to true in the temporary dev-move.json. The latter records a reviewed locking procedure, not a continuously held lock. If any check fails, stop. The checker must accept the actual plan before approval.

~~~bash
terraform show -json move.tfplan | python3 state_ops_policy.py dev-move.json - state-ops-policy.json
~~~

After approval apply the exact reviewed plan, then verify both the address and the original ID.

~~~bash
terraform apply move.tfplan
addresses=$(terraform state list)
grep -Fxq terraform_data.primary_database <<< "$addresses"
if grep -Fxq terraform_data.database <<< "$addresses"; then exit 1; fi
after_id=$(terraform output -json application_contract | python3 -c 'import json,sys; print(json.load(sys.stdin)["database_id"])')
[[ "$before_id" == "$after_id" ]] || exit 1
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode
~~~

A move preserves the binding. Other changes may still force replacement. Retain historical moved blocks for supported upgrade paths. Removing them can break callers upgrading from an older version. Do not perform an imperative move in addition to this drill. A real state mv changes state immediately and requires a coordinated configuration change.

## 7. Lab C — Import and ownership

Use the illustrative S3 example only in a separately approved sandbox. Check provider import support, account, region, exact ID, current ownership and destination availability. Never bind the same object to multiple active addresses. The command-line import writes directly to state and requires the destination resource configuration. An import block can instead participate in plan review. Either declare the resource or, where supported, use plan -generate-config-out with a new file and review the generated HCL before applying.

~~~hcl
# Illustrative only. Declare the bucket resource in the approved sandbox.
import {
  to = aws_s3_bucket.existing
  id = "approved-existing-bucket"
}
~~~

Review import metadata and any proposed changes. Stop if the plan also changes settings unexpectedly. Replan after adoption. Import does not copy object data. Never use the synthetic cache ID as a real import target.

## 8. Lab D — Forget without destroying

Read examples/removed.tf.example separately from the rename exercise. It refers to the original database address. With Terraform 1.7+, replace the original declaration with a removed block and set destroy = false explicitly. The default permits destruction. First redesign the application database_id input and database_contract output to use a reviewed successor interface, otherwise references to the removed resource will fail. Confirm the plan reports a handoff without deletion. Verify remote existence and recipient ownership afterward.

For an imperative alternative, state rm -dry-run lists matching instances. A resource or module address can match multiple bindings. Review the exact selection and coordinate configuration removal. The actual state rm writes immediately and leaves the object behind. An unchanged declaration can cause a subsequent creation attempt. Do not run either handoff procedure on the dev move state.

## 9. Lab E — Drift detection and reconciliation

~~~bash
terraform plan -refresh-only -input=false -var-file=input.tfvars
terraform plan -input=false -var-file=input.tfvars
terraform state list
~~~

A refresh-only plan previews updates to recorded observations and outputs. Applying it writes those observations to state without changing desired HCL. A later normal plan can still propose reversing the drift. For an already managed DBA change, either encode the approved setting in Git or revert it through a reviewed plan. Reserve import for a missing binding. The local records cannot demonstrate real database drift.

## 10. Lab F — Automated policy and negative tests

~~~bash
(
  cd "$src"
  python3 state_ops_policy.py sample-operations-safe.json sample-safe-plan.json state-ops-policy.json
  rc=0
  python3 state_ops_policy.py sample-operations-safe.json sample-destructive-plan.json state-ops-policy.json || rc=$?
  [[ "$rc" == 1 ]] || exit 1
  bash run-preflight.sh --policy-only
)
~~~

The full preflight requires an engine. Offline checks distinguish acceptance (0), denial (1) and usage or input errors (2). The two negative fixtures are checked independently. The synthetic production example combines these educational records.

| Operation | Evidence required by this exercise |
|---|---|
| Move | Exact previous address, unchanged ID and no-op action |
| Import | Matching importing.id, ownership declaration and no-op action |
| Forget | Explicit handoff owner, destroy false and forget action |
| Refresh review | Unchanged application record and owner declaration |

A no-op alone cannot prove a refresh occurred. Review the refresh-only plan separately. The checker permits only unindexed root terraform_data addresses, rejects overlapping operations, and denies creation, modification, deletion and replacement. Its declared environment is compared with plan variables. It cannot authenticate a ticket, backend lock, account, backup or external object. The simplified samples omit real provider detail. A real AWS adoption needs provider-specific review.

## 11. Failure injection

1. Duplicate two move targets; expect policy denial.
2. Move an address onto itself; expect denial.
3. Import without verified ownership; expect denial.
4. Forget a binding without handoff owner; expect denial.
5. Disable state backup or lock flag; expect denial.
6. Use a production operation without a change ticket; expect denial.
7. Inject `["delete","create"]` into plan JSON; expect denial.
8. In an independent rehearsal with its own populated baseline, preview a rename before adding the moved block. Compare with the corrected migration and never apply the destructive preview.
9. Simulate a partial state operation and stale saved plan; stop, inspect authoritative state and replan.
10. Simulate a wrong-backend or wrong-account import; freeze and reconcile, never blindly apply.

## 12. Production SRE/DBRE scenarios

**RDS/Aurora:** importing a DB instance must not overwrite backup, encryption, KMS, subnet or deletion protection settings. DB snapshots/PITR remain separate from state recovery.

**PostgreSQL:** classify parameter drift, role/extension changes and connection settings; verify WAL/replication and application SLO before reconciliation.

**Elasticsearch/OpenSearch:** index or domain adoption requires ownership, shard health, snapshot and storage checks; state import does not copy index data.

**EKS/AKS:** module address moves for clusters/node pools must avoid accidental replacement; validate identity, PDBs, networking and workloads.

**Redis:** do not confuse state forgetting with Redis key deletion; verify persistence, failover and client reconnection.

**Snowflake:** role/grant import and drift reconciliation can affect privileges; confirm ownership and audit before apply.

**Kafka/MSK:** importing broker infrastructure does not import message data or consumer offsets; verify ISR and lag.

## 13. Troubleshooting matrix

| Symptom | Cause | Safe response |
|---|---|---|
| Delete/create after rename | no moved block | add reviewed moved mapping |
| Address already managed | duplicate import | identify authoritative owner/state |
| Import ID not found | wrong account/region/ID | verify remote identity |
| State rm followed by create | config still declares object | complete handoff/remove config |
| Lock acquisition fails | another operation | identify active owner |
| Stale saved plan | state changed | replan and reapprove |
| Drift persists | unmanaged external change | classify and fix source of truth |
| Unexpected replacement | immutable attribute changed | stop and review |
| Wrong backend | environment key mismatch | freeze; verify state lineage |
| Partial state mutation | interrupted operation | backup, reconcile, fresh plan |
| Sensitive state leak | raw state shared | contain, rotate, audit |
| Import succeeds but app fails | Terraform != health | restore service; run DBRE checks |

## 14. Production runbooks

**Import existing infrastructure:** verify identity/backend → inventory object and current owner → backup state → declare exact resource configuration → prepare import → inspect fresh plan → apply with approval → validate health and ownership.

**Address migration:** freeze competing changes → backup → map old/new addresses → add moved block → plan and deny unintended replacement → approve/apply → verify addresses and real IDs.

**Forget/handoff:** identify recipient owner → record inventory/contract → use removed block with `destroy = false` or approved state rm → replan → verify object still exists and is managed by the intended system.

**Drift incident:** verify source of truth and emergency changes → classify security/availability impact → preserve evidence → reconcile through approved plan → validate SLO/data and document RCA/COA.

**State corruption:** stop applies → identify authoritative backend/version/lineage → recover protected snapshot → verify real objects → replan → approve recovery. Do not directly edit raw state JSON.

## 15. Acceptance (100 points)

| Area | Points |
|---|---:|
| State operations semantics and safety | 20 |
| Import and address migration design | 20 |
| Drift and ownership reconciliation | 20 |
| Offline lab and automated policy tests | 20 |
| SRE/DBRE recovery runbooks and audit | 20 |

Pass 85+ and no critical failures. Critical: cross-environment import, duplicate active ownership, destructive unreviewed plan, unprotected state mutation, state leak or unsupported rollback claim. Record sanitized CLI versions, state addresses, policy/test results, drift decision, backup evidence and cleanup.

## 16. Cleanup

~~~bash
[[ "$PWD" == "$lab" ]] || exit 1
terraform plan -destroy -input=false -var-file=input.tfvars -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Cleanup is a separately approved destructive operation outside the binding checker. Confirm exactly the three local deletions, including primary_database after the move. Stop on any unexpected change.

~~~bash
terraform apply cleanup.tfplan
remaining=$(terraform state list)
[[ -z "$remaining" ]] || exit 1
rm -f baseline.tfplan move.tfplan cleanup.tfplan
cd "$src"
git status --short
~~~

The backup and any residual state files may still hold sensitive data. Dispose of the private directory according to retention policy only after cleanup succeeds. Preserve state for recovery on failure.

## 17. Knowledge check

Why does state rm not destroy infrastructure? What is the advantage of moved blocks? What makes an import safe? Why must ownership be unique? What does refresh-only do? How does a saved plan become stale? When is a removed block preferable to state rm? How do you detect a wrong backend? Why is state backup not DB PITR? What evidence proves drift reconciliation succeeded?

> **Operational check.** A removed block needs destroy set to false to relinquish management while keeping the object. [Removed blocks](https://developer.hashicorp.com/terraform/language/block/removed).

## References

- [Move and refactor](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Removed blocks](https://developer.hashicorp.com/terraform/language/block/removed)
- [Import blocks](https://developer.hashicorp.com/terraform/language/block/import)
- [Generating configuration](https://developer.hashicorp.com/terraform/language/import/generating-configuration)
- [CLI import](https://developer.hashicorp.com/terraform/cli/commands/import)
- [State move](https://developer.hashicorp.com/terraform/cli/commands/state/mv)
- [State removal](https://developer.hashicorp.com/terraform/cli/commands/state/rm)
- [Refresh-only planning](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Inspecting plans](https://developer.hashicorp.com/terraform/cli/commands/show)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [State pull](https://developer.hashicorp.com/terraform/cli/commands/state/pull)
- [Terraform 1.7.5 JSON action representation](https://github.com/hashicorp/terraform/blob/v1.7.5/internal/command/jsonplan/plan.go)

[← 027](027-terraform-remote-backends-state-locking-encryption-access-control.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 028](../labs/chapter-028/) · [029 →](029-terraform-state-migration-backup-restore-disaster-recovery.md)
