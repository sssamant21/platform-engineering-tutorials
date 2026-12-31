# Chapter 080 — Enterprise SRE/DBRE runbooks

1. **Change intake** — freeze until source provenance, ticket, owners and window verified.
2. **Identity** — verify OIDC audience/subject, scoped role, target and expiry.
3. **Supply chain** — pin CLI/providers/actions/images and quarantine tampering.
4. **Plan** — review destructive changes, signed digest, target and policy.
5. **State** — preserve encrypted checkpoints and lock owner and no blind force-unlock.
6. **DBRE** — PITR, checksum, restore drill, lag/quorum, RPO/RTO and approval.
7. **Progressive delivery** — bounded canary, PDB, SLO/error-budget stop conditions.
8. **GitOps** — inspect Argo/Flux health and remove dual writers.
9. **DR** — incident command, fencing, consistency, restore and cutover.
10. **Partial apply** — freeze promotions, preserve state, assess actual resources.
11. **Security incident** — revoke, quarantine runner, preserve logs, rebuild.
12. **Acceptance** — archive change evidence, metrics, backup, FinOps and handover.

## Partial promotion drill

If Azure fails the final audit, hold GCP and preserve AWS and Azure operation IDs. Verify both targets against provider events, controller revisions and application probes. Record any canary changes separately. Restore the audit destination and reconcile missing receipts without replaying mutations.

For suspected data divergence, assign an incident commander. Fence the former writer, preserve the source and restore an independent copy. Compare committed identifiers and totals, confirm quorum and test application access. Record the verified recovery point, outage and service return on one timeline. Escalate missing evidence or missed objectives. Require a reviewed repair plan and fresh target-specific approval before resuming.
