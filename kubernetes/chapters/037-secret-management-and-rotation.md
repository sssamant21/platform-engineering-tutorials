# Chapter 037 — Secret Management and Rotation

**Track:** Kubernetes Administration · **Part 08 — Configuration Management**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapter 036; PowerShell 7.3+ on Windows, kubectl, kind and Docker Desktop

## 1. Production scenario

A database password is due for rotation. A Kubernetes Deployment injects the password through an environment variable, while the database still accepts only the old credential. Updating the Kubernetes Secret alone causes new Pods to fail authentication; restarting all Pods simultaneously can cause an outage. The incident team needs a controlled migration with validation, revocation and rollback.

A second incident involves a potentially exposed credential in a CI log. Operators must rotate the upstream credential, assess affected consumers, revoke the exposed value and avoid spreading it further through troubleshooting output.

### Learning objectives

1. Explain the credential lifecycle from creation to revocation.
2. Distinguish Kubernetes Secret objects from upstream credential authorities.
3. Compare environment injection, projected volumes and external secret delivery.
4. Demonstrate a staged rotation with overlapping credentials.
5. Detect stale Pods and validate simulated authentication without printing credentials.
6. Assess RBAC, encryption at rest, auditability and workload identity.
7. Complete seven labs, including an incident simulation and acceptance report.

## 2. Secret management architecture

Track three separate states during rotation. The authority decides what it accepts. The delivery system decides what a new consumer receives. Each running process decides when to use the replacement.

```mermaid
flowchart TD
  A[Credential authority] --> B[Delivery controller]
  B --> C[Kubernetes Secret]
  C --> D[Environment at container startup]
  C --> E[Mounted file]
  D --> F[Application client]
  E -->|Reopen and reload| F
  F -->|Fresh authentication| A
```

Existing connections can remain usable even when the old credential can no longer start a session. Verify a fresh connection and the least-privileged operation the workload actually needs.

**Critical distinction:** Kubernetes Secret updates change only the object in the Kubernetes API. They do not change the password, key or token recognized by an upstream database or API. Coordinate both sides and verify the application before revoking the previous credential.

## 3. Rotation strategies

| Strategy | Pattern | Operational consideration |
|---|---|---|
| Dual credentials | Create new identity, switch consumers, revoke old | Best for zero/low downtime where supported |
| Overlapping key versions | Both old and new accepted temporarily | Limit overlap and audit usage |
| In-place password change | Same account password replaced | Can break existing or newly started clients |
| Short-lived identity | Workload identity or renewable token | Preferred when supported; requires refresh logic |
| Certificate rotation | New cert/key, trust overlap, revoke old | Account for CA trust, expiry and reload |
| Emergency rotation | Contain exposure, rotate and revoke rapidly | Coordinate incident response and evidence |

Never assume a rollout restart alone provides safe rotation. Database client pools, long-lived connections, sidecars and multiple applications may retain old credentials.

## 4. Lab setup

This exercise uses two randomly generated synthetic strings, A and B. A local verifier maps them to version labels using fingerprints of the synthetic inputs. Its policy comes from a ConfigMap. No database, identity provider or network authentication is involved. Never use real credentials, password verifiers or production fingerprints in this pattern. The lab tests orchestration and decision criteria only.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to `python:3.12-alpine`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch037') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch037 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch037 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch037-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch037Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch037 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch037Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch037Kubectl get nodes -o wide
Invoke-Ch037Kubectl version
$clusterUid = Invoke-Ch037Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch037`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch037-control-plane'
$inventory = Invoke-Ch037Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch037Kubectl create namespace ch037
$nsUid = Invoke-Ch037Kubectl get namespace ch037 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Use the section 17 checklist as your report. Record UTC timestamps, image IDs, Pod UIDs and addresses at each step. Save transient failures before recovery.

## 5. Lab 1 — Establish the authority and baseline

The Deployment and two standalone controls will all read the same Secret at container startup. Each control retains its original environment as long as its container stays alive. The control Pods have distinct labels and are outside the Deployment selector. They never receive application traffic.

### Create synthetic inputs

Send the Secret object through standard input. Preserve its UID and use the current resourceVersion when replacing it. This helper owns the entire disposable object, so do not reuse it for shared Secrets. Avoid tracing or recording the PowerShell session.

```powershell
$tokens = @{ A = [guid]::NewGuid().ToString(); B = [guid]::NewGuid().ToString() }
function Set-Ch037Secret {
    param([ValidateSet('A','B')][string]$Version, [switch]$Initial)
    $meta = @{name='app-credential'; namespace='ch037'}
    $verb = 'create'
    if (!$Initial) {
        $verb = 'replace'
        $meta.resourceVersion = Invoke-Ch037Kubectl -n ch037 get secret app-credential -o jsonpath='{.metadata.resourceVersion}'
        $id = Invoke-Ch037Kubectl -n ch037 get secret app-credential -o jsonpath='{.metadata.uid}'
        $meta.uid = $secretUid
        if (!$secretUid -or $id -ne $secretUid -or !$meta.resourceVersion) { throw 'Secret identity changed' }
    }
    if (!$tokens[$Version]) { throw 'Missing dummy input' }
    $body = @{apiVersion='v1'; kind='Secret'; metadata=$meta; type='Opaque'; stringData=@{token=$tokens[$Version]}}
    $body | ConvertTo-Json -Depth 5 -Compress |
        kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch037 -n ch037 $verb -f - -o name
    if ($LASTEXITCODE -ne 0) { throw 'Secret operation failed' }
}
Set-Ch037Secret A -Initial
$secretUid = Invoke-Ch037Kubectl -n ch037 get secret app-credential -o jsonpath='{.metadata.uid}'
$fingerprints = @{}
foreach ($label in 'A','B') {
    $bytes = [Text.Encoding]::UTF8.GetBytes($tokens[$label])
    $fingerprints[$label] = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
}
if ($fingerprints.A -eq $fingerprints.B) { throw 'Expected distinct test inputs' }
```

### Define the simulated authority

The verifier returns only the policy, credential label and decision. It exits successfully for a readiness check only when the injected value is accepted. An unknown token is never classified as A or B. The inspection command has a separate mode so an expected rejection does not look like a kubectl failure.

```powershell
@'
import hashlib
import os
from pathlib import Path
import sys

root = Path("/authority")
policy = (root / "versions").read_text().strip()
allowed = {"A": {"A"}, "AB": {"A", "B"}, "B": {"B"}}
if policy not in allowed:
    raise SystemExit(2)
digest = hashlib.sha256(os.environ.get("APP_TOKEN", "").encode()).hexdigest()
names = [k for k in ("A", "B") if (root / k).read_text().strip() == digest]
version = names[0] if len(names) == 1 else "unknown"
ok = version in allowed[policy]
if sys.argv[1:] == ["inspect"]:
    print(policy, version, "accepted" if ok else "rejected")
else:
    raise SystemExit(0 if ok else 1)
'@ | Set-Content -Encoding ascii .\check.py -ErrorAction Stop
$rules = @{
    apiVersion='v1'; kind='ConfigMap'
    metadata=@{name='accepted-versions'; namespace='ch037'}
    data=@{A=$fingerprints.A; B=$fingerprints.B; versions='A'; 'check.py'=(Get-Content .\check.py -Raw)}
}
$rules | ConvertTo-Json -Depth 5 -Compress |
    kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch037 -n ch037 create -f - -o name
if ($LASTEXITCODE -ne 0) { throw 'Authority setup failed' }
function Set-Ch037Policy {
    param([ValidateSet('A','AB','B')][string]$Phase)
    @{data=@{versions=$Phase}} | ConvertTo-Json -Depth 3 | Set-Content -Encoding ascii .\phase.json -ErrorAction Stop
    Invoke-Ch037Kubectl -n ch037 patch configmap accepted-versions --type=merge --patch-file .\phase.json
}
```

The ConfigMap contains simulation code as well as policy. Anyone able to change that code could change what runs inside these containers. Keep this confined to the dedicated lab. In production, package trusted application code in a reviewed image and keep the credential authority separate.

### Deploy two clients

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: credential-client
  namespace: ch037
spec:
  replicas: 2
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: credential-client
  template:
    metadata:
      labels:
        app: credential-client
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: client
          image: python:3.12-alpine
          command: ["sleep", "36000"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
          env:
            - name: APP_TOKEN
              valueFrom:
                secretKeyRef:
                  name: app-credential
                  key: token
          volumeMounts:
            - name: authority
              mountPath: /authority
              readOnly: true
          readinessProbe:
            exec:
              command: ["python", "/authority/check.py"]
            periodSeconds: 5
            timeoutSeconds: 3
            failureThreshold: 1
      volumes:
        - name: authority
          configMap:
            name: accepted-versions
'@ | Set-Content -Encoding ascii .\clients.yaml -ErrorAction Stop
Invoke-Ch037Kubectl create -f .\clients.yaml
Invoke-Ch037Kubectl -n ch037 rollout status deployment/credential-client --timeout=180s
```

A failed readiness check leaves the container running. This is intentional. It lets you inspect a rejected control without restarting it. Define the helpers once.

```powershell
function New-Ch037Control {
    param([string]$Name)
    $template = Invoke-Ch037Kubectl create --dry-run=client -f .\clients.yaml -o json | ConvertFrom-Json
    $pod = @{
        apiVersion='v1'; kind='Pod'
        metadata=@{name=$Name; namespace='ch037'; labels=@{app='rotation-control'}}
        spec=$template.spec.template.spec
    }
    $pod | ConvertTo-Json -Depth 30 | Set-Content -Encoding ascii ".\$Name.json" -ErrorAction Stop
    Invoke-Ch037Kubectl create -f ".\$Name.json"
    Invoke-Ch037Kubectl -n ch037 wait '--for=jsonpath={.status.phase}=Running' "pod/$Name" --timeout=180s
}
function Get-Ch037Clients {
    $list = Invoke-Ch037Kubectl -n ch037 get pods -l app=credential-client -o json | ConvertFrom-Json
    $active = @($list.items | Where-Object { !$_.metadata.deletionTimestamp })
    if ($active.Count -ne 2) { throw 'Expected two active Deployment Pods' }
    $active | ForEach-Object { $_.metadata.name }
}
function Wait-Ch037Decision {
    param([string]$Name, [string]$Expected)
    $initial = Invoke-Ch037Kubectl -n ch037 get pod $Name -o json | ConvertFrom-Json
    $initialClient = @($initial.status.containerStatuses | Where-Object name -eq client)
    if ($initialClient.Count -ne 1) { throw 'Expected one client container' }
    $id = $initialClient[0].containerID
    if (!$initial.metadata.uid -or $initial.metadata.deletionTimestamp -or !$initialClient[0].state.running -or !$id) { throw 'No running client' }
    foreach ($attempt in 1..48) {
        $answer = Invoke-Ch037Kubectl -n ch037 exec $Name -c client '--' python /authority/check.py inspect
        $p = Invoke-Ch037Kubectl -n ch037 get pod $Name -o json | ConvertFrom-Json
        $clients = @($p.status.containerStatuses | Where-Object name -eq client)
        if ($clients.Count -ne 1 -or !$clients[0].state.running) { throw 'Expected a running client' }
        $status = $clients[0]
        $podReady = @($p.status.conditions | Where-Object type -eq Ready)
        $wanted = if ($Expected.EndsWith(' accepted')) { 'True' } else { 'False' }
        if ($p.metadata.uid -ne $initial.metadata.uid -or $p.metadata.deletionTimestamp -or
            $status.containerID -ne $id) { throw 'Client changed during observation' }
        if (@($answer).Count -eq 1 -and $answer -ceq $Expected -and
            $podReady.Count -eq 1 -and $podReady[0].status -eq $wanted -and $status.ready -eq $Expected.EndsWith(' accepted')) {
            Write-Host "$([DateTime]::UtcNow.ToString('o')) $Name $answer ready=$($status.ready)"
            return "$($p.metadata.uid)/$id"
        }
        Start-Sleep 5
    }
    throw "Decision or readiness did not converge for $Name"
}
function Test-Ch037Fleet {
    param([string]$Expected)
    $ids = foreach ($name in (Get-Ch037Clients)) { Wait-Ch037Decision $name $Expected }
    return ($ids | Sort-Object) -join ','
}
function Assert-Ch037Overlap {
    # These controls must retain their original Pod and container identities.
    if ((Wait-Ch037Decision control-a 'AB A accepted') -ne $oldControl) { throw 'A control changed' }
    if ((Wait-Ch037Decision control-b 'AB B accepted') -ne $newControl) { throw 'B control changed' }
}
function Assert-Ch037Replaced($Previous, $Current) {
    $beforeIds = @($Previous -split ',' | ForEach-Object { ($_ -split '/')[0] } | Sort-Object -Unique)
    $afterIds = @($Current -split ',' | ForEach-Object { ($_ -split '/')[0] } | Sort-Object -Unique)
    if ($beforeIds.Count -ne 2 -or $afterIds.Count -ne 2 -or
        ($afterIds | Where-Object { $_ -in $beforeIds })) { throw 'Verify two replacement Pod UIDs' }
}
New-Ch037Control control-a
$oldControl = Wait-Ch037Decision control-a 'A A accepted'
$oldFleet = Test-Ch037Fleet 'A A accepted'
```

Read each result from left to right. The first field is the currently mounted policy, the second identifies the startup credential and the third reports the simulated decision. Keep the initial identities for comparison. An unexpected restart invalidates the stale-client observation.

## 6. Lab 2 — Prove the failure caused by changing delivery first

Run only with the generated inputs. Temporarily deliver B while the authority still accepts A alone. Create a new standalone consumer while B is current. The finally block restores the Kubernetes Secret to A. It leaves the B control running for the next test.

```powershell
try {
    Set-Ch037Secret B
    New-Ch037Control control-b
    $newControl = Wait-Ch037Decision control-b 'A B rejected'
    if ((Wait-Ch037Decision control-a 'A A accepted') -ne $oldControl) { throw 'A control changed' }
    if ((Test-Ch037Fleet 'A A accepted') -ne $oldFleet) { throw 'Original fleet changed' }
} finally {
    Set-Ch037Secret A
}
if ((Wait-Ch037Decision control-b 'A B rejected') -ne $newControl) { throw 'B control changed' }
```

The rejected control must be Running with readiness false. A failed image pull, missing Secret key or generic timeout does not prove credential rejection. The existing clients keep A. If a newly created control captured A during propagation, inspect the decision and repeat with a fresh lab baseline. Do not continue after an inconclusive result.

## 7. Lab 3 — Establish overlap before migration

```powershell
Set-Ch037Policy AB
if ((Wait-Ch037Decision control-a 'AB A accepted') -ne $oldControl) { throw 'A control changed' }
if ((Wait-Ch037Decision control-b 'AB B accepted') -ne $newControl) { throw 'B control changed' }
if ((Test-Ch037Fleet 'AB A accepted') -ne $oldFleet) { throw 'Fleet changed' }
```

Both controls should be Ready without replacement. The original replicas must still use A. The kubelet updates mounted ConfigMap directories eventually, so verify each observed policy instead of assuming a fixed delay. The polling limit is a lab diagnostic boundary. It does not define a production overlap window.

For a real planned rotation, confirm the new identity has only the intended privileges. Validate B out of band before switching consumers. Set an overlap deadline, owner and abort criteria based on token lifetime, cache refresh and rollout duration.

## 8. Lab 4 — Roll out B and check every replica

```powershell
Set-Ch037Secret B
Invoke-Ch037Kubectl -n ch037 rollout restart deployment/credential-client
Invoke-Ch037Kubectl -n ch037 rollout status deployment/credential-client --timeout=300s
$newFleet = Test-Ch037Fleet 'AB B accepted'
Assert-Ch037Overlap
Assert-Ch037Replaced $oldFleet $newFleet
Invoke-Ch037Kubectl -n ch037 get pods -o wide
```

During overlap, both A and B pass readiness. The explicit B check prevents a stale replica from being counted as migrated. If either replica fails the check, keep the overlap, inspect delivery and correct the rollout. Do not revoke A. A surge of one requires spare scheduling capacity. Zero configured unavailability does not guarantee uninterrupted service.

### Planned rollback drill

Before revocation, prove that a normal planned rotation can be reversed while the old credential is still valid and uncompromised. Return to B after the test. This drill is inappropriate during a credential exposure.

```powershell
Set-Ch037Secret A
Invoke-Ch037Kubectl -n ch037 rollout restart deployment/credential-client
Invoke-Ch037Kubectl -n ch037 rollout status deployment/credential-client --timeout=300s
$rollbackFleet = Test-Ch037Fleet 'AB A accepted'
Assert-Ch037Replaced $newFleet $rollbackFleet
Assert-Ch037Overlap
Set-Ch037Secret B
Invoke-Ch037Kubectl -n ch037 rollout restart deployment/credential-client
Invoke-Ch037Kubectl -n ch037 rollout status deployment/credential-client --timeout=300s
$newFleet = Test-Ch037Fleet 'AB B accepted'
Assert-Ch037Replaced $rollbackFleet $newFleet
Assert-Ch037Overlap
```

The deliberate rollback changes both delivery and consumers. A Deployment revision retains a Secret reference and does not contain a copy of prior Secret data.

## 9. Lab 5 — Revoke A and verify both outcomes

The deliberately stale control is excluded from the application fleet. In production, account for all consumers, including CronJobs, suspended jobs, other namespaces, previous releases, disaster recovery environments and external integrations. Check for lingering old replicas before revocation.

```powershell
if ((Test-Ch037Fleet 'AB B accepted') -ne $newFleet) { throw 'Unexpected fleet change' }
$all = Invoke-Ch037Kubectl -n ch037 get pods -l app=credential-client -o json | ConvertFrom-Json
if ($all.items.Count -ne 2) { throw 'Wait for old replicas to terminate before revocation' }
if ((Wait-Ch037Decision control-a 'AB A accepted') -ne $oldControl) { throw 'A control changed' }
if ((Wait-Ch037Decision control-b 'AB B accepted') -ne $newControl) { throw 'B control changed' }
$requestedAt = [DateTime]::UtcNow
Set-Ch037Policy B
if ((Wait-Ch037Decision control-a 'B A rejected') -ne $oldControl) { throw 'A control changed' }
$observedAt = [DateTime]::UtcNow
if ((Wait-Ch037Decision control-b 'B B accepted') -ne $newControl) { throw 'B control changed' }
if ((Test-Ch037Fleet 'B B accepted') -ne $newFleet) { throw 'Fleet changed during revocation' }
Write-Host "Policy request UTC $($requestedAt.ToString('o'))"
Write-Host "A rejection observed UTC $($observedAt.ToString('o'))"
```

The observation time is when the test detected rejection on one control. It is not the exact authority-side revocation time. The deployment must remain Ready on B. Only control-a should be unready. If both versions are accepted under B-only policy, the drill fails. If neither works, investigate authority availability and delivery before drawing conclusions.

## 10. Lab 6 — Investigate a stale client

```powershell
Invoke-Ch037Kubectl -n ch037 get pods -L app
Invoke-Ch037Kubectl -n ch037 get secret app-credential -o jsonpath='{.metadata.resourceVersion}'
Invoke-Ch037Kubectl -n ch037 rollout history deployment/credential-client
Invoke-Ch037Kubectl -n ch037 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch037Kubectl -n ch037 exec control-a -c client '--' python /authority/check.py inspect
Invoke-Ch037Kubectl -n ch037 exec control-b -c client '--' python /authority/check.py inspect
```

Distinguish an unavailable authority from a rejected credential. A controlled A rejection alongside B success on the same observed policy supports the stale-credential explanation. A missing file, unavailable exec or timeout is inconclusive. An unready application can still have a running process. In a real incident, verify identity and authentication through approved application metrics and authority audit events. Do not export tokens to recreate the control test.

After revocation, rotate forward if B fails. Never re-enable an exposed credential to satisfy a rollback checklist. During routine overlap, reverting to a known-good, uncompromised A is an option only while A is still accepted and authorized.

## 11. Lab 7 — Emergency response and acceptance report

In this tabletop exercise, a CI artifact may contain a production token. No real token is used in this exercise.

1. Notify the incident lead and credential owner. Identify the credential by its approved ID, affected systems and exposure window.
2. Restrict artifact access, stop further publication and preserve restricted evidence without copying the credential into tickets.
3. Contain suspected misuse immediately. For active exploitation or high-impact exposure, revoke or disable the credential and invalidate sessions as supported, even if availability is affected. Do not wait for the planned overlap drill.
4. Issue a replacement through a trusted channel. Correct the exposure path before distributing it. Validate fresh connections and required operations.
5. Confirm revocation, review historical and subsequent use, assess derived credentials and rotate affected dependencies. Removing the log alone cannot invalidate a credential.
6. Record UTC timestamps, decisions, service impact, remaining risks, owners and corrective actions.

### Expected simulation evidence

| Stage | Control A | Control B | Two application replicas |
|---|---|---|---|
| Baseline | Accepted | Absent | A accepted |
| Secret-only change | Accepted | Rejected | Original A accepted |
| Overlap | Accepted | Accepted | Original A accepted |
| Migration | Accepted | Accepted | B accepted |
| Planned rollback | Accepted | Accepted | A accepted, then B accepted again |
| Revocation | Rejected | Accepted | B accepted on unchanged clients |

For each stage retain the policy label, version label, sanitized decision, Pod identities, readiness and UTC time. Mark each observation Pass, Fail, Blocked or Not Run. Do not retain Secret values, fingerprints or complete manifests containing synthetic inputs. Document separate evidence requirements for real authentication and incident containment.

## 12. External secret managers and workload identity

Production environments commonly use cloud secret managers, Vault or Kubernetes secret-sync integrations. These have different trust models:

- **External Secrets Operator (ESO):** reconciles external provider values into Kubernetes Secret objects. Access to the resulting Kubernetes Secret remains a security concern. Check the ExternalSecret refresh policy. CreatedOnce does not follow routine provider changes, OnChange follows changes to the ExternalSecret, and Periodic needs a positive refresh interval for repeated polling. Reconciliation alone cannot refresh a running process environment.
- **Secrets Store CSI Driver:** can mount provider-backed secret material into Pods; optional syncing to Kubernetes Secret is configuration-dependent. Confirm that rotation is enabled and supported by the provider. Applications reading mounted files must reload changes. A process using a synced Secret through environment variables needs a new container to see new values.
- **Workload identity:** maps Kubernetes workloads to short-lived cloud identity without embedding static cloud API keys. Examples include supported EKS/AKS provider integrations.
- **Vault dynamic credentials:** may issue short-lived database credentials with lease and revocation semantics. Applications must handle renewal and connection rotation.

Do not assume any of these components is installed. Verify the controller/driver version, provider permissions, service account identity, refresh interval, failure behavior, audit trails and availability dependencies before adopting them.

## 13. Security controls and audit

The following commands check the current operator. A negative can-i answer can return a nonzero exit status. Distinguish a denial from an API error. These checks do not establish what a workload service account can do.

```powershell
foreach ($verb in 'get','list','watch') {
    kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch037 -n ch037 auth can-i $verb secrets
}
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch037 -n ch037 auth can-i create pods
Invoke-Ch037Kubectl -n ch037 get 'serviceaccounts,rolebindings'
Invoke-Ch037Kubectl -n ch037 get pods -o 'custom-columns=NAME:.metadata.name,SA:.spec.serviceAccountName'
```

Review these controls separately.

- Least-privilege RBAC and separate identities for applications.
- Encryption at rest for Kubernetes API datastore, with key management and rotation.
- Short-lived credentials and workload identity where supported.
- Restrict Secret values in Git, CI logs, debugging sessions and incident artifacts.
- Audit Secret access and external credential use without logging credential contents.
- Explicit ownership, rotation frequency, expiry monitoring and emergency revocation procedure.
- Avoid exposing secrets through `kubectl exec ... printenv`, process arguments or verbose application logs.
- Recognize that Pod creation permission may allow indirect access to Secrets in the namespace.

## 14. Production rotation runbook

**Pre-change:** identify credential authority, all consumers, current expiry, rotation type, overlap support, backup access path, rollout strategy and abort criteria.

**Execution:** provision replacement upstream → validate replacement out of band → update delivery system → roll consumers gradually → verify readiness, authentication and application SLIs → revoke old credential → monitor failures.

**Recovery:** if new credentials fail, correct upstream permissions or delivery. Roll back only while an uncompromised old credential remains accepted. For compromised credentials, prioritize containment and rotate forward rather than extending exposure indefinitely.

**Post-change:** verify no active use of old credential, record credential version identifiers (not values), review audit logs, and close the change after monitoring.

## 15. Troubleshooting matrix

| Symptom | Likely cause | Action |
|---|---|---|
| New Pods fail auth | Upstream not updated, wrong Secret key | Verify authority and Pod references |
| Old Pods fail after revocation | Stale environment values | Identify and restart remaining consumers |
| Mounted Secret stale | Kubelet refresh or subPath | Inspect mount pattern and app reload |
| ESO sync failing | Provider auth/permissions, controller | Inspect sync status and controller logs |
| CSI secret mount fails | Provider driver, identity, node plugin | Inspect Pod events and driver logs |
| Rollback fails | Old credential revoked upstream | Issue a fresh credential through the authority |
| Credential exposed | Logs, RBAC, Git history | Incident containment, rotation and audit |

## 16. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, permitted configuration values, comparison outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch037)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch037Kubectl get nodes
$currentUid = Invoke-Ch037Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch037Kubectl get namespace ch037 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch037Kubectl get pods -A
Invoke-Ch037Kubectl -n ch037 get 'deployments,configmaps'
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
Remove-Variable tokens,fingerprints,bytes,rules -ErrorAction SilentlyContinue
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch037-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch037 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch037') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 17. Acceptance checklist

- [ ] Record both Deployment replicas at each transition, including rollout and planned rollback.
- [ ] Demonstrate B rejection before overlap and A rejection after revocation with stable control identities.
- [ ] Distinguish authority changes, Secret delivery, startup environment and cached sessions.
- [ ] Review operator permissions, indirect access, encryption at rest and audit redaction.
- [ ] Document the emergency containment decision separately from routine rotation.
- [ ] Verify lab cleanup and retain only sanitized evidence.

### Knowledge check and answers

1. **Why does readiness fail to prove migration during overlap?** Both credential versions are valid. Check the version used by every client.
2. **Why keep the old control alive?** Its unchanged startup value gives a negative control after revocation.
3. **Why can a working connection hide failed rotation?** It may have authenticated before revocation. Test a fresh session.
4. **Does deleting a Secret revoke the upstream credential?** No. The authority controls acceptance, and active processes can retain copies.
5. **What changes in an exposure incident?** Containment takes priority. Revoke according to risk and issue a fresh credential through a trusted path.

**Status:** Draft. Documentation and offline checks complete. Live PowerShell, kubelet delivery, rollout, readiness transitions and cleanup remain unverified. The simulation cannot validate an actual credential provider.

## 18. References

- [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Good Practices for Kubernetes Secrets](https://kubernetes.io/docs/concepts/security/secrets-good-practices/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Secrets Store CSI Driver](https://secrets-store-csi-driver.sigs.k8s.io/)
- [External Secrets Operator](https://external-secrets.io/latest/)
- [ConfigMap update behavior](https://kubernetes.io/docs/concepts/configuration/configmap/)
- [Deployment rollouts](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [CSI driver rotation](https://secrets-store-csi-driver.sigs.k8s.io/topics/secret-auto-rotation)
- [ExternalSecret refresh policies](https://external-secrets.io/latest/api/externalsecret/)
- [Vault leases and revocation](https://developer.hashicorp.com/vault/docs/concepts/lease)

---

[← Previous · 036](036-configmaps-and-secrets.md) · [Chapter index](../README.md) · [Next · Chapter 038 — Helm Installation, Charts and Releases →](038-helm-installation-charts-and-releases.md)
