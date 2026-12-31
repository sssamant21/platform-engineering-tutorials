# Chapter 016 — Terraform Input Variables, Type Constraints, Defaults and Validation

[← 015](015-terraform-language-lifecycle-state-change-management-capstone.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 016](../labs/chapter-016/) · [017 →](017-terraform-local-values-expressions-functions-dynamic-configuration.md)

**Part 04 — Variables and Expressions** | **Audience:** SRE, DBRE, Platform Engineering | **Lab cost:** $0 (built-in Terraform provider only) | **Publication status:** [See course evidence](../STATUS.md).

## Objectives
Design reliable module input contracts using primitive, collection and structural types; set safe defaults; understand nullable and sensitive variables; apply validation rules and cross-variable constraints with version awareness; reason about input precedence; use per-environment tfvars without leaking credentials; run automated tests and operational preflight checks; diagnose production misconfiguration.

## 1. Architecture: input contract as an operational boundary

~~~text
Git-tracked variables.tf (type, validation, defaults)
          +
CLI/env/var-files (selected environment inputs)
          |
   Terraform variable evaluation and validation
          |
locals: normalized names / capacity / tags
          |
terraform_data resources (no-cloud lab)
          |
outputs -> plan review -> approval -> apply
~~~

Inputs form an API for the root module or reusable child module. A type constraint is not merely documentation: it rejects incompatible values or converts compatible ones to the declared type. Explicit validation catches syntactically valid but operationally unsafe settings before cloud changes.

## 2. Variable blocks and type system

The environment check follows the same three-value pattern shown in [HashiCorp’s input variable examples](https://developer.hashicorp.com/terraform/language/values/variables). The allowed names are a lab convention. Choose names that match your own deployment boundaries.

~~~hcl
variable "environment" {
  type        = string
  description = "Environment boundary"
  default     = "dev"
  nullable    = false

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Use dev, staging or prod."
  }
}
~~~

**Primitive:** string, number, bool. **Collections:** list(T), set(T), map(T). **Structural:** object({ key = T }), tuple([T1, T2]). `any` is a placeholder for a type Terraform infers. Object conversion can discard extra keys, so check spelling even when a plan succeeds. An object can contain optional attributes, for example `optional(string, "standard")`, in Terraform 1.3+. Sets remove duplicates and have no meaningful positional order; convert to stable keys for resource for_each.

**Type conversion:** Terraform may coerce compatible values (for example `"3"` to a number) rather than rejecting every mismatched lexical representation. Do not assume coercion is a security control. Use explicit validation for ranges, enums and invariants.

**Defaults:** A default makes an input optional; omitting a default makes it required. Production-impacting settings should not silently inherit unsafe values. With `nullable = false`, explicit null selects a non-null default when one exists. Without a default, null is invalid. This restriction applies to the outer value. Validate nested entries separately, as the zones example does.

**Sensitive inputs:** `sensitive = true` masks many CLI displays, but does **not** remove the value from state or saved plans. Use short-lived credentials, workload identity and secret managers. Never commit real secrets in tfvars or environment dumps.

## 3. Validation and cross-variable constraints

In the local CLI, try `-var-file=environments/dev.tfvars -var=replicas=4` and then reverse those flags. The later assignment wins, yielding four and then two. An explicit JSON null takes a different path. Here `replicas` is non-nullable with a default of two, while the required non-nullable `owner` has no default and fails validation.

~~~hcl
variable "replicas" {
  type     = number
  nullable = false
  validation {
    condition     = var.replicas >= 1 && var.replicas <= 12 && floor(var.replicas) == var.replicas
    error_message = "replicas must be an integer between 1 and 12."
  }
}
~~~

Terraform 1.9+ supports validation conditions referring to other input variables; earlier versions restrict validation references. The lab uses self-contained validations and a resource lifecycle precondition for Terraform 1.5+. A failed `check` assertion produces a warning. A false precondition blocks the resource operation. Here the condition depends only on known inputs, so unsafe production values fail during planning. Conditions involving unknown values can be deferred until apply.

For production, combine validation with policy-as-code, approved tfvars, identity/backend verification, plan review and DBRE sign-off.

## 4. Input precedence and environment isolation

For local CLI runs, root variable values may come from defaults, `TF_VAR_name` environment variables, `terraform.tfvars`, `terraform.tfvars.json`, automatically loaded `*.auto.tfvars` / JSON files, explicit `-var-file`, and `-var`. Auto-loaded files are processed together in lexical filename order. Later applicable sources override earlier ones; explicit CLI assignments are highest precedence, and multiple explicit flags are processed in order. Each assignment replaces the whole value, including maps. Child modules receive arguments from their caller. Avoid conflicting sources and do not put secret values on shell command lines, where process lists/history may expose them.

Run the following labs in a clean checkout without extra auto-loaded files, injected CLI flags or TF_VAR overrides. Use the explicit environment file in every plan. The provided example tfvars files contain only fictional metadata, not credentials. Environment labels alone do not isolate AWS accounts, Azure subscriptions, backends or IAM; verify those separately.

## 5. Lab structure and prerequisites

~~~text
labs/chapter-016/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  input-policy.json
  validate_inputs.py
  test_validate_inputs.py
  run-preflight.sh
  .gitignore
~~~

Terraform >=1.5 or compatible OpenTofu, Python 3.9+, Git. Use one CLI consistently. Linux/WSL2/macOS Bash commands below; PowerShell equivalents use `py -3` and `$LASTEXITCODE`. No cloud credentials or external providers required.

## 6. Lab A — Typed inputs and safe defaults

Run the Bash blocks in order in a disposable Bash session. A failed check can close that session. Owner and change ticket are required inputs. If migrating an earlier lab, replace the old database object with db_replicas, db_encrypted, db_backup_enabled and database_options.engine. Review `variables.tf`: environment, service, owner, replicas, zones, tags, and database settings are strongly typed. `main.tf` normalizes zone names, rejects collisions through variable validation and assembles the database object from the same scalar fields the Python policy reads. The optional engine is set via `database_options`. The resource uses the resulting metadata and creates a local `terraform_data` record.

~~~bash
set -e
cd infrastructure-as-code/labs/chapter-016
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform plan -var-file=environments/dev.tfvars -out=dev.tfplan
terraform show -no-color dev.tfplan
# Stop unless the saved plan shows only the expected lab creation.
read -r -p "Type dev to apply the reviewed lab plan " answer
[[ "$answer" == dev ]] || exit 1
terraform apply dev.tfplan
terraform output -json
rc=0
terraform plan -input=false -var-file=environments/dev.tfvars -detailed-exitcode || rc=$?
echo "plan_exit=$rc"  # 0 unchanged, 1 error, 2 changes
~~~

Expected: one `terraform_data` object created; second plan exits 0. Saved plans are sensitive even when inputs are fictional.

## 7. Lab B — Validation failures

Run these against the disposable lab; no apply:

~~~bash
for bad in 'environment=production' 'replicas=0' 'replicas=2.5' 'service=INVALID_SERVICE' 'zones=[]' 'zones=["A"," a "]' 'zones=[null]'; do
  if terraform plan -input=false -var-file=environments/dev.tfvars -var="$bad"; then
    echo "Unexpected success for $bad" >&2
    exit 1
  fi
done
~~~

Confirm each diagnostic identifies the intended variable. An initialization or syntax error does not count. For an explicit null drill, supply a temporary JSON file last. The first plan should use the default of two replicas. The second should reject the required owner.

~~~bash
(
  tmp=$(mktemp -d)
  trap 'rm -f "$tmp/null.tfvars.json" && rmdir "$tmp"' EXIT
  printf '%s\n' '{"replicas":null}' > "$tmp/null.tfvars.json"
  terraform plan -input=false -var-file=environments/dev.tfvars -var-file="$tmp/null.tfvars.json"
  printf '%s\n' '{"owner":null}' > "$tmp/null.tfvars.json"
  if terraform plan -input=false -var-file=environments/dev.tfvars -var-file="$tmp/null.tfvars.json"; then
    exit 1
  fi
)
~~~

## 8. Lab C — Environment-specific safety

~~~bash
python3 validate_inputs.py environments/dev.tfvars input-policy.json
python3 validate_inputs.py environments/prod.tfvars input-policy.json
terraform plan -input=false -var-file=environments/prod.tfvars
for bad in db_replicas=1 db_encrypted=false db_backup_enabled=false change_ticket=CHG-DEMO-DEFAULT; do
  if terraform plan -input=false -var-file=environments/prod.tfvars -var="$bad"; then
    echo "Unexpected production approval for $bad" >&2
    exit 1
  fi
done
~~~

The Python policy checks that production database settings have at least two replicas, encryption and backup enabled, a named owner, and an explicit change ticket. It parses only the **simple string/number/bool assignments** used in these example tfvars files, not general HCL; real production policy should use Terraform plan JSON or a proper HCL parser. The fixture filename must match the environment. The checker cannot inspect later overrides or verify ticket approval. Inspect each negative plan for the production precondition diagnostic. The lab minimum is illustrative. Production topology and restore requirements depend on the service. The prod preview points at the same local state as dev, so expect a proposed update. Never apply this preview.

## 9. Lab D — Automated tests and failure injection

~~~bash
python3 -m unittest -v test_validate_inputs.py
bash run-preflight.sh
~~~

Tests cover valid dev/prod, invalid environment, unsafe prod replica count, missing backup/encryption, missing ticket/owner, malformed numeric inputs, duplicate keys and unsupported HCL syntax. Restore all files after negative drills. Preflight does not apply resources. It requires a CLI unless you explicitly run `bash run-preflight.sh --policy-only`. Set `IAC_CLI=tofu` for OpenTofu and replace subsequent terraform commands consistently.

## 10. Lab E — Cleanup

~~~bash
terraform plan -destroy -input=false -var-file=environments/dev.tfvars -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
# Continue only after confirming the sole deletion is terraform_data.input_contract.
read -r -p "Type cleanup to remove the reviewed lab record " answer
[[ "$answer" == cleanup ]] || exit 1
terraform apply cleanup.tfplan
terraform state list
rm -f dev.tfplan cleanup.tfplan
git status --short
~~~

The local state must be empty. Do not commit .terraform, state, saved plans, credentials, or secret tfvars.

## 11. Production SRE/DBRE scenarios

**RDS/Aurora:** Inputs for storage class, backups, encryption and deletion protection must have environment-specific hard controls. Require DBRE approval and restore evidence before a plan.

**PostgreSQL:** A number-like string may coerce into a valid but unsafe connection limit; use bounded validation and load testing.

**Elasticsearch/OpenSearch:** IOPS and throughput defaults unsuitable for search load can create storage bottlenecks. Require performance baselines, capacity approval and a rollback path.

**EKS:** A map of node pools needs stable keys and limits on min/max desired nodes. Avoid unbounded cost increases.

**AKS:** Subscription identity and backend isolation are independent of environment variable strings. Confirm actual Azure context.

**Redis:** Production replica count below HA minimum is an operational failure even if HCL type checking succeeds.

**Snowflake:** Warehouse size and auto-suspend inputs influence cost and latency; enforce allowed sizes and owner/cost center tags.

**Kafka/MSK:** Broker count and replication settings must respect quorum and partition availability; validate topology constraints and maintenance plans.

## 12. Troubleshooting

| Symptom | Likely cause | Safe response |
|---|---|---|
| No value for required variable | Missing default or input | Supply reviewed tfvars |
| Invalid value for variable | Type/validation mismatch | Correct input |
| Unexpected value despite tfvars | Higher precedence override | Review later files and explicit CLI flags |
| Unknown variable in tfvars | Typo or module scope | Fix declaration/input |
| Null bypasses expectations | Nullable/default behavior | Set nullable=false, test |
| Sensitive output leaked | Inadequate secret handling | Contain, rotate, audit |
| Wrong prod account | Identity/backend mismatch | Stop, verify actual scope |
| Cross-variable check warns | Check block not a hard gate | Enforce CI policy |
| Unexpected cost | Oversized inputs | Review capacity and FinOps |
| State lock contention | Concurrent writer | Coordinate, never blind unlock |

## 13. Runbooks

**Input change review:** identify owner/environment/backend/identity → compare tfvars → validate types and business invariants → unit tests → fmt/init/validate → plan → cost and data-impact review → owner/DBRE approval → apply → SLO verification.

**Production validation failure:** stop pipeline → capture sanitized input sources → identify override precedence → correct reviewed values → rerun policy and plan → reapprove.

**Secret exposure:** restrict access, revoke/rotate, inspect state/plan/logs, use workload identity and secret manager; document incident.

**Capacity regression:** compare requested vs actual replicas/IOPS/storage → restore service under incident control → reconcile inputs in Git → test and document RCA/COA.

## 14. Acceptance checklist
- [ ] All input types/defaults/validations reviewed.
- [ ] dev and prod tfvars pass Python policy.
- [ ] Terraform fmt/init/validate and local apply pass.
- [ ] Invalid values fail as expected.
- [ ] Production HA/backup/encryption/ticket gates fail closed.
- [ ] Idempotent plan exits 0.
- [ ] No state, plan or secrets committed.
- [ ] Cleanup leaves no managed resources.

## 15. Knowledge check
Why can string values be converted to numbers? What does nullable=false do? Why does sensitive not protect state? Which variable sources override defaults? Why is a check block not a hard gate? How do stable map keys affect for_each? What should be validated for RDS backups? Why is an environment label insufficient for isolation? How do you detect unsafe production replicas? What is the proper recovery when validation fails during a release?

> **Operational check.** When a non-null default exists, `nullable = false` makes an explicit null fall back to that default. Without a default, Terraform rejects null. Check nested values independently. [Terraform variable block](https://developer.hashicorp.com/terraform/language/block/variable).

## Official references

- [Terraform input variables](https://developer.hashicorp.com/terraform/language/values/variables)
- [Type constraints](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [Validation timing and failures](https://developer.hashicorp.com/terraform/language/validate)
- [Lifecycle preconditions](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Terraform 1.9 cross-object validation](https://www.hashicorp.com/en/blog/terraform-1-9-enhances-input-variable-validations)
- [OpenTofu variables](https://opentofu.org/docs/language/values/variables/)

[← 015](015-terraform-language-lifecycle-state-change-management-capstone.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 016](../labs/chapter-016/) · [017 →](017-terraform-local-values-expressions-functions-dynamic-configuration.md)
