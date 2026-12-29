# Chapter 045 — Kubernetes Security Hardening Project

**Track:** Kubernetes Administration · **Part 09 — Kubernetes Security (final capstone)**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers and Kubernetes administrators  
**Prerequisites:** Chapters 041–044; PowerShell 7.3+, Docker Desktop with Buildx, kind, kubectl and a disposable Linux Kubernetes 1.30+ cluster with Pod Security Admission and ValidatingAdmissionPolicy APIs enabled

## 1. Production scenario

A patient-facing service exposes a health endpoint and never calls the Kubernetes API. A separate diagnostic process needs one ConfigMap. Both currently share an identity that can read Secrets. A new image rule could also block replacement Pods even while existing replicas remain healthy.

Separate the identities, preserve the diagnostic read and demonstrate that a replacement can start under both Restricted Pod Security Admission (PSA) and an image ValidatingAdmissionPolicy (VAP). Use synthetic workloads only. The local HTTP check does not measure patient traffic.

## 2. Security architecture and ownership

| Owner | Decision | Evidence |
|---|---|---|
| Application team | Does this process need the Kubernetes API? | No token on the service, explicit projection on the diagnostic client |
| Access administrator | Which resources may each identity read? | Named ConfigMap read succeeds only for the client, Secret access denied |
| Platform team | Which Pod settings and image references are accepted? | Independent negative controls for PSA and VAP |
| SRE | Can a replacement run under both policies? | Verified HTTP body, process controls and unchanged enforcement |
| Release team | Is the content trusted? | Approved digest, provenance, vulnerability and signature records |

A successful authorization review cannot prove that credentials are mounted. A mounted token cannot confer permissions by itself. Admission checks proposed API changes. Existing Pods and cloud permissions need separate review.

## 3. Safety prerequisites

Use only a fresh kind cluster. The operator must be allowed to manage cluster-scoped admission policies and bindings. Never run these changes against a shared cluster. The operator also needs permission to impersonate both lab ServiceAccounts and their groups. Keep credentials, authorization headers and raw responses out of evidence. Use synthetic data only.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to `Docker Hub`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

```powershell
docker context show
docker version
docker buildx version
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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch045') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch045 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch045 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch045-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch045Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch045 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch045Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch045Kubectl get nodes -o wide
Invoke-Ch045Kubectl version
$clusterUid = Invoke-Ch045Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch045`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch045-control-plane'
$inventory = Invoke-Ch045Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch045Kubectl create namespace ch045
$nsUid = Invoke-Ch045Kubectl get namespace ch045 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

### Verify policy support and resolve the common lab image

```powershell
$policyType = 'validatingadmissionpolicies.admissionregistration.k8s.io'
$bindingType = 'validatingadmissionpolicybindings.admissionregistration.k8s.io'
$policyName = 'ch045-image-policy'
$bindingName = 'ch045-image-policy-binding'
Invoke-Ch045Kubectl api-resources --api-group=admissionregistration.k8s.io
foreach ($resource in @($policyType, $bindingType)) {
    Invoke-Ch045Kubectl get $resource
    foreach ($verb in @('create','get','patch','delete')) {
        Invoke-Ch045Kubectl auth can-i $verb $resource
    }
}
Invoke-Ch045Kubectl get namespace ch045 --show-labels
```

Confirm both resources are served at admissionregistration.k8s.io/v1, the two lab names are unused and the immutable namespace label kubernetes.io/metadata.name equals ch045. Discovery alone cannot prove that the admission plugin is enforcing requests.

Resolve the top-level digest once. The tag is a discovery input only. Do not substitute a sample hash, a local image ID or a platform descriptor from a different image.

```powershell
$tag = 'docker.io/library/python:3.12-alpine'
$inspection = @(docker buildx imagetools inspect $tag)
if ($LASTEXITCODE -ne 0) { throw 'Check Buildx and registry access' }
$inspection
$digests = @($inspection | Where-Object { $_ -cmatch '^Digest:\s+sha256:[0-9a-f]{64}\s*$' })
if ($digests.Count -ne 1) { throw 'Expected one top-level SHA-256 digest' }
$digest = ($digests[0] -split '\s+')[1]
$approved = "docker.io/library/python@$digest"
$approved
```

Review the registry, repository and Linux platform support in the inspection output. Record the digest and UTC time. For this exercise, use the reviewed reference as the sole allowed value. In production, obtain that value from an independently approved and verified release record. Looking up a tag cannot establish who signed an artifact.

## 4. Lab 1 — Measure the excessive grant

Create both identities before creating any workload. Save `identities.yaml`.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: app-identity
  namespace: ch045
automountServiceAccountToken: false
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: app-reader
  namespace: ch045
automountServiceAccountToken: false
```

Save `excessive.yaml`. This temporary binding is confined to ch045. Never retrieve Secrets to demonstrate access.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: excessive-reader
  namespace: ch045
rules:
  - apiGroups: [""]
    resources: ["configmaps", "secrets"]
    verbs: ["get", "list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: excessive-binding
  namespace: ch045
subjects:
  - kind: ServiceAccount
    name: app-identity
    namespace: ch045
roleRef:
  kind: Role
  name: excessive-reader
  apiGroup: rbac.authorization.k8s.io
```

```powershell
Invoke-Ch045Kubectl create -f .\identities.yaml
Invoke-Ch045Kubectl -n ch045 create configmap app-settings --from-literal=mode=lab
Invoke-Ch045Kubectl -n ch045 create configmap other-settings --from-literal=mode=control
function Test-Ch045Access($account, $expected, $verb, $resource, $ns = 'ch045', $subresource = '') {
    $reader = @("--as=system:serviceaccount:ch045:$account", '--as-group=system:authenticated',
                '--as-group=system:serviceaccounts', '--as-group=system:serviceaccounts:ch045')
    $PSNativeCommandUseErrorActionPreference = $false
    $extra = @()
    if ($subresource) { $extra = @("--subresource=$subresource") }
    $answer = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch045 auth can-i $verb $resource -n $ns @reader @extra
    $code = $LASTEXITCODE
    $line = ($answer -join ' ').Trim()
    $allowed = $code -eq 0 -and $line -match '^yes(\s|$)'
    $denied = $code -eq 1 -and $line -match '^no(\s|$)'
    if (!(($expected -eq 'yes' -and $allowed) -or ($expected -eq 'no' -and $denied))) {
        throw "Unexpected review for $verb $resource $subresource in $ns (exit $code, $line)"
    }
    "$ns $verb $resource $subresource => $line"
}
Test-Ch045Access app-identity no list secrets
Test-Ch045Access app-reader no get configmaps/app-settings
try {
    Invoke-Ch045Kubectl create -f .\excessive.yaml
    Test-Ch045Access app-identity yes list secrets
    Test-Ch045Access app-identity yes get configmaps/app-settings
    Invoke-Ch045Kubectl -n ch045 describe rolebinding excessive-binding
} finally {
    Invoke-Ch045Kubectl -n ch045 delete rolebinding excessive-binding --ignore-not-found
}
Test-Ch045Access app-identity no list secrets
Invoke-Ch045Kubectl -n ch045 delete role excessive-reader
```

An impersonation error is a failed prerequisite. Confirm removal before starting any Pod. The exercise establishes a possible exposure. Actual past reads require audit evidence. In production, preserve legitimate client access during migration and review every applicable grant.

## 5. Lab 2 — Preserve one legitimate diagnostic operation

Save `reader.yaml`. The web process receives no application RoleBinding. Kubernetes may still grant basic discovery or self-review access to authenticated identities.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: configmap-observer
  namespace: ch045
rules:
  - apiGroups: [""]
    resources: ["configmaps"]
    resourceNames: ["app-settings"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: app-configmap-observer
  namespace: ch045
subjects:
  - kind: ServiceAccount
    name: app-reader
    namespace: ch045
roleRef:
  kind: Role
  name: configmap-observer
  apiGroup: rbac.authorization.k8s.io
```

```powershell
Invoke-Ch045Kubectl create -f .\reader.yaml
function Test-Ch045Boundary {
    Test-Ch045Access app-reader yes get configmaps/app-settings
    Test-Ch045Access app-reader no get configmaps/other-settings
    Test-Ch045Access app-reader no list configmaps
    Test-Ch045Access app-reader no get configmaps/app-settings default
    Test-Ch045Access app-identity no get configmaps/app-settings
    foreach ($account in @('app-reader','app-identity')) {
        Test-Ch045Access $account no get secrets
        Test-Ch045Access $account no list secrets
        Test-Ch045Access $account no watch secrets
        Test-Ch045Access $account no create pods
        Test-Ch045Access $account no get pods/diagnostic ch045 exec
        Test-Ch045Access $account no create pods/diagnostic ch045 exec
        Test-Ch045Access $account no create "serviceaccounts/$account" ch045 token
    }
}
Test-Ch045Boundary
```

RBAC grants are additive. A narrow Role cannot cancel an excessive binding. Record both identities, namespace, decision and timestamp. If a result differs, investigate matching groups, cluster-wide bindings and other authorizers.

## 6. Lab 3 — Project a token only for the diagnostic client

Set the Restricted policy revision before creating workloads. This new namespace has no existing Pods. For a populated namespace, stage warning and audit first as in Chapter 043.

```powershell
$server = (Invoke-Ch045Kubectl version -o json | ConvertFrom-Json).serverVersion
$minor = [regex]::Match($server.gitVersion, '^v1\.[0-9]+(?=\.)')
if (!$minor.Success) { throw 'Review server version' }
$revision = $minor.Value
$key = 'pod-security.kubernetes.io'
$labels = @("$key/enforce=restricted", "$key/enforce-version=$revision",
            "$key/warn=restricted", "$key/warn-version=$revision",
            "$key/audit=restricted", "$key/audit-version=$revision")
Invoke-Ch045Kubectl label namespace ch045 @labels
Invoke-Ch045Kubectl get namespace ch045 --show-labels
```

Save `diagnostic-template.yaml`. The kubelet obtains the Pod-bound token with the default API audience. The client has no permission to issue tokens itself.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: diagnostic
  namespace: ch045
spec:
  serviceAccountName: app-reader
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: APPROVED_REFERENCE
      command: ["sleep", "10800"]
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
      volumeMounts:
        - name: api-identity
          mountPath: /var/run/workload-identity
          readOnly: true
  volumes:
    - name: api-identity
      projected:
        sources:
          - serviceAccountToken:
              path: token
              expirationSeconds: 600
          - configMap:
              name: kube-root-ca.crt
              items:
                - key: ca.crt
                  path: ca.crt
```

```powershell
$diag = Get-Content .\diagnostic-template.yaml -Raw -ErrorAction Stop
$diag.Replace('APPROVED_REFERENCE', $approved) | Set-Content .\diagnostic.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch045Kubectl create --dry-run=server --validate=strict -f .\diagnostic.yaml
Invoke-Ch045Kubectl create -f .\diagnostic.yaml
Invoke-Ch045Kubectl -n ch045 wait --for=condition=Ready pod/diagnostic --timeout=180s
```

Save the Python block from [Chapter 042, Lab 5](042-serviceaccounts-and-workload-identity.md#9-lab-5--verify-identity-access-and-rotation-inside-the-pod) as `verify.py` in this private directory. The next block changes only the expected namespace and request paths. Inspect the script before streaming it to the client.

```powershell
$clientCode = (Get-Content .\verify.py -Raw -ErrorAction Stop).Replace('ch042','ch045')
if (!$clientCode.Contains('system:serviceaccount:ch045:app-reader') -or
    !$clientCode.Contains('/namespaces/ch045/configmaps/')) { throw 'Review verifier version' }
function Test-Ch045Client {
    $clientCode | kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch045 -n ch045 exec -i diagnostic -c client -- python -
    if ($LASTEXITCODE -ne 0) { throw 'Diagnostic access failed' }
}
Test-Ch045Client
```

Expect the server-confirmed app-reader identity, HTTP 200 on app-settings and 403 on other-settings. To verify rotation, repeat with the rotate argument. The client checks for a changed credential in memory for up to 15 minutes and repeats the API tests.

```powershell
$clientCode | kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch045 -n ch045 exec -i diagnostic -c client -- python - rotate
if ($LASTEXITCODE -ne 0) { throw 'Record rotation as unverified and investigate' }
```

## 7. Lab 4 — Isolate the Restricted admission decision

Save `web-template.yaml`. The server exposes only a synthetic status file from a dedicated scratch directory. It runs without API credentials. The readiness probe checks the HTTP status and the separate client in Lab 5 checks the body.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: web-primary
  namespace: ch045
spec:
  serviceAccountName: app-identity
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    runAsGroup: 10001
    fsGroup: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: web
      image: APPROVED_REFERENCE
      command:
        - python
        - -B
        - -c
        - |
          from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
          from pathlib import Path
          import os
          os.chdir("/work")
          Path("health").write_text("ready")
          ThreadingHTTPServer(("0.0.0.0", 8080), SimpleHTTPRequestHandler).serve_forever()
      ports:
        - name: http
          containerPort: 8080
      readinessProbe:
        httpGet:
          path: /health
          port: http
        periodSeconds: 5
        timeoutSeconds: 2
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
      volumeMounts:
        - name: scratch
          mountPath: /work
  volumes:
    - name: scratch
      emptyDir:
        sizeLimit: 16Mi
```

Create a server dry-run control that changes just one security setting. The image remains pinned. Do not persist this negative case.

```powershell
$web = Get-Content .\web-template.yaml -Raw -ErrorAction Stop
$primary = $web.Replace('APPROVED_REFERENCE', $approved)
$primary | Set-Content .\primary.yaml -Encoding utf8 -ErrorAction Stop
$negative = $primary.Replace('name: web-primary','name: psa-check').Replace('allowPrivilegeEscalation: false','allowPrivilegeEscalation: true')
$negative | Set-Content .\psa-check.yaml -Encoding utf8 -ErrorAction Stop
function Test-Ch045Restricted {
    $PSNativeCommandUseErrorActionPreference = $false
    $detail = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch045 create --dry-run=server -f .\psa-check.yaml 2>&1
    $code = $LASTEXITCODE
    $message = $detail -join ' '
    $message
    if ($code -eq 0 -or $message -notmatch 'violates PodSecurity.*restricted' -or
        $message -notmatch 'allowPrivilegeEscalation') { throw 'Expected PSA rejection missing' }
}
Test-Ch045Restricted
Invoke-Ch045Kubectl create --dry-run=server --validate=strict -f .\primary.yaml
Invoke-Ch045Kubectl create -f .\primary.yaml
Invoke-Ch045Kubectl -n ch045 wait --for=condition=Ready pod/web-primary --timeout=180s
$primaryUid = Invoke-Ch045Kubectl -n ch045 get pod web-primary -o jsonpath='{.metadata.uid}'
if (!$primaryUid) { throw 'Missing primary Pod identity' }
```

A denied Pod request has no container logs. For an admitted but unready Pod, inspect events and container status before changing the policy.

## 8. Lab 5 — Verify the process and the application

Use the diagnostic Pod to make an HTTP request to the web Pod IP within this IPv4 kind network. The endpoint is a lab fixture. There is no Service, production traffic switch or external availability measurement.

```powershell
function Test-Ch045Web($name) {
    $obj = Invoke-Ch045Kubectl -n ch045 get pod $name -o json | ConvertFrom-Json
    $ready = @($obj.status.conditions | Where-Object type -eq Ready)
    if (!$obj.metadata.uid -or $obj.metadata.deletionTimestamp -or $ready.Count -ne 1 -or
        $ready[0].status -ne 'True') { throw 'Expected a Ready web Pod' }
    $webSpec = @($obj.spec.containers | Where-Object name -eq web)
    $before = @($obj.status.containerStatuses | Where-Object name -eq web)
    if ($webSpec.Count -ne 1 -or $before.Count -ne 1 -or !$before[0].containerID -or !$before[0].ready -or
        $obj.spec.serviceAccountName -ne 'app-identity' -or $obj.spec.automountServiceAccountToken -ne $false -or
        $webSpec[0].image -cne $approved -or !$obj.status.podIP) { throw 'Inspect the admitted Pod' }
    Invoke-Ch045Kubectl -n ch045 exec $name -c web '--' sh -c 'test ! -e /var/run/secrets/kubernetes.io/serviceaccount/token'
    Invoke-Ch045Kubectl -n ch045 exec $name -c web '--' id
    Invoke-Ch045Kubectl -n ch045 exec $name -c web '--' grep -E '^(CapEff|NoNewPrivs|Seccomp):' /proc/1/status
    Invoke-Ch045Kubectl -n ch045 exec $name -c web '--' python -c 'from pathlib import Path; print([r.split()[5] for r in Path("/proc/self/mountinfo").read_text().splitlines() if r.split()[4] == "/"])'
    $url = "http://$($obj.status.podIP):8080/health"
    $body = Invoke-Ch045Kubectl -n ch045 exec diagnostic -c client '--' python -c 'import sys,urllib.request; print(urllib.request.urlopen(sys.argv[1],timeout=5).read().decode())' $url
    $again = Invoke-Ch045Kubectl -n ch045 get pod $name -o json | ConvertFrom-Json
    $after = @($again.status.containerStatuses | Where-Object name -eq web)
    $stillReady = @($again.status.conditions | Where-Object type -eq Ready)
    if ($stillReady.Count -ne 1 -or $stillReady[0].status -ne 'True' -or
        $after.Count -ne 1 -or !$after[0].ready -or $after[0].containerID -cne $before[0].containerID -or
        $again.metadata.uid -ne $obj.metadata.uid -or $again.metadata.deletionTimestamp -or
        $again.status.podIP -ne $obj.status.podIP) { throw 'Web target changed during probe' }
    if (@($body).Count -ne 1 -or $body -cne 'ready') { throw 'Unexpected response' }
    "$name returned ready"
}
$PSNativeCommandArgumentPassing = 'Standard'
Test-Ch045Web web-primary
```

Record UID and primary GID 10001, a zero effective capability mask, NoNewPrivs 1, Seccomp 2 and the ro flag on the root mount. Compare the admitted RuntimeDefault setting with the observed filter mode. The mode number cannot identify a specific profile. The health file proves the app wrote to /work. A non-root write failure on / alone would not establish a read-only mount. Stop if any expected observation is missing.

## 9. Lab 6 — Bind an image policy to this namespace

Prepare a new direct Pod request with the same hardened settings and a tag instead of the approved digest. Test it before binding so an unrelated rejection cannot be mistaken for successful enforcement.

```powershell
$candidate = $web.Replace('name: web-primary','name: image-check').Replace('APPROVED_REFERENCE', $tag)
$candidate | Set-Content .\ch045-candidate.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch045Kubectl create --dry-run=server -f .\ch045-candidate.yaml
```

Save `ch045-policy-template.yaml`. The placeholder below is a CEL string literal. The script replaces it with the full reviewed reference before creating the policy.

```yaml
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: ch045-image-policy
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
        scope: Namespaced
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["UPDATE"]
        resources: ["pods/ephemeralcontainers"]
        scope: Namespaced
  variables:
    - name: approved
      expression: "'APPROVED_REFERENCE'"
  validations:
    - expression: "object.spec.containers.all(c, c.image == variables.approved)"
      message: "CH045 regular image must match the reviewed reference"
    - expression: "!has(object.spec.initContainers) || object.spec.initContainers.all(c, c.image == variables.approved)"
      message: "CH045 init image must match the reviewed reference"
    - expression: "!has(object.spec.ephemeralContainers) || object.spec.ephemeralContainers.all(c, c.image == variables.approved)"
      message: "CH045 ephemeral image must match the reviewed reference"
```

Each all expression checks every entry. The presence guards handle omitted optional lists. Ephemeral containers are added through a separate subresource, so matching pods alone is insufficient. This intentionally strict rule also rejects tag-plus-digest aliases and any injected sidecar with a different reference. Consider the impact on debugging, sidecars and updates to older Pods before using a similar rule.

Save `ch045-binding.yaml`.

```yaml
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: ch045-image-policy-binding
spec:
  policyName: ch045-image-policy
  validationActions: ["Warn", "Audit"]
  matchResources:
    namespaceSelector:
      matchLabels:
        kubernetes.io/metadata.name: ch045
```

```powershell
$template = Get-Content .\ch045-policy-template.yaml -Raw -ErrorAction Stop
if ([regex]::Matches($template, 'APPROVED_REFERENCE').Count -ne 1 -or
    $approved -cnotmatch '^docker[.]io/library/python@sha256:[0-9a-f]{64}$') { throw 'Check template and reference' }
$template.Replace('APPROVED_REFERENCE', $approved) | Set-Content .\ch045-policy.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch045Kubectl create --dry-run=server --validate=strict -f .\ch045-policy.yaml
$createdPolicy = Invoke-Ch045Kubectl create -f .\ch045-policy.yaml -o json | ConvertFrom-Json
$limit = (Get-Date).AddSeconds(90)
do {
    $policy = Invoke-Ch045Kubectl get $policyType $policyName -o json | ConvertFrom-Json
    if (!$createdPolicy.metadata.uid -or $policy.metadata.uid -ne $createdPolicy.metadata.uid -or
        $policy.metadata.deletionTimestamp -or $policy.metadata.generation -ne $createdPolicy.metadata.generation) {
        throw 'Policy replaced, terminating or changed during type checking'
    }
    $checked = $policy.status.observedGeneration -eq $policy.metadata.generation -and $null -ne $policy.status.typeChecking
    if ($checked) { break }
    Start-Sleep -Seconds 3
} while ((Get-Date) -lt $limit)
if (!$checked) { throw 'Type checking has not completed. Inspect policy status' }
if ($policy.status.typeChecking.expressionWarnings) {
    $policy.status.typeChecking.expressionWarnings
    throw 'Review CEL warnings before binding'
}
$policyUid = $policy.metadata.uid
$createdBinding = Invoke-Ch045Kubectl create -f .\ch045-binding.yaml -o json | ConvertFrom-Json
$bindingUid = $createdBinding.metadata.uid
$bindingGeneration = $createdBinding.metadata.generation
if (!$policyUid -or !$bindingUid) { throw 'Missing admission resource identity' }
```

Type checking provides diagnostics. A clean status cannot prove the expected decisions. A false validation follows the binding's actions. With failurePolicy Fail, evaluation errors also follow those actions. Ignore can skip evaluation errors but does not turn a false rule into a pass.

### Promote after verifying the warning

```powershell
$warningSeen = $false
$deadline = (Get-Date).AddSeconds(90)
do {
    $output = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch045 create --dry-run=server -f .\ch045-candidate.yaml 2>&1
    $code = $LASTEXITCODE
    $message = $output -join ' '
    if ($code -ne 0) { throw "Warning preflight failed. $message" }
    if ($message.Contains($policyName) -and $message.Contains($bindingName) -and
        $message.Contains('CH045 regular image') -and $message -match 'Warning:') {
        $message
        $warningSeen = $true
        break
    }
    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $deadline)
if (!$warningSeen) { throw 'Expected image warning missing. Do not promote.' }
```

Expect a successful dry run and the CH045 regular image warning. The loop allows up to 90 seconds for propagation. If it stops without confirming the warning, inspect the binding and namespace selector before retrying. Audit requests an audit annotation. Confirm capture only if you have access to an appropriate audit backend. Warn and Deny cannot share one binding's validationActions.

Promote the same binding only after the warning is confirmed. The patch checks the binding identity and resource version. Keep the policy unchanged throughout the test because the two objects cannot be updated atomically. Use a fresh Pod name so the admission request cannot become a no-op update.

```powershell
$PSNativeCommandArgumentPassing = 'Standard'
$currentPolicy = Invoke-Ch045Kubectl get $policyType $policyName -o json | ConvertFrom-Json
$currentBinding = Invoke-Ch045Kubectl get $bindingType $bindingName -o json | ConvertFrom-Json
if (!$policyUid -or !$bindingUid -or $currentPolicy.metadata.uid -ne $policyUid -or
    $currentPolicy.metadata.generation -ne $policy.metadata.generation -or
    $currentBinding.metadata.uid -ne $bindingUid -or $currentBinding.spec.policyName -ne $policyName -or
    $currentBinding.metadata.generation -ne $bindingGeneration -or
    $currentPolicy.metadata.deletionTimestamp -or $currentBinding.metadata.deletionTimestamp) {
    throw 'Policy or binding changed. Repeat the warning review.'
}
$promotion = @(
    @{op='test'; path='/metadata/uid'; value=$bindingUid}
    @{op='test'; path='/metadata/resourceVersion'; value=$currentBinding.metadata.resourceVersion}
    @{op='replace'; path='/spec/validationActions'; value=@('Deny','Audit')}
)
ConvertTo-Json -InputObject $promotion -Depth 5 | Set-Content .\promotion.json -Encoding utf8 -ErrorAction Stop
Invoke-Ch045Kubectl patch $bindingType $bindingName --type=json --patch-file .\promotion.json
Invoke-Ch045Kubectl get $bindingType $bindingName -o yaml
function Test-Ch045Denial($file, $reason) {
    $PSNativeCommandUseErrorActionPreference = $false
    $deadline = (Get-Date).AddSeconds(90)
    do {
        $output = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch045 create --dry-run=server -f $file 2>&1
        $code = $LASTEXITCODE
        $message = $output -join ' '
        if ($code -ne 0) {
            if (!$message.Contains($policyName) -or !$message.Contains($bindingName) -or
                !$message.Contains($reason) -or $message -notmatch 'denied request') {
                throw "Unexpected dry-run error. $message"
            }
            $message
            return
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    throw 'The expected policy denial was not confirmed within 90 seconds'
}
Test-Ch045Denial .\ch045-candidate.yaml 'CH045 regular image'
```

A successful dry run during propagation is inconclusive. The function retries successful responses for up to 90 seconds. If it times out, stop and inspect the live binding before repeating the check. An unrelated denial, a malformed manifest or a transport error cannot satisfy this test.

## 10. Lab 7 — Recover under both controls

A proposed replacement uses a mutable tag and fails admission. Preserve web-primary. Create a second Pod from the corrected input and keep the original denial case available for regression testing. Both the PSA and image controls must remain active.

```powershell
$replacement = $candidate.Replace('name: image-check','name: web-replacement').Replace($tag, $approved)
$replacement | Set-Content .\replacement.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch045Kubectl create --dry-run=server --validate=strict -f .\replacement.yaml -o yaml
```

Confirm the expected image, ServiceAccount, token settings, scratch volume and container security context. Then run the acceptance checks.

```powershell
Invoke-Ch045Kubectl create -f .\replacement.yaml
Invoke-Ch045Kubectl -n ch045 wait --for=condition=Ready pod/web-replacement --timeout=180s
Test-Ch045Web web-replacement
Test-Ch045Web web-primary
$currentPrimary = Invoke-Ch045Kubectl -n ch045 get pod web-primary -o jsonpath='{.metadata.uid}'
if ($currentPrimary -ne $primaryUid) { throw 'Primary Pod changed' }
Test-Ch045Restricted
Test-Ch045Denial .\ch045-candidate.yaml 'CH045 regular image'
Test-Ch045Boundary
Test-Ch045Client
Invoke-Ch045Kubectl get namespace ch045 --show-labels
Invoke-Ch045Kubectl get $bindingType $bindingName -o yaml
Invoke-Ch045Kubectl -n ch045 get 'rolebindings,pods' -o wide
```

Confirm the original revision pin, Restricted enforcement, Deny and Audit actions, and absence of excessive-binding. Record the identity of the control responsible for each rejection. A successful HTTP sample before and after recovery cannot prove uninterrupted service.

| Report item | Evidence |
|---|---|
| Identity | Separate ServiceAccounts, named read, rejected control read and rotation result |
| Excessive access | Before and after authorization reviews, binding removal and any gaps in audit history |
| Runtime | Primary UID, process controls, writable scratch path and response from both Pods |
| Admission | Independent PSA and VAP failures with the approved replacement accepted |
| Release | Reviewed digest, source, UTC timestamps, approval owner and unresolved provenance checks |
| Recovery | Observed user impact or limits of observation, elapsed time, prevention owner and cleanup outcome |

## 11. Cloud workload identity review

Cloud workload identity is a separate trust boundary from Kubernetes RBAC.

- **EKS:** validate IRSA or Pod Identity association, IAM trust, scope and credential refresh.
- **AKS:** validate OIDC issuer, federated credential, ServiceAccount annotation, Pod mutation and Azure RBAC.
- **GKE:** validate Workload Identity Federation principal mapping, metadata server and Google Cloud IAM.

This capstone's cloud review is **design-only** unless the cluster is configured with a cloud provider and the operator has authorized access. Never assume that `kubectl auth can-i` proves cloud IAM access. A cloud API `403` requires cloud audit and policy investigation.

## 12. Production security hardening checklist

- Dedicated ServiceAccounts per workload/security boundary.
- Minimal namespace-scoped RBAC with periodic review of all additive grants.
- No automatic API token mounts where unused.
- Short-lived projected tokens and safe rotation where needed.
- Restricted PSA with staged warn/audit rollout and pinned policy versions.
- Non-root UID, `allowPrivilegeEscalation: false`, dropped capabilities and RuntimeDefault seccomp.
- Read-only root filesystem with explicit writable mounts where compatible.
- Digest-pinned images, trusted registries, vulnerability scans and signature verification.
- Admission policies scoped and tested before enforcement. Avoid broad exceptions.
- Separate cloud IAM review and audit logging.
- CI rendering, policy testing and production canary deployment.
- Documented emergency response and rollback that preserves security controls.

## 13. Troubleshooting matrix

| Symptom | Likely cause | First check |
|---|---|---|
| `Forbidden` Kubernetes API | Authorization or admission | Subject, verb, namespace, all bindings |
| Unexpected Secret read | Additive RBAC grant | RoleBindings and ClusterRoleBindings |
| Token absent in Pod | Automatic mount disabled | Pod/ServiceAccount settings |
| `violates PodSecurity` | PSA Restricted | Namespace labels and Pod securityContext |
| Pod runtime permission error | UID/GID, read-only root | Pod events, volume permissions |
| Pod CREATE rejected by CEL | Image reference policy | VAP binding, message, rendered manifest |
| Deployment exists, no Pods | ReplicaSet Pod CREATE denied | ReplicaSet events |
| Cloud API `403` | Federation/IAM | Cloud trust, audit, role policy |
| ImagePullBackOff | Registry/digest/network | Pod events and image reference |

## 14. Production incident runbook

1. **Scope and impact:** identify cluster, namespace, workload, rollout, user-facing SLIs and security risk.
2. **Preserve evidence:** API errors, policy versions, RBAC grants, Pod spec, controller events and cloud audit references. Redact credentials.
3. **Classify:** authentication, authorization, admission, scheduling, image pull, runtime or cloud IAM.
4. **Contain:** freeze competing changes and prevent new overprivileged deployments without deleting healthy workloads.
5. **Remediate narrowly:** remove excessive bindings, correct securityContext and use approved image digests.
6. **Validate both directions:** legitimate application actions succeed and prohibited actions remain denied.
7. **Review external identity:** ensure no compromised token or cloud key remains valid after RBAC changes.
8. **Close:** timeline, impact, recovery duration against any agreed target, control failures, ownership, CI checks, access recertification and follow-up tests.

## 15. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, review outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch045)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch045Kubectl get nodes
$currentUid = Invoke-Ch045Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch045Kubectl get namespace ch045 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch045Kubectl get pods -A
Invoke-Ch045Kubectl -n ch045 get 'deployments,replicasets,pods'
$liveBinding = Invoke-Ch045Kubectl get $bindingType $bindingName -o json | ConvertFrom-Json
$livePolicy = Invoke-Ch045Kubectl get $policyType $policyName -o json | ConvertFrom-Json
if (!$bindingUid -or !$policyUid -or $liveBinding.metadata.uid -ne $bindingUid -or
    $livePolicy.metadata.uid -ne $policyUid -or $liveBinding.spec.policyName -ne $policyName) {
    throw 'Review admission object identities'
}
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
Invoke-Ch045Kubectl -n ch045 delete pod web-primary web-replacement diagnostic --timeout=120s
$remainingWork = @(Invoke-Ch045Kubectl -n ch045 get 'deployments,replicasets,pods' -o name)
if ($remainingWork.Count) { throw 'Check remaining workloads before unbinding' }
Invoke-Ch045Kubectl delete $bindingType $bindingName
Invoke-Ch045Kubectl delete $policyType $policyName
Invoke-Ch045Kubectl get $bindingType $bindingName --ignore-not-found -o name
Invoke-Ch045Kubectl get $policyType $policyName --ignore-not-found -o name
```

Expect no names from the final two queries. If a lab stopped early, reconcile the inventory against the objects actually created. Never delete a same-named policy of uncertain ownership. Delete only the verified disposable cluster.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch045-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch045 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch045') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Part 09 capstone acceptance checklist

- [ ] Chapter 041: RBAC overgrant reproduced, remediated and verified.
- [ ] Chapter 042: dedicated ServiceAccount and token-mount behavior verified.
- [ ] Chapter 043: Restricted PSA rejection and compliant security context demonstrated.
- [ ] Chapter 044: VAP image-reference denial demonstrated and limitations documented.
- [ ] Positive and negative authorization tests recorded.
- [ ] No bearer tokens, real Secrets or cloud credentials exposed.
- [ ] Image digest obtained from trusted source, not fabricated.
- [ ] Incident drill and recovery report completed.
- [ ] Lab cluster-scoped admission resources cleaned up safely.
- [ ] Independent technical review and actual execution completed before marking Lab Validated.

**Part 09 writing milestone:** Chapters 041–045 drafted. Documentation and offline checks complete. Live validation and independent technical review remain pending.

## 17. References

- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes ServiceAccounts](https://kubernetes.io/docs/concepts/security/service-accounts/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)
- [Kubernetes Images](https://kubernetes.io/docs/concepts/containers/images/)
- [Docker Buildx image inspection](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/)
- [Configure a security context](https://kubernetes.io/docs/tasks/configure-pod-container/security-context/)
- [Sigstore](https://docs.sigstore.dev/)

---

[← Previous · 044](044-admission-policies-and-image-security.md) · [Chapter index](../README.md) · [Next · Chapter 046 — Node Architecture, Kubelet and Node Conditions →](046-node-architecture-kubelet-and-node-conditions.md)
