# Chapter 012 — Namespaces, Labels and Annotations

**Track:** Kubernetes Administration · **Part:** 03 — Kubernetes API and Resource Administration · **Level:** Intermediate · **Status:** Draft — hands-on validation pending

## 1. Learning objectives

After completing this chapter, you should be able to:

1. Explain namespace scope, isolation boundaries, and namespace lifecycle.
2. Design and apply consistent labels for ownership, environment, application, and cost allocation.
3. Use equality-based and set-based label selectors to find resources and drive controller behavior.
4. Distinguish labels from annotations and avoid storing secrets in either.
5. Understand namespace-level governance using ResourceQuota, LimitRange, RBAC, and NetworkPolicy.
6. Diagnose selector mismatches, quota rejections, and namespace deletion problems.
7. Run a Windows PowerShell lab with safe validation, cleanup, and an operational acceptance checklist.

## 2. Concepts and architecture

Two teams deploy an application called `web`. Development runs two replicas and test runs one. What happens if the development Service starts selecting `environment=test`? Predict the answer before Lab C.

| Object | Namespace | What determines its behavior? |
|---|---|---|
| Deployment `web` | `ch012-dev` | Its template creates two Pods labeled `environment=dev`. |
| Deployment `web` | `ch012-test` | Its template creates one Pod labeled `environment=test`. |
| Service `web` | `ch012-dev` | Its selector matches Pod labels within the Service’s own namespace. |

Namespace labels describe the Namespace object. Kubernetes does not automatically copy them onto Deployments, Pods or Services. A cost report that queries Pod labels can therefore miss a cost center recorded only on a namespace.

Namespaces group namespaced API objects and provide an important **administrative scope**, but they do not automatically create hard security, network, compute, or storage isolation. Effective multi-tenancy also requires appropriate RBAC, admission controls, quotas, and network policies.

The `default`, `kube-system`, `kube-public`, and `kube-node-lease` namespaces commonly exist in Kubernetes clusters. Do not use system namespaces for training workloads.

## 3. Namespace fundamentals

### 3.1 Namespaced versus cluster-scoped objects

| Resource | Scope | Example |
|---|---|---|
| Pod, Deployment, Service | Namespaced | `ch012-dev/web` |
| ConfigMap, Secret | Namespaced | `ch012-dev/app-config` |
| Role, RoleBinding | Namespaced | `ch012-dev/developer` |
| ResourceQuota, LimitRange | Namespaced | `ch012-dev/compute-budget` |
| NetworkPolicy | Namespaced | `ch012-dev/deny-by-default` |
| Namespace, Node | Cluster | `ch012-dev`, `worker-1` |
| PersistentVolume | Cluster | `pv-example` |
| ClusterRole, ClusterRoleBinding | Cluster | `view` |

Use `kubectl api-resources --namespaced=true` and `--namespaced=false` for authoritative discovery on your target cluster.

### 3.2 Namespace lifecycle

A Namespace typically transitions from `Active` to `Terminating` when deleted. Namespace deletion requests deletion of namespaced content. Finalizers, unavailable API discovery, or controllers that cannot complete cleanup may leave a namespace stuck in `Terminating`.

**Never force-remove namespace finalizers as a routine fix.** Doing so can orphan resources or bypass cleanup guarantees. Investigate remaining resources, APIService health, and the responsible finalizer controller first.

### 3.3 Namespace does not imply network isolation

Pods in different namespaces can generally communicate unless the networking implementation and NetworkPolicy (or other controls) restrict traffic. DNS uses namespace-aware names, but DNS naming is not an authorization boundary.

## 4. Labels and selectors

Labels are string key/value metadata used for grouping, routing, scheduling, policy, and automation.

Example:

```yaml
metadata:
  labels:
    app.kubernetes.io/name: web
    app.kubernetes.io/instance: web-dev
    app.kubernetes.io/part-of: training-platform
    app.kubernetes.io/managed-by: kubectl
    environment: dev
    team: platform
    cost-center: sandbox
```

### 4.1 Recommended label taxonomy

| Key | Purpose | Sample |
|---|---|---|
| `app.kubernetes.io/name` | Application identity | `web` |
| `app.kubernetes.io/instance` | Installation identity | `web-dev` |
| `app.kubernetes.io/component` | Logical component | `frontend` |
| `app.kubernetes.io/part-of` | Parent system | `training-platform` |
| `environment` | Environment classification | `dev` |
| `team` | Operational ownership | `platform` |
| `cost-center` | Allocation/reporting | `sandbox` |

The `app.kubernetes.io` keys follow Kubernetes recommendations. The other keys illustrate local conventions. Use an organization-owned DNS prefix for keys written by automation. Define allowed values and ownership centrally. Avoid using labels for unbounded, high-cardinality values such as unique request IDs; those are usually better suited to logs/traces, and sometimes annotations.

### 4.2 Equality and set-based selectors

| Selector | Matches |
|---|---|
| `environment=dev` | Objects with that exact value |
| `environment in (dev,test)` | Either value for the same key |
| `team=platform,environment=dev` | Both conditions together |
| `environment!=prod` | Other values **and objects missing the key** |
| `environment,environment!=prod` | An existing environment key whose value differs from prod |
| `!deprecated` | Objects without that key |

A comma combines conditions with AND. There is no general OR across unrelated keys. Quote selectors in PowerShell to preserve punctuation. A Service selector accepts a map of exact matches. Deployment selectors can also use `matchExpressions` for set-based requirements.

### 4.3 Selectors are operational contracts

For a selector-based Service, the EndpointSlice controller tracks matching Pods. Normal forwarding uses eligible endpoints. A Deployment's `spec.selector` identifies the Pods it manages and is immutable for `apps/v1` Deployments after creation. A label mismatch can produce zero Service endpoints even when Pods are Ready.

Do not casually relabel Pods managed by a Deployment; the controller can replace them, and Service routing can change immediately.

## 5. Annotations

Annotations hold non-selector metadata, such as deployment provenance, documentation links, policy hints, or controller configuration.

```yaml
metadata:
  annotations:
    example.com/change-ticket: "CHG-2026-010"
    example.com/owner-contact: "platform-oncall"
    example.com/runbook: "https://example.invalid/runbooks/web"
```

Annotations may be read by admission webhooks, ingress controllers, operators, or other automation. They are **not always inert comments**. Never copy untrusted annotations into a production manifest without understanding their consumers.

**Security:** Neither labels nor annotations are encrypted secret stores. They are visible to identities allowed to read the object. Do not put credentials, tokens, patient information, or confidential customer data in either.

## 6. Namespace governance: quotas, defaults, and access

### ResourceQuota

Limits aggregate namespace resource usage, such as requests/limits and counts of objects. It does not replace physical cluster capacity planning.

### LimitRange

Defines defaults and per-object minimum/maximum resource constraints for supported resources. Defaults may be applied during admission; changing a LimitRange does not retroactively rewrite existing Pods.

### RBAC

A Role defines permissions. A RoleBinding grants them to subjects in a namespace. RBAC grants are additive. A narrower binding cannot cancel a broader grant. A ClusterRole can also be referenced by a namespaced RoleBinding to grant permissions only in that namespace.

### NetworkPolicy

NetworkPolicies select Pods within a namespace. Ingress and egress isolation are independent. Allowed traffic combines across applicable policies. An empty `podSelector` selects every Pod in the policy namespace. Enforcement depends on the installed network plugin. A kind cluster using a default CNI may not enforce NetworkPolicy; do not treat creating one as proof of traffic isolation.

## 7. Lab prerequisites and safety

Use one Windows PowerShell session, Docker Desktop in Linux container mode, kind and kubectl. Confirm the Docker context is local. Work in a private directory outside Git. Stop on unexpected errors. The helper selects a dedicated kubeconfig and context for every normal request. The quota rejection exercise uses the same targets directly to capture its exit code.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch012') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch012 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch012 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect cluster creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch012-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch012Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab file' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch012 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch012Kubectl wait --for=condition=Ready node/k8s-admin-ch012-control-plane --timeout=180s
Invoke-Ch012Kubectl get nodes
```

Confirm context `kind-k8s-admin-ch012` and exactly one Ready node. Never substitute a shared cluster.

## 8. Lab A — Create and inspect namespaces

### Step A1 — Create namespaces declaratively

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch012-dev
  labels:
    environment: dev
    team: platform
    cost-center: sandbox
  annotations:
    example.com/purpose: "Kubernetes administration lab"
---
apiVersion: v1
kind: Namespace
metadata:
  name: ch012-test
  labels:
    environment: test
    team: platform
    cost-center: sandbox
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\namespaces.yaml

Invoke-Ch012Kubectl apply --dry-run=server -f .\namespaces.yaml
Invoke-Ch012Kubectl apply -f .\namespaces.yaml
Invoke-Ch012Kubectl wait '--for=jsonpath={.status.phase}=Active' namespace/ch012-dev namespace/ch012-test --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch012-dev'] = Invoke-Ch012Kubectl get namespace ch012-dev -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch012-dev']) { throw 'Missing namespace identity' }
$namespaceIds['ch012-test'] = Invoke-Ch012Kubectl get namespace ch012-test -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch012-test']) { throw 'Missing namespace identity' }
Invoke-Ch012Kubectl get namespaces --show-labels
Invoke-Ch012Kubectl get namespace ch012-dev -o yaml
```

**Expected:** both namespaces Active, with the expected labels and annotation.

### Step A2 — Inspect scope

```powershell
Invoke-Ch012Kubectl api-resources --namespaced=true
Invoke-Ch012Kubectl api-resources --namespaced=false
Invoke-Ch012Kubectl get pods -n ch012-dev
```

**Expected:** namespaced and cluster-scoped resource listings. Initially, `ch012-dev` has no Pods.

## 9. Lab B — Deploy labeled applications

### Step B1 — Create two Deployments and one Service

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch012-dev
  labels:
    app.kubernetes.io/name: web
    environment: dev
    team: platform
spec:
  replicas: 2
  selector:
    matchLabels:
      app.kubernetes.io/name: web
      environment: dev
  template:
    metadata:
      labels:
        app.kubernetes.io/name: web
        environment: dev
        team: platform
    spec:
      containers:
        - name: nginx
          image: nginx:stable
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
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch012-dev
spec:
  selector:
    app.kubernetes.io/name: web
    environment: dev
  ports:
    - port: 80
      targetPort: 80
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch012-test
  labels:
    app.kubernetes.io/name: web
    environment: test
    team: platform
spec:
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: web
      environment: test
  template:
    metadata:
      labels:
        app.kubernetes.io/name: web
        environment: test
        team: platform
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\workloads.yaml

Invoke-Ch012Kubectl apply --dry-run=server -f .\workloads.yaml
Invoke-Ch012Kubectl apply -f .\workloads.yaml
Invoke-Ch012Kubectl -n ch012-dev rollout status deployment/web --timeout=180s
Invoke-Ch012Kubectl -n ch012-test rollout status deployment/web --timeout=180s
Invoke-Ch012Kubectl get pods -A -l app.kubernetes.io/name=web --show-labels
```

**Expected:** two Ready dev Pods and one Ready test Pod; identical Deployment names are valid because they belong to different namespaces.

### Step B2 — Exercise selectors

```powershell
Invoke-Ch012Kubectl get pods -A -l 'environment in (dev,test)'
Invoke-Ch012Kubectl get pods -A -l 'team=platform,environment=dev'
Invoke-Ch012Kubectl get namespaces -l 'cost-center=sandbox'
Invoke-Ch012Kubectl -n ch012-dev get pods -l 'environment!=prod'
```

On this fresh cluster expect three Pods, two Pods, two namespaces and two Pods respectively. The last selector also matches unlabeled Pods if any exist. Try `Invoke-Ch012Kubectl -n ch012-dev get pods -l 'cost-center!=sandbox'`. Both Pods match because neither inherited the namespace’s cost-center label. Adding an existence requirement with `'cost-center,cost-center!=sandbox'` should return none.

## 10. Lab C — Service selectors and endpoint troubleshooting

### Step C1 — Verify healthy endpoints

```powershell
# Match each ready target UID to its own Pod IP. An address can be reused after replacement.
function Wait-Ch012Endpoints([int]$expected, [string[]]$OriginalUids) {
    for ($i = 0; $i -lt 30; $i++) {
        $slices = Invoke-Ch012Kubectl --request-timeout=10s -n ch012-dev get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json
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
        $webPods = Invoke-Ch012Kubectl --request-timeout=10s -n ch012-dev get pods -l environment=dev -o json | ConvertFrom-Json -ErrorAction Stop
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
    throw 'Inspect Service selector, Pod labels and EndpointSlice conditions'
}
Invoke-Ch012Kubectl -n ch012-dev get pods -o wide --show-labels
Invoke-Ch012Kubectl -n ch012-dev describe service web
$originalWebUids = @(Wait-Ch012Endpoints 2)
$originalWebUids
```

Match the two unique ready addresses to the two development Pod IPs. This check assumes the default single-stack IPv4 kind network. Count addresses across slices because the number of slice objects can vary. Endpoint membership alone cannot prove a client request succeeded.

### Step C2 — Change only the Service selector

Keep the two baseline UIDs for both the outage and recovery checks. A replacement can reuse a Pod IP. If the UID set changes, restore the original manifest before repeating the exercise. These samples establish identity at observation time only.

Use a JSON file to preserve quoting across PowerShell versions. This deliberately interrupts routing for the disposable development Service. Keep C3 ready before applying the patch.

```powershell
'{"spec":{"selector":{"environment":"test"}}}' |
    Set-Content -ErrorAction Stop -Encoding ascii .\selector-patch.json
Invoke-Ch012Kubectl -n ch012-dev patch service web --type=merge --patch-file .\selector-patch.json
Invoke-Ch012Kubectl -n ch012-dev get service web -o yaml
Invoke-Ch012Kubectl -n ch012-dev get pods -o wide
Invoke-Ch012Kubectl -n ch012-test get pods -o wide
if ($originalWebUids.Count -ne 2) { throw 'Missing original Pod UIDs. Restore the selector.' }
Wait-Ch012Endpoints 0 -OriginalUids $originalWebUids
```

The patch preserves the application label. Both dev Pods should remain Ready. The test Pod has matching labels but lives outside the Service namespace. Expect zero ready addresses. If the observation times out, record it as inconclusive and restore the manifest.

### Step C3 — Recover declaratively

```powershell
Invoke-Ch012Kubectl apply -f .\workloads.yaml
Invoke-Ch012Kubectl -n ch012-dev get service web -o jsonpath='{.spec.selector.environment}'
Invoke-Ch012Kubectl -n ch012-dev get pods -o wide
Wait-Ch012Endpoints 2 -OriginalUids $originalWebUids
```

Confirm the selector is `dev` again and the ready addresses match the current dev Pod IPs. Compare this sequence with the original prediction. A Pod in a different namespace never became a backend for this selector-based Service.

## 11. Lab D — Annotations and metadata updates

### Step D1 — Annotate the Deployment

```powershell
Invoke-Ch012Kubectl -n ch012-dev rollout history deployment/web
Invoke-Ch012Kubectl -n ch012-dev annotate deployment web example.com/change-ticket=CHG-CH012
Invoke-Ch012Kubectl -n ch012-dev get deployment web -o jsonpath='{.metadata.annotations.example\.com/change-ticket}'
Invoke-Ch012Kubectl -n ch012-dev describe deployment web
```

**Expected:** the annotation is present. This changes Deployment object metadata but not the Pod template, so it does not itself trigger a rollout.

### Step D2 — Update a non-selector label

```powershell
Invoke-Ch012Kubectl -n ch012-dev label deployment web cost-center=sandbox
Invoke-Ch012Kubectl -n ch012-dev get deployment web --show-labels
Invoke-Ch012Kubectl -n ch012-dev get pods --show-labels
Invoke-Ch012Kubectl -n ch012-dev rollout history deployment/web
```

Compare the history with D1. Expect no new revision. Deployment metadata has the new label. Existing Pod labels are unchanged because the label was applied to the Deployment object, not `spec.template.metadata.labels`.

## 12. Lab E — ResourceQuota and LimitRange

### Step E1 — Create namespace governance

```powershell
@'
apiVersion: v1
kind: ResourceQuota
metadata:
  name: training-quota
  namespace: ch012-dev
spec:
  hard:
    requests.cpu: "1"
    requests.memory: 512Mi
    limits.memory: 1Gi
    pods: "5"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: container-defaults
  namespace: ch012-dev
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

Invoke-Ch012Kubectl apply -f .\governance.yaml
Invoke-Ch012Kubectl -n ch012-dev describe resourcequota training-quota
Invoke-Ch012Kubectl -n ch012-dev describe limitrange container-defaults
```

Wait for the quota status to populate before proceeding. On this clean lab, two existing dev Pods consume two of five Pod slots, 50m of 1000m requested CPU, 64Mi of 512Mi requested memory and 256Mi of 1Gi memory limits. The Pod in ch012-test is outside the dev namespace quota. A ResourceQuota scope can further filter objects within one namespace. LimitRange defaults apply at admission and leave existing Pods unchanged.

Inspect defaulting on a new Pod without persisting it.

```powershell
Invoke-Ch012Kubectl -n ch012-dev run defaults-preview --image=nginx:stable --restart=Never --dry-run=server -o yaml
```

Expect requests of 25m CPU and 32Mi memory, with limits of 250m CPU and 128Mi memory. If these are missing, recheck the namespace and LimitRange before testing quota.

### Step E2 — Isolate the quota rejection

The dev namespace has 950m of requested CPU remaining. Use the same 2 CPU limit for both requests. An omitted limit could default to 250m, making a 2 CPU request invalid before quota evaluation. This quota caps CPU requests and memory limits, but has no CPU limit budget.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: oversized
  namespace: ch012-dev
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
Invoke-Ch012Kubectl create --dry-run=server -f .\control.yaml -o yaml
```

The control should be admitted with a 100m request and a 2 CPU limit. Inspect the returned resources. Next, submit the original 2 CPU request as a dry run.

```powershell
& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch012 create --dry-run=server -f .\oversized.yaml
if ($LASTEXITCODE -eq 0) { throw 'Expected a quota rejection. Check quota status.' }
```

Require an error naming `training-quota` and `requests.cpu`. The proposed total is 2050m against a 1000m ceiling. A validation error, missing permission or connection failure is inconclusive. Both requests use dry run, so absence alone does not prove rejection.

```powershell
Invoke-Ch012Kubectl -n ch012-dev get pod oversized --ignore-not-found -o name
Invoke-Ch012Kubectl -n ch012-dev describe resourcequota training-quota
```

Expect no Pod name and unchanged quota usage. Admission cannot guarantee the scheduler will find capacity.

## 13. Troubleshooting runbook

| Symptom | Evidence | Diagnosis |
|---|---|---|
| `NotFound` for existing-looking object | `-n`, `-A`, current context | Wrong namespace/context/name |
| Service has zero endpoints | Service selector, Pod labels, EndpointSlices | Label mismatch or unready Pods |
| Deployment does not manage expected Pods | Deployment selector, Pod template labels | Selector mismatch or ownership |
| Pod creation `Forbidden` due to quota | ResourceQuota status, API error | Requested resources exceed quota |
| Unexpected Pod limits | LimitRange and Pod spec | Admission defaulting |
| Cross-namespace access fails | Identify API request versus workload traffic | For API access check RBAC. For Pod traffic check DNS, routing and network policy. |
| Namespace stuck Terminating | Namespace conditions, finalizers, APIService health | Cleanup dependency |
| Relabeling has no expected effect | Object vs Pod template labels | Wrong metadata level changed |

### Production-safe diagnostic commands

```powershell
Invoke-Ch012Kubectl get namespaces --show-labels
Invoke-Ch012Kubectl -n ch012-dev get pods --show-labels
Invoke-Ch012Kubectl -n ch012-dev get service web -o yaml
Invoke-Ch012Kubectl -n ch012-dev get endpointslices -l kubernetes.io/service-name=web
Invoke-Ch012Kubectl -n ch012-dev describe resourcequota
Invoke-Ch012Kubectl -n ch012-dev get events --sort-by=.metadata.creationTimestamp
```

**Do not force-delete terminating namespaces or remove finalizers without understanding what is blocked.**

## 14. Production SRE governance practices

1. Standardize required labels and allowed values through documented policy.
2. Use namespaces to organize workloads, not as a substitute for RBAC or network segmentation.
3. Keep Service and Deployment selectors stable and review selector changes like application routing changes.
4. Define quotas and limits based on capacity and workload needs; monitor rejected admissions and utilization.
5. Avoid broad label selectors in scripts that could accidentally target unrelated applications.
6. Document annotation consumers and controller-specific effects.
7. Track ownership, environment, data sensitivity, and cost allocation without storing sensitive information in metadata.
8. Use GitOps/policy-as-code for consistent namespace provisioning and change history.

## 15. Cleanup and rollback

If Lab C stopped after the patch, run C3 and record the recovery result before cleanup. Confirm the original engine, one lab node and the contents of both namespaces.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch012)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch012-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch012Kubectl get nodes
Invoke-Ch012Kubectl get namespace ch012-dev ch012-test --show-labels
Invoke-Ch012Kubectl -n ch012-dev get 'deployments,pods,services,resourcequotas,limitranges'
Invoke-Ch012Kubectl -n ch012-test get 'deployments,pods,services'
```

Proceed only when the entire cluster belongs to this exercise. Namespace deletion removes its contents, and deleting the cluster removes every remaining workload.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch012-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch012-dev', 'ch012-test')) {
    $currentId = Invoke-Ch012Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch012Kubectl delete namespace ch012-dev ch012-test --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch012-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch012 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect cluster cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch012') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

If namespace deletion times out, inspect `status.conditions` on the terminating namespace, remaining objects and APIService availability before retrying. Keep the manifests. If the dedicated kubeconfig remains after cluster removal, verify its path and remove only that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Acceptance checklist

- [ ] Created and verified a disposable kind cluster.
- [ ] Created two namespaces with consistent labels.
- [ ] Distinguished namespaced and cluster-scoped resources.
- [ ] Deployed identically named applications into different namespaces.
- [ ] Queried resources using equality and set-based selectors.
- [ ] Verified Service endpoints before and after a selector mismatch.
- [ ] Restored the selector and matched two ready addresses to dev Pod IPs.
- [ ] Added annotations and distinguished object labels from Pod-template labels.
- [ ] Verified quota usage, LimitRange defaults and control request admission.
- [ ] Observed a quota admission rejection without creating the Pod.
- [ ] Documented security and namespace lifecycle caveats.
- [ ] Cleaned up all disposable resources.

## 17. Knowledge check

1. Why does a namespace not guarantee network isolation?
2. What is the difference between a label and an annotation?
3. Why is a Deployment selector an operational contract?
4. Why can a Service exist without ready endpoints?
5. What is the difference between a label on a Deployment and one on its Pod template?
6. How do ResourceQuota and LimitRange differ?
7. Why can a namespace remain Terminating?
8. Why is removing finalizers a risky recovery shortcut?
9. Which metadata fields should be standardized for FinOps and ownership?
10. What additional controls are required for secure multi-tenancy?

### Answer guide

1. A namespace scopes object names and administrative controls. Pod traffic requires separate network enforcement.
2. Labels support selectors. Annotations hold additional data and can influence controllers that consume them.
3. The Deployment selector must match its Pod template and is immutable in apps/v1. Changing selected labels can disrupt ownership.
4. A Service can exist while no eligible Pod matches in its namespace or all matching Pods are unready.
5. Deployment labels describe the controller object. The Pod template supplies labels to new Pods. Editing that template triggers a rollout.
6. ResourceQuota controls aggregate consumption. LimitRange can supply defaults and enforce constraints on individual resources at admission.
7. Discovery failures, remaining content or incomplete controller cleanup can block namespace deletion.
8. Removing a finalizer can skip cleanup and leave orphaned resources or external infrastructure.
9. Standardize team, application, instance, environment and cost center. Confirm where reporting tools actually read those labels.
10. Combine least-privilege access, workload security admission, enforced network policies, quotas and storage controls. Choose stronger isolation where the threat model requires it.

### Official references

- [Namespace scope](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/)
- [Labels and selector operators](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/)
- [Annotations](https://kubernetes.io/docs/concepts/overview/working-with-objects/annotations/)
- [Recommended labels](https://kubernetes.io/docs/concepts/overview/working-with-objects/common-labels/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Limit ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [EndpointSlice readiness](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Service selectors](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Network policy enforcement](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Role bindings and additive permissions](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Deployment selectors and updates](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Patch files](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/)
- [CPU defaults at admission](https://kubernetes.io/docs/tasks/administer-cluster/manage-resources/cpu-default-namespace/)
- [kind kubeconfig isolation](https://kind.sigs.k8s.io/docs/user/quick-start/)

## 18. Chapter status and next chapter

**Draft written; labs have not been independently executed or validated.** Mark **Lab Validated** after running acceptance checks and **Complete** after technical review.

---

[← Previous · 011](011-kubernetes-api-and-api-resources.md) · [Chapter index](../README.md) · [Next · Chapter 013 — kubectl Advanced Administration →](013-kubectl-advanced-administration.md)
