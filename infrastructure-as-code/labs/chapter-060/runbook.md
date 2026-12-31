# Chapter 060 — OpenTofu/Terragrunt Capstone SRE/DBRE Runbooks

## R1 Preflight
Record toolchain/provider/module pins, backend key, lock owner, lineage/serial, encrypted backup, isolated restore evidence, change ticket and approvals.

## R2 Compatibility
Freeze migration, compare provider schemas/state format and module addresses, reproduce in isolated root, revise rollback ADR.

## R3 Lock/serial
Stop all writers, preserve audit, reconcile authoritative state. Never force-unlock active process.

## R4 Partial DAG apply
Inventory successful units, compare actual IDs, isolate failed unit and approve re-plan.

## R5 Database incident
Block stateful replacement, verify PITR, backups, replication, connections, maintenance window and DBRE approval.

## R6 GitOps conflict
Pause reconciliation, establish one writer per object, resolve drift through reviewed source.

## R7 DR
Restore encrypted state in isolated backend, validate checksum/lineage/IDs and measure RPO/RTO before cutover.

## R8 Security
Revoke identities, rotate secrets, restrict plan artifacts, audit CI/backend access.

## R9 Post-cutover
Verify SLO, drift, DB health, backups, cost and signed handover.

## Handoff decision record

Capture each decision with UTC time, named owner, reviewed revision, effective backend and workspace, plan digest, upstream state versions and a restricted evidence link. Do not attach raw state or credentials.

| Trigger | Stop condition | Required evidence before resuming |
|---|---|---|
| Executor switch | Nonempty baseline or changed identity | Reconciled inventory, successful isolated restore and clean plans |
| First candidate write | Missing audit event or unexpected state change | Old writer disabled, expected state transition and client probes |
| Partial failure | Downstream inputs or actual resources differ | Reconciled failed and successful units, fresh dependent plans and approval |
| Recovery | Old writer can still accept writes, incomplete logs or failed integrity check | Fenced writer, recovered commit marker, consistent data and approved cutover |

Before the first candidate write, verify unchanged state and infrastructure before returning control. After any write, preserve both snapshots and test a forward repair or compatible restore in isolation. Do not reconnect a stale writer. Track data recovery separately from the restoration of IaC bindings.

## Consumer plan invalidation

If a producer changes after review, suspend affected consumers and list every reader of the changed output. Compare the producer’s actual environment, ID, version and state generation with the review record. Discard affected plans, remove unintended overrides and regenerate the plans with writer exclusion in place. Verify the expected outputs, repeat approvals and check for drift after execution. If any consumer already applied, reconcile its actual resources and run client checks before resuming.
