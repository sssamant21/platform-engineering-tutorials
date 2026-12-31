# Chapter 065 — Ansible Enterprise SRE/DBRE Capstone Runbooks

## R1 Preflight
Verify pinned toolchain, inventory, list-hosts, change ticket, backup, SLO and approvals.

## R2 Security incident
Revoke identities, rotate Vault keys/secrets, quarantine CI artifacts and audit provenance.

## R3 Canary failure
Stop later batches, record changed hosts, diagnose, require reviewed recovery.

## R4 Partial rollout
Reconcile desired/current state, preserve evidence and re-plan serial rollout.

## R5 Database recovery
Verify quorum, replication, PITR, connection budget, RPO/RTO and SLO.

## R6 Drift
Detect unauthorized change, review diff, reconcile Git source and verify idempotence.

## R7 Backup/restore
Isolate target, verify checksum, restore, measure RPO/RTO and approve cutover.

## R8 Secrets
Use approved vault identities, no_log, restricted logs, rotation and audit.

## R9 Post-change
Verify SLO, backups, drift, monitoring, cost and ownership handover.

## R10 Game-day escalation
Declare incident, establish commander, freeze automation, communicate and record RCA/COA.

## Decision record for a failed canary

1. Freeze promotion. Record the inventory revision, job ID, first failing task and whether B started. Preserve the marker and the configuration diff in restricted evidence storage.
2. In the synthetic exercise, expect A on port 18066, B on 18065 and the first failure marked as rescued followed by an explicit failure. A different failure requires diagnosis before retry.
3. Verify the reviewed baseline and confirm there is no other writer. In a disposable copy only, the verifier archives the marker after checking the failure state. It restores A through the approved playbook, verifies both files and requires a zero-change repeat.
4. For live service work, identify which processes actually loaded the change. Require DBRE approval for rollback or forward repair. Preserve quorum and check error rate, latency, connection capacity and replication before admitting traffic.

## Recovery evidence

Record the service, backup ID, independent integrity record, recovery environment, incident start, recovered commit watermark, first successful end-to-end transaction and time of sustained readiness. Use a common time zone. Compare measured loss and outage with approved limits independently. If either fails or the watermark cannot be established, record an open finding. Keep the recovery target isolated pending a reviewed cutover decision.
