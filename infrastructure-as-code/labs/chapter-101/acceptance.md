# Chapter 101 — Recovery evidence record

The SQLite drill exercises an actual local restore. The incident clock, readiness checks outside SQLite, reviewer names, immutability, regional separation and score are illustrative. **Production acceptance is pending.**

| Evidence to retain | Owner | Live status |
|---|---|---|
| Agreed customer impact, tier, scope and objectives | Business owner | Pending |
| Protected recovery copy, independent key and emergency access | Security | Pending |
| Backend bootstrap, state lineage, inventory and approved plan | IaC owner | Pending |
| Restore target, logs, lost commits, integrity and quorum | DBRE | Pending |
| Former writer fenced and failback reconciliation verified | Incident commander | Pending |
| Authentication, routing, customer transaction, latency and errors under load | SRE | Pending |
| UTC timeline and calculated intervals reviewed against approved targets | SRE and DBRE | Pending |
| Signed decision, residual loss and retest date | Independent reviewers | Pending |

For each row record the drill ID, environment, evidence location, result, timestamp and reviewer. Never store raw secrets or state here. Any failed mandatory check prevents approval regardless of score.
