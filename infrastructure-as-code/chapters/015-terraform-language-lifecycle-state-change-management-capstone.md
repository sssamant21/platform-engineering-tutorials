# Chapter 015 — Terraform Language, Lifecycle, State and Change Management Capstone

[← 014](014-terraform-state-inspection-drift-detection-resource-address-management.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 015](../labs/chapter-015/) · [016 →](016-terraform-input-variables-type-constraints-defaults-validation.md)

**Part 03 — Terraform Language and Workflow (final capstone)** · **Audience:** SRE / DBRE / Platform Engineering · **Cost:** $0 core lab · **Status:** [See course evidence](../STATUS.md).

## Outcomes and assessment
Build, validate, plan, apply, inspect, audit, migrate, and destroy a local Terraform/OpenTofu workload. Demonstrate safe resource addressing, typed HCL, dependencies, drift triage, plan JSON policy, state protection, approval gates, and recovery. Passing requires an evidence package and a production change go/no-go assessment; publication alone is not execution.

## 1. Capstone architecture

~~~text
Git reviewed HCL (typed inputs, locals, for_each)
              |
      fmt / init / validate
              |
  Python policy + automated unit tests
              |
   saved plan -> JSON action inspection
              |
     owner + DBRE change approval
              |
      apply approved plan
              |
 state list / show / output / refresh-only
              |
 drift / address migration / recovery drills
              |
    destroy preview -> safe cleanup
~~~

### Separation of responsibilities
HCL expresses desired configuration. Providers perform reads/writes. State binds addresses to actual object IDs and may contain secrets. A plan describes proposed actions; a saved plan can contain sensitive values. CI validates, but human approval is still required for high-risk production database and cluster changes. State is **not** a backup of PostgreSQL, RDS, MongoDB or Elasticsearch data.

## 2. Theory synthesis: Chapters 011–014
**HCL:** Blocks, arguments, expressions, variables, locals, outputs, type validation, conditional expressions and for comprehensions. Use stable map keys and clear module interfaces.

**Graph:** Resource references create implicit dependencies; use explicit depends_on only when needed. for_each keys and count indices are part of state addresses. A rename without a moved block can cause delete/create proposals.

**Lifecycle:** init -> fmt/validate -> plan -> approval -> apply -> verify -> refresh-only review -> destroy. plan -detailed-exitcode returns 0 for no changes, 1 for errors and 2 for changes. A saved plan must be protected, tied to a reviewed commit/environment and regenerated when stale.

**State:** Compare desired Git, state and actual resources. Protect backends with encryption, versioning, locking and least privilege. State mv/rm/push, import and force-unlock are privileged operations. Prefer declarative moved blocks for refactoring.

**Change management:** Treat replacement and deletion as stop conditions until owner, DBRE, backup/restore and SLO gates are satisfied. A clean terraform validate or policy test is not proof that a production apply is safe.

## 3. Repository and prerequisites

An address move can carry `actions = ["no-op"]` and a `previous_address` in the same plan record. Inspect both fields before approving a refactor. The initial creation policy in this lab should reject the move preview.

~~~text
labs/chapter-015/
  versions.tf          CLI constraint
  variables.tf         typed inputs
  main.tf              built-in terraform_data resources
  outputs.tf           auditable outputs
  change-policy.json   example approval policy
  sample-plan.json     synthetic plan for offline testing
  capstone_policy.py   fail-closed plan and change-ticket validator
  test_capstone_policy.py automated unit tests
  run-preflight.sh     fixture tests and optional local CLI initialization
  .gitignore           state/plan/secrets exclusions
~~~

Prerequisites: Terraform >=1.5 or approved compatible OpenTofu, Python 3.9+, Git; Windows/WSL2, Linux or macOS. Core lab uses only built-in terraform_data; no cloud account or provider downloads. Start at the repository root in a fresh disposable checkout without existing state or variable overrides. The commands use Bash. Run them individually and stop on unexpected results. For OpenTofu, replace the executable name throughout and set `export IAC_CLI=tofu` for the wrapper. Verify plan JSON compatibility before proceeding.

## 4. Lab A — Build and validate a typed HCL workload
The seed stores the environment, replica count and owner. Both service instances read the seed environment. The audit reads that environment and the service keys. It also declares `depends_on` for the service collection. This ordering does not test application health.

~~~bash
cd infrastructure-as-code/labs/chapter-015
umask 077
set -o pipefail
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform plan -out=chapter015.tfplan
terraform show -no-color chapter015.tfplan
~~~

The wrapper runs synthetic checks, formatting, backend-disabled initialization and validation. Normal initialization then prepares the local backend. The wrapper exits nonzero if the selected engine is absent. Use `bash run-preflight.sh --policy-only` to run just the offline tests. Keep the saved plan private and wait for Lab B before applying.

## 5. Lab B — Policy review, approved apply and verification

The synthetic sample represents the first create plan. These checks can also run independently without the CLI.

~~~bash
python3 capstone_policy.py sample-plan.json change-policy.json
python3 -m unittest -v test_capstone_policy.py
~~~

Expect PASS and successful tests. Next, evaluate the actual Lab A plan. The dash reads JSON from standard input so no separate plaintext copy is needed. Keep pipefail enabled and stop on a nonzero pipeline status, even if the checker printed PASS.

~~~bash
set -o pipefail
terraform show -json chapter015.tfplan | python3 capstone_policy.py - change-policy.json
~~~

| Gate | Expected evidence |
|---|---|
| Initial scope | Four creates and no updates or deletes. Expect `terraform_data.seed`, `terraform_data.service["api"]`, `terraform_data.service["worker"]` and `terraform_data.audit` |
| Target | The plan environment input matches the staging ticket. Verify the workspace and backend independently |
| Changes | The exercise accepts single create, update or no-op actions for the four resources and both outputs. Reject both replacement orders and deletes |
| Approval | Production changes, including output-only changes, require approval. Database and RDS changes in production also require DBRE approval |
| Status | Reject reported errors, incomplete plans and unexpected address changes. A no-op plan can be inapplicable |

The policy supports a narrow subset of 1.x plan JSON. Optional status fields vary by engine version. It does not query live state, authenticate approvers, inspect every changed attribute or verify recovery evidence. The service classification and approval flags are fictional declarations. Production controls must independently bind the target, trusted service inventory, approvers and reviewed plan to the deployment. A policy pass alone cannot authorize execution.

Review the human-readable plan, verify staging and two replicas, and confirm the four expected creates. A saved plan executes immediately without a second prompt. After review, apply only the same approved file. Use JSON output only with the synthetic lab values.

~~~bash
terraform apply chapter015.tfplan
terraform output -json
terraform state list
status=0
terraform plan -detailed-exitcode || status=$?
echo "baseline_exit=$status"
~~~

Expect the four planned addresses, service names api and worker in lexical order and a staging audit record. Compare the state list manually with the approved inventory. The baseline status must be 0. Stop and investigate 1 for an error or 2 for unexpected changes.

## 6. Lab C — Change and drift investigation
~~~bash
status=0
terraform plan -var='replicas=4' -detailed-exitcode || status=$?
echo "changed_input_exit=$status"
terraform plan -refresh-only
terraform state show 'terraform_data.service["api"]'
~~~

Expected: changed input yields exit 2; refresh-only normally yields no remote drift because terraform_data is local. This exercise tests configuration difference and state inspection, **not true cloud drift**. Real drift requires authorized remote observation in an isolated environment.

## 7. Lab D — Address migration without replacement
Use the same disposable directory and baseline state from Lab B. Save copies of the original HCL outside this directory. Rename the seed resource label to `foundation` and update the references in the service and audit blocks. Then add the following block without changing its old address.

~~~hcl
moved {
  from = terraform_data.seed
  to   = terraform_data.foundation
}
~~~

Run `terraform validate`, `terraform plan` and `terraform state list`. Expect the plan to propose moving the binding without replacing the object. The state listing must still show seed because no migration has been applied. The baseline policy intentionally rejects a moved address. Keep this drill preview-only. Restore the original HCL, remove the temporary move and verify exit 0 with `terraform plan -detailed-exitcode`.

For an actual migration, use a separately reviewed migration policy covering the exact address transition. Test it in staging, apply the approved plan, compare object IDs and addresses before and after, and update the expected inventory. Do not edit raw state.

## 8. Lab E — Failure injection and recovery
Run negative tests only against synthetic JSON or a disposable copy:
1. Set both the synthetic plan environment and policy environment to `prod` without approval. Expect DENY. Changing only one should instead report a target mismatch.
2. Keep both targets at `prod`, set `service_kind` to `database` and `production_approved` to true. Leave DBRE approval false and expect DENY.
3. Add delete/create replacement action -> DENY.
4. Remove ticket ID or owner -> DENY.
5. Insert malformed plan action -> DENY.
6. Temporarily rename the worker key in the disposable initialized root. Inspect the proposed delete and create without applying. Restore the original key.
7. Simulate state lock contention by explaining how to identify the active writer; **do not** force-unlock a live backend.

Recovery: restore the fixture/configuration, rerun tests, inspect plan and record the root cause. Never treat a policy bypass as remediation.

## 9. Lab F — Destroy and verify cleanup
~~~bash
terraform plan -destroy -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

The normal change policy blocks deletion. Keep it unchanged. This separate cleanup is authorized only for the four disposable lab records after verifying the root, workspace, local state and exact destroy scope. If anything differs, stop. After review, execute the saved cleanup plan.

~~~bash
terraform apply cleanup.tfplan
terraform state list
git status --short --ignored
~~~

Expect an empty resource list. Remove both saved plans, protect any remaining state and backups and check that no generated artifacts are staged.

## 10. Production SRE/DBRE scenarios
**RDS/Aurora storage migration:** Replacement or instance-size change requires snapshot/PITR, maintenance, data integrity, cost and DBRE approval.

**PostgreSQL HA failover:** Terraform graph ordering does not replace controlled promotion, fencing, connection draining or replica-lag checks.

**Elasticsearch/OpenSearch performance:** Manual emergency IOPS/throughput change causes drift; preserve mitigation and reconcile only after latency and disk queue stabilize.

**EKS node groups:** Stable for_each keys, PDBs, AZ headroom and rollback determine safe rollout.

**AKS subscription separation:** Verify tenant/subscription, backend and workload identity independently of HCL environment labels.

**Redis HA:** Replica topology changes require failover testing, memory headroom and client retry validation.

**Snowflake access grants:** An update can revoke privileges without a delete action; add domain-specific access tests and owner approval.

**Kafka/MSK brokers:** Broker changes threaten quorum and partitions; validate maintenance sequencing, replica health and client error budgets.

## 11. Troubleshooting matrix
| Symptom | Cause | Safe response |
|---|---|---|
| fmt/validate fails | Invalid HCL/schema | Fix and rerun |
| plan exit 2 | Proposed changes | Review diff |
| plan exit 1 | Error | Inspect sanitized logs |
| Unexpected replacement | Address or immutable field changed | Halt, moved block or migration review |
| Policy DENY | Missing approval, destructive action | Correct change evidence, do not bypass |
| State lock error | Concurrent writer | Identify owner; coordinate |
| Wrong backend/account | Environment identity mismatch | Stop, verify scope |
| Refresh-only drift | Manual/API change | Classify and reconcile under change control |
| Saved plan stale | State changed after plan | Regenerate and reapprove |
| Apply partially fails | API/provider interruption | Freeze writers, inspect reality, recover |

## 12. Operational runbooks
**Standard change:** confirm owner/ticket/commit, toolchain, backend and identity -> fmt/validate/tests -> plan/policy -> DBRE review if stateful -> apply approved plan -> SLO/data verification -> audit.

**Destructive DB plan:** halt -> inspect resource addresses and actions -> verify backup/PITR/restore rehearsal -> decide migrate/reject -> regenerate plan -> approval.

**Drift incident:** stop conflicting automation -> preserve incident mitigation -> compare HCL/state/API -> owner decision -> reconcile after SLO stabilization -> RCA/COA.

**Partial apply:** prevent concurrent writes -> inspect state and remote resources -> restore service/data -> create new plan -> approve -> verify.

**Security exposure:** restrict leaked state/plan access -> rotate credentials where needed -> audit logs and runner identity -> remediate controls.

## 13. Acceptance rubric (100 points)
| Area | Points |
|---|---:|
| Typed HCL and graph correctness | 15 |
| fmt/init/validate/plan/apply | 15 |
| Idempotence and state inspection | 15 |
| Automated tests and policy negative cases | 20 |
| Drift/refactor investigation | 15 |
| DBRE approval, recovery and audit evidence | 15 |
| Cleanup and artifact hygiene | 5 |

**Pass:** 85+ with no critical failure. Automatic failure for unsafe production auto-apply, unreviewed destructive database plan, leaked secrets/state, bypassed locks or absent backup/restore strategy for data-impacting changes.

## 14. Evidence package
Capture sanitized CLI versions, Git commit, test summary, fmt/validate results, plan exit codes, resource addresses, moved-block plan, policy decisions, approval record, cleanup and incident runbook. Never attach raw state, plans, secrets or private keys to public issues.

## 15. Final knowledge assessment
Explain HCL references vs depends_on; count vs for_each; saved-plan trust; plan exit codes; state vs backup; refresh-only; moved blocks; state rm risks; DB replacement go/no-go; partial apply recovery.

**Worked decision.** With 90 points but no tested restore strategy for a proposed database replacement, the outcome is NO-GO. Record the blocking condition, assign a recovery owner and require fresh evidence before reassessment. An unexecuted exercise is pending. Record documentation review separately from hands-on acceptance.

### Official references

- [Planning modes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Saved plan execution](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Plan JSON structure](https://developer.hashicorp.com/terraform/internals/json-format)
- [JSON export](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Explicit dependencies](https://developer.hashicorp.com/terraform/language/meta-arguments/depends_on)
- [Map key ordering](https://developer.hashicorp.com/terraform/language/functions/keys)
- [Moving addresses](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Validation scope](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [OpenTofu planning](https://opentofu.org/docs/cli/commands/plan/)

> **Operational check.** Terraform returns map keys in lexical order. Do not infer deployment order from that list. [Map key ordering](https://developer.hashicorp.com/terraform/language/functions/keys).

[← 014](014-terraform-state-inspection-drift-detection-resource-address-management.md) · [Part 03](../README.md#part-03) · [Contents](../README.md) · [Lab 015](../labs/chapter-015/) · [016 →](016-terraform-input-variables-type-constraints-defaults-validation.md)
