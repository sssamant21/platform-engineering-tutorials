# Chapter 057 — OpenTofu State/Provider/Module Acceptance

**Status: NOT ACCEPTED.** Authored tests do not establish live backend, provider or module compatibility.

| Domain | Max | Evidence | Reviewer | Status |
|---|---:|---|---|---|
| State architecture, isolation and locking | 25 | Pending | Pending | Pending |
| Provider compatibility and supply chain | 20 | Pending | Pending | Pending |
| Module contracts, refactors and versioning | 15 | Pending | Pending | Pending |
| Terraform/OpenTofu parity and automated policy | 15 | Pending | Pending | Pending |
| SRE/DBRE incidents and state restore | 15 | Pending | Pending | Pending |
| Security, governance, runbooks and FinOps | 10 | Pending | Pending | Pending |

**Pass:** >=85/100 and zero critical findings. Attach native plan evidence, encrypted isolated restore, state lock verification, provider/module review, DBRE and Security approval.

## Evidence boundaries

Record the commit, platform, CLI pair, execution time, reviewer and restricted evidence reference for each result. Keep separate results for the following checks.

| Check | Required evidence | Status |
|---|---|---|
| Local contracts and refactor | Negative cases, lock denial, native no-change plans, stable moved ID and restore | Pending |
| Package installation | Approved archives, verified provenance, resolved sources and lock selections | Pending |
| Provider runtime | Both schemas, preserved ID and denied replacement | Pending |
| Remote backend | Writer exclusion across jobs, encrypted restore and reconciled real IDs | Pending |
| DBRE recovery | Database health, PITR drill, measured recovery gap and service restoration time | Pending |

Installation alone cannot close the runtime check. Missing mandatory operational evidence blocks acceptance.
