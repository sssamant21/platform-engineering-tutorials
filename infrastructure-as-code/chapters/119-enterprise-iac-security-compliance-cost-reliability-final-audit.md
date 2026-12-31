# Chapter 119 — Enterprise IaC Security, Compliance, Cost and Reliability Final Audit

[← 118](118-enterprise-iac-failure-injection-chaos-engineering-disaster-recovery-validation.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 119](../labs/chapter-119/) · [120 →](120-enterprise-infrastructure-as-code-sre-dbre-final-certification-production-readiness-assessment.md)

**Part 24 — Final Enterprise Capstone · Chapter 119/120 · Enterprise SRE/DBRE**

> **Verification boundary:** This chapter publishes an audit methodology and offline synthetic gate. It does not prove compliance, execute security scans, measure real cloud costs or validate disaster recovery. Native evidence and independent security/SRE/DBRE acceptance remain mandatory.

## 1. Learning objectives
Perform an integrated enterprise audit across security, compliance, FinOps, SLOs, Terraform/OpenTofu, CI/CD, Kubernetes/GitOps and database reliability. Identify control gaps, assign owners, verify evidence provenance, manage time-bound exceptions and issue an evidence-based GO/NO-GO decision.

Prerequisites: Chapters 001–118, cloud IAM, policy-as-code, observability, change management, cost management, backup/PITR and recovery testing.

## 2. Audit reference architecture
| Audit step | Evidence to retain | Decision |
|---|---|---|
| Establish scope | Tenant inventory, cloud boundaries, service tier, release and review period | Confirm what the assessment covers |
| Collect | Restricted source links, collection times, identities and digests | Identify missing or stale evidence |
| Reconcile | Access tests, billing totals, service events and recovery markers | Compare observations with the approved criteria |
| Investigate | Finding ID, affected scope, severity, owner and deadline | Remediate, block or seek a limited exception |
| Verify | Retest results, reviewer authority and unresolved risks | Record the disposition for this release |

Use the [NIST control catalog](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) and [assessment procedures](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final) as starting points for tailoring the review. For example, inspect role definitions, interview the owner about emergency access and test denial with an isolated identity. Keep the observed results separate from the intended policy.

Never equate a passed automated gate with regulatory certification. Map controls to the organization's actual contractual and regulatory obligations; do not claim SOC 2, ISO 27001, PCI DSS or HIPAA compliance solely from a training exercise.

## 3. Security audit domains

| Control | Evidence | Failure action |
|---|---|---|
| Tenant isolation | native deny tests, IAM scopes | NO-GO |
| Least privilege | role policy, OIDC claims, expiry | revoke/restrict |
| State security | encryption, locks, snapshots, access logs | halt state writes |
| Secrets | secret scans, key rotation, workload identity | rotate/quarantine |
| Supply chain | signed provenance, pinned modules/images | block promotion |
| Policy-as-code | CI and cloud admission deny tests | fail closed |
| Change governance | signed plans, approval binding, separation | invalidate change |
| Audit integrity | immutable logs, retention and timestamps | preserve evidence |

## 4. Compliance and evidence governance
Maintain an audit evidence register with control ID, scope, tenant, system owner, source, timestamp, retention, collector identity, immutable digest, reviewer and expiry. Record policy version, change ID and linked incident. Validate evidence provenance and freshness independently. Treat missing or unverifiable evidence as a control failure.

**Exceptions:** every accepted high finding requires a named owner, risk rationale, compensating control, approval, expiry and remediation deadline. Critical findings cannot be accepted by the offline gate.

### Reconcile the evidence register

Start with the [register template](../labs/chapter-119/evidence-register.csv). Its rows are pending. Match the register against an independently maintained inventory, including resources absent from tagging reports. Record both the source observation period and collection time. Re-exporting an old report does not refresh the underlying evidence.

For each finding, preserve the original observation, risk owner, remediation ticket and retest result. Verify that approval applies to the same audit, finding, owner and severity. Review compensating controls independently. A changed finding requires a new decision. Escalate an overdue remediation even if the waiver has time remaining.

## 5. FinOps and capacity audit
Audit tags/labels, resource ownership, chargeback/showback, cloud budgets, idle infrastructure, egress, Kubernetes requests/limits, storage growth, reservation commitments and disaster-recovery duplication. Validate that cost optimization does not weaken HA, RPO/RTO, backup retention, SLOs or security controls.

Measure utilization trends, peak headroom, quota exposure and unit costs per environment or service. Forecasts must be calibrated against actual demand, not assumed accurate.

### Worked monthly reconciliation

For the Orders production profile, use one closed billing period, currency and cost basis. The synthetic invoice is USD 9,800. Direct spend is USD 8,000 and the service's share of common infrastructure is USD 1,800. This leaves zero unallocated spend and USD 200 against a USD 10,000 budget. Check the shared pool separately so the sum allocated across services equals the pool and no line item appears twice.

Actual exports may include taxes, refunds, discounts, credits and amortized commitments. Document how these reconcile to the chosen basis before using the lab, which accepts nonnegative integer cents only. The lab blocks any unallocated cost or budget overrun. This is an example audit policy. Cloud budget alerts alone do not guarantee a spending cap.

See [FinOps allocation](https://www.finops.org/framework/capabilities/allocation/), [AWS cost allocation tags](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/cost-alloc-tags.html), [Azure budget configuration](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets) and [Google Cloud budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets).

## 6. Reliability and DBRE audit
Verify SLO definitions, alert coverage, error budgets, incident response, deployment rollback, multi-zone resilience and real restore evidence. For PostgreSQL/MongoDB/Redis/Kafka/Elasticsearch, assess replication durability, data integrity, recovery ordering, backup/PITR coverage, retention, encryption, RPO/RTO and ownership. A successful backup job is not proof of recoverability.

### Reliability checks for the Orders profile

| Check | Synthetic observation | Decision rule |
|---|---|---|
| Thirty-day availability | 99,980 good requests out of 100,000 | 99.9% objective with positive budget for routine changes |
| Capacity after failure | 800 requests/s against 1,000 sustainable requests/s | At most 80% utilization after loss |
| Recovery duration | 480 seconds from service disruption through verified client recovery | RTO of 600 seconds |
| Recovered data | 30-second gap to the last verified commit | RPO of 60 seconds plus independent transaction and fencing checks |

The availability budget permits 100 failures. Twenty have occurred, leaving 80. At exactly 100 failures the objective is met, but the routine release is held. Missing telemetry and zero eligible traffic also block review. Compare the [SLO definition](https://sre.google/workbook/implementing-slos/) with the underlying request ledger.

Match each drill ID, timeline and objective to its approved service profile. This example uses the Chapter 116 Orders limits. Chapter 118 uses a separate 300-second RTO. A 480-second recovery would fail that stricter contract. Keep both outcomes in their respective records. Check [RTO and RPO definitions](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html) and verify the [PostgreSQL recovery chain](https://www.postgresql.org/docs/current/continuous-archiving.html) where applicable.

## 7. Cross-cloud and platform coverage
- **AWS:** Organizations/SCPs, IAM Access Analyzer, CloudTrail, AWS Config, cost allocation tags and CloudWatch.
- **Azure:** Entra ID/RBAC, Azure Policy, Activity Logs, Cost Management and Azure Monitor.
- **GCP:** organization policies, IAM, Cloud Audit Logs, Cloud Asset Inventory, Cloud Billing and Monitoring.
- **Terraform/OpenTofu:** encrypted locked state, pinned providers, immutable plan digests, drift detection and recovery snapshots.
- **Kubernetes/GitOps:** RBAC, admission, network policy, image provenance, Git reconciliation and workload SLOs.

Review [Terraform](https://developer.hashicorp.com/terraform/language/state/locking) and [OpenTofu](https://opentofu.org/docs/language/state/locking/) backend locking independently of backup retention. Verify [saved plan protection](https://developer.hashicorp.com/terraform/cli/commands/plan), [artifact provenance](https://slsa.dev/spec/v1.1/verifying-artifacts) and [effective Kubernetes permissions](https://kubernetes.io/docs/concepts/security/rbac-good-practices/). Store links to protected originals instead of including secrets or raw state in the audit package.

## 8. Lab A — Offline final audit gate

Run the [worked audit](../labs/chapter-119/review.py) from the repository root with Python 3.10+. No credentials or external packages are needed.

```bash
cd infrastructure-as-code/labs/chapter-119
python3 review.py
```

The [scorecard](../labs/chapter-119/audit_gate.py) receives explicit tuples of open critical and high findings and their exceptions. Empty tuples assert that the corresponding register has no entries. A missing register must block the live review. Independently reconcile the register against source systems before accepting that assertion.

The exercise uses simulated UTC day 100. The assembled report can be at most one day old. Each high finding needs a unique matching decision. H-17 has a named owner, rationale, tested mitigation, Security approval and DBRE review for data impact. Its exception starts on day 90, remediation is due on day 107 and approval expires on day 110. The exercise limits approval to 30 days and requires review before the deadline and expiry. No exception can override a failed mandatory control or a critical finding.

| Scenario | Score | Expected result |
|---|---:|---|
| Current H-17 exception | 100 | REVIEW_READY with H-17 still listed |
| H-17 expires on the assessment day | 100 | NO_GO for the expired exception |
| Reconciled cost of USD 10,000.01 | 90 | NO_GO for a one-cent overrun |
| Exactly 100 failed requests | 90 | NO_GO for depleted error budget |
| Recovery gap of 61 seconds | 90 | NO_GO for missed RPO |

The demonstration prints intended denials and exits normally. Its exit status cannot authorize promotion. The program assumes synthetic identities, sign-offs and measurements. It cannot authenticate a reviewer, check a real billing export or establish legal compliance.

## 9. Lab B — Negative unit tests

Stay in the lab directory and run the [test suite](../labs/chapter-119/test_audit_gate.py).

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 18 tests. The matrix exercises all 15 Boolean flags for two profiles, giving 65,536 combinations. Additional tests cover mismatched owners, duplicate exceptions, missing approval, revocation, expiry, stale reports, billing reconciliation, capacity, SLO and recovery limits. Malformed evidence raises ValueError. Stop the review on any exception.

**Exercise.** Add a second high finding H-18 while retaining only H-17's exception. The result must list H-18 as unapproved. Copying H-17's record twice must fail validation. Explain why matching the number of findings and approvals cannot establish coverage.

## 10. Lab C — Multi-cloud security, compliance and FinOps audit (manual)
1. Define disposable staging audit scope, owner, tenant and evidence retention.
2. Collect IAM policy, OIDC, cloud audit, network and encryption configuration from AWS/Azure/GCP.
3. Establish a positive same-tenant access control, then use isolated identities to attempt cross-tenant access to synthetic resources. Require an authorization denial and correlated audit event. Treat a timeout as inconclusive.
4. Inspect Terraform/OpenTofu state access, locks, encryption, module pins and approved plan hashes.
5. Validate CI security checks, provenance, secret scanning and policy deny behavior.
6. Collect Kubernetes RBAC, admission, GitOps drift and SLO evidence.
7. Export staging cost allocation, budgets, idle resource findings and capacity headroom.
8. Create an evidence register with hashes, timestamps, provenance and reviewers.
9. Open findings with owners, severity, due dates and explicit exception expiry.
10. Produce a GO/NO-GO recommendation; clean up disposable resources.

## 11. Lab D — DBRE reliability and recovery audit (manual)
1. Inventory synthetic database workloads and classify business/data criticality.
2. Review backup retention, encryption, PITR windows, restore permissions and replication topology.
3. Run an isolated, separately approved restore. Compare measured recovery duration and the gap to the last recovered committed record with the approved RTO and RPO.
4. Validate transaction/data integrity and single-writer fencing after recovery.
5. Audit database storage/IOPS forecasts and costs without weakening durability.
6. Verify change approvals, audit trails, retention requirements and incident runbooks.
7. Require independent DBRE and security review of data-impacting exceptions.
8. Record unresolved critical gaps as NO-GO and preserve sanitized evidence.

## 12. Twenty troubleshooting scenarios

| # | Failure | Safe response |
|---|---|---|
| 1 | IAM role privilege expansion | revoke and review blast radius |
| 2 | Cross-tenant state exposure | isolate backend and rotate credentials |
| 3 | Unencrypted state snapshot | quarantine and restore protected backup |
| 4 | Secrets in Terraform plan | restrict artifacts and rotate secrets |
| 5 | Unsigned module release | block dependency promotion |
| 6 | Policy engine outage | fail closed and restore policy |
| 7 | Stale compliance evidence | regenerate authoritative artifacts |
| 8 | Tampered audit log | preserve forensic copy and escalate |
| 9 | Missing owner tags | repair cost allocation |
| 10 | Budget threshold breached | freeze optional spend and investigate |
| 11 | Cloud egress cost spike | trace data paths and adjust architecture |
| 12 | Capacity forecast misses peak | rebaseline and preserve headroom |
| 13 | SLO error-budget exhaustion | pause changes and incident review |
| 14 | GitOps drift ignored | reconcile controller ownership |
| 15 | Unapproved production change | rollback safely and investigate |
| 16 | Backup job succeeds but restore fails | NO-GO and fix restore chain |
| 17 | Database PITR gap | DBRE assess recoverability |
| 18 | Retention policy violates requirement | halt deletion and review |
| 19 | High finding without exception | NO-GO until remediated |
| 20 | Critical finding falsely waived | deny acceptance and escalate |

## 13. Ten production runbooks

**RB-01 — Security finding triage:** classify severity, isolate affected scope and preserve evidence.

**RB-02 — Identity and state exposure:** revoke credentials, rotate secrets and assess cross-tenant impact.

**RB-03 — Supply-chain compromise:** quarantine module, runner and unsigned artifacts.

**RB-04 — Compliance evidence outage:** fail closed for affected controls and restore collection.

**RB-05 — Cost anomaly response:** validate tags, budgets, egress and runaway capacity.

**RB-06 — SLO and capacity breach:** freeze unsafe changes and recover headroom.

**RB-07 — Terraform/OpenTofu drift:** inspect locked state and reconcile through reviewed plan.

**RB-08 — GitOps governance failure:** restore authoritative Git and admission policies.

**RB-09 — DBRE audit and recovery:** validate backup, PITR, retention and integrity.

**RB-10 — Final audit disposition:** record finding owners, exceptions, expiry and GO/NO-GO.

## 14. Enterprise 100-point final audit

| Domain | Points |
|---|---:|
| Identity and tenant isolation | 15 |
| State and secrets protection | 10 |
| Supply chain and policy | 10 |
| Audit and compliance evidence | 15 |
| Cost allocation and budgets | 10 |
| Capacity and SLOs | 10 |
| Recovery drill | 10 |
| Change governance | 10 |
| DBRE integrity | 10 |
| **Total** | **100** |

**Acceptance rule.** Divide earned points by applicable points. Retain the 90% minimum. This final audit makes cost allocation, budget, capacity and SLOs mandatory alongside the security and recovery domains. Every applicable domain must therefore pass. Orders needs 100/100. The independently classified stateless Edge staging profile needs 90/90.

Require verified current evidence, no open critical findings, no uncovered high findings, and independent Security and SRE sign-off. Require DBRE approval and integrity evidence for database scope. Keep approved findings open until remediation and retest. REVIEW_READY means eligible for independent disposition.

## 15. Closure and next chapter
Preserve the audit register, signed findings, exception approvals, cost baselines, SLO evidence, restore results and owner acknowledgments. Do not mark live controls as verified until they have been exercised.

> **Operational check.** Select assessment procedures and evidence for the actual control scope. Record what was examined, tested or established by interview. [NIST SP 800-53A, assessment methods](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-53Ar5.pdf).

[← 118](118-enterprise-iac-failure-injection-chaos-engineering-disaster-recovery-validation.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 119](../labs/chapter-119/) · [120 →](120-enterprise-infrastructure-as-code-sre-dbre-final-certification-production-readiness-assessment.md)
