# Staging recovery drill record

**Pending live execution.** Record the hypothesis, drill ID, tenant, exact target identifiers, owner, approved fault, duration, cost cap, revision, UTC window, RTO and RPO before starting. Confirm disposable inventory and synthetic data. Attach independent approvals and name the operator responsible for stopping the experiment.

| Phase | Required evidence | Status |
|---|---|---|
| Preflight | Healthy baseline, quotas, protected snapshots, scope deny tests, independent watchdog and rollback rehearsal | Pending |
| Injection | Actual target count, fault start and stop, measured exposure, alert receipt and monitoring continuity | Pending |
| Containment | Stop request, last active effect, unaffected tenants, incident owner and unresolved operations | Pending |
| State and GitOps | Lock ownership, isolated state comparison, reviewed revision and convergence | Pending |
| Database | Recovery chain, commit sequence, lost acknowledgments, writer isolation and application invariants | Pending |
| Service | Disruption and verified service times, client probes, latency, error rate and stable observation window | Pending |
| Closure | Restored routes and capacity, fault removal, cleanup, cost, independent sign-offs and follow-up owners | Pending |

Record observed values alongside approved limits. Include clock uncertainty and restricted evidence links. Keep an aborted experiment separate from a completed recovery result. Retain failed runs and assign remediation owners before a new review. Release the freeze only after service health, data integrity and removal of the injected fault are confirmed.
