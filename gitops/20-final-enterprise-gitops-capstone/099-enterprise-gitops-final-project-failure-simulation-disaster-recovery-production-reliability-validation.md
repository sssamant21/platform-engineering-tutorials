# Chapter 099 — Enterprise GitOps Final Project: Failure Simulation, Disaster Recovery and Production Reliability Validation

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 20:** Final Enterprise GitOps Capstone  
**Chapter:** 099 / 100  
**Audience:** SRE, Platform Engineering, DBRE, Security, Incident Command and Release Engineering

> **Safety:** All injected faults, backups, restores, writer fencing and traffic changes are restricted to approved disposable staging systems. Never simulate outages on production infrastructure or promote a database without verified old-writer fencing and independent approval. The commands inspect state or evaluate synthetic evidence. Fault injection requires a separately reviewed implementation.

## 1. Mission and learning outcomes

Validate the architecture built in Chapters 096–098 against realistic failures: application disruption, node/AZ loss, Git and registry outages, Argo CD degradation, DNS/identity failures, resource saturation, backup/restore, stateful data consistency, regional recovery and failback. Produce measured service-level evidence, observed RPO/RTO, runbook outcomes and a defensible go/no-go decision.

## 2. Reliability test reference architecture

| Component | Owned by | Evidence collected independently |
|---|---|---|
| Experiment controller | Fault operator | Exact target, maximum duration and expiry |
| Stop channel | Safety officer | Successful abort rehearsal and proof of fault removal |
| Primary and secondary clusters | Platform team | Distinct identities, capacity, approved revision and actual image |
| Git mirror and registry | Release engineering | Signed commit, protected refs and cold pull by digest |
| Database and recovery storage | Data owner | Backup chain, verified ledger and continuous fencing |
| Synthetic clients | Service owner | Authenticated order results, latency, responding site and downstream effects |

[Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) supplies a rolling Deployment and ClusterIP Service. [Chapter 098](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md) describes additional routing, telemetry and security requirements. A second region, PostgreSQL, backup tooling, an order client and independent alert delivery are separate prerequisites. Record missing components explicitly. Keep the stop channel and evidence store available even when the system under test loses identity or connectivity.

No cluster should be considered recovered solely because Pods are Running or Argo CD reports Healthy. Validate authenticated, end-to-end business transactions and the authoritative database recovery point.

## 3. Hypothesis-driven test method

For each scenario, define: **hypothesis**, **steady-state SLI**, **fault scope**, **duration**, **safety stop**, **expected behavior**, **observations**, **recovery action**, **cleanup**, **owner** and **evidence**.

Example for Lab 04. Require two ready replicas and 60 consecutive successful synthetic requests at ten-second intervals before starting. Target one approved replica once. Require a replacement ready within 120 seconds of loss and no failed or missed requests. Stop on the first failed check, a second unavailable replica, unexpected target or telemetry loss. Set independent fault expiry to at most 60 seconds. Observe twelve further successful checks after restoration. Record recovery separately from the failed hypothesis if any deadline was missed. These are sample thresholds for this lab only.

## 4. Game-day authorization gates

| Gate | Required evidence | Stop condition |
|---|---|---|
| A1 | Explicit lab context and resource allowlist | Unknown cluster |
| A2 | Change approval and independent safety officer | Missing approver |
| A3 | Steady-state transaction and telemetry | Blind or unhealthy baseline |
| A4 | Bounded injection and rollback | Fault cannot be reversed |
| A5 | Complete restorable backup | Unverified restore point |
| A6 | Data owner and writer fencing | Split-brain risk |
| A7 | Secondary capacity and artifact provenance | Untrusted or unavailable recovery |
| A8 | Final transaction, data integrity and RPO/RTO | Unverified recovery |

Check A1–A4 before each experiment. For the regional exercise verify A5 and A7 before disruption, agree the fencing mechanism and owner in advance, then prove A6 immediately before promotion. A8 is a post-recovery assessment. A preliminary inventory cannot establish A5. Use an independent prior restore rehearsal before relying on a backup for a disruptive exercise.

## 5. RTO, RPO and SLO measurement

- Measure interruption from first business impact through sustained transaction recovery. Compare it with the recovery time objective (RTO). Record incident declaration and first successful transaction separately.
- Compare the verified recovery point with the last possible original-site write. This gap must fit the recovery point objective (RPO). Reconcile acknowledgements against an independent ledger. A recent row cannot establish that earlier transactions survived.
- Measure reconciliation lag from approval of a Git change to the correct revision running healthy on the intended target. Keep this separate from interruption.
- For the [Chapter 098](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md) rolling 30-day objective of 99.9%, 200,000 eligible requests permit 200 failures. If 150 failures already occurred and the drill accounts for 20 additional failures within that same total, 30 remain. The drill consumed 10% of the original budget. A five-minute interval with 15 failures in 1,000 requests burns at 15 times the allowed fraction. Check the longer window independently. Keep synthetic and production accounting separate. Zero volume or missing telemetry leaves health unknown.

### Replay the Chapter 095 incident offline

Use whole UTC seconds in this fixture. The client loses service at noon. The old database can accept writes until the 12:04 fence. Replay advances the verified checkpoint from 11:57 to 12:02. A successful transaction at 12:14 starts a required five-minute period of healthy checks. Assume independent evidence confirms continuous health, a single writer and a reconciled ledger with no missing acknowledgements. A timestamp alone proves none of those conditions.

Use zero uncertainty only for exact fixture times. For measured timestamps supply a conservative whole-second upper bound on the error of each time difference, including both clocks and rounding. Check event order independently. Unknown bounds or ambiguous ordering block acceptance. The function reports nominal times. Subtract the error bound from each observed separation to test order. Fencing must strictly precede promotion. The checkpoint and impact may coincide with fencing, and the first successful probe may coincide with promotion, only if the lower bounds remain nonnegative.

```python
from datetime import datetime, timezone
import re


def utc(text):
    if not isinstance(text, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", text):
        raise ValueError("require an exact UTC timestamp")
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def assess(events, proof, rto=1200, rpo=300, stability=300, *, uncertainty=0):
    if any(type(n) is not int or n < 0 for n in (rto, rpo, stability, uncertainty)) or not stability:
        raise ValueError("invalid objectives")
    fields = ("impact", "checkpoint", "fence", "promotion", "first_ok", "stable")
    if type(events) is not dict or set(events) != set(fields):
        raise ValueError("incomplete or unexpected timeline")
    impact, checkpoint, fence, promotion, first, stable = (
        utc(events[key]) for key in fields
    )
    if not (impact <= fence < promotion <= first <= stable and checkpoint <= fence):
        raise ValueError("inconsistent event order")
    duration = int((stable - impact).total_seconds())
    gap = int((fence - checkpoint).total_seconds())
    complete = (
        type(proof) is dict
        and proof.keys() == {"fenced", "ledger", "transaction", "continuous_health"}
        and all(value is True for value in proof.values())
    )
    passed = (complete and duration + uncertainty <= rto and gap + uncertainty <= rpo
              and (fence - impact).total_seconds() >= uncertainty
              and gap >= uncertainty
              and (promotion - fence).total_seconds() > uncertainty
              and (first - promotion).total_seconds() >= uncertainty
              and (stable - first).total_seconds() >= stability + uncertainty)
    return duration, gap, passed


events = {
    "impact": "2026-12-28T12:00:00Z", "checkpoint": "2026-12-28T12:02:00Z",
    "fence": "2026-12-28T12:04:00Z", "promotion": "2026-12-28T12:10:00Z",
    "first_ok": "2026-12-28T12:14:00Z", "stable": "2026-12-28T12:19:00Z",
}
proof = dict(fenced=True, ledger=True, transaction=True, continuous_health=True)
assert assess(events, proof) == (1140, 120, True)
assert assess(dict(events, checkpoint="2026-12-28T11:57:00Z"), proof) == (1140, 420, False)
assert not assess(events, dict(proof, fenced=False))[2]
```

This retrospective model assumes a fenced primary before promotion. Invalid input or missing proof blocks acceptance. The initial checkpoint example illustrates a failed decision and must never be used to justify proceeding. Report actual results as unknown if evidence is incomplete. The function cannot authorize a promotion or evaluate the other scorecard gates.

## 6. Safe preflight

Use a trusted directory and immutable inventory maintained independently of the operator. Supply PRIMARY_CONFIG and DR_CONFIG as absolute paths to separate trusted kubeconfigs with contexts capstone-primary and capstone-secondary. Verify the approved account, API URL, TLS trust, read-only identity and role for each site before running. Supply the two exact HTTPS endpoints as PRIMARY_SERVER and DR_SERVER and install jq. Set PRIMARY_UID and DR_UID to the expected kube-system namespace UIDs and PRIMARY_NS_UID and DR_NS_UID to the corresponding workload namespace UIDs. Both clusters use enterprise-gitops-lab for the application. The [Chapter 092](../19-enterprise-reliability-disaster-recovery/092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md) restore fixture uses its own separate namespaces.

```bash
set -euo pipefail
: "${PRIMARY_CONFIG:?}" "${DR_CONFIG:?}" "${PRIMARY_UID:?}" "${DR_UID:?}"
: "${PRIMARY_SERVER:?}" "${DR_SERVER:?}"
[[ "$PRIMARY_SERVER" != "$DR_SERVER" ]]
: "${PRIMARY_NS_UID:?}" "${DR_NS_UID:?}"
[[ $PRIMARY_CONFIG == /* && $DR_CONFIG == /* && $PRIMARY_CONFIG != "$DR_CONFIG" ]]
[[ $PRIMARY_UID != "$DR_UID" && $PRIMARY_NS_UID != "$DR_NS_UID" ]]
ns=enterprise-gitops-lab
check_site() {
  local -a k=(kubectl --kubeconfig "$1" --context "$2" --request-timeout=15s)
  local actual
  [[ "$5" == https://?* ]] || return 1
  "${k[@]}" config view --minify -o json |
    jq -se --arg url "$5" --arg ctx "$2" 'if length != 1 then error("expected one response") else .[0] end |
      ."current-context" == $ctx and (.clusters | length) == 1 and
      (.contexts | length) == 1 and .contexts[0].name == $ctx and
      (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
      .contexts[0].context.user == .users[0].name and
      .contexts[0].context.cluster == .clusters[0].name and
      (.clusters[0].cluster | .server == $url and
        .["insecure-skip-tls-verify"] != true and
        .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null || return 1
  actual=$("${k[@]}" get namespace kube-system -o jsonpath='{.metadata.uid}') || return 1
  [[ $actual == "$3" ]] || return 1
  actual=$("${k[@]}" get namespace "$ns" -o jsonpath='{.metadata.uid}') || return 1
  [[ $actual == "$4" ]] || return 1
}
check_site "$PRIMARY_CONFIG" capstone-primary "$PRIMARY_UID" "$PRIMARY_NS_UID" "$PRIMARY_SERVER"
check_site "$DR_CONFIG" capstone-secondary "$DR_UID" "$DR_NS_UID" "$DR_SERVER"
kubectl --kubeconfig "$PRIMARY_CONFIG" --context capstone-primary --request-timeout=15s \
  -n "$ns" get deployment/synthetic-api service/synthetic-api -o name
```

Use named kubeconfig users and independently verify both principals. Run as a standalone Bash script after provisioning both namespaces. A missing secondary during a cold rebuild leaves the two-site check pending. Repeat after bootstrap and before any cutover. Names and UIDs check inventory only. Verify workload health, private client routes and signed release identity separately.

## 7. Hands-on resilience labs (18)

Record the hypothesis, UTC timeline, operator, observer, scope, stop threshold, rollback owner and redacted evidence. Label each outcome as tabletop, offline or live staging. Test one fault at a time. On a stop signal remove the fault, verify containment independently, preserve data and escalate. Never automatically reverse traffic or writer roles during cleanup.

### Lab 01 — Readiness and change authorization

Run the two-site preflight and compare the injection allowlist with the ticket. Demonstrate the stop channel while the injector is unavailable.

**Acceptance.** Obtain independent approval and record expiry behavior before starting.

### Lab 02 — Capture steady state

Use the [Chapter 098](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md) authorized client path. Verify a unique synthetic order, read-back and idempotent retry. Capture latency, service errors, Git revision, image digest, database replay and alert delivery.

**Acceptance.** Require one durable order and one downstream effect. The /ready and /live probes test narrower conditions.

### Lab 03 — SLO and error-budget worksheet

Recalculate Section 5 with observed counts from one consistent window. Define separate service-level and immediate drill stop thresholds.

**Acceptance.** Have the safety officer reproduce the arithmetic and verify that missing data stops the drill.

### Lab 04 — Pod disruption experiment

Follow Section 3 on a dedicated replica. Record its UID and the replacement UID, placement and the readiness of each matching endpoint in the Service’s EndpointSlices. Keep a separate continuous client running.

**Acceptance.** Check all deadlines and requests. Verify replacement capacity and no residual fault.

### Lab 05 — Node/AZ failure tabletop

Remove the largest zone on paper. Recalculate [Chapter 096](096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md) capacity using allocatable resources, requests, topology, volume constraints and rollout surge.

**Acceptance.** Distinguish a voluntary eviction from abrupt failure. Disruption budgets cannot prevent involuntary loss. The tabletop supports a design assessment only.

### Lab 06 — Git provider outage

Use the [Chapter 093](../19-enterprise-reliability-disaster-recovery/093-enterprise-gitops-business-continuity-chaos-engineering-disaster-recovery-game-days.md) mock Git failure with an uncached approved commit. Protect existing traffic and compare repository fetch, render and sync timestamps.

**Acceptance.** Require detection within the agreed deadline, trusted fetch after repair and convergence to the approved revision.

### Lab 07 — OCI registry outage

Isolate a disposable registry proxy and attempt a cold pull on a fresh lab worker. Compare with an unknown digest, invalid signature and denied credentials.

**Acceptance.** Confirm actual registry unavailability independently and recover the signed digest without weakening admission.

### Lab 08 — Argo CD controller disruption

Record workload ownership by controller shard. Interrupt one disposable controller replica with a bounded tool. Compare affected and unaffected targets.

**Acceptance.** Require recovery of the oldest queued change and correct live revisions. Replica count alone cannot prove takeover.

### Lab 09 — DNS and ingress fault

Walk through resolver loss, stale answers and a resolved Service with no ready endpoints. Use the private staging gateway if available.

**Acceptance.** Verify new lookups, expected site identity, TLS hostname and client transaction separately. Keep shared DNS unchanged.

### Lab 10 — Secrets/identity failure

Use an isolated marker consumer with a mock provider. Simulate grant expiry and compare provider, controller and process versions.

**Acceptance.** Require alert delivery, authorized recovery and unrelated identity denial. Retain no plaintext.

### Lab 11 — Resource saturation

Agree request-rate, cost and duration ceilings. Increase disposable load incrementally. Observe p95, errors, throttling, available endpoints and any configured autoscaler.

**Acceptance.** Stop at the first limit. Confirm load removal and stable recovery. [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) does not install autoscaling.

### Lab 12 — Backup inventory and restore point

Record backup UID, contents, errors, exclusions, retention, accessible keys and storage location. For PostgreSQL verify a base backup and continuous archived WAL on the required timeline.

**Acceptance.** Reject gaps and partial backups. Inventory is provisional until an isolated restore verifies contents.

### Lab 13 — Clean-room restore

Repeat [Chapter 092](../19-enterprise-reliability-disaster-recovery/092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md)’s dedicated ConfigMap exercise using gitops-dr-lab and gitops-dr-restored with its original checks. Explicitly restrict source namespace and resource kinds, exclude cluster resources and verify the destination is isolated. Namespace mapping only changes the destination.

**Acceptance.** Verify exact marker contents and inspect warnings, skipped objects and collisions. This exercise cannot certify volume or database restoration.

### Lab 14 — Database consistency and fencing

Recover the synthetic database on independent storage without application access. Compare ordered IDs, amounts, canonical hashes and invariants with an independent ledger. Verify the former primary cannot accept writes on reconnect, then finish replay and repeat consistency checks.

**Acceptance.** Require a confirmed fence, acceptable recovery point, resolved acknowledgements and independent data-owner approval. A network timeout or a role label is insufficient.

### Lab 15 — Regional recovery dry run

Rebuild the isolated secondary with pinned infrastructure, signed Git and OCI artifacts and independent identity. Check capacity, private routing and read-only operations.

**Acceptance.** Report rebuild duration and checkpoint evidence. Without actual interruption, promotion and recovered client traffic, leave end-to-end recovery time unmeasured.

### Lab 16 — Synthetic traffic cutover

After A1–A7 and separate promotion approval, verify exactly one writer. Move only synthetic clients through the approved private route. Confirm site identity, authentication, create/read, duplicate suppression and downstream processing.

**Acceptance.** Measure through sustained success. Record promotion and client timestamps separately. If promotion is ambiguous, block writes and inspect actual roles before retrying.

### Lab 17 — Failback and rollback

Keep the original site fenced during reseeding from the current authority. Quiesce writes, drain outstanding work, fence the current writer and verify final replay and parity. Obtain new approval before reversing roles.

**Acceptance.** Verify former-writer denial, one active writer and durable client results before restoring the original route. Preserve the current authority if parity cannot be established before the switch.

### Lab 18 — Blind game day and report

Let the safety officer choose a previously rehearsed scenario. Responders diagnose without knowing the cause. The safety team must know the exact target, expiry and recovery path.

**Acceptance.** Record detection, handoff acknowledgement, containment and recovery. Attach evidence from the complete campaign to the scorecard. One scenario cannot establish every gate.

## 8. Twenty troubleshooting scenarios

| # | Failure mode | First evidence | Containment and recovery |
|---|---|---|---|
| 1 | SLO alert not firing | Counter freshness and rule evaluation | Stop injection and verify the entire paging route |
| 2 | Pod restart storm | Termination reason and probe failures | Remove fault and confirm stable restart counts and requests |
| 3 | PDB blocks node drain | Allowed disruptions and unavailable replicas | Restore capacity and retry approved eviction without bypass |
| 4 | Secondary AZ no capacity | Scheduler events, quota and volume topology | Hold shift until placement and load checks pass |
| 5 | Git provider outage | DNS, TLS and uncached repository fetch | Freeze releases and verify retrieval after repair |
| 6 | Git mirror stale | Approved commit versus mirror tip | Block sync until history and signer checks pass |
| 7 | Registry image missing | Registry manifest response and platform | Restore exact digest and verify a cold pull |
| 8 | Artifact signature invalid | Signer, digest and trust policy | Quarantine artifact and verify an approved replacement |
| 9 | Argo CD repo-server OOM | Termination status and peak render memory | Bound parallelism and rerun representative renders |
| 10 | Controller reconciliation backlog | Oldest queued change per shard | Recover connectivity and verify affected targets converge |
| 11 | CoreDNS outage | Configured resolver endpoints and upstream errors | Restore resolution and test uncached internal and external queries |
| 12 | Ingress certificate expired | Certificate chain served for each hostname | Renew and verify each address with TLS validation |
| 13 | ExternalSecret provider denied | Provider audit principal and refresh conditions | Restore narrow grants and verify process adoption |
| 14 | KMS key unavailable | Key state, region and recovery identity | Test authorized decryption with a synthetic marker |
| 15 | CPU throttling overload | CPU limits, throttled periods and latency | Reduce load and retest with appropriate capacity |
| 16 | Velero backup incomplete | Missing items, warnings and volume results | Reject the backup and validate a complete replacement |
| 17 | Volume restore unsupported | Driver, snapshot class and destination support | Use a tested alternate restore and check content |
| 18 | Database PITR inconsistent | WAL chain, timeline and ledger boundary | Quarantine recovery and repeat from a known consistent point |
| 19 | Old writer not fenced | Storage authority and reconnect behavior | Block promotion and require an independently enforced fence |
| 20 | Failback causes data divergence | Divergent commits and active client routes | Stop writes, preserve both histories and reconcile under data-owner control |

## 9. Eight operational runbooks

For each runbook preserve incident ID, owner, UTC timeline, approved actions, signed release identity, observed impact, rollback decision and independent recovery checks.

### RB-01 Declare and contain

**Trigger and procedure:** Incident commander verifies service impact, change authorization, SLO, scope, on-call roles and stop criteria; pause deployments.

### RB-02 Platform fault response

**Trigger and procedure:** Identify Pod/node/AZ/control-plane issue, verify PDB and available capacity, restore replicas safely and recheck synthetic transaction.

### RB-03 Git and artifact outage

**Trigger and procedure:** Preserve current workloads, verify signed mirror commit and image digest, recover trusted source without bypassing policy.

### RB-04 Argo CD reconciliation failure

**Trigger and procedure:** Check controller, repo-server, Git credentials and Application diff; recover convergence without uncontrolled pruning.

### RB-05 Secrets, DNS and network outage

**Trigger and procedure:** Validate identity, KMS, resolver, ingress and network policy; restore approved dependency while preserving audit evidence.

### RB-06 Restore stateful service

**Trigger and procedure:** Select DB-consistent restore point, restore in isolation, compare checksums, fence old primary, verify final replay and follow Lab 14 before any promotion.

### RB-07 Regional cutover and failback

**Trigger and procedure:** Authorize route change only after secondary service and data pass; compare recovery measurements with both objectives and require Lab 17 before failback.

### RB-08 Game-day closure

**Trigger and procedure:** Stop injections, confirm steady state, publish timeline, scores, root causes, remediation owners, deadlines and retest.


## 10. Fault-injection test matrix

| Experiment | Primary SLI | Required recovery proof |
|---|---|---|
| Pod loss | Request success and latency | Replica restored and transaction passes |
| Node/AZ impairment | Availability and scheduling | Measured service continuity and replacement placement under actual disruption |
| Git outage | Reconciliation age | Trusted mirror and expected Git revision |
| Registry outage | Image availability | Verified cold pull of the approved immutable image digest |
| Argo CD failure | Reconciliation lag | Desired/live convergence |
| DNS/ingress outage | Endpoint availability | TLS, routing and user journey |
| Secrets/KMS outage | Authentication success | Restored workload identity, no leak |
| Capacity saturation | p95 latency and error budget | Load reduction and stable service |
| Backup restore | RPO and data checksums | Consistent recovered transactions |
| Regional cutover | RTO and availability | Secondary service and single writer |
| Failback | Data consistency | Safe authoritative reverse promotion |

## 11. Reliability acceptance scorecard (100 points)

| Category | Points |
|---|---:|
| Game-day safety and change control | 15 |
| Baseline SLO and independent telemetry | 10 |
| Application/node/AZ fault resilience | 15 |
| Git/OCI/Argo CD dependency recovery | 15 |
| Identity/network/capacity recovery | 10 |
| Backup restore and data integrity | 15 |
| Regional failover, fencing and failback | 15 |
| RCA, communications and retest | 5 |
| **Total** | **100** |

**Pass:** 90/100 or more and all mandatory gates A1–A8. A split-brain possibility, unsafe injection, missing backup proof, failed synthetic transaction or unmeasured RPO/RTO automatically fails the exercise.

Award points only for fully demonstrated categories. A recorded breach of either recovery objective fails A8. Missing evidence blocks acceptance. Preserve failed attempts and distinguish unexecuted tests from observed failures.

## 12. Incident/game-day evidence template

```text
Game-day ID / change approval:
Environment / approved Kubernetes context:
Incident commander / safety officer / DB owner:
Scenario / hypothesis / blast radius:
Baseline SLO and synthetic checks:
Evidence class / automatic expiry / fault removal UTC:
Fault start UTC / first impact UTC / alert UTC / declaration UTC:
Last possible write UTC / checkpoint UTC / promotion UTC:
First successful transaction UTC / stable recovery UTC:
Git revision / OCI digest:
Backup ID / DB recovery point / checksums:
Writer fencing and promotion evidence:
Primary/secondary endpoint verification:
Observed RTO / observed RPO / error-budget use:
Rollback/failback and cleanup:
Final score / mandatory gates:
RCA / corrective actions / owners / due dates:
Approvers / next drill:
```

## 13. Cleanup and definition of done

Stop all injections and confirm removal. Verify the approved active Git revision, one authoritative writer, client routes and durable transactions. Return traffic to the original site only after verified failback. Remove only disposable resources under the retention policy. Preserve the last good backup and redacted evidence.

The final project is ready for [Chapter 100](100-enterprise-gitops-final-assessment-production-readiness-review-end-to-end-graduation-capstone.md) only when the team can reproduce its recovery workflow, explain observed failure modes, measure RPO/RTO, close critical safety gaps and present an auditable resilience report.

### Primary references

- [Inspect a kubeconfig locally](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Velero resource filtering](https://velero.io/docs/main/resource-filtering/)
- [Velero restore behavior](https://velero.io/docs/main/restore-reference/)
- [PostgreSQL point-in-time recovery](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [PostgreSQL failover and fencing](https://www.postgresql.org/docs/current/warm-standby-failover.html)
- [SLO burn rates](https://sre.google/workbook/alerting-on-slos/)
- [Recovery planning and objectives](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [Kubernetes resource metrics](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)

---

[← Previous · 098](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md) · [GitOps index](../README.md) · [Next · 100 →](100-enterprise-gitops-final-assessment-production-readiness-review-end-to-end-graduation-capstone.md)
