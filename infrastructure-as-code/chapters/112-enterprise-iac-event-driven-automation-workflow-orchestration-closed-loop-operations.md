# Chapter 112 — Enterprise IaC Event-Driven Automation, Workflow Orchestration and Closed-Loop Operations

[← 111](111-enterprise-iac-advanced-automation-intelligent-operations-autonomous-remediation.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 112](../labs/chapter-112/) · [113 →](113-enterprise-iac-predictive-operations-drift-intelligence-ai-assisted-change-risk-analysis.md)

**Part 23 — Advanced Automation · Chapter 112/120 · Enterprise SRE/DBRE**

> **Exercise scope** — The Python lab persists synthetic workflow records in a temporary local SQLite database. It simulates identity, approvals, dispatch and verification. It makes no provider calls, verifies no real signatures and operates no external queue. REVIEW_READY permits only a modeled transition.

## 1. Learning objectives
Design event-driven workflows that detect, correlate, authorize, execute, verify and audit infrastructure operations. Implement event envelopes, replay protection, deduplication, idempotency, durable orchestration, bounded retries, dead-letter queues, policy gates, human approvals, state recovery, observability and SRE/DBRE runbooks.

**Prerequisites:** Chapters 106–111, Terraform/OpenTofu, Kubernetes/GitOps, OIDC/IAM, policy-as-code, SLOs, event streaming and incident management.

## 2. Enterprise architecture

| Boundary | What must happen | What to do if it fails |
|---|---|---|
| Producer to ingress | Authenticate the producer, verify integrity and validate the envelope | Quarantine malformed or unauthorized events |
| Ingress to durable storage | Commit the receipt and work item together before acknowledging delivery | Let the transport redeliver after an interrupted commit |
| Workflow to executor | Recheck the approved artifact and claim the expected state and generation | Stop a stale worker and inspect the winning claim |
| Executor to provider | Submit a stable operation token where supported and retain the provider operation ID | Reconcile ambiguous outcomes before any repeat attempt |
| Verification to closure | Confirm the intended effect and healthy service indicators | Record a failure or escalate uncertainty to an owner |

If work must also be published to another system, write an outbox record in the same transaction as the workflow change. A relay can publish the outbox later. Consumers still need deduplication when a relay crashes after publishing but before recording success.

The event bus is not an authorization system. Authenticate event producers, verify signatures where supported, reject malformed payloads, enforce tenant boundaries and use least-privilege executor identities. Do not run shell commands supplied in events, log lines or AI recommendations.

## 3. Event envelope and workflow contract

The [training envelope](../labs/chapter-112/event.json) represents a single staging incident. Time is measured in seconds from a synthetic epoch. A production contract should define timestamp units, clock skew and the retention period explicitly. Use a parser that rejects duplicate JSON keys and enforce payload size limits at ingress.

```json
{
  "schema_version": "1.0",
  "event_id": "evt-2026-0001",
  "correlation_id": "INC-1234",
  "tenant": "payments",
  "source": "iac-plan-controller",
  "environment": "stage",
  "action": "retry_readonly_plan",
  "resource": "staging-workspace",
  "artifact": "revision-7",
  "observed_at": 1000,
  "trace_id": "trace-17"
}
```

Derive the authenticated source from the connection or verified message, then compare it with the claimed source. The event cannot supply its own verification result, policy decision, current state or next step.

| Key | Purpose | Example handling |
|---|---|---|
| Source and event ID | Identify a transport delivery | Same body returns a duplicate receipt. Changed body under that ID is a conflict. |
| Tenant, source, environment, action, resource and incident | Identify one business intent in this exercise | A different event ID for the same intent reuses the existing job. A changed artifact requires investigation. |
| Trace ID | Connect telemetry | Never use a trace alone to authorize work or identify a unique effect. |

The lab accepts observations up to 300 seconds old and rejects future observations. In production, separate freshness at first intake from the decision to acknowledge a known late duplicate. Retain receipts for the full delivery and replay horizon. Configure an explicit operation generation for independently approved repeats.

## 4. Workflow state machine

| Current state | Successful next state | Required observation |
|---|---|---|
| received | validated | Accepted envelope, tenant and replay checks |
| validated | approved | Policy, dry run, rollback readiness and scoped approval |
| approved | executing | Fresh approval and exclusive dispatch claim |
| executing | verifying | Begin independent outcome reconciliation |
| verifying | completed | Both the expected effect and service health are confirmed |
| completed or failed | None | Preserve the record for audit |

Each nonterminal state can also enter failed through an internal failure recorder. An unavailable policy service must stop new dispatches while still allowing an authorized worker to record failure. If the audit write fails, roll back the local transition, stop dispatch and alert through an independent channel. An uncertain external effect needs reconciliation even if the workflow is marked failed.

Persist transitions atomically and correlate every transition with a durable audit record. Use compare-and-swap or equivalent concurrency controls to prevent two workers from executing the same approved action. Never transition out of a terminal state without a separately approved new workflow.

## 5. Idempotency, retries and delivery guarantees

Event transports often provide at-least-once delivery. Treat duplicates as normal. Require durable idempotency keys, bounded exponential backoff with jitter, retry budgets, poison-message quarantine and dead-letter queues. For non-idempotent cloud operations, do not assume retry safety; inspect provider operation IDs and reconcile actual state before continuing.

A timeout does not prove an operation failed. Avoid duplicate Terraform applies, repeated database failovers or destructive cleanup triggered by uncertain outcomes.

### Delivery and execution have separate retry budgets

- AWS EventBridge target delivery retries and Step Functions task retries operate at different layers. Check both before adding application retries.
- Azure Event Grid can redeliver events out of order. Use a resource version or current-state check before acting.
- Eventarc Standard can redeliver unacknowledged events. Even when a Pub/Sub subscription supports exactly-once delivery, a separate provider mutation still needs independent protection.

For three delivery attempts and four job attempts per delivery, independent loops could generate twelve attempts. Deduplicate before dispatch and charge retries to a shared durable intent. Use bounded jitter and a deadline in a live system. If a worker dies after submitting a change, recover its operation ID or inspect provider state. Never infer that a lease timeout makes an external retry safe.

## 6. Approval and policy model
- Allow read-only observation, approved idempotent plan retries and disposable runner recovery as low-risk candidates.
- Require scoped identities, approved tenants, policy decisions, dry-run results, rollback and audit availability.
- Bind approvals to action, tenant, environment, resource, artifact hash and expiry.
- Require human approval for production changes, Terraform apply/destroy, IAM changes, network changes and database recovery.
- Stop workflows when policy service, audit pipeline, state backend or identity provider is unavailable.
- Apply SLO-based abort conditions and explicit incident escalation.

## 7. Cloud, Kubernetes and DBRE integration

**AWS:** EventBridge, CloudTrail, Step Functions or equivalent orchestration, scoped IAM roles and CloudWatch. **Azure:** Event Grid, Activity Logs, Durable Functions/Logic Apps, managed identity and Azure Monitor. **GCP:** Eventarc, Cloud Audit Logs, Workflows/Pub/Sub, workload identity and Cloud Monitoring. These are example architectures, not executed deployments.

**Terraform/OpenTofu:** run reviewed configurations with restricted provider access. Planning may acquire a lock, read remote data and run external helpers. Protect saved plans and state. A nonempty plan requires review. Never let a delivery retry trigger an apply or force-unlock.

**Kubernetes/GitOps:** reconcile from authoritative Git, use scoped service accounts and avoid competing imperative controllers. Measure reconciliation delay, failure rates and SLO impact.

**DBRE:** PostgreSQL, MongoDB, Redis, Kafka and Elasticsearch incidents require database-specific quorum, fencing, backup/PITR, consistency and recovery runbooks. An event-driven alert must not directly initiate unapproved database failover.

## 8. Lab A — Offline workflow gate

From the repository root, use Python 3.10+ with SQLite support. No cloud credentials or third-party packages are needed.

```bash
cd infrastructure-as-code/labs/chapter-112
python3 drill.py
```

Expect received, duplicate, validated, approved, executing, verifying and completed in that order. The duplicate is a receipt in the audit trail. It does not change the workflow state.

Read the [component gate](../labs/chapter-112/workflow_gate.py) alongside the [SQLite drill](../labs/chapter-112/drill.py). The gate evaluates typed internal assertions. FAILURE_RECORD_ONLY is permission to record an internal failure. It cannot authorize execution. The drill supplies fixed positive preflight assertions and one independently configured training scope. It uses a revision label in place of a real artifact digest. The simulated approval is valid from second 1000 through 1299. The production path additionally requires explicit human review, and database or security impact requires the corresponding domain approval.

The drill uses BEGIN IMMEDIATE to serialize local writers. Each worker reads the expected state inside the transaction. A losing worker must reload the job. The program closes the database after reserving dispatch and reopens it before verification. Its temporary directory is removed on exit. No provider is called. A local transaction cannot commit a remote effect atomically. A production executor also needs lease fencing, independent authorization and an operation reconciliation procedure.

## 9. Lab B — Retry, concurrency and failure tests

Stay in the lab directory. Run all tests, then examine the three scenarios most relevant to worker recovery.

```bash
python3 -m unittest discover -p 'test_*.py' -v
python3 -m unittest -v test_drill.Drill.test_race test_drill.Drill.test_audit_atomicity test_drill.Drill.test_retry
```

Expect 26 tests in the full suite. Clock values must fit nonnegative signed 64-bit seconds. The second command reruns three of them. The [gate tests](../labs/chapter-112/test_workflow_gate.py) and [workflow tests](../labs/chapter-112/test_drill.py) cover all 49 pairs of states, invalid field types, conflicting events, expired approvals, a worker restart and missing verification.

| Simulated second | Known pre-dispatch outcome | Durable record |
|---:|---|---|
| 1001 | Initial attempt cannot dispatch | Schedule retry 1 at 1002 |
| 1002 | Retry 1 fails | Schedule retry 2 at 1004 |
| 1004 | Retry 2 fails | Schedule retry 3 at 1008 |
| 1008 | Retry 3 fails | Mark failed and insert one local dead-letter record |

The test uses fixed delays of one, two and four seconds for reproducibility. Retry scheduling leaves the state approved and increments the generation. Old workers cannot reuse an earlier generation. A budget of three retries permits four attempts including the initial one. These retries apply only before dispatch. The local dead-letter table models the decision to quarantine work. A live queue also needs alerting, access controls, retention and controlled redrive.

**Exercise.** A worker reserved dispatch, sent a request and crashed before saving the provider response. Which step should the replacement worker take? Read the durable claim and reconcile the provider operation using the original request token. If the outcome remains unknown, stop and escalate. A second dispatch could repeat the effect.

## 10. Lab C — Event-driven staging workflow (manual)

1. Provision a disposable staging queue, dead-letter queue and durable workflow store.
2. Create scoped test producer and consumer identities; validate event source authentication.
3. Publish a synthetic drift alert with schema version, tenant, correlation ID and idempotency key.
4. Verify schema validation, ownership routing and policy decision.
5. Route an approved read-only plan retry to a least-privilege staging runner.
6. Send the same event twice, then send a new event ID for the same intent. Inspect both the workflow history and independent provider logs for a single intended effect. Test a changed payload under the original ID and require rejection.
7. Stop a worker before dispatch and again in a separate exercise after dispatch but before acknowledgement. Confirm that the second case enters reconciliation without blind retry.
8. Exhaust the retry budget and confirm DLQ delivery and alert routing. Assign an owner, correct the cause, check for previous effects and obtain fresh approval before controlled redrive.
9. Simulate policy engine outage; verify fail-closed behavior.
10. Capture queue age, retry and duplicate counts, DLQ depth, stuck workflow age, verification latency and SLO impact. Preserve redacted evidence before removing approved disposable resources.

## 11. Lab D — Closed-loop Kubernetes and DBRE incident exercise (manual)

1. Generate a synthetic staging GitOps reconciliation failure and a separate database backup freshness alert.
2. Correlate events with trace IDs and service ownership.
3. Run only read-only Kubernetes/GitOps diagnostics through scoped identities.
4. Verify a proposed direct database failover is denied by automation policy.
5. Obtain DBRE/SRE approval for any separate staging restore rehearsal.
6. Verify backup integrity, database transactions, RPO/RTO and post-recovery SLOs.
7. Document whether the workflow completed, failed, rolled back or escalated.
8. Preserve sanitized evidence for independent acceptance.

## 12. Troubleshooting scenarios

| Failure | Evidence | Safe response |
|---|---|---|
| Duplicate event | same event ID | deduplicate |
| Event replay | stale timestamp/nonce | reject |
| Invalid signature | verification failure | quarantine |
| Schema mismatch | validation error | reject |
| Wrong tenant | scope mismatch | deny |
| Missing correlation ID | trace gap | reject |
| Queue backlog | age/depth | scale safely |
| Consumer crash | lease timeout | recover state |
| Concurrent workers | duplicate claim | atomic lock |
| Retry storm | attempt count | enforce budget |
| DLQ growth | poison messages | investigate |
| Policy unavailable | missing decision | fail closed |
| Audit unavailable | missing receipt | halt |
| Expired approval | approval metadata | reapprove |
| Plan hash changed | artifact mismatch | stop |
| State backend locked | lock record | inspect owner |
| GitOps conflict | repeated drift | fix Git source |
| Kubernetes RBAC denial | audit event | review scope |
| Database failover suggested | unsafe action | DBRE escalation |
| Post-action SLO breach | burn alert | halt and review rollback safety |

## 13. Production runbooks

**RB-01 Event ingress incident:** validate producer identity, schema, replay controls and ingress health.

**RB-02 Queue saturation:** inspect backlog, age, retries and consumer capacity; protect high-priority recovery traffic.

**RB-03 Duplicate execution:** suspend executor, reconcile actual effects and repair idempotency.

**RB-04 Workflow state corruption:** preserve logs, restore durable state and verify transition integrity.

**RB-05 Policy outage:** fail closed, queue requests and restore policy service.

**RB-06 Executor credential compromise:** revoke identity, audit changes and rotate secrets.

**RB-07 Terraform state incident:** preserve locks, inspect plans and restore isolated snapshots.

**RB-08 GitOps reconciliation incident:** validate controller scope and source-of-truth conflicts.

**RB-09 DBRE workflow incident:** preserve data consistency, backup evidence and fencing; obtain DBRE approval.

**RB-10 Operational acceptance:** verify event metrics, DLQ, audit, rollback, SLOs and sign-offs.

## 14. Enterprise acceptance (100 points)

| Domain | Points |
|---|---:|
| Event identity, schema and replay protection | 15 |
| Durable workflow state and idempotency | 15 |
| Tenant isolation and least privilege | 15 |
| Policy, approval and plan binding | 15 |
| Retry, DLQ and failure containment | 10 |
| Observability, audit and SLO verification | 10 |
| Terraform/OpenTofu and GitOps safety | 10 |
| DBRE recovery boundaries and runbooks | 10 |
| **Total** | **100** |

**Production acceptance:** at least 90/100 plus live proof of replay rejection, duplicate-effect prevention, tenant isolation, policy fail-closed, scoped executor identity, auditable approvals, bounded retries, rollback/escalation and DBRE approval for database-impacting actions. Any mandatory failure means **NO-GO**.

## 15. Cleanup and next chapter

Preserve sanitized event envelopes, workflow transition logs, policy decisions, traces, queue metrics, incident reports and approvals. Do not execute destructive operations to complete a tutorial lab.

> **Operational check.** EventBridge can exhaust its retries. Configure a dead-letter queue and monitor failed delivery. [EventBridge delivery retries](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-rule-retry-policy.html).

## 16. Official references

- [EventBridge delivery retries](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-rule-retry-policy.html)
- [Step Functions error handling](https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html)
- [Azure Event Grid delivery and retries](https://learn.microsoft.com/en-us/azure/event-grid/delivery-and-retry)
- [Eventarc Standard retry behavior](https://docs.cloud.google.com/eventarc/docs/retry-events)
- [Pub/Sub exactly-once delivery](https://docs.cloud.google.com/pubsub/docs/exactly-once-delivery)
- [AWS Builders’ Library on idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)
- [SQLite transactions](https://www.sqlite.org/lang_transaction.html)
- [Python sqlite3](https://docs.python.org/3/library/sqlite3.html)
- [Terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [OpenTofu plan](https://opentofu.org/docs/cli/commands/plan/)
- [Argo CD automated synchronization](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Kubernetes RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)

[← 111](111-enterprise-iac-advanced-automation-intelligent-operations-autonomous-remediation.md) · [Part 23](../README.md#part-23) · [Contents](../README.md) · [Lab 112](../labs/chapter-112/) · [113 →](113-enterprise-iac-predictive-operations-drift-intelligence-ai-assisted-change-risk-analysis.md)
