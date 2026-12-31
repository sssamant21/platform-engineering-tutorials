# Chapter 022 — Terraform Provider Dependencies, Implicit and Explicit Resource Graphs and Lifecycle Ordering

[← 021](021-terraform-provider-configuration-aliases-version-constraints-authentication.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 022](../labs/chapter-022/) · [023 →](023-terraform-data-sources-external-dependencies-cross-module-data-flow.md)

**Part 05 — Providers and Dependencies** · **SRE/DBRE practical tutorial** · **No-cloud lab** · **Status:** [See course evidence](../STATUS.md).

## 1. Learning outcomes

Explain Terraform's dependency directed acyclic graph (DAG), infer edges from expression references, distinguish explicit depends_on from implicit dependencies, understand provider initialization and data-source reads, analyze lifecycle ordering and replacements, inspect terraform graph and plan JSON, write automated graph-policy tests, and design safe production sequencing and recovery.

## 2. Architecture and mental model

~~~text
HCL + module inputs + provider configurations
                 |
       static reference analysis
                 |
        dependency graph (DAG)
                 |
   provider setup + data reads + refresh
                 |
        plan actions and ordering
                 |
     approved apply / state changes
                 |
  post-apply verification and audit
~~~

Terraform graph nodes represent resource instances, data reads, provider configurations and other internal operations. Edges encode dependencies; Terraform can schedule independent nodes concurrently (subject to parallelism and provider behavior). **File order is not execution order.** Terraform graph is not a universal business-workflow engine: external readiness (DNS propagation, database recovery, application health) often requires separate probes, retries and orchestration.

In this chapter A → B means A precedes B during creation. Terraform DOT commonly draws the opposite arrow, from dependent to prerequisite. For example, application points to database. During a full teardown the application must normally be removed before its database. A replacement can use separate create and destroy nodes, so inspect the operation being planned. In the lab's JSON policy, edges are explicitly modeled as `{"before":"database","after":"application"}` to remove ambiguity.

## 3. Implicit dependencies

In this lab, trace the input references from the database through the application to monitoring. The final audit record gets its ordering from `depends_on`. The initial-create checker rejects separate action invocations and unexpected address metadata, including empty move markers. A graph alone cannot establish the caller’s identity.

Terraform infers an edge when an expression references another managed resource's attribute:

~~~hcl
resource "terraform_data" "database" {
  input = { name = "db" }
}
resource "terraform_data" "application" {
  input = { database_name = terraform_data.database.output.name }
}
~~~

The application depends on the database because of the reference. Prefer meaningful attribute references over manually forcing depends_on; this makes the contract visible and often allows more precise planning. A module output carries the dependencies of its expression and any explicit depends_on. An output that only echoes an input does not automatically depend on everything in the module. The short examples in Sections 3 and 4 illustrate syntax separately from the complete lab.

## 4. Explicit depends_on

~~~hcl
resource "terraform_data" "audit" {
  input      = { change_ticket = var.change_ticket }
  depends_on = [terraform_data.application]
}
~~~

Use depends_on only when a real dependency exists but cannot be represented by a direct expression, such as an IAM permission required before another operation. Overuse creates coarse edges, unnecessary unknown values and slower plans. At module level, depends_on may conservatively affect all child resources and data reads. It does not guarantee an external service has become healthy or replicated.

## 5. Data sources and ordering

Data sources read existing objects and normally run during planning when inputs are known and no dependency forces deferral. A data source depending on a changing resource can be deferred until apply, producing unknown outputs in the plan. This can cause surprising diffs or invalid for_each keys. Never assume a data source's result is a fresh readiness signal without checking provider semantics. Avoid cycles where resource A depends on a data source that indirectly depends on A.

## 6. Provider configuration dependencies

Provider configurations select credentials, region and endpoints. A resource depends on its selected provider configuration being available. Provider aliases control **which** configuration handles the resource; they are not an ordering mechanism. When configuring Kubernetes/Helm providers from newly created clusters, carefully separate bootstrap and workload phases if provider initialization or plan-time API access cannot succeed before the cluster exists.

## 7. Lifecycle meta-arguments and replacement

| Feature | Meaning | Caution |
|---|---|---|
| create_before_destroy | Request replacement ordering with new object first | May fail for unique names/quotas; behavior propagates to dependencies |
| prevent_destroy | Block destroy plans for protected resources | Removing configuration can remove the guard; not a backup |
| ignore_changes | Ignore configured remote changes during update planning | Can conceal important drift |
| replace_triggered_by | Replace when referenced managed object/attribute changes | Can cascade replacement |
| precondition / postcondition | Validate assumptions and outcomes | Not substitute for production health checks |

In the supported Terraform 1.x lab, lifecycle rules that shape the graph are evaluated early. Use literal booleans for create_before_destroy and prevent_destroy. Conditions in preconditions and postconditions can use expressions. A failed postcondition can stop dependent operations after a change has already occurred. It does not undo that change. For a replacement triggered by a variable, use a managed terraform_data record to represent the change. A plain variable alone cannot be a replace_triggered_by target. Never set create_before_destroy without checking capacity, naming constraints, database replication and application compatibility. prevent_destroy is a guardrail, not a permanent protection boundary. Do not use ignore_changes to suppress security-relevant drift.

## 8. Graph analysis commands

Use the commands in Lab A from the lab directory. Current Terraform versions show a simplified resource graph by default. Older versions and operation-specific graphs may show provider and internal nodes. Use `terraform graph -type=plan` for the more detailed planning graph and inspect `terraform graph -help` for available options. Graphviz can turn the DOT file into an SVG.

The order of `resource_changes` entries in plan JSON does not determine execution order. Inspect each address, its actions, and `change.after_unknown`. Both `["delete","create"]` and `["create","delete"]` describe replacements. Graph inspection answers which dependencies exist. Plan review answers which changes are proposed. Neither measures application readiness.

## 9. Hands-on lab: files and prerequisites

~~~text
labs/chapter-022/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  dependency-policy.json
  dependency-graph.json
  sample-plan.json
  graph_policy.py
  test_graph_policy.py
  run-preflight.sh
  .gitignore
~~~

Requires Terraform >=1.5 or compatible OpenTofu, Python >=3.9, Bash/WSL2 and optionally Graphviz. All resources use the built-in Terraform provider. No external provider or cloud credentials are needed. Use a disposable checkout, empty local state and a single Bash session. For compatible OpenTofu builds, export IAC_CLI=tofu and use tofu consistently. Check JSON compatibility first. Stop if the provider identifier or configuration format differs.

### Lab A — Initialize and inspect

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-022
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform graph > graph.dot
if command -v dot >/dev/null; then
  dot -Tsvg graph.dot -o graph.svg
fi
terraform plan -input=false -out=chapter022.tfplan
terraform show -no-color chapter022.tfplan
terraform show -json chapter022.tfplan | python3 graph_policy.py dependency-graph.json - dependency-policy.json
~~~

Stop unless the plan shows exactly five creations and the policy accepts the saved plan. Inspect the graph against this table. The first three links are implicit. The final link is explicit because the audit record consumes no monitoring output.

| Prerequisite | Dependent | Evidence in main.tf |
|---|---|---|
| foundation | database | foundation.output.environment |
| database | application | database.output.name |
| application | monitoring | application.output.name |
| monitoring | audit | depends_on |

Review the dev environment, owner and change ticket separately. These local records do not run databases, monitoring or readiness checks. Applying a saved plan skips interactive confirmation. Continue only after approval.

~~~bash
terraform apply chapter022.tfplan
terraform state list
terraform output -json
rc=0
terraform plan -input=false -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expect five addresses and exit 0. An error returns 1 and changes return 2. The second plan is checked by exit code because the initial creation policy rejects no-ops.

### Lab B — Policy and automated tests

~~~bash
python3 graph_policy.py dependency-graph.json sample-plan.json dependency-policy.json
python3 -m unittest -v test_graph_policy.py
bash run-preflight.sh --policy-only
~~~

The sample is reduced synthetic JSON. The checker compares the five-node manifest with a fixed teaching policy, then checks the five distinct create actions and the input references and depends_on entries in the root configuration. It treats the resource list as unordered. This comparison covers only the direct dependencies in this lab. It cannot analyze arbitrary modules, locals, provider behavior, hidden dependencies, exact input values or runtime health. Review DOT and the real saved plan independently.

Full preflight requires the selected CLI. Policy-only mode runs offline tests without generating a Terraform graph. Never substitute a successful sample check for review of a saved plan.

### Lab C — Inject dependency failures safely

1. In a fresh disposable directory copy only the four .tf files, the policy script, graph and policy JSON. Initialize with empty state and confirm the unmodified initial plan passes.
2. Change the application's database_name input to the literal `"db"`. Rebuild the DOT graph and saved plan. The database edge should disappear even though the eventual name is unchanged. Run the JSON check from Lab A and expect rejection. Restore the reference.
3. Add `depends_on = [terraform_data.audit]` inside foundation. Verify validation or planning fails with a cycle diagnostic, then remove the edit. A failed plan cannot be approved.
4. The core has no data source. For a tabletop exercise, consider a data source with known arguments and a broad dependency on a changing module. Explain how deferring its read could leave downstream values unknown. Contrast this with a direct dependency on a stable attribute.
5. Run the two negative cases below in the original lab. The script mutates only in-memory copies. The first case must report a cycle and the second must reject a replacement.

~~~bash
python3 - <<'PYTEST'
from test_graph_policy import GRAPH, PLAN, POLICY, validate
from copy import deepcopy
graph = deepcopy(GRAPH)
graph["edges"].append({"before": "audit", "after": "foundation"})
plan = deepcopy(PLAN)
plan["resource_changes"][0]["change"]["actions"] = ["delete", "create"]
for errors, reason in [(validate(graph, PLAN, POLICY), "cycle"),
                       (validate(GRAPH, plan, POLICY), "only initial creates")]:
    if not any(reason in message for message in errors):
        raise SystemExit("Expected rejection missing")
    print("Expected rejection confirmed", reason)
PYTEST
~~~

Do not apply a modified plan. Keep all failure injection away from shared backends.

### Lab D — Lifecycle and replacement tabletop

Discuss a PostgreSQL/RDS replacement: if create_before_destroy is set, can both instances coexist under naming, IP, quota and cost constraints? Is replication/cutover required? Does a backup restore prove RPO/RTO? Explain why Terraform ordering alone cannot guarantee zero downtime. For Elasticsearch data nodes, consider shard relocation and disk headroom; for EKS, review PodDisruptionBudgets and node rollout capacity. For a simple full teardown expect audit, monitoring, application, database and foundation in that order. A provider operation completing still requires separate service-level verification.

### Lab E — Cleanup

~~~bash
terraform plan -destroy -input=false -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Review the five deletions separately from the initial creation policy. Proceed only for the disposable local records.

~~~bash
terraform apply cleanup.tfplan
terraform state list
rm -f chapter022.tfplan cleanup.tfplan graph.dot graph.svg
git status --short
~~~

Expect empty state. Keep state, saved plans, raw plan JSON and generated graphs out of Git. Retain only reviewed, sanitized evidence.

## 10. Production SRE/DBRE scenarios

**RDS/Aurora:** Network/subnets/security groups → cluster → instances → application connections; require backups, KMS, PITR and cutover sequencing. A graph edge cannot ensure replication catch-up.

**PostgreSQL:** Role grants, extensions, parameter groups and replicas require operational ordering; validate WAL and failover health outside Terraform.

**Elasticsearch/OpenSearch:** Data-node replacement depends on storage and networking but also requires shard relocation, capacity and search-latency gates.

**EKS:** IAM/OIDC/VPC dependencies precede cluster/node-group and Kubernetes workloads. Provider initialization may require two-stage provisioning.

**AKS:** Resource group, identity, subnet and cluster dependencies; ensure correct subscription and staged node-pool changes.

**Redis:** Network and cluster dependencies plus replica sync and client failover checks; do not assume provider success means data is safe.

**Snowflake:** Roles/warehouses/grants have dependencies; protect grants and data access during changes.

**Kafka/MSK:** VPC/subnets/security groups → brokers → topic/client configs; replication, broker health and consumer lag require independent checks.

## 11. Troubleshooting

| Symptom | Cause | Response |
|---|---|---|
| Cycle detected | Reverse/recursive references | Inspect graph; break architectural cycle |
| Resource not found | Bad address/reference | Fix HCL reference |
| Data read deferred | Changing upstream dependency | Inspect plan unknowns and dependencies |
| Unexpected replacement | Immutable attribute/lifecycle | Stop, review change and recovery |
| Too many unknowns | Broad depends_on | Replace with precise references |
| Provider configure fails | Cluster/API not ready | Stage bootstrap and workload |
| Apply hangs | API/readiness timeout | Inspect provider logs and remote health |
| Parallel changes overload API | High parallelism/rate limits | Bound concurrency, retry safely |
| prevent_destroy fails | Protected resource replacement | Review migration; do not bypass casually |
| create_before_destroy fails | Quota/name collision | Plan capacity and cutover |
| Drift hidden | Overbroad ignore_changes | Remove masking and reconcile |
| State lock held | Concurrent apply | Coordinate; never blindly force-unlock |

## 12. Operational runbooks

**Graph change review:** pin CLI/provider versions → fmt/validate → inspect graph → compare plan addresses/actions → check data reads and unknowns → SRE/DBRE approval → apply reviewed plan → verify health/SLOs.

**Cycle incident:** stop pipeline → identify shortest cycle and implicit/explicit edges → remove inappropriate edge or split bootstrap stages → validate → replan → review.

**Replacement/ordering incident:** halt → preserve data and state → inspect lifecycle, quotas, backups and cutover plan → remediate in staging → obtain production approval.

**Partial apply:** prevent concurrent writers → inspect actual cloud state and Terraform state → prioritize service/data recovery → reconcile with fresh approved plan → RCA/COA.

**Provider bootstrap:** verify identity and endpoint → stage cluster creation separately → configure workload provider with known endpoint → verify access and rollout.

## 13. Acceptance rubric (100 points)

| Dimension | Points |
|---|---:|
| DAG, implicit/explicit dependencies | 20 |
| Data sources/provider sequencing | 15 |
| Lifecycle/replacement reasoning | 20 |
| No-cloud lab and plan evidence | 15 |
| Automated graph policy and negative tests | 20 |
| Runbooks, cleanup and audit | 10 |

Pass 85+ and zero critical violations. Capture sanitized CLI version, graph screenshot/DOT, plan action review, test results, idempotence exit code and cleanup. **Tests are authored, not claimed executed.**

## 14. Knowledge check

Why does HCL file order not define apply order? When is depends_on necessary? What causes deferred data reads? Why can a module-level depends_on be costly? What does create_before_destroy actually guarantee? Why is prevent_destroy not a backup? How can ignore_changes mask security drift? Why does a provider alias not imply dependency ordering? How do you investigate cycles? What external readiness evidence is required before DB cutover?

> **Operational check.** A broad depends_on can make plans more conservative and defer otherwise knowable values. [Explicit dependencies](https://developer.hashicorp.com/terraform/language/meta-arguments/depends_on).

## References

- [Dependency graph construction](https://developer.hashicorp.com/terraform/internals/graph)
- [Graph command](https://developer.hashicorp.com/terraform/cli/commands/graph)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Explicit dependencies](https://developer.hashicorp.com/terraform/language/meta-arguments/depends_on)
- [Lifecycle rules](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Data sources](https://developer.hashicorp.com/terraform/language/data-sources)
- [Expression references](https://developer.hashicorp.com/terraform/language/expressions/references)
- [Built-in terraform_data](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Planning](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Inspecting saved plans](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Provider configuration](https://developer.hashicorp.com/terraform/language/block/provider)
- [Terraform 1.5.7 configuration JSON implementation](https://github.com/hashicorp/terraform/blob/v1.5.7/internal/command/jsonconfig/config.go)

[← 021](021-terraform-provider-configuration-aliases-version-constraints-authentication.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 022](../labs/chapter-022/) · [023 →](023-terraform-data-sources-external-dependencies-cross-module-data-flow.md)
