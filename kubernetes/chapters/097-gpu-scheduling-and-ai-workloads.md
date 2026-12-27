# Chapter 097 — GPU Scheduling and AI Workloads

**Track:** Kubernetes Administration · **Part 20 — Advanced Platform Engineering and Production Operations**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, AI platform engineers, ML engineers  
**Prerequisites:** Chapters 021–025, 046–050, 076–090 and 096. Use PowerShell 7.4 or newer and kubectl. Hardware exercises require an approved disposable Linux cluster, an existing NVIDIA GPU pool, compatible images and a spending limit.

## Learning outcomes

Trace a GPU request from admission to a verified computation. Distinguish placement, device visibility, CUDA execution and inference quality. Compare sharing modes and calculate cost per successful request.

The worked path uses one exclusive GPU advertised through the NVIDIA device plugin. The serving example assumes an approved Triton image with a bundled test model. Skip live work when these prerequisites are unavailable. Record the highest stage actually verified.

## 1. GPU workload architecture

A team sees a Ready node and a scheduled Pod, but inference fails. Identify which stage has evidence before changing the driver.

| Stage | Responsible component | Evidence |
|---|---|---|
| Discovery | Host driver, device plugin and kubelet | Healthy devices and advertised resource name |
| Admission and placement | API server and scheduler | Admitted request, constraints, PodScheduled and assigned node |
| Device access | Kubelet, plugin and configured container runtime | Device allocation, container startup and driver visibility |
| Compute | CUDA libraries and framework | A synchronized operation with a checked result |
| Serving | Model server and Service | Ready endpoints, correct representative output and latency |

The scheduler selects a node before the container starts. It does not route individual inference requests. In the classic plugin path the kubelet coordinates device allocation on that node. A client reaches a ready backend through a Service or an approved frontend. A Ready node alone proves none of the application checks.

Dynamic Resource Allocation (DRA) provides a separate device allocation model involving drivers, DeviceClasses, ResourceSlices and ResourceClaims. Check the served APIs, Kubernetes version, driver and vendor support. Do not assume a DRA-only installation exposes the extended resource used below.

## 2. Lab 01 — Preflight inventory and safety

Confirm a fixed staging capacity or a tightly bounded scaling policy, the provider quota, effective hourly rate, owner, test duration and retirement plan. A single Pod can trigger a new node. Use a trusted dedicated kubeconfig with TLS verification and independent inventory values. No command installs drivers, changes taints or resizes pools.

```powershell
$ErrorActionPreference = 'Stop'
$kube = Read-Host 'Absolute path to approved kubeconfig'
$ctx = Read-Host 'Approved staging context'
$server = Read-Host 'Expected API URL'
$subject = Read-Host 'Expected Kubernetes username'
if (!(Test-Path -LiteralPath $kube -PathType Leaf) -or !$ctx -or !$subject -or $server -notlike 'https://*') { throw 'Check target inputs' }
$ns = 'ch097'
function Invoke-Ch097Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
function Confirm-Ch097Target {
    $view = Invoke-Ch097Kube config view --minify -o json | ConvertFrom-Json
    $remote = $view.clusters[0].cluster
    if ($remote.'insecure-skip-tls-verify') { throw 'TLS certificate verification is disabled' }
    $url = $remote.server
    if ($url -cne $server) { throw 'Wrong cluster' }
    $who = Invoke-Ch097Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($who -cne $subject) { throw 'Wrong identity' }
}
Confirm-Ch097Target
Invoke-Ch097Kube version
Invoke-Ch097Kube get nodes -o wide
Invoke-Ch097Kube get nodes -L 'node-pool,topology.kubernetes.io/zone'
$apis = Invoke-Ch097Kube api-resources -o name
```

**Approved staging setup.** Reserve an unused namespace. Stop if it exists or if other automation owns it. Keep the original session and UIDs for cleanup. Require platform safeguards for network isolation, image trust and admission before creating workloads.

```powershell
Confirm-Ch097Target
$nsUid = Invoke-Ch097Kube create namespace $ns -o 'jsonpath={.metadata.uid}'
function Confirm-Ch097Lab {
    Confirm-Ch097Target
    $live = Invoke-Ch097Kube get namespace $ns -o 'jsonpath={.metadata.uid}'
    if (!$nsUid -or $live -cne $nsUid) { throw 'Namespace changed' }
}
Confirm-Ch097Lab
Invoke-Ch097Kube -n $ns get 'resourcequotas,limitranges,networkpolicies'
```

Record node image, architecture, kernel, GPU model, allocation mode, driver, runtime, operator and plugin versions. Obtain the approved label, taints and runtime configuration from the pool owner.

## 3. Lab 02 — GPU node hardware and drivers

On an authorized GPU node, check the host NVIDIA driver:

```bash
nvidia-smi
nvidia-smi -L
cat /proc/driver/nvidia/version
```

Run these via approved node access/diagnostic tooling. They are **host shell commands**, not PowerShell commands to run on your Windows workstation. `nvidia-smi` failure suggests missing hardware visibility, driver or kernel module issues. Successful host `nvidia-smi` does not prove container GPU access.

The CUDA version displayed by nvidia-smi indicates driver capability. Inspect the actual image libraries and framework build separately. If host access is restricted, use supported provider evidence and record any gaps. Do not launch a privileged diagnostic Pod to bypass that restriction.

Check OS image, secure boot, kernel-driver compatibility and provider-specific GPU enablement. For managed services, prefer supported GPU node images and driver installation methods.

## 4. Lab 03 — NVIDIA runtime and device plugin

Identify who manages the driver, NVIDIA Container Toolkit, device plugin and monitoring. An operator can manage components of this stack. Avoid installing a second stack on provider-managed nodes. Record plugin configuration, resource names and any required RuntimeClass.

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube get daemonsets -A
Invoke-Ch097Kube get pods -A -o wide | Select-String 'nvidia|gpu'
$nodes = Invoke-Ch097Kube get nodes -o json | ConvertFrom-Json
foreach ($node in $nodes.items) {
    [pscustomobject]@{
        Node = $node.metadata.name
        Capacity = $node.status.capacity.'nvidia.com/gpu'
        Allocatable = $node.status.allocatable.'nvidia.com/gpu'
    }
}
```

A blank value can mean a different advertised resource, an absent plugin or an unsupported node. Check the actual node status and plugin logs. An unhealthy device can reduce allocatable while capacity remains unchanged. Allocatable describes the total available to schedule against, not the remaining free count. Subtract already assigned requests and check all other placement constraints. Utilization samples cannot reveal whether an idle device is reserved.

## 5. Lab 04 — GPU requests, limits and scheduling

For this extended resource request whole units. A GPU limit alone defaults the corresponding request to the same value. Explicit request and limit must match. A request without a limit is invalid. Sharing changes what a unit represents, not the integer requirement.

Save `gpu-budget.yaml`. A namespace ResourceQuota for the classic resource constrains requests. It does not reserve hardware or cap dollars. Confirm that the ResourceQuota admission controller is active.

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: gpu-budget
  namespace: ch097
spec:
  hard:
    requests.nvidia.com/gpu: "1"
```

**Approved staging change.** Wait for the quota controller to populate status.hard and verify zero usage. Stop if accounting is unavailable.

```powershell
Confirm-Ch097Lab
$quotaUid = Invoke-Ch097Kube -n $ns create -f './gpu-budget.yaml' -o 'jsonpath={.metadata.uid}'
Invoke-Ch097Kube -n $ns describe resourcequota gpu-budget
```

Save `gpu-smoke-test.yaml`. Use a verified digest for a non-root Linux image with Python, CUDA-enabled PyTorch and access to nvidia-smi. The reserved registry and zero digest below are deliberately unusable fixtures. Replace them before any live creation. Check the placement requirements in section 6 first.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: gpu-smoke-test
  namespace: ch097
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 300
  nodeSelector:
    kubernetes.io/os: linux
    node-pool: gpu-reserved
  tolerations:
    - key: dedicated
      operator: Equal
      value: gpu
      effect: NoSchedule
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: check
      image: registry.example.com/ai/torch@sha256:0000000000000000000000000000000000000000000000000000000000000000
      command: ["python", "-c"]
      args:
        - |
          import subprocess
          subprocess.run(["nvidia-smi", "-L"], check=True)
          import torch
          print("Framework:", torch.__version__, "CUDA build:", torch.version.cuda)
          if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
              raise RuntimeError("Expected exactly one visible CUDA device")
          x = torch.tensor([2.0, 3.0], device="cuda:0")
          result = (x * x).sum()
          torch.cuda.synchronize(0)
          if not result.is_cuda or result.item() != 13.0:
              raise RuntimeError("GPU computation failed")
          print("CUDA_CHECK_OK", torch.cuda.get_device_name(0))
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 250m, memory: 1Gi}
        limits:
          cpu: "1"
          memory: 2Gi
          nvidia.com/gpu: 1
```

**Server preview.** Inspect the admitted GPU request and any injected runtime settings. This verifies neither scheduling nor image availability.

```powershell
Confirm-Ch097Lab
$reviewedHash = (Get-FileHash './gpu-smoke-test.yaml' -Algorithm SHA256).Hash
$preview = Invoke-Ch097Kube -n $ns create '--dry-run=server' -f './gpu-smoke-test.yaml' -o json | ConvertFrom-Json
$check = @($preview.spec.containers | Where-Object { $_.name -eq 'check' })
if ($preview.kind -cne 'Pod' -or $preview.metadata.name -cne 'gpu-smoke-test' -or
    $preview.metadata.namespace -cne $ns -or $preview.spec.containers.Count -ne 1 -or
    $preview.spec.initContainers -or $preview.spec.activeDeadlineSeconds -ne 300 -or
    $preview.spec.restartPolicy -cne 'Never' -or $check.Count -ne 1 -or
    $check[0].resources.limits.'nvidia.com/gpu' -ne '1' -or $check[0].resources.requests.'nvidia.com/gpu' -ne '1') { throw 'Check admitted GPU request' }
```

## 6. Lab 05 — GPU affinity, taints and tolerations

For both manifests verify the example node-pool label and dedicated=gpu:NoSchedule taint. Adapt both files consistently. Check the provider's runtime requirements, including runtimeClassName if needed. Do not assume the example keys exist.

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube get nodes -l 'node-pool=gpu-reserved' -o wide
Invoke-Ch097Kube get nodes -l 'node-pool=gpu-reserved' -o 'custom-columns=NODE:.metadata.name,TAINTS:.spec.taints'
```

A selector restricts eligible nodes. A matching toleration permits placement but does not direct the Pod there. NoSchedule affects new scheduling and does not evict existing Pods. NoExecute can trigger eviction. Review all taints, zones, affinity rules and storage topology. Protect trusted labels and pool access with admission and RBAC.

**Optional billable creation.** After confirming image provenance, available capacity and quota, use the reviewed file from the preview. Set an external cleanup timer. A Pod deadline does not bound time spent waiting for placement.

```powershell
Confirm-Ch097Lab
$quota = Invoke-Ch097Kube -n $ns get resourcequota gpu-budget -o json | ConvertFrom-Json
if (!$quotaUid -or $quota.metadata.uid -cne $quotaUid -or $quota.status.hard.'requests.nvidia.com/gpu' -ne '1' -or $quota.status.used.'requests.nvidia.com/gpu' -ne '0') { throw 'Review quota' }
$image = $check[0].image
if ($image -match 'registry[.]example[.]com|sha256:0{64}' -or $image -cnotmatch '@sha256:[a-f0-9]{64}$') { throw 'Replace image fixture and repeat preview' }
if ((Get-FileHash './gpu-smoke-test.yaml' -Algorithm SHA256).Hash -cne $reviewedHash) { throw 'Manifest changed' }
$podUid = Invoke-Ch097Kube -n $ns create -f './gpu-smoke-test.yaml' -o 'jsonpath={.metadata.uid}'
Invoke-Ch097Kube -n $ns get pod gpu-smoke-test -o wide
```

## 7. Lab 06 — Diagnose Pending GPU Pods

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube -n $ns describe pod gpu-smoke-test
Invoke-Ch097Kube -n $ns get events '--sort-by=.metadata.creationTimestamp'
Invoke-Ch097Kube describe nodes -l 'node-pool=gpu-reserved'
```

| Observation | Check next |
|---|---|
| No Pod persisted | Read the API response for quota, schema or policy rejection. For a Deployment inspect ReplicaSet events. |
| No node assignment and FailedScheduling | Compare requested GPU units with allocatable minus assigned requests per eligible node. Check CPU, memory, labels, affinity, taints and volume topology. |
| Eligible pool cannot expand | Check autoscaler decisions, pool bounds, cloud quota, zone availability and provisioning delay. |
| Assigned but still Pending | Inspect image pulls, sandbox and volume events, plugin allocation and runtime configuration. |
| Container started and failed | Read its exit status and logs before changing placement. |

A cluster with two nodes each offering one free GPU cannot fit a single Pod that requires two on the same node. Conversely, a second one-unit Pod can be rejected by the lab quota before the scheduler sees it. Do not remove the request or broaden tolerations to hide a placement failure.

## 8. Lab 07 — CUDA runtime verification

Record the runtime image ID alongside the reviewed image reference. Check the named container termination result as well as the log marker. An image ID can refer to a platform-specific artifact. The smoke Pod runs the test embedded in section 5. It lists devices, checks the CUDA build and visible device count, then computes 2² + 3² on cuda:0 and synchronizes before reading the result. Missing nvidia-smi can reflect the image or missing utility capability even when compute libraries are available.

```powershell
Confirm-Ch097Lab
function Get-Ch097Smoke {
    Confirm-Ch097Lab
    $item = Invoke-Ch097Kube -n $ns get pod gpu-smoke-test -o json | ConvertFrom-Json
    if (!$podUid -or $item.metadata.uid -cne $podUid) { throw 'Smoke Pod changed' }
    return $item
}
$smoke = Get-Ch097Smoke
if ($smoke.spec.containers.Count -ne 1 -or $smoke.spec.initContainers -or
    $smoke.spec.containers[0].name -cne 'check' -or $smoke.spec.containers[0].image -cne $image -or
    $smoke.spec.containers[0].resources.requests.'nvidia.com/gpu' -ne '1' -or
    $smoke.spec.containers[0].resources.limits.'nvidia.com/gpu' -ne '1' -or
    $smoke.spec.activeDeadlineSeconds -ne 300 -or $smoke.spec.restartPolicy -cne 'Never') {
    throw 'Live Pod differs from the reviewed exercise. Follow section 18.'
}
Invoke-Ch097Kube -n $ns wait '--for=jsonpath={.status.phase}=Succeeded' pod/gpu-smoke-test '--timeout=360s'
$smoke = Get-Ch097Smoke
$lines = Invoke-Ch097Kube -n $ns logs gpu-smoke-test -c check
$verified = Get-Ch097Smoke
$result = @($verified.status.containerStatuses | Where-Object name -eq check)
if ($result.Count -ne 1 -or $result[0].restartCount -ne 0 -or !$result[0].state.terminated -or
    $result[0].state.terminated.exitCode -ne 0 -or !$result[0].imageID -or
    $verified.metadata.deletionTimestamp -or $verified.status.phase -cne 'Succeeded' -or
    $verified.spec.containers.Count -ne 1 -or $verified.spec.containers[0].image -cne $image -or
    @($lines | Where-Object { $_ -cmatch '^CUDA_CHECK_OK .+' }).Count -ne 1) { throw 'Unverified GPU result' }
$smoke.spec.nodeName
$result[0].imageID
$lines
```

On failure or timeout stop, collect events and logs where available, and follow section 18. A timeout does not cancel a Pod. Confirm the assigned node matches the approved pool and the container exited successfully. A successful scalar calculation is evidence of basic CUDA execution only.

Before the model lab, remove the smoke Pod using section 18's first block and confirm GPU quota usage returns to zero. Keep the quota and namespace until all tests finish.

## 9. Lab 08 — GPU isolation and sharing modes

| Mode | What a requested unit may represent | Operational limit |
|---|---|---|
| Exclusive classic plugin | One whole GPU in the configuration used here | Verify the actual plugin mode and device access controls. |
| MIG | A hardware partition on supported devices | Single and mixed strategies can expose different names. Check the exact profile and available instances. |
| Time-slicing | A logical replica sharing a physical device | Advertised slots do not multiply VRAM or guarantee a proportional compute share. Memory and fault isolation are limited. |
| MPS | Concurrent CUDA clients sharing a supported device | Verify version-specific support, resource partitioning and compatibility restrictions. |

For example, four physical GPUs with four time-sliced replicas each can advertise 16 slots. They still provide four physical GPUs. Do not charge for 16 full devices or equate unused logical slots with free memory. DRA is an allocation interface, not a hardware isolation mode. Confirm the exact resource name before adapting quotas, alerts or tests. Treat MIG reconfiguration as a disruptive change requiring workload evacuation and recovery planning.

## 10. Lab 09 — Deploy a model-serving workload

**Optional billable GitOps template.** Save `model-server.yaml`. Require an approved non-root Triton image containing a versioned model repository at /models, including a model named demo configured for GPU execution. Replace the reserved registry and zero digest. Verify the model checksum, writable paths, backend compatibility, shared memory needs and device memory budget. Do not embed credentials or fetch unreviewed model code at startup.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: model-server
  namespace: ch097
spec:
  replicas: 1
  strategy: {type: Recreate}
  progressDeadlineSeconds: 900
  selector:
    matchLabels: {app: model-server}
  template:
    metadata:
      labels: {app: model-server}
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
        node-pool: gpu-reserved
      tolerations:
        - {key: dedicated, operator: Equal, value: gpu, effect: NoSchedule}
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: server
          image: registry.example.com/ai/triton-demo@sha256:0000000000000000000000000000000000000000000000000000000000000000
          command: ["tritonserver"]
          args: ["--model-repository=/models", "--strict-readiness=true"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: "2", memory: 8Gi}
            limits:
              memory: 16Gi
              nvidia.com/gpu: 1
          ports:
            - {name: http, containerPort: 8000}
          startupProbe:
            httpGet: {path: /v2/health/ready, port: http}
            periodSeconds: 10
            timeoutSeconds: 3
            failureThreshold: 60
          readinessProbe:
            httpGet: {path: /v2/models/demo/ready, port: http}
            periodSeconds: 5
            timeoutSeconds: 3
---
apiVersion: v1
kind: Service
metadata:
  name: model-server
  namespace: ch097
spec:
  type: ClusterIP
  selector: {app: model-server}
  ports:
    - {name: http, port: 8000, targetPort: http}
```

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube -n $ns create '--dry-run=server' -f './model-server.yaml'
Invoke-Ch097Kube -n $ns describe resourcequota gpu-budget
```

The preview validates the Deployment and Service. It does not admit or run a child Pod. Use [Chapter 091](091-gitops-with-argo-cd-and-flux.md) to deploy the reviewed revision only after the single GPU is free, quota is available and a cleanup owner and end time are recorded. Limit access to the approved test client using enforced network controls. ClusterIP alone does not authenticate callers.

Recreate avoids a normal rolling surge during an update but permits downtime. A single replica cannot provide uninterrupted service. The startup probe allows roughly ten minutes of failed checks after container startup. Include scheduling, image pull and model loading separately in the rollout budget. A progress deadline reports stalled progress and does not trigger automatic rollback.

## 11. Lab 10 — Model-serving health and performance

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube -n $ns rollout status deployment/model-server '--timeout=960s'
Invoke-Ch097Kube -n $ns get 'deployments,pods,services' -o wide
Invoke-Ch097Kube -n $ns get endpointslices -l 'kubernetes.io/service-name=model-server' -o yaml
Invoke-Ch097Kube -n $ns logs deployment/model-server -c server '--since=20m' '--tail=80'
if ($apis -contains 'pods.metrics.k8s.io') { Invoke-Ch097Kube -n $ns top pods '--containers' }
```

From an authorized in-cluster client, check `http://model-server.ch097.svc:8000/v2/models/demo/ready`. Then POST an approved synthetic request to /v2/models/demo/infer using the exact input names, data types and shapes from the model metadata. Verify output names, shape and values against a known fixture with a defined tolerance. Confirm the loaded backend used the intended GPU with model configuration and correlated device telemetry. HTTP readiness alone cannot establish inference correctness.

Set concurrency, input distribution, warm-up duration and SLO thresholds before testing. Separate cold-start from steady-state latency. Record p50/p95, queue time, throughput, errors and model quality. Include first-token latency and token throughput only for applicable generative models. kubectl top supplies CPU and host memory metrics, not VRAM.

## 12. Lab 11 — GPU observability

Use the supported GPU telemetry stack, such as NVIDIA DCGM Exporter with Prometheus. Confirm the actual collection configuration before using dashboard queries.

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube get daemonsets -A
if ($apis -contains 'servicemonitors.monitoring.coreos.com') {
    Invoke-Ch097Kube get servicemonitors.monitoring.coreos.com -A
}
Invoke-Ch097Kube get pods -A -o wide | Select-String 'dcgm|gpu|nvidia'
```

ServiceMonitor discovery only indicates that an API exists. Confirm healthy scrape targets, current samples and expected device labels. Join node and device UUID to the correct workload over time. Verify attribution in the deployed sharing mode before producing per-Pod costs. Do not duplicate device-wide samples across time-sliced consumers.

| Signal | Correlate with | Action |
|---|---|---|
| Missing samples | Scrape status, exporter health and device inventory | Mark unknown until coverage returns |
| Framebuffer use rising | Active models, batch size, context length and allocator behavior | Reproduce the peak before lowering concurrency |
| GPU errors or thermal events | Driver events, ECC support, node health and falling allocatable | Escalate under hardware procedures |
| Queue growth | Ready replicas, GPU activity, CPU and input throughput | Locate the bottleneck before scaling |

Test routing with an approved alert fixture. Record trigger time, receipt and recovery without disrupting a device.

## 13. Lab 12 — Scaling and cost controls

Track demand, available GPU slots, ready replicas and cold-start delay separately. A queue-based scaler can request more Pods while quota or pool limits keep them unavailable. The one-unit exercise quota intentionally prevents overlapping full-GPU replicas. Do not enable automatic scaling for this lab.

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube -n $ns get hpa
Invoke-Ch097Kube -n $ns describe resourcequota gpu-budget
Invoke-Ch097Kube get nodes -L 'node-pool,topology.kubernetes.io/zone'
```

A warm pool trades idle cost for predictable latency. For asynchronous jobs compare checkpointed interruptible capacity with the cost of retries. For inference evaluate batching, model consolidation or quantization against a quality baseline. Verify that the scaling mechanism can wake from zero and serve the first request within the SLO before adopting scale-to-zero.

**Offline example.** Two nodes run for three hours at a hypothetical USD 2.50 per node-hour. Additional metered services cost USD 3. There are 12,000 successful requests. The effective node rate already includes accelerators.

```powershell
function Get-Ch097Cost {
    param([Parameter(Mandatory)][decimal]$NodeHours,[Parameter(Mandatory)][decimal]$NodeRate,
          [Parameter(Mandatory)][decimal]$OtherCost,[Parameter(Mandatory)][long]$Successes)
    if ($NodeHours -lt 0 -or $NodeRate -lt 0 -or $OtherCost -lt 0 -or $Successes -lt 0) { throw 'Check inputs' }
    $total = $NodeHours * $NodeRate + $OtherCost
    $unit = $null
    if ($Successes -gt 0) { $unit = [decimal]::Round($total * 1000 / $Successes,4) }
    [pscustomobject]@{ TotalUSD=$total; USDPerThousand=$unit }
}
Get-Ch097Cost -NodeHours 6 -NodeRate 2.50d -OtherCost 3 -Successes 12000
```

Expect USD 18 total and USD 1.50 per 1,000 successes. With zero successes the unit cost is undefined. Include retries in spend and count completed business requests once. Compare the same model revision, token mix and service quality. Use [Chapter 094](094-kubernetes-cost-management-and-finops.md) to reconcile actual provider charges, including idle hours after Pod deletion.

## 14. Lab 13 — GPU workload security

Use approved images, scan dependencies, pin digests, restrict model and artifact sources, protect tokens via workload identity/secrets management and constrain egress. Separate privileged infrastructure components from the application workload. Do not grant a model server privileged mode or host device mounts to fix discovery. Review exceptions individually with platform security. Treat user prompts, retrieved documents and model artifacts as potentially sensitive data.

Verify the model repository and dependencies as executable supply-chain inputs. Review remote code execution options and allow only trusted model loaders. Keep prompt bodies, tokens and raw server logs out of evidence packages. Test allowed and denied client paths.

Multi-tenant GPU sharing introduces memory isolation, model-data exposure and noisy-neighbor risks. Strong tenant boundaries may require dedicated GPU nodes or clusters.

## 15. Lab 14 — Failure simulation and recovery

Use this matrix as a tabletop or in a separately approved scheduler test environment with synthetic capacity and no infrastructure autoscaler. Assume one eligible Linux node, one advertised GPU, eight CPU cores, the section 6 taint and no other workload. Evaluate scheduling independently of the one-unit namespace quota. Never disable a real quota to obtain a scheduler error.

| Change from smoke Pod | Expected evidence |
|---|---|
| GPU limit 500m | API rejects fractional quantity |
| Request one and limit two GPUs | API rejects inconsistent quantities |
| GPU request with no GPU limit | API rejects missing limit |
| Nonmatching pool label | Scheduler reports selector or affinity mismatch |
| Remove dedicated toleration | Scheduler reports untolerated taint |
| Set CPU request and limit to 12 cores | Insufficient CPU |
| Request two GPU units through the limit | Insufficient GPU on the single node |
| Original request with clean capacity | Pod binds to the eligible node |
| Second one-unit Pod while the first remains assigned | Insufficient GPU if evaluated by the scheduler |

For the live recovery plan preserve the UID, event, approved revision and UTC timeline. Correct an invalid selector in the owning source. A stand-alone Pod generally requires replacement for a selector change. Remove only the verified fixture, recreate from the corrected source and check scheduling, compute and service recovery separately. Never edit the host driver or install a CPU-only image on a paid node solely to demonstrate an expected failure.

## 16. Production troubleshooting runbook

| Symptom | Inspect | Likely cause | Safe action |
|---|---|---|---|
| Node Ready but GPU allocatable missing | Device plugin logs, driver, runtime | Discovery/plugin failure | Repair supported stack |
| No Pod created | API response and ReplicaSet events | Quota or admission rejection | Correct the request or review budget |
| Pod Pending | Node assignment and events | Placement shortage or container startup failure | Diagnose the failing stage |
| `nvidia-smi` fails in container | Host driver, runtime toolkit, allocation | Device exposure failure | Validate runtime integration |
| CUDA unavailable in framework | Image build, CUDA libs, driver | CPU-only image or incompatibility | Use supported image |
| vLLM cannot infer device | CUDA availability, plugin, image | Runtime/framework mismatch | Verify end-to-end CUDA |
| Container OOMKilled | Termination state, host RAM, cgroup limits and node events | Host memory pressure or container limit | Review CPU-side memory peaks and limits |
| CUDA out of memory | Framework logs, VRAM, model and batch size | Device allocation failure or fragmentation | Reduce concurrency or memory demand and retest quality |
| GPU idle but high bill | Node-hours, autoscaling floor | Overprovisioned dedicated pool | Consolidate with SLO review |
| Slow first request | Model download/load, cache | Cold start | Warm pool or optimize startup |
| High GPU utilization, poor throughput | Batching, queue, CPU, network | Compute saturation or pipeline contention | Profile end-to-end |

## 17. Lab 15 — Operational acceptance

Record Pass, Fail or Not run with UTC time, platform and image versions, operator, expected outcome and sanitized evidence. A synthetic node can verify scheduler logic only.

- [ ] GPU hardware, driver, runtime, plugin and Kubernetes versions inventoried.
- [ ] `nvidia.com/gpu` allocatable confirmed on intended nodes.
- [ ] GPU smoke-test Pod schedules and executes `nvidia-smi`.
- [ ] CUDA operation returns the verified value on the intended GPU.
- [ ] Taints, selectors, affinity and quotas tested with negative controls.
- [ ] Model server starts, becomes ready and serves a representative request.
- [ ] p95 latency, throughput, queue depth and GPU memory baselined.
- [ ] Metrics, alerts and GPU-to-workload attribution verified.
- [ ] Sharing/isolation mode documented and reviewed.
- [ ] Cost per unit of work and scale-up behavior measured.
- [ ] Incident recovery demonstrated in staging.
- [ ] Independent technical review and runtime evidence recorded.

## 18. Cleanup and cost hygiene

**First teardown step, before serving.** Use only for the directly created smoke Pod. Verify the UID in the original exclusive session and preserve logs first. For a timed-out Pod use the same identity checks. Do not wait indefinitely for it to start.

```powershell
$last = Get-Ch097Smoke
if ($last.metadata.ownerReferences -or $last.metadata.finalizers) { throw 'Review ownership and dependencies' }
Invoke-Ch097Kube -n $ns delete pod gpu-smoke-test '--timeout=120s'
Invoke-Ch097Kube -n $ns describe resourcequota gpu-budget
```

If setup was partial or the UID is missing, stop and reconcile with the owner. UID checks cannot prevent a simultaneous replacement.

**Final teardown.** Retire the model Deployment and Service through the owning GitOps path. Confirm actual removal even when pruning is disabled. Check parent automation, dependent workloads and storage. Preserve the namespace quota until all workloads are gone.

```powershell
Confirm-Ch097Lab
Invoke-Ch097Kube -n $ns get 'deployments,replicasets,pods,services,pvc,resourcequotas'
```

Have the platform owner retire the verified quota and namespace after complete inventory and approval. Confirm the pool's actual node count, minimum capacity, instance termination times and residual disk or network charges against provider records. Never remove shared GPU nodes or drivers as lab cleanup.

## References

- [Kubernetes GPU scheduling](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/)
- [Device plugins](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/device-plugins/)
- [Dynamic Resource Allocation](https://kubernetes.io/docs/concepts/resource-management/dynamic-resource-allocation/)
- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Container resources](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Pod probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [NVIDIA Kubernetes device plugin](https://github.com/NVIDIA/k8s-device-plugin)
- [NVIDIA GPU sharing](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/gpu-sharing.html)
- [NVIDIA MIG configuration](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/gpu-operator-mig.html)
- [DCGM Exporter](https://docs.nvidia.com/datacenter/dcgm/latest/installation/install-dcgm-exporter.html)
- [NVIDIA System Management Interface](https://docs.nvidia.com/deploy/nvidia-smi/index.html)
- [PyTorch CUDA availability](https://docs.pytorch.org/docs/stable/generated/torch.cuda.is_available.html)
- [PyTorch CUDA synchronization](https://docs.pytorch.org/docs/stable/generated/torch.cuda.synchronize.html)
- [Triton model repository](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/user_guide/model_repository.html)
- [Inference protocol and health endpoints](https://github.com/kserve/open-inference-protocol/blob/main/specification/protocol/inference_rest.md)

**Status — Draft.** GPU hardware, CUDA execution, live inference, provider cost reconciliation and independent technical review remain pending.

---

[← Previous · 096](096-crds-operators-and-custom-controllers.md) · [Chapter index](../README.md) · [Next · Chapter 098 — Multi-Cluster Administration and Fleet Management →](098-multi-cluster-administration-and-fleet-management.md)
