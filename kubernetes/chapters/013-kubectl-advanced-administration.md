# Chapter 013 — kubectl Advanced Administration

**Track:** Kubernetes Administration · **Part:** 03 — Kubernetes API and Resource Administration · **Level:** Intermediate–Advanced · **Status:** Draft — lab execution pending

## 1. Objectives

This chapter develops practical kubectl skills for day-to-day SRE and platform operations. By the end, you should be able to:

1. Operate safely across clusters, namespaces, and multiple kubeconfig files.
2. Use advanced output formats, selectors, JSONPath, custom columns, and sorting.
3. Inspect rollout history, events, logs, resource utilization, and live resource state.
4. Distinguish imperative commands, client/server dry runs, apply, patch, edit, replace, and diff.
5. Use server-side apply and understand managed fields and field ownership.
6. Diagnose workloads with describe, logs, exec and port-forward. Explain when an ephemeral container is appropriate.
7. Perform controlled scaling, waits, rollout and rollback. Evaluate drain risks using the Chapter 010 exercise.
8. Build a reproducible evidence-collection workflow without leaking credentials.

## 2. How kubectl interacts with the cluster

Suppose two Pods report Running but users cannot reach the application. Before changing the Deployment, separate three questions.

| Question | Evidence | Interpretation |
|---|---|---|
| Which cluster and namespace am I querying? | Kubeconfig file, context, server and namespace | A valid response from the wrong cluster can mislead an investigation. |
| Which objects match? | Label and field selectors, Pod UIDs and readiness | Running is a lifecycle phase. It does not establish readiness. |
| Can the application answer? | Probe results, logs and a targeted HTTP request | A response from one Pod covers only that request path. |

kubectl uses the API server for cluster operations. Ordinary reads skip admission. Writes can fail admission even when authorization succeeds. Streaming operations such as exec and port-forward also depend on the path from the API server to the node.

### Safety tiers

| Tier | Commands | Operational posture |
|---|---|---|
| Read-only | `get`, `describe`, `api-resources`, `auth can-i`, `logs`, `top` | Usually safe; watch output volume and sensitive data |
| Validation | `diff`, `apply --dry-run=server`, `create --dry-run=client` | Validate before writes; admission behavior can vary |
| Mutating | `apply`, `patch`, `scale`, `annotate`, `label`, `rollout restart` | Review scope, impact, and rollback |
| Potentially disruptive | `delete`, `drain`, `replace --force`, `exec` with mutations, debug privileged nodes | Change control and explicit authorization required |

**Rule:** Always verify the cluster context and namespace before mutating resources.

## 3. Contexts and kubeconfig administration

A context combines a cluster, credential entry and optional default namespace. On Windows, `KUBECONFIG` can list files separated by semicolons. Duplicate entries can resolve differently when the order changes. Chapter 006 demonstrates that merge behavior.

In this chapter the helper in section 8 passes one explicit `--kubeconfig` and one `--context`. Each namespaced command supplies `-n ch013`. Avoid printing the full configuration. Even a redacted view can disclose private endpoints and credential helper arguments.

## 4. Output formats, selectors and filtering

| Need | Choose | Example from Lab A |
|---|---|---|
| Check placement | Wide output | Compare Pod IPs and nodes |
| Read a single field | JSONPath | Extract the desired replica count |
| Compare several fields | Custom columns | Show name, node and phase together |
| Count, validate or export | JSON and PowerShell objects | Compare UIDs and readiness before and after deletion |
| Review the complete object privately | YAML | Inspect the Pod template and rollout strategy |

A label selector such as `app=web` filters by metadata. A field selector such as `status.phase=Running` filters by supported API fields for that resource type. JSONPath formats the response after retrieval. Prefer simple JSONPath expressions on Windows. PowerShell object pipelines avoid passing nested quotes through the native command boundary.

## 5. Imperative versus declarative operations

| Command | Behavior | Common use |
|---|---|---|
| `kubectl create` | Create object; fails if already exists | Quick labs, initial creation |
| `kubectl apply -f` | Reconcile declared configuration | Repeatable management |
| `kubectl apply --server-side` | Server-side apply with managed fields | Multi-manager ownership |
| `kubectl patch` | Modify selected fields | Scoped emergency change |
| `kubectl edit` | Open editor and update object | Manual change; audit carefully |
| `kubectl replace` | Replace entire resource representation | Specialized use; overwrite risk |
| `kubectl diff -f` | Show proposed differences | Change review |
| `kubectl delete` | Request deletion | Cleanup, controlled replacement |

`kubectl replace --force` deletes and recreates resources; it is not an ordinary update and can cause disruption or new object UIDs.

### Dry-run modes

- `--dry-run=client`: build or validate locally without submitting a live mutation; cannot reproduce all server validation/admission.
- `--dry-run=server`: send a dry-run request to the API server, running supported validation and admission without persisting the object.
- Neither mode guarantees the later live request will succeed if cluster state changes.

## 6. Server-side apply and field management

Kubernetes tracks field ownership in `metadata.managedFields`. Server-side apply allows different field managers to own distinct fields. A conflict can occur when a manager tries to change a field owned by another manager.

Lab B uses a separate ConfigMap for server-side apply so the field ownership demonstration does not compete with the client-side Deployment manifest. Use `--show-managed-fields` with JSON or YAML to inspect the records that kubectl normally hides.

Do not use `--force-conflicts` casually. It can take ownership away from another controller or GitOps reconciler. Review managed fields and change intent before resolving conflicts.

## 7. Troubleshooting command patterns

Start with one affected namespace and a narrow workload selector. Check the Deployment, ReplicaSets and Pods, then correlate events and logs with the Pod UID and observation time. Event creation timestamps can precede later repetitions of the same event.

- **Logs.** A Deployment target can select a single Pod. Use a selector with bounded output and source prefixes when comparing replicas. Use `--previous` only for a prior instance of a container in the same Pod when logs remain available.
- **Exec.** The requested executable must exist in the container. A minimal image might have neither a shell nor diagnostic utilities. Avoid commands that change workload state.
- **Port-forward.** A Service target selects one backing Pod. The tunnel ends when that Pod terminates. It bypasses the ClusterIP path.
- **Metrics.** `kubectl top` needs the resource metrics API. A working application can run in a cluster without that API.

## 8. Lab prerequisites and safety

Use Windows PowerShell with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session except for the second HTTP terminal. Keep the working folder private and outside Git. Lab B needs a trusted GNU-compatible diff executable on PATH or a configured `KUBECTL_EXTERNAL_DIFF`. The PowerShell alias alone is insufficient.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch013') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch013 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch013 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch013-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch013Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch013 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch013Kubectl wait --for=condition=Ready node/k8s-admin-ch013-control-plane --timeout=180s
Invoke-Ch013Kubectl get nodes
```

Verify the context is `kind-k8s-admin-ch013` and the only node is the expected Ready control-plane node. This single node has no alternate destination for a drain. Use Chapter 010 for that exercise.

## 9. Lab A — Build an application and inspect objects

### Step A1 — Create the namespace and workload manifests

Persist the namespace before validating its contents. A server dry run does not create dependencies for a later request.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch013
  labels:
    environment: lab
    team: platform
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch013-namespace.yaml

Invoke-Ch013Kubectl apply --dry-run=server -f .\ch013-namespace.yaml
Invoke-Ch013Kubectl apply -f .\ch013-namespace.yaml
Invoke-Ch013Kubectl wait '--for=jsonpath={.status.phase}=Active' namespace/ch013 --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch013'] = Invoke-Ch013Kubectl get namespace ch013 -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch013']) { throw 'Missing namespace identity' }

@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch013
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
        environment: lab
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
  namespace: ch013
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 80
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch013-app.yaml

Invoke-Ch013Kubectl apply --dry-run=server -f .\ch013-app.yaml
Invoke-Ch013Kubectl apply -f .\ch013-app.yaml
Invoke-Ch013Kubectl -n ch013 rollout status deployment/web --timeout=180s
```

**Expected:** two Ready Pods and one ClusterIP Service.

### Step A2 — Advanced filtering

```powershell
Invoke-Ch013Kubectl -n ch013 get pods -o wide
Invoke-Ch013Kubectl -n ch013 get pods -l app=web -o custom-columns='NAME:.metadata.name,NODE:.spec.nodeName,IP:.status.podIP'
Invoke-Ch013Kubectl -n ch013 get pods --sort-by=.metadata.creationTimestamp
Invoke-Ch013Kubectl -n ch013 get pods -l 'environment in (lab,test)' --field-selector=status.phase=Running
Invoke-Ch013Kubectl -n ch013 get deployment web -o jsonpath='{.spec.replicas}'
```

**Expected:** both Pods appear; output formatting changes but resource state does not.

## 10. Lab B — Diff, patch, and field ownership

### Step B1 — Preview a declarative change

```powershell
# Check the desired replica count, even if fewer Pods are Ready.
Invoke-Ch013Kubectl -n ch013 scale deployment/web --current-replicas=2 --replicas=3
Invoke-Ch013Kubectl -n ch013 rollout status deployment/web --timeout=180s
# Scope native exit handling to this diff. Exit 1 means a proposed change.
$code = & {
    $PSNativeCommandUseErrorActionPreference = $false
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch013 diff -f .\ch013-app.yaml | Out-Host
    $LASTEXITCODE
}
if ($code -eq 0) { throw 'No drift found. Check the live and saved replica counts.' }
if ($code -ne 1) { throw 'Diff failed. Check the executable and API access.' }
```

Expect a proposed change from three live replicas to two declared replicas. Exit code 1 means differences were found. Review the diff for unrelated changes before applying.

### Step B2 — Restore declared state

```powershell
Invoke-Ch013Kubectl apply -f .\ch013-app.yaml
Invoke-Ch013Kubectl -n ch013 rollout status deployment/web --timeout=180s
Invoke-Ch013Kubectl -n ch013 get deployment web
```

**Expected:** two desired/Ready replicas. If apply ownership prevents a change, inspect managed fields and resolve deliberately rather than forcing ownership.

### Step B3 — Patch metadata safely

Use a patch file so PowerShell preserves JSON quotes. Record the current revision and compare it with the history at the start of C1.

```powershell
Invoke-Ch013Kubectl -n ch013 rollout history deployment/web
'{"metadata":{"annotations":{"example.com/change-ticket":"CH013"}}}' |
    Set-Content -ErrorAction Stop -Encoding ascii .\metadata.json
Invoke-Ch013Kubectl -n ch013 patch deployment web --type=merge --patch-file .\metadata.json
Invoke-Ch013Kubectl -n ch013 get deployment web -o jsonpath='{.metadata.annotations.example\.com/change-ticket}'
```

**Expected:** annotation `CH013`. Changing Deployment metadata outside the Pod template does not trigger a rollout.

### Step B4 — Inspect field managers

```powershell
$deployment = Invoke-Ch013Kubectl -n ch013 get deployment web -o json --show-managed-fields | ConvertFrom-Json -ErrorAction Stop
$deployment.metadata.managedFields | Select-Object manager,operation,apiVersion,time
```

**Expected:** entries for the tools/controllers that have managed fields on the Deployment. Do not assume exact manager names across Kubernetes releases.

### Step B5 — Identify a server-side apply manager

```powershell
@'
apiVersion: v1
kind: ConfigMap
metadata:
  name: ownership-demo
  namespace: ch013
data:
  mode: "training"
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ownership.yaml
Invoke-Ch013Kubectl apply --server-side --field-manager=platform-lab -f .\ownership.yaml
$cm = Invoke-Ch013Kubectl -n ch013 get configmap ownership-demo -o json --show-managed-fields | ConvertFrom-Json -ErrorAction Stop
$cm.metadata.managedFields | Where-Object { $_.manager -eq 'platform-lab' } |
    Select-Object manager,operation,fieldsV1
```

Look for operation `Apply` and the field path for `data.mode` in `fieldsV1`. A manager name describes a writing client and does not authenticate its user. Compare this record with the Deployment entries from B4.

## 11. Lab C — Rollout, status, and rollback

### Step C1 — Trigger a new revision

```powershell
Invoke-Ch013Kubectl -n ch013 rollout history deployment/web
$priorUid = $deployment.metadata.uid
$priorRevision = $deployment.metadata.annotations.'deployment.kubernetes.io/revision'
if (!$priorUid -or $priorRevision -notmatch '^[1-9][0-9]*$' -or $deployment.spec.template.metadata.annotations.'example.com/revision') {
    throw 'Verify the initial Deployment and clean template before patching'
}
'{"spec":{"template":{"metadata":{"annotations":{"example.com/revision":"2"}}}}}' |
    Set-Content -ErrorAction Stop -Encoding ascii .\template.json
Invoke-Ch013Kubectl -n ch013 patch deployment web --type=merge --patch-file .\template.json
Invoke-Ch013Kubectl -n ch013 rollout status deployment/web --timeout=180s
Invoke-Ch013Kubectl -n ch013 rollout history deployment/web
```

Expect a new revision and two Ready replicas. Unlike B3, the patch changed the Pod template. Confirm the template annotation is now present before undoing it.

```powershell
$changed = Invoke-Ch013Kubectl -n ch013 get deployment web -o json | ConvertFrom-Json -ErrorAction Stop
$changed.spec.template.metadata.annotations.'example.com/revision'
```

### Step C2 — Roll back

```powershell
$live = Invoke-Ch013Kubectl -n ch013 get deployment web -o json | ConvertFrom-Json -ErrorAction Stop
if (!$priorUid -or $live.metadata.uid -cne $priorUid -or $priorRevision -notmatch '^[1-9][0-9]*$' -or
    $live.metadata.generation -ne $changed.metadata.generation -or $live.spec.paused -or
    $live.spec.template.metadata.annotations.'example.com/revision' -cne '2') { throw 'Check the changed template and revision' }
Invoke-Ch013Kubectl -n ch013 rollout undo deployment/web --to-revision=$priorRevision
Invoke-Ch013Kubectl -n ch013 rollout status deployment/web --timeout=180s
Invoke-Ch013Kubectl -n ch013 get deployment web
```

Check that the template annotation disappeared and verify the replica count separately. In kubectl 1.37, Deployment undo restores the prior Pod template and rebuilds top-level annotations from the target ReplicaSet while preserving specific bookkeeping keys. A custom annotation added after that revision was recorded can change or disappear. Compare the ticket with the approved record before continuing. Undo does not restore a previous replica count.

```powershell
$restored = Invoke-Ch013Kubectl -n ch013 get deployment web -o json | ConvertFrom-Json -ErrorAction Stop
if ($restored.metadata.uid -cne $priorUid -or $restored.status.observedGeneration -ne $restored.metadata.generation -or
    $restored.status.availableReplicas -ne 2 -or $restored.spec.template.metadata.annotations.'example.com/revision' -or
    $restored.spec.replicas -ne 2 -or
    $restored.status.readyReplicas -ne 2) { throw 'Inspect the restored template and status' }
if ($restored.metadata.annotations.'example.com/change-ticket' -cne 'CH013') {
    Write-Warning 'Change ticket differs after undo. Record the result and review the target ReplicaSet annotations.'
}
Invoke-Ch013Kubectl -n ch013 rollout history deployment/web
```

## 12. Lab D — Logs, exec, and port-forward

### Step D1 — Inspect logs and events

```powershell
Invoke-Ch013Kubectl -n ch013 logs -l app=web -c nginx --prefix=true --tail=30 --timestamps
Invoke-Ch013Kubectl -n ch013 get events --sort-by=.metadata.creationTimestamp
$pod = Invoke-Ch013Kubectl -n ch013 get pods -l app=web -o jsonpath='{.items[0].metadata.name}'
Invoke-Ch013Kubectl -n ch013 describe pod $pod
```

**Expected:** container logs and descriptive Pod information. NGINX may emit few request logs until traffic is generated.

### Step D2 — Inspect a running container

```powershell
Invoke-Ch013Kubectl -n ch013 exec $pod -c nginx '--' sh -c 'hostname; cat /etc/resolv.conf'
```

**Expected:** hostname and DNS resolver configuration.

### Step D3 — Forward a Service port

In **PowerShell terminal 1**:

```powershell
Invoke-Ch013Kubectl -n ch013 port-forward --address 127.0.0.1 service/web 18013:80
```

In **PowerShell terminal 2**:

```powershell
(Invoke-WebRequest http://127.0.0.1:18013 -UseBasicParsing).StatusCode
```

Expect HTTP 200. Stop forwarding with Ctrl+C in terminal 1. Repeat the selector-based log query in D1 and identify the Pod that handled the request. This test covers a single backend.

### Step D4 — Check resource metrics when available

```powershell
Invoke-Ch013Kubectl get apiservice v1beta1.metrics.k8s.io --ignore-not-found -o name
```

If the API is missing, record the metrics check as unavailable and continue. If present, check recent usage. Missing samples during startup can be temporary.

```powershell
Invoke-Ch013Kubectl top nodes
Invoke-Ch013Kubectl -n ch013 top pods
```

These are recent usage estimates. Compare with configured requests and limits separately.

## 13. Lab E — Wait, JSON, and PowerShell automation

### Step E1 — Wait for readiness

```powershell
Invoke-Ch013Kubectl -n ch013 wait --for=condition=Available deployment/web --timeout=180s
Invoke-Ch013Kubectl -n ch013 wait --for=condition=Ready pod -l app=web --timeout=180s
```

Available means the Deployment meets its minimum availability requirement. The second command waits for the selected Pods. Verify the expected count separately because neither command guarantees that your selector picked exactly two Pods.

### Step E2 — Build a read-only inventory

```powershell
$inventory = Invoke-Ch013Kubectl -n ch013 get pods -l app=web -o json | ConvertFrom-Json -ErrorAction Stop
if ($inventory.items.Count -ne 2) { throw 'Check the rollout and selector' }
$rows = $inventory.items | ForEach-Object {
    $ready = $_.status.conditions | Where-Object { $_.type -eq 'Ready' }
    [pscustomobject]@{
        CapturedUTC = [DateTime]::UtcNow.ToString('o')
        UID = $_.metadata.uid
        Ready = $ready.status
        Namespace = $_.metadata.namespace
        Pod       = $_.metadata.name
        Node      = $_.spec.nodeName
        Phase     = $_.status.phase
        PodIP     = $_.status.podIP
    }
}
$rows | Format-Table -AutoSize
$rows | Export-Csv -NoTypeInformation -Encoding UTF8 -Path .\ch013-pods.csv -ErrorAction Stop
if (@($rows | Where-Object { $_.Ready -ne 'True' }).Count) { throw 'Inspect Pod readiness' }
```

Keep the CSV private. It contains internal node names and Pod addresses. Review it before sharing any excerpt. Export the objects before formatting them for display in automation.

### Step E3 — Inspect API permissions

```powershell
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch013 auth can-i list pods -n ch013
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch013 auth can-i get pods --subresource=log -n ch013
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch013 auth can-i create pods --subresource=exec -n ch013
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch013 auth can-i create pods --subresource=portforward -n ch013
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch013 auth can-i patch deployments.apps/web -n ch013
```

Each result applies only to that verb and resource. Streaming clients can use different HTTP methods depending on transport and version. Check the verb in the actual rejection if a session fails. Broad kind-admin permissions do not imply production users should have the same access.

## 14. Lab F — Safe disruption and recovery

### Step F1 — Delete one managed Pod

Take a fresh snapshot immediately before deletion. Compare UIDs to confirm exactly one replacement and one surviving replica.

```powershell
$before = (Invoke-Ch013Kubectl -n ch013 get pods -l app=web -o json | ConvertFrom-Json -ErrorAction Stop).items
$stable = @($before | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($before.Count -ne 2 -or $stable.Count -ne 2) { throw 'Repeat the baseline with two Ready Pods and no pending deletion' }
$pod = $before[0].metadata.name
Invoke-Ch013Kubectl -n ch013 delete pod $pod --timeout=90s
$recovered = $false
for ($i = 0; $i -lt 36; $i++) {
    $after = (Invoke-Ch013Kubectl --request-timeout=10s -n ch013 get pods -l app=web -o json | ConvertFrom-Json -ErrorAction Stop).items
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

### Step F2 — Inspect events after recovery

```powershell
Invoke-Ch013Kubectl -n ch013 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch013Kubectl -n ch013 describe deployment web
```

**Expected:** evidence of scheduling, container startup, and reconciliation.

## 15. Advanced command patterns and guardrails

### `kubectl debug`

Use only on approved test workloads. Ephemeral containers may require elevated privileges, access to process namespaces, or special security settings. A debug container can remain attached to the Pod until the Pod is deleted; it is not a harmless temporary shell in every environment.

### `kubectl drain`

Use for planned node maintenance after evaluating PodDisruptionBudgets, local data, DaemonSets, capacity, and topology constraints. Drain can leave workloads Pending if no replacement capacity exists. The dedicated drain exercise is covered in Chapter 010.

### `kubectl replace --force`

Avoid in routine production operations. It deletes and recreates objects, potentially causing downtime, new UIDs, and loss of unmanaged fields or attached state.

### `kubectl apply --prune`

Treat pruning as destructive. Ensure selectors, ownership, and allowlists are reviewed before removing resources that are absent from a manifest set.

### `kubectl get --raw`

Useful for API diagnostics, but raw endpoints can expose sensitive information depending on permissions. Record sanitized responses and avoid collecting Secrets or credentials.

## 16. Troubleshooting decision matrix

| Symptom | First command | Likely cause |
|---|---|---|
| Wrong cluster | `kubectl --kubeconfig $labConfig config current-context` | Context or kubeconfig precedence |
| `Forbidden` | `kubectl auth can-i` | RBAC or policy |
| `NotFound` | `Invoke-Ch013Kubectl get pods -A` | Wrong namespace/name |
| No matching Pods | `kubectl get pods --show-labels` | Selector mismatch |
| `ImagePullBackOff` | `kubectl describe pod` | Image, registry, auth, DNS |
| `CrashLoopBackOff` | `Invoke-Ch013Kubectl -n ch013 logs $pod -c nginx --previous` | Repeated container exit |
| Rollout stalled | `kubectl describe deployment` | Readiness, scheduling, capacity |
| No metrics | `kubectl get apiservices` | metrics-server/API unavailable |
| Port-forward fails | Pod/Service endpoints and local port | No ready backend, port conflict |
| Apply conflict | `metadata.managedFields` | Field ownership conflict |

### SRE evidence checklist

Capture context, namespace, timestamp, resource UID, image digest/tag, node, events, relevant logs, rollout history, managed fields, and the exact change applied. Redact tokens, kubeconfigs, Secret contents, and patient/customer data.

## 17. Cleanup and rollback

Stop any tunnel. Verify that the Docker context and only node match the lab. Inspect the namespace before removing it.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch013)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch013-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch013Kubectl get nodes
Invoke-Ch013Kubectl -n ch013 get 'deployments,services,pods,configmaps'
```

Only proceed if the entire cluster belongs to this exercise. Deletion removes every workload and all cluster-local data.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch013-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch013')) {
    $currentId = Invoke-Ch013Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch013Kubectl delete namespace ch013 --timeout=120s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch013-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch013 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch013') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

If the private kubeconfig remains, verify its path inside the lab directory and remove only that file with `Remove-Item -LiteralPath $labConfig`. Keep the manifests and protect the inventory.

## 18. Acceptance checklist

- [ ] Created and verified disposable kind cluster and context.
- [ ] Deployed a two-replica application and Service.
- [ ] Used custom columns, JSONPath, label and field selectors.
- [ ] Previewed declarative drift using `kubectl diff`.
- [ ] Restored desired state and verified the ConfigMap apply manager.
- [ ] Patched metadata without changing Pod template.
- [ ] Triggered a rollout and completed a rollback.
- [ ] Inspected logs, events, and Pod details.
- [ ] Used exec and port-forward safely.
- [ ] Waited for readiness and generated a PowerShell inventory.
- [ ] Verified RBAC authorization with `auth can-i`.
- [ ] Observed ReplicaSet recovery after Pod deletion.
- [ ] Cleaned up disposable resources.

## 19. Knowledge check

1. Why should production scripts use explicit contexts and namespaces?
2. When would you choose JSONPath over custom columns or PowerShell JSON processing?
3. What is the difference between `apply`, `patch`, and `replace`?
4. What does server-side apply field ownership protect?
5. Why is `--force-conflicts` potentially dangerous?
6. Why can `kubectl diff` exit nonzero without an operational failure?
7. When does `kubectl logs --previous` help?
8. Why might `kubectl top` fail in an otherwise healthy cluster?
9. Why is `replace --force` different from a normal update?
10. What should be captured before restarting or deleting a production Pod?

### Answer guide

1. Explicit file, context and namespace selection avoid inheriting an unexpected target from a previous task.
2. JSONPath extracts a small field. Custom columns compare objects. PowerShell objects support checks, transformations and CSV export.
3. Apply reconciles declared fields, patch changes selected fields and replace submits a full replacement representation.
4. Server-side apply detects competing changes to managed fields and identifies the responsible managers.
5. Forcing conflicts can overwrite another controller’s intent and transfer field ownership.
6. A diff returns 1 for changes, 0 for no change and more than 1 for an error.
7. Previous logs help when a container restarted inside the same Pod and its old logs are retained.
8. The resource metrics API may be missing, unhealthy or still collecting samples.
9. Forced replacement deletes the original object. The new object has a different UID and may interrupt traffic.
10. Capture the target, timestamp, UID, events, status, image identity, relevant logs and current revision. Record the intended recovery and redact sensitive data.

### Official references

- [Output formats and managed fields](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_get/)
- [Logs and prefixes](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [Diff exit status](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [Patch files](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/)
- [Port-forwarding](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/)
- [Wait conditions](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Scale preconditions](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_scale/)
- [Resource metrics](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [Debug containers](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_debug/)
- [Rollout undo](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/)
- [Server-side apply](https://kubernetes.io/docs/reference/using-api/server-side-apply/)
- [Deployment rollouts](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [JSONPath on Windows](https://kubernetes.io/docs/reference/kubectl/jsonpath/)
- [kind kubeconfig isolation](https://kind.sigs.k8s.io/docs/user/quick-start/)

## 20. Chapter status and next chapter

**Draft written; hands-on execution has not been independently verified.** Promote to **Lab Validated** after acceptance checks and to **Complete** after technical review.

---

[← Previous · 012](012-namespaces-labels-and-annotations.md) · [Chapter index](../README.md) · [Next · Chapter 014 — Resource Lifecycle, Finalizers and Garbage Collection →](014-resource-lifecycle-finalizers-and-garbage-collection.md)
