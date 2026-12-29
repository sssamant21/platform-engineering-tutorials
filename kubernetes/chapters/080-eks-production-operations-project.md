# Chapter 080 — EKS Production Operations Project

**Track:** Kubernetes Administration · **Part 16 — Amazon EKS Administration (final capstone)**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, cloud platform, security, networking and application engineering teams  
**Prerequisites:** Chapters 076–079; approved EKS staging cluster; AWS CLI v2, kubectl, Windows PowerShell; optional Karpenter, AWS Load Balancer Controller, EBS CSI and Prometheus

## 1. Capstone mission and scenario

A customer-facing application on Amazon EKS experiences intermittent 5xx errors during batch ingestion. Some Pods have a node but fail sandbox creation as subnet addresses run low, a newly launched Karpenter node fails to become Ready, and a stateful component cannot schedule because replacement nodes are outside its EBS volume’s availability zone. Meanwhile, the team must verify IAM access, alert coverage, upgrade readiness, cost limits and disaster recovery procedures.

**Mission:** operate and troubleshoot an EKS staging cluster as a production platform: establish baselines, validate networking and storage, recover from simulated failures, enforce identity boundaries, measure SLIs, review capacity/cost, and produce an evidence-based readiness report.

**Safety:** this is an **approved staging-only** exercise. Do not disable production nodes, alter production security groups, modify live DNS, force-delete stateful Pods, revoke production IAM access, or upgrade production control planes. Tabletop simulations count as design exercises, not executed recovery tests.

### Capstone outcomes

1. Verify account, cluster, IAM and kubeconfig identity.
2. Inventory EKS control plane, managed nodes, Karpenter and add-ons.
3. Measure cluster capacity, Pod IP headroom and scheduling risk.
4. Validate CoreDNS, VPC CNI, Services and ingress health.
5. Test an isolated staging workload and persistent data path.
6. Audit access entries, RBAC and workload IAM.
7. Establish actionable alerts, logs and application SLIs.
8. Diagnose multi-layer incident injects without destructive changes.
9. Prepare safe upgrade and disaster recovery runbooks.
10. Produce an operational acceptance report with owners and evidence.

## 2. Reference architecture

| Dependency | Request or control path | Evidence |
|---|---|---|
| External traffic | DNS and listener to target group, then Pod IP or instance NodePort | Match target type, health reason and backend port |
| Internal traffic | CoreDNS resolves the Service, then the Service dataplane selects a ready backend | Compare HTTP response, EndpointSlices and readiness |
| Capacity | Scheduler evaluates requests and constraints. Karpenter can provision nodes for eligible unscheduled Pods | Pod events, NodeClaim conditions, node registration and readiness |
| Persistent state | Scheduler respects PV topology, CSI attaches and mounts the volume | Node AZ, PV affinity, EBS ID and verified data after remount |
| Identity | EKS authenticates operators. Workloads obtain AWS credentials separately | Access entries, RBAC, role sessions and audit records |

Use [Chapter 078](078-eks-networking-load-balancers-and-storage.md) to trace data paths. Collect metrics and logs independently of the backup repository. A successful internal HTTP request covers neither public DNS nor load balancer routing.

The AWS-managed EKS control plane is not a substitute for workload backups, application monitoring, IAM governance or node lifecycle management.

## 3. Exercise charter, roles and exit criteria

| Role | Responsibilities |
|---|---|
| Incident commander | Severity, timeline, decisions and communications |
| Platform SRE | Cluster, nodes, autoscaling and add-ons |
| Network engineer | VPC, CNI, DNS, ALB/NLB and security groups |
| DBRE/storage owner | EBS/EFS, backups and data integrity |
| Security owner | IAM, RBAC, audit and KMS |
| Application owner | Synthetic transactions and SLO acceptance |
| Observer | Evidence, timestamps and scoring |

### Illustrative acceptance objectives

| Measure | Example target |
|---|---|
| API availability | 99.9% monthly SLO (organizational target required) |
| Staging incident detection | Within 5 minutes |
| Staging service restoration | Within 30 minutes |
| Stateful data integrity | Exact checksum match |
| Node readiness | No unexpected NotReady nodes |
| Pending Pods | No unexplained sustained Pending Pods |
| Unauthorized access | Denied and auditable |
| Cost | Within approved test budget |

Agree on targets before starting. Record UTC onset, first actionable alert and first sustained recovery using the same clock. Define the required healthy interval, for example five consecutive one-minute checks. These targets are illustrative. A short staging run cannot establish monthly compliance.

### Stop conditions

- Unexpected production account/context.
- Unknown owner of shared resource.
- Missing backup or data protection.
- Risk of destructive cloud or storage changes.
- Cloud spend approaching approved budget.
- Security approval missing for IAM/network modifications.

## 4. Lab 1 — Verify account, cluster and operational baseline

Run [Chapter 079](079-eks-security-identity-monitoring-and-upgrades.md) section 3 in a fresh PowerShell session first. Keep its isolated kubeconfig, identity variables and helpers in that session. Use standard EKS with Linux EC2 workers and VPC CNI for the hands-on path. Adapt read-only observations to the actual installation. Only run sections 8, 10 and 18 with approval for the named staging resources and costs. Keep inventory and logs private.

```powershell
Confirm-Ch079Target
Invoke-Ch079Kube auth whoami
Invoke-Ch079Kube cluster-info
Invoke-Ch079Kube get nodes -o wide
Invoke-Ch079Kube get pods -A -o wide
$vpcId = $eks.resourcesVpcConfig.vpcId
if (!$vpcId) { throw 'Missing cluster VPC' }
```

Match the user and groups to the charter. Stop on unexpected identity, missing evidence or command errors. Record optional tests as Not run when prerequisites are absent. A permission error does not establish absence.

**Expected:** account, region, kubeconfig and EKS cluster identities match the approved exercise charter. A profile name does not guarantee that kubeconfig uses the same AWS identity.

## 5. Lab 2 — Inventory managed nodes and Karpenter

```powershell
$groups = Invoke-Ch079Aws eks list-nodegroups --cluster-name $cluster | ConvertFrom-Json
foreach ($group in $groups.nodegroups) {
    Invoke-Ch079Aws eks describe-nodegroup --cluster-name $cluster --nodegroup-name $group
}
Invoke-Ch079Aws eks list-addons --cluster-name $cluster
Invoke-Ch079Kube get nodes -L 'eks.amazonaws.com/nodegroup,karpenter.sh/nodepool,topology.kubernetes.io/zone'
$apis = Invoke-Ch079Kube api-resources -o name
foreach ($api in @('nodepools.karpenter.sh','nodeclaims.karpenter.sh','ec2nodeclasses.karpenter.k8s.aws')) {
    if ($apis -contains $api) { Invoke-Ch079Kube get $api -o wide }
}
Invoke-Ch079Kube get pdb -A
```

Check the controller owner and deployment separately. Discovery identifies served APIs, which can outlive their controllers. Trace a claim through launch, registration and initialization. An EC2 instance without a registered node warrants bootstrap, endpoint and node authentication checks. For a registered node inspect Ready, network plugin health, startup taints and expected resources.

### Inventory

```text
Managed node groups and min/desired/max:
Karpenter NodePools, NodeClasses and limits:
On-Demand / Spot distribution:
Node versions and AMI:
Taints, labels and zones:
PDB-sensitive workloads:
Core add-on hosting nodes:
Instance quotas:
Owner and monthly compute budget:
```

**Expected:** identify stable baseline capacity, elastic capacity and the lifecycle owner for each node.

## 6. Lab 3 — Measure resource, scheduling and IP capacity

```powershell
Invoke-Ch079Kube describe nodes
if ($apis -contains 'nodes.metrics.k8s.io') {
    Invoke-Ch079Kube top nodes
    Invoke-Ch079Kube top pods -A
}
Invoke-Ch079Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch079Kube get events -A '--sort-by=.metadata.creationTimestamp'
Invoke-Ch079Kube get resourcequotas -A
Invoke-Ch079Kube get limitranges -A
Invoke-Ch079Aws ec2 describe-subnets --filters "Name=vpc-id,Values=$vpcId" --query 'Subnets[].{Id:SubnetId,AZ:AvailabilityZone,FreeIPs:AvailableIpAddressCount,Vpc:VpcId}'
```

The resource metrics API supplies current usage. For placement, subtract scheduled requests including DaemonSets from allocatable capacity, avoiding double-counting reserved resources. Check per-node fit, Pod slots and eligible zones. Events here sort by creation time. Inspect the latest observation separately.

**Worked example.** One eligible node has 2,000m CPU, 4 GiB and five Pod slots left. Each replica requests 400m and 1 GiB. CPU fits five, memory four and slots five. If only three additional Pod addresses are available after reserves and there is no warm capacity, at most three replicas fit. A six-replica surge is short by three. Map actual Pod subnets separately in a shared VPC. Prefix mode also requires contiguous IPv4 /28 blocks.

### Capacity model

```text
Peak requested CPU and memory:
Node allocatable CPU and memory:
DaemonSet/system overhead:
Pod count and IP warm pool:
Subnet free IPs by AZ:
EC2 instance/ENI limits:
Spot capacity assumptions:
Zone-failure headroom:
Karpenter NodePool limits:
Expected peak and steady-state cost:
```

**Expected:** a capacity finding with a specific binding constraint, not just average node CPU.

## 7. Lab 4 — Inspect VPC CNI, CoreDNS and service discovery

```powershell
Invoke-Ch079Kube -n kube-system get daemonset aws-node
Invoke-Ch079Kube -n kube-system get deployment coredns
Invoke-Ch079Kube -n kube-system get service kube-dns
Invoke-Ch079Kube -n kube-system get pods -o wide
Invoke-Ch079Kube get services -A
Invoke-Ch079Kube get endpointslices -A
Invoke-Ch079Kube -n kube-system logs deployment/coredns '--tail=100'
```

### Validation questions

1. Are Pod IPs allocated from expected subnets?
2. Does the CNI have enough ENI/IP capacity for scaling?
3. Are CoreDNS Pods spread and available?
4. Do the Service EndpointSlices contain ready endpoints?
5. Are private AWS endpoints/NAT paths available?
6. Is NetworkPolicy enforcement actually configured?

**Expected:** DNS, Service and CNI health baselines recorded.

## 8. Lab 5 — Deploy a disposable staging application

Use a new exclusive namespace. Review the manifests locally and substitute approved immutable BusyBox digests with the required applets throughout. Save `ch080-app.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch080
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
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch080-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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
  namespace: ch080
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
  type: ClusterIP
```

```powershell
Confirm-Ch079Target
$labUid = Invoke-Ch079Kube create namespace ch080 -o 'jsonpath={.metadata.uid}'
$ids = @{}
function Confirm-Ch080Lab {
    Confirm-Ch079Target
    $currentUid = Invoke-Ch079Kube get namespace ch080 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $currentUid -cne $labUid) { throw 'Namespace changed' }
}
function New-Ch080Resources($file, $names) {
    Confirm-Ch080Lab
    $reviewed = (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash
    Invoke-Ch079Kube -n ch080 create '--dry-run=server' -f $file
    Confirm-Ch080Lab
    if (!$reviewed -or (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -cne $reviewed) {
        throw 'Manifest changed during admission preview'
    }
    $records = Invoke-Ch079Kube -n ch080 create -f $file -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
    $seen = @{}
    foreach ($entry in (($records -join '') -split ';')) {
        if (!$entry) { continue }
        $key, $value = $entry -split '=', 2
        $key = $key.ToLowerInvariant() -replace '^persistentvolumeclaim/', 'pvc/'
        if (!$value -or $key -notin $names -or $seen.ContainsKey($key)) { throw 'Unexpected creation record' }
        $seen[$key] = $value
    }
    if ($seen.Count -ne $names.Count) { throw 'Incomplete creation evidence. Inspect partial setup.' }
    foreach ($key in $names) { $ids[$key] = $seen[$key] }
}
function Remove-Ch080Resource($name) {
    Confirm-Ch080Lab
    $uid = Invoke-Ch079Kube -n ch080 get $name -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$name]) { throw 'Object changed' }
    Invoke-Ch079Kube -n ch080 delete $name '--cascade=foreground' '--timeout=120s'
}
New-Ch080Resources '.\ch080-app.yaml' @('deployment/web','service/web')
Invoke-Ch079Kube -n ch080 rollout status deployment/web '--timeout=180s'
Invoke-Ch079Kube -n ch080 get pods -o wide
Invoke-Ch079Kube -n ch080 get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
$body = Invoke-Ch079Kube -n ch080 exec deployment/web -c web '--' wget -T 5 -qO- http://web/
if (@($body).Count -ne 1 -or [string]$body -cne 'ch080-ok') { throw 'Service probe failed' }
```

Expect two Ready Pods, two distinct ready backend IPs on port 8080 and the expected response via port 80. Record actual node and zone distribution. A single request cannot demonstrate both replicas served traffic. This ClusterIP test creates no AWS load balancer. Never reuse an existing namespace. UID comparisons cannot prevent concurrent replacements. Stop on partial creation or concurrent edits and reconcile the inventory with the owner.

## 9. Lab 6 — Validate ingress and load balancer operational health

```powershell
Invoke-Ch079Kube get ingress -A
Invoke-Ch079Kube get ingressclasses
Invoke-Ch079Kube -n kube-system get deployment aws-load-balancer-controller '--ignore-not-found'
Invoke-Ch079Kube get services -A
if ($apis -contains 'targetgroupbindings.elbv2.k8s.aws') {
    Invoke-Ch079Kube get targetgroupbindings.elbv2.k8s.aws -A
}
```

Controller-specific resources are optional. If no staging ALB/NLB exists, run the following as a tabletop instead of creating a billable load balancer.

For an existing approved target group follow Chapter 078 section 10 using its AWS profile and Region settings, or use the equivalent read-only calls below. Match the ARN to the expected account, VPC and listener before interpreting results.

```powershell
$tg = Read-Host 'Approved target group ARN or blank for tabletop'
if ($tg) {
    Invoke-Ch079Aws elbv2 describe-target-groups --target-group-arns $tg
    Invoke-Ch079Aws elbv2 describe-target-health --target-group-arn $tg
}
```

### ALB/NLB acceptance

- Controller reconciliation healthy.
- Expected target type (IP or instance).
- Subnet discovery and security groups reviewed.
- For TLS listeners, verify hostname, chain and expiration.
- Check protocol and port, plus path and success codes for HTTP checks.
- No unexpected internet-facing ingress.
- Error rate and latency visible in monitoring.
- Ownership tags and teardown plan recorded.

## 10. Lab 7 — Validate EBS CSI and data integrity

```powershell
Invoke-Ch079Kube get csidrivers
Invoke-Ch079Kube get storageclasses -o yaml
Invoke-Ch079Kube get pv
Invoke-Ch079Kube get pvc -A
if ($apis -contains 'volumesnapshotclasses.snapshot.storage.k8s.io') {
    Invoke-Ch079Kube get volumesnapshotclasses
}
```

Optional billable exercise after section 8. Use a fresh dynamic volume with the standard EBS CSI driver on EC2. Review encryption, KMS grants, zone capacity, reclaim policy and teardown authorization first. Auto Mode uses a separate provisioner. Replace `approved-gp3` in the class check and manifest together. Save `ch080-write.yaml`.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: data
  namespace: ch080
spec:
  accessModes: ["ReadWriteOnce"]
  storageClassName: approved-gp3
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: Pod
metadata:
  name: writer
  namespace: ch080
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
          printf 'ch080-eks-data-checkpoint\n' > /data/checkpoint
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

Save `ch080-read.yaml`. The reader cannot create a missing checkpoint.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: reader
  namespace: ch080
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

With WaitForFirstConsumer, a claim can stay Pending until a consumer is scheduled. Create both writer and claim before waiting. ReadWriteOnce restricts read-write mounting to one node and does not enforce a single Pod writer.

```powershell
$scName = 'approved-gp3'
$sc = Invoke-Ch079Kube get storageclass $scName -o json | ConvertFrom-Json
if ($sc.provisioner -ne 'ebs.csi.aws.com' -or $sc.parameters.type -ne 'gp3' -or $sc.parameters.encrypted -ne 'true' -or $sc.volumeBindingMode -ne 'WaitForFirstConsumer' -or $sc.reclaimPolicy -ne 'Delete') { throw 'Check storage class' }
$expectedHash = '46fe11482d683e5534fc1ad022aa5d7feca4d62fbf0c4370a7d54ac3aa79d6e6'
function Test-Ch080Checkpoint($pod) {
    Invoke-Ch079Kube -n ch080 wait '--for=jsonpath={.status.phase}=Succeeded' $pod '--timeout=300s'
    $uid = Invoke-Ch079Kube -n ch080 get $pod -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$pod]) { throw 'Checkpoint Pod changed' }
    $line = Invoke-Ch079Kube -n ch080 logs $pod -c check
    $after = Invoke-Ch079Kube -n ch080 get $pod -o 'jsonpath={.metadata.uid}'
    if ($after -cne $uid -or @($line).Count -ne 1 -or [string]$line -cnotmatch "^$expectedHash\s+/data/checkpoint$") { throw 'Unexpected checkpoint' }
    $line
}
New-Ch080Resources '.\ch080-write.yaml' @('pvc/data','pod/writer')
Test-Ch080Checkpoint 'pod/writer'
$claim = Invoke-Ch079Kube -n ch080 get pvc/data -o json | ConvertFrom-Json
if (!$claim.metadata.uid -or $claim.metadata.deletionTimestamp -or !$claim.spec.volumeName -or
    $claim.metadata.uid -cne $ids['pvc/data'] -or $claim.status.phase -ne 'Bound' -or $claim.spec.storageClassName -ne $scName) { throw 'Check claim' }
$pvName = $claim.spec.volumeName
$pv = Invoke-Ch079Kube get pv $pvName -o json | ConvertFrom-Json
$volume = $pv.spec.csi.volumeHandle
if (!$pv.metadata.uid -or $pv.metadata.deletionTimestamp -or $pv.status.phase -ne 'Bound' -or
    $pv.spec.claimRef.namespace -cne 'ch080' -or $pv.spec.claimRef.name -cne 'data' -or
    $pv.spec.claimRef.uid -cne $claim.metadata.uid -or $pv.spec.csi.driver -ne 'ebs.csi.aws.com' -or $volume -notmatch '^vol-[a-f0-9]+$') { throw 'Check binding' }
$rawDisk = Invoke-Ch079Aws ec2 describe-volumes --volume-ids $volume
$volumes = @(($rawDisk | ConvertFrom-Json -ErrorAction Stop).Volumes)
if ($volumes.Count -ne 1 -or $volumes[0].VolumeId -cne $volume -or
    $volumes[0].Encrypted -isnot [bool] -or !$volumes[0].Encrypted -or $volumes[0].VolumeType -cne 'gp3') { throw 'Unexpected EBS inventory' }
$volumes[0] | Select-Object VolumeId,AvailabilityZone,VolumeType,Encrypted,State
Invoke-Ch079Kube -n ch080 get pod/writer -o wide
```

Record the PV UID, volume ID, AZ, encryption and node. Stop on mismatches. After the writer is removed, verify CSI unmount evidence on the node before claiming a remount. The reader may run on the same node.

```powershell
Remove-Ch080Resource 'pod/writer'
function Confirm-Ch080Binding {
    $live = Invoke-Ch079Kube -n ch080 get pvc/data -o json | ConvertFrom-Json
    $disk = Invoke-Ch079Kube get pv $pvName -o json | ConvertFrom-Json
    if ($live.metadata.deletionTimestamp -or $live.status.phase -ne 'Bound' -or
        $disk.metadata.deletionTimestamp -or $disk.status.phase -ne 'Bound' -or
        $disk.spec.csi.driver -cne 'ebs.csi.aws.com' -or $live.metadata.uid -cne $ids['pvc/data'] -or $live.spec.volumeName -cne $pvName -or
        !$pv.metadata.uid -or $disk.metadata.uid -cne $pv.metadata.uid -or $disk.spec.claimRef.uid -cne $live.metadata.uid -or
        $disk.spec.csi.volumeHandle -cne $volume) { throw 'Storage changed during remount' }
}
Confirm-Ch080Binding
New-Ch080Resources '.\ch080-read.yaml' @('pod/reader')
Test-Ch080Checkpoint 'pod/reader'
Confirm-Ch080Binding
Invoke-Ch079Kube -n ch080 get pod/reader -o wide
```

Both hashes must match the known fixture including the final LF. This checks cross-Pod persistence. It cannot prove cross-node failover, backup recovery or database consistency. An expired Pod leaves storage billable. On failure preserve events and logs, then reconcile charges and cleanup with the owner.

## 11. Lab 8 — Audit IAM, access entries and workload identity

```powershell
Confirm-Ch079Target
$access = Invoke-Ch079Aws eks describe-cluster --name $cluster --query 'cluster.accessConfig' | ConvertFrom-Json
$mode = $access.authenticationMode
if ($mode -notin @('API','API_AND_CONFIG_MAP','CONFIG_MAP')) { throw 'Unknown authentication mode' }
if ($mode -ne 'CONFIG_MAP') { Invoke-Ch079Aws eks list-access-entries --cluster-name $cluster }
if ($mode -ne 'API') { Invoke-Ch079Kube -n kube-system get configmap aws-auth '--ignore-not-found' -o yaml }
Invoke-Ch079Aws eks list-pod-identity-associations --cluster-name $cluster
Invoke-Ch079Kube get clusterrolebindings
Invoke-Ch079Kube get rolebindings -A
Invoke-Ch079Kube get serviceaccounts -A
```

Use Chapter 079 sections 4–9 to inspect actual policy scopes, effective privileges, workload credentials and audit events. An identity inventory alone cannot prove that access is restricted. Record one allowed and one denied operation on synthetic resources, with the principal and audit evidence.

### Security gates

- Break-glass administrator access exists and is audited.
- Routine operators use least-privilege RBAC.
- Applications do not rely on overly broad node IAM roles.
- Pod Identity/IRSA associations are explicit and scoped.
- Secrets/KMS access is least privilege.
- Network policies and Pod Security controls are validated.
- CloudTrail and EKS audit logging support investigations.

**Expected:** access matrix, remediation list and security owner sign-off.

## 12. Lab 9 — Build an actionable observability scorecard

```powershell
Invoke-Ch079Aws eks describe-cluster --name $cluster --query 'cluster.logging'
Invoke-Ch079Aws logs describe-log-groups --log-group-name-prefix "/aws/eks/$cluster/"
Invoke-Ch079Kube get nodes
Invoke-Ch079Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch079Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

### Scorecard

| SLI or operational signal | Evidence | Owner |
|---|---|---|
| Application API success rate | Eligible request counts and failures, separate synthetic probes | App/SRE |
| Node Ready and pressure | Kubernetes/CloudWatch metrics | Platform |
| Pending Pod duration | kube-state-metrics/Events | Platform |
| Pod IP allocation failures | VPC CNI logs/metrics | Network |
| CoreDNS errors/latency | CoreDNS metrics | Network |
| ALB/NLB unhealthy targets | CloudWatch/target groups | App/network |
| EBS CSI attach failures | CSI logs/PVC Events | DBRE/platform |
| IAM changes/auth failures | CloudTrail/EKS audit | Security |
| Cost anomaly | AWS Budgets/Cost Explorer | FinOps |

**Example calculation.** Define eligible requests and failure classes in advance. In a 10-minute window with 20,000 eligible requests and 60 failures, success is 99.7%. The 0.3% failure rate consumes budget at three times the rate allowed by a 99.9% request-based SLO. This sample does not establish a monthly breach. With zero requests report no traffic, and investigate missing telemetry separately.

Each alert should include severity, actionable threshold, runbook, dashboard, owner and escalation.

## 13. Lab 10 — Simulate a multi-layer EKS incident

**Tabletop injects — no destructive cloud actions required:**

| Inject | Expected diagnosis |
|---|---|
| Subnet free IPs fall below scaling requirement | CNI/IP capacity investigation |
| FailedScheduling without node assignment | Requests, taints, volume affinity and NodePool limits |
| Karpenter NodeClaim launched but node NotReady | Bootstrap, IAM, CNI, security groups |
| ALB targets unhealthy | Readiness, EndpointSlices, SG, health path |
| Assigned Pod with FailedAttachVolume | Prior attachment, CSI errors and node attachment limits |
| Workload cannot read S3 | Pod Identity/IRSA permissions |
| Audit log gap discovered | EKS logging and retention configuration |
| Upgrade reveals deprecated API | Compatibility and rollback decision |

### Incident response sequence

1. Declare severity and record UTC timeline.
2. Separate customer symptoms from underlying platform signals.
3. Identify the first failing dependency.
4. Verify cloud identity and cluster context.
5. Prefer reversible, scoped remediations.
6. Validate SLOs, data integrity and security after each action.
7. Record root cause, contributing factors and prevention owners.

**Worked incident.** At 12:00 UTC failures begin. At 12:03 an alert fires. Existing replicas serve traffic but new Pods show FailedCreatePodSandBox on assigned nodes. Check the local aws-node logs and subnet allocations before blaming the scheduler. In the tabletop, pause further batch expansion and restore approved IP headroom. If checks remain healthy from 12:21 through confirmation at 12:26, detection took three minutes and confirmed restoration took 26 minutes. Keep the unrelated EBS placement issue open until same-AZ capacity and data integrity are verified. Label all simulated timestamps explicitly.

## 14. Lab 11 — Prepare EKS upgrade and maintenance readiness

```powershell
Invoke-Ch079Aws eks describe-cluster --name $cluster --query 'cluster.{Version:version,Status:status,Platform:platformVersion}'
Invoke-Ch079Aws eks list-addons --cluster-name $cluster
Invoke-Ch079Aws eks list-nodegroups --cluster-name $cluster
Invoke-Ch079Aws eks list-updates --name $cluster
Invoke-Ch079Aws eks list-insights --cluster-name $cluster
Invoke-Ch079Aws eks describe-cluster-versions
Invoke-Ch079Kube get pdb -A
Invoke-Ch079Kube get apiservices
Invoke-Ch079Kube get crds
```

### Upgrade gates

- Supported target Kubernetes version and API compatibility.
- Add-on, controller, Karpenter and CSI version matrix.
- Node/AMI update strategy and disruption budgets.
- Sufficient subnet IPs, spare compute and EC2 quotas.
- Valid workload and database backups.
- Observability and application acceptance checks.
- Approved change window and owner communications.
- Advance one minor at a time. Rehearse in staging, validate API access and admission, then canary compatible add-ons and workers according to the tested dependency order.
- Record the completion time and review Chapter 079 section 13. Eligible in-place upgrades allow rollback to the preceding supported minor within seven days of completion. Check ACTIVE status, support policy, feature compatibility, worker skew and rollback readiness insights. Stop on unresolved blockers.
- A rollback preserves cluster state and persistent data. It does not revert migrations or add-ons. Prepare a tested fix or fenced recovery into a separate cluster when rollback is unsafe or unavailable.

**Expected:** a staged upgrade runbook. No control-plane upgrade is performed by this chapter.

## 15. Lab 12 — Disaster recovery and cost readiness

Use Chapters 071–075 as the disaster recovery baseline.

### Recovery checklist

1. Confirm independent backup repository and access.
2. Validate PVC data backups, not only Kubernetes manifests.
3. Confirm database-native recovery and transaction-log coverage.
4. Verify cross-region IAM/KMS and image availability.
5. Inventory target VPC/subnets, CSI, CRDs and StorageClasses.
6. Document single-writer fencing and GitOps recovery.
7. Define DNS/ingress cutover authority.
8. Measure RPO/RTO during a separately approved staging DR exercise.

If the outage began at 10:00 UTC and the last verified recoverable commit was at 09:56, the potential data loss is four minutes. Validated service at 10:24 gives 24 minutes of recovery time. Compare both with agreed objectives. A five-minute RPO passes this example while a 20-minute RTO fails. Treat this as a worked example only.

### Cost worksheet

```text
EKS cluster hourly cost:
Managed node group EC2 hours:
Karpenter On-Demand and Spot hours:
EBS/EFS and snapshots:
ALB/NLB capacity and hours:
NAT gateway and data transfer:
CloudWatch/Prometheus/Grafana:
Backup and DR storage:
Budget alert threshold:
Resource tags and cleanup owner:
```

Calculate each usage quantity times its approved regional unit rate. For example, three extra workers for two hours add six instance-hours. Include resources that survive the exercise, avoid counting the same instance twice and reconcile estimates with billing after teardown.

## 16. Lab 13 — Final acceptance and operational handover

### Handover package

```text
Cluster/account/region:
Change approval:
Architecture and network diagram:
Managed node group and Karpenter inventory:
Pod IP capacity and quotas:
Load balancer and ingress ownership:
EBS/EFS and backup inventory:
IAM/RBAC access matrix:
Dashboards and alert routes:
Application SLI/SLO evidence:
Incident timeline and recovery actions:
Upgrade compatibility matrix:
DR RPO/RTO targets and exercise status:
Monthly cost estimate and budget:
Known risks and remediation owners:
On-call escalation:
Independent technical reviewer:
Overall outcome: Pass / Fail / Not run
```

### Scoring rubric

| Domain | Weight |
|---|---:|
| Cluster identity and architecture | 10% |
| Compute and scheduling | 15% |
| Networking and ingress | 15% |
| Storage and data integrity | 15% |
| Security and workload identity | 15% |
| Monitoring and incident response | 15% |
| Upgrade, DR and cost readiness | 15% |

Record Pass, Fail or Not run per domain with a timestamp, evidence link and accountable owner. Award the full weight only for a verified Pass. Report earned points out of 100 without renormalizing skipped domains. A failed required check means Fail. Otherwise any missing required evidence means Not run. Overall Pass requires all seven domains and every required safety gate to pass. A tabletop can meet a planning objective only. Missing runtime or independent review evidence keeps the chapter Draft.

## 17. Troubleshooting matrix

| Symptom | Likely domain | Investigation |
|---|---|---|
| API unreachable | Endpoint/network/IAM | EKS endpoint, STS, kubeconfig |
| Pods Pending | Scheduling or sandbox creation | Check nodeName and Events before diagnosing IP pressure |
| Nodes NotReady | Bootstrap/CNI/EC2 | Node conditions, EC2 logs |
| CoreDNS timeouts | DNS/CNI/network policy | CoreDNS, routes, Service |
| ALB target unhealthy | App/SG/ingress | EndpointSlices, target health |
| PVC Pending | CSI/StorageClass | PVC Events, driver |
| EBS attachment conflict | Prior attachment or attachment limit | PV topology, VolumeAttachment |
| S3 AccessDenied | Pod Identity/IRSA/IAM | Association, trust, CloudTrail |
| Monitoring gaps | Exporter/log config | Targets, retention, EKS logging |
| Upgrade regression | Add-on/API/webhook incompatibility | Compatibility matrix, Events |
| Cost anomaly | EC2/NAT/LB/EBS/logs | Tagged usage, budgets |

## 18. Cleanup and cost safeguards

Save evidence first. In the same exclusive session inspect all objects and verify no other consumers exist. On partial runs or ownership changes stop and reconcile with the staging owner. Never remove finalizers or delete the namespace to clear an error.

```powershell
Confirm-Ch080Lab
Invoke-Ch079Kube -n ch080 get 'deployments,pods,services,pvc' -o wide
```

Only after a successful storage exercise and explicit disposal approval, check the original claim, PV and EBS identities. Skip this block if storage was not provisioned.

```powershell
Confirm-Ch080Lab
$now = Invoke-Ch079Kube -n ch080 get pvc/data -o json | ConvertFrom-Json
$bound = Invoke-Ch079Kube get pv $pvName -o json | ConvertFrom-Json
if (!$volume -or !$pv.metadata.uid -or $now.metadata.uid -cne $ids['pvc/data'] -or $now.spec.volumeName -cne $pvName -or $bound.metadata.uid -cne $pv.metadata.uid -or $bound.spec.claimRef.uid -cne $now.metadata.uid -or $bound.spec.csi.volumeHandle -cne $volume -or $bound.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Storage mismatch' }
if ((Read-Host 'Enter approved disposable EBS ID') -cne $volume) { throw 'Cancelled' }
Remove-Ch080Resource 'pod/reader'
$pods = Invoke-Ch079Kube -n ch080 get pods -o json | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $pods.items) { throw 'Missing consumer inventory' }
foreach ($item in $pods.items) {
    if ($item.spec.volumes | Where-Object { $_.persistentVolumeClaim.claimName -ceq 'data' }) {
        throw 'Another Pod references the claim. Stop and review ownership.'
    }
}
$finalClaim = Invoke-Ch079Kube -n ch080 get pvc/data -o json | ConvertFrom-Json -ErrorAction Stop
$finalPv = Invoke-Ch079Kube get pv $pv.metadata.name -o json | ConvertFrom-Json -ErrorAction Stop
if ($finalClaim.metadata.uid -cne $ids['pvc/data'] -or $finalClaim.metadata.deletionTimestamp -or
    $finalClaim.spec.volumeName -cne $pv.metadata.name -or $finalClaim.status.phase -ne 'Bound' -or
    $finalPv.metadata.uid -cne $pv.metadata.uid -or $finalPv.metadata.deletionTimestamp -or
    $finalPv.status.phase -ne 'Bound' -or $finalPv.spec.claimRef.uid -cne $finalClaim.metadata.uid -or
    $finalPv.spec.csi.driver -cne 'ebs.csi.aws.com' -or $finalPv.spec.csi.volumeHandle -cne $volume -or
    $finalPv.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Recheck storage before deletion' }
Remove-Ch080Resource 'pvc/data'
Invoke-Ch079Kube get pv $pvName '--ignore-not-found'
$inventory = Invoke-Ch079Aws ec2 describe-volumes --filters "Name=volume-id,Values=$volume"
$reply = $inventory | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $reply.Volumes -or @($reply.Volumes).Count -ne 0) {
    throw 'EBS deletion unconfirmed. Repeat the inventory read after reconciliation.'
}
```

Repeat only the read commands during reconciliation. Confirm successful reads show no PV and an empty Volumes list. Investigate remaining resources or permission errors. Remove the reviewed application separately.

```powershell
Remove-Ch080Resource 'service/web'
Remove-Ch080Resource 'deployment/web'
Invoke-Ch079Kube -n ch080 get 'deployments,pods,services,pvc'
```

Leave namespace retirement to its owner after full inventory. Retire the local kubeconfig under workstation policy. Check retained charges, including additional nodes, without deleting shared infrastructure.

## 19. Capstone acceptance checklist

- [ ] Exercise charter, owners, cost ceiling and stop conditions approved.
- [ ] AWS account, region and Kubernetes context verified.
- [ ] Managed node group/Karpenter inventory completed.
- [ ] Scheduling, requests and Pod IP capacity measured.
- [ ] VPC CNI, CoreDNS and Services reviewed.
- [ ] Disposable application deployed or marked Not run.
- [ ] Ingress/load balancer health validated or tabletop completed.
- [ ] Writer and read-only reader checksums verified or marked Not run.
- [ ] EKS access entries, RBAC and workload identity audited.
- [ ] Control-plane logs, alerts and application SLIs reviewed.
- [ ] Multi-layer incident simulation documented.
- [ ] Upgrade compatibility and maintenance runbook approved.
- [ ] Backup/DR readiness and cost ownership reviewed.
- [ ] Final handover and remediation owners documented.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Part 16 review milestone.** Chapters 076–080 have received a first content review. Runtime validation and independent technical review remain pending.

## 20. References

- [Amazon EKS User Guide](https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html)
- [Amazon EKS Best Practices Guide](https://docs.aws.amazon.com/eks/latest/best-practices/introduction.html)
- [EKS Managed Node Groups](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-groups.html)
- [Karpenter Documentation](https://karpenter.sh/docs/)
- [Amazon VPC CNI](https://docs.aws.amazon.com/eks/latest/userguide/managing-vpc-cni.html)
- [AWS Load Balancer Controller](https://kubernetes-sigs.github.io/aws-load-balancer-controller/latest/)
- [EKS EBS CSI](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html)
- [EKS Access Entries](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html)
- [EKS Pod Identities](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [EKS Control Plane Logging](https://docs.aws.amazon.com/eks/latest/userguide/control-plane-logs.html)
- [EKS Update Cluster](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [EKS rollback eligibility](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html)
- [StorageClass binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Karpenter NodeClaim lifecycle](https://karpenter.sh/docs/concepts/nodeclaims/)
- [ALB target modes](https://docs.aws.amazon.com/eks/latest/userguide/alb-ingress.html)
- [Pod lifecycle and Pending phase](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [IPv4 prefix allocation](https://docs.aws.amazon.com/eks/latest/best-practices/prefix-mode-linux.html)

---

[← Previous · 079](079-eks-security-identity-monitoring-and-upgrades.md) · [Chapter index](../README.md) · [Next · Chapter 081 — Azure AKS Architecture and Provisioning →](081-azure-aks-architecture-and-provisioning.md)
