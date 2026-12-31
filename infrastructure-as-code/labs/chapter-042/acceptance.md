# Chapter 042 — Azure network acceptance evidence

**Status: NOT ACCEPTED.** Offline tests cover local contracts and simulated network inputs. The test environment blocked the AzureRM provider socket. Provider validation, live routing, DNS, service access and incident drills remain pending.

| Gate | Points | Evidence / CI run | Reviewer | Status |
|---|---:|---|---|---|
| IPAM, VNet and subnet architecture | 20 | Pending | Pending | Pending |
| NSG, UDR and egress controls | 20 | Pending | Pending | Pending |
| Private Link, DNS and PaaS access | 20 | Pending | Pending | Pending |
| Terraform tests and policy gates | 15 | Pending | Pending | Pending |
| Network observability and incident drills | 15 | Pending | Pending | Pending |
| SRE/DBRE approval and change evidence | 10 | Pending | Pending | Pending |

**Pass:** >=85/100, zero critical failures. Require IPAM review, sanitized plan, effective NSG/routes, private DNS/TLS/DB probes, CI logs, approvals and recovery evidence.
