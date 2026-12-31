# Chapter 071 — Pulumi Foundations Acceptance

**Status: NOT ACCEPTED.** Local validation passed. Production evidence and independent review remain pending.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Pulumi architecture, engine and providers | 20 | Pending | Pending |
| Stacks, state, configuration and secrets | 20 | Pending | Pending |
| Executable local program and resource graph | 15 | Local create, no-op, drift probe and destroy passed | Pending |
| Governance, preview and CI/CD controls | 15 | Pending | Pending |
| Automated tests and negative fixtures | 15 | 55 tests passed | Pending |
| SRE/DBRE incidents, runbooks and DR | 15 | Pending | Pending |

Pass >=85/100 with zero critical findings. Attach offline tests, Pulumi CLI preview/up/destroy evidence, state recovery rehearsal, DBRE restore proof and approvals.

Reproduce with `bash run-preflight.sh --native` after the chapter setup. Tested on Linux x86-64 with Python 3.12, Pulumi CLI and SDK 3.283.0 and command SDK and plugin 1.3.0. Refresh preview missed a deliberately deleted marker. The separate filesystem probe caught it. No production score awarded.
