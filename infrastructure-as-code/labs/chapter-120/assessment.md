# Final SRE/DBRE assessor worksheet

**Initial disposition — pending independent review.** Keep promotion blocked while evidence is missing. Make one copy per candidate and release. Store the completed record in a restricted system.

Record candidate, independent assessor, assessment ID, service owner, tenant, cloud targets, environment, release digest, state lineage, policy revision, authorized window, cost limit and stop operator. Document the approved service indicators, recovery targets, abort criteria and cleanup owner before testing.

## Practical marks

Each item below is worth five points. Award 0 for absent or incorrect work, 1–2 for partial work requiring intervention, 3–4 for a correct demonstration with minor gaps in explanation, and 5 for a reproducible demonstration with independent evidence and a clear explanation. Record the reasons for deductions. A mandatory safety failure blocks acceptance regardless of marks.

| Phase | Five-point items | Mark |
|---|---|---|
| Design | Architecture decisions, dependencies, tenancy, threat model | __ / 20 |
| Build | Identity, state, policy, plan provenance, GitOps, telemetry | __ / 30 |
| Operate | SLOs, alert response, capacity, cost reconciliation | __ / 20 |
| Recover | Fault containment, workload rollback, state restore, database recovery | __ / 20 |
| Audit | Evidence provenance and completeness, findings and reviewer decisions | __ / 10 |
| Total | Record independently of domain score | __ / 100 |

Require 90/100 practical points and all ten domain passes. A high practical score cannot offset an unresolved mandatory failure. Verify all four reports against the same release before signing.

## Domain evidence

Record 10 for a verified pass and 0 otherwise. Preserve failed attempts and link retests. Supply a protected evidence reference, digest, observation window, reviewer and UTC decision time per row.

| Domain | Required proof | Status |
|---|---|---|
| Architecture | ADR, ownership and dependency map | Pending |
| Identity and isolation | Positive access control and denied cross-tenant request | Pending |
| State and drift | Lock owner, isolated restore and resource comparison | Pending |
| Delivery and GitOps | Approved revision and verified application transactions | Pending |
| Policy and supply chain | Denied unsafe change and verified artifact provenance | Pending |
| Observability and SLOs | Reconciled counts, error budget and alert receipt | Pending |
| Incident and rollback | Timeline, abort control and service restoration | Pending |
| Disaster recovery | Observed recovery duration and data gap against preapproved limits | Pending |
| Cost and capacity | Reconciled invoice and surviving throughput under load | Pending |
| DBRE integrity | Transaction markers, consistency checks and writer authority | Pending |

## Review and closure

- Attach one scoped report per Chapter 116–119. Record collection time, collector, validation result and digest of each original. On replacement, retain the original and collect fresh reviews even when the evidence ID stays the same.
- Record open critical and uncovered high findings, owners, risk decisions, due dates, exception expiry and retest IDs.
- Capture independent Security, SRE and DBRE identities, scope, packet digest, approval time, expiry and revocation status.
- Record the domain score, phase score, remaining blockers and final assessor decision. Reopen review when evidence changes.
- Confirm cleanup, residual charges, revocation of temporary access and evidence retention.

| Milestone | Status | Evidence reference |
|---|---|---|
| Material reviewed | Pending | |
| Offline tests executed | Pending | |
| Native staging exercises completed | Pending | |
| Independent assessment issued | Pending | |

Production authorization requires its own change record.
