# Chapter 067 — Nested Stack and StackSet Runbooks

## R1 Preflight
Verify caller, account, region, OU, StackSet target matrix, template digests, execution roles, quotas and approvals.

## R2 Nested stack failure
Inspect parent and child events, restore reviewed child template and reconcile resources without force deletion.

## R3 StackSet partial deployment
Enumerate failed instances by account/region, stop operations, diagnose roles/quotas, re-plan.

## R4 Export dependency
Identify import consumers, coordinate interface migration and avoid destructive renames.

## R5 Stateful change
Validate RDS backup/PITR, replica/quorum, connection budget, SLO and restore evidence.

## R6 Security incident
Revoke roles, audit CloudTrail, quarantine templates/macros and rotate exposed secrets.

## R7 Drift
Inspect resource/stack drift, establish ownership, reconcile via reviewed change set.

## R8 Rollback
Inspect failed resources and events, restore approved template, verify data and SLO.

## R9 FinOps
Audit retained/orphaned resources, tags and cost before cleanup.

## R10 Post-change
Verify all account/region instances, monitoring, backup, drift and handover.

## Worked partial rollout

Hold promotion for 444455556666 in us-west-2. Preserve the original operation ID, StackSet revision, template digest and target list. Confirm three successful pairs and inspect the failed instance's events before identifying the cause. Verify the correct administration Region and caller mode before collecting evidence.

| Evidence per account and Region | Recovery requirement |
|---|---|
| Approved account, OU and Region | Compare with current membership and account filters |
| Original operation ID and outcome | Preserve before retrying |
| Stack ARN and detailed status | Investigate missing instances, outdated state or failed deletes |
| Retry ID and scope | Authorize only the reviewed subset |
| Drift, service checks and owner | Record independently before closure |

A subset retry changes the last operation reference only for affected targets. Preserve successful prior results and reconcile the combined ledger. If data replacement is possible, block promotion until a DBRE owner verifies restoration, write reconciliation and rollback criteria.
