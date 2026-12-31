# Chapter 086 — IaC Testing Strategy, Static Validation, Unit Tests and Policy Test Automation

[← 085](085-enterprise-iac-security-policy-zero-trust-production-readiness-capstone.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 086](../labs/chapter-086/) · [087 →](087-iac-integration-testing-ephemeral-environments-terratest-molecule-cloud-resource-validation.md)

**Part 18 — Testing and Compliance · Chapter 086/120 · Enterprise SRE/DevOps/DBRE**

## Objectives and scope

A team changes its backup retention minimum from seven days to six. Formatting and syntax checks still pass. Which test would catch the change, and how would you prove the test works?

Use the Python lab to check evidence quality, Terraform and OpenTofu to exercise a module without applying infrastructure, and Open Policy Agent (OPA) to test a rule against generated plans. Then deliberately weaken a temporary copy of the rule. The seven-day minimum is a teaching choice.

## 1. Test pyramid and architecture

Run fast deterministic checks on every change. Reserve isolated infrastructure and recovery exercises for behavior that depends on live systems. Record what each check observed and what remains unknown.

| Layer | Typical tools | Pass condition | What it cannot prove |
|---|---|---|---|
| Format/syntax | terraform fmt/validate, tofu fmt/validate, cfn-lint, bicep build, ansible-lint | valid configuration | safe real deployment |
| IaC static/security | Checkov, Trivy config, tfsec legacy, custom scanners | no unapproved critical findings | real IAM enforcement |
| Unit/module | plan-only module tests, pytest, Pulumi mocks, Pester where relevant | deterministic expected outputs | actual provider effects |
| Policy | OPA/Rego `opa test`, Sentinel test, CloudFormation Guard | deny negative fixtures | correct policy attachment/enforcement |
| Preview | Pulumi preview, Terraform plan, Bicep what-if | intended target and reviewed changes | successful execution |
| Integration | Terratest, ephemeral cloud/cluster, Molecule, Testcontainers | resource behavior and teardown | long-term reliability |
| Recovery | PITR, backup restore, failover, GitOps rollback | measured RPO/RTO and SLO | every future incident |
| Compliance | immutable logs, owner, controls, evidence | traceable signed acceptance | external certification |

## 2. Terraform/OpenTofu testing

Formatting checks style. Validation checks configuration consistency against installed schemas. Initialize a fresh validation directory with `terraform init -backend=false` when the backend is unnecessary. This can still install dependencies. A real backend-dependent plan needs its own initialized working directory, verified identity and target.

Terraform test runs default to apply when the command is omitted. Explicitly choose `command = plan` for plan-only assertions. Even a plan can contact a provider. The lab uses only the built-in `terraform_data` resource with synthetic input and no external providers. It creates no database or backups.

| Input in days | Expected outcome | Reason |
|---|---|---|
| Omitted | Plan shows 14 | Check the default |
| 7 | Plan shows 7 | Minimum is inclusive |
| 6 | Variable validation fails | Below the minimum |
| 7.5 | Variable validation fails | Retention must be a whole number |

The last two runs use `expect_failures` for the named variable. An unrelated initialization error is never an acceptable negative result. The [native runner](../labs/chapter-086/run-native.sh) copies the same test definitions into an isolated directory using the respective engine’s filename convention.

With `-detailed-exitcode`, plan exit 0 means no changes, 1 means an error and 2 means planned changes. A fresh lab must propose exactly one create. The runner therefore requires 2 followed by a policy allow. In a general pipeline handle a legitimate no-op separately. Protect both binary plans and JSON exports because sensitive values can be present.

## 3. Pulumi, CloudFormation, Bicep and Ansible

| Tool | First check | Additional evidence |
|---|---|---|
| Pulumi | Use mocks to assert resource inputs | Inspect preview for the intended stack and rehearse provider behavior in isolation |
| CloudFormation | Lint and evaluate Guard rules | Review replacements and retention in a change set, then test execution permissions in staging |
| Azure Bicep | Build and lint | Review what-if at the intended scope and investigate unresolved properties |
| Ansible | Check syntax, lint and verify inventory | Test supported modules in check mode, redact diffs and run an idempotence pass on disposable hosts |

Check mode depends on module support. Explicit task overrides can still execute changes. Keep production credentials out of untrusted validation jobs.

## 4. Kubernetes and GitOps testing

Render Helm charts and Kustomize overlays and inspect the resulting namespaces, object identities and schemas. Server-side dry-run asks a real API server to evaluate the request without persisting it. It requires authorization and compatible admission webhooks. It cannot demonstrate scheduling, volume attachment or controller convergence.

In an isolated cluster, verify allowed and forbidden RBAC requests, Pod Security, DNS, egress, storage provisioning and disruption behavior. Confirm the controller observes the intended Git revision. Coordinate rollback with Argo CD or Flux so reconciliation does not undo an emergency change.

## 5. Policy-as-code automation

Test a known allow, a known denial and an evaluation error separately. In OPA, a defined false decision can accompany process exit 0. Require explicit true for the reviewed Boolean query. Require discovered tests with `opa test --fail-on-empty`. Verify the policy revision, attachment, enforcement mode and override permissions in the target system.

The [Rego rule](../labs/chapter-086/native/backup.rego) accepts one managed creation at the expected address with a lab target and valid retention. The narrow contract intentionally rejects no-op and update plans. Real adapters must handle supported plan versions, unknown fields, deletes and both replacement orders. Also test public exposure, identity scope and recovery requirements for actual providers.

A negative test changes input while holding the policy fixed. A mutation test changes the implementation while holding the tests fixed. A surviving mutation means the tests did not distinguish that change. Investigate whether it altered observable behavior before adding another test.

## 6. Test environment, data and evidence governance

Use ephemeral isolated cloud accounts/projects, namespaces, resource prefixes, TTL tags and budget alarms. Seed only synthetic or properly anonymized data. Keep CI outputs, Terraform plans, state snapshots, Kubernetes Secrets and DB connection strings restricted. Pin image digests, dependencies and actions. Record source SHA, artifact digest, target, test tool version, policy bundle, run ID, timestamps, approval and cleanup outcome. A test report without independently verified execution logs leaves execution unconfirmed.

## 7. DBRE testing and reliability acceptance

Test the boundary using the JSON submitted to the gate. A reported recovery point gap of 15.0000000000000001 minutes exceeds a 15-minute objective even if conversion to a float displays 15. The reader rejects observations that lose decimal precision during conversion. Keep the original measurement for investigation.

| System | Test | Failure to simulate | Acceptance |
|---|---|---|---|
| PostgreSQL/RDS/Aurora | migration, lock, PITR, replica lag | failed restore or KMS denial | measured RPO/RTO, no data corruption |
| MongoDB | role, TLS, replica failover, backup | quorum loss, oplog window | consistent restore and healthy election |
| Redis | ACL, persistence, failover | stale connection pool, memory pressure | SLO and integrity restored |
| Kafka/MSK | ACL, producer/consumer, ISR | partition leader loss, lag | no unintended loss, recovery |
| OpenSearch/Elasticsearch | snapshot, shard placement, query load | IOPS saturation, rejected requests | snapshot restore and latency SLO |
| Snowflake | role grants, pipeline integration | warehouse failure, stale CDC | reconciliation and pipeline health |
| EKS/AKS/GKE | PDB, CSI restore, node drain | admission and CNI outage | restored stateful service |

Define RPO/RTO and error budgets **before** the drill. Production change approval should require real backup restorability and monitored rollback, not just a `backup_exists=true` field.

## 8. Executable hands-on labs

### Lab A — Offline evidence gate

Start at the repository root with Bash and Python 3.10+. Stay in the [lab directory](../labs/chapter-086/) for all remaining commands.

~~~bash
cd infrastructure-as-code/labs/chapter-086
bash run-preflight.sh
~~~

Expect the safe input to pass, the unsafe input to fail for cloud target, destruction and policy enforcement, then 111 tests to pass. The script requires exit 1 for the expected denial. Exit 2 for invalid invocation or unreadable primary JSON fails the run.

The gate checks 30 declarations, the digest of native/main.tf and a synthetic matrix. The matrix describes a fictional run with 50 unit tests including 25 negative cases. Those figures are independent of the actual Python suite. The digest covers the module file only. A production release must independently bind the complete input set, tool versions, approved plan and signed results to its target.

### Lab B — Native module and policy tests

The local exercise used Terraform 1.11.4, OpenTofu 1.9.1 and OPA 1.23.3 on PATH. Run each engine in a separate temporary directory through the script.

~~~bash
bash run-native.sh terraform
bash run-native.sh tofu
~~~

For each engine expect formatting and validation success, four passing module tests, 12 passing Rego tests and an allowed preview with one create. Both runs use the same 12 Rego cases. The runner removes its temporary directory on exit. Do not apply the generated plan.

### Lab C — Prove the test catches a regression

~~~bash
bash mutation-check.sh
~~~

The script lowers the minimum to six in a temporary rule. Expect `test_short: FAIL`, 11 passing cases and a successful mutation check. The original policy stays unchanged. A syntax error or an unexpectedly passing suite fails the exercise. The six-day input now passes the weakened rule, so the test caught the regression in the opening scenario.

### Lab D — Evidence freshness and pipeline order

The matrix records a pass and completion hour for eight layers. The gate derives the oldest age on a fixed exercise clock and rejects missing, future or failed results. It requires at least 20 unit tests, including at least 10 negative tests, zero skipped critical tests and a maximum age of 24 hours. This is evidence validation, not statement or branch coverage.

~~~bash
python3 - <<'LAB'
from coverage_gate import assess
from test_gate import ROOT, read
m = read((ROOT / "fixtures/matrix-safe.json").read_bytes())
assert not assess(m)
m["results"]["restore"]["completed_hour"] = 76
m["max_age_hours"] = 24
assert not assess(m, now=100)
m["results"]["restore"]["completed_hour"] = 75
assert assess(m, now=100) == ["evidence stale or inconsistent"]
LAB
~~~

The simulator requires explicit decisions. Policy unit tests precede the plan stage, which must include evaluating the generated plan. Staging integration, restore and canary evidence must precede final release approval.

~~~bash
python3 - <<'LAB'
from pipeline import Pipeline, STAGES
p = Pipeline()
for stage in STAGES:
    try:
        p.advance(stage, stage != "restore")
    except PermissionError:
        break
assert p.halted and p.completed[-1] == "integration"
print("Stopped before canary and approval")
LAB
~~~

### Lab E — Staging integration blueprint

1. Verify the isolated account, namespace, state key, owner, expiry and budget. Stop for any shared production dependency.
2. Capture the provider-backed preview and a known policy denial. Confirm enforcement independently of the test runner.
3. Provision only in the isolated environment. Test intended and rejected operations, then restore synthetic data to a separate target. Reconcile records, measure recovery and check application health.
4. Preserve redacted results even on failure. Verify cleanup against actual inventory, including storage and snapshots. Escalate leftovers to the named owner. A TTL tag needs a cleanup process.
5. Attach the results to the [acceptance record](../labs/chapter-086/acceptance.md). The example CI jobs run the Python suite only. Native checks and staging have separate evidence requirements.

## 9. Production SRE/DBRE incident simulations

| # | Scenario | Containment |
|---|---|---|
| 1 | Terraform fmt passes but plan destroys RDS | Block deletion and inspect the resource action and recovery plan. |
| 2 | OpenTofu validate succeeds with wrong provider | Verify provider source, version and lockfile against approved inputs. |
| 3 | Pulumi preview misses provider-side replacement | Reproduce with the pinned provider in isolation before release. |
| 4 | CloudFormation lint ignores runtime IAM denial | Check the execution role against the exact proposed operations. |
| 5 | Bicep build succeeds but Azure Policy denies | Review effective assignments and failing resource properties. |
| 6 | Ansible syntax-check passes destructive task | Inspect the affected hosts and rehearse on disposable targets. |
| 7 | Kustomize overlay selects prod namespace | Reject the rendered namespace and inspect overlay selection. |
| 8 | Helm template omits required Secret | Verify the reference and secret delivery path without printing values. |
| 9 | OPA Rego default allow regression | Replay known denials against the last trusted policy. |
| 10 | Sentinel policy set advisory not mandatory | Check workspace scope, overrides and enforcement level. |
| 11 | Kyverno policy audit rather than enforce | Verify admission mode with a prohibited staging request. |
| 12 | Gatekeeper webhook unreachable | Inspect endpoints, certificates and failure behavior. |
| 13 | GitOps sync reverts emergency hotfix | Coordinate a scoped pause and reconcile the owning Git revision. |
| 14 | CI test runner gains prod OIDC identity | Isolate the runner, restrict federation and trace issued sessions. |
| 15 | Test fixture contains real credential | Revoke the credential and trace artifact and log exposure. |
| 16 | State lock race during integration test | Identify the writer and compare state versions before retry. |
| 17 | Testcontainers cleanup deletes wrong volume | Stop cleanup and verify volume labels, backups and ownership. |
| 18 | Molecule test touches prod inventory | Stop batches and inventory affected production hosts. |
| 19 | Terratest test uses shared AWS account | Stop provisioning and reconcile resources by account and run ID. |
| 20 | Ephemeral environment not destroyed | Assign cleanup ownership and inspect dependent resources. |
| 21 | Snapshot test hides schema drift | Compare schemas directly and review the serialized difference. |
| 22 | Golden file updated without review | Restore the reviewed baseline and inspect the proposed change. |
| 23 | Mocked IAM test misses explicit deny | Test the effective principal against actual restrictive policies. |
| 24 | RBAC test lacks cluster scope negative | Add a forbidden cross-namespace and cluster-wide check. |
| 25 | Provider lockfile altered after test | Invalidate earlier results and rerun with approved checksums. |
| 26 | Dependency registry compromise | Quarantine dependencies and verify independent provenance. |
| 27 | Artifact digest changes after approval | Reject the substituted artifact and repeat approval. |
| 28 | Signed provenance issuer mismatch | Check trusted identity and issuer before accepting a rebuild. |
| 29 | Policy bundle version drift | Freeze rollout and replay the reviewed bundle. |
| 30 | OPA test input omits planned deletes | Require the complete resource change list and both replacement orders. |
| 31 | CloudFormation change set differs from tested plan | Recreate and review the exact change set before execution. |
| 32 | Azure what-if reports unknown values | Resolve unknown safety-critical properties before promotion. |
| 33 | Kubernetes server dry-run bypasses webhook | Check webhook matching rules, dry-run support and audit events. |
| 34 | API admission timeout fail-open | Restore admission availability and inspect admitted resources. |
| 35 | PostgreSQL migration unit tests skip locks | Test concurrent writes and lock duration on a disposable copy. |
| 36 | Aurora PITR test cannot decrypt backup | Verify recovery role permissions and the correct regional key. |
| 37 | MongoDB replica set loses quorum | Pause member changes and verify the voting majority. |
| 38 | Redis ACL test breaks application connection | Test fresh logins and pool refresh under the proposed ACL. |
| 39 | Kafka MSK IAM test breaks consumer | Check the consumer principal, group access and lag. |
| 40 | OpenSearch snapshot test exceeds IOPS | Throttle the drill and compare storage latency with the baseline. |
| 41 | Snowflake role test uses ACCOUNTADMIN | Replace elevated credentials with a task-specific role. |
| 42 | EKS network policy blocks DNS | Verify resolver endpoints and scoped DNS egress. |
| 43 | AKS workload identity audience mismatch | Compare the projected audience and federated credential. |
| 44 | GKE service account overgrant | Review inherited permissions and workload bindings. |
| 45 | Canary SLO burn after rollout | Stop expansion and compare canary and control health. |
| 46 | Load test overwhelms staging database | Stop traffic generation and verify recovery of the database. |
| 47 | Synthetic secret scanning false negative | Replay a synthetic marker and check rule and path coverage. |
| 48 | Scanner DB too stale for critical CVE | Refresh the feed and rescan the same artifact digest. |
| 49 | Security exception expires unnoticed | Reopen the finding and invalidate stale approval. |
| 50 | Compliance evidence missing change ticket | Bind the ticket to the exact release and rerun review. |
| 51 | Test report fabricated from self-declared flags | Require independent execution records and immutable receipts. |
| 52 | Backup restore not actually executed | Restore into isolation and validate records and service probes. |
| 53 | RPO exceeds accepted objective | Reconcile the most recent recovered commit against outage time. |
| 54 | RTO exceeds accepted objective | Measure detection, restoration, validation and cutover delays. |
| 55 | Cross-region DR test leaves resources running | Inventory all regions and assign cleanup for residual resources. |
| 56 | Emergency rollback fails due to GitOps | Revert the owning revision and verify observed controller status. |
| 57 | Wrong workspace targeted by plan | Stop before apply and verify backend, workspace and principal. |
| 58 | Test runner logs sensitive Terraform outputs | Restrict logs and rotate exposed values. |
| 59 | Provider schema upgrade changes behavior | Review schema differences and rerun compatibility tests. |
| 60 | Concurrency causes duplicate production applies | Serialize writers and reconcile actual resources before retry. |

## 10. SRE/DBRE runbooks

Use the [incident checklist](../labs/chapter-086/runbook.md) to record the affected revision, owner, failed expectation, containment, retest and closure evidence.

**R1 — CI failure** — classify tool, environment, regression and ownership.

**R2 — Terraform/OpenTofu** — inspect state, provider lock, plan delete/replace and target.

**R3 — Pulumi/CloudFormation/Bicep** — validate preview/change set/what-if and policy.

**R4 — Ansible** — isolate inventory, run syntax/lint/Molecule and audit become.

**R5 — OPA/Sentinel** — replay negative tests, inspect policy bundle and enforcement.

**R6 — Kubernetes** — verify admission, RBAC, CNI, namespace and server dry-run.

**R7 — GitOps** — reconcile source, controller ownership and rollback.

**R8 — Ephemeral cleanup** — identify resource TTL, state locks, finalizers and cost.

**R9 — Secrets** — quarantine CI logs, revoke/rotate, preserve evidence.

**R10 — DBRE restore** — verify backup, KMS, PITR, RPO/RTO and application health.

**R11 — Canary** — monitor SLO/error budget, halt and rollback safely.

**R12 — Audit** — attach redacted native logs, negative tests, cleanup and signed approval.

## 11. Troubleshooting matrix

| Symptom | Investigation | Safe action |
|---|---|---|
| Unit tests green, apply fails | provider APIs, IAM, runtime state | isolate in staging, add integration test |
| OPA tests green, production bypasses | policy set, mode, webhook | block release, verify enforcement |
| Plan proposes database replace | dependency graph, provider schema | stop, require DBRE restore and approval |
| Ephemeral resources remain | teardown logs, finalizers, locks | owner-approved cleanup, cost audit |
| Native dry-run differs from apply | admission, defaults, controllers | staging integration and diff |
| Test runner leaks credentials | logs, artifacts, access scopes | quarantine and rotate |
| Flaky integration tests | shared state, timeouts, data races | isolate resources and pin versions |
| Restore drill exceeds RTO | KMS, storage, network, operator | DR remediation and repeat drill |

## 12. 100-point assessment

| Domain | Points |
|---|---:|
| Test architecture and trust boundaries | 15 |
| Terraform/OpenTofu, Pulumi, CloudFormation, Bicep and Ansible testing | 20 |
| Kubernetes/GitOps and policy-as-code tests | 20 |
| Executable negative tests and CI evidence | 20 |
| DBRE recovery, RPO/RTO and SLO acceptance | 15 |
| Audit, cleanup and runbook handover | 10 |
| **Total** | **100** |

**Pass >=85** with zero critical failures, real native test logs, independent security/SRE/DBRE approval, verified restore and resource cleanup. Critical failures include a destructive production change, policy fail-open, exposed secret, untrusted artifact, missing recovery or failed SLO. **Publication and offline fixtures do not certify production readiness.**

> **Operational check.** Terraform test can provision resources. Check whether each run plans or applies and whether providers are mocked. [Terraform tests](https://developer.hashicorp.com/terraform/language/tests).

## 13. Official references

- [Terraform validation](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Terraform tests](https://developer.hashicorp.com/terraform/language/tests)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [OpenTofu tests](https://opentofu.org/docs/cli/commands/test/)
- [OPA policy testing](https://www.openpolicyagent.org/docs/policy-testing)
- [OPA CLI](https://www.openpolicyagent.org/docs/cli)
- [Pulumi unit tests](https://www.pulumi.com/docs/iac/guides/testing/unit/)
- [CloudFormation change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html)
- [Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Ansible check mode](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Kubernetes API dry-run](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Helm debugging](https://helm.sh/docs/chart_template_guide/debugging/)

[← 085](085-enterprise-iac-security-policy-zero-trust-production-readiness-capstone.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 086](../labs/chapter-086/) · [087 →](087-iac-integration-testing-ephemeral-environments-terratest-molecule-cloud-resource-validation.md)
