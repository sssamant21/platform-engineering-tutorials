# Chapter 076 — IaC CI/CD Operations Runbooks

1. **R1 PR preflight** — freeze promotion and inspect provenance, dependency pins, lint/unit/security.
2. **R2 OIDC** — verify audience, subject, role scope and expiration and revoke compromised trust.
3. **R3 Backend lock** — identify active operation, preserve checkpoint and never force-unlock blindly.
4. **R4 Plan review** — regenerate after drift and inspect destroy/replacement, target and approvals.
5. **R5 Stateful DBRE** — verify PITR, backup checksum, replica quorum, RPO/RTO, restore drill.
6. **R6 GitOps drift** — compare Git, cluster and controller health and reconcile ownership.
7. **R7 Partial apply** — halt, preserve logs/state, assess cloud changes and recover safely.
8. **R8 Canary SLO** — stop promotion on p99/error budget regression and coordinate rollback.
9. **R9 Supply chain** — quarantine runner/artifact, rotate tokens, rebuild signed pins.
10. **R10 Handover** — restrict access to the plan and archive approval, execution, metrics, backup and incident evidence.

## Audit and reconciliation failures

Before promotion, stop if audit capture is unavailable. After promotion, preserve the deployment ID and reconstruct the decision history before another release. For an image conflict, compare the Git revision, running digest, application sync settings and active writers. Stop the competing writer and verify the approved revision and service health before closing the incident.
