# Chapter 061 — Ansible Foundations Acceptance

**Status: NOT ACCEPTED.** Authored tests and playbook require execution evidence.

| Domain | Max | Evidence | Reviewer | Status |
|---|---:|---|---|---|
| Architecture, inventory and scoping | 20 | Pending | Pending | Pending |
| Playbooks, modules, variables and templates | 20 | Pending | Pending | Pending |
| Idempotence, check mode and drift | 20 | Pending | Pending | Pending |
| Security, secrets and privileges | 15 | Pending | Pending | Pending |
| Automated tests and negative cases | 10 | Pending | Pending | Pending |
| SRE/DBRE scenarios and runbooks | 15 | Pending | Pending | Pending |

**Pass:** >=85/100 and zero critical findings. Need inventory proof, first/second run changed counts, drift repair, policy tests, rollback simulation and sign-off.

## Record local and operational evidence separately

| Local result | Required observation | Evidence |
|---|---|---|
| Scope | Only localhost, local connection, expected Python and selected host count | Pending |
| First run | Two changes, one handler marker, modes 0750 and 0640 | Pending |
| Repeat | Zero changes, matching checksum, no handler marker | Pending |
| Drift and rollback | Preview preserves bytes, repair restores checksum, port rollback converges | Pending |
| Permission drift | Preview preserves restrictive modes, repair restores 0750 and 0640 with unchanged bytes, repeat changes nothing | Pending |
| Canary | Peer alone, both aliases, redirected host and escalation override rejected. Only the reviewed local alias passes with all four declarations | Pending |
| Rejections | Invalid inventory, input types, linked paths and missing canary declarations rejected | Pending |

Record the revision, Python and ansible-core versions, date, reviewer and sanitized output. Keep live access, service restart, backup recovery and multi-host rollout pending until independently demonstrated. Do not include credentials or sensitive diffs.
