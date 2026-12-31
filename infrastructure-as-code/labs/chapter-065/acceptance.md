# Chapter 065 — Ansible Part 13 Final Capstone Assessment

**Pending independent review.** Record local evidence and live service evidence separately.

| Domain | Max | Evidence | Reviewer | Status |
|---|---:|---|---|---|
| Architecture, roles, inventory and ownership | 15 | Pending | Pending | Pending |
| Security, Vault, supply chain and least privilege | 20 | Pending | Pending | Pending |
| Rolling execution, errors and idempotence | 20 | Pending | Pending | Pending |
| Policy automation and negative fixtures | 15 | Pending | Pending | Pending |
| Backup/restore, DR and RPO/RTO | 15 | Pending | Pending | Pending |
| SRE/DBRE incidents and handover | 15 | Pending | Pending | Pending |

Pass with at least 85 points with zero critical findings. Critical failures include wrong production targets, leaked secret, uncontrolled restart, lost quorum, masked canary failure, missing verified restore or approval. Attach live playbook/test logs, checksum restore proof, real DBRE DR evidence and signatures.

## Evidence checklist

- Attach the engine version, inventory identities, approved change reference and redacted test output.
- Require initial change counts of two and one, followed by zero on both aliases. Record selective drift repair and the failed first batch with an unchanged second alias.
- Attach both configuration digests and the negative restore tests. Identify the temporary local scope explicitly.
- For service acceptance, attach independent backup retrieval, point-in-time recovery, data reconciliation, traffic readiness, measured downtime and data loss, plus the reviewer's decision. A local checksum match cannot satisfy these criteria.
