# Chapter 100 — Enterprise GitOps Final Assessment, Production Readiness Review and End-to-End Graduation Capstone

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 20:** Final Enterprise GitOps Capstone  
**Chapter:** 100 / 100 — Final Chapter  
**Audience:** Platform Architects, SRE, DBRE, Cloud Engineering, Security, Release Engineering and Incident Command

> **Safety:** All exercises are performed in approved disposable staging environments. Publishing or completing a tutorial does not authorize production changes or certify any real system. Independent evidence, explicit approvals and environment-specific security reviews are mandatory.

## 1. Graduation mission

Defend the design from [Chapter 096](096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md), reproduce the [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) release, demonstrate the controls from [Chapter 098](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md) and present measured recovery evidence from [Chapter 099](099-enterprise-gitops-final-project-failure-simulation-disaster-recovery-production-reliability-validation.md). Treat each chapter’s live acceptance record separately from its tutorial review status.

**Graduation requires independently reviewed evidence of service delivery and recovery.**

## 2. Final system under assessment

| Stage | Evidence the assessor follows | Independent challenge |
|---|---|---|
| Design | Service requirement → owner → approved target | Recalculate surviving capacity after losing a zone |
| Build | Source commit → pipeline → signed OCI digest and SBOM | Substitute a different digest in an offline fixture |
| Delivery | Approved chart commit → Application revision → rendered and running workload | Explain any difference between rendered and admitted fields |
| Release | Stable and candidate identities → client results → traffic decision | Replay a stale observation window |
| Recovery | Backup and ledger → verified fence → replay → one writer → sustained transaction | Present a checkpoint outside the permitted gap |
| Handoff | Findings → corrective actions → retest → board record | Ask the incoming responder to identify the next stop condition |

Keep source, chart and platform bootstrap revisions distinct. Record their relationship in the release ticket. A platform change that pins the Application may be newer than the chart it references.

## 3. Mandatory final gates

| Gate | Pass condition | Automatic failure |
|---|---|---|
| G0 Scope | Explicit approved lab cluster, operator and safety officer | Unknown/production context |
| G1 Governance | Protected Git and authorized approvers | Bypass or missing review |
| G2 Provenance | Verified immutable signed artifact and SBOM | Untrusted artifact |
| G3 Security | AppProject, RBAC, admission, network and secret controls | Critical privilege exposure |
| G4 Delivery | Deterministic pipeline and Helm/Argo CD reconciliation | Unreviewed mutable release |
| G5 SLO | Synthetic transaction and independent alerting | Blind or failed user journey |
| G6 Rollback | Tested compatible recovery to known-good revision | No safe rollback |
| G7 Data | Fresh consistent backup, restore checksum and writer fencing | Split brain/data loss beyond RPO |
| G8 DR | Both recovery objectives met, cutover and failback verified | Missing proof or either target exceeded |
| G9 Handoff | Runbooks, ownership, RCA, audit and residual risk approval | Critical unowned risk |

**Any failed mandatory gate fails the attempt regardless of score.** Missing, stale or conflicting evidence cannot pass. These G0–G9 identifiers are local to this chapter. Record the source chapter and test name alongside each gate.

## 4. Competency map

| Domain | Expected demonstration |
|---|---|
| GitLab | Protected branches, CI rules, runners, approvals and audit |
| Terraform | Pinned providers, plan review, state, drift and rollback |
| Kubernetes | Workloads, probes, PDB, quotas, autoscaling, CNI, CSI and RBAC |
| Helm | Templating, values, lint, versioning and safe rollback |
| OCI | Immutable digests, SBOM, signatures and registry resilience |
| Argo CD | Projects, Applications, sync, drift, multi-cluster security |
| Security | Workload identity, secrets, policy and threat response |
| Observability | Golden signals, SLO, burn rate, tracing, synthetic monitoring |
| Reliability | Fault containment, incident command, backups and DR |
| Operations | Change management, runbooks, cost, capacity and evidence |

## 5. Final exam environment

Start with [Chapter 099](099-enterprise-gitops-final-project-failure-simulation-disaster-recovery-production-reliability-validation.md) Section 6. Have the assessor compare both site inventories, trusted endpoints, namespace UIDs, change window and safety contacts with the ticket. Run the standalone preflight under read-only credentials. Reject shared or production targets. Stop on unknown authority, failed user checks, lost telemetry or unexpected scope. Verify fault removal independently and preserve evidence before cleanup.

[Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) supplies the synthetic-api Deployment and ClusterIP Service in enterprise-gitops-lab. Its /ready and /live probes do not exercise business writes. Require separate staging facilities for authenticated orders, progressive routing, telemetry, PostgreSQL recovery and failback. Reuse prior evidence only when the target, relevant versions, controls and approved validity window still match. Otherwise repeat the affected test under fresh authorization.

### Evidence contract

For every lab record an attempt ID, actor, independent assessor, UTC interval, target, input revision, expected outcome, observed result, containment or rollback decision and restricted evidence link. Classify results as offline, tabletop or live staging. Keep raw logs private and redact credentials, tokens and personal data from submissions. A missing dependency leaves the live test pending. The oral board may proceed for practice.

## 6. Eighteen final assessment labs

The assessor selects a release and follows it through all applicable tests. Record negative results alongside positive controls. Stop a live exercise on a failed prerequisite. A later successful retry receives a new attempt ID.

### Assessment Lab 01 — Architecture defense

**G0, G9.** Trace an order requirement to its architecture decision, owner, failure domain, data classification and test. Remove the busiest zone from the capacity model.

**Pass evidence.** Reproduce the signed design decision and identify a dependency shared across regions.

### Assessment Lab 02 — Repository and ownership audit

**G1.** Trace an actual configuration change through branch protections, ownership rules, merge approvals and audit history. Test a direct push restriction in the isolated project.

**Pass evidence.** Show a denied bypass and approval for the exact merged change. A CODEOWNERS file alone earns no approval credit.

### Assessment Lab 03 — Terraform design and state

**G0, G4.** Compare the CLI version, provider checksums and exact module revisions. Repeat [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) Labs 03–05 in separate validation and remote planning workspaces. Inspect backend identity, state key, locking and drift.

**Pass evidence.** Show an independently reviewed plan without exposing state. The dependency lock file covers providers. Pin modules separately.

### Assessment Lab 04 — GitLab pipeline defense

**G1, G4.** Trace a required test failure and a protected release pipeline. Challenge runner eligibility, manual job permissions, unprotected refs and access to protected variables.

**Pass evidence.** Show failed tests prevent progression and unauthorized jobs cannot acquire deployment credentials.

### Assessment Lab 05 — Software supply-chain proof

**G2.** Verify the approved signer, issuer, builder, source commit and SBOM subject against the release digest. Trace any multi-platform index to the runtime platform manifest.

**Pass evidence.** Demonstrate rejection of a substituted digest and account for the running image.

### Assessment Lab 06 — Helm release validation

**G4.** From a clean checkout of the approved chart commit, repeat [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) lint and render with release capstone-lab, namespace enterprise-gitops-lab and chart defaults. Run its verifier against the approved digest.

**Pass evidence.** Compare the two expected objects with Argo CD output. Include server dry-run results from a separately authorized lab identity and explain admission changes.

### Assessment Lab 07 — Argo CD reconciliation

**G3, G4.** Inspect the live project, application source, pinned revision, destination, sync policy and diff. Challenge an unapproved repository and namespace. Check generated Applications if used.

**Pass evidence.** Show explicit denials plus successful sync and healthy endpoints for the approved release.

### Assessment Lab 08 — RBAC and admission tests

**G3.** Use an authorized auditor to check effective service account permissions including groups. Test Secret reads, workload creation and role binding changes. Separately test an unsafe Pod with an authorized submitter.

**Pass evidence.** Require explicit denials and a permitted control. Authentication errors and missing impersonation rights are inconclusive.

### Assessment Lab 09 — Network and secret boundary

**G3.** Repeat [Chapter 098](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md) client and namespace tests over new connections. Rotate a synthetic provider marker and verify controller refresh, process adoption and denial for an unrelated identity.

**Pass evidence.** Record actual network outcomes and marker versions without revealing secret content.

### Assessment Lab 10 — Capacity and cost review

**G0, G9.** Recalculate peak and one-zone-loss capacity with allocatable resources, quotas, rollout surge and storage placement. Include standby, retention, telemetry and egress costs.

**Pass evidence.** Reconcile measured load results with the approved budget. Explain any gap between theoretical and observed capacity.

### Assessment Lab 11 — SLO and alerting defense

**G5.** Create and read a uniquely identified order. Retry with the same idempotency key. Correlate one durable effect with traces and independent counters. Exercise firing, escalation, resolution and missing telemetry.

**Pass evidence.** Submit client evidence and a staging receiver acknowledgement. Reproduce the error budget from actual eligible requests.

### Assessment Lab 12 — Release canary and rollback

**G5, G6.** Compare matched cohorts using [Chapter 098](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md). Challenge stale evidence and observe a controlled abort. Check schema compatibility before restoring traffic or repinning the prior approved chart.

**Pass evidence.** Prove the prior digest serves the transaction without duplicate effects. A rolling Deployment alone cannot demonstrate weighted canary routing.

### Assessment Lab 13 — Incident command exercise

**G0, G9.** Run a timed tabletop with a failed dependency, an escalation deadline and a commander handoff. Record who controls the stop channel.

**Pass evidence.** Require acknowledged transfer, communications and decisions. Label tabletop results separately from live disruption tests.

### Assessment Lab 14 — Backup restoration evidence

**G7.** Inspect the backup chain, keys, exclusions and recovery boundary. Reproduce an isolated marker restore and independently validate database-native recovery.

**Pass evidence.** Verify marker content, skipped items, replay coverage and transaction consistency. A backup listing cannot establish recovery.

### Assessment Lab 15 — Database integrity and fencing

**G7.** Compare ordered acknowledgements, hashes and business invariants at a common checkpoint. Require enforced former-writer isolation including reconnect denial. Verify final replay after fencing.

**Pass evidence.** Show the approved promotion sequence, one authoritative writer and disposition of every discrepancy. Unknown authority blocks promotion.

### Assessment Lab 16 — Regional DR and failback

**G8.** Use [Chapter 099](099-enterprise-gitops-final-project-failure-simulation-disaster-recovery-production-reliability-validation.md)’s independent timeline, authenticated secondary transactions and verified checkpoint. Compare measured duration and gap to the approved limits. Reconcile recovery-site writes before reverse promotion.

**Pass evidence.** Show both objectives met, verified reverse fencing, parity and sustained service after failback.

### Assessment Lab 17 — Security and compliance audit

**G1, G2, G9.** Sample release approvals, access reviews, vulnerability exceptions, retention controls and audit events. Check scope, approver, expiry and exception owner.

**Pass evidence.** Provide a redacted evidence index and remediation record. An unresolved critical security or data-integrity finding blocks graduation.

### Assessment Lab 18 — Final board examination

**G0–G9.** Present the linked assessment, answer Section 10 and have an independent assessor recompute Section 9. Assign remediation and retest dates for failed items.

**Pass evidence.** Record a signed decision with the evidence revision and outstanding work. The candidate cannot self-approve.

## 7. Twenty oral-board and incident troubleshooting scenarios

For each scenario, the candidate must explain likely causes, immediate containment, command/metric evidence, safe remediation, rollback and recovery proof.

| # | Scenario | Examiner focus | Expected recovery proof |
|---|---|---|---|
| 1 | Unapproved production change | Match the live diff to approvals and freeze further change | Authorized revision restored with client checks and an audit trail |
| 2 | Protected branch bypass | Inspect direct push access and overlapping branch rules | Denied bypass and independently reviewed merge |
| 3 | CI runner compromised | Isolate runner and revoke exposed access | Clean rebuild with scoped credentials and verified provenance |
| 4 | Artifact provenance mismatch | Compare subject digest, builder and signer | Quarantined mismatch and verified replacement |
| 5 | Helm manifest drift | Compare chart revision, capabilities and effective values | Reproduced render and explained live differences |
| 6 | Argo CD privilege expansion | Inspect Projects, controller credentials and generated targets | Rejected foreign target and successful authorized deployment |
| 7 | Kubernetes API unavailable | Compare independent client and API probes | API recovery plus actual service continuity evidence |
| 8 | Admission policy blocks workload | Identify the matched policy and rejected field | Corrected workload admitted and unsafe fixture still denied |
| 9 | Secrets provider outage | Check refresh status, version and cached consumer behavior | Authorized consumer adopts new marker without disclosure |
| 10 | KMS decrypt failure | Check principal, region, key state and audit denial | Authorized synthetic decrypt and unrelated identity rejected |
| 11 | DNS resolution failure | Trace resolver, upstream reachability and policy | Fresh internal and external lookups from intended client |
| 12 | Ingress TLS expiry | Verify hostname and served chain at each address | Valid TLS and authenticated transaction over the intended route |
| 13 | Canary SLO regression | Compare stable and candidate windows and stop expansion | Stable traffic, compatible release and sustained transaction |
| 14 | Missing telemetry | Freeze promotion and inspect scrape and receiver paths | Fresh metrics, independent client checks and delivered test page |
| 15 | Capacity exhausted | Separate quota, placement and volume constraints | Representative load sustained with recovery headroom |
| 16 | Backup retention gap | Identify the uncovered interval and preserve usable copies | Validated replacement chain and documented residual exposure |
| 17 | Restore checksum mismatch | Quarantine restored data and compare checkpoint and ledger | Independent reconciliation and signed data-owner decision |
| 18 | Database split brain | Contain writes and preserve both histories | One enforced writer, reconnect denial and reconciled divergent records |
| 19 | Regional cutover fails | Check current writer, route and secondary health before reversal | One authority and confirmed client site after safe containment |
| 20 | Failback data divergence | Stop reversal and preserve all recovery-site writes | Reconciled parity, new fencing proof and approved reverse transition |

## 8. Eight final production operations runbooks

Rehearse in staging. For every runbook record the incident ID, owner, UTC timeline, revision and digest, approved actions, containment, client result, recovery metrics where applicable and signed closeout.

### RB-01 Production go/no-go

**Required procedure:** Review all hard gates, approve accountable owners, verify exact revision and rollback, refuse release if any critical evidence is missing.

### RB-02 CI/CD and artifact security

**Required procedure:** Quarantine compromised runner or unsigned digest, revoke credentials, verify provenance and reissue approved artifact.

### RB-03 GitOps reconciliation recovery

**Required procedure:** Inspect Argo CD controller, repo access, AppProject, diff and health; restore convergence without unsafe force sync/prune.

### RB-04 Release rollback

**Required procedure:** Stop rollout on SLO regression, verify prior release and schema compatibility before repinning through Git, then verify sustained transactions. If reversal is unsafe, contain writes and involve the data owner.

### RB-05 Platform/identity incident

**Required procedure:** Correlate Kubernetes events, CNI, DNS, RBAC, KMS and External Secrets; restore minimum safe service and capture audit trail.

### RB-06 Data restore and fencing

**Required procedure:** Choose DB-consistent PITR boundary, restore in clean room, verify checksums, fence the old writer and verify final replay. Require independent approval before promotion and prove single-writer enforcement afterward.

### RB-07 Cross-region failover/failback

**Required procedure:** Confirm capacity, trusted artifacts and RB-06 before routing. Verify the responding site and transactions. Before failback, reconcile new writes, fence the current writer and verify final parity.

### RB-08 Operational handoff and continuous improvement

**Required procedure:** Archive evidence, assign SLO and incident owners, update ADRs, resolve critical risks and schedule periodic recovery drills.


## 9. Graduation assessment (100 points)

| Category | Points | Artifacts |
|---|---:|---|
| Architecture, requirements and ADRs | 10 | Signed design and dependency graph |
| Terraform and infrastructure reproducibility | 10 | Pinned plan and state controls |
| GitLab CI/CD, Helm and supply chain | 15 | Pipeline, tests, SBOM, signature, digest |
| Argo CD and GitOps governance | 15 | Projects, sync, source and destination policy |
| Security, secrets and multi-tenancy | 15 | RBAC, admission, network, identity |
| Observability, SLO and release rollback | 10 | Dashboards, synthetic checks, canary |
| Incident response and fault resilience | 10 | Timeline and game-day evidence |
| Backup, database consistency and regional DR | 10 | Restore, fencing, RPO/RTO |
| Audit, FinOps and operational handoff | 5 | Signed owners, runbooks, risks |
| **Total** | **100** | |

Award the full row weight for complete, independently verified evidence or zero otherwise. The board records its rationale for each row. Reconcile the evidence identifiers before scoring. G7 requires verified recovery and fencing. G8 additionally requires both timing limits and tested cutover and failback. A passing Chapter 099 calculation alone cannot set either gate. If the evidence revision changes after review, clear signoff and recheck the affected gates. Require at least 90 points, all ten mandatory gates, no open critical security or data-integrity findings and independent signoff on the same evidence revision. Scores from 80 through 89 require targeted remediation and retesting. Below 80, repeat the full assessment after corrective work. A failed gate or unresolved critical finding blocks graduation at every score.

### Reproduce the board decision offline

Use Python 3. Supply nine Boolean results in table order and ten named gate results. Missing evidence is never a pass. The function checks arithmetic and decision rules. It cannot authenticate reviewers, validate their evidence or authorize a deployment.

```python
WEIGHTS = (10, 10, 15, 15, 15, 10, 10, 10, 5)
GATES = {f"G{i}" for i in range(10)}


def assess(rows, gates, critical_open, signed):
    if (type(rows) is not list or len(rows) != len(WEIGHTS)
            or any(type(value) is not bool for value in rows)):
        raise ValueError("supply one Boolean per scorecard row")
    score = sum(w for w, passed in zip(WEIGHTS, rows) if passed)
    if (type(gates) is not dict or gates.keys() != GATES
            or any(value is not True for value in gates.values())
            or type(critical_open) is not int or critical_open != 0):
        return score, "BLOCKED"
    if score < 80:
        return score, "REASSESS"
    if score < 90:
        return score, "RETEST"
    return score, "PASS" if signed is True else "AWAITING SIGNOFF"


rows = [True] * 9
gates = dict.fromkeys(GATES, True)
assert assess(rows, gates, 0, True) == (100, "PASS")
assert assess(rows, dict(gates, G8=False), 0, True) == (100, "BLOCKED")
assert assess(rows, gates, 1, True) == (100, "BLOCKED")
assert assess(rows, gates, 0, False) == (100, "AWAITING SIGNOFF")
```

For example, the [Chapter 099](099-enterprise-gitops-final-project-failure-simulation-disaster-recovery-production-reliability-validation.md) timeline gives 19 minutes of interruption and a two-minute recovery gap against illustrative limits of 20 and five minutes. Replacing the checkpoint with 11:57 UTC moves the gap to seven minutes. G8 then fails even with perfect documentation. The fixture has exactly five minutes of observed stability. With one second of interval uncertainty it proves only 299 seconds. Keep G8 open until a longer verified interval meets the requirement and still fits the recovery objective. A successful offline calculation alone leaves the live gate unverified.

## 10. Practical oral-board questions

1. Why should CI build artifacts but Argo CD own the deployment reconciliation?
2. How do you stop a compromised runner from mutating production?
3. How do you prove an OCI image digest corresponds to an approved Git commit?
4. What prevents one Argo CD Application from deploying into another team's namespace?
5. What is the operational difference between Helm rollback and GitOps desired-state rollback?
6. How can a green Deployment still represent a failed user journey?
7. How would you detect Git provider outage versus Argo CD controller outage?
8. What must be available to restore secrets in a secondary region?
9. How do you measure recovery duration and data exposure against RTO and RPO?
10. Why must the former database primary be fenced before secondary promotion?
11. How do you validate a backup without affecting production?
12. What conditions require aborting a canary?
13. How do you recover from an invalid CRD upgrade?
14. What is your response when a restore succeeds but checksums disagree?
15. How do you distinguish cloud quota, scheduling and PDB failures?
16. What are the consequences of a GitOps prune on persistent resources?
17. How do you handle an expired ingress certificate during regional cutover?
18. How do you validate observability independently of the failed cluster?
19. What are the primary FinOps costs of an active/passive DR design?
20. Which evidence is necessary for an independent production-readiness approval?

### Examiner guide

Ask the candidate to point to the evidence and describe when they would stop. Use these answer anchors in question order. Record gaps against the relevant gate or category without adding extra points.

1. Trace the build identity to the registry and the controller identity to the cluster. Require independent review between them.
2. Quarantine the runner, revoke access, inspect downstream changes and rebuild on trusted infrastructure.
3. Verify the signed subject, trusted builder and source revision. Link the approved digest to the running platform image.
4. Combine project restrictions, protected Application definitions, controller RBAC and admission. Demonstrate denial.
5. Argo CD uses Helm to render manifests. Repin the reviewed desired state and reconcile it. Check database compatibility first.
6. Check routing, authentication, downstream effects and data correctness with an independent client.
7. Compare a fresh repository fetch with controller queue age and reconciliation across unaffected repositories.
8. Verify recovery identities, regional key and provider access, network paths and consumer adoption without exposing values.
9. Compare first impact through stable recovery with RTO and the verified checkpoint gap through the last possible write with RPO.
10. An unreachable primary may still accept writes or reconnect. Require enforced isolation and verify denial on return.
11. Restore to independent storage and an isolated target, prevent external side effects and reconcile the ledger.
12. Stop on failed transactions, unsafe burn or latency, missing signals or ambiguous authority. Hold expansion on insufficient samples.
13. Freeze dependent changes. Inspect served and stored versions, conversion and backups. Test a compatible recovery path before any downgrade.
14. Quarantine the result, check the common point and canonicalization, then repeat from verified evidence.
15. Compare admission quota denial, scheduler placement events and blocked voluntary eviction. Budgets cannot prevent involuntary disruption.
16. Inspect prune previews, owner references, finalizers and storage reclaim policy. Protect the last verified recovery copy.
17. Hold traffic and renew the correct chain. Verify hostname and each serving address without disabling TLS checks.
18. Use independent probes, monitoring and a separate notification route. Confirm real receipt and resolution.
19. Include standby capacity, replication, storage, egress, keys, telemetry, exercises and surge costs.
20. Present scoped, current test evidence, risk dispositions, accountable owners and a separate change approval.

## 11. Final evidence package

```text
Candidate / team / assessor:
Project, environment and approved context:
Architecture review and ADR references:
GitLab source revision / protected approval:
Pipeline test report and runner identity:
SBOM, OCI digest and signing verification:
Terraform plan, provider lock and exact module revisions:
Helm render and Argo CD sync evidence:
RBAC / network / secrets / KMS evidence:
SLO baseline and synthetic transactions:
Canary and rollback results:
Incident timeline and fault simulations:
Backup ID / DB recovery point / checksums:
Old-writer fencing evidence:
Approved RPO / RTO and measured gap / duration:
Secondary transaction and sustained recovery interval:
Failback verification:
Cost/capacity and residual risks:
Attempt ID / evidence revision / validity window:
Category results / G0–G9 evidence links / critical findings:
Score / decision / independent reviewer:
Final approvers / remediation owners / dates:
```

## 12. Final review checklist

Complete this checklist for the assessed submission. Index and documentation checks do not count as live evidence.

- [ ] Every chapter 001–100 is discoverable in the GitOps master index.
- [ ] All reference code and examples have safe assumptions and explicit placeholders.
- [ ] Protected source, CI identities and supply-chain provenance are documented.
- [ ] Argo CD and Kubernetes authorization boundaries are reviewed.
- [ ] Synthetic transactions, SLOs and alerts are independently validated.
- [ ] Backups have been successfully restored in isolation.
- [ ] Data consistency and single-writer fencing are proven.
- [ ] Regional DR and failback meet business-approved RPO/RTO.
- [ ] Production runbooks, incident ownership and audit evidence are complete.
- [ ] Final score, critical risks and independent signoff are recorded.

## 13. Completion and continuing practice

This chapter concludes the **100-chapter Enterprise GitOps curriculum**. Graduates should maintain an operational practice cycle: review changes and drift continuously, validate restores periodically, rehearse incident response and regional recovery, update tool versions and security policies, and refresh runbooks after every meaningful incident.

**Completion record.** Keep curriculum review, publication, individual graduation and production approval separate. A board decision applies only to the assessed attempt and environment. Record outstanding live checks and repeat affected assessments after material changes.

### Primary references

- [Terraform provider lock files](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [GitLab Code Owners and branch protection](https://docs.gitlab.com/user/project/codeowners/)
- [Argo CD Helm behavior](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Kubernetes RBAC guidance](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [PostgreSQL failover](https://www.postgresql.org/docs/current/warm-standby-failover.html)
- [Disaster recovery objectives](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [SLO alerting](https://sre.google/workbook/alerting-on-slos/)

---

[← Previous · 099](099-enterprise-gitops-final-project-failure-simulation-disaster-recovery-production-reliability-validation.md) · [GitOps index](../README.md)
