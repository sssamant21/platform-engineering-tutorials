# Chapter 019 — Terraform Conditional Expressions, Null Handling, try/can and Defensive Configuration Patterns

[← 018](018-terraform-collections-for-splat-expressions-advanced-data-transformations.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 019](../labs/chapter-019/) · [020 →](020-terraform-variables-expressions-defensive-configuration-production-capstone.md)

**Part 04 — Variables and Expressions** | **Audience:** SRE/DBRE and Platform Engineering | **Cost:** $0 local lab | **Status:** [See course evidence](../STATUS.md).

## Learning outcomes
Design safe optional configuration, understand null and unknown values, use conditional expressions, try/can, coalesce and lookup correctly, prevent unsafe fallbacks, enforce production invariants, test configuration errors, and operate Terraform changes with auditability and rollback plans.

## 1. Architecture: fail-closed configuration boundary

~~~text
typed inputs + optional object attributes
                |
   validation + defensive expressions
                |
       normalized locals
                |
   terraform_data configuration records
                |
 policy JSON + unit tests + plan review
                |
 owner/DBRE approval -> apply -> verify
~~~

A defensive expression makes a valid, well-understood absence explicit. It must not convert missing production controls into an apparently successful plan. Terraform's type system, preconditions, CI policies, change approvals and live environment verification each address different failure modes.

## 2. Conditional expressions

~~~hcl
locals {
  is_production = var.environment == "prod"
  capacity      = local.is_production ? max(var.replicas, 3) : var.replicas
  label         = var.display_name != null ? trimspace(var.display_name) : var.service
}
~~~

This example raises small requests to three and handles a null label. The lab instead rejects undersized production requests and also handles whitespace-only labels. Both branches must have compatible types. Terraform can convert a number to a string when unifying branch types. Choose matching types explicitly when the result drives a policy. A condition can be unknown during planning; avoid using apply-time unknowns to decide for_each keys or count. An expression with null is not the same as an unknown value: null is an explicit absence; unknown means the value will be determined later. Never infer that an unknown production setting is safe.

## 3. Null, optional attributes and defaults

Compare `try(null, "fallback")` and `coalesce(null, "fallback")` in the console. The first returns null because evaluation succeeded. The second returns the string. Likewise, `lookup({flag = null}, "flag", true)` returns null because the key exists. A fallback for missing keys does not replace a present null.

~~~hcl
variable "database" {
  type = object({
    engine         = optional(string, "postgres")
    backup_enabled = optional(bool)
    replicas       = optional(number)
  })
}
~~~

With an optional attribute that has no default, Terraform provides null when absent. With a non-null optional default, omitted and explicitly null inputs receive that default. If a production backup flag is absent, **do not** silently assume backups are enabled. Prefer explicit values, validation and hard production gates.

With `nullable = false` and no default, a root variable must be supplied and cannot be null. With a non-null default, explicit null selects that default. The lab gives the database object an empty default and disables outer nulls. Its engine therefore defaults to postgres even when the caller supplies null. Its two other attributes remain null until specified. This normalization means omission and explicit null cannot be distinguished later in the module.

## 4. try, can, coalesce and lookup

| Function | Purpose | Caveat |
|---|---|---|
| try(a, b) | First expression without dynamic evaluation error | Does not replace explicit validation |
| can(expr) | Boolean indicating whether expression can evaluate without error | A false result should not trigger an unsafe default |
| coalesce(a, b) | First argument that is neither null nor an empty string | May hide an omitted required field |
| lookup(map, key, default) | Default for an absent key only | Default must be operationally safe |
| coalescelist | First nonempty list | Still validate required list contents |

~~~hcl
locals {
  owner          = var.owner
  requested_tier = coalesce(try(var.settings.tier, null), "standard")
  has_email      = can(regex("^[^@]+@[^@]+$", var.contact_email))
}
~~~

The example assumes a required owner, a settings map of strings and a contact email string. The lab uses a display label for the same normalization pattern. `try` catches dynamic evaluation errors. An undeclared variable is a static error. A null result is a successful evaluation, and an unknown value alone does not trigger the next candidate. `can` can itself be unknown while a value is unresolved. A regex match checks shape only.

The arguments to `coalesce` must unify to a common type. It keeps false and zero, skips empty strings, and fails if no usable argument exists. Trim whitespace first when blanks should count as absent. A present null map value stays null with `lookup`. Do not use a logical AND as the sole guard around a null-sensitive function across the supported CLI versions. Use a conditional or a narrow `try` around that function.

## 5. Safe and unsafe fallback patterns

**Safe:** optional display label -> service identifier; optional description -> empty string; absent noncritical tag -> documented default.

**Unsafe:** absent production backup -> false; unknown RDS deletion protection -> false; missing encryption -> false; invalid network CIDR -> 0.0.0.0/0; missing owner -> generic team without accountability; missing replica count -> 1 in HA production.

Never rely on a Terraform check block as the only production gate: a failed check assertion may warn rather than block. Use variable validation, lifecycle preconditions where appropriate, and a hard CI policy. Avoid treating a Python JSON fixture as proof of the Terraform plan.

## 6. No-cloud lab layout

~~~text
labs/chapter-019/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars.json
  environments/prod.tfvars.json
  defensive-policy.json
  defensive_policy.py
  test_defensive_policy.py
  run-preflight.sh
  .gitignore
~~~

Requires Terraform >=1.5 or compatible OpenTofu, Python 3.9+, Git and Bash/WSL2. No cloud provider credentials or paid resources.

## 7. Lab A — Defensive normalization

Run the blocks in order in a disposable Bash session with empty local state and no extra variable files or injected CLI flags. The JSON files replace the earlier separate HCL and Python fixtures. For OpenTofu export IAC_CLI=tofu and use tofu consistently.

~~~bash
set -euo pipefail
cd infrastructure-as-code/labs/chapter-019
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform plan -input=false -var-file=environments/dev.tfvars.json -out=chapter019.tfplan
terraform show -no-color chapter019.tfplan
~~~

Stop unless there is exactly one creation, `terraform_data.defensive_contract`. In dev, expect patient-api as the display label, postgres as the engine, two replicas in both places and backups enabled. The absent database overrides inherit the dev root values. The saved plan and JSON output can expose sensitive data. Use fictional inputs only.

~~~bash
terraform apply chapter019.tfplan
terraform output -json
rc=0
terraform plan -input=false -var-file=environments/dev.tfvars.json -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Exit 0 confirms no changes. Exit 1 indicates a failure and 2 indicates pending changes.

## 8. Lab B — Console expression investigation

~~~bash
terraform console -var-file=environments/dev.tfvars.json
~~~

Evaluate:

~~~hcl
var.environment == "prod" ? "strict" : "standard"
coalesce(null, "fallback")
try({ a = 1 }["missing"], "absent")
can(regex("^[a-z]+$", "UPPER"))
lookup({ dev = 2 }, "prod", 3)
var.database.backup_enabled == null
~~~

Expect `"standard"`, `"fallback"`, `"absent"`, `false`, `3` and `true`, respectively. Compare the raw database flag with `local.db_backup`, which is true in dev. Evaluate these additional expressions before typing `exit`.

~~~hcl
try(null, "fallback")
can(null)
coalesce(false, true)
lookup({ flag = null }, "flag", true)
coalescelist([], ["a"])
local.display_label
~~~

Expect null, true, false, null, a collection containing a and the service identifier. A missing display name changes presentation. A missing production backup flag leaves an operational requirement unconfirmed.

## 9. Lab C — Negative configuration drills

~~~bash
terraform plan -input=false -var-file=environments/prod.tfvars.json
for bad in 'environment=production' 'replicas=0' 'replicas=1' 'backup_enabled=false' \
  'encryption_enabled=false' 'deletion_protection=false' 'database={}' \
  'database={backup_enabled=null,replicas=3}' 'database={backup_enabled=false,replicas=3}' \
  'database={backup_enabled=true,replicas=null}' 'database={backup_enabled=true,replicas=2}' \
  'database={backup_enabled=true,replicas=3.5}'; do
  if terraform plan -input=false -var-file=environments/prod.tfvars.json -var="$bad"; then
    echo "Unexpected success for $bad" >&2
    exit 1
  fi
done
~~~

The production preview points to dev state. Do not apply it. Each database override replaces the complete object. Expect variable validation failures for the invalid environment, zero count and fractional count. The other cases should fail the production precondition. Inspect the diagnostics because an unrelated error also produces a nonzero exit code.

Production requires explicit root and database replica counts of 3–12, both backup flags true, encryption and deletion protection. Three is an illustrative lab minimum. Dev and staging allow missing or null database counts and backup flags to inherit explicit root settings. All environments require a named owner and ticket. A nonblank ticket does not verify approval.

## 10. Lab D — Offline production policy and unit tests

~~~bash
python3 defensive_policy.py environments/dev.tfvars.json defensive-policy.json
python3 defensive_policy.py environments/prod.tfvars.json defensive-policy.json
python3 -m unittest -v test_defensive_policy.py
bash run-preflight.sh
~~~

The Python checker reads the same .tfvars.json file as the CLI and checks that the filename matches its environment. It rejects duplicate JSON keys and type mismatches before Terraform conversions. It cannot see subsequent overrides, inspect a plan or verify backups. The checker can enforce a higher minimum through the JSON policy. Terraform enforces the lab baseline independently.

Only canonical IPv4 networks within 10.0.0.0/8, 172.16.0.0/12 or 192.168.0.0/16 are permitted. Python's is_private classification includes additional special-use addresses. This lab records a CIDR without creating a network. Use `bash run-preflight.sh --policy-only` for Python checks alone. The full preflight fails if its selected engine is missing.

## 11. Lab E — Cleanup

~~~bash
terraform plan -destroy -input=false -var-file=environments/dev.tfvars.json -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Confirm the sole deletion is the dev lab record before continuing.

~~~bash
terraform apply cleanup.tfplan
terraform state list
rm -f chapter019.tfplan cleanup.tfplan
git status --short
~~~

Expect empty state. Do not commit .terraform, state, plans, tfvars containing secrets, credentials or logs with sensitive output.

## 12. Production SRE/DBRE scenarios

**RDS/Aurora:** Optional backup retention, encryption and deletion protection must be explicitly set and checked in prod. An absent value is not approval to destroy or disable recovery.

**PostgreSQL:** Guard max_connections, WAL and replica topology against null defaults that can destabilize failover or exhaust memory.

**Elasticsearch/OpenSearch:** Missing storage IOPS/throughput inputs must not default to underprovisioned disks; require capacity evidence and workload baselines.

**EKS:** Optional node pool limits need bounded min/max and approved scaling defaults; avoid accidental single-node production capacity.

**AKS:** Missing subscription or identity must halt deployment rather than fall back to a developer context.

**Redis:** A null HA replica count must not become zero; validate memory headroom and failover design.

**Snowflake:** Missing owner, cost center or auto-suspend settings can cause uncontrolled spend and privilege drift.

**Kafka/MSK:** Replication factor, broker count and multi-AZ constraints must be explicit; do not silently weaken quorum.

## 13. Troubleshooting matrix

| Symptom | Likely cause | Safe response |
|---|---|---|
| Invalid function argument | Null or wrong type | Validate before evaluation |
| Invalid index | Missing map key | Use lookup/try for optional fields |
| Unsupported attribute | Wrong object shape or undeclared field | Normalize once in locals |
| Inconsistent conditional types | Branch type mismatch | Make types explicit |
| Unknown for_each keys | Apply-time dependency | Derive from known input keys |
| Production validation fails | Missing critical control | Fix reviewed inputs |
| check block warns but plan proceeds | Check is not hard gate | Enforce precondition/CI policy |
| Unexpected fallback | coalesce/try hides error | Remove unsafe default |
| Drift after apply | Remote change or bad defaults | Inspect state and API; reconcile |
| Sensitive value exposed | State/plan/log handling | Contain, rotate, audit |

## 14. Operational runbooks

**Normal change:** verify repo commit, environment, identity and backend -> input validation -> policy/unit tests -> fmt/init/validate -> plan -> inspect destructive actions -> owner/DBRE approval -> apply -> SLO and backup verification.

**Missing production control:** block deployment -> identify source precedence -> require explicit backup/encryption/HA values -> rerun policy and plan -> approve.

**Partial apply:** stop concurrent writers -> compare state and remote objects -> preserve data -> generate new plan -> review -> recover -> document RCA/COA.

**Incident configuration rollback:** restore service first, not just HCL -> identify null/fallback regression -> test safe input in staging -> controlled production reconciliation.

## 15. Acceptance rubric (100 points)

| Area | Points |
|---|---:|
| Conditional and null semantics | 20 |
| try/can/coalesce/lookup reasoning | 15 |
| Validated no-cloud lab | 20 |
| Negative tests and hard prod gates | 20 |
| SRE/DBRE scenarios and runbooks | 15 |
| Cleanup and evidence hygiene | 10 |

Pass 85+ without critical violations. Capture sanitized CLI versions, policy and test output, plan exit codes, approved changes and cleanup evidence. Authored tests are not automatically executed.

## 16. Knowledge check

How does null differ from unknown? When does try fail to catch an error? What does can prove? Why is coalesce unsafe for mandatory production backup flags? How do optional object defaults work? Why can a check warning be insufficient? Why must for_each keys be known? What should DBRE review before an RDS replacement? How does a failed partial apply affect state? How do you prove the production policy is enforced?

> **Operational check.** The coalesce function skips both null and the empty string. It preserves a Boolean false in a Boolean argument list. [coalesce](https://developer.hashicorp.com/terraform/language/functions/coalesce).

## References

- [Conditional expressions](https://developer.hashicorp.com/terraform/language/expressions/conditionals)
- [Optional attributes](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [try](https://developer.hashicorp.com/terraform/language/functions/try)
- [can](https://developer.hashicorp.com/terraform/language/functions/can)
- [coalesce](https://developer.hashicorp.com/terraform/language/functions/coalesce)
- [lookup](https://developer.hashicorp.com/terraform/language/functions/lookup)
- [coalescelist](https://developer.hashicorp.com/terraform/language/functions/coalescelist)
- [Variable defaults and nullability](https://developer.hashicorp.com/terraform/language/values/variables)
- [Validation and preconditions](https://developer.hashicorp.com/terraform/language/validate)
- [Python network classifications](https://docs.python.org/3/library/ipaddress.html)
- [RFC 1918 private address space](https://www.rfc-editor.org/rfc/rfc1918.html)

[← 018](018-terraform-collections-for-splat-expressions-advanced-data-transformations.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 019](../labs/chapter-019/) · [020 →](020-terraform-variables-expressions-defensive-configuration-production-capstone.md)
