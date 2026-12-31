# Chapter 035 — Operational acceptance evidence

**Pending operational acceptance.** Use one record per release and environment. Leave untested rows pending. Store only references to restricted evidence.

| Domain | Maximum | Evidence required | Evidence ID | Reviewer | Awarded |
|---|---:|---|---|---|---:|
| Module interfaces | 20 | Consumer compatibility and output checks | Pending | Pending | — |
| Release governance | 15 | Verified sources, versions and provenance | Pending | Pending | — |
| Tests and policy | 25 | Native run report, independent negative cases, plan review | Pending | Pending | — |
| CI and isolation | 15 | Required jobs, caller, workspace, state identity and ticket | Pending | Pending | — |
| DBRE recovery | 15 | Timed restore, consistency, replication and SLO results | Pending | Pending | — |
| Audit and rollback | 10 | Rehearsal timeline, reconciliation and owner approval | Pending | Pending | — |

Record the revision, CLI and provider versions, approved plan identifier, deployment time, reviewer and rollback owner. Document RPO and RTO targets alongside measured results. Explain partial credit. Require at least 85 points, no critical failures and completed mandatory checks. Never grant operational approval from fixture flags, simulated CLI output or a passing Python suite.
