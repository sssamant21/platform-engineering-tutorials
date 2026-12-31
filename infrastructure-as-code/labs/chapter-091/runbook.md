# Chapter 091 — On-call runbooks

**R1 — Deployment failure**

Freeze expansion. Match the failed run to the approved digest and actual target. Resume after a reviewed diff and healthy probes.

**R2 — State contention**

Identify the lock owner and active writer. Serialize competing jobs. Verify the next plan against current state.

**R3 — Cloud audit**

Compare native events with archive arrivals. Restore delivery and reconcile the gap by event ID.

**R4 — OpenTelemetry**

Inspect refused records, queue depth and downstream availability. Send a sanitized canary and verify arrival without sensitive fields.

**R5 — Prometheus**

Check target discovery, scrape timestamps and rule health. Confirm both terminal counters and the ledger heartbeat before using the ratio.

**R6 — SLO alerts**

Recompute both windows and volume. Check routing and silences. Verify delivery and resolution with the on-call owner.

**R7 — Kubernetes and GitOps**

Compare desired revision, controller conditions and admission events. Verify workload readiness and a service request after reconciliation.

**R8 — PostgreSQL and Aurora**

Restore to an isolated target. Compare recovered transaction time with outage time, then time successful application recovery. Escalate either missed objective.

**R9 — MongoDB, Redis and Kafka**

Check voting majority, client reconnects and in-sync replicas respectively. Verify acknowledged writes and downstream reads before closure.

**R10 — Search and Snowflake**

Isolate shard pressure or warehouse queuing. Compare representative query latency and result completeness with the baseline.

**R11 — Drift**

Confirm a fresh complete scan and authorized target. Obtain review for any corrective change. Re-scan and verify service health.

**R12 — Handoff**

Record the UTC timeline, impact, evidence gaps, remaining budget and responsible owners. Require independent review before closing recovery claims.
