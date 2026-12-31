# Chapter 057 — OpenTofu State, Provider and Module SRE/DBRE Runbooks

## Preflight
Record pinned OpenTofu/provider/module versions, state backend key, lineage/serial, exclusive lock, encrypted backup, restore test, ticket and DBRE/Security sign-off.

## Provider upgrade
Freeze changes; compare schema/lockfile and sandbox plan. Deny unapproved replace/delete; verify DB/KMS/PV identity.

## Module refactor
Review address changes, moved blocks and output contracts; plan and verify resource IDs remain stable.

## Lock conflict
Stop competing writers, identify active jobs and lock owner. Never force-unlock an active writer.

## State disaster
Recover encrypted backup in isolated backend, validate checksum/lineage/serial and actual resource IDs; authorize cutover only after reconciliation.

## Database incident
Preserve backups/PITR, block stateful replacement, coordinate DBRE for maintenance and recovery.

## Secret incident
Revoke and rotate leaked credentials; audit backend and CI logs; validate access controls.

## Post-change
Verify drift, application SLO, database connectivity, FinOps and signed change record.

## Evidence before resuming writes

- For a disputed snapshot, record backend object versions, workspace, checksums and CI history. Two diverging copies can share lineage and serial. Compare object identities with the infrastructure inventory before electing a writer.
- For a provider incident, preserve the old lock file and snapshots. Test the previous provider against a disposable copy before considering a downgrade. An upgraded resource schema may require forward repair.
- For a rename, verify the previous and new addresses, stable IDs and downstream outputs. Stop if either an unrelated creation or deletion appears.
- For a database, prove data recovery separately. Restoring IaC state does not restore transactions.
