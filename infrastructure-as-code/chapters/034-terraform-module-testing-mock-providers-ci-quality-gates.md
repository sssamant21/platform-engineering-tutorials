# Chapter 034 — Terraform Module Testing, Mock Providers and CI Quality Gates

[← 033](033-terraform-module-versioning-registries-dependency-management.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 034](../labs/chapter-034/) · [035 →](035-terraform-reusable-modules-production-engineering-capstone.md)

**Part 07 — Reusable Modules · Chapter 034/120**  
**Audience:** Platform Engineers, SREs, DBREs, DevSecOps · **Prerequisite:** Chapters 001–033  
**Tooling:** Terraform >=1.7 for `mock_provider` and `override_resource`, Python >=3.9; built-in `terraform_data` resources only.

**Execution status:** [See course evidence](../STATUS.md).

## 1. Learning objectives

Create an enterprise Terraform module testing strategy that catches interface breakage, invalid configuration, unsafe replacements, insecure production defaults, stateful-service reliability regressions and accidental supply-chain changes **before** production apply. Implement Terraform native `.tftest.hcl` tests, mocked providers, overridden resources, Python policy/unit tests and CI quality gates.

## 2. Testing pyramid and production architecture

~~~text
Developer PR
   |
   +-- formatting + lint + static validation
   +-- Python policy unit tests + negative fixtures
   +-- terraform test (negative plans and local applies)
   |      +-- typed input/output assertions
   |      +-- mock_provider + override_resource
   |      +-- invalid input with expect_failures
   +-- disposable integration test (real provider, isolated state)
   +-- plan JSON + delete/replace deny policy
   +-- peer/DBRE approval + signed artifacts
   +-- production deployment under backend lock
   +-- DB health, SLO, backup, failover acceptance
~~~

**Test isolation:** child modules in one root share state. Separate root directories/backends and identities for dev, staging and prod. Mocked tests do not provision real resources, verify IAM, prove encryption or validate database recovery.

## 3. Native Terraform test language

The run checker expects the reviewed file under `tests/` and its run name. A file with the same basename elsewhere cannot satisfy the inventory. Keep Bash pipeline failure propagation enabled so a successful JSON check cannot hide a failed Terraform process.

Terraform 1.6 introduced the current test framework. This exercise needs 1.7+ for mocks. Each test run defaults to apply, so set the command explicitly. Even a plan can read provider data. Use an isolated checkout without cloud credentials and review every module and test before running it.

- **Plan tests** exercise the two invalid root inputs. Three more runs select the database module directly with a valid network object. Each changes one production guard and expects failure on `terraform_data.database` in that test root. An expected failure identifies a checkable object. Review diagnostics to rule out a different condition on the same object.
- **Local apply** checks the composed contracts, generated IDs and audit output. Computed values can be unknown at plan time. Terraform uses separate test state and attempts cleanup. Investigate cleanup failures before rerunning.
- **Mock apply** targets the network module. The test declares `mock_provider "terraform"` and overrides the resource ID and output. Terraform 1.7 supplies computed mock values at apply. The unmocked local test independently checks whether the database consumed the network ID.

Provider mocks still depend on a provider schema. An external provider may require installation even if API calls are mocked. A mock supplies test data and cannot establish external service behavior.

## 4. Module interface and composition

The root composes `network -> database -> application`. Every child returns a minimal typed contract with `schema_version = 1`. Database preconditions reject environment mismatch and require backups, encryption and at least three replicas in prod. Application preconditions require a supported database schema and matching environment. Optional `labels` and `settings` demonstrate compatible interface evolution. `sensitive` suppresses routine output display but does not remove secrets from state; never store credentials in this lab.

## 5. Hands-on lab layout

~~~text
labs/chapter-034/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  modules/network/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/database/{versions.tf,variables.tf,main.tf,outputs.tf}
  modules/application/{versions.tf,variables.tf,main.tf,outputs.tf}
  tests/{contracts.tftest.hcl,negative.tftest.hcl,mocks.tftest.hcl}
  ci/{github-actions.yml.example,gitlab-ci.yml.example}
  fixtures/{architecture-safe.json,architecture-unsafe.json,plan-safe.json,plan-destructive.json}
  quality-policy.json, quality_gate.py, check_runs.py, test_quality_gate.py, run-preflight.sh, .gitignore
~~~

## 6. Lab A — Local validation and native tests

Use a fresh disposable checkout on encrypted storage. Start from the repository root in Bash without Terraform environment overrides, pre-existing state or automatic variable files. Review the local configuration first. Both CI examples target Terraform 1.7.5 for this exercise. Verify compatibility with your approved CLI before adopting either template.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-034
terraform version
bash run-preflight.sh
~~~

The wrapper checks both negative fixtures independently, runs Python tests, checks formatting without changing files, initializes the local root, validates it and streams Terraform test events to check_runs.py. It requires all seven named runs and a clean summary. A missing CLI, skipped run or failed command stops the full gate. It then checks a disposable initial dev plan and removes the temporary files. Run `bash run-preflight.sh --policy-only` for Python checks alone. That mode cannot certify the native tests.

## 7. Lab B — Disposable integration and plan policy

Use the same clean dev checkout. Keep the saved plan and its JSON private. Recheck this exact plan because preflight discarded its own copy.

~~~bash
[[ $(terraform workspace show) == default ]]
private=$(mktemp -d)
terraform plan -input=false -var-file=environments/dev.tfvars -out="$private/dev.tfplan"
terraform show -json "$private/dev.tfplan" > "$private/plan.json"
python3 quality_gate.py --initial-dev "$private/plan.json"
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

## 8. Lab C — Negative and mutation tests

- Set `database_replicas=0` and expect variable validation to fail.
- Set production `backup_enabled=false` and expect a precondition failure.
- Set production `database_replicas=1` and expect a precondition failure.
- Change a database contract `schema_version` and expect application rejection.
- Introduce a module dependency cycle; expect `terraform validate` failure.
- Introduce a plan action `["delete","create"]`; expect Python policy rejection.
- Remove a required attestation or production control; expect fail-closed rejection.
- Remove a required run or disable the destructive-action flag and verify the gate fails. A test name alone cannot detect a weakened assertion.
- Deliberately change a module output name and verify consumer contract failure.

Do negative tests in disposable copies; never induce database deletion or failover in production.

## 9. CI quality gates

1. **Preflight:** pinned Terraform version, trusted runner, least-privilege identity, format and validation.
2. **Native tests:** run all `.tftest.hcl` tests; do not allow `continue-on-error`.
3. **Policy:** positive and negative fixtures, Python unit tests and coverage review.
4. **Security:** scan dependencies, module source and secrets; review `.terraform.lock.hcl`.
5. **Integration:** isolated state, temporary infrastructure, strict teardown and cost guardrails.
6. **Plan:** save plan, convert to JSON, deny unapproved deletes/replacements, require code owner review.
7. **Release:** immutable artifact and provenance, promotion approval, rollback plan and audit trail.
8. **Post-deploy:** workload readiness, backup verification, latency and error-budget checks.

The templates in `ci/` cover local preflight only. A runner may download tools even though the resources are local. GitHub disables the Terraform wrapper to keep the JSON stream clean. GitLab clears the image entrypoint so the runner can execute its shell script. Protect the workflow and expected test inventory with independent review. Require the job in repository settings, test path filters and pin reviewed actions and images by immutable revision before production use. Add separate scanning, integration, approval and release jobs. Never expose deployment credentials to untrusted pull requests.

## 10. SRE/DBRE production scenarios

| System | Terraform test focus | Real operational acceptance |
|---|---|---|
| PostgreSQL / RDS / Aurora | encrypted backups, replica count, replacement denial | PITR/WAL, replication lag, failover and queries |
| Elasticsearch / OpenSearch | snapshot intent, node topology | shard allocation, recovery, p99 search latency |
| EKS / AKS | cluster version and node pool interfaces | rollout, PDB, persistent volume and API health |
| Redis | persistence/failover flags | replica sync, reconnect and latency |
| Kafka / MSK | broker/ACL/endpoint contract | ISR, consumer lag and produce/consume |
| Snowflake | warehouse and role contract | grant audits, workload and spend |
| MongoDB | backup and replica topology contract | quorum, restore and query checks |

## 11. Troubleshooting matrix

| Symptom | Cause | Safe remediation |
|---|---|---|
| `terraform test` command unavailable | CLI too old | install pinned Terraform >=1.7 |
| Mock override ignored | wrong resource address or mock scope | inspect test provider and override target |
| Test unexpectedly applies | `command = apply` or default run | use plan for negative checks and isolate intentional applies |
| Failed assertion with unknown | computed value unavailable at plan | mock deterministic value or test post-apply in sandbox |
| `expect_failures` passes unexpectedly | wrong failing object | target variable/check precisely |
| Module output missing | interface breaking change | pin compatible module and update consumers |
| Provider dependency failure | incompatible constraints | inspect `terraform providers`, lockfile |
| CI plan differs from local | inputs, CLI, provider or state | reproduce with pinned versions and same state snapshot |
| Destructive action rejected | real delete or replacement | investigate, never disable guard blindly |
| Apply succeeds but service fails | tests only checked configuration | invoke DBRE/SRE health runbook |

## 12. Production runbooks

**Module release:** code owner → typed contract review → native positive/negative tests → policy checks → isolated integration → plan diff → provenance and changelog → immutable release → staged promotion → SLO acceptance.

**CI failure:** freeze promotion → collect failing assertion and tool versions → identify input/source/provider drift → reproduce offline → repair module/test → re-run all gates → approve.

**Unexpected replacement:** stop apply → preserve plan and state backup → inspect address changes, provider behavior and `moved` blocks → DBRE approval → verify backups before any destructive action.

**Incident after upgrade:** halt concurrent applies → verify state lock → capture module/lockfile SHA and service health → roll back to compatible module version or reviewed migration → fresh plan → validate data and SLO. Git revert is not database restore.

**Secret exposure:** revoke credentials, contain CI logs/artifacts, rotate secrets, audit access and update least-privilege policy.

## 13. Acceptance rubric (100 points)

| Area | Points |
|---|---:|
| Native Terraform test coverage and mocks | 25 |
| Contract/negative tests | 20 |
| Policy and destructive-plan gates | 20 |
| CI security and release controls | 15 |
| SRE/DBRE integration evidence and runbooks | 20 |

Pass >=85 with no critical failures. Critical: unapproved destructive production plan, bypassed native tests, exposed credentials, cross-environment state, missing DB backup or a false recovery claim.

## 14. Cleanup and knowledge check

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

Questions: What does a mocked provider prove? Why use plan-only runs? What does `expect_failures` validate? What is the difference between a module contract test and a provider integration test? Why does the lockfile matter? What does a replacement action look like in plan JSON? How should a CI gate handle skipped tests? Why must a DBRE validate recovery separately? What does a Git rollback *not* restore? How should a production release be promoted?

> **Operational check.** Terraform provider mocking requires Terraform 1.7 or later. [Mocking and overrides](https://developer.hashicorp.com/terraform/language/tests/mocking).

## Official references

- [Native test runs](https://developer.hashicorp.com/terraform/language/tests)
- [Mocking and overrides](https://developer.hashicorp.com/terraform/language/tests/mocking)
- [Test command](https://developer.hashicorp.com/terraform/cli/commands/test)
- [Built-in resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Plan options](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Saved plan inspection](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [GitLab image entrypoints](https://docs.gitlab.com/ci/docker/using_docker_images/)
- [GitHub Terraform setup](https://github.com/hashicorp/setup-terraform)

[← 033](033-terraform-module-versioning-registries-dependency-management.md) · [Part 07](../README.md#part-07) · [Contents](../README.md) · [Lab 034](../labs/chapter-034/) · [035 →](035-terraform-reusable-modules-production-engineering-capstone.md)
