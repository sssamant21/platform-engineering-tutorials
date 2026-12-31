# Chapter 058 — Terragrunt Foundations, DRY Configuration, Includes and Multi-Environment Orchestration

[← 057](057-opentofu-state-providers-modules-advanced-terraform-compatibility.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 058](../labs/chapter-058/) · [059 →](059-terragrunt-dependency-graphs-remote-state-cicd-enterprise-orchestration.md)

**Part 12 — OpenTofu and Terragrunt | Chapter 058 of 120**  
**Audience:** Platform SRE, DBRE, DevOps, IaC and security engineers.  
**Prerequisites** — Chapters 056–057, Terragrunt 0.93.8, OpenTofu 1.11.5, Bash 4+ and Python 3.9+ on Linux or WSL2. These versions reproduce the exercises.

> **Execution boundary.** The runner builds disposable local units using built-in OpenTofu resources. It renders S3 examples offline with synthetic inputs. No AWS credentials, remote writes or database instances are needed. The local exercise cannot establish production authorization, remote locking or service health.

## 1. Learning outcomes

- Explain how Terragrunt composes configuration and schedules work for OpenTofu or Terraform.
- Build a maintainable live infrastructure layout with reusable modules and isolated environment/account/region roots.
- Use `include`, `find_in_parent_folders`, `read_terragrunt_config`, `locals`, `inputs`, `dependency` and `dependencies` deliberately.
- Generate backend configuration safely, pin module revisions and toolchain versions, and prevent backend-key collisions.
- Apply dependency-aware orchestration, bounded concurrency, failure isolation and gated promotion.
- Execute offline OpenTofu contracts and Python policy tests, diagnose failures and perform SRE/DBRE recovery.

## 2. Architecture and ownership

A **unit** is an independently executable configuration with its own state. A network unit publishes identifiers and a database unit reads them. Terragrunt composes settings and orders units. OpenTofu evaluates the desired resources and calls providers. The application team and DBRE still need to prove network reachability, database readiness and backup health.

The platform team owns shared defaults and the runner. The unit owner reviews effective inputs and planned changes. DBRE reviews data protection, maintenance and recovery. A root change can affect every unit that reads it, so include those units in review even when their own files did not change.

## 3. Repository layout and DRY strategy

Render each unit after changing its include path. Compare the resulting bucket and key to the existing state inventory. A folder rename can change a path-derived key and produce an apparently empty backend. Stop and review state migration if the binding changes.

Keep a shared `root.hcl` above the environment directories. Keep reusable module source in a reviewed repository. In the S3 example, each path below the shared root has four components before `terragrunt.hcl`.

| Relative unit path | Effective object key in the approved bucket |
|---|---|
| dev/acct-dev/us-east-1/network | iac/dev/acct-dev/us-east-1/network/terraform.tfstate |
| dev/acct-dev/us-east-1/database | iac/dev/acct-dev/us-east-1/database/terraform.tfstate |
| prod/acct-prod/us-east-1/network | iac/prod/acct-prod/us-east-1/network/terraform.tfstate |
| prod/acct-prod/us-east-1/database | iac/prod/acct-prod/us-east-1/database/terraform.tfstate |

**State identity.** The example uses the default workspace. Verify the effective bucket, workspace prefix, key, account and runner identity. Separate access policies and roles must enforce the boundaries. Directory names alone grant no isolation. Derive the key from the full relative unit path. Renaming a directory can point the unit at empty state. Stop on unexpected creates and reconcile the original object before any migration.

Share conventions while making RPO, RTO, backup retention, deletion protection, replication, encryption and sizing explicit per environment.

## 4. Terragrunt primitives

### Include and input precedence

Use a named include with `find_in_parent_folders("root.hcl")`. It searches upward for the named file. In this lab the child accesses `include.root.locals.unit_path` because the include sets `expose = true`. Parent locals are not automatically child locals. In the default shallow merge the child’s input for a repeated key wins. In the database unit, `owner` changes from `platform` to `dbre`. Review the rendered configuration before changing merge strategy, especially for nested maps and lists.

`read_terragrunt_config` evaluates another configuration. Here the parent reads the nearest `environment.hcl` and passes its environment through `inputs`. Terragrunt transports inputs through `TF_VAR_*` environment variables. Declare explicit types and validations in the module. For example, a raw input can appear as the string `"true"` while the planned resource receives the boolean `true`. Inspect effective values after conversion and remove unreviewed overrides from CI.

### Sources and generated files

Pin a full reviewed commit ID in `terraform.source`. The double slash separates the repository from its module subdirectory. Pin both CLIs independently. For generated files, inspect paths and contents. Use `overwrite_terragrunt` to avoid overwriting a hand-maintained file without Terragrunt’s signature. Never put static credentials in generated code, logs or caches.

### Dependencies and ordering

A `dependency` block supplies outputs and adds an ordering edge for multi-unit execution. A `dependencies` block adds ordering only. A single-unit plan does not apply its prerequisites. A downstream plan generally sees the upstream outputs already in state. After an upstream output changes, regenerate and review downstream plans before applying. Keep mocks out of promotion and apply. A successful output lookup cannot prove that a service accepts traffic.

On the pinned CLI, `terragrunt run --all --parallelism 1 -- plan` runs a bounded queue. This limit counts units. OpenTofu’s own parallelism controls operations within each unit. Neither setting prevents another pipeline from using the same state. Use a separate writer exclusion mechanism. Multi-unit applies can automatically approve underlying commands. Use reviewed per-unit saved plans for promotion and require approval before execution. A failed downstream unit does not roll back completed upstream work.

## 5. Review-only S3 example

The lab’s `examples/root.hcl.example` generates an S3 backend. The network and database examples inherit that root. The workload region in the directory and the region hosting the state bucket serve different purposes. The bucket name and Git references are placeholders. Review the snippets only. Never initialize them against live infrastructure.

~~~hcl
locals {
  unit_path = path_relative_to_include()
}
~~~

Inside the shared root’s backend config the key expression is `"iac/${local.unit_path}/terraform.tfstate"`. Each leaf must resolve a distinct key. Keep a single backend declaration per root. Confirm the approved bucket exists, versioning and encryption are configured, access is scoped and the runner can manage the lock object. Verify actual lock contention and recovery in a disposable backend. Setting `use_lockfile = true` is only a configuration request.

## 6. Lab A — OpenTofu contracts and Terragrunt runner

Use trusted pinned binaries on an absolute PATH, a clean shell without TF_, TOFU_ or TG_ overrides and no cloud credentials. Review the scripts, HCL and modules before running from the repository root.

~~~bash
cd infrastructure-as-code/labs/chapter-058
bash run-preflight.sh
~~~

The full runner includes Labs B, C and D. It verifies formatting and versions, runs synthetic policy tests and checks a simulated prod plan. It changes each of the 34 inputs independently and requires rejection. Only the dev contract plan is applied. Four built-in resources record composition, state, dependencies and operations. A second plan must show no changes. The tfvars backend key is exercise metadata.

The runner also renders the four example S3 keys. It injects synthetic subnet IDs into temporary render-only copies. The executable local units use actual upstream outputs. Temporary state and plans are removed when the runner exits normally.

## 7. Lab B — Policy and negative tests

From the lab directory, run only the Python fixture tests.

~~~bash
bash run-preflight.sh --policy-only
~~~

The safe manifest must pass with exactly four unique no-op contracts. The unsafe manifest with a safe plan and the replacement plan with a safe manifest must each return 1. Malformed JSON or incorrect invocation returns 2. Try removing the entire resource list or changing a backend key within the same environment. Both must be denied.

The fixture gate checks required declarations and an exact inventory. Its graph and locking flags are claims. The next exercise tests an actual graph. The native plan checks in `drill.py` are specific to the local resources and pinned engine.

## 8. Lab C — Dependency graph and partial failure

The runner assembles two local units for each of dev and staging using `sandbox/` templates. These shorter paths are separate from the S3 example. Run the full preflight to reproduce the following steps.

1. Read the environment metadata and render the network inputs. Confirm the parent owner and unit path. Review the single-resource create plan and apply it in the temporary network unit.
2. Read the network ID and its environment through `dependency.network.outputs.network_id` and `dependency.network.outputs.network_environment`. Confirm the database owner override. In the DOT graph, the database points to the network it requires. The network runs first.
3. Leave the readiness input false. The database plan must fail its precondition. Verify that the network state is unchanged and no database resource was created.
4. Set readiness to true in the temporary file. Replan the queue with one unit at a time. Require a network no-op and exactly one database create using that environment’s network ID. Apply only the saved database plan.
5. Require two no-op plans and compare the stored database inputs with the expected values. Verify four distinct state lineages across both environments.
6. Add a reverse ordering edge in a disposable copy. Terragrunt must reject the cycle before execution. Remove the edge before continuing.

### Lab D — Catch a valid ID from the wrong environment

A network ID can be valid in dev and still be wrong for staging. In the original exercise the database accepted any nonempty ID when readiness was true. With the staging dependency pointing to `../../dev/network`, OpenTofu proposed an in-place database update. The four state files still had distinct paths and lineages.

The updated network unit exports the environment recorded in its resource. The database compares this output with the environment inherited from its parent. Each unit also checks that its relative path agrees with its environment. The sandbox accepts only dev and staging.

| Temporary change | Expected plan result | Recovery check |
|---|---|---|
| Point the staging database at the dev network | The rendered ID matches dev, then the database precondition rejects the plan | Restore `../network` and require a staging database no-op |
| Set staging’s `environment.hcl` to dev | The network precondition rejects the mismatch with `staging/network` | Restore the metadata and require a staging network no-op |

The runner applies neither fault. It compares the bytes of all four state files before and after the exercise. In production, verify account, region, workspace and resource ownership independently. Two networks can share the same environment label.

**Promotion exercise.** Extend the dependency design to identity, cluster and application units. For each edge record its producer, output type, consumer, independent readiness probe and failure owner. Promote the same reviewed module revision with fresh target-specific plans. Never reuse a dev plan in prod. Require a signed decision, verified account and region, remote lock evidence, restore drill, DB connectivity and SLO checks.

## 9. Production SRE/DBRE incidents

| Incident | Signal | Investigation | Safe containment |
|---|---|---|---|
| Backend key collision | unexpected shared state | computed key, account/region | freeze all writers; isolate state |
| Concurrent unit applies | lock contention | CI jobs, graph, concurrency | stop overlapping writers |
| Wrong network dependency | valid ID from another environment | compare rendered dependency path, producer output and expected account | stop, correct the path and review fresh plans |
| Dependency cycle | graph resolution error | `dependency` edges | split ownership or contract |
| Upstream output missing | evaluation fails | state, output contract | repair upstream; no prod mocks |
| Wrong include precedence | wrong tags/region | effective config | stop and fix hierarchy |
| Mutable module source | unexpected replacement | Git SHA/module cache | pin reviewed revision |
| Partial graph apply | network changed, DB failed | per-unit plans and logs | contain, reconcile, resume safely |
| Database replacement | destructive plan | DB lifecycle, provider schema | deny, involve DBRE |
| Connection storm after rollout | DB pool saturation | pod counts × pool size | throttle, backpressure |
| KMS/secret access failure | 403 or connection failure | workload identity, key policy | restore least-privilege access |
| Remote state outage | lock/backend errors | storage and audit | fail closed; use DR runbook |
| Secret in logs/state | security alert | CI outputs, backend access | revoke/rotate, preserve evidence |
| Prod region mismatch | wrong resource target | account/region config | stop, validate identity |
| Rollback divergence | drift after partial apply | state lineage and real IDs | forward repair/isolated restore |

## 10. Troubleshooting

From the lab directory, isolate formatting and policy failures first.

~~~bash
bash examples/readonly-diagnostics.sh.example
python3 -m unittest -v test_terragrunt_gate.py
~~~

The diagnostics script avoids initialization. In a reviewed disposable unit use `terragrunt render --json` to inspect composed inputs. From its environment directory use `terragrunt dag graph` to inspect edges. Configuration evaluation can run commands or fetch dependency outputs. Initialization can write files even with backend initialization disabled. Treat rendered values, generated files, saved plans and state as sensitive. Never publish raw logs containing credentials.

## 11. Production runbooks

**R1 — Change preflight:** verify repo SHA, module pins, executor versions, account/region, backend uniqueness, lock owner, encrypted backup, DBRE/Security approvals and change ticket.

**R2 — Dependency graph failure:** identify cycle or missing output, freeze downstream applies, repair upstream contract and re-plan.

**R3 — Backend collision:** stop writers, capture audit/lineage/serial, determine authoritative state, migrate only under approved isolated procedure.

**R4 — Partial graph apply:** capture completed units, compare real resources, do not blindly rerun every unit, reconcile before resume.

**R5 — Database incident:** block unapproved replacement, validate PITR/snapshots, control retry storms, restore under DBRE leadership.

**R6 — Security event:** revoke exposed identities, audit generated files/state/CI, rotate secrets and enforce scoped OIDC.

**R7 — State/region DR:** recover versioned encrypted state to isolated backend, verify lineage and actual IDs, approve controlled failover.

**R8 — Post-change:** verify SLO, drift, DB connections, backup success, FinOps, ownership and incident notes.

## 12. 100-point acceptance

| Domain | Points |
|---|---:|
| DRY architecture, includes and config boundaries | 20 |
| Unique state keys, backend locks and security | 20 |
| Dependency graph, ordering and safe concurrency | 20 |
| Pinned modules and multi-environment promotion | 15 |
| Automated policy, negative tests and CI evidence | 10 |
| SRE/DBRE incidents, restore and runbooks | 15 |
| **Total** | **100** |

Pass **>=85/100** with zero critical findings. Critical failures: backend collisions, concurrent writers, unapproved database deletion, secret exposure, untested restore or prod apply with mock dependencies. Authoring and publication are not live operational acceptance.

## 13. Exit criteria and next chapter

Provide reviewed effective configurations, pinned versions, dependency graph, isolated backend mapping, CI test output, negative tests, restore drill, DBRE/Security approvals and a signed promotion plan.

### Official references

- [Shared configuration and exposed includes](https://docs.terragrunt.com/features/units/includes/)
- [Path and configuration functions](https://docs.terragrunt.com/reference/hcl/functions/)
- [Input encoding and precedence](https://docs.terragrunt.com/reference/hcl/attributes/inputs/)
- [Output dependencies](https://docs.terragrunt.com/reference/hcl/blocks/dependency/) and [ordering-only dependencies](https://docs.terragrunt.com/reference/hcl/blocks/dependencies/)
- [Remote state generation](https://docs.terragrunt.com/reference/hcl/blocks/remote_state/) and [OpenTofu 1.11 S3 backend](https://opentofu.org/docs/v1.11/language/settings/backends/s3/)
- [Run queue](https://docs.terragrunt.com/features/stacks/run-queue/), [run options](https://docs.terragrunt.com/reference/cli/commands/run/) and [configuration rendering](https://docs.terragrunt.com/reference/cli/commands/render/)

> **Operational check.** The plural dependencies block expresses ordering. Use dependency when consuming output values. [ordering-only dependencies](https://docs.terragrunt.com/reference/hcl/blocks/dependencies/).

[← 057](057-opentofu-state-providers-modules-advanced-terraform-compatibility.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 058](../labs/chapter-058/) · [059 →](059-terragrunt-dependency-graphs-remote-state-cicd-enterprise-orchestration.md)
