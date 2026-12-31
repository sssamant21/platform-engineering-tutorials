# Chapter 035 — Terraform Reusable Modules Production Engineering Capstone

[← 034](034-terraform-module-testing-mock-providers-ci-quality-gates.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 035](../labs/chapter-035/) · [036 →](036-aws-infrastructure-as-code-foundations-terraform-aws-provider.md)

**Part 07 — Reusable Modules · Final Capstone · Chapter 035/120**  
**Audience:** Platform Engineering, SRE, DBRE, DevSecOps and incident commanders  
**Prerequisites:** Chapters 001–034 · **Lab:** Terraform >=1.7, Python >=3.9, Bash; built-in `terraform_data` only

**Operational acceptance** — lab execution, provider integration, security review and production sign-off must be evidenced separately.

## 1. Capstone mission and success criteria

Design, release, test, deploy, observe and recover a reusable **network → database → application** Terraform module stack using governed interfaces, immutable release metadata, safe environment separation, native tests, CI gates and DBRE operational acceptance. The capstone integrates Chapters 031–034 into a single change-control workflow and produces a 100-point release readiness scorecard.

The capstone covers eight tasks.

1. Design typed, versioned module interfaces and output contracts.
2. Build three independently owned reusable modules and compose them without leaking implementation details.
3. Govern module release provenance, version constraints and source immutability.
4. Implement native Terraform tests, negative tests and Python plan-policy checks.
5. Promote a release through dev, staging and production gates with separate state and identities.
6. Detect unexpected replacements, broken contracts, disabled backups and unsafe release metadata.
7. Exercise rollback, incident escalation and DBRE/SRE acceptance runbooks.
8. Record auditable evidence and reject unsafe deployments.

## 2. Reference architecture

~~~text
PR + CODEOWNERS + source provenance
      |
      +--> formatting / terraform validate
      +--> native terraform test / negative tests
      +--> contract policy / plan JSON deny rules
      +--> SAST / dependency scan / approval
      |
Immutable module release catalog
      |
      +--> DEV root / isolated state / CI identity
      +--> STAGING root / isolated state / CI identity
      +--> PROD root / isolated state / CI identity / DBRE approval
                   |
                   v
       module.network (CIDR, environment, owner)
                   |
                   v
       module.database (network contract, replicas, backup, encryption)
                   |
                   v
       module.application (database contract, owner)
                   |
                   v
       SLO checks + DB backup restore evidence + audit record
~~~

Module boundaries are **not** state, access-control or security boundaries. Separate state/backends and cloud identities by environment. Root configurations own provider configuration and backend credentials; child modules own narrow interfaces. Terraform state may contain sensitive data, even when outputs are marked sensitive.

## 3. Theory: module architecture and contract evolution

For an initial dev creation, match each resource name, module path and instance key to its address. Reject generated import configuration and unexpected or unresolved replacement triggers. This is the policy for these lab records. Terraform supports replacement triggers in configurations that intentionally declare them.

Each module publishes a `contract` output containing `schema_version` and stable fields. Consumers accept typed objects, validate versions and environment identity, and depend only on declared outputs. Optional attributes should use safe defaults. A variable with `nullable = false` requires a non-null result. A declared non-null default can replace an explicit null. Validate nested values separately and use preconditions for cross-input invariants. None of these replaces real cloud IAM, encryption or recovery testing.

Use SemVer for release communication. Adding an optional input is typically compatible; removing an output, tightening validation or changing defaults may be breaking. A resource address change may require a reviewed `moved` block. A Git revert changes configuration, **not** database contents or Terraform state history.

## 4. Theory: version, registry and dependency governance

Registry modules use `source` plus `version`; Git modules use `source = "git::https://github.com/example/platform-modules.git//network?ref=0123456789abcdef0123456789abcdef01234567"`. The root provider lockfile pins provider selections, **not** child module releases. Use reviewed immutable releases, provenance verification, vulnerability scans, dependency ownership, release notes, approved major versions and consumer compatibility tests. Registry publication is separate from successful production promotion.

For Git, the catalog version is release metadata and the ref selects the checkout. For registry sources, pin the exact reviewed release and verify its origin. Module release versions and contract schema versions evolve independently. A provider lock file may be absent when only the built-in provider is used.

The executable lab uses local modules so it works without registry access. The release catalog is a **declared educational fixture**; it does not cryptographically verify a signature, published registry artifact or Git SHA.

## 5. Theory: test and delivery gates

The following checks cover different risks.

- HCL format and static validation.
- Native `.tftest.hcl` local apply assertions and negative `expect_failures` cases.
- Python policy tests for module ownership, release metadata, schema versions, dependency cycles, state isolation, backups and destructive actions.
- Plan JSON inspection: deny `delete` and replacement actions unless a separate reviewed production policy explicitly permits them.
- Disposable integration testing against actual providers.
- Production DBRE acceptance: snapshots/PITR, replication, data integrity, query health, failover, RPO/RTO and SLO checks.

CI must **fail closed** if a required test, approval, scanner or artifact is missing. Mocked provider tests and fixture flags are useful for fast feedback but cannot establish real infrastructure safety.

## 6. Hands-on lab directory

~~~text
labs/chapter-035/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  modules/network/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/database/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/application/{versions.tf,variables.tf,main.tf,outputs.tf}
  tests/{contracts.tftest.hcl,negative.tftest.hcl}
  fixtures/{release-safe.json,release-unsafe.json,plan-safe.json,plan-destructive.json}
  capstone-policy.json, capstone_gate.py, check_runs.py, test_capstone_gate.py
  ci/{github-actions.yml.example,gitlab-ci.yml.example}
  run-preflight.sh, runbook.md, acceptance.md, .gitignore
~~~

All Terraform resources are `terraform_data` and require no cloud account. The lab models infrastructure **contracts**, not real networks or databases.

## 7. Lab 1 — Bootstrap and static acceptance

Use a fresh disposable checkout on encrypted storage. Review the modules and tests first. Use one Bash session without cloud credentials, Terraform overrides, existing state or auto-loaded variable files. Start at the repository root.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-035
terraform version
terraform fmt -check -recursive
terraform init -input=false
terraform validate
terraform providers
~~~

Confirm only the built-in provider is required. Keep prod and staging inputs out of this dev root.

## 8. Lab 2 — Native contract and negative tests

~~~bash
terraform test -json | python3 check_runs.py
python3 -m unittest -v test_capstone_gate.py
~~~

Require six completed native runs and a passing summary. The positive run applies local terraform_data resources in test state to check computed IDs, schema versions, backup and encryption flags and audit data. Investigate any cleanup warnings. Two negative plans target root variables. Three select the database child as their test root and vary one production safeguard at a time. Confirm the expected resource precondition caused each rejection. A missing run or skipped test blocks preflight.

## 9. Lab 3 — Policy, release and plan gates

~~~bash
bash run-preflight.sh
~~~

Full preflight reruns the checks, verifies the synthetic release and separately rejects unsafe metadata and destructive actions. It inspects an initial dev plan and deletes that temporary plan. The optional `--policy-only` flag runs Python checks alone.

The gate compares exact module versions, owners, majors and sources against the exercise catalog. A change to the release manifest alone cannot approve a new major. The gate also checks schema versions, dependencies, target identity, state namespace and production declarations. The policy and fixtures share a repository. Protect policy changes independently and authenticate evidence against the specific revision and plan before any promotion.

The example pipelines run local checks. Configure required jobs, approval rules, secret scanning and real integration tests separately. Review the pinned CLI for compatibility and pin actions and images by reviewed immutable revisions before deployment.

## 10. Lab 4 — Disposable deployment and plan inspection

Use the same clean dev checkout. Keep the saved plan and its JSON private. Recheck this exact plan because preflight discarded its own copy.

~~~bash
[[ $(terraform workspace show) == default ]]
private=$(mktemp -d)
terraform plan -input=false -var-file=environments/dev.tfvars -out="$private/dev.tfplan"
terraform show -json "$private/dev.tfplan" > "$private/plan.json"
python3 capstone_gate.py --initial-dev "$private/plan.json"
terraform show "$private/dev.tfplan"
~~~

Review all proposed values. Continue only for the four expected local creations. Protect the plan from edits between review and apply.

~~~bash
printf '%s\n' module.application.terraform_data.application module.database.terraform_data.database \
  module.network.terraform_data.network terraform_data.audit > "$private/expected"
terraform apply "$private/dev.tfplan"
terraform state list | LC_ALL=C sort | diff - "$private/expected"
terraform output
terraform plan -input=false -var-file=environments/dev.tfvars -detailed-exitcode
~~~

Require exit 0 for the second plan. Exit 1 means error and 2 means changes. Stop on either. Verify both ID links and the change ticket.

The initial-dev mode checks plan format 1.2, expected variable values, built-in provider, inventory and creation actions. It cannot establish that every planned attribute is safe. The separate synthetic production exercise permits one database update and three no-ops. Its evidence flags and namespace are declarations. Never use those fixtures to authorize a deployment. The Python gate exits 1 for a denial and 2 for usage or input errors.

## 11. Lab 5 — Promotion simulation and change governance

Run this simulation using in-memory fixture copies. It exercises declared dev, staging and prod targets without connecting to them.

~~~bash
python3 -m unittest -v test_capstone_gate.CapstoneGateTests.test_simulated_promotion test_capstone_gate.CapstoneGateTests.test_colliding_targets test_capstone_gate.CapstoneGateTests.test_self_approval test_capstone_gate.CapstoneGateTests.test_recovery
~~~

For a separate approved rollout, follow these steps.

1. Inventory consumer roots, state backends, owners, module source revisions and provider lockfiles.
2. Record the release catalog SHA, change ticket, approval and environment.
3. Run all tests in dev and inspect the actual plan.
4. Re-run in staging with separate backend and credentials.
5. Require DBRE backup/restore evidence and maintenance window before production.
6. Compare planned address and replacement changes across environments.
7. Generate a fresh plan per environment. Bind approval to the exact release, inputs, backend, current state version and plan. Discard stale plans.
8. Validate service SLO, database replication, backups and audit trail after apply.

**Safety:** this repository does not configure real remote backends. Treat the promotion steps as a runbook, not as permission to apply production resources.

## 12. Lab 6 — Failure injection tabletop

| Injected failure | Expected control | Recovery |
|---|---|---|
| Registry tag moved | provenance/pin review | freeze, pin reviewed SHA |
| Output schema v2 introduced | consumer contract test | compatible release or migration |
| Database backup disabled | precondition/policy deny | restore backup setting |
| Production replicas reduced | precondition/policy deny | capacity review |
| Module dependency cycle | validation/policy deny | repair dependency graph |
| Replacement of stateful resource | plan gate deny | stop, DBRE impact review |
| Provider version mismatch | init/validate failure | resolve compatible constraints |
| Cross-environment state | policy deny | isolate backend and identity |
| Test job skipped | CI must fail closed | restore required job |
| Secrets exposed in logs | security incident | contain, rotate, audit |
| Apply succeeds but DB unavailable | runtime acceptance failure | DBRE incident runbook |
| Git rollback with changed state | drift/plan mismatch | reconcile with approved plan |

## 13. Production SRE/DBRE scenarios

**PostgreSQL/RDS/Aurora:** engine upgrades, replica topology and storage replacement require PITR/WAL verification, failover and read/write acceptance.  
**Elasticsearch/OpenSearch:** index/data tier changes require snapshots, shard health, latency and search correctness.  
**EKS/AKS:** node group/cluster module changes require PDB checks, workload readiness, persistent volume safety and rollback.  
**Redis:** verify persistence, failover and client reconnection.  
**Kafka/MSK:** inspect ISR, consumer lag, endpoint and ACL changes.  
**Snowflake:** verify least-privilege grants, query execution, warehouse cost and audit.  
**MongoDB:** verify replica quorum, backup restore and read/write continuity.

## 14. Troubleshooting decision tree

~~~text
CI failure?
  |-- fmt/validate --> syntax, types, provider/module constraints
  |-- terraform test --> assertion, unknown value, precondition
  |-- Python gate --> policy, provenance, plan actions, state isolation
  |-- integration --> provider auth, quota, connectivity, data behavior
  |-- post-apply --> service SLO, DB backup, replication, client health
  +-- ambiguous --> freeze promotion, capture evidence, escalate owner
~~~

Never disable a guard to make a red pipeline green. Preserve sanitized logs, exact tool versions, commit hashes, state lineage and approval evidence. Escalate production data risks to DBRE.

## 15. Production runbooks

**Release approval:** code owner review → contract and compatibility matrix → unit/native tests → real integration test → policy gate → immutable release → signed provenance → staging plan → production plan → DBRE approval → locked apply → SLO evidence.

**Unexpected delete/replace:** freeze pipeline → retain plan and state snapshot securely → identify resource address/provider change → assess backup and RPO → approve migration or revert change → fresh plan.

**Failed deployment:** stop concurrent applies → verify backend lock → preserve state → check actual resources and DB health → use reviewed rollback or forward-fix → validate data integrity. Never assume reverting Git restores data.

**Module compromise:** revoke credentials and publication rights → quarantine affected versions → inventory consumers → pin trusted source → inspect IAM and state access → rotate secrets → incident review.

**DR:** recover Terraform state only through approved backend procedures; separately restore actual database/application data, validate RPO/RTO, reconcile drift and confirm SLOs.

## 16. 100-point capstone acceptance

| Domain | Points |
|---|---:|
| Module architecture and typed contracts | 20 |
| Versioning, registry and provenance governance | 15 |
| Native tests, negative cases and policy gate | 25 |
| CI, state isolation and change approval | 15 |
| DBRE/SRE recovery, observability and runbooks | 15 |
| Audit evidence and rollback exercise | 10 |

Pass >=85, with **zero critical failures**: production destructive plan without approval, missing backup, secret leakage, cross-environment state, unverified module source, bypassed tests or false recovery claims. Record each criterion in `acceptance.md` with real evidence before declaring operational readiness.

## 17. Cleanup and next steps

Confirm the local dev root and exact inventory before planning cleanup.

~~~bash
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - "$private/expected"
terraform plan -destroy -input=false -var-file=environments/dev.tfvars -out="$private/cleanup.tfplan"
terraform show "$private/cleanup.tfplan"
~~~

Proceed only after reviewing exactly four local deletions.

~~~bash
terraform apply "$private/cleanup.tfplan"
terraform state list > "$private/remaining"
[[ ! -s "$private/remaining" ]]
~~~

Dispose of the private directory and disposable checkout, including state backups, under the retention policy. Keep raw plans and credentials out of logs and Git.

Part 07 content review and production acceptance are tracked separately. Leave live checks pending in acceptance.md until measured.

> **Operational check.** Terraform tests can create real infrastructure. Review providers and cleanup before running unfamiliar tests. [Test command](https://developer.hashicorp.com/terraform/cli/commands/test).

## Official references

- [Native tests](https://developer.hashicorp.com/terraform/language/tests)
- [Test command](https://developer.hashicorp.com/terraform/cli/commands/test)
- [Module sources](https://developer.hashicorp.com/terraform/language/modules/configuration)
- [Lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Object defaults](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Plan options](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Plan inspection](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Sensitive values](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)

[← 034](034-terraform-module-testing-mock-providers-ci-quality-gates.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 035](../labs/chapter-035/) · [036 →](036-aws-infrastructure-as-code-foundations-terraform-aws-provider.md)
