# Chapter 088 — GitOps Incident Investigation, Root Cause Analysis and Advanced Troubleshooting

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 18:** Observability, SLOs and Troubleshooting  
**Chapter:** 088 / 100  
**Audience:** SREs, Platform Engineers, DevOps Engineers, Incident Commanders and Security Responders

> **Lab safety:** All destructive or fault-injection activities belong in disposable staging namespaces and clusters with synthetic workloads. Never delete production resources, revoke live credentials, disable security policy, induce regional failures, or alter stateful storage without authorization and verified recovery procedures.

## 1. Objectives

Learn to detect and scope incidents, construct evidence-driven hypotheses, distinguish symptoms from causes, trace GitLab-to-Argo-CD-to-Kubernetes failures, diagnose cloud and application dependencies, mitigate safely, preserve audit evidence, and produce actionable blameless RCA and corrective actions.

## 2. End-to-end failure map

~~~text
GitLab source / protected branch / merge approval
                 |
pipeline jobs / runner / OIDC / registry / signature
                 |
GitOps repository / revision / Helm rendering
                 |
Argo CD API / repo-server / controller / ApplicationSet
                 |
cluster registration / RBAC / admission / network
                 |
Deployment / StatefulSet / Pod / Service / ingress
                 |
DNS / identity / secrets / storage / database
                 |
user-facing request / SLI / error budget
~~~

Investigate in both directions: from user impact down to dependencies, and from recent changes forward to deployed resources.

## 3. First ten minutes

1. Confirm customer impact through user-facing SLIs and synthetic checks.
2. Assign incident commander, operations lead and communications owner.
3. Identify affected provider, region, cluster, namespace, service and cohort.
4. Freeze unsafe promotions and destructive automation where approved.
5. Capture recent GitLab, GitOps, Argo CD and cloud changes.
6. Form competing hypotheses and test the least disruptive first.
7. Apply a reversible mitigation with validation and rollback criteria.
8. Preserve logs, traces, audit and exact UTC timeline.

## 4. Severity model

| Severity | Example | Response |
| --- | --- | --- |
| SEV1 | Widespread user outage or data-integrity risk | Immediate incident command |
| SEV2 | Material regional or tenant degradation | Page owner and coordinate |
| SEV3 | Limited impact or reduced redundancy | Timely investigation |
| SEV4 | Non-urgent defect without current impact | Planned remediation |

Adapt severity to organization policy; do not infer severity solely from an Argo CD health badge.

## 5. Evidence preservation

The helper clears any prior selection and exposes the command array only after the endpoint and namespace UID agree. Stop on any failed selection.

Save the following as incident-context.sh in a trusted working directory. Run each later Bash block as a separate script there. Use a trusted single-file LAB_CONFIG and independently reviewed context and kube-system namespace UID pairs for each plane. Set WORKLOAD_CONTEXT and WORKLOAD_UID for the demo, RUNNER_CONTEXT and RUNNER_UID for CI, and MGMT_CONTEXT and MGMT_UID for Argo CD. If two roles share a cluster, inventory that explicitly. Verify credentials, provider resource ID, TLS trust and account before use. The operator needs read access to the namespace UID. Stop on mismatch or missing access.

Use jq and supply WORKLOAD_SERVER, RUNNER_SERVER or MGMT_SERVER for the selected plane from independent inventory. Match the full HTTPS URL including any explicit port. This example rejects TLS name and proxy overrides. Verify the CA and credentials independently before use.

Use [jq slurp mode](https://jqlang.org/manual/) to reject empty or combined responses. The minified kubeconfig must contain one context linked to one named user and one cluster. This checks local references only. Verify the authenticated principal separately.

~~~bash
set -euo pipefail
select_plane() {
  local context endpoint expected actual
  unset k
  : "${LAB_CONFIG:?}"
  case "$1" in
    workload) context=${WORKLOAD_CONTEXT:?}; endpoint=${WORKLOAD_SERVER:?}; expected=${WORKLOAD_UID:?} ;;
    runner) context=${RUNNER_CONTEXT:?}; endpoint=${RUNNER_SERVER:?}; expected=${RUNNER_UID:?} ;;
    management) context=${MGMT_CONTEXT:?}; endpoint=${MGMT_SERVER:?}; expected=${MGMT_UID:?} ;;
    *) return 2 ;;
  esac
  local -a candidate=(kubectl --kubeconfig "$LAB_CONFIG" --context "$context" --request-timeout=20s)
  [[ "$endpoint" == https://* ]] || return 1
  "${candidate[@]}" config view --minify -o json |
    jq -se --arg server "$endpoint" --arg context "$context" 'if length != 1 then error("expected one response") else .[0] end |
      ."current-context" == $context and (.clusters | length) == 1 and
      (.contexts | length) == 1 and .contexts[0].name == $context and
      (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
      .contexts[0].context.user == .users[0].name and
      .contexts[0].context.cluster == .clusters[0].name and
      (.clusters[0].cluster | .server == $server and
        .["insecure-skip-tls-verify"] != true and
        .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null || return 1
  actual=$("${candidate[@]}" get namespace kube-system -o jsonpath='{.metadata.uid}') || return 1
  [[ "$actual" == "$expected" ]] || { echo "Cluster identity mismatch" >&2; return 1; }
  k=("${candidate[@]}")
}
~~~

Capture a minimal workload baseline. Record time before and after collection.

~~~bash
source ./incident-context.sh || exit 1
select_plane workload
date -u '+%Y-%m-%dT%H:%M:%SZ'
"${k[@]}" -n demo-staging get pods,deployments,replicasets,services,ingresses
"${k[@]}" -n demo-staging get events --sort-by=.metadata.creationTimestamp \
  -o custom-columns='CREATED:.metadata.creationTimestamp,OBJECT:.involvedObject.name,REASON:.reason,COUNT:.count'
"${k[@]}" -n demo-staging get deployment demo-api \
  -o custom-columns='GEN:.metadata.generation,SEEN:.status.observedGeneration,READY:.status.readyReplicas,IMAGE:.spec.template.spec.containers[*].image'
date -u '+%Y-%m-%dT%H:%M:%SZ'
~~~

Creation time orders event objects. Repeated occurrences may be aggregated. Check eventTime, series.lastObservedTime or legacy lastTimestamp when available. Events expire and cannot replace audit logs. Preserve original evidence in restricted storage with collection time, source, custodian and integrity checks. Share a redacted copy only. Avoid full manifests, unrestricted descriptions, credentials and raw environment variables in incident channels.

## 6. Incident timeline contract

~~~text
Timestamp (UTC):
Evidence source:
Observed user impact:
GitLab pipeline / MR / commit:
Argo CD Application and revision:
Cluster / namespace / Pod:
Action and approver:
Expected result:
Observed result:
Next hypothesis:
~~~

Record object UIDs and generation numbers so replacements with the same name remain distinguishable. Track user-impact onset, detection, declaration, mitigation and verified recovery separately. Different systems may have clock skew. Normalize timestamps to UTC and retain source timestamps.

## 7. Hypothesis-driven troubleshooting

For each hypothesis, state expected evidence, falsifying evidence, safe test, mitigation and confidence. Do not conclude that the most recent deployment caused an outage without correlation and mechanism.

### Worked example — a failed revision with a healthy Deployment

At 10:02 UTC a staging Service selector changed. At 10:03 probes began returning 503 while all three API Pods remained Ready. The ClusterIP still resolved. Inspecting every EndpointSlice showed no ready backend matching the new selector. Compare the prior selector and Pod labels, then test the approved correction on a disposable copy. If ready backends were present throughout, investigate the Gateway and upstream health checks instead.

At 10:09 a reviewed selector revert restored backend membership. At 10:11 independent probes completed the agreed validation window. The selector mismatch explains the routing failure. The missing release check explains why it escaped. Assign the platform team a regression test that rejects an overlay with no matching Pod labels and verifies the corrected overlay. Record a due date and retain the test result before closing the action. These times are illustrative.

## 8. GitLab pipeline failures

Inspect failed stage, runner status, job timeout, cache, image pull, registry auth, protected variable scope, OIDC audience, branch rules, artifact retention and deployment approvals.

A green pipeline does not prove a healthy application. Link the source commit to the pipeline, artifact digest, GitOps commit, Argo CD revision and running Pod. For a multi-platform image verify the selected platform manifest under the signed index before comparing runtime identifiers.

## 9. GitLab runner and Kubernetes executor

~~~bash
source ./incident-context.sh || exit 1
select_plane runner
: "${JOB_NAMESPACE:?}"
[[ "$JOB_NAMESPACE" =~ ^[a-z0-9][a-z0-9-]*$ ]]
"${k[@]}" -n "$JOB_NAMESPACE" get pods
"${k[@]}" -n "$JOB_NAMESPACE" get events --sort-by=.metadata.creationTimestamp \
  -o custom-columns='OBJECT:.involvedObject.name,REASON:.reason,COUNT:.count'
~~~

Use the approved executor job namespace, which can differ from the runner manager namespace. A queued job may have no Pod yet. Check runner availability, concurrency, protected refs and whether a runner has every required job tag. If the runner accepted the job, check API authorization and admission before investigating a created Pod's scheduling, image pulls and node pressure.

## 10. Container artifact integrity

Check registry endpoint, digest, signature, attestation, imagePullSecrets, admission denial and architecture compatibility. Never bypass image signature policy simply to complete a rollout.

## 11. Helm rendering and configuration

Use a reviewed chart with locked dependencies, nonsecret values and no hooks, CRDs or cluster-scoped objects. In this fixture permit only a namespaced Deployment and Service. Confirm the context is an isolated staging cluster. The example renders locally and pipes directly to server dry-run without leaving a rendered file behind.

~~~bash
source ./incident-context.sh || exit 1
select_plane workload
helm lint ./chart -f values-staging.yaml
helm template demo-api ./chart --namespace demo-staging -f values-staging.yaml --no-hooks |
  "${k[@]}" -n demo-staging apply --dry-run=server --validate=strict -f - -o name
~~~

Server dry-run still transmits objects to the API and requires authorization. Restrict the identity to the approved kinds and namespace. Review chart scope separately because a namespace flag cannot confine cluster-scoped resources. A failed render, unavailable webhook or unsupported dry-run is inconclusive for admission. Never fall back to a live apply. A successful preview does not exercise scheduling, image pulls or later Pod admission. Match Argo CD's release name, chart version, values precedence, API capabilities and rendering options when reproducing discrepancies.

## 12. Argo CD reconciliation failures

~~~bash
source ./incident-context.sh || exit 1
select_plane management
"${k[@]}" -n argocd get applications.argoproj.io \
  -o custom-columns='APP:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status,OP:.status.operationState.phase,REV:.status.sync.revision'
"${k[@]}" -n argocd get applicationsets.argoproj.io,appprojects.argoproj.io
"${k[@]}" -n argocd get deployments,statefulsets,pods
~~~

Use the installed management namespace and check whether Applications are allowed in other namespaces. For multiple sources inspect status.sync.revisions and match each entry to its source. Inspect conditions and operation timestamps. A previous successful operation can be stale. Separate comparison or rendering errors from destination authorization, admission and runtime failures. Select the actual repo-server or controller Pod and container for time-bounded, redacted logs.

## 13. Argo CD drift and ownership

An OutOfSync status may result from manual edits, defaulted fields, mutating webhooks, non-deterministic templates or shared resource ownership. Compare desired and live manifests before using sync, prune or replace.

Avoid force-sync on stateful resources without a resource-level impact review.

## 14. ApplicationSet blast radius

Check generator input, selectors, merge/matrix expansion, expected Application count, cluster labels and production destination restrictions. Unexpected generated Application deletion can be more dangerous than a failed creation.

Block new syncs and inspect running operations before touching a selector. Compare names, owners, repositories, revisions, destinations and rendered objects with approved inventory. Equal counts can conceal substitutions. Check effective controller policy, finalizers and owner references. With effective create-update a removed target may leave a syncable Application. Parent deletion may still trigger garbage collection. Never delete the parent to pause rollout.

## 15. Kubernetes Pod lifecycle

~~~bash
source ./incident-context.sh || exit 1
select_plane workload
: "${POD:?}" "${CONTAINER:?}"
[[ "$POD" =~ ^[a-z0-9][a-z0-9.-]*$ && "$CONTAINER" =~ ^[a-z0-9][a-z0-9-]*$ ]]
"${k[@]}" -n demo-staging get pod "$POD" \
  -o custom-columns='UID:.metadata.uid,PHASE:.status.phase,NODE:.spec.nodeName,CONTAINERS:.status.containerStatuses[*].name,RESTARTS:.status.containerStatuses[*].restartCount,LAST:.status.containerStatuses[*].lastState.terminated.reason'
"${k[@]}" -n demo-staging logs "$POD" -c "$CONTAINER" --timestamps --since=30m --tail=200
if [[ "${READ_PREVIOUS:-no}" == yes ]]; then
  "${k[@]}" -n demo-staging logs "$POD" -c "$CONTAINER" --previous --timestamps --since=30m --tail=200
fi
~~~

Use only a verified Pod and container in a restricted session. Inspect init container statuses separately. Set READ_PREVIOUS=yes only for a restarted container. Previous logs refer to the previous instance in this Pod and may be unavailable after rotation or replacement. Check central retention for older evidence.

| Observation | Next check |
| --- | --- |
| Desired replicas but no Pod | ReplicaSet FailedCreate events, quota, admission and authorization. A rejected creation has no Pod phase. |
| Pending without node assignment | PodScheduled condition, FailedScheduling, resource requests, constraints and volume binding. |
| Pending with a node | Sandbox setup, volume mounts, init containers and image pulls. |
| ImagePullBackOff | Inspect the waiting message and events for missing digest, registry access, platform mismatch or network failure. |
| CrashLoopBackOff | Check termination reason, exit code, timestamps, OOM evidence and startup or liveness failures. Readiness failure alone does not restart a container. |

Backoff reasons shown by kubectl are not Pod phases.

## 16. Scheduling and autoscaling

Inspect requests/limits, node allocatable, taints/tolerations, affinity, topology spread, HPA metrics, cluster autoscaler/Karpenter and PodDisruptionBudget.

Scheduling uses requests and allocatable capacity. Raising a CPU limit does not create room for an unschedulable Pod. Check whether a new node could satisfy all constraints. A disruption budget affects voluntary evictions and can obstruct a drain. It does not reserve capacity for initial scheduling.

## 17. Network and DNS

~~~bash
source ./incident-context.sh || exit 1
select_plane workload
"${k[@]}" -n demo-staging get service demo-api \
  -o custom-columns='TYPE:.spec.type,SELECTOR:.spec.selector,PORT:.spec.ports[*].port,TARGET:.spec.ports[*].targetPort'
"${k[@]}" -n demo-staging get endpointslices.discovery.k8s.io \
  -l kubernetes.io/service-name=demo-api \
  -o custom-columns='SLICE:.metadata.name,PODS:.endpoints[*].targetRef.name,READY:.endpoints[*].conditions.ready,SERVING:.endpoints[*].conditions.serving,TERMINATING:.endpoints[*].conditions.terminating,PORTS:.ports[*].port'
"${k[@]}" -n demo-staging get networkpolicies.networking.k8s.io
~~~

For a selector-backed ClusterIP Service, DNS may resolve while no ready backend exists. Inspect every slice, matched Pod labels, readiness, termination, publishNotReadyAddresses and named target ports. Inspect each endpoint in the original slice because omitted fields can misalign flattened columns. A terminating endpoint can still be serving. Proxies can fall back to serving, terminating endpoints when all available endpoints are terminating. Verify observed traffic before declaring a total outage. Compare requests from the same approved client through DNS, Service, ingress and Gateway. Verify both client egress and backend ingress. Policies are additive within each direction. Check dataplane support, firewalls, TLS and private DNS before attributing a timeout to policy.

## 18. Workload identity and secrets

Distinguish EKS IRSA/Pod Identity, AKS Entra Workload ID and GKE Workload Identity Federation. For OIDC check issuer, audience and subject. For EKS Pod Identity inspect association, agent and role trust. For GKE verify the workload pool, namespace, KSA and direct versus impersonated principal. Confirm caller identity and resource grants. Separate failed credential issuance, authenticated denial and network failure.

For CSI/External Secrets failures, check controller, SecretStore scope, provider endpoint, KMS, rotation and app reload. Never print live secret contents.

## 19. Stateful workloads and storage

Investigate PVC Pending, CSI mount errors, disk saturation, storage latency, replication lag, backup age and database errors. A storage outage can manifest as API latency or CrashLoopBackOff.

Protect volumes, source evidence and backup copies. Do not delete PVCs or force database promotion to clear symptoms. For single-writer failover follow [Chapter 085](../17-multicloud-multicluster/085-multicloud-gitops-enterprise-operations-reliability-disaster-recovery-capstone.md). Prove the former writer cannot commit, validate the recovery point and stay read-only if either check is uncertain.

## 20. Observability triangulation

Use user-facing SLI and synthetic probes for impact, metrics for timing/saturation, logs for error details, traces for dependency latency, audit for actor/change, and Kubernetes events for scheduling and lifecycle.

Correlate with GitLab MR, digest, Argo CD revision and cloud provider changes.

## 21. RCA causal model

~~~text
Triggering event
     |
technical failure mechanism
     |
detection and containment gaps
     |
user-visible impact
     |
mitigation and recovery
     |
systemic contributing conditions
     |
corrective actions and validation
~~~

Separate root causes from contributing factors, detection gaps and recovery delays. A human action alone is not a sufficient technical root cause.

## 22. Corrective actions

Prioritize actions by impact and feasibility: prevent recurrence, reduce blast radius, improve detection, accelerate mitigation, verify rollback and test disaster recovery.

Every action needs an owner, due date, verification method and status.

## 23. Incident communications

Provide concise impact, affected users/regions, mitigation, data-integrity status, next update and current uncertainty. Do not promise an ETA without supporting evidence.

Illustrative exercise update at 10:05 UTC — “Some requests to the staging API have returned 503 since 10:03 UTC. We are checking a recent Service selector change. Data integrity remains unverified. Our next update will be at 10:15 UTC.” Keep exercise messages in a designated test channel.

## 24. Post-incident review

Conduct blameless review with timeline, impact metrics, contributing conditions, what worked, what failed and testable follow-ups. Link incident evidence and changes while protecting sensitive data.

## 25. Acceptance criteria

The team must diagnose at least one CI failure, one Argo CD failure, one Kubernetes runtime issue, one identity/network issue and one stateful dependency issue; complete an integrated incident and produce RCA with verified actions.

Before each fault, record the healthy baseline, authorization, one disposable target, time limit, abort criteria and rollback owner. Stop if affected scope grows or independent monitoring is lost. Restore baseline and revoke temporary access after each exercise.

## 26. Lab A — Incident baseline

1. Inventory staging EKS/AKS/GKE clusters.
2. Verify kube contexts and namespaces.
3. Record GitLab, Argo CD and application revisions.
4. Capture baseline SLI and synthetic checks.
5. Confirm incident roles and test contacts.
6. Archive redacted baseline.

**Pass:** reproducible pre-incident state.

## 27. Lab B — GitLab runner failure

1. Use disposable runner/job fixture.
2. Require a unique test tag absent from all eligible runners.
3. Observe queued job.
4. Inspect runner availability and tags.
5. Cancel the queued fixture and create a corrected test pipeline with a matching runner.
6. Verify successful job and timeline.

**Pass:** scheduler/runner issue distinguished from code failure.

## 28. Lab C — OIDC federation failure

1. Create synthetic protected CI job.
2. Configure deliberately wrong test audience.
3. Observe denied cloud role exchange.
4. Inspect trust claims without logging token.
5. Correct audience.
6. Verify allowed and denied tests.

**Pass:** federation restored without static keys.

## 29. Lab D — Registry digest mismatch

1. Build signed synthetic image.
2. Test an unapproved digest with a server dry-run and record any admission denial.
3. Separately simulate a missing manifest with a disposable registry fixture and policy-approved reference or replay a sanitized manifest-not-found event.
4. Distinguish a rejected Pod request from a kubelet pull failure after admission. Never bypass policy.
5. Restore the approved reference and registry fixture.
6. Verify runtime provenance. Mark replay-only evidence as simulated.

**Pass:** artifact mismatch diagnosed.

## 30. Lab E — Helm render error

1. Create disposable chart values.
2. Omit a required field enforced by the chart schema or a required template expression.
3. Run helm lint/template.
4. Capture render error.
5. Correct values.
6. Validate server-side dry-run in staging.

**Pass:** failure found before reconciliation.

## 31. Lab F — Git source unavailable to repo-server

1. Use disposable staging Argo CD instance or approved isolated fixture.
2. Simulate unavailable Git source.
3. Request comparison against an uncached test revision and inspect fetch or comparison errors. Cached results can mask the fault.
4. Inspect repo-server logs.
5. Restore repository connectivity.
6. Verify reconciliation without force/prune.

**Pass:** repository dependency identified.

## 32. Lab G — AppProject denial

1. Create disposable Application.
2. Set disallowed namespace destination.
3. Observe project rejection.
4. Review AppProject destinations.
5. Correct application target.
6. Verify unauthorized target remains denied.

**Pass:** policy boundary preserved.

## 33. Lab H — ApplicationSet selector error

1. Record the expected generated Applications and any retained targets.
2. Inspect preservation settings and finalizers before proposing changes. Keep sync blocked.
3. Change a selector in an offline fixture only.
4. Test both an omitted target and an unauthorized replacement with unchanged count.
5. Require the inventory check to reject both proposals.
6. Restore the selector and verify the full set of names and destinations.

**Pass:** fleet targeting error contained.

## 34. Lab I — Pod CrashLoopBackOff

1. Deploy synthetic process that exits.
2. Observe restart/backoff.
3. Read previous container logs.
4. Inspect probes and resource limits.
5. Correct startup behavior.
6. Verify stable Pod.

**Pass:** lifecycle failure explained.

## 35. Lab J — Pod Pending

1. Use a disposable Deployment with a Pod template requiring a label absent from all eligible node pools.
2. Observe Pending.
3. Inspect scheduler events.
4. Correct the Deployment template under review. Observe the replacement Pod instead of patching the existing Pod selector.
5. Verify placement.
6. Document scheduling root cause.

**Pass:** no unnecessary node scaling.

## 36. Lab K — DNS/Service failure

1. Deploy synthetic frontend/API.
2. Misconfigure disposable Service selector.
3. Confirm DNS still resolves for the ClusterIP and check for zero usable endpoints, including empty slices.
4. Inspect DNS and service discovery.
5. Correct selector.
6. Verify traffic.

**Pass:** service routing restored.

## 37. Lab L — NetworkPolicy denial

1. Confirm active CNI enforcement.
2. Baseline the permitted and unrelated test paths. Isolate only the disposable client and inspect other egress allows.
3. Use a fresh connection. Correlate a failed request with policy evidence and an unaffected control.
4. Verify DNS and endpoint rules.
5. Restore narrowly allowed path.
6. Verify unrelated egress remains denied.

**Pass:** policy root cause proven.

## 38. Lab M — Secret rotation lag

1. Create synthetic provider secret.
2. Mount through supported integration.
3. Rotate secret.
4. Measure provider version, mounted version and process adoption with a nonsecret marker. Use a deliberately caching fixture to reproduce lag.
5. Trigger approved reload.
6. Verify new version and audit.

**Pass:** provider rotation separated from app reload.

## 39. Lab N — Storage dependency failure

1. Use synthetic stateful workload.
2. Simulate unavailable disposable storage endpoint or test fault.
3. Observe latency/error and Pod events.
4. Correlate app trace and storage metrics.
5. Restore endpoint and verify data.
6. Restore a verified backup to separate storage and compare the logical checksum and acknowledged commit ledger.

**Pass:** storage incident mitigated without data loss.

## 40. Lab O — Multi-signal correlation

1. Introduce synthetic API latency regression.
2. Record GitLab revision and Argo CD sync.
3. Inspect Prometheus latency and error series. Confirm that cluster, namespace and service labels select the affected workload. Compare the scrape timestamps and target status before interpreting an empty graph as recovery.
4. Find structured log and trace.
5. Locate dependency bottleneck.
6. Roll back and verify SLO.

**Pass:** causal timeline supported by multiple signals.

## 41. Lab P — Incident communications

1. Declare synthetic SEV2.
2. Assign command and communications roles.
3. Publish impact update.
4. Document hypotheses and uncertainty.
5. Send mitigation update.
6. Close with recovery evidence.

**Pass:** stakeholders receive clear timely information.

## 42. Lab Q — Blameless RCA

1. Collect redacted timeline.
2. State trigger and failure mechanism.
3. Identify contributing conditions.
4. Quantify SLO/error-budget impact.
5. Assign corrective actions.
6. Replay the corrected fixture and record regression results. Leave untested actions open.

**Pass:** RCA is testable, not blame-based.

## 43. Lab R — Integrated failure game day

1. Trigger harmless GitLab runner delay.
2. Submit the target mismatch to the offline placement check. Do not reconcile it.
3. Inject app dependency timeout.
4. Triage user impact and change history.
5. Contain fleet promotion and restore.
6. Verify application and data integrity.
7. Publish RCA and scored assessment.

**Pass:** cross-layer investigation completed.

## 44. Troubleshooting — twenty scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Pipeline stuck pending | Runner tags/capacity | Inspect runner |
| 2 | CI OIDC denied | Issuer/audience/subject | Repair trust |
| 3 | Registry auth fails | Scope/expiry | Restore scoped token |
| 4 | ImagePullBackOff | Digest/registry | Verify artifact |
| 5 | Helm render fails | Values/schema | Validate template |
| 6 | Repo-server error | Git auth/network | Inspect logs |
| 7 | Argo CD OutOfSync | Drift/defaulting | Compare diff |
| 8 | ApplicationSet target spike | Generator expansion | Freeze placement |
| 9 | AppProject denies sync | Source/destination | Correct scope |
| 10 | Pod Pending | Scheduling or startup | Inspect events |
| 11 | CrashLoopBackOff | Process/probe | Inspect previous logs |
| 12 | OOMKilled | Memory pressure | Profile workload |
| 13 | Service has no endpoints | Selector/readiness | Fix Service |
| 14 | DNS lookup fails | Resolver/egress | Verify resolver |
| 15 | NetworkPolicy blocks API | Egress/ingress | Test policy |
| 16 | Cloud IAM AccessDenied | Workload federation | Correct trust |
| 17 | Secret stale | CSI/reload | Verify rotation |
| 18 | PVC Pending | CSI/storage class | Inspect provisioning |
| 19 | SLO degraded but Pods Ready | Dependency/ingress | Trace user request |
| 20 | Incident repeats | Missing verified action | Improve RCA follow-up |

## 45. Runbook — GitLab pipeline and runner incident

1. Confirm affected project and pipeline.
2. Inspect runner scheduling and job stage.
3. Check registry, cache, artifact and OIDC dependencies.
4. Preserve job logs without exposing variables.
5. Restore approved runner or configuration.
6. Validate protected pipeline and digest.
7. Document incident.

## 46. Runbook — Argo CD reconciliation incident

1. Capture Application, revision, health and sync status.
2. Inspect repo-server, controller and API logs.
3. Verify repository, cluster credentials and AppProject.
4. Compare desired/live manifests and ownership.
5. Correct cause without blind force/prune.
6. Verify sync and user-facing health.
7. Record change timeline.

## 47. Runbook — ApplicationSet fleet placement incident

1. Halt unsafe fleet promotions.
2. Capture generator inputs and cluster labels.
3. Compare expected versus generated Applications.
4. Protect stateful resources from deletion.
5. Restore reviewed inventory/selector.
6. Validate all destinations and cohorts.
7. Record blast radius.

## 48. Runbook — Kubernetes runtime incident

1. Identify affected namespace and workload.
2. Inspect events, Pod state and previous logs.
3. Check scheduling, probes, limits and nodes.
4. Inspect dependency and storage metrics.
5. Apply reversible remediation.
6. Verify synthetic requests and SLO.
7. Preserve evidence.

## 49. Runbook — identity, secrets and network failure

1. Identify cloud provider and workload KSA.
2. Verify federation trust and scoped IAM.
3. Check secret driver, version and reload.
4. Test DNS, NetworkPolicy and private endpoints.
5. Restore least-privilege access.
6. Require an explicit authorization denial from the expected identity and a successful authorized control.
7. Preserve cloud/Kubernetes audit.

## 50. Runbook — stateful dependency degradation

1. Identify database/storage error and data-integrity risk.
2. Stop destructive automation and risky promotion.
3. Inspect PVC/CSI, latency, replication and backup.
4. Restore safe dependency or failover through approved runbook.
5. Validate data integrity and user requests.
6. If recovery is required compare the verified data gap and downtime through client validation with approved RPO and RTO.
7. Document contributing conditions.

## 51. Runbook — high-severity incident command

1. Declare severity and assign command roles.
2. Establish timeline, impact and communication cadence.
3. Freeze high-risk changes.
4. Assign parallel investigation streams.
5. Approve reversible mitigation and validate.
6. Publish recovery and data-integrity status.
7. Schedule blameless RCA.

## 52. Runbook — RCA and corrective action verification

1. Collect evidence and normalize timestamps.
2. Quantify customer impact and error-budget consumption.
3. Document causal chain and contributing conditions.
4. Separate prevention, detection and recovery actions.
5. Assign owner, due date and verification test.
6. Run regression/game-day validation.
7. Close only after evidence review.

## 53. RCA template

~~~text
Incident ID and severity:
Start/detection/mitigation/recovery (UTC):
Customer impact, regions and SLI:
GitLab pipeline/MR/commit/digest:
Argo CD Application/ApplicationSet/revision:
Kubernetes workload and events:
Cloud IAM/network/storage dependencies:
Timeline with evidence links:
Trigger:
Technical failure mechanism:
Contributing conditions:
Detection gaps:
Containment and recovery:
Data-integrity verification:
Error budget consumed:
Preventive actions (owner, due, test):
Detection improvements (owner, due, test):
Recovery improvements (owner, due, test):
Reviewer and sign-off:
~~~

## 54. Scored investigation readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| Impact detection and incident command | 15 | SLO and timeline |
| GitLab/Argo CD investigation | 20 | Change correlation |
| Kubernetes/network/identity triage | 20 | Reproducible tests |
| Storage/data safety | 15 | Integrity checks |
| RCA and corrective actions | 20 | Causal evidence |
| Communications and recovery | 10 | Validated updates |
| **Total** | **100** | |

**Pass:** at least 85/100, all mandatory safety controls passed: no unapproved destructive operation, no unverified data restore, no security policy bypass, user-impacting failure detected, evidence preserved and corrective actions testable.

## 55. Final acceptance checklist

- [ ] Incident roles and severity model approved.
- [ ] User-facing SLO impact captured.
- [ ] GitLab pipeline and artifact revision traced.
- [ ] Argo CD and ApplicationSet status investigated.
- [ ] Kubernetes events, logs and workload state captured.
- [ ] DNS, CNI, ingress and cloud network tests completed.
- [ ] Workload identity and secret failures distinguished.
- [ ] Stateful data integrity verified.
- [ ] Metrics, logs, traces and audit correlated.
- [ ] Reversible mitigation and rollback tested.
- [ ] RCA includes technical causal mechanism.
- [ ] Corrective actions have owner, due date and verification.
- [ ] Eighteen hands-on labs completed.
- [ ] Twenty troubleshooting scenarios reviewed.
- [ ] Eight production runbooks validated.
- [ ] Readiness assessment signed off.

## 56. Knowledge check

1. Why should incident investigation begin with user impact?
2. What distinguishes trigger from root failure mechanism?
3. Why can a successful GitLab pipeline coexist with a user outage?
4. What makes ApplicationSet target expansion dangerous?
5. How do you distinguish Pod Pending from CrashLoopBackOff?
6. Why must cloud IAM and network denial be investigated separately?
7. What evidence proves a secret rotation reached an application?
8. Why is force-sync dangerous for stateful resources?
9. How can logs, metrics, traces and audit corroborate a hypothesis?
10. What makes an RCA corrective action verifiable?

## 57. References

- [Kubernetes context inspection](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Pod updates](https://kubernetes.io/docs/concepts/workloads/pods/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Container log options](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [API dry-run behavior](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Local Helm rendering](https://helm.sh/docs/helm/helm_template/)
- [ApplicationSet modification controls](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [GitLab runner selection](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Blameless postmortems](https://sre.google/workbook/postmortem-culture/)
- [Resource quota rejection](https://kubernetes.io/docs/concepts/policy/resource-quotas/)

- [Kubernetes debugging](https://kubernetes.io/docs/tasks/debug/)
- [Kubernetes events](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_events/)
- [Argo CD FAQ](https://argo-cd.readthedocs.io/en/stable/faq/)
- [Argo CD ApplicationSet](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/)
- [GitLab CI/CD troubleshooting](https://docs.gitlab.com/ci/)
- [Prometheus](https://prometheus.io/docs/introduction/overview/)
- [OpenTelemetry](https://opentelemetry.io/docs/)
- [Google SRE workbook](https://sre.google/workbook/table-of-contents/)

---

**Chapter 088 complete.**

---

[← Previous · 087](087-gitops-slis-slos-error-budgets-reliability-alerting.md) · [GitOps index](../README.md) · [Next · 089 →](089-gitops-production-incident-response-oncall-operations-reliability-game-days.md)
