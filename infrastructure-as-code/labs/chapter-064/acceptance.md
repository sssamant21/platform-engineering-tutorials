# Chapter 064 — Ansible Enterprise Security Acceptance

**Status: NOT ACCEPTED.** Authored policy tests and playbook require execution evidence.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Identity, RBAC, privilege and secrets | 20 | Pending | Pending |
| Vault lifecycle and disclosure prevention | 15 | Pending | Pending |
| Dynamic inventory trust, scope and tenancy | 20 | Pending | Pending |
| Supply chain, CI/CD and governance | 15 | Pending | Pending |
| Automated tests and negative scenarios | 15 | Pending | Pending |
| SRE/DBRE incidents, runbooks and recovery | 15 | Pending | Pending |

Pass >=85/100 and zero critical findings. Attach inventory proof, test output, credential rotation drill, backup verification and reviewer signatures.

## Required evidence

Run `bash run-preflight.sh` in the reviewed disposable checkout. Retain redacted versions, target names, snapshot digest, per-host change counts and denial results. Require an unchanged second apply and a cross-tenant rejection before the first write. Retain only pass/fail evidence for the Vault round trip, strict label check, rekey and rejection of the previous password.

Keep live discovery, runner trust, external secret rotation, independent approvals, database recovery and reviewer signatures pending until separately demonstrated.
