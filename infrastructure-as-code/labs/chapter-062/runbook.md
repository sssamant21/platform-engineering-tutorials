# Chapter 062 — Ansible Reusable Roles Runbooks

## R1 Preflight
Pin ansible-core/collections, review inventory and --list-hosts, syntax, check mode, change approval and backups.

## R2 Variable precedence
Inspect role defaults, inventory and overrides; repair unexpected configuration without printing secrets.

## R3 Role failure
Check roles_path, fully qualified modules, handlers, role metadata and dependencies.

## R4 Idempotence/drift
Run twice, compare changed counts, simulate drift, reconcile and verify hash.

## R5 DBRE change
Require quorum, PITR, replica lag, connection budget, SLO and canary serial rollout.

## R6 Secret incident
Revoke identity, rotate secrets, restrict logs and audit vault.

## R7 Partial rollout
Stop further batches, restore last-good config, verify health, record affected hosts.

## R8 Post-change
Verify SLO, config checksums, backups, cost and handover.

## Local decision record

Run `bash run-preflight.sh` from this lab as an unprivileged user. Retain the engine version, selected aliases, task recaps and checksum comparisons. Redact sensitive output before sharing.

- Stop on unexpected inventory, a linked path or a failed assertion. Inspect the source and use a fresh private workspace.
- If validation fails, compare the destination checksum with the last good hash. Correct the source template and repeat the sandbox apply before retrying elsewhere.
- If a second run reports changes, identify the changing task and check for competing writers. Require a clean repeat.
- For a database exercise, record the approver, selected member, recovery evidence, thresholds, observation interval and rollback owner. Missing telemetry stops expansion.

## Configuration mismatch

Identify the failing task before retrying. A validator failure occurs before candidate installation. Confirm the previous checksum and mode. A readback failure occurs after the write may have completed. Stop further changes, compare the actual file with the approved version, and establish whether any process loaded it. Restore a compatible configuration under change control if needed. Confirm effective service settings and client health before resuming.
