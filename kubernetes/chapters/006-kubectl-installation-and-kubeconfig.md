# Chapter 006 — kubectl Installation and kubeconfig

**Track:** Kubernetes Administration · **Part:** 02 — Cluster Installation and Setup · **Level:** Beginner–Intermediate · **Status:** Draft — lab execution pending

## 1. Learning objectives

After this chapter, you should be able to:

1. Install and verify `kubectl` on Windows PowerShell and understand supported client/server version skew.
2. Explain kubeconfig clusters, users, contexts, namespaces, and authentication mechanisms.
3. Select contexts explicitly and distinguish a per-command override from a saved default.
4. Inspect a temporary merge of two lab files and explain how to protect configuration backups.
5. Use `kubectl` with a disposable kind cluster, explicitly target a context, and troubleshoot authentication, TLS, and network errors.
6. Understand the high-level EKS, AKS, and GKE kubeconfig workflows and operational security controls.

## 2. How kubectl communicates with Kubernetes

Consider `kubectl -n ch006 get pods`. Before changing permissions, identify which step failed.

| Stage | What happens | Evidence to check |
|---|---|---|
| Local configuration | kubectl selects a configuration, context, cluster and credential entry. | Missing context or missing credential helper |
| Connection | The client reaches the endpoint and checks its TLS certificate against trusted roots and the requested hostname. | Timeout, DNS failure or certificate error |
| Authentication | The API server establishes the caller’s identity. | A rejected credential can produce HTTP 401. |
| Authorization | An authorizer such as RBAC evaluates the requested operation. Listing Pods requires the `list` verb. | HTTP 403 or a negative authorization check |
| Response | The API returns the collection visible in that namespace. | A successful request can return zero Pods. |

Ordinary reads bypass admission. Writes such as creating a namespace can still fail validation or admission after authorization succeeds. Local commands such as `kubectl config get-contexts` read configuration without testing the API.

### Version compatibility

Choose a supported client within **one minor version** of every API server it may reach. For example, during a rolling upgrade with API servers at 1.34 and 1.35, the intersection is 1.34 or 1.35. A 1.36 client is too new for 1.34. These numbers illustrate the calculation. Check the supported release policy for your target before installing.

A package manager may select the latest client. Compare it with your target cluster inventory or the Kubernetes version of your intended kind node image. Docker and kind version numbers do not identify the API server version.

## 3. Install kubectl on Windows

Choose one installation method. If a compatible client already exists, skip installation and verify the selected binary.

### Option A — Windows Package Manager (recommended when approved)

```powershell
winget search --id Kubernetes.kubectl --exact
winget install --id Kubernetes.kubectl --exact
```

Package availability, version, and install policy may vary. Restart PowerShell if the executable is not immediately on `PATH`.

### Option B — Chocolatey (if already approved and installed)

```powershell
choco install kubernetes-cli -y
```

Use your organization's managed package source where required. Do not run arbitrary internet scripts as Administrator to install tools.

### Verify the binary

```powershell
Get-Command kubectl -All | Select-Object CommandType,Name,Source
kubectl version --client
kubectl version --client -o yaml
kubectl help
```

**Expected:** PowerShell resolves `kubectl` and prints a client version. No cluster connection is needed for `--client`. Docker Desktop can add a second kubectl to PATH. If multiple entries appear, check the first result and resolve unexpected aliases or paths before continuing.

### Linux/macOS note

Use the official Kubernetes package-manager or binary installation instructions for the relevant OS/architecture. Verify downloaded binaries and checksums against the official release source. This tutorial's executable lab uses Windows PowerShell.

## 4. kubeconfig structure

A kubeconfig file commonly looks like this (illustrative placeholders only):

```yaml
apiVersion: v1
kind: Config
clusters:
  - name: demo-cluster
    cluster:
      server: https://127.0.0.1:6443
      certificate-authority: demo-ca.crt
users:
  - name: demo-user
    user:
      exec:
        apiVersion: client.authentication.k8s.io/v1
        command: some-approved-login-helper
        interactiveMode: IfAvailable
contexts:
  - name: demo-context
    context:
      cluster: demo-cluster
      user: demo-user
      namespace: default
current-context: demo-context
```

Read down from `current-context` to `demo-context`. Its `cluster` and `user` values are lookup keys. The local user name `demo-user` need not match the identity returned by the API. This example supports offline context inspection. The CA file and login helper are placeholders. Do not use it for API requests. Actual `exec` authentication helpers have provider-specific arguments, installation requirements, and output formats.

| Entry | Meaning | Security consideration |
|---|---|---|
| `clusters[].cluster.server` | Kubernetes API endpoint | Verify destination and TLS |
| `certificate-authority` or `certificate-authority-data` | CA file path or embedded Base64-encoded PEM bundle | Resolve relative paths from the kubeconfig file. Embedded data takes precedence. |
| `users[].user` | Client credential, token, or exec plugin | May contain sensitive credential material |
| `contexts[].context` | Selected cluster + user + namespace | Context mistakes can affect production |
| `current-context` | Default context for requests | Never assume it points to a lab |
| `namespace` | Default namespace in that context | `-n` overrides it per command |

**Important:** Kubeconfig is sensitive. It may embed client keys/tokens or invoke an executable through an `exec` authentication plugin. Treat kubeconfig files from untrusted sources as potentially dangerous, and do not share them publicly.

## 5. kubeconfig precedence and context commands

| Priority | Input | Behavior |
|---|---|---|
| 1 | `--kubeconfig FILE` | Uses a single file without merging. |
| 2 | Nonempty `KUBECONFIG` | Loads a list of paths. Windows uses semicolons. For duplicate keys, the first file defining a key wins. |
| 3 | Neither supplied | Reads the default file at `$HOME\.kube\config`. |

After loading the configuration, `--context` overrides `current-context` for one invocation. For namespaced requests, `-n` overrides the context namespace. With no namespace specified, the usual default is `default`. A namespace default does not restrict access.

**Predict the target.** A context points to cluster A and namespace `ch006`. Running a Pod list with `-n kube-system` queries cluster A in `kube-system`. The next command without `-n` returns to `ch006`. In contrast, `config use-context` and `config set-context` write configuration. The lab confines these writes to disposable files.

Avoid raw configuration dumps. Even ordinary views can include private endpoint names, helper arguments and environment variables. Select only the fields needed to diagnose the issue.

## 6. Lab prerequisites and safety boundaries

Use Windows PowerShell, Docker Desktop, `kind`, and `kubectl`. A disposable local cluster is required for this chapter's hands-on exercise.

Use Docker Desktop in Linux container mode with the Docker provider for kind. Run one block at a time in a private PowerShell session. Confirm that Docker targets your local engine. Stop on unexpected errors, including nonzero native exit codes. Only C3 and C4 deliberately request missing objects.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

If any tool is missing, install it from its official documentation or an approved package source. Ensure Docker Desktop is running.

Use a private, nonsynchronized parent directory outside any repository. Keep all steps in one session. No default kubeconfig or cloud account is needed for Labs A–C.

## 7. Hands-on Lab A — Create and inspect a local kubeconfig

### Step A1 — Create a disposable cluster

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
if ($LASTEXITCODE -ne 0 -or !$labEngine) { throw 'Check Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch006') { throw 'Check existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch006 -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind-ch006.kubeconfig'
$labContext = 'kind-k8s-admin-ch006'
kind create cluster --name k8s-admin-ch006 --kubeconfig $labConfig --wait 120s
if ($LASTEXITCODE -ne 0) { throw 'Inspect creation errors before continuing' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch006-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch006Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab file' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch006 @args
    if ($LASTEXITCODE -ne 0) { throw 'Check kubectl output before continuing' }
}
```

The explicit path isolates credentials from the first write. Treat this file as an administrator credential. Never commit it, upload it or attach it to a ticket.

### Step A2 — Verify local configuration before connecting

```powershell
kubectl --kubeconfig $labConfig config get-contexts
$selected = kubectl --kubeconfig $labConfig config current-context
if ($LASTEXITCODE -ne 0 -or $selected -ne $labContext) { throw 'Unexpected context' }
kubectl --kubeconfig $labConfig config view --minify -o jsonpath='{.clusters[0].cluster.server}'
```

Verify the expected kind context and local API endpoint. An unexpected remote hostname is a reason to stop. A friendly context name alone cannot prove the endpoint is correct.

### Step A3 — Test API access

```powershell
Invoke-Ch006Kubectl version
Invoke-Ch006Kubectl wait --for=condition=Ready node/k8s-admin-ch006-control-plane --timeout=120s
Invoke-Ch006Kubectl get nodes -o wide
```

Compare the client and server minor versions. Expect one Ready node. If local configuration worked but this step fails, check endpoint reachability, TLS and authentication in that order.

## 8. Hands-on Lab B — Namespace and context operations

### Step B1 — Create a training namespace

```powershell
Invoke-Ch006Kubectl create namespace ch006
Invoke-Ch006Kubectl -n ch006 get pods
```

**Expected:** namespace exists; initially there may be no Pods.

### Step B2 — Set namespace on the isolated kubeconfig only

```powershell
kubectl --kubeconfig $labConfig config set-context kind-k8s-admin-ch006 --namespace=ch006
kubectl --kubeconfig $labConfig config view --minify -o jsonpath='{.contexts[0].context.namespace}'
kubectl --kubeconfig $labConfig get pods
```

**Expected:** namespace `ch006` appears; the isolated kubeconfig defaults to that namespace. This step avoids changing the namespace on your normal/global kubeconfig.

### Step B3 — Demonstrate explicit overrides

```powershell
kubectl --kubeconfig $labConfig -n kube-system get pods
kubectl --kubeconfig $labConfig -n ch006 get pods
```

**Expected:** `-n` overrides the context's default namespace for the specific command.

## 9. Hands-on Lab C — Authentication, authorization, and safe troubleshooting

### Step C1 — Inspect identity and permissions

```powershell
kubectl --kubeconfig $labConfig --context $labContext auth whoami
kubectl --kubeconfig $labConfig --context $labContext auth can-i list pods -n ch006
kubectl --kubeconfig $labConfig --context $labContext auth can-i create deployments.apps -n ch006
```

**Expected:** identity details and yes/no permission results. The experimental `auth whoami` command requires client support and a server that supports SelfSubjectReview. Check `kubectl auth whoami --help` locally first. If either side is missing, skip the identity command and record identity as unverified. Use `auth can-i` for the separate permission checks. A successful `can-i` checks permission only. `get pods` without a name lists the collection, while `get pod NAME` uses the `get` verb.

### Step C2 — Inspect API health

```powershell
Invoke-Ch006Kubectl cluster-info
Invoke-Ch006Kubectl get --raw /readyz
Invoke-Ch006Kubectl get nodes
```

**Expected:** reachable API endpoint, `ok` readiness response, and Ready node.

### Step C3 — Safe failure simulation with a nonexistent context

```powershell
kubectl --kubeconfig $labConfig --context does-not-exist get pods
if ($LASTEXITCODE -eq 0) { throw 'Unexpected context exists' }
```

**Expected:** an error indicating the context does not exist. This is a **client configuration failure**, not a Kubernetes control-plane outage.

Recover by explicitly selecting the valid context:

```powershell
kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch006 get pods -n ch006
```

**Expected:** command succeeds.

### Step C4 — Inspect a nonexistent namespace

```powershell
kubectl --kubeconfig $labConfig --context $labContext get namespace missing-ch006
if ($LASTEXITCODE -eq 0) { throw 'Unexpected namespace exists' }
```

Expect a server response identifying the Namespace as `NotFound`. Listing Pods in a nonexistent namespace can return an empty collection. An empty list cannot distinguish a missing namespace from an existing empty one. A Forbidden response means this check cannot establish existence with the current permissions.

## 10. kubeconfig backup, merge, and credential hygiene

### Read two lab files without rewriting either

Before changing real configuration, identify every input file and back it up using approved protected storage. Preserve any referenced certificates and key paths. A backup may contain the same credentials as the original. This exercise uses only generated lab files and never needs a copy of your normal configuration.

Create a second file containing a context only. It references the cluster and user already defined in the kind file. Check their names in A2 first. The new context uses the same credentials with a different namespace, so it grants no additional permissions.

```powershell
$overlay = Join-Path $folder.FullName 'contexts.kubeconfig'
kubectl --kubeconfig $overlay config set-context ch006-system --cluster=$labContext --user=$labContext --namespace=kube-system
if ($LASTEXITCODE -ne 0) { throw 'Inspect the context-only file' }
```

The path separator is a semicolon on Windows and a colon on Linux and macOS. The next block deliberately omits `--kubeconfig` to exercise merging. Save the previous process setting and restore it even if kubectl fails. The guard stops before changing a setting that is explicitly empty.

```powershell
$priorConfig = $env:KUBECONFIG
if ((Test-Path Env:KUBECONFIG) -and !$priorConfig) { throw 'Use a session without an explicitly empty setting' }
try {
    $env:KUBECONFIG = $labConfig + [IO.Path]::PathSeparator + $overlay
    kubectl config get-contexts
    if ($LASTEXITCODE -ne 0) { throw 'Inspect the two lab files' }
    $targetNs = kubectl --context ch006-system config view --minify -o jsonpath='{.contexts[0].context.namespace}'
    if ($LASTEXITCODE -ne 0 -or $targetNs -cne 'kube-system') { throw 'Unexpected merged namespace' }
    kubectl --context ch006-system get pods
    if ($LASTEXITCODE -ne 0) { throw 'Check the referenced cluster and user names' }
} finally {
    if ($null -eq $priorConfig) {
        Remove-Item Env:KUBECONFIG -ErrorAction SilentlyContinue
    } else {
        $env:KUBECONFIG = $priorConfig
    }
}
if ($env:KUBECONFIG -cne $priorConfig) { throw 'Check environment restoration' }
kubectl --kubeconfig $labConfig config get-contexts
```

Expect both contexts during the merge and only the original kind context in the final listing. The system context selects the same cluster’s system Pods. The merged view was temporary. When working across real clusters, use separate files and confirm each endpoint and authenticated identity before switching.

### Credential safeguards

- Restrict kubeconfig access to authorized operators.
- Avoid static long-lived admin credentials where federated or short-lived identity is supported.
- Validate executable auth plugins before running a kubeconfig from another person.
- Never use `insecure-skip-tls-verify: true` as a routine fix for certificate errors.
- Keep distinct contexts and clearly recognizable names for prod/staging/dev.
- Prefer explicit `--context`, `--namespace`, and read-only preflight commands before changes.

## 11. EKS, AKS, and GKE kubeconfig workflows

These optional examples are separate from the local lab. Use only the provider you administer, replace all sample identifiers and confirm the account before retrieving credentials. Create a fresh private folder outside Git and cloud sync. Each provider writes a different file. Keep these files under your organization’s credential retention policy.

```powershell
$privateDir = New-Item -ItemType Directory -Path .\ch006-provider-configs -ErrorAction Stop
```

### Amazon EKS

```powershell
aws sts get-caller-identity --profile my-approved-profile
```

Verify the account and role. The AWS CLI configures an exec plugin that obtains a token when kubectl needs it.

```powershell
$eksFile = Join-Path $privateDir.FullName 'eks.config'
if (Test-Path -LiteralPath $eksFile) { throw 'Use a fresh provider file to avoid merging unrelated credentials' }
aws eks update-kubeconfig --region us-east-1 --name my-cluster --profile my-approved-profile --alias my-eks-context --kubeconfig $eksFile
if ($LASTEXITCODE -ne 0) { throw 'Check AWS identity and cluster access' }
kubectl --kubeconfig $eksFile config get-contexts
```

### Azure AKS

```powershell
az account show --query '{name:name,id:id,tenant:tenantId}'
```

Confirm the tenant and subscription. Microsoft Entra-integrated clusters may require `kubelogin`. Use the approved user login mode.

```powershell
$aksFile = Join-Path $privateDir.FullName 'aks.config'
if (Test-Path -LiteralPath $aksFile) { throw 'Use a fresh provider file to avoid merging unrelated credentials' }
az aks get-credentials --resource-group my-resource-group --name my-aks-cluster --file $aksFile
if ($LASTEXITCODE -ne 0) { throw 'Check Azure subscription and permissions' }
kubectl --kubeconfig $aksFile config get-contexts
```

### Google GKE

```powershell
gcloud auth list --filter=status:ACTIVE
gke-gcloud-auth-plugin --version
```

Check the active account and the explicit target project. The active account listing does not identify the cluster project. Supply the correct region or zone as the location. The CLI uses the first path in `KUBECONFIG`, so give it just one temporary target.

```powershell
$gkeFile = Join-Path $privateDir.FullName 'gke.config'
if (Test-Path -LiteralPath $gkeFile) { throw 'Use a fresh provider file to avoid merging unrelated credentials' }
$priorConfig = $env:KUBECONFIG
if ((Test-Path Env:KUBECONFIG) -and !$priorConfig) { throw 'Use a session without an explicitly empty setting' }
try {
    $env:KUBECONFIG = $gkeFile
    gcloud container clusters get-credentials my-gke-cluster --location us-central1 --project my-project
    if ($LASTEXITCODE -ne 0) { throw 'Check Google Cloud project and location' }
} finally {
    if ($null -eq $priorConfig) {
        Remove-Item Env:KUBECONFIG -ErrorAction SilentlyContinue
    } else {
        $env:KUBECONFIG = $priorConfig
    }
}
if ($env:KUBECONFIG -cne $priorConfig) { throw 'Check environment restoration' }
kubectl --kubeconfig $gkeFile config get-contexts
```

**Shared responsibility:** Obtaining kubeconfig does not automatically grant RBAC permissions. Cloud IAM, cluster authorization, networking, and private API endpoints may all affect access.

## 12. Troubleshooting runbook

| Symptom | Evidence | Investigation |
|---|---|---|
| `kubectl` not recognized | `Get-Command kubectl` | Install or fix PATH |
| `current-context is not set` | `kubectl config get-contexts` | Select an existing context |
| `context does not exist` | `kubectl config view` | Correct context name or config file |
| Connection refused / timeout | API server address, VPN, DNS, routing | Check endpoint and network reachability |
| x509 certificate error | TLS chain, endpoint name, CA | Fix trust or endpoint; do not disable verification |
| Unauthorized (401) | Auth plugin, token, session expiration | Reauthenticate or repair credential helper |
| Forbidden (403) | `kubectl auth can-i` | Check RBAC and cloud authorization |
| Exec plugin missing | kubeconfig `exec.command` | Install approved AWS/Azure/GKE auth helper |
| Wrong namespace | `config view --minify`, `-n` | Specify intended namespace |
| Wrong cluster | `current-context`, `cluster-info` | Stop and explicitly select the correct context |

### Read-only incident triage

For the local lab, compare the selected context, API reachability and access to the exact operation. In an incident, use the approved file and context for the affected cluster and namespace.

```powershell
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch006Kubectl cluster-info
kubectl --kubeconfig $labConfig --context $labContext auth can-i list pods -n ch006
Invoke-Ch006Kubectl -n ch006 get pods
```

Record timestamps and error categories. Keep credentials, account details and internal endpoint names out of public reports. The `get --raw /readyz` command in C2 reads a specific API endpoint. The `config view --raw` option instead exposes sensitive configuration values.

## 13. Production SRE operating procedure

1. Verify identity, cloud account/subscription/project, cluster, namespace, and current context.
2. Confirm the target environment is authorized for the planned change.
3. Prefer read-only checks first and capture current state.
4. Use least-privilege short-lived authentication and centrally governed RBAC.
5. Use explicit contexts for potentially disruptive operations.
6. Review rollout, rollback, maintenance windows, and incident escalation before applying changes.
7. Record audit-relevant commands and outcomes without logging credentials.
8. Rotate or revoke credentials if a kubeconfig is exposed.

**Anti-pattern:** Copying an admin kubeconfig between machines to fix access errors. Instead, repair the intended authentication and authorization workflow.

## 14. Cleanup

Verify the Docker engine, cluster membership and node. The kind cluster name and Docker engine determine what gets deleted. The kubeconfig flag controls where kind removes configuration entries.

```powershell
$currentEngine = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine -or $currentEngine -ne $labEngine) { throw 'Check Docker context' }
$nodes = @(kind get nodes --name k8s-admin-ch006)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch006-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch006Kubectl get nodes
```

Continue only for the disposable cluster you created. Deletion removes every workload on it. If you skipped the merge exercise, the second file will be absent.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch006-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch006 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch006') { throw 'Check cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Confirm the folder is your private lab directory. Remove only the two generated files if present. This step excludes the optional provider files.

```powershell
foreach ($name in @('kind-ch006.kubeconfig','contexts.kubeconfig')) {
    $file = Join-Path $folder.FullName $name
    if (Test-Path -LiteralPath $file -PathType Leaf) {
        Remove-Item -LiteralPath $file -ErrorAction Stop
    }
}
Get-ChildItem -LiteralPath $folder.FullName -Force
```

## 15. Acceptance checklist

- [ ] Installed/verified `kubectl` and client version.
- [ ] Explained clusters, users, contexts, and namespaces.
- [ ] Created disposable kind cluster and verified context.
- [ ] Used a dedicated lab kubeconfig from cluster creation through deletion.
- [ ] Used `--kubeconfig`, `--context`, and `-n` correctly.
- [ ] Verified identity/authorization where supported.
- [ ] Diagnosed a nonexistent context without modifying the cluster.
- [ ] Distinguished authorization, TLS, connectivity, and namespace errors.
- [ ] Observed the temporary merged view and verified the prior KUBECONFIG setting was restored.
- [ ] Cleaned up the lab cluster and sensitive temporary kubeconfig.

## 16. Knowledge check

1. What is the difference between a cluster, user, and context in kubeconfig?
2. How do `--kubeconfig`, `KUBECONFIG`, and the default path interact?
3. Why is an exec authentication plugin a security-sensitive part of kubeconfig?
4. How would you distinguish a 401 from a 403 API response?
5. Why should operators prefer explicit context selection for production changes?
6. What changes when using `kubectl config set-context --current --namespace=...`?
7. Why is `kubectl config view --raw` dangerous to paste into a ticket?
8. Which tools typically provide EKS, AKS, and GKE kubeconfig authentication?

### Answer guide

1. A cluster entry identifies the API endpoint and trust settings. A user entry supplies credentials or a way to obtain them. A context pairs them with an optional namespace.
2. An explicit file wins. Otherwise kubectl merges the environment list when set and nonempty, falling back to the default file when no list is supplied.
3. An exec plugin can run a local program as the person using kubectl. Review the file, program and arguments before use.
4. A 401 points to failed authentication. For a 403, confirm the actual caller and check the exact operation, resource and namespace. Admission policy can also deny writes.
5. An explicit context avoids silently inheriting a changed default. Check the file and endpoint too, since different files can reuse the same context name.
6. The command persists a default namespace on the currently selected context. It does not create the namespace or grant access.
7. Raw output can include private keys and tokens. Share the minimum reviewed diagnostic fields.
8. EKS commonly uses the AWS CLI, Entra-integrated AKS uses kubelogin, and GKE uses gke-gcloud-auth-plugin.

### Official references

- [Install kubectl on Windows](https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/)
- [Version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [Kubeconfig merging and trust](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/)
- [Check authorization](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Inspect authenticated identity](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_whoami/)
- [Edit context entries](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_set-context/)
- [Configuration output and redaction](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [API access controls](https://kubernetes.io/docs/concepts/security/controlling-access/)
- [Namespaces](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/)
- [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [AWS CLI update-kubeconfig](https://docs.aws.amazon.com/cli/latest/reference/eks/update-kubeconfig.html)
- [Azure CLI AKS commands](https://learn.microsoft.com/en-us/cli/azure/aks?view=azure-cli-latest)
- [Google Cloud get-credentials](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials)
- [GKE authentication plugin](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl)
- [AKS kubelogin](https://learn.microsoft.com/en-us/azure/aks/kubelogin-authentication)

## 17. Chapter status and next chapter

**Draft written; hands-on execution has not been independently verified.** Mark **Lab Validated** only after completing the acceptance checklist and **Complete** after review.

---

[← Previous · 005](005-kubernetes-objects-yaml-and-declarative-management.md) · [Chapter index](../README.md) · [Next · Chapter 007 — Kubernetes Local Lab with kind and Minikube →](007-kubernetes-local-lab-with-kind-and-minikube.md)
