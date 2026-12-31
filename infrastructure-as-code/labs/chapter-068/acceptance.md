# Chapter 068 — Azure Bicep Foundations Acceptance

**Independent review pending.** Record local and Azure service evidence separately.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| ARM/Bicep architecture and language | 20 | Pending | Pending |
| Modules, scopes and dependencies | 20 | Pending | Pending |
| What-if, lifecycle and rollback | 15 | Pending | Pending |
| RBAC, secrets, Azure Policy | 15 | Pending | Pending |
| Automated tests and negative cases | 15 | Pending | Pending |
| SRE/DBRE incidents and runbooks | 15 | Pending | Pending |

Pass >=85/100, zero critical findings. Provide offline test logs, native Bicep build, Azure what-if, approved RBAC, database restore proof and signatures.

## Evidence checklist

- Record the Bicep CLI version, lint results, native template and parameter builds, local policy results and compiled ARM comparison. A policy-only run cannot satisfy the compiler requirement.
- Record the comment regression test, network and authentication settings, retention period, dependency graph and mock CLI denials.
- Attach separate Azure evidence for the actual tenant and identity, resource group, naming availability, what-if coverage, permissions, policy, private connectivity, restore and service health. No local success grants deployment approval.
