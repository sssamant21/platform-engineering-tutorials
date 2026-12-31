# Chapter 059 — Terragrunt DAG, State and CI/CD Runbooks

## Preflight
Inventory DAG, output contracts, pinned versions, account/region, backend keys, locks, encrypted backups, restore evidence, OIDC and DBRE/Security approval.

## Dependency failure
Stop downstream, identify cycle/missing output, repair upstream and re-plan.

## Backend collision
Freeze writers, preserve audit and lineage/serial, reconcile authoritative state.

## Partial graph apply
Inventory successful units, compare actual resources, isolate failure and resume with approved plan.

## Database incident
Deny unapproved replace/delete, verify PITR/backup, connections and replication, engage DBRE.

## CI security
Revoke compromised identity, rotate secrets, restrict plan artifacts and audit untrusted PR access.

## State DR
Restore encrypted backup to isolated backend, validate checksum/lineage/IDs and RPO/RTO.

## Post-change
Verify drift, SLO, DB connectivity, backup, cost and sign-off.

## Reconcile a stale downstream plan

1. Suspend promotion and identify all readers of the changed output, including consumers outside the current run queue. Invalidate their saved plans and approvals.
2. Preserve state object versions, lineage, serial, plan digests, reviewed revisions and timestamps in restricted storage. Compare effective outputs and resource IDs against the authorized target.
3. If an apply failed, check the failed unit as well as completed units. A failed provider call can leave real infrastructure changed. Reconcile actual IDs and inventory before choosing repair or restoration.
4. Hold writer exclusion across the review and execution window. Replan consumers from the verified output, repeat the policy and approval steps, then apply the exact saved plan for each unit. Recheck service health and downstream plans.
5. Restore database contents only through a separate DBRE recovery procedure. A state snapshot restores IaC bindings, not application data.

## Matching review with the wrong target

Stop before apply. Resolve the account, workspace, unit, state location and upstream producer independently from protected inventory. Compare the effective configuration with that inventory. Inspect unexpected variable files and generated backend changes in an isolated checkout. Discard the affected plan and review, correct the inputs and repeat approval against a newly generated plan. If execution already started, reconcile both the intended and actual targets.
