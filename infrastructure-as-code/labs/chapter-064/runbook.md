# Chapter 064 — Ansible Security, Vault and Inventory Runbooks

## R1 Inventory preflight
Review dynamic source, account/tenant/region, owner, host count, cache, list-hosts and --limit.

## R2 Vault incident
Stop execution, revoke vault identities, rotate secrets, audit access and re-encrypt.

## R3 CI identity
Revoke OIDC/runner trust, quarantine artifacts, restore signed runner.

## R4 Supply chain
Pin and verify collection and role digests. Block untrusted dependencies.

## R5 Privilege escalation
Audit become rules, SSH identity and task scope. Remove excess permissions.

## R6 DBRE rollout
Verify PITR, backup, replication/quorum, connection budget and SLO. Require canary approval.

## R7 Secret leak
Restrict logs, revoke/rotate credentials, fix no_log and callback settings.

## R8 Cross-tenant inventory
Freeze execution, preserve snapshot, reconcile ownership and change approval.

## R9 Post-change
Verify host state, SLO, backup, drift, credential audit and handover.

## Local incident decision record

- If inventory parsing fails, stop. Verify the executable bit, selected configuration and script provenance before running discovery. Treat a successful command with zero approved hosts as a failure.
- If either alias changes tenant, quarantine the snapshot. Confirm no marker was written, reconcile source ownership and repeat discovery under a trusted identity. A matching count cannot establish tenancy.
- If the Vault rehearsal fails, retain the failing stage and CLI version only. Never attach password files, decrypted values or verbose process traces. Inspect the active configuration, identity label and password source separately.
- If a real Vault password leaks, assume accessible historical ciphertext can still be read. Revoke access, rotate underlying credentials, re-encrypt current material under a fresh password and verify consumer cutover. Record the exposure window and owner.
