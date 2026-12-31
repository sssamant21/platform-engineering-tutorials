# Chapter 077 — Terraform/OpenTofu CI/CD runbooks

1. **Provenance** — Verify protected branch, commit, provider lockfile, runner digest and reviews.
2. **Identity** — Verify OIDC audience/subject, account/subscription/project and token expiry.
3. **Backend** — Preserve encrypted checkpoint and identify active lock owner and do not force-unlock blindly.
4. **Plan** — Inspect detailed exit code, saved plan, JSON, resource replacement and digest binding.
5. **Approvals** — Require independent SRE, security and DBRE approval for stateful changes.
6. **DBRE** — Verify PITR, backup checksums, replica quorum, restore drill, RPO and RTO.
7. **Partial apply** — Freeze later stages and capture logs and resource reality before recovery.
8. **GitOps** — Reconcile controller ownership and avoid conflicting Kubernetes writers.
9. **Canary** — Stop promotion on error-budget burn, lag or latency regression.
10. **Handover** — Archive change ticket, signed plan, approvals, metrics and recovery evidence.

## Stale proposal during a release

Invalidate the old approval. Establish which operation advanced the state, verify that it completed and confirm the current workspace and backend. Compare live resources with the recorded outcome. Generate a new saved plan and collect fresh approvals. Do not retry an obsolete binary or bypass a lock.

## Local lab failures

For checksum mismatches, stop and verify the distribution and reviewed source. For unexpected lock behavior, confirm Linux file locking on the temporary filesystem. The local exercise does not validate any remote lock service. Keep plans, JSON exports and state out of shared logs.
