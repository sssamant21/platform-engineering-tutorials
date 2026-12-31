# Chapter 050 — GCP Stateful Data SRE/DBRE Runbooks

## Change preflight
Confirm service owner, RPO/RTO, backups/PITR, last verified restore, network, CMEK, quota, billing, plan, state version, rollback and Security/DBRE approval. Deny database or bucket deletion/replacement.

## Cloud SQL slow queries and IOPS
Correlate Query Insights, CPU, disk queue, locks, connections and slow SQL. Throttle offenders, tune query/index and validate p95 recovery.

## Connection pool storm
Measure application replicas × per-pod pool, database max connections and failover retries. Apply backpressure and pool limits, confirm read/write transactions.

## Corruption / PITR
Freeze writes as appropriate, identify last-known-good recovery point, restore to isolated instance, validate schema and checksums, cut over under approval, record RPO/RTO.

## CMEK outage
Freeze key changes, check key-version state and service-agent IAM, restore authorized access, validate decrypt and data integrity.

## GCS accidental deletion
Review lifecycle/audit, object versions, soft delete and retention; restore isolated copy and verify checksums.

## GKE PV zone incident
Inspect PV topology, CSI events, snapshots and reclaim policy. Coordinate transaction-consistent database restore.

## Regional disaster recovery
Recover IAM/KMS, network/DNS, database, cache, app and monitoring in dependency order. Record observed RPO/RTO, failback and incident evidence.

## Measure recovery from application evidence

Use synchronized UTC clocks and an independent, ordered record of acknowledged commits. For this outage drill, record the last contiguous verified recovery point, service interruption and the first successful end-to-end check after integrity validation. Use a known marker cadence and disclose its uncertainty. If the interval could cross the target, leave the result unverified. Record any missing transactions separately. For delayed corruption also track detection time, containment, valid writes after the selected point and reconciliation.

| Synthetic event | UTC on 2025-01-01 | Epoch seconds |
|---|---|---:|
| Recovered through | 09:50:00 | 1735725000 |
| Service interruption | 10:00:00 | 1735725600 |
| Application verified | 10:45:00 | 1735728300 |

The observed recovery point gap is 600 seconds against a 900-second RPO. The outage lasts 2,700 seconds against a 3,600-second RTO. Include detection, decision, restore, validation and routing in elapsed outage time. A backup completion timestamp cannot establish either result.

Before promotion, fence all former writers including workers and scheduled jobs. Stop if fencing, integrity or the recovery point cannot be verified. Confirm one writer, read back an approved test transaction through the application, verify cache behavior and monitor errors and latency. If new writes have landed, reconcile and resynchronize before failback. A DNS reversal alone risks divergent histories.
