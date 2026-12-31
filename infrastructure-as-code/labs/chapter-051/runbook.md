# Chapter 051 — Kubernetes Terraform SRE/DBRE Runbooks

## Pre-change
Verify cluster/context, provider version, CI identity, state, RBAC, namespace, quotas, network policy, PDBs, backups, change ticket and DBRE/Security approval. Deny namespace or stateful workload deletion.

## Wrong cluster context
Freeze Terraform writers; inspect provider settings and audit logs. Contain changes and restore affected objects under incident command.

## RBAC 403
Read the error first. For a quota rejection, inspect ReplicaSet events and requested resources. For an authorization denial, check the exact verb, API group, namespace and authenticated subject. Impersonate only with explicit authorization. Restore the narrow permission and retest allowed and denied actions.

## NetworkPolicy outage
Inspect CNI enforcement, default-deny, DNS egress and database access. Restore minimal rules and validate actual traffic.

## Stateful workload outage
Inspect PVC/PV topology, CSI, quorum and backup status; coordinate DBRE for safe data recovery and application cutover.

## GitOps conflict
Pause one controller with approval, determine resource/field ownership, reconcile Terraform state and resume one source of truth.

## Upgrade/DR
Validate PDB, node capacity, backups, cluster identity and monitoring. Recover platform dependencies then applications and data; measure RPO/RTO.

## Evidence before resuming

Verify the endpoint, authenticated subject and namespace UID through trusted inventory. Discard stale saved plans after a target change. On suspected wrong-cluster writes preserve the audit window and compare both clusters with their approved inventories. Avoid automatic destroy or a blind state rollback. Confirm controller ownership, a reviewed fresh plan, application readiness, denied cross-tenant traffic and data integrity before reopening delivery.
