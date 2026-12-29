# Chapter 062 — Container Startup and Image Pull Failures

**Track:** Kubernetes Administration · **Part 13 — Troubleshooting and Incident Response**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, application and platform engineers  
**Prerequisites:** Chapter 061, kubectl, Windows PowerShell, an approved staging cluster, permissions to inspect Pods and Events

## 1. Production scenario

A production Deployment rollout stalls. Some replacement Pods report `ImagePullBackOff`, others `CreateContainerConfigError`, and a third set briefly starts before restarting. The application has fewer Ready replicas and HTTP errors rise. The team needs to identify distinct failure modes before changing image tags, Secrets, ServiceAccounts or application configuration.

**Goal:** diagnose the complete container startup path—from scheduling and image resolution through runtime creation, process execution and readiness—and recover safely without masking the evidence or introducing unreviewed production changes.

### Learning objectives

1. Explain Pod scheduling, image pulling, container configuration, runtime startup and probe transitions.
2. Distinguish `ErrImagePull`, `ImagePullBackOff`, `CreateContainerConfigError`, `CreateContainerError`, `RunContainerError` and `CrashLoopBackOff`.
3. Diagnose registry authorization, DNS, TLS, image architecture, tags, digests and pull policy.
4. Troubleshoot ConfigMaps, Secrets, ServiceAccounts, security contexts, volumes and commands.
5. Collect Events, current/previous logs, container state and rollout history safely.
6. Test representative failures in an isolated namespace.
7. Build an incident runbook with safe rollback, validation and prevention controls.

## 2. Container startup lifecycle

Find the last stage with positive evidence. Kubernetes reports status asynchronously. Several prerequisites can be checked or retried in parallel, so a single ordered list of Events can be misleading.

| Question | Evidence | Where to look next |
|---|---|---|
| Did a controller create the Pod? | Pod UID and owner reference | If absent, inspect ReplicaSet FailedCreate Events and admission responses |
| Was it assigned? | PodScheduled condition and nodeName | If unassigned, check scheduling gates, capacity and volume constraints |
| Can the node prepare it? | Sandbox, volume and init container status | Check FailedCreatePodSandBox, FailedMount and init failures |
| Can the runtime obtain the image? | Pull Events, policy and runtime image ID | Compare registry response, node identity, cache and platform |
| Can the process start? | Container state, start time, previous termination | Check configuration references, command, permissions and runtime |
| Can it serve requests? | Readiness, endpoints and client success | Verify probe behavior and the traffic path |

A Pod can remain Pending after assignment. A Running Pod can still be unready. Inspect the affected container, including init containers, before changing a Deployment.

### Failure classification

| Symptom | Stage | Common causes |
|---|---|---|
| `ErrImagePull` | Image retrieval | Missing image/tag, registry authentication, network/TLS |
| `ImagePullBackOff` | Retrying pull | Earlier pull failed; retry backoff |
| `InvalidImageName` | Image reference | Malformed image name |
| `CreateContainerConfigError` | Configuration | Missing Secret/ConfigMap key, invalid environment reference |
| `CreateContainerError` | Container creation | Runtime, mounts, permissions or invalid creation settings |
| `RunContainerError` | Process start | Invalid command, executable or runtime startup failure |
| `CrashLoopBackOff` | Repeated process failure | Exit, startup failure, probe-triggered restart |
| `ContainerCreating` | Setup in progress | Image pull, CNI, sandbox or volume preparation |
| `Pending` | Pod not yet running | Scheduling, volume, image or setup delay |

**Interpretation rule:** these are symptoms or status reasons. Confirm the actual cause through Events, container state, logs and infrastructure telemetry.

## 3. Production safety and evidence preservation

Start read-only. Before deleting Pods, patching a Deployment or changing registry credentials, record:

- Cluster/context, namespace, owner, Pod UID, node, zone and revision.
- Image reference and digest, pull policy and ServiceAccount name.
- Container waiting reason, last termination reason and exit code.
- Recent Events, current/previous logs and rollout history.
- Registry errors and node-level DNS/TLS/network evidence.
- Ready replicas, EndpointSlices and customer-facing error rate.

Do **not** print Secret values into tickets, shell transcripts or shared logs. Do not change production image tags to `latest` as a shortcut. Use reviewed immutable digests where possible. Avoid force deleting stateful workloads.

Use a single PowerShell session for Labs 1–3, 7 and 8. Replace the placeholders and verify the context before querying the workload. Use a separate disposable context for Labs 4–6.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$ns = 'REPLACE_WITH_NAMESPACE'
$pod = 'REPLACE_WITH_POD'
[DateTime]::UtcNow.ToString('o')
```

```powershell
kubectl --context $ctx version
kubectl --context $ctx auth can-i get pods -n $ns
kubectl --context $ctx auth can-i get pods '--subresource=log' -n $ns
kubectl --context $ctx auth can-i list events -n $ns
```

Skip denied checks and record the gap. Pod specifications and Events can contain sensitive details. Keep raw output in the authorized environment and share only redacted excerpts.

## 4. Lab 1 — Identify the failing startup stage

```powershell
function Get-Ch062Pod {
    $raw = kubectl --context $ctx -n $ns get pod $pod -o json
    if ($LASTEXITCODE -ne 0) { throw "Pod unavailable" }
    $raw | ConvertFrom-Json
}
$p = Get-Ch062Pod
$podUid = $p.metadata.uid
if (!$podUid) { throw "Missing Pod identity" }
$p.metadata.ownerReferences | Select-Object -Property @('kind','name','uid')
$p.spec.nodeName
$p.status.phase
$p.status.conditions | Select-Object -Property @('type','status','reason')
$statuses = @($p.status.initContainerStatuses) + @($p.status.containerStatuses)
foreach ($item in $statuses) {
    if (!$item) { continue }
    [pscustomobject]@{
        Container = $item.name
        Waiting = $item.state.waiting.reason
        StartedAt = $item.state.running.startedAt
        Exit = $item.state.terminated.exitCode
        LastExit = $item.lastState.terminated.exitCode
        LastReason = $item.lastState.terminated.reason
        Restarts = $item.restartCount
        Ready = $item.ready
    }
}
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$podUid"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

A missing container status can mean setup is still in progress. Check retained Events and controller state. Use the UTC timestamp guidance in Chapter 056. Do not join records by Pod name alone.

### Decision tree

1. **Pod unscheduled?** Inspect `FailedScheduling`, resource requests, taints, topology and PVCs.
2. **Image pull failed?** Inspect image reference, credentials, registry response, DNS/TLS and rate limits.
3. **Container config failed?** Check Secret/ConfigMap references, keys, volume definitions and ServiceAccount.
4. **Runtime creation failed?** Check CNI, mounts, permissions, security context and node runtime.
5. **Process starts then exits?** Inspect logs, command, exit code and dependencies.
6. **Process runs but not Ready?** Inspect readiness/startup probes and Service endpoints.

## 5. Lab 2 — Diagnose image reference and pull policy

```powershell
$specs = @($p.spec.initContainers) + @($p.spec.containers)
$specs | Where-Object { $_ } | Select-Object -Property @('name','image','imagePullPolicy')
$statuses | Where-Object { $_ } | Select-Object -Property @('name','imageID')
if ($p.spec.nodeName) {
    kubectl --context $ctx get node $p.spec.nodeName -L 'kubernetes.io/os,kubernetes.io/arch'
}
```

Match the declared image to the failing container by name. A runtime image ID may be absent before successful creation. A multi-platform index digest can differ from a platform-specific manifest or runtime ID. Verify the selected platform in the approved registry inventory before treating a difference as drift.

### Image reference anatomy

```text
registry.example.com/team/api:1.2.3
registry.example.com/team/api@sha256:<digest>
```

A tag can move unless the registry enforces immutability. A digest pins content. If a reference includes both a tag and a digest, the digest selects the content.

| Policy | Behavior | Diagnostic implication |
|---|---|---|
| Always | Kubelet requests a pull on each container start. The runtime can reuse cached layers. | A cached layer does not establish registry availability. |
| IfNotPresent | A local image can be reused subject to the node's credential verification policy. | Compare warm and newly provisioned nodes. |
| Never | The node must already have the image. | Check local availability before investigating registry credentials. |

When policy is omitted, a digest-only reference or an explicit non-latest tag defaults to IfNotPresent. A tag-only reference using latest or a name with neither tag nor digest defaults to Always. Verify the admitted Pod because policy can be set by admission. Changing a template's image later does not automatically recalculate its existing pull policy.

**Worked comparison.** Two old nodes run a cached tagged image. A new node reports a pull authorization failure. The old replicas prove that their existing processes work. They cannot establish that the registry currently authorizes a fresh pull. Compare the same digest, effective policy, node pool and identity before changing credentials.

### Failure patterns

| Error clue | Likely investigation |
|---|---|
| `manifest unknown` / `not found` | Repository, tag or digest |
| `unauthorized` / `denied` | Pull credentials, registry permissions |
| `429 Too Many Requests` | Registry throttling / rate limit |
| `no matching manifest` | CPU architecture / OS mismatch |
| `x509` | Certificate chain / trust / expiry |
| DNS lookup error | Node DNS, proxy, VPC resolver |
| Connection timeout | Egress, firewall, proxy, private endpoint |
| `InvalidImageName` | Malformed reference |

**Expected:** classify the error before deciding on remediation.

## 6. Lab 3 — Inspect imagePullSecrets and ServiceAccounts safely

```powershell
$saName = $p.spec.serviceAccountName
$saName
$p.spec.imagePullSecrets | Select-Object -ExpandProperty name
if ($saName) {
    kubectl --context $ctx -n $ns get serviceaccount $saName -o 'jsonpath={.imagePullSecrets[*].name}'
}
```

Review the admitted Pod first. Standard ServiceAccount admission copies pull references when the incoming Pod has none. A later change to the ServiceAccount does not rewrite existing Pod specifications. An existing Pod that already references a corrected Secret can retry. If the reference itself must change, verify it on a newly admitted replacement under change control.

Pull Secrets must be in the Pod namespace and use a supported registry type such as `kubernetes.io/dockerconfigjson`. Ask the credential owner to confirm the named reference, type, registry scope and rotation status. These checks do not require listing Secret objects or printing their contents. A FailedToRetrieveImagePullSecret warning indicates a lookup problem. An unauthorized response indicates the registry rejected the request. Check which credential path the runtime used.

### Private registry checklist

1. Is the repository path and tag/digest correct?
2. Does the image pull Secret exist in the workload namespace?
3. Is it referenced by the Pod or ServiceAccount?
4. Are credentials valid and scoped to the repository?
5. Does the node have egress and DNS connectivity to registry endpoints?
6. Is the registry certificate chain trusted by the node runtime?
7. Are cloud-provider identity mechanisms (for example ECR/ACR integration) configured correctly?

**Important:** Pod workload identity and node/image-pull identity may use different credential paths. An application's ability to call cloud APIs does not prove the node can pull a private image.

## 7. Lab 4 — Reproduce a missing image in staging

Use a separate PowerShell session and an approved disposable Linux cluster. You need permission to create and delete a namespace, create and read Pods and ConfigMaps, patch the synthetic ConfigMap and inspect logs and Events. Verify registry egress and allowed images first. Skip these labs if policy blocks the images. Never weaken admission controls for the exercise.

Create a fresh namespace once for Labs 4–6. Stop if creation fails. Keep the UID for cleanup. The helper polls for up to about 90 seconds and queries Events for the original Pod UID. A timeout is inconclusive. Inspect the evidence before proceeding.

```powershell
$lab = 'REPLACE_WITH_VERIFIED_DISPOSABLE_CONTEXT'
$created = kubectl --context $lab create namespace ch062 -o json
if ($LASTEXITCODE -ne 0) { throw "Namespace creation failed" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace UID" }

function Confirm-Ch062Namespace {
    $currentUid = kubectl --context $lab get namespace ch062 -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$labUid -or $currentUid -ne $labUid) {
        throw "Check namespace identity"
    }
}

function Wait-Ch062Evidence {
    param([string]$Name, [string[]]$Reasons, [string]$ExpectedUid)
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        $raw = kubectl --context $lab -n ch062 '--request-timeout=10s' get pod $Name -o json
        if ($LASTEXITCODE -ne 0) { throw "Check staging Pod" }
        $obj = $raw | ConvertFrom-Json
        if (!$obj.metadata.uid) { throw "Missing Pod UID" }
        if (!$ExpectedUid) { throw "Missing creation UID" }
        if ($obj.metadata.uid -ne $ExpectedUid -or $obj.metadata.deletionTimestamp) { throw "Pod replaced or terminating" }
        $state = $obj.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
        $reason = $state.state.waiting.reason
        $phase = $obj.status.phase
        Write-Host $Name $phase $reason $state.restartCount
        if ($reason -in $Reasons -or $phase -in $Reasons -or $phase -in @('Failed','Succeeded')) { break }
        Start-Sleep -Seconds 3
    } while ($timer.Elapsed.TotalSeconds -lt 90)
    kubectl --context $lab -n ch062 get events --field-selector "involvedObject.uid=$ExpectedUid" | Out-Host
    if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
    if ($reason -notin $Reasons -and $phase -notin $Reasons) {
        Write-Warning "Requested evidence missing for $Name. Inspect the runtime message and Events before scoring."
    }
    return $obj
}
```

Save `ch062-image-failure.yaml`. The intentionally absent tag is a test assumption. An unexpected successful pull means the exercise needs a different approved test reference.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: bad-image
  namespace: ch062
  labels:
    app: ch062-bad-image
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 600
  restartPolicy: Never
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: demo
      image: registry.k8s.io/pause:ch062-nonexistent-tag
      imagePullPolicy: Always
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
```

```powershell
Confirm-Ch062Namespace
$newUid = kubectl --context $lab -n ch062 create -f .\ch062-image-failure.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0) { throw "Check admission and context" }
$imagePod = Wait-Ch062Evidence -ExpectedUid $newUid -Name bad-image -Reasons @('ErrImagePull','ImagePullBackOff')
$demo = @($imagePod.status.containerStatuses | Where-Object name -eq demo)
if (!$imagePod.spec.nodeName -or $demo.Count -ne 1 -or
    $demo[0].state.waiting.reason -notin 'ErrImagePull','ImagePullBackOff') {
    throw 'No assigned Pod with a demonstrated pull failure. Inspect the evidence and clean up.'
}
$demo[0].state.waiting.message
```

**Pass criterion.** A pull failure plus a registry message identifying the missing manifest or tag supports the intended diagnosis. DNS, TLS, rate limiting or access denial indicate a different failure. Preserve the exact distinction. The delay between pull attempts increases up to five minutes. A 90-second observation cannot establish the maximum delay. The Never restart policy applies to an exited container and does not prevent retrying a failed pull before startup.

## 8. Lab 5 — Reproduce a missing ConfigMap key

Save `ch062-config-failure.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: demo-config
  namespace: ch062
data:
  EXISTING_KEY: "present"
---
apiVersion: v1
kind: Pod
metadata:
  name: bad-config
  namespace: ch062
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 600
  restartPolicy: Never
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: demo
      image: busybox:1.36
      imagePullPolicy: IfNotPresent
      command: ["/bin/sh", "-ec"]
      args:
        - |
          test "$REQUIRED_SETTING" = repaired
          echo "configuration verified"
      env:
        - name: REQUIRED_SETTING
          valueFrom:
            configMapKeyRef:
              name: demo-config
              key: MISSING_KEY
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
```

```powershell
Confirm-Ch062Namespace
$createdIds = kubectl --context $lab -n ch062 create -f .\ch062-config-failure.yaml -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
if ($LASTEXITCODE -ne 0) { throw "Inspect partial creation" }
$ids = @{}
foreach ($entry in (($createdIds -join '') -split ';')) {
    if (!$entry) { continue }
    $key, $value = $entry -split '=', 2
    if (!$value -or $ids.ContainsKey($key)) { throw "Invalid creation record" }
    $ids[$key] = $value
}
if (!$ids['Pod/bad-config'] -or !$ids['ConfigMap/demo-config']) { throw "Missing creation identity" }
$configPod = Wait-Ch062Evidence -Name bad-config -Reasons @('CreateContainerConfigError') -ExpectedUid $ids['Pod/bad-config']
$before = $configPod.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
if ($before.state.waiting.reason -ne 'CreateContainerConfigError') { throw "Unexpected failure stage" }
```

Read the Event or waiting message locally. Confirm that the error identifies the required key MISSING_KEY in demo-config. If the image cannot be pulled, resolve the prerequisite before scoring this test.

### Controlled repair

Use a single writer for this lab. Review the intended data change below. The command generates a merge patch with the observed UID and resourceVersion so a concurrent edit or replacement cannot silently receive the repair. On conflict, recheck the object and the original error before proceeding.

```yaml
data:
  MISSING_KEY: "repaired"
```

```powershell
Confirm-Ch062Namespace
$raw = kubectl --context $lab -n ch062 get configmap demo-config -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot read ConfigMap" }
$map = $raw | ConvertFrom-Json -ErrorAction Stop
if (!$map.metadata.uid -or $map.metadata.uid -ne $ids['ConfigMap/demo-config'] -or
    !$map.metadata.resourceVersion -or $map.metadata.deletionTimestamp -or
    $map.data.PSObject.Properties.Name -ccontains 'MISSING_KEY') { throw "ConfigMap changed" }
$patch = @{
    metadata = @{ uid = $map.metadata.uid; resourceVersion = $map.metadata.resourceVersion }
    data = @{ MISSING_KEY = 'repaired' }
} | ConvertTo-Json -Depth 4 -Compress
$file = [IO.Path]::GetTempFileName()
try {
    [IO.File]::WriteAllText($file, $patch, [Text.UTF8Encoding]::new($false))
    kubectl --context $lab -n ch062 patch configmap demo-config --type merge --patch-file $file
    if ($LASTEXITCODE -ne 0) { throw "Patch failed. Recheck the ConfigMap before retrying." }
} finally {
    Remove-Item -LiteralPath $file
}
$fixed = Wait-Ch062Evidence -Name bad-config -Reasons @('Succeeded') -ExpectedUid $configPod.metadata.uid
$done = $fixed.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
if ($fixed.status.phase -ne 'Succeeded' -or $done.state.terminated.exitCode -ne 0) {
    throw "Recovery unverified. Inspect Events and the active deadline."
}
$lines = @(kubectl --context $lab -n ch062 logs bad-config -c demo '--tail=10')
if ($LASTEXITCODE -ne 0 -or $lines.Count -ne 1 -or $lines[0] -cne 'configuration verified') {
    throw "Expected recovery log unavailable"
}
$lines
$loggedUid = kubectl --context $lab -n ch062 get pod bad-config -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or $loggedUid -ne $fixed.metadata.uid) { throw "Recheck log attribution" }
```

Expect the same UID, exit code zero and `configuration verified`. This container had never started. On a successful creation retry it reads the corrected key, checks the value and exits. A running process does not automatically refresh ConfigMap-backed environment variables. Use a reviewed replacement rollout for that case.

## 9. Lab 6 — Reproduce an invalid startup command

Save `ch062-command-failure.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: bad-command
  namespace: ch062
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 600
  restartPolicy: Always
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: demo
      image: busybox:1.36
      imagePullPolicy: IfNotPresent
      command: ["/definitely-not-an-executable"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
```

```powershell
Confirm-Ch062Namespace
$newUid = kubectl --context $lab -n ch062 create -f .\ch062-command-failure.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0) { throw "Inspect admission response" }
$cmdPod = Wait-Ch062Evidence -ExpectedUid $newUid -Name bad-command -Reasons @('RunContainerError','CreateContainerError','CrashLoopBackOff')
$cmdPod.status.containerStatuses | Select-Object -Property @('state','lastState','restartCount') | ConvertTo-Json -Depth 6
```

Look for a runtime error naming the missing executable. The exact reason varies by runtime and release. A process that never started cannot emit application logs. Compare with a shell that starts successfully and then exits nonzero. In that case the runtime can record an application exit and retain output. Kubernetes passes command arguments directly unless you explicitly invoke a shell.

### Common command/entrypoint problems

- Wrong `command` or `args` overrides image ENTRYPOINT/CMD.
- Missing binary or wrong path.
- Missing execute permission.
- Incompatible executable architecture or interpreter.
- Shell syntax assumed when no shell is invoked.
- Working directory, filesystem or read-only root filesystem mismatch.

## 10. Lab 7 — Differentiate startup probes and crash loops

Return to the original read-only session. Choose the affected regular container.

```powershell
$container = 'REPLACE_WITH_CONTAINER'
$current = Get-Ch062Pod
if ($current.metadata.uid -ne $podUid) { throw "Pod replaced" }
$c = $current.status.containerStatuses | Where-Object { $_.name -eq $container }
if (!$c) { throw "Check startup and init container status" }
if ($c.lastState.terminated -and !$c.lastState.terminated.containerID) {
    Write-Warning "Previous runtime ID missing. Preserve termination status and record the log gap."
} elseif ($c.lastState.terminated) {
    kubectl --context $ctx -n $ns logs $pod -c $container --previous --timestamps '--tail=100' '--limit-bytes=32768'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
}
if ($c.containerID -and !$c.state.waiting) {
    kubectl --context $ctx -n $ns logs $pod -c $container --timestamps '--since=15m' '--tail=100' '--limit-bytes=32768'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
} else {
    Write-Warning "No identifiable current runtime. Keep previous logs separate from current evidence."
}
$after = Get-Ch062Pod
$last = $after.status.containerStatuses | Where-Object { $_.name -eq $container }
if ($after.metadata.uid -ne $podUid -or !$last -or $last.restartCount -ne $c.restartCount -or
    $last.containerID -cne $c.containerID -or
    $last.lastState.terminated.containerID -cne $c.lastState.terminated.containerID) {
    throw "Recheck log attribution"
}
```

### Probe responsibilities

| Probe | When it applies | Failure consequence |
|---|---|---|
| Startup | After process start, gates liveness and readiness until success | Kubelet terminates the container after the failure threshold |
| Readiness | While the process runs after startup succeeds | Pod becomes unready and normally stops receiving regular Service traffic |
| Liveness | After startup succeeds | Kubelet terminates the container after the failure threshold |

The effective restart policy determines whether a terminated container runs again. A readiness failure alone does not trigger restart. The endpoint can remain in an EndpointSlice with ready set to false. Check publishNotReadyAddresses and termination conditions before interpreting the flag. A startup probe cannot fix a pull failure or missing executable.

### Example startup probe

```yaml
startupProbe:
  httpGet:
    path: /health/startup
    port: 8080
  periodSeconds: 5
  failureThreshold: 24
readinessProbe:
  httpGet:
    path: /health/ready
    port: 8080
  periodSeconds: 5
livenessProbe:
  httpGet:
    path: /health/live
    port: 8080
  periodSeconds: 10
```

This is a container fragment. The nominal startup allowance is 24 × 5 = 120 seconds after the process starts. Probe scheduling, timeouts and termination handling affect observed timing. Measure cold starts under load. Keep liveness focused on local failures a restart can fix. Tying liveness to a shared database outage can restart every replica simultaneously.

## 11. Lab 8 — Inspect rollout health and select safe remediation

```powershell
$deployment = 'REPLACE_WITH_DEPLOYMENT'
$service = 'REPLACE_WITH_SERVICE'
kubectl --context $ctx -n $ns get deployment $deployment -o wide
kubectl --context $ctx -n $ns rollout history "deployment/$deployment"
kubectl --context $ctx -n $ns get replicasets -o wide
kubectl --context $ctx -n $ns get endpointslices -l "kubernetes.io/service-name=$service" -o wide
```

Follow the owner UIDs as in Chapter 061. Compare desired, updated, Ready and available counts. Verify a new Pod actually serves a successful request. A Deployment's rolling update is controlled by its rollout strategy. A PodDisruptionBudget (PDB) influences voluntary evictions and cannot prevent the Deployment controller from replacing replicas.

### Remediation matrix

| Confirmed issue | Safer corrective action | Verification |
|---|---|---|
| Missing tag/digest | Deploy approved existing immutable image | ImageID, Ready replicas |
| Registry auth denied | Repair scoped pull credential/identity | Pull success, audit |
| Registry DNS/network | Restore node egress/resolution | Node pull succeeds |
| TLS certificate failure | Repair registry/runtime trust chain | Validated TLS pull |
| Missing ConfigMap/Secret key | Restore approved key/reference | Container starts |
| Invalid command | Correct image/command/args | Process stays healthy |
| Incompatible architecture | Publish correct platform image | Runtime starts |
| Slow startup | Fix startup path; tune probe based on evidence | Stable readiness |
| Volume mount failure | Repair CSI/PV topology/permissions | Mount and application health |

**Rollback gate:** if a rollout caused the incident, confirm previous revision compatibility with database schema, API contracts and persisted state before rollback. Do not use blind rollbacks for irreversible migrations.

## 12. Lab 9 — Image registry and runtime incident tabletop

**Scenario:** an application rollout at 14:00 UTC changes its image to a private registry. At 14:02, new Pods show `ImagePullBackOff`. Existing replicas continue serving but capacity is below the PDB target. Events show `unauthorized`; a registry credential was rotated that morning.

### Required incident actions

1. Confirm customer impact, rollout revision and desired/available replicas.
2. Verify the exact image digest and whether the tag exists.
3. Confirm the failing Pod's ServiceAccount and imagePullSecrets references.
4. Validate registry authorization without exposing credentials.
5. Check whether a node-specific egress or identity issue also exists.
6. Preserve healthy existing Pods and avoid disruptive maintenance.
7. Choose credential repair or approved rollback with a documented approver.
8. Verify image pull success, readiness, Service endpoints and request SLIs.
9. Document detection delay, contributing factors and prevention controls.

### Worked decision

Assume six desired replicas, a PDB minimum of five, four Ready old replicas and two replacements waiting on pulls. With four healthy Pods, there is no budget for another healthy eviction. Freeze unrelated drains. Check the Deployment strategy separately. If the same digest fails across node pools and the registry owner confirms the rotated identity lacks repository access, restore the narrowly scoped permission through the approved process. If failures occur on only one pool, compare its runtime credential provider and network path first.

Do not assume the rotation caused the failure simply because it happened earlier. Require a successful fresh pull on a previously affected node, correct image identity, restored replica availability, ready endpoints and customer error and latency recovery. A new image tag alone cannot repair a missing permission.

## 13. Node and runtime troubleshooting escalation

When Kubernetes Events indicate a runtime or node-level failure, escalate using approved node diagnostics:

- Kubelet logs and status.
- Container runtime health (containerd/CRI).
- Image filesystem capacity and inode pressure.
- Registry DNS, proxy, routing, firewall and certificate trust.
- CNI Pod sandbox creation failures.
- CSI volume mount and attach failures.
- Node architecture and runtime compatibility.

For managed EKS/AKS, use approved cloud diagnostics and access mechanisms; do not assume SSH or privileged debug Pods are permitted. Avoid changing container runtime settings on production nodes without a tested change plan.

## 14. Production runbook — Container will not start

### Detect and scope

1. Record cluster, namespace, deployment, Pod, node and incident window.
2. Confirm customer SLIs and available replicas.
3. Determine whether all nodes or only one node/zone are affected.

### Diagnose

1. Inspect `kubectl describe pod`, Events and container waiting reason.
2. Separate image pull from config, runtime, process and probe failures.
3. Check image reference/digest, registry identity and network path.
4. Inspect ConfigMap/Secret references and startup command safely.
5. Correlate rollout, node and registry changes with failure timing.

### Mitigate

1. Preserve existing healthy capacity and PDB protections.
2. Apply only approved image, credential, config or infrastructure changes.
3. Roll back only when compatibility and data safety are confirmed.
4. Verify new Pod starts, becomes Ready and receives traffic.

### Close

Record exact error message, cause, mitigation, detection gap, customer impact and preventive action owner.

## 15. Prevention and operational controls

- Pin production images to immutable digests or enforce immutable tags.
- Validate image existence, platform compatibility and signatures in CI.
- Test registry authentication, pull permissions and network paths before rollout.
- Use scoped image pull credentials with rotation monitoring.
- Validate ConfigMap/Secret references and required keys at deployment time.
- Check container command, entrypoint and startup behavior in staging.
- Configure probes around measured startup and dependency characteristics.
- Alert on sustained unavailable replicas and image pull failure trends.
- Maintain registry redundancy/caching strategy appropriate to the platform.
- Document recovery and rollback ownership.

## 16. Evidence template

```text
Incident:
Cluster/context:
Namespace/workload:
Time window (UTC):
Affected Pod UID / node / zone:
Image tag and digest:
ImagePullPolicy:
ServiceAccount / pull Secret references (names only):
Waiting reason / Event message:
Last exit code / previous logs:
Rollout revision / recent change:
Registry response / network checks:
Customer SLIs and available replicas:
Confirmed cause:
Mitigation and approver:
Rollback plan:
Recovery verification:
Follow-up actions:
```

## 17. Acceptance checklist

- [ ] Container startup stages and failure reasons distinguished.
- [ ] Read-only Pod, Event and log evidence captured.
- [ ] Image tag, digest and pull policy inspected.
- [ ] Registry auth, TLS, DNS and architecture failure paths reviewed.
- [ ] imagePullSecrets and ServiceAccount relationships validated safely.
- [ ] Missing image staging exercise completed or marked not run.
- [ ] Missing ConfigMap key exercise completed or marked not run.
- [ ] Invalid startup command exercise completed or marked not run.
- [ ] Probe behavior distinguished from process exit and runtime errors.
- [ ] Rollout recovery and rollback gates documented.
- [ ] Incident tabletop and runbook acceptance completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 18. Cleanup

Use the original staging session after success or failure. Confirm the namespace has only disposable resources. The 600-second active deadline limits runtime after Pod start. It cannot guarantee scheduling or delete objects. Namespace removal deletes every object in it.

```powershell
Confirm-Ch062Namespace
kubectl --context $lab -n ch062 get 'pods,configmaps'
```

After reviewing the inventory, run the deletion separately.

```powershell
Confirm-Ch062Namespace
kubectl --context $lab delete namespace ch062 '--timeout=120s'
```

Delete local lab YAML files only if no longer needed. This chapter does not mutate production Deployments, registries or nodes.

**Status:** Draft — full runtime validation and independent review pending.

## 19. References

- [Kubernetes Images](https://kubernetes.io/docs/concepts/containers/images/)
- [Pull an Image from a Private Registry](https://kubernetes.io/docs/tasks/configure-pod-container/pull-image-private-registry/)
- [Debug Running Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/)
- [Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Configure Liveness, Readiness and Startup Probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/)
- [ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Kubernetes Troubleshooting](https://kubernetes.io/docs/tasks/debug/)
- [ServiceAccount admission](https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/)
- [Event field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [kubectl patch](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Disruption budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Container command and arguments](https://kubernetes.io/docs/tasks/inject-data-application/define-command-argument-container/)
- [Deployment strategy](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)

---

[← Previous · 061](061-kubernetes-troubleshooting-methodology.md) · [Chapter index](../README.md) · [Next · Chapter 063 — Pending, Evicted, OOMKilled and CrashLoopBackOff Pods →](063-pending-evicted-oomkilled-and-crashloopbackoff-pods.md)
