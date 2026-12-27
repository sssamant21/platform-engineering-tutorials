# Chapter 083 — AKS Networking, Load Balancing and Storage

**Track:** Kubernetes Administration · **Part 17 — Azure Kubernetes Service**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, Azure networking and storage engineers  
**Prerequisites:** Chapters 026–030, 036–040, 081–082; Azure CLI, kubectl, Windows PowerShell, kubelogin; approved AKS staging cluster and subscription

## 1. Production incident scenario

An AKS application experiences intermittent 502 errors after a node pool expansion. The node subnet is too full for additional workers, leaving some Pods unscheduled, an internal load balancer frontend cannot be reached from the corporate network, and a PostgreSQL StatefulSet cannot schedule because its zonal disk requires capacity in another availability zone. The incident requires separating Kubernetes Service behavior, Azure network routing and CSI storage topology.

**Mission:** inventory AKS networking, validate Service and ingress paths, test isolated staging workloads and persistent volumes, diagnose Azure load balancer/CSI failures, and produce production-ready network and storage runbooks.

**Safety:** changing NSGs, UDRs, private DNS, load balancer annotations, storage classes, disk reclaim policies or Azure CNI configuration can disrupt workloads or incur charges. All mutating steps are staging-only and require approved resource ownership and budget.

### Learning outcomes

1. Explain AKS VNet, subnet, Pod, Service and egress data paths.
2. Compare Azure CNI Overlay and Pod Subnet addressing.
3. Diagnose subnet capacity, CNI and CoreDNS problems.
4. Distinguish ClusterIP, NodePort, LoadBalancer and ingress.
5. Design Azure Standard Load Balancer internal/external Services.
6. Evaluate ingress controllers, TLS and health probes.
7. Validate network policies, NSGs, routes and private endpoints.
8. Compare Azure Disk CSI and Azure Files CSI.
9. Troubleshoot PVC binding, AZ placement, attachment and mount errors.
10. Document backup, observability, cost and operational acceptance.

## 2. AKS networking and storage architecture

| Path | How traffic or storage reaches the workload | Check first |
|---|---|---|
| Internal request | DNS returns a ClusterIP. The Service dataplane selects a backend Pod and target port. | Service selector, port mapping and endpoint conditions |
| Corporate client | Private frontend, load balancing rule, eligible backend node and Service forwarding | Client DNS, routes in both directions and probe results |
| HTTP routing | A gateway or ingress implementation processes host, path and TLS rules | Identify which proxy or application returned the 502 |
| Outbound request | Pod, node dataplane and configured egress path to a dependency | Source address translation, firewall, route and connection capacity |
| Azure Disk | CSI provisions a block device, attaches it to a compatible node and mounts the filesystem | PV affinity, disk SKU, zone and attachment state |
| Azure Files | CSI mounts a share using SMB or NFS from the node | File endpoint DNS, network access and permissions |

EndpointSlices publish backend addresses, ports and conditions to consumers such as kube-proxy. Packets do not traverse these API objects. An HTTP 502 comes from an HTTP-speaking component. An unhealthy Layer 4 path can still cause that component to fail upstream.

AKS manages the Kubernetes control plane, but customers design VNet connectivity, IP capacity, security groups, DNS, load balancer exposure, CSI configuration, backups and disaster recovery. Azure Load Balancer is Layer 4; Layer 7 routing requires an appropriate ingress or gateway solution.

## 3. Lab 1 — Verify identity and cluster network profile

Use the existing private AKS Standard cluster from [Chapter 081](081-azure-aks-architecture-and-provisioning.md). Run sections 3–6 and 11 of that lesson in a fresh PowerShell session. Skip provisioning. Retain the verified Azure CLI account, subscription, isolated kubeconfig and helpers. This lab uses the Linux user pool `apps` reviewed in [Chapter 082](082-aks-node-pools-and-autoscaling.md).

```powershell
Confirm-Ch081Target
Invoke-Ch081Kube auth whoami
$aks = Get-Ch081Cluster
$aks.id
$aks.networkProfile
$aks.apiServerAccessProfile
$aks.nodeResourceGroup
Invoke-Ch081Kube get nodes -L 'kubernetes.azure.com/agentpool,topology.kubernetes.io/zone' -o wide
```

Match the identity and cluster ID to the staging record. Stop on errors or mismatches. Keep identifiers and logs private. Record plugin, mode, dataplane, network policy provider, Pod and Service ranges, outbound type, DNS IP and API exposure. A private API does not make every workload endpoint private. Sections 7, 12 and 18 need explicit staging write access. Mark any unexecuted checks Not run.

## 4. Lab 2 — Inspect VNet, subnets, NSGs and routes

```powershell
$pools = Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster | ConvertFrom-Json
$subnetIds = foreach ($pool in $pools) {
    $pool | Select-Object -Property @('name','vnetSubnetId','podSubnetId','maxPods','availabilityZones') | Out-Host
    $pool.vnetSubnetId
    $pool.podSubnetId
}
foreach ($id in ($subnetIds | Where-Object { $_ } | Sort-Object -Unique)) {
    if (!$id.StartsWith("/subscriptions/$subscription/", [StringComparison]::OrdinalIgnoreCase)) { throw 'Check network subscription' }
    $net = Invoke-Ch081Azure network vnet subnet show --ids $id | ConvertFrom-Json
    $net | Select-Object -Property @('id','addressPrefix','addressPrefixes','networkSecurityGroup','routeTable','natGateway')
}
```

Follow each actual subnet ID, even when the VNet is in another resource group. Missing IDs require reconciliation with the network owner and node NIC inventory. Review effective routes and security rules on representative NICs, including return routes, peering and propagated VPN routes. A linked route table alone cannot establish the actual path.

### Network inventory

```text
VNet and CIDR:
Node subnet and available IPs:
Pod subnet or overlay CIDR:
Service CIDR / DNS IP:
Availability zones:
NSG and route table:
NAT gateway / firewall / outbound type:
Private endpoints and DNS zones:
On-premises VPN/ExpressRoute:
Load balancer frontend IPs:
IP growth threshold and owner:
```

**Expected:** a network dependency map with subnet capacity and route ownership.

## 5. Lab 3 — Compare Azure CNI Overlay and Pod Subnet

| Mode | Pod IP model | Primary risk |
|---|---|---|
| Azure CNI Overlay | Pods use separate overlay address space | CIDR sizing, connectivity and supported feature constraints |
| Azure CNI Pod Subnet | Pods use VNet-routable subnet IPs | Subnet IP exhaustion and Pod density |
| Other supported modes | Cluster-specific | Compatibility and migration constraints |

### IP planning exercise

```text
Max nodes per pool:
Max Pods per node:
System/DaemonSet overhead:
Upgrade surge nodes:
Availability-zone failure reserve:
Node subnet free IPs:
Pod subnet free IPs (where applicable):
Overlay CIDR capacity (where applicable):
NAT/egress capacity:
Expected 12-month growth:
```

**Worked IPv4 example.** Twelve workers, three simultaneous surge nodes and two recovery nodes need 17 node addresses. A /27 has 32 addresses, 27 usable after Azure reservations. With four other allocations that leaves six. Overlay needs a separate /24 Pod block per node. A /20 contains 16 blocks and fails this example despite spare node addresses. A /19 contains 32 blocks. Check ranges for overlap with connected networks and the Service CIDR.

Overlay normally translates outbound Pod traffic to the node address before any additional egress translation. With a separate Pod subnet, budget its VNet addresses using the configured dynamic or static block allocation mode. Check connection and SNAT capacity independently of free subnet addresses.

Do not assume changing the CNI mode is a harmless in-place operation. Evaluate Azure-supported migration paths and network policy compatibility before changes.

## 6. Lab 4 — Inspect CNI, CoreDNS and Service routing

```powershell
Invoke-Ch081Kube -n kube-system get pods -o wide
Invoke-Ch081Kube -n kube-system get deployment coredns
Invoke-Ch081Kube -n kube-system get service kube-dns
Invoke-Ch081Kube get services -A
Invoke-Ch081Kube get endpointslices -A
Invoke-Ch081Kube -n kube-system logs deployment/coredns '--tail=100'
```

CNI component names differ by AKS network mode and dataplane; inspect the actual cluster rather than assuming a particular DaemonSet name.

### DNS investigation

1. Verify the Service selector and ready endpoints within each EndpointSlice.
2. Inspect CoreDNS readiness, CPU and memory.
3. Check Pod DNS policy and cluster DNS IP.
4. Review network policy and NSG/route restrictions.
5. Confirm Azure VNet DNS and private DNS zone linkage.
6. Check upstream DNS latency and resolution of private endpoints.

An ordinary ClusterIP Service can resolve even when it has no ready endpoints. Compare the same request by name, virtual IP and backend IP from one client. Check both UDP and TCP port 53 for DNS. Inspect the Pod resolver configuration before changing CoreDNS.

## 7. Lab 5 — Deploy an isolated ClusterIP Service

Use an exclusive new namespace with no concurrent editors. Review the files locally and use approved immutable BusyBox digests with the required applets throughout. Verify node placement, namespace creation, Pod execution permissions and budget. Save `ch083-service.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch083
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
        kubernetes.azure.com/agentpool: apps
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: busybox:1.36
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch083-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /
              port: 8080
            initialDelaySeconds: 3
            periodSeconds: 5
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 250m
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch083
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
  type: ClusterIP
```

```powershell
Confirm-Ch081Target
$labUid = Invoke-Ch081Kube create namespace ch083 -o 'jsonpath={.metadata.uid}'
$ids = @{}
function Confirm-Ch083Lab {
    Confirm-Ch081Target
    $uid = Invoke-Ch081Kube get namespace ch083 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $uid -cne $labUid) { throw 'Namespace changed' }
}
function New-Ch083Objects($file, $names) {
    Confirm-Ch083Lab
    Invoke-Ch081Kube -n ch083 create '--dry-run=server' -f $file
    $records = Invoke-Ch081Kube -n ch083 create -f $file -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
    $seen = @{}
    foreach ($entry in (($records -join '') -split ';')) {
        if (!$entry) { continue }
        $key, $value = $entry -split '=', 2
        $key = $key.ToLowerInvariant()
        $key = $key -replace '^persistentvolumeclaim/', 'pvc/'
        if (!$value -or $key -notin $names -or $seen.ContainsKey($key)) { throw 'Unexpected creation record' }
        $seen[$key] = $value
    }
    if ($seen.Count -ne $names.Count) { throw 'Incomplete creation evidence. Inspect partial setup.' }
    foreach ($key in $names) { $ids[$key] = $seen[$key] }
}
function Remove-Ch083Object($name) {
    Confirm-Ch083Lab
    $uid = Invoke-Ch081Kube -n ch083 get $name -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$name]) { throw 'Object changed' }
    Invoke-Ch081Kube -n ch083 delete $name '--timeout=120s' '--cascade=foreground'
}
New-Ch083Objects '.\ch083-service.yaml' @('deployment/web','service/web')
Invoke-Ch081Kube -n ch083 rollout status deployment/web '--timeout=180s'
Invoke-Ch081Kube -n ch083 get pods -o wide
Invoke-Ch081Kube -n ch083 get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
```

Expect two Ready Pods and two distinct ready backend IPs on port 8080. In this IPv4 lab use one web Pod as the client and the other as the direct backend. Inspect both Pods before running the checks.

```powershell
function Get-Ch083Backends {
    Confirm-Ch083Lab
    $svc = Invoke-Ch081Kube -n ch083 get service/web -o json | ConvertFrom-Json -ErrorAction Stop
    if ($svc.metadata.uid -cne $ids['service/web'] -or $svc.metadata.deletionTimestamp -or
        $svc.spec.type -ne 'ClusterIP') { throw 'Service changed' }
    $pods = Invoke-Ch081Kube -n ch083 get pods -l 'app=web' -o json | ConvertFrom-Json -ErrorAction Stop
    $targets = @{}
    foreach ($p in $pods.items) {
        $ready = @($p.status.conditions | Where-Object type -eq Ready)
        if (!$p.metadata.uid -or !$p.status.podIP -or $p.metadata.deletionTimestamp -or
            $ready.Count -ne 1 -or $ready[0].status -ne 'True') { throw 'Check backend readiness' }
        $targets[$p.status.podIP] = $p.metadata.uid
    }
    if ($pods.items.Count -ne 2 -or $targets.Count -ne 2) { throw 'Check Pod count and IPs' }
    $slices = Invoke-Ch081Kube -n ch083 get endpointslices -l 'kubernetes.io/service-name=web' -o json | ConvertFrom-Json -ErrorAction Stop
    $observed = @{}
    foreach ($slice in $slices.items) {
        if ($slice.metadata.deletionTimestamp -or $slice.addressType -ne 'IPv4' -or
            $slice.ports.port -notcontains 8080) { throw 'Review slice state, port and family' }
        foreach ($ep in $slice.endpoints) {
            if ($ep.conditions.ready -ne $true -or $ep.conditions.terminating) { continue }
            foreach ($ip in $ep.addresses) {
                if (!$targets.ContainsKey($ip) -or $ep.targetRef.kind -ne 'Pod' -or
                    $ep.targetRef.uid -cne $targets[$ip]) { throw 'Unexpected ready backend' }
                $observed[$ip] = $true
            }
        }
    }
    if ($observed.Count -ne $targets.Count) { throw 'Missing ready backend' }
    return $pods
}
$pods = Get-Ch083Backends
$client = $pods.items[0].metadata.name
$backend = $pods.items[1].status.podIP
$vip = Invoke-Ch081Kube -n ch083 get service/web -o 'jsonpath={.spec.clusterIP}'
if (!$client -or !$backend -or !$vip) { throw 'Check addresses' }
foreach ($url in @("http://${backend}:8080/","http://$vip/","http://web/")) {
    $reply = Invoke-Ch081Kube -n ch083 exec $client -c web '--' wget -T 5 -qO- $url
    if (@($reply).Count -ne 1 -or $reply -cne 'ch083-ok') { throw "Unexpected response from $url" }
    "$url returned $reply"
}
$after = Get-Ch083Backends
$initialPairs = @($pods.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
$finalPairs = @($after.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
if (Compare-Object $initialPairs $finalPairs) { throw 'Backend identity changed during probes' }
```

If direct access fails, inspect the listener, Pod path and policies. If only direct access works, inspect the Service mapping and dataplane. If only the name fails, test DNS. The first failure stops the loop. Record later checks as untested. This ClusterIP test creates no Azure load balancer and cannot prove balanced traffic or corporate access. Reconcile partial runs with the owner. Never adopt an existing namespace.

## 8. Lab 6 — Design internal and external Azure Load Balancer Services

Kubernetes `Service type=LoadBalancer` can provision Azure load balancer resources through the AKS cloud provider integration. Exact behavior depends on cluster configuration, annotations, networking and identity permissions.

### Internal load balancer example — review only

```yaml
apiVersion: v1
kind: Service
metadata:
  name: web-internal
  namespace: ch083
  annotations:
    service.beta.kubernetes.io/azure-load-balancer-internal: "true"
spec:
  type: LoadBalancer
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
```

**Do not apply in this lab.** Creating an internal load balancer can incur charges and may require subnet, frontend IP and identity configuration.

For this Service the EXTERNAL-IP column can contain a private address. Removing the internal annotation can request a public frontend under the standard AKS integration. Treat public exposure as a separate design requiring source restrictions and authorization.

Compare the Azure frontend and rule to the Service IP and port. With externalTrafficPolicy Cluster, a receiving node can forward to another node. Local preserves the original client address in the normal direct load balancer path and requires a local ready endpoint. Inspect the actual health probe protocol, port, path and backend health for the configured policy. The Azure probe and Pod readiness probe test different paths.

For an approved existing frontend, run the following from the affected Windows client, then compare with an authorized client inside the VNet. Use the actual listener port.

```powershell
$privateName = Read-Host 'Approved internal DNS name'
$listener = [int](Read-Host 'Approved listener port')
if (!$privateName -or $listener -lt 1 -or $listener -gt 65535) { throw 'Check endpoint' }
Resolve-DnsName -Name $privateName
Test-NetConnection -ComputerName $privateName -Port $listener
```

Record the resolved address and TcpTestSucceeded. A successful TCP handshake cannot validate TLS or HTTP.

### Review gates

- Internal versus public exposure.
- Correct VNet/subnet and frontend IP allocation.
- NSG, firewall, UDR and peering connectivity.
- Load balancer SKU and health probes.
- Azure identity permissions for LB/network operations.
- Client IP and traffic policy expectations.
- Cost, tags and cleanup ownership.

## 9. Lab 7 — Review ingress and TLS architecture

An Azure Standard Load Balancer is Layer 4. HTTP host/path routing, TLS termination and application-specific health checks are typically provided by an ingress controller or gateway implementation.

### Candidate integrations

- For new deployments, evaluate a supported Gateway API implementation. Upstream ingress-nginx maintenance ended in March 2026. Microsoft’s critical security patch window for NGINX in the AKS application routing add-on ran through November 2026. Inventory these installations and plan migration.
- Azure Application Gateway integration.
- Other approved service mesh or ingress implementations.

Do not assume a specific ingress controller is installed.

```powershell
Invoke-Ch081Kube get ingressclasses
Invoke-Ch081Kube get ingress -A
$apis = Invoke-Ch081Kube api-resources -o name
foreach ($kind in @('gatewayclasses','gateways','httproutes')) {
    $api = "$kind.gateway.networking.k8s.io"
    if ($apis -contains $api) { Invoke-Ch081Kube get $api -A }
}
Invoke-Ch081Kube get services -A
```

Gateway API discovery alone cannot prove a controller is running. Check the controller name, Gateway Accepted and Programmed conditions and the HTTPRoute parent conditions Accepted and ResolvedRefs. Verify a request with the intended DNS name and TLS hostname. Correlate the timestamp with the proxy access log and upstream response.

### Ingress acceptance

- TLS certificate and renewal owner.
- Internal/public routing intent.
- DNS records and private zone resolution.
- Controller availability and version support.
- Health checks, timeouts and connection draining.
- WAF/security controls where required.
- No unintended public endpoints.

## 10. Lab 8 — NetworkPolicy, NSG and private endpoint security

Network isolation requires understanding which enforcement mechanism is active. A NetworkPolicy manifest alone does not prove that AKS enforces it.

```powershell
$aks.networkProfile | Select-Object -Property @('networkPlugin','networkPluginMode','networkPolicy','networkDataplane')
Invoke-Ch081Kube get networkpolicies -A
Invoke-Ch081Kube get namespaces --show-labels
```

### Layered controls

1. Kubernetes NetworkPolicy for Pod-level traffic where enforced.
2. Azure NSGs for subnet/NIC-level rules.
3. Azure Firewall/UDRs for controlled egress.
4. Private endpoints for supported Azure services.
5. Private DNS zone linkage and resolver configuration.
6. Managed identities for application authorization.
7. Application TLS, authentication and audit logging.

Use two approved test clients with different policy labels against the same ready backend on TCP 8080. Verify that both have a valid route and a working positive control. Compare the expected allow and deny with observed traffic and policy events. Check source egress and destination ingress together. A timeout alone is inconclusive. If no isolated policy fixture exists, record enforcement as unverified.

## 11. Lab 9 — Inspect Azure Disk CSI and StorageClasses

```powershell
Invoke-Ch081Kube get csidrivers
Invoke-Ch081Kube -n kube-system get pods -o wide
Invoke-Ch081Kube get storageclasses -o yaml
Invoke-Ch081Kube get pv
Invoke-Ch081Kube get pvc -A
$storageApis = Invoke-Ch081Kube api-resources -o name
if ($storageApis -contains 'volumesnapshotclasses.snapshot.storage.k8s.io') {
    Invoke-Ch081Kube get volumesnapshotclasses.snapshot.storage.k8s.io
}
```

### Azure Disk characteristics

- Block storage generally used for ReadWriteOnce workloads.
- A zonal locally redundant disk needs a compatible node in its zone. A supported zone-redundant disk can attach across zones in its region. Verify the actual SKU, zones and PV affinity before diagnosing a conflict. Redundancy does not provide database failover.
- Disk size, performance tier, IOPS and throughput affect application latency.
- CSI identity/permissions and Azure resource quotas affect provisioning.
- WaitForFirstConsumer delays provisioning or binding until a schedulable consumer is considered. Avoid setting nodeName directly. ReadWriteOnce allows multiple Pods on the same node and cannot fence database writers.
- Reclaim policy `Delete` can delete the backing disk when the PV is released.

**Expected:** identify the CSI driver, default StorageClass, binding mode, reclaim policy and zone topology.

## 12. Lab 10 — Provision a disposable Azure Disk PVC

**Optional billable lab after section 7.** Use a fresh dynamically provisioned disk in the AKS node resource group. Review the actual class, SKU, encryption, topology, cost and disposal authority before starting. If a different class is approved, replace `managed-csi` in both the manifest and check. Never use a production claim. Save `ch083-write.yaml`.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: data
  namespace: ch083
spec:
  accessModes: ["ReadWriteOnce"]
  storageClassName: managed-csi
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: Pod
metadata:
  name: writer
  namespace: ch083
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 240
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
    kubernetes.azure.com/agentpool: apps
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    fsGroup: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: check
      image: busybox:1.36
      command:
        - /bin/sh
        - -ec
        - |
          set -C
          printf 'ch083-aks-data-checkpoint\n' > /data/checkpoint
          sync
          sha256sum /data/checkpoint
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 10m, memory: 16Mi}
        limits: {cpu: 100m, memory: 64Mi}
      volumeMounts:
        - name: data
          mountPath: /data
          readOnly: false
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: data
        readOnly: false
```

Save `ch083-read.yaml`. The reader mounts the claim read-only and cannot manufacture a missing checkpoint.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: reader
  namespace: ch083
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 240
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
    kubernetes.azure.com/agentpool: apps
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    fsGroup: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: check
      image: busybox:1.36
      command:
        - /bin/sh
        - -ec
        - |
          test -f /data/checkpoint
          sha256sum /data/checkpoint
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 10m, memory: 16Mi}
        limits: {cpu: 100m, memory: 64Mi}
      volumeMounts:
        - name: data
          mountPath: /data
          readOnly: true
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: data
        readOnly: true
```

Create the claim and writer together. Do not wait for a delayed-binding claim before creating its consumer.

```powershell
$scName = 'managed-csi'
$sc = Invoke-Ch081Kube get storageclass $scName -o json | ConvertFrom-Json
if ($sc.provisioner -ne 'disk.csi.azure.com' -or $sc.volumeBindingMode -ne 'WaitForFirstConsumer' -or $sc.reclaimPolicy -ne 'Delete') { throw 'Check disk class' }
$expectedHash = 'c3a8377cc6050affd2053e239bc33540fddf03074479efdce5f7b45d5cfb1388'
function Test-Ch083Data($pod) {
    Confirm-Ch083Lab
    Invoke-Ch081Kube -n ch083 wait '--for=jsonpath={.status.phase}=Succeeded' $pod '--timeout=300s'
    $job = Invoke-Ch081Kube -n ch083 get $pod -o json | ConvertFrom-Json -ErrorAction Stop
    $check = @($job.status.containerStatuses | Where-Object name -eq check)
    if (!$ids[$pod] -or $job.metadata.uid -cne $ids[$pod] -or $job.metadata.deletionTimestamp -or
        $job.status.phase -ne 'Succeeded' -or $check.Count -ne 1 -or
        $check[0].restartCount -ne 0 -or $check[0].state.terminated.exitCode -ne 0) {
        throw 'Verify the completed checkpoint container'
    }
    $line = Invoke-Ch081Kube -n ch083 logs $pod -c check
    $observedUid = Invoke-Ch081Kube -n ch083 get $pod -o 'jsonpath={.metadata.uid}'
    if (!$ids[$pod] -or $observedUid -cne $ids[$pod]) { throw 'Checkpoint Pod changed' }
    if (@($line).Count -ne 1 -or $line -cnotmatch "^$expectedHash\s+/data/checkpoint$") { throw 'Checkpoint mismatch' }
    $line
}
New-Ch083Objects '.\ch083-write.yaml' @('pvc/data','pod/writer')
Test-Ch083Data 'pod/writer'
$claim = Invoke-Ch081Kube -n ch083 get pvc/data -o json | ConvertFrom-Json
if ($claim.metadata.uid -cne $ids['pvc/data'] -or $claim.status.phase -ne 'Bound' -or $claim.spec.storageClassName -ne $scName) { throw 'Check PVC' }
$pvName = $claim.spec.volumeName
if (!$pvName -or $claim.metadata.deletionTimestamp) { throw 'Missing binding or terminating claim' }
$pv = Invoke-Ch081Kube get pv $pvName -o json | ConvertFrom-Json
$diskId = $pv.spec.csi.volumeHandle
if (!$pv.metadata.uid -or $pv.metadata.deletionTimestamp -or $pv.status.phase -ne 'Bound' -or $pv.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Review live PV state and reclaim policy' }
$diskPrefix = "/subscriptions/$subscription/resourceGroups/$($aks.nodeResourceGroup)/providers/Microsoft.Compute/disks/"
if (!$diskId -or !$diskId.StartsWith($diskPrefix,[StringComparison]::OrdinalIgnoreCase) -or $pv.spec.csi.driver -ne 'disk.csi.azure.com' -or $pv.spec.claimRef.uid -cne $claim.metadata.uid) { throw 'Disk ownership mismatch' }
$disk = Invoke-Ch081Azure disk show --ids $diskId | ConvertFrom-Json
if ($disk.id -ne $diskId -or !$disk.uniqueId) { throw 'Check disk identity' }
$disk | Select-Object -Property @('id','uniqueId','sku','zones','diskState','managedBy','encryption')
$pv.spec.nodeAffinity
Invoke-Ch081Kube -n ch083 get pod/writer -o wide
```

Record the disk ID and unique ID, PV UID, node and zone. Verify they belong to this run. After removing the completed writer, verify the same claim before starting the reader.

```powershell
Remove-Ch083Object 'pod/writer'
function Confirm-Ch083Binding {
    Confirm-Ch083Lab
    $check = Invoke-Ch081Kube -n ch083 get pvc/data -o json | ConvertFrom-Json
    $livePv = Invoke-Ch081Kube get pv $pvName -o json | ConvertFrom-Json
    if ($livePv.status.phase -ne 'Bound' -or $livePv.spec.persistentVolumeReclaimPolicy -ne 'Delete' -or
        $check.spec.storageClassName -cne $scName -or $livePv.spec.storageClassName -cne $scName -or
        $livePv.spec.claimRef.name -cne 'data' -or $livePv.spec.claimRef.namespace -cne 'ch083' -or
        $check.metadata.uid -cne $ids['pvc/data'] -or $check.spec.volumeName -cne $pvName -or
        $check.metadata.deletionTimestamp -or $check.status.phase -ne 'Bound' -or
        $livePv.metadata.uid -cne $pv.metadata.uid -or $livePv.metadata.deletionTimestamp -or
        $livePv.spec.claimRef.uid -cne $check.metadata.uid -or $livePv.spec.csi.driver -cne 'disk.csi.azure.com' -or
        $livePv.spec.csi.volumeHandle -cne $diskId) { throw 'Storage binding changed' }
    $liveDisk = Invoke-Ch081Azure disk show --ids $diskId | ConvertFrom-Json
    if (!$disk.uniqueId -or $liveDisk.uniqueId -ne $disk.uniqueId) { throw 'Disk replaced' }
}
Confirm-Ch083Binding
New-Ch083Objects '.\ch083-read.yaml' @('pod/reader')
Test-Ch083Data 'pod/reader'
Confirm-Ch083Binding
Invoke-Ch081Kube -n ch083 get pod/reader -o wide
```

Both hashes must match the known fixture including its final LF. This demonstrates persistence across Pod replacement. The reader may use the same node. Require separate evidence for detach and reattach, cross-zone recovery and database restore. A failed wait or expired Pod leaves the disk billable. Preserve events and reconcile partial runs before cleanup.

## 13. Lab 11 — Evaluate Azure Files CSI shared storage

Azure Files CSI supports shared filesystem use cases, commonly including ReadWriteMany access modes. The design must account for SMB/NFS protocol choice, access permissions, networking, throughput, cost and workload consistency.

```powershell
Invoke-Ch081Kube get csidrivers
Invoke-Ch081Kube get storageclasses
$storageGroup = Read-Host 'Approved storage resource group'
$storageName = Read-Host 'Approved storage account'
if (!$storageGroup -or !$storageName) { throw 'Missing storage scope' }
Invoke-Ch081Azure storage account show -g $storageGroup -n $storageName --query '{Id:id,Public:publicNetworkAccess,Rules:networkRuleSet,Endpoints:primaryEndpoints}'
```

Use the actual resource group in the approved subscription. From the mounting node path verify the file endpoint resolves to the intended address. Check TCP 445 for SMB or TCP 2049 for NFS, then inspect share permissions and CSI mount events. A private endpoint does not by itself turn off public access. Never print storage keys or Secret values.

### Azure Files evaluation

- Shared file access and supported protocols.
- Private endpoint and DNS requirements.
- Storage account firewall and identity model.
- Performance tier, quota, latency and throttling.
- Backup/snapshot and restore capabilities.
- POSIX/SMB permission semantics.
- Database workload compatibility.

**Expected:** choose Azure Files only when application filesystem semantics and performance requirements fit.

## 14. Lab 12 — Network and storage incident tabletop

**Scenario.** After a pool expansion the scheduler reports a volume node affinity conflict for PostgreSQL. The bound disk is zonal and the only eligible workers are in another zone. An on-premises client also cannot reach the internal listener. A Pod resolves the private hostname successfully.

### Investigation sequence

1. Confirm Azure subscription, AKS cluster and node pool context.
2. Inspect Pod Events, PVC/PV topology and node zone labels.
3. With no assigned node, first resolve the scheduling constraint. For a scheduled Pod with FailedAttachVolume inspect VolumeAttachment, prior attachments and node disk limits. For FailedMount inspect CSI node logs and filesystem events.
4. Restore eligible capacity in the disk zone. If unavailable, fence the old writer and use the approved database failover or restore path. Verify replay and the recovery point before accepting writes.
5. Resolve the name from the affected corporate client and compare it with the frontend IP. Check probes and compare the same connection from inside the VNet.
6. Trace VPN/ExpressRoute, VNet peering, NSGs and UDRs.
7. Verify application readiness and EndpointSlices.
8. Review Azure CNI subnet capacity and Pod IP availability.
9. Avoid force-detaching active database volumes.
10. Validate data integrity and application SLIs after recovery.

**Expected:** separate DNS success from network reachability and storage topology failures.

## 15. Lab 13 — Observability and cost acceptance

### Operational signals

- Subnet free IPs and Pod IP allocation failures.
- CoreDNS errors, latency and restart counts.
- Service EndpointSlice readiness.
- Load balancer frontend/backend health.
- Ingress 4xx/5xx, connection failures and TLS errors.
- Azure Disk attach/provision latency and disk performance.
- Azure Files latency, throughput and throttling.
- PVC Pending duration and disk topology conflicts.
- Azure Activity Log, Kubernetes Events and CSI logs.
- Unused public IPs, disks, snapshots and load balancers.

### Cost worksheet

```text
Azure Load Balancer and frontend IP:
Application Gateway/ingress:
NAT Gateway and outbound data:
Cross-zone/cross-region transfer:
Azure Managed Disk tier/size/IOPS:
Azure Files capacity and throughput:
Snapshots and backup retention:
Azure Monitor / Log Analytics:
Owner and budget alert:
```

For example, alert the network owner if the usable node address reserve drops below the approved surge requirement. Separately track free Overlay blocks. Page the application team for sustained synthetic failures from an affected client network. Agree on thresholds and verify delivery before acceptance.

## 16. Production troubleshooting runbooks

### A. Pod networking failure

1. Distinguish FailedScheduling on an unassigned Pod from FailedCreatePodSandBox on an assigned node. Only attribute sandbox failure to CNI after checking the error.
2. Check node growth failures against the node subnet. For existing nodes check Pod IP allocation, pool mode and max Pods.
3. Check node Ready state and CNI dataplane.
4. Review NSGs, routes and network policy.
5. Test DNS separately from TCP connectivity.
6. Validate application recovery and Pod readiness.

### B. Internal LoadBalancer unreachable

1. Inspect Service annotations and external/internal IP assignment.
2. Confirm frontend/backend health and probes.
3. Validate NSGs, UDRs and corporate connectivity.
4. Check application endpoints and listening ports.
5. Confirm private DNS resolves to expected IP.
6. Validate source-to-destination path and SLO recovery.

### C. Azure Disk attach or mount failure

1. Inspect PVC, PV, Pod and VolumeAttachment Events.
2. Confirm CSI driver and Azure identity permissions.
3. Check node/disk AZ compatibility.
4. Review disk attachment limits and resource state.
5. Use approved rescheduling or recovery procedure.
6. Validate filesystem and database consistency.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Pod IP allocation fails | Subnet/CNI limits | AKS network profile, node events |
| DNS timeout | CoreDNS, NSG, upstream DNS | CoreDNS and VNet DNS |
| Service has no endpoints | Selector/readiness | EndpointSlices |
| LoadBalancer IP Pending | Identity/quota/subnet | Service Events, Azure Activity Log |
| Internal LB unreachable | NSG, route, peering | Azure LB and network path |
| Ingress 502/503 | Backend health, routing | Controller logs, Pods |
| PVC Pending | Waiting for consumer, CSI, quota | PVC Events |
| Volume affinity conflict | No eligible node in disk zone | PV topology, scheduler events |
| Disk multi-attach | Prior attachment still active | VolumeAttachment and writer ownership |
| Azure Files mount timeout | Firewall, DNS, protocol | CSI logs, private endpoint |
| Storage cost spike | Orphaned disks/snapshots | Cost Management and tags |

## 18. Cleanup and data protection

Save the evidence and confirm exclusive ownership in the same session. Stop on unexpected objects, changed identities or concurrent edits. The UID checks cannot prevent a simultaneous replacement. For a partial run, reconcile the actual inventory with the owner before removing anything.

```powershell
Confirm-Ch083Lab
Invoke-Ch081Kube -n ch083 get 'deployments,pods,services,pvc,ingresses' -o wide
```

Only for a successful section 12 run, confirm that no other consumer or recovery dependency exists. The Delete reclaim policy authorizes the storage controller to remove the Azure disk when the claim is released. Run only with explicit disposal approval.

```powershell
Confirm-Ch083Lab
$now = Invoke-Ch081Kube -n ch083 get pvc/data -o json | ConvertFrom-Json
$bound = Invoke-Ch081Kube get pv $pvName -o json | ConvertFrom-Json
if ($now.metadata.deletionTimestamp -or $bound.metadata.deletionTimestamp -or $bound.spec.csi.driver -cne 'disk.csi.azure.com' -or !$diskId -or !$pv.metadata.uid -or $now.metadata.uid -cne $ids['pvc/data'] -or $now.spec.volumeName -cne $pvName -or $bound.metadata.uid -cne $pv.metadata.uid -or $bound.spec.claimRef.uid -cne $now.metadata.uid -or $bound.spec.csi.volumeHandle -ne $diskId -or $bound.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Storage mismatch' }
$liveDisk = Invoke-Ch081Azure disk show --ids $diskId | ConvertFrom-Json
if (!$disk.uniqueId -or $liveDisk.uniqueId -ne $disk.uniqueId) { throw 'Disk replaced' }
if ((Read-Host 'Enter approved disposable disk resource ID') -ine $diskId) { throw 'Cancelled' }
Remove-Ch083Object 'pod/reader'
$inventory = Invoke-Ch081Kube -n ch083 get pods -o json | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $inventory.items) { throw 'Cannot confirm claim consumers' }
foreach ($item in $inventory.items) {
    if ($item.spec.volumes | Where-Object { $_.persistentVolumeClaim.claimName -ceq 'data' }) {
        throw 'Another Pod uses this claim. Stop and reconcile ownership.'
    }
}
Confirm-Ch083Binding
Remove-Ch083Object 'pvc/data'
Invoke-Ch081Kube get pv $pvName '--ignore-not-found'
Invoke-Ch081Azure disk list -g $aks.nodeResourceGroup --query '[].{Id:id,Unique:uniqueId}'
```

After reconciliation verify the PV is absent and the recorded disk is missing from a successful inventory. A failed query is inconclusive. Investigate residual charges with the storage owner. Never strip finalizers. Remove the application independently after reviewing the inventory.

```powershell
Remove-Ch083Object 'service/web'
Remove-Ch083Object 'deployment/web'
Invoke-Ch081Kube -n ch083 get 'deployments,pods,services,pvc'
```

Leave namespace retirement to the owner after full inventory. Retire the dedicated kubeconfig under workstation policy. Preserve shared networking, Azure Files, snapshots and backups.

## 19. Chapter acceptance checklist

- [ ] Subscription, AKS cluster and context verified.
- [ ] VNet/subnet, CNI and IP capacity inventoried.
- [ ] CoreDNS and Service routing validated.
- [ ] ClusterIP staging Service test completed or marked Not run.
- [ ] Internal/external load balancer design reviewed.
- [ ] Ingress/TLS architecture and security gates reviewed.
- [ ] NetworkPolicy, NSG and private endpoint boundaries documented.
- [ ] Azure Disk CSI, StorageClass and reclaim policy inspected.
- [ ] Writer and read-only reader checksums verified or marked Not run.
- [ ] Azure Files CSI suitability assessed.
- [ ] Multi-layer network/storage incident tabletop completed.
- [ ] Monitoring, runbooks and cost ownership documented.
- [ ] Cleanup and remaining charges reconciled or marked Not run.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 20. References

- [AKS Networking Concepts](https://learn.microsoft.com/en-us/azure/aks/concepts-network)
- [Azure CNI Overlay](https://learn.microsoft.com/en-us/azure/aks/azure-cni-overlay)
- [AKS Configure Load Balancer](https://learn.microsoft.com/en-us/azure/aks/load-balancer-standard)
- [AKS Internal Load Balancer](https://learn.microsoft.com/en-us/azure/aks/internal-lb)
- [AKS Network Policy](https://learn.microsoft.com/en-us/azure/aks/use-network-policies)
- [AKS Storage Concepts](https://learn.microsoft.com/en-us/azure/aks/concepts-storage)
- [AKS Azure Disks CSI](https://learn.microsoft.com/en-us/azure/aks/create-volume-azure-disk)
- [AKS Azure Files CSI](https://learn.microsoft.com/en-us/azure/aks/azure-files-aks)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes Storage Classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [AKS IP address planning](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ip-address-planning)
- [AKS application routing lifecycle](https://learn.microsoft.com/en-us/azure/aks/app-routing)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [NetworkPolicy semantics](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Azure Disk redundancy](https://learn.microsoft.com/en-us/azure/virtual-machines/disks-redundancy)
- [Azure Files networking](https://learn.microsoft.com/en-us/azure/storage/files/storage-files-networking-overview)
- [NFS mount troubleshooting](https://learn.microsoft.com/en-us/troubleshoot/azure/azure-storage/files/security/files-troubleshoot-linux-nfs)

---

[← Previous · 082](082-aks-node-pools-and-autoscaling.md) · [Chapter index](../README.md) · [Next · Chapter 084 — AKS Identity, Security, Monitoring and Upgrades →](084-aks-identity-security-monitoring-and-upgrades.md)
