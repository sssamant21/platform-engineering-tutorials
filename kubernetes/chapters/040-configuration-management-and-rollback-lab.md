# Chapter 040 — Configuration Management and Rollback Lab

**Track:** Kubernetes Administration · **Part 08 — Configuration Management (final capstone)**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 036–039; PowerShell 7.3+, kubectl with Kustomize v5, Helm 4, Docker Desktop and kind

## 1. Production incident scenario

A platform team manages a web application across staging and production-like environments. A configuration change prevents new containers from starting. A subsequent Helm upgrade points to an image absent from the node. Meanwhile, a credential rotation leaves a consumer using an old environment-injected token. Operators must recover without exposing credentials, deleting unrelated resources or assuming that a Deployment rollback restores external state.

**Capstone goal:** integrate ConfigMaps, Secrets, credential rotation, Helm release history, Kustomize overlays, controlled rollback and incident evidence into a repeatable recovery exercise.

### Objectives

1. Establish a healthy, versioned baseline with replica counts and an HTTP response check.
2. Deploy environment-specific configuration with Kustomize.
3. Reproduce a missing-key application configuration failure.
4. Diagnose a failed Helm release and restore a known-good revision.
5. Demonstrate safe overlap and revocation during a simulated credential rotation.
6. Explain configuration drift, rollback limits, and secret-exposure controls.
7. Produce an incident report, recovery checklist and acceptance evidence.

## 2. Architecture and fault boundaries

| Owner | Object or state | Evidence | Recovery |
|---|---|---|---|
| Kustomize overlay | ch040-settings ConfigMap | Rendered keys and startup events | Restore the healthy overlay |
| Helm release | capstone-app Deployment and Service | History, image policy and Pod events | Restore a tested revision |
| Simulated issuer | Accepted version policy | Policy observed by each client | Confirm overlap before revocation |
| Rotation operator | Dummy Secret and client lifecycle | Old and fresh client results | Replace stale consumers |

The web application and rotation clients are separate workloads. A Helm rollback cannot restore an external ConfigMap, an upstream credential, volume contents or a database schema. Environment variables are captured at container startup. A projected ConfigMap volume updates eventually and the consumer must reread it. A subPath mount would prevent that refresh.

## 3. Isolate the lab

Use only the synthetic markers shown below. Never substitute actual credentials, print Secret data or include environment dumps in evidence. Follow Chapter 038 for Helm installation.

```powershell
$helmVersion = helm version --short
if ($LASTEXITCODE -ne 0 -or $helmVersion -notmatch '^v4\.') { throw 'Use Helm 4 for this lab' }
$helmVersion
helm version
helm upgrade --help
helm rollback --help
```

Compare the Helm build’s Kubernetes client version with the lab server and the Helm version support matrix before installing a release. The major version check alone cannot establish compatibility.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to `busybox:1.36.1`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch040') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch040 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch040 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch040-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch040Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch040 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch040Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch040Kubectl get nodes -o wide
Invoke-Ch040Kubectl version
$clusterUid = Invoke-Ch040Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch040`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch040-control-plane'
$inventory = Invoke-Ch040Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch040Kubectl create namespace ch040
$nsUid = Invoke-Ch040Kubectl get namespace ch040 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Use the following wrapper for every cluster-facing Helm command. Keep the default Helm Secrets storage driver. Use a clean shell without Helm driver or Kubernetes connection overrides.

```powershell
function Invoke-Ch040Helm {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & helm --kubeconfig $labConfig --kube-context kind-k8s-admin-ch040 --namespace ch040 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect Helm output before continuing' }
}
Invoke-Ch040Helm list
```

Expect an empty release list. The lab requires permission to manage the workload, client Pod and release Secrets, and to watch resources. Never reuse the kind administrator credentials outside this cluster.

```powershell
$overlay = '.\ch040\config\overlays\lab'
$chart = '.\ch040\chart'
foreach ($dir in @('.\ch040\config\base', $overlay, "$chart\templates")) {
    New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
}
```

Save files as UTF-8 under the new working directory. Keep the kubeconfig private. Record UTC times, relevant object UIDs, versions and sanitized observations in the evidence folder.

## 4. Lab 1 — Build and verify environment configuration

Save `ch040/config/base/configmap.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: ch040-settings
data:
  APP_MODE: "base"
  REQUIRED_SETTING: "healthy"
```

Save `ch040/config/base/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - configmap.yaml
```

Save `ch040/config/overlays/lab/patch.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: ch040-settings
data:
  APP_MODE: "lab"
```

Save `ch040/config/overlays/lab/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch040
resources:
  - ../../base
patches:
  - path: patch.yaml
```

```powershell
Invoke-Ch040Kubectl kustomize $overlay
Invoke-Ch040Kubectl -n ch040 apply --dry-run=server --validate=strict -k $overlay
```

Confirm one ch040-settings ConfigMap in ch040 with APP_MODE set to lab and REQUIRED_SETTING set to healthy. The patch overrides one key and retains the other. Apply only after reviewing the render.

```powershell
Invoke-Ch040Kubectl -n ch040 apply -k $overlay
Invoke-Ch040Kubectl -n ch040 get configmap ch040-settings -o yaml
```

## 5. Lab 2 — Build and deploy a healthy Helm release

Save `ch040/chart/Chart.yaml`:

```yaml
apiVersion: v2
name: ch040-app
description: Configuration recovery capstone
type: application
version: 0.1.0
```

Save `ch040/chart/values.yaml`:

```yaml
replicaCount: 2
image:
  repository: busybox
  tag: "1.36.1"
  pullPolicy: IfNotPresent
```

Save `ch040/chart/templates/deployment.yaml`:

```gotemplate
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ .Release.Name }}-app
spec:
  replicas: {{ .Values.replicaCount }}
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 0
      maxSurge: 1
  selector:
    matchLabels:
      app: {{ .Release.Name }}-app
  template:
    metadata:
      labels:
        app: {{ .Release.Name }}-app
    spec:
      containers:
        - name: app
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          ports:
            - containerPort: 8080
          command:
            - sh
            - -ec
            - |
              mkdir -p /tmp/www
              printf '%s\n' "$APP_MODE" > /tmp/www/index.html
              exec httpd -f -p 8080 -h /tmp/www
          env:
            - name: APP_MODE
              valueFrom:
                configMapKeyRef:
                  name: ch040-settings
                  key: APP_MODE
            - name: REQUIRED_SETTING
              valueFrom:
                configMapKeyRef:
                  name: ch040-settings
                  key: REQUIRED_SETTING
          readinessProbe:
            exec:
              command: ["sh", "-c", "test \"$REQUIRED_SETTING\" = healthy && wget -q -T 2 -O /dev/null http://127.0.0.1:8080/"]
            timeoutSeconds: 3
            periodSeconds: 5
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
            limits:
              cpu: 100m
              memory: 64Mi
```

Save `ch040/chart/templates/service.yaml`:

```gotemplate
apiVersion: v1
kind: Service
metadata:
  name: {{ .Release.Name }}-app
spec:
  selector:
    app: {{ .Release.Name }}-app
  ports:
    - port: 80
      targetPort: 8080
  type: ClusterIP
```

Each Pod serves its environment name on port 8080. The probe checks both the setting and the local HTTP server. A separate client exercises DNS, Service selection and Service-to-container port mapping.

```powershell
helm lint $chart --strict
if ($LASTEXITCODE -ne 0) { throw 'Fix lint errors' }
helm template capstone $chart -n ch040
if ($LASTEXITCODE -ne 0) { throw 'Inspect template errors' }
```

Verify the selector, both required keys, image and port mapping before installation.

```powershell
Invoke-Ch040Helm install capstone $chart --wait --timeout 3m
Invoke-Ch040Kubectl -n ch040 run observer --image=busybox:1.36.1 --restart=Never --command '--' sleep 10800
Invoke-Ch040Kubectl -n ch040 wait --for=condition=Ready pod/observer --timeout=180s
function Test-Ch040Http {
    $body = Invoke-Ch040Kubectl -n ch040 exec observer -c observer '--' wget -T 5 -qO- http://capstone-app/
    if (@($body).Count -ne 1 -or $body -cne 'lab') { throw 'Unexpected Service response' }
    Get-Date -AsUTC -Format o
    'HTTP response matched lab'
}
$deploymentUid = Invoke-Ch040Kubectl -n ch040 get deployment capstone-app -o jsonpath='{.metadata.uid}'
if (!$deploymentUid) { throw 'Missing original Deployment UID' }
function Test-Ch040Recovery {
    Invoke-Ch040Kubectl -n ch040 rollout status deployment/capstone-app --timeout=180s
    $d = Invoke-Ch040Kubectl -n ch040 get deployment capstone-app -o json | ConvertFrom-Json
    $apps = @($d.spec.template.spec.containers | Where-Object name -eq app)
    if ($apps.Count -ne 1) { throw 'Expected one app container' }
    $container = $apps[0]
    if ($d.metadata.uid -cne $deploymentUid -or $d.metadata.deletionTimestamp -or !$d.metadata.generation -or
        $d.status.observedGeneration -ne $d.metadata.generation -or
        $d.status.replicas -ne 2 -or $d.status.availableReplicas -ne 2 -or
        $d.spec.replicas -ne 2 -or $d.status.updatedReplicas -ne 2 -or
        $d.status.readyReplicas -ne 2 -or $container.image -ne 'busybox:1.36.1' -or
        $container.imagePullPolicy -ne 'IfNotPresent') { throw 'Inspect rollout state' }
    Invoke-Ch040Kubectl -n ch040 get 'deployment,replicaset,pods' -o wide
    Invoke-Ch040Kubectl -n ch040 get endpointslices -l kubernetes.io/service-name=capstone-app
    Test-Ch040Http
}
Test-Ch040Recovery
Invoke-Ch040Helm history capstone
```

Record two Ready replicas, the deployed revision and successful requests divided by attempts. A single sample proves only that request. If the observer exits after three hours, stop and restore the test client before assessing availability.

## 6. Lab 3 — Diagnose a missing key

Create a separate fault overlay beside lab. This leaves the shared base and recovery input unchanged.

```powershell
$fault = '.\ch040\config\overlays\fault'
New-Item -ItemType Directory -Path $fault -ErrorAction Stop
```

Save `ch040/config/overlays/fault/kustomization.yaml`.

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../lab
patches:
  - target:
      version: v1
      kind: ConfigMap
      name: ch040-settings
    patch: |-
      - op: remove
        path: /data/REQUIRED_SETTING
```

```powershell
Invoke-Ch040Kubectl kustomize $fault
```

Confirm only REQUIRED_SETTING disappears. In this disposable cluster, apply the change and observe the old containers before initiating a rolling restart.

```powershell
Invoke-Ch040Kubectl -n ch040 apply -k $fault
$settings = Invoke-Ch040Kubectl -n ch040 get configmap ch040-settings -o json | ConvertFrom-Json
if ($null -ne $settings.data.REQUIRED_SETTING -or $settings.data.APP_MODE -ne 'lab') { throw 'Inspect the fault overlay' }
Test-Ch040Http
$before = Invoke-Ch040Kubectl -n ch040 get pods -l app=capstone-app -o json | ConvertFrom-Json
$previousPodIds = @($before.items.metadata.uid)
Invoke-Ch040Kubectl -n ch040 rollout restart deployment/capstone-app
```

Poll for up to 90 seconds for a new Pod with the expected waiting reason and a matching event for its UID. Save the output. If either check is missing, leave the fault unverified and restore the key.

```powershell
$deadline = (Get-Date).AddSeconds(90)
$missingKeyObserved = $false
do {
    $pods = Invoke-Ch040Kubectl -n ch040 get pods -l app=capstone-app -o json | ConvertFrom-Json
    foreach ($pod in $pods.items) {
        if ($pod.metadata.deletionTimestamp -or $pod.metadata.uid -in $previousPodIds) { continue }
        $app = $pod.status.containerStatuses | Where-Object name -eq app
        if ($app.state.waiting.reason -ne 'CreateContainerConfigError') { continue }
        $uid = $pod.metadata.uid
        $events = Invoke-Ch040Kubectl -n ch040 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
        $failure = $events.items | Where-Object {
            $_.involvedObject.uid -ceq $uid -and $_.reason -eq 'Failed' -and $_.message -cmatch 'REQUIRED_SETTING' -and
            $_.message -match 'ch040-settings'
        } | Select-Object -First 1
        if ($failure) {
            Write-Host "$($pod.metadata.name) $uid CreateContainerConfigError $($failure.message)"
            $missingKeyObserved = $true
            break
        }
    }
    if (!$missingKeyObserved) { Start-Sleep -Seconds 3 }
} while (!$missingKeyObserved -and (Get-Date) -lt $deadline)
if (!$missingKeyObserved) { Write-Warning 'Missing-key failure unverified. Restore the healthy overlay.' }
Invoke-Ch040Kubectl -n ch040 get 'deployment,replicaset,pods' -o wide
Invoke-Ch040Kubectl -n ch040 describe pods -l app=capstone-app
Invoke-Ch040Kubectl -n ch040 get events --sort-by=.metadata.creationTimestamp
Test-Ch040Http
```

Expect CreateContainerConfigError and an event naming the missing key. The kubelet cannot assemble the new container environment, so its readiness probe never runs. A present but incorrect value would allow startup and fail the probe instead. Old replicas can still serve. A Pending Pod due to insufficient surge capacity is a different failure. Document the observed result and restore the healthy source even if the intended symptom was absent.

```powershell
Invoke-Ch040Kubectl kustomize $overlay
Invoke-Ch040Kubectl -n ch040 apply -k $overlay
Test-Ch040Recovery
```

The kubelet retries startup after the key returns. Investigate remaining events if convergence times out. A rollout restart changes the Pod template annotation independently of Helm history.

## 7. Lab 4 — Recover a failed Helm upgrade

Record the last deployed revision only after the recovery checks pass. As in Chapter 038, use a locally absent tag and disable pulling. Leave automatic rollback off so the failed revision can be examined.

```powershell
$history = Invoke-Ch040Helm history capstone -o json | ConvertFrom-Json
$good = [int]$history[-1].revision
if ($good -lt 1 -or $history[-1].status -ne 'deployed') { throw 'Review history' }
function Assert-Ch040ImageFailure {
    $d = Invoke-Ch040Kubectl -n ch040 get deployment capstone-app -o json | ConvertFrom-Json
    $target = @($d.spec.template.spec.containers | Where-Object name -eq app)
    if (!$deploymentUid -or $d.metadata.uid -cne $deploymentUid -or $d.metadata.deletionTimestamp -or
        $target.Count -ne 1 -or $target[0].image -cne 'busybox:ch040-absent' -or
        $target[0].imagePullPolicy -cne 'Never') { throw 'Unexpected rollout target' }
    $sets = Invoke-Ch040Kubectl -n ch040 get replicasets -l app=capstone-app -o json | ConvertFrom-Json
    $owners = @($sets.items | Where-Object {
        !$_.metadata.deletionTimestamp -and ($_.metadata.ownerReferences | Where-Object {
            $_.controller -and $_.kind -eq 'Deployment' -and $_.uid -ceq $deploymentUid
        })
    } | ForEach-Object { $_.metadata.uid })
    $list = Invoke-Ch040Kubectl -n ch040 get pods -l app=capstone-app -o json | ConvertFrom-Json
    foreach ($p in $list.items) {
        $parent = @($p.metadata.ownerReferences | Where-Object { $_.controller -and $_.kind -eq 'ReplicaSet' })
        $app = @($p.spec.containers | Where-Object name -eq app)
        $state = @($p.status.containerStatuses | Where-Object name -eq app)
        if (!$p.metadata.deletionTimestamp -and $p.spec.nodeName -and $parent.Count -eq 1 -and
            $parent[0].uid -in $owners -and $app.Count -eq 1 -and $app[0].image -ceq 'busybox:ch040-absent' -and
            $app[0].imagePullPolicy -ceq 'Never' -and $state.Count -eq 1 -and
            $state[0].state.waiting.reason -ceq 'ErrImageNeverPull') { return }
    }
    throw 'No owned scheduled Pod proves the missing image failure. Inspect the actual cause.'
}
$failed = $false
try {
    Invoke-Ch040Helm upgrade capstone $chart --reset-values --set-string image.tag=ch040-absent --set-string image.pullPolicy=Never --wait --timeout 90s
} catch {
    $failed = $true
    Write-Warning $_.Exception.Message
}
if (!$failed) { throw 'Unexpected success. Check the image cache' }
Invoke-Ch040Helm history capstone
Invoke-Ch040Kubectl -n ch040 get 'deployment,replicaset,pods' -o wide
Invoke-Ch040Kubectl -n ch040 describe pods -l app=capstone-app
Test-Ch040Http
```

Confirm ErrImageNeverPull on the new Pod and a failed revision. A timeout alone is insufficient. Record any failed HTTP request as impact evidence. If the cause differs, investigate before rolling back.

```powershell
$history = Invoke-Ch040Helm history capstone -o json | ConvertFrom-Json
$bad = [int]$history[-1].revision
if ($bad -ne ($good + 1) -or $history[-1].status -ne 'failed') { throw 'Unexpected release history' }
$saved = @($history | Where-Object { [int]$_.revision -eq $good })
if ($saved.Count -ne 1 -or $saved[0].status -ne 'deployed') { throw 'Review the saved release revision' }
Assert-Ch040ImageFailure
Invoke-Ch040Helm rollback capstone $good --wait --timeout 3m

Test-Ch040Recovery
$history = Invoke-Ch040Helm history capstone -o json | ConvertFrom-Json
if ([int]$history[-1].revision -ne ($bad + 1) -or $history[-1].status -ne 'deployed') { throw 'Verify rollback revision' }
Invoke-Ch040Helm history capstone
```

Rollback creates a new revision. Compare its image and rollout evidence with the baseline. The externally managed settings remain under Kustomize control.

## 8. Lab 5 — Establish a rotation control

The mock authority publishes a public policy label. A client maps a synthetic marker to a version and checks that policy. This tests lifecycle ordering and environment snapshots. It cannot validate a database login or prove a real authority revoked a credential.

Save `ch040/authority.yaml`.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: demo-authority
  namespace: ch040
data:
  policy: A
```

Save `ch040/rotation-pod.yaml`.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: rotation-old
  namespace: ch040
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  containers:
    - name: client
      image: busybox:1.36.1
      command: ["sleep", "10800"]
      env:
        - name: TOKEN
          valueFrom:
            secretKeyRef:
              name: demo-credential
              key: token
      volumeMounts:
        - name: authority
          mountPath: /authority
          readOnly: true
  volumes:
    - name: authority
      configMap:
        name: demo-authority
```

Use PowerShell 7.3+ with standard native argument passing. The next block uses only public dummy markers. Command arguments may be logged. Use an approved secret delivery mechanism for any real credential. The single-quoted here-string keeps variable expansion inside the container.

```powershell
$PSNativeCommandArgumentPassing = 'Standard'
$check = @'
policy=$(cat /authority/policy) || exit 2
case "$TOKEN" in
  demo-v1) version=A ;;
  demo-v2) version=B ;;
  *) exit 3 ;;
esac
case "$policy:$version" in
  A:A|AB:A|AB:B|B:B) result=accepted ;;
  A:B|B:A) result=rejected ;;
  *) exit 4 ;;
esac
printf '%s %s %s\n' "$policy" "$version" "$result"
'@
$check = $check.Replace("`r", "")
$rotationIds = @{}
function Get-Ch040Identity($pod) {
    $p = Invoke-Ch040Kubectl -n ch040 get pod $pod -o json | ConvertFrom-Json
    $client = @($p.status.containerStatuses | Where-Object name -eq client)
    if (!$p.metadata.uid -or $p.metadata.deletionTimestamp -or $client.Count -ne 1 -or
        !$client[0].containerID -or !$client[0].ready) { throw 'Check rotation client' }
    return "$($p.metadata.uid)/$($client[0].containerID)"
}
function Wait-Ch040Result($pod, $expected) {
    $id = Get-Ch040Identity $pod
    if ($rotationIds.ContainsKey($pod) -and $rotationIds[$pod] -cne $id) { throw 'Rotation client changed' }
    $rotationIds[$pod] = $id
    $limit = (Get-Date).AddMinutes(4)
    do {
        $actual = Invoke-Ch040Kubectl -n ch040 exec $pod -c client '--' sh -c $check
        if ((Get-Ch040Identity $pod) -cne $id) { throw 'Client changed during probe' }
        if (@($actual).Count -eq 1 -and [string]$actual -ceq $expected) {
            Write-Output "$pod $actual"
            return
        }
        Start-Sleep -Seconds 5
    } while ((Get-Date) -lt $limit)
    throw "Unexpected policy, version or result on $pod. Stop rotation."
}
Invoke-Ch040Kubectl -n ch040 apply -f .\ch040\authority.yaml
Invoke-Ch040Kubectl -n ch040 create secret generic demo-credential --from-literal=token=demo-v1
Invoke-Ch040Kubectl -n ch040 create -f .\ch040\rotation-pod.yaml
Invoke-Ch040Kubectl -n ch040 wait --for=condition=Ready pod/rotation-old --timeout=180s
Wait-Ch040Result rotation-old 'A A accepted'
```

The three fields represent mounted policy, client version and decision. Pod readiness here only indicates that the sleeping client is running. Use the separate decision check for acceptance.

## 9. Lab 6 — Overlap, replace, verify and revoke

First permit both versions. Wait until the old client actually observes overlap before changing the Secret. Each check rereads the projected file. Stop on any failure.

```powershell
Invoke-Ch040Kubectl -n ch040 patch configmap demo-authority --type=merge -p '{"data":{"policy":"AB"}}'
Wait-Ch040Result rotation-old 'AB A accepted'
Invoke-Ch040Kubectl -n ch040 patch secret demo-credential --type=merge -p '{"stringData":{"token":"demo-v2"}}'
Wait-Ch040Result rotation-old 'AB A accepted'
```

Keep the same session and verify the original container still uses A. A changed Pod UID or container ID invalidates the comparison. Re-establish the baseline before proceeding. Start the new client without destroying the control. If the new client captured A, waiting will not refresh its environment. Keep overlap active, investigate the Secret update and replace only the new lab client after diagnosis.

```powershell
$newPod = (Get-Content .\ch040\rotation-pod.yaml -Raw -ErrorAction Stop).Replace('name: rotation-old','name: rotation-new')
$newPod | Set-Content .\ch040\rotation-new.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch040Kubectl -n ch040 create -f .\ch040\rotation-new.yaml
Invoke-Ch040Kubectl -n ch040 wait --for=condition=Ready pod/rotation-new --timeout=180s
Wait-Ch040Result rotation-new 'AB B accepted'
Wait-Ch040Result rotation-old 'AB A accepted'
```

The old Pod is now solely a negative control. In production, verify all active consumers and drain old clients before revoking. Only continue after both overlap checks succeed.

```powershell
Invoke-Ch040Kubectl -n ch040 patch configmap demo-authority --type=merge -p '{"data":{"policy":"B"}}'
Wait-Ch040Result rotation-new 'B B accepted'
Wait-Ch040Result rotation-old 'B A rejected'
if ((Get-Ch040Identity rotation-old) -cne $rotationIds['rotation-old']) { throw 'Old client changed' }
Invoke-Ch040Kubectl -n ch040 delete pod rotation-old --timeout=120s
Test-Ch040Recovery
```

Both clients must observe policy B before the exercise passes. After revocation, restoring the old Secret alone cannot recover access. Rotate forward or coordinate approved recovery at the issuer. The initial authority.yaml file represents the starting state only. Reapplying it would revert policy to A.

## 10. Lab 7 — Integrated incident-response acceptance

The on-call engineer receives a request to roll everything back. Use the saved observations from each fault and the final state below to recommend the smallest effective recovery. Do not include Secret contents, access tokens or kubeconfigs.

```powershell
Invoke-Ch040Kubectl -n ch040 get 'deployment,replicaset,pods,services'
Invoke-Ch040Kubectl -n ch040 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch040Helm status capstone
Invoke-Ch040Helm history capstone
Invoke-Ch040Kubectl kustomize $overlay
Wait-Ch040Result rotation-new 'B B accepted'
Test-Ch040Recovery
```

### Recovery decision table

| Finding | Correct recovery | Unsafe shortcut |
|---|---|---|
| Missing ConfigMap key | Restore correct key in source and apply overlay | Delete PVC or Secret |
| Invalid container image | Roll back verified Helm revision or fix image | Uninstall release blindly |
| Stale environment credential | Coordinate upstream overlap and controlled restart | Rotate Kubernetes Secret alone |
| Old upstream credential revoked | Rotate forward or approved authority recovery | Assume Helm rollback restores password |
| Live configuration drift | Reconcile source of truth after reviewing diff | Blind force-apply |
| Exposed real credential | Contain, rotate, revoke and audit | Copy token into incident notes |

### Required incident report

Record the cluster and namespace, affected workload, UTC timeline, overlay source, Helm revisions, failed Pod events, successful HTTP samples out of attempts, policy transitions, recovery actions and remaining uncertainty. Assign an owner and preventive check to each failure.

**Recovery time objective (RTO)** is the agreed target for restoring service. Report actual disruption duration separately. If detection occurs at 10:02 UTC and validation at 10:09 UTC, the observed detection-to-validation interval is seven minutes. Without an impact start time, this does not establish seven minutes of downtime. If every sample succeeded, report no observed failed samples and note gaps in coverage.

**Recovery point objective (RPO)** specifies tolerable data loss expressed in time. This stateless exercise cannot measure database recovery or demonstrate an RPO.

## 11. Production troubleshooting runbook

1. **Establish scope** — Namespace, application, release, overlay, user impact and SLI.
2. **Freeze competing changes** — Coordinate Helm, GitOps and manual updates to avoid reconciliation races.
3. **Preserve evidence** — Collect resource metadata, events, rollout history and logs with secret redaction.
4. **Classify fault** — Rendering, admission, missing key, stale environment, failed image, external credential or drift.
5. **Identify ownership** — Which resources are Helm-managed, Kustomize-managed or externally managed?
6. **Assess rollback limits:** CRDs, hooks, data migrations, Secrets, external identities and PVCs.
7. **Execute narrow recovery** — Fix source configuration or restore known-good Helm revision. Coordinate upstream auth separately.
8. **Validate:** Ready replicas, application transactions, error rate, latency and credential acceptance.
9. **Close** — Document timeline, recovery duration against target, root cause, corrective actions, prevention and owners.

### Preventive controls

- Render and validate Helm charts and all Kustomize overlays in CI.
- Enforce image provenance, resource limits, required keys and policy-as-code checks.
- Use reviewed Git revisions and clear resource ownership.
- Protect Kubernetes Secrets with least-privilege RBAC and encryption at rest.
- Avoid plaintext credentials in Helm values, Git history and logs.
- Prefer workload identity or short-lived credentials where supported.
- Design dual-credential overlap and expiry alerts before production rotations.
- Include application-level health checks. A Ready Pod does not always imply successful database authentication.
- Test rollback in staging and explicitly document irreversible external changes.

## 12. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, permitted configuration values, comparison outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch040)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch040Kubectl get nodes
$currentUid = Invoke-Ch040Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch040Kubectl get namespace ch040 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch040Kubectl get pods -A
Invoke-Ch040Kubectl -n ch040 get 'deployments,services'
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
Invoke-Ch040Helm list
$checkUid = Invoke-Ch040Kubectl -n ch040 get deployment capstone-app -o jsonpath='{.metadata.uid}'
if (!$deploymentUid -or $checkUid -cne $deploymentUid) { throw 'Check original Deployment before uninstall' }
Invoke-Ch040Helm uninstall capstone --cascade foreground --wait --timeout 3m
Invoke-Ch040Helm list
Invoke-Ch040Kubectl -n ch040 get 'deployments,services,pods'
```

Expect the release, web Deployment and Service to be gone. The observer and rotation-new Pods remain. Check for unexpected resources before deleting the entire disposable cluster.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch040-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch040 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch040') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 13. Part 08 capstone acceptance checklist

- [ ] Chapter 036: ConfigMaps and Secrets created and consumed.
- [ ] Chapter 037: stale environment and staged credential rotation demonstrated.
- [ ] Chapter 038: Helm chart installed, failed upgrade diagnosed and rollback verified.
- [ ] Chapter 039: Kustomize base/overlay rendered and applied.
- [ ] Baseline replica counts and HTTP sample results recorded.
- [ ] Missing-key failure reproduced and recovered.
- [ ] Helm failure reproduced and known-good revision restored.
- [ ] External credential authority versus Kubernetes Secret distinguished.
- [ ] Rotation overlap and revocation validated without logging credentials.
- [ ] Incident report contains actual evidence, recovery timing, any agreed target and prevention.
- [ ] Lab resources cleaned up safely.
- [ ] Hands-on execution and independent technical review completed before marking Part 08 Lab Validated.

**Part 08 writing milestone:** Chapters 036–040 reviewed against documentation and checked offline. Runtime validation and independent review remain pending.

## 14. References

- [Kubernetes ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Kubernetes Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)
- [Secret environment variables](https://kubernetes.io/docs/tasks/inject-data-application/distribute-credentials-secure/)
- [Kubernetes image pull policy](https://kubernetes.io/docs/concepts/containers/images/)
- [Helm upgrade](https://helm.sh/docs/helm/helm_upgrade/)
- [NIST recovery time objective](https://csrc.nist.gov/glossary/term/recovery_time_objective)
- [NIST recovery point objective](https://csrc.nist.gov/glossary/term/recovery_point_objective)
- [Helm Rollback](https://helm.sh/docs/helm/helm_rollback/)
- [Kubernetes Deployment Rollouts](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)

---

[← Previous · 039](039-kustomize-and-environment-overlays.md) · [Chapter index](../README.md) · [Next · Chapter 041 — Kubernetes Authentication and RBAC →](041-kubernetes-authentication-and-rbac.md)
