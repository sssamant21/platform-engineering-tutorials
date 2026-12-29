# Chapter 041 — Kubernetes Authentication and RBAC

**Track:** Kubernetes Administration · **Part 09 — Kubernetes Security**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers, Kubernetes administrators  
**Prerequisites:** Chapters 011–015, 036–040; kubectl, PowerShell 7.3+, Docker Desktop, kind, isolated cluster with permissions to manage RBAC and impersonate lab identities

## 1. Production scenario

An application team reports `Forbidden` errors when reading Pod logs, while a service account in the same namespace can unexpectedly list Secrets. During incident response, the SRE must identify the authenticated principal, trace authorization grants, restore only the required access and eliminate excessive permissions without interrupting other workloads.

This chapter teaches how Kubernetes API authentication, authorization and admission interact, with a reproducible least-privilege lab. **RBAC permissions are additive**. A narrow Role does not override permissions granted by another RoleBinding or ClusterRoleBinding.

### Learning objectives

1. Explain Kubernetes authentication, authorization and admission.
2. Distinguish human identities, groups and workload ServiceAccounts.
3. Create namespaced Roles and ClusterRoles with scoped permissions.
4. Bind roles to subjects and validate access with `kubectl auth can-i`.
5. Investigate Forbidden responses and effective permissions.
6. Detect excessive Secret access and safely remove the offending binding.
7. Produce a production RBAC review and incident-response acceptance report.

## 2. How the API server evaluates a request

Consider a reader running `kubectl logs log-source -n ch041`. The client can fetch the Pod before requesting its log stream. Each API request has its own authorization decision.

| Stage | Question | What to check |
|---|---|---|
| Connection | Can the client reach and verify the API server? | Endpoint, network and trusted CA |
| Authentication | Which identity did the server establish? | Username, groups and credential source |
| Authorization | May this identity perform this action? | Verb, API group, resource, subresource, name and namespace |
| Admission | Is an applicable operation acceptable to cluster policy? | Admission plugin or webhook response for writes and certain connection requests |

Ordinary object reads bypass admission. A successful authorization review cannot guarantee that a write passes admission, an object exists or a log backend is available. Invalid credentials commonly produce HTTP 401. An authorization denial commonly produces HTTP 403. If anonymous access is enabled, an unauthenticated request can be assigned an anonymous identity and then denied. Read the response details.

## 3. RBAC objects and scope

| Resource | Scope | Purpose |
|---|---|---|
| Role | Namespace | Rules for resources in one namespace |
| ClusterRole | Cluster | Rules reusable across namespaces or for cluster-scoped resources |
| RoleBinding | Namespace | Grants a Role or ClusterRole within a namespace |
| ClusterRoleBinding | Cluster | Grants a ClusterRole across the cluster |
| ServiceAccount | Namespace | Workload identity represented to Kubernetes API |

A RoleBinding can reference a Role in its own namespace or a ClusterRole. It grants only applicable namespaced permissions there. A ClusterRoleBinding extends the referenced rules across the cluster. A ClusterRole alone grants nothing. A ServiceAccount is a subject that can receive grants.

Read a rule as a set of combinations. Every verb applies to every listed resource for the selected API groups. The core group is written as `""`. Deployments belong to `apps`. The rule for reading logs uses resource `pods/log` and verb `get`. In a kubectl access review, express that subresource with `--subresource=log`. Non-resource URL rules belong in a ClusterRole and need a cluster-wide binding.

RBAC combines matching grants without explicit deny rules. Other configured authorizers can also affect decisions. A successful check alone does not identify the binding responsible.

## 4. Lab safety and prerequisites

Use a fresh local kind cluster with its own kubeconfig. The operator needs administrative access inside this disposable cluster, including permission to impersonate the reader and its groups. The exercise creates one temporary ClusterRole and no ClusterRoleBinding. Never change provider-managed roles or enable impersonation on a shared cluster for this lab.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch041') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch041 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch041 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch041-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch041Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch041 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch041Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch041Kubectl get nodes -o wide
Invoke-Ch041Kubectl version
$clusterUid = Invoke-Ch041Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch041`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch041-control-plane'
$inventory = Invoke-Ch041Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch041Kubectl create namespace ch041
$nsUid = Invoke-Ch041Kubectl get namespace ch041 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

## 5. Lab 1 — Identify the operator

```powershell
Invoke-Ch041Kubectl auth whoami
Invoke-Ch041Kubectl auth can-i create roles.rbac.authorization.k8s.io -n ch041
Invoke-Ch041Kubectl auth can-i create rolebindings.rbac.authorization.k8s.io -n ch041
Invoke-Ch041Kubectl auth can-i create clusterroles.rbac.authorization.k8s.io
```

The context selects a client configuration. The API server reports the resulting identity. Record the context, server version and sanitized operator identity. Never paste kubeconfig contents or tokens into evidence. Stop on a failed prerequisite. The ability to create an RBAC object does not by itself permit granting arbitrary privileges.

## 6. Lab 2 — Establish the baseline reader

The reader needs Pod inspection and, later, logs from one diagnostic Pod. Start with Pod access alone. Save `ch041-reader.yaml` in the current lab directory.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: incident-reader
  namespace: ch041
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: pod-observer
  namespace: ch041
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: incident-reader-pod-observer
  namespace: ch041
subjects:
  - kind: ServiceAccount
    name: incident-reader
    namespace: ch041
roleRef:
  kind: Role
  name: pod-observer
  apiGroup: rbac.authorization.k8s.io
```

```powershell
Invoke-Ch041Kubectl create -f .\ch041-reader.yaml
Invoke-Ch041Kubectl -n ch041 describe role pod-observer
Invoke-Ch041Kubectl -n ch041 describe rolebinding incident-reader-pod-observer
```

Follow the binding from subject to roleRef and then to the rules. The subject namespace identifies the ServiceAccount. The binding namespace identifies where permissions apply. Disabling token automount changes Pod defaults. It does not revoke permissions or prevent authorized impersonation.

## 7. Lab 3 — Test effective permissions

Supply the standard authenticated ServiceAccount groups explicitly. Verify the identity before interpreting a denial. Impersonation evaluates permissions without proving that an actual workload can obtain or present a valid token.

```powershell
$sa = 'system:serviceaccount:ch041:incident-reader'
$reader = @("--as=$sa", '--as-group=system:authenticated',
            '--as-group=system:serviceaccounts', '--as-group=system:serviceaccounts:ch041')
Invoke-Ch041Kubectl auth whoami @reader
```

Confirm the username and all three groups. An impersonation error concerns the operator. Stop if the identity differs. The next helper treats an explicit negative answer separately from a failed API request. It accepts an optional explanation after the answer and leaves diagnostic errors visible.

```powershell
function Test-Ch041Access($expected, $verb, $resource, $ns = 'ch041', $subresource = '') {
    $PSNativeCommandUseErrorActionPreference = $false
    $extra = @()
    if ($subresource) { $extra = @("--subresource=$subresource") }
    $answer = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch041 auth can-i $verb $resource -n $ns @reader @extra
    $code = $LASTEXITCODE
    $line = ($answer -join ' ').Trim()
    $allowed = $code -eq 0 -and $line -match '^yes(\s|$)'
    $denied = $code -eq 1 -and $line -match '^no(\s|$)'
    if (!(($expected -eq 'yes' -and $allowed) -or ($expected -eq 'no' -and $denied))) {
        throw "Unexpected review for $verb $resource $subresource in $ns (exit $code, $line)"
    }
    "$ns $verb $resource $subresource => $line"
}
Test-Ch041Access yes get pods/log-source
Test-Ch041Access yes list pods
Test-Ch041Access no get pods/log-source ch041 log
Test-Ch041Access no delete pods/log-source
Test-Ch041Access no list secrets
Test-Ch041Access no list pods default
```

Here `pods/log-source` means resource type and object name. The separate log argument selects the subresource. The Pod need not exist for these checks. An access review asks about an operation without performing it. If results differ, inspect other grants and verify the target identity before proceeding.

## 8. Lab 4 — Reproduce and repair a Forbidden log request

Create a diagnostic Pod as the operator. It emits a single safe marker and uses no Kubernetes credentials. Save `ch041-source.yaml`.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: log-source
  namespace: ch041
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  containers:
    - name: source
      image: busybox:1.36.1
      command: ["sh", "-c", "echo ch041-log-ready && sleep 7200"]
```

```powershell
Invoke-Ch041Kubectl create -f .\ch041-source.yaml
Invoke-Ch041Kubectl -n ch041 wait --for=condition=Ready pod/log-source --timeout=180s
Invoke-Ch041Kubectl -n ch041 get pod log-source @reader
Invoke-Ch041Kubectl -n ch041 logs log-source
```

The operator should see the marker. Run the same log read as the reader. Check the exit code and the standard English API diagnostic together. A failure to impersonate the reader or reach the server cannot establish a log denial.

```powershell
$PSNativeCommandUseErrorActionPreference = $false
$result = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch041 -n ch041 logs log-source @reader 2>&1
$exitCode = $LASTEXITCODE
$errorText = $result -join ' '
if ($exitCode -ne 1 -or !$errorText.Contains('Forbidden') -or !$errorText.Contains($sa) -or
    !$errorText.Contains('pods/log') -or !$errorText.Contains('cannot get')) {
    throw 'Expected the reader to be forbidden from getting pods/log. Inspect the response before changing RBAC.'
}
$errorText
```

Proceed only if the server identifies incident-reader and denies get on pods/log in ch041. A missing Pod, connection error or failure to impersonate is a different problem. Confirm the original Role grants only Pod reads. Save the approved temporary log grant as `ch041-logs.yaml`.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: diagnostic-log
  namespace: ch041
rules:
  - apiGroups: [""]
    resources: ["pods/log"]
    resourceNames: ["log-source"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: incident-reader-log
  namespace: ch041
subjects:
  - kind: ServiceAccount
    name: incident-reader
    namespace: ch041
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: diagnostic-log
```

```powershell
Invoke-Ch041Kubectl create -f .\ch041-logs.yaml
Test-Ch041Access yes get pods/log-source ch041 log
Test-Ch041Access no get pods/other ch041 log
Invoke-Ch041Kubectl -n ch041 logs log-source @reader
```

Expect ch041-log-ready from the reader. The second check verifies the name boundary without creating another Pod. This rule follows the name even if the Pod is recreated with a different UID. Remove the grant when the incident ends. Logs and Pod specs can contain sensitive data.

## 9. Lab 5 — Bind a reusable ClusterRole in one namespace

A built-in aggregated role such as view can vary across clusters. Use a dedicated ClusterRole with one rule so that each change has a predictable scope. Save `ch041-config.yaml`.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: ch041-config-reader
rules:
  - apiGroups: [""]
    resources: ["configmaps"]
    verbs: ["list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: incident-reader-config
  namespace: ch041
subjects:
  - kind: ServiceAccount
    name: incident-reader
    namespace: ch041
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: ch041-config-reader
```

```powershell
Test-Ch041Access no list configmaps
Invoke-Ch041Kubectl create -f .\ch041-config.yaml
Test-Ch041Access yes list configmaps
Test-Ch041Access no list configmaps default
Test-Ch041Access no list secrets
Invoke-Ch041Kubectl -n ch041 delete rolebinding incident-reader-config
Test-Ch041Access no list configmaps
Invoke-Ch041Kubectl delete clusterrole ch041-config-reader
```

The same list operation changes from denied to allowed and back in ch041. The default namespace stays outside the binding. Removing only the binding first isolates the effect of the grant. A namespace deletion alone would leave the ClusterRole behind.

## 10. Lab 6 — Find and remove an excessive grant

Use only this fresh lab namespace with no real credentials. Do not create tokens or run the diagnostic Pod as the reader. A Secret list response can include every value in the namespace. Use authorization reviews only. Never retrieve the Secrets for this exercise.

Save `ch041-excessive.yaml`:

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: excessive-secret-reader
  namespace: ch041
rules:
  - apiGroups: [""]
    resources: ["secrets"]
    verbs: ["list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: accidental-secret-grant
  namespace: ch041
subjects:
  - kind: ServiceAccount
    name: incident-reader
    namespace: ch041
roleRef:
  kind: Role
  name: excessive-secret-reader
  apiGroup: rbac.authorization.k8s.io
```

Confirm all three sensitive operations are initially denied. Keep the temporary grant short. The finally block attempts removal even if a review fails. If creation partially succeeds or cleanup fails, inspect the named resources immediately and remove any remaining lab binding before continuing.

```powershell
Test-Ch041Access no get secrets
Test-Ch041Access no list secrets
Test-Ch041Access no watch secrets
try {
    Invoke-Ch041Kubectl create -f .\ch041-excessive.yaml
    Invoke-Ch041Kubectl -n ch041 describe rolebinding accidental-secret-grant
    Invoke-Ch041Kubectl -n ch041 describe role excessive-secret-reader
    Test-Ch041Access yes list secrets
    Test-Ch041Access no get secrets
    Test-Ch041Access no watch secrets
} finally {
    Invoke-Ch041Kubectl -n ch041 delete rolebinding accidental-secret-grant --ignore-not-found
}
Test-Ch041Access no list secrets
Test-Ch041Access yes get pods/log-source ch041 log
Invoke-Ch041Kubectl -n ch041 delete role excessive-secret-reader
```

Explain why a denied get still left Secret data exposed during the exercise. The list operation can return complete objects. Narrowing pod-observer would leave the additional binding intact. In production, review audit evidence for actual reads and follow incident procedures for any suspected disclosure.

## 11. Lab 7 — Audit the final state

Review the applicable namespaces and cluster-wide grants as the operator. Match subjects by exact username, ServiceAccount name and namespace, and all group memberships. Resolve every matching roleRef to its current rules. Inspect aggregation and other configured authorizers if the observed decisions differ.

```powershell
Invoke-Ch041Kubectl -n ch041 get 'roles,rolebindings' -o yaml
Invoke-Ch041Kubectl -n default get rolebindings -o yaml
Invoke-Ch041Kubectl get clusterrolebindings -o yaml
Test-Ch041Access yes get pods/log-source
Test-Ch041Access yes get pods/log-source ch041 log
Test-Ch041Access no get pods/other ch041 log
Test-Ch041Access no delete pods/log-source
Test-Ch041Access no create pods
Test-Ch041Access no create pods/log-source ch041 exec
Test-Ch041Access no get pods/log-source ch041 exec
Test-Ch041Access no get secrets
Test-Ch041Access no list secrets
Test-Ch041Access no watch secrets
Test-Ch041Access no list pods default
Invoke-Ch041Kubectl -n ch041 logs log-source @reader
```

Close the incident by removing the temporary log grant. Confirm the original Pod access survives.

```powershell
Invoke-Ch041Kubectl -n ch041 delete rolebinding incident-reader-log
Invoke-Ch041Kubectl -n ch041 delete role diagnostic-log
Test-Ch041Access no get pods/log-source ch041 log
Test-Ch041Access yes get pods/log-source
Test-Ch041Access no list configmaps
Test-Ch041Access no get secrets
Test-Ch041Access no list secrets
Test-Ch041Access no watch secrets
Test-Ch041Access no get pods/log-source ch041 exec
Test-Ch041Access no create pods/log-source ch041 exec
```

| Evidence to record | Expected observation |
|---|---|
| Initial request | Reader can get the Pod and receives Forbidden for its logs |
| Approved exception | Only the specified Pod log check succeeds among the two tested names |
| Namespace boundary | Temporary ConfigMap list grant applies only in ch041 |
| Excessive grant | Secret list changes from no to yes to no without retrieving data |
| Final state | Pod read retained, temporary grants removed, Secret reads denied |
| Change record | UTC times, approver, owner, justification, scope, expiry and sanitized results |

If RBAC changes take time to propagate, repeat the affected review after confirming the intended objects. Persistent discrepancies require investigation. A finite set of checks cannot certify every possible action.

## 12. Production authentication patterns

### Human users

Human authentication may use OIDC, cloud provider authentication plugins, short-lived certificates or other configured authenticators. Kubernetes does not store ordinary human User objects in the same way as ServiceAccounts. RBAC bindings can reference authenticated user and group strings.

### ServiceAccounts

ServiceAccounts are namespaced API identities, conventionally named `system:serviceaccount:<namespace>:<name>`. Modern Kubernetes favors short-lived projected tokens obtained via TokenRequest over manually created long-lived Secret-backed tokens. Disable automatic token mounting where not needed and use explicit ServiceAccounts for workloads.

### Cloud identity is separate

Managed clusters may integrate cloud identities with Kubernetes authentication and provider-specific authorizers. Check both the configured Kubernetes authorization path and cloud IAM for the actual operation. A Kubernetes RoleBinding alone does not grant access to cloud storage or databases.

## 13. RBAC security design principles

- Prefer namespace-scoped Roles and RoleBindings for application teams.
- Use narrowly scoped ClusterRoles only when cluster-wide resources or reusable rule sets are necessary.
- Prefer managed groups for human access and use short-lived human access.
- Avoid wildcards and unnecessary `secrets`, `pods/exec`, `pods/attach`, `pods/portforward`, `serviceaccounts/token` and RBAC mutation permissions.
- Treat `create pods` and privileged workload admission as potential paths to other namespace credentials.
- Treat `bind`, `escalate` and `impersonate` as high-risk permissions.
- Audit all RoleBindings and ClusterRoleBindings, including default/provider-managed grants.
- Require review for permission increases and periodically recertify access.
- Combine RBAC with Pod Security Admission, network isolation, admission policies and audit logging.
- `resourceNames` cannot restrict top-level create or deletecollection. For name-restricted list and watch requests, the client must include a matching metadata.name field selector. Some subresource creates can be name-restricted.
- Review aggregated ClusterRoles. Labels can dynamically add rules to built-in or custom aggregated roles.

## 14. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| `Unauthorized` | Missing/invalid authentication | kubeconfig, token expiry, identity provider |
| `Forbidden` | Authorization or admission denial | user/group, verb, API group, resource, namespace |
| Impersonation denied | Caller cannot impersonate target | caller's impersonate grant |
| Pod logs denied | Missing `pods/log` rule | subresource and verb |
| Access works in one namespace | RoleBinding scoped to namespace | bindings and namespace |
| Unexpected Secret access | Another additive binding or authorizer | all grants and audit |
| Cloud API access denied | Cloud IAM/workload identity | provider policies, not only Kubernetes RBAC |
| Access persists after Role edit | Additional binding, stale group claims or other authorization mode | complete effective authorization path |

## 15. Production incident runbook

1. Capture the request time, identity, groups, namespace, verb, resource, name, subresource and sanitized response.
2. Separate connectivity and authentication errors from impersonation, authorization and admission failures.
3. Correlate the request with authorized audit records. Inspect matching RoleBindings, ClusterRoleBindings and provider grants.
4. Confirm the business need. Review direct data access and indirect paths through workload creation, token requests or privileged subresources.
5. Review the smallest change in the authoritative source. Record its owner, expiry, rollback and approval. A binding's roleRef is immutable, so plan replacement if the referenced role changes.
6. Verify the intended operation, a prohibited action, an unrelated namespace and application health. Confirm temporary access expires or is removed.
7. If data may have been exposed, assess audit coverage and rotate affected credentials through their issuer. Removing a binding cannot retract information already read.

## 16. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, review outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch041)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch041Kubectl get nodes
$currentUid = Invoke-Ch041Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch041Kubectl get namespace ch041 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch041Kubectl get pods -A
Invoke-Ch041Kubectl -n ch041 get 'serviceaccounts,roles,rolebindings'
Invoke-Ch041Kubectl get clusterrole ch041-config-reader --ignore-not-found
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch041-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch041 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch041') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 17. Acceptance checklist

- [ ] Authentication, authorization and admission explained.
- [ ] Current context and identity reviewed without exposing credentials.
- [ ] Namespaced least-privilege ServiceAccount, Role and RoleBinding created.
- [ ] Allowed and denied actions tested.
- [ ] Forbidden error reproduced and investigated.
- [ ] ClusterRole referenced through namespaced RoleBinding.
- [ ] Excessive Secret access demonstrated and removed.
- [ ] Effective permissions verified across applicable grants.
- [ ] Incident runbook and audit findings documented.
- [ ] Lab execution and independent review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 18. References

- [Admission controllers](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
- [RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Kubernetes Authentication](https://kubernetes.io/docs/reference/access-authn-authz/authentication/)
- [Kubernetes Authorization](https://kubernetes.io/docs/reference/access-authn-authz/authorization/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes ServiceAccounts](https://kubernetes.io/docs/concepts/security/service-accounts/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)

---

[← Previous · 040](040-configuration-management-and-rollback-lab.md) · [Chapter index](../README.md) · [Next · Chapter 042 — ServiceAccounts and Workload Identity →](042-serviceaccounts-and-workload-identity.md)
