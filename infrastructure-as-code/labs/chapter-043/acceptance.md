# Chapter 043 — Azure security acceptance evidence

**Status: NOT ACCEPTED.** Local Terraform and Python checks use synthetic contracts and mocked CLI calls. The host blocked the provider socket. AzureRM schema validation, live RBAC, private networking, rotation and recovery drills remain pending.

| Gate | Points | Evidence / CI run | Reviewer | Status |
|---|---:|---|---|---|
| Entra identity and OIDC trust | 20 | Pending | Pending | Pending |
| RBAC least privilege and Azure Policy | 20 | Pending | Pending | Pending |
| Key Vault security, keys and secrets | 20 | Pending | Pending | Pending |
| Terraform and Python tests | 15 | Pending | Pending | Pending |
| Rotation, CMK recovery and DBRE drills | 15 | Pending | Pending | Pending |
| Monitoring, audit and approvals | 10 | Pending | Pending | Pending |

**Pass:** >=85/100 with zero critical failures. Attach sanitized CI and plan logs, exact OIDC trust, role assignment audit, Key Vault diagnostics, rotation and CMK recovery evidence, change approval and DBRE sign-off.
