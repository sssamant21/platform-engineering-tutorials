# Chapter 056 — OpenTofu Migration Acceptance

**Status: NOT ACCEPTED.** Local declared-evidence tests do not establish real backend or state compatibility.

| Gate | Points | Evidence | Reviewer | Status |
|---|---:|---|---|---|
| Architecture and compatibility inventory | 20 | Pending | Pending | Pending |
| State safety, locks, backup and rollback | 25 | Pending | Pending | Pending |
| Terraform/OpenTofu parity and migration | 15 | Pending | Pending | Pending |
| Security, identity, policy and CI | 15 | Pending | Pending | Pending |
| SRE/DBRE incidents and recovery | 15 | Pending | Pending | Pending |
| Governance, FinOps and change | 10 | Pending | Pending | Pending |

**Pass:** >=85/100 and zero critical failures. Require actual isolated state restore, exclusive lock verification, native-plan inspection, cloud/database validation and approvals.

## Evidence for each root

Record the revision, source and target versions, resolved provider addresses, module pins, workspace, backend object version, lineage, serial and approved runner identities. Use restricted references for evidence. Do not attach raw state or plans.

| Check | Required observation | Result |
|---|---|---|
| Writer exclusion | Other jobs drained and competing writes prevented throughout review | Pending |
| Baseline and candidate | Same inventory, IDs and outputs with no unexplained changes | Pending |
| Recovery | Independently decrypted and verified backup, documented recovery time and data gap against targets | Pending |
| First candidate write | Approved changes only, stable lineage, reviewed serial and clean follow-up plan | Pending |
| Downstream clients | State consumers, application probes and database checks pass | Pending |

Missing mandatory evidence blocks approval regardless of score. Local fixtures cannot close these rows.
