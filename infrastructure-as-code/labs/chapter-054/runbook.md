# Chapter 054 — Helm, GitOps and Policy SRE/DBRE Runbooks

## Pre-change
Verify approved cluster context, chart/provider version, provenance, RBAC, hooks, CRDs, PDB, image digest, policy, release owner, DB backup, plan, ticket and Security/DBRE sign-off. Block delete/replace and unapproved uninstall.

## Helm pending-upgrade
Inspect helm history/status, hooks, Job events and Kubernetes API. Freeze competing reconcilers; recover a compatible release without uninstalling stateful data.

## CRD or operator failure
Stop dependent applies, check CRD served/storage versions and operator compatibility. Coordinate DBRE for database safety and backups.

## Terraform/GitOps ownership conflict
Pause one controller under approval, identify owner of release and fields, reconcile Terraform state, document handoff and resume single reconciler.

## Secret leak
Revoke/rotate affected credentials, audit Helm values and Terraform state access, migrate to approved secret delivery and verify consumers.

## Stateful DR
Preserve PVC/PV, restore isolated database from consistent backup/WAL, verify data integrity, cut over under DBRE approval, measure RPO/RTO.

## Upgrade and ownership recovery

Identify whether the controller manages a Helm release or reconciles rendered objects. Record the approved package digest, prior healthy revision, affected object UIDs, pending operations and hook results. Verify migration compatibility before retry. Never delete Helm storage records to clear a pending status. Pause the losing writer and confirm it cannot resume through an automated parent. Review the succeeding owner's diff for deletion or replacement. Stop if shared CRDs or persistent data are at risk.

After recovery check rollout health, error rate, latency, synthetic transactions and a fresh reconciliation. Preserve sanitized evidence of the actual revision, single active owner, remaining drift and observed recovery times.
