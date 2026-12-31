# Chapter 012 — Terraform Resource Blocks, Data Sources, Meta-Arguments and Dependency Graph

[← 011](011-terraform-configuration-language-blocks-arguments-expressions-hcl-syntax.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 012](../labs/chapter-012/) · [013 →](013-terraform-plan-apply-refresh-destroy-execution-lifecycle.md)

**Part 03 — Terraform Language and Workflow** · **Audience:** SRE / DBRE / Platform Engineering · **Cost:** $0 for core lab · **Status:** [See course evidence](../STATUS.md).

## Learning outcomes
Explain managed resources vs data sources; provider/resource addressing; implicit and explicit dependencies; graph planning and destroy ordering; lifecycle, count, for_each, depends_on and provider meta-arguments; safely review replacement, drift and graph cycles. Execute a no-cloud Terraform/OpenTofu lab and automated policy tests.

## 1. Architecture: desired state and dependency graph
Terraform loads all .tf files in a root module, evaluates references, builds a dependency graph, compares state and configuration, and proposes operations. A plan is not a command execution trace: unknown values and provider behavior may affect the final operation.

This teaching diagram points from prerequisite to dependent. It expands both instances for clarity.

```mermaid
flowchart TD
    S["Seed"] --> A["Service · api"]
    S --> W["Service · worker"]
    S --> D["Audit"]
    A --> D
    W --> D
    A --> R["Output · service_records"]
    W --> R
    D --> O["Output · audit_record"]
```

Both service instances and the audit read the seed environment directly. The service instances can proceed independently after the seed. The audit reads service names from the input map, which creates no dependency on the service resources. Its explicit `depends_on` adds that ordering. The audit records metadata only. A dependency cannot prove that an application is healthy.

An expression reference such as terraform_data.seed.output establishes an **implicit dependency**. Explicit depends_on is justified when a real ordering requirement cannot be expressed through data flow. Overuse makes plans conservative and reduces concurrency.

## 2. Resource and data blocks
A resource block declares a managed object and has a resource type and local name:

~~~hcl
resource "terraform_data" "example" {
  input = { owner = "platform-sre" }
}
~~~

A data block reads information through a provider, generally without managing its lifecycle:

~~~hcl
data "aws_caller_identity" "current" {}
~~~

The AWS example is illustrative only: it requires the AWS provider and suitable credentials. Data sources can be evaluated during plan or deferred until apply when their inputs depend on values not yet known. Data lookups can fail due to permissions, missing objects, network outages, or API throttling. Reading a data source does not imply Terraform owns that object.

Resource address examples include `terraform_data.seed`, `terraform_data.service["api"]` and `module.network.aws_subnet.private["a"]`. The lookup above is addressed as `data.aws_caller_identity.current`. Addresses identify state bindings. Changing count indices or for_each keys can cause replacements even when resource settings are similar.

## 3. Meta-arguments and operational tradeoffs

Check the action on each address in the rename exercise. The service key identifies the instance, while the same string inside `input.name` is stored data. Moving the binding preserves identity but still leaves an input update.
| Meta-argument | Purpose | Failure mode / safety control |
|---|---|---|
| count | Create indexed instances | List reordering or index shift causes churn |
| for_each | Create instances keyed by a map or set of strings | Key rename changes addresses; prefer stable keys |
| depends_on | Explicit dependency edge | Unnecessary broad edges and unknown values |
| lifecycle.create_before_destroy | Replacement ordering | Quota, name uniqueness, cost spikes |
| lifecycle.prevent_destroy | Block planned destruction | Does not prevent out-of-band deletion or deletion after removing block |
| lifecycle.ignore_changes | Disregard specified attributes when planning updates | May conceal emergency/manual drift |
| lifecycle.replace_triggered_by | Force replacement on tracked change | Cascading replacement risk |
| provider | Select configured provider alias | Wrong cloud account/subscription |
| providers (module) | Pass provider configurations | Identity isolation errors |

Choose either `count` or `for_each` on a block. The count or the instance keys must be known before remote operations. Sensitive values cannot identify `for_each` instances because the keys appear in addresses. Map values may contain attributes that become known later.

**Lifecycle rules.** Terraform processes graph-shaping settings early. Use literal booleans for `prevent_destroy` and `create_before_destroy`. Other rules have specific syntax. For example, `ignore_changes` takes attribute paths or `all`, and `replace_triggered_by` takes managed resource references. Preconditions and postconditions accept expressions. A provider alias selects a configuration. Independently verify its credentials and backend.

## 4. Implicit, explicit and destroy dependencies
Resource B referencing resource A normally causes A to be created first and B to be destroyed first. The graph is not necessarily linear; independent resources may run concurrently. Use terraform graph to emit DOT for review (Graphviz optional). Avoid building brittle ordering with null_resource/local-exec sleeps or arbitrary time delays.

A dependency cycle such as A → B → A is invalid. Diagnose by examining mutual references, explicit depends_on, module outputs and provider configuration. Break the cycle through clearer resource boundaries rather than using -target as a permanent workaround.

## 5. Lab prerequisites
Terraform >=1.5 or an approved compatible OpenTofu, Python 3.9+, Git. Use Bash on Linux, macOS or WSL2 in a fresh disposable checkout. Begin at the repository root with no existing state or variable overrides. Run commands individually and stop on unexpected results. Substitute `tofu` for the executable throughout if choosing OpenTofu. No cloud account, credentials, external provider or charges required. Use one CLI consistently and keep local state disposable.

## 6. Lab A — Resource graph, stable keys and output
Inspect labs/chapter-012/main.tf, variables.tf and outputs.tf. The lab uses terraform_data (built-in provider) with a seed resource, keyed services and an audit resource that explicitly depends on all services.

~~~bash
cd infrastructure-as-code/labs/chapter-012
terraform fmt -check
terraform init
terraform validate
terraform plan -out=chapter012.tfplan
terraform show -no-color chapter012.tfplan
~~~

Expect four creates with no updates or destroys. Check the addresses below. Passing a saved plan to apply executes immediately, so stop on any discrepancy. Use JSON output only with synthetic values.

~~~bash
terraform apply chapter012.tfplan
terraform output -json
terraform state list
terraform plan -detailed-exitcode
~~~

Immediately check `echo $?` in Bash or `$LASTEXITCODE` in PowerShell. Expect 0. With detailed exit codes, 2 indicates changes and 1 indicates an error.

| Address | Default input or result |
|---|---|
| `terraform_data.seed` | Environment staging, chapter 012 |
| `terraform_data.service["api"]` | Owner platform-sre, tier frontend |
| `terraform_data.service["worker"]` | Owner data-sre, tier backend |
| `terraform_data.audit` | Sorted service names api and worker |

Inspect `service_records.value` and `audit_record.value` in the JSON. Generate a local graph. The second command requires Graphviz.

~~~bash
terraform graph > graph.dot
dot -Tsvg graph.dot -o graph.svg
~~~

The default DOT view can group instances by resource block. Use state addresses to confirm individual instances. DOT dependency arrows can point toward prerequisites, opposite to the creation order illustrated above. Neither view establishes runtime health or timing.

## 7. Lab B — Count vs for_each and change risk
A count example is provided as commented teaching material in the tutorial; the canonical lab uses for_each with stable map keys.

~~~hcl
# Illustrative only: do not add alongside the canonical resources.
resource "terraform_data" "counted" {
  count = length(var.services)
  input = keys(var.services)[count.index]
}
~~~

In the same disposable root with Lab A state, preview a third service without applying. The supplied map replaces the entire default, so retain both original keys.

~~~bash
terraform plan -var='services={api={owner="platform-sre",tier="frontend"},batch={owner="data-sre",tier="backend"},worker={owner="data-sre",tier="backend"}}'
~~~

Expect one new service and an in-place audit update because the service name list changes. The original service addresses remain stable. In the illustrative count example, `keys` sorts lexically. Adding batch would shift worker from index 1 to index 2.

For a rename drill, temporarily rename the default key `worker` to `jobs` in `variables.tf` and run `terraform plan`. Expect the old instance to be removed and a new one created. Add the following temporary block to `main.tf` and replan.

~~~hcl
moved {
  from = terraform_data.service["worker"]
  to   = terraform_data.service["jobs"]
}
~~~

Expect the binding to move. The input name and audit list still change. Do not apply either preview. Restore both files to their original form and confirm the baseline plan is empty.

## 8. Lab C — Lifecycle safeguards and failure injection
The audit resource has `prevent_destroy = true`. With Lab A state still present, preview destruction.

~~~bash
terraform plan -destroy
~~~

Expect a nonzero exit and a diagnostic identifying the protected audit resource. Other errors do not satisfy the drill. Leave the protection in place until Lab E. The guard depends on the lifecycle rule remaining in configuration. It cannot prevent external deletion or recover data. Keep independent backups, deletion protection and access controls.

For a separate optional preview, add `lifecycle { replace_triggered_by = [terraform_data.seed] }` inside the service block only, then run `terraform plan -var='environment=dev'`. A seed change should trigger replacement of both services. Remove the temporary rule without applying and return to default inputs.

## 9. Lab D — Automated graph policy checks
The supplied graph_policy.py validates a fictional dependency inventory (graph.json), detecting duplicate IDs, missing references, cycles, prohibited prod auto-apply and production DB destroy without DBRE approval. It is not a Terraform graph parser and does not replace plan analysis.

~~~bash
python3 graph_policy.py graph.json
python3 -m unittest -v test_graph_policy.py
~~~

Expect PASS and all tests passing. The JSON records direct prerequisites by ID. It simplifies the audit’s dependencies by omitting the transitive seed prerequisite already reached through both services. The inventory is separate from the actual Terraform graph.

Allowed node kinds are `metadata`, `service`, `audit`, `database` and `rds`. The exercise accepts `create`, `update`, `no-op`, `delete` and `replace`. Use JSON booleans for both flags. Production forbids automatic apply and requires DBRE approval for database or RDS deletion and replacement. Real CI must classify resources from a trusted inventory, verify the actual plan and authenticate approvals independently. A typed approval flag is only a simulation.

## 10. Lab E — Cleanup and acceptance
Only in the disposable lab, confirm the correct workspace and four Lab A addresses. Temporarily remove the audit lifecycle block, leaving the resource itself intact. Review the diff, then prepare the cleanup plan.

~~~bash
terraform validate
terraform plan -destroy -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Expect exactly four destroys. Normally the audit is removed before the two services and the seed last. Stop on any other scope. Applying the following saved plan does not ask for confirmation.

~~~bash
terraform apply cleanup.tfplan
terraform state list
~~~

Confirm an empty list. Restore the original lifecycle block, remove both saved plans and generated graph files, and protect any local state backups. Never remove a state binding to bypass protection.

## 11. Production SRE/DBRE scenarios
**RDS/Aurora:** create_before_destroy may not work for a uniquely named DB and could trigger expensive or destructive replacement. Stop, validate snapshot/PITR and DBRE cutover plan.

**Elasticsearch/OpenSearch:** Ignoring a storage throughput setting can hide a manual change to that setting from the proposed update. Check IOPS separately. Track drift explicitly and reconcile only after service SLOs recover.

**EKS:** for_each key rename can replace node groups; check PDBs, AZ capacity and safe migration before approving.

**AKS:** provider alias targeting a different subscription can manage the wrong cluster. Verify tenant/subscription, backend and workload identity.

**PostgreSQL:** dependency graph does not guarantee app schema readiness. Use controlled migrations and health gates rather than arbitrary sleeps.

**Redis:** count index changes can churn replicas and affect failover; prefer stable instance identity and maintenance windows.

**Snowflake:** data source lookup of an existing role does not manage grants. Review access and least-privilege changes separately.

**Kafka/MSK:** destroy ordering of security groups, subnets and brokers affects availability; preserve quorum and review planned changes.

## 12. Troubleshooting matrix
| Symptom | Cause | Safe response |
|---|---|---|
| Cycle: ... | Circular references/depends_on | Break mutual edge; redesign boundaries |
| Invalid for_each argument | Unknown keys or wrong collection type | Use known stable map/set keys |
| Reference to undeclared resource | Typo or module scope | Correct address and module output |
| Instance key missing | Renamed/deleted key | Review moved block/state migration |
| prevent_destroy blocks destroy | Lifecycle safeguard | Owner-approved config change before cleanup |
| Unexpected replacement | Immutable field/key/index drift | Halt and inspect plan |
| Data source not found | API permission/missing object | Check credentials, scope and resource existence |
| Excessive unknown values | Overbroad depends_on | Narrow dependencies |
| Provider alias mismatch | Wrong identity or account | Validate subscription/account/backend |
| Graph command fails | Configuration not initialized | init/validate and retry |

## 13. Operational runbooks
**Dependency review:** identify root module and owner → verify provider lockfile and separately pinned CLI → terraform validate → terraform graph → inspect plan addresses, create/delete/replace → review DBRE impact → approve → apply → monitor.

**Cycle recovery:** preserve error → locate references and explicit edges → break dependency in code → validate/plan → document change; avoid -target as routine repair.

**Destructive DB plan:** stop CI → verify identity/backend → compare state and resource address changes → confirm backup/PITR → owner+DBRE sign-off → schedule cutover or reject.

**Emergency drift:** record manual incident changes → stabilize SLO → reconcile HCL and state under change control → test → RCA/COA.

**State lock contention:** identify legitimate writer → wait or coordinate abort → never force-unlock without evidence and authorization.

## 14. Security, FinOps and acceptance
- [ ] Resource vs data-source semantics explained.
- [ ] for_each addresses and dependency graph reviewed.
- [ ] fmt/init/validate/plan/apply and no-change plan pass.
- [ ] prevent_destroy negative drill blocks deletion.
- [ ] Python policy tests pass and negative tests fail closed.
- [ ] Production replacements have owner/DBRE approval, recovery and cost assessment.
- [ ] Cleanup completed; state and plan files not committed.
- [ ] Lab evidence captured without secrets.

## 15. Knowledge check
Why does a data source not own its target? When does Terraform defer a data read? How do references create edges? When is depends_on needed? Why do count indices churn? How can moved blocks help? What are prevent_destroy limitations? Why can create_before_destroy fail for databases? What is a graph cycle? Why does a passing graph review not replace an approved plan?

### Official references

- [Lifecycle rules](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Keyed instances](https://developer.hashicorp.com/terraform/language/meta-arguments/for_each)
- [Explicit dependencies](https://developer.hashicorp.com/terraform/language/meta-arguments/depends_on)
- [Data source reads](https://developer.hashicorp.com/terraform/language/data-sources)
- [Graph output](https://developer.hashicorp.com/terraform/cli/commands/graph)
- [Saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Built-in resources](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Moving addresses](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Destroy plans](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Indexed instances](https://developer.hashicorp.com/terraform/language/meta-arguments/count)
- [Python graph validation](https://docs.python.org/3/library/graphlib.html)

> **Operational check.** Keys for for_each must be known before remote resource operations begin. [Keyed instances](https://developer.hashicorp.com/terraform/language/meta-arguments/for_each).

[← 011](011-terraform-configuration-language-blocks-arguments-expressions-hcl-syntax.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 012](../labs/chapter-012/) · [013 →](013-terraform-plan-apply-refresh-destroy-execution-lifecycle.md)
