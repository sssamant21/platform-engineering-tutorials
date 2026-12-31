# Chapter 105 — Operational acceptance record

**Live acceptance pending.** Use one record per actual run. Record the service, change revision, exercise ID, source and target, incident commander, approved objectives, UTC clock source and evidence location. Retain earlier failed records when retesting.

| Control | Evidence owner | Required proof | Live status |
|---|---|---|---|
| Scope and safety | Change owner | Exact targets, approvals, independent monitoring, stop and recovery actions | Pending |
| Data protection | Security | Retention, key access, isolated copy and verified restore identity | Pending |
| IaC | Platform | Backend bootstrap, state lineage, plan review and reconciliation ownership | Pending |
| Kubernetes | Platform | Controller, storage, networking, identity and application validation | Pending |
| Payment recovery | DBRE | Point, WAL continuity, acknowledged IDs, amount reconciliation and outbox coverage | Pending |
| Event delivery | Service owner | Partition offsets, replay ledger, external effect checks and exceptions | Pending |
| Failover | DBRE and SRE | Independent fence, quorum and rejected stale writes | Pending |
| Service objectives | SRE | UTC impact and restoration, latency, errors, data gap and recovery duration | Pending |
| Return | Incident commander | Rollback proof, reconciliation, separate return approval and restored redundancy | Pending |
| Closure | Independent reviewers | Signed record, cleanup verification, residual risks, remediation owner and deadline | Pending |

Any missing mandatory evidence blocks approval. A fixture digest cannot prove signer identity. Store signed originals in the restricted evidence system.
