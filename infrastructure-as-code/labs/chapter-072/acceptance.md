# Chapter 072 — Pulumi Resource Models Acceptance

**Status: NOT ACCEPTED.** Local validation passed. Cloud tests and independent sign-off remain pending.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Resource architecture | 20 | Pending | Pending |
| Input/Output graph and options | 20 | Local checkpoint and deletion preview verified | Pending |
| Mocked component tests | 15 | 7 SDK tests passed | Pending |
| Provider isolation and secrets | 15 | Pending | Pending |
| Policy tests and negative cases | 15 | 54 tests passed | Pending |
| SRE/DBRE incident recovery | 15 | Pending | Pending |

Pass >=85/100 with zero critical findings. Require offline test output, authorized native Pulumi preview, backup/restore and sign-off.

Reproduce with the Chapter 072 Linux x86-64 setup and `bash run-preflight.sh --native`. Tested Python 3.12, Pulumi CLI and SDK 3.283.0 and Command 1.3.0. The local provider simulates service health with fixed text. Production scoring requires separate evidence.
