# Chapter 070 — Multi-Cloud CloudFormation/Bicep SRE/DBRE Runbooks

## R1 Preflight
Verify AWS caller/account/region and Azure tenant/subscription/resource group, policy, approvals and backup.

## R2 Supply chain
Verify CloudFormation child artifact digests, Bicep module provenance, runner identity and pins.

## R3 Change previews
Review AWS change sets and Azure what-if, replacement/deletion and unknown impacts.

## R4 Canary failure
Stop remaining targets, preserve telemetry, inspect changes and escalate.

## R5 Stateful recovery
Verify PITR, backups, replication, RPO/RTO and service SLO before recovery.

## R6 Cloud control-plane failure
Inspect CloudFormation events and ARM operations. Avoid force deletion.

## R7 Security incident
Revoke roles/tokens, rotate credentials, audit CloudTrail and Activity Log.

## R8 Drift
Reconcile ownership and source of truth. Do not silently overwrite hotfixes.

## R9 FinOps
Audit retained/orphaned resources, tags, budgets and cleanup owners.

## R10 Post-change
Verify SLO, cloud health, backup, drift, monitoring and handover.

## Cross-cloud decision record

| Observation | Immediate decision | Evidence needed before resumption |
|---|---|---|
| AWS canary exceeds threshold | Freeze both later targets | Valid measurement window, corrected cause and fresh approval |
| AWS successes followed by Azure failure | Keep healthy AWS state under observation and isolate the Azure failure | Root and module operation IDs, actual resource state, writes since cutover and approved repair |
| AWS wave fails but Azure runs | Declare a promotion-control incident | Job timeline, identity audit, all attempted targets and verification of the repaired gate |
| Restore completes but the outage exceeds the limit | Keep the recovery finding open | Measured time to service readiness, remediation owner and retest |

Capture the ticket, revision, artifact digests, deployment identities, each preview ID, stack or deployment IDs, target scope, timestamps and a redacted first causal error. Keep sensitive logs in restricted storage. Reconcile data before cutover. Never infer database rollback from an infrastructure status.
