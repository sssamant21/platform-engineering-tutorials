# Chapter 104 — Recovery drill evidence

**Production acceptance pending.** Retain the exercise revision, incident ID, UTC window, actual target identifiers, approvals and redacted evidence locations. Use separate records for a failed run and its retest.

| Owner | Live evidence required | Status |
|---|---|---|
| Service owner and security | Authorized revision, target inventory, dedicated identity and bounded duration | Pending |
| SRE | Independent observer, tested emergency stop, controller expiry and telemetry coverage | Pending |
| Platform | Backend isolation, approved plans, cluster scope and absence of residual fault objects | Pending |
| DBRE | Restorable backup, quorum, fencing, consistent markers and transaction reconciliation | Pending |
| Incident commander | Timed detection, containment, validated service restoration and recovery objectives | Pending |
| Independent reviewers | Score, closure decision, remediation owner, deadline and approved retest | Pending |

A missing signal during the fault requires containment and investigation. Record the first failed control even if subsequent measurements improve. Never count a synthetic review as authenticated approval.
