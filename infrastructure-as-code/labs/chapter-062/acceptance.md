# Chapter 062 — Ansible Roles and Playbooks Acceptance

**Status: NOT ACCEPTED.** Authored tests and playbook require execution evidence.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Role architecture and contracts | 20 | Pending | Pending |
| Inventory, variables and precedence | 15 | Pending | Pending |
| Templates, handlers and idempotence | 20 | Pending | Pending |
| Security, secrets and scope | 15 | Pending | Pending |
| Automated tests and negative cases | 15 | Pending | Pending |
| SRE/DBRE incidents and runbooks | 15 | Pending | Pending |

Pass >=85/100 and zero critical findings. Provide first/second run output, inventory proof, drift recovery, policy test logs and DBRE review.

## Reproduction and review

Attach the output of `bash run-preflight.sh` and the walkthrough from Lab B. Require a fresh apply with two changes, a repeat with zero, checksum recovery after drift and rejection of an unknown setting, incorrect service name and unintended port. Require a failed exit, zero changes, both error-handling markers, no update handler and an unchanged destination checksum in all three cases. Record the effective ports 18060, 18062, 18064 and 18065 with their sources.

Verify that only the reviewed local canary alias passes with all four declarations. Reject a single peer, both aliases, redirected identity and privilege escalation. Keep the simulated canary separate from live evidence. Remote transport, real approvals, database health, restore testing and operational sign-off require independent records.
