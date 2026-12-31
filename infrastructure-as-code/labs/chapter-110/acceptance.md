# Live platform acceptance record

**Current status — PENDING.** Complete one record per target. Use sanitized references to protected evidence. Never attach raw state, credentials or saved plan contents.

Record service, tenant, environment, cloud boundary, release ID, request ID, owner, UTC interval, plan digest, policy revision, approved cost change and database classification. Record each observed result, evidence reference, reviewer identity and review time.

| Owner | Required result | Status |
|---|---|---|
| Platform | Versioned catalog request, approved cost and protected plan match the exact deployed release | Pending |
| Security | Same-tenant access works, all directed cross-tenant state and secret tests denied, key access isolated | Pending |
| Security | Wrong identity, stale plan and policy outage block privileged work and emit audit records | Pending |
| Platform | Isolated restore matches state lineage and resources, concurrent writes blocked | Pending |
| SRE | Representative SLO window complete, routine change budget available, alert routed and recovered | Pending |
| SRE | Worker loss preserves recovery capacity and rollback or forward repair restores application probes | Pending |
| DBRE | If applicable, isolated PITR, integrity, writer fencing and measured RPO/RTO meet approved targets | Pending |
| FinOps | Cost allocation reconciled, temporary resources removed and residual charges reviewed | Pending |
| Change authority | Independent Security and SRE reviews plus DBRE for managed databases, all bound to this release | Pending |

Document any database exclusion with an independently approved catalog record. Block release on any missing applicable proof. Record outstanding actions, owners and deadlines. Require a fresh review after material changes. Preserve audit evidence under the approved retention schedule.
