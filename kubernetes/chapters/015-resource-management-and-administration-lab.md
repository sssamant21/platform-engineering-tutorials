# Chapter 015 — Resource Management and Administration Lab

**Track:** Kubernetes Administration · **Part:** 03 — Kubernetes API and Resource Administration · **Type:** Capstone Project · **Level:** Intermediate–Advanced · **Status:** Draft — execution and acceptance pending

## 1. Project mission

Act as the on-call Kubernetes platform engineer responsible for a new application team's namespace and resource lifecycle. Provision a disposable cluster, discover its API capabilities, establish namespace governance, deploy an application, diagnose a Service outage caused by a selector mismatch, inspect managed fields and rollout behavior, investigate owner references and a blocked deletion, and deliver an evidence-backed operational handover.

This is the **Part 03 capstone** integrating Chapters 011–014. The lab is designed for Windows PowerShell with Docker Desktop, kind, and kubectl. **Do not execute disruptive exercises against production, shared, EKS, AKS, or GKE clusters.**

## 2. Learning outcomes

By the end of the project, you should be able to:

1. Discover the Kubernetes API groups, versions, resource scopes, and schemas served by a cluster.
2. Build namespaced application resources with a documented label and annotation taxonomy.
3. Implement namespace ResourceQuota and LimitRange and diagnose admission failures.
4. Use kubectl selectors, JSONPath, diff, server-side dry run, patch, and rollout history safely.
5. Diagnose and recover a Service selector mismatch using Pod labels and EndpointSlices.
6. Distinguish ReplicaSet reconciliation from garbage collection and verify owner references.
7. Reproduce a synthetic finalizer-blocked deletion and resolve only that controlled lab object.
8. Capture evidence, assess impact, document rollback, and deliver a pass/fail acceptance report.

## 3. Architecture and operating boundaries

Two web replicas and a diagnostic client share one namespace. When a request fails, first determine which stage failed.

| Observation | Question | Evidence |
|---|---|---|
| The API rejects a Pod | Did the request exceed the namespace budget or violate a container limit? | Admission message, quota usage and defaults |
| Both Pods are Ready but HTTP fails | Does the Service select either Pod? | Compare the selector, Pod labels and ready EndpointSlice addresses |
| A deleted Pod reappears | Did a controller replace it? | Compare Pod UIDs and the owning ReplicaSet UID |
| A deleted ConfigMap remains visible | Is cleanup still pending? | Check the original UID, deletion timestamp and finalizer key |

Predict which objects should change in each exercise. Save the evidence before restoring the baseline.

**Isolation caveat:** A namespace provides API resource scope, not automatic network or security isolation. RBAC, policy, and CNI enforcement are separate controls.

## 4. Acceptance matrix

| ID | Test | Pass criteria |
|---|---|---|
| A01 | Context safety | Context is exactly `kind-k8s-admin-ch015` |
| A02 | API discovery | Core, apps, and resource scopes discovered |
| A03 | Namespace governance | Namespace labels, quota, and limits visible |
| A04 | Deployment | 2/2 Ready; Pod labels match selector |
| A05 | Service health | Two ready endpoints and successful in-cluster HTTP |
| A06 | Selector failure | Mismatch leaves two ready Pods but zero ready addresses and a failed HTTP request |
| A07 | Recovery | Original selector restored; HTTP works |
| A08 | Quota enforcement | Control request admitted in dry run, oversized request rejected for CPU quota and absent |
| A09 | Advanced kubectl | Inspect JSONPath and managers, verify rollback and restore two replicas after diff |
| A10 | Reconciliation | Deleted Pod replaced with a different UID |
| A11 | Finalizer | Synthetic deletion blocks, then completes after cleanup |
| A12 | Handover | Evidence, findings, risks, and cleanup recorded |

**Passing this project is not production certification.** It does not test multi-zone resilience, HA control plane, backup/restore, secure multi-tenancy, or production admission-policy completeness.

## 5. Prerequisites and safety gate

Use Windows PowerShell with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Lab F needs a trusted GNU-compatible diff executable on PATH or a configured `KUBECTL_EXTERNAL_DIFF`. The PowerShell alias alone is insufficient.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

Run one block at a time and stop on unexpected errors.

```powershell
# Use a fresh PowerShell session. Close it after cleanup to drop the provider setting.
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Use a local Docker context without environment overrides' }
$env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
$labEndpoint = docker context inspect --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or !$labEndpoint -or $labEndpoint -notmatch '^(npipe:////[.]/pipe/|unix:///)') {
    throw 'Check the local Docker Desktop pipe or Unix socket before creating lab resources'
}
$labEndpoint
if ((Read-Host 'Verify the displayed endpoint belongs to your local Docker Desktop. Type LOCAL to continue') -cne 'LOCAL') {
    throw 'Local engine not confirmed'
}
$engine = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine) { throw 'Check Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch015') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch015 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch015 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch015-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch015Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch015 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch015Kubectl wait --for=condition=Ready node/k8s-admin-ch015-control-plane --timeout=180s
Invoke-Ch015Kubectl get nodes
```

Verify the context is `kind-k8s-admin-ch015` and the only node is the expected Ready control-plane node.

## 6. Lab A — Discover the API and validate resource scope

### Step A1 — Read API discovery

```powershell
Invoke-Ch015Kubectl get --raw /api
Invoke-Ch015Kubectl get --raw /apis
Invoke-Ch015Kubectl api-resources --api-group=apps
Invoke-Ch015Kubectl api-resources --namespaced=true
Invoke-Ch015Kubectl api-resources --namespaced=false
Invoke-Ch015Kubectl explain deployment.spec.selector
```

**Expected:** API groups and resource lists returned; Deployments are namespaced, Namespaces are cluster-scoped.

### Step A2 — Capture baseline

```powershell
Get-Date -Format o
Invoke-Ch015Kubectl version
Invoke-Ch015Kubectl get nodes
Invoke-Ch015Kubectl get namespaces
Invoke-Ch015Kubectl get apiservices
```

Record the server version, context, timestamp, and any APIService issues. Do not collect or share kubeconfig credentials.

## 7. Lab B — Provision a governed namespace

### Step B1 — Create Namespace, ResourceQuota and LimitRange

Persist the Namespace first. A dry run cannot create the namespace needed for later requests. Wait for quota status to populate before deploying Pods.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch015
  labels:
    environment: lab
    team: platform
    cost-center: sandbox
  annotations:
    training.example.com/purpose: "Part 03 administration capstone"
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\namespace.yaml
Invoke-Ch015Kubectl apply --dry-run=server -f .\namespace.yaml
Invoke-Ch015Kubectl apply -f .\namespace.yaml
Invoke-Ch015Kubectl wait '--for=jsonpath={.status.phase}=Active' namespace/ch015 --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch015'] = Invoke-Ch015Kubectl get namespace ch015 -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch015']) { throw 'Missing namespace identity' }

@'
apiVersion: v1
kind: ResourceQuota
metadata:
  name: training-quota
  namespace: ch015
spec:
  hard:
    pods: "6"
    requests.cpu: "1"
    requests.memory: 512Mi
    limits.memory: 1Gi
---
apiVersion: v1
kind: LimitRange
metadata:
  name: container-defaults
  namespace: ch015
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 25m
        memory: 32Mi
      default:
        cpu: 250m
        memory: 128Mi
      max:
        memory: 256Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\governance.yaml

Invoke-Ch015Kubectl apply --dry-run=server -f .\governance.yaml
Invoke-Ch015Kubectl apply -f .\governance.yaml
Invoke-Ch015Kubectl get namespace ch015 --show-labels
Invoke-Ch015Kubectl -n ch015 describe resourcequota training-quota
Invoke-Ch015Kubectl -n ch015 describe limitrange container-defaults
```

**Expected:** namespace Active, quota and limits installed. Admission behavior depends on the resources declared in new Pods.

**Production note:** Quota values here are deliberately small training thresholds, not recommended production defaults.

## 8. Lab C — Deploy application and validate Service discovery

### Step C1 — Create Deployment and Service

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch015
  labels:
    app.kubernetes.io/name: web
    team: platform
spec:
  replicas: 2
  selector:
    matchLabels:
      app.kubernetes.io/name: web
  template:
    metadata:
      labels:
        app.kubernetes.io/name: web
        environment: lab
        team: platform
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          ports:
            - name: http
              containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: http
            periodSeconds: 5
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch015
spec:
  selector:
    app.kubernetes.io/name: web
  ports:
    - port: 80
      targetPort: http
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\application.yaml

Invoke-Ch015Kubectl apply --dry-run=server -f .\application.yaml
Invoke-Ch015Kubectl apply -f .\application.yaml
Invoke-Ch015Kubectl -n ch015 rollout status deployment/web --timeout=180s
Invoke-Ch015Kubectl -n ch015 get pods -o wide --show-labels
Invoke-Ch015Kubectl -n ch015 get endpointslices -l kubernetes.io/service-name=web
```

**Expected:** two Ready Pods and two ready Service endpoints.

### Step C2 — Create a diagnostic client

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: client
  namespace: ch015
spec:
  containers:
    - name: toolbox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          memory: 64Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\client.yaml

Invoke-Ch015Kubectl apply -f .\client.yaml
Invoke-Ch015Kubectl -n ch015 wait --for=condition=Ready pod/client --timeout=180s
Invoke-Ch015Kubectl -n ch015 exec client '--' nslookup web.ch015.svc.cluster.local.
Invoke-Ch015Kubectl -n ch015 exec client '--' wget -T 8 -S -O - http://web/
```

**Expected:** DNS returns the Service IP and HTTP returns NGINX content.

## 9. Lab D — Simulate Service outage and recover

### Step D1 — Establish the baseline

Use the single-stack IPv4 kind network. Count unique ready addresses across all slices and compare them with the web Pod IPs.

```powershell
# Match each ready target UID to its own Pod IP. An address can be reused after replacement.
function Wait-Ch015Endpoints([int]$expected, [string[]]$OriginalUids) {
    for ($i = 0; $i -lt 30; $i++) {
        $slices = Invoke-Ch015Kubectl --request-timeout=10s -n ch015 get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json
        $pairs = @(foreach ($slice in $slices.items) {
            foreach ($endpoint in $slice.endpoints) {
                if ($endpoint.conditions.ready -eq $true -and !$endpoint.conditions.terminating) {
                    if ($endpoint.targetRef.kind -cne 'Pod' -or !$endpoint.targetRef.uid -or !$endpoint.addresses) {
                        throw 'Check the ready endpoint target and address'
                    }
                    foreach ($address in $endpoint.addresses) { "$($endpoint.targetRef.uid)@$address" }
                }
            }
        })
        $unique = @($pairs | Sort-Object -Unique)
        $webPods = Invoke-Ch015Kubectl --request-timeout=10s -n ch015 get pods -l app.kubernetes.io/name=web -o json | ConvertFrom-Json -ErrorAction Stop
        $uids = @($webPods.items | ForEach-Object { $_.metadata.uid } | Sort-Object -Unique)
        $ips = @($webPods.items | Where-Object {
            !$_.metadata.deletionTimestamp -and $_.status.podIP -and
            ($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
        } | ForEach-Object { $_.status.podIP } | Sort-Object -Unique)
        $podPairs = @($webPods.items | ForEach-Object { "$($_.metadata.uid)@$($_.status.podIP)" })
        if ($webPods.items.Count -eq 2 -and $uids.Count -eq 2 -and $ips.Count -eq 2 -and $unique.Count -eq $expected -and
            ($expected -eq 0 -or !(Compare-Object $podPairs $unique))) {
            if ($OriginalUids -and (Compare-Object $OriginalUids $uids)) {
                throw 'Pod identity changed. Restore the selector and record the isolation test as inconclusive.'
            }
            Write-Host "Ready addresses: $expected" $unique
            return $uids
        }
        Start-Sleep -Seconds 2
    }
    throw 'Inspect extra or terminating Pods, Service selector, Pod labels and EndpointSlice conditions'
}
Invoke-Ch015Kubectl -n ch015 get service web -o yaml
Invoke-Ch015Kubectl -n ch015 get pods -o wide --show-labels
$originalWebUids = @(Wait-Ch015Endpoints 2)
$originalWebUids
```

### Step D2 — Introduce a selector mismatch

Keep the two baseline UIDs for both the outage and recovery checks. A replacement can reuse a Pod IP. If the UID set changes, restore the original manifest before repeating the exercise. These samples establish identity at observation time only.

The patch changes only the Service. Run D3 even if a test fails, after capturing the evidence.

```powershell
'{"spec":{"selector":{"app.kubernetes.io/name":"not-web"}}}' |
    Set-Content -ErrorAction Stop -Encoding ascii .\selector.json
Invoke-Ch015Kubectl -n ch015 patch service web --type=merge --patch-file .\selector.json
if ($originalWebUids.Count -ne 2) { throw 'Missing original Pod UIDs. Restore the selector.' }
Wait-Ch015Endpoints 0 -OriginalUids $originalWebUids
Invoke-Ch015Kubectl -n ch015 describe service web
Invoke-Ch015Kubectl -n ch015 get pods -o wide --show-labels
Invoke-Ch015Kubectl -n ch015 exec client '--' nslookup web.ch015.svc.cluster.local.
& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch015 -n ch015 exec client -- wget -T 8 -S -O - http://web/
$failedRequest = $LASTEXITCODE
```

A06 requires two healthy web Pods, zero ready addresses and a connection failure. The ordinary ClusterIP name should still resolve in this lab. A missing binary, failed exec or API error cannot establish a routing failure. If the request still succeeds, check for delayed forwarding rule updates and record the actual result.

### Step D3 — Restore routing

```powershell
Invoke-Ch015Kubectl apply -f .\application.yaml
Invoke-Ch015Kubectl -n ch015 get service web -o yaml
Wait-Ch015Endpoints 2 -OriginalUids $originalWebUids
Invoke-Ch015Kubectl -n ch015 exec client '--' wget -T 8 -S -O - http://web/
```

Require selector value `web`, both ready addresses and HTTP 200 with NGINX content. If recovery fails, inspect the live selector and field ownership before changing DNS.

## 10. Lab E — Enforce quotas and diagnose admission failures

### Step E1 — Establish the budget

| Workload | Pods | CPU requests | Memory requests | Memory limits |
|---|---:|---:|---:|---:|
| Web replicas together | 2 | 50m | 64Mi | 256Mi |
| Diagnostic client | 1 | 10m | 16Mi | 64Mi |
| Baseline total | 3 | 60m | 80Mi | 320Mi |
| Remaining quota | 3 | 940m | 432Mi | 704Mi |

```powershell
Invoke-Ch015Kubectl -n ch015 describe resourcequota training-quota
Invoke-Ch015Kubectl -n ch015 describe limitrange container-defaults
```

Wait for usage to match the table. These are declared quantities, not measured consumption.

### Step E2 — Compare two admission requests

Give both requests a CPU limit of 2. Otherwise the LimitRange could inject a 250m limit and invalidate the larger request before quota is tested. This namespace caps requested CPU but does not cap aggregate CPU limits.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: oversized
  namespace: ch015
spec:
  containers:
    - name: nginx
      image: nginx:stable
      resources:
        requests:
          cpu: "2"
          memory: 32Mi
        limits:
          cpu: "2"
          memory: 128Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\oversized.yaml

$source = Get-Content -Raw .\oversized.yaml -ErrorAction Stop
$control = $source -replace '(?m)(requests:\s*cpu:) "2"', '$1 100m'
if ($control -eq $source) { throw 'Check the CPU request in oversized.yaml' }
$control | Set-Content -ErrorAction Stop -Encoding ascii .\control.yaml
Invoke-Ch015Kubectl create --dry-run=server -f .\control.yaml -o yaml
```

The control totals 160m and should be admitted with a 100m request and a 2 CPU limit. Inspect the returned resources. Next, submit the original 2 CPU request as a dry run.

```powershell
& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch015 create --dry-run=server -f .\oversized.yaml
if ($LASTEXITCODE -eq 0) { throw 'Expected a quota rejection. Check quota status.' }
```

Require an error naming `training-quota` and `requests.cpu`. The proposed total is 2060m against a 1000m ceiling. A validation error, missing permission or connection failure is inconclusive. Both requests use dry run, so absence alone does not prove rejection.

```powershell
Invoke-Ch015Kubectl -n ch015 get pod oversized --ignore-not-found -o name
Invoke-Ch015Kubectl -n ch015 describe resourcequota training-quota
```

Expect no Pod name and unchanged quota usage. Admission cannot guarantee the scheduler will find capacity.

## 11. Lab F — Advanced kubectl administration

### Step F1 — Query labels, fields, and JSONPath

```powershell
Invoke-Ch015Kubectl -n ch015 get pods -l app.kubernetes.io/name=web -o wide
Invoke-Ch015Kubectl -n ch015 get pods --field-selector=status.phase=Running
Invoke-Ch015Kubectl -n ch015 get pods -o custom-columns='NAME:.metadata.name,NODE:.spec.nodeName,PHASE:.status.phase'
Invoke-Ch015Kubectl -n ch015 get deployment web -o jsonpath='{.metadata.uid}'
```

### Step F2 — Inspect managed fields

```powershell
$web = Invoke-Ch015Kubectl -n ch015 get deployment web -o json --show-managed-fields | ConvertFrom-Json -ErrorAction Stop
$web.metadata.managedFields | Select-Object manager,operation,apiVersion,time
```

### Step F3 — Verify rollout and rollback

Record the starting revision. Change only the Pod template annotation. The patch file avoids inline JSON quoting problems in PowerShell.

```powershell
Invoke-Ch015Kubectl -n ch015 rollout history deployment/web
$priorUid = $web.metadata.uid
$priorRevision = $web.metadata.annotations.'deployment.kubernetes.io/revision'
if (!$priorUid -or $priorRevision -notmatch '^[1-9][0-9]*$' -or $web.spec.template.metadata.annotations.'training.example.com/revision') {
    throw 'Verify the initial Deployment and clean template before patching'
}
'{"spec":{"template":{"metadata":{"annotations":{"training.example.com/revision":"2"}}}}}' |
    Set-Content -ErrorAction Stop -Encoding ascii .\revision.json
Invoke-Ch015Kubectl -n ch015 patch deployment web --type=merge --patch-file .\revision.json
Invoke-Ch015Kubectl -n ch015 rollout status deployment/web --timeout=180s
Invoke-Ch015Kubectl -n ch015 rollout history deployment/web
$updated = Invoke-Ch015Kubectl -n ch015 get deployment web -o json | ConvertFrom-Json -ErrorAction Stop
$updated.spec.template.metadata.annotations.'training.example.com/revision'
```

Verify the annotation value is 2 and history shows a new revision. If there were no concurrent changes, undo the last update and confirm the template returned to its prior state.

```powershell
$live = Invoke-Ch015Kubectl -n ch015 get deployment web -o json | ConvertFrom-Json -ErrorAction Stop
if (!$priorUid -or $live.metadata.uid -cne $priorUid -or $priorRevision -notmatch '^[1-9][0-9]*$' -or
    $live.metadata.generation -ne $updated.metadata.generation -or $live.spec.paused -or
    $live.spec.template.metadata.annotations.'training.example.com/revision' -cne '2') { throw 'Check the changed template and revision' }
Invoke-Ch015Kubectl -n ch015 rollout undo deployment/web --to-revision=$priorRevision
Invoke-Ch015Kubectl -n ch015 rollout status deployment/web --timeout=180s
$restored = Invoke-Ch015Kubectl -n ch015 get deployment web -o json | ConvertFrom-Json -ErrorAction Stop
if ($restored.metadata.uid -cne $priorUid -or $restored.status.observedGeneration -ne $restored.metadata.generation -or
    $restored.status.availableReplicas -ne 2 -or $restored.spec.template.metadata.annotations.'training.example.com/revision' -or
    $restored.spec.replicas -ne 2 -or $restored.status.readyReplicas -ne 2) { throw 'Inspect rollback' }
Wait-Ch015Endpoints 2
```

### Step F4 — Preview and restore declarative drift

```powershell
Invoke-Ch015Kubectl -n ch015 scale deployment/web --current-replicas=2 --replicas=3
Invoke-Ch015Kubectl -n ch015 rollout status deployment/web --timeout=180s
# Scope native exit handling to this diff. Exit 1 means a proposed change.
$code = & {
    $PSNativeCommandUseErrorActionPreference = $false
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch015 diff -f .\application.yaml | Out-Host
    $LASTEXITCODE
}
if ($code -eq 0) { throw 'No drift found. Check the replica counts.' }
if ($code -ne 1) { throw 'Diff failed. Check the executable and API access.' }
```

Exit code 1 indicates differences. Review the proposed change from three replicas to two. Stop for unrelated edits. Scaling alone does not change the Pod template, so restore the saved declaration instead of undoing a revision.

```powershell
Invoke-Ch015Kubectl apply -f .\application.yaml
Invoke-Ch015Kubectl -n ch015 rollout status deployment/web --timeout=180s
Invoke-Ch015Kubectl -n ch015 get deployment web
Wait-Ch015Endpoints 2
```

After scale-down, two ready endpoints can coexist with a third Pod that is still terminating. The helper waits for exactly two matching Pods, both Ready, before Lab G takes its UID snapshot. If it times out, inspect the remaining Pods and their events before retrying.

## 12. Lab G — Resource lifecycle and reconciliation

### Step G1 — Trace owner references

```powershell
Invoke-Ch015Kubectl -n ch015 get deployment web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid'
Invoke-Ch015Kubectl -n ch015 get replicasets -l app.kubernetes.io/name=web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,OWNER:.metadata.ownerReferences[0].uid,DESIRED:.spec.replicas'
Invoke-Ch015Kubectl -n ch015 get pods -l app.kubernetes.io/name=web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,OWNER:.metadata.ownerReferences[0].uid'
```

Match the Pod owner UIDs to the active ReplicaSet and its owner UID to the Deployment. Earlier revisions may leave zero-replica ReplicaSets. Wait for any terminating Pods from the scale-down to disappear.

### Step G2 — Delete one managed Pod

Take a fresh snapshot immediately before deletion. Compare UIDs to confirm exactly one replacement and one surviving replica.

```powershell
$before = (Invoke-Ch015Kubectl -n ch015 get pods -l app.kubernetes.io/name=web -o json | ConvertFrom-Json -ErrorAction Stop).items
$stable = @($before | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($before.Count -ne 2 -or $stable.Count -ne 2) { throw 'Repeat the baseline with two Ready Pods and no pending deletion' }
$before.metadata | Select-Object name,uid
$pod = $before[0].metadata.name
Invoke-Ch015Kubectl -n ch015 delete pod $pod --timeout=90s
$recovered = $false
for ($i = 0; $i -lt 36; $i++) {
    $after = (Invoke-Ch015Kubectl --request-timeout=10s -n ch015 get pods -l app.kubernetes.io/name=web -o json | ConvertFrom-Json -ErrorAction Stop).items
    $new = @($after | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
    $ready = @($after | Where-Object {
        !$_.metadata.deletionTimestamp -and ($_.status.conditions | Where-Object {
            $_.type -eq 'Ready' -and $_.status -eq 'True'
        })
    })
    if ($before[0].metadata.uid -notin $after.metadata.uid -and
        $after.Count -eq 2 -and $new.Count -eq 1 -and $ready.Count -eq 2) {
        $recovered = $true
        break
    }
    Start-Sleep -Seconds 5
}
if (!$recovered) { throw 'Inspect scheduling, events and concurrent rollouts' }
$after.metadata | Select-Object name,uid
```

One UID should be new. This single-container exercise checks NGINX readiness after replacement. Deleting a Pod can interrupt active requests.

The Deployment still requests two replicas. This is reconciliation. Garbage collection follows owner references when an owner disappears.

## 13. Lab H — Synthetic finalizer and blocked deletion

This exercise deliberately blocks deletion of a **lab-only ConfigMap**. It does not modify production finalizers or cloud resources.

### Step H1 — Create a synthetic finalizer

```powershell
@'
apiVersion: v1
kind: ConfigMap
metadata:
  name: finalizer-demo
  namespace: ch015
  finalizers:
    - training.example.com/cleanup
data:
  purpose: "safe deletion exercise"
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\finalizer.yaml

$created = Invoke-Ch015Kubectl create -f .\finalizer.yaml -o json | ConvertFrom-Json -ErrorAction Stop
$demoUid = $created.metadata.uid
if (!$demoUid -or $created.data.purpose -ne 'safe deletion exercise' -or
    $created.metadata.finalizers.Count -ne 1 -or
    $created.metadata.finalizers[0] -cne 'training.example.com/cleanup') { throw 'Unexpected training object' }
$demoUid
```

**Expected:** ConfigMap exists with `training.example.com/cleanup` finalizer.

### Step H2 — Request deletion without waiting

```powershell
Invoke-Ch015Kubectl -n ch015 delete configmap finalizer-demo --wait=false
Invoke-Ch015Kubectl -n ch015 get configmap finalizer-demo -o jsonpath='{.metadata.deletionTimestamp}'
Invoke-Ch015Kubectl -n ch015 get configmap finalizer-demo -o jsonpath='{.metadata.finalizers}'
```

Expect a timestamp and the original finalizer. No controller handles this training key, so waiting longer cannot finish the cleanup.

Record the original UID, timestamp and key now for A11.

### Step H3 — Resolve the synthetic finalizer

The exercise created a marker with no external cleanup obligation. Use the UID returned by H1. Stop if you lost the original session or see any unexpected state. Never substitute a different object or use this procedure on real finalizers.

```powershell
$demo = Invoke-Ch015Kubectl -n ch015 get configmap finalizer-demo -o json | ConvertFrom-Json -ErrorAction Stop
$m = $demo.metadata
if (!$demoUid -or $m.uid -cne $demoUid -or !$m.resourceVersion -or !$m.deletionTimestamp -or
    $m.name -cne 'finalizer-demo' -or $m.namespace -cne 'ch015' -or
    $demo.data.purpose -cne 'safe deletion exercise' -or $m.finalizers.Count -ne 1 -or
    $m.finalizers[0] -cne 'training.example.com/cleanup') {
    throw 'Stop and inspect the original training object'
}
$operations = @(
    @{ op='test'; path='/metadata/uid'; value=$demoUid }
    @{ op='test'; path='/metadata/resourceVersion'; value=$m.resourceVersion }
    @{ op='test'; path='/metadata/finalizers'; value=@('training.example.com/cleanup') }
    @{ op='remove'; path='/metadata/finalizers/0' }
)
ConvertTo-Json -InputObject $operations -Depth 6 | Set-Content -Encoding ascii -ErrorAction Stop .\release-training.json
Invoke-Ch015Kubectl -n ch015 patch configmap finalizer-demo --type=json --patch-file .\release-training.json
Invoke-Ch015Kubectl -n ch015 wait --for=delete configmap/finalizer-demo --timeout=60s
Invoke-Ch015Kubectl -n ch015 get configmap finalizer-demo --ignore-not-found -o name
```

The API evaluates all three tests before removal in one JSON Patch request. A replacement object, concurrent update or different finalizer list causes the patch to fail. If that happens, inspect the changes and stop. Do not drop the tests or retry blindly. Expect the final lookup to print no name. Record the final lookup result for A11.

## 14. Incident simulation and evidence-based triage

### Scenario 1 — Application unavailable through Service

1. Verify the correct cluster and namespace.
2. Inspect Deployment/Pod readiness.
3. Inspect Service selector and Pod labels.
4. Inspect EndpointSlices.
5. Query DNS separately from HTTP.
6. Restore the declared selector.
7. Confirm endpoint and HTTP recovery.

### Scenario 2 — Pod creation rejected

1. Read the exact API admission error.
2. Inspect ResourceQuota and LimitRange.
3. Compare requested resources with remaining quota.
4. Confirm the rejected object does not exist.
5. Change the request or quota through an approved process.

### Scenario 3 — Resource stuck Terminating

1. Capture UID, deletionTimestamp, owner references, and finalizers.
2. Identify the finalizer owner/controller.
3. Inspect controller health, RBAC, events, and dependencies.
4. Prefer restoring normal cleanup.
5. Escalate manual removal only with documented owner approval and orphan-risk assessment.

### Read-only evidence commands

```powershell
Invoke-Ch015Kubectl get nodes
Invoke-Ch015Kubectl -n ch015 get 'deployment,replicaset,pod,service' -o wide
Invoke-Ch015Kubectl -n ch015 get endpointslices -l kubernetes.io/service-name=web
Invoke-Ch015Kubectl -n ch015 describe resourcequota training-quota
Invoke-Ch015Kubectl -n ch015 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch015Kubectl -n ch015 logs -l app.kubernetes.io/name=web --prefix=true --tail=100 --timestamps
```

Do not collect Secret contents or raw kubeconfig credentials in the acceptance report.

## 15. Operational handover template

Create a local `CH015-ACCEPTANCE-REPORT.md` after executing the lab:

```markdown
# Chapter 015 — Kubernetes Resource Administration Acceptance

Date/time:
Operator:
Reviewer:
Cluster/context: kind-k8s-admin-ch015
Namespace: ch015
Kubernetes server version:

| Test ID | Status (Pass/Fail/Blocked/Not Run) | Evidence | Notes |
|---|---|---|---|
| A01 | | | |
| A02 | | | |
| A03 | | | |
| A04 | | | |
| A05 | | | |
| A06 | | | |
| A07 | | | |
| A08 | | | |
| A09 | | | |
| A10 | | | |
| A11 | | | |
| A12 | | | |

Incidents reproduced:
Root cause(s):
Remediation(s):
Rollback / recovery:
Risks and open issues:
Cleanup confirmation:
Final acceptance decision:
```

**Acceptance rule:** A test passes only with observed evidence. Mark unexecuted steps **Blocked/Not Run**, never Pass. Record failures and remediation, then rerun failed checks. Leave A12 open until cleanup is confirmed. All twelve rows need a pass for project acceptance.

## 16. Production hardening checklist

- Use explicit contexts, namespace scoping, and least-privilege RBAC.
- Standardize labels for application identity, ownership, environment, and FinOps.
- Treat Service selectors and Deployment selectors as routing/control-plane contracts.
- Review quotas and defaults against real workload requirements.
- Use server-side dry runs and diffs before changes.
- Track field ownership when GitOps/controllers share resource management.
- Prefer controlled rollouts over manual Pod deletion.
- Inspect owner references and deletion propagation before destructive actions.
- Avoid forced deletion or finalizer removal without cleanup verification.
- Audit changes and preserve sanitized incident evidence.

## 17. Cleanup and rollback

Save the evidence before cleanup. Verify the engine, single node and namespace labels. Stop if the synthetic ConfigMap remains and inspect H2 before continuing.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch015)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch015-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch015Kubectl get nodes
Invoke-Ch015Kubectl get namespace ch015 --show-labels
$remainingDemo = Invoke-Ch015Kubectl -n ch015 get configmap finalizer-demo --ignore-not-found -o name
if ($remainingDemo) { throw 'Check the training finalizer before cleanup' }
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch015-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch015')) {
    $currentId = Invoke-Ch015Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch015Kubectl delete namespace ch015 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch015-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch015 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch015') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`. Record cleanup in A12.

## 18. Final acceptance checklist

- [ ] API discovery and resource scope verified.
- [ ] Namespace, labels, annotations, quota, and limits created.
- [ ] Two-replica application deployed and healthy.
- [ ] Service DNS, endpoints, and HTTP verified.
- [ ] Selector mismatch reproduced and recovered.
- [ ] Quota admission rejection reproduced.
- [ ] Advanced kubectl filtering, diff, and managed fields inspected.
- [ ] Deployment rollout and rollback verified.
- [ ] Owner references and Pod reconciliation verified.
- [ ] Synthetic finalizer blocked and then completed deletion.
- [ ] Evidence report written with pass/fail outcomes.
- [ ] Disposable cluster and resources cleaned up.

## 19. Knowledge check

1. Why is namespace isolation insufficient for multi-tenancy security?
2. What is the operational impact of a Service selector mismatch?
3. How do ResourceQuota and LimitRange differ?
4. Why can `kubectl diff` exit with code 1?
5. What is the difference between `resourceVersion` and UID?
6. How is ReplicaSet reconciliation different from garbage collection?
7. Why can a deleted resource remain visible with deletionTimestamp?
8. What risks arise from manually removing a real finalizer?
9. What evidence should be preserved before production remediation?
10. What is required to promote a chapter from Draft to Lab Validated?

### Answer guide

1. Namespaces scope resources. Access, network enforcement and workload security require separate controls.
2. A selector mismatch can leave a valid Service IP with no ready backends while the Pods remain healthy.
3. Quota limits aggregate usage. LimitRange applies defaults and constraints to individual resources at admission.
4. Exit code 1 reports proposed differences. Review them before applying.
5. UID identifies one object lifetime. ResourceVersion identifies a stored version for concurrency checks.
6. The ReplicaSet restores the desired count. Garbage collection cleans up dependents according to owner references and deletion policy.
7. A deletion timestamp can coexist with outstanding finalizers or a grace period.
8. Removing a real finalizer can skip cleanup and orphan data, identities or provider resources.
9. Preserve target identity, timestamps, UIDs, state, relevant events, sanitized errors and the planned recovery.
10. Run the complete lab and record observed results for A01–A12, including cleanup. Static review alone cannot validate the lab.

### Official references

- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Limit ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [EndpointSlice readiness](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Service selectors](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Finalizers](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/)
- [Diff exit codes](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [Managed fields in kubectl get](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_get/)
- [Patch files](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/)
- [Dry-run and API operations](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Deployment revisions](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Owners and dependents](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/)
- [kind configuration](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [RFC 6902 JSON Patch](https://www.rfc-editor.org/info/rfc6902/)

## 20. Part 03 checkpoint and next chapter

| Chapter | Title | Writing status |
|---|---|---|
| 011 | Kubernetes API and API Resources | Draft |
| 012 | Namespaces, Labels and Annotations | Draft |
| 013 | kubectl Advanced Administration | Draft |
| 014 | Resource Lifecycle, Finalizers and Garbage Collection | Draft |
| 015 | Resource Management and Administration Lab | Draft |

All five chapters have received a first content review. Live execution and independent acceptance remain pending. See the [validation tracker](../PROGRESS-TRACKER.md).

---

[← Previous · 014](014-resource-lifecycle-finalizers-and-garbage-collection.md) · [Chapter index](../README.md) · [Next · Chapter 016 — Pod Architecture and Lifecycle →](016-pod-architecture-and-lifecycle.md)
