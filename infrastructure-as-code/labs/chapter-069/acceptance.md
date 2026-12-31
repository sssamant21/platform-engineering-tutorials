# Chapter 069 — Bicep Advanced Modules and Deployment Stacks Acceptance

**Independent review pending.** Separate local results from Azure service evidence.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Advanced Bicep modules, scope and architecture | 20 | Pending | Pending |
| Deployment stacks and deletion safety | 20 | Pending | Pending |
| Multi-subscription governance and RBAC | 15 | Pending | Pending |
| What-if, drift, recovery and operations | 15 | Pending | Pending |
| Automated tests and negative cases | 15 | Pending | Pending |
| SRE/DBRE incidents and runbooks | 15 | Pending | Pending |

Pass >=85/100, zero critical findings. Provide offline test logs, Bicep compilation, Azure what-if, approved subscription matrix, stack deletion review, database restore evidence and signatures.

## Evidence checklist

Record the compiler version, two compiled parameter sets, subscription template scope, nested resource group expression, rejected scope override and all three simulated rollout outcomes. Record policy-only runs separately.

For live review, attach the approved target matrix, independent identity checks, stack inventory and settings, matching preview result, effective deny assignments, deployment history, data-plane checks, restore drill and reviewer decisions. An offline alias or simulated success cannot establish Azure access or authorization.
