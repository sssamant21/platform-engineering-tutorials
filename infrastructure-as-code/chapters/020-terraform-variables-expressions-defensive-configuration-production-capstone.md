# Chapter 020 — Terraform Variables, Expressions and Defensive Configuration Production Capstone

[← 019](019-terraform-conditional-expressions-null-try-can-defensive-configuration.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 020](../labs/chapter-020/) · [021 →](021-terraform-provider-configuration-aliases-version-constraints-authentication.md)

**Part 04 — Variables and Expressions (final capstone)** · **Audience:** SRE, DBRE and Platform Engineering · **Cost:** $0 core lab · **Status:** [See course evidence](../STATUS.md).

## 1. Mission and success criteria

Implement a production-oriented Terraform input-contract and transformation pipeline using typed variables, locals, comprehensions, conditional expressions, null handling and safe fallbacks. Build a stable service × availability-zone topology with no-cloud terraform_data resources, enforce mandatory production backup, encryption, deletion protection, capacity and ownership requirements, review plan JSON for destructive changes, and demonstrate recovery. A passing local exercise is **not** certification for cloud production.

The capstone integrates Chapters 016–019. Passing score is 85/100 with no critical safety violation; collect real execution evidence before marking lab acceptance complete.

## 2. Architecture and trust boundaries

~~~text
reviewed Git commit / pinned CLI / isolated backend
                       |
       typed environment-specific tfvars
                       |
     HCL validation + normalized locals
                       |
 service × zone matrix / stable for_each keys
                       |
 terraform_data resources + lifecycle preconditions
                       |
      saved plan -> plan JSON inspection
                       |
  Python plan policy + input policy + unit tests
                       |
 owner + DBRE approval -> apply -> verify -> audit
                       |
      drift check / recovery / destroy
~~~

**Trust boundaries:** A dev/prod label does not prove AWS account, Azure subscription, GCP project or backend identity. The input policy reads the same JSON variable file as Terraform. The initial plan policy checks the variables, resource identities, actions and proposed input records against that file. It cannot prove that real backups exist or that an approval ticket is authentic. Real production CI must bind approved commit, backend, identity, plan artifact and signed authorization.

## 3. Theory synthesis: Chapters 016–019

Test a null element separately from a null collection. The zone validator handles an invalid element as a failed variable check. Check the reported variable before accepting a failed plan as evidence.

For this create-only lab, compare `change.after` with [the JSON unknown-value mask](https://developer.hashicorp.com/terraform/internals/json-format). A nested true under `after_unknown.input` leaves an input unresolved. Reject it, an unknown replacement trigger, or a non-null `triggers_replace`. Computed `id` and `output` can remain unknown. These restrictions belong to this lab policy.

**Typed variables:** string, number, bool, list, set, map, object and tuple provide contracts. Defaults are explicit policy decisions; nullable=false rejects a null input when there is no default. With a non-null default it can substitute that default. Validate nested fields separately. sensitive=true only redacts some displays and does not remove secrets from state or saved plans.

**Expressions and locals:** locals normalize reusable derived values. Conditional expressions must have compatible result types. for expressions transform/filter collections; grouping mode (...) preserves repeated group keys. flatten, merge, sort, distinct, keys and setproduct require careful deterministic ordering and size limits.

**Stable addresses:** for_each over maps with stable nonsensitive keys minimizes accidental replacement. Rename a key only with a reviewed address migration (moved blocks where applicable). Avoid count index churn and unknown apply-time keys.

**Defensive configuration:** null is absence, unknown is deferred evaluation. try handles dynamic evaluation errors; can tests evaluability; lookup and coalesce provide fallbacks. A fallback for an optional display label may be safe; a fallback disabling database backups is not. Lifecycle preconditions and hard CI gates protect critical invariants. Terraform check assertions can warn rather than fail.

**Change lifecycle:** fmt -> init -> validate -> tests -> plan -> policy -> owner/DBRE approval -> apply -> observe -> audit. plan -detailed-exitcode returns 0 for no changes, 1 for errors, 2 for differences. State is not a data backup; protect it and all plan files as potentially sensitive.

## 4. Repository layout and prerequisites

~~~text
labs/chapter-020/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  environments/dev.tfvars.json
  environments/prod.tfvars.json
  capstone-policy.json
  sample-plan.json
  sample-prod-plan.json
  capstone_policy.py
  test_capstone_policy.py
  run-preflight.sh
  .gitignore
~~~

Terraform >=1.5 or approved compatible OpenTofu; Python 3.9+; Bash, Git and WSL2 on Windows if needed. Built-in terraform_data requires no cloud provider or external plugin. Use a disposable directory and local state; never share state/plan files.

## 5. Lab A — Typed input and expression review

Review variables.tf and main.tf. Inputs include environment, owner, change ticket, zones, service map, database backup/encryption/deletion protection and replication settings. Locals expand enabled services into a deterministic service×zone map and attach mandatory tags last. Production resource lifecycle preconditions require database safety and at least three replicas for each enabled service.

Start in a clean checkout with empty local state. Run the Bash blocks in order in a disposable shell. Remove injected CLI arguments and environment overrides first. Both tools now use .tfvars.json files with a single database object. The former flat database variables and duplicate input files have been retired. The lab limits services to ten, zones to three and each service to 1–12 replicas. Database replicas range from 0 to 12, with a minimum of three in production. These are exercise limits. Each workload repeats the requested service count per zone.

Use Terraform for the commands below. For an approved OpenTofu build, export IAC_CLI=tofu and substitute tofu consistently. Verify plan JSON and built-in provider compatibility first. Stop on a mismatch. The full preflight fails if its engine is missing. Use `bash run-preflight.sh --policy-only` for fixture tests alone.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-020
bash run-preflight.sh
terraform init -input=false
terraform validate
terraform console -var-file=environments/dev.tfvars.json
~~~

In console evaluate:

~~~hcl
sort(distinct(var.zones))
[for name, spec in var.services : name if spec.enabled]
{ for name, spec in var.services : spec.tier => name... }
coalesce(null, "safe-display")
try(var.services["missing"].replicas, 0)
setproduct(keys(var.services), var.zones)
~~~

Expect zones a and b, active services api and worker, a backend group containing worker and a frontend group containing api, the string safe-display, zero and four service-zone pairs. The console product includes disabled keys if present. The actual resource expansion filters them first. Exit with `exit`.

## 6. Lab B — Plan, policy, apply and idempotence

The sample plans are reduced synthetic examples. They cannot be applied. Test each with its matching input file, then inspect the real dev plan.

~~~bash
python3 capstone_policy.py environments/dev.tfvars.json sample-plan.json capstone-policy.json
python3 capstone_policy.py environments/prod.tfvars.json sample-prod-plan.json capstone-policy.json
python3 -m unittest -v test_capstone_policy.py
terraform plan -input=false -var-file=environments/dev.tfvars.json -out=chapter020.tfplan
terraform show -no-color chapter020.tfplan
terraform show -json chapter020.tfplan | python3 capstone_policy.py environments/dev.tfvars.json - capstone-policy.json
~~~

Expect five creations. Verify api@a, api@b, worker@a and worker@b under `terraform_data.workload`, plus `terraform_data.audit`. Confirm the audit owner, ticket, database controls and workload keys. Stop on any discrepancy. This checker supports only the first create-only plan from empty state. It rejects updates, moves and no-ops too. It checks selected JSON fields and cannot verify the provenance of a plan or authorize a release. Never substitute the sample for the saved plan. Keep raw JSON out of logs.

After reviewing the exact plan and recording approval, run the next block. Applying a saved plan does not ask for a second confirmation.

~~~bash
terraform apply chapter020.tfplan
terraform state list
terraform output -json
rc=0
terraform plan -input=false -var-file=environments/dev.tfvars.json -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expect exit 0 and five addresses. The unchanged plan is checked by its exit code. Use a separate change review for existing infrastructure.

## 7. Lab C — Production and negative drills

Use an empty temporary directory for the fictional production preview. Copy only the module source and reviewed inputs. Keep the resulting plan private and never apply it. The subshell cleans up the temporary files.

~~~bash
(
  scratch=$(mktemp -d)
  trap 'rm -rf -- "$scratch"' EXIT
  cp versions.tf variables.tf main.tf outputs.tf capstone_policy.py capstone-policy.json "$scratch/"
  cp environments/prod.tfvars.json "$scratch/"
  cd "$scratch"
  terraform init -input=false
  terraform plan -input=false -var-file=prod.tfvars.json -out=preview.tfplan
  terraform show -json preview.tfplan | python3 capstone_policy.py prod.tfvars.json - capstone-policy.json
  for bad in 'environment=production' 'zones=[]' 'zones=["a",null]' 'owner=' 'database=null' \
    'database={replicas=1,backup_enabled=true,encrypted=true,deletion_protection=true}' \
    'database={replicas=3,backup_enabled=false,encrypted=true,deletion_protection=true}' \
    'database={replicas=3,backup_enabled=true,encrypted=false,deletion_protection=true}' \
    'database={replicas=3,backup_enabled=true,encrypted=true,deletion_protection=false}' \
    'services={api={replicas=2,enabled=true,tier="frontend"}}' \
    'services={api={replicas=3,enabled=false,tier="frontend"}}'; do
    if terraform plan -input=false -var-file=prod.tfvars.json -var="$bad"; then
      echo "Unexpected success for $bad" >&2
      exit 1
    fi
  done
)
~~~

Expect six workloads and one audit record in the initial preview. Each override replaces the entire named value. Verify every negative case fails for its intended reason. The low counts and false flags should trigger lifecycle preconditions. Invalid variables and an all-disabled map should fail at input validation. An unrelated CLI error earns no credit. The Python suite also tests malformed plans, cross-environment inputs, mismatched records, duplicates, policy limits and destructive actions.

## 8. Lab D — Address migration and incident simulation

Preview a key rename against the existing disposable dev state. No source files need to change.

~~~bash
terraform plan -input=false -var-file=environments/dev.tfvars.json \
  -var='services={api-v2={replicas=2,enabled=true,tier="frontend"},worker={replicas=2,enabled=true,tier="backend"}}'
~~~

Expect two api addresses removed, two api-v2 addresses created and the audit record updated. Do not apply. Run the original dev plan again and require exit 0. For a real rename with unchanged identity, review one moved block for each affected address and inspect remaining changes. A provider may still require replacement.

~~~bash
terraform plan -input=false -var-file=environments/dev.tfvars.json -detailed-exitcode
~~~

If another operation changes the state serial after planning, discard the stale plan, inspect current state, replan and renew approval. After a partial apply, first establish which changes succeeded. Reverting source alone cannot restore deleted data. Cloud drift and restore testing require a separately authorized environment.

## 9. Lab E — Cleanup and evidence

~~~bash
terraform plan -destroy -input=false -var-file=environments/dev.tfvars.json -out=cleanup.tfplan
terraform show -no-color cleanup.tfplan
~~~

Cleanup is a separate destructive operation outside the creation checker. Proceed only after confirming the five expected dev deletions in the disposable local state.

~~~bash
terraform apply cleanup.tfplan
terraform state list
rm -f chapter020.tfplan cleanup.tfplan
git status --short
~~~

Expect empty state. Record sanitized CLI versions, fmt/validate output, policy results, resource addresses, plan exit codes, owner approval, recovery steps and cleanup. Keep state, saved plans, credentials and raw JSON out of Git.

## 10. Production SRE/DBRE scenarios

**RDS/Aurora:** Generate instance/AZ topology with stable IDs. Require backups, encryption, deletion protection, PITR and restore drill evidence; inspect any replacement for data loss.

**PostgreSQL:** Derive HA replica and connection-pool settings with bounded inputs; validate WAL, synchronous commit, failover and storage growth.

**Elasticsearch/OpenSearch:** Normalize data-node pools and disk tiers. Prevent a missing IOPS input from silently selecting undersized storage; review shard placement, merge pressure and search latency.

**EKS:** Expand node pools across zones with stable for_each keys. Require PDB checks, surge headroom, max-node caps and workload identity verification.

**AKS:** Validate subscription, tenant, managed identity and remote state independently of environment labels; assess node-pool disruptions.

**Redis:** Enforce HA replica and memory headroom constraints, client retry behavior and failover test evidence.

**Snowflake:** Generate warehouse maps with owner/cost center, allowed size and auto-suspend policy; independently verify grants and spend.

**Kafka/MSK:** Build broker/AZ inventory deterministically; enforce replication factor, quorum, partition placement and maintenance sequencing.

## 11. Troubleshooting matrix

| Symptom | Likely cause | Safe response |
|---|---|---|
| Invalid variable | Type, range or enum mismatch | Fix reviewed inputs |
| Invalid index/attribute | Missing optional map/object key | Normalize with safe explicit fallback |
| Unknown for_each | Apply-time or sensitive keys | Use known stable input keys |
| Duplicate key | Canonicalization collision | Reject ambiguous mapping |
| Unexpected replacement | Key rename or immutable field | Stop and review migration |
| Prod safety precondition fails | Backup/HA/encryption disabled | Block release; restore required controls |
| Policy DENY | Delete, replace, missing ticket | Correct change and reapprove |
| Stale plan | State changed after planning | Replan and obtain fresh approval |
| State lock | Concurrent writer | Coordinate; never blind force-unlock |
| Drift/partial apply | Remote mutation or interrupted apply | Preserve data, inspect state and actual resources |

## 12. Operational runbooks

**Standard production change:** confirm environment, account/backend and Git SHA -> owner/DBRE ticket -> input and policy tests -> fmt/init/validate -> plan and JSON inspection -> destructive-action review -> backup/PITR/restore evidence -> approval -> apply exact reviewed plan -> verify SLOs, data and cost -> audit.

**Destructive DB change:** halt -> inspect addresses and replacement reason -> validate recovery objectives, snapshots and restore drill -> migrate/reject -> replan -> reapprove -> controlled window.

**Unexpected address churn:** freeze pipeline -> compare old/new keys -> add explicit moved blocks if semantically same resource -> rerun policy -> review state and plan -> controlled apply.

**Partial apply:** prevent concurrent writers -> identify actual remote objects and state entries -> recover service/data first -> reconcile under new approved plan -> RCA/COA.

**Secret or state exposure:** contain artifacts -> revoke/rotate credentials -> inspect logs/runner IAM -> remediate and record incident.

## 13. Acceptance rubric (100 points)

| Area | Points |
|---|---:|
| Typed inputs and defensive validation | 20 |
| Deterministic collections and resource addresses | 20 |
| Plan/apply/idempotence evidence | 15 |
| Python policy and negative tests | 20 |
| SRE/DBRE runbooks and approvals | 15 |
| Cleanup, evidence and artifact hygiene | 10 |

Pass 85+ with no critical failure. Automatic failure for production data deletion without approval, missing backup/restore strategy, bypassed state locks, or committed secrets/state. Tests are **authored**, not claimed to have run.

## 14. Final knowledge assessment

Explain object optional defaults, null vs unknown, try vs can, grouped for expressions, setproduct explosion, for_each key churn, sensitive plan handling, production hard gates, why state is not backup, and the DBRE decision sequence for a destructive RDS plan.

Chapters 016–020 complete Part 04. Record learner acceptance separately.

> **Operational check.** Read after_unknown alongside after before concluding that a planned attribute is absent. [Plan JSON format](https://developer.hashicorp.com/terraform/internals/json-format).

## References

- [Plan JSON format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Planning and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Inspecting plans](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Applying saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Validations and preconditions](https://developer.hashicorp.com/terraform/language/validate)
- [Type constraints](https://developer.hashicorp.com/terraform/language/expressions/type-constraints)
- [Resource iteration](https://developer.hashicorp.com/terraform/language/meta-arguments/for_each)
- [Moved blocks](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Built-in terraform_data](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Configuration syntax](https://developer.hashicorp.com/terraform/language/syntax/configuration)
- [Variable inputs](https://developer.hashicorp.com/terraform/language/values/variables)
- [Sensitive data handling](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)

[← 019](019-terraform-conditional-expressions-null-try-can-defensive-configuration.md) · [Part 04](../README.md#part-04) · [Contents](../README.md) · [Lab 020](../labs/chapter-020/) · [021 →](021-terraform-provider-configuration-aliases-version-constraints-authentication.md)
