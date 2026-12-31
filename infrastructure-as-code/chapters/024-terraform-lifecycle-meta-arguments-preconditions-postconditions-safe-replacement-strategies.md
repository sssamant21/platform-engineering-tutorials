# Chapter 024 — Terraform Lifecycle Meta-Arguments, Preconditions, Postconditions and Safe Replacement Strategies

[← 023](023-terraform-data-sources-external-dependencies-cross-module-data-flow.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 024](../labs/chapter-024/) · [025 →](025-terraform-providers-dependencies-lifecycle-production-capstone.md)

**Part 05 — Providers and Dependencies** · **Audience:** SRE, DBRE, Platform Engineering · **Core lab:** no cloud provider or billable infrastructure · **Status:** [See course evidence](../STATUS.md).

## Objectives

Explain `create_before_destroy`, `prevent_destroy`, `ignore_changes`, `replace_triggered_by`, preconditions, postconditions, and their limitations; inspect plan JSON for delete/replace actions; design fail-closed policy gates; perform safe local replacement simulations; and develop production change and rollback runbooks for stateful systems.

## 1. Production change architecture

~~~text
Git commit / approved identity / reviewed input
                    |
  HCL lifecycle and pre/postconditions
                    |
  terraform validate -> saved plan -> JSON
                    |
       policy and negative tests
                    |
       DBRE/SRE change approval
                    |
  apply exact reviewed plan / observe
                    |
   health, data and SLO verification
                    |
       audit / rollback decision
~~~

Lifecycle rules influence Terraform's resource graph and planned operations, but they cannot guarantee data integrity, health, capacity, or zero downtime. Always review cloud account/backend identity, backup/PITR evidence and restore readiness separately. A plan is not a backup.

## 2. Lifecycle meta-arguments

| Argument | Purpose | Production limitation |
|---|---|---|
| `create_before_destroy` | Request new object before old object is removed during replacement | Requires capacity and naming compatibility; propagation to dependencies may matter |
| `prevent_destroy` | Reject plans that destroy a protected resource while its configuration retains the rule | Removing the resource block removes the rule; not immutable protection |
| `ignore_changes` | Ignore selected remote differences during update planning | Can conceal configuration/security drift |
| `replace_triggered_by` | Trigger replacement when a referenced managed resource/attribute changes | May cascade disruptive replacements |
| `precondition` | Require an assumption before a resource operation | Must validate the actual safety property |
| `postcondition` | Require a condition after resource evaluation | Does not replace independent runtime verification |

Graph-shaping flags such as `create_before_destroy` and `prevent_destroy` use literal booleans. Terraform propagates create-before-destroy behavior to dependencies. This can increase peak capacity needs. When enabled, it also prevents destroy-time provisioners on that resource from running. `ignore_changes` still considers the specified values during creation. `replace_triggered_by` takes managed resource references. To trigger a replacement from a variable, use a managed `terraform_data` record to represent the change. Do not use `ignore_changes = all` to suppress unexplained drift. Terraform `check` assertions can emit warnings rather than block, so critical production invariants need hard gates.

## 3. Safe replacement reasoning

Inspect the sequence of actions in the saved plan. The release drill should show `["create", "delete"]` for the service and an update for the audit record. Both replacement orders require review. The lab rejects a claimed creation that also supplies a prior object, and rejects generated import configuration.

~~~hcl
resource "terraform_data" "service" {
  input            = { version = var.release }
  triggers_replace = var.release
  lifecycle {
    create_before_destroy = true
    precondition {
      condition     = var.replicas >= 2
      error_message = "at least two replicas are required"
    }
    postcondition {
      condition     = try(trimspace(self.output.version) != "", false)
      error_message = "release version must be nonempty"
    }
  }
}
~~~

This standalone snippet assumes a non-null release string and a numeric replica count. A change to `input` alone normally updates the record in place. A changed `triggers_replace` value requests replacement. The executable lab uses a different replica threshold for production. In the executable lab, `terraform_data` replacement is induced through `triggers_replace`. Terraform plan JSON exposes replacement as actions containing both `delete` and `create`, in an order affected by lifecycle rules. A replacement policy must not infer approval from ordering alone.

## 4. Preconditions, postconditions and unknowns

Preconditions can reference known input contracts and stop invalid plans early; if a value is unknown at plan time, evaluation may be deferred. Postconditions can validate resource results but do not prove application-level readiness, replication catch-up or recovery point objectives. A failed postcondition can block downstream work after the underlying change has occurred. Terraform does not automatically roll that change back. Inspect actual objects and state before retrying. A failed precondition can also occur after earlier graph operations. Use explicit types, guard nulls and make messages actionable. Avoid placing credentials or secrets in error messages.

## 5. Replacement, drift and downtime

Before replacement, answer: Is this stateful? Is the name unique? Is there capacity to coexist? Is the change destructive or only a pointer migration? Is the backup recent and restorable? Is rollback technically possible? What are RPO/RTO and application connection semantics? Does a migration require dual-write, replica sync, DNS TTL, traffic drain or client retry? A zero-downtime claim requires demonstrated cutover and rollback testing, not just `create_before_destroy`.

## 6. Lab files

~~~text
labs/chapter-024/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars
  environments/prod.tfvars
  lifecycle-policy.json
  sample-safe-plan.json
  sample-replace-plan.json
  lifecycle_policy.py
  test_lifecycle_policy.py
  run-preflight.sh
  .gitignore
~~~

Prerequisites: Terraform >=1.5 or compatible OpenTofu, Python >=3.9, Bash/WSL2. No external providers or cloud credentials.

## 7. Lab A — Establish a protected local baseline

Use a clean Bash session with no injected CLI arguments, workspace overrides, shared TF_DATA_DIR or variable overrides. The following commands copy only reviewed source and example inputs into fresh directories. Do not copy state. Keep the same session through cleanup. For a compatible OpenTofu build, export IAC_CLI=tofu and substitute tofu consistently. Verify plan JSON and provider identifiers before proceeding.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-024
bash run-preflight.sh
lab=$(mktemp -d)
for env in dev prod; do
  mkdir "$lab/$env"
  cp versions.tf variables.tf main.tf outputs.tf lifecycle_policy.py lifecycle-policy.json "$lab/$env/"
  cp "environments/$env.tfvars" "$lab/$env/input.tfvars"
done
cd "$lab/dev"
terraform init -input=false
terraform validate
terraform plan -input=false -var-file=input.tfvars -out=chapter024.tfplan
terraform show -no-color chapter024.tfplan
terraform show -json chapter024.tfplan | python3 lifecycle_policy.py - lifecycle-policy.json --initial
~~~

From empty state require exactly two creates, `terraform_data.service` and `terraform_data.audit`. Check the dev owner, ticket, release v1 and two replicas against input.tfvars. The audit service ID is normally unknown before creation. Stop if the scope differs or any check fails. Applying a saved plan skips interactive confirmation. Only continue after reviewing that exact plan.

~~~bash
terraform apply chapter024.tfplan
terraform state list
terraform output -json
rc=0
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expect both addresses and exit 0. Exit 1 means failure and 2 means changes remain. The postcondition compares the recorded release with the service input. The controls are simulated metadata. There is no backup service, encryption operation or cloud deletion protection in this lab.

## 8. Lab B — Replacement simulation

Continue in the same temporary dev directory. A second empty directory would plan creation instead of replacement. Keep the v1 state and override the release only for this preview.

~~~bash
terraform plan -input=false -var-file=input.tfvars -var='release=v2' -out=replace.tfplan
terraform show -no-color replace.tfplan
status=(0 0)
terraform show -json replace.tfplan | python3 lifecycle_policy.py - lifecycle-policy.json || status=("${PIPESTATUS[@]}")
[[ "${status[0]}" == 0 && "${status[1]}" == 3 ]] || exit 1
rm -f replace.tfplan
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode
~~~

Expect `["create","delete"]` for the service and `["update"]` for the audit because it references the new service ID. The audit guard permits this update. The policy must deny the replacement. Never apply this preview. With the override gone, the original plan should again exit 0. A reverse replacement is also denied but does not demonstrate the requested ordering.

## 9. Lab C — Hard safety conditions

Use the isolated production directory for previews only. First verify that the fictional production baseline plans successfully. Each subsequent override must fail specifically at the service precondition. A missing CLI or an unrelated provider error does not count.

~~~bash
(
  cd "$lab/prod"
  terraform init -input=false
  terraform plan -input=false -var-file=input.tfvars
  for bad in replicas=1 backup_enabled=false encryption_enabled=false deletion_protection=false; do
    if terraform plan -input=false -var-file=input.tfvars -var="$bad"; then
      echo "Unexpected success for $bad" >&2
      exit 1
    fi
  done
)
~~~

The subshell returns you to dev. With the audit guard still present, preview destruction without invoking destroy.

~~~bash
if terraform plan -destroy -input=false -var-file=input.tfvars; then
  echo "Audit protection did not block destruction" >&2
  exit 1
fi
~~~

Confirm the diagnostic names the audit resource and prevent_destroy. Stop on any other failure. The production precondition and audit guard protect different operations.

## 10. Lab D — Policy and tests

Run the following in a separate shell at the repository root. Keep the disposable lab session open for cleanup.

~~~bash
cd infrastructure-as-code/labs/chapter-024
python3 lifecycle_policy.py sample-safe-plan.json lifecycle-policy.json --initial
python3 -m unittest -v test_lifecycle_policy.py
bash run-preflight.sh --policy-only
~~~

These fixtures are reduced synthetic plans. Full preflight requires an installed CLI. The policy-only option runs offline fixture tests. The checker expects the two exact lab identities. It accepts only creates in initial mode. Ordinary mode also permits no-ops and policy-enabled updates. Both modes reject both replacement orders, deletions, unexpected addresses, drift, malformed action sequences and explicitly incomplete plans. It inspects selected resource metadata and actions only. It cannot prove input safety, backup availability, identity, approval or readiness.

| Checker exit | Meaning |
|---|---|
| 0 | Action policy passed |
| 1 | Policy denied the plan |
| 2 | Usage or JSON input error |
| 3 | Denied the specific Lab B service replacement and audit update |

## 11. Lab E — Cleanup

Return to the original disposable dev shell. Removing the audit block would leave an invalid reference in outputs.tf. Keep that block intact. Only after confirming the local backend, both addresses and the expected guard failure, change the single literal in the temporary dev copy. Never make this change in a shared checkout or against real infrastructure.

~~~bash
[[ "$PWD" == "$lab/dev" ]] || exit 1
terraform state list
python3 - <<'PYLAB'
from pathlib import Path
p = Path("main.tf")
text = p.read_text()
guard = "prevent_destroy = true"
if text.count(guard) != 1:
    raise SystemExit("Unexpected guard configuration")
p.write_text(text.replace(guard, "prevent_destroy = false"))
PYLAB
terraform validate
terraform plan -destroy -input=false -var-file=input.tfvars -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Cleanup is a separate, intentionally destructive lab operation outside the normal policy. Proceed only after reviewing exactly two deletions of the disposable records. If cleanup fails, preserve the directory and state until reconciled.

~~~bash
terraform apply cleanup.tfplan
remaining=$(terraform state list)
[[ -z "$remaining" ]] || exit 1
rm -f chapter024.tfplan cleanup.tfplan
printf 'Empty lab state verified. Temporary directory: %s\n' "$lab"
~~~

Retain sanitized evidence only. After confirming no managed objects remain, discard the private temporary lab directory according to local policy. Keep state, plans and raw JSON out of Git.

## 12. Production SRE/DBRE scenarios

**RDS/Aurora:** A forced replacement can destroy storage or sever clients. Require snapshots/PITR, replica sync, KMS compatibility, dual-running capacity, endpoint cutover and restore drill evidence.

**PostgreSQL:** Validate WAL, replication slots, failover topology, storage growth and connection pools before any parameter or instance replacement.

**Elasticsearch/OpenSearch:** Data-node replacement requires shard relocation, disk headroom, replica health and query SLO checks; `create_before_destroy` is insufficient.

**EKS:** Node group replacement must account for PDBs, draining, IP/instance quotas and rolling upgrade surge capacity.

**AKS:** Protect production node pools, identity and network resources; review subscription and node drain behavior.

**Redis:** Replacement/failover requires replication convergence, persistence policy, client retry and cache warming.

**Snowflake:** Warehouse and grant changes may affect availability, cost and privilege boundaries; inspect lifecycle drift rather than ignoring changes.

**Kafka/MSK:** Broker replacements require ISR/quorum checks, partition rebalance, consumer lag monitoring and rollback capacity.

## 13. Troubleshooting matrix

| Symptom | Likely cause | Response |
|---|---|---|
| Plan shows delete/create | Immutable field or trigger | Stop and review replacement |
| prevent_destroy error | Protected resource being removed | Confirm intended change; do not bypass casually |
| create_before_destroy failure | Name/region/quota conflict | Stage migration and capacity |
| precondition failure | Invalid production control | Correct reviewed input |
| postcondition failure | Resource output contract violated | Inspect actual state and provider result |
| Unexpected drift | External change or ignored attribute | Investigate source of truth |
| Plan succeeds but app unhealthy | Terraform != readiness | Restore service, verify SLO |
| Stale saved plan | State changed since planning | Replan and reapprove |
| Partial apply | API or process interruption | Reconcile state and remote objects |
| Policy denies replacement | Safety gate working | Submit reviewed migration or redesign |

## 14. Runbooks

**Normal change:** verify commit/account/backend -> check backups -> fmt/init/validate -> plan and policy -> review actions and downtime -> DBRE approval -> apply reviewed plan -> validate data, SLOs and cost.

**Replacement request:** freeze unrelated changes -> identify forced-replacement attributes -> calculate coexistence and migration capacity -> verify restore drill -> design cutover and rollback -> approve -> execute in window.

**Unexpected destruction:** stop pipeline -> preserve state/logs -> recover service and data -> verify backup integrity -> reconcile Terraform -> RCA/COA.

**Lifecycle guard bypass request:** reject ad-hoc removal -> require explicit owner/DBRE authorization and recovery plan -> stage test -> audit configuration diff and plan.

**Drift incident:** compare remote object, HCL, state and ignored fields -> classify authorized vs unauthorized -> remediate via reviewed plan.

## 15. Acceptance rubric (100 points)

| Category | Points |
|---|---:|
| Lifecycle semantics and constraints | 20 |
| Preconditions/postconditions | 15 |
| Replacement and downtime analysis | 20 |
| Executable no-cloud lab | 15 |
| Policy and negative tests | 20 |
| Runbooks and evidence hygiene | 10 |

Pass 85+ and no critical failure. Capture sanitized CLI versions, plan action evidence, denied replacement, policy test results, state cleanup and owner approval. **Authored tests are not execution evidence.**

## 16. Knowledge check

Why is prevent_destroy not permanent? When can create_before_destroy fail? Why is ignore_changes dangerous? What triggers replacement? What does a precondition block? What does a postcondition prove? Why are plan JSON actions more useful than console color? How do you restore a stateful DB after partial apply? Why is a check warning insufficient as a hard gate? What evidence supports a zero-downtime claim?

> **Operational check.** Removing a resource block also removes its prevent_destroy rule. Use a separate deletion control for critical data. [Lifecycle rules](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle).

## References

- [Lifecycle rules](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Conditions and failure timing](https://developer.hashicorp.com/terraform/language/validate)
- [terraform_data and triggers_replace](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Planning and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Inspecting plans](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Applying saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Input variables](https://developer.hashicorp.com/terraform/language/values/variables)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Version constraints](https://developer.hashicorp.com/terraform/language/expressions/version-constraints)

[← 023](023-terraform-data-sources-external-dependencies-cross-module-data-flow.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 024](../labs/chapter-024/) · [025 →](025-terraform-providers-dependencies-lifecycle-production-capstone.md)
