# Chapter 075 — Part 15 Pulumi Final Capstone Acceptance

**Status: NOT ACCEPTED.** Local validation passed. Cloud and operational sign-off pending.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Multi-cloud architecture and providers | 15 | Pending | Pending |
| State, secrets and recovery | 15 | Pending | Pending |
| Automation API, CI/CD, workload identity | 15 | Pending | Pending |
| Governance, previews and approvals | 15 | Three local policy denials and three matching previews passed. Live approvals pending | Pending |
| Automated tests and negative scenarios | 15 | 63 governance, 17 rollout and 6 mock tests passed | Pending |
| DBRE recovery, RPO/RTO and SLO | 15 | Timeline and threshold simulations only | Pending |
| Runbooks, audit, FinOps and handover | 10 | Pending | Pending |

Pass >=85/100 with zero critical findings. Attach offline test logs, native previews, cloud identity checks, DBRE restore drill, SLO game day and signed acceptance.

Run `bash run-native.sh` on Linux x86-64 with Python 3.12. The local test uses CLI and SDK 3.283.0 with pulumi-policy 1.22.0. The native previews model target selection only. No cloud identity, deployed workload, real failover, backup restore or production score was verified.
