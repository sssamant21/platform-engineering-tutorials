# Chapter 082 — Policy as Code SRE/DBRE runbooks

1. **OPA unavailable** — freeze privileged promotion, verify bundle and service health, do not fail open. Verify a healthy decision endpoint and retain a denial receipt.
2. **Rego regression** — isolate changed rule, replay deny cases, restore signed known-good bundle. Compare the restored decision matrix with the approved baseline.
3. **Sentinel bypass** — inspect policy-set attachment, advisory/soft/hard mandatory and overrides. Record the workspace, evaluation mode and effective override permissions.
4. **Bundle tampering** — quarantine the bundle, verify trust roots and investigate signer compromise before key rotation. Confirm the approved revision is active on each evaluator.
5. **Sensitive plan exposure** — restrict artifacts, revoke access, rotate secrets, audit state. Inventory downloads and review log retention before closing exposure.
6. **CloudFormation** — block destructive change sets, inspect stack policies and recovery. Reconcile retained physical resources against stack events.
7. **Azure Policy** — validate scope, exemption owner, expiration and RBAC. Verify the assignment applies after revocation or expiry.
8. **Pulumi** — pin policy pack, verify stack target and partial update recovery. Compare provider state with the stack before retrying an interrupted update.
9. **Kubernetes admission** — verify failurePolicy, webhook availability, Gatekeeper/Kyverno enforcement. Replay an allowed request and a denied request against matching resources.
10. **GitOps drift** — verify controller owner and PR-based change authority. Confirm one writer per field and verify the observed revision.
11. **DBRE** — stop destructive changes. Verify PITR, backup, restore, lag/quorum, RPO/RTO. Reconcile restored records and measure both recovery objectives.
12. **Emergency override** — independent approval, narrow scope, expiry, compensating controls, audit. Review every use and confirm access ends at expiry.
