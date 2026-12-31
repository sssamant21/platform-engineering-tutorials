# Chapter 061 — Ansible Foundations Runbooks

## R1 Preflight
Pin ansible-core/collections, inventory and --list-hosts; review --syntax-check, --check, --diff, change approval and backups.

## R2 Authentication
Stop rollout, inspect SSH/WinRM/identity and become permissions; restore least privilege.

## R3 Idempotence
Run twice in sandbox; inspect changed counts and replace non-idempotent shell tasks with modules.

## R4 Drift
Review Git desired config and host file, simulate change, check diff and reconcile.

## R5 DBRE rolling change
Verify replication, quorum, PITR/backup, connection budget and SLO; canary then serial rollout.

## R6 Secret exposure
Revoke leaked identity, rotate secret, restrict CI logs and vault access.

## R7 Rollback
Stop further hosts, restore last-known-good config, verify health and record partial completion.

## R8 Post-change
Verify service, checksums, SLO, backup, owner and incident notes.

## Stop and resume decisions

- Abort when the selected host count is zero or differs from the approved list. Verify effective connection variables and escalation settings before retrying.
- If the second unchanged run reports a change, inspect file content and mode separately. Remove timestamps and other changing template values. Never hide a real mutation with a false change report.
- During a failed rollout, preserve restricted incident records and identify hosts whose files changed before a handler or readiness check failed. Restore the previous compatible configuration and verify the service actually loaded it.
- Confirm client health, role, replication and capacity before approving the next batch. A successful Ansible recap cannot establish application readiness.

## One host selected, wrong host identified

Stop before making changes. Compare the complete selected host list with the independently approved identity, resolved endpoint and current database role. Review variable overrides and privilege escalation. A single-host batch can be part of a larger rollout. Repeat inventory and scope checks after correcting the selection. Require a recap for the expected host and independent service checks before continuing.
