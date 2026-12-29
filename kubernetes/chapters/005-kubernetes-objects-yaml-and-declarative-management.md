# Chapter 005 — Kubernetes Objects, YAML and Declarative Management

**Track:** Kubernetes Administration · **Part:** 01 — Kubernetes Fundamentals · **Level:** Beginner–Intermediate · **Status:** Draft — hands-on lab not independently executed

## 1. Learning objectives

After completing this chapter, you should be able to:
1. Identify Kubernetes object identity, metadata, desired state, observed status, and API versions.
2. Read and write valid multi-document Kubernetes YAML.
3. Distinguish imperative commands from declarative configuration.
4. Apply, inspect, diff, update, and safely delete namespaced resources.
5. Explain reconciliation, labels/selectors, annotations, owner references, finalizers, and field ownership.
6. Use client-side validation, server-side dry runs, and server-side apply responsibly.
7. Diagnose common YAML, API validation, and resource ownership problems.

## 2. Kubernetes API object model

A Kubernetes object is a durable API resource representing desired state or an observed cluster concept. Use this Deployment as a reading example. Lab A supplies the complete files. Applying both examples would target the same Deployment.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch005
  labels:
    app: web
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

| Field | Meaning | Operational note |
|---|---|---|
| `apiVersion` | API group and version | E.g. `v1`, `apps/v1`, `batch/v1` |
| `kind` | Resource type | Deployment, Service, ConfigMap, Pod |
| `metadata.name` | Name within resource scope | Namespaced resources use namespace + name |
| `metadata.namespace` | Target namespace | Omit for cluster-scoped resources |
| `metadata.labels` | Selectable key/value metadata | Used by selectors and policy |
| `metadata.annotations` | Non-identifying metadata | Useful for tooling and descriptions |
| `spec` | Desired configuration | Controllers reconcile toward this |
| `status` | Reported observed state | Usually set by controllers/kubelet, not Git |

Some resource types do not have `spec` or `status`. Do not assume every object has identical schema.

### 2.1 Identity, scope, and discovery

An object is identified by its API group, resource type, namespace when applicable, and name. A Service and a Deployment can both be called `web` in `ch005`. Different API versions can represent the same object. Deleting and recreating a Deployment under the same name gives it a new UID.

A Namespace is cluster-scoped. A Deployment belongs to one namespace. Lab A uses API discovery to inspect the resources served by this cluster, including any installed custom resource definitions (CRDs).

### 2.2 Desired state versus observed state

- `spec.replicas: 3` is a desired replica count.
- `status.readyReplicas: 2` indicates observed readiness at a point in time.
- The Deployment and ReplicaSet controllers work to reconcile discrepancies.
- A healthy API request does not imply the application is ready; inspect status, events, and endpoints.

### 2.3 Labels, annotations, selectors

Labels support grouping and selecting resources. A Deployment selector must match its Pod template labels. A Service with a selector can be accepted even when it matches zero Pods. It selects Pods in its own namespace, regardless of which controller created them. Annotations hold auxiliary metadata and are not intended for selecting Pods.

**Important:** An `apps/v1` Deployment’s `spec.selector` is immutable after creation; changing it is not a routine rolling update. Plan label contracts carefully.

### 2.4 Owner references and finalizers

Owner references help Kubernetes garbage collection manage dependent objects. When a delete request meets a finalizer, the API sets `metadata.deletionTimestamp`. The object remains until the responsible controllers finish cleanup and remove their finalizers. A resource stuck in `Terminating` can indicate a failed cleanup controller; removing finalizers manually can orphan infrastructure or data. Never strip production finalizers as a first troubleshooting step.

## 3. YAML fundamentals

YAML uses indentation to express nesting. In this fragment, `labels` is a mapping, `containers` is a sequence and `replicas` is an integer scalar. The fragment omits required fields and is for reading only.

```yaml
metadata:
  labels:
    app: web
    tier: frontend
spec:
  replicas: 2
  template:
    spec:
      containers:
        - name: nginx
          image: nginx:stable
```

- Use spaces, not tabs, for indentation.
- Use `-` to introduce sequence items.
- Quote ambiguous scalar strings (for example, values that might be interpreted as booleans or numbers).
- Use `---` to separate multiple resources in one file.
- Store secrets in an approved secret-management system; Kubernetes Secret YAML using base64 is **not encryption**.
- Keep environment-specific names and values explicit and reviewed.

### What each validation step proves

| Check | What you learn | What remains unknown |
|---|---|---|
| YAML parsing | The document can be decoded. | A quoted string can be legal YAML and still violate the API schema. |
| Client dry run | kubectl can prepare the request. It may contact the cluster for discovery or schema information. | Admission decisions and live workload behavior. |
| Server dry run | The API processes an authorized request through applicable validation and admission without saving the result. Incompatible webhooks can block it. | Whether controllers will schedule Pods and the application will serve requests. |
| Apply and observe | The API stores accepted changes. Inspect rollout, conditions and endpoints next. | End-to-end availability still needs a client test. |

A multi-document file results in separate requests. If one fails, earlier writes can remain. A server dry run of a Namespace cannot create the namespace needed by the next request. Lab A handles that dependency explicitly.

## 4. Imperative versus declarative workflows

| Workflow | Example | Best use |
|---|---|---|
| Imperative | `kubectl create namespace ch005` | Quick disposable labs, one-off tasks |
| Declarative | `kubectl apply -f file.yaml` | Repeatable desired state |
| Preview | `kubectl diff -f file.yaml` | Review changes before apply |
| Server-side apply | `kubectl apply --server-side -f file.yaml` | Explicit field ownership / collaborative controllers |
| GitOps | Reconciler applies approved Git state | Auditable continuous delivery |

### Field management and apply conflicts

Client-side apply traditionally uses the `kubectl.kubernetes.io/last-applied-configuration` annotation for change calculations. Server-side apply tracks field managers in `metadata.managedFields`. Two managers can share ownership when they apply the same value. Changing a field owned by another manager can produce a conflict. For example, a release pipeline that insists on two replicas can compete with a horizontal autoscaler. Agree on a single writer for the count. A field manager is a client-supplied identifier, not a user identity or permission boundary.

**Do not automatically use `--force-conflicts` in production.** Determine which controller or team should own the field, and coordinate changes rather than overriding ownership blindly.

## 5. Prerequisites and safety

This lab targets **Windows PowerShell**, Docker Desktop, `kind`, and `kubectl`. Use a disposable local cluster with enough available CPU/memory. Commands intentionally create, modify, and delete resources; do not run them against production.

Use Docker Desktop in Linux container mode. Confirm the active Docker context targets a disposable local engine. Keep the same PowerShell session throughout and stop after unexpected errors. The lab uses a mutable NGINX tag for convenience. For Lab B, kubectl needs an external diff executable. The PowerShell alias `diff` alone cannot satisfy that dependency. Use a trusted GNU-compatible `diff.exe` on PATH or a reviewed `KUBECTL_EXTERNAL_DIFF` configuration.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

Check for collisions and create a fresh working directory. Keep the dedicated kubeconfig private.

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
$labEngine = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine) { throw 'Check the Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch005') { throw 'Check existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch005 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
```

## 6. Lab A — Create a cluster and declarative resources

### Step A1 — Create and verify the lab cluster

```powershell
kind create cluster --name k8s-admin-ch005 --kubeconfig $labConfig --wait 120s
if ($LASTEXITCODE -ne 0) { throw 'Inspect cluster creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch005-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch005Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch005 @args
    if ($LASTEXITCODE -ne 0) { throw 'Check kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch005Kubectl wait --for=condition=Ready node/k8s-admin-ch005-control-plane --timeout=120s
Invoke-Ch005Kubectl get nodes
```

Verify context `kind-k8s-admin-ch005` and one Ready node. Use the helper below for normal requests. Commands that expect nonzero exit codes explicitly pass the same configuration and context.

```powershell
Invoke-Ch005Kubectl api-resources --namespaced=true
Invoke-Ch005Kubectl api-resources --namespaced=false
Invoke-Ch005Kubectl explain deployment.spec.template.spec.containers
Invoke-Ch005Kubectl explain deployment.spec.replicas
```

Find Deployments in the first list and Namespaces in the second. Record the type of `replicas` for Lab D.

### Step A2 — Write the multi-document YAML

Write two files. The first declares the Namespace. The second groups the three namespaced resources.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch005
  labels:
    purpose: training
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch005-namespace.yaml

@'
apiVersion: v1
kind: ConfigMap
metadata:
  name: web-settings
  namespace: ch005
  labels:
    app: web
data:
  MESSAGE: "hello-kubernetes"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch005
  labels:
    app: web
  annotations:
    training.example.com/owner: "platform-team"
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
        tier: frontend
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
          env:
            - name: MESSAGE
              valueFrom:
                configMapKeyRef:
                  name: web-settings
                  key: MESSAGE
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              cpu: 250m
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch005
  labels:
    app: web
spec:
  selector:
    app: web
  ports:
    - name: http
      port: 80
      targetPort: http
  type: ClusterIP
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch005-resources.yaml
```

**Why these objects?** The Namespace groups lab objects but provides no network isolation by itself; ConfigMap provides a value; Deployment manages replicated Pods; Service provides a stable in-cluster endpoint. The NGINX image does not automatically render the `MESSAGE` environment variable, so do not expect it on the HTTP page.

### Step A3 — Validate and apply

```powershell
Invoke-Ch005Kubectl apply --dry-run=server -f .\ch005-namespace.yaml
Invoke-Ch005Kubectl apply -f .\ch005-namespace.yaml
Invoke-Ch005Kubectl wait '--for=jsonpath={.status.phase}=Active' namespace/ch005 --timeout=60s
Invoke-Ch005Kubectl apply --dry-run=client -f .\ch005-resources.yaml
Invoke-Ch005Kubectl apply --dry-run=server -f .\ch005-resources.yaml
Invoke-Ch005Kubectl apply -f .\ch005-resources.yaml
Invoke-Ch005Kubectl -n ch005 rollout status deployment/web --timeout=180s
Invoke-Ch005Kubectl -n ch005 get 'deployment,replicaset,pods,service,configmap'
```

**Expected:** namespace and resources created, Deployment `2/2` ready, Service and ConfigMap visible. Exact Pod names differ between runs.

### Step A4 — Inspect labels, selectors and status

```powershell
Invoke-Ch005Kubectl -n ch005 get pods --show-labels
Invoke-Ch005Kubectl -n ch005 get pods -l app=web
Invoke-Ch005Kubectl -n ch005 get deployment web -o jsonpath='{.spec.replicas}'
Invoke-Ch005Kubectl -n ch005 get deployment web -o jsonpath='{.status.readyReplicas}'
Invoke-Ch005Kubectl -n ch005 describe service web
Invoke-Ch005Kubectl -n ch005 get endpointslices -l kubernetes.io/service-name=web -o yaml
```

**Expected:** two Pods with `app=web`, desired and ready replica counts of 2, and EndpointSlices associated with the Service. Look for two addresses with `conditions.ready: true` across the slices. This checks routing eligibility. It does not test traffic through the Service.

### Step A5 — Verify ConfigMap injection

```powershell
$pod = Invoke-Ch005Kubectl -n ch005 get pods -l app=web -o jsonpath='{.items[0].metadata.name}'
Invoke-Ch005Kubectl -n ch005 exec $pod '--' printenv MESSAGE
```

**Expected:** `hello-kubernetes`. Environment variables sourced from a ConfigMap are resolved when the container starts; updating the ConfigMap alone does **not** dynamically change those existing process environment variables.

## 7. Lab B — Declarative update, diff, reconciliation

### Step B1 — Inspect and modify desired state

Preview the current Deployment:

```powershell
Invoke-Ch005Kubectl -n ch005 get deployment web -o yaml
```

Keep the original two-replica file unchanged for rollback. Generate a separate three-replica version. This targeted text replacement is specific to the supplied file. Use a manifest-aware tool for general automation.

```powershell
$source = Get-Content -Raw .\ch005-resources.yaml -ErrorAction Stop
if ([regex]::Matches($source, 'replicas: 2').Count -ne 1) { throw 'Check the baseline' }
$source.Replace('replicas: 2','replicas: 3') | Set-Content -ErrorAction Stop -Encoding ascii .\ch005-scaled.yaml
Invoke-Ch005Kubectl apply --dry-run=server -f .\ch005-scaled.yaml
```

Preview the change. kubectl diff returns 0 for no difference, 1 for differences and a value greater than 1 for an error. The helper expects a difference for both the scale and rollback steps. If PowerShell uses `$PSNativeCommandUseErrorActionPreference` with terminating errors, a normal diff exit of 1 can interrupt the exercise. The helper handles native exit codes in its own scope. Inspect the output even when the code is 1.

```powershell
function Show-Ch005Change($file) {
    $PSNativeCommandUseErrorActionPreference = $false
    if (!$env:KUBECTL_EXTERNAL_DIFF -and !(Get-Command diff.exe -CommandType Application -ErrorAction SilentlyContinue)) {
        throw 'Configure a trusted diff executable before continuing'
    }
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch005 diff -f $file
    $code = $LASTEXITCODE
    if ($code -eq 0) { throw 'No change detected. Check the live and desired counts.' }
    if ($code -ne 1) { throw 'Diff failed. Check the executable, permissions and API output.' }
}
Show-Ch005Change .\ch005-scaled.yaml
```

Continue only if the intended change is from two to three replicas. Check any accompanying last-applied annotation changes.

```powershell
Invoke-Ch005Kubectl apply -f .\ch005-scaled.yaml
Invoke-Ch005Kubectl -n ch005 rollout status deployment/web --timeout=180s
Invoke-Ch005Kubectl -n ch005 get deployment web
```

Expect **3/3** ready. Scaling changes the desired count without changing the Pod template, so it does not create a new Deployment revision.

### Step B2 — Demonstrate reconciliation

Delete one disposable replica. Compare UIDs before and after so you can recognize a replacement even if it starts quickly.

```powershell
$before = (Invoke-Ch005Kubectl -n ch005 get pods -l app=web -o json | ConvertFrom-Json).items
$stable = @($before | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($before.Count -ne 3 -or $stable.Count -ne 3) { throw 'Wait for 3 Ready Pods with no deletion in progress, then repeat the baseline.' }
$pod = $before[0].metadata.name
Invoke-Ch005Kubectl -n ch005 delete pod $pod --timeout=90s
$recovered = $false
for ($i = 0; $i -lt 36; $i++) {
    $after = (Invoke-Ch005Kubectl --request-timeout=10s -n ch005 get pods -l app=web -o json | ConvertFrom-Json).items
    $new = @($after | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
    $ready = @($after | Where-Object { !$_.metadata.deletionTimestamp -and
            @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1 })
    if ($before[0].metadata.uid -notin $after.metadata.uid -and $after.Count -eq 3 -and $new.Count -eq 1 -and $ready.Count -eq 3) {
        $recovered = $true
        break
    }
    Start-Sleep -Seconds 5
}
if (!$recovered) { throw 'Inspect events, Pod readiness and rollout activity' }
$new[0].metadata | Select-Object name,uid
```

Two original UIDs remain and one is new. The ReplicaSet replaced a Pod because its target stayed at three. Deleting a Pod does not change the desired count.

### Step B3 — Inspect owner references and managed fields

```powershell
Invoke-Ch005Kubectl -n ch005 get replicasets
Invoke-Ch005Kubectl -n ch005 get pods -l app=web -o 'custom-columns=NAME:.metadata.name,OWNER:.metadata.ownerReferences[0].name,NODE:.spec.nodeName'
Invoke-Ch005Kubectl -n ch005 get deployment web -o yaml --show-managed-fields
```

**Expected:** Pods are owned by a ReplicaSet and managed fields identify API field managers. Exact managers and field sets vary by version and apply mode.

## 8. Lab C — Server-side apply in an isolated resource

To avoid conflicting with the client-side-managed Deployment, create a separate ConfigMap managed through server-side apply.

```powershell
@'
apiVersion: v1
kind: ConfigMap
metadata:
  name: server-side-demo
  namespace: ch005
data:
  mode: "declarative"
  owner: "platform-team"
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch005-server-side.yaml

Invoke-Ch005Kubectl apply --server-side --field-manager=chapter005-lab -f .\ch005-server-side.yaml
Invoke-Ch005Kubectl -n ch005 get configmap server-side-demo -o yaml --show-managed-fields
```

**Expected:** ConfigMap created; `chapter005-lab` appears among the managed-field managers with operation `Apply`.

Repeat the same apply:

```powershell
Invoke-Ch005Kubectl apply --server-side --field-manager=chapter005-lab -f .\ch005-server-side.yaml
```

**Expected:** no unintended change. Declarative apply is designed to be repeatable, though external controllers and defaulting can affect observed state.

### Compare two field managers without overwriting data

Create a second proposal for the same ConfigMap. Submit it only as a server dry run with a different manager.

```powershell
$demo = Get-Content -Raw .\ch005-server-side.yaml -ErrorAction Stop
$demo.Replace('mode: "declarative"','mode: "alternative"') | Set-Content -ErrorAction Stop -Encoding ascii .\ch005-conflict.yaml
& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch005 apply --server-side --dry-run=server --field-manager=chapter005-review -f .\ch005-conflict.yaml
if ($LASTEXITCODE -eq 0) { throw 'Expected a field ownership conflict' }
```

Look for a conflict naming `chapter005-lab` and `data.mode`. An authorization or connection failure is inconclusive. Verify that the original value is still `declarative` before continuing.

```powershell
$mode = Invoke-Ch005Kubectl -n ch005 get configmap server-side-demo -o jsonpath='{.data.mode}'
if ($mode -cne 'declarative') { throw 'Unexpected persisted value after the dry run' }
$mode
```

## 9. Lab D — Distinguish valid YAML from an invalid API object

The next file is syntactically valid YAML. Predict which field violates the Deployment schema. Use dry runs only.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: invalid-demo
  namespace: ch005
spec:
  replicas: "three"
  selector:
    matchLabels:
      app: invalid-demo
  template:
    metadata:
      labels:
        app: invalid-demo
    spec:
      containers:
        - name: nginx
          image: nginx:stable
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch005-invalid.yaml

& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch005 apply --dry-run=server -f .\ch005-invalid.yaml
if ($LASTEXITCODE -eq 0) { throw 'Expected the string replica count to be rejected' }
```

**Expected:** validation or decoding error because `spec.replicas` requires an integer, not `"three"`. The exact error text varies by Kubernetes version. Confirm the error identifies the replica field or its type. A connection, discovery or permission error leaves this test inconclusive.

Fix the file and validate again:

```powershell
(Get-Content .\ch005-invalid.yaml -Raw) -replace 'replicas: "three"', 'replicas: 1' | Set-Content -ErrorAction Stop -Encoding ascii .\ch005-invalid.yaml
Invoke-Ch005Kubectl apply --dry-run=server -f .\ch005-invalid.yaml
```

**Expected:** server-side dry-run succeeds. Neither dry run persists the Deployment. Confirm with `Invoke-Ch005Kubectl -n ch005 get deployment invalid-demo --ignore-not-found -o name`. Expect no name.

## 10. Troubleshooting and production runbook

| Symptom | Evidence | Safe next step |
|---|---|---|
| `no matches for kind` | API version / CRD availability | `kubectl api-resources`, check CRD installation |
| Unknown field or invalid type | Server-side validation output | `kubectl explain`, correct schema |
| Deployment has zero Ready Pods | Events, Pod describe, container logs | Diagnose scheduling, pulls, probes, limits |
| Service has no endpoints | Service selector, Pod labels/readiness | Correct selector/labels and verify readiness |
| Apply conflict | Managed fields and error details | Resolve field ownership with responsible controller |
| Changes overwritten by GitOps | Reconciler status and source revision | Change Git source of truth, not only live object |
| Resource stuck Terminating | Finalizers and controller logs | Diagnose cleanup controller; avoid blindly removing finalizers |
| ConfigMap update not reflected | Pod env/volume consumption method | For environment variables, replace the Pods through a controlled rollout. Mounted updates propagate eventually except for subPath mounts |

### Production-safe change sequence

1. Verify cluster, context, namespace, and intended target.
2. Review source-controlled manifest and ownership.
3. Run schema checks and `kubectl diff` against the intended environment.
4. Obtain approvals for risky changes and ensure rollback artifacts exist.
5. Apply through the designated controller/GitOps process.
6. Validate rollout, readiness, endpoints, and application SLIs.
7. Record changes and rollback if acceptance criteria fail.

**Important:** `kubectl apply` and `kubectl delete` can cause real outages if run against the wrong cluster. `kubectl delete -f` only deletes objects defined in the file, but deleting a Namespace cascades to its namespaced resources.

## 11. Cleanup and rollback

### Restore the original replica count

Use the saved two-replica file. Deployment rollout history tracks Pod template changes, so `rollout undo` cannot reliably reverse a scale operation. For GitOps, restore the intended configuration in the source repository and let its reconciler apply it.

```powershell
Show-Ch005Change .\ch005-resources.yaml
```

Verify that the change restores three replicas to two, then run the following block.

```powershell
Invoke-Ch005Kubectl apply -f .\ch005-resources.yaml
Invoke-Ch005Kubectl -n ch005 rollout status deployment/web --timeout=180s
Invoke-Ch005Kubectl -n ch005 get deployment web
Invoke-Ch005Kubectl -n ch005 get pods -l app=web
```

Expect 2/2 ready. A third Pod may briefly show Terminating. If the count changes again, inspect field managers and active reconcilers before retrying.

### Remove the disposable resources

Verify the original Docker context and node name. Check the namespace label and contents before deleting anything. Deleting the cluster also removes everything outside the lab namespace on that cluster.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine -or $current -ne $labEngine) { throw 'Check the Docker context' }
Invoke-Ch005Kubectl get nodes
Invoke-Ch005Kubectl get namespace ch005 --show-labels
Invoke-Ch005Kubectl -n ch005 get 'deployment,replicaset,pods,service,configmap'
```

Proceed only for your own `k8s-admin-ch005-control-plane` node and `ch005` namespace labeled `purpose=training`. Stop if anything unexpected is present.

```powershell
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch005-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
$purpose = Invoke-Ch005Kubectl get namespace ch005 -o jsonpath='{.metadata.labels.purpose}'
if ($purpose -cne 'training') { throw 'Unexpected namespace label' }
Invoke-Ch005Kubectl delete namespace ch005 --timeout=120s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch005-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch005 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch005') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName
```

Keep your manifests for comparison. If the private kubeconfig remains, confirm the path in the lab folder before removing it with `Remove-Item -LiteralPath $labConfig`.

## 12. Acceptance checklist

- [ ] Tooling verified and kind context checked.
- [ ] Namespace, ConfigMap, Deployment and Service defined declaratively.
- [ ] Client and server dry-runs succeeded.
- [ ] Deployment reached 2/2 Ready.
- [ ] Labels, selectors, status, EndpointSlices and ConfigMap env inspected.
- [ ] Diff reviewed and Deployment scaled to 3/3.
- [ ] Deleted Pod was replaced by reconciliation.
- [ ] Owner references and managed fields inspected.
- [ ] Repeated server-side apply and confirmed the conflicting dry run left the original ConfigMap unchanged.
- [ ] String replica count rejected during validation and corrected manifest accepted in dry run.
- [ ] Saved baseline restored 2/2 ready replicas.
- [ ] All lab resources cleaned up.

## 13. Knowledge check

1. What is the difference between `spec` and `status`?
2. Why are label selectors essential to Deployments and Services?
3. How do annotations differ from labels?
4. Why is `kubectl diff` useful before `kubectl apply`?
5. What problem does server-side apply field ownership solve?
6. Why can a resource remain in `Terminating`?
7. Why does a ConfigMap environment variable not update automatically in an existing process?
8. What are the dangers of deleting a Namespace?
9. Why should GitOps-managed objects be changed through Git?
10. How can you confirm a YAML file is valid without persisting resources?

### Answer guide

1. The spec records intent. Status reports observations that can lag behind a write.
2. The Deployment uses its selector to manage replicas. The Service independently finds matching backends. A label error can leave healthy Pods without traffic.
3. Labels support selection. Annotations can carry details such as a team name or release record without participating in selection.
4. A diff previews proposed changes against live state. Review it before writing because a valid change can still target the wrong workload.
5. Server-side apply identifies which manager owns a field and detects conflicting changes. Managers can agree on a value.
6. A controller may still owe cleanup. Investigate outstanding finalizers and controller errors before intervening.
7. An existing process keeps the environment it received at startup. Plan a controlled replacement to pick up a new ConfigMap value.
8. Namespace deletion can remove unrelated workloads, claims and other namespaced objects. Check ownership and storage reclaim behavior first.
9. A GitOps reconciler can overwrite direct edits. Changing the reviewed source preserves intent and history.
10. Parse the document and run client and server dry runs against the intended cluster. Existing dependencies must be available. Test runtime behavior separately.

### Official references

- [Object names and UIDs](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)
- [API dry runs and authorization](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Server-side apply and conflicts](https://kubernetes.io/docs/reference/using-api/server-side-apply/)
- [kubectl diff and exit codes](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [Declarative configuration](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/declarative-config/)
- [Deployment scaling and revisions](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [ConfigMap consumption](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Finalizers](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/)
- [kubectl get output options](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_get/)
- [Labels and selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/)
- [kubectl apply options](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_apply/)
- [kind cluster configuration](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Namespace lifecycle admission](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)

## 14. Part 01 completion checkpoint

Part 01 contains five foundational chapters:

| Chapter | Title | Writing status |
|---|---|---|
| 001 | What Is Kubernetes? | Draft |
| 002 | Containers, Images and Container Runtimes | Draft |
| 003 | Kubernetes Architecture and Components | Draft |
| 004 | Control Plane, Worker Nodes and etcd | Draft |
| 005 | Kubernetes Objects, YAML and Declarative Management | Draft |

All five chapters have received a first content review. Live lab execution and independent acceptance remain open. See the [validation tracker](../PROGRESS-TRACKER.md) for evidence and limitations.

---

[← Previous · 004](004-control-plane-worker-nodes-and-etcd.md) · [Chapter index](../README.md) · [Next · Chapter 006 — kubectl Installation and kubeconfig →](006-kubectl-installation-and-kubeconfig.md)
