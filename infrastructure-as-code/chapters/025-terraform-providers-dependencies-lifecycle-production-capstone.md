# Chapter 025 — Terraform Providers, Dependencies and Lifecycle Production Capstone

[← 024](024-terraform-lifecycle-meta-arguments-preconditions-postconditions-safe-replacement-strategies.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 025](../labs/chapter-025/) · [026 →](026-terraform-state-architecture-state-files-metadata-backend-fundamentals.md)

**Part 05 — Providers and Dependencies (Final Capstone)** · **Audience:** SRE / DBRE / Platform Engineering · **Core lab:** Terraform >= 1.5, Python >= 3.9, Bash/WSL2 · **No cloud account or external providers needed** · **Publication is not execution acceptance**

## 1. Mission and outcomes

Build and defend a production-style IaC change workflow that combines Chapters 021–024: provider trust and identity, module input/output contracts, explicit and implicit dependency edges, Terraform lifecycle protection, preconditions/postconditions, deterministic plans, policy-as-code, incident simulations, and audited recovery.

You will deliver a no-cloud **network → database → application → monitoring → audit** dependency chain, a separately versioned provider/identity manifest, a fail-closed plan gate, unit tests, negative drills, and an operator sign-off. This lab uses `terraform_data` as a teaching stand-in; it does **not** deploy real RDS, Elasticsearch, Kubernetes, Redis or Kafka infrastructure.

## 2. Reference architecture

~~~text
                    Git revision / change ticket
                               |
                  policy: identity + provenance
                               |
               terraform init / fmt / validate
                               |
                 module network (contract v1)
                               |
                module database (contract v1)
                               |
             app resource --> monitoring resource
                               |
                    audit + lifecycle guard
                               |
                    saved Terraform plan
                               |
           terraform show -json --> plan gate
                               |
                   SRE/DBRE approval
                               |
                   apply saved plan
                               |
              state, health, SLO, audit review
~~~

**Control plane boundaries:** Terraform Core resolves graph dependencies; providers authenticate to target APIs; remote backends store state; policies examine selected review artifacts; external health probes verify reality. These are separate controls. An alias does not authenticate, a graph edge does not prove readiness, and a successful plan does not prove backup recoverability.

## 3. Provider trust and authentication

Trace the provider manifest, plan inputs and resource actions separately. The classroom gate rejects generated import configuration and contradictory creation records. These checks cannot establish the effective cloud identity. The built-in records exercise ordering and replacement without assuming a cloud role.

A provider source identifies the plugin, `required_providers` constrains acceptable versions, `.terraform.lock.hcl` records selected provider versions/checksums, and provider configurations select region/account and credentials. Root modules should own provider configurations; child modules declare requirements and receive aliases explicitly. Prefer short-lived workload identity federation or approved roles over static keys.

The **core executable lab uses only built-in `terraform_data`** and needs no cloud provider. The v1 production manifest is provider-manifest.json and its dev counterpart is provider-manifest-dev.json. Both describe hypothetical AWS configurations. In this exercise primary and dr are two explicit aliases. Chapter 021 instead used an unaliased default plus dr. All configurations of one provider source must share a compatible selected version. Neither label proves the caller identity. The lock file covers external providers, while CLI and remote module versions need separate controls. For a real rollout, verify STS caller identity, subscription/project, region, backend identity and permissions independently. Never commit tokens, keys, state or plans.

## 4. Dependencies and module boundaries

The network child module produces a typed versioned contract; the database child module consumes it and checks matching environment and schema. The root application references the database output; monitoring references application output; audit explicitly depends on monitoring. Terraform's DAG governs graph ordering but not asynchronous replication, readiness, DNS propagation or cutover.

Use explicit `depends_on` only when references cannot express a genuine dependency. Avoid cycles, overbroad module dependencies, apply-time unknown for_each keys, and sibling modules reading each other's internals.

## 5. Lifecycle protection and safe replacements

The database module has a **hard production precondition** requiring backups, encryption, deletion protection and at least three replicas. The audit resource uses `prevent_destroy`; the application resource uses `create_before_destroy` and `triggers_replace` for a controlled replacement exercise. The application postcondition compares the output release with its input. It cannot prove service health. A postcondition failure can leave changes in place. Preconditions that depend on unknown module outputs may also be deferred until apply. The production flags are fictional inputs and create no real backup or encryption service.

**Important:** `prevent_destroy` blocks destruction only while the lifecycle rule is present in configuration; removing the resource block can remove the guard. `create_before_destroy` requires capacity and naming compatibility and cannot guarantee zero downtime. `ignore_changes` can mask dangerous drift. A plan with `["create","delete"]` or `["delete","create"]` is a replacement and is denied by the default policy.

## 6. Repository layout

~~~text
labs/chapter-025/
  versions.tf
  variables.tf
  main.tf
  outputs.tf
  modules/network/{variables,main,outputs}.tf
  modules/database/{variables,main,outputs}.tf
  environments/{dev,prod}.tfvars
  provider-manifest.json
  provider-manifest-dev.json
  capstone-policy.json
  sample-safe-plan.json
  sample-replacement-plan.json
  capstone_policy.py
  test_capstone_policy.py
  run-preflight.sh
  .gitignore
~~~

The sample JSON files represent reduced production plans for offline tests. The CLI uses local modules and the built-in Terraform provider. Use Terraform 1.5 or later for the walkthrough. A compatible OpenTofu build needs separate verification of JSON and built-in provider identities. Stop if the format differs. Do not weaken the checks to make another engine pass.

## 7. Lab A — Reproducible baseline

Use a fresh Bash session in a clean checkout. Avoid injected CLI arguments, workspace overrides or shared TF_DATA_DIR settings. Run these blocks in order. Copy only source files and inputs into fresh private directories to keep local state separate. Record the temporary path for recovery.

~~~bash
set -euo pipefail
umask 077
cd infrastructure-as-code/labs/chapter-025
src=$PWD
terraform version
python3 --version
bash run-preflight.sh
lab=$(mktemp -d)
echo "$lab"
for env in dev prod; do
  dest="$lab/$env"
  mkdir -p "$dest/modules/network" "$dest/modules/database"
  cp versions.tf variables.tf main.tf outputs.tf capstone_policy.py capstone-policy.json "$dest/"
  for mod in network database; do
    cp "modules/$mod/"*.tf "$dest/modules/$mod/"
  done
  cp "environments/$env.tfvars" "$dest/input.tfvars"
done
cp provider-manifest-dev.json "$lab/dev/manifest.json"
cp provider-manifest.json "$lab/prod/manifest.json"
cd "$lab/dev"
terraform init -input=false
terraform validate
terraform graph > graph.dot
terraform plan -input=false -var-file=input.tfvars -out=chapter025.tfplan
terraform show -no-color chapter025.tfplan
terraform show -json chapter025.tfplan | python3 capstone_policy.py manifest.json - capstone-policy.json --initial
~~~

Review the graph for the three implicit links from network through monitoring and the explicit monitoring-to-audit dependency. Require five creations and no other resource changes.

- `module.network.terraform_data.contract`
- `module.database.terraform_data.contract`
- `terraform_data.application`
- `terraform_data.monitoring`
- `terraform_data.audit`

Check release v1, the dev subnet pair, two replicas, the owner and the ticket. Some outputs may remain unknown. Stop on a mismatch. After recording approval, apply the same saved plan. It will not ask again for confirmation.

~~~bash
terraform apply chapter025.tfplan
terraform state list
terraform output -json
rc=0
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode || rc=$?
echo "plan exit=$rc"
[[ "$rc" == 0 ]] || exit 1
~~~

Expect all five records, matching network and database schema version 1, and v1 in both application and monitoring. Exit 0 means no changes, 1 means error and 2 means changes remain. Use fictional inputs because JSON output may reveal sensitive values.

## 8. Lab B — Production contract and negative drills

Run a preview in the isolated prod directory. No production apply is part of this exercise.

~~~bash
(
  cd "$lab/prod"
  terraform init -input=false
  terraform validate
  terraform plan -input=false -var-file=input.tfvars -out=preview.tfplan
  terraform show -json preview.tfplan | python3 capstone_policy.py manifest.json - capstone-policy.json --initial
  rm -f preview.tfplan
  for bad in replicas=1 backup_enabled=false encryption_enabled=false deletion_protection=false; do
    if terraform plan -input=false -var-file=input.tfvars -var="$bad"; then
      echo "Unexpected success for $bad" >&2
      exit 1
    fi
  done
)
~~~

Inspect each failure for the database precondition diagnostic. An unrelated error earns no credit. Counts are integers from 1 to 12, with a minimum of three in this production simulation. The lab requires explicit safety flags and environment-specific synthetic subnet IDs. Real deployments need independent account, VPC and zone checks.

## 9. Lab C — Provider and plan policy

~~~bash
(
  cd "$src"
  python3 capstone_policy.py provider-manifest.json sample-safe-plan.json capstone-policy.json --initial
  rc=0
  python3 capstone_policy.py provider-manifest.json sample-replacement-plan.json capstone-policy.json || rc=$?
  [[ "$rc" == 3 ]] || exit 1
  python3 -m unittest -v test_capstone_policy.py
  bash run-preflight.sh --policy-only
)
~~~

The checker compares provider labels, aliases, regions and identity references with the two exercise profiles. It requires the plan variables to match the selected environment, owner and ticket, validates subnet IDs and production controls and checks the five resource identities. Initial mode requires only creates. Ordinary mode also accepts updates and no-ops. Both modes reject deletes and both replacement orders. The synthetic fixtures do not provide evidence of CLI execution.

Exit 0 means these checks passed, 1 means denial and 2 means invalid usage or unreadable JSON. Exit 3 is a denial specific to a create-then-delete application replacement with no other policy failures. Full preflight requires the selected CLI. Policy-only preflight skips it. Neither mode proves graph correctness, applied values, provider login, freshness, state locking, recovery or approval. Inspect the real configuration and saved plan separately.

## 10. Lab D — Change and failure simulations

For scenarios 1–3, use copies of the production manifest with the safe sample. Confirm each returns 1 and restore the original. Use fictional values only.

**Scenario 1 — Unauthorized provider:** change the manifest provider source to an untrusted namespace; the policy must deny it.

**Scenario 2 — Wrong region:** change primary to an unapproved region; deny. In real cloud operations, verify account and region with the provider API.

**Scenario 3 — Static credentials:** add an `access_key` field or replace the federated identity reference with a plaintext token; deny.

**Scenario 4 — Graph contract break:** in a disposable copy pass the database module a literal network object with schema_version 2, the dev environment and both dev subnet IDs. Expect the schema precondition to fail. An upstream resource output can defer this check until apply, so use the literal for a plan-time drill.

**Scenario 5 — Production safety:** set replicas to one, disable backup/encryption, or disable deletion protection; Terraform must fail.

**Scenario 6 — Replacement.** Stay in the original disposable dev directory with v1 state. An empty directory would plan creation. Inspect the replacement and verify both pipeline statuses. Never apply this preview.

~~~bash
terraform plan -input=false -var-file=input.tfvars -var='release=v2' -out=replace.tfplan
terraform show -no-color replace.tfplan
status=(0 0)
terraform show -json replace.tfplan | python3 capstone_policy.py manifest.json - capstone-policy.json || status=("${PIPESTATUS[@]}")
[[ "${status[0]}" == 0 && "${status[1]}" == 3 ]] || exit 1
rm -f replace.tfplan
terraform plan -input=false -var-file=input.tfvars -detailed-exitcode
~~~

**Scenario 7 — Lifecycle guard.** Expect the audit guard to reject this preview. Confirm the diagnostic specifically names prevent_destroy and the audit record. An unexpected success or unrelated error requires investigation.

~~~bash
if terraform plan -destroy -input=false -var-file=input.tfvars; then
  echo "Audit guard did not block destruction" >&2
  exit 1
fi
~~~

**Scenario 8 — Partial apply:** tabletop a provider timeout after a database update. Freeze concurrent changes, inspect actual state, restore service, replan and seek approval; do not force-unlock or blindly edit state.

## 11. Plan gates and CI/CD workflow

A production pipeline should run pinned Terraform and Python, `fmt`, `init -lockfile=readonly`, `validate`, unit tests, static scans, plan, plan JSON inspection, policy, approval, and **apply the exact saved reviewed plan**. Protect state and plan artifacts as sensitive, enforce single-writer locking, and replan after changes to state or configuration. A no-cloud lab may not generate a provider lock file because it has no external providers.

This GitLab stage list illustrates ordering only. A working pipeline needs jobs, protected approvals and artifact controls.

~~~yaml
stages: [validate, test, plan, policy, approve, apply]
# Pin a reviewed runner image; use federated identity and protected environments.
# Each stage must preserve only approved artifacts with limited retention.
# Never auto-apply production after a policy failure.
~~~

## 12. Production SRE/DBRE use cases

| Platform | Dependency and replacement hazard | Required out-of-band gate |
|---|---|---|
| RDS/Aurora | subnet/KMS/cluster/instance ordering; storage replacement | snapshot/PITR restore, replica lag, cutover |
| PostgreSQL | parameter, extension and instance changes | WAL, backups, failover drill |
| Elasticsearch/OpenSearch | node/storage replacement and shard movement | shard health, disk headroom, search SLO |
| EKS | IAM/VPC/node group and Kubernetes provider bootstrap | PDBs, draining, cluster readiness |
| AKS | subscription/identity/node pool replacement | quota, drain, RBAC and health |
| Redis | cache node replacement/failover | replica convergence, client retries |
| Snowflake | warehouse/grant role changes | least privilege, query/cost baselines |
| Kafka/MSK | broker/VPC/replication topology | ISR, quorum, consumer lag |

## 13. Troubleshooting

| Symptom | Likely cause | Operator response |
|---|---|---|
| Provider version conflict | incompatible constraints | review lock and module requirements |
| Wrong cloud account | default/expired identity | stop, verify caller and backend |
| Missing alias | child module wiring | declare configuration_aliases and pass providers |
| Cycle detected | circular reference/depends_on | inspect graph and split ownership |
| Data source deferred | unknown inputs or broad depends_on | inspect plan and dependency chain |
| Module contract mismatch | schema/env drift | version interface and migrate |
| Production precondition fails | unsafe backup/replica settings | correct input, do not bypass |
| Replacement denied | immutable field or trigger | create migration and rollback plan |
| prevent_destroy blocks cleanup | guard working | use disposable lab-only cleanup |
| Plan stale | state changed since review | replan and reapprove |
| Apply partially fails | API timeout, rate limit | inspect state/remote health, recover |
| Healthy Terraform, unhealthy DB | readiness outside IaC | follow DBRE incident runbook |

## 14. Production runbooks

**Change approval:** verify commit, identity, backend, lock, drift, backups, restore test, SLO baseline, plan JSON, replacement gate, DBRE owner approval and maintenance window.

**Wrong identity:** immediately stop apply; capture sanitized caller identity/account/region/backend, inspect potential impact, correct federation, replan, reapprove.

**Stateful replacement:** confirm capacity for dual running, snapshot/PITR, replica sync, DNS/client cutover, health gates, rollback and post-change validation.

**Policy failure:** preserve denial evidence, fix source input or propose reviewed exception outside the default fail-closed policy; never mutate policy in the same unreviewed change to force success.

**Partial apply / recovery:** freeze concurrent writers; inspect state and actual resources; prioritize data/service recovery; reconcile drift through a fresh reviewed plan; document RCA/COA.

**DR exercise:** prove restore and application connectivity against explicit RPO/RTO, not just Terraform resource creation.

## 15. Acceptance rubric (100 points)

| Area | Points |
|---|---:|
| Provider source, alias and authentication controls | 15 |
| Graph and cross-module contracts | 20 |
| Lifecycle and production preconditions | 20 |
| Reproducible local plan/apply and idempotence | 15 |
| Automated policy, tests and negative drills | 20 |
| Runbooks, recovery and audit evidence | 10 |

**Pass:** 85+ with no critical failures. Critical failures include plaintext credentials, unverified production identity, destructive plan bypass, missing backup/recovery evidence, cross-environment state reuse or unapproved guard removal.

Record sanitized versions, graph, policy output, plan action summary, unit-test evidence, production negative-drill results, and approved cleanup. **Publication is not proof that Terraform or tests have been executed.**

## 16. Cleanup and guardrail warning

Only after explicit lab cleanup approval, verify the local backend and the five disposable dev addresses. Keep the audit resource in the configuration. Change only the guard in the private dev copy. Never use this procedure on shared state or production resources.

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

Cleanup is a separately reviewed destructive operation outside the normal policy. Stop unless the plan contains exactly the five expected local deletions. If cleanup fails, preserve state until reconciled.

~~~bash
terraform apply cleanup.tfplan
remaining=$(terraform state list)
[[ -z "$remaining" ]] || exit 1
rm -f chapter025.tfplan cleanup.tfplan graph.dot
cd "$src"
git status --short
~~~

After confirming empty dev state and no prod apply, discard the temporary directories according to local retention rules. Keep only sanitized evidence.

## 17. Final assessment questions

What does a provider alias select? Why is `.terraform.lock.hcl` reviewed? How does module output create an implicit edge? When is depends_on justified? What does a precondition block? What does postcondition fail to prove? Why is prevent_destroy not permanent? How does create_before_destroy change replacement ordering? What does a plan JSON replacement look like? Why is a JSON fixture not live evidence? How is state/backend identity verified? What constitutes a DBRE-safe rollback?

> **Operational check.** Aliased provider configurations require explicit wiring into a child module. [Module provider wiring](https://developer.hashicorp.com/terraform/language/modules/develop/providers).

## References

- [Provider requirements](https://developer.hashicorp.com/terraform/language/providers/requirements)
- [Module provider wiring](https://developer.hashicorp.com/terraform/language/modules/develop/providers)
- [Lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Dependency graphs](https://developer.hashicorp.com/terraform/internals/graph)
- [Explicit dependencies](https://developer.hashicorp.com/terraform/language/meta-arguments/depends_on)
- [Lifecycle rules](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Conditions](https://developer.hashicorp.com/terraform/language/validate)
- [Built-in terraform_data](https://developer.hashicorp.com/terraform/language/resources/terraform-data)
- [Plan JSON format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Plan exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Inspecting saved plans](https://developer.hashicorp.com/terraform/cli/commands/show)
- [Applying saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)

[← 024](024-terraform-lifecycle-meta-arguments-preconditions-postconditions-safe-replacement-strategies.md) · [Part 05](../README.md#part-05) · [Contents](../README.md) · [Lab 025](../labs/chapter-025/) · [026 →](026-terraform-state-architecture-state-files-metadata-backend-fundamentals.md)
