# Chapter 004 — Control Plane, Worker Nodes and etcd

**Track:** Kubernetes Administration · **Part:** 01 — Kubernetes Fundamentals · **Level:** Intermediate · **Status:** Draft — lab execution pending

## 1. Learning objectives

After this chapter, you should be able to:
1. Explain control-plane and worker-node responsibilities, failure domains, and operational ownership.
2. Understand how API server, scheduler, controller manager, kubelet, runtime, and etcd interact.
3. Explain etcd consistency, quorum, membership, snapshots, and safe recovery boundaries.
4. Inspect control-plane and node health using Kubernetes APIs and a disposable kind cluster.
5. Simulate a worker-node outage without changing a production cluster.
6. Interpret node conditions, Pod placement, controller reconciliation, and workload availability.
7. Differentiate self-managed Kubernetes from EKS, AKS, and GKE operations.

## 2. Architecture and failure domains

Suppose the API server responds immediately, but both web replicas disappear from service at the same time. Where were they running? A **failure domain** is a set of resources that can fail together. In this lab two Pods share one worker, and both kind nodes share one Docker host.

| Failure | What may keep working | What to check first |
|---|---|---|
| One application container exits | A second ready replica can serve while the kubelet restarts the failed container | Restart count, previous logs and readiness |
| The only eligible worker stops | The API server and controllers on the control-plane node can still respond | Worker Lease renewal, node conditions and placement rules |
| API server is unreachable | Existing containers and previously programmed network rules may continue working | Scope of client errors, endpoint reachability and API readiness |
| etcd loses its voting majority | Running workloads may continue, but the API cannot reliably persist changes | Member connectivity, leader and storage health |
| The Docker host fails | Neither lab node has an independent host | Host health and the availability of external backups |

As in Chapter 003, the scheduler records assignments through the API. The kubelet observes those assignments and manages containers locally. Only the API server normally talks directly to etcd among these core components. This separation explains how application traffic and API health can disagree.

## 3. Control-plane components

| Component | Function | Failure signals | Operator focus |
|---|---|---|---|
| kube-apiserver | Authenticates, authorizes, validates and serves API requests | API errors, high latency, readiness failure | Endpoint reachability, audit/errors, etcd dependency |
| etcd | Strongly consistent API-state store | Quorum loss, latency, disk pressure, failed proposals | Member health, storage, snapshots, tested restore |
| kube-scheduler | Chooses nodes for eligible Pods | Unassigned Pods without recent scheduling decisions | Scheduler leadership, API access, then placement constraints |
| kube-controller-manager | Runs reconciliation loops | Delayed reconciliation, missing replacements | Controller health, API connectivity, work queues |
| cloud-controller-manager | Cloud-specific node and load balancer integrations | Cloud resource reconciliation failures | Provider permissions, API quotas, controller logs |

A fresh `FailedScheduling` event can indicate a working scheduler rejecting an impossible request. Check its reason before diagnosing a scheduler outage.

Control-plane processes are often static Pods in kubeadm/kind. Managed platforms hide or abstract much of this infrastructure.

## 4. Worker-node components

- **kubelet:** receives assigned Pod specifications and reports node/Pod status.
- **Container runtime:** containerd or CRI-O handles images, sandboxes, and containers through CRI.
- **CNI:** provisions Pod networking, with implementation depending on the cluster.
- **Service dataplane:** commonly kube-proxy, or an alternative eBPF-based implementation.
- **CSI node plugin:** where installed, stages and publishes volumes on a node. Controller-side components handle attachment where required.

### Node status and conditions

The kubelet reports Node status and periodically renews a Lease in `kube-node-lease`. Inspect both when diagnosing a silent node.

- `Ready=True` means the node reports healthy. A cordoned node can still be Ready, and placement constraints can still exclude it.
- `Ready=False` indicates an unhealthy node. `Ready=Unknown` typically means the control plane has stopped hearing from it.
- The summary from `kubectl get nodes` can display **NotReady** for either False or Unknown. Inspect the underlying condition, its reason and the Lease renewal time.
- Check `MemoryPressure`, `DiskPressure` and `PIDPressure` separately. Verify workload availability with application-level checks.

### Control-plane nodes can run Pods

In this kubeadm-style layout the control-plane node also runs kubelet and a runtime. An externally hosted control plane need not register its hosts as cluster Nodes. It may be tainted to discourage regular workloads, but this is a scheduling policy, not a hard architectural separation. This chapter uses a two-node kind cluster: one control-plane node and one worker.

## 5. etcd fundamentals

### 5.1 What etcd stores

etcd stores Kubernetes cluster API objects and metadata, not application database files or container image layers. Kubernetes resource objects may include Secrets, so access to etcd data and snapshots must be tightly controlled and encrypted at rest according to policy.

### 5.2 Consensus and quorum

etcd uses Raft consensus. A cluster of **N voting members** generally requires a majority: `floor(N/2)+1`.

| Voting members | Quorum | Tolerated voting-member failures |
|---:|---:|---:|
| 1 | 1 | 0 |
| 2 | 2 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |

A three-member etcd cluster tolerates one member failure, assuming remaining members can communicate and are healthy. More members do not automatically improve performance; network latency and disk fsync performance matter.

**Worked example.** A partition splits five voting members into groups of three and two. Only the group of three can form a majority and commit updates after any necessary leader election. Four voters require three votes, so moving from three to four adds no failure tolerance. A learner replicates data but does not count toward quorum until promoted. Count voting members separately from workers. This two-node kind cluster has one etcd voter and no tolerance for losing that voter.

### 5.3 Operational risks

- Slow disks and fsync latency can increase API write latency.
- Without quorum, etcd cannot commit new writes. Recovering connectivity to the existing majority can avoid a restore.
- Defragmentation, compaction, membership changes, and restore operations require version-specific procedures and maintenance controls.
- Snapshot creation and **restoration** are separate competencies. A snapshot that has never been restored in a test environment is not a proven recovery strategy.
- A restored etcd snapshot represents a **point-in-time** API state. It does not automatically restore application data stored in external databases or persistent volumes.

**Recovery planning.** Suppose the last snapshot is from 09:00 and a Deployment changed at 09:10. Restoring that snapshot can bring back the old Deployment while an external database still contains newer writes. A recovery rehearsal should verify API objects, encryption keys, volume data and application consistency together. For Kubernetes consumers, the etcd 3.6 recovery guide recommends a revision bump and marking revisions compacted so cached watchers can resynchronize. Follow the procedure for the installed version.

**Production warning:** Never experiment with `etcdctl member remove`, direct key writes, snapshot restoration, or stopping etcd members on a live cluster. The hands-on lab below is deliberately read-only with respect to etcd.

## 6. Prerequisites and environment

Use Windows PowerShell with:
- Docker Desktop running Linux containers with kind using the Docker provider
- `kind` and `kubectl`
- Approximately 4 CPUs and 6 GiB available RAM recommended for the two-node lab; requirements vary
- Internet access to pull the kind node image and NGINX image, unless cached

Use one PowerShell session. Run each block separately and stop on errors. Verify the active Docker context points to your disposable local engine. This exercise uses a mutable NGINX tag for convenience.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

This is a disposable local exercise. Do not reuse an EKS, AKS, GKE, staging, or production context.

## 7. Lab A — Build a control-plane + worker cluster

### Step A1 — Write the cluster configuration

Start in a writable parent directory. The commands create a fresh lab folder. If the cluster or folder already exists, inspect it before starting a new run.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch004') { throw 'Check existing clusters' }
$labDir = New-Item -ItemType Directory -Path .\k8s-ch004 -ErrorAction Stop
$labConfig = Join-Path $labDir.FullName 'kind.kubeconfig'
Set-Location -LiteralPath $labDir.FullName -ErrorAction Stop
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\kind-ch004.yaml
```

### Step A2 — Create and inspect

```powershell
kind create cluster --name k8s-admin-ch004 --config .\kind-ch004.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect cluster creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch004-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch004Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch004 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
function Assert-Ch004Engine {
    if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Docker environment changed' }
    $plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch004-control-plane
    if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Check the original cluster' }
    $current = docker context show
    if ($LASTEXITCODE -ne 0 -or !$labEngine -or $current -ne $labEngine) { throw 'Docker context changed' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch004Kubectl wait --for=condition=Ready node/k8s-admin-ch004-control-plane node/k8s-admin-ch004-worker --timeout=180s
Invoke-Ch004Kubectl get nodes -o wide
Invoke-Ch004Kubectl get nodes --show-labels
```

Verify the context is `kind-k8s-admin-ch004`, both nodes are Ready and the worker has `kubernetes.io/hostname=k8s-admin-ch004-worker`. The helper pins every cluster request to this configuration and context. Keep the kubeconfig private.

### Step A3 — Identify node components

```powershell
Invoke-Ch004Kubectl describe node k8s-admin-ch004-worker
Invoke-Ch004Kubectl get nodes -o custom-columns='NAME:.metadata.name,RUNTIME:.status.nodeInfo.containerRuntimeVersion,KUBELET:.status.nodeInfo.kubeletVersion'
Invoke-Ch004Kubectl -n kube-system get pods -o wide
Invoke-Ch004Kubectl -n kube-system get daemonsets
```

**Expected:** runtime and kubelet versions, node capacity and conditions, control-plane static Pods, and cluster add-ons. The exact DaemonSet list depends on the kind/Kubernetes release.

## 8. Lab B — Inspect control-plane health and etcd safely

### Step B1 — API health and component visibility

```powershell
Invoke-Ch004Kubectl cluster-info
Invoke-Ch004Kubectl get --raw /livez
Invoke-Ch004Kubectl get --raw /readyz
Invoke-Ch004Kubectl -n kube-system get pods -l component=kube-apiserver
Invoke-Ch004Kubectl -n kube-system get pods -l component=kube-scheduler
Invoke-Ch004Kubectl -n kube-system get pods -l component=kube-controller-manager
Invoke-Ch004Kubectl -n kube-system get pods -l component=etcd
```

**Expected:** healthy API endpoints return `ok`; control-plane Pods appear in kube-system on a typical kind installation. The liveness check reports whether the API server is alive. Readiness checks whether it can accept traffic. Neither establishes that workloads are reachable. Some distributions restrict these endpoints or use different Pod labels.

### Step B2 — Inspect etcd Pod and logs (read-only)

```powershell
Invoke-Ch004Kubectl -n kube-system get pod -l component=etcd -o wide
Invoke-Ch004Kubectl -n kube-system logs -l component=etcd --tail=40 --prefix=true
Invoke-Ch004Kubectl -n kube-system describe pod -l component=etcd
```

**Expected:** one etcd static Pod in this single-control-plane kind cluster. The API displays a mirror Pod. A short log tail may omit startup or election activity. Log lines vary by release and may include benign warnings; interpret them in context.

### Step B3 — Optional local-only etcd endpoint status

Run the client in the etcd container, where the binary and mounted certificates are commonly available. First check the Pod name and volume mounts in B2. Skip this step if the layout differs, access is denied or the client is missing. Do not copy private keys out of the container or disable TLS verification.

```powershell
$etcdArgs = @(
    '--endpoints=https://127.0.0.1:2379'
    '--cacert=/etc/kubernetes/pki/etcd/ca.crt'
    '--cert=/etc/kubernetes/pki/etcd/healthcheck-client.crt'
    '--key=/etc/kubernetes/pki/etcd/healthcheck-client.key'
    '--write-out=table'
)
Invoke-Ch004Kubectl -n kube-system exec etcd-k8s-admin-ch004-control-plane -c etcd '--' etcdctl @etcdArgs endpoint status
```

Record the member ID, version, database size and leader flag. A healthy single voter should report itself as leader after election. This status sample describes one endpoint. It cannot demonstrate failover, prove write availability across a partition or validate a backup.

## 9. Lab C — Pod placement and worker-node disruption

### Step C1 — Deploy an application on the worker

```powershell
Invoke-Ch004Kubectl create namespace ch004
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: worker-web
  namespace: ch004
spec:
  replicas: 2
  selector:
    matchLabels:
      app: worker-web
  template:
    metadata:
      labels:
        app: worker-web
    spec:
      nodeSelector:
        kubernetes.io/hostname: k8s-admin-ch004-worker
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
              cpu: 250m
              memory: 128Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch004-worker-web.yaml

Invoke-Ch004Kubectl apply --dry-run=server -f .\ch004-worker-web.yaml
Invoke-Ch004Kubectl apply -f .\ch004-worker-web.yaml
Invoke-Ch004Kubectl -n ch004 rollout status deployment/worker-web --timeout=180s
Invoke-Ch004Kubectl -n ch004 get pods -o wide
```

**Expected:** two Pods are Ready on `k8s-admin-ch004-worker`. If Pods remain Pending, inspect `Invoke-Ch004Kubectl -n ch004 describe pods -l app=worker-web` and verify the node hostname label. Node labels are implementation-specific, so confirm the actual value rather than guessing in other environments.

### Step C2 — Simulate a worker outage (disposable cluster only)

Record the worker identity and baseline. Verify the two replicas share the same node. The readiness probe tests HTTP on each Pod. No Service or external client is configured, so this exercise measures node and Pod state only.

```powershell
Assert-Ch004Engine
$worker = 'k8s-admin-ch004-worker'
$workerId = docker inspect --type container --format '{{.Id}}' $worker
if ($LASTEXITCODE -ne 0 -or $workerId -notmatch '^[a-f0-9]{64}$') { throw 'Check worker identity' }
$members = @(kind get nodes --name k8s-admin-ch004)
if ($LASTEXITCODE -ne 0 -or $members -notcontains $worker) { throw 'Unexpected kind membership' }
function Get-Ch004WorkerState {
    $node = Invoke-Ch004Kubectl --request-timeout=10s get node $worker -o json | ConvertFrom-Json
    $node.status.conditions | Where-Object { $_.type -eq 'Ready' } | Select-Object status,reason,lastTransitionTime
    Invoke-Ch004Kubectl --request-timeout=10s -n kube-node-lease get lease $worker -o 'custom-columns=RENEWED:.spec.renewTime'
    Invoke-Ch004Kubectl --request-timeout=10s -n ch004 get pods -o wide
}
Get-Ch004WorkerState
```

Run the next block as a unit. Docker requests a stop and may force termination after its grace period. This simulates a stopped worker, not every network partition or power failure. The loop samples the Ready condition for up to about two minutes plus API response time. The `finally` block attempts to restart the same container even if an inspection fails. Closing PowerShell or losing Docker can interrupt recovery.

```powershell
Assert-Ch004Engine
$runningId = docker ps --no-trunc --filter 'name=^/k8s-admin-ch004-worker$' --format '{{.ID}}'
if ($LASTEXITCODE -ne 0 -or !$workerId -or $runningId -ne $workerId) { throw 'Verify the running lab worker' }
$observed = $false
try {
    docker stop $workerId
    if ($LASTEXITCODE -ne 0) { throw 'Check Docker worker state' }
    for ($i = 0; $i -lt 24; $i++) {
        Start-Sleep -Seconds 5
        $node = Invoke-Ch004Kubectl --request-timeout=10s get node $worker -o json | ConvertFrom-Json
        $ready = $node.status.conditions | Where-Object { $_.type -eq 'Ready' }
        if ($ready.status -in @('False','Unknown')) {
            $observed = $true
            break
        }
    }
    Get-Ch004WorkerState
    Invoke-Ch004Kubectl --request-timeout=10s -n ch004 get events --sort-by=.metadata.creationTimestamp
} finally {
    Assert-Ch004Engine
    docker start $workerId
    if ($LASTEXITCODE -ne 0) { throw 'Worker restart failed. Follow C3.' }
}
if (!$observed) { Write-Warning 'No Ready transition observed. Record this drill as inconclusive.' }
```

Compare Lease renewal times and condition reasons. API status can briefly remain Running after the worker stops. Node monitoring and taint tolerations can delay eviction. A short interruption may end without any replacement Pods. Even if replacements are created, the hard hostname selector excludes every other node.

### Step C3 — Verify recovery

If the restart failed, check Docker Desktop and the original Docker context. Inspect `docker ps -a --no-trunc` and verify the saved ID belongs to this lab worker. If it is stopped, retry `docker start $workerId` only after confirming its identity. If the session was lost, verify the lab engine and container manually before restarting by ID.

```powershell
Invoke-Ch004Kubectl wait --for=condition=Ready node/k8s-admin-ch004-worker --timeout=240s
Invoke-Ch004Kubectl -n ch004 rollout status deployment/worker-web --timeout=240s
Invoke-Ch004Kubectl -n ch004 wait --for=condition=Ready pod -l app=worker-web --timeout=180s
Get-Ch004WorkerState
$leaseBefore = Invoke-Ch004Kubectl -n kube-node-lease get lease $worker -o jsonpath='{.spec.renewTime}'
Start-Sleep -Seconds 15
$leaseAfter = Invoke-Ch004Kubectl -n kube-node-lease get lease $worker -o jsonpath='{.spec.renewTime}'
if (!$leaseBefore -or !$leaseAfter -or [datetimeoffset]::Parse($leaseAfter) -le [datetimeoffset]::Parse($leaseBefore)) {
    throw 'No advancing heartbeat observed. Check the renewal interval and repeat C3.'
}
Get-Ch004WorkerState
Invoke-Ch004Kubectl -n ch004 get deployment worker-web
```

Look for a renewed Lease, a Ready worker, two ready Pods and a 2/2 Deployment. The block compares two post-restart Lease timestamps 15 seconds apart. A missed renewal in that window leaves the result inconclusive. If the renewal interval differs, sample over at least two configured intervals. Record recovery separately from the disruption observation. A stale Ready value alone can be misleading after a brief outage. If recovery stalls, inspect node conditions and Pod events before changing anything.

### Step C4 — Compare with a scheduler-friendly placement policy

**Discussion exercise:** In a real multi-worker cluster, replacing the hard `nodeSelector` with a topology-aware preference and sufficient spare capacity can allow relocation. Do not remove node constraints blindly: workload data locality, storage, security, GPU requirements, and compliance may require explicit placement.

## 10. etcd and control-plane troubleshooting runbook

### Symptom: API requests fail or time out

1. Confirm scope: one operator client or all API clients? Check DNS, network, authentication, and control-plane endpoint.
2. Capture timestamp, exact errors, `kubectl cluster-info`, and provider health signals.
3. On self-managed clusters, inspect API server and etcd logs and readiness.
4. Check etcd disk space, fsync latency, leader stability, member reachability, and quorum using **approved read-only** diagnostics.
5. Avoid restart loops and member removal. Escalate quorum loss or data corruption to a tested disaster-recovery procedure.

A rejected admission request can occur while the API server is ready. Check the response for the affected operation and the admission logs before attributing a write failure to an API outage.

### Symptom: Node is NotReady

1. `kubectl describe node <node>`: examine conditions, taints, events, and last heartbeat.
2. Inspect node host reachability, kubelet, runtime, disk, memory, and CNI.
3. Assess affected Pods, volumes and spare capacity. A PodDisruptionBudget constrains voluntary evictions through the eviction API. It cannot prevent a worker failure.
4. If a drain/replacement is necessary, follow change control and workload-specific recovery steps.

### Symptom: Pods remain Pending

1. Inspect the Pod’s node assignment and events. If already assigned, investigate image pulls, sandbox creation and volume mounts. Otherwise inspect `FailedScheduling` reasons.
2. Verify resource requests, nodeSelector, affinity, taints, topology constraints, and PVC bindings.
3. Check actual node allocatable capacity and cluster-autoscaler behavior.
4. Fix the constraint or capacity issue rather than repeatedly deleting Pods.

### Quick reference

| Signal | Possible cause | Evidence |
|---|---|---|
| API readiness failure | etcd connectivity, unfinished startup checks or API server shutdown | Check `/readyz?verbose` with authorized access and inspect API server logs |
| etcd no leader/quorum | member or network failures | Approved endpoint/member status checks |
| High etcd fsync latency | Storage I/O bottleneck | etcd metrics and disk telemetry |
| Worker NotReady | kubelet, runtime, CNI, resource pressure | Node conditions and host diagnostics |
| Pods Pending | Scheduling constraints or capacity | Pod events, scheduler diagnostics |
| Pods Running but unavailable | Network or application readiness | Service endpoints, probes, application SLIs |

## 11. Managed platform operational boundaries

| Concern | kubeadm/self-managed | Amazon EKS | Azure AKS | Google GKE |
|---|---|---|---|---|
| API server/etcd operation | Your team | AWS | Azure | Google |
| Control-plane upgrade | Your team | AWS upgrade workflow and version support policy | Manual upgrades or configured automatic channels | Provider-managed workflow with release channels and upgrade policies |
| Worker lifecycle | Your team | Depends on managed node groups, self-managed nodes, Fargate, etc. | Depends on node pools/mode | Depends on Standard/Autopilot |
| Workload readiness, security, backups | Your team | Shared responsibility | Shared responsibility | Shared responsibility |
| etcd direct access | Possible with strict controls | Typically unavailable | Typically unavailable | Typically unavailable |

Managed control-plane availability does not eliminate node, application, network, IAM, cost, or data-recovery responsibilities. Use provider-native metrics, events, and support escalation for inaccessible control-plane internals.

## 12. Production reliability and security practices

- Design control-plane and etcd quorum across independent failure domains where supported; avoid even-sized etcd membership without a specific reason.
- Use fast, reliable etcd storage; monitor WAL/fsync latency, leader changes, disk capacity, and request failures.
- Encrypt and access-control etcd snapshots. Test restore in isolated environments; maintain version-compatible recovery instructions.
- Maintain multiple workers across availability zones for critical workloads, with capacity headroom and topology spread.
- Use workload probes, disruption budgets, resource requests, and realistic node failure simulations.
- Separate read-only diagnosis from disruptive actions. Do not stop nodes or etcd members in production without approved maintenance or incident procedures.
- Understand that Kubernetes API-state backups are not substitutes for application data backups.

## 13. Acceptance checklist

- [ ] Verified Docker, kind, kubectl and current context.
- [ ] Created a disposable two-node cluster.
- [ ] Inspected API health and control-plane Pods.
- [ ] Inspected worker conditions, kubelet and runtime versions.
- [ ] Inspected etcd logs without modifying cluster state.
- [ ] Deployed two Pods constrained to the worker.
- [ ] Observed Ready=False or Unknown during the stop and recorded Pod state.
- [ ] Confirmed advancing Lease and two HTTP-ready replicas after restart.
- [ ] Documented differences between self-managed and managed control planes.
- [ ] Cleaned up local resources.

## 14. Cleanup and rollback

Verify the Docker context, cluster membership and nodes. Only proceed if both names match the two nodes from A2 and this is the disposable cluster created in this session.

```powershell
Assert-Ch004Engine
kind get nodes --name k8s-admin-ch004
Invoke-Ch004Kubectl get nodes
```

Deletion permanently removes both node containers and all local workloads in this cluster.

```powershell
Assert-Ch004Engine
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch004-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch004 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect remaining kind containers' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch004') { throw 'Verify cluster removal' }
docker ps -a --filter name=k8s-admin-ch004
Get-ChildItem -LiteralPath $labDir.FullName
```

Verify no lab nodes remain. Keep the manifests for comparison. If the private kubeconfig remains, verify the lab path before removing only that file with `Remove-Item -LiteralPath $labConfig`.

## 15. Knowledge check

1. Why can running Pods continue briefly during an API-server outage?
2. Why does a two-member etcd cluster tolerate zero voting-member failures?
3. Which components make scheduling decisions and start containers?
4. What does `Ready` mean for a worker node, and what does it not guarantee?
5. Why did the Deployment in Lab C fail to relocate when the worker stopped?
6. Why is an etcd snapshot not a complete application backup?
7. How does operational ownership differ between kubeadm, EKS, AKS, and GKE?

### Answer guide

1. Existing containers run locally. New scheduling and API-driven reconciliation can stall while existing network rules still forward traffic.
2. Two voters need two votes. Losing one leaves only one vote.
3. The scheduler chooses a node. The kubelet asks its runtime to start containers.
4. Ready reflects node health. It does not prove application readiness or eligibility for every workload.
5. Both replicas require the same hostname. A replacement needs a matching healthy worker even if other nodes have spare capacity.
6. etcd restores API state. A volume claim describes storage but contains none of the application files on that volume.
7. A kubeadm operator owns control-plane maintenance. Managed providers run the control plane, while customers retain workload recovery and configuration responsibilities that vary by service mode.

### Official references

- [Node conditions and heartbeats](https://kubernetes.io/docs/concepts/architecture/nodes/)
- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Pod disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [API health checks](https://kubernetes.io/docs/reference/using-api/health-checks/)
- [Operating etcd for Kubernetes](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [Pod lifecycle and readiness](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [etcd quorum and membership](https://etcd.io/docs/v3.6/faq/)
- [etcd endpoint status](https://etcd.io/docs/v3.6/tasks/operator/how-to-check-cluster-status/)
- [etcd disaster recovery](https://etcd.io/docs/v3.6/op-guide/recovery/)
- [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Docker stop behavior](https://docs.docker.com/reference/cli/docker/container/stop/)
- [EKS upgrades](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [AKS automatic upgrades](https://learn.microsoft.com/en-us/azure/aks/auto-upgrade-cluster)
- [GKE upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades)
- [kind node configuration](https://kind.sigs.k8s.io/docs/user/configuration/)
- [Kubernetes architecture](https://kubernetes.io/docs/concepts/architecture/)
- [Kubernetes certificate paths](https://kubernetes.io/docs/setup/best-practices/certificates/)

## 16. Chapter status

**Draft complete; lab execution has not been independently verified.** Promote to **Lab Validated** after executing the acceptance checklist and to **Complete** after review.

---

[← Previous · 003](003-kubernetes-architecture-and-components.md) · [Chapter index](../README.md) · [Next · Chapter 005 — Kubernetes Objects, YAML and Declarative Management →](005-kubernetes-objects-yaml-and-declarative-management.md)
