# Orders architecture readiness record

**Pending live verification.** Create one record per service and target. Capture tenant, owner, cloud, region, environment, release and plan digests, policy version, state lineage, service tier, UTC window and incident ID. Record the agreed SLO, RPO, RTO and throughput limit before testing.

| Owner | Proof required | Status |
|---|---|---|
| Architecture | Approved ADR, dependency map, failure domains and recovery access path | Pending |
| Cloud team | Effective permissions and organization controls for each in-scope cloud | Pending |
| Security | Allowed and denied boundary tests for state, keys, secrets and workloads | Pending |
| Identity team | Scoped federation, denied wrong audience and expired session | Pending |
| Platform | Contention test and isolated state recovery with serial and resource identity checks | Pending |
| Release owner | Provenance, policy outage denial, approved artifact and substitution rejection | Pending |
| GitOps owner | Reconciliation timing, controlled correction and one authoritative writer | Pending |
| SRE | Eligible and good event counts, coverage, budget and before/after service probes | Pending |
| Incident commander | Recovery timeline, rollback, client recovery and sustainable capacity under loss | Pending |
| DBRE | Backup chain, transaction consistency, prior-writer denial and measured recovery objectives | Pending |

For each row record expected and actual results, restricted evidence location, reviewer and UTC timestamp. Annotate the approved basis for any database exclusion. Record cost under failover, audit continuity and cleanup of disposable resources.

Preserve original failures. Track corrective actions by owner and deadline. Block promotion while required evidence is missing or a critical exception remains open. Obtain independent Security, SRE and applicable DBRE decisions on the exact release after retesting.
