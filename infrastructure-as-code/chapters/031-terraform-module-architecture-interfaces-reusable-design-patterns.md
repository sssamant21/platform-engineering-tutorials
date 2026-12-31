# Chapter 031 — Terraform Module Architecture, Interfaces and Reusable Design Patterns

[← 030](030-terraform-state-remote-backend-production-operations-capstone.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 031](../labs/chapter-031/) · [032 →](032-terraform-module-inputs-outputs-validation-contract-testing.md)

**Part 07 — Reusable Modules · Chapter 031/120**  
**Audience:** Platform Engineers, SREs, DBREs · **Prerequisites:** Chapters 001–030  
**Lab:** local `terraform_data` resources only; no cloud account or cost.

**Status:** [See course evidence](../STATUS.md).

## 1. Outcomes and architectural principles

Build, consume, test and maintain reusable Terraform modules with explicit interfaces, typed contracts, version constraints, secure provider boundaries, deterministic composition, environment isolation and operational ownership. Understand module sources, `required_providers`, root versus child configuration, output sensitivity, dependency edges, lifecycle implications and versioning strategy.

A **root module** is the directory where Terraform runs. A **child module** is called through a `module` block. Every directory with Terraform configuration is a module. Modules organize and reuse resource definitions; they do **not** independently create state files, deployment boundaries, provider credentials or access controls. All child modules called from one root normally share that root's state and execution lifecycle.

### Reference architecture

The root passes `module.network.contract` to the database child and `module.database.contract` to the application child. The root resource `terraform_data.audit` consumes the application ID. These references establish the dependency chain. There is no audit child module.

Design modules around **cohesive operational ownership**, not one module per resource. A network module can own a network contract; a database module can own storage, encryption and backup configuration; an application module consumes database connectivity as a contract. Do not force all changes into a monolithic module or create circular dependencies.

## 2. Interface design and contracts

A child module should expose the smallest useful interface:
- **Inputs:** documented variables with type, validation, nullability, safe defaults and clear units.
- **Outputs:** stable names and meaningful types; mark confidential outputs `sensitive = true` but remember state still contains sensitive values.
- **Providers:** declare `required_providers` in every module that uses provider resources. Configure credentials and provider aliases at the root, pass aliases explicitly through `providers = { ... }` when needed.
- **Dependencies:** use references to outputs for implicit ordering; reserve `depends_on` for hidden dependencies not represented by values.
- **Lifecycle:** avoid accidental replacement and propagate contract changes deliberately; version breaking interfaces.
- **State:** choose root/state boundaries based on ownership, blast radius, security and deployment cadence, not only folder structure.

In this lab the output value determines its type. Object conversion can discard extra attributes. A non-null object can still contain null fields, so validate individual IDs and controls. Values such as generated IDs can remain unknown during planning and defer checks until apply. Passing the environment directly from the validated variable lets callers compare environments earlier.

The lab demonstrates typed `object` contracts passed between network, database and application. It uses `terraform_data` so that the complete composition can be exercised offline. **Terraform variable type constraints do not constitute a complete runtime security or compliance policy.**

## 3. Reusable module layout

Trace the contract through the root. The database consumes the network output, the application consumes the database output, and the root audit record reads the application ID. All four addresses share one state in this exercise. Moving a child into a separate root changes the state and release boundary, so plan an ownership transfer before removing its old binding.

~~~text
labs/chapter-031/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  modules/network/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/database/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/application/{versions.tf,variables.tf,main.tf,outputs.tf}
  module-policy.json
  sample-modules-safe.json
  sample-modules-unsafe.json
  sample-plan-safe.json
  sample-plan-destructive.json
  module_policy.py
  test_module_policy.py
  run-preflight.sh
  .gitignore
~~~

## 4. Root module versus child module

~~~hcl
module "network" {
  source      = "./modules/network"
  environment = var.environment
  cidr        = var.network_cidr
  owner       = var.owner
}

module "database" {
  source             = "./modules/database"
  environment        = var.environment
  network            = module.network.contract
  replicas           = var.database_replicas
  backup_enabled     = var.backup_enabled
  encryption_enabled = var.encryption_enabled
}

module "application" {
  source      = "./modules/application"
  environment = var.environment
  database    = module.database.contract
  owner       = var.owner
}

resource "terraform_data" "audit" {
  input = {
    change_ticket  = var.change_ticket
    environment    = var.environment
    application_id = module.application.contract.id
  }
}
~~~

Local paths use the checked-out revision. For registry modules select an exact reviewed `version` in the root. For Git sources use a full reviewed commit in `?ref=` and omit the registry version argument. Branches and tags can move. Verify publisher and source independently. Rerun init after a source change and review the resulting plan.

## 5. Lab A — Initialize, validate and inspect composition

Run the following Bash blocks in order from the repository root in one fresh session without Terraform environment overrides. Use encrypted local storage. Keep each root separate from the outset. The lab uses only the built-in terraform_data resource.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-031"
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
  [[ $(terraform workspace show) == default ]]
done
cd "$work/dev"
terraform plan -input=false -var-file=inputs.tfvars -out=chapter031.tfplan
terraform show chapter031.tfplan
~~~

Review the dev plan. Continue only for exactly four local creations matching the addresses below. Keep plan files and state private.

~~~bash
printf '%s\n' module.application.terraform_data.application module.database.terraform_data.database \
  module.network.terraform_data.network terraform_data.audit > "$work/expected"
terraform apply chapter031.tfplan
terraform state list | LC_ALL=C sort | diff - "$work/expected"
terraform output
terraform plan -input=false -var-file=inputs.tfvars -detailed-exitcode
~~~

The second plan must exit 0. Exit 1 indicates an error and 2 indicates changes. Both stop the shell. Compare the network ID with the database network_id and the database ID with the application database_id.

## 6. Lab B — Production guardrails and negative scenarios

The isolated prod directory uses simulated values. Plan only. Confirm failures by diagnostic so a missing module cannot count as a successful guardrail test.

~~~bash
expect_rejection() {
  local expected=$1 override=$2
  if terraform plan -input=false -no-color -var-file=inputs.tfvars -var="$override" > rejection.log 2>&1; then
    echo "Unexpected plan success" >&2
    return 1
  else
    [[ $? == 1 ]] || return 1
  fi
  grep -Fq "$expected" rejection.log
}
expect_rejection 'database_replicas must be positive integer' database_replicas=0
(
  cd "$work/prod"
  terraform plan -input=false -var-file=inputs.tfvars
  for override in database_replicas=2 backup_enabled=false encryption_enabled=false; do
    expect_rejection 'production requires at least 3 replicas' "$override"
  done
)
~~~

In separate disposable copies, rename an output without updating its caller, introduce a dependency cycle and pass a different environment to the database. Expect interface or cycle errors during initialization or validation, and an environment precondition failure when values become known. Record the failing stage and owner, restore the compatible code and require a fresh clean plan.

## 7. Lab C — Automated module and plan policy

~~~bash
bash "$lab/run-preflight.sh" --policy-only
~~~

The wrapper tests safe fixtures, then demands separate denials for the unsafe manifest and destructive plan. The Python gate returns 0 for pass, 1 for denial and 2 for usage or unreadable or malformed JSON. Run full preflight without the flag in a clean checkout for additional CLI checks. A missing CLI fails full preflight.

The manifest lists child variable names and fields of each single contract output. Its depends_on lists describe data flow inferred from references in this lab. The checker accepts only the expected local paths, a limited HTTPS Git commit syntax or a three-part public registry address with an exact numeric release. This checks syntax only.

The synthetic update fixture intentionally differs from the initial creation plan. It allows only a database update and three no-ops. It rejects full Terraform JSON and extra fields. The tests compare source declarations with fixture names using simple text patterns. They cannot establish HCL semantics, actual plan values, module provenance or runtime health. Never authorize a live apply from this result.

## 8. Module design patterns

| Pattern | Use | Tradeoff |
|---|---|---|
| Composition root | central orchestration, separate child ownership | shared state blast radius |
| Thin wrapper | consistent enterprise defaults around upstream module | version coupling |
| Contract module | stable typed outputs consumed downstream | breaking schema changes |
| Environment root | separate prod/dev state and identity | repeated orchestration |
| Platform building block | standardized DB/network/app provisioning | requires release governance |
| Nested modules | coherent internal composition | complex debugging if excessive |
| Feature flag | optional capabilities via `count`/`for_each` | address migrations and compatibility |

Do not use modules as a substitute for account isolation. Avoid excessive `depends_on` at module level, which can unnecessarily defer reads and obscure plan reasoning. Avoid leaking credentials or raw database passwords through outputs.

## 9. Provider configuration and supply-chain controls

The root selects compatible provider versions and commits the generated provider lock file. The lock file does not pin remote modules. The built-in resources here need no external provider installation. Reusable modules declare their provider source and minimum compatible version. Default configurations can be inherited. Aliases require explicit mapping. To supply a root alias as a child default, map `providers = { aws = aws.west }`. If the child itself references `aws.replica`, declare that alias in its required_providers configuration_aliases and map it explicitly. Include all configurations the child needs when overriding inheritance. Review module source code and third-party dependencies, pin releases, verify provenance, and use workload identity rather than static credentials.

## 10. Testing strategy

1. **Static:** `terraform fmt -check`, `terraform init -backend=false`, `terraform validate`.
2. **Contract:** variable and output types, module interface compatibility, version upgrade tests.
3. **Policy:** architecture manifest and plan actions; negative cases required.
4. **Integration:** apply in isolated disposable state and verify outputs/state addresses.
5. **Production acceptance:** provider IAM, backup, encryption, service health, SLO, cost and ownership checks.
6. **Upgrade:** compare old/new module versions, `moved` blocks and planned replacements before promotion.

## 11. SRE/DBRE production scenarios

**RDS/Aurora/PostgreSQL:** network and DB modules must agree on subnet/identity/backup/encryption contracts; test failover, PITR, connection health and deletion protection separately from Terraform.  
**Elasticsearch/OpenSearch:** expose domain endpoints and capacity contracts, but verify shard health, snapshots and query SLO before accepting module upgrades.  
**EKS/AKS:** isolate cluster lifecycle from application release cadence; module outputs should expose only necessary cluster IDs and endpoints, not secrets.  
**Redis:** validate failover, persistence and client reconnection on topology changes.  
**Kafka/MSK:** preserve broker/partition and networking dependencies, monitor ISR and lag.  
**Snowflake:** use scoped roles for warehouse/grant modules; validate privilege drift and spend.  
**MongoDB:** test replica set health and backup/restore independently of infrastructure module output success.

## 12. Troubleshooting matrix

| Symptom | Likely cause | Response |
|---|---|---|
| Unsupported argument | changed child input contract | compare module version/interface |
| Unsupported attribute | missing/renamed output | restore contract or migrate consumer |
| Module not installed | source changed | run init, verify source/ref |
| Provider alias missing | incomplete providers map | configure alias at root and pass explicitly |
| Cycle detected | circular dependencies | redesign contract edges |
| Unknown values in plan | deferred provider/resource values | review plan-time assumptions |
| Unexpected replacement | address or immutable argument change | stop, use moved blocks when appropriate |
| Cross-environment drift | shared backend or identity | freeze and verify state isolation |
| Sensitive output leak | output/logging policy failure | contain, rotate, audit |
| Tests pass but service fails | infrastructure != workload health | run SRE/DBRE health checks |

## 13. Production runbooks

**Publish a module:** designate owner → document interface → review provider and module dependencies → test safe and negative cases → tag immutable release → publish changelog → promote through isolated environments → monitor.

**Upgrade a consumer:** pin target version → read migration notes → run init/validate/plan → inspect state address moves and replacements → get DBRE approval for stateful resources → apply under lock → verify real objects, data and SLO → record evidence.

**Breaking contract incident:** freeze pipeline → identify old/new module versions and affected roots → preserve state snapshot → restore compatible module version or use reviewed migration → fresh plan → validate workloads.

**Provider authentication failure:** verify caller, alias mapping and least-privilege roles; never inject credentials into module source or output.

**Rollback:** revert Git to last approved module version, reinitialize, plan and review; reverting code does not automatically reverse state mutations or restore deleted data.

## 14. Acceptance rubric (100 points)

| Area | Points |
|---|---:|
| Architecture and module boundaries | 20 |
| Typed inputs, outputs and validation | 20 |
| Composition and dependency graph | 15 |
| Automated tests and negative cases | 20 |
| Security, provider and version governance | 10 |
| SRE/DBRE runbooks and acceptance evidence | 15 |

Pass >=85 and zero critical failures. Critical: production destructive plan without approval, credential leakage, cross-environment state sharing, unsafe DB replacement, duplicate resource ownership or unverified recovery claim.

## 15. Cleanup and knowledge check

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

Dispose of both temporary roots, plans and logs under your storage policy. The prod exercise never applies resources.

Questions: How do modules differ from states? Why use typed object contracts? What makes an output stable? When does a provider alias need explicit passing? How does a module upgrade affect resource addresses? Why are module version tags and a lockfile different? How do you detect breaking interface changes? What is a safe DBRE module upgrade? What must be verified beyond Terraform apply? Why is a Git revert not a database restore?

> **Operational check.** The provider lock file does not lock remote module releases. Control module versions separately. [Dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock).

## Official references

- [Composition](https://developer.hashicorp.com/terraform/language/modules/develop/composition)
- [Provider inheritance](https://developer.hashicorp.com/terraform/language/modules/develop/providers)
- [Module sources](https://developer.hashicorp.com/terraform/language/modules/configuration)
- [Dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Type conversion](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [Input variables](https://developer.hashicorp.com/terraform/language/values/variables)
- [Built-in resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Plan options](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Sensitive values](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)

[← 030](030-terraform-state-remote-backend-production-operations-capstone.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 031](../labs/chapter-031/) · [032 →](032-terraform-module-inputs-outputs-validation-contract-testing.md)
