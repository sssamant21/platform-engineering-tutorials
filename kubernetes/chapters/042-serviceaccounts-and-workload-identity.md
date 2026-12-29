# Chapter 042 — ServiceAccounts and Workload Identity

**Track:** Kubernetes Administration · **Part 09 — Kubernetes Security**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapter 041, kubectl, PowerShell 7.3+, kind and Docker Desktop. The cloud exercises are design reviews.

## 1. Production scenario

A workload accesses Kubernetes resources and a cloud secret manager. It currently uses a long-lived cloud access key stored in a Kubernetes Secret, and the application's Kubernetes ServiceAccount has broad API permissions. Security requires moving to short-lived workload identity while retaining only the minimum Kubernetes API access. During migration, a Pod fails with `403 Forbidden` from the cloud API. The team must distinguish cloud IAM, Kubernetes RBAC, token audience, identity federation and network errors.

### Learning objectives

1. Explain Kubernetes ServiceAccounts and default token behavior.
2. Understand TokenRequest, projected ServiceAccount tokens, audience and expiration.
3. Use least-privilege RBAC and disable unnecessary token mounts.
4. Validate in-Pod identity without logging credentials.
5. Explain AWS EKS Pod Identity/IRSA, AKS Workload Identity and GKE Workload Identity Federation.
6. Investigate cloud federation failures and credential-rotation edge cases.
7. Complete seven labs and a workload-identity migration acceptance exercise.

## 2. Two independent access decisions

A ServiceAccount is a namespaced Kubernetes identity. A Pod that omits serviceAccountName normally receives the namespace's default ServiceAccount. The name alone proves neither that a credential is available nor that an action is allowed.

| Question | Kubernetes API | Cloud API |
|---|---|---|
| How does the client obtain credentials? | In this lab, the kubelet projects a Pod-bound token | The provider SDK uses its configured federation, agent or metadata path |
| Who authenticates the caller? | Kubernetes API server | Cloud identity service and target API |
| Who permits the action? | Configured Kubernetes authorizers, including RBAC | Provider IAM and applicable resource policies |
| What proves access? | Server-reported identity and a specific API request | Verified cloud principal, resource operation and audit evidence |

The Kubernetes name in this lab is `system:serviceaccount:ch042:app-reader`. A Kubernetes grant to read one ConfigMap cannot grant access to a cloud secret manager.

## 3. Token lifecycle and security model

The ServiceAccount admission controller normally arranges a projected API credential for a Pod. The Pod's explicit automountServiceAccountToken setting takes precedence over the ServiceAccount's setting. Disabling automatic mounting leaves RBAC grants intact and still allows an explicitly configured projection.

The kubelet uses the TokenRequest API for a projected ServiceAccount token. The **audience** identifies the intended recipient. Omitting audience in this exercise requests the cluster's API default. A DNS name used to reach a server is not a reliable way to infer its accepted audience.

The requested lifetime can differ from the issued lifetime. For a projected token the minimum request is 600 seconds. The kubelet normally starts refreshing after 80% of the lifetime or 24 hours, whichever comes first. Reopen the file for fresh requests or use a rotation-aware client. A subPath mount misses normal volume updates. Neither copying a token into an environment variable nor reading it just once supports rotation.

Pod-bound tokens are tied to the referenced object for Kubernetes validation. An external verifier doing offline validation may accept a token until expiry despite Pod deletion. Cloud credentials already exchanged have their own lifetimes. Avoid long-lived ServiceAccount token Secrets.

## 4. Lab setup

Use a new local cluster. The lab operator needs permission to create namespaced resources, impersonate the ServiceAccount and its standard groups, and exec into the disposable Pods. Do not grant these privileges to the application. Keep tokens, kubeconfig contents, authorization headers and raw API responses out of evidence.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch042') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch042 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch042 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch042-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch042Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch042 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch042Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch042Kubectl get nodes -o wide
Invoke-Ch042Kubectl version
$clusterUid = Invoke-Ch042Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch042`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch042-control-plane'
$inventory = Invoke-Ch042Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch042Kubectl create namespace ch042
$nsUid = Invoke-Ch042Kubectl get namespace ch042 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

## 5. Lab 1 — Create a dedicated ServiceAccount with least-privilege RBAC

Save `ch042-identity.yaml`:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: app-reader
  namespace: ch042
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: configmap-reader
  namespace: ch042
rules:
  - apiGroups: [""]
    resources: ["configmaps"]
    resourceNames: ["app-settings"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: app-reader-configmap-reader
  namespace: ch042
subjects:
  - kind: ServiceAccount
    name: app-reader
    namespace: ch042
roleRef:
  kind: Role
  name: configmap-reader
  apiGroup: rbac.authorization.k8s.io
```

Create two synthetic ConfigMaps as the operator. Both exist so a missing object cannot explain the negative test.

```powershell
Invoke-Ch042Kubectl create -f .\ch042-identity.yaml
$accountUid = Invoke-Ch042Kubectl -n ch042 get serviceaccount app-reader -o jsonpath='{.metadata.uid}'
if (!$accountUid) { throw 'Missing reader UID' }
Invoke-Ch042Kubectl -n ch042 create configmap app-settings --from-literal=mode=lab
Invoke-Ch042Kubectl -n ch042 create configmap other-settings --from-literal=mode=control
Invoke-Ch042Kubectl -n ch042 describe role configmap-reader
Invoke-Ch042Kubectl -n ch042 describe rolebinding app-reader-configmap-reader
```

The Role grants only get on app-settings. Listing ConfigMaps could disclose unrelated configuration. The binding connects this particular ServiceAccount to the Role.

## 6. Lab 2 — Predict the authorization results

Use Chapter 041's group-aware checks. Verify the returned username and groups before continuing. A failed impersonation request says nothing about the reader's permissions.

```powershell
$sa = 'system:serviceaccount:ch042:app-reader'
$reader = @("--as=$sa", '--as-group=system:authenticated',
            '--as-group=system:serviceaccounts', '--as-group=system:serviceaccounts:ch042')
Invoke-Ch042Kubectl auth whoami @reader
```

Confirm the username and all three groups. An impersonation error concerns the operator. Stop if the identity differs. The next helper treats an explicit negative answer separately from a failed API request. It accepts an optional explanation after the answer and leaves diagnostic errors visible.

```powershell
function Test-Ch042Access($expected, $verb, $resource, $ns = 'ch042', $subresource = '') {
    $PSNativeCommandUseErrorActionPreference = $false
    $extra = @()
    if ($subresource) { $extra = @("--subresource=$subresource") }
    $answer = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch042 auth can-i $verb $resource -n $ns @reader @extra
    $code = $LASTEXITCODE
    $line = ($answer -join ' ').Trim()
    $allowed = $code -eq 0 -and $line -match '^yes(\s|$)'
    $denied = $code -eq 1 -and $line -match '^no(\s|$)'
    if (!(($expected -eq 'yes' -and $allowed) -or ($expected -eq 'no' -and $denied))) {
        throw "Unexpected review for $verb $resource $subresource in $ns (exit $code, $line)"
    }
    "$ns $verb $resource $subresource => $line"
}
Test-Ch042Access yes get configmaps/app-settings
Test-Ch042Access no get configmaps/other-settings
Test-Ch042Access no list configmaps
Test-Ch042Access no get secrets
Test-Ch042Access no list secrets
Test-Ch042Access no watch secrets
Test-Ch042Access no get pods/projected-token ch042 exec
Test-Ch042Access no create pods/projected-token ch042 exec
Test-Ch042Access no delete pods
Test-Ch042Access no get configmaps/app-settings default
```

These reviews predict authorization. They do not validate token delivery, DNS, TLS or a live request from the Pod. Check additional bindings if a denial unexpectedly succeeds.

## 7. Lab 3 — Check the TokenRequest permission boundary

The relevant authorization is **create on the token subresource of a ServiceAccount**. Check the named account as both operator and workload. No bearer token needs to pass through PowerShell.

```powershell
Invoke-Ch042Kubectl auth can-i create serviceaccounts/app-reader --subresource=token -n ch042
Test-Ch042Access no create serviceaccounts/app-reader ch042 token
```

The operator in this kind lab should receive yes. The workload should receive no. The kubelet can still request Pod-bound credentials on the workload's behalf. Lab 4 exercises that delivery path. Never grant the application token creation merely to enable ordinary projection.

## 8. Lab 4 — Compare inherited, automatic and explicit mounts

Save `ch042-pods.yaml`. The first Pod inherits false from the ServiceAccount. The second overrides it. The third requests only an explicit projection for the client. The root CA comes from the namespace's kube-root-ca.crt ConfigMap, independently of the reader's API permissions.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: no-auto-token
  namespace: ch042
spec:
  serviceAccountName: app-reader
  containers:
    - name: app
      image: python:3.12-alpine
      command: ["sleep", "10800"]
---
apiVersion: v1
kind: Pod
metadata:
  name: auto-token
  namespace: ch042
spec:
  serviceAccountName: app-reader
  automountServiceAccountToken: true
  containers:
    - name: app
      image: python:3.12-alpine
      command: ["sleep", "10800"]
---
apiVersion: v1
kind: Pod
metadata:
  name: projected-token
  namespace: ch042
spec:
  serviceAccountName: app-reader
  automountServiceAccountToken: false
  containers:
    - name: app
      image: python:3.12-alpine
      command: ["sleep", "10800"]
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
Invoke-Ch042Kubectl -n ch042 get configmap kube-root-ca.crt -o name
Invoke-Ch042Kubectl create -f .\ch042-pods.yaml
Invoke-Ch042Kubectl -n ch042 wait --for=condition=Ready pod/no-auto-token pod/auto-token pod/projected-token --timeout=180s
Invoke-Ch042Kubectl -n ch042 exec no-auto-token -c app '--' sh -c 'test ! -e /var/run/secrets/kubernetes.io/serviceaccount/token'
Invoke-Ch042Kubectl -n ch042 exec auto-token -c app '--' sh -c 'test -s /var/run/secrets/kubernetes.io/serviceaccount/token'
Invoke-Ch042Kubectl -n ch042 exec projected-token -c app '--' sh -c 'test ! -e /var/run/secrets/kubernetes.io/serviceaccount/token && test -s /var/run/workload-identity/token && test -s /var/run/workload-identity/ca.crt'
```

All three file checks should exit silently with success. No file check establishes what the API server will accept. Record the resolved image IDs because the lab tag is mutable.

```powershell
Invoke-Ch042Kubectl -n ch042 get pods -o 'custom-columns=NAME:.metadata.name,SA:.spec.serviceAccountName,IMAGE:.status.containerStatuses[*].imageID'
```

## 9. Lab 5 — Verify identity, access and rotation inside the Pod

Save `verify.py` locally. It sends requests only to the Kubernetes Service over verified TLS, follows no redirects and reports no response bodies. The SelfSubjectReview endpoint returns the authenticated identity. A standard kind cluster permits authenticated users to create this review. If it is denied, investigate the cluster policy separately from the ConfigMap rule.

```python
import http.client
import json
from pathlib import Path
import ssl
import sys
import time

ROOT = Path("/var/run/workload-identity")
EXPECTED = "system:serviceaccount:ch042:app-reader"


def read_token():
    value = (ROOT / "token").read_text().strip()
    if not value:
        raise ValueError("empty projection")
    return value


def request(token, method, path, expected, payload=None):
    ctx = ssl.create_default_context(cafile=str(ROOT / "ca.crt"))
    conn = http.client.HTTPSConnection("kubernetes.default.svc", timeout=10, context=ctx)
    try:
        headers = {"Authorization": "Bearer " + token}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload)
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        if response.status not in (expected if isinstance(expected, tuple) else (expected,)):
            raise SystemExit(f"{method} {path} returned {response.status}, expected {expected}")
        return json.load(response) if expected != 403 else None
    finally:
        conn.close()


def verify(token):
    review = request(token, "POST", "/apis/authentication.k8s.io/v1/selfsubjectreviews", (200, 201),
                     {"apiVersion": "authentication.k8s.io/v1", "kind": "SelfSubjectReview"})
    user = review["status"]["userInfo"]
    groups = {"system:authenticated", "system:serviceaccounts", "system:serviceaccounts:ch042"}
    if (user["username"] != EXPECTED or not account_uid or user.get("uid") != account_uid
            or not groups.issubset(user.get("groups", []))):
        raise SystemExit("Unexpected API identity")
    base = "/api/v1/namespaces/ch042/configmaps/"
    if request(token, "GET", base + "app-settings", 200)["data"]["mode"] != "lab":
        raise SystemExit("Unexpected configuration")
    request(token, "GET", base + "other-settings", 403)
    print("Identity matched, allowed read 200, control read 403", flush=True)


def observe_rotation(original):
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        time.sleep(min(15, max(0, deadline - time.monotonic())))
        if time.monotonic() >= deadline:
            break
        candidate = read_token()
        if time.monotonic() >= deadline:
            break
        if candidate != original:
            verify(candidate)
            print("Changed token observed and access rechecked")
            return
    raise SystemExit("No token change observed within 15 minutes")


if __name__ == "__main__":
    try:
        account_uid = sys.argv[1]
        initial = read_token()
        verify(initial)
        if sys.argv[2:] == ["rotate"]:
            observe_rotation(initial)
    except Exception as error:
        raise SystemExit("Check failed: " + type(error).__name__) from None
```

Stream this reviewed script through standard input. Use the explicit kubeconfig directly for piped input because the earlier wrapper does not forward pipeline data.

```powershell
$scriptText = Get-Content .\verify.py -Raw -ErrorAction Stop
$scriptText | kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch042 -n ch042 exec -i projected-token -c app -- python - $accountUid
if ($LASTEXITCODE -ne 0) { throw 'Inspect the identity or access failure' }
```

Pass the original ServiceAccount UID as a non-secret argument. Recreating an account with the same name preserves the username but changes its UID. Expect the reader name, UID and required groups check to pass, HTTP 200 for app-settings and 403 for other-settings. A 401 points to authentication. A 403 for the first read requires investigation of effective access. Never disable certificate verification to fix a CA or hostname error.

Run the longer observation in the same session. The process compares the previous and current token in memory without displaying either. It repeats the identity and access tests after a change.

```powershell
$scriptText | kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch042 -n ch042 exec -i projected-token -c app -- python - $accountUid rotate
if ($LASTEXITCODE -ne 0) { throw 'Rotation remains unverified' }
```

Each short verification round uses one in-memory token for all three requests. The 15-minute limit covers detection. The subsequent API checks can finish later. A timeout is inconclusive. Inspect the requested lifetime, actual Pod continuity and kubelet events. A change followed by successful reads demonstrates refresh for this client. It cannot establish that a separate SDK refreshes its credentials or that the prior token has expired.

## 10. Lab 6 — Simulated workload identity federation design

No cloud credentials are needed for this design lab. Write a mapping table for a hypothetical application:

| Layer | Example | Verification |
|---|---|---|
| Kubernetes namespace | ch042 | Namespace exists |
| Kubernetes ServiceAccount | app-reader | Pod uses expected identity |
| OIDC issuer where applicable | Cluster-specific issuer URL | Matches cloud trust configuration |
| Token audience | Provider-required audience | Matches federation configuration |
| Cloud role/identity | Dedicated least-privilege role | Trust and permissions reviewed |
| Cloud resource | One secret or bucket prefix | Access policy narrowly scoped |
| Application SDK | Default credential chain | Refreshes credentials without static keys |

**Expected:** each trust boundary and owner is documented. Choose one provider path from section 12. Mark inapplicable fields and record how you would obtain each value. Use no real credentials.

## 11. Lab 7 — Workload identity failure investigation

Simulated incident: a Pod can start but its cloud API request returns `403`. Distinguish four classes of failures:

1. **Kubernetes identity:** wrong ServiceAccount, wrong namespace or Pod mutation missing.
2. **Federation:** issuer, subject or audience does not match cloud trust.
3. **Cloud authorization:** identity exchange succeeds but IAM policy denies the resource/action.
4. **Runtime/network:** token refresh, SDK configuration, DNS, proxy, endpoint or clock skew.

Collect only the identity and projection metadata needed for diagnosis.

```powershell
Invoke-Ch042Kubectl -n ch042 get pods -o 'custom-columns=NAME:.metadata.name,SA:.spec.serviceAccountName'
$pod = Invoke-Ch042Kubectl -n ch042 get pod projected-token -o json | ConvertFrom-Json
$volume = $pod.spec.volumes | Where-Object { $_.name -eq 'api-identity' }
$volume.projected.sources | ForEach-Object { $_.serviceAccountToken } | Select-Object path,expirationSeconds,audience
Test-Ch042Access no get secrets
Test-Ch042Access no list secrets
Test-Ch042Access no watch secrets
Test-Ch042Access no get pods/projected-token ch042 exec
Test-Ch042Access no create pods/projected-token ch042 exec
Invoke-Ch042Kubectl -n ch042 get events --sort-by=.metadata.creationTimestamp
```

The lab requests 600 seconds. An omitted audience uses the API default. Record the failing endpoint and request ID, then match them to sanitized provider logs. If exchange succeeded but the resource request was denied, verify which principal the SDK actually selected before changing a policy. If a static key was selected, a successful resource call may conceal broken federation.

**Acceptance exercise** — A canary can read app-settings. Its cloud audit event shows the old static-key principal accessing the intended resource. Has migration succeeded? No. The Kubernetes read validates the local path only. Remove the old credential source from the isolated canary, verify the intended cloud principal and repeat the resource operation across refresh before expanding the rollout.

## 12. Cloud provider integration patterns

### AWS EKS

**IRSA** associates a Kubernetes ServiceAccount with an IAM role through the cluster OIDC provider and a trust policy restricted by issuer, subject and audience. Supported AWS SDKs exchange the projected token for temporary credentials. Validate the IAM role annotation, OIDC provider, trust policy and SDK credential chain.

**EKS Pod Identity** uses an EKS-managed Pod Identity association and agent-based credential delivery, with a different trust mechanism from IRSA. Verify the cluster, namespace and ServiceAccount association, node agent availability, SDK compatibility and IAM permissions. EKS Auto Mode manages the agent for you. Do not assume IRSA and Pod Identity are configured identically.

### Azure AKS

**Microsoft Entra Workload ID** federates a Kubernetes ServiceAccount token to an Entra application or managed identity. Verify the AKS OIDC issuer, federated identity credential subject/audience, ServiceAccount client-ID annotation, required Pod template label `azure.workload.identity/use: "true"` for workload identity mutation and Azure RBAC on the target resource.

### Google GKE

**Workload Identity Federation for GKE** maps Kubernetes workloads to Google Cloud identities and IAM permissions. Depending on the access model, permissions may be granted to a Kubernetes principal directly or through IAM ServiceAccount impersonation. Verify workload identity pool configuration, principal mapping, metadata server availability and resource IAM grants.

All provider configurations are version- and environment-dependent. Follow your organization's supported implementation and test in a nonproduction account first.

## 13. Migrate from a static key to workload identity

1. Inventory every consumer of the static cloud credential, including CronJobs, sidecars and rollback versions.
2. Define the minimum required cloud actions and resource scope.
3. Create a dedicated Kubernetes ServiceAccount and cloud identity trust configuration.
4. Deploy one isolated canary using a supported SDK without the old key. Check for unintended fallback to a node identity or other credential source.
5. Verify token exchange, cloud API access, audit identity and refresh across credential expiry.
6. Migrate remaining consumers gradually. Monitor error rate, latency and auth failures.
7. Confirm no consumers depend on the static key, including scheduled and infrequent jobs.
8. Revoke and delete the old cloud key at the authority. Remove Kubernetes Secret references and CI variables.
9. Review audit trails for unexpected old-key use and record change evidence.

**Rollback:** before old-key revocation, restore a known-good configuration only under approved controls. After revocation, rolling back a Deployment alone will not restore the old key. Fix federation or rotate forward. Avoid re-enabling a compromised key.

## 14. Troubleshooting matrix

| Symptom | Likely cause | Action |
|---|---|---|
| Kubernetes API 401 | Invalid/expired token, wrong audience | Check issuer, audience and refresh |
| Kubernetes API 403 | Authorization denial or applicable admission policy | Identify the caller, API verb, authorizers and rejection details |
| Cloud token exchange fails | OIDC trust mismatch | Check issuer, subject and audience |
| Cloud API 403 | Cloud IAM denies action | Inspect cloud policy and audit |
| Pod lacks token projection | ServiceAccount/Pod mount config | Inspect Pod spec and mutation |
| Token refresh failures | Client caches expired token | Use supported refresh-capable SDK |
| Works in one namespace | Subject trust is namespace-specific | Verify subject string |
| EKS Pod Identity unavailable | Agent/association issue | Inspect association and agent |
| AKS federation unavailable | Missing label/annotation/federated credential | Inspect Pod and Entra setup |
| GKE permission denied | Wrong principal binding or metadata setup | Inspect Workload Identity and IAM |

## 15. Security best practices

- Prefer short-lived identity over static cloud access keys.
- Use a dedicated ServiceAccount per workload or security boundary.
- Disable automatic Kubernetes API token mounting where unnecessary.
- Limit projected token audiences to intended relying parties.
- Minimize Kubernetes RBAC and cloud IAM independently.
- Avoid `get secrets`, Pod exec, ServiceAccount token creation and broad IAM grants without justification.
- Never log bearer tokens, JWTs, temporary credentials or decoded token claims that contain sensitive context.
- Review provider trust subject/issuer/audience precisely. Avoid wildcard trust.
- Use cloud audit logging and Kubernetes audit policy to detect unusual identity use.
- Validate token refresh, application restart and provider outages before production migration.
- Treat cloud identity association changes as security-sensitive infrastructure changes.

## 16. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, review outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch042)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch042Kubectl get nodes
$currentUid = Invoke-Ch042Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch042Kubectl get namespace ch042 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch042Kubectl get pods -A
Invoke-Ch042Kubectl -n ch042 get 'serviceaccounts,roles,rolebindings'
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch042-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch042 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch042') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 17. Acceptance checklist

- [ ] ServiceAccount created with explicit token-mount behavior.
- [ ] RBAC allowed/denied actions verified.
- [ ] TokenRequest subresource checked without exporting a credential.
- [ ] Pods with and without automatic token mounts compared.
- [ ] Server-reported identity, allowed read and denied control read verified.
- [ ] Token change observed and both reads repeated successfully.
- [ ] Audience, expiry and refresh semantics explained.
- [ ] EKS, AKS and GKE federation trust boundaries documented.
- [ ] Cloud 403 and Kubernetes 403 failure modes distinguished.
- [ ] Static-key migration and revocation plan documented.
- [ ] Runtime lab validation and independent technical review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 18. References

- [Kubernetes ServiceAccounts](https://kubernetes.io/docs/concepts/security/service-accounts/)
- [ServiceAccount Token Projection](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/)
- [Projected volume sources](https://kubernetes.io/docs/concepts/storage/projected-volumes/)
- [ServiceAccount administration](https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/)
- [Kubernetes authentication and SelfSubjectReview](https://kubernetes.io/docs/reference/access-authn-authz/authentication/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Amazon EKS Pod Identities](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [IAM Roles for Service Accounts](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)
- [Azure Workload Identity](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)

---

[← Previous · 041](041-kubernetes-authentication-and-rbac.md) · [Chapter index](../README.md) · [Next · Chapter 043 — Pod Security Standards and Security Contexts →](043-pod-security-standards-and-security-contexts.md)
