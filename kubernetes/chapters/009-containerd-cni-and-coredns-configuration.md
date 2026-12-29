# Chapter 009 — Containerd, CNI and CoreDNS Configuration

**Track:** Kubernetes Administration · **Part:** 02 — Cluster Installation and Setup · **Level:** Intermediate–Advanced · **Status:** Draft — lab execution pending

## 1. Learning objectives

After completing this chapter, you will be able to:

1. Explain how kubelet, the Container Runtime Interface (CRI), containerd, the Container Network Interface (CNI), and CoreDNS work together.
2. Inspect containerd runtime configuration, cgroup drivers, CRI sockets, images, and Pod sandboxes.
3. Describe Pod CIDRs, Service CIDRs, node routing, CNI plugins, and Kubernetes DNS resolution.
4. Diagnose `ContainerCreating`, `FailedCreatePodSandBox`, `ImagePullBackOff`, and DNS failures.
5. Perform read-only runtime and networking checks in a disposable kind cluster.
6. Simulate and recover from a DNS configuration error without changing cluster-wide CoreDNS settings.
7. Apply production change-control and rollback practices to runtime, CNI, and DNS configuration.

## 2. Architecture: from Pod specification to networked container

A learner reports that `web` resolves but the page times out. Before restarting CoreDNS, separate the steps that create a Pod from those that carry a request.

| Stage | Component and action | Evidence |
|---|---|---|
| Placement | The scheduler records a node assignment through the API. | Node name and PodScheduled condition |
| Sandbox | The kubelet calls CRI. For a regular Linux Pod, containerd prepares a sandbox and invokes CNI plugins. | Sandbox inventory, Pod IP and creation events |
| Startup | The runtime obtains the workload image and starts processes through an OCI runtime. | Container status and logs |
| Discovery | The client resolver queries DNS for the Service name. | Returned address compared with the Service IP |
| Forwarding | Service rules direct traffic to eligible backends. | EndpointSlice conditions and HTTP to the numeric ClusterIP |
| Application | The backend process receives the request and replies. | HTTP status and body from the Pod IP |

The last three rows describe a client request. DNS and Service forwarding are independent of the sandbox setup sequence. The labs test them separately.

## 3. Containerd and CRI fundamentals

### 3.1 Responsibilities

| Component | Responsibility | Typical diagnostic tool |
|---|---|---|
| kubelet | Reconcile assigned Pods and report node/container status | `kubectl describe node`, kubelet logs |
| CRI | Standard runtime API for Kubernetes | `crictl` |
| containerd | Image lifecycle, sandboxes, containers, snapshots | `crictl`, `ctr` |
| runc | Low-level OCI container execution | Runtime logs, containerd diagnostics |
| CNI | Attach Pod networking and configure routes/interfaces | CNI agent logs, node network tools |
| CoreDNS | Cluster DNS service discovery and forwarding | `kubectl logs`, DNS query tools |

### 3.2 CRI sockets and cgroup drivers

A common containerd socket is `unix:///run/containerd/containerd.sock`. Paths can differ by distribution. On systemd-based Linux nodes, the recommended configuration is for kubelet and containerd's OCI runtime to use compatible systemd cgroup handling.

Containerd **1.x and 2.x configuration schemas differ**. Do not copy a `SystemdCgroup` TOML snippet from one major version to another without checking the generated configuration and vendor guidance.

### 3.3 Containerd namespaces are not Kubernetes namespaces

Kubernetes CRI workloads commonly appear in containerd's `k8s.io` namespace. This is an internal containerd namespace, unrelated to the Kubernetes `metadata.namespace` field. `ctr -n k8s.io` is a low-level debugging command and not a substitute for the CRI API.

## 4. CNI and Pod networking fundamentals

Containers in an ordinary Pod share a network namespace and Pod IPs. A host-networked Pod uses the node network namespace. CNI defines how plugins configure networking. Some implementations also enforce NetworkPolicy or implement Service forwarding. Creating a NetworkPolicy alone cannot establish enforcement.

### 4.1 Address spaces

- **Node subnet:** host VM or cloud VPC/VNet addresses.
- **Pod CIDR:** address range allocated to Pods; implementation and assignment vary.
- **Service CIDR:** virtual Service IP range.
- **DNS Service IP:** the ClusterIP assigned to the cluster DNS Service.

The DNS Service IP belongs to the Service range. Some cloud designs intentionally use VPC addresses for Pods. In this kind lab, use distinct node, Pod and Service ranges that avoid route conflicts. A CNI's routing or encapsulation strategy determines how Pod traffic crosses nodes.

### 4.2 Networking implementations and provider options

| CNI | Common design characteristics | Operational focus |
|---|---|---|
| Flannel | Simple Pod networking, often VXLAN | Pod CIDR, encapsulation, host firewall |
| Calico | Routing and network policy capabilities | BGP/VXLAN/IPIP modes, policy |
| Cilium | eBPF-based networking and observability | Kernel support, agent health, policy |
| AWS VPC CNI | AWS VPC-integrated Pod addressing | IP capacity, ENIs, IAM, subnet sizing |
| Azure CNI options | Azure-integrated Pod networking | VNet/subnet design, dataplane mode |
| GKE networking | Provider-managed GKE networking | VPC-native ranges, policies, dataplane |

Do not assume every implementation uses an overlay or requires kube-proxy. Consult the exact version and installation mode.

## 5. CoreDNS and service discovery

CoreDNS commonly runs as a Deployment in `kube-system` and is reached through the `kube-dns` Service (the historical Service name is not the name of the implementation).

In namespace `ch009`, the resolver can expand `web` using the search list in `/etc/resolv.conf`. With the standard kind domain, the absolute name is `web.ch009.svc.cluster.local.`. The final dot prevents further search suffixes. From another namespace, use `web.ch009` with a suitable search list or the absolute name.

### DNS request flow

1. The kubelet supplies resolver settings according to the Pod’s DNS policy. The nameserver in this lab normally matches the `kube-dns` ClusterIP. NodeLocal DNSCache can introduce a local address instead.
2. The CoreDNS `kubernetes` plugin watches API objects. An ordinary IPv4 ClusterIP Service typically resolves to its virtual IP. A headless Service instead publishes eligible endpoint addresses.
3. A typical Corefile forwards queries outside the configured zones to upstream resolvers. Internal lookups can work even when upstream resolution fails.

A normal Service record can exist with no ready backends. Some DNS configurations suppress empty Services, so inspect the actual Corefile and EndpointSlices before diagnosing a failure.

### DNS policies

- `ClusterFirst`: usual default for Pods.
- `Default`: inherit node resolver configuration.
- `None`: use explicitly supplied `dnsConfig`.
- `ClusterFirstWithHostNet`: often needed for Pods using host networking.

An incorrect `dnsPolicy` or `dnsConfig` can break application DNS even when CoreDNS is healthy.

## 6. Prerequisites and safety

Use **Windows PowerShell**, Docker Desktop, `kind`, and `kubectl`. This chapter uses a disposable **two-node kind cluster** to inspect containerd, CNI, and CoreDNS without modifying a production node.

Use Linux containers and the Docker provider for kind. Confirm Docker targets your local engine. Run one block at a time in one session and stop on unexpected errors. The lab uses the default IPv4 kind network. Unlike Chapter 008, it requires no kubeadm VM or Flannel installation.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

**Guardrails:** Never restart production containerd, modify a CNI DaemonSet, or edit the CoreDNS ConfigMap solely to follow this tutorial. Such actions can disrupt workloads across a node or cluster. All failure simulation is scoped to a disposable namespace and Pod.

Create a private working folder outside Git. The helper pins all API calls to a dedicated kubeconfig and context. Keep the file private.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch009') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch009 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
function Invoke-Ch009Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab file' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch009 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
function Assert-Ch009Engine {
    if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Docker environment changed' }
    $current = docker context show
    if ($LASTEXITCODE -ne 0 -or !$labEngine -or $current -ne $labEngine) { throw 'Docker context changed' }
}
```

## 7. Lab A — Create and inspect a two-node kind cluster

### Step A1 — Define the topology

```powershell
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\kind-ch009.yaml

Assert-Ch009Engine
kind create cluster --name k8s-admin-ch009 --config .\kind-ch009.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch009-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch009Kubectl wait --for=condition=Ready node/k8s-admin-ch009-control-plane node/k8s-admin-ch009-worker --timeout=180s
Invoke-Ch009Kubectl get nodes -o wide
```

**Expected:** context `kind-k8s-admin-ch009`, with control-plane and worker nodes reporting Ready.

**Safety gate:** Stop if the current context does not match `kind-k8s-admin-ch009`.

### Step A2 — Inspect system components

```powershell
Invoke-Ch009Kubectl -n kube-system get pods -o wide
Invoke-Ch009Kubectl -n kube-system get daemonsets
Invoke-Ch009Kubectl -n kube-system rollout status deployment/coredns --timeout=180s
Invoke-Ch009Kubectl -n kube-system get service kube-dns
Invoke-Ch009Kubectl get nodes -o custom-columns='NAME:.metadata.name,RUNTIME:.status.nodeInfo.containerRuntimeVersion,KUBELET:.status.nodeInfo.kubeletVersion'
```

**Expected:** CoreDNS Deployment and kube-dns Service exist, and nodes show a CRI runtime. In typical kind clusters, kindnet and kube-proxy run as DaemonSets, but names and implementations vary by version/configuration.

## 8. Lab B — Inspect containerd and CRI

kind nodes are Docker containers with their own containerd runtime.

### Step B1 — Read-only runtime inspection

```powershell
Assert-Ch009Engine
docker exec k8s-admin-ch009-worker containerd --version
docker exec k8s-admin-ch009-worker sh -c 'ls -l /run/containerd/containerd.sock'
docker exec k8s-admin-ch009-worker containerd config dump | Select-String 'SystemdCgroup|disabled_plugins'
docker exec k8s-admin-ch009-worker grep cgroupDriver /var/lib/kubelet/config.yaml
docker exec k8s-admin-ch009-worker crictl --runtime-endpoint unix:///run/containerd/containerd.sock info
```

**Expected:** inspect `RuntimeReady` and `NetworkReady` in the CRI response. Both should be true on this initialized worker. When the kubelet detects the driver via the CRI `RuntimeConfig` RPC, the runtime supplies the effective choice. Compare the runc options with the kubelet startup logs and check the versions in use. Older runtimes such as containerd 1.x lack this RPC. Check whether your kubelet still supports fallback before relying on the configured value. A configuration dump shows settings read from disk. A running process might use a different configuration path or a runtime-detected driver. Missing grep output is inconclusive. Some kind node images may store runtime configuration in a different location; inspect the installed version before interpreting a missing config file.

### Step B2 — Compare CRI and containerd views

```powershell
Assert-Ch009Engine
docker exec k8s-admin-ch009-worker crictl --runtime-endpoint unix:///run/containerd/containerd.sock --image-endpoint unix:///run/containerd/containerd.sock images
docker exec k8s-admin-ch009-worker crictl --runtime-endpoint unix:///run/containerd/containerd.sock pods
docker exec k8s-admin-ch009-worker ctr -n k8s.io images ls
```

**Expected:** image and Pod sandbox inventories. `crictl` output is CRI-oriented; `ctr` shows lower-level containerd objects.

**Production note:** Use `ctr` for diagnostics only unless you understand its runtime namespace and object lifecycle. Avoid deleting images or containers directly under kubelet management.

## 9. Lab C — Deploy workloads and inspect Pod IP routing

### Step C1 — Create a namespace and application

```powershell
Invoke-Ch009Kubectl create namespace ch009
Invoke-Ch009Kubectl -n ch009 create deployment web --image=nginx:stable --replicas=2
Invoke-Ch009Kubectl -n ch009 rollout status deployment/web --timeout=180s
Invoke-Ch009Kubectl -n ch009 expose deployment web --port=80 --target-port=80 --type=ClusterIP
Invoke-Ch009Kubectl -n ch009 get pods -o wide
Invoke-Ch009Kubectl -n ch009 get service web -o wide
Invoke-Ch009Kubectl -n ch009 get endpointslices -l kubernetes.io/service-name=web
```

**Expected:** two Ready NGINX Pods, Pod IPs, a ClusterIP Service, and an EndpointSlice for the Service.

### Step C2 — Inspect Pod CIDRs and node networking

```powershell
Invoke-Ch009Kubectl get nodes -o 'custom-columns=NAME:.metadata.name,PODCIDR:.spec.podCIDR'
Assert-Ch009Engine
docker exec k8s-admin-ch009-worker sh -c 'ip -brief address'
docker exec k8s-admin-ch009-worker sh -c 'ip route'
```

Compare each web Pod’s IP with its node’s Pod CIDR and inspect the worker routes. If both backends and the client run on the same worker, HTTP success cannot establish cross-node reachability.

### Step C3 — Inspect Service endpoints

```powershell
Invoke-Ch009Kubectl -n ch009 describe service web
Invoke-Ch009Kubectl -n ch009 get endpointslices -l kubernetes.io/service-name=web -o yaml
```

Match the two addresses with `get pods -o wide`. Check `conditions.ready: true` and port 80. This generated Deployment has no HTTP readiness probe, so test the application separately.

## 10. Lab D — Validate CoreDNS and cluster DNS

### Step D1 — Inspect DNS Service and CoreDNS configuration

```powershell
Invoke-Ch009Kubectl -n kube-system get service kube-dns -o wide
Invoke-Ch009Kubectl -n kube-system get configmap coredns -o yaml
Invoke-Ch009Kubectl -n kube-system get endpointslices -l kubernetes.io/service-name=kube-dns
Invoke-Ch009Kubectl -n kube-system logs -l k8s-app=kube-dns --tail=50 --prefix=true
```

**Expected:** kube-dns has a ClusterIP and CoreDNS configuration contains a Kubernetes plugin and forwarding configuration. Find the cluster domain in the `kubernetes` stanza and inspect `forward`. Query logging may be disabled, so an empty log tail cannot rule out requests. Leave the ConfigMap unchanged.

### Step D2 — Create a DNS client Pod

Use a versioned BusyBox image with `nslookup`:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: dns-client
  namespace: ch009
spec:
  containers:
    - name: toolbox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          memory: 64Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\dns-client.yaml

Invoke-Ch009Kubectl apply -f .\dns-client.yaml
Invoke-Ch009Kubectl -n ch009 wait --for=condition=Ready pod/dns-client --timeout=180s
```

**Expected:** Pod becomes Ready.

### Step D3 — Inspect resolver and query service records

```powershell
$webIP = Invoke-Ch009Kubectl -n ch009 get service web -o jsonpath='{.spec.clusterIP}'
$webName = 'web.ch009.svc.cluster.local.'
Invoke-Ch009Kubectl -n ch009 exec dns-client '--' cat /etc/resolv.conf
Invoke-Ch009Kubectl -n ch009 exec dns-client '--' nslookup kubernetes.default.svc.cluster.local.
Invoke-Ch009Kubectl -n ch009 exec dns-client '--' nslookup $webName
$webIP
if (!$webIP -or ([ipaddress]$webIP).AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) { throw 'Expected an IPv4 ClusterIP for web' }
```

Compare the **answer** for web with `$webIP`. The server line identifies the resolver. Use the absolute query for the DNS check and the request to `http://web/` in Step D4 for short-name resolution. In the Linux lab, BusyBox 1.36.1 returned the correct address for `nslookup web` but also tried other suffixes, printed NXDOMAIN and exited with status 1. That exit would stop the PowerShell helper. If the absolute query works but the short-name request fails, inspect the search domains and client resolver behavior. These examples assume the default kind domain.

### Step D4 — Test each HTTP path

```powershell
$backends = (Invoke-Ch009Kubectl -n ch009 get pods -l app=web -o json | ConvertFrom-Json).items
$healthy = @($backends | Where-Object {
    !$_.metadata.deletionTimestamp -and $_.status.podIP -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($backends.Count -ne 2 -or $healthy.Count -ne 2 -or !$webIP -or
    $backends[0].status.podIP -eq $backends[1].status.podIP) { throw 'Check for two distinct Ready backends' }
foreach ($backend in $backends) {
    $address = $backend.status.podIP
    if (!$address) { throw 'Missing Pod IP' }
    Invoke-Ch009Kubectl -n ch009 exec dns-client '--' wget -T 8 -S -O - "http://$address/"
}
Invoke-Ch009Kubectl -n ch009 exec dns-client '--' wget -T 8 -S -O - "http://$webIP/"
Invoke-Ch009Kubectl -n ch009 exec dns-client '--' wget -T 8 -S -O - 'http://web/'
```

Expect HTTP 200 and NGINX content on each path. If a request fails, record the address and error. Run the remaining read-only checks individually to narrow the cause.

| Observation | Next investigation |
|---|---|
| One Pod IP fails | Compare that Pod’s logs, listener, node and policy with its peer. |
| Both Pod IPs work but ClusterIP fails | Check the target port, ready EndpointSlices, policy and Service forwarding rules. |
| ClusterIP works but the short name fails | Compare the DNS answer and search suffixes with the known working address. |

These are diagnostic clues. A successful request to one Service IP does not test every backend.

## 11. Lab E — Simulate DNS misconfiguration safely

This exercise creates **one misconfigured Pod**; it does not change cluster-wide DNS.

### Step E1 — Point one client at an unused loopback resolver

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: bad-dns-client
  namespace: ch009
spec:
  dnsPolicy: "None"
  dnsConfig:
    nameservers:
      - 127.0.0.1
    searches:
      - ch009.svc.cluster.local
  containers:
    - name: toolbox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\bad-dns-client.yaml

Invoke-Ch009Kubectl apply -f .\bad-dns-client.yaml
Invoke-Ch009Kubectl -n ch009 wait --for=condition=Ready pod/bad-dns-client --timeout=180s
Invoke-Ch009Kubectl -n ch009 exec bad-dns-client '--' cat /etc/resolv.conf
Invoke-Ch009Kubectl -n ch009 exec bad-dns-client '--' wget -T 8 -S -O - "http://$webIP/"
```

Expect the numeric request to work even with a broken resolver. Run the remaining tests within the one-hour sleep interval. After that, a restart can interrupt an exec session. The sleeping container has no readiness probe, so it can report Ready without resolving names. Now run the deliberately failing lookup. The direct command preserves its exit code for inspection.

```powershell
& kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch009 -n ch009 exec bad-dns-client -- nslookup $webName
$lookupExit = $LASTEXITCODE
if ($lookupExit -eq 0) { throw 'Unexpected DNS success. Inspect the resolver before continuing.' }
```

Look for a resolver timeout or refusal. Loopback belongs to this ordinary Pod. The supplied container does not run a resolver there. DNS interception or an injected sidecar can change this result. An API error, missing binary or failed exec session is inconclusive. Compare the same query in the healthy client before blaming cluster DNS.

### Step E2 — Recreate the affected client with working DNS

Preserve the broken manifest as evidence. Generate a second file with the same Pod name and container specification. Remove the custom resolver and use `ClusterFirst`. Changing these settings requires replacing the standalone Pod.

```powershell
Invoke-Ch009Kubectl -n ch009 exec dns-client '--' nslookup $webName
$oldUid = Invoke-Ch009Kubectl -n ch009 get pod bad-dns-client -o jsonpath='{.metadata.uid}'
$fixed = Invoke-Ch009Kubectl create --dry-run=client -f .\bad-dns-client.yaml -o json | ConvertFrom-Json
$fixed.spec.PSObject.Properties.Remove('dnsConfig')
$fixed.spec.dnsPolicy = 'ClusterFirst'
$fixed | ConvertTo-Json -Depth 30 | Set-Content -Encoding ascii -ErrorAction Stop .\fixed-client.json
Get-Content .\fixed-client.json
```

Verify the target is `ch009/bad-dns-client`, the policy is ClusterFirst and no loopback override remains. Delete only that disposable client.

```powershell
if (!$oldUid) { throw 'Missing original Pod UID' }
$currentUid = Invoke-Ch009Kubectl -n ch009 get pod bad-dns-client -o jsonpath='{.metadata.uid}'
if ($currentUid -cne $oldUid) { throw 'The failed client changed. Repeat diagnosis.' }
Invoke-Ch009Kubectl -n ch009 delete pod bad-dns-client --timeout=90s
Invoke-Ch009Kubectl -n ch009 create -f .\fixed-client.json
Invoke-Ch009Kubectl -n ch009 wait --for=condition=Ready pod/bad-dns-client --timeout=180s
$newUid = Invoke-Ch009Kubectl -n ch009 get pod bad-dns-client -o jsonpath='{.metadata.uid}'
if (!$oldUid -or !$newUid -or $oldUid -eq $newUid) { throw 'Verify Pod replacement' }
Invoke-Ch009Kubectl -n ch009 exec bad-dns-client '--' cat /etc/resolv.conf
Invoke-Ch009Kubectl -n ch009 exec bad-dns-client '--' nslookup $webName
Invoke-Ch009Kubectl -n ch009 exec bad-dns-client '--' wget -T 8 -S -O - 'http://web/'
```

The replacement retains the old name for comparison. Confirm a new UID, the cluster resolver, the expected Service IP and HTTP 200. CoreDNS stayed unchanged throughout.

## 12. Troubleshooting runbook

| Symptom | First evidence | Investigate |
|---|---|---|
| `ContainerCreating` | `kubectl describe pod` events | CRI, CNI, volumes, sandbox creation |
| `FailedCreatePodSandBox` | Pod events, kubelet logs | Runtime socket, CNI binary/config, IP allocation |
| `ImagePullBackOff` | Pod events, runtime image inventory | Registry connectivity, credentials, DNS |
| `NetworkPluginNotReady` | Node conditions, kubelet logs | CNI DaemonSet/config and host networking |
| Pod-to-Pod traffic fails | Pod IPs, routes, policies | CNI health, firewall, encapsulation |
| Service resolves but cannot connect | EndpointSlices, Service selectors | Readiness, ports, dataplane/network policy |
| DNS lookup times out | Pod `/etc/resolv.conf`, CoreDNS logs | DNS policy, kube-dns Service, network reachability |
| External DNS fails but internal works | CoreDNS forwarding config and upstream reachability | Node DNS, upstream resolvers, egress rules |
| Runtime errors after config change | containerd/kubelet logs | CRI plugin, cgroups, version compatibility |

### Useful diagnostics

```powershell
Invoke-Ch009Kubectl get nodes
Invoke-Ch009Kubectl get pods -A -o wide
Invoke-Ch009Kubectl get events -A --sort-by=.metadata.creationTimestamp
Invoke-Ch009Kubectl -n kube-system logs deployment/coredns --tail=100
Invoke-Ch009Kubectl -n ch009 describe pod dns-client
```

For a real Linux node, use `journalctl -u kubelet`, `systemctl status containerd`, `crictl info`, and approved CNI diagnostics. Do not restart runtime or networking components without understanding disruption scope.

## 13. Production configuration and change management

### Containerd

- Use supported containerd and Kubernetes versions; verify CRI compatibility and cgroup driver settings.
- Maintain approved registry mirrors, image-pull credentials, and disk/image garbage-collection policies.
- Alert on containerd failures, image-pull latency, ephemeral disk pressure, and Pod sandbox errors.
- Drain or replace nodes in a controlled manner before disruptive runtime upgrades, respecting PodDisruptionBudgets and storage constraints.

### CNI

- Maintain a documented Pod CIDR/Service CIDR/VPC/VNet plan.
- Validate CNI version, kernel support, IP address capacity, policy enforcement, and cross-node connectivity.
- Review CNI upgrades and configuration changes in staging before production.
- Monitor IP exhaustion, routing errors, packet drops, policy denials, and CNI agent readiness.

### CoreDNS

- Monitor query latency, error rates, upstream health, DNS Pod readiness, and Service availability.
- Size DNS replicas and resources to workload query rates and failure domains.
- Avoid direct unreviewed CoreDNS ConfigMap changes; use source control and a rollback plan.
- Distinguish DNS resolution, Service dataplane, and application readiness before remediation.

### Rollback decision

Before a runtime or networking change, record the approved configuration, component versions and baseline results for the four HTTP requests in D4. If new sandbox errors appear, DNS latency rises or a previously working path fails, pause the rollout. Compare an affected node with an unchanged one. Follow the component’s tested rollback procedure and rerun the same checks. A CNI downgrade may require migration steps, so verify version compatibility before restoring an older manifest.

### Incident evidence checklist

Record cluster/context, namespace, timestamps, Pod UID, node, runtime version, CNI implementation/version, Pod IP, DNS Service IP, relevant events, CoreDNS logs, and a reproducible query. Redact credentials and sensitive data.

## 14. Cleanup

Use the same PowerShell session. Confirm both lab nodes and inspect the namespace before deleting the cluster. Deletion removes all workloads and local data in this cluster.

```powershell
Assert-Ch009Engine
kind get nodes --name k8s-admin-ch009
Invoke-Ch009Kubectl get nodes
Invoke-Ch009Kubectl -n ch009 get pods -o wide
```

Only proceed if the original two nodes and lab resources match your record.

```powershell
Assert-Ch009Engine
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch009-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch009 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch009') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the manifests for comparison. If the private kubeconfig remains, verify its path under the lab folder before removing just that file with `Remove-Item -LiteralPath $labConfig`.

## 15. Acceptance checklist

- [ ] Verified Docker, kind, kubectl and the exact lab context.
- [ ] Created two-node disposable cluster.
- [ ] Inspected containerd version, CRI socket, images, and sandboxes.
- [ ] Inspected CNI and kube-proxy components where present.
- [ ] Deployed NGINX and verified Pod IPs and EndpointSlices.
- [ ] Inspected CoreDNS configuration and kube-dns Service.
- [ ] Resolved Kubernetes and application Service DNS names.
- [ ] Tested both backend IPs, the ClusterIP and the Service name separately.
- [ ] Reproduced a Pod-scoped DNS failure.
- [ ] Verified a new client UID, DNS resolution and HTTP after recovery without changing CoreDNS.
- [ ] Cleaned up all disposable resources.

## 16. Knowledge check

1. How does kubelet communicate with containerd?
2. Why is containerd's `k8s.io` namespace different from a Kubernetes namespace?
3. What is the difference between Pod CIDR and Service CIDR?
4. Which components provide Pod networking, Service forwarding, and DNS resolution?
5. Why can a DNS lookup succeed while HTTP access still fails?
6. What does `dnsPolicy: None` change?
7. How would you distinguish a CNI problem from a container runtime problem?
8. Why can restarting containerd or changing CoreDNS be disruptive in production?

### Answer guide

1. The kubelet sends CRI requests to the runtime endpoint, commonly a local Unix socket.
2. The containerd namespace groups runtime objects. A Kubernetes namespace scopes API resources. Multiple Kubernetes namespaces can share one containerd namespace.
3. Pod ranges supply workload addresses. The Service range supplies virtual addresses, including the DNS Service IP.
4. The runtime invokes CNI plugins for Pod networking. kube-proxy or a replacement implements Service forwarding. CoreDNS provides DNS records.
5. A virtual address can resolve even if no backend is ready, a target port is wrong or traffic is blocked.
6. None starts with an empty DNS configuration and uses the supplied dnsConfig. In Lab E the only resolver pointed back to the client itself.
7. Check the CRI endpoint first. If it responds, inspect runtime and network conditions, sandbox creation events and CNI logs. A sandbox failure alone cannot identify the failing component.
8. A runtime change can affect all Pods on a node. A DNS change can affect every client that depends on the cluster resolver. Validate each change on a small scope and prepare a recovery plan.

### Official references

- [Container runtimes and cgroups](https://kubernetes.io/docs/setup/production-environment/container-runtimes/)
- [CRI diagnostics](https://kubernetes.io/docs/tasks/debug/debug-cluster/crictl/)
- [Kubernetes network model](https://kubernetes.io/docs/concepts/services-networking/)
- [Pod DNS policies and Service names](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [DNS troubleshooting](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Service forwarding](https://kubernetes.io/docs/concepts/services-networking/service/)
- [NodeLocal DNSCache](https://kubernetes.io/docs/tasks/administer-cluster/nodelocaldns/)
- [NetworkPolicy enforcement](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Pod sandbox lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [kind networking and topology](https://kind.sigs.k8s.io/docs/user/configuration/)
- [CoreDNS Kubernetes plugin](https://coredns.io/plugins/kubernetes/)
- [CoreDNS forwarding](https://coredns.io/plugins/forward/)

## 17. Chapter status and next chapter

**Draft written; lab execution has not been independently verified.** Mark **Lab Validated** after successful acceptance checks and **Complete** after review.

---

[← Previous · 008](008-kubeadm-cluster-installation.md) · [Chapter index](../README.md) · [Next · Chapter 010 — Cluster Installation and Verification Project →](010-cluster-installation-and-verification-project.md)
