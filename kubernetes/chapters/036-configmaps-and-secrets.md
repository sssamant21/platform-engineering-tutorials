# Chapter 036 — ConfigMaps and Secrets

**Track:** Kubernetes Administration · **Part 08 — Configuration Management**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 001–035; kubectl, PowerShell 7.3+ on Windows, kind and Docker Desktop

## 1. Production scenario

A deployment works in staging but crashes in production because a required configuration key is missing. A separate service continues using an old database password after a Secret is rotated. A well-intentioned troubleshooting command exposes a Secret in terminal history and incident notes.

The operator must distinguish non-sensitive configuration from credentials, understand how configuration reaches containers, validate updates, and restore service without leaking secrets or broadening access.

### Learning objectives

1. Create and inspect ConfigMaps and Secrets without exposing production credentials.
2. Consume values through environment variables, `envFrom`, direct ConfigMap mounts and combined projected volumes.
3. Explain startup environment values versus eventually refreshed projected files.
4. Reproduce and diagnose missing-key and stale-configuration failures.
5. Understand Secret encoding, encryption at rest, RBAC and workload identity.
6. Demonstrate a controlled Secret update and application restart.
7. Complete seven labs, a production troubleshooting runbook and acceptance evidence.

## 2. Configuration architecture

A Pod template references objects in its own namespace. The kubelet resolves the references when preparing the container. The delivery path determines what a running process can observe after an update.

```mermaid
flowchart TD
  A[ConfigMap or Secret] --> B[Kubelet]
  B --> C[Container environment]
  B --> D[Mounted directory]
  B --> E[Single file via subPath]
  C --> F[New container for fresh values]
  D --> G[Eventual refresh and application reread]
  E --> H[Recreate Pod for fresh file]
```

A Deployment watches its Pod template. Updating a referenced ConfigMap or Secret under the same name does not by itself trigger a Deployment rollout.

ConfigMaps and Secrets are namespaced Kubernetes API resources. Both can be consumed as environment variables or mounted files. **Environment values are captured when a container starts**; editing the underlying object does not update already-running environment variables. Mounted ConfigMap and Secret files are updated eventually by kubelet when the volume is not mounted via `subPath`; applications must reread or reload them. A `subPath` mount does not receive automatic updates.

**Security distinction:** ConfigMaps are not appropriate for passwords or tokens. Secret `data` values are base64-encoded, **not encrypted by base64**. Encryption at rest must be configured and verified at the Kubernetes API datastore layer. Secrets can still be exposed through overly broad RBAC, compromised Pods, logs, debugging tools or backup exports.

## 3. ConfigMap and Secret fundamentals

| Topic | ConfigMap | Secret |
|---|---|---|
| Intended use | Non-sensitive settings | Credentials, certificates, keys |
| Namespace scoped | Yes | Yes |
| Environment variables | Yes | Yes |
| Volume projection | Yes | Yes |
| `data` format | UTF-8 strings | Base64-encoded values |
| `binaryData` / `stringData` | `binaryData` supported | `stringData` write convenience |
| Typical update | App reload or rollout | Controlled rotation and rollout |
| Default API confidentiality | No secrecy guarantee | RBAC and encryption configuration required |

A Secret can use `stringData` in a manifest for authoring, but it is still **plaintext in the manifest and Git history**. Do not commit actual credentials, including values in examples copied into production. Individual Secrets and ConfigMaps have a 1 MiB data limit each. Store larger artifacts elsewhere. When a key appears in both Secret fields, `stringData` takes precedence over `data` on write. The API returns the encoded data field. Avoid relying on `stringData` with server-side apply.

A required key reference prevents container startup if the key is absent. Mark a reference optional only when the application has a safe fallback. With `envFrom`, a later source wins a duplicate key, and explicit `env` entries take precedence. Keep portable names such as `LOG_LEVEL`. Current Kubernetes versions allow a broader set of printable ASCII names except `=`, but shell variable syntax and older releases can be more restrictive. A file-like key can become an awkward environment entry.

## 4. Lab setup and safety

Use only the generated dummy values in this exercise. Never substitute a real credential. The examples avoid printing Secret values, dumping the full environment or writing credential manifests to disk. Access to the cluster, terminal, audit records and running containers still needs protection.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch036') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch036 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch036 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch036-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch036Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch036 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch036Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch036Kubectl get nodes -o wide
Invoke-Ch036Kubectl version
$clusterUid = Invoke-Ch036Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch036`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch036-control-plane'
$inventory = Invoke-Ch036Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch036Kubectl create namespace ch036
$nsUid = Invoke-Ch036Kubectl get namespace ch036 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Use the section 16 checklist as your report. Record UTC timestamps, image IDs, Pod UIDs and addresses at each step. Save transient failures before recovery.

## 5. Lab 1 — Create and validate ConfigMaps

Separate settings intended for bulk environment import from file content. This avoids importing a whole YAML document as an environment variable.

```powershell
@'
apiVersion: v1
kind: ConfigMap
metadata:
  name: app-settings
  namespace: ch036
data:
  APP_MODE: "staging"
  LOG_LEVEL: "info"
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: app-files
  namespace: ch036
data:
  feature-flags.yaml: |
    featureA: true
    featureB: false
'@ | Set-Content -Encoding ascii .\config.yaml -ErrorAction Stop
Invoke-Ch036Kubectl create -f .\config.yaml
Invoke-Ch036Kubectl -n ch036 describe configmap app-settings app-files
$level = Invoke-Ch036Kubectl -n ch036 get configmap app-settings -o jsonpath='{.data.LOG_LEVEL}'
if ($level -cne 'info') { throw 'Unexpected initial level' }
```

The outer ConfigMap treats the nested YAML as a string. Kubernetes accepts the string without validating the application's feature schema. Validate that separately in CI.

## 6. Lab 2 — Create a synthetic Secret

This helper generates a new dummy value in memory and sends the manifest to kubectl on standard input. On replacement, it includes the resource version to detect concurrent edits. It uses a dedicated Secret with exactly two lab keys. Replacing an entire shared Secret can remove unrelated fields.

```powershell
function Set-Ch036Dummy {
    param([ValidateSet('create','replace')][string]$Action)
    $meta = @{name='demo-credentials'; namespace='ch036'}
    if ($Action -eq 'replace') {
        $meta.resourceVersion = Invoke-Ch036Kubectl -n ch036 get secret demo-credentials -o jsonpath='{.metadata.resourceVersion}'
        $id = Invoke-Ch036Kubectl -n ch036 get secret demo-credentials -o jsonpath='{.metadata.uid}'
        $meta.uid = $secretUid
        if (!$secretUid -or $id -ne $secretUid -or !$meta.resourceVersion) { throw 'Secret identity changed' }
    }
    $payload = @{
        apiVersion='v1'
        kind='Secret'
        metadata=$meta
        type='Opaque'
        stringData=@{username='lab-user'; password=[guid]::NewGuid().ToString()}
    }
    $payload | ConvertTo-Json -Depth 5 -Compress |
        kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch036 -n ch036 $Action -f - -o name
    if ($LASTEXITCODE -ne 0) { throw 'Check lab Secret operation' }
}
Set-Ch036Dummy create
$secretUid = Invoke-Ch036Kubectl -n ch036 get secret demo-credentials -o jsonpath='{.metadata.uid}'
$version1 = Invoke-Ch036Kubectl -n ch036 get secret demo-credentials -o jsonpath='{.metadata.resourceVersion}'
if (!$secretUid -or !$version1) { throw 'Missing Secret metadata' }
```

Opaque is a generic type. TLS and image registry Secrets follow specific key conventions. Prefer short-lived projected tokens for API clients. The workloads below need no Kubernetes API access and disable automatic service account token mounting.

A metadata-only display still requires Secret read access when using this command. Avoid unfiltered JSON or YAML, encoded data, shell tracing, full environment dumps and Secret hashes in shared evidence. Client-side apply can also retain plaintext authoring input in a last-applied annotation.

## 7. Lab 3 — Start an environment consumer

Use a single-replica Deployment so the same container can compare startup values with two kinds of file delivery. The process runs without root privileges. The group ID permits the container to read the projected file. Verify actual access on your cluster.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: consumer
  namespace: ch036
spec:
  replicas: 1
  selector:
    matchLabels:
      app: consumer
  template:
    metadata:
      labels:
        app: consumer
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        runAsGroup: 10001
        fsGroup: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: app
          image: busybox:1.36.1
          command: ["sh", "-ec", "test -n \"$DB_PASSWORD\" && exec sleep 36000"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
          envFrom:
            - prefix: CFG_
              configMapRef:
                name: app-settings
          env:
            - name: APP_MODE
              valueFrom:
                configMapKeyRef:
                  name: app-settings
                  key: APP_MODE
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: demo-credentials
                  key: password
          volumeMounts:
            - name: files
              mountPath: /etc/lab-files
              readOnly: true
            - name: combined
              mountPath: /etc/lab-live
              readOnly: true
            - name: settings
              mountPath: /etc/lab-fixed
              subPath: LOG_LEVEL
              readOnly: true
      volumes:
        - name: files
          configMap:
            name: app-files
        - name: combined
          projected:
            defaultMode: 0440
            sources:
              - configMap:
                  name: app-settings
                  items:
                    - key: LOG_LEVEL
                      path: level
              - secret:
                  name: demo-credentials
                  items:
                    - key: password
                      path: password
        - name: settings
          configMap:
            name: app-settings
'@ | Set-Content -Encoding ascii .\consumer.yaml -ErrorAction Stop
Invoke-Ch036Kubectl create -f .\consumer.yaml
function Get-Ch036Consumer {
    $list = Invoke-Ch036Kubectl -n ch036 get pods -l app=consumer -o json | ConvertFrom-Json
    $active = @($list.items | Where-Object { !$_.metadata.deletionTimestamp })
    if ($active.Count -ne 1) { throw 'Expected one active consumer' }
    $p = $active[0]
    $app = @($p.status.containerStatuses | Where-Object name -eq app)
    $ready = @($p.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
    if (!$p.metadata.uid -or $ready.Count -ne 1 -or $app.Count -ne 1 -or !$app[0].ready -or !$app[0].containerID) { throw 'Consumer not ready' }
    return [pscustomobject]@{Name=$p.metadata.name; Uid=$p.metadata.uid; Container=$app[0].containerID}
}
function Assert-Ch036Same {
    param($Expected)
    $actual = Get-Ch036Consumer
    if ($actual.Uid -ne $Expected.Uid -or $actual.Container -ne $Expected.Container) {
        throw 'Consumer changed. Re-establish the baseline before interpreting the result.'
    }
}
Invoke-Ch036Kubectl -n ch036 rollout status deployment/consumer --timeout=180s
$first = Get-Ch036Consumer
Invoke-Ch036Kubectl -n ch036 exec $first.Name -c app '--' printenv APP_MODE
Invoke-Ch036Kubectl -n ch036 exec $first.Name -c app '--' printenv CFG_LOG_LEVEL
```

Expect staging and info. The prefix applies to bulk imports. Only the password key is referenced from the Secret. An environment variable is accessible to the consuming process and can leak through diagnostics.

## 8. Lab 4 — Inspect normal, projected and subPath files

The projected volume combines selected keys from two objects. Each has a distinct destination path. The direct ConfigMap mount exposes the feature file, while the single-file subPath provides a fixed comparison.

```powershell
function Test-Ch036Config {
    param($Pod, [string]$EnvLevel, [string]$LiveLevel, [string]$FixedLevel)
    Assert-Ch036Same $Pod
    $startup = Invoke-Ch036Kubectl -n ch036 exec $Pod.Name -c app '--' printenv CFG_LOG_LEVEL
    $live = Invoke-Ch036Kubectl -n ch036 exec $Pod.Name -c app '--' cat /etc/lab-live/level
    $fixed = Invoke-Ch036Kubectl -n ch036 exec $Pod.Name -c app '--' cat /etc/lab-fixed
    Assert-Ch036Same $Pod
    Write-Host "Environment=$startup projected=$live subPath=$fixed"
    if ($startup -cne $EnvLevel -or $live -cne $LiveLevel -or $fixed -cne $FixedLevel) {
        throw 'Unexpected configuration state'
    }
}
function Get-Ch036Comparison {
    param($Pod)
    $script = 'set -e; test -n "$DB_PASSWORD"; test -s /etc/lab-live/password; value=$(cat /etc/lab-live/password); if test "$DB_PASSWORD" = "$value"; then echo equal; else echo different; fi'
    Assert-Ch036Same $Pod
    $result = Invoke-Ch036Kubectl -n ch036 exec $Pod.Name -c app '--' sh -c $script
    Assert-Ch036Same $Pod
    if (@($result).Count -ne 1 -or [string]$result -cnotin 'equal','different') { throw 'Comparison failed' }
    return $result
}
Invoke-Ch036Kubectl -n ch036 exec $first.Name -c app '--' cat /etc/lab-files/feature-flags.yaml
Test-Ch036Config $first info info info
if ((Get-Ch036Comparison $first) -ne 'equal') { throw 'Secret baseline failed' }
```

The shell compares the synthetic single-line values inside the container. It returns only a comparison result. This check assumes no trailing newlines and is unsuitable for arbitrary binary data. A failed read must stop the exercise. The mode 0440 requests owner and group read access on Linux. Inspect effective permissions and group ownership if access fails.

## 9. Lab 5 — Compare update paths

Predict the three values after editing the ConfigMap. The polling window is a lab timeout, not a Kubernetes refresh guarantee. Reopening the file on each attempt matters because a process holding an old file descriptor can continue reading old content.

```powershell
'{"data":{"LOG_LEVEL":"debug"}}' | Set-Content -Encoding ascii .\level.json -ErrorAction Stop
Invoke-Ch036Kubectl -n ch036 patch configmap app-settings --type=merge --patch-file .\level.json
$apiLevel = Invoke-Ch036Kubectl -n ch036 get configmap app-settings -o jsonpath='{.data.LOG_LEVEL}'
if ($apiLevel -cne 'debug') { throw 'ConfigMap update missing' }
$watch = [Diagnostics.Stopwatch]::StartNew()
do {
    Assert-Ch036Same $first
    $live = Invoke-Ch036Kubectl -n ch036 exec $first.Name -c app '--' cat /etc/lab-live/level
    if ($live -ceq 'debug') { break }
    Start-Sleep 5
} while ($watch.Elapsed.TotalSeconds -lt 240)
$watch.Stop()
Test-Ch036Config $first info debug info
Write-Host "Observed file refresh after $($watch.Elapsed.TotalSeconds) seconds of polling"
```

The kubelet sync interval and change-detection strategy affect propagation. If the interval expires, check the object's key, the volume source, node health and mount type. Do not claim the process reloaded configuration just because a new file read returned debug.

Roll out the Deployment and verify that a different Pod reads the updated value through every path.

```powershell
function Restart-Ch036Consumer {
    param($Previous)
    Assert-Ch036Same $Previous
    Invoke-Ch036Kubectl -n ch036 rollout restart deployment/consumer | Out-Host
    Invoke-Ch036Kubectl -n ch036 rollout status deployment/consumer --timeout=180s | Out-Host
    $newPod = Get-Ch036Consumer
    if (!$newPod.Uid -or $newPod.Uid -eq $Previous.Uid) { throw 'Replacement not verified' }
    return $newPod
}
$second = Restart-Ch036Consumer $first
Test-Ch036Config $second debug debug debug
```

| Observation | Environment | Projected file | subPath file |
|---|---|---|---|
| Original Pod before edit | info | info | info |
| Same container after file refresh | info | debug | info |
| Replacement Pod | debug | debug | debug |

## 10. Lab 6 — Rotate a dummy Secret without printing its contents

Start with matching values. Replace the synthetic Secret, then wait for the projected password to differ from the original container environment. The same Pod UID and container ID must remain in use during that observation.

```powershell
Assert-Ch036Same $second
if ((Get-Ch036Comparison $second) -ne 'equal') { throw 'Expected matching baseline' }
Set-Ch036Dummy replace
$version2 = Invoke-Ch036Kubectl -n ch036 get secret demo-credentials -o jsonpath='{.metadata.resourceVersion}'
$currentUid = Invoke-Ch036Kubectl -n ch036 get secret demo-credentials -o jsonpath='{.metadata.uid}'
if (!$version2 -or $version1 -ceq $version2 -or $currentUid -ne $secretUid) {
    throw 'Expected an update of the original Secret'
}
$watch = [Diagnostics.Stopwatch]::StartNew()
do {
    Assert-Ch036Same $second
    $comparison = Get-Ch036Comparison $second
    if ($comparison -eq 'different') { break }
    Start-Sleep 5
} while ($watch.Elapsed.TotalSeconds -lt 240)
$watch.Stop()
Assert-Ch036Same $second
if ($comparison -ne 'different') { throw 'Secret refresh not observed' }
Write-Host 'Projected credential differs from startup environment'
$third = Restart-Ch036Consumer $second
Test-Ch036Config $third debug debug debug
if ((Get-Ch036Comparison $third) -ne 'equal') { throw 'Replacement values differ' }
Assert-Ch036Same $third
Write-Host 'Replacement environment and file agree'
```

The expected sequence is equal, different, equal. A changed resourceVersion indicates an API object update. It cannot alone identify the value used by a process. This experiment tests delivery, not authentication. An application that caches credentials or reuses a connection pool may continue using an old session.

For production rotation, establish the replacement credential upstream, distribute it through the approved mechanism, reload or roll workloads, and test **new authenticated connections**. When the provider supports overlap, keep the previous credential available until the new path is verified, then revoke it and monitor failures. When it does not, coordinate a planned cutover with a tested recovery procedure. A Secret update cannot change a database account by itself.

## 11. Lab 7 — Diagnose a missing required key

This independent Pod requires a non-sensitive key that is absent from the existing ConfigMap. Capture the container waiting reason and a message naming the key before repairing it.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: broken-consumer
  namespace: ch036
spec:
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop: ["ALL"]
      env:
        - name: REQUIRED_SETTING
          valueFrom:
            configMapKeyRef:
              name: app-settings
              key: MISSING_KEY
              optional: false
'@ | Set-Content -Encoding ascii .\broken.yaml -ErrorAction Stop
$broken = Invoke-Ch036Kubectl create -f .\broken.yaml -o json | ConvertFrom-Json
$confirmed = $false
foreach ($attempt in 1..30) {
    $state = Invoke-Ch036Kubectl -n ch036 get pod broken-consumer -o json | ConvertFrom-Json
    $waiting = $state.status.containerStatuses | Where-Object name -eq app |
        ForEach-Object { $_.state.waiting }
    if (!$broken.metadata.uid -or $state.metadata.uid -cne $broken.metadata.uid -or $state.metadata.deletionTimestamp) {
        throw 'Broken consumer changed'
    }
    if ($waiting.reason -eq 'CreateContainerConfigError' -and $waiting.message -cmatch 'MISSING_KEY' -and
        $waiting.message -cmatch 'app-settings') {
        $confirmed = $true
        break
    }
    Start-Sleep 3
}
Invoke-Ch036Kubectl -n ch036 describe pod broken-consumer
Invoke-Ch036Kubectl -n ch036 get events --field-selector "involvedObject.uid=$($broken.metadata.uid)" --sort-by=.metadata.creationTimestamp
if (!$confirmed -or $state.metadata.uid -ne $broken.metadata.uid) { throw 'Verify missing-key evidence' }
```

If the message differs by version, compare Pod events with the exact key reference and ConfigMap inventory. A Pending Pod or image pull failure alone does not establish this diagnosis. Save the sanitized event evidence. For this lab, the intended setting is ready. Production values must come from the application owner or approved configuration source.

```powershell
'{"data":{"MISSING_KEY":"ready"}}' | Set-Content -Encoding ascii .\repair.json -ErrorAction Stop
Invoke-Ch036Kubectl -n ch036 patch configmap app-settings --type=merge --patch-file .\repair.json
Invoke-Ch036Kubectl -n ch036 wait --for=condition=Ready pod/broken-consumer --timeout=180s
$recovered = Invoke-Ch036Kubectl -n ch036 get pod broken-consumer -o jsonpath='{.metadata.uid}'
$setting = Invoke-Ch036Kubectl -n ch036 exec broken-consumer -c app '--' printenv REQUIRED_SETTING
if ($recovered -ne $broken.metadata.uid -or $setting -cne 'ready') { throw 'Recovery not verified' }
Test-Ch036Config $third debug debug debug
```

The kubelet retries startup because the container never successfully started. Contrast this with Lab 5, where an already-running process retained its original environment.

## 12. RBAC and security investigation

The kubelet delivers referenced data to a Pod. The workload service account normally needs no direct Secret API read permission for that delivery. A principal allowed to create Pods or modify workload templates may nevertheless gain access through a mount. Review those permissions alongside direct get, list and watch permissions. Listing or watching Secrets can disclose their contents.

These checks evaluate the current operator, not the workload identity. A normal negative answer from can-i can return a nonzero exit status. Inspect the answer and errors separately.

```powershell
foreach ($verb in 'get','list','watch') {
    Write-Host "Operator permission to $verb secrets"
    kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch036 -n ch036 auth can-i $verb secrets
}
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch036 -n ch036 auth can-i create pods
Invoke-Ch036Kubectl -n ch036 get 'serviceaccounts,rolebindings'
Invoke-Ch036Kubectl -n ch036 get pods -o 'custom-columns=NAME:.metadata.name,SA:.spec.serviceAccountName'
```

A kind administrator can legitimately receive yes. Do not infer workload permissions from that result. A local RoleBinding listing also omits cluster-wide grants.

### Production controls

- Least-privilege RBAC for Secret access and workload creation.
- Encryption at rest for Kubernetes API datastore and key rotation as supported by the provider.
- External secret-management integration when appropriate, with workload identity rather than static cloud keys.
- Secret scanning in Git and CI, protected CI logs and short-lived credentials.
- Admission policies restricting privileged Pods, broad mounts and risky service accounts.
- Audit logging of Secret access without logging values.
- Restrict `kubectl exec`, debug/ephemeral containers and node-level access to authorized responders.
- Consider `immutable: true` for configuration that must not mutate; immutable objects require replacement/redeployment workflows and cannot simply be patched in place.

## 13. Production troubleshooting matrix

| Symptom | Likely cause | First checks |
|---|---|---|
| CreateContainerConfigError | Missing ConfigMap/Secret/key | Pod events, namespace, key spelling |
| App starts with old settings | Environment snapshot | Pod creation time, rollout history |
| Mounted config stale | Kubelet projection delay, subPath | Mount type, kubelet sync, app reload |
| Authentication failure after rotation | Credential mismatch or stale client | Secret version, rollout, upstream auth |
| Permission denied reading mounted file | UID/GID/mode/security context | Pod securityContext, file permissions |
| Secret absent | Wrong namespace/name or delivery failure | Secret metadata, controller status |
| Unexpected credential exposure | Excessive RBAC, logs, debug tooling | Audit events, CI logs, incident scope |
| Unexpected envFrom entry | Prefix, duplicate key or runtime naming rules | Inspect key names, source order and application lookup |

### Incident runbook

1. **Scope:** identify affected deployment, namespace, rollout revision and first failing Pod.
2. **Preserve evidence:** capture Pod events and metadata without dumping Secret values.
3. **Classify:** missing object, wrong key, stale environment, projected file, upstream credential or RBAC.
4. **Check references:** compare Pod `env`, `envFrom`, volume projections, object names and namespaces.
5. **Verify freshness:** check object identity, Pod UID, container start time, rollout status and a safe behavioral probe. Treat resourceVersion as opaque.
6. **Recover narrowly:** restore correct config, coordinate credential rotation, or roll workload safely.
7. **Validate:** readiness, application authentication, error rate and actual configuration behavior without printing credentials.
8. **Close:** document owner, preventive controls, rollback, and whether any credential must be revoked due to exposure.

## 14. Deployment rollout and rollback

```powershell
Invoke-Ch036Kubectl -n ch036 rollout history deployment/consumer
Invoke-Ch036Kubectl -n ch036 get replicasets -l app=consumer
Invoke-Ch036Kubectl -n ch036 rollout status deployment/consumer --timeout=180s
```

A rollout restart changes the Pod template and creates replacement Pods. Check readiness probes, surge capacity, maximum unavailable replicas and whether mixed versions can safely coexist. A PodDisruptionBudget does not throttle the Deployment controller's own rolling update. Verify application behavior before retiring the old credential.

Rolling back a Deployment revision restores the previous Pod template. If both revisions reference the same mutable object name, rollback does not restore that object's prior contents. For reproducible changes, use versioned configuration names, record the reference in the template and retain the known-good version until validation. Coordinate any credential rollback with upstream validity and revocation. Never reactivate a compromised credential.

## 15. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, permitted configuration values, comparison outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch036)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch036Kubectl get nodes
$currentUid = Invoke-Ch036Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch036Kubectl get namespace ch036 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch036Kubectl get pods -A
Invoke-Ch036Kubectl -n ch036 get 'deployments,configmaps'
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch036-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch036 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch036') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Acceptance checklist

Record Pass, Fail, Blocked or Not Run for each row. Keep the real cluster's encryption posture and upstream credential rotation outside the claims made by this local exercise.

| Check | Required evidence |
|---|---|
| Setup | Dedicated context and namespace, image IDs and versions |
| ConfigMaps | Separate settings and feature file, expected key names |
| Secret | Same UID and changed resourceVersion, no values in evidence |
| Environment and volumes | Explicit env, prefixed envFrom, ConfigMap directory, combined projection and subPath |
| ConfigMap refresh | Same Pod and container, info/debug/info, then debug/debug/debug on a replacement |
| Secret rotation | Equal, different, equal with the expected identities and rollout |
| Missing key | Waiting reason and key, then same Pod UID and recovered setting |
| Authorization | Operator checks separated from workload access, indirect access reviewed |
| Rollback | Explain mutable references, new connection validation and safe revocation |
| Cleanup | Only the dedicated cluster removed, evidence sanitized |

### Knowledge check and answers

1. **Why can a fresh file read show debug while the application still uses info?** The application may cache values or keep an older file descriptor open. Check its reload mechanism.
2. **Why check the container ID as well as the Pod UID?** A container can restart inside the same Pod and obtain a fresh environment.
3. **Why does a Secret version change fail to prove successful rotation?** It establishes an API update. Delivery, reload and upstream authentication are separate steps.
4. **Can someone without direct Secret read access still obtain a value?** Workload creation, template edits or exec permissions can provide indirect access.
5. **Why might a Deployment rollback leave a bad setting active?** The previous template may reference the same object that was edited in place.

**Status:** Draft. Documentation and offline checks complete. Live kubelet projection, PowerShell, rollout, authorization, recovery and cleanup require cluster testing.

## 17. References

- [Kubernetes ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Distribute Credentials Securely Using Secrets](https://kubernetes.io/docs/tasks/inject-data-application/distribute-credentials-secure/)
- [Good Practices for Kubernetes Secrets](https://kubernetes.io/docs/concepts/security/secrets-good-practices/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Projected volumes](https://kubernetes.io/docs/concepts/storage/projected-volumes/)
- [Environment variable definitions](https://kubernetes.io/docs/tasks/inject-data-application/define-environment-variable-container/)
- [Disruptions and rolling upgrades](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)

---

[← Previous · 035](035-storage-failure-and-recovery-lab.md) · [Chapter index](../README.md) · [Next · Chapter 037 — Secret Management and Rotation →](037-secret-management-and-rotation.md)
