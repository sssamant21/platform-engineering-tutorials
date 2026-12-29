# Chapter 011 — Kubernetes API and API Resources

**Track:** Kubernetes Administration · **Part:** 03 — Kubernetes API and Resource Administration · **Level:** Intermediate · **Status:** Draft — lab execution pending

## 1. Objectives and scope

After this chapter, you should be able to:

1. Explain the Kubernetes API server, resource endpoints, API groups, versions, kinds, and objects.
2. Distinguish namespaced from cluster-scoped resources, and built-in APIs from CustomResourceDefinitions (CRDs).
3. Discover supported resources and inspect server-provided schemas without relying on stale YAML examples.
4. Use kubectl discovery, explain, get, raw API requests, and dry-run validation.
5. Interpret common API responses and troubleshoot discovery, authentication, authorization, and schema failures.
6. Safely examine API resource lifecycle, including metadata, resourceVersion, generation, and status.
7. Produce an evidence-based API inventory for an SRE incident or platform change review.

**Lab environment:** Windows PowerShell, Docker Desktop, kind, and kubectl. All write operations target a disposable cluster named `k8s-admin-ch011`.

## 2. How the Kubernetes API works

Suppose an operator can list Deployments but cannot scale one. Both commands reach the same API server, yet each requests a different operation. Work through three questions in order.

| Question | Evidence | What it tells you |
|---|---|---|
| Does the server offer this resource? | Discovery documents and `kubectl api-resources` | Supported endpoints, scope and verbs |
| May this identity perform the operation? | `kubectl auth can-i` | Authorization for a specific verb, resource, subresource and scope |
| Did the workload reach the requested state? | Object status, conditions, events and application tests | Controller progress and workload behavior |

The API server authenticates the caller and evaluates authorization. Ordinary reads skip admission. A write can still fail admission or validation after authorization succeeds. For a Deployment, the API server persists accepted changes in etcd. Controllers watch the API and reconcile asynchronously. An accepted scale request can leave a Pod Pending if no node has enough capacity.

### API paths

| Resource family | Typical path | Examples |
|---|---|---|
| Core API group | `/api/v1` | Pods, Services, ConfigMaps, Namespaces |
| Named API group | `/apis/<group>/<version>` | Deployments under `apps/v1`, Jobs under `batch/v1` |
| API discovery | `/api`, `/apis` | Supported API groups and versions |
| OpenAPI schema | `/openapi/v3` | Server-published schema documents |

**API version is not the same as Kubernetes server version.** A cluster running a particular Kubernetes release can serve several resource API versions.

## 3. API resource identity

### GVK versus GVR

- **Group / Version / Kind (GVK):** identifies the type in YAML or JSON, such as `apps/v1, Deployment`.
- **Group / Version / Resource (GVR):** identifies a REST collection endpoint, such as `apps/v1, deployments`.
- **Object identity:** namespace (for namespaced resources) plus object name, within the resource type.
- **UID:** immutable identity for a specific object instance; a deleted/recreated object with the same name gets a new UID.

Use this abbreviated Deployment for reading only. Lab B supplies the manifest to apply.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch011
spec:
  replicas: 2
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
          image: nginx:stable
          ports:
            - containerPort: 80
```

The REST collection path is:

```text
/apis/apps/v1/namespaces/ch011/deployments
```

For a named object, append `/web`. Its scale subresource is `/apis/apps/v1/namespaces/ch011/deployments/web/scale`. For core Pods, the namespace collection is `/api/v1/namespaces/ch011/pods`. A request to `/api/v1/pods` lists across namespaces. Changing API version alone does not create a different underlying object.

### Scope

**Namespaced:** Pods, Deployments, ConfigMaps, Services, Secrets, Roles.

**Cluster-scoped:** Nodes, Namespaces, PersistentVolumes, ClusterRoles, CustomResourceDefinitions.

A namespace is itself cluster-scoped even though it groups namespaced objects. Use discovery rather than assuming a third-party custom resource's scope.

## 4. Object metadata and concurrency

| Field | Meaning | Operational implication |
|---|---|---|
| `metadata.name` | Name within resource scope | May be reused after deletion |
| `metadata.uid` | Identity of one object instance | Useful for incident correlation |
| `metadata.resourceVersion` | Version string used for optimistic concurrency and watches | Never treat as a numeric timestamp |
| `metadata.generation` | Desired-state generation for resources supporting it | Compare with observedGeneration where provided |
| `metadata.creationTimestamp` | Object creation time | Not an update timestamp |
| `metadata.labels` | Selector-friendly metadata | Affects matching and scheduling |
| `metadata.annotations` | Non-selector metadata | Avoid placing secrets here |
| `metadata.ownerReferences` | Ownership relationships | Affects garbage collection |
| `metadata.finalizers` | Deletion completion gates | Can leave objects terminating |

**spec** is usually desired state, while **status** is observed state. Not every Kubernetes object has both. Controllers often update the status subresource separately.

### API operations

| HTTP method | Typical operation | Safety |
|---|---|---|
| GET | Read object or collection | Read-only |
| POST | Create object | Mutating |
| PUT | Replace object | Mutating; risk of overwriting fields |
| PATCH | Modify selected fields or apply configuration | Mutating; review field ownership |
| DELETE | Delete object | Destructive |

**Concurrency example.** Two clients read the same object. One updates it, then the other sends a replacement with the old resourceVersion. On a 409 Conflict, fetch the latest state and recompute the intended update. Replaying the stale replacement can repeat the conflict.

**Comparing versions.** Preserve the original string for API requests. For resources served by kube-apiserver, compare order only within the same API group and resource type, even across namespaces. For example, two apps Deployments qualify, but a Deployment and a Pod do not. Kubernetes 1.35 added orderability to certification requirements. For extension APIs, verify both versions are positive decimal strings without leading zeros before ordering them. Use arbitrary precision or compare length and then equal-length digits ordinally. Otherwise check only equality. A version difference cannot tell you elapsed time.

**Watch example.** A controller lists a collection, retains the list’s resourceVersion and watches for later changes. If the server returns 410 Gone because history expired, discard stale cached state, relist and resume from the new list version. A watch delivers observations. The controller decides how to respond.

## 5. API discovery and schema validation

Discovery lists the resource types a server offers. OpenAPI describes their fields. The discovery entry for `deployments` can list `update` even when the current caller lacks that permission. Lab A inspects discovery and schema together. Lab C checks the caller separately.

Common pitfalls:
- Assuming `kind: Deployment` belongs to `v1` rather than `apps/v1`.
- Confusing the singular Kind `Pod` with plural REST resource `pods`.
- Using an API version removed from the target cluster.
- Treating a CRD schema as interchangeable with a built-in resource schema.
- Assuming `kubectl explain` documents every possible admission policy or webhook validation.

## 6. Lab prerequisites and safety gate

Use a private folder outside Git, one Windows PowerShell session and a local Docker Desktop engine running Linux containers. Run blocks separately and stop on unexpected errors. Lab E needs an approved GNU-compatible diff executable on PATH or a configured `KUBECTL_EXTERNAL_DIFF`. The PowerShell alias alone is insufficient.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

Confirm the engine is local. The following steps create a fresh directory and isolate kind credentials from the first write.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch011') { throw 'Check existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch011 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch011 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Check kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch011-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch011Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch011Kubectl wait --for=condition=Ready node/k8s-admin-ch011-control-plane --timeout=180s
Invoke-Ch011Kubectl get nodes -o wide
```

Confirm context `kind-k8s-admin-ch011` and one Ready control-plane node. Keep the kubeconfig private. Expected failures and diff use direct calls with the same target so you can inspect exit codes.

## 7. Lab A — Explore the API server

### Step A1 — Confirm version and discovery

```powershell
Invoke-Ch011Kubectl version
Invoke-Ch011Kubectl api-versions
Invoke-Ch011Kubectl get --raw /api
Invoke-Ch011Kubectl get --raw /apis
Invoke-Ch011Kubectl get --raw /api/v1
```

**Expected:** JSON describing supported versions, API groups, and core resources. Output can be long.

### Step A2 — Inspect a named group

```powershell
$apps = Invoke-Ch011Kubectl get --raw /apis/apps/v1 | ConvertFrom-Json
$apps.resources | Where-Object { $_.name -like 'deployments*' } |
    Select-Object name,kind,namespaced,verbs
Invoke-Ch011Kubectl api-resources --api-group=apps -o wide
Invoke-Ch011Kubectl explain deployment.spec.replicas --api-version=apps/v1
```

**Expected:** `deployments`, `replicasets`, and related API resources; replicas schema description.

### Step A3 — Check schema availability

```powershell
$index = Invoke-Ch011Kubectl get --raw /openapi/v3 | ConvertFrom-Json
$index.paths.'apis/apps/v1'.serverRelativeURL
```

Expect a relative URL for the apps/v1 schema, often with a hash query parameter. The first response is an index. If the entry is missing, check the served version and schema access separately.

## 8. Lab B — Create objects declaratively and inspect API identity

### Step B1 — Create a namespace and Deployment

A dry run of a Namespace does not persist it for a subsequent Deployment request. Create the namespace and wait for it to become Active before validating dependent resources.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch011
  labels:
    tutorial: api-resources
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch011-namespace.yaml

Invoke-Ch011Kubectl apply --dry-run=server -f .\ch011-namespace.yaml
Invoke-Ch011Kubectl apply -f .\ch011-namespace.yaml
Invoke-Ch011Kubectl wait '--for=jsonpath={.status.phase}=Active' namespace/ch011 --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch011'] = Invoke-Ch011Kubectl get namespace ch011 -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch011']) { throw 'Missing namespace identity' }

@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch011
spec:
  replicas: 2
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
          image: nginx:stable
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch011-objects.yaml

Invoke-Ch011Kubectl apply --dry-run=server -f .\ch011-objects.yaml
Invoke-Ch011Kubectl apply -f .\ch011-objects.yaml
Invoke-Ch011Kubectl -n ch011 rollout status deployment/web --timeout=180s
```

**Expected:** namespace and Deployment created; two Ready replicas. The server-side dry run validates admission and schema but does not guarantee a later live operation will succeed under changing conditions.

### Step B2 — Inspect metadata, desired state, and observed state

```powershell
$baseline = Invoke-Ch011Kubectl -n ch011 get deployment web -o json | ConvertFrom-Json
Invoke-Ch011Kubectl -n ch011 get deployment web -o yaml
Invoke-Ch011Kubectl -n ch011 get deployment web -o jsonpath='{.metadata.uid}'
Invoke-Ch011Kubectl -n ch011 get deployment web -o jsonpath='{.metadata.resourceVersion}'
Invoke-Ch011Kubectl -n ch011 get deployment web -o jsonpath='{.metadata.generation}'
Invoke-Ch011Kubectl -n ch011 get deployment web -o jsonpath='{.status.observedGeneration}'
```

**Expected:** UID, resourceVersion, generation, and observedGeneration. The controller should eventually observe the current generation; allow time for reconciliation.

### Step B3 — Read the REST endpoint directly

```powershell
$rawWeb = Invoke-Ch011Kubectl get --raw /apis/apps/v1/namespaces/ch011/deployments/web | ConvertFrom-Json
if (!$rawWeb.metadata.uid -or $rawWeb.metadata.uid -ne $baseline.metadata.uid) { throw 'Check object identity' }
Invoke-Ch011Kubectl get --raw /apis/apps/v1/namespaces/ch011/deployments/web/scale
Invoke-Ch011Kubectl get --raw /api/v1/namespaces/ch011/pods
```

The named Deployment must have the same UID through both clients. Compare the Scale response with the full Deployment. The Pod collection contains an `items` array. These raw requests still use the lab credentials and authorization checks.

## 9. Lab C — Distinguish scope and authorization

### Step C1 — Inspect namespaced resources

```powershell
Invoke-Ch011Kubectl api-resources --namespaced=true -o wide
Invoke-Ch011Kubectl -n ch011 get pods
Invoke-Ch011Kubectl -n ch011 get deployments.apps
```

### Step C2 — Inspect cluster-scoped resources

```powershell
Invoke-Ch011Kubectl api-resources --namespaced=false -o wide
Invoke-Ch011Kubectl get nodes
Invoke-Ch011Kubectl get namespaces
```

### Step C3 — Check permissions

```powershell
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 auth can-i list pods -n ch011
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 auth can-i list nodes
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 auth can-i get deployments.apps/web -n ch011
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 auth can-i get deployments.apps/web --subresource=scale -n ch011
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 auth can-i update deployments.apps/web --subresource=scale -n ch011
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 auth whoami
```

The kind administrator normally receives `yes` for the `can-i` checks. The `whoami` command reports identity details instead of a yes or no decision. A negative authorization result can return a nonzero exit code. Distinguish an explicit no from a connection failure. If SelfSubjectReview is unavailable, record the identity check as unverified. Do not infer production permissions from a local admin.

**Interpretation.** Listing all Nodes requires `list`. Fetching a specific Deployment requires `get`. Its scale subresource has separate rules. In kubectl 1.37, the Lab E command with `--current-replicas` reads and updates the scale subresource. Scaling without preconditions can use `patch` instead. Check the verbs for the actual client and workflow. A positive authorization check for one verb cannot guarantee that every request made by a multi-step command will succeed.

## 10. Lab D — Validation failures and safe API troubleshooting

### Step D1 — Intentionally use an invalid API version

```powershell
@'
apiVersion: apps/v99
kind: Deployment
metadata:
  name: invalid
  namespace: ch011
spec:
  replicas: 1
  selector:
    matchLabels:
      app: invalid
  template:
    metadata:
      labels:
        app: invalid
    spec:
      containers:
        - name: nginx
          image: nginx:stable
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\invalid-api-version.yaml

& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 apply --dry-run=server -f .\invalid-api-version.yaml
if ($LASTEXITCODE -eq 0) { throw 'Expected rejection. Inspect the target and input.' }
```

Expect a missing mapping for `Deployment` in `apps/v99`. kubectl can fail during discovery before sending a write to the API server. A timeout or permission error does not demonstrate this failure.

### Step D2 — Intentionally use an invalid schema field

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: invalid-field
  namespace: ch011
spec:
  replicas: 1
  totallyNotAValidField: true
  selector:
    matchLabels:
      app: invalid-field
  template:
    metadata:
      labels:
        app: invalid-field
    spec:
      containers:
        - name: nginx
          image: nginx:stable
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\invalid-field.yaml

& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 apply --dry-run=server --validate=strict -f .\invalid-field.yaml
if ($LASTEXITCODE -eq 0) { throw 'Expected rejection. Inspect the target and input.' }
```

Look for `spec.totallyNotAValidField` in the strict validation error. The YAML parses, and `apps/v1` is served. The failure concerns a field in a known type. Record whether the client or server reported it.

### Step D3 — Query a nonexistent resource

```powershell
& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 -n ch011 get deployment does-not-exist
if ($LASTEXITCODE -eq 0) { throw 'Expected rejection. Inspect the target and input.' }
```

Expect a server response identifying the missing Deployment by name. Verify that the dry runs left only the original web Deployment.

```powershell
Invoke-Ch011Kubectl -n ch011 get deployments.apps -o name
```

Record the three failure categories separately. A nonzero exit alone does not establish any of them.

## 11. Lab E — Inspect reconciliation and version changes

### Step E1 — Scale the Deployment

```powershell
Invoke-Ch011Kubectl -n ch011 scale deployment/web --current-replicas=2 --replicas=3
Invoke-Ch011Kubectl -n ch011 rollout status deployment/web --timeout=180s
$scaled = Invoke-Ch011Kubectl -n ch011 get deployment web -o json | ConvertFrom-Json
if (!$baseline.metadata.uid -or $scaled.metadata.uid -ne $baseline.metadata.uid -or
    !$baseline.metadata.resourceVersion -or !$scaled.metadata.resourceVersion -or
    $scaled.metadata.resourceVersion -ceq $baseline.metadata.resourceVersion -or
    $scaled.metadata.generation -le $baseline.metadata.generation -or
    $scaled.status.observedGeneration -ne $scaled.metadata.generation -or
    $scaled.spec.replicas -ne 3 -or $scaled.status.readyReplicas -ne 3) {
    throw 'Check Deployment identity, controller progress and replica counts'
}
$baseline,$scaled | ForEach-Object {
    [pscustomobject]@{
        UID = $_.metadata.uid
        ResourceVersion = $_.metadata.resourceVersion
        Generation = $_.metadata.generation
        Observed = $_.status.observedGeneration
        Desired = $_.spec.replicas
        Ready = $_.status.readyReplicas
    }
} | Format-Table
```

The precondition checks the current desired count. If it fails, inspect competing writers. Expect the same UID, a changed resourceVersion, a higher generation and three ready replicas. When observedGeneration catches up, the controller has processed the generation. That alone cannot establish readiness. Scaling does not change the Pod template or create a new rollout revision.

### Step E2 — Inspect and restore declarative drift

The saved manifest still asks for two replicas. Review the proposed change before restoring it.

```powershell
# Scope native exit handling to this diff. Exit 1 means a proposed change.
$diffCode = & {
    $PSNativeCommandUseErrorActionPreference = $false
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch011 diff -f .\ch011-objects.yaml | Out-Host
    $LASTEXITCODE
}
if ($diffCode -eq 0) { throw 'No drift detected. Check the live and saved counts.' }
if ($diffCode -ne 1) { throw 'Diff failed. Inspect the executable and API errors.' }
```

A return code of 1 means differences were found. Confirm that the proposed change restores three replicas to two. Stop for unexpected edits. On a real autoscaled Deployment, coordinate replica ownership with the autoscaler before applying any fixed count.

```powershell
Invoke-Ch011Kubectl apply -f .\ch011-objects.yaml
Invoke-Ch011Kubectl -n ch011 rollout status deployment/web --timeout=180s
$restored = Invoke-Ch011Kubectl -n ch011 get deployment web -o json | ConvertFrom-Json
if (!$baseline.metadata.uid -or $restored.metadata.uid -ne $baseline.metadata.uid -or
    $restored.metadata.generation -le $scaled.metadata.generation -or
    $restored.status.observedGeneration -ne $restored.metadata.generation -or
    $restored.spec.replicas -ne 2 -or $restored.status.updatedReplicas -ne 2 -or
    $restored.status.readyReplicas -ne 2 -or $restored.status.availableReplicas -ne 2) {
    throw 'Check identity and readiness before accepting recovery'
}
```

Compare the current and observed generations on this same Deployment. A count alone can describe an earlier reconciliation. Updated and available counts still need a separate HTTP check for application behavior.

### Step E3 — Capture an API inventory

Export a concise list of the preferred resources advertised by this server. Save all served group versions separately. Protect these files because installed extensions can reveal platform details.

```powershell
Invoke-Ch011Kubectl api-resources -o wide | Set-Content -Encoding utf8 -ErrorAction Stop .\api-resources.txt
Invoke-Ch011Kubectl api-versions | Set-Content -Encoding utf8 -ErrorAction Stop .\api-versions.txt
Get-Date -Format o
Invoke-Ch011Kubectl version
```

Record the timestamp, server version, scope, verbs, error category and observed replica counts with the inventory. Treat partial discovery failures as incomplete evidence. These files show API availability. Audit records and client manifests are needed to determine which versions are actually used.

## 12. CRDs, API aggregation, and API evolution

### Built-in APIs

Kubernetes ships built-in resources such as Pods, Deployments, and Services. The API server handles their schema and storage according to the Kubernetes release.

### CustomResourceDefinitions

A CRD extends the Kubernetes API with new resource kinds. Once installed, custom resources can be discovered with `kubectl api-resources` and described with `kubectl explain` when schemas are available. A CRD alone does not guarantee a controller is reconciling its resources.

### Aggregated APIs

API aggregation allows additional API servers to serve registered API groups. The metrics API used by `kubectl top` is a familiar example when metrics-server is installed.

### Deprecation and removal

Before upgrading a cluster, inventory APIs actually in use, inspect release-specific deprecation notices, and migrate manifests/controllers to supported API versions. A deprecated API may continue to work temporarily; a removed API will fail discovery or requests after an upgrade.

## 13. Troubleshooting decision matrix

| Symptom | Meaning | Investigation |
|---|---|---|
| `the server doesn't have a resource type` | Unknown GVR or discovery issue | `api-resources`, API groups, CRD presence |
| `no matches for kind` | GVK not recognized | `apiVersion`, Kind, CRD installation |
| `Unauthorized` / 401 | Authentication failed | Credential/exec plugin/session |
| `Forbidden` / 403 | Authorization or policy rejection | RBAC, `auth can-i`, admission distinctions |
| `NotFound` / 404 | Resource or object missing | Namespace, name, GVR |
| `Conflict` / 409 | Already exists, stale write or field conflict | resourceVersion, field managers, retry safely |
| `Unprocessable Entity` / 422 | Schema or semantic validation failure | Object spec, API version |
| Timeout / connection refused | API endpoint unreachable | Context, DNS, network, API server health |
| Discovery failure | API group unavailable or stale cache | `api-resources`, aggregated APIs, APIService health |

### SRE triage commands

```powershell
Invoke-Ch011Kubectl config current-context
Invoke-Ch011Kubectl cluster-info
Invoke-Ch011Kubectl api-resources
Invoke-Ch011Kubectl get apiservices
Invoke-Ch011Kubectl get crds
Invoke-Ch011Kubectl get events -A --sort-by=.metadata.creationTimestamp
```

**Do not paste raw kubeconfig or bearer tokens into incident records.** Capture timestamps, HTTP status, group/version/resource, namespace, request intent, and sanitized response.

## 14. Production administration guardrails

- Use explicit `--context` and `--namespace` for changes.
- Prefer declarative manifests with schema validation and Git review.
- Use least-privilege identities; audit mutating requests.
- Avoid blind `kubectl replace --force` or finalizer removal.
- Pass `resourceVersion` back unchanged for concurrency checks. Follow section 4 for ordering.
- Plan for API removals and CRD conversion webhook dependencies during upgrades.
- Confirm controllers are healthy before assuming a successful API write achieved the desired runtime state.
- Never store credentials in object annotations or committed kubeconfig files.

## 15. Cleanup

Save reviewed evidence before deletion. Check the Docker context, single node name and lab namespace label.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch011)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch011-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch011Kubectl get nodes
Invoke-Ch011Kubectl get namespace ch011 --show-labels
```

Only proceed if the namespace has `tutorial=api-resources` and the entire cluster belongs to this exercise. Deletion removes all workloads on it.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch011-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch011')) {
    $currentId = Invoke-Ch011Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch011Kubectl delete namespace ch011 --timeout=120s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch011-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch011 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch011') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the manifests and sanitized inventory for comparison. If the private kubeconfig remains, confirm its path within this lab directory and remove only that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Acceptance checklist

- [ ] Created and verified disposable kind cluster.
- [ ] Discovered core and named API groups.
- [ ] Distinguished GVK, GVR, Kind, and resource scope.
- [ ] Used `kubectl explain` and server API discovery.
- [ ] Created namespaced and cluster-scoped resources appropriately.
- [ ] Inspected metadata UID, resourceVersion, generation, and status.
- [ ] Queried REST endpoints with `kubectl get --raw`.
- [ ] Reproduced invalid API version and strict schema failures.
- [ ] Checked authorization using `kubectl auth can-i`.
- [ ] Compared UID, generation and replica counts across scaling and recovery.
- [ ] Saved the discovery inventory and noted any missing evidence.
- [ ] Documented production API troubleshooting and upgrade risks.
- [ ] Cleaned up disposable resources.

## 17. Knowledge check

1. What is the difference between GVK and GVR?
2. Why is `apiVersion: apps/v1` used for Deployments?
3. Why does `kubectl api-resources` matter during a Kubernetes upgrade?
4. What is the difference between `metadata.uid` and `metadata.resourceVersion`?
5. How do generation and observedGeneration help during troubleshooting?
6. Why does a successful API write not guarantee a healthy workload?
7. How would you distinguish 401, 403, 404, 409, and 422 responses?
8. Why does installing a CRD not necessarily create a functioning operator?

### Answer guide

1. GVK identifies the representation in a manifest. GVR identifies the resource used to construct a REST endpoint.
2. Deployments are served by the apps group at version v1. The core v1 group does not serve them.
3. Discovery shows what the target serves. Compare that with the versions real clients request before upgrading.
4. A UID identifies one lifetime. The resourceVersion can change many times within it.
5. A gap can indicate that the controller has yet to process a change. Once the values match, check conditions and ready replicas separately.
6. The API accepts desired state before scheduling, image pulls and readiness checks finish.
7. Start with authentication for 401, authorization or policy for 403, the requested path and object for 404, competing writes or duplicate creation for 409, and field constraints for 422. Read the response details before retrying.
8. A CRD registers a resource and defines its schema. An operator also needs a functioning controller with access to watch and reconcile those objects.

### Official references

- [Discovery and OpenAPI](https://kubernetes.io/docs/concepts/overview/kubernetes-api/)
- [API operations and concurrency](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Authorization verbs](https://kubernetes.io/docs/reference/access-authn-authz/authorization/)
- [Admission and namespace lifecycle](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
- [Diff exit codes](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [Apply validation](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_apply/)
- [Custom resources](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/)
- [Aggregation layer](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/apiserver-aggregation/)
- [Deployment lifecycle](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [API deprecation guide](https://kubernetes.io/docs/reference/using-api/deprecation-guide/)
- [Resource discovery options](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_api-resources/)
- [Scaling preconditions](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_scale/)
- [kind kubeconfig isolation](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Authorization checks and subresources](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)

## 18. Chapter status and next chapter

**Draft written; labs have not been independently executed or validated.** Mark **Lab Validated** after completing acceptance tests and **Complete** after technical review.

---

[← Previous · 010](010-cluster-installation-and-verification-project.md) · [Chapter index](../README.md) · [Next · Chapter 012 — Namespaces, Labels and Annotations →](012-namespaces-labels-and-annotations.md)
