# Chapter 088 — GKE Networking, VPC-Native Clusters, Load Balancing and Storage

**Track:** Kubernetes Administration · **Part 18 — Google Kubernetes Engine**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, GKE platform, Google Cloud networking and storage engineers  
**Prerequisites:** Chapters 026–030, 036–040, 086–087; Google Cloud CLI, gke-gcloud-auth-plugin, kubectl, Windows PowerShell; approved staging project

## 1. Incident scenario and objectives

A GKE application reports intermittent HTTP 503 responses. New Pods remain Pending and a node pool fails to grow. Treat these as separate observations until events explain the link. An internal load balancer cannot be reached from an on-premises client despite successful DNS resolution. A stateful workload remains Pending after its Persistent Disk volume was provisioned in a different zone from eligible nodes.

**Mission:** inspect VPC-native networking, diagnose Pod and Service routing, review Google Cloud load balancers and Gateway/Ingress, validate CSI storage, and deliver safe production runbooks and acceptance evidence.

**Safety:** changing VPC routes, firewall policies, load balancers, IP allocations, StorageClasses or persistent volumes can cause outages or charges. Use read-only inspection by default; apply manifests only in an approved staging cluster. Never force-detach an active database disk.

### Learning outcomes

1. Explain GKE VPC-native alias IP networking.
2. Plan node, Pod and Service address space.
3. Diagnose kube-dns or Cloud DNS and Service EndpointSlices.
4. Compare ClusterIP, LoadBalancer, Ingress and Gateway API.
5. Review internal/external Google Cloud load balancing and health checks.
6. Trace VPC firewall, Cloud NAT, Private Google Access and hybrid connectivity.
7. Validate NetworkPolicy enforcement on the configured dataplane.
8. Understand Persistent Disk CSI and Filestore CSI.
9. Diagnose volume binding, topology and mount failures.
10. Produce operational network/storage readiness evidence.

## 2. Reference architecture

| Request | What handles traffic | What to inspect |
|---|---|---|
| In-cluster HTTP | DNS returns a ClusterIP for a normal Service. The dataplane selects a backend Pod and maps the port. | Service selector, EndpointSlice addresses and conditions, listener |
| L4 passthrough load balancer | A forwarding rule delivers packets to eligible nodes. Service routing selects a Pod. | Frontend, node health, traffic policy and firewall |
| GKE HTTP(S) Ingress or Gateway | A Google Cloud proxy matches routes and sends requests to configured backends, often Pod IPs in network endpoint groups (NEGs). | Route status, certificates, backend health and access logs |
| Storage | The CSI driver provisions or mounts a disk or Filestore share for the Pod. | Claim, volume, topology, mount events and cloud resource |

EndpointSlices describe backends. Ingress and Gateway objects configure controllers. None of these API objects forwards packets itself.

In an IPv4 VPC-native cluster, nodes draw from the subnet primary range and Pods use alias IPs from secondary ranges. For single-stack IPv6, GKE allocates node and Pod subranges directly from the subnet CIDR without alias ranges. Confirm the IP family before investigating secondary-range exhaustion.

IPv4 Service VIPs can use a separate secondary range or a GKE-managed range. By default new Autopilot clusters from 1.27 and Standard clusters from 1.29 use the GKE-managed 34.118.224.0/20 range unless configured otherwise. Check the actual allocation policy before reserving subnet space.

## 3. Lab 1 — Verify project, cluster and identity

Use [Chapter 086](086-google-gke-architecture-control-plane-and-cluster-provisioning.md) sections 3, 4, 8 and 12 in one fresh PowerShell session against an approved existing private regional IPv4 VPC-native staging cluster. Skip provisioning. Keep the account, project, region, cluster ID and dedicated kubeconfig fixed throughout. The wrappers stop on command failure. Recheck identity after interruptions. Treat access errors as unknown and restrict saved output to sanitized evidence.

```powershell
Confirm-Ch086Operator
$gke = Get-Ch086Cluster
$auto = $gke.autopilot.enabled -eq $true
$apis = Invoke-Ch086Kube api-resources -o name
Invoke-Ch086Cloud container clusters describe $cluster --location $region '--format=yaml(network,subnetwork,ipAllocationPolicy,privateClusterConfig,networkPolicy,networkConfig,dnsConfig)'
Invoke-Ch086Kube get nodes -o wide
```

**Stop if** project, principal or Kubernetes context is not approved. Skip any exercise outside the approved scope. Record omitted checks as untested.

**Expected:** network, subnet, Pod/Service ranges, dataplane and endpoint access captured.

## 4. Lab 2 — Inventory VPC, subnet and secondary ranges

Run this block only after confirming that the network and subnet belong to the cluster project. For Shared VPC, have the host project owner supply the matching inventory using full resource paths. Include effective firewall policies and dynamic routes separately. These lists alone cannot establish reachability.

```powershell
$vpc = ($gke.network -split '/')[-1]
$subnet = ($gke.subnetwork -split '/')[-1]
if (!$vpc -or !$subnet) { throw 'Verify network ownership' }
Invoke-Ch086Cloud compute networks subnets describe $subnet --region $region '--format=yaml(network,region,ipCidrRange,secondaryIpRanges,privateIpGoogleAccess)'
Invoke-Ch086Cloud compute routes list "--filter=network~'/networks/${vpc}`$'" '--format=table(name,network,destRange,nextHopGateway)'
Invoke-Ch086Cloud compute firewall-rules list "--filter=network~'/networks/${vpc}`$'" '--format=table(name,network,direction,priority,disabled)'
```

### IP capacity worksheet

```text
VPC and subnet:
Node primary range:
Pod secondary range and name:
Service CIDR and allocation source:
Max nodes and Pods per node:
Current Pod IP allocations:
Upgrade surge and scale-out headroom:
Future clusters sharing ranges:
Hybrid VPN/Interconnect overlaps:
Private Google Access and Cloud NAT:
Firewall and route owners:
```

**Expected:** no overlap with connected networks, documented range utilization and growth thresholds. Avoid editing a shared subnet solely for a tutorial.

## 5. Lab 3 — Investigate Pod IP exhaustion

```powershell
Invoke-Ch086Kube get nodes -o wide
Invoke-Ch086Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch086Kube get events -A '--sort-by=.metadata.creationTimestamp'
Invoke-Ch086Kube get nodes -o 'custom-columns=NODE:.metadata.name,CIDR:.spec.podCIDR,PODS:.status.allocatable.pods'
if (!$auto) {
    Invoke-Ch086Cloud container node-pools list --cluster $cluster --location $region '--format=table(name,maxPodsConstraint.maxPodsPerNode,autoscaling)'
}
```

A Pod without a node and a FailedScheduling event points to placement constraints. An assigned Pod with FailedCreatePodSandBox requires the specific CNI error. For failed worker creation, match IP_SPACE_EXHAUSTED to the affected primary or secondary range in GKE operations. A low running Pod count can coexist with full allocation of per-node blocks.

**Sizing example.** Assume a Standard pool with 110 Pods per node and confirmed /24 allocations. A /20 contains 2^(24−20) = 16 such blocks. Twelve peak nodes plus three simultaneous surge nodes and two spare blocks require 17. A dedicated /19 provides 32 before other allocations. Repeat per pool and range with actual block sizes, concurrent upgrades and shared consumers. Check primary addresses and Service VIPs separately.

### Root-cause checklist

1. Distinguish unschedulable Pods from sandbox/CNI IP assignment failures.
2. Check actual Pod CIDR allocations and node Pod density.
3. Verify node pool autoscaler bounds and VM quotas.
4. Review secondary range fragmentation/remaining capacity.
5. Check GKE networking feature and range expansion support.
6. Consider new node pools or approved CIDR changes only after impact review.

**Expected:** capacity analysis supported by Events and GKE network configuration.

## 6. Lab 4 — Validate DNS, Services and EndpointSlices

```powershell
Invoke-Ch086Kube -n kube-system get services
Invoke-Ch086Kube -n kube-system get deployments
Invoke-Ch086Kube get services -A
Invoke-Ch086Kube get endpointslices -A
Invoke-Ch086Kube -n kube-system get pods -o wide
```

Inspect dnsConfig for Cloud DNS or kube-dns and check for NodeLocal DNSCache. From the affected client inspect /etc/resolv.conf, query the Service by its full cluster name and compare the result with its VIP. Check UDP and TCP 53 to the actual resolver. Test private upstream names separately.

### Diagnosis

- Does the Service exist with the intended selector?
- Are backing Pods Ready?
- Are EndpointSlices populated?
- Does Pod DNS resolve cluster Service names?
- Do network policies allow DNS?
- Are upstream VPC DNS and private zones reachable?
- Is the problem name resolution, TCP connectivity or application readiness?

**Expected:** clear separation between DNS and Service-routing failures.

## 7. Lab 5 — Deploy isolated ClusterIP smoke test

Use an exclusive new namespace with no concurrent editors. Replace every example image tag before creation. Review the files locally and use approved immutable BusyBox digests with the required applets throughout. Verify node placement, namespace creation, Pod execution permissions and budget. Save `ch088-web.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch088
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
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: busybox:1.36
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch088-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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
  namespace: ch088
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
  type: ClusterIP
```

```powershell
Confirm-Ch086Operator
$labUid = Invoke-Ch086Kube create namespace ch088 -o 'jsonpath={.metadata.uid}'
$ids = @{}
function Confirm-Ch088Lab {
    Confirm-Ch086Operator
    $uid = Invoke-Ch086Kube get namespace ch088 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $uid -cne $labUid) { throw 'Namespace changed' }
}
function New-Ch088Objects($file, $names) {
    Confirm-Ch088Lab
    Invoke-Ch086Kube -n ch088 create '--dry-run=server' -f $file
    $records = Invoke-Ch086Kube -n ch088 create -f $file -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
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
function Remove-Ch088Object($name) {
    Confirm-Ch088Lab
    $uid = Invoke-Ch086Kube -n ch088 get $name -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$name]) { throw 'Object changed' }
    Invoke-Ch086Kube -n ch088 delete $name '--timeout=120s' '--cascade=foreground'
}
New-Ch088Objects '.\ch088-web.yaml' @('deployment/web','service/web')
Invoke-Ch086Kube -n ch088 rollout status deployment/web '--timeout=180s'
Invoke-Ch086Kube -n ch088 get pods -o wide
Invoke-Ch086Kube -n ch088 get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
```

Expect two Ready Pods and two distinct ready backend IPs on port 8080. In this IPv4 lab use one web Pod as the client and the other as the direct backend. Inspect both Pods before running the checks.

```powershell
function Get-Ch088Backends {
    Confirm-Ch088Lab
    $svc = Invoke-Ch086Kube -n ch088 get service/web -o json | ConvertFrom-Json -ErrorAction Stop
    if ($svc.metadata.uid -cne $ids['service/web'] -or $svc.metadata.deletionTimestamp -or
        $svc.spec.type -ne 'ClusterIP') { throw 'Service changed' }
    $pods = Invoke-Ch086Kube -n ch088 get pods -l 'app=web' -o json | ConvertFrom-Json -ErrorAction Stop
    $targets = @{}
    foreach ($p in $pods.items) {
        $ready = @($p.status.conditions | Where-Object type -eq Ready)
        if (!$p.metadata.uid -or !$p.status.podIP -or $p.metadata.deletionTimestamp -or
            $ready.Count -ne 1 -or $ready[0].status -ne 'True') { throw 'Check backend readiness' }
        $targets[$p.status.podIP] = $p.metadata.uid
    }
    if ($pods.items.Count -ne 2 -or $targets.Count -ne 2) { throw 'Check Pod count and IPs' }
    $slices = Invoke-Ch086Kube -n ch088 get endpointslices -l 'kubernetes.io/service-name=web' -o json | ConvertFrom-Json -ErrorAction Stop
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
$pods = Get-Ch088Backends
$client = $pods.items[0].metadata.name
$backend = $pods.items[1].status.podIP
$vip = Invoke-Ch086Kube -n ch088 get service/web -o 'jsonpath={.spec.clusterIP}'
if (!$client -or !$backend -or !$vip) { throw 'Check addresses' }
foreach ($url in @("http://${backend}:8080/","http://$vip/","http://web/")) {
    $reply = Invoke-Ch086Kube -n ch088 exec $client -c web '--' wget -T 5 -qO- $url
    if (@($reply).Count -ne 1 -or $reply -cne 'ch088-ok') { throw "Unexpected response from $url" }
    "$url returned $reply"
}
$after = Get-Ch088Backends
$initialPairs = @($pods.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
$finalPairs = @($after.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
if (Compare-Object $initialPairs $finalPairs) { throw 'Backend identity changed during probes' }
```

If direct access fails, inspect the listener, Pod path and policies. If only direct access works, inspect the Service mapping and dataplane. If only the name fails, test DNS. The first failure stops the loop. Record later checks as untested. This ClusterIP test creates no Google Cloud load balancer and cannot prove balanced traffic or corporate access. Reconcile partial runs with the owner. Never adopt an existing namespace.

## 8. Lab 6 — Internal and external LoadBalancer Services

A `Service type=LoadBalancer` can cause Google Cloud to provision load-balancing resources. GKE-specific annotations and service configuration control internal versus external behavior and backend design.

### Internal LoadBalancer example — review only

```yaml
apiVersion: v1
kind: Service
metadata:
  name: web-internal
  namespace: ch088
  annotations:
    networking.gke.io/load-balancer-type: "Internal"
spec:
  type: LoadBalancer
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
```

**Do not apply without approval.** Review supported annotations, subnet, regional IP, health check, firewall, backend service/instance group design, and billing.

This manifest requests an internal passthrough Network Load Balancer. Omitting the internal setting in a conventional GKE LoadBalancer Service can expose an external frontend. Check the supported class, annotations and subsetting for the cluster version. With externalTrafficPolicy set to Local, nodes need a local serving backend for normal new traffic and client source IP can be preserved. Cluster allows cross-node forwarding and source translation can occur. GKE node health checks and the application's HTTP readiness probe answer different questions.

### Load balancer review gates

- Public versus internal access.
- Regional/global load balancer requirements.
- Frontend IP reservation and DNS.
- Firewall health-check source ranges.
- Backend health and Pod readiness.
- Client source IP preservation.
- Hybrid connectivity and routes.
- Cost labels, owner and cleanup.

## 9. Lab 7 — Ingress and Gateway API

GKE supports controller-managed HTTP(S) load balancing patterns through supported Ingress and Gateway implementations. Gateway API resources depend on installed CRDs and enabled GKE features.

```powershell
Invoke-Ch086Kube get ingressclasses
Invoke-Ch086Kube get ingress -A
foreach ($kind in @('gatewayclasses','gateways','httproutes')) {
    $resource = "$kind.gateway.networking.k8s.io"
    if ($apis -contains $resource) {
        if ($kind -eq 'gatewayclasses') { Invoke-Ch086Kube get $resource }
        else { Invoke-Ch086Kube get $resource -A -o yaml }
    }
    else { "$resource unavailable in discovery" }
}
```

If Gateway API resources are not installed, record Not installed. Do not infer an ingress controller is active from the presence of CRDs alone.

For a 503, identify the responding proxy or application from correlated request logs. Check Gateway Accepted and Programmed conditions and the intended HTTPRoute parent's Accepted and ResolvedRefs against the current generation. Verify the actual backend service and healthy endpoints. GKE Ingress can infer health checks from eligible readiness probes at creation. Later probe edits may diverge. GKE Gateway does not infer probe settings. Configure a supported HealthCheckPolicy targeting the Service if the default check cannot succeed, for example when only /healthz returns 200.

### HTTP(S) acceptance

1. Host/path rules and backend references correct.
2. TLS certificates and renewal ownership documented.
3. Health checks aligned with readiness behavior.
4. WAF/Cloud Armor policy reviewed if required.
5. External/internal exposure matches security requirements.
6. HTTP 5xx, latency and backend health monitored.
7. Controller compatibility and release lifecycle reviewed.

## 10. Lab 8 — NetworkPolicy, Dataplane V2 and firewall controls

```powershell
$gke.networkConfig.datapathProvider
Invoke-Ch086Kube get networkpolicies -A

```

Dataplane V2 (ADVANCED_DATAPATH) includes NetworkPolicy enforcement. For other configurations verify enforcement explicitly. In an approved test namespace with a known policy, compare two clients differing only in the selected label. Both should resolve the name and reach a permitted control. Only the allowed client should reach the selected backend on the target port. Correlate the denial with policy or flow evidence. Check both source egress and destination ingress, including additive allows from other policies. A timeout alone is inconclusive.

### Enforcement layers

- Kubernetes NetworkPolicy, only when supported/enforced by the active dataplane.
- VPC firewall rules for VM/node and other VPC traffic.
- Cloud NAT/Private Google Access for required egress patterns.
- Private Service Connect and private DNS for supported services.
- IAM/Workload Identity for authorization to Google Cloud APIs.
- Application TLS and authentication.

**Expected:** policy enforcement confirmed through an approved negative/positive connectivity test; manifest existence alone is insufficient.

## 11. Lab 9 — Inspect Persistent Disk CSI and StorageClasses

```powershell
Invoke-Ch086Kube get csidrivers
Invoke-Ch086Kube get storageclasses -o yaml
Invoke-Ch086Kube get pv
Invoke-Ch086Kube get pvc -A
if ($apis -contains 'volumesnapshotclasses.snapshot.storage.k8s.io') {
    Invoke-Ch086Kube get volumesnapshotclasses.snapshot.storage.k8s.io
}
Invoke-Ch086Kube get nodes -L topology.kubernetes.io/zone
```

ReadWriteOnce permits a read-write mount by one node. Multiple Pods on that node can still share the volume. Use application fencing for single-writer safety. WaitForFirstConsumer delays provisioning until the scheduler has placement information. Regional PD replicates across two zones and still requires eligible compute, safe failover and separate backups.

### Persistent Disk design

- Block storage for supported ReadWriteOnce workloads.
- Zonal versus regional Persistent Disk.
- `WaitForFirstConsumer` and topology-aware provisioning.
- Performance, disk size, IOPS and throughput.
- Reclaim policy and volume expansion.
- Snapshot and application-consistent backup.
- CSI permissions and attachment limits.

**Expected:** storage class, binding mode, topology and data deletion risk recorded.

## 12. Lab 10 — Disposable Persistent Disk PVC test

**Optional billable lab after section 7.** Use a fresh dynamically provisioned disk in the cluster project with zonal balanced Persistent Disk. Review the actual class, SKU, encryption, topology, cost and disposal authority before starting. Skip this exercise if standard-rwo, the permissions to describe and list disks, or the Delete policy are unsuitable. Never use a production claim. Save `ch088-write.yaml`.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: data
  namespace: ch088
spec:
  accessModes: ["ReadWriteOnce"]
  storageClassName: standard-rwo
  resources:
    requests:
      storage: 10Gi
---
apiVersion: v1
kind: Pod
metadata:
  name: writer
  namespace: ch088
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 240
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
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
          printf 'ch088-gke-data-checkpoint\n' > /data/checkpoint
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

Save `ch088-read.yaml`. The reader mounts the claim read-only and cannot manufacture a missing checkpoint.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: reader
  namespace: ch088
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 240
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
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
$scName = 'standard-rwo'
$sc = Invoke-Ch086Kube get storageclass $scName -o json | ConvertFrom-Json
if ($sc.provisioner -ne 'pd.csi.storage.gke.io' -or $sc.volumeBindingMode -ne 'WaitForFirstConsumer' -or $sc.reclaimPolicy -ne 'Delete') { throw 'Check disk class' }
$expectedHash = '80269cfa45dc99d9cb7c55f2062e23ca1c5ddc3f09e0843117d4a81d89d9f71a'
function Test-Ch088Data($pod) {
    Confirm-Ch088Lab
    Invoke-Ch086Kube -n ch088 wait '--for=jsonpath={.status.phase}=Succeeded' $pod '--timeout=300s'
    $job = Invoke-Ch086Kube -n ch088 get $pod -o json | ConvertFrom-Json -ErrorAction Stop
    $check = @($job.status.containerStatuses | Where-Object name -eq check)
    if (!$ids[$pod] -or $job.metadata.uid -cne $ids[$pod] -or $job.metadata.deletionTimestamp -or
        $job.status.phase -ne 'Succeeded' -or $check.Count -ne 1 -or
        $check[0].restartCount -ne 0 -or $check[0].state.terminated.exitCode -ne 0) {
        throw 'Verify the completed checkpoint container'
    }
    $line = Invoke-Ch086Kube -n ch088 logs $pod -c check
    $observedUid = Invoke-Ch086Kube -n ch088 get $pod -o 'jsonpath={.metadata.uid}'
    if (!$ids[$pod] -or $observedUid -cne $ids[$pod]) { throw 'Checkpoint Pod changed' }
    if (@($line).Count -ne 1 -or $line -cnotmatch "^$expectedHash\s+/data/checkpoint$") { throw 'Checkpoint mismatch' }
    $line
}
New-Ch088Objects '.\ch088-write.yaml' @('pvc/data','pod/writer')
Test-Ch088Data 'pod/writer'
$claim = Invoke-Ch086Kube -n ch088 get pvc/data -o json | ConvertFrom-Json
if ($claim.metadata.uid -cne $ids['pvc/data'] -or $claim.status.phase -ne 'Bound' -or $claim.spec.storageClassName -ne $scName) { throw 'Check PVC' }
$pvName = $claim.spec.volumeName
if (!$pvName -or $claim.metadata.deletionTimestamp) { throw 'Missing binding or terminating claim' }
$pv = Invoke-Ch086Kube get pv $pvName -o json | ConvertFrom-Json
$diskId = $pv.spec.csi.volumeHandle
if (!$pv.metadata.uid -or $pv.metadata.deletionTimestamp -or $pv.status.phase -ne 'Bound' -or $pv.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Review live PV state and reclaim policy' }
$parts = $diskId -split '/'
if ($parts.Count -ne 6 -or $parts[0] -cne 'projects' -or $parts[1] -cne $project -or $parts[2] -cne 'zones' -or $parts[4] -cne 'disks' -or $pv.spec.csi.driver -ne 'pd.csi.storage.gke.io' -or $pv.spec.claimRef.uid -cne $claim.metadata.uid -or $pv.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Check zonal disk ownership' }
$diskZone = $parts[3]
$diskName = $parts[5]
if (!$diskName -or $diskZone -notlike "$region-*") { throw 'Check disk location' }
$disk = Invoke-Ch086Cloud compute disks describe $diskName --zone $diskZone '--format=json(id,name,zone,type,sizeGb,users,status)' | ConvertFrom-Json
if (!$disk.id -or $disk.name -cne $diskName -or $disk.zone -notlike "*/$diskZone") { throw 'Check disk identity' }
$disk
$pv.metadata.uid
$pv.spec.nodeAffinity
Invoke-Ch086Kube -n ch088 get pod/writer -o wide
```

Record the volume handle and numeric disk ID, PV UID, node and zone. Verify they belong to this run. After removing the completed writer, verify the same claim before starting the reader.

```powershell
Remove-Ch088Object 'pod/writer'
function Confirm-Ch088Binding {
    Confirm-Ch088Lab
    $check = Invoke-Ch086Kube -n ch088 get pvc/data -o json | ConvertFrom-Json
    $livePv = Invoke-Ch086Kube get pv $pvName -o json | ConvertFrom-Json
    if ($livePv.status.phase -ne 'Bound' -or $livePv.spec.persistentVolumeReclaimPolicy -ne 'Delete' -or
        $check.spec.storageClassName -cne $scName -or $livePv.spec.storageClassName -cne $scName -or
        $livePv.spec.claimRef.name -cne 'data' -or $livePv.spec.claimRef.namespace -cne 'ch088' -or
        $check.metadata.uid -cne $ids['pvc/data'] -or $check.spec.volumeName -cne $pvName -or
        $check.metadata.deletionTimestamp -or $check.status.phase -ne 'Bound' -or
        $livePv.metadata.uid -cne $pv.metadata.uid -or $livePv.metadata.deletionTimestamp -or
        $livePv.spec.claimRef.uid -cne $check.metadata.uid -or $livePv.spec.csi.driver -cne 'pd.csi.storage.gke.io' -or
        $livePv.spec.csi.volumeHandle -cne $diskId) { throw 'Storage binding changed' }
    $liveDisk = Invoke-Ch086Cloud compute disks describe $diskName --zone $diskZone '--format=json(id,name,zone)' | ConvertFrom-Json
    if (!$disk.id -or $liveDisk.id -cne $disk.id) { throw 'Disk replaced' }
}
Confirm-Ch088Binding
New-Ch088Objects '.\ch088-read.yaml' @('pod/reader')
Test-Ch088Data 'pod/reader'
Confirm-Ch088Binding
Invoke-Ch086Kube -n ch088 get pod/reader -o wide
```

Both hashes must match the known fixture including its final LF. This demonstrates persistence across Pod replacement. The reader may use the same node. Require separate evidence for detach and reattach, cross-zone recovery and database restore. A failed wait or expired Pod leaves the disk billable. Preserve events and reconcile partial runs before cleanup.

## 13. Lab 11 — Filestore CSI and shared filesystem evaluation

Filestore CSI supports compatible shared filesystem workloads. Compare with Persistent Disk based on access semantics, latency, throughput, quota, network design and cost.

```powershell
Invoke-Ch086Kube get csidrivers
Invoke-Ch086Kube get storageclasses
Invoke-Ch086Cloud filestore instances list --location $region '--format=table(name,tier,state)'
```

Filestore APIs/permissions may not be enabled for the lab project. Record access failures separately from an empty inventory. Repeat for relevant zones for zonal instances. Do not enable services for this inspection.

### Evaluation

- ReadWriteMany and application locking semantics.
- NFS access and VPC connectivity.
- Performance tier, throughput and capacity.
- Availability and zone/region options.
- Backup and restore procedures.
- IAM/network controls and cost.
- Database compatibility and recovery guarantees.

**Expected:** documented rationale for block versus shared filesystem storage.

## 14. Lab 12 — Hybrid connectivity and private DNS incident tabletop

**Scenario:** an internal load balancer has a healthy backend and correct DNS entry, but an on-premises client cannot connect. A separate Pod can resolve a private Google Cloud service hostname but cannot reach it.

For the internal passthrough frontend, compare a same-region test with the failing source. Without global access, check that the VPN tunnel or Interconnect VLAN attachment used by the client is in the frontend region. Confirm route advertisement and the return path to the effective client IP. Global access cannot supply missing routes. Cloud NAT provides outbound translation and cannot establish inbound hybrid connectivity.

For the Pod, identify whether the destination resolves to a Private Service Connect endpoint, a Google API VIP or a public address. Test TCP and TLS using the intended hostname before diagnosing API authorization.

### Investigation of hybrid connectivity

1. Verify source network, VPC, region and service frontend IP.
2. Inspect Cloud VPN/Interconnect routes and advertised prefixes.
3. Confirm VPC firewall ingress and health-check rules.
4. Check DNS forwarding, private zones and split-horizon behavior.
5. Verify Private Google Access, Cloud NAT or PSC as applicable.
6. Confirm NetworkPolicy/dataplane enforcement.
7. Separate DNS lookup success from TCP reachability.
8. Inspect Service endpoints and application readiness.
9. Record owner, change approval and recovery validation.
10. Document preventive tests and monitoring.

**Expected:** network fault tree without speculative firewall changes.

## 15. Lab 13 — Zonal disk attach incident tabletop

**Scenario:** a database Pod has only zone B candidates while its bound disk is in zone A. Correct PV affinity normally blocks scheduling before attachment. For an assigned Pod, inspect FailedAttachVolume and FailedMount separately.

### Investigation of zonal disk placement

```powershell
Invoke-Ch086Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch086Kube get pvc -A
Invoke-Ch086Kube get pv -o wide
Invoke-Ch086Kube get nodes -L topology.kubernetes.io/zone
Invoke-Ch086Kube get volumeattachments
Invoke-Ch086Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

1. Check PV node affinity and Pod scheduling constraints.
2. Confirm actual disk zone and attachment state.
3. Review StatefulSet, PDB and node pool zone coverage.
4. Avoid force-detaching a mounted database disk.
5. Restore eligible capacity in A if safe. If A is unavailable, fence the old writer and follow the approved restore or failover plan with a compatible volume in B. Never edit affinity to misrepresent disk location.
6. Validate database consistency and application SLOs.

**Expected:** an event trail identifying the failing stage and the verified recovery point.

## 16. Lab 14 — Monitoring, cost and operational readiness

### Critical signals

| Domain | Signal | Runbook |
|---|---|---|
| IP capacity | Secondary range usage, Pod IP failures | Capacity and scaling |
| DNS | Lookup failures and latency | DNS diagnosis |
| Services | Zero ready endpoints despite desired replicas | Readiness/selector |
| Load balancing | Backend health, 5xx and latency | LB/ingress |
| Network | Firewall denies, hybrid route loss | VPC path |
| Storage | Pending after consumer creation, CSI attach errors | Storage topology |
| Data | Restore status, integrity checks | DBRE recovery |
| Cost | LB, egress, disks, Filestore | FinOps |

Alert when available Pod blocks fall below planned growth plus surge and reserve. Track sustained HTTP failures against the service error budget. Record the observation window, affected zone and on-call owner.

### Cost worksheet

```text
Load balancer and frontend IP:
Cloud NAT and egress:
Interconnect/VPN traffic:
Cross-zone data transfer:
Persistent Disk type, size and snapshots:
Filestore tier and capacity:
Logging/Monitoring:
Unused resources:
Budget alert and owner:
```

**Expected:** dashboards, alerts, ownership and cost thresholds documented.

## 17. Production runbooks

Record UTC time, recent changes, affected paths and baseline SLOs. Escalate to the network or storage owner before changing shared infrastructure. Pause rollout if errors increase. Close only after repeat tests from affected sources and a stable observation window.

### A. Pod networking failure

1. Capture Pod Events and node readiness.
2. Check VPC-native Pod IP allocations and autoscaler limits.
3. Inspect dataplane/network policy and VPC firewall.
4. Test DNS separately from application connectivity.
5. Review NAT/Private Google Access for egress.
6. Confirm application recovery and SLOs.

### B. Load balancer 5xx or unreachable

1. Verify Service/Ingress/Gateway configuration.
2. Check backend Pod readiness and EndpointSlices.
3. Inspect load balancer health checks and firewall rules.
4. Validate DNS and internal/external frontend reachability.
5. Review TLS, routing and controller events.
6. Confirm recovery with synthetic client tests.

### C. Persistent Disk mount failure

1. Inspect Pod, PVC, PV and VolumeAttachment Events.
2. Verify CSI driver and disk topology.
3. Check disk quota, attachment state and IAM.
4. Avoid unsafe force detach or data deletion.
5. Execute approved rescheduling or restore procedure.
6. Validate data integrity before closing incident.

## 18. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Pod IP allocation fails | Secondary range capacity | GKE IP allocation policy |
| Service resolves but fails | Empty endpoints or network | EndpointSlices, policies |
| DNS timeout | kube-dns/Cloud DNS/network | DNS logs and VPC |
| LoadBalancer Pending | IAM, quota or address allocation | Service Events, cloud resources |
| Ingress 503 | Unhealthy backend | Readiness, LB health |
| Internal LB unreachable | Firewall/hybrid routes | VPC and Interconnect |
| PVC Pending | StorageClass/quota/topology | PVC Events |
| FailedScheduling | Volume node affinity conflict | PV affinity, eligible zones |
| PD attach conflict | Existing writer or attachment limit | VolumeAttachment, disk users, node limits |
| Filestore mount fails | NFS/network/permissions | CSI and VPC |
| Storage cost spike | Orphaned disks/snapshots | Billing and labels |

## 19. Cleanup and safety

Save the evidence and confirm exclusive ownership in the same session. Stop on unexpected objects, changed identities or concurrent edits. The UID checks cannot prevent a simultaneous replacement. For a partial run, reconcile the actual inventory with the owner before removing anything.

```powershell
Confirm-Ch088Lab
Invoke-Ch086Kube -n ch088 get 'deployments,pods,services,pvc,ingresses' -o wide
```

Only for a successful section 12 run, confirm that no other consumer or recovery dependency exists. The Delete reclaim policy authorizes the storage controller to remove the Persistent Disk when the claim is released. Run only with explicit disposal approval.

```powershell
Confirm-Ch088Lab
$now = Invoke-Ch086Kube -n ch088 get pvc/data -o json | ConvertFrom-Json
$bound = Invoke-Ch086Kube get pv $pvName -o json | ConvertFrom-Json
if ($now.metadata.deletionTimestamp -or $bound.metadata.deletionTimestamp -or $bound.spec.csi.driver -cne 'pd.csi.storage.gke.io' -or !$diskId -or !$pv.metadata.uid -or $now.metadata.uid -cne $ids['pvc/data'] -or $now.spec.volumeName -cne $pvName -or $bound.metadata.uid -cne $pv.metadata.uid -or $bound.spec.claimRef.uid -cne $now.metadata.uid -or $bound.spec.csi.volumeHandle -cne $diskId -or $bound.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Storage mismatch' }
$liveDisk = Invoke-Ch086Cloud compute disks describe $diskName --zone $diskZone '--format=json(id,name,zone)' | ConvertFrom-Json
if (!$disk.id -or $liveDisk.id -cne $disk.id) { throw 'Disk replaced' }
if ((Read-Host 'Enter approved disposable disk volume handle') -cne $diskId) { throw 'Cancelled' }
Remove-Ch088Object 'pod/reader'
$inventory = Invoke-Ch086Kube -n ch088 get pods -o json | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $inventory.items) { throw 'Cannot confirm claim consumers' }
foreach ($item in $inventory.items) {
    if ($item.spec.volumes | Where-Object { $_.persistentVolumeClaim.claimName -ceq 'data' }) {
        throw 'Another Pod uses this claim. Stop and reconcile ownership.'
    }
}
Confirm-Ch088Binding
Remove-Ch088Object 'pvc/data'
Invoke-Ch086Kube get pv $pvName '--ignore-not-found'
Invoke-Ch086Cloud compute disks list "--filter=name=$diskName" '--format=table(name,id,zone)'
```

After reconciliation verify the PV is absent and the recorded disk is missing from a successful inventory. A failed query is inconclusive. Investigate residual charges with the storage owner. Never strip finalizers. Remove the application independently after reviewing the inventory.

```powershell
Remove-Ch088Object 'service/web'
Remove-Ch088Object 'deployment/web'
Invoke-Ch086Kube -n ch088 get 'deployments,pods,services,pvc'
```

Leave namespace retirement to the owner after full inventory. Retire the dedicated kubeconfig under workstation policy. Preserve shared networking, Filestore, snapshots and backups.

## 20. Acceptance checklist

- [ ] Project, cluster and kubeconfig context verified.
- [ ] VPC, primary and secondary ranges inventoried.
- [ ] Pod IP growth and exhaustion risks documented.
- [ ] DNS, Services and EndpointSlices inspected.
- [ ] ClusterIP smoke test completed or marked Not run.
- [ ] Internal/external load balancing reviewed.
- [ ] Ingress/Gateway and TLS architecture assessed.
- [ ] Policy and firewall results recorded with control evidence or marked unverified.
- [ ] Persistent Disk CSI, topology and reclaim policy inspected.
- [ ] Writer and read-only replacement checksum test completed or marked Not run.
- [ ] Filestore CSI suitability reviewed.
- [ ] Hybrid connectivity and storage incident tabletops completed.
- [ ] Monitoring, cost and on-call ownership documented.
- [ ] Object identities, cleanup evidence and residual cost owner recorded.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 21. References

- [GKE VPC-native Clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips)
- [GKE IP Address Management](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/flexible-pod-cidr)
- [GKE LoadBalancer Services](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer)
- [GKE Ingress](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/ingress)
- [GKE Gateway API](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/gateway-api)
- [GKE Dataplane V2](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2)
- [GKE Persistent Volumes](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes)
- [GKE Filestore CSI](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/filestore-csi-driver)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes StorageClasses](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Internal passthrough load balancing](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/internal-load-balancing)
- [Persistent Disk CSI driver](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/gce-pd-csi-driver)
- [GKE service discovery](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-service-discovery)
- [LoadBalancer Service parameters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer-parameters)
- [Deploying GKE Gateways](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/deploying-gateways)
- [Filestore instance inventory](https://docs.cloud.google.com/sdk/gcloud/reference/filestore/instances/list)
- [Regional Persistent Disk](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/regional-pd)

---

[← Previous · 087](087-gke-standard-vs-autopilot-node-pools-and-autoscaling.md) · [Chapter index](../README.md) · [Next · Chapter 089 — GKE Security, Workload Identity Federation, IAM, Monitoring and Upgrades →](089-gke-security-workload-identity-federation-iam-monitoring-and-upgrades.md)
