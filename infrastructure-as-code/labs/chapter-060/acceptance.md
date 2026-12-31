# Chapter 060 — Part 12 Final Capstone Assessment

**Status: NOT ACCEPTED.** Live validation and independent scoring are pending.

| Domain | Max | Evidence | Reviewer | Status |
|---|---:|---|---|---|
| Migration architecture and compatibility | 20 | Pending | Pending | Pending |
| State isolation, locking, backup and restore | 20 | Pending | Pending | Pending |
| Terragrunt DAG, outputs, concurrency and failures | 15 | Pending | Pending | Pending |
| Secure CI/CD, native-plan policy and approvals | 15 | Pending | Pending | Pending |
| SRE/DBRE incidents, SLO and DR | 20 | Pending | Pending | Pending |
| Governance, FinOps and handover | 10 | Pending | Pending | Pending |

**Pass:** >=85/100 with zero critical findings. Critical: concurrent writers, wrong backend, unapproved stateful replacement, secrets exposure, prod mocks, missing tested restore or DBRE approval. Provide restricted references to live plan reviews, state lock and isolated restore evidence, game-day logs, measured RPO/RTO and reviewer signatures.

## Evidence and scoring

For each domain record the awarded points up to the listed maximum, a reviewer, observation time, target, tested revision and a restricted evidence reference. Leave unverified rows pending. Record the total only after review of every row. Missing mandatory live proof blocks approval regardless of points.

| Evidence level | Required result | Status |
|---|---|---|
| Local rehearsal | Five matching contract IDs after the write, rejected replacements and mixed moves, expired or stale approvals denied, environment isolation and isolated state recovery | Pending |
| Remote environment | Approved provider sources and versions, key access, writer exclusion, restore and audit trail | Pending |
| CI and GitOps | Trusted revision, scoped identity, protected approval record and ownership reconciliation | Pending |
| Database recovery | Verified transaction marker, continuous recovery logs, fenced writer, integrity and client probes | Pending |
| Reliability | Actual SLO window, error budget, burn alerts, data gap and elapsed service outage against approved targets | Pending |

Record synthetic measurements separately. They earn no live recovery credit. Never place raw plans, state or secrets in this form.

## Rehearsal decision log

Record the producer revision, consumer plan digest, state generation, decision, reviewer and UTC time for each step. Keep this log separate from live scoring.

| Observation | Expected decision | Evidence to attach |
|---|---|---|
| Network publishes v2 after review of v1 | Stop and replan | Changed upstream snapshot and unchanged database plan digest |
| Staging selects dev outputs | Stop and repair mapping | Rejected plan and clean follow-up plans |
| Recovery reaches both time limits exactly | Synthetic thresholds met | 900 s gap and 3,600 s outage |
| Client verification absent | Evidence incomplete | Exit 2 and missing check |
