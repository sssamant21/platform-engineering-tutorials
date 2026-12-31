# Chapter 026 — Terraform State Architecture, State Files, Metadata and Backend Fundamentals

[← 025](025-terraform-providers-dependencies-lifecycle-production-capstone.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 026](../labs/chapter-026/) · [027 →](027-terraform-remote-backends-state-locking-encryption-access-control.md)

**Part 06 — State and Remote Backends** · SRE/DBRE production tutorial · Terraform >=1.5, Python >=3.9 · Local-only lab · **Published ≠ executed**

## Objectives

Understand Terraform state as the mapping of configuration addresses to real remote objects, its lineage/serial and resource instances, sensitive values, local versus remote backends, locking and consistency, backups and recovery, safe inspection and drift investigation. Implement a reproducible no-cloud lab with `terraform_data`, a **redacted state metadata inventory**, fail-closed state policy, negative tests and incident runbooks.

## 1. Architecture

~~~text
Reviewed Git config + identity + variables
                  |
        Terraform Core + provider
                  |
     Plan graph / refresh / change
                  |
    Backend (local lab or remote prod)
       |           |           |
   State data   Locking*   Backup/versioning*
       |
  Object addresses, IDs, dependencies,
  outputs, lineage, serial, schema metadata
       |
  Sanitized metadata inventory --> policy/tests
       |
     Approval --> apply --> verify
~~~

The local backend uses operating system locks on the local filesystem. Separate checkout copies cannot coordinate through those locks. For team use, select a shared backend with verified locking and serialize writers. Backend configuration and remote state permissions are a separate security boundary; Terraform state is not a source-code artifact.

## 2. State fundamentals

State records bindings between managed resource addresses and provider object identities. It may include attributes, outputs, schema metadata and sensitive values. A resource's **Terraform address** is not its cloud ID; module paths, `count` and `for_each` keys affect addresses. `lineage` identifies a state history and `serial` advances with state snapshots. Neither is a backup checksum or proof of current cloud health. State format is an internal implementation detail; do not edit it directly.

A saved plan captures assumptions about state and configuration. If state changes before apply, discard the stale plan and replan. A refresh-only plan previews reconciliation of state and root outputs with observed objects. Applying that plan writes state. Review the cause of drift first. Terraform `state list`, `state show`, `show -json`, `output`, `plan -refresh-only` and `state pull` are inspection tools with different sensitivity and side effects. **Treat raw state, pulled state, plan JSON and debug logs as secrets**. The lab's Python script reads raw state locally and emits only allowlisted metadata; its output still requires review before sharing.

## 3. State and backend comparison

Two state representations appear in this part. The restricted snapshot readers inspect Terraform’s [version 4 implementation](https://github.com/hashicorp/terraform/blob/v1.9.8/internal/states/statefile/version4.go), where the serial is an unsigned 64-bit integer. Use the documented `terraform show -json` representation for general resource inspection. Its format version is independent of the raw snapshot version.

| Dimension | Local backend | Remote backend |
|---|---|---|
| Storage | local terraform.tfstate | backend-specific managed object/service |
| Team collaboration | independent local copies can diverge | usually centralized; verify locking support |
| Locking | local OS/filesystem semantics | backend-specific; verify |
| Encryption | depends on disk controls | configure at rest/in transit |
| Access | workstation/file ACL | scoped IAM/RBAC and audit |
| Versioning/backup | local backup files plus protected versioned copies | configure versioning/retention where supported |
| Recovery | local backup and state reconciliation | version restore plus live-resource verification |

The default local workspace uses terraform.tfstate. Other local workspaces normally use terraform.tfstate.d. The similarly named file in .terraform stores initialization and backend metadata. Keep both private. Check the backend, workspace, effective identity and state path before any recovery action.

Backends are initialized before provider operations. `terraform init -migrate-state` and `terraform init -reconfigure` serve different purposes. The first attempts to copy existing state to the configured backend. The second disregards the previous initialization settings without migrating state. A successful reconfiguration can therefore point at an empty target. Stop if expected addresses disappear. Backend settings supplied with CLI flags or files may be copied into `.terraform` and plan artifacts; do not embed secrets in backend configuration. Remote state outputs are not a secret-isolation boundary.

## 4. State schema and metadata

A typical local state JSON may contain `version`, `terraform_version`, `serial`, `lineage`, `outputs`, `resources` and provider-specific instance attributes. The **internal state JSON schema is not a stable public API**. This chapter's validator intentionally reads a narrow educational subset, rejects unexpected or missing critical metadata, and never prints resource attributes. For robust automation prefer supported Terraform CLI JSON views where possible and test against pinned versions.

The lab reads raw v4 JSON for a specific Terraform 1.x exercise. The state file version, recorded CLI version and instance schema version are three independent fields. Terraform show -json exposes a different documented representation. Do not feed it to this parser. State pull may upgrade the local representation to a format compatible with the installed CLI. Preserve the original protected backend version for recovery.

A lineage is an opaque history identifier. This lab accepts Terraform-style hexadecimal groups of 8-4-4-4-12 characters without imposing UUID version or variant bits. Serial zero is allowed by the lab minimum. Compare serials only within one lineage. An equal or larger serial alone cannot establish freshness, integrity or the correct backend.

## 5. Hands-on lab layout

~~~text
labs/chapter-026/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  state-policy.json
  sample-safe-state.json
  sample-unsafe-state.json
  state_inventory.py
  test_state_inventory.py
  run-preflight.sh
  .gitignore
~~~

No cloud credentials, external providers or costs. Uses built-in `terraform_data` to simulate DBRE infrastructure metadata; **no database is provisioned**.

## 6. Lab A — Create and inspect isolated state

Use an empty private directory on an approved encrypted local volume outside Git and sync folders. Start with a clean Bash session without CLI overrides, shared TF_DATA_DIR, remote backend configuration or shell tracing. The example uses mktemp under the host temporary directory. Set TMPDIR to an approved location first if needed. Use the same shell through cleanup.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-026
src=$PWD
terraform version
bash run-preflight.sh
lab=$(mktemp -d)
echo "$lab"
cp versions.tf variables.tf main.tf outputs.tf state_inventory.py state-policy.json "$lab/"
cp environments/dev.tfvars "$lab/input.tfvars"
cd "$lab"
terraform init -input=false
terraform validate
[[ "$(terraform workspace show)" == default ]] || exit 1
terraform plan -input=false -var-file=input.tfvars -out=chapter026.tfplan
terraform show -no-color chapter026.tfplan
~~~

Require exactly three creates, `terraform_data.network`, `terraform_data.database` and `terraform_data.application`. Confirm the dev inputs, standard tier, two replicas and fictional subnet. Stop on any unexpected scope. Applying a saved plan skips interactive confirmation.

~~~bash
terraform apply chapter026.tfplan
terraform state list
terraform state pull | python3 state_inventory.py - state-policy.json dev > baseline.inventory.json
rc=0
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
terraform state pull | python3 state_inventory.py - state-policy.json dev baseline.inventory.json
~~~

Expect three addresses and exit 0. Exit 1 indicates failure and 2 indicates changes. The pipe avoids another raw state file. An inventory contains lineage, serial, CLI version, fixed addresses and output names. Restrict access to it. Keep the baseline only after both commands in the pipeline succeed. A baseline generated from the current snapshot tests continuity during the exercise. Detecting earlier rollback requires independent trusted evidence.

## 7. Lab B — Inspect metadata without leaking attributes

~~~bash
(
  cd "$src"
  python3 state_inventory.py sample-safe-state.json state-policy.json dev
  python3 -m unittest -v test_state_inventory.py
  bash run-preflight.sh --policy-only
)
~~~

The reader expects stable recorded Terraform 1.x versions from 1.5.0 onward, raw format 4, a nonnegative serial, the built-in provider and three root resources with one unindexed active instance each. It checks owner and environment in the resource_contract output, the subnet and database reference, and the production tier, backups and replica minimum. It permits exactly the two declared root output names. The fixture uses synthetic IDs and abbreviated attributes.

The checker cannot authenticate the producer or confirm that recorded outputs match live systems. It emits no attribute or output values. Its exit codes are 0 for acceptance, 1 for denial and 2 for unreadable input or incorrect usage. A changed format, other CLI or different module layout requires separate review. OpenTofu compatibility is unverified. Use policy-only mode when the CLI is unavailable.

## 8. Lab C — State movement and recovery tabletop

In the private lab, compare state list with the reviewed configuration. State show can reveal sensitive values. Never paste the result into a ticket. For a rename, update every address reference and add a moved block in a separate disposable exercise. Review the fresh plan for unexpected deletes or replacement. An address move alone does not move data.

Before importing, confirm ownership, identity and the intended address. State rm forgets the binding and leaves the real object in place. A later plan may propose a duplicate creation. State mv changes bindings immediately. Back up state and coordinate writers before running it. Prefer a reviewed moved block for a repeatable refactor.

## 9. Lab D — Failure injection

Run these checks on synthetic data in memory. The original state remains untouched.

~~~bash
(
  cd "$src"
  python3 - <<'PYTEST'
from copy import deepcopy
from test_state_inventory import SAFE, POLICY, inspect
baseline, errors = inspect(SAFE, POLICY)
if errors:
    raise SystemExit("Invalid baseline")
for change in (
    lambda s: s.update(serial=-1),
    lambda s: s.update(serial=baseline["serial"] - 1),
    lambda s: s.update(lineage="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
    lambda s: s["resources"].append(s["resources"][0]),
    lambda s: s["outputs"].update(password={"value": "fictional"}),
    lambda s: s["resources"][0].update(provider="unexpected"),
):
    state = deepcopy(SAFE)
    change(state)
    metadata, errors = inspect(state, POLICY, previous=baseline)
    if not errors or metadata:
        raise SystemExit("Expected denial without metadata")
print("Six expected denials confirmed")
PYTEST
)
~~~

For a missing-state preview, create a second temporary directory with only the lab source files and inputs. Leave the original working state and backups in place.

~~~bash
(
  rehearsal=$(mktemp -d)
  cp versions.tf variables.tf main.tf outputs.tf input.tfvars "$rehearsal/"
  cd "$rehearsal"
  terraform init -input=false
  rc=0
  terraform plan -input=false -var-file=input.tfvars -detailed-exitcode || rc=$?
  [[ "$rc" == 2 ]] || exit 1
  echo "Preview only. No apply. Rehearsal directory $rehearsal"
)
~~~

Expect three proposed creates. An empty state cannot tell you whether real objects exist. Never apply this preview. In a real incident freeze writers, confirm backend and workspace, preserve the current snapshot, identify a trusted version and compare lineage, serial and actual object identities. Rehearse recovery in isolation. State push checks lineage and serial but cannot establish correctness. Avoid forced overwrites. Reconcile through an approved recovery procedure, discard stale plans and obtain fresh approval before further changes.

## 10. Production SRE/DBRE scenarios

**RDS/Aurora and PostgreSQL:** state may contain endpoint and credential-related attributes. Restore state snapshots separately from DB PITR. State recovery cannot recover deleted database rows.

**Elasticsearch/OpenSearch:** an IaC state restore cannot rebuild lost shards or indices; validate snapshot repositories, shard health and recovery.

**EKS/AKS:** cluster, IAM and network state require strict backend isolation; node replacement and PDB/drain validation remain runtime operations.

**Redis:** Terraform state is not an RDB/AOF backup. Validate replication, persistence and failover.

**Snowflake:** state may contain role, user, grants and connection metadata. Validate privilege drift and warehouse impact.

**Kafka/MSK:** state is not topic message retention; assess ISR, brokers, consumers and partition health independently.

## 11. Troubleshooting

| Symptom | Likely cause | Safe response |
|---|---|---|
| Resource planned for creation but exists | lost binding/wrong backend | stop; verify identity and import/reconcile |
| Unexpected delete/create | address rename or immutable change | inspect moved blocks and plan |
| State lock held | concurrent operation or abandoned lock | identify owner; never force-unlock blindly |
| Serial/lineage mismatch | wrong state history | freeze; compare trusted backups |
| Backend access denied | IAM/RBAC or identity | verify caller, least privilege |
| Stale plan | state changed | discard plan, replan, reapprove |
| Sensitive value in state | provider behavior or outputs | restrict access, rotate if exposed |
| Partial apply | provider/API failure | inspect state and real objects before retry |
| Drift after manual hotfix | out-of-band changes | classify, reconcile via approved plan |
| Backend migration fails | credentials, locks or incompatible config | restore prior backend safely and audit |

## 12. Runbooks

**State backup:** freeze concurrent changes → verify backend/account/workspace → take protected versioned snapshot → verify readability/integrity/access → record change ticket and retention → test recovery in isolated workspace.

**State incident:** stop applies → preserve audit logs and latest good state → identify lineage/serial/backend → verify real infrastructure independently → restore/reconcile under change control → validate app/data/SLOs → RCA.

**Backend migration:** inventory workspaces/locks/ACLs → configure target encryption and versioning → backup → dry-run in staging → approved `init -migrate-state` → verify resources/lineage and lock behavior → replan → retire old access only after acceptance.

**Credential leak:** isolate state/plan artifacts → revoke/rotate affected credentials → review backend logs → remediate provider design and access.

**DB recovery:** distinguish Terraform state restoration from database PITR/snapshots and validate both paths separately.

## 13. Acceptance (100 points)

| Area | Points |
|---|---:|
| State architecture, addresses, lineage/serial | 20 |
| Backend/locking/security design | 20 |
| No-cloud plan/apply/idempotence | 20 |
| Metadata policy and negative tests | 20 |
| Recovery, migration and runbooks | 20 |

Pass 85+ with no critical failure. Critical failures: committed raw state/secrets, unverified backend identity, unsafe forced unlock, state restoration without live-resource validation, or cross-environment state reuse. Capture sanitized CLI versions, addresses, policy output, negative test results, recovery plan and cleanup evidence. **Publication does not establish test execution.**

## 14. Cleanup

~~~bash
[[ "$PWD" == "$lab" ]] || exit 1
terraform state pull | python3 state_inventory.py - state-policy.json dev baseline.inventory.json
terraform plan -destroy -input=false -var-file=input.tfvars -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Confirm only the original three dev records will be removed. Stop if the state history, backend or scope differs.

~~~bash
terraform apply cleanup.tfplan
remaining=$(terraform state list)
[[ -z "$remaining" ]] || exit 1
rm -f chapter026.tfplan cleanup.tfplan
cd "$src"
git status --short
~~~

An empty address list can still leave state files and backups containing earlier values. After confirming cleanup, retain only approved evidence and dispose of the two private lab directories under local retention rules. Preserve state if cleanup fails. File deletion alone does not guarantee erasure on SSDs or synced storage.

## 15. Knowledge check

What is state lineage? Why can serial advance? How does an address differ from an object ID? What does `state rm` do? What does it not do? Why can remote-state access reveal secrets? When should `init -migrate-state` be used? What happens if a plan is stale? How does state restoration differ from database recovery? Why is a backend lock not proof of application health?

> **Operational check.** Locking depends on backend support. Confirm it before allowing concurrent runners. [State locking](https://developer.hashicorp.com/terraform/language/state/locking).

## References

- [State overview](https://developer.hashicorp.com/terraform/language/state)
- [Purpose of state](https://developer.hashicorp.com/terraform/language/state/purpose)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Local backend](https://developer.hashicorp.com/terraform/language/backend/local)
- [Backend configuration](https://developer.hashicorp.com/terraform/language/backend)
- [Initialization and migration](https://developer.hashicorp.com/terraform/cli/commands/init)
- [State pull](https://developer.hashicorp.com/terraform/cli/commands/state/pull)
- [State push safeguards](https://developer.hashicorp.com/terraform/cli/commands/state/push)
- [Removing bindings](https://developer.hashicorp.com/terraform/cli/commands/state/rm)
- [Moving bindings](https://developer.hashicorp.com/terraform/cli/commands/state/mv)
- [Planning and refresh](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Refactoring with moved blocks](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Public JSON format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Raw v4 representation in Terraform 1.9.8](https://github.com/hashicorp/terraform/blob/v1.9.8/internal/states/statefile/version4.go)
- [Terraform lineage generation](https://github.com/hashicorp/terraform/blob/v1.9.8/internal/states/statemgr/lineage.go)
- [HashiCorp identifier formatting](https://github.com/hashicorp/go-uuid/blob/v1.0.3/uuid.go)

[← 025](025-terraform-providers-dependencies-lifecycle-production-capstone.md) · [Part 06](../README.md#part-06) · [Contents](../README.md) · [Lab 026](../labs/chapter-026/) · [027 →](027-terraform-remote-backends-state-locking-encryption-access-control.md)
