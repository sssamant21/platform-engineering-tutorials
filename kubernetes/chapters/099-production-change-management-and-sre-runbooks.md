# Chapter 099 — Production Change Management and SRE Runbooks

**Track:** Kubernetes Administration · **Part 20 — Advanced Platform Engineering and Production Operations**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SREs, Kubernetes administrators, platform engineers, incident commanders, change approvers  
**Prerequisites:** Chapters 011–020, 041–050, 071–098; kubectl, PowerShell 7.4 or newer, Git, approved GitOps workflow, observability dashboards, and a disposable staging cluster.

## Learning outcomes

Classify change risk, prepare evidence-based change requests, design safe deployment waves, perform production preflight checks, observe rollout health, decide rollback versus forward-fix, coordinate incident response, author actionable runbooks, and conduct post-change reviews. Practice the workflow in 16 hands-on labs without making unapproved production changes.

## 1. Production change management principles

A production change is any intentional modification that can affect availability, latency, data integrity, security, capacity or cost. Examples include Kubernetes upgrades, node pool changes, storage modifications, policy enforcement, network changes, application rollouts and operator upgrades.

**A successful `kubectl rollout status` means a Deployment rollout completed according to Kubernetes readiness rules. It does not prove end-to-end customer health.** Validate service-level indicators and dependencies separately.

Plan the change and its recovery together. Approve the exact scope, repeat preflight immediately before each wave, observe the result and record who decided to proceed, hold or recover. Close only after a sustained verification window.

Distinguish **standard** (preapproved low-risk), **normal** (reviewed) and **emergency** (time-critical with retrospective review) changes according to organizational policy. Never use emergency classification merely to bypass routine controls.

## 2. Change classification and risk scoring

Assess blast radius, reversibility, state/data impact, customer criticality, timing, dependency count, prior test evidence, security exposure and operational familiarity.

| Change | Typical risk | Special control |
|---|---|---|
| Stateless Deployment with canary | Lower, if proven | SLO-based promotion |
| Node group right-sizing | Medium | PDB/capacity validation |
| CNI or DNS configuration | High | Network recovery plan |
| CRD/operator upgrade | High | API compatibility and conversion plan |
| StatefulSet/storage migration | High | Backup/restore, data integrity |
| Control-plane upgrade | High | Supported version-skew and provider runbook |
| RBAC/admission policy enforcement | Medium–high | Positive/negative authorization tests |

These are examples, not universal risk ratings. Document who may approve each risk class and what independent review is required.

For this exercise rate impact and likelihood from 1 to 3 each. Multiply them. Treat scores 1–2 as low, 3–4 as medium and 6–9 as high. A shared DNS change with fleet-wide impact (3) and plausible failure (2) scores 6. Require specialist review for irreversible data or security changes regardless of score. Missing recovery evidence blocks promotion at any score.

## 3. Lab 01 — Establish the change boundary

Work only on a disposable staging cluster with a dedicated `ch099` namespace provisioned by its owner. Confirm the provider account, cluster resource ID, namespace owner, workload, on-call coverage and UTC window against the approved change. Obtain the API URL, username and namespace UID independently from the enrollment record. Use a trusted, protected kubeconfig. Inspect credential plugins before use.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$file099 = Read-Host 'Absolute path to trusted staging kubeconfig'
$context099 = Read-Host 'Approved context'
$url099 = Read-Host 'Approved HTTPS API URL'
$user099 = Read-Host 'Expected Kubernetes username'
$uid099 = Read-Host 'Expected ch099 namespace UID'
if (!$context099 -or !$user099 -or !$uid099 -or $url099 -notlike 'https://*' -or
    !(Test-Path -LiteralPath $file099 -PathType Leaf)) { throw 'Incomplete target' }
$file099 = (Resolve-Path -LiteralPath $file099).Path
$target099 = @('--kubeconfig', $file099, '--context', $context099, '--namespace', 'ch099')
function Invoke-Ch099 {
    kubectl @target099 '--request-timeout=20s' @args
    if ($LASTEXITCODE -ne 0) { throw "kubectl failed ($LASTEXITCODE)" }
}
function Confirm-Ch099 {
    $cfg = Invoke-Ch099 config view --minify -o json | ConvertFrom-Json
    $cluster = $cfg.clusters[0].cluster
    if ($cluster.server -cne $url099 -or $cluster.'insecure-skip-tls-verify') { throw 'Check URL and TLS' }
    $who = Invoke-Ch099 auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($who -cne $user099) { throw 'Unexpected principal' }
    $uid = Invoke-Ch099 get namespace ch099 -o 'jsonpath={.metadata.uid}'
    if ($uid -cne $uid099) { throw 'Namespace identity changed' }
}
Confirm-Ch099
Invoke-Ch099 get 'deployments,statefulsets,daemonsets'
```

Keep the same session. Stop on any mismatch, inaccessible evidence or unapproved workload. The namespace UID detects recreation. A restored copy can retain the UID, so verify the provider identity separately. These functions scope the examples but do not restrict permissions. Use least privilege and request scoped reports from the owner for restricted cluster-wide checks.

## 4. Lab 02 — Write a complete change request

Use this template:

```text
Change ID:
Title:
Owner / technical reviewer / approver:
Environment, cluster and namespace:
Business purpose:
Scope and excluded systems:
Current state / desired state:
Risk and blast radius:
Dependencies and customer impact:
Implementation window (time zone):
Preflight checks:
Validation and SLO thresholds:
Rollback trigger and latest safe rollback time:
Rollback procedure and data implications:
Communication / escalation:
Evidence and audit links:
```

Include Git revision, image digest, IaC plan, affected Kubernetes resources, deployment method, expected duration and decision checkpoints. Avoid vague acceptance statements such as "looks good."

**Worked checkpoint.** The window ends at 21:00 UTC. Reserve 12 minutes for recovery, eight for verification and five for uncertainty. Decide by 20:35 UTC or earlier if a schema or data transition would close the recovery path. A ten-minute soak starting at 20:30 cannot finish in time. Hold the release.

## 5. Lab 03 — Preflight health and capacity

```powershell
Confirm-Ch099
Invoke-Ch099 get nodes -L topology.kubernetes.io/zone
Invoke-Ch099 get pods --field-selector=status.phase=Pending
Invoke-Ch099 get 'pdb,hpa,pvc'
Invoke-Ch099 get events --sort-by=.metadata.creationTimestamp
```

Check node Ready and pressure conditions, taints, affinity, quota, requests, storage topology and surge headroom. With two replicas requesting 100m CPU each and one surge Pod, budget at least 300m for the three Pods plus system overhead and any overlapping terminating Pods. Check placement per eligible node. A Pending Pod may be waiting on storage or image pulls. Inspect its conditions and events. Event creation time may precede repeated occurrences.

Where the resource metrics API is available, use `Invoke-Ch099 top nodes` for recent usage. Record missing telemetry as unknown. Compare application latency, errors, traffic, saturation, queues and dependency health to the agreed baseline. Stop for active freezes, conflicting work, degraded service, insufficient capacity, missing recovery evidence or unavailable responders.

## 6. Lab 04 — Validate manifests and configuration

Save this example as `demo.yaml` in a private scratch directory outside watched Git paths. Replace the zero digest with an approved image digest supporting BusyBox sh and httpd for the target architecture before delivery. Check signature, provenance, policy and runtime compatibility. Use a fresh namespace with no competing selector or existing demo objects.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-api
  namespace: ch099
spec:
  replicas: 2
  strategy:
    rollingUpdate: {maxUnavailable: 0, maxSurge: 1}
  selector:
    matchLabels: {app: ch099-demo}
  template:
    metadata:
      labels: {app: ch099-demo}
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: busybox@sha256:0000000000000000000000000000000000000000000000000000000000000000
          command: ["sh", "-ec", "echo release-a > /tmp/index.html && exec httpd -f -p 8080 -h /tmp"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 16Mi}
            limits: {cpu: 100m, memory: 64Mi}
          startupProbe:
            httpGet: {path: /, port: 8080}
            periodSeconds: 2
            failureThreshold: 30
          readinessProbe:
            httpGet: {path: /, port: 8080}
---
apiVersion: v1
kind: Service
metadata:
  name: demo-api
  namespace: ch099
spec:
  selector: {app: ch099-demo}
  ports:
    - port: 80
      targetPort: 8080
```

Use a trusted diff utility on PATH. On Windows install a compatible diff utility first. Review only these two non-secret objects. Diff output can expose sensitive values. The preview uses server-side apply with a lab field manager. Repeat validation with the delivery controller’s actual identity, field ownership and apply mode in the approved pipeline.

```powershell
function Test-Ch099Manifest {
    Confirm-Ch099
    if ($env:KUBECTL_EXTERNAL_DIFF) { throw 'Review external diff configuration first' }
    Get-Command diff -CommandType Application -ErrorAction Stop | Out-Null
    foreach ($kind in @('deployments.apps','services')) {
        Invoke-Ch099 auth can-i patch $kind
    }
    Invoke-Ch099 apply --server-side --field-manager=ch099-preview --dry-run=server -f ./demo.yaml
    kubectl @target099 '--request-timeout=20s' diff --server-side --field-manager=ch099-preview -f ./demo.yaml
    $rc = $LASTEXITCODE
    switch ($rc) {
        0 { 'No difference. Verify the expected target and revision.' }
        1 { 'Differences found. Review every field before approval.' }
        default { throw "Diff failed ($rc)" }
    }
}
Test-Ch099Manifest
```

A permission check covers one verb and resource. It cannot predict admission. Server dry-run evaluates supported admission paths without persisting the requested objects. Webhooks may run. Reject unexpected changes, ownership conflicts and failed checks. Never force conflicts to pass this exercise. Neither preview proves Pods will start.

## 7. Lab 05 — Plan deployment waves and blast radius

Use section 5 to verify capacity and disruption budgets. Start in isolated staging. The section 6 Deployment performs a rolling update. It has no separate control group or traffic weighting. For a production canary, define separate stable and candidate backends, tested routing controls, a decision owner, telemetry by release and a safe way to return traffic to stable.

Example waves are 5%, 25%, then full traffic with a fresh decision after each soak. Measure actual requests per backend. Session affinity, retries and long-lived connections can skew the distribution. For infrastructure changes, isolate one failure domain at a time and preserve recovery capacity.

## 8. Lab 06 — Safe Deployment rollout

Deliver release-a through the approved staging reconciler. Record the applied Git commit, Deployment UID, generation, Pod template and controller-assigned revision. Match the owned ReplicaSet to the reviewed template before trusting the revision. A Git commit and a Deployment revision are different identifiers.

This exercise fixes the desired count at two. During a surge, two available replicas can include an old Pod. Require two total nonterminating replicas, both updated, Ready and available. When terminatingReplicas is absent, inspect the Pod list for deletion timestamps before proceeding. Hold on any remaining terminating Pod.

```powershell
function Test-Ch099Release([ValidateRange(1,2147483647)][int]$revision) {
    Confirm-Ch099
    Invoke-Ch099 rollout history deployment/demo-api
    $before = Invoke-Ch099 get deployment/demo-api -o json | ConvertFrom-Json
    if (!$before.metadata.uid -or !$before.metadata.generation -or $before.metadata.deletionTimestamp -or
        $before.spec.paused -or $before.spec.replicas -ne 2 -or
        $before.metadata.annotations.'deployment.kubernetes.io/revision' -cne [string]$revision) { throw 'Check selected revision' }
    kubectl @target099 rollout status deployment/demo-api "--revision=$revision" --timeout=180s
    if ($LASTEXITCODE -ne 0) { throw 'Hold promotion and inspect rollout' }
    Confirm-Ch099
    $after = Invoke-Ch099 get deployment/demo-api -o json | ConvertFrom-Json
    if ($after.metadata.uid -cne $before.metadata.uid -or $after.metadata.deletionTimestamp -or
        $after.metadata.generation -ne $before.metadata.generation -or
        $after.status.observedGeneration -ne $after.metadata.generation -or
        $after.metadata.annotations.'deployment.kubernetes.io/revision' -cne [string]$revision -or
        $after.spec.paused -or $after.spec.replicas -ne 2 -or $after.status.replicas -ne 2 -or
        $after.status.readyReplicas -ne 2 -or $after.status.updatedReplicas -ne 2 -or
        $after.status.terminatingReplicas -gt 0 -or $after.status.unavailableReplicas -gt 0 -or
        $after.status.availableReplicas -ne 2) { throw 'Hold for stable two-replica rollout evidence' }
    Invoke-Ch099 get deployment/demo-api -o yaml
    Invoke-Ch099 get 'replicasets,pods' -l app=ch099-demo -o wide
    Invoke-Ch099 get endpointslices -l kubernetes.io/service-name=demo-api -o yaml
}
Test-Ch099Release -revision (Read-Host 'Verified positive Deployment revision')
```

Pinning prevents silently following a newer rollout. Check the UID, observed generation, expected updated and available counts, actual container image IDs and ready endpoints. From an authorized in-cluster client, request `http://demo-api.ch099.svc:80/` and verify HTTP 200 and body `release-a`. Keep this test private.

Change only `echo release-a` to `echo release-b`. Repeat section 6, review the diff, sync through GitOps and run the check with the new verified revision. Expect `release-b` after convergence. A client timeout stops the watch. A progress deadline failure is reported in Deployment status. Neither automatically rolls the release back. Hold further waves at the delivery system and inspect events.

## 9. Lab 07 — Verify application SLOs

Before promotion, compare baseline and canary:
- Availability and HTTP error rate.
- p50/p95/p99 latency.
- Request throughput and saturation.
- CPU throttling, memory, restarts and Pending Pods.
- Database connection errors, queue lag and downstream health.
- Customer-critical synthetic transactions.

Define explicit abort thresholds and measurement windows in the change request; do not invent thresholds during an incident. Consider low traffic, seasonality and sample size before interpreting canary data.

**Decision exercise.** For this example require ten complete minutes, fresh telemetry and at least 1,000 requests per cohort. Hold for missing data or an expired decision window. Abort for a failed critical transaction, a candidate 5xx rate of at least 1% or candidate p95 above 300 ms. Escalate data integrity failures immediately regardless of sample size. Set real thresholds against the service objective and error budget before approval.

With 4 errors in 2,000 stable requests and 15 in 1,200 candidate requests, rates are 0.20% and 1.25%. Abort even if rollout status passed. At 0 errors in 20 requests, hold for insufficient volume. Compare equivalent request mixes and inspect dependency changes before attributing cause.

## 10. Lab 08 — Rollback and forward-fix decision

First contain impact and check the latest safe decision time. Compare the last known-good template, referenced configuration, schema compatibility, external side effects and available recovery artifacts. When compatible, revert the specific release-b change through the owning GitOps workflow. Review the rendered diff for unrelated changes. Confirm the reconciler applied the recovery commit, identify its resulting Deployment revision, rerun section 8 and verify release-a and sustained service health.

For a separately managed, disposable Deployment with retained history, inspect a verified earlier revision and preview its undo only.

```powershell
Confirm-Ch099
$prior = Read-Host 'Verified compatible earlier revision'
if ($prior -notmatch '^[1-9][0-9]*$') { throw 'Positive revision required' }
Invoke-Ch099 rollout history deployment/demo-api "--revision=$prior"
Invoke-Ch099 rollout undo deployment/demo-api "--to-revision=$prior" --dry-run=server
```

Stop if history was pruned or the template no longer matches the known-good release. Deployment undo restores a Pod template. It cannot restore Service selectors, external ConfigMaps, Secrets, database contents or CRDs. If old binaries cannot read new writes, isolate affected traffic and engage the data owner for a tested forward fix or coordinated restore. Do not race the reconciler with an imperative undo.

## 11. Lab 09 — Node maintenance and draining

Use a dedicated disposable worker in a multi-node lab. Record its provider ID, UID, readiness and original scheduling state. Stop if already cordoned, shared, under maintenance or needed for quorum. Obtain cluster-wide inventory through the approved operator.

```powershell
Confirm-Ch099
$worker = Read-Host 'Approved disposable worker name'
if ($worker -notmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Invalid node name' }
Invoke-Ch099 get node $worker -o yaml
Invoke-Ch099 get pods -A "--field-selector=spec.nodeName=$worker" -o wide
Invoke-Ch099 get pdb -A
```

1. Map every Pod to its controller, storage and matching budgets. Check allowed disruptions, replacement capacity, placement and application quorum. A PDB limits voluntary evictions through the eviction API. It cannot guarantee replacement placement or prevent involuntary failure.
2. Reconfirm the node UID and maintenance ownership. In the approved disposable exercise use `Invoke-Ch099 cordon $worker`. Verify unschedulable state. Existing Pods stay on the node.
3. If safe, run `kubectl @target099 drain $worker --ignore-daemonsets --timeout=5m` and immediately check `$LASTEXITCODE`. Stop on any failure. DaemonSet Pods remain and mirror Pods cannot be removed through the API. Never bypass eviction safeguards or authorize local data loss just to finish the lab.
4. On a blocked or partial drain, inspect remaining Pods, events, budgets and replacement readiness. A timeout can leave the node cordoned with some Pods already evicted. Escalate unresolved ownership, local data or capacity issues. Do not begin maintenance until all expected evictions and service checks pass.
5. After maintenance and node health verification, recheck identity and ownership. Only if this exercise cordoned a previously schedulable worker and the owner releases it, run `Invoke-Ch099 uncordon $worker`. Verify scheduling state and service health. Uncordoning does not automatically move workloads back.

## 12. Lab 10 — Stateful change readiness

For database/storage changes, add:
- Verified recoverable backup and restore point.
- Replication lag and failover ownership.
- Storage capacity, IOPS and throughput headroom.
- Data migration order and application compatibility.
- Fencing/split-brain prevention when relevant.
- Tested rollback boundaries and recovery time.
- Post-change consistency checks.

```powershell
Confirm-Ch099
Invoke-Ch099 get 'statefulsets,pvc'
Invoke-Ch099 get storageclass
Invoke-Ch099 get pods -o wide
```

Do not treat a healthy StatefulSet as proof that application data is consistent. Prefer database-native validation.

For a schema change, rehearse adding a compatible field, rolling out dual-compatible readers and writers, verifying the backfill and retiring the old field in a later change. Identify the exact point where the old writer becomes unsafe. Compare transaction checkpoints and application invariants after a restore into isolation.

## 13. Lab 11 — Network, DNS and admission changes

High-blast-radius changes require independent access paths and narrowly scoped tests. For NetworkPolicy, verify permitted and blocked traffic. For CoreDNS/CNI changes, verify resolution, service routing and external connectivity. For admission changes, test compliant and noncompliant manifests before enforcement.

```powershell
Confirm-Ch099
Invoke-Ch099 get networkpolicy
Invoke-Ch099 get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
Invoke-Ch099 get events --sort-by=.metadata.creationTimestamp
```

Never disable all admission controls or open all network traffic as a routine rollback.

Keep the destination and port fixed while changing only the caller. Correlate denied traffic with enforcement logs. A DNS failure is inconclusive. Verify webhook selectors, failure policy, certificate validity and service endpoints. Distinguish an expected policy denial from an unreachable webhook or missing RBAC permission.

## 14. Lab 12 — Change communications and command roles

For a planned high-risk change, assign:
- Change lead: implementation and stop/go decisions.
- Technical operator: executes approved steps.
- Independent verifier: validates SLOs and safety gates.
- Incident commander: takes over if the change becomes an incident.
- Communications lead: publishes stakeholder updates.
- Scribe: records timeline and decisions.

Example update:

```text
Change: CHG-1234
Window: 2026-12-24 20:00–21:00 UTC
Scope: staging Kubernetes node pool
Current phase: preflight at 20:05 UTC
Customer impact: none observed
Next checkpoint: 20:20 UTC
Rollback trigger: failed critical transaction or lost redundancy
Owner: platform on-call
```

Use actual timestamps, time zones and evidence in live communications.

## 15. Lab 13 — Incident during a change

Start with a healthy release-a and a private synthetic monitor routed only to the lab receiver. Capture a successful request, the Service selector and ready EndpointSlices. Arrange a timed recovery and assign an operator and verifier. Stop if any real customer traffic shares the path.

In a dedicated staging commit change only the Service selector value from `ch099-demo` to `ch099-no-match` after confirming no Pods have that label. Leave the Deployment unchanged. Sync only the lab path.

```powershell
Confirm-Ch099
Invoke-Ch099 get service/demo-api -o yaml
Invoke-Ch099 get pods -l app=ch099-demo --show-labels
Invoke-Ch099 get endpointslices -l kubernetes.io/service-name=demo-api -o yaml
```

After convergence expect no ready backends for the Service, a failed fresh request and a lab alert. Pods may remain Ready. If the request succeeds, inspect cached connections, alternative routes and actual reconciliation before drawing conclusions. If the alert is missing, record a monitoring gap and recover promptly.

Freeze promotion, name the incident commander and revert the selector commit through Git. Deployment undo cannot repair this fault. Verify the restored selector, ready addresses, successful fresh requests, alert resolution and an unchanged Deployment revision. Record UTC detection and recovery times, handoff, impact and evidence. Redact tokens, customer data and sensitive configuration.

## 16. Lab 14 — Write a reusable SRE runbook

Runbook template:

```text
Title / owner / last review date
Trigger and severity
Symptoms and user impact
Prerequisites and required permissions
Safety warnings and stop conditions
Diagnosis commands and expected interpretation
Decision tree and escalation contacts
Mitigation and rollback commands
Data integrity and security checks
Post-recovery validation
Evidence to capture
Known limitations / references
```

A runbook must specify what the operator should expect from each command and what to do if the result differs. Avoid unexplained copy-paste commands, broad wildcards and unbounded delete operations.

**Example decision.** When the synthetic check fails, compare the Service selector with the Pod labels and inspect all matching EndpointSlices. If they disagree after a Service-only release, restore the reviewed selector. If ready addresses exist, investigate target ports, DNS, network policy and application responses before changing the selector. Escalate unexplained discrepancies to the service owner.

## 17. Lab 15 — Game day and tabletop review

Simulate these scenarios without impacting production:
1. Deployment rollout passes but p95 latency worsens.
2. Node drain is blocked by PDBs.
3. GitOps restores an undesired manifest after manual rollback.
4. CRD/operator upgrade leaves a conversion webhook unavailable.
5. Stateful change completes but replication/data checks fail.

For each, record decision owner, stop condition, diagnostic evidence, rollback/forward-fix choice and recovery outcome. Evaluate whether the runbook worked for an engineer who did not author it.

## 18. Lab 16 — Final change acceptance

| Control | Required evidence |
|---|---|
| Authorization | Change ID, reviewer and approval |
| Scope | Cluster/context, namespace, revision, resources |
| Readiness | Baseline SLO, capacity, backups and dependencies |
| Deployment | GitOps sync or rollout evidence |
| Monitoring | Latency, errors, throughput, saturation |
| Recovery | Tested rollback and latest safe decision point |
| Communications | Timestamped updates and escalation |
| Verification | Application, security and data checks |
| Closure | Outcome, exceptions and follow-up owners |

**Acceptance checklist:**
- [ ] Change classification and blast radius reviewed.
- [ ] Preflight completed and stop conditions understood.
- [ ] Implementation and rollback steps independently reviewed.
- [ ] Canary/wave promotion tied to observed SLOs.
- [ ] On-call and stakeholder communications exercised.
- [ ] Failure simulation detected and mitigated in staging.
- [ ] Post-change application and data validation completed.
- [ ] Audit trail, timeline and lessons learned captured.
- [ ] Runbook independently tested.
- [ ] Runtime evidence and technical review recorded.

## 19. Production runbook: change failure response

1. **Stop** promotion and freeze related changes.
2. **Assess** user impact, severity and safety of rollback.
3. **Stabilize** by restoring known-good behavior or isolating the failing component.
4. **Communicate** incident ownership, impact and next update time.
5. **Diagnose** with metrics, logs, events, traces and recent changes.
6. **Recover** through approved rollback or forward-fix, preserving data integrity.
7. **Verify** service SLOs, dependencies, security and capacity.
8. **Close** only after monitoring confirms sustained recovery.
9. **Review** timeline, contributing factors, detection gaps and prevention actions without blame.

## 20. Cleanup and handoff

Remove disposable test workloads through their owning GitOps repository. Confirm scheduling state matches the approved baseline, no test-only routing/policy remains active and no temporary resources incur ongoing cost. Preserve evidence and update runbook ownership/review dates. Never perform production drains, rollback or policy changes solely to complete these labs.

## References

- [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [kubectl apply](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_apply/)
- [kubectl rollout status](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_status/)
- [kubectl rollout undo](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/)
- [kubectl drain](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Safely drain a node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Kubernetes API concepts and dry-run](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Google SRE Workbook — Canarying Releases](https://sre.google/workbook/canarying-releases/)
- [Google SRE Workbook — Incident Response](https://sre.google/workbook/incident-response/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)

**Draft.** Local API and offline checks cover part of this chapter. Full staging exercises and independent review remain open.

---

[← Previous · 098](098-multi-cluster-administration-and-fleet-management.md) · [Chapter index](../README.md) · [Next · Chapter 100 — Advanced Production Recovery Project →](100-advanced-production-recovery-project.md)
