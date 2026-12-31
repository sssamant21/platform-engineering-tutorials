# Chapter 074 — Pulumi Automation API and Enterprise Delivery Acceptance

**Status: NOT ACCEPTED.** Local checks passed. Hosted CI and production evidence pending.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Automation API and architecture | 20 | Local preview URNs and empty checkpoint verified | Pending |
| CI/CD, identity and supply chain | 20 | Pending | Pending |
| Policy as code and approval | 20 | Mandatory local policy denial and acceptance passed. External approval pending | Pending |
| Executable offline pipeline and tests | 15 | 54 governance and 15 simulator tests passed | Pending |
| SRE/DBRE incidents and recovery | 15 | Pending | Pending |
| Audit, observability and handover | 10 | Pending | Pending |

Pass >=85/100 with zero critical findings. Require test logs, CI evidence, native Pulumi preview, DBRE restore drill and sign-off.

Run `bash run-native.sh` on Linux x86-64 with Python 3.12. The rehearsal uses Pulumi CLI and SDK 3.283.0 and pulumi-policy 1.22.0. Only synthetic components are previewed. No production score is awarded.
