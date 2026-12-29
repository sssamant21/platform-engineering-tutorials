# Chapter 089 — GitOps Production Incident Response, On-Call Operations and Reliability Game Days

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 18:** Observability, SLOs and Troubleshooting  
**Chapter:** 089 / 100  
**Audience:** SREs, Platform Engineers, Incident Commanders, Security Responders, Release Engineers and On-Call Leads

> **Safety:** Execute game days only in isolated staging environments with synthetic data, approved fault scopes, budgets, abort criteria and recovery owners. Never disable production alerting, revoke live credentials, simulate database split-brain, delete PVCs or change production traffic without authorization. Pause experiments immediately when impact escapes the approved boundary.

## 1. Mission

Establish an operationally mature GitOps incident-response program spanning GitLab pipelines, runners, artifact registries, Argo CD, ApplicationSets, Kubernetes, cloud identities, storage and user-facing services.

At completion, teams can operate on-call rotations, detect and triage incidents, assign incident command, coordinate communications, execute approved mitigations, measure recovery, run controlled game days and verify corrective actions.

## 2. Operating principles

1. Start with customer impact and data safety.
2. Prefer reversible mitigations over speculative configuration changes.
3. Use one incident commander with clear decision authority.
4. Preserve audit and incident evidence.
5. Separate mitigation, root cause investigation and permanent remediation.
6. Escalate early when access, data integrity or cross-cloud dependencies are at risk.
7. Treat game days as engineering experiments with hypotheses and abort criteria.
8. Make reliability improvements testable.

## 3. Incident command structure

| Role | Responsibility |
| --- | --- |
| Incident Commander (IC) | Coordinates priorities, decisions and escalation |
| Operations Lead | Executes approved mitigations |
| Communications Lead | Publishes impact and status updates |
| Scribe | Records UTC timeline and evidence |
| Service Owner | Validates business workflow and SLO |
| Data Lead | Verifies storage, replication and integrity |
| Security Lead | Handles identity, credential and audit risk |

In smaller incidents roles may be combined explicitly, but avoid leaving command ownership ambiguous.

## 4. Severity and escalation

| Severity | Illustrative trigger | Response |
| --- | --- | --- |
| SEV1 | Widespread outage, data integrity or security emergency | Activate command immediately and follow approved escalation and notification policy |
| SEV2 | Significant regional or tenant impact | Page primary and incident team |
| SEV3 | Localized degradation or reduced redundancy | Owner investigation |
| SEV4 | No immediate customer impact | Planned issue management |

Use organization-specific definitions and on-call targets. SLO burn, synthetic failure and data safety inform severity.

## 5. Incident lifecycle

~~~text
Detection -> Acknowledge -> Triage -> Declare
    -> Assign IC -> Contain -> Mitigate
    -> Validate service and data -> Communicate
    -> Resolve -> Blameless review
    -> Corrective action verification
~~~

Treat this sequence as a checklist. Start communications and evidence collection at declaration and continue them during mitigation. Escalate credible data or security risks even when request metrics are green. Record observed onset separately from detection. Do not delay urgent mitigation while investigating cause.

## 6. On-call service catalog

For each service, record owner, backup owner, escalation path, SLO, dependencies, dashboard, runbook, GitOps repository, deployment method, backup policy and security contact.

Include GitLab, runners, registry, Argo CD, cluster API, DNS, ingress, workload identity, secret store, database and observability.

## 7. Rotation and handoff

Handoffs should include active incidents, open changes, risk exceptions, degraded dependencies, SLO budget, expiring credentials, backup failures and pending game-day follow-ups.

The incoming responder repeats the current impact, pending decisions, next update deadline and rollback owner. Confirm access to the incident record and backup route. Transfer responsibility only after explicit acceptance, record both names and UTC time and announce the handoff. A rotation change does not automatically transfer incident command. If nobody accepts, retain command and escalate to the duty lead.

## 8. Paging policy

Page on user impact, fast SLO burn, data-integrity risk, security compromise or imminent capacity failure. Route non-urgent hygiene to tickets.

Prometheus evaluates the rule. Alertmanager groups, deduplicates and routes notifications. The configured on-call integration or designated coordinator tracks acknowledgement and escalation. A successful webhook response cannot establish that a human has taken ownership.

Example staging policy for Lab B, measured from the first notification attempt:

| Elapsed | If nobody has accepted ownership |
| --- | --- |
| 0 minutes | Notify the primary through the exercise receiver. |
| 5 minutes | Notify the secondary and record the missed primary acknowledgement. |
| 10 minutes | Invoke the duty lead through the independent fallback channel. |

Use the fallback immediately on known delivery failure. Stop further acknowledgement escalation when a named responder accepts. Continue incident updates until recovery. Test coverage across shift boundaries, absence overrides and time zones. Escalate uncontained impact independently of acknowledgement.

## 9. First fifteen minutes

1. Assess the affected user journey through independent probes and fresh SLIs. Treat missing evidence as unknown.
2. Record incident start and severity.
3. Assign IC, operations lead and communications owner.
4. Identify affected provider, cluster, region, service and cohort.
5. Inspect recent GitLab/Argo CD changes.
6. Freeze risky promotions if authorized.
7. Test high-confidence hypotheses.
8. Execute reversible mitigation and verify results.
9. Confirm the first update went out and record the next update time. These activities can run concurrently.

## 10. GitOps incident containment

GitOps may reconcile a manual emergency fix back to undesired state. Prefer a reviewed Git revert or approved Argo CD sync policy adjustment with explicit owner, expiry and restoration plan.

Identify the controlling resource before intervention. An ApplicationSet can overwrite edits to a generated Application. Apply an approved temporary change at the owning layer, inspect in-flight syncs and verify the effective behavior. A GitLab freeze alone cannot stop an already queued Argo CD operation. Record the prior state and test its restoration after the emergency.

Never disable reconciliation fleet-wide as a default workaround. Treat prune, replace and force-sync as high-risk for stateful workloads.

## 11. GitLab and artifact failures

Check runner scheduling, protected refs, OIDC trust, registry availability, image signature, immutable digest and artifact retention.

Do not bypass supply-chain controls to make a failing release green.

## 12. Argo CD controller and ApplicationSet failures

Inspect repo-server, application-controller, API, cluster credentials, AppProject restrictions, generator inputs and generated target count.

Compare exact names, owners, servers, namespaces and revisions with the approved inventory. An unchanged count can conceal a destination swap. Block unsafe syncs before editing the selector. Inspect pruning, owner references and finalizers. Effective create-update can leave stale Applications after target removal. Deleting the parent can still trigger garbage collection. Never delete an ApplicationSet to pause a rollout.

## 13. Kubernetes workload response

Run the following Bash script from a trusted operator session. Supply a single-file kubeconfig, the approved staging context and the independently recorded demo-staging namespace UID. Confirm the cloud resource identity, API endpoint and TLS trust first. An authorized reader can set both POD and CONTAINER to inspect a specific replica. Omit both to skip logs.

Use jq and supply EXPECTED_SERVER from independent inventory. Match the full HTTPS URL including any explicit port. This example rejects TLS name and proxy overrides. Verify the CA and credentials independently before use.

Use [jq slurp mode](https://jqlang.org/manual/) to reject empty or combined responses. The minified kubeconfig must contain one context linked to one named user and one cluster. This checks local references only. Verify the authenticated principal separately.

~~~bash
set -euo pipefail
: "${LAB_CONFIG:?}" "${LAB_CONTEXT:?}" "${EXPECTED_NS_UID:?}"
k=(kubectl --kubeconfig "$LAB_CONFIG" --context "$LAB_CONTEXT" --request-timeout=20s)
: "${EXPECTED_SERVER:?}"
[[ "$EXPECTED_SERVER" == https://* ]]
"${k[@]}" config view --minify -o json |
  jq -se --arg server "$EXPECTED_SERVER" --arg context "$LAB_CONTEXT" 'if length != 1 then error("expected one response") else .[0] end |
    ."current-context" == $context and (.clusters | length) == 1 and
    (.contexts | length) == 1 and .contexts[0].name == $context and
    (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
    .contexts[0].context.user == .users[0].name and
    .contexts[0].context.cluster == .clusters[0].name and
    (.clusters[0].cluster | .server == $server and
      .["insecure-skip-tls-verify"] != true and
      .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null
uid=$("${k[@]}" get namespace demo-staging -o jsonpath='{.metadata.uid}')
[[ "$uid" == "$EXPECTED_NS_UID" ]]
ns=("${k[@]}" -n demo-staging)
"${ns[@]}" get deployments,replicasets,pods,services
"${ns[@]}" get endpointslices.discovery.k8s.io -l kubernetes.io/service-name=demo-api
"${ns[@]}" get events --sort-by=.metadata.creationTimestamp \
  -o custom-columns='CREATED:.metadata.creationTimestamp,OBJECT:.involvedObject.name,REASON:.reason'
if [[ -n "${POD:-}" || -n "${CONTAINER:-}" ]]; then
  : "${POD:?}" "${CONTAINER:?}"
  [[ "$POD" =~ ^[a-z0-9][a-z0-9.-]*$ && "$CONTAINER" =~ ^[a-z0-9][a-z0-9-]*$ ]]
  args=("$POD" -c "$CONTAINER" --since=20m --timestamps --tail=200)
  "${ns[@]}" logs "${args[@]}"
  if [[ "${READ_PREVIOUS:-no}" == yes ]]; then
    "${ns[@]}" logs "${args[@]}" --previous
  fi
fi
~~~

Use READ_PREVIOUS=yes only for a restarted container in the same Pod. Previous logs may have rotated away. Check the Pod UID before attributing logs to a revision. Creation time sorts event objects, which can aggregate multiple occurrences. Inspect eventTime and last observed timestamps where available. Compare Ready endpoints with expected replicas, check ingress and probe the client path. Retain original evidence under restricted access and share only redacted excerpts.

## 14. Cloud and multi-region escalation

Assign one lead per affected cloud provider. Maintain a shared timeline while preserving provider-specific IAM, networking, quota, region health and audit evidence.

Do not assume traffic can move to another cloud until data, secrets, certificates, registry and recovery capacity are ready.

## 15. Data integrity and backup safety

A service may return HTTP 200 while writing corrupt or stale data. Verify transaction consistency, queue replay, replication state, backup recovery point and downstream processing before resolution.

For a single-writer standby, prevent the former primary and delayed jobs from committing even after reconnection. Verify the fence before promotion. DNS redirection cannot establish fencing. If ownership or integrity is uncertain, hold writes and escalate to the data lead.

## 16. Incident communications

Provide observed impact, affected users/regions, mitigation, data status, current uncertainty, next update and responsible owner. Separate internal technical detail from externally verified facts.

Use a consistent update cadence appropriate to severity and policy. Keep every exercise update on designated test channels and mark it as a drill. For example:

> EXERCISE · 10:05 UTC · The staging checkout probe exceeded 500 ms in EKS. AKS and GKE probes remain within target. We stopped the delay injection and are checking recovery. Data integrity is still under review. The communications lead will update the exercise channel by 10:15 UTC.

If the exercise affects real users, stop the drill and activate the real incident process.

## 17. Decision log

~~~text
Incident ID:
UTC timestamp:
Decision:
Evidence:
Alternatives considered:
Risk:
Approver:
Executor:
Validation:
Rollback:
~~~

Record emergency exceptions and their expiry.

## 18. Safe mitigation choices

Select the smallest action supported by evidence. These are alternatives. Do not execute them as a sequence.

1. Stop further rollout.
2. Verify schema and data compatibility, revert the affected release through review and manually sync if required.
3. Shift traffic only to validated healthy capacity.
4. Scale or restart targeted components if supported by evidence.
5. Restore cloud IAM/network access narrowly.
6. Execute stateful failover only under approved data runbook.
7. Use emergency exceptions only with audit and expiry.

## 19. Reliability game-day design

Every experiment specifies hypothesis, target system, fault injection, expected user impact, SLO detection, abort criteria, blast radius, backup/recovery plan, evidence, owner and post-test review.

Start with tabletop exercises. Keep fault injection in isolated staging. Use a separate test receiver and an independent stop mechanism that survives loss of the operator session.

## 20. Fault-injection guardrails

Use a dedicated synthetic client and isolated read-only API fixture. Collect a baseline for two minutes with all requests within 500 ms. Send one probe every ten seconds. The following YAML records the plan. It cannot enforce a stop by itself.

~~~yaml
experiment:
  name: staging-api-latency
  environment: staging
  cluster_id: eks-staging
  namespace: demo-staging
  target: demo-api-drill
  fault: add-response-delay
  delay_ms: 750
  max_duration_seconds: 300
  probe_interval_seconds: 10
  slow_above_ms: 500
  consecutive_slow: 3
  detection_deadline_seconds: 60
  recovery_deadline_seconds: 120
  consecutive_healthy: 6
  abort_if:
    - impact_outside_target
    - unexpected_data_integrity_risk
    - observability_unavailable
    - rollback_unavailable
  rollback: remove scoped delay and verify baseline
  executor: exercise-operator
  approver: platform-sre-lead
  stop_owner: safety-observer
~~~

Configure the staging harness to stop automatically at 300 seconds at the latest. Test the timer and independent stop path before injecting delay. Any participant can call stop. The safety observer verifies removal. Abort immediately on a listed condition or missed detection deadline. Alert on the third consecutive successful but slow probe. A failed probe is a separate availability fault and requires stopping this latency-only drill. Stop the delay once detection is verified. Require six consecutive successful probes at or below 500 ms within 120 seconds of removal, fresh telemetry and unaffected control endpoints.

The following offline Python check scores a complete synthetic probe sequence. Times are integer seconds relative to the phase start. The first sample is due after one interval. Feed it the experiment mapping from the YAML and the appropriate pre- or post-removal samples. The test harness must independently check target identity, monitor abort conditions and record actual notification and removal times.

~~~python
def first_streak(plan, samples, phase, *, observed_until):
    if phase not in ("detect", "recover"):
        raise ValueError("Unknown phase")
    detect = phase == "detect"
    limit = plan["detection_deadline_seconds" if detect else "recovery_deadline_seconds"]
    needed = plan["consecutive_slow" if detect else "consecutive_healthy"]
    interval = plan["probe_interval_seconds"]
    if any(type(v) is not int or v <= 0 for v in
           (interval, needed, limit, plan["slow_above_ms"], plan["max_duration_seconds"])):
        raise ValueError("Invalid timing or threshold")
    if needed * interval > limit or (detect and limit > plan["max_duration_seconds"]):
        raise ValueError("Invalid deadline")
    if (type(observed_until) is not int or observed_until < interval
            or observed_until % interval or len(samples) != observed_until // interval):
        raise ValueError("Incomplete scheduled probe sequence")
    if detect and observed_until > plan["max_duration_seconds"]:
        raise ValueError("Fault observation exceeds the allowed duration")
    count = 0
    first = None
    for i, (elapsed, success, latency) in enumerate(samples, 1):
        if (type(elapsed) is not int or elapsed != i * plan["probe_interval_seconds"]
                or success is not True or type(latency) is not int or latency < 0):
            raise ValueError("Missing, invalid or failed probe")
        matches = (latency > plan["slow_above_ms"]) == detect
        if not detect and first is not None and not matches:
            raise ValueError("Recovery regressed after the healthy streak")
        count = count + 1 if matches else 0
        if first is None and count >= needed:
            first = elapsed
    return first if first is not None and first <= limit else None
~~~

Three successful 750 ms samples at 10, 20 and 30 seconds qualify at 30 seconds. Six successful 500 ms samples after removal qualify at 60 seconds. Treat exceptions or None as insufficient evidence. The function returns the first qualifying time and rejects a later recovery regression in the supplied samples. Pass observed_until as the independently recorded last scheduled probe offset for that phase. Use 30 and 60 respectively for the two short examples. A planned 120-second recovery observation requires all 12 samples, even if the first six pass. Never infer the expected end from the received samples. Reject a recovery claim if later probes regress, the stream stops unexpectedly or independent checks fail. A slow successful response need not trigger an availability burn alert. Lab L tests that separately.

## 21. Game-day maturity ladder

| Level | Exercise | Objective |
| --- | --- | --- |
| 1 | Tabletop | Decision and escalation clarity |
| 2 | Single Pod fault | Detection and local recovery |
| 3 | GitOps drift/release regression | Rollback governance |
| 4 | Identity/network dependency | Cross-layer diagnosis |
| 5 | Cluster/region staging outage | Recovery dependencies |
| 6 | Integrated fleet simulation | Command and RPO/RTO |

Advance only when prior level passes safety and recovery acceptance.

## 22. Metrics for response quality

Track detection time, acknowledgement, time to mitigate, time to recover, customer impact, error budget consumed, escalation latency, alert precision, rollback duration and corrective action closure.

For example, a drill starts affecting clients at 10:00:00 UTC, detects the issue at 10:00:30, sends the first notification at 10:00:40 and receives human acknowledgement at 10:01:10. Mitigation takes effect at 10:02:00 and client recovery is validated at 10:03:00. Detection took 30 seconds, notification-to-acknowledgement took 30 seconds, mitigation took two minutes from impact and verified recovery took three minutes. This separate timeline illustrates response metrics. Do not score individual responders on a single average.

## 23. Post-incident reviews

A blameless review documents the triggering event, technical failure mechanism, contributing conditions, detection gaps, recovery bottlenecks and testable prevention actions.

Assign owners and dates; verify changes through drills or automated regression tests.

## 24. On-call sustainability

Review paging load, after-hours interruption, handoff quality, runbook coverage and toil. Automate repeatable diagnostics with scoped read-only permissions before automating destructive remediation.

## 25. Production readiness gates

Require service ownership, tested paging, dashboards, SLO, backup integrity, rollback, access control, data-safe recovery, game-day evidence and incident communication templates before production handover.

## 26. Lab A — On-call inventory

1. List GitLab, Argo CD, Kubernetes and app owners.
2. Record primary/secondary escalation.
3. Link dashboards and runbooks.
4. Identify missing coverage.
5. Verify contact routes.
6. Archive approved service catalog.

**Pass:** no unowned critical dependency.

## 27. Lab B — Alert acknowledgement

1. Generate synthetic staging SLO alert.
2. Verify primary page.
3. Record acknowledgement timestamp.
4. In a separate exercise intentionally leave the test page unacknowledged and verify secondary and fallback routing at the agreed deadlines.
5. Resolve synthetic condition.
6. Verify closure.

**Pass:** escalation chain functions.

## 28. Lab C — Incident command tabletop

1. Declare simulated SEV1.
2. Assign IC and technical leads.
3. Record customer impact and uncertainty.
4. Agree mitigation priority.
5. Publish status update.
6. Review role clarity.

**Pass:** command is unambiguous.

## 29. Lab D — GitLab runner outage

1. Use disposable runner fixture.
2. Trigger job scheduling failure.
3. Inspect runner queue and tags.
4. Escalate to CI owner.
5. Restore runner availability.
6. Verify protected pipeline.

**Pass:** CI incident recovered.

## 30. Lab E — Registry/image failure

1. Use a disposable registry fixture with a policy-approved reference and an unavailable manifest, or replay sanitized evidence.
2. Check whether admission denied the Pod or a kubelet attempted a pull. Only a created Pod can show ImagePullBackOff. Label replay evidence as simulated.
3. Correlate GitLab artifact record.
4. Restore signed known-good digest.
5. Trace the runtime identifier through the selected platform manifest to the signed index.
6. Record mitigation time.

**Pass:** no signature bypass.

## 31. Lab F — Argo CD drift

1. Change a tracked annotation in a disposable staging fixture with an approved temporary self-heal pause.
2. Observe OutOfSync and audit.
3. Compare desired/live manifests.
4. Select reviewed remediation.
5. Reconcile and restore the original self-heal policy.
6. Verify user synthetic check.

**Pass:** desired state safely restored.

## 32. Lab G — ApplicationSet placement

1. Record approved cluster targets.
2. Verify containment and lifecycle controls before any selector edit.
3. Introduce a selector error in an offline copy only.
4. Require rejection of both a missing target and an equal-count substitution.
5. Correct the proposed selector.
6. Compare every generated destination with the approved inventory.

**Pass:** fleet blast radius contained.

## 33. Lab H — Pod failure

1. Deploy synthetic crash-loop workload.
2. Detect restarts and measure actual service impact. Healthy replicas may still serve requests.
3. Inspect previous logs and events.
4. Restore working configuration.
5. Verify service SLO.
6. Update runbook.

**Pass:** runtime incident resolved.

## 34. Lab I — DNS/NetworkPolicy

1. Confirm CNI enforcement.
2. Baseline reachable controls and restrict only disposable client egress to the test API. Preserve DNS.
3. Confirm DNS still resolves and use fresh connections and policy evidence to locate the denial.
4. Inspect Service and policy.
5. Restore narrow allowance.
6. Verify unrelated traffic remains denied.

**Pass:** no broad allow-all workaround.

## 35. Lab J — Workload identity denial

1. Use synthetic cloud resource.
2. Misconfigure test KSA trust.
3. Distinguish failed credential issuance, unexpected node identity fallback and authenticated resource denial.
4. Inspect issuer, subject and audience for OIDC or association, agent and role trust for EKS Pod Identity.
5. Restore scoped trust.
6. Verify negative authorization test.

**Pass:** no static credential workaround.

## 36. Lab K — Secret rotation

1. Create synthetic secret.
2. Rotate provider version.
3. Compare provider, mount and process versions with nonsecret markers. Use a caching fixture to reproduce lag.
4. Execute approved reload.
5. Validate new version.
6. Verify audit and rollback.

**Pass:** secret recovery understood.

## 37. Lab L — SLO burn and release halt

1. Replay a warmed-up [Chapter 087](087-gitops-slis-slos-error-budgets-reliability-alerting.md) fixture with 2% eligible failures in both the one-hour and five-minute windows.
2. Verify the 20× burn exceeds the 14.4× threshold in both windows and reaches the test receiver. Use a short-window-only failure as a negative control.
3. Stop wave-2 deployment.
4. Check data compatibility, revert the canary pin under review and manually sync if required.
5. Verify current client health and reduced burn. Historical errors remain in the rolling window.
6. Record error-budget impact.

**Pass:** reliability policy controls rollout.

## 38. Lab M — Backup recovery tabletop

1. Select synthetic stateful workload.
2. Identify recovery point and keys.
3. Review restore order and IAM.
4. Simulate primary failure in tabletop.
5. Validate writer fencing decision.
6. Document RPO/RTO gaps.

**Pass:** the team identifies when to block promotion. The tabletop cannot demonstrate actual fencing or measured recovery time.

## 39. Lab N — Regional failover rehearsal

1. Use isolated staging endpoints.
2. Confirm recovery capacity and data.
3. Fence synthetic primary writer.
4. Validate the isolated recovery dataset and follow Section 51 before promotion.
5. Shift synthetic traffic.
6. Measure integrity, RPO and RTO.

**Pass:** controlled failover works.

## 40. Lab O — Communication exercise

1. Prepare simulated customer impact.
2. Draft first status update.
3. State verified facts and unknowns.
4. Publish next update time.
5. Send recovery notice.
6. Review clarity and accuracy.

**Pass:** no unsupported recovery claims.

## 41. Lab P — Handoff drill

1. Prepare current incident/change summary.
2. Include open SLO risk and exceptions.
3. Retain outgoing ownership until acceptance.
4. Have the incoming responder reproduce the dashboard view and repeat the next action and deadline.
5. Verify escalation access and rehearse failed acceptance.
6. Record explicit acceptance, transfer time and both responders.

**Pass:** no critical context lost.

## 42. Lab Q — Corrective action validation

1. Select previous synthetic RCA.
2. Implement detection or prevention change.
3. Re-run failure scenario.
4. Verify expected guardrail.
5. Record test evidence.
6. Close action with reviewer.

**Pass:** RCA action demonstrably effective.

## 43. Lab R — Integrated reliability game day

1. Simulate GitLab runner delay.
2. Test the fleet selector error offline and return to baseline.
3. Run the Section 20 latency drill with the stop owner present.
4. Declare incident and coordinate leads.
5. Halt rollout, diagnose and mitigate.
6. Verify SLO and data safety.
7. Publish timeline, RCA and acceptance score.

**Pass:** team manages cross-layer incident end-to-end.

## 44. Troubleshooting — twenty scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Alert never pages | Receiver/route | Test escalation |
| 2 | Duplicate pages | Grouping failure | Tune deduplication |
| 3 | No incident commander | Ownership gap | Assign IC |
| 4 | Inconsistent timeline | Timezone/clock skew | Normalize UTC |
| 5 | Pipeline stuck | Runner unavailable | Restore capacity |
| 6 | CI token rejected | OIDC trust | Correct federation |
| 7 | Registry artifact missing | Retention/replication | Restore signed digest |
| 8 | Argo CD OutOfSync | Drift | Compare manifests |
| 9 | ApplicationSet deletes targets | Selector/generator | Inspect deletion state and finalizers immediately |
| 10 | AppProject denies deployment | Destination restriction | Review authorization |
| 11 | Pod CrashLoopBackOff | Process/probe | Inspect previous logs |
| 12 | Service endpoints absent | Selector/readiness | Repair routing |
| 13 | DNS failure | Resolver/egress | Verify network |
| 14 | Secret mount denied | IAM/CSI | Repair scoped access |
| 15 | Synthetic API 5xx | App/dependency | Correlate traces |
| 16 | SLO alert fires late | Wrong burn windows | Validate rule |
| 17 | Backup restore fails | IAM/KMS/format | Test isolated restore |
| 18 | DR writer split-brain risk | Missing fencing | Stop promotion |
| 19 | Status updates contradict | Unverified information | Centralize communications |
| 20 | Repeat incident | RCA actions unverified | Re-run game day |

## 45. Runbook — incident declaration and command

1. Confirm user impact and severity.
2. Create incident record with UTC start.
3. Assign IC, operations, communications and scribe.
4. Establish incident channel and evidence links.
5. Set update cadence and escalation.
6. Approve immediate reversible mitigation.
7. Record decisions and validation.

## 46. Runbook — paging and escalation failure

1. Immediately use the independent fallback channel and confirm human ownership.
2. Check Prometheus pending and firing times, alert labels and rule evaluation errors.
3. Inspect Alertmanager routing, grouping delay, silences, inhibition and receiver delivery.
4. Check the on-call schedule, escalation timer and acknowledgement history.
5. Restore primary route.
6. Generate synthetic alert.
7. Document blind interval and remediation.

## 47. Runbook — GitLab delivery incident

1. Identify project, pipeline, runner and commit.
2. Inspect runner queue, job logs and OIDC.
3. Check registry, signature and digest.
4. Halt unsafe promotion.
5. Restore scoped delivery dependency.
6. Verify protected staging pipeline.
7. Record timeline.

## 48. Runbook — Argo CD fleet incident

1. Capture affected Applications, ApplicationSets and clusters.
2. Review generator input and target count.
3. Check repo-server, controller and AppProject.
4. Freeze destructive reconciliation if authorized.
5. Restore reviewed GitOps revision.
6. Verify workloads and SLO.
7. Record blast radius.

## 49. Runbook — Kubernetes service degradation

1. Confirm affected user journey and region.
2. Inspect Pod, node, Service and ingress state.
3. Correlate logs, traces and metrics.
4. Check identity, secrets, network and storage.
5. Apply reversible mitigation.
6. Verify SLO and data integrity.
7. Record RCA evidence.

## 50. Runbook — SLO burn and rollback

1. Validate numerator, denominator and freshness.
2. Identify recent releases and affected cohorts.
3. Halt further promotion.
4. Revert approved GitOps revision or shift validated traffic.
5. Confirm error-budget burn reduces.
6. Notify stakeholders.
7. Record change failure and corrective action.

## 51. Runbook — data-safe disaster recovery

1. Declare DR and authorize action.
2. Verify backup recovery point and keys.
3. Confirm recovery cluster capacity, IAM and networking.
4. Freeze competing automation and verify the former primary cannot write after reconnection. Remain read-only if uncertain.
5. Restore to independent storage. Compare the last contiguous durable commit and logical checksum with the source ledger. Obtain approval for the measured gap before promoting one writer.
6. Shift staging traffic gradually. Verify client writes and reads, queues, integrity and SLO. After new writes, reconcile back to the original site and fence the recovery writer before any reverse promotion.
7. For the stopped-write drill compare the recovery point to disruption for the data gap and disruption to validated client recovery for downtime. Record both against approved RPO and RTO, including breaches.

## 52. Runbook — post-incident review and handoff

1. Preserve UTC timeline and redacted evidence.
2. Quantify user impact and error budget.
3. Document causal mechanism and contributing conditions.
4. Assign prevention, detection and recovery actions.
5. Verify action owners, dates and tests.
6. Transfer unresolved risks to on-call handoff.
7. Schedule game-day revalidation.

## 53. Incident communication template

~~~text
Incident ID / severity:
Start time UTC:
Affected services and regions:
Customer impact (verified):
Current status:
Data integrity status:
Mitigation performed:
Remaining uncertainty:
Next update UTC:
Incident commander:
~~~

## 54. Game-day record template

~~~text
Experiment ID:
Service and staging cluster:
Hypothesis:
Fault injection:
Blast radius and safeguards:
Abort criteria:
Expected detection and paging:
Incident command roles:
Expected rollback:
Backup/data safety checks:
Actual timeline:
SLO and error budget:
RPO/RTO (if applicable):
Lessons and corrective actions:
Approver and teardown:
~~~

## 55. Scored on-call readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| On-call ownership and escalation | 15 | Tested rotation |
| Incident command and communications | 20 | Timeline and updates |
| GitLab/Argo CD response | 15 | Controlled mitigation |
| Kubernetes and cloud recovery | 15 | Safe service restoration |
| SLO alerting and rollback | 15 | Synthetic incident |
| DR and data safety | 10 | Verified fencing/restore |
| Game-day RCA and follow-up | 10 | Verified actions |
| **Total** | **100** | |

**Pass:** at least 85/100 and all critical gates: paging reaches a human, incident command is assigned, security controls not bypassed, no unsafe dual writer, recovery is verified by user-facing checks, and game-day impact stays within scope.

## 56. Final acceptance checklist

- [ ] Critical services have primary and backup owners.
- [ ] On-call rotation and handoff process documented.
- [ ] Paging and escalation tested.
- [ ] Incident command roles and severity agreed.
- [ ] GitLab, Argo CD and Kubernetes runbooks accessible.
- [ ] Fleet target containment tested.
- [ ] SLO alerts and release rollback verified.
- [ ] Identity, secrets and network recovery validated.
- [ ] Data-integrity and DR fencing procedures reviewed.
- [ ] Communications templates exercised.
- [ ] Game-day abort criteria and safeguards validated.
- [ ] Corrective actions have owners and test evidence.
- [ ] Eighteen exercises completed with tabletop, replay and live evidence distinguished.
- [ ] Twenty troubleshooting scenarios reviewed.
- [ ] Eight production runbooks validated.
- [ ] Readiness assessment signed off.

## 57. Knowledge check

1. What decisions belong to the incident commander?
2. Why should mitigation be separated from RCA?
3. How does GitOps reconciliation complicate emergency changes?
4. What constitutes a useful on-call handoff?
5. When should SLO burn trigger paging versus a ticket?
6. Why must ApplicationSet target counts be checked before remediation?
7. What prevents a game-day fault from escaping its scope?
8. Why does disaster recovery require writer fencing?
9. How do you measure incident response effectiveness without blaming responders?
10. What evidence proves an RCA corrective action works?

## 58. References

- [Kubernetes context inspection](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Alertmanager routing](https://prometheus.io/docs/alerting/latest/alertmanager/)
- [Prometheus alert states](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [ApplicationSet modification policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Container log selection](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Recovery objectives](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)

- [Google SRE workbook](https://sre.google/workbook/table-of-contents/)
- [Google SRE: Managing Incidents](https://sre.google/sre-book/managing-incidents/)
- [Google SRE: Postmortem Culture](https://sre.google/sre-book/postmortem-culture/)
- [Kubernetes debugging](https://kubernetes.io/docs/tasks/debug/)
- [Argo CD troubleshooting](https://argo-cd.readthedocs.io/en/stable/faq/)
- [Argo CD ApplicationSet](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [Prometheus alerting](https://prometheus.io/docs/alerting/latest/overview/)
- [OpenTelemetry](https://opentelemetry.io/docs/)

---

**Chapter 089 complete.**

---

[← Previous · 088](088-gitops-incident-investigation-root-cause-analysis-advanced-troubleshooting.md) · [GitOps index](../README.md) · [Next · 090 →](090-enterprise-gitops-observability-incident-response-reliability-acceptance-capstone.md)
