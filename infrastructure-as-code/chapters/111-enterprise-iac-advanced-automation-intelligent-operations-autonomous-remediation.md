# Chapter 111 — Enterprise IaC Advanced Automation, Intelligent Operations and Autonomous Remediation

[← 110](110-enterprise-iac-platform-engineering-governance-reliability-acceptance-capstone.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 111](../labs/chapter-111/) · [112 →](112-enterprise-iac-event-driven-automation-workflow-orchestration-closed-loop-operations.md)

**Part 23 — Advanced Automation · Chapter 111/120 · Enterprise SRE/DBRE**

> **Safety boundary:** This chapter's offline gate models eligibility only. It does not authenticate users, call an LLM, execute Terraform/OpenTofu, remediate Kubernetes, or modify databases. A `REVIEW_READY` decision is not deployment authorization.

## 1. Objectives
Build a bounded automation operating model for IaC drift, failed plans, GitOps reconciliation, CI runner recovery and SRE/DBRE incident response. Learn event correlation, deterministic policy, AI-assisted triage, human approvals, blast-radius limits, rollback, observability and evidence retention.

**Prerequisites:** Chapters 106–110, cloud IAM/OIDC, Terraform/OpenTofu state, Kubernetes/GitOps, policy-as-code, incident response, SLOs, DBRE backup and restore.

## 2. Reference architecture

| Stage | Decision | Evidence or stop condition |
|---|---|---|
| Intake | Is this a genuine, current incident? | Verify source identity, tenant, resource ID, observation time and event ID. Quarantine mismatches. |
| Correlation | Do independent signals agree? | Compare job state, cloud audit and controller status. A shared timestamp alone cannot establish cause. |
| Triage | Is there a catalog action for this condition? | An optional model may summarize redacted facts. Discard free-form commands and unsupported actions. |
| Review | Is the proposed scope still valid? | Recheck inventory, immutable artifact, policy, dry run, approval validity, budget and target health. |
| Reservation | Is another worker handling the same intent? | Atomically claim the incident and target, enforce limits and record a durable audit entry. |
| Verification | Did the intended service recover? | Check application probes, queue progress, SLO and audit continuity. Stop on uncertainty. |

**Example.** A queue alert and a runner heartbeat timeout arrive together. Check the runner manager and the state backend before blaming the worker. If a job may still own a state lock, route to the job owner. An idle disposable runner with no lease may qualify for a single reviewed replacement.

AI-generated remediation is advisory and must never directly authorize execution. Treat model output and incident log content as untrusted inputs. Avoid feeding secrets, customer data or unrestricted credentials to an AI system.

## 3. Automation maturity levels

| Level | Capability | Execution policy |
|---|---|---|
| L0 | Detect and alert | No changes |
| L1 | Correlate and recommend | Human executes |
| L2 | Dry-run and prepare approved plan | No privileged apply |
| L3 | Bounded low-risk self-healing | Preapproved allowlist, audit, rollback |
| L4 | High-impact production remediation | Explicit human and domain-owner approval |

Do not treat maturity level as permission to skip cloud IAM, Kubernetes RBAC, provider-native policy or change controls.

## 4. Safe remediation catalog
**Potentially automatable after validation:** restart an isolated disposable CI runner; retry a verified idempotent failed plan without apply; reconcile nonproduction service catalog metadata from an authoritative source.

**Human-controlled:** Terraform/OpenTofu apply or destroy; state force-unlock; cloud IAM changes; Kubernetes cluster-wide changes; database failover; backup deletion; schema changes; secret rotation with production impact; network policy modifications.

Every action must define owner, preconditions, timeout, idempotency key, scope, rate limit, blast-radius ceiling, evidence, success criteria and abort procedure.

## 5. Cloud and platform integration
- **AWS:** EventBridge/CloudWatch and CloudTrail for event evidence; assume scoped roles through STS/OIDC, never broad permanent credentials.
- **Azure:** Azure Monitor and Activity Logs, managed identity, Azure Policy and scoped RBAC.
- **GCP:** Cloud Monitoring and Audit Logs, workload identity federation and organization policies.
- **Terraform/OpenTofu:** read-only drift assessment, protected state backends, plan hashes, locking and reviewed apply.
- **Kubernetes:** namespace-scoped service accounts, admission policy, controller health, GitOps reconciliation and SLO gates.
- **DBRE:** PostgreSQL, MongoDB, Redis, Kafka and Elasticsearch have different failover/consistency semantics; require domain runbooks and DBRE authorization before changing data-plane state.

### Operational details

EventBridge can retry failed deliveries. Keep a transport event ID for deduplication and a separate business key for the intended operation. Distinct alerts can refer to the same incident. Store the original parameter fingerprint and reject a changed payload under the same key. After an ambiguous timeout, query the existing operation before deciding whether a new attempt is safe.

Inspect inherited Azure assignments and limit Google Cloud federation by trusted identity attributes. On Kubernetes, check effective permissions including cluster bindings. A namespace alone cannot establish least privilege. If Argo CD self-healing is enabled, a direct edit can be reconciled away. Coordinate with the controller owner and change the authoritative source.

## 6. Reliability and security invariants
1. Fail closed if policy, identity, audit, rollback evidence or state-lock status is unavailable.
2. Never execute model-generated commands. Resolve an accepted action ID to a reviewed, versioned handler with typed parameters.
3. Bind approval to the exact tenant, resource, action, environment and artifact hash.
4. Enforce least-privilege short-lived executor credentials.
5. Limit concurrency and action rate to avoid remediation loops.
6. Prevent cross-tenant actions and privileged escalation.
7. Require human authorization for production changes and DBRE/security-impacting operations.
8. Capture pre/post metrics, logs, trace IDs, decision rationale and approver identity.
9. Stop and escalate when validation fails, SLO worsens or state is ambiguous.
10. Periodically test rollback and incident containment in isolated staging.

## 7. Lab A — Offline remediation eligibility engine

Run from the repository root with Python 3.10 or later. The [component gate](../labs/chapter-111/remediation_gate.py) checks typed assertions. The [incident simulation](../labs/chapter-111/simulation.py) adds an independent training inventory, scoped review records and per-resource history.

```bash
cd infrastructure-as-code/labs/chapter-111
python3 simulation.py
```

| Drill minute | Event | Expected outcome |
|---:|---|---|
| 10 | INC-1 on runner-7 | REVIEW_READY reserves one simulated slot |
| 11 | Same request before completion | Duplicate, busy and cooldown. The first reservation then verifies successfully. |
| 12 | INC-2 on the same runner | Cooldown even though the incident ID changed |
| 20 | Retry INC-2 after ten minutes | Review succeeds. An unknown post-check triggers ESCALATE. |
| 90 | INC-5 on the same runner | Target remains halted even after rate limits clear |
| 91 | Different artifact for INC-1 | Scope or artifact mismatch |

The component allows one to three affected resources and a synthetic confidence score of at least 95 out of 100. These are exercise parameters. A high model score cannot establish safety. The simulation reviews one target at a time and assumes the basic preflight checks passed. A restart is only eligible when the handler can prevent duplicate disruption and has confirmed the runner is disposable, drained and free of active work.

The drill permits at most two reservations per resource in the trailing 60 minutes, with ten minutes between them. It accepts observations at most five minutes old and rejects future observations. For the production plan exercise, separate human, DBRE and Security records must match the entire proposal and be within their validity interval. Expiry is exclusive. No approval can enable a production catalog reconciliation, apply, destroy or database failover.

The in-memory ledger resets on process exit and cannot coordinate concurrent workers. Production needs durable atomic claims, a fenced executor, global and tenant quotas, deadline handling and an independently accessible stop control. Verify reviewer identities, revocation and the actual artifact digest outside the proposal. The demonstration uses fixed names and version labels. It cannot establish identity, verify an actual plan or perform a restart.

## 8. Lab B — Negative tests and plan outcomes

Stay in the same directory. Run the [component tests](../labs/chapter-111/test_remediation_gate.py) and [simulation tests](../labs/chapter-111/test_simulation.py).

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 22 tests. The matrix covers five actions, four environment values and 32 combinations of impact and approval flags. Inspect the tests for changed scope, revoked approval, replay, missing health, overlapping work and an unknown post-check. A malformed field raises ValueError. A calling service must stop on errors and record the rejection.

**Optional CLI exercise.** With Bash and the corresponding tools installed, run the [plan checks](../labs/chapter-111/run-plan.sh). Each uses an empty temporary local directory, no provider and no apply. Tested with Terraform 1.11.4 and OpenTofu 1.9.1.

```bash
bash run-plan.sh terraform
bash run-plan.sh tofu
```

| Plan with `-detailed-exitcode` | Exercise input | Operator response |
|---:|---|---|
| 0 | Empty configuration | No proposed change. Verify the actual incident signal separately. |
| 2 | New output only | Successful plan with a difference. Route to review. |
| 1 | Missing required input | Planning failed. Fix the input. Retrying unchanged cannot resolve it. |

A nonempty plan may reflect a configuration change, an output change or a change outside IaC. Inspect the diff and provenance before diagnosing drift. A plan can read remote data, invoke external programs and take a state lock. Run trusted configurations in isolated environments, protect sensitive plan files and never disable locking to clear a queue.

## 9. Lab C — Staging drift and incident correlation (manual)
1. Provision a disposable staging IaC workspace with encrypted, locked state.
2. Instrument runner, policy service, backend and GitOps controller with metrics, logs and trace IDs.
3. Record a clean baseline. Change one approved, harmless staging tag outside IaC. Compare a refresh-only plan with a normal plan on the same pinned configuration. Review observed changes separately from proposed reconciliation. Do not apply either plan as part of detection.
4. Correlate cloud audit events, Git commit, pipeline ID and observed resource diff.
5. Feed sanitized event metadata to an optional AI assistant for explanation only.
6. Compare the recommendation against deterministic policy and allowlisted actions.
7. Test a rejected Terraform apply recommendation and verify no privileged execution.
8. Use a separate disposable idle runner with no active lease. Confirm spare capacity, approval, deadline, stop control and a tested replacement path. Replay the event and verify exactly one intended effect. If ownership becomes uncertain, stop and escalate.
9. Verify one synthetic job completes, queue age falls, the service probe passes and no additional runner is disrupted. Measure detection and recovery times. Stop on a missing audit receipt or worsening SLO and notify the incident commander.
10. Have the owner revert the staging tag through the approved process, verify a clean plan and remove only approved disposable resources.

## 10. Lab D — DBRE incident automation boundaries (manual)
1. Generate a synthetic staging database incident with replication lag or backup freshness warning.
2. Verify the event correlation pipeline produces evidence and routes to the DBRE owner.
3. Submit a simulated failover proposal to the policy checker with execution disabled. Verify denial and confirm that writer identity has not changed.
4. Review RPO/RTO, quorum/fencing, PITR coverage and application transaction integrity.
5. Obtain human DBRE/SRE approval before any separately controlled recovery exercise.
6. Record data integrity, post-recovery health and audit evidence.
7. Repeat threat modeling for MongoDB, Redis, Kafka and Elasticsearch-specific recovery behavior.

## 11. Troubleshooting scenarios

| Scenario | Evidence | Safe response |
|---|---|---|
| Duplicate alert storm | event rate | deduplicate |
| False incident correlation | mismatched IDs | verify sources |
| Missing trace context | broken span links | repair instrumentation |
| Stale drift snapshot | old plan | regenerate read-only plan |
| Prompt injection in logs | suspicious instructions | ignore untrusted content |
| Hallucinated remediation command | unsupported action | deny |
| Wrong tenant | tenant mismatch | deny and investigate |
| Overprivileged executor | IAM audit | revoke scope |
| Policy service outage | no decision | fail closed |
| Audit sink outage | missing receipt | halt automation |
| State lock active | backend lock | investigate owner |
| Plan hash changed | artifact mismatch | reapprove |
| Retry not idempotent | duplicate effect | block |
| Remediation loop | repeated action | rate-limit and disable |
| Blast radius too large | resource count | escalate |
| SLO regression | burn alert | halt, verify state and review rollback safety |
| GitOps fights automation | reconciliation loop | use source of truth |
| Database failover suggested | data-plane risk | DBRE review |
| Backup freshness unknown | missing archive evidence | block recovery |
| Emergency action expired | approval TTL | revoke access |

## 12. Production runbooks
**RB-01 Automation incident:** disable executor, preserve decisions, identify affected tenants.

**RB-02 Drift triage:** capture read-only plan, compare desired/live state and route ownership.

**RB-03 Policy outage:** stop all privileged automation and restore policy decision service.

**RB-04 Credential exposure:** revoke workload identity, rotate affected secrets and audit actions.

**RB-05 Remediation loop:** disable trigger, preserve state and investigate idempotency.

**RB-06 Terraform state incident:** preserve locks/snapshots, restore isolated state and review plans.

**RB-07 GitOps conflict:** halt competing writes and reconcile authoritative Git state.

**RB-08 DBRE event:** preserve consistency, backup and fencing evidence; obtain DBRE approval.

**RB-09 Failed rollback:** freeze changes, invoke incident command and validate service transactions.

**RB-10 Automation governance review:** review false positives, policy exceptions, SLOs, audit and change approvals.

## 13. Enterprise acceptance (100 points)

| Domain | Points |
|---|---:|
| Event ingestion and correlation | 10 |
| Deterministic policy and allowlist | 15 |
| Tenant identity and least privilege | 15 |
| Idempotency, rate and blast-radius controls | 10 |
| Dry run, change approval and plan binding | 10 |
| Audit, observability and SLO safeguards | 10 |
| Rollback and failure containment | 10 |
| DBRE data integrity and human approval | 10 |
| Negative tests and incident rehearsal | 10 |
| **Total** | **100** |

**Production acceptance:** at least 90/100 and mandatory native evidence of tenant isolation, policy fail-closed, scoped credentials, audit, rollback, no unauthorized production apply and DBRE review for database-impacting actions. Any mandatory control failure is **NO-GO**.

## 14. Cleanup and next chapter
Retain sanitized incidents, policy decisions, protected plan references, negative tests and approval evidence. Record the operator, target, request key, artifact digest, UTC timestamps, pre/post measurements and independent reviewer for each drill. Mark unexecuted checks pending. Do not use production data or credentials in AI prompts.

> **Operational check.** When a caller retries with the same request ID, compare the original intent with the new parameters. Reject conflicting reuse and preserve the original operation record. [AWS Builders’ Library — Idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/).

## 15. Official references

- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [AWS Builders’ Library — Idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)
- [EventBridge retries](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-rule-retry-policy.html)
- [Azure RBAC scope](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Google Cloud workload identity federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation)
- [Kubernetes RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Argo CD automated synchronization](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [OWASP prompt injection guidance](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)
- [Google SRE alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)

[← 110](110-enterprise-iac-platform-engineering-governance-reliability-acceptance-capstone.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 111](../labs/chapter-111/) · [112 →](112-enterprise-iac-event-driven-automation-workflow-orchestration-closed-loop-operations.md)
