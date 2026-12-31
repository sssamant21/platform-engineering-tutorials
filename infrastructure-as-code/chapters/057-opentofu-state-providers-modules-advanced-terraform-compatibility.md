# Chapter 057 — OpenTofu State, Providers, Modules and Advanced Terraform Compatibility

[← 056](056-opentofu-fundamentals-terraform-compatibility-migration-enterprise-adoption.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 057](../labs/chapter-057/) · [058 →](058-terragrunt-foundations-dry-configuration-includes-multi-environment-orchestration.md)

**Part 12 — OpenTofu and Terragrunt · Chapter 057/120**  
**Audience:** SRE, DBRE, platform engineering, security and IaC owners.  
**Prerequisites** — Chapter 056, Terraform 1.12.2, OpenTofu 1.11.5, Bash 4+ and Python 3.9+ on Linux. On Windows use WSL2 with the project and temporary directory on the Linux filesystem. The optional provider exercise targets Linux x86-64.

> **Scope.** The required drill uses temporary local state, built-in resources and a local child module. The optional exercise uses the Random provider in a separate disposable directory. Use reviewed binaries and source, a clean shell without CLI overrides and no cloud credentials. Never run the drill against an existing backend. No production change, forced unlock or state push is part of this chapter.

## 1. Outcomes and operational scope

Understand OpenTofu state lineage and serial, provider schema and source addresses, module interface/version contracts, backend isolation and locking, compatibility testing between Terraform and OpenTofu, and safe state recovery. Build a reproducible contract lab, a JSON plan policy gate, automated negative tests and production incident runbooks. Different OpenTofu/Terraform releases can diverge: do not assume that HCL syntax, state formats, encryption features, provider schemas or plan JSON are bidirectionally compatible.

## 2. Architecture

For each root, record the commit, executor, backend object and workspace before planning. Initialization selects the backend and resolves providers and modules. Planning reads state and may query real infrastructure. Review the plan and the identity of the target before allowing one authorized runner to apply it. Confirm the resulting state and service health before reopening automation.

**Example.** If a database plan suddenly proposes creating every instance, stop first. Compare the account, workspace, effective backend key and expected resource IDs with the last successful run. A new empty state can produce valid-looking create actions even though the databases already exist.

**Separation:** `network/dev`, `network/prod`, `database/dev`, and `database/prod` each have a distinct root, backend key, access boundary, pipeline and state lifecycle. Avoid relying solely on CLI workspaces for strong production isolation.

## 3. State model and backend guarantees

The optional Random exercise installs two versions in separate engine mirrors. Installation checks archive selection and lock files. Only the full provider run can compare schemas, verify ID preservation and observe replacement after changing byte_length. Keep the replacement plan unapplied.

State maps configuration addresses to remote object identities, provider addresses, attributes and dependencies. Its **lineage** identifies a state history; **serial** advances on updates. Neither alone proves resource correctness. Backends must provide appropriate locking, versioning, encryption, IAM, audit logs and restore capability. Check whether a particular backend and OpenTofu version support each requirement. An object-store version is not equivalent to a tested recovery.

Copies of one snapshot can have identical lineage and serial despite living at different keys. Two independent writers can advance copies separately. Compare the effective backend identity, protected digest, version history and change log before choosing an authoritative copy. A state lock protects supported operations while held. Keep an external writer freeze through the review gap between plan and apply.

**State inventory:** capture root, environment, backend type/key, executor version, provider selections, lineage, serial, last successful apply, lock owner, backup identifier, state sensitivity and resource count. Do not print raw state into CI logs; state and plans may contain secrets.

**State repair:** use `moved` for a tracked object whose address changes. Use a supported import only for a verified existing object that lacks a binding. Check that no other address or state already owns it. Review the full plan before applying. `state mv`, `state rm`, `state push`, and `force-unlock` require separate, audited procedures. Removing a state address does not delete the infrastructure object, but can lead to recreation or loss of management.

## 4. Provider compatibility

Provider **source address**, **version**, **lockfile checksums**, **schema version** and authentication behavior must be verified for each root. Use explicit `required_providers` and constrained versions; review provider upgrade guides. Provider aliases must be passed explicitly to child modules when required. Prefer OIDC/workload identity over long-lived credentials. Some providers are not published identically across registries and mirrors; test installation and checksums in the same CI runner architecture.

~~~hcl
terraform {
  required_version = ">= 1.7.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
# Illustration only: choose tested versions for the actual root.
~~~

The example permits AWS provider versions from 5.0.0 up to but excluding 6.0.0. The CLI constraint is also a range. Neither selects an exact binary. Terraform and OpenTofu can resolve the same shorthand to different hosts. Inspect the fully qualified address in each lock file, the selected version and the trusted hashes for every runner platform. Review changes from `init -upgrade` separately. Use `init -lockfile=readonly` in routine CI once the reviewed provider lock file exists.

Each module declares its own provider requirements. Define configurations in the root. A child needing an alternate configuration declares it via `configuration_aliases`. The parent maps that name to a configured instance using the module’s `providers` argument. Keep the old configuration available while state still depends on it.

The version reported for a resource by `providers schema -json` is its schema version. It can stay unchanged across provider releases. A schema comparison alone cannot predict every replacement. Inspect the planned actions and replacement paths with representative state. A provider upgrade can change defaults, computed fields and replacement behavior. Block unexpected replacements, especially RDS/Aurora, PostgreSQL, EKS, KMS keys, storage volumes and DNS.

## 5. Module contracts and compatibility

Modules expose inputs, outputs, version requirements, provider requirements and lifecycle assumptions. Pin full Git commit IDs or exact registry versions. Tags can move and the provider lock file does not pin remote modules. Review local modules with the root commit and review transitive modules and licenses. Design contracts with validated inputs, stable output names and backward-compatible changes. A module upgrade can change resource addresses or `for_each` keys. Without a mapping, the plan can show a deletion and a creation at different addresses. A replacement at one address instead combines both actions in the same resource change.

**Testing layers:** `tofu fmt`, `tofu validate`, static security checks, module unit/contract tests, isolated plan review, sandbox integration and staged promotion. Compare **meaningful actions and identities**, not raw textual plan diffs. Unknown/sensitive values require conservative handling. A real policy engine must parse native `tofu show -json` and account for module paths, change actions, replace paths, deposed instances and provider-specific risk.

## 6. Compatibility matrix

| Boundary | Evidence | Failure | Recovery |
|---|---|---|---|
| Terraform ↔ OpenTofu CLI | pinned versions, release notes | syntax/state divergence | isolated reproduction |
| Provider registry | source, checksums, platform | download/signature failure | approved mirror/pin |
| Provider schema | schema diff, no replacement | database replacement | block apply, verify old reader on a copy before reverting |
| Module interface | input/output/addresses | unintended rename | moved blocks + review |
| Remote state | key, lineage, serial, lock | competing writer | freeze and reconcile |
| Backend restore | encrypted backup, tested restore | unreadable state | isolated restore |
| CI identity | OIDC, scoped role, audit | wrong account/permissions | revoke/repair identity |
| Native plan adapter | action/schema tests | policy bypass | fail closed |
| DBRE stateful workloads | snapshot + PITR and cutover | data loss | restore drill, DBRE approval |

## 7. Executable labs

### Lab A — State, lock contention and cross-tool comparison

Review the four Terraform files and Python helpers before starting. From the repository root run the following commands.

~~~bash
cd infrastructure-as-code/labs/chapter-057
bash run-preflight.sh
~~~

The runner checks the exact CLI versions and formatting. It uses only the reviewed files in fresh directories. Both CLIs must accept the simulated production inputs and reject a mutation of each of the 35 inputs. Only local development contracts are applied. A field named `backend_key` in the contract is metadata and does not select a backend.

Terraform creates four contracts. OpenTofu reads an isolated copy. The drill compares the four addresses, IDs, values and outputs in the two native no-change plans. An output-only write on the candidate must preserve lineage, advance the serial and leave a clean plan. Compare the resulting IDs, contract values and outputs to the Terraform baseline again. Only the added marker is expected. The drill tests eleven altered copies of that plan in memory, including an ID change and a missing marker. Terraform then recovers from a checksum-verified copy of its original backup. This establishes recovery of the original exercise snapshot only.

The module exercise also holds a POSIX record lock on its temporary state file. Both CLIs must reject a competing plan and then plan successfully after release. This is a local filesystem test. Test remote locking and CI writer exclusion independently.

### Lab B — Policy and negative tests

From the lab directory, run the fixture tests independently.

~~~bash
bash run-preflight.sh --policy-only
~~~

The safe manifest and complete four-address no-op inventory must pass. Pair the unsafe manifest with the safe plan, then the safe manifest with the replacement plan. Each must return 1. Invalid JSON or invocation returns 2. Try removing one resource or changing the backend key within the same environment. Both must fail. The fixture schema deliberately excludes updates and moves. The separate native drills inspect only their own known plan shapes.

### Lab C — Provider audit and optional upgrade

~~~bash
bash examples/opentofu-readonly-audit.sh.example
~~~

The audit checks CLI versions, formatting and lock file presence. It avoids initialization, which can download code and write files even when backend initialization is disabled. The built-in provider alone requires no downloaded package.

For the optional exercise, use approved Linux AMD64 ZIPs from the [Random 3.6.3 release](https://releases.hashicorp.com/terraform-provider-random/3.6.3/) and [Random 3.7.2 release](https://releases.hashicorp.com/terraform-provider-random/3.7.2/). Verify the publisher and signed checksums through your approved process before execution. Put both original ZIPs in a directory and set `ARCHIVES` to its absolute path.

~~~bash
python3 provider_drill.py "${ARCHIVES:?set the reviewed archive directory}" --install-only
python3 provider_drill.py "$ARCHIVES"
~~~

The first command checks pinned SHA-256 values, installs each release from a temporary filesystem mirror and repeats initialization with a read-only lock file. The mirror uses each CLI’s own default registry hostname. The same reviewed bytes are staged under both. This does not test public registry availability or signatures.

The second command checks whether the Linux runner can create a local Unix socket for plugin communication. If this fails, record the runtime check as pending and use an approved runner with local plugin support. Keep package verification enabled. It creates a local `random_id` with 3.6.3, compares schemas and requires an unchanged ID and no changes under 3.7.2. It then changes `byte_length` from 8 to 16 and expects a replacement plan, which it never applies. An installation success without plugin execution leaves this runtime check pending.

### Lab D — Module refactor and incident drill

The full runner executes this case with each CLI. A local child module accepts a label and returns the ID of its built-in record. Renaming the call from `old` to `new` without a mapping must propose two actions, deletion at the old address and creation at the new one. Discard that plan. The exercise then adds this block in the calling module.

~~~hcl
moved {
  from = module.old
  to   = module.new
}
~~~

A move can preserve the ID while changing the resource. The drill changes the module label from `stable` to `changed` with the mapping in place. Both plans identify the new address and its predecessor. Check the action to decide whether the plan is safe for this address-only change.

| Configuration | Expected resource actions | Decision |
|---|---|---|
| Rename without mapping | Delete old and create new | Discard |
| Mapping plus changed label | Update with the same ID | Discard and restore the original label |
| Mapping with the original label | No-op with matching old and new values | Apply the address change in the lab |

The final plan must report the previous address and a no-op resource action. Apply the move in the temporary directory. Verify that only `module.new.terraform_data.record` remains, that the output ID and lineage are unchanged and that the serial advanced. Replan with no changes. Retain historical moves while consumers can upgrade from older addresses.

For an approved integration exercise, separately test a representative provider major upgrade, competing CI jobs, encrypted backend recovery, database identity and PITR in a disposable environment. Record timestamps, owners, SLO impact and rollback criteria. Copying state alone does not isolate the resources it names.

## 8. Production SRE/DBRE scenarios

| Incident | Symptoms | Investigation | Safe action |
|---|---|---|---|
| State lock contention | apply timeout | CI jobs, lock owner | freeze writers, never force-unlock active job |
| Backend wrong key | resources appear new | backend config, root | stop and correct isolation |
| Provider schema upgrade | unexpected replace | lockfile/schema diff | restore tested version |
| Module refactor | address replacement | module path and `for_each` | moved block with reviewed plan |
| Registry outage | init fails | mirror/proxy/checksum | approved cache/mirror |
| Credential expiry | 403/401 | OIDC token/role | rotate identity without exposing secrets |
| Corrupted state | parse failure | versioned backup, checksum | isolated restore and reconciliation |
| Concurrent executors | serial divergence | pipeline audit | halt, elect one writer |
| DB replacement plan | potential downtime | RDS/PG resource lifecycle | deny, engage DBRE |
| Secret in state | leak risk | state ACL/audit | rotate, restrict and investigate |
| Drift after hotfix | unexpected update | cloud inventory | review import/reconcile |
| Failed rollback | incompatible state | format, schema, actual IDs | forward repair or isolated restore |

## 9. Troubleshooting commands

From the lab directory, use these checks to isolate formatting and policy errors.

~~~bash
tofu fmt -check -recursive
terraform fmt -check -recursive
python3 -m unittest -v test_compatibility_gate.py
~~~

If a lock test fails, verify local record-lock support and the actual CLI diagnostic. Never disable locking to pass the lab. For a provider failure, distinguish package resolution, checksum mismatch, plugin startup and schema loading. A denied local socket can prevent validation even after successful installation. Keep state, JSON plans and unredacted provider logs out of tickets.

## 10. Runbooks

**R1 — Baseline:** record tool versions, provider checksums, module revisions, backend key, state lineage/serial, lock owner, resource IDs, DB SLO and backup evidence.

**R2 — Provider upgrade:** freeze changes, review release notes, pin and validate in isolated backend, compare action/replace paths, block stateful deletion, promote through staging.

**R3 — Module refactor:** review address moves and outputs, use declarative moved blocks, run plan, verify IDs unchanged and preserve rollback.

**R4 — Lock/serial conflict:** stop CI writers, determine authoritative state, preserve encrypted versions, reconcile real infrastructure before any recovery.

**R5 — State disaster:** restore an encrypted version to isolated backend, validate checksum, lineage/serial and resource IDs, review a plan using restricted infrastructure permissions, approve cutover.

**R6 — DBRE critical resource:** deny unapproved RDS/PG/KMS/PVC replacement, verify PITR/backups, require maintenance window and recovery owner.

**R7 — Security:** revoke exposed credentials, audit backend/CI access, review provider and module supply chain, rotate secrets.

**R8 — Post-change:** verify drift, SLO, database connectivity, audit trail, FinOps and handover.

## 11. 100-point acceptance

| Domain | Points |
|---|---:|
| State architecture, isolation and locking | 25 |
| Provider compatibility, supply chain and schemas | 20 |
| Module contracts, refactors and versioning | 15 |
| OpenTofu/Terraform parity and automated policy | 15 |
| SRE/DBRE incident simulation and state restore | 15 |
| Security, governance, runbooks and FinOps | 10 |
| **Total** | **100** |

Pass **>=85/100** with no critical finding. Critical findings include concurrent writers, unapproved stateful replacement, exposed credentials, absent tested restore or undocumented provider/schema incompatibility. Authored labs and tests are not live operational acceptance.

## 12. Completion and next chapter

Submit the compatibility matrix, pinned toolchain, provider/module audit, state backup and restore proof, test logs, negative plan results, incident timeline, SLO evidence and DBRE/security approvals. Pending live evidence blocks sign-off even when the score reaches 85.

### Official references

- [OpenTofu module refactoring](https://opentofu.org/docs/language/modules/develop/refactoring/)
- [Passing provider configurations to children](https://opentofu.org/docs/language/modules/develop/providers/)
- [Dependency lock file scope](https://opentofu.org/docs/language/files/dependency-lock/)
- [State locking](https://opentofu.org/docs/language/state/locking/)
- [Lineage and serial safeguards](https://opentofu.org/docs/cli/commands/state/push/)
- [Provider schema inspection](https://opentofu.org/docs/cli/commands/providers/schema/)
- [Terraform module refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Provider requirements and source addresses](https://opentofu.org/docs/language/providers/requirements/)
- [Initialization and backend behavior](https://opentofu.org/docs/cli/commands/init/)
- [Version constraints](https://opentofu.org/docs/language/expressions/version-constraints/)

> **Operational check.** Review the selected provider versions and checksums in the dependency lock file when changing constraints. [Dependency lock file scope](https://opentofu.org/docs/language/files/dependency-lock/).

[← 056](056-opentofu-fundamentals-terraform-compatibility-migration-enterprise-adoption.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 057](../labs/chapter-057/) · [058 →](058-terragrunt-foundations-dry-configuration-includes-multi-environment-orchestration.md)
