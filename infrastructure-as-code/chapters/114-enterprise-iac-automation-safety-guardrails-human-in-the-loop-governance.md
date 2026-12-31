# Chapter 114 — Enterprise IaC Automation Safety, Guardrails, Human-in-the-Loop and Governance

[← 113](113-enterprise-iac-predictive-operations-drift-intelligence-ai-assisted-change-risk-analysis.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 114](../labs/chapter-114/) · [115 →](115-enterprise-iac-advanced-automation-ai-safety-operational-acceptance-capstone.md)

**Part 23 — Advanced Automation · Chapter 114/120 · Enterprise SRE/DBRE**

> **Exercise scope** — The lab hashes actual artifact bytes and compares synthetic approval records. It cannot authenticate users, verify reviewer signatures or enforce cloud permissions. The optional CLI exercise creates local plans without applying them. REVIEW_READY means the supplied evidence passed the training checks.

## 1. Learning objectives and prerequisites
Establish an enterprise control plane for automation: action allowlists, tenant isolation, least privilege, separation of duties, human-in-the-loop approvals, immutable plan binding, emergency access, kill switches, SRE/DBRE controls, evidence retention and safety acceptance.

**Prerequisites:** Chapters 106–113, IAM/OIDC, Terraform/OpenTofu plans and state, Kubernetes/GitOps, policy-as-code, incident response and database recovery.

## 2. Governance architecture
| Checkpoint | Trusted input | Who can stop the change? |
|---|---|---|
| Request intake | Authenticated subject and resource inventory | Service owner rejects mismatched tenant or scope |
| Planning | Pinned configuration, target state and protected artifact | Platform team blocks unexplained changes |
| Independent review | Exact proposal, policy revision, reviewer role and validity interval | Each required reviewer may decline or revoke approval |
| Dispatch | Current identity, approvals, policy result and stop signals | Independent operator blocks new work |
| Verification | Provider operation ID, audit receipt and service health | Incident commander freezes rollout and reconciles effects |

**Example.** A Payments plan is approved at noon. The worker stays queued until a tenant stop takes effect. The dispatcher must refresh stop status before claiming work. After the stop clears, it must also recheck the approval clock, policy revision and actual artifact. A previous green result cannot authorize a later dispatch.

AI output is untrusted advice. Do not allow prompts, incident logs, pull request comments or model-generated scripts to authorize privileged actions.

## 3. Mandatory automation invariants
1. Deny when the identity, policy service or audit sink is unavailable.
2. Match tenant, environment, resource scope, action and immutable plan hash to approval.
3. Separate requester and approver for sensitive changes.
4. Require explicit expiration and revocation of approvals.
5. Enforce least-privilege ephemeral credentials at the executor, not only in the portal.
6. Prevent cross-tenant state, secrets, network and database access.
7. Require dry-run, rollback readiness and change window where applicable.
8. Provide independent stops for new work and a reconciliation procedure for operations already in flight.
9. Preserve tamper-evident logs, trace IDs and incident/change correlation.
10. Require SRE for production, DBRE for data impact and Security for security impact. Combine requirements when scopes overlap.

## 4. Human-in-the-loop operating model

| Change class | Examples | Minimum control |
|---|---|---|
| Observe | read-only plan, SLO query | scoped read identity |
| Low-risk recovery | disposable runner restart | approved allowlist and audit |
| Production infrastructure | apply, routing, cluster upgrade | SRE approval and policy |
| Privileged security | IAM, firewall, key changes | security approval and separation |
| Stateful data | failover, restore, schema, retention | DBRE approval, integrity and RPO/RTO |
| Emergency | break-glass incident response | time-bound ticket, dual review where feasible, retrospective |

A break-glass path is not a bypass of audit or identity controls. Record the incident, scope, expiry, justification and post-incident review.

## 5. Policy enforcement points
**Source control:** signed commits/PRs, protected branches, code owners, secret scanning and module version pinning.

**CI/CD:** pinned runner images, ephemeral identities, immutable plan artifacts, required checks and explicit approval.

**Terraform/OpenTofu:** encrypted state, locking, protected backends, reviewed plan hashes and no unauthorized force-unlock.

**Cloud:** AWS SCP/IAM boundaries, Azure Policy/RBAC and GCP org policy/IAM enforced natively.

**Kubernetes/GitOps:** admission policies, namespace isolation, RBAC, service-account scoping and Git as source of truth.

**DBRE:** backup/PITR and data integrity evidence, database-native least privilege, approved retention and recovery runbooks.

### Enforce separation at the point of use

For GitHub Actions environments, enable prevention of self-review where available. A list of required reviewers allows a single listed reviewer to approve a job. Listing SRE and Security together cannot enforce both approvals. Where two independent decisions are required, verify separate role-specific approvals for the same artifact before releasing credentials. Test bypass permissions and changes to the workflow itself.

Use short-lived workload credentials with trust restricted to the expected repository, environment and audience. Restrict access to the protected backend, keys and target resources separately. AWS SCPs limit permissions and grant none. Check inherited roles on Azure and Google Cloud. In Kubernetes, inspect cluster bindings and constrain GitOps source repositories, destinations and permitted resource kinds.

## 6. Approval integrity and time
Store the change ID, requester subject, tenant, environment, resource, action, policy version, artifact digest and emergency ticket context in the approved proposal. Derive resource ownership and impact from independent inventory. Resolve identity aliases to stable provider subject IDs. Reject self-review, reused identities across required roles and approval records from another proposal.

Compute the digest over the actual saved bytes. Verify the approval source independently. A digest alone identifies bytes and provides no proof of reviewer identity. Protect plans as sensitive data. For an action without a saved plan, bind a reviewed action manifest and handler version instead. Bind approval for a planning retry to its input manifest. A resulting plan needs its own review before any separate apply.

Use an authoritative clock. In this exercise an approval is current when the issue time is at or before evaluation and evaluation is strictly before expiry. Reject revoked decisions, excessively long lifetimes and future issuance. A healthy policy service must also return an explicit allow decision.

At dispatch, obtain a fresh decision and atomically reserve a unique operation as in Chapter 112. Prevent replay of a consumed authorization. Reconcile timeouts with the provider before retrying. The stateless evaluator below can return the same review result repeatedly and cannot enforce single use.

## 7. Kill switches and safe rollback
Provide tenant-level, environment-level and global kill switches with independent authority. On activation, stop new dispatch, cancel safe-to-cancel queued work, reconcile uncertain in-flight operations, and alert incident command. Never assume a timed-out Terraform apply or database failover has not changed state.

Test kill switches in staging and verify they cannot be disabled by the same compromised executor.

## 8. Lab A — Offline governance gate

Run from the repository root with Python 3.10 or later. The [examples](../labs/chapter-114/examples.py) provide a fixed clock, synthetic identities and review records. The [gate](../labs/chapter-114/governance_gate.py) accepts only the resource and action combinations below.

| Target | Scope | Allowed action | Routine reviewers |
|---|---|---|---|
| workspace-a | team-a production | Retry a reviewed plan without apply | Change reviewer and SRE |
| runner-b | team-b staging | Restart a disposable runner | Change reviewer |
| catalog-b | team-b development | Reconcile nonproduction catalog metadata | Change reviewer |
| payments | team-a production, data and security impact | Retry a reviewed plan without apply | Change reviewer, SRE, DBRE and Security |

Emergency requests additionally require SRE and Security, a matching current incident ticket and a justification. The training policy retains the normal window and stop checks. It limits approval lifetimes to 30 minutes and ticket lifetimes to 15 minutes. These are classroom choices. Real systems must retrieve ticket status, approved scope and reviewer identity from protected services. A request body cannot be the source of its own authorizations.

```bash
cd infrastructure-as-code/labs/chapter-114
python3 examples.py
```

| Scenario | Expected result | Reason |
|---|---|---|
| Routine | REVIEW_READY | All checks pass at noon UTC |
| Changed bytes | NO_GO | Digest differs from reviewed bytes |
| Dispatch stopped | NO_GO | Tenant stop activated after review |
| Emergency | REVIEW_READY | All four roles and active Payments ticket |
| At expiry | NO_GO | Ticket ends at 12:10 UTC even though approvals last until 12:15 UTC |

Malformed input raises ValueError. Block dispatch on exceptions, missing evidence or any unrecognized result. The examples print both positive and negative outcomes and cannot serve as a CI authorization command. Apply, destroy, force-unlock, IAM mutation and database failover remain outside the allowlist, including during emergencies.

## 9. Lab B — Negative tests and artifact substitution

Stay in the lab directory. Run the [test suite](../labs/chapter-114/test_governance_gate.py).

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 16 tests. The matrix checks four targets, two emergency modes, 16 reviewer subsets and eight combinations of global, tenant and environment stops. Any active stop blocks routine and emergency review. Separate cases cover a different requester, changed scope, unknown stop status, policy denial, approval revocation, invalid timestamps and expiry at equivalent UTC offsets.

**Optional saved-plan exercise.** Use Bash and a clean local CLI profile. The [script](../labs/chapter-114/run-plans.sh) creates two output-only plans in a private temporary directory. It runs no apply and removes its temporary artifacts on exit. Tested with Terraform 1.11.4 and OpenTofu 1.9.1.

```bash
bash run-plans.sh terraform
bash run-plans.sh tofu
```

Each CLI should produce these four review outcomes.

| Artifact | Declared digest | Simulated approvals | Outcome |
|---|---|---|---|
| First plan | First | First | REVIEW_READY |
| Second plan | First | First | NO_GO for changed bytes |
| Second plan | Second | First | NO_GO for mismatched approvals |
| Second plan | Second | Second | REVIEW_READY |

The CLI exercise isolates artifact binding. The first and fourth cases deliberately construct matching synthetic approvals. In production, the planning job must have no authority to create its own review records. Keep the protected artifact immutable through use and prevent a last-minute path substitution.

## 10. Lab C — Human approval and kill-switch rehearsal (manual)
1. Provision disposable staging CI runners, a protected IaC backend and a test policy service.
2. Configure separate requester, change reviewer, domain reviewer and stop-operator identities. Confirm that the executor cannot lift a stop or write approval records.
3. Produce a read-only plan and bind an approval to the plan digest, tenant, scope and expiry.
4. Change the plan artifact and verify the prior approval cannot be reused.
5. Attempt self-approval and cross-tenant execution; require native denial evidence.
6. Simulate policy service and audit sink outages; verify the executor fails closed.
7. Activate each stop independently before dispatch and during a disposable operation. Measure time to the last new dispatch, list outstanding operation IDs and verify the affected scope. Treat unknown stop status as blocked.
8. Restore policy and audit services. Reconcile operation IDs, locks, provider state and service probes before lifting the stop. Test an expired queued request and require fresh approval.
9. Capture identity logs, policy decisions, plan digests, trace IDs and incident records.
10. Remove only disposable staging resources and retain sanitized evidence.

## 11. Lab D — DBRE and emergency governance (manual)
1. Model a synthetic PostgreSQL recovery request with RPO/RTO and data classification.
2. Submit a simulated failover proposal with execution disabled. Confirm denial both with and without DBRE approval. Any actual failover requires a separate domain runbook.
3. Inspect backup/PITR, single-writer fencing, data integrity and recovery runbooks.
4. Simulate a break-glass request with incident ticket, scoped access and expiry.
5. Revoke the test ticket before expiry, then test normal expiration separately. Check actual resource access with previously issued credentials and measure revocation delay. Ticket expiry alone cannot establish loss of access.
6. Repeat the review pattern for MongoDB, Redis, Kafka and Elasticsearch.
7. Obtain independent SRE/DBRE/security review before any real recovery exercise.

## 12. Troubleshooting scenarios

| Failure | Signal | Safe response |
|---|---|---|
| Missing identity | auth failure | deny |
| Cross-tenant request | scope mismatch | deny |
| Self-approval | requester=approver | deny |
| Expired approval | timestamp | reapprove |
| Plan hash mismatch | digest comparison | stop |
| Policy service outage | missing decision | fail closed |
| Audit sink outage | missing receipt | halt |
| Overprivileged runner | IAM audit | revoke |
| Credential leak | secret scan | rotate |
| Unpinned module | dependency scan | pin version |
| State lock contention | lock record | investigate |
| Kill switch fails | execution continues | isolate executor |
| In-flight apply uncertain | timeout | reconcile state |
| GitOps conflicts | drift loop | fix source of truth |
| SLO regression | burn alert | stop rollout and assess rollback safety |
| Break-glass abuse | unusual privilege | incident escalation |
| Missing DBRE approval | change record | deny |
| PITR unavailable | backup audit | block |
| Incomplete evidence | audit gap | NO-GO |
| Approval policy drift | version mismatch | revalidate |

## 13. Production runbooks
**RB-01 Unauthorized automation:** disable executor, revoke identity, preserve evidence.

**RB-02 Policy outage:** fail closed and restore policy service.

**RB-03 Approval mismatch:** stop action, regenerate plan and request fresh approval.

**RB-04 Kill-switch activation:** halt dispatch, reconcile in-flight effects and alert on-call.

**RB-05 Credential compromise:** revoke/rotate, audit scope and assess data exposure.

**RB-06 Terraform state incident:** preserve locks, verify snapshot and reconcile through reviewed plan.

**RB-07 GitOps conflict:** identify competing controllers and restore Git authority.

**RB-08 DBRE unsafe operation:** preserve database state, backup and fencing evidence; escalate.

**RB-09 Break-glass review:** expire emergency access, collect evidence and perform retrospective.

**RB-10 Governance acceptance:** audit policies, negative tests, sign-offs and exception expiry.

## 14. Enterprise acceptance (100 points)

| Domain | Points |
|---|---:|
| Identity, tenant isolation and least privilege | 15 |
| Deterministic policy and action allowlist | 15 |
| Approval binding, expiry and separation | 15 |
| Audit, evidence integrity and traceability | 10 |
| Kill switch and failure containment | 15 |
| Terraform/OpenTofu and GitOps safeguards | 10 |
| DBRE and emergency governance | 10 |
| Negative tests, rollback and drills | 10 |
| **Total** | **100** |

**Acceptance:** at least 90/100 and mandatory native proof of identity/tenant isolation, no self-approval, immutable plan binding, fail-closed policy/audit behavior, kill-switch effectiveness, scoped executor credentials and DBRE approval for data-impacting changes. Any missing mandatory evidence is **NO-GO**.

## 15. Cleanup and next chapter
Preserve sanitized audit events, signed approval records, plan hashes, negative test results and independent reviewer decisions. Do not use production credentials or customer data in synthetic labs.

> **Operational check.** Only one listed environment reviewer needs to approve a GitHub Actions job. If both Security and SRE must sign off, verify two role-specific decisions before dispatch. [GitHub Actions deployment environments and required reviewers](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).

## 16. Official references

- [NIST SP 800-53 Rev. 5 — Separation of duties and least privilege](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final)
- [GitHub Actions deployment environments and required reviewers](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [GitHub Actions OpenID Connect](https://docs.github.com/en/actions/concepts/security/openid-connect)
- [Terraform saved plans](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu saved plans](https://opentofu.org/docs/cli/commands/plan/)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [AWS Organizations service control policies](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html)
- [Azure RBAC scope](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Google Cloud IAM inheritance](https://docs.cloud.google.com/iam/docs/resource-hierarchy-access-control)
- [Kubernetes RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Argo CD project restrictions](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [PostgreSQL continuous archiving and point-in-time recovery](https://www.postgresql.org/docs/current/continuous-archiving.html)

[← 113](113-enterprise-iac-predictive-operations-drift-intelligence-ai-assisted-change-risk-analysis.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 114](../labs/chapter-114/) · [115 →](115-enterprise-iac-advanced-automation-ai-safety-operational-acceptance-capstone.md)
