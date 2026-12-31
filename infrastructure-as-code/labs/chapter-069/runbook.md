# Chapter 069 — Azure Bicep Advanced Operations Runbooks

## R1 Target identity
Verify tenant, subscription, resource group, workload identity and RBAC.

## R2 Module supply chain
Check module registry, version, digest, CI provenance and approval.

## R3 Deployment-stack lifecycle
Review managed resources, deny settings, detach/delete policy and stateful ownership.

## R4 What-if
Inspect additions, modifications, removals, unresolved expressions and scope.

## R5 Partial multi-subscription rollout
Freeze further targets, capture successes/failures, reconcile and reapprove.

## R6 DBRE recovery
Verify PITR, backups, replication, SLO, RPO/RTO and restore evidence.

## R7 Security incident
Revoke identity, rotate secrets, audit Activity Log and quarantine artifacts.

## R8 Drift
Review manual changes and reconcile through approved source of truth.

## R9 FinOps
Review retained resources, tags, budgets, quotas and owner.

## R10 Post-change
Verify Azure Monitor, deployments, backup, policy and handover.

## Failure decision record

Preserve the release revision, stack ID, managed resource IDs, reviewed lifecycle settings, preview result ID, caller, tenant, target subscription, group, deployment names and operation IDs. Track approval and recovery evidence per target.

- For a successful canary deployment with failed health, freeze promotion. Check private DNS, routing, data permissions and client authentication before changing access controls.
- For a failed second target, preserve the healthy first target. Identify partially created resources in both root and module operations. Reconcile live state and outstanding writes before authorizing repair.
- For a detach, assign ownership, backup, monitoring and cost responsibility. For a proposed deletion, stop the lab workflow and require service-specific recovery evidence and a new review.
- After repair, capture fresh preview and health evidence. Reconcile each target with its own operation ID before closure.
