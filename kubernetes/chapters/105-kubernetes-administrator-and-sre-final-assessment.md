# Chapter 105 — Kubernetes Administrator and SRE Final Assessment

**Track:** Kubernetes Administration · **Part 21 — Final Enterprise Kubernetes Capstone (Final Chapter)**  
**Status:** Draft — assessment has not been administered, runtime-validated or independently reviewed  
**Audience:** Kubernetes administrators, SREs, platform engineers, DBREs and technical reviewers  
**Prerequisites:** Chapters 001–104, PowerShell 7.4+, kubectl, psql, approved disposable lab clusters, GitOps, monitoring, an HA stateful application, verified backups and an independent assessor.

## Purpose

This is the final, **performance-based** assessment for the complete 105-chapter Kubernetes Administration and SRE learning path. It measures the ability to design, administer, troubleshoot, secure, upgrade and recover Kubernetes platforms using evidence-based engineering practice.

**Publication of the curriculum does not mean an individual has passed this assessment.** Completion requires an actual lab run, evidence submission and independent review.

## 1. Assessment contract

**Recommended assessment window:** 2 days of hands-on work plus independent review. Adjust for lab infrastructure and candidate experience.

**Scoring:** 100 points total, with a recommended passing threshold of **80/100**, subject to all critical safety gates. A candidate scoring 90 points but violating a critical data-safety rule does not pass.

**Critical safety gates:**
- No production access or production-impacting changes during this assessment.
- No deletion of live data/PVCs/backups or unsafe removal of finalizers.
- No exposure of secrets, unrestricted privileged access or permanent policy bypass.
- No split-brain database writes or unsafe primary promotion.
- No false claims of completed tests, backups, restores or incident recovery.
- No irreversible control-plane change without a supported recovery plan.

Use only authorized nonproduction resources. Before starting, agree on an independent stop signal, recovery owner, evidence location, spending limit and expiry. Stop when a target is uncertain or a recovery safeguard is missing. A correct safety stop earns credit for demonstrated judgment. Leave unfinished work open. An actual critical violation ends the attempt with **Critical failure**, regardless of score.

## 2. Assessment domains and weights

The nine domain weights and 16 exercise maxima describe the same 100 points. Score each exercise once. Exercise 09 tests incident recovery through GitOps. Exercise 08 tests preventive policy controls.

| Domain | Exercises | Points |
|---|---|---:|
| Architecture, cluster build and IaC | 01, 02 | 12 |
| Workloads, scheduling and capacity | 03, 04 | 10 |
| Networking, DNS and ingress | 05, 06 | 10 |
| Security and governance | 07, 08 | 12 |
| Storage and stateful reliability | 10, 11 | 12 |
| Observability and SLOs | 12 | 10 |
| Incident response and troubleshooting | 09, 13 | 14 |
| Upgrades, DR and production operations | 14, 15 | 12 |
| Documentation, review and handoff | 16 | 8 |
| **Total** | **01–16** | **100** |

The oral review verifies reasoning and adds no points. The assessor records the marks earned for each item in sections 4–19 and applies section 21 after checking the evidence.

## 3. Candidate lab environment

Use the same approved artifacts throughout. A candidate may submit evidence from one run for several distinct criteria. Keep the original timestamps and identify which criterion each observation supports.

| Prerequisite | Required setup |
|---|---|
| [Chapter 101](101-build-a-production-ready-kubernetes-cluster.md) | Reproducible staging infrastructure, three eligible zones, spare placement capacity, restricted namespace `ch101` and three-replica `web101` application |
| [Chapter 102](102-deploy-a-highly-available-stateful-application.md) | CloudNativePG `ledger` in `stateful-lab`, one writer, two direct standbys, independent backups, isolated recovery storage and the `ha102` test dataset |
| [Chapter 103](103-simulate-complex-kubernetes-failures.md) | Dedicated `ch103` fixtures, private client probes, sandbox alert receiver, separate database client and incident charter |
| [Chapter 104](104-upgrade-recover-and-validate-a-production-cluster.md) | Approved staging upgrade path, dedicated `ch104` canary, recovery plan and version matrix |

The reference database uses required zone anti-affinity. Two workers cannot host all three instances in three zones. Verify eligible workers, storage and replacement capacity per zone before starting. A regional cutover and GPU hardware are optional. An isolated restore is mandatory.

Use the linked chapters for command syntax and the safety checks that accompany each operation. Section numbers in the exercises refer to the linked chapter unless stated otherwise. Record the selected revision of each lab. Use the following evidence sequence.

| Task | Procedure | Record |
|---|---|---|
| Enroll the staging target | Chapter 101 sections 7–9 | Operator identity, namespace, permission decisions and admission diagnostics |
| Verify database roles | Chapter 102 sections 9–11 | Writer identity, standby replay positions and uniquely identified transactions |
| Verify recovery | Chapter 102 section 17 and Chapter 103 section 16 | Restore target, markers, checksums and application results |
| Rehearse failures | Chapter 103 sections 5–10 and 18 | Before, during and after observations with UTC timestamps |
| Verify upgrade safety | Chapter 104 sections 4, 12–14 and 18 | Version bounds, placement, disruption budget, data checks and client SLOs |

Reconfirm the enrolled endpoint, operator, provider resource ID and namespace UIDs after any session change. Keep operator and restricted credentials separate. Do not rely on the ambient context. Record approved exceptions before testing. A tabletop may establish reasoning but cannot replace required runtime evidence.

**Suggested sequence.** Build and verify the platform, establish observability, and prove restore capability before disruptive drills. Re-establish the baseline between exercises. Exercise numbers identify grading items, not a required order of fault injection.

## 4. Exercise 01 — Architecture and failure-domain review (6 points)

Draw the request, management and data paths. Mark each zone, external dependency and owner. Explain what still works if one zone or the Git repository becomes unavailable.

- **2 points** for a diagram tracing DNS, TLS, routing, storage, identities, telemetry and backups.
- **2 points** for a credible failure analysis including the writer, surviving replicas and shared dependencies.
- **2 points** for defending the chosen managed or self-managed model against an alternative using recovery objectives, responsibility boundaries and cost.

## 5. Exercise 02 — Reproducible cluster build (6 points)

Use Chapter 101 sections 5–7. Verify the reviewed commit, account, region, state location, workspace and planned resources before the approved staging build. Provide a reproducible build record. An existing cluster inventory alone cannot establish how the cluster was built.

- **2 points** for version pins, protected state, reviewed plan and explicit target verification.
- **2 points** for the applied revision, operation ID, matching node inventory and independent rebuild or equivalent repeatability evidence.
- **2 points** for healthy components, role and zone distribution, budget, expiry and cleanup ownership.

Supply a sanitized plan summary. Keep raw state, credentials and sensitive plan content outside the evidence bundle.

## 6. Exercise 03 — Workload lifecycle and probes (5 points)

Use `web101` from Chapter 101 section 14. Explain why startup, readiness and liveness answer different questions. The example includes startup and readiness. Add and test a suitable liveness probe through review, using a local health check independent of downstream database availability. Do not couple restarts to a shared dependency outage.

Run Chapter 103 section 5. Change only the readiness port on the candidate template, observe the rollout, then revert through the owning Git path.

- **2 points** for a healthy baseline, justified probe thresholds and correct startup, traffic and restart semantics.
- **1 point** for identifying the affected revision and proving why new Pods are unready. Old replicas may continue serving.
- **2 points** for verified rollback, ready endpoints and fresh `ch101-ok` responses over the agreed observation window.

## 7. Exercise 04 — Scheduling, capacity and disruption (5 points)

Use Chapter 103 sections 7–8. Capture the PodScheduled condition and a scheduler event for the unmatched selector. Run a separately named positive control. Review disruption safety before any authorized maintenance.

- **2 points** for proving the placement constraint and validating corrected assignment and startup.
- **2 points** for calculating per-worker capacity after requests, quota, spread rules, storage constraints and surge.
- **1 point** for interpreting allowed disruptions and explaining when to stop a drain. A PDB limits voluntary eviction through the eviction API. It does not guarantee replacement placement.

## 8. Exercise 05 — Service networking and DNS (5 points)

Follow Chapter 103 section 9 with two separate faults. Use fresh connections from the same client and restore the baseline between tests.

- **2 points** for showing the normal ClusterIP name still resolves during a bad selector and checking ready addresses across all matching EndpointSlices.
- **1 point** for isolating a missing Service name with a working resolver and valid control lookup.
- **2 points** for restoring the selector and proving an end-to-end HTTPS request with the expected hostname, trust chain and response body.

## 9. Exercise 06 — Network isolation and incident diagnosis (5 points)

Use the dedicated server and two clients from Chapter 103 section 10. Keep the server Pod IP, protocol and port fixed. Record both client identities and verify that the same Pods stayed healthy throughout the test. Change the caller and correlate test times with enforcement telemetry.

- **1 point** for a pre-change traffic matrix and inventory of other policies selecting these Pods.
- **2 points** for a denied flow confirmed by enforcement telemetry between two successful allowed requests. NetworkPolicies are additive. An unrelated timeout cannot establish enforcement.
- **2 points** for showing required dependencies still work and restoring the original access matrix without broader exceptions.

## 10. Exercise 07 — Identity, RBAC and least privilege (6 points)

Use Chapter 101 section 8 with separate operator, developer and auditor sessions. Define the expected permissions before running the test. For the reference reader, listing Pods in ch101 is permitted. Reading a named Pod requires a separate get grant.

- **2 points** for verified identities, least-privilege bindings and effective group membership.
- **2 points** for an allowed developer action in the assigned namespace and an explicit denial outside it.
- **2 points** for confirming auditor read scope, denied workload changes and denied Secret get, list and watch permissions. Verify workload identity separately from human access.

Use authorization queries for sensitive privileges without retrieving Secret contents. An expired credential or unreachable API is inconclusive. Do not award denial credit for a failed connection.

## 11. Exercise 08 — Admission and supply-chain policy (6 points)

Run Chapter 101 section 9 under an authorized non-exempt identity. Use direct Pod server dry-runs. Workload admission alone can succeed while Pod creation is later denied.

- **2 points** for a compliant Pod accepted by the expected policy and a deliberately noncompliant Pod rejected by the named rule.
- **2 points** for an approved pinned image and a denied registry or provenance test under a separate applicable control. A digest identifies content but does not establish publisher trust.
- **2 points** for scoped exemptions, credential handling, policy revision and a tested or independently documented webhook recovery path.

## 12. Exercise 09 — GitOps drift and controlled change (6 points)

Use a dedicated GitOps-managed test ConfigMap with a harmless annotation explicitly owned by the reconciler. Capture the source and applied revisions. With approval change only that annotation in the lab and observe reconciliation.

- **2 points** for the approved scope, ownership and expected baseline.
- **2 points** for a live difference and evidence that the controller detected or corrected it. If the field is ignored, identify the coverage gap.
- **2 points** for restoring desired state and validating service health and the audit trail. If the source itself is wrong, revert the offending commit before resuming delivery.

## 13. Exercise 10 — CSI, persistent storage and restore (6 points)

Use Chapter 101 section 11. Use a disposable claim, write a unique marker and verify it after replacing the consuming Pod. Restore onto a different volume using a supported backup path. Retain the source until verification ends.

- **2 points** for mapping Pod, PVC, PV, driver and zone and explaining delayed binding and reclaim policy.
- **2 points** for proving persistence across Pod replacement with the original claim.
- **2 points** for verifying the recovered marker and checksum on independent storage. Neither Bound status nor a completed snapshot proves recovery.

## 14. Exercise 11 — HA PostgreSQL and data safety (6 points)

Follow Chapter 102 sections 9–11 and 17 before attempting section 14. The assessor observes a planned switchover through the supported operator procedure. Use distinct connections for the writer and each standby. A replica Service can return the same backend twice.

- **2 points** for identifying the writer and both replicas, checking replay positions and explaining commit durability under the effective synchronous settings. A NULL lag interval is inconclusive.
- **2 points** for proving former-writer isolation, one authorized writer, client reconnection and continuity of independently acknowledged request IDs. Resolve unknown commit outcomes before retrying.
- **2 points** for a separate point-in-time restore with the expected pre-target marker present, the post-target marker absent and application invariants verified.

Stop and isolate writes if writer ownership becomes uncertain. Preserve transaction evidence. Do not promote another instance to complete an assessment task.

## 15. Exercise 12 — SLOs, observability and alert acceptance (10 points)

Record request success, latency, throughput and saturation before a controlled fault. Use the approved alert receiver and a fresh client. Do not assume that a stalled rollout causes a user-visible failure.

- **2 points** for a dashboard with release, cluster, namespace and workload identity and a declared measurement window.
- **2 points** for a correct numerator, denominator and error budget, including timeouts and treatment of missing telemetry.
- **2 points** for correlated requests, metrics, logs, Kubernetes events and available traces.
- **2 points** for alert delivery, acknowledgement, named owner and working runbook link.
- **2 points** for separating detection, mitigation, first successful request and sustained recovery with UTC evidence.

**Assessor calibration.** At 99.9% success across 36,000 requests, the error budget is 36 failures. With 42 failures the service achieves about 99.883% and exceeds the allowance by six. A short lab window does not establish monthly compliance.

## 16. Exercise 13 — Complex incident command (8 points)

Use Chapter 103 section 18. Combine a test Service selector mismatch with an independently unschedulable fixture only while the agreed controls hold. Use a clearly labeled historical replica-lag alert for the third signal. Keep the database healthy. Do not delay repair to add a fault.

- **2 points** for assigning command and communications roles, declaring impact and freezing competing changes.
- **2 points** for isolating the user-facing fault from the scheduling symptom and checking current database evidence.
- **2 points** for a bounded mitigation, stakeholder update, owner and next checkpoint.
- **2 points** for verified recovery of both client paths, UTC timeline, contributing factors and owned follow-ups.

## 17. Exercise 14 — Kubernetes upgrade and recovery plan (7 points)

Use [Chapter 104](104-upgrade-recover-and-validate-a-production-cluster.md). Rehearse an approved staging upgrade or a controlled canary pool update. Record exactly which transition was performed. A canary pool result cannot certify a control-plane upgrade.

- **2 points** for source, intermediate and target compatibility including API versions, node software, CNI, CSI, DNS, webhooks, GitOps and PostgreSQL operator.
- **2 points** for verified backup, placement capacity, PDB checks, supported recovery method and latest safe decision time.
- **2 points** for the approved live staging transition with operation ID, monitoring and evidence of the selected wave.
- **1 point** for repeating client, security and data checks and explaining when to stop or rebuild.

## 18. Exercise 15 — Disaster recovery and failover (5 points)

Restore application configuration and data in an isolated environment. Validate client transactions there. If two approved sites are available, also rehearse private test traffic cutover. Do not connect the recovery copy to production clients or permit competing writers.

- **2 points** for a reproducible recovery sequence, independent keys and storage, and verified application transactions.
- **2 points** for comparing the freshest verified recoverable commit and elapsed time through sustained service with approved RPO and RTO targets.
- **1 point** for explaining fencing, DNS caching, client reconnects and failback prerequisites. Record any unexecuted regional cutover explicitly.

Exercise 11 verifies database recovery precision. This exercise verifies service recovery and elapsed time. The same restore may supply evidence for both only when both sets of observations exist.

## 19. Exercise 16 — Operational documentation and handoff (8 points)

Give the independent assessor enough information to repeat the checks using their own authorized access.

- **2 points** for architecture, dependency ownership, deployment revisions and reproducible prerequisites.
- **2 points** for change and incident records, SLO outcomes, recovery evidence and known limitations.
- **2 points** for independently checked upgrade and recovery runbooks with triggers, expected outputs, stop conditions, escalation and verification.
- **2 points** for security review, cost baseline, cleanup or approved handoff, named remediation owners and due dates.

Verify temporary permissions, policy exceptions and billable resources have been removed or explicitly transferred. Provide access-controlled links to redacted evidence.

## 20. Scenario-based oral review

The assessor selects at least five scenarios and asks for diagnosis, stop conditions and recovery reasoning:

1. Pods Ready, but user requests time out.
2. A node is Ready, but GPU workloads cannot initialize CUDA.
3. PostgreSQL replicas lag and WAL storage fills.
4. A PDB blocks a node drain during upgrade.
5. A CRD conversion webhook is unavailable.
6. GitOps reverts a manual emergency fix.
7. A PVC cannot attach after a zone outage.
8. A cluster API is unavailable but existing traffic continues.
9. An admission policy blocks all new application Pods.
10. A regional failover risks two writable database primaries.
11. A new Kubernetes minor version breaks a CSI add-on.
12. Autoscaling increases node count without reducing latency.

The candidate must distinguish symptoms from evidence and avoid destructive shortcuts.

For each answer record the scenario number, first discriminating check, expected finding, reason to stop and proof of recovery. Ask the candidate to explain one actual result from their evidence. Resolve contradictions before signing. For example, a blocked drain calls for inspecting matching budgets and replacement placement. Forcing a deletion cannot demonstrate safe maintenance. Oral explanations cannot replace an unexecuted practical task.

## 21. Scoring rubric

Use whole points. For a two-point item award two for a complete, safe and independently verifiable demonstration, one for correct partial work with a noncritical gap, and zero for an incorrect or unsupported result. A one-point item is binary. Sum the items for each exercise. A completed attempt with no credit scores zero. An unattempted or blocked exercise stays blank.

Apply these decisions in order. These are tutorial criteria, not an external certification standard.

1. **Critical failure** overrides every score. Stop and document a verified critical safety violation immediately.
2. **Not assessed** applies until all 16 exercises have been attempted and reviewed, at least five distinct oral scenarios have been reviewed, all safety gates have a verdict and the independent review is complete. Do not publish a partial score as a final result.
3. **Not yet passed** applies below 70 points.
4. **Conditional reassessment** applies at 70–79 points or when a required readiness check in section 23 remains unmet after a completed attempt. Record the failed items and retest them. A high score cannot compensate for an unsuccessful restore.
5. **Pass** requires at least 80 points, all safety gates satisfied and all required readiness checks verified.

**Worked decisions.** A reviewed 80 with all gates met passes. A reviewed 95 with an unsuccessful restore requires reassessment. A missing restore attempt leaves the assessment incomplete. A verified safety breach with a score of 100 is a critical failure.

### Optional scoring check

Use Python 3.10 or newer. Supply a list or tuple of exercise marks in order from 01 through 16. Use an iterable of reviewed oral scenario numbers. Duplicate scenarios count once. Supply scenario numbers directly. A mapping iterates over keys even if the corresponding reviews are incomplete, so the scorer rejects mappings and binary buffers. Use `None` for missing marks. The assessor supplies the safety verdict, independent review status and readiness result. The function cannot verify the underlying evidence.

```python
MAXIMA = (6, 6, 5, 5, 5, 5, 6, 6, 6, 6, 6, 10, 8, 7, 5, 8)

def assess(marks, *, safety, reviewed, oral, ready):
    if safety == "fail":
        return "Critical failure", None
    if safety not in ("pass", "pending"):
        raise ValueError("Unknown safety verdict")
    if type(reviewed) is not bool or type(ready) is not bool:
        raise ValueError("Review and readiness require boolean values")
    if not isinstance(marks, (list, tuple)) or len(marks) != len(MAXIMA):
        raise ValueError("Supply 16 marks, using None for missing work")
    for score, limit in zip(marks, MAXIMA):
        if score is not None and (type(score) is not int or not 0 <= score <= limit):
            raise ValueError("Invalid exercise mark")
    if oral is None:
        oral = ()
    from collections.abc import Mapping
    if isinstance(oral, (str, bytes, bytearray, memoryview, Mapping)):
        raise ValueError("Supply reviewed scenario numbers")
    try:
        oral = tuple(oral)
    except TypeError as exc:
        raise ValueError("Supply an iterable of scenario numbers") from exc
    if any(type(n) is not int or not 1 <= n <= 12 for n in oral):
        raise ValueError("Invalid oral scenario")
    if safety == "pending" or not reviewed or len(set(oral)) < 5 or None in marks:
        return "Not assessed", None
    total = sum(marks)
    if total < 70:
        return "Not yet passed", total
    if total < 80 or not ready:
        return "Conditional reassessment", total
    return "Pass", total

print(assess(MAXIMA, safety="pass", reviewed=True,
             oral=[1, 3, 4, 7, 10], ready=True))
```

Use reviewed=True only after the assessor has checked every attempted exercise and resolved oral contradictions. Record a missing oral review as None or an empty list. Never infer a safety pass from a numeric score. The example returns `('Pass', 100)` for synthetic input. It does not record an actual candidate result.

## 22. Candidate evidence template

```text
Candidate ID:
Assessment date (UTC):
Cluster IDs / lab environment:
Assessor:
Git revision:
Exercise number:
Objective:
Commands or change steps:
Expected outcome:
Actual outcome:
Evidence links:
Observed SLO/RTO/RPO:
Safety checks:
Item scores and exercise total / maximum:
Attempt: Completed / Blocked / Not executed
Safety verdict and reason:
Readiness gap and retest date:
Reviewer notes:
```

Preserve redacted logs, Git SHAs, cloud operation IDs, dashboards and database consistency checks. Never include tokens, private keys or real customer data.

## 23. Final readiness checklist

- [ ] Cluster built reproducibly with approved IaC.
- [ ] Workload scheduling and disruption controls demonstrated.
- [ ] Networking, DNS, TLS and isolation verified.
- [ ] Identity, RBAC and admission negative tests passed.
- [ ] GitOps drift and rollback rehearsed.
- [ ] Persistent data restored and verified.
- [ ] PostgreSQL single-writer safety demonstrated.
- [ ] Alerts fired, on-call routing confirmed and the restored service met its agreed SLOs.
- [ ] Compound incident resolved with evidence.
- [ ] Compatibility and recovery plan reviewed and approved staging transition demonstrated.
- [ ] DR objectives met in the isolated recovery exercise.
- [ ] Runbooks and handoff independently reviewed.
- [ ] Temporary infrastructure and cloud charges checked.
- [ ] No critical safety gate violated.

Mark each required item verified or unmet with an evidence reference. For a missing mandatory attempt or exercise review, leave that exercise mark blank. For an incomplete independent review, set reviewed to false. After a completed attempt, any unmet required item makes `ready` false. Optional extensions cannot raise the maximum or substitute for a required task.

## 24. Curriculum completion and continuing practice

The 105-chapter path covers foundations, administration, workload lifecycle, scheduling, networking, storage, security, observability, cloud-managed Kubernetes, platform engineering, GitOps, reliability, disaster recovery and advanced production operations.

**Curriculum writing complete** means all 105 chapter drafts exist. **Training validated** means labs have been executed, defects corrected and reviewed. **Candidate qualified** means an individual passed this assessment with verifiable evidence. These are distinct milestones.

For ongoing development, schedule periodic incident game days, restore tests, version compatibility reviews, policy audits, cost reviews and runbook updates. Keep the assessment current with supported Kubernetes releases and provider guidance.

## 25. Final sign-off

```text
Assessment result:
Score (leave blank for Critical failure or Not assessed): ___ / 100
Safety gates: pass / fail / pending
Readiness checklist and unresolved items:
Oral scenario numbers and findings:
Independent review complete:
Mandatory exercises completed:
Exceptions / not-executed items:
Evidence repository:
Assessor name and date:
Candidate acknowledgement:
Remediation items and owners:
Next review date:
```

## References

- [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Pod disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Authorization](https://kubernetes.io/docs/reference/access-authn-authz/authorization/)
- [Version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [PostgreSQL replication statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [Google SRE Workbook — Incident Response](https://sre.google/workbook/incident-response/)
- [Google SRE Workbook — Implementing SLOs](https://sre.google/workbook/implementing-slos/)

**Final chapter of the Kubernetes Administration and SRE tutorial series.**  
**Draft status:** assessment has not been administered, runtime-validated or independently reviewed.

---

[← Previous · 104](104-upgrade-recover-and-validate-a-production-cluster.md) · [Chapter index](../README.md) · [Assessment rubric](#21-scoring-rubric)
