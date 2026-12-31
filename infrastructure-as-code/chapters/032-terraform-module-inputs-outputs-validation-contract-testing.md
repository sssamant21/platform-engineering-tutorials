# Chapter 032 — Terraform Module Inputs, Outputs, Validation and Contract Testing

[← 031](031-terraform-module-architecture-interfaces-reusable-design-patterns.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 032](../labs/chapter-032/) · [033 →](033-terraform-module-versioning-registries-dependency-management.md)

**Part 07 — Reusable Modules · Chapter 032/120**  
**Audience:** SRE, DBRE, Platform Engineering · **Prerequisites:** Chapters 001–031  
**Lab:** local Terraform 1.5+ and Python 3.9+ with Terraform 1.6+ for native tests · **Publication status:** [See course evidence](../STATUS.md).

## 1. Learning objectives

Build a versionable, fail-closed Terraform module interface with typed inputs, optional object attributes, defaults, `nullable`, variable validation, sensitive values, preconditions, postconditions, stable outputs, automated contract tests and upgrade compatibility reviews. Detect incompatible changes before promoting network/database/application modules to production.

## 2. Architecture and responsibility boundaries

~~~text
Environment root (dev / staging / prod)
  |-- input contract + policy + change ticket
  |-- module.network: network contract
  |-- module.database: typed network input -> database contract
  |-- module.application: typed database input -> application contract
  |-- acceptance: static checks -> contract tests -> plan -> health
  |
  +-- separate backend, state, identity and approval per environment
~~~

A module is a reusable configuration unit, **not** an isolation boundary. Root modules own backend, provider authentication, environment selection and execution. Child modules own a documented interface and implementation. Use explicit outputs rather than reaching into internal resource addresses. Avoid returning secrets or oversized internal objects. An output marked `sensitive` is redacted in ordinary CLI output but may still be stored in state and revealed to authorized consumers.

## 3. Input contracts

Test the whole settings object separately from its individual fields. Here `nullable = false` and `default = {}` turn a null object into the default object. The optional monitoring flag then defaults to true. A caller who explicitly supplies false must still get false.

| Mechanism | Production intent | Pitfall |
|---|---|---|
| `type = object({...})` | required shape after type conversion | extra object attributes can be discarded during conversion |
| `optional(T, default)` | backward-compatible extension | defaults can conceal invalid caller intent |
| `nullable = false` | require a non-null result and use a declared non-null default for null | only applies at variable boundary |
| `validation` | validate ranges, enums, CIDR, format | cannot replace provider or remote validation |
| `sensitive = true` | reduce accidental CLI disclosure | not state encryption |
| `precondition` | enforce cross-resource/cross-input invariants | may evaluate at plan or apply |
| `postcondition` | validate observed output/resource guarantees | requires available values |

For the database child, omitting `settings` or passing null selects the empty object default. The optional attributes then resolve to monitoring enabled and the illustrative window `sun-03:00`. Explicit null on either attribute also selects its non-null default. A misspelled attribute can disappear during conversion, so test the effective value. Required variables without defaults reject null when nullable is false. Nested fields still need their own validation.

Prefer narrow semantic inputs (for example `replicas`, `backup_enabled`, `network`) over opaque `any` or loosely structured maps. Document units, failure behavior and compatibility guarantees. Production defaults should not silently disable backups, encryption or deletion protection.

## 4. Output contracts

Export a stable, minimal object with an explicit `schema_version` and operational fields, not provider-private attributes. Consumers should declare typed input objects so incompatible schemas fail early. Version the module release separately from the output schema. An output schema change can break consumers even when no infrastructure resource changes.

The resource postcondition compares the simulated database network ID and replica count with the inputs. A failed postcondition blocks dependent operations. It does not undo changes already made. A resource postcondition uses `self`. Use a precondition to guard an output block. Unknown values can defer these checks to apply. Keep state and plans private because `terraform output -json` and `-raw` can reveal sensitive values.

The lab has three child modules — network -> database -> application. The database module checks network/environment alignment and production backup/encryption/replica controls. The application checks database/environment alignment and a supported schema version. Root outputs expose the composed contracts and change ticket.

## 5. Versioning and compatibility

| Change | Compatibility | Review |
|---|---|---|
| Add optional input with safe default | usually backward compatible | validate behavior and cost |
| Add output field | usually compatible | review sensitive data exposure |
| Rename/remove input | breaking | release major version, migrate callers |
| Rename/remove output | breaking | coordinate all consumers |
| Tighten validation | potentially breaking | test all existing environment fixtures |
| Change resource address | state migration risk | `moved` block and plan |
| Change immutable provider argument | replacement risk | DBRE approval and rollback |

Use immutable module releases (registry version or Git SHA), changelogs, semantic versioning and consumer contract tests. Avoid `?ref=main` and unaudited third-party sources. The root dependency lock file tracks providers. Pin remote module versions separately. Chapter 031 outputs lack schema_version, so upgrade producers and consumers together or provide a reviewed adapter. Do not infer version 1 for an unknown producer.

## 6. Lab layout

~~~text
labs/chapter-032/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  modules/network/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/database/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/database/tests/contract.tftest.hcl
  modules/application/{versions.tf,variables.tf,main.tf,outputs.tf}
  contract-policy.json
  fixtures/contract-safe.json
  fixtures/contract-unsafe.json
  fixtures/plan-safe.json
  fixtures/plan-destructive.json
  contract_policy.py
  test_contract_policy.py
  run-preflight.sh
  .gitignore
~~~

All executable Terraform resources use built-in `terraform_data`. This demonstrates interfaces and dependency ordering without creating a cloud network or database. The Python fixtures are declared evidence, not independent verification of real cloud settings.

## 7. Lab A — Static validation and deployment

Run the following Bash blocks in order from the repository root in one fresh session without Terraform environment overrides. Use encrypted local storage. Keep each root separate from the outset. The lab uses only the built-in terraform_data resource.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-032"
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
terraform plan -input=false -var-file=inputs.tfvars -out=chapter032.tfplan
terraform show chapter032.tfplan
~~~

Review the dev plan. Continue only for exactly four local creations matching the addresses below. Keep plan files and state private.

~~~bash
printf '%s\n' module.application.terraform_data.application module.database.terraform_data.database \
  module.network.terraform_data.network terraform_data.audit > "$work/expected"
terraform apply chapter032.tfplan
terraform state list | LC_ALL=C sort | diff - "$work/expected"
terraform output
terraform plan -input=false -var-file=inputs.tfvars -detailed-exitcode
~~~

The second plan must exit 0. Exit 1 indicates an error and 2 indicates changes. Both stop the shell. Compare the network ID with the database network_id and the database ID with the application database_id.

## 8. Lab B — Production guardrails and negative scenarios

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
expect_rejection 'database_replicas must be a positive integer' database_replicas=0
expect_rejection 'network_cidr must be valid CIDR' network_cidr=not-a-cidr
(
  cd "$work/prod"
  terraform plan -input=false -var-file=inputs.tfvars
  for override in database_replicas=2 backup_enabled=false encryption_enabled=false; do
    expect_rejection 'production requires at least 3 replicas' "$override"
  done
)
~~~

In separate disposable copies, rename an output without updating its caller, introduce a dependency cycle and pass a different environment to the database. Expect interface or cycle errors during initialization or validation, and an environment precondition failure when values become known. Record the failing stage and owner, restore the compatible code and require a fresh clean plan.

## 9. Lab C — Automated module and plan policy

~~~bash
bash "$lab/run-preflight.sh" --policy-only
~~~

The wrapper tests safe fixtures, then demands separate denials for the unsafe manifest and destructive plan. The Python gate returns 0 for pass, 1 for denial and 2 for usage or unreadable or malformed JSON. Run full preflight without the flag in a clean checkout for additional CLI checks. A missing CLI fails full preflight.

The manifest lists child variable names and fields of each single contract output. Its depends_on lists describe data flow inferred from references in this lab. The policy distinguishes required arguments from defaulted ones. Both sets must remain available to callers. This exercise requires the exact version 1 interface, so even additive fields trigger review. It checks non-null declarations, owner, ticket, replica count and declared production safeguards.

The synthetic update fixture intentionally differs from the initial creation plan. It allows only a database update and three no-ops. It rejects full Terraform JSON and extra fields. The tests compare source declarations with fixture names using simple text patterns. They cannot establish HCL semantics, actual plan values, module provenance or runtime health. Never authorize a live apply from this result.

### Native database contract tests

Use Terraform 1.6 or newer in the same session. Skip this block on 1.5 and record the coverage gap. Run only the reviewed test file from a fresh child root. Terraform tests can apply resources. This one uses only the built-in local resource.

~~~bash
(
  mkdir "$work/contract"
  cd "$work/contract"
  cp "$lab/modules/database"/{versions,variables,main,outputs}.tf .
  mkdir tests
  cp "$lab/modules/database/tests/contract.tftest.hcl" tests/
  terraform fmt -check -recursive
  terraform init -input=false
  terraform test -filter=tests/contract.tftest.hcl
)
~~~

Require eight passing runs. Four check effective settings, three expect failures for fractional replicas, a future schema and a null network ID, and one applies locally to verify the output. Investigate any cleanup warning. Preserve only sanitized evidence. The sample database settings are illustrative and carry no scheduling or monitoring guarantee.

## 10. Contract test design

1. **Syntax:** format, init, validate.
2. **Input:** correct type, invalid enum/range, null handling, optional defaults.
3. **Output:** required keys, schema version, absence of secrets.
4. **Compatibility:** old consumer against new producer, new consumer against old producer.
5. **Lifecycle:** no unintended delete/replace when updating a module.
6. **Security:** sensitive output policy, provider identity, remote state encryption and RBAC.
7. **Production:** backup, encryption, RPO/RTO, availability and SLO checks.
8. **Negative tests:** every critical guard must have a failing test.

A JSON policy manifest cannot prove Terraform's runtime types or real infrastructure security; record its limitations in the change ticket.

## 11. Production SRE/DBRE scenarios

**PostgreSQL/RDS/Aurora:** typed database contract includes backup/encryption/replica intent, but acceptance additionally verifies snapshots, WAL/PITR, connectivity and failover.  
**Elasticsearch/OpenSearch:** schema changes to domain endpoints or capacity outputs must preserve search client behavior; verify shards, snapshots and latency.  
**EKS/AKS:** a cluster module output schema must not expose kubeconfig credentials; test consumers across cluster upgrades.  
**Redis:** test persistence, failover and client reconnect on endpoint contract changes.  
**Kafka/MSK:** broker endpoint changes require consumer and ISR/lag checks.  
**Snowflake:** role/warehouse outputs need scoped grants, audit and cost checks.  
**MongoDB:** validate replica set topology and data backups independently of module validation.

## 12. Troubleshooting

| Failure | Root cause | Safe action |
|---|---|---|
| Unsupported argument | renamed/removed input | pin compatible module release |
| Unsupported attribute | output contract changed | restore/migrate schema |
| Invalid value for input variable | type/validation failure | correct caller or version |
| Null not allowed | mandatory input unset | supply explicit value |
| Precondition failed | environment or backup mismatch | investigate, do not bypass |
| Unknown output at plan time | computed resource attribute | avoid plan-time dependence |
| Sensitive value in logs | output/logging mistake | contain, rotate, audit |
| Unexpected resource replacement | address or immutable change | stop, review moved strategy |
| Module version mismatch | floating/incorrect source | pin immutable release |
| Apply succeeds, app unhealthy | Terraform != service readiness | run DBRE/SRE health checks |

## 13. Production runbooks

**Publish contract:** assign owner → define schema and types → add validation and examples → negative tests → peer review → immutable release → changelog → staged promotion.

**Upgrade consumer:** inventory consumers → compare input/output schemas → test old/new compatibility → initialize/validate → inspect plan JSON and address changes → DBRE approval for stateful resources → apply under lock → verify data and SLO.

**Contract incident:** freeze deployments → capture module versions and affected roots → preserve state backup → revert to compatible module or approved migration → fresh plan → verify application and database health → RCA.

**Rollback:** revert module source/version, reinitialize and review fresh plan. A Git revert does not reverse state changes or restore deleted data.

## 14. Acceptance rubric (100 points)

| Category | Points |
|---|---:|
| Typed input design, defaults and validation | 25 |
| Output schemas and compatibility | 20 |
| Module composition and dependencies | 15 |
| Automated tests and negative cases | 20 |
| Security, production SRE/DBRE runbooks | 20 |

Pass >=85 and zero critical failures. Critical failures include secret leakage, production backup/encryption disabled, unapproved destructive plan, cross-environment state reuse, or a breaking contract promoted without consumer validation.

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

Dispose of all temporary roots, plans and logs under your storage policy. The prod exercise never applies resources.

Questions: Why are object types preferable to `any`? What does `optional()` change? How do `nullable` and `sensitive` differ? When are preconditions evaluated? What makes an output contract breaking? Why is `schema_version` useful? How do modules differ from state isolation? Why can Git rollback be insufficient? How do you test backward compatibility? What production evidence supplements a green plan?

> **Operational check.** Object conversion can discard extra attributes. Validate unexpected keys before converting to a narrower object type. [Object conversion and defaults](https://developer.hashicorp.com/terraform/language/expressions/type-constraints).

## Official references

- [Object conversion and defaults](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [Input variables](https://developer.hashicorp.com/terraform/language/values/variables)
- [Outputs](https://developer.hashicorp.com/terraform/language/values/outputs)
- [Validation conditions](https://developer.hashicorp.com/terraform/language/validate)
- [Test files](https://developer.hashicorp.com/terraform/language/tests)
- [Test command](https://developer.hashicorp.com/terraform/cli/commands/test)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Plan exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)

[← 031](031-terraform-module-architecture-interfaces-reusable-design-patterns.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 032](../labs/chapter-032/) · [033 →](033-terraform-module-versioning-registries-dependency-management.md)
