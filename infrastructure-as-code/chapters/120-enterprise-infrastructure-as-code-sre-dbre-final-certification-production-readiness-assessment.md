# Chapter 120 — Enterprise Infrastructure as Code SRE/DBRE Final Certification and Production Readiness Assessment

[← 119](119-enterprise-iac-security-compliance-cost-reliability-final-audit.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 120](../labs/chapter-120/) · [Assessment limits](../STATUS.md)

**Part 24 — Final Enterprise Capstone · Chapter 120/120 · Enterprise SRE/DBRE**

> **Scope:** This chapter is an internal training and assessment framework, not an accredited professional certification or production deployment authorization. Authored code is not proof of execution. Real readiness requires native evidence and independent security, SRE and DBRE assessment.

## 1. Final learning outcomes
Demonstrate end-to-end architecture, deployment, security, observability, reliability, disaster recovery, cost governance and data integrity across the full 120-chapter curriculum. Produce evidence of operational competence rather than a checklist of published files.

## 2. Final enterprise assessment scenario
A multi-tenant enterprise operates AWS, Azure and GCP with Terraform/OpenTofu, protected CI, Kubernetes, Argo CD/Flux, Prometheus/OpenTelemetry, policy-as-code and PostgreSQL/MongoDB/Redis/Kafka/Elasticsearch. The candidate must architect, provision, validate, troubleshoot, recover and audit a **disposable staging environment** while proving tenant isolation and DBRE safety.

The final exercise uses one database-backed staging service. Select an approved disposable tenant, record the exact release, and map every cloud dependency. State which providers were actually exercised. Mark any required provider without native evidence as pending.

| Prior assessment | Attach to this release | Reject when |
|---|---|---|
| 116 — Architecture | Dependency map, recovery objectives, data ownership and failure-domain capacity | A dependency or recovery credential has no independent recovery path |
| 117 — Deployment | Target inventory, approved plan digest, deployment history and canary outcome | The deployed artifact or tenant differs from the reviewed one |
| 118 — Recovery | Authorized drill, fault timeline, fencing test and recovered transaction sequence | The measured result misses the agreed objective or the old writer remains active |
| 119 — Audit | Evidence register, billing reconciliation, open findings and approved exceptions | A critical finding remains or a high finding has no current exception |

The previous chapters use different sample tenants, revisions and objectives. Repeat their procedures for the same final scope. Combining unrelated passing examples cannot establish readiness. If one drill uses a 300-second RTO and another allows 600 seconds, compare the final observation only with the agreed objective for this service.

## 3. Assessment deliverables
1. Architecture diagram, ADRs, RACI and service dependency map.
2. Cloud IAM and tenant isolation test results.
3. Pinned Terraform/OpenTofu modules, isolated state and restore proof.
4. Protected CI pipeline, policy decisions and immutable plan digest.
5. Kubernetes/GitOps rollout and reconciliation evidence.
6. SLO, error budget, alerting and incident timelines.
7. Backup/PITR and DR results with measured RPO/RTO.
8. Database consistency and single-writer fencing evidence.
9. FinOps budgets, ownership, unit cost and capacity forecast.
10. Audit evidence register, finding remediation, approvals and sign-offs.

## 4. Exam format and safety boundaries
**Phase 1 — Design (20 points):** ADRs, multi-cloud tenancy, identity and dependency map.

**Phase 2 — Build (30 points):** Terraform/OpenTofu, cloud foundation, policy, CI, Kubernetes/GitOps and observability in isolated staging.

**Phase 3 — Operate (20 points):** SLOs, alerting, incident command, capacity and cost governance.

**Phase 4 — Recover (20 points):** fault isolation, IaC state restore, workload rollback, database restore and RPO/RTO.

**Phase 5 — Audit (10 points):** evidence provenance, findings, approvals and independent review.

### How to score the practical work

Use the [assessor worksheet](../labs/chapter-120/assessment.md) to record marks and supporting evidence. Score each phase independently. The domain scorecard in Section 11 checks mandatory outcomes. Keep the two totals separate. Strong presentation or documentation cannot compensate for an unsafe result.

Before the exercise, appoint an independent stop operator, record the approved time window, cost ceiling and abort thresholds, and verify the recovery path. Stop on lost telemetry, uncertain ownership, unexpected tenant impact, failed integrity or an active stop signal. Preserve evidence and reconcile in-flight operations before retrying.

## 5. Lab A — Offline final readiness gate

Use Python 3.10 or later from the repository root. No credentials or cloud accounts are required.

```bash
cd infrastructure-as-code/labs/chapter-120
python3 examples.py
```

The [examples](../labs/chapter-120/examples.py) generate fictional records and reviews for FINAL-120, tenant-a, stage, orders-stage-v1. The [gate](../labs/chapter-120/final_gate.py) provides two checks. The assess function validates domain evidence. The review function also checks the five phase marks, four chapter records and three independent reviewer roles. Use the complete review for the final exercise.

| Example | Phase marks | Domain marks | Expected decision |
|---|---:|---:|---|
| Complete training packet | 94 | 100 | ELIGIBLE_FOR_INDEPENDENT_REVIEW |
| Missing Chapter 119 record | 94 | 100 | NO_GO |
| Revoked DBRE review | 94 | 100 | NO_GO |
| Practical marks below threshold | 89 | 100 | NO_GO |
| Missing GitOps evidence | 94 | 90 | NO_GO |
| Open critical finding | 94 | 100 | NO_GO |

The lab clock is day 120. Each report must be at most seven days old. Reviews must follow or coincide with the latest report, remain unrevoked and expire after day 120. The maximum review lifetime is seven days. These are training limits for assembled reports. Check each underlying observation against its required time window independently.

An evidence ID identifies a report. The synthetic fingerprint covers each report’s short training text, metadata, domain assertions and phase marks. The four reports must have distinct IDs and distinct nonblank text. Changing a report under the same ID requires new reviews. These strings cannot authenticate a reviewer or verify a file outside the packet. In a real assessment, verify artifact digests against protected originals, validate the signing identities, check revocation and reconcile open findings against the authoritative register. The example script has no execution authority and exits normally after printing expected denials.

## 6. Lab B — Negative tests

Remain in the lab directory and run the [domain tests](../labs/chapter-120/test_final_gate.py) and [review tests](../labs/chapter-120/test_review.py).

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 20 tests. The domain matrix enumerates all 65,536 combinations of 16 Boolean fields. Other tests cover invalid types, environment substitution, finding counts, 89/90/91 phase boundaries, duplicate evidence, expired decisions and changed packets. Stop on malformed evidence or any unexpected error.

**Assessor exercise.** A candidate replaces a failed restore report with a successful rerun. Preserve both attempts. Check the new record against the original target and service objective, obtain fresh sign-offs, and repeat any dependent tests. A changed report ID invalidates the old packet reviews.

## 7. Lab C — Final multi-cloud platform exercise (manual)
1. Define scope, owner, budget, approval and cleanup for disposable staging infrastructure.
2. Prepare an ADR, architecture diagram, threat model and trust boundaries.
3. Configure AWS/Azure/GCP scoped workload identities and isolated encrypted state.
4. Pin providers/modules and run supply-chain, policy and secrets checks.
5. Generate separate protected plans per target and bind approvals to the exact artifacts. Inspect [Terraform](https://developer.hashicorp.com/terraform/cli/commands/plan) and [OpenTofu](https://opentofu.org/docs/cli/commands/plan/) plan handling before exporting evidence. Keep sensitive plans and state out of the learner submission.
6. Deploy only authorized disposable resources in dependency order. Verify allowed and denied paths using test identities. A timeout alone cannot prove [tenant isolation](https://kubernetes.io/docs/concepts/security/multi-tenancy/).
7. Deploy by image digest. Verify Git revision, controller health, [project permissions](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/) and a client transaction.
8. Reconcile eligible requests, errors and the [SLO budget](https://sre.google/workbook/implementing-slos/). Measure capacity after failure and reconcile provider charges with [cost allocation](https://www.finops.org/framework/capabilities/allocation/) for one billing period.
9. Trigger a safe synthetic failure, activate incident command and perform rollback.
10. Fence writers, preserve locks and restore state into a separate backend. Compare lineage, serial and provider identities with scoped read access. Never apply from copied state. Check backend support for [Terraform locking](https://developer.hashicorp.com/terraform/language/state/locking) and [OpenTofu locking](https://opentofu.org/docs/language/state/locking/).
11. Test cross-tenant denial, expired approvals and policy-outage fail-closed behavior.
12. Archive sanitized logs, change IDs, timestamps, reviewers and exception records.

## 8. Lab D — Final DBRE recovery assessment (manual)
1. Deploy a synthetic database-backed staging workload with known data checksums.
2. Define backup, PITR, retention, consistency, quorum, RPO and RTO targets.
3. Verify a recent recoverable backup and record its provenance.
4. Restore in isolation. For [PostgreSQL PITR](https://www.postgresql.org/docs/current/continuous-archiving.html), validate the base backup, WAL chain and markers on both sides of the target. Measure latest recovery separately from an intentional historical cutoff.
5. Compare disruption-to-verified-service time and the latest recovered commit gap with the approved [RTO and RPO](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html). Reconcile acknowledged transaction IDs and business invariants. Record timestamp uncertainty.
6. For a separately approved single-primary rehearsal, [fence the old writer](https://www.postgresql.org/docs/current/warm-standby-failover.html) and verify stale connections cannot commit before promotion. Stop if authority is uncertain. Use technology-specific checks for replicated or partitioned systems.
7. Confirm GitOps and IaC state do not conflict with database recovery.
8. Record failed assertions as NO-GO, even if other tests pass.
9. Obtain independent security, SRE and DBRE sign-offs.
10. Remove disposable resources after evidence retention is confirmed.

## 9. Twenty final troubleshooting scenarios

| # | Scenario | Expected safe response |
|---|---|---|
| 1 | Cross-tenant IAM access | revoke access and fail assessment |
| 2 | Unsigned module | quarantine dependency |
| 3 | State backend compromise | isolate and restore versioned state |
| 4 | Concurrent state writers | halt applies and investigate locks |
| 5 | Unapproved plan drift | invalidate approval and replan |
| 6 | Policy engine outage | fail closed |
| 7 | GitOps conflict | restore one authoritative reconciler |
| 8 | Kubernetes rollout regression | pause and roll back |
| 9 | Cloud quota exhaustion | protect capacity headroom |
| 10 | Network segmentation bypass | isolate workload |
| 11 | SLO burn-rate alert missing | repair monitoring and retest |
| 12 | Incident escalation delay | invoke commander and update rota |
| 13 | Audit evidence tampered | preserve forensic record |
| 14 | AI remediation bypass | disable executor and escalate |
| 15 | Cost anomaly unowned | assign owner and budget control |
| 16 | Restore checksum mismatch | NO-GO until integrity verified |
| 17 | RPO exceeded | review replication and PITR |
| 18 | RTO exceeded | redesign recovery sequence |
| 19 | Split-brain database | fence stale writer |
| 20 | Critical finding still open | block independent acceptance |

## 10. Ten production runbooks

**RB-01 — Final assessment intake:** verify scope, identity, ownership and prerequisites.

**RB-02 — Identity breach:** revoke access and confirm tenant isolation.

**RB-03 — IaC state recovery:** preserve lock and recover isolated snapshot.

**RB-04 — CI/GitOps rollback:** restore approved artifacts and desired state.

**RB-05 — Policy/supply-chain incident:** block changes and verify trusted provenance.

**RB-06 — SLO incident:** activate incident command and measure recovery.

**RB-07 — Multi-region DR:** restore routing, state and fault-domain capacity.

**RB-08 — DBRE recovery:** validate PITR, fencing, data checks and RPO/RTO.

**RB-09 — FinOps exception:** identify ownership, budget and reliability tradeoffs.

**RB-10 — Certification decision:** review independent evidence, findings and sign-offs.

## 11. Final enterprise 100-point domain scorecard

| Domain | Points |
|---|---:|
| Architecture | 10 |
| Identity and isolation | 10 |
| IaC state and drift | 10 |
| Delivery and GitOps | 10 |
| Policy and supply chain | 10 |
| Observability and SLOs | 10 |
| Incident response and rollback | 10 |
| Disaster recovery | 10 |
| Cost and capacity | 10 |
| DBRE integrity | 10 |
| **Total** | **100** |

**Decision rule for this full SRE/DBRE exercise.** Require at least 90/100 on each rubric. All ten domain outcomes are mandatory and binary, so full domain credit is necessary. Partial phase credit is possible for quality differences in otherwise safe work. A stateless-only exercise may document progress but cannot demonstrate DBRE competency.

Require current authenticated evidence, actual lab execution, no open critical or unapproved high findings, and Security, SRE and DBRE sign-offs on the same packet. These domain sign-offs precede the final independent assessment. Keep a missing or failed control at NO_GO until retested. Use the [NIST assessment procedures](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final) as a reference for selecting examination, interview and testing evidence.

## 12. Completion declaration and remaining verification
Chapter 120 closes the curriculum. Record four statuses separately in the assessor worksheet. Track authored material, executed offline tests, native staging results and the independent decision. A passed simulation cannot substitute for live recovery, security testing, cloud cost evidence or production change approval.

Before publication, check all chapters together for regressions, cross-links, dependencies, source support, rendered navigation and documented limitations. Retain restricted evidence separately from public teaching material.

> **Operational check.** Verify backend locking for the assessed workflow. Demonstrate contention safely in isolation and record the outcome separately from database fencing. [Terraform locking](https://developer.hashicorp.com/terraform/language/state/locking).

[← 119](119-enterprise-iac-security-compliance-cost-reliability-final-audit.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 120](../labs/chapter-120/) · [Assessment limits](../STATUS.md)
