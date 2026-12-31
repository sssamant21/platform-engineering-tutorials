# Chapter 108 — Operational acceptance

All live checks are pending. Use disposable tenants and synthetic data. Record the principal, target, UTC time, policy revision, expected result, observed result and redacted audit reference for each case.

| Owner | Required evidence |
|---|---|
| Cloud team | Same-tenant state read succeeds. Cross-tenant state read and key use are denied. Check inherited permissions. |
| Security | Independent approvals match the exact plan and expire correctly. A revoked emergency session loses effective access within the agreed window. |
| Platform | Demonstrate the named ConfigMap read, denied list and denied cross-namespace read. Verify admission and quota rejection. |
| Network | Prove the test service is healthy from an allowed client and unreachable from the isolated tenant. Confirm policy enforcement in network logs. |
| DBRE | Test allowed and denied data access with actual workload roles and synthetic rows. Verify backup access separately. |
| Audit | Correlate each request with the decision and enforcement logs. Verify retention and restricted evidence access. |

Keep promotion blocked for missing evidence or unexpected results. Remove test resources after review and confirm cleanup. Record the independent reviewer and decision.
