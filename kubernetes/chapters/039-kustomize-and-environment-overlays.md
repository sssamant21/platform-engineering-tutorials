# Chapter 039 — Kustomize and Environment Overlays

**Track:** Kubernetes Administration · **Part 08 — Configuration Management**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 011–020 and 036–038; kubectl, PowerShell 7.3+, kind, Docker Desktop, GNU diff

## 1. Production scenario

A platform team maintains the same web application in development, staging and production. Copying entire YAML manifests has caused drift. Production accidentally received a staging image tag and only one replica. The team needs a single source of common configuration with explicit environment-specific patches and a reviewable deployment process.

Kustomize renders standard Kubernetes manifests from a **base** and one or more **overlays**. It is built into kubectl through `kubectl kustomize` and `kubectl apply -k`. A standalone `kustomize` CLI may support newer features than the version embedded in kubectl.

### Learning objectives

1. Explain bases, overlays, resources, patches and transformers.
2. Build reusable Deployment, Service and ConfigMap resources.
3. Customize replicas, image tags, namespaces and resource requests by environment.
4. Use strategic merge and JSON 6902 patch formats.
5. Understand ConfigMap generator name hashes and rollout implications.
6. Compare rendered manifests and diagnose patch failures before deployment.
7. Complete seven labs and an environment-drift acceptance project.

## 2. From source files to running Pods

A **base** contains shared resources and a kustomization.yaml file. Each **overlay** imports the base and changes only the fields that vary. A transformer applies a rule such as a name prefix across resources. A patch changes selected fields on targeted objects.

| Input | Deployment and Service | Replicas | CPU request per Pod | Image after Lab 4 |
|---|---|---:|---:|---|
| Base, render only | web | 1 | 25m | nginx:stable-alpine |
| Staging | staging-web | 1 | 50m | nginx:stable |
| Production simulation | prod-web | 3 | 100m | nginx:stable-alpine |

Kustomize builds ordinary Kubernetes objects on the client. The API server validates submissions and controllers reconcile accepted objects. Kustomize keeps no release ledger. Retain the source revision, tool version and reviewed render so that a previous configuration can be reconstructed. These mutable image tags demonstrate transformation. Promote a tested digest across real environments.

## 3. Lab setup and repository layout

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to `nginx:stable` and `nginx:stable-alpine`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch039') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch039 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch039 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch039-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch039Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch039 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch039Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch039Kubectl get nodes -o wide
Invoke-Ch039Kubectl version
$clusterUid = Invoke-Ch039Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch039`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch039-control-plane'
$inventory = Invoke-Ch039Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
$stage = '.\ch039\overlays\staging'
$prod = '.\ch039\overlays\production'
foreach ($dir in @('.\ch039\base', $stage, $prod, '.\evidence')) {
    New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
}
$uids = @{}
foreach ($ns in @('ch039-staging','ch039-production')) {
    Invoke-Ch039Kubectl create namespace $ns
    $uids[$ns] = Invoke-Ch039Kubectl get namespace $ns -o jsonpath='{.metadata.uid}'
    if (!$uids[$ns]) { throw 'Missing namespace identity' }
}
Get-Command diff.exe -CommandType Application -ErrorAction Stop
```

Use a trusted GNU diff executable on PATH for Lab 6. The PowerShell alias for Compare-Object cannot serve as an external executable. Check for an unexpected KUBECTL_EXTERNAL_DIFF override before continuing. Record the embedded Kustomize version reported by kubectl and use a current v5 build supporting the labels options below. Save files as UTF-8 relative to the new working directory. Keep the private kubeconfig outside the ch039 source tree.

## 4. Lab 1 — Build a reusable base

Save `ch039/base/deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  labels:
    app: web
spec:
  replicas: 1
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: nginx
          image: nginx:stable-alpine
          ports:
            - containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: 80
            periodSeconds: 5
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              cpu: 200m
              memory: 128Mi
```

Save `ch039/base/service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: web
spec:
  selector:
    app: web
  ports:
    - name: http
      port: 80
      targetPort: 80
  type: ClusterIP
```

Save `ch039/base/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - deployment.yaml
  - service.yaml
labels:
  - pairs:
      app.kubernetes.io/managed-by: kustomize
    includeSelectors: false
    includeTemplates: true
```

```powershell
Invoke-Ch039Kubectl kustomize .\ch039\base
```

Inspect both metadata labels and the Pod template. Only `app: web` should be in the Deployment and Service selectors. Changing a Deployment selector after creation fails because it is immutable. Prefixes change object names but do not isolate matching Pods. Here the two Services select Pods in separate namespaces.

## 5. Lab 2 — Staging overlay with strategic merge patch

Save `ch039/overlays/staging/patch-staging.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 1
  template:
    spec:
      containers:
        - name: nginx
          resources:
            requests:
              cpu: 50m
              memory: 32Mi
```

Save `ch039/overlays/staging/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch039-staging
resources:
  - ../../base
namePrefix: staging-
patches:
  - path: patch-staging.yaml
```

The patch matches the base Deployment by its original name. For this built-in type, strategic merge identifies the container by name. Check that the new request retains the existing port, probe and limits. Custom resources may lack merge metadata.

```powershell
function Show-Ch039Plan($dir, $ns) {
    Invoke-Ch039Kubectl kustomize $dir
    Invoke-Ch039Kubectl -n $ns apply --dry-run=server --validate=strict -k $dir
}
$deploymentIds = @{}
function Assert-Ch039Target($ns, $name) {
    $id = Invoke-Ch039Kubectl get namespace $ns -o jsonpath='{.metadata.uid}'
    if (!$uids[$ns] -or $id -cne $uids[$ns]) { throw 'Namespace changed' }
    $live = Invoke-Ch039Kubectl -n $ns get deployment $name --ignore-not-found -o jsonpath='{.metadata.uid}'
    if ($deploymentIds.ContainsKey($ns)) {
        if (!$live -or $live -cne $deploymentIds[$ns]) { throw 'Deployment changed' }
    } elseif ($live) { throw 'Unexpected existing Deployment' }
}
function Set-Ch039Overlay($dir, $ns, $name, $count) {
    Assert-Ch039Target $ns $name
    Invoke-Ch039Kubectl -n $ns apply -k $dir
    Invoke-Ch039Kubectl -n $ns rollout status deployment/$name --timeout=180s
    $d = Invoke-Ch039Kubectl -n $ns get deployment $name -o json | ConvertFrom-Json
    if ($d.metadata.deletionTimestamp -or !$d.metadata.generation -or
        $d.status.observedGeneration -ne $d.metadata.generation -or
        $d.status.replicas -ne $count -or $d.status.availableReplicas -ne $count -or
        $d.spec.replicas -ne $count -or $d.status.readyReplicas -ne $count -or
        $d.status.updatedReplicas -ne $count) { throw 'Inspect rollout and replica counts' }
    if (!$d.metadata.uid -or ($deploymentIds.ContainsKey($ns) -and $d.metadata.uid -cne $deploymentIds[$ns])) {
        throw 'Verify original Deployment after apply'
    }
    $deploymentIds[$ns] = $d.metadata.uid
    Invoke-Ch039Kubectl -n $ns get 'deployment,service,pods' -o wide
    Invoke-Ch039Kubectl -n $ns get endpointslices -l "kubernetes.io/service-name=$name"
}
Show-Ch039Plan $stage ch039-staging
```

Check the namespace, staging-web names, one replica and 50m request. Server dry-run checks admission without persisting these objects. It does not run a Pod. For every lab, review the rendered plan before running the separate apply block. Keep files unchanged between review and apply because each command builds again.

```powershell
Set-Ch039Overlay $stage ch039-staging staging-web 1
```

Expect one Ready Pod and a Service endpoint. If missing, inspect the Service selector, Pod labels and readiness events.

## 6. Lab 3 — Production overlay with a different capacity profile

Save `ch039/overlays/production/patch-production.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 3
  template:
    spec:
      containers:
        - name: nginx
          resources:
            requests:
              cpu: 100m
              memory: 64Mi
            limits:
              cpu: 500m
              memory: 256Mi
```

Save `ch039/overlays/production/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch039-production
resources:
  - ../../base
namePrefix: prod-
patches:
  - path: patch-production.yaml
```

```powershell
Show-Ch039Plan $prod ch039-production
```

Expect prod-web in ch039-production. With three replicas, the steady-state requests total 300m CPU and 192Mi memory. Allow extra capacity for rolling updates. A single-node exercise cannot demonstrate high availability.

```powershell
Set-Ch039Overlay $prod ch039-production prod-web 3
```

## 7. Lab 4 — JSON 6902 patch and image transformer

Create a JSON patch to change the Deployment's readiness probe initial delay without duplicating its manifest. Save `ch039/overlays/staging/patch-readiness.yaml`:

```yaml
- op: test
  path: /spec/template/spec/containers/0/name
  value: nginx
- op: add
  path: /spec/template/spec/containers/0/readinessProbe/initialDelaySeconds
  value: 3
```

Replace the staging kustomization.yaml with this complete version. The test operation fails the build if a sidecar moves nginx away from index zero. A target that matches no objects can leave the output unchanged, so verify both expected changes.

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch039-staging
resources:
  - ../../base
namePrefix: staging-
patches:
  - path: patch-staging.yaml
  - target:
      group: apps
      version: v1
      kind: Deployment
      name: web
    path: patch-readiness.yaml
images:
  - name: nginx
    newTag: stable
```

```powershell
Show-Ch039Plan $stage ch039-staging
```

Confirm `initialDelaySeconds: 3` and `nginx:stable`. Both fields change the Pod template, so applying them together should trigger one Deployment rollout.

```powershell
Set-Ch039Overlay $stage ch039-staging staging-web 1
```

## 8. Lab 5 — Prove configuration propagation

In both overlay patch files (patch-staging.yaml and patch-production.yaml), insert this block directly below `- name: nginx` with envFrom aligned with resources. Keeping this reference in the overlays leaves the base independently usable.

```yaml
          envFrom:
            - configMapRef:
                name: web-settings
```

Append this top-level field to the staging kustomization.yaml.

```yaml
configMapGenerator:
  - name: web-settings
    literals:
      - APP_MODE=staging
      - LOG_LEVEL=info
```

Append this to the production kustomization.yaml.

```yaml
configMapGenerator:
  - name: web-settings
    literals:
      - APP_MODE=production
      - LOG_LEVEL=warn
```

```powershell
Show-Ch039Plan $stage ch039-staging
Show-Ch039Plan $prod ch039-production
```

In each render compare the generated ConfigMap name with the Deployment reference. Both should have the environment prefix and matching hash suffix within that namespace. The following check reads only the two dummy variables. They demonstrate environment injection and do not configure nginx logging.

```powershell
function Get-Ch039Runtime($pod) {
    $ready = @($pod.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
    $app = @($pod.status.containerStatuses | Where-Object name -eq nginx)
    if (!$pod.metadata.uid -or $pod.metadata.deletionTimestamp -or $ready.Count -ne 1 -or
        $app.Count -ne 1 -or !$app[0].ready -or !$app[0].containerID) { throw 'Check nginx readiness' }
    return "$($pod.metadata.uid)/$($app[0].containerID)"
}
function Get-Ch039Settings($ns, $name, $mode, $level, $count) {
    Assert-Ch039Target $ns $name
    $d = Invoke-Ch039Kubectl -n $ns get deployment $name -o json | ConvertFrom-Json
    $apps = @($d.spec.template.spec.containers | Where-Object name -eq nginx)
    if ($apps.Count -ne 1) { throw 'Expected one nginx container' }
    if ($d.metadata.deletionTimestamp -or !$d.metadata.generation -or
        $d.status.observedGeneration -ne $d.metadata.generation -or
        $d.status.replicas -ne $count -or $d.status.availableReplicas -ne $count -or
        $d.spec.replicas -ne $count -or
        $d.status.updatedReplicas -ne $count -or $d.status.readyReplicas -ne $count) { throw 'Rollout changed' }
    $ref = $apps[0].envFrom[0].configMapRef.name
    if (!$ref) { throw 'Missing ConfigMap reference' }
    $cm = Invoke-Ch039Kubectl -n $ns get configmap $ref -o json | ConvertFrom-Json
    if ($cm.data.APP_MODE -cne $mode -or $cm.data.LOG_LEVEL -cne $level) { throw 'Wrong configuration' }
    $pods = Invoke-Ch039Kubectl -n $ns get pods -l app=web -o json | ConvertFrom-Json
    $active = @($pods.items | Where-Object { !$_.metadata.deletionTimestamp })
    if ($active.Count -ne $count) { throw 'Check Pod transitions and retry' }
    foreach ($pod in $active) {
        $podName = $pod.metadata.name
        $nginx = @($pod.spec.containers | Where-Object name -eq nginx)
        if ($nginx.Count -ne 1 -or $nginx[0].envFrom[0].configMapRef.name -cne $ref) {
            throw "Stale or unexpected ConfigMap reference in $podName"
        }
        $runtime = Get-Ch039Runtime $pod
        $actual = @(Invoke-Ch039Kubectl -n $ns exec $podName -c nginx '--' printenv APP_MODE LOG_LEVEL)
        $fresh = Invoke-Ch039Kubectl -n $ns get pod $podName -o json | ConvertFrom-Json
        if ((Get-Ch039Runtime $fresh) -cne $runtime) { throw 'nginx changed during inspection' }
        if ($actual.Count -ne 2 -or $actual[0] -cne $mode -or $actual[1] -cne $level) {
            throw "Unexpected environment in $podName"
        }
    }
    return $ref
}
Set-Ch039Overlay $stage ch039-staging staging-web 1
Set-Ch039Overlay $prod ch039-production prod-web 3
$before = Get-Ch039Settings ch039-staging staging-web staging info 1
$prodBefore = Get-Ch039Settings ch039-production prod-web production warn 3
$before
$prodBefore
Copy-Item "$stage\kustomization.yaml" .\evidence\staging-info.yaml -ErrorAction Stop
```

Change only staging LOG_LEVEL from info to debug. Inspect the new generated name and rewritten reference.

```powershell
Show-Ch039Plan $stage ch039-staging
```

```powershell
Set-Ch039Overlay $stage ch039-staging staging-web 1
$after = Get-Ch039Settings ch039-staging staging-web staging debug 1
if ($after -eq $before) { throw 'Expected a new generated name' }
if ((Get-Ch039Settings ch039-production prod-web production warn 3) -ne $prodBefore) { throw 'Production changed' }
Invoke-Ch039Kubectl -n ch039-staging get 'configmaps,replicasets'
```

Changing the generated name changes the Pod template, triggering a rollout. Editing a fixed-name ConfigMap in place leaves existing process environments unchanged. Ordinary apply can leave old generated objects behind. Retain rollback dependencies and verify ownership before pruning.

## 9. Lab 6 — Reject an unsafe candidate

Use a separate sibling directory so the relative base path still works. Keep the reviewed staging overlay intact. The diff command contacts the API server. Its output may expose data, so use only these dummy values.

```powershell
function Compare-Ch039Stage($dir, $expected) {
    if ($env:KUBECTL_EXTERNAL_DIFF) { throw 'Review external diff override before continuing' }
    Assert-Ch039Target ch039-staging staging-web
    $PSNativeCommandUseErrorActionPreference = $false
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch039 -n ch039-staging diff -k $dir
    $code = $LASTEXITCODE
    if ($code -notin @(0,1)) { throw "Diff failed ($code). Check permissions and diff.exe" }
    if ($code -ne $expected) { throw "Unexpected diff result $code" }
}
Compare-Ch039Stage $stage 0
$candidate = '.\ch039\overlays\rejected'
if (Test-Path $candidate) { throw 'Candidate already exists' }
Copy-Item $stage $candidate -Recurse -ErrorAction Stop
$patch = "$candidate\patch-staging.yaml"
$body = Get-Content $patch -Raw -ErrorAction Stop
if ([regex]::Matches($body, '(?m)^ *replicas: 1 *\r?$').Count -ne 1) { throw 'Check patch before editing' }
($body -replace '(?m)^( *)replicas: 1 *\r?$','${1}replicas: 0') | Set-Content $patch -Encoding utf8 -ErrorAction Stop
Invoke-Ch039Kubectl kustomize $candidate
Compare-Ch039Stage $candidate 1
Compare-Ch039Stage $stage 0
```

Exit 0 means no differences, 1 means differences and greater than 1 indicates an error. Verify the proposed change from one replica to zero. **Never apply or promote the rejected directory.** Zero is a valid replica count but violates this Service's availability requirement. In CI, enforce the minimum on the rendered Deployment and allow only reviewed overlay paths.

## 10. Lab 7 — Distinguish drift repair from rollback

Introduce live drift in staging only. Scaling changes the desired count without creating a new Pod template revision.

```powershell
Invoke-Ch039Kubectl -n ch039-staging scale deployment/staging-web --current-replicas=1 --replicas=2
Invoke-Ch039Kubectl -n ch039-staging get deployment staging-web
Compare-Ch039Stage $stage 1
Show-Ch039Plan $stage ch039-staging
```

Confirm the proposed correction to one replica. This lab uses client-side apply with an explicit replica count and no autoscaler. Investigate ownership and managedFields before correcting drift in a shared cluster.

```powershell
Set-Ch039Overlay $stage ch039-staging staging-web 1
Compare-Ch039Stage $stage 0
```

Now roll back the debug change by restoring the reviewed staging source saved in Lab 5. This intentionally replaces only the lab overlay file. Check for unrelated edits first.

```powershell
Copy-Item .\evidence\staging-info.yaml "$stage\kustomization.yaml" -ErrorAction Stop
Show-Ch039Plan $stage ch039-staging
Compare-Ch039Stage $stage 1
```

Verify the reference returns to the saved info ConfigMap. Apply and check both environments.

```powershell
Set-Ch039Overlay $stage ch039-staging staging-web 1
if ((Get-Ch039Settings ch039-staging staging-web staging info 1) -ne $before) { throw 'Rollback incomplete' }
if ((Get-Ch039Settings ch039-production prod-web production warn 3) -ne $prodBefore) { throw 'Check production' }
Compare-Ch039Stage $stage 0
```

A clean diff covers the supplied objects. It does not prove that obsolete ConfigMaps are gone. In GitOps, revert the faulty source commit and verify reconciliation. A standalone rollout undo can be overwritten by the controller and cannot restore deleted configuration or external data.

### Acceptance evidence

| Check | Required evidence |
|---|---|
| Base | Reusable Deployment and Service |
| Staging | One replica and staging namespace |
| Production | Three replicas and production resources |
| JSON patch | Probe delay and staging image changed |
| Generator | ConfigMap hash and reference rewritten |
| Safety gate | Unsafe zero-replica change detected before apply |
| Drift | Live state compared to rendered overlay |
| Recovery | Original info reference and values restored, production unchanged |
| Security | No plaintext credentials committed |

## 11. Kustomize versus Helm

| Dimension | Kustomize | Helm |
|---|---|---|
| Primary model | Declarative YAML transforms | Chart templates and releases |
| Configuration | Bases, overlays, patches | values.yaml and Go templates |
| Render | kubectl kustomize | helm template |
| Apply | kubectl apply -k | helm install/upgrade |
| Release history | No built-in release object | Helm revisions |
| Rollback | Revert desired state / rollout controls | helm rollback |
| Generated config | ConfigMap/Secret generators | Templates or external integrations |
| Common fit | Environment overlays and GitOps | Packaging and versioned applications |

Both tools can coexist. For example, Kustomize can manage environment resources while Helm manages a third-party application chart. Establish one clear ownership and reconciliation path for each resource.

## 12. Production troubleshooting runbook

1. **Identify the environment** — Confirm kubectl context, namespace, Git revision and intended overlay.
2. **Render first** — Run `kubectl kustomize` and inspect image, replicas, namespace, labels, resource requests and ConfigMap references.
3. **Validate** — Check YAML, API schemas, admission policies and policy-as-code results.
4. **Compare** — Use `kubectl diff -k` and examine unexpected field removals or immutable-field changes.
5. **Apply deliberately** — Use reviewed Git revision and approved rollout window.
6. **Verify** — Check Deployment readiness, Pod events, Service selectors, configuration values and application SLIs.
7. **Recover** — Revert faulty source change, rerender and reapply. Assess any data or external side effects separately.
8. **Close** — Capture timeline, rendered diff, owner, contributing factors and prevention.

### Troubleshooting matrix

| Symptom | Likely cause | First checks |
|---|---|---|
| Build fails | Bad YAML, missing base, patch target mismatch | kubectl kustomize output |
| Wrong namespace | Overlay namespace transform missing | Rendered metadata |
| Deployment selector invalid | Label transformer changed selectors | Rendered selector and Pod labels |
| Wrong image | Image transformer/patch precedence | Rendered container image |
| ConfigMap not found | Generator name/reference mismatch | Rendered ConfigMap and Pod ref |
| Pods stale | Config not projected/restarted | Generated hash, rollout status |
| Drift persists | Multiple controllers/field ownership | managedFields, GitOps owner |
| Rollback reverts unexpectedly | GitOps source still wrong | Git revision and reconciler status |

## 13. Production best practices

- Keep bases minimal and overlays explicit. Avoid duplicating complete manifests.
- Use pinned container digests for production where feasible.
- Validate the base and every rendered overlay in CI.
- Protect production overlays with code review and change approval.
- Keep Secret values out of generators and Git unless using an approved encrypted-secrets workflow. `secretGenerator` does not encrypt plaintext input.
- Prefer labels with explicit selector behavior over deprecated commonLabels.
- Use generator hash changes intentionally and monitor retained old ConfigMaps.
- Use one source of truth and prevent Helm, kubectl and GitOps from fighting over the same fields.
- Record tool versions because embedded kubectl Kustomize features may differ from standalone Kustomize.
- Establish rollback and cleanup rules before adopting automatic pruning.

## 14. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, permitted configuration values, comparison outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch039)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch039Kubectl get nodes
$currentUid = Invoke-Ch039Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
foreach ($ns in @('ch039-staging','ch039-production')) {
    $currentNs = Invoke-Ch039Kubectl get namespace $ns -o jsonpath='{.metadata.uid}'
    if (!$uids[$ns] -or $currentNs -ne $uids[$ns]) { throw 'Namespace identity changed' }
    Invoke-Ch039Kubectl -n $ns get 'deployments,services,configmaps'
}
Invoke-Ch039Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch039-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch039 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch039') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 15. Acceptance checklist

- [ ] Base renders correctly.
- [ ] Staging overlay renders and deploys.
- [ ] Production overlay renders and deploys.
- [ ] Strategic merge patch verified.
- [ ] JSON 6902 patch verified.
- [ ] ConfigMap generator hash and name reference verified.
- [ ] Unsafe overlay change detected before deployment.
- [ ] Drift investigated and reconciled.
- [ ] Rollback and GitOps ownership documented.
- [ ] Runtime evidence and independent review completed before marking Lab Validated.

**Status:** Draft. Offline review complete. Live validation and independent review remain pending.

## 16. References

- [Kubernetes Declarative Management with Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)
- [Label transformer options](https://kubectl.docs.kubernetes.io/references/kustomize/kustomization/labels/)
- [Deployment rollout behavior](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Kustomize Documentation](https://kubectl.docs.kubernetes.io/references/kustomize/)
- [Kubernetes ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)

---

[← Previous · 038](038-helm-installation-charts-and-releases.md) · [Chapter index](../README.md) · [Next · Chapter 040 — Configuration Management and Rollback Lab →](040-configuration-management-and-rollback-lab.md)
