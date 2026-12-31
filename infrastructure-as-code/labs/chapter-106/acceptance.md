# Chapter 106 — Operational acceptance

**Live acceptance pending.** Record the service, team, environment, change ID, catalog revision, plan reference, reviewer, UTC time and observed result for each control.

| Owner | Evidence required | Live status |
|---|---|---|
| Platform | Approved catalog, signed module release, version compatibility and upgrade tests | Pending |
| Security | Authenticated membership, scoped runner and workload identities, cross-team access denials | Pending |
| Platform and SRE | Independent state permissions, locking, restore drill and controlled reconciliation | Pending |
| Application team | Health probes, workload behavior, observability, SLO definition and rollback | Pending |
| Cluster operator | Network enforcement, quotas, admission, scaling, disruption and GitOps tests | Pending |
| DBRE | PostgreSQL PITR, integrity, timed recovery and failback for Payments | Pending |
| Data owner | Retention, classification and approved disposal process | Pending |
| FinOps | Verified estimate, cost allocation, exception route and billing comparison | Pending |
| Change authority | Target-specific reviewed plan, independent sign-offs and deployment evidence | Pending |

The local module checks output values. It cannot validate cloud access or prove tenant isolation. Keep secrets, raw state and unredacted plans out of the evidence summary.
