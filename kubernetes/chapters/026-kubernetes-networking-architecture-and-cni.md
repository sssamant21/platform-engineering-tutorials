# Chapter 026 — Kubernetes Networking Architecture and CNI

**Track:** Kubernetes Administration · **Part 06 — Kubernetes Networking**  
**Status:** Draft — first content review complete, runtime acceptance pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 001–025; PowerShell 7.3+ on Windows, Docker Desktop, kind, kubectl

## 1. Production scenario and learning objectives

Your application team reports that two Pods on different Kubernetes nodes cannot communicate reliably. A Service sometimes appears healthy, but requests time out after a node replacement. The network team asks whether the fault is in the CNI plugin, Pod routing, DNS, a NetworkPolicy, or the application itself.

Kubernetes networking is easiest to troubleshoot by separating the **data path** from the **control and configuration path**.

By the end of this chapter, you will:

1. Explain Kubernetes Pod, Service, node, and external traffic models.
2. Trace packet flow for same-node and cross-node Pod-to-Pod communication.
3. Describe CNI's role in Pod network setup, IP address management, and cleanup.
4. Distinguish container network namespaces, veth pairs, bridges, routing, encapsulation, and eBPF datapaths.
5. Explain kube-proxy versus CNI responsibilities and common exceptions.
6. Inspect Pod CIDRs, CNI configuration, node routes, and connectivity.
7. Understand NetworkPolicy enforcement dependencies and common failure modes.
8. Complete seven controlled networking labs and document troubleshooting evidence.

## 2. Kubernetes networking contracts

The conventional Kubernetes networking model aims to provide:

- Each ordinary Pod with a unique address per configured IP family. Containers in one Pod share its addresses and ports.
- Direct Pod-to-Pod communication across nodes without NAT in the ordinary Pod network, subject to traffic policy.
- Node-to-Pod and Pod-to-node reachability as supported by the cluster network implementation.
- Stable Service virtual addresses and names that decouple clients from changing Pod IPs.

**Important qualification:** The implementation is not uniform. Overlay, routed, VPC-native, eBPF, service-mesh and Windows networking implementations differ. NAT may exist at network boundaries, for outbound traffic, or in specific datapaths. The practical contract should be verified against your CNI and cloud provider.

### Four traffic paths

| Destination | Typical path | What a successful HTTP probe establishes |
|---|---|---|
| Same-node Pod IP | Source namespace through local forwarding to the peer namespace | The local path and listener worked for that request |
| Cross-node Pod IP | Local datapath, underlay or tunnel, remote datapath | The sampled route and return path worked |
| Service name | DNS lookup followed by ClusterIP forwarding to a backend | One selected backend answered |
| External host | Egress routing, policy, firewall and optional source NAT | The tested destination was reachable from that source |

Pod-to-Pod traffic can work while Service traffic fails, or vice versa. Diagnose them separately.

## 3. Networking architecture and responsibility boundaries

| Component | Responsibility | What it usually does not own |
|---|---|---|
| CNI plugin | Configure Pod interfaces, IP allocation and connectivity | Kubernetes API admission and application DNS records |
| Container runtime + kubelet | Create sandbox and invoke network setup via runtime integration | Choose Service backends |
| CoreDNS | Resolve Kubernetes Service and Pod-related DNS names | Forward packets to backend Pods |
| EndpointSlice controller | Reconcile endpoints for Services with selectors | Configure the CNI for every Pod directly |
| kube-proxy | Implement Service routing in clusters using kube-proxy | Pod IP allocation |
| eBPF Service datapath | May replace kube-proxy's Service forwarding | Automatically replace every CNI or DNS function |
| NetworkPolicy controller/datapath | Enforce supported ingress/egress policy | Guarantee enforcement when CNI lacks policy support |
| Cloud network | Underlay, VPC/VNet, security groups, routes and load balancers | Application readiness |

**Do not assume kube-proxy is installed.** Some managed and self-managed distributions implement Services with an alternative datapath. Identify the actual network stack before troubleshooting iptables or IPVS.

## 4. Pod network namespaces, veth and routing

On Linux, a Pod normally has a network namespace shared by its containers. Containers in that Pod communicate over `localhost` and share the Pod IP, while distinct Pods have distinct network namespaces.

A common CNI implementation creates a **virtual Ethernet (veth) pair**:

One end, often named `eth0`, sits inside the Pod network namespace. Its peer sits in the node network namespace. A packet transmitted on one end arrives on the other, where the configured bridge, routes or kernel programs determine its next hop.

This is a useful mental model, **not a universal topology**. Some CNIs use different device types or datapath architectures. A `hostNetwork: true` Pod uses the host network namespace and does not behave like an ordinary isolated Pod.

### Node and Pod IP concepts

- **Node IP:** Address used for node-to-node and control-plane connectivity.
- **Pod IP:** Address assigned to an individual Pod, usually from a node Pod CIDR or another IPAM pool.
- **Service ClusterIP:** Virtual address representing a Service, not generally bound to a normal Pod interface.
- **External IP / LoadBalancer IP:** Address exposed outside the cluster by an implementation-specific network path.

`spec.podCIDR` may be populated by cluster networking configuration, but **not every CNI allocates from or depends on this field**. Inspect CNI-specific IPAM data before concluding that a missing Pod CIDR is an error.

## 5. What CNI actually does

CNI is a specification and plugin ecosystem used by container runtimes to set up and tear down container networking.

A typical flow:

1. Kubelet requests creation of a Pod sandbox from the container runtime.
2. The runtime prepares the sandbox/network namespace.
3. The runtime invokes the configured CNI plugins with `ADD` for the network attachment.
4. IPAM assigns an IP or delegates allocation to a provider-specific mechanism.
5. The plugin configures interfaces, addresses, routes and optional datapath state.
6. The runtime reports the sandbox network result and Pod IP to kubelet.
7. On teardown, the runtime invokes `DEL` to release attachment state and allocated addresses.

A failure can surface as `ContainerCreating` or `FailedCreatePodSandBox`, with events referring to CNI setup, IPAM exhaustion, missing plugin binaries, or network agent health.

The CNI calls configure networking. Application packets subsequently traverse the configured datapath. A new sandbox can fail because an address pool is exhausted while established Pods continue exchanging traffic.

### Configuration and installation paths

On Linux nodes, common paths include:

```text
/etc/cni/net.d/           CNI configuration
/opt/cni/bin/             CNI plugin executables
/var/lib/cni/             Some CNI/IPAM state
/run/netns/               Network namespace handles in some setups
```

Paths are distribution-dependent. Managed services may package CNI components differently. Inspect the actual runtime configuration rather than assuming these paths always exist.

## 6. CNI implementation models

| Model | General behavior | Operational tradeoffs |
|---|---|---|
| Overlay (VXLAN, Geneve, etc.) | Encapsulates Pod traffic over node underlay | Additional headers/MTU overhead; simpler underlay requirements |
| Routed/BGP | Advertises Pod reachability via routes | Routing integration and policy complexity |
| VPC/VNet-native | Uses cloud-network-addressing primitives | Cloud IP quotas, subnet capacity and ENI/NIC limits |
| eBPF datapath | Programs kernel hooks/maps for forwarding and policy | Kernel compatibility and specialized observability |
| Hybrid | Combines multiple approaches | Requires component-specific packet-path knowledge |

Representative implementations include **Calico**, **Cilium**, **Flannel**, **AWS VPC CNI**, and **Azure CNI**. These are not interchangeable merely by changing a DaemonSet; migration can affect Pod addressing, NetworkPolicy, Services, routing and downtime.

### Platform differences

- **Amazon EKS:** Often uses Amazon VPC CNI for Pod networking; check both the node Pod limit and available subnet addresses. IP allocation can fail during sandbox setup after scheduling.
- **Azure AKS:** Network behavior varies by Azure CNI mode and network datapath; overlay and VNet-native models have different IP and routing considerations.
- **Google GKE:** VPC-native alias IPs and Dataplane V2 change the relevant control and packet paths.
- **Self-managed kind/kubeadm:** Inspect the actual CNI and kube-proxy configuration installed in that cluster.

Use vendor-specific runbooks for managed environments; never apply kind-specific remediation directly to EKS, AKS or GKE.

## 7. Same-node versus cross-node packet flow

### Same-node Pod-to-Pod

1. Source application resolves or already knows destination Pod IP.
2. Source kernel selects route and emits packet from Pod interface.
3. Node datapath forwards toward the destination Pod interface.
4. Destination Pod receives traffic if its process is listening and policy permits it.

### Cross-node Pod-to-Pod

1. Source Pod sends to destination Pod IP.
2. Node datapath determines destination node or next hop.
3. Depending on CNI, traffic is encapsulated, routed, or sent using cloud-native addressability.
4. Underlay network carries traffic between nodes.
5. Destination node decapsulates/routes as necessary and delivers to the Pod.

**Common cross-node failure domains:** node firewall, security groups/NSGs, missing routes, tunnel port blocking, MTU mismatch, IPAM allocation problems, stale datapath state, and policy enforcement.

## 8. Service networking versus Pod networking

For a Service with a selector, the EndpointSlice controller tracks matching Pods in the same namespace and publishes endpoint addresses, ports and conditions. A selectorless Service can use separately managed EndpointSlices. A ClusterIP is usually implemented by kube-proxy or a replacement Service datapath.

For a normal ClusterIP Service, DNS returns the virtual IP. The Service datapath then forwards a connection to an eligible endpoint. DNS is outside the packet forwarding path after resolution. A headless Service instead has no ClusterIP and can publish backend addresses directly.

An application can have:
- Working direct Pod IP connectivity but failing Service DNS.
- Working DNS resolution but no ready Service endpoints.
- Ready endpoints but broken Service forwarding.
- Working Service forwarding but application-level HTTP errors.

**Troubleshooting order:** DNS answer → Service spec → EndpointSlices → direct Pod IP → Service datapath → application.

## 9. NetworkPolicy fundamentals and caveats

NetworkPolicy is a Kubernetes API for expressing traffic isolation between Pods and IP ranges, but enforcement depends on a compatible networking implementation.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-api-from-client
spec:
  podSelector:
    matchLabels:
      app: api
  policyTypes:
    - Ingress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              role: client
      ports:
        - protocol: TCP
          port: 80
```

This is a reading example. With enforcement active, the policy isolates Pods labeled `app=api` for ingress and allows TCP port 80 from Pods labeled `role=client` in the same namespace. Other applicable policies can add allowed sources. If the source is isolated for egress, its outbound policy must also allow the connection. Traffic from the Pod's own node has special treatment. Use a separate client Pod for the test.

**Security warning:** The default kind networking configuration should not be assumed to enforce NetworkPolicy. Do not use a successful or failed NetworkPolicy connectivity test in kind as proof of production policy enforcement unless the actual CNI datapath supports and enables it.

NetworkPolicy also does not replace cloud firewalls, workload identity, TLS or application authorization.

## 10. Network MTU, fragmentation and performance

Overlay headers reduce effective payload MTU. A path that supports a 1500-byte underlay IP MTU may need a smaller Pod MTU when encapsulation is present. Misconfiguration can cause intermittent large-payload failures while small pings or TCP handshakes succeed.

Investigate:
- CNI configured MTU and underlying node interface MTU.
- ICMP Packet Too Big handling and PMTU discovery.
- TCP retransmissions, dropped packets and fragmentation counters.
- Cross-zone/cross-node asymmetry.
- eBPF/iptables/conntrack drops where supported.

Do not change MTU cluster-wide during an incident without a controlled rollout and rollback plan.

## 11. Lab environment and safety

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1` and `nginx:stable`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch026') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch026 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch026 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch026-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch026Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch026 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch026Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch026Kubectl get nodes -o wide
Invoke-Ch026Kubectl version
$clusterUid = Invoke-Ch026Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch026`, one control plane and two workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch026-control-plane','k8s-admin-ch026-worker','k8s-admin-ch026-worker2')
$inventory = Invoke-Ch026Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
$workerNodes = @($inventory.items | Where-Object {
    !$_.metadata.labels.PSObject.Properties['node-role.kubernetes.io/control-plane']
} | Sort-Object { $_.metadata.name })
$workers = @($workerNodes | ForEach-Object { $_.metadata.name })
if ($workers.Count -ne 2) { throw 'Expected two workers' }
$hostnames = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' })
$hostLabels = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' } | Where-Object { $_ } | Sort-Object -Unique)
if ($hostLabels.Count -ne 2) { throw 'Expected two distinct hostname domains' }
Invoke-Ch026Kubectl create namespace ch026
$nsUid = Invoke-Ch026Kubectl get namespace ch026 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Start the report in section 22 now. Record UTC timestamps, image IDs, Pod UIDs and addresses at each step. Save transient failures before recovery.

## 12. Lab A — Discover CNI, Pod CIDRs and node networking

```powershell
Invoke-Ch026Kubectl get nodes -o wide
foreach ($node in $inventory.items) {
    $internal = $node.status.addresses | Where-Object type -eq InternalIP
    [pscustomobject]@{Node=$node.metadata.name; InternalIP=($internal.address -join ','); PodCIDRs=($node.spec.podCIDRs -join ',')}
}
Invoke-Ch026Kubectl -n kube-system get pods -o wide
Invoke-Ch026Kubectl -n kube-system get daemonsets
Invoke-Ch026Kubectl get pods -A -o wide
```

**Expected:** node addresses and, in typical kind setups, Pod CIDRs; system components depend on kind version. The CNI may not appear as a separately named DaemonSet in all distributions. Record the actual CNI rather than guessing from a Pod name.

Use Lab F to cross-check plugin types and routes inside the disposable kind nodes. Record unknowns explicitly.

## 13. Lab B — Pod network namespace and localhost

Create a two-container Pod. Both containers share the Pod network namespace.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: shared-network
  namespace: ch026
spec:
  containers:
    - name: web
      image: nginx:stable
      ports:
        - containerPort: 80
      readinessProbe:
        httpGet: {path: /, port: 80}
        periodSeconds: 3
      resources:
        requests:
          cpu: 20m
          memory: 32Mi
    - name: client
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\shared-network.yaml

Invoke-Ch026Kubectl apply -f .\shared-network.yaml
Invoke-Ch026Kubectl -n ch026 wait --for=condition=Ready pod/shared-network --timeout=180s
Invoke-Ch026Kubectl -n ch026 get pod shared-network -o wide
Invoke-Ch026Kubectl -n ch026 exec shared-network -c client '--' wget -T 4 -qO- http://127.0.0.1/
```

**Expected:** NGINX default HTML is returned over `localhost` from the second container. This demonstrates network namespace sharing, not cross-Pod routing.

## 14. Lab C — Same-node and cross-node Pod connectivity

Use the hostname label values collected in section 11 to create two web Pods pinned to different workers:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: web-a
  namespace: ch026
  labels:
    app: crossnode-web
spec:
  nodeSelector:
    kubernetes.io/hostname: "NODE_A"
  containers:
    - name: web
      image: nginx:stable
      ports:
        - containerPort: 80
      readinessProbe:
        httpGet: {path: /, port: 80}
        periodSeconds: 3
      resources:
        requests:
          cpu: 20m
          memory: 32Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: web-b
  namespace: ch026
  labels:
    app: crossnode-web
spec:
  nodeSelector:
    kubernetes.io/hostname: "NODE_B"
  containers:
    - name: web
      image: nginx:stable
      ports:
        - containerPort: 80
      readinessProbe:
        httpGet: {path: /, port: 80}
        periodSeconds: 3
      resources:
        requests:
          cpu: 20m
          memory: 32Mi
'@.Replace('NODE_A', $hostnames[0]).Replace('NODE_B', $hostnames[1]) | Set-Content -Encoding ascii .\web-pods.yaml

Invoke-Ch026Kubectl apply -f .\web-pods.yaml
Invoke-Ch026Kubectl -n ch026 wait --for=condition=Ready pod/web-a --timeout=180s
Invoke-Ch026Kubectl -n ch026 wait --for=condition=Ready pod/web-b --timeout=180s
Invoke-Ch026Kubectl -n ch026 get pods -l app=crossnode-web -o wide
```

Create a disposable client Pod pinned to the same worker as web-a:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: net-client
  namespace: ch026
spec:
  nodeSelector:
    kubernetes.io/hostname: "NODE_A"
  containers:
    - name: client
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@.Replace('NODE_A', $hostnames[0]) | Set-Content -Encoding ascii .\net-client.yaml

Invoke-Ch026Kubectl apply -f .\net-client.yaml
Invoke-Ch026Kubectl -n ch026 wait --for=condition=Ready pod/net-client --timeout=180s
$a = Invoke-Ch026Kubectl -n ch026 get pod web-a -o json | ConvertFrom-Json
$b = Invoke-Ch026Kubectl -n ch026 get pod web-b -o json | ConvertFrom-Json
$client = Invoke-Ch026Kubectl -n ch026 get pod net-client -o json | ConvertFrom-Json
$ipA = $a.status.podIP
$ipB = $b.status.podIP
if ($client.spec.nodeName -ne $workers[0] -or $a.spec.nodeName -ne $workers[0] -or
    $b.spec.nodeName -ne $workers[1] -or !$ipA -or !$ipB -or $ipA -eq $ipB) { throw 'Inspect node assignments and IPs' }
function Test-Ch026Http {
    param([string]$Destination)
    Invoke-Ch026Kubectl -n ch026 exec net-client '--' wget -T 4 -qO- "http://$Destination/"
}
Test-Ch026Http $ipA
Test-Ch026Http $ipB
```

**Expected:** HTTP succeeds to both Pod IPs; `web-a` tests same-node reachability and `web-b` cross-node reachability. Verify actual node assignments before interpreting results.

## 15. Lab D — Service and EndpointSlice routing

Create a ClusterIP Service selecting both web Pods:

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch026
spec:
  selector:
    app: crossnode-web
  ports:
    - name: http
      port: 80
      targetPort: 80
'@ | Set-Content -Encoding ascii .\web-service.yaml

Invoke-Ch026Kubectl apply -f .\web-service.yaml
Invoke-Ch026Kubectl -n ch026 get service web -o wide
$service = Invoke-Ch026Kubectl -n ch026 get service web -o json | ConvertFrom-Json
$vip = $service.spec.clusterIP
$fqdn = 'web.ch026.svc.cluster.local'
function Wait-Ch026Targets {
    param([int]$Count)
    $deadline = (Get-Date).AddSeconds(90)
    do {
        $slices = Invoke-Ch026Kubectl -n ch026 get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json
        $ready = @($slices.items | ForEach-Object { $_.endpoints } | Where-Object {
            $_.conditions.ready -eq $true -and !$_.conditions.terminating
        })
        $ids = @($ready | ForEach-Object {
            if ($_.targetRef.kind -ne 'Pod' -or !$_.targetRef.uid) { throw 'Ready endpoint lacks Pod identity' }
            "$($_.targetRef.uid)/$($_.addresses[0])"
        } | Sort-Object -Unique)
        if ($Count -eq 0 -and $ready.Count -eq 0) { return }
        if ($Count -eq 2 -and $ids.Count -eq 2 -and
            !(Compare-Object @("$($a.metadata.uid)/$ipA","$($b.metadata.uid)/$ipB") $ids)) {
            $ready | ConvertTo-Json -Depth 8
            return
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Inspect labels, readiness and IPv4 endpoint UID/address pairs'
}
Wait-Ch026Targets 2
Test-Ch026Http $vip
Test-Ch026Http $fqdn
```

Both paths should return the NGINX page. Check that the two ready target UIDs and addresses correspond to web-a and web-b. One Service request samples one backend. Endpoint updates and forwarding rules converge asynchronously.

### Negative test — Wrong Service selector

The next helper runs a fresh HTTP request inside the client. It captures the remote wget result separately from kubectl errors. Review the diagnostic text for timeout or refusal. An HTTP error response still means a server answered.

```powershell
function Get-Ch026Probe {
    param([string]$Destination)
    $script = 'wget -T 3 -S -O /dev/null "http://$1/" 2>&1; echo "result=$?"'
    $output = Invoke-Ch026Kubectl -n ch026 exec net-client '--' sh -c $script probe $Destination
    $detail = $output -join ' '
    $state = if (($output -match '^result=0$') -and ($output -match 'HTTP/\S+ 200\b')) { 'Success' }
             elseif ($output -match 'HTTP/\S+ [0-9]{3}\b') { 'Inconclusive' }
             elseif (($output -match '^result=[1-9][0-9]*$') -and ($detail -match 'timed out|refused|timeout|unreachable')) { 'Connection failure' }
             else { 'Inconclusive' }
    [pscustomobject]@{Destination=$Destination; State=$state; Detail=$detail}
}
'{"spec":{"selector":{"app":"no-such-app"}}}' | Set-Content -Encoding ascii .\broken.json
'{"spec":{"selector":{"app":"crossnode-web"}}}' | Set-Content -Encoding ascii .\restore.json
# Expect ordinary ClusterIP records. Check for the CoreDNS ignore empty_service option first.
try {
    Invoke-Ch026Kubectl -n ch026 patch service web --type=merge --patch-file .\broken.json
    Wait-Ch026Targets 0
    Invoke-Ch026Kubectl -n ch026 get endpointslices -l kubernetes.io/service-name=web -o yaml > .\evidence\broken-slices.yaml
    Invoke-Ch026Kubectl -n ch026 exec net-client '--' nslookup "$fqdn."
    Test-Ch026Http $ipA
    Test-Ch026Http $ipB
    $deadline = (Get-Date).AddSeconds(30)
    do {
        $bad = Get-Ch026Probe $vip
        if ($bad.State -eq 'Connection failure') { break }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    $bad | Format-List
    $bad | ConvertTo-Json | Set-Content .\evidence\broken-vip.json
    if ($bad.State -ne 'Connection failure') { throw 'A07 failure not established' }
} finally {
    Invoke-Ch026Kubectl -n ch026 patch service web --type=merge --patch-file .\restore.json
}
```

The selector change should remove usable backends while leaving both direct Pod paths and the DNS record intact. If the block stops, inspect the evidence and confirm the selector was restored. Run the recovery checks separately.

```powershell
Wait-Ch026Targets 2
Test-Ch026Http $vip
Test-Ch026Http $fqdn
```

If a request fails immediately after the target change, allow forwarding to converge and repeat the check. Record the time to confirmed recovery.

## 16. Lab E — DNS diagnosis: name versus IP

```powershell
Test-Ch026Http $vip
Invoke-Ch026Kubectl -n ch026 exec net-client '--' cat /etc/resolv.conf
Invoke-Ch026Kubectl -n ch026 exec net-client '--' nslookup web.ch026.svc.cluster.local.
Invoke-Ch026Kubectl -n ch026 exec net-client '--' nslookup kubernetes.default.svc.cluster.local.
Invoke-Ch026Kubectl -n kube-system get pods -l k8s-app=kube-dns -o wide
$vip
Test-Ch026Http $fqdn
```

**Expected:** DNS resolves Service names to ClusterIPs. Compare the Service ClusterIP with the DNS answer.

**Diagnostic interpretation:**
- Pod IP HTTP succeeds, Service DNS lookup fails: inspect CoreDNS and Pod DNS configuration.
- DNS succeeds, Service HTTP fails, direct Pod IP succeeds: inspect Service selector, EndpointSlices and Service datapath.
- Direct cross-node Pod IP fails: inspect CNI routing, node firewall and network policies.
- All network checks pass, but application returns HTTP 500: investigate the application.

Do not delete CoreDNS or restart networking agents in a shared cluster as a first diagnostic step.

## 17. Lab F — Inspect CNI config, routes and network state

Use read-only inspection against the disposable kind worker containers:

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or $current -ne $engine) { throw 'Docker context changed' }
foreach ($worker in $workers) {
    docker exec $worker ip -brief addr
    if ($LASTEXITCODE -ne 0) { throw 'Interface inspection unavailable' }
    docker exec $worker ip route
    if ($LASTEXITCODE -ne 0) { throw 'Route inspection unavailable' }
    $files = docker exec $worker sh -c 'for f in /etc/cni/net.d/*.conf /etc/cni/net.d/*.conflist; do if test -f "$f"; then echo "$f"; fi; done'
    if ($LASTEXITCODE -ne 0 -or !$files) { throw 'Check runtime configuration paths' }
    foreach ($file in $files) {
        $raw = docker exec $worker cat $file
        if ($LASTEXITCODE -ne 0) { throw 'Could not read configuration' }
        $config = ($raw -join ' ') | ConvertFrom-Json
        $plugins = if ($config.plugins) { $config.plugins } else { $config }
        $plugins | Select-Object type,@{n='IPAM';e={$_.ipam.type}}
        Remove-Variable raw,config,plugins
    }
}
Invoke-Ch026Kubectl -n kube-system get pods -o wide
```

**Expected:** network interfaces, routes and available CNI configuration. Compare node-to-node routes and Pod subnet reachability.

If the kind node image provides `ip` and CNI files, record:
- Node interface names and IP addresses.
- Pod CIDR routes.
- Bridge or tunnel interfaces where present.
- CNI configuration plugin type(s).

**Do not edit CNI configuration** in this lab. CNI changes can disrupt all Pods on a node.

## 18. Lab G — NetworkPolicy enforcement capability check

This lab is deliberately **observational**: determine whether your CNI enforces NetworkPolicy rather than assuming enforcement.

First record the current CNI implementation and cluster version. Then apply a policy selecting the web Pods:

```powershell
@'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: web-deny-ingress
  namespace: ch026
spec:
  podSelector:
    matchLabels:
      app: crossnode-web
  policyTypes:
    - Ingress
'@ | Set-Content -Encoding ascii .\web-deny.yaml

$policies = Invoke-Ch026Kubectl -n ch026 get networkpolicies -o json | ConvertFrom-Json
if ($policies.items.Count -ne 0) { throw 'Inspect existing policies' }
Test-Ch026Http $ipA
Test-Ch026Http $ipB
Test-Ch026Http $vip
Invoke-Ch026Kubectl create -f .\web-deny.yaml
try {
    Invoke-Ch026Kubectl -n ch026 get networkpolicy web-deny-ingress -o yaml > .\evidence\policy.yaml
    $samples = foreach ($round in 1..3) {
        Start-Sleep 3
        foreach ($address in $ipA,$ipB,$vip) {
            Get-Ch026Probe $address | Select-Object @{n='Round';e={$round}},Destination,State,Detail
        }
    }
    $samples | Export-Csv .\evidence\policy.csv -NoTypeInformation
    $samples | Format-Table Round,Destination,State
    Wait-Ch026Targets 2
} finally {
    Invoke-Ch026Kubectl -n ch026 delete networkpolicy web-deny-ingress --ignore-not-found --timeout=90s
}
```

Consistent failures with ready backends followed by recovery support enforcement on these paths. Success throughout means blocking was not observed. Mixed results or missing recovery are inconclusive. Policy propagation takes time. Verify the installed policy engine before claiming enforcement.

### Verify recovery

```powershell
Wait-Ch026Targets 2
Test-Ch026Http $ipA
Test-Ch026Http $ipB
Test-Ch026Http $vip
Test-Ch026Http $fqdn
```

Allow policy removal to propagate. If interrupted, verify the training policy has been removed before continuing.

## 19. Production troubleshooting decision tree

1. **Is the listener reachable?** Check readiness and direct Pod IP requests. If only the remote Pod fails, compare routes, policy, node firewalls and MTU in both directions.
2. **Are usable backends published?** Compare selectors, Pod labels, readiness, target ports and endpoint addresses.
3. **Does the numeric Service IP work?** If direct requests succeed and the VIP fails with valid endpoints, inspect Service forwarding, traffic policies and node-specific state.
4. **Does the name work?** Compare the DNS answer with the ClusterIP. Inspect resolver configuration, cluster DNS and DNS egress rules.
5. **Is the problem external only?** Check upstream DNS, egress policy, NAT, routes and firewall logs.

## 20. Incident symptom matrix

| Symptom | Evidence | Likely failure domain | Safe next step |
|---|---|---|---|
| `FailedCreatePodSandBox` | Pod events, CNI agent logs | CNI plugin/IPAM/runtime | Inspect node CNI health and capacity |
| Pod IP missing | Pod status and events | Sandbox/network setup | Check runtime/CNI failures |
| Same-node works, cross-node fails | Direct Pod IP tests | Routes, overlay, firewall, MTU | Compare node routes and datapath |
| Pod IP works, Service IP fails | EndpointSlices, kube-proxy/eBPF | Service forwarding | Inspect actual Service datapath |
| DNS fails, IP works | CoreDNS, resolv.conf | DNS | Check CoreDNS and policies |
| Service has zero endpoints | EndpointSlices, labels, readiness | Application/selector | Correct selector or readiness |
| Intermittent large-payload failures | MTU, retransmissions | PMTU/encapsulation | Test MTU safely and review CNI config |
| NetworkPolicy ignored | Policy API accepted, traffic still works | Unsupported/disabled enforcement | Confirm CNI capability |
| EKS Pod allocation fails | VPC CNI logs, ENI/IP metrics | Subnet/ENI/IP exhaustion | Review cloud IP capacity |
| AKS cross-node failures | CNI logs, VNet/NSG routes | Azure network mode/underlay | Review mode-specific network paths |

## 21. SRE/DBRE networking incident runbook

### Phase A — Scope and impact

1. Confirm context, namespace, affected applications and time window.
2. Classify source/destination: same Pod, same node, cross-node, Service, external.
3. Check whether failure is intermittent, size-dependent or isolated to a node/zone.
4. Capture application error rates, latency and dependency impact.

### Phase B — Read-only evidence

```powershell
Invoke-Ch026Kubectl get nodes -o wide
Invoke-Ch026Kubectl -n ch026 get pods -o wide
Invoke-Ch026Kubectl -n ch026 get services
Invoke-Ch026Kubectl -n ch026 get endpointslices
Invoke-Ch026Kubectl -n ch026 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch026Kubectl -n kube-system get pods -o wide
Invoke-Ch026Kubectl -n ch026 get networkpolicies
```

For production, prefer explicit context and namespace and use your approved access workflow. Avoid dumping Secrets or unrelated workloads.

### Phase C — Fault isolation

1. Test destination Pod IP directly, then Service IP and DNS.
2. Compare same-node and cross-node paths.
3. Inspect EndpointSlice readiness and target ports.
4. Identify CNI, Service datapath and policy engine.
5. Check routes, tunnel health, cloud firewalls, IPAM pool and node conditions.
6. Check MTU and conntrack only when evidence points there.

### Phase D — Recovery and prevention

1. Fix the smallest verified issue first (e.g., wrong Service selector).
2. If CNI agents or node routes are implicated, follow platform-specific change controls.
3. Validate Pod-to-Pod, Service, DNS and application-level transactions.
4. Check all affected nodes/zones and monitor error rate, latency and packet drops.
5. Record rollback, root cause, contributing factors and preventive alerts.

## 22. Evidence collection and acceptance

```powershell
New-Item -ItemType Directory -Force .\evidence | Out-Null
(Get-Date).ToUniversalTime().ToString("o") | Set-Content .\evidence\capture-time-utc.txt
Invoke-Ch026Kubectl get nodes -o wide > .\evidence\nodes.txt
Invoke-Ch026Kubectl -n ch026 get pods -o wide > .\evidence\pods.txt
Invoke-Ch026Kubectl -n ch026 get 'services,endpointslices' > .\evidence\services-endpoints.txt
Invoke-Ch026Kubectl -n ch026 get events --sort-by=.metadata.creationTimestamp > .\evidence\events.txt
Invoke-Ch026Kubectl -n ch026 get networkpolicies > .\evidence\networkpolicies.txt
```

Review files for sensitive addresses and metadata before sharing. Do not export Secrets.

### Acceptance checklist

- [ ] A01 — Correct disposable context and three Ready nodes.
- [ ] A02 — CNI, node IPs and Pod CIDR behavior inspected.
- [ ] A03 — Shared-Pod localhost communication confirmed.
- [ ] A04 — Same-node Pod IP HTTP confirmed.
- [ ] A05 — Cross-node Pod IP HTTP confirmed.
- [ ] A06 — Service ClusterIP/DNS and EndpointSlices confirmed.
- [ ] A07 — Wrong Service selector failure reproduced and recovered.
- [ ] A08 — CoreDNS resolution and resolv.conf inspected.
- [ ] A09 — CNI configuration and node routes inspected read-only.
- [ ] A10 — NetworkPolicy enforcement capability observed and documented.
- [ ] A11 — Application connectivity restored and verified.
- [ ] A12 — Evidence sanitized and disposable resources cleaned up.

**Full lab validation** requires observed results for A01–A09, A11–A12. A10 is a capability assessment; do not claim NetworkPolicy enforcement if the CNI lacks it.

### Acceptance report template

```markdown
# Chapter 026 Networking Acceptance Report
Operator:
Reviewer:
Date:
Cluster context:
Kubernetes version:
CNI plugin/version:
Service datapath:
NetworkPolicy enforcement confirmed? Yes / No / Unknown

| Check | Pass / Fail / Blocked / Not Run | Evidence |
|---|---|---|
| A01 | | |
| A02 | | |
| A03 | | |
| A04 | | |
| A05 | | |
| A06 | | |
| A07 | | |
| A08 | | |
| A09 | | |
| A10 | | |
| A11 | | |
| A12 | | |

Incident timeline:
Root cause:
Recovery validation:
Rollback:
Observability gaps:
Cleanup confirmation:
Reviewer decision:
```

## 23. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch026)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch026Kubectl get nodes
$currentUid = Invoke-Ch026Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch026Kubectl get namespace ch026 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch026Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch026-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch026Kubectl delete namespace ch026 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch026-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch026 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch026') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 24. Knowledge check

1. Which components own Pod IP allocation, DNS, and Service forwarding?
2. Why can same-node traffic work while cross-node traffic fails?
3. What is the purpose of a veth pair and a Pod network namespace?
4. How does an overlay CNI differ from a routed CNI?
5. Why is `spec.podCIDR` not always authoritative for IPAM?
6. How can a Service have a ClusterIP but no usable backends?
7. What evidence distinguishes DNS failure from Service datapath failure?
8. Why does an accepted NetworkPolicy not prove traffic enforcement?
9. How can MTU mismatch produce intermittent application errors?
10. Which CNI-specific constraints matter in EKS, AKS and GKE?

### Answer key

1. The runtime invokes CNI plugins, which may delegate address allocation to IPAM. Cluster DNS, commonly CoreDNS, resolves names. Kube-proxy or another Service implementation programs forwarding.
2. A remote destination adds the underlay, remote routing and possibly encapsulation. Compare both paths from the same source before isolating the fault.
3. The network namespace contains the Pod’s interfaces, routes and ports. A veth pair can link it to the node network.
4. An overlay adds an outer header for transit. A routed implementation can forward using Pod network routes without that tunnel.
5. A plugin can allocate from its own pools or cloud subnet rather than a Node Pod CIDR.
6. The Service can retain its VIP while a selector mismatch or readiness failure leaves no usable backend.
7. Compare direct Pod IP, numeric VIP, resolver output and named HTTP from the same Pod. A working VIP with a failed lookup points toward DNS.
8. A policy-aware controller and datapath must implement the admitted rules. Compare fresh connections before, during and after the test.
9. Encapsulation reduces room for the inner packet. Large transfers can stall when path MTU discovery fails even though small requests work.
10. Check EKS subnet addresses and ENI capacity, AKS network mode and VNet routes, and GKE secondary ranges and Dataplane V2 configuration.

## 25. Status and next chapter

### Primary references

- [Kubernetes network model](https://kubernetes.io/docs/concepts/services-networking/)
- [Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [NetworkPolicy semantics](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Network plugin integration](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/network-plugins/)
- [CNI specification](https://www.cni.dev/docs/spec/)
- [Amazon VPC CNI](https://docs.aws.amazon.com/eks/latest/userguide/managing-vpc-cni.html)
- [AKS networking](https://learn.microsoft.com/en-us/azure/aks/concepts-network)
- [GKE VPC-native addressing](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips)
- [GKE Dataplane V2](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2)
- [kind network configuration](https://kind.sigs.k8s.io/docs/user/configuration/)

### Validation status

**Draft.** The first content review is complete. Live networking, policy observations and cleanup remain unverified.

---

[← Previous · 025](025-scheduling-and-resource-pressure-troubleshooting-lab.md) · [Chapter index](../README.md) · [Next · Chapter 027 — Services and Load Balancing →](027-services-and-load-balancing.md)
