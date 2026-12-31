# Chapter 075 — Pulumi Enterprise Platform Automation, Multi-Cloud SRE/DBRE Reliability Capstone

[← 074](074-pulumi-automation-api-ci-cd-policy-as-code-enterprise-delivery.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 075](../labs/chapter-075/) · [076 →](076-iac-ci-cd-foundations-pipeline-architecture-gitops-integration.md)

**Part 15 — Pulumi · Chapter 075/120 · Final enterprise capstone**

## Outcomes

AWS has completed promotion. An Azure canary now reports 45 seconds of replica lag, and the GCP job has not started. What should the release controller stop, and what has already changed? This capstone combines Chapters 071–074 to answer that question with a rollout simulation, Pulumi mocks and isolated Automation API previews.

Use Python 3.12 and Bash. Optional native validation needs Linux x86-64, venv, curl, tar, sha256sum and installation network access. All cloud names are synthetic labels. No cloud account is required.

## 1. Reference architecture

Use a release controller to coordinate independently authorized targets. Each target has its own stack, provider configuration, access scope and approval. The controller records which operations completed. A successful update in one stack remains in effect if another fails.

| Layer | Responsibility | Evidence |
|---|---|---|
| CI | Check source, dependencies, policy and release identity | Immutable revision, verified artifacts and policy version |
| Identity | Obtain short-lived credentials on a protected runner | Actual principal, token audience and allowed scope |
| Automation API | Select the authorized stack and obtain a fresh preview | Backend URL, stack identity, operations and URNs |
| DBRE | Assess replacement risk and recoverability | Restore test, write ownership, lag and recovery objectives |
| SRE | Evaluate canary health and stop conditions | Timestamped metrics, operation IDs and decision history |
| Release owner | Reconcile partial success before retry | Per-target inventory and an approved recovery plan |

A component groups resources. A provider instance directs operations to a particular service or account. Neither substitutes for access control. A Pulumi dependency expresses ordering within a graph. Cross-stack ordering, shared-service readiness and promotion require explicit coordination.

## 2. Multi-cloud governance contract

| Lab stack | Required real-world identity checks | Example failure |
|---|---|---|
| dev-aws | Effective role, AWS account and region | Role resolves to an unexpected account |
| dev-azure | Principal, tenant, subscription and resource location | Correct tenant but wrong subscription |
| dev-gcp | Principal, project and resource region or zone | Default project overrides the intended target |

Verify identity before preview and again before update. Separate credentials for the backend, secrets provider and infrastructure providers. Restrict state exports and history because ordinary metadata can remain visible. Serialize operations per stack and coordinate shared resources across stacks. Preserve lock ownership and stop on an uncertain operation status.

Bind approvals to the reviewed source, configuration, target, policy and preview. Require fresh authorization when any of them changes. Collect backup, restore, cost, retention and error-budget evidence from independent systems. The lab's review strings and JSON flags simulate those records.

## 3. Stateful recovery across clouds

In the local exercise, each cloud name identifies a synthetic target. The policy rejects a mismatched stack and target. A successful preview leaves the checkpoint empty. Verify the effective cloud identity and database recovery point independently before any real deployment.

A service that can start in three clouds still needs a data recovery design. For this exercise, assume one authoritative PostgreSQL writer per dataset. Identify every consumer of that writer, including workers outside the request path.

| Platform | Recovery fact | DBRE verification |
|---|---|---|
| Amazon RDS for PostgreSQL | A DB instance point-in-time restore creates a new instance | Validate endpoint, security settings, transaction history and application connectivity |
| Azure Database for PostgreSQL Flexible Server | Read replicas receive changes asynchronously | Measure replay progress and check for missing acknowledged writes before promotion |
| Cloud SQL for PostgreSQL | Point-in-time recovery can create a new instance | Verify recovery window, target location, access and client cutover |

These are separate recovery mechanisms. A cross-cloud design must specify how initial copies, change capture, schema changes, transaction ordering, duplicates and failed delivery are handled. Before enabling a replacement writer, fence the former writer and prove that only the intended destination accepts writes. If fencing or consistency is uncertain, keep writes paused and escalate.

Exercise the surrounding services too. Confirm Kubernetes capacity and disruption budgets, rebuild disposable caches from authoritative data, validate stream offsets and replay semantics, and compare search results with source records after reindexing. Recovering a Pulumi checkpoint alone cannot restore any of those datasets.

## 4. Lab A — Review the deployment contract

From the repository root, run the standard-library suite.

~~~bash
cd infrastructure-as-code/labs/chapter-075
bash run-preflight.sh
~~~

Expect a safe fixture pass, an intentional unsafe fixture denial and 80 passing policy tests. Full Python discovery also includes six SDK mock tests, for 86 in total. The [enterprise gate](../labs/chapter-075/enterprise_gate.py) checks synthetic target identifiers, required fields, Boolean controls, a fixed policy baseline and reviewed file hashes. A denial returns 1. Invalid JSON returns 2. Review hash changes independently. A contributor who can rewrite the gate can also rewrite its baseline.

The fixture's dev stack models the mock exercise. The preview stack map names the three independent targets used in Lab C. Neither verifies real cloud identity.

## 5. Lab B — Inject a partial rollout failure

The [rollout simulator](../labs/chapter-075/orchestrator.py) visits AWS, Azure and GCP in that order for this exercise. Each target goes through validation, preview, approval, backup verification, canary, health, audit readiness, promotion and final audit. This ordering is a teaching choice. In a real release, assess recovery evidence during approval and reconfirm it before the canary.

Stay in the lab directory for the remaining commands.

~~~bash
python3 - <<'PY'
from orchestrator import Rollout, ORDER, TARGETS, healthy
rollout = Rollout()
try:
    for cloud in TARGETS:
        for stage in ORDER:
            lag = 45 if cloud == "azure" else 3
            decision = healthy(1800, 0.002, 190, lag) if stage == "health" else True
            rollout.advance(cloud, stage, passed=decision, review=cloud+"-r1")
except PermissionError as error:
    print(error)
print("Promoted", rollout.promoted)
if not rollout.stopped or rollout.promoted != ("aws",):
    raise SystemExit("Unexpected rollout outcome")
PY
~~~

The example assumes 1,000 or more requests over five minutes, error fraction below 1%, p99 at most 250 ms and replica lag at most 30 seconds. These are illustrative release thresholds. Use fresh, target-specific telemetry in production. The simulator checks numeric values and cannot establish when they were collected.

**Expected decision.** Stop at Azure health. AWS remains promoted. Azure may have canary changes and needs inspection. GCP remains untouched. A stopped run cannot resume. Check operation IDs, live resources and checkpoints before approving a new run. Reconcile completed targets first to avoid duplicating work.

The tests inject a denial at each of 27 target-stage combinations. Missing audit readiness blocks promotion. A failed final audit occurs after promotion, so the simulator records the change and halts subsequent work. A new approval cannot erase that history.

## 6. Lab C — Compare mocks and native previews

Review the [installer](../labs/chapter-075/run-native.sh) and [preview runner](../labs/chapter-075/automation_preview.py) before executing trusted code. The installer verifies the CLI archive and pins direct SDK versions. Production builds also need transitive dependency locks and provenance verification.

~~~bash
bash run-native.sh
~~~

The command reruns the 80 offline tests, runs six SDK mock tests and then exercises three disposable stacks. To use only the mocks with the pinned packages already installed, run `bash run-preflight.sh --mocks`.

- The [mock component](../labs/chapter-075/components.py) models three protected synthetic children in one stack. Tests check synthetic IDs, qualified URNs and inputs. An encryption request in a mock cannot prove storage encryption.
- The native program registers one synthetic component in each fresh stack. A [mandatory policy](../labs/chapter-075/policy/__main__.py) checks its name against the stack URN. Each wrong target must fail with the expected diagnostic.
- For each matching target, the runner checks two proposed creates, the stack root and component. It checks exact URNs and an empty checkpoint. Stack creation and configuration write local files. No update or destroy runs.

| Stack | Must reject | Must accept |
|---|---|---|
| dev-aws | azure | aws |
| dev-azure | gcp | azure |
| dev-gcp | aws | gcp |

The CLI home, file backend and passphrase are disposable. The test does not install cloud providers or validate their schemas. Local policy enforcement must be independently required on production updates.

## 7. Lab D — Recovery decision

A region outage begins at 10:00 UTC. The last verified recoverable transaction is from 09:56. Service passes application checks at 10:32. The exercise allows five minutes of data loss and 30 minutes of downtime. Express timestamps as seconds since 09:55.

~~~bash
python3 - <<'PY'
from orchestrator import recovery
result = recovery(60, 300, 2220)
print(result)
if result != dict(loss_s=240, elapsed_s=1920, rpo_met=True, rto_met=False):
    raise SystemExit("Review the recovery timeline")
PY
~~~

The four-minute recovery-point gap meets the RPO. The 32-minute recovery misses the RTO by two minutes. The gap measures potential loss in time. Reconcile acknowledged transactions to establish actual missing records. Replica lag by itself cannot establish the recoverable point.

Now add an RDS replacement proposal, elevated Azure lag and a GCP identity mismatch. Freeze the rollout. Block the replacement, verify backups and key access, inspect replay progress and isolate the unexpected identity. Assign an incident commander and enlist DBRE and security owners. Resume only after fencing, consistency checks, fresh previews, approval and a recovery decision. Record any missed objective for follow-up.

## 8. Lab E — Acceptance evidence

Submit a target matrix, pinned dependency inventory, signed approvals, policy results, redacted previews and a per-target decision log. Include a restore timeline, application consistency checks, SLO dashboard, cost and retention review, incident actions and named owners. Keep raw checkpoints and credentials out of the report. Use the [acceptance record](../labs/chapter-075/acceptance.md) to separate local results from outstanding operational evidence.

## 9. Production incident simulations

| Scenario | Detection | Containment |
|---|---|---|
| Wrong AWS account | caller mismatch | stop |
| Wrong Azure subscription | subscription mismatch | stop |
| Wrong GCP project | project mismatch | stop |
| Stack/backend mismatch | URN or backend mismatch | abort |
| OIDC audience error | claims mismatch | deny federation and inspect trust |
| CI token leak | audit finding | rotate |
| Tampered provider plugin | digest mismatch | quarantine |
| SDK/CLI incompatibility | runtime error | pin |
| Component parent rename | unexpected replace | alias review |
| Missing dependency edge | ordering race | halt |
| Secret Output in logs | secret scan | revoke |
| State backend outage | operation failure | freeze |
| Concurrent update lock | lock conflict | identify owner |
| Checkpoint corruption | restore mismatch | isolate |
| Lost encryption key | decrypt failure | preserve ciphertext |
| Unexpected destroy | preview delete | reject |
| RDS/Aurora replacement | data risk | DBRE PITR gate |
| PostgreSQL replica lag | replication alert | stop |
| MongoDB election instability | stepdown | preserve quorum |
| Redis failover | p99 increase | pause |
| MSK ISR shrink | replica alarm | halt |
| OpenSearch disk pressure | IOPS/latency | capacity plan |
| EKS rollout disruption | PDB error | stop |
| AKS node drain failure | eviction error | stop |
| GKE quota exhaustion | scheduling failure | halt |
| Backup integrity failure | checksum mismatch | block |
| RPO/RTO breach | recovery drill | incident command |
| Canary SLO regression | error budget burn | stop promotion |
| Cross-cloud partial rollout | version mismatch | freeze and reconcile |
| FinOps cost spike | budget alert | review |
| Drift after hotfix | refresh delta | reconcile owner |
| Missing audit evidence | compliance gap | reject |

## 10. Production runbooks

**R1 Preflight** — verify project/stack/backend, AWS/Azure/GCP targets, approvals, pins and policy.

**R2 Identity** — check federated token audience/subject, account scopes, RBAC/IAM and token expiry.

**R3 Supply chain** — verify CLI/SDK/provider digests and component provenance.

**R4 Preview** — inspect creates, replacements, deletes, aliases, stateful protections and policy failures.

**R5 Canary** — halt promotion on SLO regression, capture telemetry and decide recovery with owners.

**R6 Stateful recovery** — validate PITR, snapshots, replica lag/quorum, RPO/RTO and restore drills.

**R7 State outage** — preserve checkpoints, confirm lock owner, restore only under change control.

**R8 Cross-cloud incident** — freeze rollouts, evaluate data consistency, network and identity, coordinate DBRE.

**R9 FinOps** — audit retained resources, orphaned storage, tags, budgets and owner.

**R10 Post-change** — verify backups, SLO, state protection, drift, audit and handover.

## 11. Final 100-point assessment

| Domain | Points |
|---|---:|
| Multi-cloud Pulumi architecture, components and providers | 15 |
| Stack identity, state, secrets and recovery | 15 |
| Automation API, CI/CD, workload identity | 15 |
| Governance, previews, policy and approvals | 15 |
| Automated tests and negative scenarios | 15 |
| Stateful DBRE recovery, RPO/RTO and SLO | 15 |
| Runbooks, audit, FinOps and handover | 10 |
| **Total** | **100** |

**Pass** — at least 85/100 and zero critical findings with signed SRE/DBRE/security acceptance. Critical failures include wrong target, unauthorized destroy/replacement, leaked secret, missing backup, compromised state, missing approvals, failed SLO or unverified DR.

## 12. Part 15 completion

Chapters 071–075 cover Pulumi foundations, components, configuration and recovery, Automation API delivery and the multi-cloud capstone. Local validation closes this part of the tutorial review. Production acceptance remains open.

> **Operational check.** Mocked unit tests avoid provisioning real infrastructure. They cannot establish service-side permissions or availability. [Pulumi unit testing](https://www.pulumi.com/docs/iac/guides/testing/unit/).

## 13. Official references

- [Pulumi stacks](https://www.pulumi.com/docs/iac/concepts/stacks/)
- [Components](https://www.pulumi.com/docs/iac/concepts/components/)
- [Resource providers](https://www.pulumi.com/docs/iac/concepts/providers/)
- [State and backends](https://www.pulumi.com/docs/iac/concepts/state-and-backends/)
- [Pulumi unit testing](https://www.pulumi.com/docs/iac/guides/testing/unit/)
- [Pulumi Python SDK](https://www.pulumi.com/docs/reference/pkg/python/pulumi/)
- [Automation API](https://www.pulumi.com/docs/iac/concepts/automation-api/)
- [Secrets handling](https://www.pulumi.com/docs/iac/concepts/secrets/)
- [Amazon RDS point-in-time restore](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)
- [Azure PostgreSQL read replicas](https://learn.microsoft.com/en-us/azure/postgresql/read-replica/concepts-read-replicas)
- [Cloud SQL for PostgreSQL point-in-time recovery](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/pitr)
- [Recovery objectives for downtime and data loss](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)

[← 074](074-pulumi-automation-api-ci-cd-policy-as-code-enterprise-delivery.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 075](../labs/chapter-075/) · [076 →](076-iac-ci-cd-foundations-pipeline-architecture-gitops-integration.md)
