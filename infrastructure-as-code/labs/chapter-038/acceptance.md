# Chapter 038 — Security acceptance evidence

**Status: NOT ACCEPTED.** Chapter publication and authored tests do not establish executed security controls.

| Gate | Points | Evidence / CI run | Reviewer | Result |
|---|---:|---|---|---|
| IAM trust, permissions and boundaries | 25 | Pending | Pending | Pending |
| OIDC/STS identity and state isolation | 15 | Pending | Pending | Pending |
| KMS policies, grants and recovery | 20 | Pending | Pending | Pending |
| Secrets lifecycle and state hygiene | 15 | Pending | Pending | Pending |
| Automated policy and negative tests | 15 | Pending | Pending | Pending |
| SRE/DBRE incident and audit evidence | 10 | Pending | Pending | Pending |

**Pass:** >=85/100 and zero critical failures. Attach sanitized plan summary, IAM Access Analyzer review, KMS decrypt/backup restore test, rotation integration run, CloudTrail checks, CI run IDs, change ticket and approvals. Fixture attestations are not live evidence.

## Evidence boundaries

Link restricted records by ID. Record the caller role, account, region, reviewed trust subject, backend identity, revision and approved plan identifier. Include negative authorization results, the recovery role, observed restore duration and consumer authentication after rotation. Exclude tokens, plaintext, raw plans, state and secret values. Keep unexecuted checks pending regardless of the numerical score.
