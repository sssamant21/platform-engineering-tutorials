# Chapter 085 — AKS Production Operations Project

**Track:** Kubernetes Administration · **Part 17 — Azure Kubernetes Service (final capstone)**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, AKS platform, Azure networking, security and FinOps engineers  
**Prerequisites:** Chapters 081–084 and earlier Kubernetes reliability labs; Azure CLI, kubectl, Windows PowerShell, kubelogin; approved AKS staging subscription

## 1. Capstone mission and production scenario

A customer-facing application on Azure Kubernetes Service (AKS) has intermittent 5xx responses during peak batch processing. Some Pods remain Pending after autoscaling reaches a node pool limit, an internal LoadBalancer cannot be reached over ExpressRoute, and a stateful Pod cannot schedule because its zonal Azure Disk has no eligible worker in the required zone. A security review also finds unclear Azure RBAC ownership, missing workload identity evidence, incomplete diagnostic logging and an approaching Kubernetes upgrade window.

**Mission:** operate an AKS staging cluster as a production service: establish architecture and SLO baselines, investigate network and storage failures, validate node capacity and workload identity, review monitoring and security, and deliver an evidence-based operational readiness report.

**Safety:** this is an **approved staging-only** exercise. No production node drains, firewall edits, IAM changes, forced volume detaches, destructive chaos tests or cluster upgrades. Tabletop simulations are not equivalent to tested recovery procedures.

### Capstone outcomes

1. Confirm Azure subscription, tenant, AKS cluster and kubeconfig identity.
2. Inventory AKS architecture, node pools, networking, CSI and dependencies.
3. Assess autoscaler, quota, subnet and Pod capacity.
4. Validate CNI, DNS, Service and ingress paths.
5. Test an isolated application and storage path.
6. Audit Entra ID, Azure RBAC and AKS Workload Identity.
7. Review diagnostics, monitoring, alerts and application SLOs.
8. Diagnose multi-layer incident scenarios.
9. Prepare controlled upgrade and DR readiness plans.
10. Deliver a scored operational handover with evidence and owners.

## 2. Reference production architecture

| Boundary | Question | Collect |
|---|---|---|
| Azure management | Did AKS request workers and did Azure create them? | Pool state, scaling limits, quota and Activity Log |
| Kubernetes scheduling | Can a replica fit on an eligible node? | Requests, allocatable capacity, taints, topology and events |
| Client traffic | Which component first failed? | Client DNS, ExpressRoute, load balancer probes, gateway logs and ready backend IPs |
| Persistent state | Can the intended writer use its volume? | Claim UID, PV affinity, disk SKU, attachment and recovery point |
| Identity | Which subject made the request? | Entra identity, service account, role scope and audit result |
| Monitoring | Would on-call staff detect a recurrence? | Timestamped signal, delivered notification and response owner |

Trace a single failed request from an approved client. Azure Load Balancer forwards transport traffic. Identify the HTTP component that returned the 5xx and correlate its upstream error with the same request window. Do not infer a shared cause from concurrent failures.

Azure manages the AKS control plane. The platform team remains responsible for workload reliability, identity, VNet design, capacity, storage lifecycle, observability, application backups and recovery.

## 3. Exercise charter and stop conditions

| Role | Responsibilities |
|---|---|
| Incident commander | Severity, timeline, decisions, communications |
| Platform SRE | AKS nodes, autoscaling, add-ons |
| Network engineer | VNet, DNS, CNI, ingress and ExpressRoute |
| DBRE/storage owner | Azure Disk/Files, backups, integrity |
| Security owner | Entra, Azure RBAC, workload identity, audit |
| Application owner | Synthetic checks, SLIs, business validation |
| Observer | Evidence, timestamps, scoring and follow-ups |

### Illustrative acceptance objectives

| Objective | Example target |
|---|---|
| Application availability | 99.9% monthly SLO |
| Incident detection | Within 5 minutes |
| Staging service restoration | Within 30 minutes |
| Data integrity | Exact checksum match |
| Node readiness | No unexpected NotReady nodes |
| Pending Pods | No unexplained sustained Pending Pods |
| Unauthorized access | Denied and auditable |
| Spend | Within approved capstone budget |

Agree on targets and required checks before the exercise. Use a common UTC clock for onset, notification and confirmed recovery. Require a sustained healthy interval, for example five consecutive one-minute checks. A short staging sample cannot establish monthly SLO compliance. Label each observation as live, offline or tabletop.

### Stop conditions

- Azure subscription or Kubernetes context mismatch.
- Missing resource owner or change approval.
- Risk of production impact.
- Missing backup or data protection.
- Unknown disk/PVC reclaim policy.
- Budget or quota constraints.
- Missing security authorization for access changes.

## 4. Lab 1 — Verify Azure identity and AKS cluster baseline

Use the existing private IPv4 AKS Standard environment from [Chapter 081](081-azure-aks-architecture-and-provisioning.md). In a fresh PowerShell session complete sections 3–6 and 11 there, skipping creation. Keep the same isolated kubeconfig, helpers and approved account. The hands-on exercises require the Linux user pool named `apps`. Only sections 7, 9 and 19 change cluster resources.

```powershell
Confirm-Ch081Target
Invoke-Ch081Kube auth whoami
$aks = Get-Ch081Cluster
$aksId = $aks.id
$aks | Select-Object -Property @('id','currentKubernetesVersion','provisioningState','nodeResourceGroup','networkProfile','apiServerAccessProfile')
Invoke-Ch081Kube cluster-info
Invoke-Ch081Kube get nodes -o wide
Invoke-Ch081Kube get pods -A -o wide
$apis = Invoke-Ch081Kube api-resources -o name
```

Compare the tenant, subscription, resource ID, private API endpoint, user and groups to the charter. Stop on a mismatch or failed command. Record unavailable evidence as Not run. Retain only sanitized output in the restricted incident record.

## 5. Lab 2 — Inventory node pools and autoscaling

```powershell
$pools = Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster | ConvertFrom-Json
$pools | Select-Object -Property @('name','mode','count','vmSize','enableAutoScaling','minCount','maxCount','availabilityZones','vnetSubnetId','podSubnetId','maxPods','upgradeSettings')
Invoke-Ch081Kube get nodes -L 'kubernetes.azure.com/agentpool,topology.kubernetes.io/zone,kubernetes.azure.com/mode'
Invoke-Ch081Kube describe nodes
if ($apis -contains 'nodes.metrics.k8s.io') { Invoke-Ch081Kube top nodes }
Invoke-Ch081Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch081Kube get pdb -A
```

Use [Chapter 082](082-aks-node-pools-and-autoscaling.md) to compare requests with each eligible node’s allocatable capacity. The resource metrics API reports current usage. For an unassigned Pod inspect FailedScheduling and autoscaler decisions. For an assigned Pod inspect sandbox, image and volume events. Compare registered nodes with Azure provisioning results to catch workers that never joined.

**Capacity decision.** At four of four workers, assume each has 600m CPU, 1 GiB and four Pod slots free after existing requests. A 500m, 256 MiB replica fits once per worker. Six incoming replicas leave two unscheduled even before zone constraints. Pause optional batch demand and check quota, subnet space and SKU availability before proposing a higher maximum.

### Capacity worksheet

```text
System pool count/SKU/zones:
User pool count/SKU/zones:
Autoscaler min/max:
Spot pool strategy:
CPU/memory requested and allocatable:
DaemonSet/system overhead:
Subnet free IPs / CNI mode:
VM quota and surge headroom:
Max Pods per node:
Node image/OS:
Monthly compute budget:
```

**Expected:** a specific capacity bottleneck and mitigation owner, not only average CPU utilization.

## 6. Lab 3 — Validate Azure CNI, VNet and CoreDNS

```powershell
$aks.networkProfile
$subnets = foreach ($pool in $pools) {
    $pool.vnetSubnetId
    $pool.podSubnetId
}
foreach ($id in ($subnets | Where-Object { $_ } | Sort-Object -Unique)) {
    if (!$id.StartsWith("/subscriptions/$subscription/", [StringComparison]::OrdinalIgnoreCase)) { throw 'Check network ownership' }
    Invoke-Ch081Azure network vnet subnet show --ids $id --query '{Id:id,Prefix:addressPrefix,Prefixes:addressPrefixes,NSG:networkSecurityGroup.id,Route:routeTable.id}'
}
Invoke-Ch081Kube -n kube-system get deployment coredns
Invoke-Ch081Kube -n kube-system get service kube-dns
Invoke-Ch081Kube -n kube-system get pods -o wide
Invoke-Ch081Kube get networkpolicies -A
```

Trace missing subnet IDs through the network owner. Check effective routes and NIC rules. For example, three system nodes, twelve user nodes and two simultaneous surge nodes need 17 IPv4 Overlay /24 blocks. A /20 has only 16. A /19 has 32. Check node subnet addresses separately, including Azure reservations and other consumers. With a separate Pod subnet, use its actual allocation mode. Verify network policy with approved allowed and denied clients as in [Chapter 083](083-aks-networking-load-balancing-and-storage.md).

### Network acceptance

1. Node subnet and Pod CIDR capacity documented.
2. CNI/dataplane health confirmed.
3. CoreDNS healthy and available.
4. Service endpoints reflect ready Pods.
5. NSGs/UDRs/egress ownership identified.
6. Private DNS and ExpressRoute/VPN path documented.
7. NetworkPolicy enforcement actually verified.

**Expected:** network dependency map and any connectivity gaps.

## 7. Lab 4 — Deploy a disposable staging application

Use an exclusive new namespace with no concurrent editors. Review the files locally and use approved immutable BusyBox digests with the required applets throughout. Verify node placement, namespace creation, Pod execution permissions and budget. Save `ch085-app.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch085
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
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch085-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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
  namespace: ch085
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
$labUid = Invoke-Ch081Kube create namespace ch085 -o 'jsonpath={.metadata.uid}'
$ids = @{}
function Confirm-Ch085Lab {
    Confirm-Ch081Target
    $uid = Invoke-Ch081Kube get namespace ch085 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $uid -cne $labUid) { throw 'Namespace changed' }
}
function New-Ch085Objects($file, $names) {
    Confirm-Ch085Lab
    Invoke-Ch081Kube -n ch085 create '--dry-run=server' -f $file
    $records = Invoke-Ch081Kube -n ch085 create -f $file -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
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
function Remove-Ch085Object($name) {
    Confirm-Ch085Lab
    $uid = Invoke-Ch081Kube -n ch085 get $name -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$name]) { throw 'Object changed' }
    Invoke-Ch081Kube -n ch085 delete $name '--timeout=120s' '--cascade=foreground'
}
New-Ch085Objects '.\ch085-app.yaml' @('deployment/web','service/web')
Invoke-Ch081Kube -n ch085 rollout status deployment/web '--timeout=180s'
Invoke-Ch081Kube -n ch085 get pods -o wide
Invoke-Ch081Kube -n ch085 get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
```

Expect two Ready Pods and two distinct ready backend IPs on port 8080. In this IPv4 lab use one web Pod as the client and the other as the direct backend. Inspect both Pods before running the checks.

```powershell
function Get-Ch085Backends {
    Confirm-Ch085Lab
    $svc = Invoke-Ch081Kube -n ch085 get service/web -o json | ConvertFrom-Json -ErrorAction Stop
    if ($svc.metadata.uid -cne $ids['service/web'] -or $svc.metadata.deletionTimestamp -or
        $svc.spec.type -ne 'ClusterIP') { throw 'Service changed' }
    $pods = Invoke-Ch081Kube -n ch085 get pods -l 'app=web' -o json | ConvertFrom-Json -ErrorAction Stop
    $targets = @{}
    foreach ($p in $pods.items) {
        $ready = @($p.status.conditions | Where-Object type -eq Ready)
        if (!$p.metadata.uid -or !$p.status.podIP -or $p.metadata.deletionTimestamp -or
            $ready.Count -ne 1 -or $ready[0].status -ne 'True') { throw 'Check backend readiness' }
        $targets[$p.status.podIP] = $p.metadata.uid
    }
    if ($pods.items.Count -ne 2 -or $targets.Count -ne 2) { throw 'Check Pod count and IPs' }
    $slices = Invoke-Ch081Kube -n ch085 get endpointslices -l 'kubernetes.io/service-name=web' -o json | ConvertFrom-Json -ErrorAction Stop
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
$pods = Get-Ch085Backends
$client = $pods.items[0].metadata.name
$backend = $pods.items[1].status.podIP
$vip = Invoke-Ch081Kube -n ch085 get service/web -o 'jsonpath={.spec.clusterIP}'
if (!$client -or !$backend -or !$vip) { throw 'Check addresses' }
foreach ($url in @("http://${backend}:8080/","http://$vip/","http://web/")) {
    $reply = Invoke-Ch081Kube -n ch085 exec $client -c web '--' wget -T 5 -qO- $url
    if (@($reply).Count -ne 1 -or $reply -cne 'ch085-ok') { throw "Unexpected response from $url" }
    "$url returned $reply"
}
$after = Get-Ch085Backends
$initialPairs = @($pods.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
$finalPairs = @($after.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
if (Compare-Object $initialPairs $finalPairs) { throw 'Backend identity changed during probes' }
```

If direct access fails, inspect the listener, Pod path and policies. If only direct access works, inspect the Service mapping and dataplane. If only the name fails, test DNS. The first failure stops the loop. Record later checks as untested. This ClusterIP test creates no Azure load balancer and cannot prove balanced traffic or corporate access. Reconcile partial runs with the owner. Never adopt an existing namespace.

## 8. Lab 5 — Review Azure Load Balancer and ingress

```powershell
Invoke-Ch081Kube get services -A
Invoke-Ch081Kube get ingressclasses
Invoke-Ch081Kube get ingress -A
foreach ($kind in @('gatewayclasses','gateways','httproutes')) {
    $api = "$kind.gateway.networking.k8s.io"
    if ($apis -contains $api) { Invoke-Ch081Kube get $api -A }
}
```

Discovery only establishes which APIs are served. Check the controller, Gateway readiness, route acceptance and backend references where present. The Service EXTERNAL-IP column can display a private frontend. Match the address and listener to the intended resource.

For an existing authorized listener compare DNS, TCP, TLS and the same synthetic request from the corporate network and a VNet client. If the VNet succeeds but corporate TCP fails, check ExpressRoute advertisements, return routes, firewalls and NSGs. If HTTP fails from both, compare gateway logs, health probes and EndpointSlices. If there is no listener, mark live ingress Not run.

### Ingress acceptance

- Internal/public exposure approved.
- Azure Load Balancer or Application Gateway ownership.
- TLS and certificate renewal.
- DNS/private DNS correctness.
- Health probes and ready endpoints.
- NSG/UDR/ExpressRoute path.
- WAF where required.
- Metrics for 4xx/5xx and unhealthy targets.
- Resource tags and cost ownership.

**Expected:** an ingress architecture and reachability checklist. No new billable load balancer is required for the capstone.

## 9. Lab 6 — Validate Azure Disk CSI and data integrity

```powershell
Invoke-Ch081Kube get csidrivers
Invoke-Ch081Kube get storageclasses -o yaml
Invoke-Ch081Kube get pv
Invoke-Ch081Kube get pvc -A
if ($apis -contains 'volumesnapshotclasses.snapshot.storage.k8s.io') {
    Invoke-Ch081Kube get volumesnapshotclasses.snapshot.storage.k8s.io
}
```

**Optional billable lab after section 7.** Use a fresh dynamically provisioned disk in the AKS node resource group. Review the actual class, SKU, encryption, topology, cost and disposal authority before starting. If a different class is approved, replace `managed-csi` in both the manifest and check. Never use a production claim. Save `ch085-write.yaml`.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: data
  namespace: ch085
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
  namespace: ch085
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
          printf 'ch085-aks-data-checkpoint\n' > /data/checkpoint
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

Save `ch085-read.yaml`. The reader mounts the claim read-only and cannot manufacture a missing checkpoint.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: reader
  namespace: ch085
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
$expectedHash = '65a1951bc2225d590a3ac34e302e97bdf5dfe8ba132e1789e27b8a6d256290df'
function Test-Ch085Data($pod) {
    Confirm-Ch085Lab
    Invoke-Ch081Kube -n ch085 wait '--for=jsonpath={.status.phase}=Succeeded' $pod '--timeout=300s'
    $job = Invoke-Ch081Kube -n ch085 get $pod -o json | ConvertFrom-Json -ErrorAction Stop
    $check = @($job.status.containerStatuses | Where-Object name -eq check)
    if (!$ids[$pod] -or $job.metadata.uid -cne $ids[$pod] -or $job.metadata.deletionTimestamp -or
        $job.status.phase -ne 'Succeeded' -or $check.Count -ne 1 -or
        $check[0].restartCount -ne 0 -or $check[0].state.terminated.exitCode -ne 0) {
        throw 'Verify the completed checkpoint container'
    }
    $line = Invoke-Ch081Kube -n ch085 logs $pod -c check
    $observedUid = Invoke-Ch081Kube -n ch085 get $pod -o 'jsonpath={.metadata.uid}'
    if (!$ids[$pod] -or $observedUid -cne $ids[$pod]) { throw 'Checkpoint Pod changed' }
    if (@($line).Count -ne 1 -or $line -cnotmatch "^$expectedHash\s+/data/checkpoint$") { throw 'Checkpoint mismatch' }
    $line
}
New-Ch085Objects '.\ch085-write.yaml' @('pvc/data','pod/writer')
Test-Ch085Data 'pod/writer'
$claim = Invoke-Ch081Kube -n ch085 get pvc/data -o json | ConvertFrom-Json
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
Invoke-Ch081Kube -n ch085 get pod/writer -o wide
```

Record the disk ID and unique ID, PV UID, node and zone. Verify they belong to this run. After removing the completed writer, verify the same claim before starting the reader.

```powershell
Remove-Ch085Object 'pod/writer'
function Confirm-Ch085Binding {
    Confirm-Ch085Lab
    $check = Invoke-Ch081Kube -n ch085 get pvc/data -o json | ConvertFrom-Json
    $livePv = Invoke-Ch081Kube get pv $pvName -o json | ConvertFrom-Json
    if ($livePv.status.phase -ne 'Bound' -or $livePv.spec.persistentVolumeReclaimPolicy -ne 'Delete' -or
        $check.spec.storageClassName -cne $scName -or $livePv.spec.storageClassName -cne $scName -or
        $livePv.spec.claimRef.name -cne 'data' -or $livePv.spec.claimRef.namespace -cne 'ch085' -or
        $check.metadata.uid -cne $ids['pvc/data'] -or $check.spec.volumeName -cne $pvName -or
        $check.metadata.deletionTimestamp -or $check.status.phase -ne 'Bound' -or
        $livePv.metadata.uid -cne $pv.metadata.uid -or $livePv.metadata.deletionTimestamp -or
        $livePv.spec.claimRef.uid -cne $check.metadata.uid -or $livePv.spec.csi.driver -cne 'disk.csi.azure.com' -or
        $livePv.spec.csi.volumeHandle -cne $diskId) { throw 'Storage binding changed' }
    $liveDisk = Invoke-Ch081Azure disk show --ids $diskId | ConvertFrom-Json
    if (!$disk.uniqueId -or $liveDisk.uniqueId -ne $disk.uniqueId) { throw 'Disk replaced' }
}
Confirm-Ch085Binding
New-Ch085Objects '.\ch085-read.yaml' @('pod/reader')
Test-Ch085Data 'pod/reader'
Confirm-Ch085Binding
Invoke-Ch081Kube -n ch085 get pod/reader -o wide
```

Both hashes must match the known fixture including its final LF. This demonstrates persistence across Pod replacement. The reader may use the same node. Require separate evidence for detach and reattach, cross-zone recovery and database restore. A failed wait or expired Pod leaves the disk billable. Preserve events and reconcile partial runs before cleanup.

## 10. Lab 7 — Audit Entra, Azure RBAC and workload identity

```powershell
$reviewNs = Read-Host 'Approved existing application namespace'
if (!$reviewNs -or $reviewNs -notmatch '^[a-z0-9]([-a-z0-9]*[a-z0-9])?$') { throw 'Check namespace' }
Invoke-Ch081Kube get namespace $reviewNs
$aks | Select-Object -Property @('aadProfile','disableLocalAccounts','identity','identityProfile','oidcIssuerProfile','securityProfile')
Invoke-Ch081Azure role assignment list --scope $aksId --include-inherited
Invoke-Ch081Kube get clusterrolebindings
Invoke-Ch081Kube get rolebindings -A
Invoke-Ch081Kube get serviceaccounts -A
```

Follow [Chapter 084](084-aks-identity-security-monitoring-and-upgrades.md) sections 4 and 6 for one approved application namespace. Record the management role for credential retrieval separately from Kubernetes data access. Review inherited grants, namespace scopes, group membership and native bindings. For workload access match the Pod label, service account client ID, issuer, subject and audience. Confirm the effective identity using a synthetic allowed operation and a denied control. Record sanitized results without tokens or secret values.

### Security acceptance

- Human operators use approved Entra groups.
- Azure RBAC and Kubernetes authorization model understood.
- Cluster-admin and break-glass access controlled.
- Workload Identity federation configured where required.
- Static service principal secrets minimized.
- Key Vault access least privilege.
- Audit evidence for elevated changes available.
- Pod Security and network isolation validated.

**Expected:** principal-to-role matrix and security remediation owners.

## 11. Lab 8 — Review Key Vault and secrets controls

```powershell
$aks.addonProfiles.azureKeyvaultSecretsProvider
Invoke-Ch081Kube get csidrivers
foreach ($kind in @('secretproviderclasses','secretproviderclasspodstatuses')) {
    $api = "$kind.secrets-store.csi.x-k8s.io"
    if ($apis -contains $api) { Invoke-Ch081Kube -n $reviewNs get $api -o name }
}
```

Use the application namespace selected in section 10. For SDK-based access verify which credential is selected. For CSI delivery correlate mount events and the provider’s observed version with application reload evidence. For a rotated staging fixture, verify file consumers reopen the mount. A subPath mount misses automatic refresh. Environment variables from synced Secrets require Pod replacement. Record the time to adoption and the fallback owner.

### Key Vault acceptance

1. Managed identity permissions scoped to required secrets.
2. Private endpoint and DNS connectivity validated where used.
3. Rotation and application reload behavior documented.
4. No secret material in source code or logs.
5. Access failure alerts and audit events configured.
6. Recovery owner and escalation identified.

## 12. Lab 9 — Build monitoring and incident response scorecard

```powershell
Invoke-Ch081Azure monitor diagnostic-settings list --resource $aksId
Invoke-Ch081Azure monitor activity-log list --resource-id $aksId --offset 24h --max-events 20 --query '[].{When:eventTimestamp,Action:operationName.value,Result:status.value,Correlation:correlationId}'
Invoke-Ch081Kube get nodes
Invoke-Ch081Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch081Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

The management event sample is scoped to the cluster resource. Inspect node resource group operations separately for compute failures. Confirm diagnostic delivery at the destination with a known timestamp and verb. The kube-audit-admin category excludes get and list requests. Use kube-audit when read coverage is required. Verify actual metric samples, missing-data alarms and alert delivery to the on-call team.

**Worked SLO.** In ten minutes, 60 failures among 30,000 eligible requests give 99.8% success. At a 99.9% objective the error budget is burning at twice the allowed rate. Define eligible requests and failure classes before counting. A zero denominator means no traffic or missing evidence.

### Observability scorecard

| Domain | Signal | Typical owner |
|---|---|---|
| Application | Error rate, latency, availability | App/SRE |
| Nodes | Ready, pressure, VMSS health | Platform |
| Scheduling | Pending duration, autoscaler limits | Platform |
| Network | CoreDNS, CNI, ingress health | Network |
| Storage | PVC Pending, CSI attach failures | DBRE |
| Identity | Authorization failures, role changes | Security |
| Cost | VMSS, disks, NAT, monitoring | FinOps |

**Expected:** each critical signal has a dashboard, alert threshold, on-call owner and runbook.

## 13. Lab 10 — Multi-layer AKS incident simulation

**Tabletop injects — no destructive changes:**

| Inject | Expected diagnosis |
|---|---|
| User pool max reached | Autoscaler bounds and quota |
| Pods Pending with free CPU | Taints, requests, topology or IP capacity |
| Internal LB unreachable | NSG, UDR, peering, ExpressRoute |
| DNS resolves but HTTP fails | Endpoint health and network path |
| Unassigned Pod with volume affinity conflict | Compare PV affinity with eligible zones |
| Assigned Pod with FailedAttachVolume | Inspect prior attachment, disk limits and CSI errors |
| Pod cannot access Key Vault | Workload Identity and permissions |
| Admission webhook rejects workloads | Certificate, policy or version |
| Audit logs missing | AKS diagnostic settings |

### Incident workflow

1. Declare severity and start UTC timeline.
2. Capture customer symptoms and application SLIs.
3. Confirm Azure identity and cluster context.
4. Separate scheduling, network, storage and identity symptoms.
5. Use reversible, scoped remediations only.
6. Validate application recovery and data integrity.
7. Record RCA, contributing factors and preventive actions.

### Worked decision log

These are simulated UTC times. Use a separate row for each dependency and retain the evidence that would disprove the initial diagnosis.

| Time | Observation | Decision |
|---|---|---|
| 09:00 | Batch demand starts and application errors rise | Start the incident clock and compare request traces with baseline |
| 09:04 | Alert arrives. The apps pool is at its maximum with insufficient requested CPU headroom | Pause optional submissions. Check quota and subnet capacity before expanding |
| 09:09 | Internal requests succeed but corporate TCP fails | Keep the network investigation open and verify the return route |
| 09:15 | A zonal PV has no eligible worker | Restore compatible capacity. Require writer fencing before failover |
| 09:21–09:26 | Corporate and internal transactions remain healthy for five minutes, database checks pass | Declare confirmed restoration at 09:26 under the example rule |

Detection took four minutes and confirmed restoration took 26 minutes. Both meet the example time targets. This demonstrates the calculation only. Retain the actual error trace, route evidence, data integrity result and unresolved risks before assigning a production cause.

## 14. Lab 11 — AKS upgrade and maintenance readiness

```powershell
Confirm-Ch081Target
$aks = Get-Ch081Cluster
$aks.autoUpgradeProfile
Invoke-Ch081Azure aks get-upgrades -g $resourceGroup -n $cluster
$currentPools = Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster | ConvertFrom-Json
foreach ($pool in $currentPools) {
    Invoke-Ch081Azure aks nodepool get-upgrades -g $resourceGroup --cluster-name $cluster --nodepool-name $pool.name
}
Invoke-Ch081Kube get pdb -A
Invoke-Ch081Kube get apiservices
Invoke-Ch081Kube get crds
```

Use the cluster’s offered target. Advance supported non-LTS clusters one minor at a time. For LTS, verify an explicitly offered transition and version skew. Rehearse the control plane first, check admission and authentication, then advance a canary pool where supported. Stop further expansion on blocked evictions, failed synthetic requests, lost quorum or excessive replica lag.

### Upgrade gates

- Supported Kubernetes target and deprecated API review.
- CNI, CSI, ingress and admission webhook compatibility.
- Node pool OS/image and version strategy.
- PDB and max surge capacity.
- Azure VM quota and subnet IP headroom.
- Valid application/database backups.
- Monitoring and synthetic tests.
- Approved change window and communication plan.
- Recovery plan acknowledging control-plane downgrade limitations.

Record completion time for each pool. The AKS node pool rollback feature has a seven-day window after upgrade completion and requires an eligible recorded previous version. Verify channel settings, capacity and concurrent operations using Chapter 084 section 13. It cannot revert the control plane, data or unrelated configuration. Prepare a forward fix or tested replacement cluster. This exercise performs no upgrade or rollback.

## 15. Lab 12 — DR, backup and cost readiness

### Disaster recovery checklist

1. Confirm application-consistent backups.
2. Verify Azure Disk/Files recovery methods and retention.
3. Confirm Azure Backup or other approved backup tooling.
4. Validate cross-region Key Vault, identity and image dependencies.
5. Document VNet, private DNS and ingress recovery.
6. Define database writer fencing and cutover authority.
7. Specify RPO/RTO targets and evidence from drills.
8. Test restores in a separate approved staging environment.

**Recovery decision.** In a separate example, an outage begins at 14:00 UTC. The latest verified recoverable commit is 13:56 and validated service returns at 14:24. Potential data loss is four minutes, meeting a five-minute RPO. Recovery takes 24 minutes, missing a 20-minute RTO. Record a failed recovery-time objective even if the broader incident target was met.

### Cost worksheet

```text
AKS cluster tier/control-plane charges:
System/user VMSS compute:
Spot capacity:
Azure Disk/Files and snapshots:
Load Balancer/Application Gateway:
NAT Gateway and outbound transfer:
Azure Monitor/Log Analytics:
Key Vault/private endpoints:
Backup and DR retention:
Upgrade surge headroom:
Budget and owner:
```

For example, two extra workers for 90 minutes plus one separate surge worker for 30 minutes add 3.5 VM-hours. Multiply duration by the applicable SKU rates. Count Spot usage once and include retained disks, logs and snapshots. Reconcile against billing after cleanup.

## 16. Lab 13 — Final operational handover and acceptance

### Handover template

```text
Subscription / tenant / cluster:
Resource group / node resource group:
Architecture and VNet diagram:
Node pools / autoscaler bounds:
Subnet and Pod IP capacity:
Ingress/LB and DNS ownership:
StorageClasses, PVs and backup inventory:
Entra / Azure RBAC / workload identity matrix:
Diagnostic logs and monitoring dashboards:
Application SLIs and SLO evidence:
Incident timeline and response actions:
Upgrade compatibility and maintenance plan:
DR RPO/RTO and exercise status:
Cost forecast and budget:
Known risks, owners and due dates:
On-call and escalation:
Independent technical reviewer:
Overall outcome: Pass / Fail / Not run
```

### Scoring rubric

| Domain | Weight |
|---|---:|
| Cluster identity and architecture | 10% |
| Node pools, autoscaling and capacity | 15% |
| Networking and ingress | 15% |
| Storage and data integrity | 15% |
| Identity and security | 15% |
| Monitoring and incident response | 15% |
| Upgrades, DR and cost readiness | 15% |

Record UTC time, scope, owner, expected result, observed result and a restricted evidence link per check. Award a domain its weight only when every required check passes. Report the total out of 100 without redistributing points for skipped checks.

- **Fail** if any required check fails, including a critical integrity or authorization control.
- **Not run** if no check failed but required evidence is missing.
- **Pass** only when all required checks pass in all seven domains.

For example, six passing domains and an untested storage domain score 85/100 with an overall Not run. The same score with a failed storage checksum means Fail. A tabletop can satisfy a planning check only. Runtime validation and independent review remain separate publication gates.

## 17. Production operations runbooks

### A. Pods Pending after peak load

1. Inspect scheduler Events and Pod resource requests.
2. Check node pool autoscaler min/max and node health.
3. Review Azure VM quota and regional SKU capacity.
4. Check subnet/Pod IP headroom.
5. Review taints, affinity and volume topology. Check PDBs separately for eviction and drain blockers.
6. Apply approved scaling or scheduling changes.
7. Verify SLO and cost recovery.

### B. Internal LoadBalancer unreachable

1. Confirm Service frontend IP and backend endpoints.
2. Check Azure LB probes and target health.
3. Validate NSGs, UDRs, DNS and ExpressRoute path.
4. Verify ingress/controller configuration.
5. Run approved client connectivity tests.
6. Confirm application recovery.

### C. Azure Disk attach failure

1. Inspect PVC/PV and Pod Events.
2. Distinguish a zonal disk from a zone-redundant disk. Inspect PV affinity and scheduler events before assuming an AZ conflict.
3. For an assigned node inspect VolumeAttachment, CSI errors, disk limits and Azure permissions. For FailedMount check the node plugin and filesystem.
4. Avoid force-detaching active stateful disks.
5. Use approved rescheduling/recovery.
6. Validate filesystem and database integrity.

### D. Key Vault authorization failure

1. Verify Pod service account and workload identity.
2. Inspect federation issuer/subject/audience.
3. Confirm managed identity and Key Vault permissions.
4. Check private endpoint/DNS/network.
5. Review audit events and CSI/provider logs.
6. Restore access using least privilege.

## 18. Troubleshooting matrix

| Symptom | Likely domain | Investigation |
|---|---|---|
| API access denied | Entra/RBAC | kubelogin, role assignments |
| Pods Pending | Scheduling/autoscaler | Events, node pools |
| Nodes NotReady | VMSS/CNI/bootstrap | Node conditions, Azure operations |
| DNS timeouts | CoreDNS/VNet | DNS logs, NSGs, routes |
| Internal LB unreachable | Network path | LB, UDR, ExpressRoute |
| PVC Pending | Delayed binding, quota or CSI | Consumer scheduling and PVC events |
| Disk attach conflict | Previous attachment or node limit | VolumeAttachment and Azure disk state |
| Key Vault AccessDenied | Workload identity | Federation, roles |
| Upgrade stalled | PDB/quota/webhook | AKS status, Events |
| Unexpected cost | VMSS/disks/egress/logs | Azure Cost Management |

## 19. Cleanup and safety

Save the evidence and confirm exclusive ownership in the same session. Stop on unexpected objects, changed identities or concurrent edits. The UID checks cannot prevent a simultaneous replacement. For a partial run, reconcile the actual inventory with the owner before removing anything.

```powershell
Confirm-Ch085Lab
Invoke-Ch081Kube -n ch085 get 'deployments,pods,services,pvc,ingresses' -o wide
```

Only for a successful section 9 run, confirm that no other consumer or recovery dependency exists. The Delete reclaim policy authorizes the storage controller to remove the Azure disk when the claim is released. Run only with explicit disposal approval.

```powershell
Confirm-Ch085Lab
$now = Invoke-Ch081Kube -n ch085 get pvc/data -o json | ConvertFrom-Json
$bound = Invoke-Ch081Kube get pv $pvName -o json | ConvertFrom-Json
if ($now.metadata.deletionTimestamp -or $bound.metadata.deletionTimestamp -or $bound.spec.csi.driver -cne 'disk.csi.azure.com' -or !$diskId -or !$pv.metadata.uid -or $now.metadata.uid -cne $ids['pvc/data'] -or $now.spec.volumeName -cne $pvName -or $bound.metadata.uid -cne $pv.metadata.uid -or $bound.spec.claimRef.uid -cne $now.metadata.uid -or $bound.spec.csi.volumeHandle -ne $diskId -or $bound.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Storage mismatch' }
$liveDisk = Invoke-Ch081Azure disk show --ids $diskId | ConvertFrom-Json
if (!$disk.uniqueId -or $liveDisk.uniqueId -ne $disk.uniqueId) { throw 'Disk replaced' }
if ((Read-Host 'Enter approved disposable disk resource ID') -ine $diskId) { throw 'Cancelled' }
Remove-Ch085Object 'pod/reader'
$inventory = Invoke-Ch081Kube -n ch085 get pods -o json | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $inventory.items) { throw 'Cannot confirm claim consumers' }
foreach ($item in $inventory.items) {
    if ($item.spec.volumes | Where-Object { $_.persistentVolumeClaim.claimName -ceq 'data' }) {
        throw 'Another Pod uses this claim. Stop and reconcile ownership.'
    }
}
Confirm-Ch085Binding
Remove-Ch085Object 'pvc/data'
Invoke-Ch081Kube get pv $pvName '--ignore-not-found'
Invoke-Ch081Azure disk list -g $aks.nodeResourceGroup --query '[].{Id:id,Unique:uniqueId}'
```

After reconciliation verify the PV is absent and the recorded disk is missing from a successful inventory. A failed query is inconclusive. Investigate residual charges with the storage owner. Never strip finalizers. Remove the application independently after reviewing the inventory.

```powershell
Remove-Ch085Object 'service/web'
Remove-Ch085Object 'deployment/web'
Invoke-Ch081Kube -n ch085 get 'deployments,pods,services,pvc'
```

Leave namespace retirement to the owner after full inventory. Retire the dedicated kubeconfig under workstation policy. Preserve shared networking, Azure Files, snapshots and backups.

## 20. Capstone acceptance checklist

- [ ] Exercise charter, owners, budget and stop conditions approved.
- [ ] Subscription, tenant, cluster and kubeconfig verified.
- [ ] Node pools and autoscaling inventory completed.
- [ ] Subnet/Pod IP capacity and quota reviewed.
- [ ] CNI, CoreDNS and Services inspected.
- [ ] Disposable application smoke test completed or marked Not run.
- [ ] Load balancer/ingress architecture reviewed.
- [ ] Writer and read-only reader hashes confirmed or marked Not run.
- [ ] Entra, Azure RBAC and workload identity audited.
- [ ] Key Vault secrets delivery and rotation assessed.
- [ ] Diagnostics, dashboards, alerts and SLOs reviewed.
- [ ] Multi-layer incident tabletop documented.
- [ ] Upgrade compatibility and recovery constraints documented.
- [ ] DR readiness and cost ownership assessed.
- [ ] Handover report, score and remediation owners recorded.
- [ ] Lab resources and residual costs reconciled or marked Not run.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Part 17 review milestone.** Chapters 081–085 have received a first content review. Runtime validation and independent technical review remain pending.

## 21. References

- [Azure Kubernetes Service Documentation](https://learn.microsoft.com/en-us/azure/aks/)
- [AKS Best Practices](https://learn.microsoft.com/en-us/azure/aks/best-practices)
- [AKS Node Pools](https://learn.microsoft.com/en-us/azure/aks/create-node-pools)
- [AKS Cluster Autoscaler](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler)
- [AKS Networking](https://learn.microsoft.com/en-us/azure/aks/concepts-network)
- [AKS Internal Load Balancer](https://learn.microsoft.com/en-us/azure/aks/internal-lb)
- [AKS Storage](https://learn.microsoft.com/en-us/azure/aks/concepts-storage)
- [AKS Microsoft Entra](https://learn.microsoft.com/en-us/azure/aks/entra-id-control-plane-authentication)
- [AKS Workload Identity](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [AKS Monitoring](https://learn.microsoft.com/en-us/azure/aks/monitor-aks)
- [AKS control-plane-only upgrade](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane)
- [AKS Key Vault Secrets Store CSI](https://learn.microsoft.com/en-us/azure/aks/csi-secrets-store-driver)
- [AKS address planning](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ip-address-planning)
- [Node pool rollback](https://learn.microsoft.com/en-us/azure/aks/roll-back-node-pool-version)
- [Azure Disk provisioning](https://learn.microsoft.com/en-us/azure/aks/create-volume-azure-disk)
- [Key Vault rotation](https://learn.microsoft.com/en-us/azure/aks/csi-secrets-store-configuration-options)
- [AKS authorization](https://learn.microsoft.com/en-us/azure/aks/concepts-cluster-authorization)
- [Autoscaler behavior](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler-overview)
- [Managed disk redundancy](https://learn.microsoft.com/en-us/azure/virtual-machines/disks-redundancy)
- [StorageClass binding](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Pod disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)

---

[← Previous · 084](084-aks-identity-security-monitoring-and-upgrades.md) · [Chapter index](../README.md) · [Next · Chapter 086 — Google GKE Architecture, Control Plane and Cluster Provisioning →](086-google-gke-architecture-control-plane-and-cluster-provisioning.md)
