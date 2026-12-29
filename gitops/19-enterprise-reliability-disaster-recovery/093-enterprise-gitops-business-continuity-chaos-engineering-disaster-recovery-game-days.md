# Chapter 093 — Enterprise GitOps Business Continuity, Chaos Engineering and Disaster Recovery Game Days

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 19:** Enterprise Reliability, Disaster Recovery and Resilience  
**Chapter:** 093 / 100  
**Audience:** SRE, Platform Engineering, DBRE, Incident Command, Security and Release Engineering

> **Mandatory safety:** All fault injection is restricted to an approved disposable staging environment. Do not disrupt production DNS, databases, identity, Argo CD, shared nodes or customer traffic. Game-day scenarios are educational examples; operator approval and tested rollback are required.

## 1. Learning objectives

Design a business continuity plan (BCP) spanning people, processes, dependencies and technical recovery; apply hypothesis-driven chaos engineering; construct measurable game days; demonstrate incident coordination, safe fault containment, RTO/RPO evidence, recovery and failback; and score operational readiness.

## 2. Business continuity versus disaster recovery

Business continuity includes alternative operational procedures, communications, staffing, vendors, customer commitments, release freezes and manual workarounds. Disaster recovery is the technical restoration of systems and data. High availability minimizes interruptions within a failure domain. Chaos engineering tests resilience hypotheses under controlled, bounded faults.

A successful Argo CD sync does not prove business continuity: the app may still be unavailable, its data stale, or its users unable to authenticate. Test an actual business transaction.

### Worked continuity plan

A synthetic order service loses access to its database. The business owner authorizes read-only order history only when its freshness is known and displayed. Otherwise show an unavailable status. Suspend confirmations until durable writes are verified.

| Decision | Owner | Evidence |
|---|---|---|
| Activate fallback | Incident commander and business owner | Impact start, affected functions and agreed maximum interruption |
| Record deferred requests | Operations lead | Approved independent queue, unique request IDs, expiry and capacity |
| Stop intake | Safety officer | Queue full, ambiguous acknowledgement, compromised access or loss of monitoring |
| Resume processing | Data lead | One proven writer, deduplicated replay and reconciled request ledger |
| Return to normal | Business owner | Verified client transaction, cleared backlog and accepted residual risk |

If a durable independent queue is unavailable, reject new requests explicitly. Never report an uncommitted order as accepted. Rehearse a responder handoff and a vendor outage using an offline copy of the contact list. Agree how long the fallback can operate before escalation.

## 3. Architecture and failure-domain model

```text
Business service + user journeys + SLOs
           |
   Incident command / BCP
           |
  Git + CI + registry + identity
           |
  Argo CD / Kubernetes / network
           |
  Stateful DB + secrets + storage
           |
  Traffic routing + user verification
           |
  Independent telemetry and evidence
```

Model independent and correlated failure domains: process, pod, node, AZ, region, cloud account, Git provider, identity provider, secrets provider and external dependencies. Include shared services that can make a multi-region architecture fail together.

## 4. Game-day operating model

**Hypothesis:** a specific fault should not violate a defined business SLO, or should recover within an approved RTO.  
**Steady state:** baseline error rate, latency, successful transactions, Argo CD reconciliation delay, replica lag and service availability.  
**Injection:** a narrowly scoped, reversible fault with an owner, maximum duration and independent safety monitor.  
**Observation:** compare steady state against fault-period and recovery metrics.  
**Recovery:** execute the documented runbook and verify user-facing transactions, not merely healthy Pods.  
**Learning:** publish evidence, corrective actions and next drill.

### Example hypothesis and stop conditions

For an isolated Git dependency drill, collect ten minutes of baseline data with one synthetic client transaction every ten seconds. Require all 60 checks to succeed. Test an uncached approved revision against an unavailable mock Git endpoint. Expect a comparison alert within 90 seconds and uninterrupted existing client traffic. Restore the endpoint as soon as the alert fires. Stop at 90 seconds if detection fails. Configure an independent 120-second maximum fault lifetime and test its expiry in advance.

Abort immediately on a failed or missed client check, unexpected target, lost safety signal or uncertain data integrity. Confirm fault removal even if the injector exits. Require convergence to the approved revision within five minutes of removal and twelve consecutive successful ten-second checks. A missed detection deadline fails the drill even if recovery succeeds. These limits are illustrative and specific to this scenario.

### Safety guardrails

- Confirm cluster context, namespace, ownership, workload labels, approvals and rollback before touching resources.
- Prefer simulation and tabletop exercises before real injection; use disposable resources and synthetic data.
- Predefine stop thresholds for errors, latency, data loss, blast radius and unexpected dependencies.
- Keep a safety officer independent from the injector; stop immediately if observability is lost.
- Do not test database failover without fencing guarantees, or delete the only viable backup.
- Never use production secrets or tokens in captured evidence.

## 5. Scenario selection and maturity ladder

| Level | Exercise | Required proof |
|---|---|---|
| 0 | Tabletop and dependency mapping | Owners, runbooks, communications |
| 1 | Synthetic endpoint failure | Alerting, containment, recovery |
| 2 | Disposable Pod/node failure | Placement and SLO evidence |
| 3 | Isolated dependency outage | Graceful degradation and retry |
| 4 | Clean-room restore | Verified data and GitOps bootstrap |
| 5 | Staging regional recovery | Fencing, cutover and failback |
| 6 | Coordinated staging exercise | Independent stop, fallback operations and verified handoff |

Advance only when the prior level is demonstrably safe and repeatable.

## 6. Preflight for hands-on labs

Use jq and supply MGMT_SERVER and LAB_SERVER as exact approved HTTPS endpoints. Save this helper as game-context.sh in a trusted directory. Run each later Bash block separately from that directory. Use a single trusted kubeconfig and context names from approved inventory. Supply the kube-system UID of each cluster as MGMT_UID or LAB_UID and the workload namespace UID as LAB_NS_UID. Verify the cloud account, API endpoint, TLS trust and operator independently. Use read-only credentials. The examples assume a management namespace named argocd.

~~~bash
set -euo pipefail
LAB_NS=gitops-chaos-lab
LAB_DEPLOY=synthetic-api
game_context() {
  unset k
  local context expected actual endpoint
  : "${LAB_CONFIG:?}"
  case "$1" in
    management) context=${MGMT_CONTEXT:?}; endpoint=${MGMT_SERVER:?}; expected=${MGMT_UID:?} ;;
    workload) context=${LAB_CONTEXT:?}; endpoint=${LAB_SERVER:?}; expected=${LAB_UID:?} ;;
    *) return 2 ;;
  esac
  local -a candidate=(kubectl --kubeconfig "$LAB_CONFIG" --context "$context" --request-timeout=20s)
  [[ "$endpoint" == https://?* ]] || return 1
  "${candidate[@]}" config view --minify -o json |
    jq -se --arg url "$endpoint" --arg ctx "$context" 'if length != 1 then error("expected one response") else .[0] end |
      ."current-context" == $ctx and (.clusters | length) == 1 and
      (.contexts | length) == 1 and .contexts[0].name == $ctx and
      (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
      .contexts[0].context.user == .users[0].name and
      .contexts[0].context.cluster == .clusters[0].name and
      (.clusters[0].cluster | .server == $url and
        .["insecure-skip-tls-verify"] != true and
        .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null || return 1
  actual=$("${candidate[@]}" get namespace kube-system -o jsonpath='{.metadata.uid}') || return 1
  [[ "$actual" == "$expected" ]] || return 1
  if [[ "$1" == workload ]]; then
    actual=$("${candidate[@]}" get namespace "$LAB_NS" -o jsonpath='{.metadata.uid}') || return 1
    [[ "$actual" == "${LAB_NS_UID:?}" ]] || return 1
  fi
  k=("${candidate[@]}")
}
~~~

Use a named kubeconfig user. The helper clears any previous selection before checking the next target. Run the helper calls as standalone statements under the script's fail-fast settings. Any missing input, denial or mismatch stops the exercise. For another region use its separately verified inventory in a fresh session. Check fault-tool versions, permissions and namespace isolation before use. These commands inspect state only.

## 7. Hands-on labs (18)

For each lab, record the hypothesis, owner, expected baseline, scope, abort thresholds, rollback owner, evidence type and UTC timeline. Test one fault at a time. Use RB-02 for every stop. Restore and verify baseline before the next exercise. Keep test messages on exercise channels.

### Lab 01 — Establish recovery baseline

Record independent client success, latency, revision, image digest, ready endpoints and reconciliation age. Confirm that the operator and safety observer see the same healthy baseline.

~~~bash
source ./game-context.sh || exit 1
game_context management
"${k[@]}" -n argocd get applications.argoproj.io,applicationsets.argoproj.io
game_context workload
"${k[@]}" -n "$LAB_NS" get deployments,pods,services -o wide
~~~

**Acceptance.** Every signal has an owner, timestamp and approved target.

### Lab 02 — Dependency graph tabletop

Map Git, runner, registry, DNS, identity, backup, KMS, storage and traffic dependencies. Remove one shared identity provider on paper. Walk through fallback access and vendor escalation.

~~~bash
source ./game-context.sh || exit 1
game_context management
"${k[@]}" -n argocd get deployments,statefulsets
game_context workload
"${k[@]}" get storageclasses
~~~

**Acceptance.** The team can locate independent recovery access and name the first blocked business function.

### Lab 03 — Game-day roles

Assign the Section 10 roles. Have the primary responder hand off to a backup. Ask the incoming responder to repeat the next decision, deadline and stop signal.

**Acceptance.** Record explicit acceptance and UTC transfer time. Without acknowledgement, the outgoing responder retains ownership and escalates.

### Lab 04 — Synthetic service probe

Use a dedicated staging hostname whose synthetic read endpoint returns the literal body ready. The check below accepts only HTTP 200 with that body. It does not establish write safety.

~~~bash
set -euo pipefail
: "${APPROVED_LAB_HOST:?}"
[[ "$APPROVED_LAB_HOST" =~ ^[a-z0-9][a-z0-9.-]+$ ]]
reply=$(curl -q -fsS --connect-timeout 2 --max-time 5 \
  --write-out '|%{http_code}' "https://$APPROVED_LAB_HOST/health")
[[ "$reply" == 'ready|200' ]]
~~~

**Acceptance.** Use the approved transaction harness separately to create a unique synthetic order, read it back and retry with the same idempotency key. Verify exactly one durable record. If a write times out, check its status before retrying.

### Lab 05 — Git outage simulation

Use the Section 4 mock Git outage. Compare the last observed revision with a newly approved test commit. A cached render may mask the fault.

~~~bash
source ./game-context.sh || exit 1
game_context management
"${k[@]}" -n argocd get applications.argoproj.io,applicationsets.argoproj.io
"${k[@]}" -n argocd get pods -o wide
~~~

**Acceptance.** Measure alert latency and verify convergence after restoring access. Use independent transaction evidence throughout.

### Lab 06 — Registry outage simulation

Isolate a disposable registry endpoint and request a policy-approved image on a fresh lab node. Keep the healthy baseline serving. Distinguish a rejected admission request from an admitted Pod waiting on a pull.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" -n "$LAB_NS" get deployment "$LAB_DEPLOY"
"${k[@]}" -n "$LAB_NS" get events --sort-by=.metadata.creationTimestamp -o custom-columns=OBJECT:.involvedObject.name,REASON:.reason
~~~

**Acceptance.** Correlate the failure with the registry and confirm a cold pull of the verified digest after recovery. Event creation order may hide repeated occurrences.

### Lab 07 — Controller pod failure

Record controller shard ownership before a bounded interruption of one disposable replica. Check an affected and an unaffected cluster. Do not assume a second replica immediately takes over the same shard.

~~~bash
source ./game-context.sh || exit 1
game_context management
"${k[@]}" -n argocd get pods,deployments,statefulsets,pdb -o wide
~~~

**Acceptance.** Capture oldest pending change, queue recovery and convergence to the approved revision for each destination.

### Lab 08 — DNS failure tabletop

Identify the configured resolver, cache and upstream DNS path. Compare a simulated resolution failure with a ClusterIP that resolves but has no usable backends.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" -n "$LAB_NS" get services,endpointslices.discovery.k8s.io
~~~

**Acceptance.** Explain how to verify resolution, backend readiness and TLS separately without changing cluster DNS.

### Lab 09 — Network partition model

Use a disposable non-host-network client and baseline new connections to the test API and a control endpoint. Model a single blocked path. Check every applicable allow rule because NetworkPolicy permissions combine additively.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" -n "$LAB_NS" get networkpolicies.networking.k8s.io
"${k[@]}" -n "$LAB_NS" get pods -o wide
~~~

**Acceptance.** For a live lab require dataplane evidence, continued control traffic and restored new connections after cleanup. A timeout alone is inconclusive.

### Lab 10 — Planned node maintenance and node-loss limits

Rehearse planned maintenance on an approved dedicated node. Check every resident workload, available capacity, volume topology and applicable eviction budgets. Stop if eviction is blocked. Never bypass the budget.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" get nodes -L topology.kubernetes.io/zone
"${k[@]}" -n "$LAB_NS" get pdb,pods -o wide
~~~

**Acceptance.** Verify replacement placement, client health and restoration of scheduling eligibility. A drain exercises voluntary eviction. Model abrupt node loss separately and do not claim zone-loss tolerance.

### Lab 11 — Admission outage tabletop

Inspect matching rules, namespace scope, timeout and failurePolicy. Walk through both a transport timeout and an explicit denial. Fail rejects on webhook error. Ignore lets admission continue on that error. An explicit denial still rejects a matching request.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" get validatingwebhookconfigurations,mutatingwebhookconfigurations
~~~

**Acceptance.** Identify an approved recovery path for the webhook itself. Do not weaken shared policies.

### Lab 12 — Secrets dependency outage

Use an isolated mock secret provider. Compare the provider version, controller refresh, mounted version and actual process adoption using nonsecret markers. The command assumes External Secrets Operator is installed.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" -n "$LAB_NS" get externalsecrets.external-secrets.io -o name
~~~

**Acceptance.** Verify stale-version detection, fresh access after restoration and denial for an unrelated identity. For environment-variable consumers recreate the disposable Pods under review.

### Lab 13 — Capacity saturation

Set a load ceiling, cost limit, duration and automatic stop. Increase synthetic demand in steps. Verify requests and HPA bounds first. The top command requires the resource metrics API.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" -n "$LAB_NS" top pods
"${k[@]}" -n "$LAB_NS" get hpa,resourcequota
~~~

**Acceptance.** Measure latency, errors, saturation, alert delivery and stabilization after stopping demand. Distinguish a quota rejection from a Pending Pod.

### Lab 14 — Backup restore game day

Use the [Chapter 092](092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md) namespace-mapping fixture with its original namespace checks. Restore to independent storage for the separate database exercise. Confirm the controller and backup location before reading results.

~~~bash
source ./game-context.sh || exit 1
game_context workload
"${k[@]}" -n velero get backups.velero.io,restores.velero.io
~~~

**Acceptance.** Verify item-level status and marker contents. A ConfigMap restore cannot establish database recoverability. Compare the recovered transaction ledger and application invariants separately.

### Lab 15 — Database writer fencing tabletop

Present three simulated states to the data lead. The former primary is unreachable, the fence is confirmed but replay is incomplete, or the fence and final consistency checks are verified.

**Acceptance.** Keep the first two cases read-only. Only the third may proceed to an approved promotion decision. Record decision quality as tabletop evidence. Actual fencing needs a separate reconnect and write-denial test.

### Lab 16 — Regional failover dry run

Rebuild a secondary sandbox using its verified context and approved Git revision. Test private routing and read-only operations without changing live DNS. Compare exact targets, roles, approved artifact digests and recovery point.

~~~bash
source ./game-context.sh || exit 1
game_context management
"${k[@]}" -n argocd get applications.argoproj.io,applicationsets.argoproj.io
game_context workload
"${k[@]}" -n "$LAB_NS" get deployments,pods,services -o wide
~~~

**Acceptance.** Record rebuild time, verified point and unresolved dependencies. Without interruption and client cutover, end-to-end downtime is unmeasured.

### Lab 17 — Failback rehearsal

For a tabletop, document the reverse path. For an approved live staging rehearsal, begin only with verified recovery-site authority. Replay recovery writes into the isolated original site. Quiesce and fence the current writer before final catch-up and reverse promotion.

**Acceptance.** Verify parity, former-writer denial, one successful client write/read and downstream processing. If authority is uncertain stop writes and use RB-07. A plan alone is not live evidence.

### Lab 18 — Blind game day and assessment

The safety officer selects one previously tested scenario. Responders may be unaware of the fault, but the safety team must know the target, duration, stop procedure and expected impact. Observe detection, handoff, mitigation and recovery.

**Acceptance.** Compare timestamps and independent evidence with approved targets. Apply Section 12 and record incomplete tests without awarding operational acceptance.

## 8. Twenty troubleshooting scenarios

| # | Failure | Initial evidence | Response and recovery gate |
|---|---|---|---|
| 1 | Git provider unreachable | Resolver, TLS and fetch errors from repo-server | Freeze releases and verify an uncached fetch of the approved commit after repair |
| 2 | Git mirror lag | Approved SHA versus mirror ref and object availability | Hold promotion until history and required artifacts match |
| 3 | OCI registry unavailable | Admission result, pull events and registry availability | Restore access and verify cold pull by digest |
| 4 | Image signature mismatch | Digest, trusted signer and policy decision | Quarantine artifact and require verified replacement under unchanged policy |
| 5 | Argo CD repo-server OOM | Termination reason and peak render memory | Bound parallelism and verify representative renders under load |
| 6 | Application controller backlog | Oldest queued item and affected shard | Repair bottleneck and verify convergence across destinations |
| 7 | Redis unavailable | Argo CD cache connectivity and authentication | Restore approved cache service and check fresh comparisons |
| 8 | Cluster API throttling | Client limiter messages versus server 429s | Reduce bursts and check request latency and queue drain |
| 9 | CoreDNS failure | Resolver endpoints and upstream response codes | Repair affected path and verify fresh internal and external lookups |
| 10 | Ingress certificate expiry | Served chain, hostname and validity by ingress address | Renew via approved issuer and verify every endpoint with TLS checks enabled |
| 11 | External Secrets sync failure | Provider version and refresh conditions | Repair binding and verify process adoption by marker |
| 12 | KMS access denied | Audit denial, principal, key location and state | Restore minimal authorized access and test synthetic decryption |
| 13 | Admission webhook timeout | Matched request, webhook latency, endpoints and policy | Recover webhook and retest allowed and denied fixtures |
| 14 | Zone disruption | Zone placement, node conditions and available replicas | Restore capacity and verify topology and client health after rescheduling |
| 15 | Storage volume attach failure | Attach events, volume zone and previous attachment | Prove old host isolation before provider recovery and check data integrity |
| 16 | Database replication lag | Durable replay position versus acknowledged ledger | Hold promotion until replay and recovery target are verified |
| 17 | Unfenced old primary | Writer lease and storage access from former site | Block writes and require confirmed fencing including reconnect denial |
| 18 | Backup restore incomplete | Skipped objects, volume status and restore errors | Correct dependencies and repeat into clean isolation before validation |
| 19 | Telemetry outage | Missing heartbeat and independent probe coverage | Stop injection and verify end-to-end alert delivery before retry |
| 20 | Secondary region capacity exhausted | Quota, scheduling events and load headroom | Hold traffic shift until capacity passes representative synthetic load |

## 9. Eight recovery runbooks

For each runbook record the change ID, operator, timestamps, sanitized actions, stop decisions, measured impact and owner signoff in Section 13. If a gate fails, stop and escalate to incident command.

### RB-01 — Game-day authorization

Approve hypothesis, blast radius, fault owner, rollback, abort thresholds and evidence store and test independent expiry. Announce start and stop window.

### RB-02 — Safety stop

On unknown context, production impact, data inconsistency, SLO breach or missing owner: halt injection, verify fault removal independently, revert only approved isolated changes, confirm user impact and escalate.

### RB-03 — Git and registry failure

Check source reachability, pinned revision and digest; hold new releases, preserve running service, recover trusted mirror and validate provenance.

### RB-04 — Argo CD degradation

Inspect controller/repo-server metrics, queues and events; restore capacity or connectivity and verify convergence without mass pruning.

### RB-05 — Cluster and network impairment

Assess API, CNI, DNS, ingress and quotas; preserve control-plane evidence, use provider-supported recovery and run synthetic tests.

### RB-06 — Secrets and identity outage

Validate IdP, KMS, workload identity and external secrets; recover approved DR credentials without logging plaintext.

### RB-07 — Data recovery and fencing

Identify last consistent restore point, require old-writer isolation before promotion, confirm the former writer cannot write even after reconnect and verify transaction invariants against the independent ledger.

### RB-08 — Region failover and failback

Apply RB-07 before either promotion. Gate progressive traffic cutover on verified service and data health, monitor clients, re-seed the fenced old region and require Lab 17 before returning traffic.


## 10. Incident communications and roles

| Role | Responsibility |
|---|---|
| Incident commander | Declares event, sets priority, authorizes recovery strategy |
| Safety officer | Independently monitors stop conditions and can halt test |
| Platform lead | Kubernetes, Argo CD, CI and artifact recovery |
| Database lead | Data integrity, restore point, fencing and single-writer proof |
| Security lead | Identity, secret recovery, approvals and audit |
| Communications lead | Stakeholder updates, status timeline and external coordination |
| Observer/scribe | Evidence, metrics, timestamps and corrective actions |

At handoff, record impact, active mitigations, outstanding risks, decision owner and the incoming commander’s acknowledgement. Use a fixed update cadence agreed during the preflight. Do not report “recovered” until a synthetic business transaction passes and relevant data invariants are verified.

## 11. Recovery metrics

- **Detection time:** first fault to actionable alert.
- **Mitigation time:** first actionable alert to contained customer impact.
- **Recovery duration:** from first service impact to verified restoration of the agreed business function, including the required stability interval. Compare with the recovery time objective (RTO). Record declaration separately.
- **Recovery point gap:** elapsed time from the latest consistent recovered checkpoint to the disruption boundary. Compare with the recovery point objective (RPO). Verify the complete transaction prefix against an independent durable ledger. A recent row can conceal earlier gaps. Without trustworthy timestamps or a verified checkpoint report unknown.
- **Reconciliation recovery:** time from restoring source access to stable health at the approved revision.
- **Request error budget:** divide bad eligible requests attributable to the exercise by the allowed bad requests for the entire SLO window. Use the same population and window for the denominator. With 100,000 eligible requests and a 99.9% target, 100 failures are allowed. Twenty exercise failures consume 20% of that budget. Report separately from previous consumption. Zero eligible requests or zero budget makes this ratio undefined. Keep synthetic staging traffic separate from production accounting.

For example, impact begins at 10:00 UTC, declaration follows at 10:04 and verified stable recovery occurs at 10:17. A consistent checkpoint at 09:58 gives a two-minute gap. A five-minute RPO passes while a fifteen-minute RTO fails.

### Offline ledger exercise

Use synthetic committed IDs in commit order and an independent recovered snapshot taken before reopening writes. Each ID represents one durable order. This example assumes a single ordered stream, no deletes and no in-flight transactions. Only a missing suffix is a candidate for loss measurement. Investigate every discrepancy before replay. Check amounts, side effects and cross-table consistency separately.

~~~python
def missing_suffix(committed, recovered):
    for stream in (committed, recovered):
        if not isinstance(stream, list) or any(
            not isinstance(key, str) or not key.strip() for key in stream
        ):
            raise ValueError("expected a list of nonblank order IDs")
        if len(set(stream)) != len(stream):
            raise ValueError("duplicate durable order")
    if not committed or not recovered:
        raise ValueError("insufficient checkpoint evidence")
    if recovered != committed[:len(recovered)]:
        raise ValueError("gap, unexpected order or divergent history")
    return committed[len(recovered):]


assert missing_suffix(["A", "B", "C"], ["A", "B"]) == ["C"]
~~~

## 12. Acceptance scorecard (100 points)

| Category | Points |
|---|---:|
| BCP scope, owners and dependency inventory | 15 |
| Hypotheses, baselines and safe blast radius | 15 |
| Detection, telemetry and synthetic checks | 15 |
| Fault containment and recovery execution | 15 |
| Backup, data integrity and writer fencing | 15 |
| Regional failover/failback evidence | 10 |
| Incident command and communications | 5 |
| RCA, remediation and retest plan | 10 |
| **Total** | **100** |

Require at least 90 points. Award each row in full only with evidence for every listed element, otherwise award zero. Mandatory gates override the score. Require approved isolation, tested stop and rollback, successful business transaction, protected secrets, continuous single-writer enforcement, verified integrity and both recovery objectives met. A breached gate fails the drill. Missing mandatory evidence leaves acceptance pending. A tabletop or dry run can meet its learning objectives while operational acceptance remains pending.

## 13. Game-day evidence template

```text
Game-day ID / date / environment:
Business service and SLO:
Hypothesis and injected fault:
Change approval / safety officer:
Baseline and abort thresholds:
Evidence type / fault expiry / removal verified:
Injection UTC / impact UTC / declaration UTC / detection UTC / mitigation UTC / recovery UTC:
Checkpoint UTC / ledger discrepancies:
RPO target and measured gap / RTO target and measured duration:
Mandatory gates and evidence links:
Argo CD revision / application health:
Synthetic transaction result:
Database consistency / fencing proof:
Rollback executed?:
Communications timeline:
Pass/fail and score:
Corrective actions / owners / due dates:
Next retest:
```

## 14. Cleanup and definition of done

Remove only explicitly identified disposable chaos resources after verifying the test application's steady state, authoritative database writer, GitOps revision and user-facing health. Preserve the approved evidence packet and audit trail. A game day is complete only when findings are assigned owners and deadlines, the recovery playbook is updated, and a follow-up test is scheduled.

### Primary references

- [Inspect a kubeconfig locally](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Admission webhook failure policy](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [NetworkPolicy isolation](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Resource metrics prerequisites](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [Google Cloud disaster recovery planning](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [SRE alerting and error budgets](https://sre.google/workbook/alerting-on-slos/)
- [AWS FIS stop conditions](https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html)
- [Incident command and handoff](https://sre.google/sre-book/managing-incidents/)

---

[← Previous · 092](092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md) · [GitOps index](../README.md) · [Next · 094 →](094-enterprise-gitops-operational-readiness-resilience-testing-recovery-automation.md)
