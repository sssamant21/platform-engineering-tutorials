# Chapter 107 — Service portal acceptance

**Operational acceptance pending.** Record request ID, service, environment, revision, evidence reference, UTC time, responsible reviewer and disposition for every live check.

| Owner | Required evidence | Status |
|---|---|---|
| Identity and security | SSO mapping, actor entitlement, tenant isolation and direct API denials | Pending |
| Platform | Backstage ingestion, group references, template permissions, supported actions and upgrade tests | Pending |
| Delivery | Protected PR, immutable revision, current policy, actual plan approval and scoped execution | Pending |
| Developer experience | Usable keyboard flow, actionable errors, support routing and measured onboarding time | Pending |
| SRE | Durable queue, retry reconciliation, service probes, rollback and incident routing | Pending |
| DBRE | Private connectivity, WAL archive continuity, isolated PITR, integrity and measured recovery | Pending |
| FinOps | Approved budget, cost center, estimate and billing reconciliation | Pending |
| Data owner | Retention decision and verified retirement evidence | Pending |

Retain redacted references and protect original plans, state and secrets separately. A passing local test does not satisfy a mandatory live control.
