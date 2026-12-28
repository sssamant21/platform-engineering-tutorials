# Chapter 090 — GKE Production Administration, Troubleshooting and Recovery Project

**Track:** Kubernetes Administration · **Part 18 — Google Kubernetes Engine (final capstone)**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, GKE platform, networking, security, application and FinOps engineers  
**Prerequisites:** Chapters 086–089, earlier Kubernetes incident/DR labs, Google Cloud CLI, gke-gcloud-auth-plugin, kubectl and Windows PowerShell; approved GKE staging project

## 1. Capstone mission

A production-like GKE platform runs a customer-facing API, a background worker and a stateful component. During a simulated peak event, requests return HTTP 503, HPA requests additional replicas, new Pods remain Pending, a private backend is unreachable over hybrid networking, and a zonal Persistent Disk is unavailable to a replacement Pod. Meanwhile, an application identity loses Secret Manager access and an upgrade window is approaching.

**Mission:** perform a coordinated GKE operational assessment, isolate failures by domain, demonstrate safe staging recovery and deliver an evidence-based reliability acceptance report.

**Safety:** all commands are read-only unless explicitly labeled as approved staging changes. No production cluster upgrades, force drains, IAM grants, firewall edits, disk detachments, destructive chaos tests or cross-region cutovers. A tabletop does not constitute a validated recovery test.

The optional hands-on path deploys only a ClusterIP web application, an HPA and disposable disk fixtures. Workers, public and hybrid paths, cloud identities, upgrades and DR require existing approved evidence or remain tabletop exercises. Record each result separately.

### Learning outcomes

1. Validate Google Cloud project, GKE cluster and kubeconfig identity.
2. Review Standard/Autopilot architecture and node capacity.
3. Diagnose scheduling, HPA and autoscaling constraints.
4. Verify VPC-native Pod/Service networking and private connectivity.
5. Inspect ingress, load balancing and health checks.
6. Validate Persistent Disk/Filestore CSI and data integrity.
7. Audit IAM, Kubernetes RBAC and Workload Identity Federation.
8. Verify Cloud Logging, Monitoring, alerts and SLOs.
9. Execute controlled incident simulations and tabletop recovery.
10. Prepare upgrades, DR, cost and operational handover.

## 2. Reference architecture

| Path | Components | Verification boundary |
|---|---|---|
| Customer HTTP | DNS, TLS, Google Cloud proxy and application backend | Correlate a request ID across proxy and application logs. Ingress and Gateway configure routing. |
| In-cluster HTTP | Service VIP, dataplane and ready Pod IPs | Compare direct, VIP and name-based requests. EndpointSlices describe eligible backends. |
| Hybrid | On-premises client, VPN or Interconnect, internal frontend | Inspect both directions from the affected source. Cloud NAT does not provide inbound access. |
| Capacity | HPA, workload controller, scheduler and GKE capacity management | Compare requested replicas with created, scheduled and ready Pods. |
| State | PVC, PV, CSI driver and zonal disk or shared Filestore | Verify placement, access semantics and recoverability separately. |
| Identity | Kubernetes ServiceAccount, federation and target IAM policy | Check the effective workload principal and the exact resource. |

GKE manages its control plane. The platform team still owns application availability, Kubernetes access, VPC and data protection configuration, cost, observability and operational recovery.

## 3. Exercise charter and safety gates

| Role | Responsibility |
|---|---|
| Incident commander | Severity, communications and decision log |
| GKE platform SRE | Cluster, nodes, scheduling and upgrades |
| Network engineer | VPC, DNS, load balancers and hybrid routes |
| DBRE/storage owner | CSI, backup and data integrity |
| Security engineer | IAM, RBAC, workload identity and audit |
| Application owner | Synthetic checks and customer SLIs |
| FinOps owner | Quotas, resource cost and budget |
| Observer | Evidence, timestamps and scoring |

### Illustrative acceptance targets

| Objective | Example target |
|---|---|
| Availability | 99.9% monthly SLO |
| Incident detection | Within 5 minutes |
| Staging restoration | Within 30 minutes |
| Data integrity | Exact checksum match |
| Node readiness | No unexplained NotReady nodes |
| Pending Pods | No unexplained sustained Pending Pods |
| Privilege | Least privilege and auditable changes |
| Cost | Within approved staging budget |

Start the detection and restoration clocks at the first confirmed impact. Record the first actionable alert and the first sustained recovery confirmed by client checks and data validation. Agree on a stability window before starting. A short smoke test cannot establish monthly availability.

Targets are examples and must not be reported as measured achievements.

**Stop conditions:** wrong project/context, missing change approval, unexpected production risk, missing backups, unknown PVC reclaim policy, inadequate budget/quota or loss of break-glass access.

## 4. Lab 1 — Verify project, identity and cluster

In a fresh PowerShell session follow [Chapter 086](086-google-gke-architecture-control-plane-and-cluster-provisioning.md) sections 3, 4, 8 and 12 for an existing private regional IPv4 VPC-native staging cluster. Skip provisioning. Reuse the account, project, region, cluster ID, dedicated kubeconfig and command wrappers throughout. Reconfirm after interruptions. Stop on errors and record permission gaps as unverified. Keep only sanitized evidence.

```powershell
Confirm-Ch086Operator
$gke = Get-Ch086Cluster
$auto = $gke.autopilot.enabled -eq $true
$apis = Invoke-Ch086Kube api-resources -o name
$gke | Select-Object -Property @('name','id','location','currentMasterVersion','releaseChannel','autopilot') | ConvertTo-Json -Depth 5
Invoke-Ch086Kube get nodes -o wide
```

**Expected:** verified project, identity, cluster, mode, release channel and context.

## 5. Lab 2 — Inventory Standard/Autopilot capacity

```powershell
if (!$auto) {
    Invoke-Ch086Cloud container node-pools list --cluster $cluster --location $region '--format=table(name,version,config.machineType,autoscaling)'
}
Invoke-Ch086Kube get nodes -L 'cloud.google.com/gke-nodepool,topology.kubernetes.io/zone'
Invoke-Ch086Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch086Kube get pdb -A
if ($apis -contains 'nodes.metrics.k8s.io') { Invoke-Ch086Kube top nodes }
```

Autopilot does not expose customer-managed node pools like Standard; record Not applicable for Standard-specific operations. `kubectl top` requires a working metrics source.

Use [Chapter 087](087-gke-standard-vs-autopilot-node-pools-and-autoscaling.md) to distinguish per-zone from total pool limits. Compare admitted requests with remaining allocatable capacity on eligible nodes. Include system and DaemonSet reservations without counting them twice. Low current CPU usage cannot prove that the scheduler can fit a new Pod.

### Capacity worksheet

```text
Cluster mode:
Region/zones:
Standard pool count/SKU/autoscaler bounds:
Autopilot workload classes/constraints:
Node allocatable CPU/memory:
Pod requests and limits:
Spot capacity and fallback:
VM quota and Pod secondary IP headroom:
PDB and upgrade surge headroom:
Peak traffic capacity target:
```

**Expected:** capacity risks with owners and approved mitigation paths.

## 6. Lab 3 — VPC-native networking and DNS assessment

```powershell
Invoke-Ch086Cloud container clusters describe $cluster --location $region '--format=yaml(network,subnetwork,ipAllocationPolicy,privateClusterConfig,networkPolicy,networkConfig.datapathProvider,dnsConfig)'
Invoke-Ch086Kube -n kube-system get services
Invoke-Ch086Kube get services -A
Invoke-Ch086Kube get endpointslices -A
```

Use [Chapter 088](088-gke-networking-vpc-native-clusters-load-balancing-and-storage.md) sections 4–6 to match the exact subnet, effective firewall policies and routes. Obtain Shared VPC evidence from the host project owner. Calculate remaining Pod blocks by pool, including upgrade surge. Establish whether Service IPs use a GKE-managed or user-supplied range.

### Network acceptance

1. Node primary range, Pod ranges and Service allocation source documented.
2. IP capacity supports autoscaling and upgrade surge.
3. DNS and Service endpoints healthy.
4. Dataplane/NetworkPolicy enforcement understood.
5. Cloud NAT, Private Google Access and egress reviewed.
6. VPN/Interconnect and private DNS dependencies documented.
7. Private control-plane endpoint access approved and tested.

## 7. Lab 4 — Deploy an isolated staging application

**Approved staging change.** Use an exclusive new namespace with no concurrent editors. Replace every example image tag before creation. Review the files locally and use approved immutable BusyBox digests with the required applets throughout. Verify node placement, namespace creation, Pod execution permissions and budget. Save `ch090-app.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch090
spec:
  replicas: 3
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
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app: web
      containers:
        - name: web
          image: busybox:1.36
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch090-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch090
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
  type: ClusterIP
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: web
  namespace: ch090
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: web
```

```powershell
Confirm-Ch086Operator
$labUid = Invoke-Ch086Kube create namespace ch090 -o 'jsonpath={.metadata.uid}'
$ids = @{}
function Confirm-Ch090Lab {
    Confirm-Ch086Operator
    $uid = Invoke-Ch086Kube get namespace ch090 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $uid -cne $labUid) { throw 'Namespace changed' }
}
function New-Ch090Objects($file, $names) {
    Confirm-Ch090Lab
    Invoke-Ch086Kube -n ch090 create '--dry-run=server' -f $file
    $records = Invoke-Ch086Kube -n ch090 create -f $file -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
    $seen = @{}
    foreach ($entry in (($records -join '') -split ';')) {
        if (!$entry) { continue }
        $key, $value = $entry -split '=', 2
        $key = $key.ToLowerInvariant()
        $key = $key -replace '^persistentvolumeclaim/', 'pvc/'
        $key = $key -replace '^poddisruptionbudget/', 'pdb/' -replace '^horizontalpodautoscaler/', 'hpa/'
        if (!$value -or $key -notin $names -or $seen.ContainsKey($key)) { throw 'Unexpected creation record' }
        $seen[$key] = $value
    }
    if ($seen.Count -ne $names.Count) { throw 'Incomplete creation evidence. Inspect partial setup.' }
    foreach ($key in $names) { $ids[$key] = $seen[$key] }
}
function Remove-Ch090Object($name) {
    Confirm-Ch090Lab
    $uid = Invoke-Ch086Kube -n ch090 get $name -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$name]) { throw 'Object changed' }
    Invoke-Ch086Kube -n ch090 delete $name '--timeout=120s' '--cascade=foreground'
}
New-Ch090Objects '.\ch090-app.yaml' @('deployment/web','service/web','pdb/web')
Invoke-Ch086Kube -n ch090 rollout status deployment/web '--timeout=180s'
Invoke-Ch086Kube -n ch090 get 'pods,pdb' -o wide
Invoke-Ch086Kube -n ch090 get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
```

Wait for the EndpointSlices to converge before testing. Expect three Ready Pods and three distinct ready backend IPs on port 8080. In this IPv4 lab use one web Pod as the client and another as the direct backend. Inspect all Pods before running the checks.

```powershell
function Get-Ch090Backends {
    Confirm-Ch090Lab
    $svc = Invoke-Ch086Kube -n ch090 get service/web -o json | ConvertFrom-Json -ErrorAction Stop
    if ($svc.metadata.uid -cne $ids['service/web'] -or $svc.metadata.deletionTimestamp -or
        $svc.spec.type -ne 'ClusterIP') { throw 'Service changed' }
    $pods = Invoke-Ch086Kube -n ch090 get pods -l 'app=web' -o json | ConvertFrom-Json -ErrorAction Stop
    $targets = @{}
    foreach ($p in $pods.items) {
        $ready = @($p.status.conditions | Where-Object type -eq Ready)
        if (!$p.metadata.uid -or !$p.status.podIP -or $p.metadata.deletionTimestamp -or
            $ready.Count -ne 1 -or $ready[0].status -ne 'True') { throw 'Check backend readiness' }
        $targets[$p.status.podIP] = $p.metadata.uid
    }
    if ($pods.items.Count -ne 3 -or $targets.Count -ne 3) { throw 'Check Pod count and IPs' }
    $slices = Invoke-Ch086Kube -n ch090 get endpointslices -l 'kubernetes.io/service-name=web' -o json | ConvertFrom-Json -ErrorAction Stop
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
$pods = Get-Ch090Backends
$client = $pods.items[0].metadata.name
$backend = $pods.items[1].status.podIP
$vip = Invoke-Ch086Kube -n ch090 get service/web -o 'jsonpath={.spec.clusterIP}'
if (!$client -or !$backend -or !$vip) { throw 'Check addresses' }
foreach ($url in @("http://${backend}:8080/","http://$vip/","http://web/")) {
    $reply = Invoke-Ch086Kube -n ch090 exec $client -c web '--' wget -T 5 -qO- $url
    if (@($reply).Count -ne 1 -or $reply -cne 'ch090-ok') { throw "Unexpected response from $url" }
    "$url returned $reply"
}
$after = Get-Ch090Backends
$initialPairs = @($pods.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
$finalPairs = @($after.items | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
if (Compare-Object $initialPairs $finalPairs) { throw 'Backend identity changed during probes' }
```

If direct access fails, inspect the listener, Pod path and policies. If only direct access works, inspect the Service mapping and dataplane. If only the name fails, test DNS. The first failure stops the loop. Record later checks as untested. This ClusterIP test creates no Google Cloud load balancer and cannot prove balanced traffic or corporate access. Reconcile partial runs with the owner. Never adopt an existing namespace.

Compare Pod node names with the zone labels from section 5. ScheduleAnyway permits co-location. With three healthy replicas, minAvailable of two normally allows one voluntary disruption. Verify currentHealthy, desiredHealthy and disruptionsAllowed on the live PDB before drawing conclusions.

## 8. Lab 5 — HPA and scheduling review

**Optional approved staging change after section 7.** Check budget for six replicas and rollout overhead. Save `ch090-hpa.yaml`.

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: web
  namespace: ch090
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: web
  minReplicas: 3
  maxReplicas: 6
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 65
```

```powershell
Confirm-Ch090Lab
if ($apis -notcontains 'pods.metrics.k8s.io') { throw 'Pod metrics unavailable' }
Invoke-Ch086Kube -n ch090 top pods
New-Ch090Objects '.\ch090-hpa.yaml' @('hpa/web')
Invoke-Ch086Kube -n ch090 get hpa
Invoke-Ch086Kube -n ch090 describe hpa web
Invoke-Ch086Kube -n ch090 get 'deployments,replicasets,pods' -o wide
Invoke-Ch086Kube -n ch090 get events '--sort-by=.metadata.creationTimestamp'
```

HPA requires CPU metrics; this exercise does not generate load. The absence of scale-up is not failure.

After metrics settle, check AbleToScale, ScalingActive, ScalingLimited and the actual admitted CPU requests. Avoid reapplying a fixed replica count while HPA owns scaling. With three Ready Pods requesting 100m each and averaging 90m each, the simplified recommendation is ceil(3 × 90 / 65) = 5. At 150m it is 7, capped at 6. Missing samples, readiness, tolerance and stabilization affect actual decisions.

If desired replicas rise but Pods are absent, inspect ReplicaSet creation failures, quota and admission. For unassigned Pods check FailedScheduling. For assigned Pending Pods check sandbox creation, image pulls and mounts. GKE cluster autoscaling evaluates unschedulable Pods and feasible capacity. An HPA recommendation alone does not trigger node creation.

### Scheduling incident classification

- Insufficient requested CPU/memory.
- Taints, selectors, affinity or topology constraints.
- Standard autoscaler bounds or Autopilot admission restrictions.
- VM quota, regional capacity or Pod IP exhaustion.
- Persistent Disk topology mismatch.
- ResourceQuota or LimitRange.

## 9. Lab 6 — Ingress and load balancer review

```powershell
Invoke-Ch086Kube get ingressclasses
Invoke-Ch086Kube get ingress -A
Invoke-Ch086Kube get services -A
foreach ($resource in @('gatewayclasses','gateways','httproutes')) {
    $kind = "$resource.gateway.networking.k8s.io"
    if ($apis -notcontains $kind) { "$kind unavailable in discovery" }
    elseif ($resource -eq 'gatewayclasses') { Invoke-Ch086Kube get $kind }
    else { Invoke-Ch086Kube get $kind -A }
}
```

Review an existing approved frontend. Verify controller reconciliation, Gateway Accepted and Programmed conditions, HTTPRoute parent references and actual backend health. Trace a 503 to the application or HTTP proxy. A passthrough network load balancer operates at layer 4. Test TCP reachability separately. For an internal passthrough frontend check regional access, hybrid attachment region, routes and return path. Missing discovery and denied access require separate investigation.

### Acceptance gates

- External versus internal exposure approved.
- TLS, DNS and certificate ownership documented.
- Backend health and readiness probes validated.
- Firewall and hybrid routing reviewed.
- Cloud Armor/WAF reviewed where applicable.
- 4xx/5xx and backend health dashboards available.
- No unapproved billable load balancer created for the lab.

## 10. Lab 7 — Persistent Disk CSI and integrity smoke test

```powershell
Invoke-Ch086Kube get csidrivers
Invoke-Ch086Kube get storageclasses -o yaml
Invoke-Ch086Kube get pv
Invoke-Ch086Kube get pvc -A
Invoke-Ch086Kube get nodes -L topology.kubernetes.io/zone
```

For a shared filesystem requirement, review Filestore CSI, NFS reachability, concurrent writer locking and restore evidence separately. The following zonal disk exercise covers only Persistent Disk.

**Optional billable staging change after section 7.** Use a fresh dynamically provisioned disk in the cluster project with zonal balanced Persistent Disk. Review the actual class, SKU, encryption, topology, cost and disposal authority before starting. Skip this exercise if standard-rwo, the permissions to describe and list disks, or the Delete policy are unsuitable. Never use a production claim. Save `ch090-write.yaml`.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: data
  namespace: ch090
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
  namespace: ch090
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
          printf 'ch090-gke-data-checkpoint\n' > /data/checkpoint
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

Save `ch090-read.yaml`. The reader mounts the claim read-only and cannot manufacture a missing checkpoint.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: reader
  namespace: ch090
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
$expectedHash = 'e95dc38bdcb95a0ba9d673b03a3a832935e9d9a27e5d910f324b610b25dcd569'
function Test-Ch090Data($pod) {
    Confirm-Ch090Lab
    Invoke-Ch086Kube -n ch090 wait '--for=jsonpath={.status.phase}=Succeeded' $pod '--timeout=300s'
    $job = Invoke-Ch086Kube -n ch090 get $pod -o json | ConvertFrom-Json -ErrorAction Stop
    $check = @($job.status.containerStatuses | Where-Object name -eq check)
    if (!$ids[$pod] -or $job.metadata.uid -cne $ids[$pod] -or $job.metadata.deletionTimestamp -or
        $job.status.phase -ne 'Succeeded' -or $check.Count -ne 1 -or
        $check[0].restartCount -ne 0 -or $check[0].state.terminated.exitCode -ne 0) {
        throw 'Verify the completed checkpoint container'
    }
    $line = Invoke-Ch086Kube -n ch090 logs $pod -c check
    $observedUid = Invoke-Ch086Kube -n ch090 get $pod -o 'jsonpath={.metadata.uid}'
    if (!$ids[$pod] -or $observedUid -cne $ids[$pod]) { throw 'Checkpoint Pod changed' }
    if (@($line).Count -ne 1 -or $line -cnotmatch "^$expectedHash\s+/data/checkpoint$") { throw 'Checkpoint mismatch' }
    $line
}
New-Ch090Objects '.\ch090-write.yaml' @('pvc/data','pod/writer')
Test-Ch090Data 'pod/writer'
$claim = Invoke-Ch086Kube -n ch090 get pvc/data -o json | ConvertFrom-Json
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
Invoke-Ch086Kube -n ch090 get pod/writer -o wide
```

Record the volume handle and numeric disk ID, PV UID, node and zone. Verify they belong to this run. After removing the completed writer, verify the same claim before starting the reader.

```powershell
Remove-Ch090Object 'pod/writer'
function Confirm-Ch090Binding {
    Confirm-Ch090Lab
    $check = Invoke-Ch086Kube -n ch090 get pvc/data -o json | ConvertFrom-Json
    $livePv = Invoke-Ch086Kube get pv $pvName -o json | ConvertFrom-Json
    if ($livePv.status.phase -ne 'Bound' -or $livePv.spec.persistentVolumeReclaimPolicy -ne 'Delete' -or
        $check.spec.storageClassName -cne $scName -or $livePv.spec.storageClassName -cne $scName -or
        $livePv.spec.claimRef.name -cne 'data' -or $livePv.spec.claimRef.namespace -cne 'ch090' -or
        $check.metadata.uid -cne $ids['pvc/data'] -or $check.spec.volumeName -cne $pvName -or
        $check.metadata.deletionTimestamp -or $check.status.phase -ne 'Bound' -or
        $livePv.metadata.uid -cne $pv.metadata.uid -or $livePv.metadata.deletionTimestamp -or
        $livePv.spec.claimRef.uid -cne $check.metadata.uid -or $livePv.spec.csi.driver -cne 'pd.csi.storage.gke.io' -or
        $livePv.spec.csi.volumeHandle -cne $diskId) { throw 'Storage binding changed' }
    $liveDisk = Invoke-Ch086Cloud compute disks describe $diskName --zone $diskZone '--format=json(id,name,zone)' | ConvertFrom-Json
    if (!$disk.id -or $liveDisk.id -cne $disk.id) { throw 'Disk replaced' }
}
Confirm-Ch090Binding
New-Ch090Objects '.\ch090-read.yaml' @('pod/reader')
Test-Ch090Data 'pod/reader'
Confirm-Ch090Binding
Invoke-Ch086Kube -n ch090 get pod/reader -o wide
```

Both hashes must match the known fixture including its final LF. This demonstrates persistence across Pod replacement. The reader may use the same node. Require separate evidence for detach and reattach, cross-zone recovery and database restore. A failed wait or expired Pod leaves the disk billable. Preserve events and reconcile partial runs before cleanup.

## 11. Lab 8 — IAM, RBAC and Workload Identity Federation

```powershell
Confirm-Ch086Operator
$gke.workloadIdentityConfig
Invoke-Ch086Kube get clusterrolebindings
Invoke-Ch086Kube get rolebindings -A
```

For an approved existing workload use [Chapter 089](089-gke-security-workload-identity-federation-iam-monitoring-and-upgrades.md) sections 4, 6, 7 and 9. Trace the running Pod's namespace and ServiceAccount through the cluster project pool to the secret's project. Compare the direct principal or linked IAM service account with the effective resource policy. Check Standard node pool metadata mode. Use permitted and denied synthetic fixtures only. A failed connection or an operator's successful CLI read cannot establish workload permissions. The web lab requires no secret access.

### Identity acceptance

1. Human Google Cloud IAM and Kubernetes RBAC mapped.
2. Break-glass and cluster-admin access controlled.
3. Workload Identity Federation principal/namespace bindings verified.
4. Secret Manager permissions scoped to resources.
5. No long-lived service account keys embedded in Pods.
6. Audit events available for privilege changes.
7. Negative authorization tests documented.

Do not print secret values or change shared IAM bindings during the lab.

## 12. Lab 9 — Logging, monitoring and SLO baseline

```powershell
Invoke-Ch086Cloud container clusters describe $cluster --location $region '--format=yaml(loggingConfig,monitoringConfig)'
Invoke-Ch086Kube get nodes
Invoke-Ch086Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch086Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

In Logs Explorer select the verified project and UTC incident window. Substitute the cluster, location and affected application namespace. Look up the request ID in application logs and compare with frontend logs. Verify ingestion and exclusions before interpreting an empty result.

```text
resource.type="k8s_container"
resource.labels.cluster_name="CLUSTER"
resource.labels.location="REGION"
resource.labels.namespace_name="APP_NAMESPACE"
```

For a 99.9% request success objective, 45 failed requests out of 10,000 eligible requests consume budget at 4.5 times the allowed rate for that interval. Define which failures count, compare short and long windows, and verify alert delivery through the approved test path.

### Monitoring scorecard

| Domain | Signal | Owner |
|---|---|---|
| Application | Availability, 5xx, latency | App/SRE |
| Nodes | Ready, pressure, CPU/memory | Platform |
| Scheduling | Pending Pods, autoscaler capacity | Platform |
| Network | DNS, load balancer backend health | Network |
| Storage | PVC/CSI errors, backup freshness | DBRE |
| Security | IAM changes, access denials | Security |
| Cost | VM, disk, NAT, LB, logging | FinOps |

**Expected:** actionable alerts, dashboard links, thresholds, on-call owner and runbook per critical signal.

## 13. Lab 10 — Multi-domain incident tabletop

**Injects (no destructive changes):**

| Inject | Expected diagnosis |
|---|---|
| HPA increases desired replicas | Application load versus metrics |
| Pods Pending at capacity | Autoscaler, quota, IPs, topology |
| Internal LB unreachable | Firewall, routes, hybrid DNS |
| HTTP 503 | Proxy or application logs, backend health, ready endpoints |
| Persistent Disk unavailable | Scheduler affinity conflict versus CSI attach or mount events |
| Secret Manager AccessDenied | Workload identity/IAM |
| Admission webhook rejects Pods | Policy, TLS, compatibility |
| Node upgrade stalled | PDB, quota, surge and API changes |

### Worked exercise with synthetic observations

| UTC | Evidence | Decision |
|---|---|---|
| 14:00 | First HTTP failures. Two of three production API backends fail readiness. | Trace the failed readiness dependency and place the upgrade on hold. |
| 14:04 | Alert arrives. The production HPA reports five desired replicas. Two new Pods have no assigned node. | Check scheduler events before blaming the backend network. |
| 14:08 | Events show insufficient CPU. Eligible pool is at its total maximum. | Record capacity as a barrier to recovery. Check quota and available Pod blocks before proposing expansion. |
| 14:12 | Audit events show the new namespace principal lacks access to a required fixture. | Compare the known-good deployment and identity. Seek approval for a compatible rollback without broad grants. |
| 14:23 | Simulated rollback restores client success and data checks. | Hold until the agreed five-minute stability window ends at 14:28. |

Detection took four minutes and confirmed service recovery took 28 minutes in the scenario. Both meet the sample targets. Keep the independent hybrid and disk incidents open until their own checks pass. These timestamps provide no runtime evidence.

### Incident command sequence

1. Declare severity and start UTC timeline.
2. Identify customer symptoms and SLO impact.
3. Verify Google Cloud project and kubeconfig context.
4. Separate network, scheduling, storage and identity failures.
5. Capture Events, cloud operations, metrics and logs.
6. Select approved reversible remediation.
7. Validate application recovery and data integrity.
8. Publish RCA, contributing factors and preventive work.

## 14. Lab 11 — GKE upgrade readiness

```powershell
Confirm-Ch086Operator
Invoke-Ch086Cloud container clusters describe $cluster --location $region '--format=yaml(currentMasterVersion,releaseChannel,maintenancePolicy,autopilot)'
Invoke-Ch086Cloud container clusters get-upgrade-info $cluster --location $region
if (!$auto) {
    Invoke-Ch086Cloud container node-pools list --cluster $cluster --location $region '--format=table(name,version,management.autoUpgrade,upgradeSettings.strategy)'
}
Invoke-Ch086Kube get pdb -A
Invoke-Ch086Kube get apiservices
Invoke-Ch086Kube get crds
```

For a two-step control plane upgrade, verify the emulated version before approving a node target. Once the emulated version advances, remove rollback to the previous minor from the plan. Check real deprecated API use and rehearse admission, conversion and rollback on the target version. During GKE surge upgrades, remaining Pods can be forcibly evicted after the one-hour drain allowance. Never rely on a PDB to fence database writers. Confirm the actual strategy and pause additional changes on quorum risk, failed restore evidence or sustained SLO burn.

### Upgrade gates

- Supported target and release-channel policy.
- Deprecated API and webhook compatibility.
- Dataplane, CSI, ingress and observability agent readiness.
- Standard node pool surge/blue-green capacity as applicable.
- Autopilot workload and admission compatibility.
- VM quota and secondary IP headroom.
- PDB, StatefulSet and storage topology review.
- Backup, synthetic tests and change window.
- Recovery plan acknowledging control-plane downgrade limitations.

**Expected:** staged change plan; no upgrade executed.

## 15. Lab 12 — DR, data recovery and failure-domain tabletop

**Tabletop only.** Inventory the Kubernetes resources and supported volume data included in the backup. Plan separately for cluster provisioning, external databases, images, DNS, IAM and secret versions. Verify consistency across volumes and transaction logs. A regional control plane cannot make a zonal disk available in another zone.

For an outage at 15:00 UTC, a latest verified recoverable transaction at 14:53 implies a seven-minute recovery point gap. If clients and integrity checks pass at 15:26, recovery took 26 minutes. Against a five-minute RPO and 30-minute RTO the data loss target fails even though the time target passes. Use actual transaction evidence in a future drill.

### Recovery design

1. Define application and database RPO/RTO.
2. Inventory backup tools, retention and restore owners.
3. Verify Persistent Disk snapshots and application-consistent backup methods.
4. Document zonal/regional storage recovery choices.
5. Plan replacement cluster, VPC, IAM and secret dependencies.
6. Confirm image/artifact registry availability.
7. Establish database writer fencing and cutover authority.
8. Plan a separately approved isolated restore with outbound integrations disabled and the old writer fenced before cutover.
9. Measure recovery and validate application integrity.

**Expected:** DR readiness record with Not tested clearly distinguished from Passed.

## 16. Lab 13 — Cost, quota and capacity acceptance

```text
GKE Standard or Autopilot mode:
Regional/zonal footprint:
Node VM / Autopilot workload cost:
Spot use and on-demand fallback:
Pod IP range and node headroom:
Upgrade surge capacity:
Load balancing and egress:
Persistent Disk/Filestore and snapshots:
Cloud NAT / VPN / Interconnect:
Logging, Monitoring and Prometheus:
Secret Manager and backup:
Budget threshold and owner:
```

The submitted web requests total 300m CPU and 384Mi at three replicas, or 600m and 768Mi at six. Recompute from admitted Pods and include rollout overlap, sidecars, disk fixtures and billing minimums. For a Standard pool upgrading in three zones with one surge node per zone, check up to three extra VMs, their primary IPs and Pod blocks separately.

### FinOps questions

- Are requests sized from measured usage and SLOs?
- Are Standard pools bounded and appropriately scaled?
- Are Autopilot resource constraints reflected in cost forecasts?
- Are orphaned disks, load balancers and logs reviewed?
- Is there budget headroom for zone failure and upgrades?
- Does every resource have a service and cost owner?

## 17. Lab 14 — Final operational handover

### Evidence template

```text
Google Cloud project / billing owner:
GKE cluster / location / mode:
Architecture and VPC diagram:
Node capacity / autoscaler bounds:
Pod ranges and Service allocation source:
Ingress/LB and DNS:
StorageClasses, PV/PVC and backups:
IAM / Kubernetes RBAC / Workload Identity:
Secret Manager controls:
Cloud Logging / Monitoring / alerts:
Application SLIs/SLOs:
Incident timeline and fault tree:
Upgrade readiness and blockers:
DR RPO/RTO and drill evidence:
Cost forecast and budget:
Known risks, owners and deadlines:
On-call and escalation:
Independent technical reviewer:
Outcome: Pass / Fail / Not run
```

### Scoring rubric

| Domain | Weight |
|---|---:|
| Identity and architecture | 10% |
| Capacity and scheduling | 15% |
| Networking and load balancing | 15% |
| Storage and data integrity | 15% |
| Security and workload identity | 15% |
| Monitoring and incident response | 15% |
| Upgrade, DR and FinOps | 15% |

Agree on required checks per domain in advance. Award the domain weight multiplied by passed checks divided by required checks. Report evidence coverage separately. A domain with three passes and one untested required check earns 11.25 of 15 points and remains incomplete. Mark missing evidence Not run and any failed required check Fail. Require all mandatory checks to pass before an overall Pass. Tabletop points cannot substitute for live evidence. Critical data integrity, security or unauthorized-access failures block an overall Pass regardless of weighted score.

## 18. Production runbooks

### A. Pending Pods during load

1. Inspect scheduler Events and Pod requests.
2. Review HPA desired/current replicas.
3. Check Standard pool limits or Autopilot constraints.
4. Inspect VM quota, Pod IP capacity and topology.
5. Apply approved scaling or scheduling changes.
6. Confirm application SLIs and cost recovery.

### B. Internal load balancer outage

1. Confirm frontend, backend health and ready EndpointSlices.
2. Inspect VPC firewall and hybrid routes.
3. Verify private DNS and TLS configuration.
4. Check NetworkPolicy and dataplane enforcement.
5. Run approved client connectivity tests.
6. Confirm transport recovery from the affected source and HTTP success where applicable.

### C. Persistent Disk attach failure

1. Inspect PVC/PV/Pod Events and VolumeAttachments.
2. Check disk/node zones and CSI driver.
3. Verify attachment limits and IAM.
4. Avoid force-detaching an active stateful volume.
5. Recover eligible capacity in the disk zone or fence the writer and follow the approved restore plan. Never alter PV affinity to disguise location.
6. Validate filesystem and database consistency.

### D. Workload identity authorization failure

1. Verify namespace and Kubernetes service account.
2. Inspect Workload Identity Federation pool and IAM binding.
3. Check Secret Manager resource-level permissions.
4. Validate DNS/network path to Google APIs.
5. Review audit logs without exposing secrets.
6. Confirm restored least-privilege access.

## 19. Troubleshooting matrix

| Symptom | Domain | Evidence |
|---|---|---|
| kubectl Unauthorized/Forbidden | Authentication or authorization | Check credentials for 401 and access decisions for 403 |
| Nodes NotReady | GKE/VM/network | Node conditions, operations |
| Pods Pending | Scheduler/autoscaler | Events, quotas, IP ranges |
| DNS timeouts | Cloud DNS, kube-dns or VPC | DNS and route evidence |
| Load balancer 503 | Backend/ingress | Health checks, endpoints |
| PVC Pending | CSI/topology | Consumer placement, binding mode and PVC events |
| Disk attach conflict | CSI attachment | VolumeAttachment, disk users and limits |
| Secret Manager denied | Workload identity | Principal and IAM binding |
| Upgrade blocked | PDB/API/quota | GKE operation, Events |
| Cost spike | Compute/network/storage | Billing and resource inventory |

## 20. Cleanup and safety

**Approved staging cleanup after section 7.** Save the evidence and confirm exclusive ownership in the same session. Stop on unexpected objects, changed identities or concurrent edits. The UID checks cannot prevent a simultaneous replacement. For a partial run, reconcile the actual inventory with the owner before removing anything.

```powershell
Confirm-Ch090Lab
Invoke-Ch086Kube -n ch090 get 'deployments,pods,services,hpa,pdb,pvc,ingresses' -o wide
```

Only for a successful section 10 run, confirm that no other consumer or recovery dependency exists. The Delete reclaim policy authorizes the storage controller to remove the Persistent Disk when the claim is released. Run only with explicit disposal approval.

```powershell
Confirm-Ch090Lab
$now = Invoke-Ch086Kube -n ch090 get pvc/data -o json | ConvertFrom-Json
$bound = Invoke-Ch086Kube get pv $pvName -o json | ConvertFrom-Json
if ($now.metadata.deletionTimestamp -or $bound.metadata.deletionTimestamp -or $bound.spec.csi.driver -cne 'pd.csi.storage.gke.io' -or !$diskId -or !$pv.metadata.uid -or $now.metadata.uid -cne $ids['pvc/data'] -or $now.spec.volumeName -cne $pvName -or $bound.metadata.uid -cne $pv.metadata.uid -or $bound.spec.claimRef.uid -cne $now.metadata.uid -or $bound.spec.csi.volumeHandle -cne $diskId -or $bound.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Storage mismatch' }
$liveDisk = Invoke-Ch086Cloud compute disks describe $diskName --zone $diskZone '--format=json(id,name,zone)' | ConvertFrom-Json
if (!$disk.id -or $liveDisk.id -cne $disk.id) { throw 'Disk replaced' }
if ((Read-Host 'Enter approved disposable disk volume handle') -cne $diskId) { throw 'Cancelled' }
Remove-Ch090Object 'pod/reader'
$inventory = Invoke-Ch086Kube -n ch090 get pods -o json | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $inventory.items) { throw 'Cannot confirm claim consumers' }
foreach ($item in $inventory.items) {
    if ($item.spec.volumes | Where-Object { $_.persistentVolumeClaim.claimName -ceq 'data' }) {
        throw 'Another Pod uses this claim. Stop and reconcile ownership.'
    }
}
Confirm-Ch090Binding
Remove-Ch090Object 'pvc/data'
Invoke-Ch086Kube get pv $pvName '--ignore-not-found'
Invoke-Ch086Cloud compute disks list "--filter=name=$diskName" '--format=table(name,id,zone)'
```

After reconciliation verify the PV is absent and the recorded disk is missing from a successful inventory. A failed query is inconclusive. Investigate residual charges with the storage owner. Never strip finalizers. Remove the application independently after reviewing the inventory.

```powershell
if ($ids.ContainsKey('hpa/web')) { Remove-Ch090Object 'hpa/web' }
Remove-Ch090Object 'service/web'
Remove-Ch090Object 'deployment/web'
Remove-Ch090Object 'pdb/web'
Invoke-Ch086Kube -n ch090 get 'deployments,pods,services,hpa,pdb,pvc'
```

Leave namespace retirement to the owner after full inventory. Retire the dedicated kubeconfig under workstation policy. Preserve shared networking, Filestore, snapshots and backups.

## 21. Acceptance checklist

- [ ] Charter, owners, budget and stop conditions approved.
- [ ] Project, identity, GKE cluster and kubeconfig verified.
- [ ] Standard/Autopilot and capacity inventory completed.
- [ ] VPC, secondary CIDRs and DNS inspected.
- [ ] Isolated application smoke test completed or marked Not run.
- [ ] HPA, scheduling and PDB behavior assessed.
- [ ] Ingress/load balancing architecture reviewed.
- [ ] Writer and replacement reader integrity test completed or marked Not run.
- [ ] IAM, RBAC and Workload Identity Federation audited.
- [ ] Logging, Monitoring and alert coverage reviewed.
- [ ] Multi-domain incident tabletop completed.
- [ ] Upgrade compatibility and change plan documented.
- [ ] DR dependencies and restore status recorded.
- [ ] Cost, quotas and operational owners reviewed.
- [ ] Handover report and acceptance score documented.
- [ ] Scoped cleanup, residual resources and cost ownership verified.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Part 18 milestone:** Chapters 086–090 have received a first content review. Runtime validation and independent technical review remain pending.

## 22. References

- [GKE Overview](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/kubernetes-engine-overview)
- [GKE Best Practices](https://docs.cloud.google.com/kubernetes-engine/docs/best-practices)
- [GKE Standard and Autopilot](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode)
- [GKE Cluster Autoscaler](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler)
- [GKE VPC-native Clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips)
- [GKE Load Balancing](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer)
- [GKE Persistent Storage](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes)
- [GKE Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [GKE Monitoring](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/configure-metrics)
- [GKE Release Channels](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/release-channels)
- [GKE Upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Disruption budgets](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [GKE node upgrade strategies](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies)
- [Backup for GKE scope](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/concepts/backup-for-gke)
- [StorageClass binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)

---

[← Previous · 089](089-gke-security-workload-identity-federation-iam-monitoring-and-upgrades.md) · [Chapter index](../README.md) · [Next · Chapter 091 — GitOps with Argo CD and Flux →](091-gitops-with-argo-cd-and-flux.md)
