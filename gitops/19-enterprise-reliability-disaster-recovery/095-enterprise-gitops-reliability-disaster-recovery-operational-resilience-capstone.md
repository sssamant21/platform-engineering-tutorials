# Chapter 095 — Enterprise GitOps Reliability, Disaster Recovery and Operational Resilience Capstone

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 19:** Enterprise Reliability, Disaster Recovery and Resilience — Final Capstone  
**Chapter:** 095 / 100  
**Audience:** SRE, Platform Engineering, DBRE, Security, Incident Command and Release Engineering

> **Safety:** Execute only on explicitly approved, disposable staging resources. No production fault injection, DNS changes, credential rotation, database promotion, destructive restore or volume deletion. A game-day controller and independent safety officer must have an immediate stop path.

## 1. Mission and learning outcomes

This capstone integrates Chapters 091–094 into a realistic recovery assessment. Demonstrate dependency-aware resilience architecture, high availability, verified backups, deterministic GitOps bootstrap, clean-room restore, consistent database recovery, single-writer fencing, cross-region recovery, failback, incident command and evidence-backed RPO/RTO.

**Success requires restored user transactions and verified data consistency.**

## 2. Capstone scenario

A fictional critical service runs on Kubernetes with GitLab pipelines, a protected GitOps repository, immutable OCI images, Argo CD, External Secrets, ingress, a stateful PostgreSQL database and independent telemetry. A primary-region control-plane impairment coincides with Git provider degradation and database replication lag. The team must determine whether to stay in-region or declare DR, recover trusted artifacts, restore a secondary environment and prove no split brain.

Use synthetic data and a lab-only secondary cluster. No claim is made that any particular enterprise currently deploys this architecture.

## 3. Reference architecture

```text
   GitLab + protected Git -------- DR mirror / signed artifact vault
             |                              |
   Primary Argo CD                    Standby Argo CD
             |                              |
   Primary Kubernetes                 Secondary Kubernetes
       app + DB writer                app + DB replica/restore
             |                              |
          FENCING + authoritative database lease
                         |
           approved traffic routing / DNS
                         |
          synthetic transactions + independent SLOs
```

GitOps source recovery, infrastructure recovery, secrets recovery, data recovery and user-facing traffic recovery have different dependencies and owners. A second cluster does not constitute DR until its critical dependencies and data restore are independently tested.

## 4. Recovery objectives and decision gates

| Gate | Required proof | Stop condition |
|---|---|---|
| G0 Authorization | Approved change, context, owners, rollback | Any unknown scope |
| G1 Steady state | Baseline SLO, revision and transaction | Missing observability |
| G2 Source integrity | Git mirror and immutable signed OCI digest | Mismatch or untrusted artifact |
| G3 Backup | Encrypted backup, usable keys and verified recovery chain | Partial or stale backup |
| G4 Bootstrap | IaC, identity, CNI, CSI, CRDs, Argo CD and policy | Missing prerequisite |
| G5 Data | Clean-room restore, DB-native consistency, recovery point, checksums | Unverified data |
| G6 Fencing | Old writer demonstrably isolated | Dual writer possible |
| G7 Cutover | TLS, synthetic transaction, routing and SLO | User journey fails |
| G8 Failback | Reverse sync, fencing and recovery approval | Divergent authority |

G0–G8 are evidence requirements. Inspect backup coverage at G3, then verify restoration after the isolated platform is available. G5 and G6 must both pass before authorizing any new writer. Revalidate the recovery point after fencing, including writes accepted while the primary was still reachable. If fencing or final replay is uncertain, keep the candidate read-only and escalate.

### Worked decision

At 12:00 UTC clients lose order submission. At 12:03 the incident commander declares an incident. The API is unavailable but a separate probe still sees the original database accepting writes until the confirmed fence at 12:04. Do not infer writer loss from control-plane failure. Compare the estimated time to repair locally with the time to recover safely in the secondary region. Prepare both paths in parallel under one recovery authority. Freeze deployments and keep the secondary isolated. A deadline never overrides a failed gate.

For this exercise use a five-minute recovery point objective (RPO) and a 20-minute recovery time objective (RTO). The approved data-loss boundary is the end of possible writes at 12:04. An initial checkpoint at 11:57 leaves seven minutes at risk. Hold promotion. Verified replay through 12:02 reduces the gap to two minutes. Account for every acknowledged order after that point and obtain explicit data-owner acceptance of any loss before proceeding. A zero-loss requirement would still block missing orders.

Suppose the first successful order completes at 12:14 and the agreed five-minute stability period ends at 12:19. Recovery took 19 minutes from impact. Record both objectives separately. Without a verified boundary or checkpoint the gap is unknown. A tabletop timeline is illustrative only.

## 5. Lab preflight

Use two disposable clusters with independent inventory entries, accounts or project identifiers, API endpoints, trusted CAs and read-only identities. Record the incident ticket, approved private routes, namespace owners, rollback operator, safety officer and independent stop channel. Rehearse automatic fault expiry and confirm the last good backup remains protected. A separate change record must authorize any isolated lab mutation. Use tabletop decisions for promotion and failback. To claim operational acceptance, attach independent evidence from a separately authorized staging exercise on the same configuration. The examples below perform inspection and local evaluation only.

Use [Chapter 094](094-enterprise-gitops-operational-readiness-resilience-testing-recovery-automation.md) Section 5 separately for each target with its own trusted inventory and kubeconfig. In each reviewed copy replace the fixed context and namespace throughout, including the evidence line. For example use capstone-primary with gitops-capstone-lab and capstone-secondary with gitops-capstone-restored. Verify the secondary after bootstrap. Never reuse primary credentials or accept an unknown namespace UID. Require distinct cluster identities and fresh evidence directories. Provision the restore namespace empty of application objects and verify system-created objects separately.

## 6. Hands-on capstone labs (18)

Record the hypothesis, operator, approved scope, UTC start and end, expected and observed results, SLO effect, rollback decision and redacted evidence link for each lab. Label each result as tabletop, offline or live staging. Stop on scope drift, missing safety signals, unexpected impact, data inconsistency or uncertain authority. Remove the fault, independently verify containment and escalate before retrying. Use synthetic data only.

### Lab 01 — Scope and BIA

Rank order creation, order lookup and reporting by tolerated interruption and data loss. Assign a business owner, fallback, incident lead and escalation deadline to each.

**Acceptance.** Obtain signed objectives and a decision matrix for operating read-only, stopping intake or activating DR.

### Lab 02 — Baseline observability

Run one unique synthetic order every ten seconds for ten minutes. Track acknowledgements, read-back latency, duplicate effects, Git revision, reconciliation age and database replay progress independently.

**Acceptance.** Account for all 60 probes and compare with agreed thresholds. Missing probes invalidate the baseline.

### Lab 03 — Failure-domain map

Trace both regions through DNS, identity, registry, KMS, Git, storage, network paths and monitoring. Remove the common identity provider on paper.

**Acceptance.** Demonstrate how responders reach the secondary and retrieve recovery keys independently or record a blocking dependency.

### Lab 04 — Git recovery validation

Compare the mirror’s main branch tip to an independently approved release commit and verify its signature. Check server-side branch rules, CI protections, submodules and large file availability separately.

**Acceptance.** Reject an unsigned, untrusted or different tip. Object integrity alone cannot prove release authorization.

Run in a trusted local mirror with modern Git and OpenSSH. Supply the full commit ID and SSH fingerprint from a separate signed release record. Use an absolute path to an independently managed allowed signers file containing only the current authorized release key. Verify key validity and revocation policy before running. This example assumes a SHA-1 repository and SSH-signed commits on main. Use a clean client configuration, an independently trusted mirror and no repository-supplied verification programs. Verify the exact release commit even when a different commit also has a valid signature.

```bash
set -euo pipefail
: "${APPROVED_COMMIT:?}" "${SIGNERS:?}" "${KEY_FP:?}"
[[ "$APPROVED_COMMIT" =~ ^[0-9a-f]{40}$ ]]
[[ "$SIGNERS" == /* && -s "$SIGNERS" && "$KEY_FP" == SHA256:?* ]]
export GIT_NO_REPLACE_OBJECTS=1
g=(git -c "gpg.ssh.allowedSignersFile=$SIGNERS")
"${g[@]}" fsck --full
tip=$("${g[@]}" rev-parse --verify 'refs/heads/main^{commit}')
[[ "$tip" == "$APPROVED_COMMIT" ]]
"${g[@]}" verify-commit "$tip"
fp=$("${g[@]}" show -s --format=%GF "$tip")
[[ "$fp" == "$KEY_FP" ]]
printf 'Verified release tip %s\n' "$tip"
```

### Lab 05 — OCI supply-chain recovery

From the rendered release enumerate application, init and injected container images. Match each digest against the signed release inventory and verify signer policy, chart digest and target platform availability.

**Acceptance.** Prove a cold pull from the secondary registry on an isolated worker. Reject substituted artifacts.

### Lab 06 — Secret/KMS readiness

Use a synthetic encrypted marker and the intended secondary workload identity. Verify provider access, controller refresh and application adoption by version. Try an unrelated identity.

**Acceptance.** Require successful authorized use and denied unauthorized access without logging secrets.

### Lab 07 — Backup verification

Record the exact Velero backup UID, item coverage, errors, warnings and expiry. Separately locate a PostgreSQL base backup and uninterrupted archived WAL through the required target on the correct timeline.

**Acceptance.** Reject missing segments or inaccessible keys. Keep restorability pending until Labs 10 and 11.

### Lab 08 — Cold cluster bootstrap

Rebuild from pinned infrastructure definitions. Verify private connectivity, DNS, admission policy, volume provisioning and CRD availability using disposable fixtures. Repeat the secondary preflight.

**Acceptance.** Require functional probes and matching target identity before enabling controllers.

### Lab 09 — Argo CD restoration

Install compatible CRDs and controllers, then restricted AppProjects and repository access. Inspect ApplicationSet templates and generated destinations. Disable unintended automation at its controlling source and hold writers, hooks and pruning.

**Acceptance.** Render and compare the approved revision. Reconcile only isolated non-writing components and verify their health.

### Lab 10 — Kubernetes clean-room restore

Repeat the [Chapter 092](092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md) marker restore with a dedicated backup. Explicitly filter the source namespace and ConfigMaps, exclude cluster-scoped resources and map to the verified destination. Keep reconciliation from overwriting the marker.

**Acceptance.** Inspect restored content, exact object inventory, exclusions, skips and warnings. Namespace mapping alone does not restrict scope.

### Lab 11 — Database integrity

Recover the synthetic PostgreSQL base backup on independent storage with no client access. Replay WAL to the chosen point under the database runbook. Compare the ordered ledger from [Chapter 093](093-enterprise-gitops-business-continuity-chaos-engineering-disaster-recovery-game-days.md), row hashes, totals and foreign keys at a common boundary.

**Acceptance.** Detect a changed amount even when counts match. Record the checkpoint, latest possible write, missing acknowledgements and owner decision.

### Lab 12 — Single-writer fencing

Present a disconnected primary, an expired lease with a stale client and a confirmed enforceable fence. Check what happens when the original server restarts.

**Acceptance.** Block the first two cases. Require independent proof of continued write denial on reconnect and a single authority before accepting a live result.

### Lab 13 — Git outage game day

Use the bounded mock outage from [Chapter 093](093-enterprise-gitops-business-continuity-chaos-engineering-disaster-recovery-game-days.md) with an uncached approved commit. Measure the alert, client success and convergence after removal.

**Acceptance.** Require detection within 90 seconds and convergence within five minutes of removal. Abort on any failed or missing client check.

### Lab 14 — Registry outage game day

Use a disposable registry proxy to simulate unavailability during a cold pull. Compare with a missing digest and an admission rejection. Keep healthy replicas serving.

**Acceptance.** Correlate registry responses with Pod events and verify recovery by approved digest. A missing image alone tests a different failure.

### Lab 15 — AZ capacity loss

Model the loss of the busiest zone. Subtract unavailable nodes and check remaining requests, quotas, affinity, topology and volume constraints. Evaluate voluntary eviction separately.

**Acceptance.** Document placement feasibility and headroom. PodDisruptionBudgets cannot prevent involuntary loss. Reserve live claims for measured disruption tests.

### Lab 16 — Regional cutover rehearsal

Use the private secondary hostname and trusted TLS chain. Verify the responding site and route. Exercise a dedicated synthetic order fixture isolated from both database writers. Create, read and retry one order with the same idempotency key.

**Acceptance.** Require one durable order with matching amount and one downstream effect. A fixture proves the client flow only. Attach actual timed staging cutover evidence for G7.

### Lab 17 — Failback and rollback

Walk through reseeding the fenced original site from the current authority. Stop intake, drain outstanding writes, fence the current writer and verify final replay and parity before any reverse promotion decision.

**Acceptance.** If writes were accepted at the secondary, preserve them. Block routing reversal on unknown authority or divergent history. Require independent live proof for G8.

### Lab 18 — Final incident simulation

Combine mock control-plane loss, Git degradation and delayed replay on a tabletop. Introduce the events from Section 4 one at a time. Require a named decision maker to state the next action, abort signal and next communication time.

**Acceptance.** Submit the decision timeline, independent measurements, acknowledged handoff, score, failed gates and corrective actions. Keep simulated results separate from measured evidence.

## 7. Twenty troubleshooting scenarios

| # | Symptom | Initial investigation | Containment and verified recovery |
|---|---|---|---|
| 1 | Git mirror stale | Approved SHA versus mirror tip | Freeze sync until Lab 04 passes |
| 2 | Git provider unreachable | DNS, TLS and fetch from repo-server | Use verified mirror and prove fresh render |
| 3 | OCI digest missing | Manifest lookup by digest and platform | Restore exact signed content and test cold pull |
| 4 | Image signature invalid | Signer, trust root and signed subject | Quarantine and require policy-approved digest |
| 5 | Argo CD repo-server crash | Exit reason, memory and renderer version | Bound render load and repeat affected render |
| 6 | Application controller backlog | Queue age and shard ownership | Resolve bottleneck and verify all target revisions |
| 7 | Redis connection failure | Endpoint, TLS and authentication | Repair cache access and check fresh comparisons |
| 8 | Kubernetes API unavailable | Independent API and service probes | Freeze changes and verify provider recovery before reconciling |
| 9 | CRD version mismatch | Served and stored versions, conversion webhook | Follow supported migration and verify reads and writes |
| 10 | External Secrets failing | Provider version and refresh condition | Restore binding and verify adoption without printing values |
| 11 | KMS decrypt denied | Audit principal, key state and region | Restore minimum grants and retest synthetic marker |
| 12 | CSI snapshot unavailable | Snapshot readiness and driver compatibility | Use validated alternate backup and verify isolated restore |
| 13 | Velero partial restore | Failed and skipped items by type | Quarantine destination and repeat into clean scope |
| 14 | DB transaction checksum mismatch | Ledger boundary, hash inputs and timeline | Hold traffic and reconcile against independent records |
| 15 | Replication lag exceeds RPO | WAL continuity and last replayed checkpoint | Hold promotion until verified gap meets target |
| 16 | Old primary not fenced | Lease enforcement and reconnect behavior | Stop writes and require independent fence confirmation |
| 17 | Ingress/TLS mismatch | Hostname, trust chain and served certificate | Correct lab route and recheck with TLS verification enabled |
| 18 | DNS cutover stale | Resolver answers, cached connections and TTL | Keep former writer fenced and confirm actual client destination |
| 19 | DR capacity exhausted | Pending workloads, quota and topology | Hold shift until headroom and load checks pass |
| 20 | Telemetry blind spot | Probe heartbeat and alert delivery | Stop drill and revalidate independent monitoring |

## 8. Eight end-to-end incident runbooks

Use these as decision guides under the opening safety limits. Record incident ID, UTC times, operator, approvals, redacted evidence and signed handoff for each stage. Stop progression on failed or unknown prerequisites.

### RB-01 — Declare and govern incident

**Trigger, action and decision:** Incident commander verifies impact, RTO clock, release freeze, communications, ownership and explicit recovery authority.

### RB-02 — Recover trusted desired state

**Trigger, action and decision:** Verify Git mirror, protected refs, signed commits, immutable OCI digests and Helm chart digests. Block untrusted revisions.

### RB-03 — Restore platform control plane

**Trigger, action and decision:** Provision isolated infrastructure and bootstrap IAM, CNI, CSI, DNS, policy, secrets, Argo CD CRDs, AppProjects and Applications with synchronization held until targets and data dependencies are verified.

### RB-04 — Recover persistent data

**Trigger, action and decision:** Choose approved native database backup/PITR boundary, restore in isolation, validate transaction consistency and record measured RPO.

### RB-05 — Fence and promote authoritative writer

**Trigger, action and decision:** Require independent proof old writer is blocked, final replay proof and DB owner authorization. If a promotion outcome is unknown, reconcile actual roles before any retry.

### RB-06 — Restore user traffic

**Trigger, action and decision:** Validate service health, TLS, synthetic read/write and observed client routing before approved traffic shift.

### RB-07 — Stabilize and fail back

**Trigger, action and decision:** Observe error budget, reconcile Git, restore redundancy, reverse-replicate authoritative data and require Lab 17 parity and fencing before reverse promotion.

### RB-08 — Close incident and improve

**Trigger, action and decision:** Capture evidence, RTO/RPO, RCA, corrective actions, owners, deadlines, runbook revisions and next DR drill.


## 9. Final capstone scorecard (100 points)

| Category | Points | Required artifact |
|---|---:|---|
| Architecture, ownership and BIA | 10 | Dependency graph and RACI |
| HA and failure-domain resilience | 10 | AZ/region design and baseline |
| Git, CI and supply-chain recovery | 10 | Verified mirror, signed digest |
| Backup and clean-room restoration | 15 | Restore log and checksums |
| GitOps bootstrap and policy | 10 | Pinned rebuild transcript |
| Database integrity and fencing | 15 | Transaction and single-writer proof |
| Cutover, failback and RTO/RPO | 15 | Timed end-to-end evidence |
| Incident command and communications | 5 | Decision timeline |
| Runbooks, RCA and corrective actions | 10 | Reviewed closure packet |
| **Total** | **100** | |

**Acceptance:** 90/100 or above and **all** mandatory gates G0–G8. Any split-brain risk, unverified backup, unauthorized scope, missing recovery evidence or failed user transaction is an automatic fail regardless of score.

Award the full row weight only for complete evidence, otherwise zero. Require measured duration and gap within the approved limits for G7. Round fractional seconds up and include the maximum documented clock error in each upper bound before scoring. If clock error is unknown, leave G7 unverified. For example, a 299-second gap with two seconds of possible error exceeds a 300-second limit. Missing evidence fails acceptance for this submission. Mark the underlying test as pending if it was never executed.

### Offline scoring exercise

Use Python 3. The nine row flags follow table order. Gate values must come from independent review of this exercise. Use integer seconds, rounding fractional elapsed time up. This checks the decision logic only and cannot authenticate evidence or authorize a change.

```python
def assess(rows, gates, duration, gap, rto, rpo):
    weights = (10, 10, 10, 15, 10, 15, 15, 5, 10)
    if type(rows) is not list or len(rows) != len(weights) or any(
        type(flag) is not bool for flag in rows
    ):
        raise ValueError("supply nine Boolean artifact results")
    score = sum(w for w, flag in zip(weights, rows) if flag)
    complete = (
        type(gates) is dict
        and gates.keys() == {f"G{i}" for i in range(9)}
        and all(value is True for value in gates.values())
    )
    timed = (
        all(type(t) is int and t >= 0 for t in (duration, gap, rto, rpo))
        and duration <= rto and gap <= rpo
    )
    return score, score >= 90 and complete and timed


rows = [True] * 9
gates = {f"G{i}": True for i in range(9)}
assert assess(rows, gates, 1140, 120, 1200, 300) == (100, True)
assert assess(rows, gates, 1140, 420, 1200, 300) == (100, False)
assert assess(rows, dict(gates, G6=False), 1140, 120, 1200, 300) == (100, False)
```

## 10. Capstone deliverables

1. Architecture and dependency map with failure domains and business criticality.
2. Business-approved RPO/RTO, SLO and recovery owner matrix.
3. Protected Git mirror and immutable artifact provenance evidence.
4. Backup inventory, encryption/key recovery and clean-room restore proof.
5. Reproducible Kubernetes and Argo CD bootstrap manifest/versions.
6. Data integrity, database restore point and old-writer fencing proof.
7. Cross-region cutover/failback plan with synthetic user validation.
8. Incident timeline, runbooks, redacted logs, scorecard, RCA and remediation backlog.

## 11. Incident evidence template

```text
Capstone ID / ticket:
Primary / secondary cluster and region:
Incident commander / safety officer / DB owner:
Approved context and namespace:
Git commit / image digest / chart version:
Fault hypothesis and injected scenario:
Baseline SLI / alert UTC:
Backup ID / data recovery point / checksum:
Old writer fencing evidence:
Impact UTC / declaration UTC / last possible write UTC:
First successful transaction UTC / stable recovery UTC:
Evidence class and link for G0 through G8:
Measured RPO / RTO versus targets:
DNS and TLS verification:
Failback and rollback state:
Final score / failed gates:
RCA / corrective action / owner / due date:
Approvals / next drill:
```

## 12. Cleanup and production-readiness signoff

Return synthetic routing only after approved failback and confirmed authority. Otherwise preserve isolation and escalate. Verify a single authoritative database writer, confirm Argo CD desired-state revision and application SLO, then remove only labeled disposable recovery resources according to retention policy. Never delete the sole valid backup. Keep redacted evidence and corrective actions for audit.

**Part 19 completion criterion:** all five chapters (091–095) exist in the master index and the capstone passes the mandatory recovery gates in a controlled environment. Publishing the tutorial is not proof that a live organization has passed its DR drill.

### Primary references

- [Git object integrity](https://git-scm.com/docs/git-fsck)
- [Git commit signatures](https://git-scm.com/docs/git-verify-commit)
- [PostgreSQL failover](https://www.postgresql.org/docs/current/warm-standby-failover.html)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [Velero restore behavior (match the installed version)](https://velero.io/docs/main/restore-reference/)
- [Kubernetes disruption budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Argo CD automatic sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Google Cloud recovery objectives](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [Git SSH trust configuration](https://git-scm.com/docs/git-config)

---

[← Previous · 094](094-enterprise-gitops-operational-readiness-resilience-testing-recovery-automation.md) · [GitOps index](../README.md) · [Next · 096 →](../20-final-enterprise-gitops-capstone/096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md)
