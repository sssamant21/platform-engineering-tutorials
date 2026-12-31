# Chapter 023 — Terraform Data Sources, External Dependencies and Cross-Module Data Flow

[← 022](022-terraform-provider-dependencies-implicit-explicit-resource-graphs-lifecycle-ordering.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 023](../labs/chapter-023/) · [024 →](024-terraform-lifecycle-meta-arguments-preconditions-postconditions-safe-replacement-strategies.md)

**Part 05 — Providers and Dependencies** · **Audience:** SRE, DBRE and Platform Engineers · **Core lab:** local/no-cloud · **Status:** [See course evidence](../STATUS.md).

## 1. Learning objectives

Differentiate managed resources from data sources; understand plan-time versus apply-time reads; design module inputs and outputs as explicit interfaces; manage external system dependencies and sensitive data; avoid unknown for_each keys, stale remote-state contracts and cross-environment coupling; enforce data provenance, contract validation and safe rollout/rollback.

## 2. Architecture and trust boundaries

~~~text
Git commit + typed root inputs + approved identity
                     |
    external read-only sources / remote state
                     |
        provider data-source read
                     |
    normalized module input contract
                     |
        child module outputs
                     |
   dependent application/DBRE resources
                     |
     policy + plan + approval + apply
                     |
     SLO/data checks and audit evidence
~~~

Data sources query existing objects; managed resources create or manage objects and persist their state. Data sources are not necessarily immutable, authoritative, fresh or available. Data-source reads can occur during plan when inputs and dependencies are known, or be deferred to apply when required dependencies change or inputs are unknown. A module output is an interface to its caller, not a durable integration API or secret vault.

## 3. Managed resource versus data source

The external provider sends a JSON object of string values on standard input and expects another on standard output. Keep diagnostic text on standard error and exit nonzero on failure. The sample refers to a program you must supply. For the module exercise, compare a deferred network output with a literal network object. Only the latter guarantees the subnet and environment values are available for this plan-time check.

~~~hcl
# Illustrative AWS example; NOT part of the no-cloud lab:
data "aws_vpc" "selected" {
  id = var.existing_vpc_id
}

resource "aws_security_group" "app" {
  name   = "app-allowlist"
  vpc_id = data.aws_vpc.selected.id
}
~~~

The data source reads the VPC but does not own its lifecycle. The resource manages a security group. This illustration assumes a configured AWS provider and a declared VPC ID variable. It supplies no application access rules. A read can fail if the VPC is missing, credentials are wrong, permissions are insufficient, or region/account differs. A lookup that matches by tag may become ambiguous; prefer immutable identifiers and explicit environment identity.

## 4. Read timing, unknowns and graph behavior

A data source whose arguments are known can often read during plan. If an input is unknown or a changing resource is an explicit dependency, the read may occur during apply. Its outputs then appear as unknown in the plan, potentially preventing use as for_each keys. Overbroad module-level depends_on can unnecessarily defer data reads.

A known read can become stale between planning and applying a saved plan. Check the source revision, observed timestamp and permitted age independently. Discard and regenerate the plan if the reviewed values are stale.

Use stable input keys for for_each and avoid basing addresses on data-source values that are unavailable at plan time. An external read is not a health check; provider success does not prove an application is ready.

## 5. Cross-module data flow

~~~hcl
module "network" {
  source      = "./modules/network"
  environment = var.environment
  subnet_ids  = var.subnet_ids
}
module "database" {
  source         = "./modules/database"
  environment    = var.environment
  owner          = var.owner
  network        = module.network.contract
  backup_enabled = var.database_backup_enabled
  encrypted      = var.database_encrypted
}
~~~

The root passes an explicit contract between child modules. A child module declares input variables and exposes outputs; it should not reach into sibling internals. Avoid module outputs that expose credentials, unnecessary implementation details or unstable resource names. Use object type contracts and versioned modules when breaking changes are likely.

## 6. Remote state, external systems and secrets

`terraform_remote_state` exposes only root outputs from the selected snapshot. A child value needs a root output to publish it. The credentials used to read that snapshot can also grant access to the full state, including data omitted from outputs. Do not assume sensitive outputs provide an access-control boundary. Prefer published configuration APIs, parameter stores or provider data sources with narrow permissions where appropriate.

For AWS SSM, Azure Key Vault, GCP Secret Manager, Snowflake or Kubernetes secrets, data-source values may flow into Terraform state, saved plans and logs. Prefer workload identity and secret injection that avoids unnecessary state persistence. Never put production secrets in this lab's JSON fixtures.

The `external` data source invokes an external program through a provider and requires a stable JSON protocol; it adds runtime, dependency, supply-chain and timeout risks. It is illustrated here but **not executed** in the core lab because that would require an external provider. The program reads a JSON object whose values are strings from standard input. On success it writes one JSON object with string values to standard output and exits zero. On failure it writes a sanitized message to standard error and exits nonzero. Keep diagnostics off standard output. The process inherits the Terraform environment, so review the program and limit available credentials. The example assumes a separately supplied reviewed_lookup.py. Prefer a first-class provider where available.

## 7. Offline lab layout

~~~text
labs/chapter-023/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  modules/network/variables.tf
  modules/network/main.tf
  modules/network/outputs.tf
  modules/database/variables.tf
  modules/database/main.tf
  modules/database/outputs.tf
  examples/aws-data-sources.tf.example
  examples/external-data-source.tf.example
  environments/dev.tfvars
  environments/prod.tfvars
  data-contract-policy.json
  sample-contract.json
  data_contract_policy.py
  test_data_contract_policy.py
  run-preflight.sh
  .gitignore
~~~

Terraform >=1.5 or approved compatible OpenTofu; Python >=3.9; Bash/WSL2; no cloud credentials. The executable core uses built-in terraform_data resources, module outputs and input contracts, **not** a real cloud data source. Cloud data-source examples have .example extensions so init stays offline.

## 8. Lab A — Explicit module contracts

The network module accepts an environment and a map of known subnet IDs and exports a normalized contract. The database module consumes the network output and exports a database connection metadata contract (no password or real endpoint). The root application terraform_data record references the database output, establishing an implicit graph dependency.

Use an empty local state in a disposable checkout and run the Bash examples in order. For compatible OpenTofu builds export IAC_CLI=tofu and use tofu consistently. The subnet identifiers are fictional labels. The lab requires the exact pair for the named environment. Real cloud checks need independently approved IDs, VPC membership, account, region and zone evidence.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-023
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform graph > graph.dot
terraform plan -input=false -var-file=environments/dev.tfvars -out=chapter023.tfplan
terraform show -no-color chapter023.tfplan
~~~

Expect three creations only. Inspect `module.network.terraform_data.contract`, `module.database.terraform_data.contract` and `terraform_data.application`. Some outputs can remain unknown until apply. Review the input file, proposed actions and dependency graph first. Stop on unexpected scope or actions. Applying a saved plan skips the confirmation prompt.

~~~bash
terraform apply chapter023.tfplan
terraform output -json review_contract | python3 data_contract_policy.py - data-contract-policy.json dev CHG-DEMO-DEV
terraform state list
rc=0
terraform plan -input=false -var-file=environments/dev.tfvars -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expect three managed addresses, a passing dev contract and exit 0. Exit 1 signals failure and 2 indicates differences. The named output is the contract value itself. An unqualified JSON output command wraps each value with metadata. Keep raw output private. This post-apply check can detect a mismatch after writing state. It cannot prevent changes already applied.

## 9. Lab B — Data contract policy and tests

~~~bash
python3 data_contract_policy.py sample-contract.json data-contract-policy.json prod CHG-DEMO-PROD
python3 -m unittest -v test_data_contract_policy.py
bash run-preflight.sh --policy-only
~~~

The sample represents a separate fictional production result. The policy accepts only version 1 of the lab-root module output. It compares the independently supplied target and ticket with the record, checks a nonblank owner, verifies the environment-specific subnet pair and database name, and requires true backup and encryption flags in production. Unexpected fields and duplicate JSON keys are rejected. Secret values hidden in permitted strings may still pass. Use only fictional data.

The module label and ticket are declarations. They cannot authenticate the producer, demonstrate freshness, prove approval or establish actual backup health. There is no CIDR field in this exercise. Use independently trusted producer and revision evidence, plus a freshness limit, for live integrations. Policy-only mode skips the CLI. Full preflight requires it.

## 10. Lab C — Data-source read timing tabletop

Read both files in examples. With known IDs and provider credentials, AWS reads can normally run during planning. Check the subnet postcondition against the selected VPC. If a selector comes from an unknown resource output, the read and its checks may be deferred. For the external example, explain how a nondeterministic result can cause plan changes on every refresh. These examples are excluded from the offline configuration. Neither example is a complete cloud project.

## 11. Lab D — Failure injection

Use the existing dev state only for the following local previews. Each override replaces the full map. Verify the specific diagnostic for the missing primary, duplicate subnet or wrong environment. A generic CLI error does not count. Never apply a negative plan.

~~~bash
for bad in 'subnet_ids={secondary="subnet-lab-dev-b"}' \
  'subnet_ids={primary="subnet-lab-dev-a",secondary="subnet-lab-dev-a"}' \
  'subnet_ids={primary="subnet-lab-prod-a",secondary="subnet-lab-prod-b"}'; do
  if terraform plan -input=false -var-file=environments/dev.tfvars -var="$bad"; then
    echo "Unexpected success" >&2
    exit 1
  fi
done
~~~

In a separate disposable copy, change the database module environment argument to staging while the network remains dev. The precondition may be deferred if the network output is unknown. To test a plan-time failure deterministically, supply a literal network object with schema_version 1 and dev values to the staging database module in that copy. Restore the call. Rename a referenced child output and verify the caller reports an unsupported attribute. Restore the original output before continuing.

Use the following in-memory checks for a stale ticket, a forbidden field and disabled production controls.

~~~bash
python3 - <<'PYTEST'
from copy import deepcopy
from test_data_contract_policy import CONTRACT, POLICY, validate
for key, value in [("change_ticket", "CHG-DEMO-OLD"), ("password", "fictional"),
                   ("backup_enabled", False), ("encrypted", False)]:
    candidate = deepcopy(CONTRACT)
    target = candidate if key == "change_ticket" else candidate["database"]
    target[key] = value
    if not validate(candidate, POLICY, "prod", "CHG-DEMO-PROD"):
        raise SystemExit("Unexpected acceptance")
print("Four expected rejections confirmed")
PYTEST
~~~

For a schema migration, publish compatible old and new outputs together, migrate consumers, then remove the old version after verifying no callers still use it.

## 12. Lab E — Cleanup

~~~bash
terraform plan -destroy -input=false -var-file=environments/dev.tfvars -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Confirm the three expected local deletions and no other actions before proceeding.

~~~bash
terraform apply cleanup.tfplan
terraform state list
rm -f chapter023.tfplan cleanup.tfplan graph.dot
git status --short
~~~

Expect no managed addresses. Keep state, saved plans, generated graphs, secrets and raw plan JSON out of Git.

## 13. Production SRE/DBRE scenarios

**RDS/Aurora:** Consume approved VPC, subnet and KMS identifiers as inputs or data sources; verify region/account and backup settings. Treat failover endpoints and replica health as runtime checks.

**PostgreSQL:** Separate module output metadata from credentials. Validate endpoint, TLS, connection pool and migration compatibility before application rollout.

**Elasticsearch/OpenSearch:** Read existing cluster/network identifiers with exact matches; confirm storage tier, shard capacity and API health before dependent workloads.

**EKS:** Network/identity module outputs feed cluster and node modules; bootstrap Kubernetes provider only after cluster readiness, possibly in separate phases.

**AKS:** Pass tenant/subscription and subnet IDs explicitly; verify managed identity and RBAC rather than trusting a tag-based lookup.

**Redis:** Module outputs may publish endpoints but should not expose auth tokens. Validate HA and client reconnect behavior outside Terraform.

**Snowflake:** Use approved role/warehouse identifiers; protect credentials and verify grants/ownership with the Snowflake API.

**Kafka/MSK:** Pass broker/network metadata with a versioned contract; validate broker readiness, partition replication and consumer lag independently.

## 14. Troubleshooting matrix

| Symptom | Cause | Safe response |
|---|---|---|
| Data source not found | Wrong ID/account/region | Verify provider identity and selector |
| Multiple matches | Non-unique tags/filter | Require stable identifier |
| Data read during apply | Unknown or changing dependency | Inspect graph, remove broad depends_on |
| Unknown for_each keys | Lookup deferred | Use known input keys |
| Unsupported attribute | Module output schema changed | Version and migrate interface |
| Sensitive output leaks | Data flowed into plan/state | Contain, rotate, redesign contract |
| Remote-state access denied | Backend permissions | Use scoped identity; avoid broad state access |
| Stale external value | Cache/API timing | Revalidate at apply and runtime |
| Provider timeout | API outage/rate limit | Retry with backoff, preserve state |
| Unexpected replacement | Changed module output | Stop, review plan and migration |
| Module cycle | Cross-module reference loop | Refactor ownership and interfaces |
| Prod guard fails | Backup/encryption mismatch | Block and correct reviewed inputs |

## 15. Operational runbooks

**Data source onboarding:** identify authoritative system -> verify identity/region -> use exact lookup -> test missing/ambiguous cases -> classify secrets -> version output contract -> stage rollout.

**Cross-module breaking change:** publish backward-compatible output -> update consumers -> validate staging -> review production plan -> coordinate owners -> remove old output only after migration.

**External dependency outage:** stop unsafe apply -> confirm upstream availability -> preserve current state -> retry fresh plan after recovery -> verify application health.

**Secret exposure:** isolate logs/state artifacts -> revoke/rotate secret -> review backend permissions -> redesign data flow -> document incident.

**Wrong-environment read:** freeze pipeline -> verify cloud caller identity/backend -> assess impact -> recover through approved plan and change control.

## 16. Acceptance assessment (100 points)

| Area | Points |
|---|---:|
| Data source semantics and read timing | 20 |
| Explicit module input/output contracts | 20 |
| Sensitive/remote-state risk controls | 20 |
| No-cloud plan/apply and graph evidence | 15 |
| Policy and negative tests | 15 |
| Runbooks, cleanup and audit | 10 |

Pass 85+ with no critical failures. Record sanitized CLI version, plan/idempotence results, policy tests, module graph, change ticket and cleanup. **Authored tests have not been executed by publication alone.**

## 17. Knowledge check

Why is a data source not an ownership boundary? What causes apply-time reads? Why are data-source results unsafe as unknown for_each keys? What does a child module output expose? Why is remote state not a secret-isolation boundary? What are the risks of the external data source? How do you handle an output schema migration? What evidence proves the correct cloud account? What should DBRE check before database endpoint cutover? Why are runtime health checks still necessary?

> **Operational check.** Access to remote state outputs can expose the underlying snapshot. Publish selected values separately for less trusted readers. [Remote state](https://developer.hashicorp.com/terraform/language/state/remote-state-data).

## References

- [Data sources](https://developer.hashicorp.com/terraform/language/data-sources)
- [Remote state](https://developer.hashicorp.com/terraform/language/state/remote-state-data)
- [Output values](https://developer.hashicorp.com/terraform/language/values/outputs)
- [Module composition](https://developer.hashicorp.com/terraform/language/modules/develop/composition)
- [Resource iteration](https://developer.hashicorp.com/terraform/language/meta-arguments/for_each)
- [Conditions and validation](https://developer.hashicorp.com/terraform/language/validate)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Reading outputs](https://developer.hashicorp.com/terraform/cli/commands/output)
- [Built-in terraform_data](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Plan behavior](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [External program protocol](https://github.com/hashicorp/terraform-provider-external/blob/v2.3.5/docs/data-sources/external.md)
- [AWS subnet lookup](https://github.com/hashicorp/terraform-provider-aws/blob/v5.100.0/website/docs/d/subnet.html.markdown)
- [AWS VPC lookup](https://github.com/hashicorp/terraform-provider-aws/blob/v5.100.0/website/docs/d/vpc.html.markdown)

[← 022](022-terraform-provider-dependencies-implicit-explicit-resource-graphs-lifecycle-ordering.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 023](../labs/chapter-023/) · [024 →](024-terraform-lifecycle-meta-arguments-preconditions-postconditions-safe-replacement-strategies.md)
