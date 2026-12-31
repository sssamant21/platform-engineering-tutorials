# Chapter 033 — Terraform Module Versioning, Registries and Dependency Management

[← 032](032-terraform-module-inputs-outputs-validation-contract-testing.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 033](../labs/chapter-033/) · [034 →](034-terraform-module-testing-mock-providers-ci-quality-gates.md)

**Part 07 — Reusable Modules · Chapter 033/120**  
**Audience:** Platform Engineering, SRE, DBRE, Security · **Prerequisites:** Chapters 001–032  
**Execution:** Offline Terraform >=1.5, Python >=3.9; no cloud credentials required. Publication does not imply tests or live production drills have run.

## 1. Mission and learning outcomes

Operate reusable Terraform modules as governed software artifacts: design semantic versions, publish to public/private registries, pin Git module sources, resolve dependency constraints, assess supply-chain provenance, promote releases safely and recover from incompatible upgrades. Produce a repeatable SRE/DBRE acceptance workflow that distinguishes **module source versions**, **provider plugin versions**, **Terraform CLI versions** and **state schema compatibility**.

## 2. Enterprise reference architecture

~~~text
Source repository -> PR review + code owners + security scanning
                -> contract tests + integration tests + change log
                -> protected release tag + reviewed commit + signed provenance
                -> private module registry or approved Git source
                -> version catalog + policy + promotion manifest
                -> environment root (dev -> staging -> prod)
                -> init / validate / plan / approval / apply
                -> DBRE workload checks + rollback evidence
~~~

A registry is a distribution and discovery mechanism, not a replacement for repository review or provenance checks. Terraform **registry module version** is configured with `version`; a Git module is pinned through a source URL `?ref=` (prefer a reviewed full commit SHA for immutability). Local module sources are suitable for this offline lab but are not evidence of a published registry release.

## 3. Versioning semantics and breaking changes

Read the two consumer examples differently. For Git, `//network` selects the package subdirectory and `?ref=` selects the revision. Do not combine a raw commit ID with a shallow `depth` setting. For the registry example, review the module version in the call separately from the provider selections recorded by Terraform.

For a stable public interface from 1.0.0 onward, use SemVer `MAJOR.MINOR.PATCH`: patch for compatible fixes, minor for backward-compatible features, major for breaking interface or behavior changes. A technically additive change may still require major-version treatment if it changes defaults, causes resource replacement, alters IAM or creates unacceptable operational impact.

| Change | Typical classification | Required acceptance |
|---|---|---|
| Documentation/test-only fix | patch | static and unit tests |
| Optional input with safe default | minor | contract regression and plan |
| Additional non-sensitive output | minor | consumer contract tests |
| Rename/remove required input | major | coordinated consumer migration |
| Rename/remove output | major | downstream compatibility tests |
| Resource address move | depends on compatibility | `moved` block and no-replace plan |
| Database engine or subnet change | operationally breaking | DBRE review, backup, failover |
| Tighten validation | potentially breaking | inventory all caller values |
| Provider major upgrade | potentially breaking | plugin compatibility, state and plan review |

Version 0.y.z denotes initial development. Do not assume compatibility there. SemVer permits prerelease and build identifiers. The fixture deliberately accepts only stable numeric triples.

Never equate `terraform init -upgrade` with a safe production deployment. It can update provider selections and module packages within configured constraints; always inspect dependency changes and a fresh plan.

## 4. Module source and registry fundamentals

### Public Terraform Registry

~~~hcl
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "5.0.0"
}
~~~

Illustrative only; review actual available versions and source before use. Registry addresses include namespace/name/provider. The `version` argument applies to registry-sourced modules, not local or generic Git modules.

### Private registry

~~~hcl
module "database" {
  source  = "app.terraform.io/example-org/database/aws"
  version = "2.4.1"
}
~~~

Illustrative: requires a configured registry, authentication and an existing module release. Authenticate module downloads with credentials accepted by the registry host. Configure cloud provider authentication separately; never commit tokens.

### Pinned Git source

~~~hcl
module "network" {
  source = "git::https://github.com/example/platform-modules.git//modules/network?ref=0123456789abcdef0123456789abcdef01234567"
}
~~~

The `//` selects a subdirectory; the query pins a full SHA. Review repository and commit provenance. Branches and tags can move. Do not combine a raw commit ID with a shallow clone depth parameter. For this Git example, the release version in the catalog is descriptive metadata. Only the ref selects the checkout.

### Local development source

~~~hcl
module "network" {
  source = "./modules/network"
}
~~~

The local source example shows only the source argument. Supply environment, cidr and owner as shown in the root main.tf. The lab uses local modules and a separate version catalog fixture to simulate the registry/release gate. This deliberately avoids network calls.

## 5. Dependency resolution and lockfile boundaries

`required_version` constrains the Terraform CLI; `required_providers` constrains provider plugin versions. Root provider selection is recorded in `.terraform.lock.hcl`; **that lockfile does not lock child module source versions**. Module version selections must be constrained and governed explicitly in the root configuration and release manifest.

For each provider source address, Terraform must find one version satisfying the root and all child requirements. For example, a root constraint `~> 5.40.0` allows 5.40.x and conflicts with a child minimum of 5.41.0. A broader `~> 5.40` allows 5.41.0 and excludes 6.0.0. Review compatibility before changing the constraint. Aliases select configurations of the same provider version.

A fresh installation can resolve a newer matching registry module even with an unchanged provider lock file. Inventory nested modules as well as direct dependencies. In an initialized directory, use `init -upgrade` only during a deliberate upgrade review. Compare the old and new versions, lock file and plan. The local lab has no installable provider plugins and may generate no provider lock file.

 A reusable child module usually specifies a compatible minimum provider version rather than forcing a single patch release. Root applications should pin versions more tightly and commit their provider lockfile. Run `terraform providers` to inspect requirements. Review lockfile hash changes as supply-chain changes.

## 6. Release governance and promotion

A production release requires code owner approval, contract tests, plan comparison, SBOM/provenance where available, policy checks, changelog, rollback path, environment-by-environment promotion and runtime SLO verification. Use separate state/identity per environment. Prefer an immutable catalog of approved releases; never auto-promote a new major version into production without DBRE sign-off.

Chapter 032 consumers still receive schema version 1, including network and application owner fields. The optional labels and settings inputs remain available. Module release numbers, the contract schema number and provider state schema revisions evolve independently. Confirm provider downgrade support before rollback.

The offline lab includes the following components.

- `modules/network`, `modules/database`, `modules/application` with typed output contracts.
- Dev/prod root variables and `terraform_data` resources only.
- A release manifest, version policy, safe and unsafe fixtures, plan fixtures, Python gate and unit tests.
- An illustrative private registry consumer and Git pinning reference (not executable without external services).

## 7. Lab A — Run the offline composition

Run the following Bash blocks in order from the repository root in one fresh session without Terraform environment overrides. Use encrypted local storage. Keep each root separate from the outset. The lab uses only the built-in terraform_data resource.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-033"
work=$(mktemp -d)
terraform version
for stage in dev prod; do
  mkdir "$work/$stage"
  cd "$work/$stage"
  cp "$lab"/{versions,variables,main,outputs}.tf .
  cp "$lab/environments/$stage.tfvars" inputs.tfvars
  mkdir modules
  for child in network database application; do
    mkdir "modules/$child"
    cp "$lab/modules/$child"/{versions,variables,main,outputs}.tf "modules/$child/"
  done
  terraform fmt -check -recursive
  terraform init -input=false
  terraform validate
  terraform providers
  [[ $(terraform workspace show) == default ]]
done
cd "$work/dev"
terraform plan -input=false -var-file=inputs.tfvars -out=chapter033.tfplan
terraform show chapter033.tfplan
~~~

Review the dev plan. Continue only for exactly four local creations matching the addresses below. Keep plan files and state private.

~~~bash
printf '%s\n' module.application.terraform_data.application module.database.terraform_data.database \
  module.network.terraform_data.network terraform_data.audit > "$work/expected"
terraform apply chapter033.tfplan
terraform state list | LC_ALL=C sort | diff - "$work/expected"
terraform output
terraform plan -input=false -var-file=inputs.tfvars -detailed-exitcode
~~~

The second plan must exit 0. Exit 1 indicates an error and 2 indicates changes. Both stop the shell. Compare the network ID with the database network_id and the database ID with the application database_id.

## 8. Lab B — Version policy and negative release tests

~~~bash
(cd "$work/prod" && terraform plan -input=false -var-file=inputs.tfvars)
bash "$lab/run-preflight.sh" --policy-only
~~~

Keep prod plan-only. Expect a safe pass and two independent denials for the unsafe manifest and destructive plan, followed by unit tests. Full preflight without the flag also checks formatting without rewriting files, initializes without backend access and validates the configuration. Run it in a clean checkout. Missing tools fail full preflight.

The synthetic promotion checks the three child releases against the separate version-policy.json catalog. It compares exact version, source, major, owner, environment identity and state namespace. It also checks the declared dependency chain, evidence flags and database safeguards. The plan fixture represents one database update with three no-ops. The checker rejects other actions and full Terraform plan JSON. It supports a restricted subset of registry and HTTPS Git addresses. The local Terraform code never downloads the example releases.

Policy and fixtures share a repository. For production, protect catalog changes through independent review. Verify the resolved artifact and provenance, caller and backend, then bind test results and approvals to the exact artifact, configuration revision and saved plan. Boolean flags and identity names cannot establish those facts.

## 9. Lab C — Upgrade and rollback simulation

Run these tests against in-memory copies. Keep the baseline catalog unchanged.

~~~bash
(
  cd "$lab"
  python3 -m unittest -v \
    test_release_gate.ReleaseGateTests.test_minor_promotion \
    test_release_gate.ReleaseGateTests.test_self_approval \
    test_release_gate.ReleaseGateTests.test_unknown_patch \
    test_release_gate.ReleaseGateTests.test_unpinned_branch \
    test_release_gate.ReleaseGateTests.test_changed_revision
)
~~~

1. The database may move from 2.3.1 to cataloged 2.4.1 with all declared attestations. Removing any one must deny the upgrade.
2. Changing both the proposed version and its claimed major to 3 must fail. An uncataloged patch, a moving branch and a different full Git revision must also fail.
3. In a disposable copy, rename the database contract output without updating its caller. Reinitialize and validate. Confirm the missing attribute diagnostic. Restore the interface and require a fresh clean plan against the unchanged dev baseline.
4. Before a real promotion, verify backups and DBRE approval. Preserve state versions and audit evidence. If the upgrade fails, freeze writers and compare the actual objects with state before reverting code or choosing a forward migration. A Git revert cannot restore data.

## 10. Registry publication workflow

**Private registry:** choose approved VCS repository, enforce naming/version tagging rules for the provider's registry implementation, connect registry service, publish immutable release, grant consumer access, validate registry metadata and download, record provenance. Registry naming and tag semantics vary by platform; follow the selected registry's current documentation.

**Public registry** — Use a public GitHub repository named `terraform-<PROVIDER>-<NAME>`, follow the standard module structure, review documentation and licensing, and tag a semantic release. Test the published version in an isolated consumer. Public release does not imply enterprise security approval.

**Git-only distribution:** pin reviewed commit SHAs; document source subdirectory, provenance and migration. A Git URL with `ref=v1.2.3` depends on tag governance and immutability controls.

## 11. SRE/DBRE production scenarios

| System | Module upgrade risk | Acceptance outside Terraform |
|---|---|---|
| PostgreSQL / Aurora / RDS | engine, storage, parameter or subnet replacement | PITR/WAL, replicas, backup and query health |
| Elasticsearch / OpenSearch | domain recreation, node changes | snapshots, shard health, latency |
| EKS / AKS | cluster or node group replacement | workload readiness, PDBs, storage |
| Redis | failover, endpoint or persistence changes | replication, RDB/AOF, client reconnect |
| Kafka / MSK | broker or networking changes | ISR, lag, availability |
| Snowflake | grants, integrations, warehouse config | privilege audit, queries, cost |
| MongoDB | topology or security changes | quorum, backups, application health |

## 12. Troubleshooting

| Symptom | Likely cause | Safe response |
|---|---|---|
| Failed to download module | registry/network/auth | verify source, token scope, outage |
| Module version not found | tag or registry metadata | check immutable release catalog |
| Invalid module version constraint | incompatible SemVer range | inspect declared versions |
| Unsupported argument | breaking input change | pin old version or migrate caller |
| Unsupported attribute | output contract changed | restore compatible contract |
| Provider constraint conflict | child/root requirements incompatible | inspect `terraform providers` |
| Unexpected replacement | internal address/immutable argument | use moved blocks for address changes only and review immutable changes separately |
| Drift after rollback | state differs from reverted HCL | fresh plan and reconcile |
| Suspicious source change | tag moved or supply-chain compromise | freeze, compare SHA, incident response |
| Apply succeeds but DB fails | infrastructure != data availability | invoke DBRE recovery and health checks |

## 13. Production runbooks

**Publish:** owner review → release notes and compatibility matrix → automated tests → source/provenance verification → immutable version → registry publication → isolated consumer test → promotion.

**Upgrade:** inventory roots and stateful dependencies → pin target release → compare manifests/provider locks → static and negative tests → fresh plan → approve replacements explicitly → backup → apply with lock → verify real services and SLO → audit.

**Compromised module:** freeze pipeline → revoke registry credentials → identify affected versions/consumers → pin trusted commit → inspect state and IAM → rotate secrets → incident RCA.

**Failed upgrade:** stop concurrent applies → preserve state/version evidence → restore compatible module version or reviewed migration → fresh plan → DBRE validation. Never force state push or assume Git revert restores data.

## 14. Acceptance rubric (100 points)

| Area | Points |
|---|---:|
| Versioning and compatibility model | 20 |
| Registry and source pinning controls | 20 |
| Dependency/provider governance | 15 |
| Automated positive/negative tests | 20 |
| Upgrade, rollback and incident runbooks | 15 |
| SRE/DBRE production evidence | 10 |

Pass >=85 with zero critical failures. Critical: unpinned production module, unsigned/unreviewed artifact where required, credentials in source, unapproved destructive plan, cross-environment state reuse, missing DB backup or a false recovery claim.

## 15. Cleanup and review questions

Confirm the original dev workspace and inventory before cleanup.

~~~bash
cd "$work/dev"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - "$work/expected"
terraform plan -destroy -input=false -var-file=inputs.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Only after confirming exactly four expected local deletions, run the following.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of all temporary roots, plans and logs under your storage policy. The prod exercise never applies resources.

Questions: Why does the provider lockfile not pin modules? What does `version` apply to? Why is `?ref=main` unsafe? How do registry and Git source differ? Which changes are breaking? What does `init -upgrade` do? Why do module tags need governance? How do you prove provenance? What are DBRE upgrade gates? Why is Git rollback not state/data rollback?

> **Operational check.** Initialization with the upgrade option can change dependency selections within the allowed constraints. Review the diff. [Initialization](https://developer.hashicorp.com/terraform/cli/commands/init).

## Official references

- [Module sources](https://developer.hashicorp.com/terraform/language/modules/configuration)
- [Dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Version constraints](https://developer.hashicorp.com/terraform/language/expressions/version-constraints)
- [Initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Provider inventory](https://developer.hashicorp.com/terraform/cli/commands/providers)
- [Provider requirements](https://developer.hashicorp.com/terraform/language/providers/requirements)
- [Public registry](https://developer.hashicorp.com/terraform/registry/modules/publish)
- [HCP private registry](https://developer.hashicorp.com/terraform/cloud-docs/registry/publish-modules)
- [Refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Semantic Versioning](https://semver.org/)

[← 032](032-terraform-module-inputs-outputs-validation-contract-testing.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 033](../labs/chapter-033/) · [034 →](034-terraform-module-testing-mock-providers-ci-quality-gates.md)
