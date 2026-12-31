# Chapter 011 — Terraform Configuration Language Fundamentals: Blocks, Arguments, Expressions and HCL Syntax

[← 010](010-iac-development-tooling-ci-preflight-environment-readiness-capstone.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 011](../labs/chapter-011/) · [012 →](012-terraform-resource-blocks-data-sources-meta-arguments-dependency-graph.md)

Part 03 — Terraform Language and Workflow | SRE / DBRE / Platform Engineering | Local-only, no cloud cost

## Learning objectives
Understand HCL blocks and labels, arguments, literal and computed expressions, variable types, locals, outputs, resource references, dependency inference, conditional expressions, comprehensions, formatting and validation. Practice failure injection and operational change reviews.

## 1. Architecture
Git root module → versions.tf (engine contract) + variables.tf (typed inputs) + main.tf (locals/resources) + outputs.tf (interfaces) → fmt → init → validate → plan → approved apply → verify → cleanup.

HCL is declarative: desired state is expressed in blocks, and Terraform computes a dependency graph and plan. Filenames in the same root directory do not determine resource creation order. When one resource reads an attribute of another, Terraform infers a dependency. In this lab, `terraform_data.consumer` reads `terraform_data.metadata.output.service`. The metadata resource must be ready before the consumer can use its value. Reserve `depends_on` for hidden dependencies. A root output exposes a result to the caller and is a separate concept from the built-in resource’s `output` attribute.

## 2. Blocks, arguments and labels
~~~hcl
resource "terraform_data" "example" {
  input = {
    environment = "staging"
    owner       = "platform-sre"
  }
}
~~~
The resource block has two labels (resource type and local name); input is an argument with an expression as its value. The `terraform` and `locals` blocks have no labels. An `output` block has one. The braces after `input =` construct an object, while the outer braces enclose the resource body. Nested blocks are not interchangeable with object-valued arguments. Comments can use `#`, `//` or `/* ... */`.

| Block | Role |
|---|---|
| terraform | Engine constraints, provider requirements, backend |
| provider | Provider instance configuration |
| resource | Managed resource lifecycle |
| data | Read-only provider data lookup |
| variable | Typed module input |
| locals | Reusable named expressions |
| output | Module output contract |
| module | Invoke reusable configuration |
| moved/import/check | Refactoring, adoption and assertions |

## 3. Expressions and types

The bracketed `for` expression constructs a tuple. The braced expression constructs an object. A receiving type constraint can convert these values to a list or map when the element types permit it.
HCL values include strings, numbers, booleans, null, lists/tuples, maps/objects and sets. Type constraints describe the value Terraform must produce. Terraform can convert compatible values, such as the string `"3"` to a number for a numeric input. Add validation for business rules such as whole replica counts and allowed environments. A variable declared with `nullable = false` and a default uses that default for a top-level null. A list may still contain null elements, which need their own checks.

~~~hcl
locals {
  env        = "staging"
  replicas   = 3
  enabled    = true
  zones      = ["A", "B"]
  tags       = { owner = "dbre", service = "api" }
  dns        = "${local.env}.internal"
  tier       = local.env == "prod" ? "critical" : "standard"
  zone_index = { for z in local.zones : lower(trimspace(z)) => "enabled" }
}
~~~
The bracket expression produces a tuple and the brace expression for tags produces an object. A receiving type constraint can convert them to a list or map. The `for` expression produces an object with keys `a` and `b`. Keys must be unique here. For example, `["A", " a "]` yields the same key twice after trimming and lowercasing. The lab rejects that input before building the object.

Conditional branches must have a common result type, possibly after automatic conversion. An unknown value is pending evaluation, often until apply. By contrast, `null` represents absence, and `"null"` is text. Resource references define graph edges; count indices and for_each keys affect resource addresses. Prefer stable for_each keys for long-lived infrastructure.

## 4. Style, scope and safe operations
Run terraform fmt -check and terraform validate after init. These detect formatting and structural errors but do not prove safe infrastructure changes. Use short-lived CI credentials, remote encrypted state and environment-specific identities in production. Avoid sensitive values in outputs, Git and terminal transcripts; marking an output sensitive does not remove it from state.

A failed variable validation or resource precondition can block an operation. A failed assertion in a Terraform `check` block reports a warning and allows the operation to continue. Choose a blocking condition for mandatory deployment requirements.

> **Operational check.** Terraform derives dependencies from references, so ordering files by name cannot enforce execution order. [References and dependencies](https://developer.hashicorp.com/terraform/language/expressions/references).

The environment check follows the same three-value pattern shown in [HashiCorp’s input variable examples](https://developer.hashicorp.com/terraform/language/values/variables). The allowed names are a lab convention. Choose names that match your own deployment boundaries.

## 5. Lab A — Typed configuration and resource references
Prerequisites: Terraform >=1.5 or approved compatible OpenTofu, Python 3.9+, Git. Start at the repository root in a fresh disposable checkout with no existing state or input overrides. Keep the introductory snippets separate from the supplied lab. Run each command individually and stop on unexpected results. If using OpenTofu, substitute `tofu` for the executable throughout. The terraform_data resource is built into Terraform/OpenTofu; no cloud credentials or external provider downloads required.

~~~bash
cd infrastructure-as-code/labs/chapter-011
terraform fmt -check
terraform init
terraform validate
terraform plan -out=chapter011.tfplan
terraform show -no-color chapter011.tfplan
~~~

Expect two creates, `terraform_data.metadata` and `terraform_data.consumer`, with no changes or destroys. A saved plan executes without further confirmation. Review it before proceeding. Use JSON output only for the synthetic data in this exercise.

~~~bash
terraform apply chapter011.tfplan
terraform output -json
terraform plan -detailed-exitcode
~~~
Immediately inspect `echo $?` in Bash or `$LASTEXITCODE` in PowerShell. Expect 0 for no changes. With the detailed flag, 2 indicates proposed changes and 1 indicates an error.

| JSON output path | Expected default result |
|---|---|
| `metadata.value.dns_name` | `patient-api.staging.internal` |
| `metadata.value.replicas` | `3` |
| `consumer.value.source_service` | `patient-api` |
| `consumer.value.source_tier` | `standard` |
| `zone_index.value` | `{"a":"enabled","b":"enabled"}` |

The replica count is metadata only. No compute instances are provisioned. The range 0–20 is a teaching example. A production service needs its own availability rules.

## 6. Lab B — Interactive expressions
Run `terraform console` in the initialized root. Enter each expression separately.
~~~hcl
upper("staging")
length(["a", "b"])
join("-", ["platform", "dev"])
{ for z in ["a", "b"] : z => upper(z) }
"prod" == "prod" ? "critical" : "standard"
~~~
Expected values include STAGING, 2, platform-dev, a/b mapped to A/B, and critical. Exit the console using exit.

## 7. Lab C — Negative testing and recovery
Use only the disposable root from Lab A. Preserve the original source files outside that root. Restore the baseline after each edit. Do not copy state to another working directory or apply any of the fault plans.

**Configuration checks.** Remove the equals sign from an argument, reference `local.unknown`, or duplicate the `environment` declaration, one edit at a time. Expect `terraform validate` to reject each configuration. Restore the original files and confirm validation passes before testing inputs.

**Input checks.** Run these Bash commands independently. Each should return a validation error for the specified variable. A missing executable or initialization failure does not count.

~~~bash
terraform plan -var='environment=production'
terraform plan -var='replicas=-1'
terraform plan -var='replicas=1.5'
terraform plan -var='zones=["A"," a "]'
terraform plan -var='zones=[null]'
terraform plan -var='service=api-'
~~~

**Address change.** With the two Lab A resources still in local state, rename the resource label `consumer` to `downstream` in `main.tf`. Update the reference in `outputs.tf` to `terraform_data.downstream.output`. Leave the output label unchanged. Run `terraform plan` and inspect the proposed removal of the old address and creation at the new address. Do not apply. Add this block temporarily to `main.tf` and plan again.

~~~hcl
moved {
  from = terraform_data.consumer
  to   = terraform_data.downstream
}
~~~

Expect a move with no resource creation or destruction if nothing else changed. Restore both source files, including removal of the temporary move. Run `terraform fmt -check`, `terraform validate` and `terraform plan -detailed-exitcode`. Confirm exit 0 before continuing.

## 8. Lab D — Automated HCL source policy
~~~bash
python3 hcl_policy.py .
python3 -m unittest -v test_hcl_policy.py
~~~
The Python script checks the four required filenames, a quoted `required_version` assignment in the Terraform block, and a direct type declaration for each recognized variable across root `.tf` files. This lab rejects bare `type = any` as a style rule. It also flags a small set of credential-like quoted assignments. It can miss secrets and produce false alarms. It does not evaluate constraints, parse heredocs or complex templates reliably, inspect JSON configuration or recurse into modules. Use native validation and a dedicated secret scanner independently.

## 9. Lab E — Cleanup
Confirm the original root and workspace. Approve only the two expected Lab A resources for destruction.
~~~bash
terraform destroy
terraform state list
~~~
Expect an empty resource list. Remove the saved lab plan and protect any remaining state backups. Never commit state, plan files, .terraform, credentials or secret tfvars.

## 10. Production SRE/DBRE scenarios
**RDS/Aurora:** Conditional expression selects a storage class; an incorrect environment default could cause a performance regression or replacement. Require DBRE plan review, backups and PITR.

**Elasticsearch/OpenSearch:** Locals compute disk throughput and IOPS; manual incident hotfixes cause drift. Preserve mitigation and reconcile after SLO stabilization.

**EKS:** for_each key changes can replace node group resources. Use supported moved blocks and staged migrations, verify PDBs and cluster health.

**AKS:** An HCL environment label does not change Azure subscription or identity. Verify subscription, backend and role separately.

**PostgreSQL:** Untyped parameter inputs can hide incorrect values; use validation, database checks and a rollback plan.

**Redis:** A conditional replica count could disable HA. Validate production minimums and failover behavior.

**Snowflake:** A `for` expression builds a map consumed by a grant resource’s `for_each`; key changes can cause revocation/recreation. Inspect plan and require security owner approval.

**Kafka/MSK:** count index churn after list reordering can replace broker resources. Prefer stable keys and controlled migration.

## 11. Troubleshooting
| Symptom | Likely cause | Response |
|---|---|---|
| Invalid block definition | Braces or labels wrong | fmt/validate |
| Unsupported argument | Wrong schema or provider version | Check provider documentation |
| Undeclared local/variable | Incorrect reference | Fix name and scope |
| Invalid variable value | Type or validation mismatch | Correct input |
| Inconsistent conditional types | Branch type mismatch | Normalize types |
| Duplicate declaration | Repeated block labels | Remove duplicate |
| Invalid for expression | Bad syntax or duplicate keys | Stabilize keys |
| Unexpected replacement | Changed address or immutable property | Stop and review |
| Sensitive data in state | Unsafe output/attribute | Contain and rotate if exposed |

## 12. Operational runbooks
**HCL review:** identify environment and owner → fmt → init → validate → policy/tests → scoped plan → assess delete/replace → DBRE approval where needed → apply → verify SLO and cost.

**Unexpected destructive plan:** halt pipeline → verify commit, backend, identity and versions → inspect resource address changes and drift → involve owner → validate restore path → replan.

**CI syntax failure:** reproduce under pinned CLI → inspect error → minimal correction → fmt/validate/tests → attach PR evidence.

**Incident drift:** document manual hotfix → stabilize service → compare declared and actual state → reconcile in Git → close RCA/COA.

## 13. Security and FinOps
Type and validate inputs; pin providers and CI tools; use separate prod identities, encrypted state, owner/cost tags, peer-reviewed plans, cost estimates and recovery checks. Do not interpret a passing validate as production readiness.

## 14. Acceptance checklist
- [ ] Typed variables and validation constraints verified
- [ ] fmt, init, validate, plan and apply succeed
- [ ] Second plan exits 0
- [ ] Console expressions evaluated
- [ ] Policy tests pass and negative cases fail
- [ ] No state, plans or credentials committed
- [ ] Destroy leaves no local resources
- [ ] Production scenarios include owner and rollback assessment

## 15. Knowledge check
Explain block vs argument; reference-driven dependency; variable type validation; null vs string "null"; stable for_each keys; unknown plan values; why validate is not approval; how to handle destructive plans; sensitive state exposure; how Git revert differs from database recovery.

### Official references

- [Type constraints and conversion](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [For expressions and key uniqueness](https://developer.hashicorp.com/terraform/language/expressions/for)
- [Input variables](https://developer.hashicorp.com/terraform/language/values/variables)
- [References and dependencies](https://developer.hashicorp.com/terraform/language/expressions/references)
- [Configuration syntax](https://developer.hashicorp.com/terraform/language/syntax/configuration)
- [Validation scope](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Applying a saved plan](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Built-in resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Address refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Blocking validations and checks](https://developer.hashicorp.com/terraform/language/validate)
- [Formatting](https://developer.hashicorp.com/terraform/cli/commands/fmt)

[← 010](010-iac-development-tooling-ci-preflight-environment-readiness-capstone.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 011](../labs/chapter-011/) · [012 →](012-terraform-resource-blocks-data-sources-meta-arguments-dependency-graph.md)
