# Chapter 053 — Kubernetes Workloads, Storage and Helm SRE/DBRE Runbooks

## Pre-change
Verify approved cluster/context, provider/chart pins, image digests, workload probes, PDB, HPA pool capacity, PVC topology/reclaim policy, database backup/restore, CI identity, ticket and DBRE/security sign-off. Deny unexpected delete/replace.

## Failed Deployment rollout
Inspect readiness/liveness/startup, endpoints, image and resources. Roll back compatible image and validate error rate, latency and downstream DB.

## StatefulSet or PVC incident
Preserve PV/PVC, inspect CSI, zone affinity, operator quorum, backup and WAL. Coordinate DBRE before migration, eviction or restore.

## Helm release stuck
Inspect helm history/status, hooks, CRDs and API events. Pause competing controller under approval; recover release without uninstalling stateful data.

## Database connection storm
Count maximum replicas, overlapping revisions, draining Pods, Jobs and pools per process. Then cap fan-out, apply backpressure, reduce retries and verify transaction success.

## Data corruption / DR
Freeze unsafe writes, restore isolated known-good backup with WAL, verify integrity, cut over under change control and measure actual RPO/RTO.

## Stop and verify

Stop on an unexpected cluster, competing owner, missing backup chain, unknown writer or unexpected storage replacement. Record the namespace and claim UIDs, volume handle, StatefulSet retention fields, bound PV reclaim policy and snapshot deletion policy. Fence former writers before promotion. Check service endpoints, error budget, connection saturation and transaction markers before resuming traffic. Rebuild replication and backups and record the measured loss interval and outage duration.

For a failed release, identify the last healthy revision and inspect hooks, database migration compatibility and the live resource diff before rollback. Avoid deleting Helm storage records to clear a pending operation. Reconcile the resulting release and Terraform state through a fresh reviewed plan.
