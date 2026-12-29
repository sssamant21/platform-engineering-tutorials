# Chapter 038 — Helm Installation, Charts and Releases

**Track:** Kubernetes Administration · **Part 08 — Configuration Management**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 011–020 and 036–037; kubectl, Helm 4, PowerShell 7.3+, Docker Desktop, kind, isolated Kubernetes cluster

## 1. Production scenario

A team deploys an application through Helm. A new values file changes the container image to a tag absent from the node, and the rollout fails. Operators need to inspect rendered resources, release revisions and Kubernetes events, then restore service while preserving state and avoiding leaked credentials.

Helm is a package manager and release-management tool for Kubernetes. A **chart** packages templates and defaults; a **release** is a particular installed chart instance in a namespace.

### Learning objectives

1. Install and verify Helm client and cluster access.
2. Explain chart directories, templates, values, helpers and release metadata.
3. Render manifests and lint charts before deployment.
4. Install, inspect and upgrade a release.
5. Diagnose failed upgrades using Helm history and Kubernetes evidence.
6. Perform safe rollback and understand rollback limitations.
7. Complete seven labs and a production release acceptance project.

## 2. How Helm manages a release

A chart is the reusable package. A release is a named installation such as `demo` in namespace `ch038`. Each recorded upgrade or rollback gets a revision number within that release. Scaling from two to three Pods can create a new Helm revision without changing the chart version, application version or image.

| Layer | What it tells you | What to inspect |
|---|---|---|
| Chart and inputs | What you intend to deploy | Templates, defaults and overrides |
| Rendered objects | What the client would submit with those inputs | `helm template` |
| Release record | What Helm recorded for a revision | `helm history`, `helm get manifest` |
| Live objects | What controllers are reconciling now | Deployment, ReplicaSets, Pods and EndpointSlices |
| Application | Whether a client can use the Service | HTTP response and application metrics |

Helm 4 uses server-side apply by default for new installs. The API server handles field ownership and admission. Kubernetes controllers then work toward the desired state. The Helm CLI exits after its operation and does not continuously reconcile manual edits. Release records normally live in namespace-scoped Secrets and may contain values and rendered credentials. Restrict read access and keep sensitive output out of logs.

## 3. Install Helm and isolate the lab

On Windows, use an approved Helm 4 distribution. If using WinGet, review the package and version first. Skip installation if a compatible client is already available.

```powershell
winget show --id Helm.Helm --exact
winget install --id Helm.Helm --exact
```

Reopen PowerShell if PATH changed. Record the exact client version, compare it with the Kubernetes version support policy in section 16 and check the local flags.

```powershell
$helmVersion = helm version --short
if ($LASTEXITCODE -ne 0 -or $helmVersion -notmatch '^v4\.') { throw 'Use Helm 4 for this lab' }
$helmVersion
helm version
helm upgrade --help
helm rollback --help
```

Compare the Helm build’s Kubernetes client version with the lab server and the Helm version support matrix before installing a release. The major version check alone cannot establish compatibility.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to `busybox:1.36.1` and `nginx:stable-alpine`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch038') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch038 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch038 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch038-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch038Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch038 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch038Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch038Kubectl get nodes -o wide
Invoke-Ch038Kubectl version
$clusterUid = Invoke-Ch038Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch038`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch038-control-plane'
$inventory = Invoke-Ch038Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch038Kubectl create namespace ch038
$nsUid = Invoke-Ch038Kubectl get namespace ch038 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Use the following wrapper for every cluster-facing Helm command. Keep the default Helm Secrets storage driver. Use a clean shell without Helm driver or Kubernetes connection overrides.

```powershell
function Invoke-Ch038Helm {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & helm --kubeconfig $labConfig --kube-context kind-k8s-admin-ch038 --namespace ch038 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect Helm output before continuing' }
}
Invoke-Ch038Helm list
```

Expect an empty release list. The lab requires permission to manage the workload, client Pod and release Secrets, and to watch resources. Never reuse the kind administrator credentials outside this cluster.

## 4. Build the chart

Create only the files used below. Save each block as UTF-8 under the new working directory. For independent projects, `helm create` can generate a larger starter chart.

```powershell
New-Item -ItemType Directory -Path .\ch038-web -ErrorAction Stop
New-Item -ItemType Directory -Path .\ch038-web\templates -ErrorAction Stop
```

`Chart.yaml` describes the package. The chart API version `v2` is independent of the Helm client major version. The chart version identifies the package and the optional appVersion is informational. Here the image comes from values. The mutable tag is for this disposable lab only.

Save `ch038-web/Chart.yaml`:

```yaml
apiVersion: v2
name: ch038-web
description: Minimal Helm release lifecycle lab
type: application
version: 0.1.0
```

Save `ch038-web/values.yaml`:

```yaml
replicaCount: 2
image:
  repository: nginx
  tag: "stable-alpine"
  pullPolicy: IfNotPresent
service:
  port: 80
resources:
  requests:
    cpu: 25m
    memory: 32Mi
  limits:
    cpu: 200m
    memory: 128Mi
```

Save `ch038-web/templates/_helpers.tpl`:

```gotemplate
{{- define "ch038-web.name" -}}
{{- .Chart.Name -}}
{{- end -}}
{{- define "ch038-web.fullname" -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
```

Save `ch038-web/templates/deployment.yaml`:

```gotemplate
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "ch038-web.fullname" . }}
  labels:
    app.kubernetes.io/name: {{ include "ch038-web.name" . }}
    app.kubernetes.io/instance: {{ .Release.Name }}
spec:
  replicas: {{ .Values.replicaCount }}
  selector:
    matchLabels:
      app.kubernetes.io/instance: {{ .Release.Name }}
      app.kubernetes.io/name: {{ include "ch038-web.name" . }}
  template:
    metadata:
      labels:
        app.kubernetes.io/instance: {{ .Release.Name }}
        app.kubernetes.io/name: {{ include "ch038-web.name" . }}
    spec:
      containers:
        - name: nginx
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          ports:
            - name: http
              containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: http
            initialDelaySeconds: 2
            periodSeconds: 5
          resources:
            {{- toYaml .Values.resources | nindent 12 }}
```

Save `ch038-web/templates/service.yaml`:

```gotemplate
apiVersion: v1
kind: Service
metadata:
  name: {{ include "ch038-web.fullname" . }}
spec:
  selector:
    app.kubernetes.io/name: {{ include "ch038-web.name" . }}
    app.kubernetes.io/instance: {{ .Release.Name }}
  ports:
    - name: http
      port: {{ .Values.service.port }}
      targetPort: http
  type: ClusterIP
```

Helm reads defaults from values.yaml. The underscore file defines reusable template functions without emitting an object. With release name `demo`, both objects are named `demo-ch038-web`. The Service selects Pods using both labels and targets the named container port. The readiness probe checks the root path before Pods normally receive traffic. Keep the Deployment selector stable because it is immutable in apps/v1.

## 5. Lab 1 — Lint and render locally

```powershell
$chart = '.\ch038-web'
helm lint $chart --strict
if ($LASTEXITCODE -ne 0) { throw 'Fix lint errors' }
helm template demo $chart --namespace ch038
if ($LASTEXITCODE -ne 0) { throw 'Fix default render' }
helm template demo $chart --namespace ch038 --set replicaCount=3
if ($LASTEXITCODE -ne 0) { throw 'Fix override render' }
```

Compare both outputs. Expect one Deployment and one Service, matching selectors and a replica change from two to three. Rendering cannot prove admission, image availability or runtime readiness. Use debug output only with safe inputs.

## 6. Lab 2 — Install and test the Service

```powershell
Invoke-Ch038Helm install demo $chart --wait --timeout 3m
Invoke-Ch038Helm status demo
Invoke-Ch038Helm get values demo
Invoke-Ch038Helm get values demo --all
Invoke-Ch038Helm get manifest demo
Invoke-Ch038Kubectl -n ch038 run client --image=busybox:1.36.1 --restart=Never --command '--' sleep 7200
Invoke-Ch038Kubectl -n ch038 wait --for=condition=Ready pod/client --timeout=180s
```

The first values command shows user inputs, which may be empty. The second includes computed defaults. Use this disposable client for up to two hours. It has different labels from the web Pods.

```powershell
$deploymentUid = Invoke-Ch038Kubectl -n ch038 get deployment demo-ch038-web -o jsonpath='{.metadata.uid}'
if (!$deploymentUid) { throw 'Missing original Deployment UID' }
function Test-Ch038Release([int]$count) {
    Invoke-Ch038Kubectl -n ch038 rollout status deployment/demo-ch038-web --timeout=180s
    $d = Invoke-Ch038Kubectl -n ch038 get deployment demo-ch038-web -o json | ConvertFrom-Json
    $apps = @($d.spec.template.spec.containers | Where-Object name -eq nginx)
    if ($apps.Count -ne 1) { throw 'Expected one nginx container' }
    if ($d.metadata.uid -cne $deploymentUid -or $d.metadata.deletionTimestamp -or !$d.metadata.generation -or
        $d.status.observedGeneration -ne $d.metadata.generation -or
        $d.status.replicas -ne $count -or $d.status.availableReplicas -ne $count -or
        $d.spec.replicas -ne $count -or $d.status.readyReplicas -ne $count -or
        $d.status.updatedReplicas -ne $count -or $apps[0].imagePullPolicy -ne 'IfNotPresent' -or
        $apps[0].image -ne 'nginx:stable-alpine') {
        throw 'Check desired image, updated and ready replicas'
    }
    Invoke-Ch038Kubectl -n ch038 get endpointslices -l kubernetes.io/service-name=demo-ch038-web
    Invoke-Ch038Kubectl -n ch038 exec client -c client '--' wget -T 5 -S -O /dev/null http://demo-ch038-web/
}
Test-Ch038Release 2
```

Expect two Ready replicas and HTTP 200. Inspect the status line. If DNS or endpoints are still converging, inspect the client and EndpointSlices and repeat the test. One successful request samples one route. It cannot establish that every backend works.

## 7. Lab 3 — Upgrade and record a recovery point

Save `ch038-prod-like-values.yaml`:

```yaml
replicaCount: 3
resources:
  requests:
    cpu: 50m
    memory: 64Mi
  limits:
    cpu: 250m
    memory: 128Mi
```

```powershell
$values = '.\ch038-prod-like-values.yaml'
helm lint $chart --strict -f $values
if ($LASTEXITCODE -ne 0) { throw 'Fix override file' }
helm template demo $chart -n ch038 -f $values
if ($LASTEXITCODE -ne 0) { throw 'Inspect render errors' }
Invoke-Ch038Helm upgrade demo $chart --reset-values -f $values --wait --timeout 3m
Invoke-Ch038Helm history demo
Test-Ch038Release 3
```

With explicit reset, start from chart defaults, apply files in order and then apply command-line overrides. Later files win for overlapping keys. Here CPU requests change to 50m per container. The Pod template changes, so expect a new ReplicaSet even though the image is unchanged.

After confirming HTTP 200 and three healthy replicas, save the deployed revision and record the image IDs. A mutable tag can resolve differently later.

```powershell
$history = Invoke-Ch038Helm history demo -o json | ConvertFrom-Json
$good = [int]$history[-1].revision
if ($good -lt 1 -or $history[-1].status -ne 'deployed') { throw 'No verified release' }
$good
Invoke-Ch038Kubectl -n ch038 get pods -l app.kubernetes.io/instance=demo -o jsonpath='{.items[*].status.containerStatuses[*].imageID}'
```

## 8. Lab 4 — Diagnose an unavailable image

Only on this fresh kind node, request a locally absent tag with pulling disabled. This isolates an image availability error from registry and network failures. Leave automatic rollback off to preserve evidence. The wrapper throws on a nonzero exit. Investigate the cause before treating it as the intended fault.

```powershell
function Assert-Ch038ImageFailure {
    $d = Invoke-Ch038Kubectl -n ch038 get deployment demo-ch038-web -o json | ConvertFrom-Json
    $target = @($d.spec.template.spec.containers | Where-Object name -eq nginx)
    if (!$deploymentUid -or $d.metadata.uid -cne $deploymentUid -or $d.metadata.deletionTimestamp -or
        $target.Count -ne 1 -or $target[0].image -cne 'nginx:ch038-absent' -or
        $target[0].imagePullPolicy -cne 'Never') { throw 'Unexpected rollout target' }
    $sets = Invoke-Ch038Kubectl -n ch038 get replicasets -l app.kubernetes.io/instance=demo -o json | ConvertFrom-Json
    $owners = @($sets.items | Where-Object {
        !$_.metadata.deletionTimestamp -and ($_.metadata.ownerReferences | Where-Object {
            $_.controller -and $_.kind -eq 'Deployment' -and $_.uid -ceq $deploymentUid
        })
    } | ForEach-Object { $_.metadata.uid })
    $list = Invoke-Ch038Kubectl -n ch038 get pods -l app.kubernetes.io/instance=demo -o json | ConvertFrom-Json
    foreach ($p in $list.items) {
        $parent = @($p.metadata.ownerReferences | Where-Object { $_.controller -and $_.kind -eq 'ReplicaSet' })
        $app = @($p.spec.containers | Where-Object name -eq nginx)
        $state = @($p.status.containerStatuses | Where-Object name -eq nginx)
        if (!$p.metadata.deletionTimestamp -and $p.spec.nodeName -and $parent.Count -eq 1 -and
            $parent[0].uid -in $owners -and $app.Count -eq 1 -and $app[0].image -ceq 'nginx:ch038-absent' -and
            $app[0].imagePullPolicy -ceq 'Never' -and $state.Count -eq 1 -and
            $state[0].state.waiting.reason -ceq 'ErrImageNeverPull') { return }
    }
    throw 'No owned scheduled Pod proves the missing image failure. Inspect the actual cause.'
}
$failed = $false
try {
    Invoke-Ch038Helm upgrade demo $chart --reset-values -f $values --set-string image.tag=ch038-absent --set-string image.pullPolicy=Never --wait --timeout 90s
} catch {
    $failed = $true
    Write-Warning $_.Exception.Message
}
if (!$failed) { throw 'Unexpected success. Inspect node cache and release state' }
Invoke-Ch038Helm status demo
Invoke-Ch038Helm history demo
Invoke-Ch038Kubectl -n ch038 get 'deployment,replicaset,pods' -o wide
Invoke-Ch038Kubectl -n ch038 describe pods -l app.kubernetes.io/instance=demo
Invoke-Ch038Kubectl -n ch038 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch038Kubectl -n ch038 get endpointslices -l kubernetes.io/service-name=demo-ch038-web
Invoke-Ch038Kubectl -n ch038 exec client -c client '--' wget -T 5 -S -O /dev/null http://demo-ch038-web/
```

Look for a newer failed revision, a scheduled Pod requesting `nginx:ch038-absent` and `ErrImageNeverPull`. With Never, the kubelet cannot fetch a missing image. A registry pull failure with pulling enabled can instead produce ErrImagePull and ImagePullBackOff. A Helm timeout alone cannot identify the cause. The Deployment progress deadline may still be several minutes away.

Save the Pod event, revision, endpoint list and HTTP result before recovery. Old Ready Pods can continue serving while the new ReplicaSet stalls. If the HTTP command throws, record the outage and investigate. If the intended fault is missing, stop and check the actual error before changing state.

## 9. Lab 5 — Roll back to the verified revision

Compare the saved revision with history. Confirm that no other operation intervened and the failure matches section 8.

```powershell
$history = Invoke-Ch038Helm history demo -o json | ConvertFrom-Json
$bad = [int]$history[-1].revision
if (!$good -or $bad -ne ($good + 1) -or $history[-1].status -ne 'failed') { throw 'Review history first' }
Invoke-Ch038Helm get manifest demo --revision $good
$saved = @($history | Where-Object { [int]$_.revision -eq $good })
if ($saved.Count -ne 1 -or $saved[0].status -ne 'deployed') { throw 'Review the saved release revision' }
Assert-Ch038ImageFailure
Invoke-Ch038Helm rollback demo $good --wait --timeout 3m
$history = Invoke-Ch038Helm history demo -o json | ConvertFrom-Json
if ([int]$history[-1].revision -ne ($bad + 1) -or $history[-1].status -ne 'deployed') {
    throw 'Verify rollback revision and intervening operations'
}
Invoke-Ch038Helm history demo
Invoke-Ch038Helm status demo
Test-Ch038Release 3
```

Verify a new deployed revision after the failed one, the original image and three Ready replicas with HTTP 200. Rollback reapplies an earlier release configuration. It cannot reverse database migrations, volume writes, external calls or all hook effects. Check data compatibility before choosing rollback in production.

## 10. Lab 6 — Observe and repair drift

```powershell
Invoke-Ch038Helm get values demo
Invoke-Ch038Helm get manifest demo
Invoke-Ch038Kubectl -n ch038 scale deployment/demo-ch038-web --current-replicas=3 --replicas=1
Invoke-Ch038Kubectl -n ch038 rollout status deployment/demo-ch038-web --timeout=180s
Invoke-Ch038Kubectl -n ch038 get deployment demo-ch038-web
Invoke-Ch038Helm history demo
```

The live desired count is now one. Helm still records three and no new revision. Restore the single field in this lab, which has no autoscaler or GitOps reconciler.

```powershell
Invoke-Ch038Kubectl -n ch038 scale deployment/demo-ch038-web --current-replicas=1 --replicas=3
Test-Ch038Release 3
```

The precondition checks the desired count. If it fails, investigate concurrent changes. In production, inspect field ownership and autoscaling before reconciling through the responsible controller. An unchanged upgrade may encounter a field conflict. Avoid forcing ownership as a routine repair.

## 11. Lab 7 — Incident acceptance exercise

Write a handover using the evidence saved before rollback. Explain why uninstalling could interrupt a still-serving application.

| Question | Evidence for a satisfactory answer |
|---|---|
| Which change failed? | Compare the healthy and failed revision numbers, image and pull policy. |
| How far did deployment progress? | A new ReplicaSet and scheduled Pod show the template reached Kubernetes. The missing local image prevented container startup before HTTP readiness could run. |
| Were users affected? | Compare ready endpoints and timed HTTP samples with traffic, latency and error metrics if available. Identify gaps in coverage. |
| What recovered? | Show the rollback revision, image, three updated Ready replicas and HTTP response. State which external state still needs verification. |
| How would you prevent recurrence? | Verify image availability under the target pull policy and run a staged rollout with an application check. |

## 12. Helm operations and production safeguards

- Pin chart versions and container image digests; avoid unreviewed `latest` tags.
- Run `helm lint`, `helm template`, schema validation and policy checks in CI.
- In Helm 4, use `--wait` for watcher-based readiness checks and bound waits with `--timeout`. Consider `--rollback-on-failure` only after testing recovery. A failed upgrade can return to the previous successful release. On initial installation the flag instead uninstalls the failed release.
- Review CRDs and hooks separately: Helm installs missing CRDs from `crds/` before templates during a normal install and skips existing ones. Plan CRD upgrades and deletion separately.
- Avoid `helm uninstall` as an incident recovery shortcut; it removes managed resources and may affect availability or persistent data.
- Avoid passing production secrets with `--set` or plaintext values files stored in Git.
- Restrict access to Helm release metadata Secrets.
- Record release owner, chart version, app version, values source, change ticket and rollback plan.
- Coordinate Helm with GitOps tools; competing reconcilers can undo manual changes.

## 13. Troubleshooting matrix

| Symptom | Likely cause | First checks |
|---|---|---|
| Template error | Invalid Go template or values type | helm lint/template --debug |
| Install forbidden | RBAC/admission/quota | Helm output, API events |
| Release pending-install | Incomplete operation or timeout | helm status/history, cluster resources |
| Failed upgrade | Image, probes, quota, scheduling | Pods, ReplicaSets, events |
| Rollback fails | Invalid old manifest, immutable fields | Helm history, API error |
| Release exists but app unhealthy | Readiness, Service selector, config | Deployment, Pod and Service checks |
| Drift after kubectl edit | Out-of-band mutation | helm get manifest vs live YAML |
| Uninstall leaves data | PVC retention or resource keep policy | PVC/PV, reclaim policy |

### Production recovery runbook

1. Freeze conflicting deployment automation under approved change control.
2. Capture Helm revision history, values provenance and Kubernetes events.
3. Classify render, admission, scheduling, image, probe, config or external dependency failure.
4. Identify last known-good revision and check data migration compatibility.
5. Choose forward fix or rollback; evaluate hooks, CRDs and persistent state.
6. Execute with availability and timeout safeguards.
7. Validate service endpoints, error rates, latency, readiness and business transactions.
8. Document incident timeline, root cause, corrective action and prevention.

## 14. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, permitted configuration values, comparison outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch038)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch038Kubectl get nodes
$currentUid = Invoke-Ch038Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch038Kubectl get namespace ch038 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch038Kubectl get pods -A
Invoke-Ch038Kubectl -n ch038 get 'deployments,services'
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
Invoke-Ch038Helm list
$checkUid = Invoke-Ch038Kubectl -n ch038 get deployment demo-ch038-web -o jsonpath='{.metadata.uid}'
if (!$deploymentUid -or $checkUid -cne $deploymentUid) { throw 'Check original Deployment before uninstall' }
Invoke-Ch038Helm uninstall demo --cascade foreground --wait --timeout 3m
Invoke-Ch038Helm list
Invoke-Ch038Kubectl -n ch038 get 'deployments,services,pods'
```

Expect the release, web Deployment and Service to be gone. The independent client Pod remains. Check for unexpected resources before deleting the entire disposable cluster.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch038-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch038 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch038') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 15. Acceptance checklist

- [ ] Helm version and cluster context verified.
- [ ] Chart structure created and explained.
- [ ] Lint and template rendering completed.
- [ ] Release installed and verified.
- [ ] Values override upgraded successfully.
- [ ] Missing local image confirmed from Pod evidence and impact assessed.
- [ ] Last healthy revision restored and verified.
- [ ] Helm release history and live drift inspected.
- [ ] Rollback limits and secret exposure risks documented.
- [ ] Cleanup and independent review completed before marking Lab Validated.

**Status:** Draft. Offline review complete. Live validation and independent review remain pending.

## 16. References

- [Installing Helm](https://helm.sh/docs/intro/install/)
- [Helm version support](https://helm.sh/docs/topics/version_skew/)
- [Helm install](https://helm.sh/docs/helm/helm_install/)
- [Helm uninstall](https://helm.sh/docs/helm/helm_uninstall/)
- [Kubernetes image pull policies](https://kubernetes.io/docs/concepts/containers/images/)
- [Kubernetes Deployment rollouts](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Helm Charts](https://helm.sh/docs/topics/charts/)
- [Helm Template Guide](https://helm.sh/docs/chart_template_guide/)
- [Helm Upgrade](https://helm.sh/docs/helm/helm_upgrade/)
- [Helm Rollback](https://helm.sh/docs/helm/helm_rollback/)

---

[← Previous · 037](037-secret-management-and-rotation.md) · [Chapter index](../README.md) · [Next · Chapter 039 — Kustomize and Environment Overlays →](039-kustomize-and-environment-overlays.md)
