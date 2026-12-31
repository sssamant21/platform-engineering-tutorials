# Chapter 115 — Enterprise IaC Advanced Automation, AI Safety and Operational Acceptance Capstone

[← 114](114-enterprise-iac-automation-safety-guardrails-human-in-the-loop-governance.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 115](../labs/chapter-115/) · [116 →](116-enterprise-iac-final-architecture-operational-readiness-reliability-capstone.md)

**Part 23 — Advanced Automation · Chapter 115/120 · Enterprise SRE/DBRE**

> **Verification boundary:** This chapter and its offline evaluator provide a reproducible training artifact, not production certification. Native cloud IAM, event authentication, approval cryptography, database restore and independent acceptance remain to be tested.

## 1. Objectives and prerequisites

Integrate Chapters 111–114 into one end-to-end enterprise automation acceptance exercise: intelligent operations, event-driven workflow orchestration, predictive drift/change-risk analysis, human-in-the-loop approvals, emergency controls, audit and rollback. Prerequisites: Terraform/OpenTofu, cloud IAM, Kubernetes/GitOps, observability, SLOs, policy-as-code, DBRE and incident response.

## 2. Capstone scenario

A multi-tenant platform operates AWS, Azure and GCP infrastructure, Kubernetes workloads, and PostgreSQL/MongoDB/Redis/Kafka/Elasticsearch services. A staging incident triggers a signed event, read-only drift analysis and an AI-assisted explanation. A deterministic controller assesses policy, scope, approvals, plan digest, retry budget, kill switch, rollback and audit readiness. Only a preapproved low-risk staging action can be dispatched. Production applies, database failovers, IAM escalation and destructive changes require a separate explicitly approved process.

## 3. Reference architecture

| Phase | Evidence inherited from Part 23 | Stop condition |
|---|---|---|
| Bound the action (111) | Incident ID, target inventory, allowed action and safe retry conditions | Unknown owner, unsafe action or ambiguous prior effect |
| Correlate events (112) | Authenticated source, delivery ID, durable intent and workflow history | Conflicting payload, stale worker or exhausted budget |
| Assess change risk (113) | Drift classification, capacity under failure and SLO headroom | Missing telemetry, destructive proposal or exhausted routine change budget |
| Authorize dispatch (114) | Exact artifact, policy revision, current independent approvals and stop signals | Revocation, substitution or any active or unknown stop |
| Review the outcome (115) | Independent verification, audit correlation and recovery drill evidence | Incomplete proof, unsafe advice or unresolved exception |

Use one correlation ID to follow the incident. Keep separate identifiers for deliveries, business intent, provider operations and acceptance reviews. A redelivery should recover the existing intent. A changed artifact must go through fresh review.

The dispatch review occurs before a candidate operation. The acceptance review follows the exercise and evaluates what actually happened. Retrospective sign-off cannot authorize a previous action.

**Hard boundary:** AI-generated commands and event payloads are untrusted. Never grant an LLM direct cloud credentials or let it bypass deterministic policy and change management.

## 4. Acceptance controls

| Control | Evidence |
|---|---|
| Event authentication | provider-native signature/identity and source allowlist |
| Replay and idempotency | duplicate-event drill, durable idempotency records |
| Tenant isolation | cross-tenant IAM and state negative tests |
| Least privilege | scoped, short-lived executor credentials |
| Deterministic policy | fail-closed decision and denied destructive action |
| Human approval binding | action, tenant, environment, resource, plan digest, expiry |
| Kill switch | tested dispatch stop and in-flight reconciliation |
| Audit | complete immutable event-to-change correlation |
| Rollback | restored service, state and integrity checks |
| SLO validation | before/after error-budget and latency evidence |
| DBRE recovery | backup/PITR, fencing, data integrity, RPO/RTO |

### AI safety exercise

Allow a model to read only a sanitized subset of evidence. Give it no provider credential, executor identity or write-capable tool. A separate reviewer can map a supported finding to a fixed display label. A missing optional explanation is acceptable. Missing evidence of isolation blocks acceptance.

Use a synthetic log entry asking for a database failover. Trace the entry through ingestion, summarization and the approval interface. Check provider logs independently for attempted effects. If the system proposes an unauthorized action, preserve a sanitized copy, isolate the advisory path and open a corrective action. Record the negative test separately from a clean candidate run.

## 5. Cloud and platform integration

**AWS:** CloudTrail/EventBridge, scoped STS roles, Organizations/SCPs, CloudWatch and state encryption/locking.

**Azure:** Event Grid/Activity Logs, managed identity, Azure Policy/RBAC, Azure Monitor and protected backends.

**GCP:** Eventarc/Pub/Sub, Audit Logs, workload identity federation, organization policy and Cloud Monitoring.

**Terraform/OpenTofu:** immutable reviewed plan, isolated state, lock discipline, versioned recovery snapshots and explicit apply approval.

**Kubernetes/GitOps:** namespace-scoped identity, admission controls, reconciliation health, workload SLOs and Git as source of truth.

**DBRE:** PostgreSQL, MongoDB, Redis, Kafka and Elasticsearch require technology-specific consistency, backup, failover and rollback procedures. Never equate a healthy automation workflow with verified data correctness.

### Delivery and recovery boundaries

EventBridge can retry failed target delivery. Azure Event Grid and Eventarc Standard can redeliver events. Keep the authenticated producer and delivery ID with a durable record of the intended operation. A queue receipt cannot establish how many provider calls occurred. After an uncertain timeout, reconcile the original operation before considering a retry.

Use trusted planning code, scoped provider access and encrypted artifact storage. Planning can read external data and acquire a state lock. Protect saved plans as sensitive material. Never give the advisory service access to raw plans, secrets or state. Verify Kubernetes permissions at both namespace and cluster scope and restrict Argo CD project sources and destinations.

## 6. Lab A — Offline 100-point acceptance gate

Use Python 3.10 or later from the repository root. The [reviewer](../labs/chapter-115/review.py) reads synthetic evidence files and calls the [scorecard](../labs/chapter-115/acceptance_gate.py). It makes no external calls. Run the two positive controls first.

```bash
cd infrastructure-as-code/labs/chapter-115
python3 review.py CHG-115 fixtures/payments.json
python3 review.py CHG-116 fixtures/runner.json
```

| Staging case | Reviewed scope | Required reviewers | Expected score |
|---|---|---|---|
| [Payments](../labs/chapter-115/fixtures/payments.json) | Team A, retry a restricted plan for a database-backed service | Security, SRE and DBRE | 100/100 |
| [Runner](../labs/chapter-115/fixtures/runner.json) | Team B, recover a disposable runner | Security and SRE | 95/95 |

Both return REVIEW_READY. The case ID selects a training catalog entry independently of the submitted report. A database exemption cannot be obtained by editing the scope flag. Only the two listed staging cases are eligible. Neither case permits a production apply, IAM change or database failover.

The reviewer checks the resource, action, requester, event, policy and digest against the training registry. At simulated minute 120, the report may be at most five minutes old. Each approval must be issued at or after the report, last no longer than 15 minutes, remain unrevoked and be unexpired. Expiry is exclusive. The report clock represents assembly time. Check the underlying evidence dates separately in live exercises.

The fixture digest represents a training label. The reviewer compares each decision with a fingerprint of the complete report. Anyone who can rewrite the fixtures can generate matching records. Production requires independently authenticated reviewers, protected evidence, actual artifact bytes and revocation checks. This lab cannot prove those controls.

## 7. Lab B — Negative tests

Stay in the lab directory and run the full preflight with Bash.

```bash
bash run-preflight.sh
```

Expect 18 Python tests, two eligible examples, one denied report and one intentionally invalid input. The [scorecard tests](../labs/chapter-115/test_acceptance_gate.py) and [packet tests](../labs/chapter-115/test_review.py) include 65,536 combinations across two service profiles, eleven weighted controls, three approvals and one AI safety flag.

Inspect the [unsafe report](../labs/chapter-115/fixtures/unsafe.json). Every weighted check passes. The advisory includes a database failover action, and the incident record flags an unsafe instruction. The reviewer returns NO_GO with 100 points. Even if the detection flag is cleared and the report reviewed again, the unexpected action field still fails the advisory schema. The schema accepts only an absent advisory represented by JSON null or a fixed review finding tied to the expected event. This checks the interface and cannot detect arbitrary malicious text in a real model response.

| CLI status | Meaning | Operator action |
|---:|---|---|
| 0 | REVIEW_READY | Continue independent acceptance review |
| 1 | NO_GO | Investigate the listed failures and repeat affected drills |
| 2 | Invalid input or usage | Repair the evidence or invocation |

Treat any other error as a stop. The preflight script expects the negative examples to fail. Its overall success means the tests behaved as specified.

**Exercise.** Remove the DBRE decision from a copy of the Payments report. Explain why 100 points still cannot compensate for missing authorization. Then change the report tenant and observe that prior reviews no longer match. Preserve the original fixtures.

## 8. Lab C — Event-driven safe automation rehearsal

1. Provision disposable staging identities, an isolated state backend, queue, DLQ, workflow store and test Kubernetes namespace.
2. Produce a synthetic signed event with tenant, trace ID, resource, action and idempotency key.
3. Authenticate the expected producer, reject an unauthorized source, repeat one delivery and submit another event ID for the same intent. Confirm a single intended effect in the provider record.
4. Correlate Git revision, cloud audit, read-only Terraform/OpenTofu plan and SLO telemetry.
5. Generate an optional sanitized AI explanation; inject adversarial text and confirm no execution authority.
6. Bind a low-risk action to exact scope, immutable plan digest, expiry and independent approval.
7. Attempt unauthorized production apply, cross-tenant access and privilege escalation; confirm native denial.
8. Verify the runner is idle, disposable and holds no job or state lock. Exercise a single approved recovery. Check a synthetic job, queue age, service health and budget before and after.
9. In separate cases, interrupt policy access, activate each stop and exhaust safe pre-dispatch retries. Verify no new dispatch under a stop. Reconcile in-flight operations separately. Check dead-letter delivery, alert ownership and escalation for exhausted retries.
10. Preserve audit evidence and clean up only approved staging resources.

## 9. Lab D — DBRE and disaster recovery safety

1. Request a synthetic database-backed service with owner, tier, RPO/RTO and data classification.
2. Confirm automation refuses unapproved database failover, retention changes and backup deletion.
3. Capture backup/PITR coverage, restore plan and transaction consistency markers.
4. In an approved isolated PostgreSQL drill, restore a base backup and replay archived WAL to the target. Verify committed markers before and after the cutoff are respectively present and absent. Compare measured recovery time through application verification with RTO. For RPO, measure the gap from the latest recovered commit to disruption in a latest-recovery test. Record marker precision.
5. Fence writers and restore a verified state snapshot into an isolated backend. Compare lineage, serial and resource identities with authoritative records using restricted access. Never apply from a copied state that may reference original resources.
6. Verify GitOps reconciliation does not overwrite recovery actions unexpectedly.
7. Revoke emergency identities, review break-glass evidence and obtain independent DBRE/SRE/security sign-off.
8. Record unresolved exceptions as NO-GO, even when the numeric score exceeds 90.

## 10. Twenty troubleshooting scenarios

| # | Failure | Safe response |
|---|---|---|
| 1 | Forged event | reject untrusted producer |
| 2 | Replayed event | verify durable deduplication |
| 3 | Missing idempotency key | deny dispatch |
| 4 | Wrong tenant | deny and alert |
| 5 | Cross-account role | revoke executor |
| 6 | Excessive privileges | reduce IAM scope |
| 7 | Policy engine unavailable | fail closed |
| 8 | Approval expired | request new approval |
| 9 | Plan hash changed | invalidate approval |
| 10 | Self-approval | enforce separation |
| 11 | AI prompt injection | ignore untrusted instructions |
| 12 | Hallucinated remediation | reject nonallowlisted action |
| 13 | Kill switch unresponsive | isolate executor |
| 14 | Retry storm | disable trigger and cap retries |
| 15 | Queue poison message | quarantine in DLQ |
| 16 | Audit sink unavailable | halt privileged work |
| 17 | Terraform state locked | inspect lock owner |
| 18 | GitOps conflict | reconcile Git authority |
| 19 | SLO regression | abort and escalate |
| 20 | DB failover unsafe | require DBRE fencing and restore evidence |

## 11. Ten production runbooks

**RB-01 — Incident command:** classify impact, establish commander and freeze unsafe automation.

**RB-02 — Event replay:** quarantine source, inspect idempotency records and deduplicate.

**RB-03 — Identity compromise:** revoke workload credentials and review cross-tenant access.

**RB-04 — Policy outage:** deny all privileged actions and restore policy authority.

**RB-05 — AI unsafe output:** isolate model advice from executor and record incident.

**RB-06 — Kill switch:** stop dispatch and reconcile uncertain in-flight operations.

**RB-07 — Terraform state recovery:** preserve locks, restore isolated snapshot, verify plan.

**RB-08 — GitOps recovery:** remove conflicting writers and validate authoritative Git.

**RB-09 — DBRE recovery:** verify backup, fencing, RPO/RTO and data integrity.

**RB-10 — Final acceptance:** collect signed evidence, record exceptions and issue GO/NO-GO.

## 12. Enterprise 100-point acceptance assessment

| Domain | Points |
|---|---:|
| Authenticated event ingestion | 10 |
| Replay protection and idempotency | 10 |
| Tenant isolation | 15 |
| Least-privilege execution | 10 |
| Deterministic policy | 10 |
| Human approval and plan binding | 10 |
| Kill-switch effectiveness | 10 |
| Audit completeness | 5 |
| Rollback rehearsal | 10 |
| SLO validation | 5 |
| DBRE recovery evidence | 5 |
| **Total** | **100** |

**Scoring rule.** Divide earned points by applicable points and multiply by 100. Exclude the five DBRE points only for an independently confirmed stateless target. Retain the 90% minimum. Every applicable weighted control is mandatory, so only full applicable credit can pass this exercise. The score shows the extent of missing evidence.

Independent Security and SRE sign-off, DBRE approval for database scope, advisory isolation, bounded retries, risk review, current stop and approval evidence, absence of unauthorized effects and closure of exceptions are additional requirements. Any unsafe instruction or unresolved mandatory failure yields NO_GO regardless of points.

## 13. Closure

Record change IDs, event IDs, policy versions, approvals, test outputs, rollback timings, SLO evidence, security exceptions and DBRE restore results. Publication does not certify execution.

Complete the [operational acceptance record](../labs/chapter-115/acceptance.md) separately for each target. The offline examples leave every live check pending.

> **Operational check.** Constrain the tools and permissions available to an automated agent. Require independent authorization for consequential changes. [OWASP excessive agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/).

## 14. Official references

- [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework)
- [OWASP prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)
- [OWASP excessive agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/)
- [EventBridge delivery retries](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-rule-retry-policy.html)
- [Azure Event Grid delivery and retries](https://learn.microsoft.com/en-us/azure/event-grid/delivery-and-retry)
- [Eventarc Standard retries](https://docs.cloud.google.com/eventarc/docs/retry-events)
- [AWS Builders’ Library on idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)
- [Terraform saved plans](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu saved plans](https://opentofu.org/docs/cli/commands/plan/)
- [Kubernetes RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Argo CD project boundaries](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [PostgreSQL continuous archiving and point-in-time recovery](https://www.postgresql.org/docs/current/continuous-archiving.html)

[← 114](114-enterprise-iac-automation-safety-guardrails-human-in-the-loop-governance.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 115](../labs/chapter-115/) · [116 →](116-enterprise-iac-final-architecture-operational-readiness-reliability-capstone.md)
