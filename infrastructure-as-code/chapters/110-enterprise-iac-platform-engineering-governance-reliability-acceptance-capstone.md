# Chapter 110 — Enterprise IaC Platform Engineering, Governance and Reliability Acceptance Capstone

[← 109](109-enterprise-iac-platform-reliability-slos-capacity-operational-excellence.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 110](../labs/chapter-110/) · [111 →](111-enterprise-iac-advanced-automation-intelligent-operations-autonomous-remediation.md)

**Part 22 — Enterprise Platforms · Chapter 110/120 · Enterprise SRE/DBRE**

> **Evidence boundary:** This chapter defines an enterprise acceptance framework and offline synthetic evaluator. It does not constitute proof of real identity enforcement, production state recovery, Kubernetes SLO compliance, DBRE restore testing or external security approval. Execute native drills and obtain independent sign-off separately.

## 1. Learning objectives and prerequisites
Combine Chapters 106–109 into a production-oriented enterprise platform capstone covering service catalog, self-service templates, multi-tenant governance, RBAC, Terraform/OpenTofu execution, GitOps, Kubernetes, DBRE, FinOps, observability, incident response and reliability acceptance.

**Prerequisites:** Chapters 106–109, cloud IAM, OIDC, policy-as-code, IaC state and recovery, Kubernetes/GitOps, SLO/error budgets, database backup/PITR and change management.

## 2. Capstone scenario
A platform engineering organization serves three independent application teams across AWS, Azure and GCP. The platform provides golden paths for stateless APIs and stateful databases, with Terraform/OpenTofu modules, isolated runners, versioned state, GitOps delivery, SLO dashboards and centrally reviewed policies.

The capstone must show that a tenant cannot reach another tenant's secrets or state, a production deployment cannot bypass review, a database service cannot go live without DBRE recovery evidence, and platform failures are observable and recoverable.

## 3. Target architecture
| Stage | Decision | Evidence carried forward |
|---|---|---|
| Catalog and identity (106) | Which principal may request this service? | Tenant, owner, tier, database scope and approved template |
| Self-service (107) | What exact change is proposed? | Validated request, policy revision, plan digest, cost delta and state key |
| Tenant controls (108) | Can this identity perform only its approved action? | Allow and deny results, isolated runners, key and state access logs |
| Reliability (109) | Can the platform safely absorb the change? | Complete SLI window, remaining budget, queue headroom and recovery drill |
| Release review (110) | Do all records describe the same release? | Independent approvals, scoped audit trail and residual risk owner |

Reject stale or mismatched records. Do not combine a staging restore for one service with a production approval for another. Re-plan and obtain fresh approvals after a material change.

Platform availability is not the same as application availability. Model control-plane dependencies including the IdP, artifact registry, policy engine, state backend, CI runners, KMS and cloud APIs.

## 4. Enterprise acceptance artifacts
Produce a catalog of owners and service tiers; architecture and threat model; tenant isolation matrix; RBAC/IAM and admission policy tests; module versions and plan hashes; IaC state recovery evidence; Kubernetes deployment and SLO evidence; DBRE backup/PITR and data-integrity evidence; cost allocations; incident timeline; and signed acceptance records.

Do not equate a successful pipeline with a compliant, secure or recoverable deployment.

## 5. Cross-cloud and IaC controls
**AWS:** account/OUs, SCPs, workload identity, IAM boundaries, CloudTrail, KMS and isolated state.

**Azure:** subscriptions, management groups, Azure RBAC/Policy, managed identity, Key Vault and Activity Logs.

**GCP:** organization/folder/project boundaries, IAM/org policies, workload identity federation, Cloud KMS and Audit Logs.

**Terraform/OpenTofu:** pinned modules/providers, encrypted locked state, protected backends, reviewable plan artifacts, drift detection, recovery snapshots and rollback documentation.

**Kubernetes/GitOps:** scoped namespaces/projects, Pod Security Admission, NetworkPolicy, quotas, probes, PDB, HPA, resource requests/limits, workload identity, admission controls and SLOs.

**DBRE:** database-specific least privilege, PITR/backup verification, data correctness, capacity, SLO, RPO/RTO, failover fencing and retention ownership.

### What an isolation test must demonstrate

- On AWS, an SCP limits available permissions and grants none. Check the effective role and resource policies. On Azure, inspect inherited role assignments. On Google Cloud, include inherited allow policies when reviewing access.
- Verify the backend supports locking and test contention. Protect saved Terraform plans as sensitive material. Keep only digests and controlled evidence references in the review packet.
- Constrain Argo CD project sources, destinations and resource permissions. Use a network plugin that enforces NetworkPolicy. Test both permitted and forbidden connections. A PodDisruptionBudget cannot prevent involuntary node loss.
- Reconcile per-tenant cost tags against billing exports. Record the owner of shared charges and the forecast change. Escalate unexplained spending before expanding the rollout.

## 6. Lab A — Offline 100-point platform acceptance gate

Use Bash and Python 3.10+ from the repository root. The three synthetic targets represent one staging service per cloud. Orders manages PostgreSQL. Billing and Search are stateless APIs. The [reviewer](../labs/chapter-110/review.py) reads the expected scope from its own training catalog. The packet cannot choose its own database exemption.

```bash
cd infrastructure-as-code/labs/chapter-110
python3 review.py orders fixtures/orders.json
python3 review.py billing fixtures/billing.json
python3 review.py search fixtures/search.json
```

| Target | Earned / applicable | Score | Expected decision |
|---|---:|---:|---|
| Orders on AWS | 100 / 100 | 100% | REVIEW_READY with Security, SRE and DBRE |
| Billing on Azure | 90 / 90 | 100% | REVIEW_READY with Security and SRE |
| Search on Google Cloud | 90 / 90 | 100% | REVIEW_READY with Security and SRE |

First inspect [the scorecard](../labs/chapter-110/platform_acceptance.py). It validates strict booleans, sums applicable points and identifies mandatory failures and missing sign-offs. Exclude database points entirely for a confirmed stateless service. The threshold uses unrounded values. A stateless service earning 85/90 scores 94.44%.

Then inspect the final decision. This capstone carries forward versioned templates and a completed incident rehearsal as release requirements, even when the general scorecard would allow a deduction. It also requires complete telemetry and a positive routine change budget. A report must be between zero and five simulated minutes old at minute 1200. This freshness rule applies to the report, not to the duration of the underlying SLO window or the age of a restore drill.

The exercise hashes a synthetic plan label and binds each simulated approval to the complete report. Anyone able to edit the fixtures can fabricate those records. In a real deployment, obtain the target from protected job configuration, hash the actual saved artifact, authenticate separate reviewers, check expiry and revocation, and verify the submitted release against protected evidence. Recheck immediately before execution. Never use this training program to grant access.

## 7. Lab B — Negative tests

Stay in the same directory. The script runs the tests and three good examples, then checks an expected refusal and an invalid document.

```bash
bash run-preflight.sh
```

The [unsafe packet](../labs/chapter-110/fixtures/unsafe.json) changes Orders to stateless and removes DBRE approval. Although all weighted checks still claim success, the catalog keeps database recovery in scope. The altered report invalidates both remaining approvals. Expect 100 points, scope_or_plan, three missing sign-offs and NO_GO. The final invalid-input message comes from the deliberately empty document.

| CLI exit | Meaning | Required response |
|---:|---|---|
| 0 | REVIEW_READY | Continue independent evidence review |
| 1 | NO_GO | Investigate failed checks, signatures and release blockers |
| 2 | Invalid input or usage | Repair the evidence or invocation and retry |

Any other nonzero exit also stops promotion. The [matrix tests](../labs/chapter-110/test_review.py) enumerate all 32,768 combinations of 11 checks, three sign-offs and one scope flag. They also cover cross-target substitution, stale reports, invalid types and changed approvals. A successful test run means the expected refusals occurred.

**Exercise.** Explain why a missing five-point audit record blocks an otherwise 95-point database service. Compare this with a missing five-point rehearsal. The first fails a mandatory scorecard control. The second fails the additional release requirements. Both require remediation.

## 8. Lab C — Full staging platform build (manual)
1. Provision a disposable staging platform account/project/subscription and isolated IaC backend.
2. Integrate enterprise test SSO/OIDC, tenant identities and catalog ownership.
3. Publish versioned golden paths for a stateless Kubernetes API and a database-backed service.
4. Run a tenant request through schema, policy, cost, plan and approval workflows.
5. Verify plan-hash binding, short-lived runner identity and state locking before apply.
6. Deploy the approved workload through GitOps and verify SLO, logs, traces and alerts.
7. With synthetic resources, demonstrate same-tenant reads first. For three tenants, check all six directed cross-tenant pairs for both state and secrets. Require 12 authorization refusals with correlated evidence. Timeouts and missing objects are inconclusive. Stop immediately on unexpected access.
8. Exercise policy rejection for unsupported region, public data storage and privileged IAM.
9. Trigger a staging runner or policy-service failure and verify fail-closed behavior and recovery.
10. Compare the workload probe with the platform SLI. Verify both alert delivery and recovery, including a missing telemetry case. Capture redacted log references, plan digests, metrics, cost tags and reviewer evidence. Stop on failed isolation, unresolved writer ownership, broken audit continuity or unexpected cost.

## 9. Lab D — Stateful DBRE and DR capstone (manual)
1. Request a synthetic PostgreSQL service with approved RPO/RTO, data classification, ownership and retention.
2. Verify isolated credentials, encryption, private connectivity, PITR and backup copies.
3. Generate synthetic transactions and record consistency markers.
4. Restore the PostgreSQL base backup into an isolated instance and replay archived WAL to the target. Verify committed markers before and after the cutoff are respectively present and absent. Measure elapsed time from disruption through successful application checks against RTO. Compare the latest recovered commit with the disruption time against RPO, recording marker uncertainty. Test latest recovery separately if the chosen cutoff intentionally discards newer writes.
5. Test DBRE rejection of missing backups or incompatible data-retention settings.
6. Freeze automation, fence prior writers and preserve locks. Restore a verified state snapshot into an isolated backend and check lineage, serial, resource identities and drift with read-only staging access. Copied state can still refer to original resources. Never apply from the recovery copy.
7. Validate application recovery through Kubernetes/GitOps and service transactions.
8. Review database-specific alternatives for MongoDB, Redis, Kafka and Elasticsearch.
9. Document rollback/failback, audit records and independent DBRE/SRE approval.
10. Clean up only approved disposable resources, preserving evidence.

## 10. Troubleshooting scenarios
| Failure | Detection | Safe action |
|---|---|---|
| Catalog ownership missing | schema check | reject request |
| Unauthorized tenant access | IAM audit | revoke and investigate |
| OIDC token mismatch | identity logs | correct trust |
| Privileged runner | IAM review | restrict permissions |
| Unpinned module | dependency scan | pin approved version |
| Plan hash mismatch | CI evidence | require new review |
| State lock contention | backend lock | identify owner |
| State corruption | checksum/version | restore isolated copy |
| Policy engine unavailable | decision timeout | fail closed |
| Unsupported cloud region | policy denial | approved alternative |
| Public network exposure | security scan | block apply |
| Kubernetes admission failure | admission events | remediate manifest |
| GitOps drift | sync mismatch | reconcile source |
| Runner saturation | queue latency | protect capacity |
| SLO budget breach | burn alert | risk review |
| Audit log gap | evidence check | block acceptance |
| Database PITR missing | archive check | DBRE NO-GO |
| DB integrity mismatch | checksum failure | quarantine restore |
| DR RTO exceeded | recovery timeline | record breach |
| Decommission retention violation | data inventory | data-owner review |

## 11. Production runbooks
**RB-01 Platform incident:** declare severity, incident commander, affected tenants and communications.

**RB-02 Unauthorized access:** isolate principal, revoke credentials, preserve evidence and notify security.

**RB-03 State recovery:** verify backups and locks, restore isolated state, compare plans and reconcile safely.

**RB-04 Policy outage:** fail closed, queue approved requests and recover decision service.

**RB-05 CI runner outage:** inspect queue, credentials, idempotency and safe retries.

**RB-06 Kubernetes/GitOps incident:** inspect admission, controllers, namespaces, PDB, HPA, routing and rollback.

**RB-07 DBRE recovery:** validate backup/PITR, single-writer authority, integrity, RPO/RTO and credentials.

**RB-08 SLO error budget:** inspect burn, pause risky releases and record approved exceptions.

**RB-09 Platform rollback** — Check state and data compatibility before selecting a prior revision. Review a fresh plan for replacements and data loss, obtain approval and verify service transactions. Prefer a forward repair when reversal is unsafe.

**RB-10 Final acceptance:** reconcile scorecard, evidence, signatures, exceptions and remediation owners.

## 12. Enterprise acceptance scorecard (100 points)
| Domain | Points |
|---|---:|
| Service catalog ownership | 10 |
| Versioned golden paths | 10 |
| Tenant isolation | 15 |
| Least-privilege identity | 10 |
| Policy enforcement | 10 |
| Plan approval binding | 5 |
| Terraform/OpenTofu state recovery | 10 |
| Kubernetes SLO verification | 10 |
| DBRE recovery validation | 10 |
| Audit completeness | 5 |
| Incident rehearsal | 5 |
| **Total** | **100** |

**Scorecard threshold** — At least 90% of applicable points with mandatory catalog ownership, tenant isolation, least privilege, policy enforcement, approved plan binding, state recovery, Kubernetes SLO, audit evidence, and DBRE restore evidence when databases are in scope. Security and SRE sign-off are mandatory; DBRE sign-off is mandatory for database services. Any missing mandatory control yields **NO-GO**.

## 13. Closure and next chapter
The curriculum publication milestone does not equal independent production acceptance. Retain reproducible lab artifacts, policy test results, state recovery evidence, SLO dashboards and review records.

Use the [live acceptance record](../labs/chapter-110/acceptance.md) for each target. Release approval requires every applicable drill and independent sign-off. Leave unexecuted tests pending.

> **Operational check.** Check identity grants and organization restrictions independently. An SCP alone never authorizes a request. [AWS Organizations SCPs](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html).

## 14. Official references

- [AWS Organizations SCPs](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html)
- [Azure RBAC scope](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Google Cloud IAM hierarchy](https://docs.cloud.google.com/iam/docs/resource-hierarchy-access-control)
- [Terraform saved plans](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [Argo CD projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Kubernetes multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Google SRE alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)

[← 109](109-enterprise-iac-platform-reliability-slos-capacity-operational-excellence.md) · [Part 22](../README.md#part-22) · [Contents](../README.md) · [Lab 110](../labs/chapter-110/) · [111 →](111-enterprise-iac-advanced-automation-intelligent-operations-autonomous-remediation.md)
