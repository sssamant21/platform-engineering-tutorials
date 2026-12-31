# Chapter 018 — Terraform Collections, for Expressions, Splat Expressions and Advanced Data Transformations

[← 017](017-terraform-local-values-expressions-functions-dynamic-configuration.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 018](../labs/chapter-018/) · [019 →](019-terraform-conditional-expressions-null-try-can-defensive-configuration.md)

**Part 04 — Variables and Expressions** · **Audience:** SRE/DBRE, Platform Engineers · **Prerequisite:** Chapters 011–017 · **Core lab:** $0, no cloud credentials · **Publication:** authored; learner execution evidence pending.

## Learning outcomes

1. Distinguish list, tuple, set, map and object semantics, including ordering, conversion and type unification.
2. Construct list and object for expressions with filters, grouped results and stable keys.
3. Apply splat expressions correctly and know why for_each maps require explicit for expressions.
4. Normalize nested configuration using flatten, merge, distinct, sort, keys, values, zipmap, setproduct and lookup.
5. Produce stable, reviewable for_each resource addresses without index churn.
6. Detect invalid/duplicate identifiers, missing ownership, excessive workload counts and risky changes before apply.
7. Execute no-cloud Terraform and Python automated tests; collect sanitized SRE/DBRE change evidence.

## 1. Architecture

~~~text
environment .tfvars.json + typed nested object inputs
                    |
          input validation / types
                    |
      for expressions / flatten / merge
                    |
    canonical keyed service × zone matrix
                    |
       terraform_data[stable keys]
                    |
        plan JSON + preflight policy
                    |
      approved apply -> state -> audit
~~~

Transformation code is infrastructure logic. A wrong key can cause replacement; a wrong filter can silently omit a workload. The result must be deterministic, reviewed and independently validated.

## 2. Collection semantics and conversions

| Type | Meaning | Operational implication |
|---|---|---|
| list(T) | Ordered homogeneous values | Index positions matter |
| tuple([T...]) | Ordered, possibly heterogeneous | Explicit shape |
| set(T) | Unordered unique elements | No stable index; sorting needed for presentation |
| map(T) | String-keyed homogeneous values | Stable keys for for_each |
| object({...}) | Named attributes with declared types | Best for nested input contracts |

Terraform automatically converts compatible types when a declared constraint requires it. Object conversion can discard extra attributes. Converting a set to a list loses the original insertion order. Terraform orders strings lexically during this conversion, but other element types can have arbitrary order. Use sort(tolist(...)) for deterministic strings. Avoid implicit type conversion in production-sensitive policy logic.

~~~hcl
locals {
  zones       = sort(tolist(toset(var.zones)))
  identifiers = distinct(["api", "worker", "api"])
  owner_tags  = merge(var.tags, { owner = var.owner, environment = var.environment })
}
~~~

## 3. for expressions

Check each zone and tag value individually. A null zone must produce a variable diagnostic even when a function inside the condition cannot accept null. The lab uses `try` to turn that evaluation error into a failed condition.

For this create-only lab, compare `change.after` with [the JSON unknown-value mask](https://developer.hashicorp.com/terraform/internals/json-format). A nested true under `after_unknown.input` leaves an input unresolved. Reject it, an unknown replacement trigger, or a non-null `triggers_replace`. Computed `id` and `output` can remain unknown. These restrictions belong to this lab policy.

Square brackets produce a tuple and braces produce an object. Terraform can convert these results to compatible lists or maps. Iterating a map visits keys in lexical order.

Tuple transformation

~~~hcl
[for name, service in var.services : upper(name) if service.enabled]
~~~

Object transformation

~~~hcl
{ for name, service in var.services : name => service.replicas if service.enabled }
~~~

Grouped object values use the ellipsis grouping operator, for example:

~~~hcl
{ for name, service in var.services : service.tier => name... }
~~~

Grouping is intentional: ordinary object for expressions fail on duplicate keys. Never silently overwrite duplicate resource keys during normalization.

## 4. Splat expressions: capabilities and limits

Splat syntax such as `aws_instance.worker[*].id` is shorthand for projecting over a list, tuple or set-like sequence. It does **not** operate directly over a for_each resource map; instead write:

~~~hcl
[for key, item in terraform_data.workload : item.output.name]
~~~

A single non-null object can be treated as a one-element tuple by a splat, while null becomes an empty tuple; this is occasionally useful for optional dynamic nested blocks, but can obscure types. Prefer explicit conditional expressions for readability. For a keyed map, `values(terraform_data.workload)[*].output.name` projects the values in lexical key order. The projection loses the keys. Use a keyed object comprehension when identity matters.

## 5. Nested data transformation

This shortened example omits tags and environment fields. The lab defines a map of services and a list of zones. Each enabled service is expanded across every zone, then flattened into a list and re-keyed into a map. A key such as api@a is stable even if another service is added.

~~~hcl
locals {
  enabled_services = {
    for name, svc in var.services : name => svc
    if svc.enabled
  }
  workload_rows = flatten([
    for name, svc in local.enabled_services : [
      for zone in sort(distinct(var.zones)) : {
        key      = format("%s@%s", name, zone)
        name     = name
        zone     = zone
        tier     = svc.tier
        replicas = svc.replicas
      }
    ]
  ])
  workloads = { for row in local.workload_rows : row.key => row }
}
~~~

The plan shows proposed actions. The Python checker reads the same JSON variable file and reconstructs the expected records independently. With the initial plan option it also compares those records to the proposed resource inputs. Each record repeats the service replica count for one zone. The prod example contains six records of three replicas each, representing 18 replica placements if interpreted per zone. The lab creates only local records.

## 6. Advanced transformation toolbox

- **flatten:** reduce nested lists by one or more levels; does not flatten values nested in maps.
- **merge:** merge maps/objects, later arguments win; review precedence to avoid accidentally overriding mandatory owner/environment tags.
- **distinct / toset:** distinct preserves first occurrence order. A set discards order. Sort strings for presentation.
- **zipmap:** combine equal-length key and value sequences; the last value wins for a repeated key. Reject duplicates before building an identity map.
- **setproduct:** Cartesian product of input collections; useful for environment × region or service × zone, but watch combinatorial growth.
- **transpose:** invert a map of string lists to grouped keys.
- **lookup / try / can:** handle optional attributes and dynamic errors without masking required values.
- **jsonencode / yamlencode:** generate valid structured text; outputs and plans can still expose secrets.

## 7. Lab layout and prerequisites

~~~text
labs/chapter-018/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars.json
  environments/prod.tfvars.json
  transformation-policy.json
  validate_transformations.py
  test_validate_transformations.py
  run-preflight.sh
  .gitignore
~~~

Terraform >=1.5 or an approved compatible OpenTofu, Python 3.9+, Bash (WSL2 supported). Core resources use built-in terraform_data; no external provider, account, or billable infrastructure.

## 8. Lab A — Type and expression exploration

Start from a fresh checkout and empty local state with no injected CLI arguments. Use the same disposable Bash session throughout. The two .tfvars.json files replace the old pairs of HCL and JSON fixtures. Each file supplies environment, owner, zones, services and tags. For OpenTofu set IAC_CLI=tofu in the environment and use tofu consistently. Check JSON output compatibility before applying.

~~~bash
set -euo pipefail
cd infrastructure-as-code/labs/chapter-018
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform console -var-file=environments/dev.tfvars.json
~~~

In console, evaluate:

~~~hcl
sort(distinct(var.zones))
keys(var.services)
values(var.services)[*].tier
local.workload_rows[*].key
lookup(var.services, "missing", null)
[for name, svc in var.services : name if svc.enabled]
{ for name, svc in var.services : svc.tier => name... }
flatten([["api", "worker"], ["audit"]])
setproduct(["api", "worker"], ["a", "b"])
zipmap(["a", "b"], [1, 2])
merge({ owner = "unknown" }, { owner = var.owner })
~~~

Exit with `exit`. Expect zones a and b, service keys api and worker, tiers frontend and backend, four keys in service then zone order, and null for the missing key. Grouping includes both services in the console example. The lab groups only enabled services. The product has four pairs and the later owner wins in merge.

## 9. Lab B — Apply deterministic keyed resources

~~~bash
terraform plan -input=false -var-file=environments/dev.tfvars.json -out=chapter018.tfplan
terraform show -no-color chapter018.tfplan
terraform show -json chapter018.tfplan | python3 validate_transformations.py environments/dev.tfvars.json transformation-policy.json --initial-plan
~~~

Review the five creations. Expect `terraform_data.workload` instances keyed by api@a, api@b, worker@a and worker@b, plus `terraform_data.audit`. The initial checker accepts only these expected creations from empty state. It compares record identities and planned input values. It does not authorize changes to existing state or inspect every possible plan field. Use fictional data because JSON can reveal sensitive values. Stop if the checker fails or the reviewed scope differs.

~~~bash
terraform apply chapter018.tfplan
terraform state list
terraform output -json
rc=0
terraform plan -input=false -var-file=environments/dev.tfvars.json -detailed-exitcode || rc=$?
echo "plan_exit=$rc"
[[ "$rc" == 0 ]] || exit 1
terraform plan -input=false -var-file=environments/dev.tfvars.json -var='zones=["b","a"]' -detailed-exitcode
~~~

Both follow-up plans should exit 0. Exit 1 means an error and 2 means changes remain. Reordering the zones should leave keys and audit data unchanged.

## 10. Lab C — Transformation and change-control negative cases

~~~bash
python3 validate_transformations.py environments/dev.tfvars.json transformation-policy.json
python3 validate_transformations.py environments/prod.tfvars.json transformation-policy.json
python3 -m unittest -v test_validate_transformations.py
terraform plan -input=false -var-file=environments/prod.tfvars.json
for bad in 'zones=[]' 'zones=["a",null]' 'tags={team=null}' 'zones=["a","a"]' 'environment=production' \
  'services={api={enabled=false,tier="frontend",replicas=3}}' \
  'services={api={enabled=true,tier="frontend",replicas=2}}'; do
  if terraform plan -input=false -var-file=environments/prod.tfvars.json -var="$bad"; then
    echo "Unexpected success for $bad" >&2
    exit 1
  fi
done
~~~

The prod preview uses dev state. Never apply it. Verify the first six failures identify the invalid variable and the last identifies the production precondition. Unrelated errors do not count. Each services override replaces the entire map. The input checker alone cannot see CLI overrides. Its filename must match the environment. For Python checks without an installed engine use `bash run-preflight.sh --policy-only`.

The lab allows up to ten services and three unique zones, giving at most 30 workload records plus one audit record. At least one service must be enabled. Each enabled production record needs at least three replicas. A stricter policy cap or minimum applies to the Python checks only. These thresholds illustrate validation, and actual capacity needs separate review.

Preview a rename without editing the original variables.

~~~bash
terraform plan -input=false -var-file=environments/dev.tfvars.json \
  -var='services={api-v2={enabled=true,tier="frontend",replicas=2},worker={enabled=true,tier="backend",replicas=2}}'
~~~

Expect two old api addresses removed, two api-v2 addresses created, and an audit update. Do not apply. Disabling a service also removes its addresses. For an intentional rename, review a moved block for each old and new address pair and inspect any remaining changes to inputs.

## 11. Lab D — State and cleanup

~~~bash
terraform state list
terraform plan -destroy -input=false -var-file=environments/dev.tfvars.json -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Confirm the only deletions are the five original dev records before continuing.

~~~bash
terraform apply cleanup.tfplan
terraform state list
rm -f chapter018.tfplan cleanup.tfplan
git status --short
~~~

Expect no managed addresses. Keep state, saved plans, credentials and unredacted JSON out of Git. The local lab exercises data transformations only.

## 12. Production SRE/DBRE cases

**RDS/Aurora:** Expand approved database instances across AZs with stable IDs; reject duplicate IDs and destructive storage changes. Verify snapshots, PITR, RPO/RTO and cost before apply.

**PostgreSQL:** Derive replication topology maps without accidental duplicate instance keys; validate sync/async design, failover and connection pool impacts.

**Elasticsearch/OpenSearch:** Build index or data-node inventory from zone maps. Stable addresses reduce index churn. Provider changes can still force replacement, so validate storage IOPS, shard placement and heap sizing.

**EKS:** Build node-group × AZ maps and enforce max node counts, PDB and disruption constraints. Plan action review must catch replacement even if JSON policy passes.

**AKS:** Derive pool configurations by region/zone while verifying tenant, subscription, backend and cluster identity.

**Redis:** Expand shard/replica placements deterministically; validate failover and memory headroom, not only replica counts.

**Snowflake:** Group warehouses by cost center and owner; enforce size, suspend and grants through independent policy.

**Kafka/MSK:** Derive broker × AZ placement and inspect replication factor, quorum, partition leadership and maintenance sequencing.

## 13. Troubleshooting

| Symptom | Root cause | Safe response |
|---|---|---|
| Duplicate object key | Canonicalized keys collide | Reject input or use intentional grouping |
| Invalid for_each | Unknown/sensitive or unsupported keys | Use known, stable nonsensitive map |
| Index out of range | List length changed | Use keyed maps or validate bounds |
| Splat expression fails | for_each map not a sequence | Use explicit for expression |
| Unexpected replace | Key rename or index churn | Halt, inspect addresses, plan migration |
| Map merge loses owner | Later map overwrites tag | Set mandatory tags last |
| Too many resources | Cartesian product explosion | Enforce count and cost caps |
| Wrong ordering | Set/list conversion | sort deterministic strings |
| Missing workload | for expression filter excludes it | Inspect enabled flags and test |
| Plan differs after apply | Unstable inputs or drift | Inspect state, plan, backend and source |

## 14. Runbooks

**Transformation change review:** pin CLI/provider versions → verify input types → console-test representative expressions → run unit tests and policy → fmt/validate → inspect plan JSON and for_each addresses → SRE/DBRE approval → apply → SLO/cost checks.

**Unexpected replacement:** stop automation → compare prior/current keys → inspect moved block eligibility and provider identity → obtain approval → replan → stage and verify.

**Capacity incident:** preserve mitigation → compare generated topology to actual inventory → validate replica, AZ and disk/IOPS limits → reconcile safely → RCA/COA.

**Security exposure:** freeze apply → inspect generated grants/network CIDRs/tags → contain access → rotate leaked credentials → audit and remediate.

## 15. Acceptance and assessment

| Domain | Points |
|---|---:|
| Type and collection semantics | 15 |
| for/splat and grouping exercises | 20 |
| Stable key and idempotent plan | 20 |
| Automated tests and negative cases | 20 |
| Production runbooks and approvals | 15 |
| Cleanup and evidence hygiene | 10 |

Passing threshold 85/100, with zero critical failures (unreviewed production delete, secret leakage, missing data backup or unsafe lock bypass). Capture sanitized CLI versions, unit-test output, addresses, plan exit codes, owner approval and cleanup. **Tests are authored, not asserted as executed.**

## 16. Knowledge check

Why sort sets? How does grouping mode differ from normal object for? Why cannot splat project a for_each map directly? What does flatten do to maps? Why must keys be stable? What happens when merge arguments conflict? How do you limit setproduct explosion? Why does policy JSON not prove HCL correctness? How can an address rename cause replacement? What evidence does a DBRE need before apply?

> **Operational check.** An object comprehension requires unique result keys unless grouping mode is enabled. [For expressions](https://developer.hashicorp.com/terraform/language/expressions/for).

## References

- [Type constraints](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [For expressions](https://developer.hashicorp.com/terraform/language/expressions/for)
- [Splat expressions](https://developer.hashicorp.com/terraform/language/expressions/splat)
- [flatten](https://developer.hashicorp.com/terraform/language/functions/flatten)
- [setproduct](https://developer.hashicorp.com/terraform/language/functions/setproduct)
- [zipmap](https://developer.hashicorp.com/terraform/language/functions/zipmap)
- [distinct](https://developer.hashicorp.com/terraform/language/functions/distinct)
- [Resource iteration](https://developer.hashicorp.com/terraform/language/meta-arguments/for_each)
- [Plan JSON format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Inspecting a saved plan](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Address migrations](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Input checks and preconditions](https://developer.hashicorp.com/terraform/language/validate)

[← 017](017-terraform-local-values-expressions-functions-dynamic-configuration.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 018](../labs/chapter-018/) · [019 →](019-terraform-conditional-expressions-null-try-can-defensive-configuration.md)
