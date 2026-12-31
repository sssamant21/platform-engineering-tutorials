# Chapter 035 — SRE/DBRE operational runbooks

## Release and promotion
1. Inventory root modules, source revisions, owners and isolated backend identities.
2. Verify immutable source provenance, code review, contract compatibility and provider lockfile.
3. Run `bash run-preflight.sh` and retain sanitized results and commit IDs.
4. Create disposable dev plan; inspect delete/replacement actions and drift.
5. Verify staging with separate state and least-privilege credentials.
6. Verify a recoverable backup, a timed restore drill and PITR coverage. Generate a fresh production plan against the confirmed backend. Obtain change and DBRE approval for that exact artifact and maintenance window.
7. Recheck the caller, workspace, state version and approved artifact. Discard stale plans. Apply under lock and verify service objectives, replication and backup.
8. Record evidence in acceptance.md; mark incomplete gates pending.

## Failed quality gate
Freeze release. Reproduce with pinned toolchain. Inspect module contracts, dependency cycles, source SHA, plan and failed negative test. Fix the cause; never disable a gate to force success.

## Unexpected replacement
Freeze deployment; capture sanitized plan, current state version and approved backup. Determine whether address changes need `moved` blocks, provider arguments changed, or resource recreation is unavoidable. Obtain DBRE approval and validated recovery plan before proceeding.

## Post-deploy DB incident
Stop concurrent applies; preserve evidence; verify state lock, service endpoints, database health, replication and backup. Escalate to DBRE. Use a reviewed forward-fix or compatible release; a Git revert does not restore database data.

## Supply-chain compromise
Quarantine module release, revoke publishing credentials, inventory consumers, pin reviewed commit, rotate exposed secrets, inspect IAM/state access and file incident RCA.

## Disaster recovery
Restore Terraform state only via approved backend controls, and restore actual data independently. Validate RPO/RTO, drift, service health and consistency before reopening deployments.

## Recovery rehearsal evidence

1. Name an incident commander and recovery owner. Record the approved recovery point and time objectives. Freeze competing writers and preserve backend versions.
2. In an isolated target, recover a known snapshot and reconcile object IDs and data consistency. Verify replication, representative reads and writes, and application health.
3. Measure the interval between the latest consistent recovered point and the incident. Measure elapsed time from disruption to verified service restoration. Compare both with the approved objectives.
4. Treat missing evidence or missed objectives as an unresolved recovery gate. Record owners, corrective actions and a retest date. Obtain independent sign-off before reopening promotion.
