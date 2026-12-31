# Chapter 007 — IaC Repository Structure, Environment Isolation and Workspace Standards

[← 006](006-iac-workstation-setup-cli-installation-toolchain-validation.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 007](../labs/chapter-007/) · [008 →](008-terraform-opentofu-version-management-provider-lockfiles-reproducible-toolchains.md)

**Part 02 — Development Environment and Tooling** | **Audience:** SRE, DBRE, DevOps and Platform Engineering | **Level:** Intermediate | **Lab cost:** $0

## Learning outcomes
Design a multi-team IaC repository; distinguish module sources, root modules, state and CLI workspaces; isolate dev/staging/prod credentials and state; implement naming and ownership conventions; validate stack inventories with executable policy tests; and recover safely from workspace or backend mistakes.

## 1. Architecture: repository, root module, state and workspace
A **repository** stores versioned infrastructure intent. A **reusable module** defines a parameterized collection of resources. A **root module/stack** is an independently initialized deployment unit. A **state backend** persists the mapping between resource addresses and managed infrastructure. A **Terraform CLI workspace** selects a state instance within a backend; it does not by itself isolate cloud accounts, credentials, RBAC or blast radius.

**Enterprise default:** separate production and nonproduction root modules, backend keys, identities and CI approval gates. Use CLI workspaces only when their operational constraints are explicitly understood. Production segregation should not depend solely on `terraform workspace select prod`.

### Reference architecture
```text
Git / Pull request / CODEOWNERS
  |
  +-- modules/ (versioned reusable contracts)
  |      network/     database/     kubernetes/
  |
  +-- live/
  |     aws/dev/network/       -> AWS dev role -> dev state
  |     aws/staging/eks/       -> AWS staging role -> staging state
  |     aws/prod/rds/          -> AWS prod DBRE role -> prod DB state
  |     azure/staging/aks/     -> Azure staging identity -> staging state
  |     azure/prod/platform/   -> Azure prod identity -> prod state
  |
  +-- policies/ and CI pipelines
         fmt -> validate -> test -> plan -> approval -> apply
                                     |
                           audit, SLO and drift checks
```
Keep each state small enough for safe ownership, review and recovery; split by environment, platform boundary and operational lifecycle, not arbitrarily by every individual resource.

## 2. Repository strategies
| Pattern | Strength | Limitation | Best use |
|---|---|---|---|
| Monorepo with live stacks and modules | Discoverable cross-team changes, shared CI | Access/ownership complexity | Small to medium platform |
| Separate modules and live repositories | Independent releases and permissions | Version coordination | Larger regulated teams |
| Repository per service | Team autonomy | Standards and duplication | Mature platform golden paths |
| Environment branches | Intuitive separation | Merge drift and promotion complexity | Only with explicit controls |
| Directories per environment | Visible stack boundaries requiring separate access controls | Some duplication | Recommended starting point |

Commit each root’s provider dependency lock file when generated. It records provider selections and checksums. Pin modules separately using a registry version or a reviewed Git commit. Both roots in Lab A read the same local module at the checked-out revision. A module edit can affect both, so review a plan for every consuming root.

## 3. Naming and metadata
Example convention: `<org>-<service>-<env>-<region>-<component>`. Define allowed lowercase characters, maximum lengths per provider, consistent environment names and ownership tags. Sample tags: `owner`, `service`, `environment`, `cost_center`, `managed_by`, `data_classification`. Avoid embedding secrets or sensitive customer data in names or tags.

Backend key example: `iac/aws/prod/rds.tfstate`. The path is a logical example, not a backend configuration. Production backend needs encryption, versioning, locking, restricted access, backup and restore tests. Do not commit state or plan artifacts.

## 4. Workspaces: when to use and avoid

The following commands illustrate workspace selection in an initialized disposable root. Skip this example when running the labs. Creating a workspace also selects it.
```bash
terraform workspace list
terraform workspace new dev
terraform workspace select dev
terraform workspace show
```
These commands select separate state namespaces **inside the same configured backend**. They do not switch IAM roles, provider accounts, variable files or production approval policies. A forgotten workspace selection can target the wrong state. Prefer separate root configurations/backends for production. If using workspaces, validate account/subscription identity and active workspace in the pipeline before any plan/apply.

## 5. Lab prerequisites
Terraform >=1.5 or compatible OpenTofu, Python 3.9+, Git. No cloud credentials required. Use the supplied files in `labs/chapter-007`. Start each lab at the repository root in a new shell with a fresh checkout and no state, backend overrides or forced workspace. Run commands individually. For OpenTofu replace the executable name with `tofu` and retain the HCL and resource addresses. The lab uses built-in `terraform_data` only.

## 6. Lab A — Reusable module and two independent root stacks
Directory structure:
```text
labs/chapter-007/
  modules/metadata/main.tf
  live/dev/main.tf
  live/staging/main.tf
  workspace-demo/main.tf
  .gitignore
  stacks.json
  validate_stacks.py
  test_validate_stacks.py
```
The reusable module accepts environment, owner and service and emits a local metadata object. Each root invokes the module with a distinct environment. Run from the repository root:
```bash
cd infrastructure-as-code/labs/chapter-007/live/dev
terraform init
terraform fmt -check -recursive ../../
terraform validate
terraform plan -out=dev.tfplan
terraform show -no-color dev.tfplan
```

Expect only one create for `module.metadata.terraform_data.metadata` with environment `dev`. Stop on any discrepancy. Applying a saved plan executes without another prompt. After review, run the following commands.

```bash
terraform apply dev.tfplan
terraform output -json
terraform plan -detailed-exitcode
```
Check the detailed status immediately with `echo $?` in Bash or `$LASTEXITCODE` in PowerShell. Expect 0 for no changes, 2 for proposed changes and 1 for an error. Here expect 0 and `metadata.value.environment` equal to `dev` in the JSON. Use only synthetic values because JSON output can reveal secrets. Continue in the same shell from `live/dev`.
```bash
cd ../staging
terraform init
terraform validate
terraform plan -out=staging.tfplan
terraform show -no-color staging.tfplan
```

Expect only one create for `module.metadata.terraform_data.metadata` with environment `staging`. Stop on any discrepancy. Applying a saved plan executes without another prompt. After review, run the following commands.

```bash
terraform apply staging.tfplan
terraform output -json
terraform plan -detailed-exitcode
```
Expect staging output and a second plan status of 0. Confirm two independent local state files in their respective root directories. **Do not share or copy state between the roots.** In each root check the path and `terraform workspace show` (expected `default`). Run `terraform destroy` and approve only the single expected metadata resource. Run `terraform state list` and confirm it is empty. Remove each saved plan after verification.

## 7. Lab B — Workspace behavior demonstration (separate disposable root)
Use only the supplied standalone directory. Stop if any initialization or selection fails, if an existing state appears or if the active workspace differs from the expected name.

```bash
cd infrastructure-as-code/labs/chapter-007/workspace-demo
terraform init
terraform validate
terraform workspace list
```

Start with only `default` selected. Create the first workspace.

```bash
terraform workspace new sandbox-a
terraform workspace show
```

Confirm `sandbox-a`. Run `terraform apply` interactively. Approve only one new `terraform_data.workspace_example` with workspace input `sandbox-a`. Confirm the address and output before switching.

```bash
terraform state list
terraform output workspace
terraform workspace new sandbox-b
terraform workspace show
```

Confirm `sandbox-b` before planning. A newly selected local workspace can have no state file yet. In that case [terraform state list](https://developer.hashicorp.com/terraform/cli/commands/state/list) can exit 1 with a missing-state diagnostic. Do not use a failed listing as evidence of isolation. In an established workspace, stop and investigate any missing state.

```bash
terraform plan -detailed-exitcode
```

Read the status immediately. Expect exit 2 and exactly one create with input `sandbox-b`. Stop on an error, an unexpected address or a proposed deletion. Both workspaces evaluate the same source, but the expression `terraform.workspace` supplies different values. Separate state means B has no binding for the object in A. No cloud identity was tested. Do not apply this plan.

```bash
terraform workspace select sandbox-a
terraform workspace show
terraform state list
terraform output workspace
```

Verify the original address and `sandbox-a` output. Run `terraform destroy` interactively and approve only that resource. Confirm `terraform state list` is empty. Return to default and verify it before removing the two empty workspaces.

```bash
terraform workspace select default
terraform workspace show
```

Only after confirming `default`, run the following. If deletion fails, inspect the selected workspace and remaining bindings. Never force deletion in this exercise.

```bash
terraform workspace delete sandbox-a
terraform workspace delete sandbox-b
terraform workspace list
```

Expect only `default` to remain.

## 8. Lab C — Inventory policy and automated tests

The fictional inventory is independent of the local Terraform roots. Its ID convention is `<cloud>-<environment>-<slug>` with a matching key `iac/<cloud>/<environment>/<slug>.tfstate`. For example, `aws-prod-rds` maps to `iac/aws/prod/rds.tfstate`. This lab requires unique IDs and keys, nonblank ownership and cost metadata, and explicit encryption, locking and versioning flags.

The example accepts network, kubernetes, database and rds service labels. Database and RDS entries must declare `data_bearing: true`. Mark other stacks true if changes could affect persistent application data. Production requires manual approval and the `service-owner` label. Data-bearing production stacks also require `dbre`.

```bash
cd infrastructure-as-code/labs/chapter-007
python3 validate_stacks.py stacks.json
python3 -m unittest -v test_validate_stacks.py
```

Expect PASS and all tests passing. On separate temporary copies, try a duplicate key, production auto-apply, a dev environment with a production ID, and an RDS stack without DBRE approval. Each validator run should exit 1 with a denial.

**Limits of this exercise.** The validator checks consistency within the file. An author can change multiple declarations together. In CI, independently verify the trusted stack catalog, effective backend storage location and workspace path, cloud principal, plan actions and authenticated approvals. Test access isolation in a controlled sandbox.

## 9. Lab D — Git review and policy ownership
1. Create a feature branch for a dev-only change.
2. Review `git status --short`, `git diff`, `git diff --cached` and the committed changes with `git diff main...HEAD` against the current base. Check for generated files and affected module consumers.
3. Run formatting, validation and inventory policy checks.
4. Open a PR with stack owner, environment, blast radius, plan summary and rollback.
5. Require platform approval for shared modules and DBRE approval for database changes.
6. Promote a pinned module version through dev, staging and production with independent plans.

## 10. Production SRE/DBRE scenarios
**RDS replacement risk:** An unpinned database module upgrade changes a property that forces replacement. Block the plan, obtain DBRE approval, validate backups/PITR and design migration or restore before any apply.

**EKS and AKS account mix-up:** A CLI workspace says `prod`, but provider credentials target staging. Confirm actual account/subscription, CI identity, backend key and tags; never infer cloud identity from workspace name.

**Elasticsearch disk hotfix:** Emergency storage throughput increase drifts from Git. Document incident ownership and performance evidence; reconcile desired code after stabilization without auto-reverting a live mitigation.

**Shared network state contention:** A single state manages many teams' networks and creates long locks. Split along ownership boundaries with supported state-move/import procedures, backups and approved migration—not manual JSON edits.

**Cross-region DR:** Separate region stacks and identities; validate state backup access, keys, RPO/RTO, database restore and DNS cutover. A replicated Git repo alone is not disaster recovery.

**Kubernetes dual ownership:** Terraform and Argo CD both manage a ConfigMap. Assign a single controller, stop reconciliation conflict and plan a safe handoff.

**FinOps orphaned resources:** Compare inventory and actual cloud resources; use owner tags, drift scans and retention review before deletion. Never destroy solely because a tag is missing.

## 11. Troubleshooting
| Symptom | Likely cause | Safe response |
|---|---|---|
| Module not found | Incorrect relative source path | Check `source` and directory layout |
| Wrong state selected | Wrong working directory/workspace/backend | Stop; inspect `pwd`, workspace and backend |
| Duplicate backend key | Two roots share state | Block deploy; plan controlled state separation |
| Unexpected replacement | Module upgrade/immutable attribute | Stop; assess data loss |
| Provider access denied | Wrong account or CI role | Validate identity and least privilege |
| Stale lock | Active job or abandoned lease | Coordinate before unlock |
| Different plan on second run | Drift or changed inputs | Inspect plan; do not auto-apply |
| Missing owner | Inventory violation | Assign accountable team before deploy |

## 12. Operational runbooks
**New stack onboarding:** allocate owner and service → choose environment/account → create isolated root and backend → assign short-lived CI role → register inventory/tags → validate policy → plan/approve → apply → verify SLO and audit.

**Wrong environment prevention:** verify cloud identity, backend key, root path, active workspace and commit SHA; enforce prod approval and protected runner; abort on mismatch.

**State migration.** Freeze writers, protect a versioned backup and map source and destination first. For a backend change, review `terraform init -migrate-state` and its workspace prompts. For address changes within a state, use reviewed `moved` blocks. A moved block alone cannot transfer ownership between independent states. For a stack split, coordinate removal and import with a tested recovery procedure. Reconcile both plans and verify a single owner per object before resuming writes.

**Incident recovery:** preserve sanitized logs and state versions → assess blast radius → block competing applies → repair or restore with owner approval → verify services and document RCA/COA.

## 13. Security, testing and acceptance
- [ ] Dev/staging roots initialize and validate independently
- [ ] Local module resolves and produces expected environment outputs
- [ ] Each root's second plan exits 0
- [ ] Workspace demonstration confirms separate states but shared configuration
- [ ] Inventory validator and unit tests pass
- [ ] Negative tests reject duplicate backend and unsafe prod auto-apply
- [ ] Cleanup destroys local lab resources and leaves no stateful resources
- [ ] No state, credentials or plan artifacts committed

## 14. Knowledge check
Why is a workspace not an account boundary? When split root modules? What is the risk of a shared state? Why pin module versions? Who approves DB replacement? How does a Git revert differ from a restore? How should two reconcilers' ownership conflict be resolved? Which metadata is essential for incident response?

### Official references

- [Terraform CLI workspaces](https://developer.hashicorp.com/terraform/cli/workspaces)
- [Workspace creation](https://developer.hashicorp.com/terraform/cli/commands/workspace/new)
- [Workspace deletion](https://developer.hashicorp.com/terraform/cli/commands/workspace/delete)
- [Module sources](https://developer.hashicorp.com/terraform/language/modules/configuration)
- [Provider lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Plan status](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Backend initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Module refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [OpenTofu workspaces](https://opentofu.org/docs/cli/workspaces/)
- [Git diff](https://git-scm.com/docs/git-diff)

> **Operational check.** Deleting a workspace with managed objects risks losing their state bindings. Inspect it before deletion. [Workspace deletion](https://developer.hashicorp.com/terraform/cli/commands/workspace/delete).

[← 006](006-iac-workstation-setup-cli-installation-toolchain-validation.md) · [Part 02](../README.md#part-02) · [Contents](../README.md) · [Lab 007](../labs/chapter-007/) · [008 →](008-terraform-opentofu-version-management-provider-lockfiles-reproducible-toolchains.md)
