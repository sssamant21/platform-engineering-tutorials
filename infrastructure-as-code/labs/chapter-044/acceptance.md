# Chapter 044 — Azure compute and AKS acceptance

**Status: NOT ACCEPTED.** Local tests cover synthetic inputs and offline Terraform. The host blocked the provider socket. AzureRM schema validation, live workloads, disruption tests and data recovery remain pending.

| Gate | Points | Evidence | Reviewer | Status |
|---|---:|---|---|---|
| VM/VMSS/AKS architecture and capacity | 20 | Pending | Pending | Pending |
| Identity, ACR, secrets and network security | 20 | Pending | Pending | Pending |
| High availability, autoscaling and upgrades | 20 | Pending | Pending | Pending |
| Terraform and Python tests | 15 | Pending | Pending | Pending |
| SRE/DBRE incidents and recovery | 15 | Pending | Pending | Pending |
| Monitoring, costs, approvals and audit | 10 | Pending | Pending | Pending |

**Pass:** >=85/100 and zero critical failures. Attach CI test output, reviewed plan, Azure quota/identity evidence, workload and DB probes, failover drills, rollback proof and DBRE sign-off.
