# Chapter 039 — Compute/EKS acceptance evidence

**Status — Production acceptance pending.** Terraform 1.12.2 on Linux passed offline preflight, local apply, an unchanged second plan and cleanup. 79 Python tests passed. The STS checks used a mock. Live AWS testing and sign-off remain pending.

| Gate | Points | Evidence / CI run | Reviewer | Status |
|---|---:|---|---|---|
| EC2/ASG lifecycle and security | 20 | Pending | Pending | Pending |
| ALB/TLS and health checks | 15 | Pending | Pending | Pending |
| EKS cluster/node architecture | 20 | Pending | Pending | Pending |
| Workload IAM, encryption, state isolation | 15 | Pending | Pending | Pending |
| Positive/negative tests and plan gates | 15 | Pending | Pending | Pending |
| SRE/DBRE runbooks, SLO and DR evidence | 15 | Pending | Pending | Pending |

**Pass:** >=85/100 and no critical failures. Require sanitized plan, identity, CI logs, runtime target/node health, IAM review, canary/SLO, backup restore and approval records.
