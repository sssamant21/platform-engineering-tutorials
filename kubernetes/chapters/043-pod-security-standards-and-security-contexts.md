# Chapter 043 — Pod Security Standards and Security Contexts

**Track:** Kubernetes Administration · **Part 09 — Kubernetes Security**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 016–020 and 041–042; kubectl, PowerShell 7.3+, Docker Desktop, kind, isolated Linux cluster with Pod Security Admission (PSA) enabled

## 1. Production scenario

A Deployment update succeeds, but no replacement Pods appear. A ReplicaSet reports `FailedCreate` with `violates PodSecurity "restricted"`. The on-call engineer needs to identify the rejected field, restore the rollout and show that the namespace policy stayed in place.

This chapter covers **Pod Security Standards (PSS)**, **Pod Security Admission (PSA)** and Linux security contexts. PSS defines policy profiles. PSA enforces or reports them through namespace labels. Security contexts define runtime privileges on Pods and containers.

### Learning objectives

1. Distinguish Privileged, Baseline and Restricted profiles.
2. Explain PSA enforce, audit and warn modes.
3. Apply namespace policies safely in a disposable lab.
4. Reproduce an admission rejection and interpret the error.
5. Configure non-root users, privilege escalation and Linux capabilities.
6. Apply seccomp RuntimeDefault and a read-only root filesystem.
7. Complete seven labs and a production security-incident acceptance exercise.

## 2. Where a rollout can fail

| Stage | Evidence | What it establishes |
|---|---|---|
| Authentication and authorization | API response and access review | Whether the caller may submit the operation |
| Workload admission | Deployment response, warnings and audit annotations | Whether the controller object was accepted |
| Pod admission | Direct Pod response or ReplicaSet events | Whether the proposed Pod passed applicable policy |
| Scheduling and startup | Pod conditions, events and container state | Whether a node was selected and the process started |
| Runtime verification | Process identity, mount options, capability masks and probes | Which protections and application behaviors you actually observed |

A securityContext expresses the requested settings. The Pod sets defaults for fields such as runAsUser and seccompProfile. A container can override corresponding defaults, subject to policy. Capabilities, readOnlyRootFilesystem and allowPrivilegeEscalation belong on individual containers. Review init and ephemeral containers too.

## 3. PSS profiles and admission modes

| Profile | Intent | Typical impact |
|---|---|---|
| Privileged | No PSS restrictions | Other admission and runtime controls still apply |
| Baseline | Prevent known privilege escalations | Restricts privileged containers, host namespaces and other risky settings |
| Restricted | Stronger hardening | Requires non-root-oriented controls, seccomp and capability restrictions |

| PSA mode | Behavior |
|---|---|
| `enforce` | Rejects violating Pod creation/updates covered by enforcement |
| `warn` | Returns warnings to the requesting client |
| `audit` | Annotates audit events for policy violations |

Use namespace labels under `pod-security.kubernetes.io/`. Each mode has an independent level and version. A version such as `v1.34` selects a policy revision. The special value `latest` can change after a control-plane upgrade. Test newer revisions before promoting them. The Linux checks here assume a Linux Pod. Since v1.25 the Restricted checks for privilege escalation, seccomp and Linux capabilities depend on the Pod OS. A read-only root filesystem is an additional lab control beyond Restricted.

Built-in PSA applies warn and audit to supported workload templates. It enforces the standard on the resulting Pods. Other admission policies can reject the Deployment itself. Tightening enforcement does not evict existing Pods. A replacement after a node failure can therefore expose a previously hidden incompatibility.

## 4. Lab prerequisites and safety

Use a fresh, non-exempt kind cluster with PSA enabled and Linux nodes. The exercise changes only a newly created lab namespace's policy. Do not disable a webhook or edit cluster exemptions to match these examples. Record any additional policy decisions. Use a supported Kubernetes release with a matching kubectl client.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch043') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch043 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch043 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch043-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch043Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch043 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch043Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch043Kubectl get nodes -o wide
Invoke-Ch043Kubectl version
$clusterUid = Invoke-Ch043Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch043`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch043-control-plane'
$inventory = Invoke-Ch043Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch043Kubectl create namespace ch043
$nsUid = Invoke-Ch043Kubectl get namespace ch043 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

## 5. Lab 1 — Compare Baseline enforcement with Restricted warnings

Use the API server's minor version for all three labels in this lab. This keeps the comparison on one policy revision. Record the value so you can repeat the experiment.

```powershell
$server = (Invoke-Ch043Kubectl version -o json | ConvertFrom-Json).serverVersion
$minor = [regex]::Match($server.gitVersion, '^v1\.[0-9]+(?=\.)')
if (!$minor.Success) { throw 'Check server version' }
$policy = $minor.Value
$key = 'pod-security.kubernetes.io'
$labels = @("$key/enforce=baseline", "$key/enforce-version=$policy",
            "$key/warn=restricted", "$key/warn-version=$policy",
            "$key/audit=restricted", "$key/audit-version=$policy")
Invoke-Ch043Kubectl label namespace ch043 @labels
Invoke-Ch043Kubectl get namespace ch043 --show-labels
```

Save `ch043-candidate.yaml` as UTF-8. This Linux Pod deliberately omits one Restricted control. It requests no privileged mode or host access. Use this candidate only in server dry runs.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: security-demo
  namespace: ch043
spec:
  os:
    name: linux
  nodeSelector:
    kubernetes.io/os: linux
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
      image: python:3.12-alpine
      command: ["sleep", "10800"]
      securityContext:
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

```powershell
Invoke-Ch043Kubectl create --dry-run=server --validate=strict -f .\ch043-candidate.yaml
Invoke-Ch043Kubectl -n ch043 get pods
```

Expect a successful dry run with a Restricted warning about allowPrivilegeEscalation and no persisted Pod. A client-side dry run would skip admission. If the warning is absent, inspect namespace labels, mutations and exemptions. A configured audit label alone cannot demonstrate that a backend captured an event. Record audit evidence as unavailable unless you inspect an authorized audit record.

## 6. Lab 2 — Reproduce a Restricted rejection

Change only enforcement. The earlier version pin remains in force.

```powershell
Invoke-Ch043Kubectl label namespace ch043 "$key/enforce=restricted" --overwrite
Invoke-Ch043Kubectl get namespace ch043 --show-labels
```

Submit the same direct Pod again. Require both the policy reason and the specific field. A connection error, RBAC refusal or invalid YAML does not count.

```powershell
function Test-Ch043Rejection {
    $PSNativeCommandUseErrorActionPreference = $false
    $detail = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch043 create --dry-run=server --validate=strict -f .\ch043-candidate.yaml 2>&1
    $code = $LASTEXITCODE
    $message = $detail -join ' '
    $message
    if ($code -eq 0 -or $message -notmatch 'violates PodSecurity.*restricted' -or
        $message -notmatch 'allowPrivilegeEscalation') { throw 'Expected Restricted rejection was not confirmed' }
}
Test-Ch043Rejection
```

The changed result isolates the enforcement level. Neither dry run creates a Pod, so an empty Pod list alone cannot distinguish acceptance from rejection.

## 7. Lab 3 — Correct the container and start it

Add the missing field beside readOnlyRootFilesystem. Generate the corrected file from the reviewed candidate. The guard stops if the expected line is missing or duplicated.

```powershell
$source = Get-Content .\ch043-candidate.yaml -Raw -ErrorAction Stop
$line = '        readOnlyRootFilesystem: true'
if ([regex]::Matches($source, $line).Count -ne 1) { throw 'Review the candidate' }
$fixed = $source.Replace($line, "        allowPrivilegeEscalation: false`n$line")
$fixed | Set-Content .\ch043-restricted.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch043Kubectl create --dry-run=server --validate=strict -f .\ch043-restricted.yaml -o yaml
```

Review the admitted settings before creating the Pod. Restricted requires the explicit false setting for this Linux container. A read-only root filesystem, numeric GID and disabled token automount are additional hardening choices. The writable emptyDir is scoped to /work and lasts for the Pod lifetime.

```powershell
Invoke-Ch043Kubectl create -f .\ch043-restricted.yaml
Invoke-Ch043Kubectl -n ch043 wait --for=condition=Ready pod/security-demo --timeout=180s
Invoke-Ch043Kubectl -n ch043 get pod security-demo -o jsonpath='{.status.containerStatuses[0].imageID}'
Invoke-Ch043Kubectl -n ch043 exec security-demo -c app '--' id
```

Expect UID and primary GID 10001. A numeric UID avoids ambiguity about a named image user. Image files still need compatible permissions. Record supplemental groups and the resolved image ID because the tag is mutable. This sleeping container has no readiness probe, so Ready says little about a real application's health.

## 8. Lab 4 — Separate filesystem permissions from mount flags

A write to / can fail for a non-root user even when the filesystem is writable. Inspect the root mount in the container's own Linux mount namespace, then write a disposable file to the intended scratch volume.

Save `check_mount.py` locally.

```python
import os
from pathlib import Path
from tempfile import TemporaryFile


def root_readonly(lines):
    roots = [row.split()[5].split(",") for row in lines
             if len(row.split()) >= 6 and row.split()[4] == "/"]
    return len(roots) == 1 and "ro" in roots[0] and "rw" not in roots[0]


if __name__ == "__main__":
    if (os.geteuid(), os.getegid()) != (10001, 10001):
        raise SystemExit("Unexpected effective UID or GID")
    if not root_readonly(Path("/proc/self/mountinfo").read_text().splitlines()):
        raise SystemExit("Cannot confirm a single read-only root mount")
    with TemporaryFile(dir="/work") as scratch:
        scratch.write(b"probe")
        scratch.seek(0)
        if scratch.read() != b"probe":
            raise SystemExit("Scratch file did not round-trip")
    print("UID/GID 10001, root ro, /work write and read succeeded")
```

Stream the script directly to Python in the container. The earlier wrapper does not forward pipeline input.

```powershell
Get-Content .\check_mount.py -Raw -ErrorAction Stop | kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch043 -n ch043 exec -i security-demo -c app -- python -
if ($LASTEXITCODE -ne 0) { throw 'Inspect UID, mount options and volume ownership' }
```

Field five of mountinfo is the mount point and field six contains per-mount options. A read-only root does not prevent writes to separately mounted filesystems. For persistent storage, check driver support for fsGroup and ownership changes before relying on them.

## 9. Lab 5 — Inspect capabilities, privilege escalation and seccomp

Compare the admitted specification with the running container's main process. In this example PID 1 is sleep.

```powershell
$pod = Invoke-Ch043Kubectl -n ch043 get pod security-demo -o json | ConvertFrom-Json
$pod.spec.securityContext.seccompProfile
$pod.spec.containers[0].securityContext
Invoke-Ch043Kubectl -n ch043 exec security-demo -c app '--' grep -E '^(Uid|Gid|CapEff|NoNewPrivs|Seccomp):' /proc/1/status
```

| Observation | Meaning for this Pod |
|---|---|
| CapEff consists of zeros | The main process has no effective Linux capabilities. The manifest drops ALL and adds none. |
| NoNewPrivs is 1 | Executing a new program cannot grant additional privilege through mechanisms such as setuid. |
| Seccomp is 2 | Filter mode is active. The admitted Pod requests RuntimeDefault. The number alone cannot identify the exact filter or allowed syscalls. |

Restricted allows only NET_BIND_SERVICE to be added back after dropping ALL for this Linux example. Do not add it unless needed. RuntimeDefault depends on the container runtime. Investigate missing or unexpected fields before recording success.

## 10. Lab 6 — Trace a Deployment to a rejected Pod

Use the candidate and corrected Pod specifications from the first three labs to build two Deployment inputs. Client-side dry run here only converts YAML into JSON. The server dry run below separately evaluates the Deployment. Neither dry run exercises the ReplicaSet controller.

```powershell
function New-Ch043Deployment($inputFile, $outputFile) {
    $obj = Invoke-Ch043Kubectl create --dry-run=client -f $inputFile -o json | ConvertFrom-Json
    $labelsForApp = @{ app = 'ch043-rollout' }
    $deploy = @{
        apiVersion = 'apps/v1'
        kind = 'Deployment'
        metadata = @{ name = 'ch043-rollout'; namespace = 'ch043' }
        spec = @{
            replicas = 1
            selector = @{ matchLabels = $labelsForApp }
            template = @{ metadata = @{ labels = $labelsForApp }; spec = $obj.spec }
        }
    }
    $deploy | ConvertTo-Json -Depth 40 | Set-Content $outputFile -Encoding utf8 -ErrorAction Stop
}
New-Ch043Deployment .\ch043-candidate.yaml .\rollout-candidate.json
New-Ch043Deployment .\ch043-restricted.yaml .\rollout-fixed.json
Test-Ch043Rejection
Invoke-Ch043Kubectl apply --dry-run=server --validate=strict -f .\rollout-candidate.json
```

Confirm the namespace still enforces Restricted. Expect built-in PSA to allow the Deployment with a warning. If an additional controller blocks the Deployment, record the rejecting policy and stop this reproduction. Do not bypass the policy. Only in this fresh kind cluster, persist the candidate Deployment after the direct Pod rejection is confirmed.

```powershell
Invoke-Ch043Kubectl apply -f .\rollout-candidate.json
Invoke-Ch043Kubectl -n ch043 get deployment ch043-rollout
Invoke-Ch043Kubectl -n ch043 get 'replicasets,pods' -l app=ch043-rollout
Invoke-Ch043Kubectl -n ch043 describe replicasets -l app=ch043-rollout
Invoke-Ch043Kubectl -n ch043 get events --sort-by=.metadata.creationTimestamp
```

Repeat the read-only observations for up to 90 seconds while controllers reconcile. Expect a ReplicaSet with a FailedCreate event identifying Restricted and allowPrivilegeEscalation, and no matching Pod. The independent security-demo Pod is outside this selector. If a candidate Pod runs, stop the reproduction, remove the lab Deployment and investigate exemptions or mutations. Preserve sanitized evidence before recovery.

## 11. Lab 7 — Recover without changing the policy

Compare the two generated templates. Confirm the correction belongs to the app container. Use a fresh name for the Pod dry run because security-demo already exists. Review the fixed Pod and Deployment before applying the new template.

```powershell
$probe = $fixed.Replace('name: security-demo','name: security-preflight')
$probe | Set-Content .\preflight.yaml -Encoding utf8 -ErrorAction Stop
Invoke-Ch043Kubectl create --dry-run=server -f .\preflight.yaml -o name
Invoke-Ch043Kubectl apply --dry-run=server --validate=strict -f .\rollout-fixed.json -o yaml
```

```powershell
Invoke-Ch043Kubectl apply -f .\rollout-fixed.json
Invoke-Ch043Kubectl -n ch043 rollout status deployment/ch043-rollout --timeout=180s
Invoke-Ch043Kubectl -n ch043 get 'replicasets,pods' -l app=ch043-rollout -o wide
$live = Invoke-Ch043Kubectl -n ch043 get deployment ch043-rollout -o json | ConvertFrom-Json
if ($live.metadata.deletionTimestamp -or !$live.metadata.generation -or
    $live.status.observedGeneration -ne $live.metadata.generation -or $live.spec.replicas -ne 1 -or
    $live.status.replicas -ne 1 -or $live.status.updatedReplicas -ne 1 -or
    $live.status.availableReplicas -ne 1 -or $live.status.readyReplicas -ne 1) {
    throw 'Recheck the current rollout before recording recovery'
}
$ns = Invoke-Ch043Kubectl get namespace ch043 -o json | ConvertFrom-Json
if ($ns.metadata.uid -ne $nsUid -or $ns.metadata.labels.'pod-security.kubernetes.io/enforce' -ne 'restricted' -or
    $ns.metadata.labels.'pod-security.kubernetes.io/enforce-version' -ne $policy) {
    throw 'Namespace identity or enforcement changed'
}
Test-Ch043Rejection
```

Expect one Ready replacement Pod and continued rejection of the original direct Pod input. A real incident also requires an application transaction or health check. Explain the evidence that distinguishes these outcomes.

| Observation | Next investigation |
|---|---|
| Deployment submission fails | Read the API error and identify the refusing authorizer or admission policy. |
| Deployment exists but no child Pod appears | Inspect ReplicaSet FailedCreate events for PSA, quota or other admission failures. |
| Pod exists with PodScheduled false | Inspect scheduler conditions, node selectors, taints and resources. |
| Pod is scheduled but a container waits | Check image pulls, volume setup, image user and runtime errors. |
| Container runs but is unready | Check readiness probes, application logs and dependency health. |

For an existing namespace, start with warn and audit at the proposed version. Preview the enforcement label change using server dry run, review controller templates including scheduled Jobs, and test replacement Pods in staging. Namespace checks of existing Pods cannot cover every future template. Record the owner, target version, exception process and rollback decision before enforcing.

## 12. Production hardening guidelines

- Enforce Restricted where application compatibility permits. Evaluate residual risks during a Baseline migration.
- Apply warn/audit labels before enforce in existing namespaces.
- Pin policy versions and test Kubernetes upgrades.
- Run containers as non-root with an explicit, appropriate UID/GID.
- Set `allowPrivilegeEscalation: false` and drop unnecessary capabilities.
- Use `seccompProfile.type: RuntimeDefault`. Consider AppArmor/SELinux where supported and required.
- Prefer read-only root filesystems with explicit writable mounts.
- Avoid privileged containers, hostNetwork, hostPID, hostIPC, hostPath and unnecessary host ports.
- Treat Pod Security Admission exemptions as sensitive cluster-wide configuration requiring strict review.
- Apply least-privilege RBAC, network policies, workload identity and image verification alongside PSS.
- Evaluate Linux and Windows workloads separately. Supported PSS controls vary by OS and Kubernetes version.

## 13. Troubleshooting matrix

| Symptom | Likely cause | First check |
|---|---|---|
| `violates PodSecurity` | PSA policy rejection | API error, namespace labels |
| Pod Pending | Scheduling or container setup | Pod events |
| `runAsNonRoot` failure | Image user root or unverified | Pod status and image metadata |
| Permission denied on volume | UID/GID/fsGroup mismatch | Mount ownership, securityContext |
| Read-only filesystem error | App writes to image filesystem | Logs, writable mounts |
| Seccomp-related failure | Syscall restricted by profile | Runtime events, node logs |
| Capability required | Application expects privileged operation | Runtime requirement and risk review |
| Old Pods remain after policy change | PSA does not retroactively evict | Workload inventory and rollout |

## 14. Incident response runbook

1. Confirm namespace, workload, rollout time and affected SLI.
2. Capture admission error, Pod events and security-context manifests.
3. Identify exact Restricted/Baseline violation and whether it originates at Pod or container level.
4. Check image UID, filesystem needs, Linux capabilities, seccomp compatibility and storage ownership.
5. Correct the manifest or image. Do not weaken namespace enforcement as the default recovery.
6. Validate in staging using server-side dry run and a representative runtime test.
7. Roll out gradually and verify Pods Ready, application transactions and error rates.
8. Document the exception process if a privileged workload is unavoidable. Isolate and approve it separately.
9. Add CI policy validation and admission checks to prevent recurrence.

## 15. Cleanup

Save sanitized evidence outside the cluster. Retain only object names, review outcomes, versions, timings and redacted events. Deleting this disposable kind cluster removes every workload on it. Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch043)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch043Kubectl get nodes
$currentUid = Invoke-Ch043Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch043Kubectl get namespace ch043 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch043Kubectl get pods -A
Invoke-Ch043Kubectl -n ch043 get 'deployments,replicasets,pods'
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch043-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch043 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch043') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Acceptance checklist

- [ ] PSS profiles and PSA modes explained.
- [ ] Baseline policy demonstrated.
- [ ] Restricted dry run rejects the same candidate for missing allowPrivilegeEscalation.
- [ ] Restricted-compatible Pod runs as non-root.
- [ ] Privilege escalation disabled and capabilities dropped.
- [ ] RuntimeDefault requested and runtime filter mode checked.
- [ ] Read-only root filesystem behavior tested.
- [ ] Warning recorded and audit evidence distinguished from configured labels.
- [ ] ReplicaSet rejection and recovery verified without reducing enforcement.
- [ ] Admission, scheduling and runtime failures distinguished.
- [ ] Production incident runbook and cleanup documented.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 17. References

- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Configure a Security Context](https://kubernetes.io/docs/tasks/configure-pod-container/security-context/)
- [Pod Security Admission Namespace Labels](https://kubernetes.io/docs/tasks/configure-pod-container/enforce-standards-namespace-labels/)
- [Linux process status fields](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html)
- [Linux mount information](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html)

---

[← Previous · 042](042-serviceaccounts-and-workload-identity.md) · [Chapter index](../README.md) · [Next · Chapter 044 — Admission Policies and Image Security →](044-admission-policies-and-image-security.md)
