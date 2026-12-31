# Chapter 055 — Production Kubernetes/Helm/GitOps SRE/DBRE Runbooks

## R1: Change and preflight
Verify approved cluster/context, state lock, identity, provider/chart pins, namespace policy, CNI/CSI, PDB, backups, rollout, RPO/RTO, ticket and Security/DBRE sign-off. Deny unexpected delete/replace.

## R2: Helm/Deployment incident
Freeze changes; inspect helm history, hooks, rollout, events and probes. Recover compatible chart/image; validate SLO and database schema compatibility.

## R3: GitOps ownership drift
Identify owner, pause competing reconciler under approval, reconcile Terraform/Git state, verify single ownership and audit.

## R4: DB connection exhaustion
Count HPA maximum, surge and terminating pods times processes times pool size including overflow, reduce retry amplification, cap fan-out, apply backpressure, verify transactions.

## R5: CSI/PVC incident
Preserve PV/PVC, inspect topology, attachments, operator quorum, WAL/backup. Coordinate DBRE before eviction, migration or restore.

## R6: Security breach
Revoke/rotate leaked credentials, audit state/Helm metadata, verify RBAC and network egress, preserve incident evidence.

## R7: DR
Fence the original writer and preserve the recovery timeline. Restore an isolated base backup with continuous WAL. Verify committed markers and application invariants. Stop on gaps or inconsistent data. Under DBRE approval, cut over to one writer, invalidate stale cache entries and verify client transactions. Measure loss from the recovered point to interruption and downtime from interruption to verified service. Never re-enable a stale writer for failback.

## R8: Postmortem
Capture SLO impact, timeline, cost, evidence, root causes, action owners and acceptance sign-off.
