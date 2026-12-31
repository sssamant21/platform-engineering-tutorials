# Chapter 098 — Budget response

**R1 — Missing usage**

Data Engineering checks the export manifest, backfills missing partitions and reruns validation. Resume after daily totals reconcile.

**R2 — Duplicate charges**

FinOps isolates the affected revision and compares source keys before and after joins. Release only when allocations conserve total cost.

**R3 — Revised invoice**

Finance preserves the original forecast, posts an auditable correction and reconciles the revised balance.

**R4 — Wrong scope**

The platform owner quarantines the report, verifies account and currency against the registry and reruns for the approved scope.

**R5 — Forecast breach**

The service owner quantifies the remaining daily allowance, checks scheduled demand and records Finance’s decision. In this example $3,090 over 24 days allows $128.75 per day.

**R6 — Actual breach**

Finance confirms the posted amount and contacts the cost owner. Record the approved exception or revised spending plan and its expiry.

**R7 — New service**

The on-call engineer checks first usage against deployment records and an absolute spending limit. Establish a baseline after sufficient complete days.

**R8 — Usage spike**

SRE splits price and quantity effects by SKU, checks traffic and recent releases, then documents the confirmed driver or opens an incident.

**R9 — Missed alert**

The responder uses the alternate channel, traces the failed delivery and tests a new event. Close after confirming receipt with the intended owner.

**R10 — Repeated alert**

The notification owner inspects the deduplication key and retries. Replay a duplicate and a higher severity to verify only the duplicate is suppressed.

**R11 — Unsafe savings proposal**

DBRE blocks the change and models failover and restore capacity. Reopen after capacity tests and owner approval.

**R12 — Reliability regression**

The incident commander stops rollout and invokes the approved rollback. Confirm latency, replication health and recovery objectives before resuming optimization.
