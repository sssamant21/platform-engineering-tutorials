# Chapter 078 — EKS Networking, Load Balancers and Storage

**Track:** Kubernetes Administration · **Part 16 — Amazon EKS Administration**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, AWS network and storage engineers  
**Prerequisites:** Chapters 026–030, 036–040, 076–077; AWS CLI v2, kubectl, Windows PowerShell; approved EKS staging cluster; appropriate IAM permissions

## 1. Production incident scenario

A production EKS application experiences intermittent connection failures. Some Pods have a node but fail sandbox creation as subnet IPs run low, an internet-facing ALB shows unhealthy targets, and a PostgreSQL Pod cannot schedule because replacement capacity is in another availability zone. The team must separate Kubernetes scheduling problems from AWS VPC, load balancer and CSI storage failures.

**Mission:** map the EKS network and storage data paths, validate AWS integrations, deploy bounded staging tests, diagnose representative failures and document production-safe recovery procedures.

**Safety:** Changing subnets, security groups, VPC CNI settings, load balancers, StorageClasses or PV reclaim policies can disrupt workloads or incur charges. All mutating exercises require an approved staging cluster, budget and rollback plan.

### Learning outcomes

1. Explain Pod, node, Service and external traffic flows in EKS.
2. Diagnose VPC CNI ENI/IP allocation and subnet exhaustion.
3. Validate CoreDNS, kube-proxy, network policy and service discovery.
4. Compare ALB and NLB integrations with AWS Load Balancer Controller.
5. Understand ingress target types, health checks, TLS and subnet discovery.
6. Provision and troubleshoot EBS CSI-backed persistent volumes.
7. Evaluate EFS CSI for shared ReadWriteMany workloads.
8. Plan storage topology, EBS availability-zone placement and backup.
9. Identify IAM, security group, KMS, quota and cost dependencies.
10. Build incident runbooks for networking, ingress and persistent storage.

## 2. EKS networking and storage architecture

| Path | What carries the traffic | First check |
|---|---|---|
| Internal client | Service DNS name resolves to ClusterIP, then the Service dataplane selects a ready backend | Compare name, ClusterIP and Pod IP from the same client |
| ALB or NLB with IP targets | Listener to target group to Pod IP and target port | Match registered IPs and ports to EndpointSlices |
| ALB or NLB with instance targets | Listener to target group to node IP and NodePort, then Service forwarding to a Pod | Check the allocated NodePort and externalTrafficPolicy |
| EBS | CSI controller provisions and attaches a zonal block volume, node plugin mounts it | Compare PV node affinity with eligible nodes |
| EFS | Node mounts a shared filesystem through an NFS mount target | Check DNS, network access and POSIX identity |

The controller reads Kubernetes objects to configure AWS. With IP targets the load balancer sends packets directly to the backend, bypassing the Service virtual IP. For the ALB example below, switching to instance mode also requires a NodePort or LoadBalancer Service with a node port.

**Responsibility boundary:** AWS operates managed services such as EKS control-plane infrastructure and the underlying EBS/EFS platforms. The customer configures VPC routes, security groups, IAM, load balancer controllers, CSI add-ons, StorageClasses, Kubernetes Services, workloads and recovery procedures.

## 3. Lab 1 — Establish account, cluster and network inventory

Use a standard IPv4 EKS cluster with Linux EC2 workers. For an existing approved cluster, follow [Chapter 076](076-amazon-eks-architecture-and-provisioning.md) sections 3–6 and 12 for identity, cluster lookup and isolated kubeconfig only. Skip provisioning. Keep the same PowerShell session. Match the caller ARN, cluster ARN and VPC to the approved record before proceeding. Keep logs and identifiers private.

```powershell
Confirm-Ch076Account
Confirm-Ch076Cluster
$awsOptions = @('--profile', $awsProfile, '--region', $region, '--no-cli-pager')
$raw = aws eks describe-cluster --name $cluster @awsOptions --output json
if ($LASTEXITCODE -ne 0 -or !$raw) { throw 'Cannot verify cluster' }
$target = ($raw | ConvertFrom-Json).cluster
if (!$approvedArn -or $target.arn -cne $approvedArn -or !$vpcId -or $target.resourcesVpcConfig.vpcId -ne $vpcId -or $target.endpoint -cne $eks.endpoint -or $target.status -ne 'ACTIVE') { throw 'Cluster mismatch' }
$target.arn
function Invoke-Ch078 {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed, stop and inspect' }
}
Invoke-Ch078 get nodes -o wide
Invoke-Ch078 get pods -A -o wide
```

### Inventory worksheet

```text
Cluster and VPC:
Region / availability zones:
Public and private subnet IDs:
Subnet free IPs:
VPC CNI version:
CoreDNS / kube-proxy versions:
Ingress controller:
ALB/NLB ownership:
EBS CSI version:
EFS CSI version:
StorageClasses and reclaim policies:
KMS keys:
Network policy implementation:
Security group / IAM owner:
```

## 4. Lab 2 — Inspect VPC, subnet and route capacity

```powershell
$filter = "Name=vpc-id,Values=$vpcId"
aws ec2 describe-vpcs --vpc-ids $vpcId @awsOptions
aws ec2 describe-subnets --filters $filter @awsOptions --query 'Subnets[].{Id:SubnetId,AZ:AvailabilityZone,FreeIPs:AvailableIpAddressCount,Tags:Tags}' --output json
aws ec2 describe-route-tables --filters $filter @awsOptions
aws ec2 describe-security-groups --filters $filter @awsOptions
```

Stop on any AWS CLI failure. Map node ENIs, Pod subnets, cluster interfaces and load balancer subnets separately. A shared VPC includes unrelated resources. Check explicit route associations and the main table for implicit associations.

### IP capacity design

- Account for EC2 node primary IPs, VPC CNI secondary IPs or prefixes, and warm allocation.
- Understand instance-type ENI and per-ENI address limits.
- Evaluate custom networking and prefix delegation only with a supported design.
- Reserve free IPs for scaling, node replacements, load balancers and zone failures.
- Watch subnet CIDR fragmentation when using prefix delegation.
- Validate route tables, NAT or VPC endpoints for private nodes.

For example, 80 free IPv4 addresses minus 48 additional secondary addresses, 4 new node addresses and a 16-address reserve leaves 12. Count only new allocations. In prefix mode even 80 scattered free addresses may yield zero contiguous /28 blocks (16 addresses each). Check each subnet separately.

**Expected:** a documented Pod IP capacity budget and subnet growth threshold.

## 5. Lab 3 — Inspect Amazon VPC CNI and Pod networking

```powershell
aws eks list-addons --cluster-name $cluster @awsOptions
Invoke-Ch078 -n kube-system get daemonset aws-node
Invoke-Ch078 -n kube-system get pods -l 'k8s-app=aws-node' -o wide
Invoke-Ch078 -n kube-system describe daemonset aws-node
Invoke-Ch078 get nodes -o wide
Invoke-Ch078 get pods -A -o wide
```

Run `aws eks describe-addon --cluster-name $cluster --addon-name vpc-cni @awsOptions` only if listed. If VPC CNI is self-managed rather than an EKS add-on, the AWS describe-addon call may not return an installed add-on. Inspect the DaemonSet and installation owner instead.

### Key operational concepts

- Pod IPs generally come from VPC networking through the Amazon VPC CNI.
- The `ipamd` component manages ENI/IP allocation for supported configurations.
- Warm IP and prefix settings affect startup latency and unused IP consumption.
- Security groups for Pods are optional and require compatible setup.
- NetworkPolicy enforcement depends on the deployed CNI and enabled policy implementation; do not assume policies are enforced merely because YAML exists.

**Expected:** CNI health, Pod IP allocation model and subnet headroom are understood.

## 6. Lab 4 — Troubleshoot CoreDNS and Kubernetes Services

```powershell
Invoke-Ch078 -n kube-system get deployment coredns
Invoke-Ch078 -n kube-system get pods -l 'k8s-app=kube-dns'
Invoke-Ch078 -n kube-system get service kube-dns
Invoke-Ch078 -n kube-system get daemonset kube-proxy
Invoke-Ch078 get services -A
Invoke-Ch078 get endpointslices -A
Invoke-Ch078 -n kube-system logs deployment/coredns '--tail=100'
```

### DNS diagnosis sequence

1. Confirm the Service and EndpointSlices exist.
2. Check Pod DNS policy and `/etc/resolv.conf` where authorized.
3. Confirm CoreDNS readiness and resource headroom.
4. Verify Service IP routing and kube-proxy or alternate dataplane.
5. Check CNI network policy, security groups and DNS egress.
6. Review upstream resolver latency, VPC DNS and private hosted zones.

For a standard ClusterIP Service, DNS can resolve even with no ready endpoints. From an approved client compare HTTP by name, Service IP and ready Pod IP using their respective ports. If only the name fails, check DNS including UDP and TCP 53. If only direct Pod access works, inspect Service forwarding and port mapping. Check policy at both ends. Confirm enforcement with approved allow and deny controls. Skip the DaemonSet check for a replacement dataplane.

**Expected:** distinguish application DNS lookup failures from missing endpoints or network connectivity failures.

## 7. Lab 5 — Understand ALB, NLB and AWS Load Balancer Controller

| Component | Typical role | Operational consideration |
|---|---|---|
| Application Load Balancer | Layer 7 HTTP/HTTPS routing | Listener rules, target health, TLS, WAF |
| Network Load Balancer | Layer 4 TCP/UDP/TLS transport | Target mode, client IP, health checks |
| AWS Load Balancer Controller | Reconciles supported Ingress/Service resources | IAM, subnet discovery, annotations |
| Kubernetes Service | Stable internal endpoint | Selectors and EndpointSlices |
| Ingress | HTTP routing specification | Requires an ingress controller |

Do not assume every `Service type=LoadBalancer` is reconciled by the AWS Load Balancer Controller; behavior depends on annotations, controller installation and EKS mode/configuration.

```powershell
Invoke-Ch078 -n kube-system get deployment aws-load-balancer-controller
Invoke-Ch078 get ingressclasses
Invoke-Ch078 get ingress -A
Invoke-Ch078 get services -A
Invoke-Ch078 get targetgroupbindings -A
```

Check API discovery before querying optional bindings. A leftover CRD does not prove that reconciliation is running. Skip controller-specific commands for EKS Auto Mode or another owner. Inspect IngressClass, Service loadBalancerClass, events and actual AWS resources.

## 8. Lab 6 — Deploy an internal staging Service

Use an exclusive, newly created namespace. Review both files locally, including all object names. Substitute approved immutable image digests after verifying BusyBox applets and non-root operation. Save `ch078-service.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch078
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
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch078-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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
  namespace: ch078
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
  type: ClusterIP
```

```powershell
Confirm-Ch076Account
Confirm-Ch076Cluster
$labUid = Invoke-Ch078 create namespace ch078 -o 'jsonpath={.metadata.uid}'
if (!$labUid) { throw 'No namespace UID' }
function Confirm-Ch078Lab {
    Confirm-Ch076Account
    Confirm-Ch076Cluster
    $liveUid = Invoke-Ch078 get namespace ch078 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $liveUid -cne $labUid) { throw 'Namespace changed' }
}
Confirm-Ch078Lab
$ids = @{}
function New-Ch078Resources($file, $names) {
    Confirm-Ch078Lab
    $reviewed = (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash
    Invoke-Ch078 -n ch078 create '--dry-run=server' -f $file
    Confirm-Ch078Lab
    if (!$reviewed -or (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -cne $reviewed) {
        throw 'Manifest changed during admission preview'
    }
    $records = Invoke-Ch078 -n ch078 create -f $file -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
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
function Confirm-Ch078Resource($name) {
    $obj = Invoke-Ch078 -n ch078 get $name -o json | ConvertFrom-Json -ErrorAction Stop
    if (!$ids[$name] -or $obj.metadata.uid -cne $ids[$name] -or $obj.metadata.deletionTimestamp) {
        throw "Resource changed. Inspect $name before proceeding."
    }
}
New-Ch078Resources '.\ch078-service.yaml' @('service/web','deployment/web')
Invoke-Ch078 -n ch078 rollout status deployment/web '--timeout=180s'
Invoke-Ch078 -n ch078 get 'pods,services,endpointslices'
Invoke-Ch078 -n ch078 describe service web
$body = Invoke-Ch078 -n ch078 exec deployment/web -c web '--' wget -T 5 -qO- http://web/
if (@($body).Count -ne 1 -or [string]$body -cne 'ch078-ok') { throw 'Unexpected Service response' }
```

**Expected:** two Ready Pods and an internal ClusterIP Service with healthy endpoints. This test does not create a billable AWS load balancer.

## 9. Lab 7 — Review an ALB Ingress design

**Design only. Do not apply.** For a regional ALB, plan at least two subnets in distinct AZs with at least eight free IPs each. Verify private subnet discovery tags (`kubernetes.io/role/internal-elb`) or explicit approved subnet IDs. The example uses HTTP on a private network. Production HTTPS requires a matching certificate, listener and reviewed backend encryption policy.

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: web
  namespace: ch078
  annotations:
    alb.ingress.kubernetes.io/scheme: internal
    alb.ingress.kubernetes.io/target-type: ip
    alb.ingress.kubernetes.io/healthcheck-path: /
spec:
  ingressClassName: alb
  rules:
    - host: ch078.internal.example.invalid
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: web
                port:
                  number: 80
```

The host is a placeholder and does not create DNS. Applying this Ingress can create a **billable ALB**.

### Review checklist

- Internal versus internet-facing scheme.
- Subnet selection and multi-AZ coverage.
- IngressClass and controller ownership.
- IP versus instance target type.
- TLS certificate and listener configuration.
- Health check path and response codes.
- Security group and WAF requirements.
- Controller service account IAM permissions.
- Load balancer cost and deletion policy.

**Expected:** a reviewed ingress manifest, not an unapproved public endpoint.

## 10. Lab 8 — Diagnose ALB/NLB target health

Use a tabletop unless an existing approved target group is available. Match its ARN, VPC, listener and owning resource first. The Service exercise alone has no target group.

```powershell
$tg = Read-Host 'Approved target group ARN'
if (!$tg) { throw 'Missing target group' }
aws elbv2 describe-target-groups --target-group-arns $tg @awsOptions
aws elbv2 describe-target-health --target-group-arn $tg @awsOptions
```

Example for the proposed ALB with the default traffic port health check. A target at Pod IP port 8080 returning 404 suggests a path or virtual host mismatch. A timeout warrants checking the listening socket and network path. A passing Kubernetes probe alone proves neither path from AWS nor listener routing.

### Unhealthy target decision tree

1. Check target group health reason and registered target IP/port.
2. Confirm readiness and EndpointSlice membership.
3. Verify Pod IP reachability from load balancer subnets.
4. Check security groups, NACLs and routes.
5. Verify health check protocol/path/port and success codes.
6. Review target type and Service port mapping.
7. Check AZ/subnet enablement and load balancer attributes.
8. Review controller logs and AWS IAM errors.

**Expected:** evidence distinguishes application readiness, AWS network path and controller reconciliation.

## 11. Lab 9 — Inspect EBS CSI and StorageClass behavior

```powershell
aws eks list-addons --cluster-name $cluster @awsOptions
Invoke-Ch078 get csidrivers
Invoke-Ch078 -n kube-system get 'deployments,daemonsets' | Select-String 'ebs'
Invoke-Ch078 get storageclasses -o yaml
Invoke-Ch078 get pv
Invoke-Ch078 get pvc -A
Invoke-Ch078 api-resources | Select-String snapshot
```

Check snapshot classes only when the snapshot APIs are installed. Verify the snapshot controller and test recovery separately. Standard CSI uses `ebs.csi.aws.com`. Auto Mode uses `ebs.csi.eks.amazonaws.com` and manages separate volumes. EBS cannot mount on Fargate Pods.

### EBS characteristics

- EBS volumes are associated with an availability zone.
- A Pod requiring an existing EBS PV must be scheduled compatibly with volume topology.
- `WaitForFirstConsumer` can help new volume provisioning follow scheduling constraints.
- EBS CSI needs appropriate IAM permissions and KMS access for encrypted volumes.
- Volume attachment limits, throughput and IOPS affect scheduling and database performance.
- Reclaim policy `Delete` may delete the backing EBS volume when a PV is released.

**Expected:** EBS CSI installation, identity, StorageClasses, binding mode and reclaim policy are documented.

## 12. Lab 10 — Provision a disposable EBS-backed PVC

**Approved staging only.** This optional step incurs charges. Use a fresh encrypted gp3 volume, an approved standard CSI class with WaitForFirstConsumer and Delete, and eligible EC2 nodes. Review KMS grants, costs and teardown first. Replace `approved-gp3` in both places. ReadWriteOnce allows multiple Pods on one node and cannot fence a database writer. Save `ch078-ebs-pvc.yaml`.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: ebs-test
  namespace: ch078
spec:
  accessModes:
    - ReadWriteOnce
  storageClassName: approved-gp3
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: Pod
metadata:
  name: ebs-writer
  namespace: ch078
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 600
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    fsGroup: 10001
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: writer
      resources:
        requests: {cpu: 10m, memory: 16Mi}
        limits: {cpu: 100m, memory: 64Mi}
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      readinessProbe:
        exec:
          command: ["cat", "/data/marker.txt"]
      image: busybox:1.36
      command:
        - /bin/sh
        - -ec
        - |
          set -C
          echo ch078-ebs-data > /data/marker.txt
          exec sleep 540
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: ebs-test
```

```powershell
Confirm-Ch078Lab
$scName = 'approved-gp3'
$sc = Invoke-Ch078 get storageclass $scName -o json | ConvertFrom-Json
if ($sc.provisioner -ne 'ebs.csi.aws.com' -or $sc.volumeBindingMode -ne 'WaitForFirstConsumer' -or $sc.reclaimPolicy -ne 'Delete' -or $sc.parameters.type -ne 'gp3' -or $sc.parameters.encrypted -ne 'true') { throw 'Review storage class' }
New-Ch078Resources '.\ch078-ebs-pvc.yaml' @('pvc/ebs-test','pod/ebs-writer')
Invoke-Ch078 -n ch078 get 'pvc,pods' -o wide
Invoke-Ch078 -n ch078 describe pvc ebs-test
Invoke-Ch078 -n ch078 wait '--for=condition=Ready' pod/ebs-writer '--timeout=180s'
Confirm-Ch078Resource 'pod/ebs-writer'
$claim = Invoke-Ch078 -n ch078 get pvc ebs-test -o json | ConvertFrom-Json
if ($claim.metadata.uid -cne $ids['pvc/ebs-test'] -or $claim.metadata.deletionTimestamp -or
    !$claim.spec.volumeName -or $claim.status.phase -ne 'Bound' -or $claim.spec.storageClassName -ne $scName) { throw 'Check claim' }
$pv = Invoke-Ch078 get pv $claim.spec.volumeName -o json | ConvertFrom-Json
$volume = $pv.spec.csi.volumeHandle
if ($pv.metadata.deletionTimestamp -or $pv.status.phase -ne 'Bound' -or
    $pv.spec.claimRef.namespace -cne 'ch078' -or $pv.spec.claimRef.name -cne 'ebs-test' -or
    !$pv.metadata.uid -or !$claim.metadata.uid -or $pv.spec.csi.driver -cne 'ebs.csi.aws.com' -or $pv.spec.claimRef.uid -ne $claim.metadata.uid -or $volume -notmatch '^vol-[a-f0-9]+$') { throw 'Check volume identity' }
$rawDisk = aws ec2 describe-volumes --volume-ids $volume @awsOptions --output json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect EBS volume' }
$volumes = @(($rawDisk | ConvertFrom-Json -ErrorAction Stop).Volumes)
if ($volumes.Count -ne 1 -or $volumes[0].VolumeId -cne $volume -or
    $volumes[0].Encrypted -isnot [bool] -or !$volumes[0].Encrypted -or $volumes[0].VolumeType -cne 'gp3') { throw 'Unexpected EBS inventory' }
$volumes[0] | Select-Object VolumeId,AvailabilityZone,VolumeType,Encrypted,State
$marker = Invoke-Ch078 -n ch078 exec ebs-writer -c writer '--' cat /data/marker.txt
if (@($marker).Count -ne 1 -or [string]$marker -cne 'ch078-ebs-data') { throw 'Marker mismatch' }
Invoke-Ch078 -n ch078 exec ebs-writer -c writer '--' sha256sum /data/marker.txt
Confirm-Ch078Resource 'pod/ebs-writer'
```

**Expected:** PVC Bound, Pod Ready, and data marker readable. Compare AWS zone and encryption with the scheduled node and expected key. This verifies a single mount. A durability test needs a separate reader after unmount. Pod expiry leaves storage billable.

## 13. Lab 11 — Evaluate EFS CSI for shared storage

Amazon EFS provides shared filesystem access across supported availability zones and can be used with Kubernetes ReadWriteMany PVCs through the EFS CSI driver.

```powershell
Invoke-Ch078 get csidrivers
Invoke-Ch078 -n kube-system get 'deployments,daemonsets' | Select-String 'efs'
Invoke-Ch078 get storageclasses
$fs = Read-Host 'Approved existing EFS ID'
if ($fs -notmatch '^fs-[a-f0-9]+$') { throw 'Invalid filesystem ID' }
aws efs describe-file-systems --file-system-id $fs @awsOptions
aws efs describe-mount-targets --file-system-id $fs @awsOptions
```

### EFS design considerations

- For Regional EFS plan a mount target per client AZ. One Zone has a single mount target in its AZ. Allow TCP 2049 outbound from the mount client and inbound at the target from the client security group. Fargate supports static EFS provisioning only.
- POSIX permissions, access points and identity mapping.
- Throughput/performance mode and cost.
- Shared-file locking and application consistency.
- EFS backup and replication requirements.
- Access restrictions for multi-tenant workloads.
- EFS is not interchangeable with block storage for all databases.

**Expected:** identify when EFS is appropriate for shared content and when EBS or database-native storage is preferable.

## 14. Lab 12 — Combined network/storage incident tabletop

**Scenario:** a PostgreSQL StatefulSet Pod remains Pending after node replacement. The replacement node is in a different AZ from the existing EBS PV. At the same time, an ALB target group is unhealthy because its security group cannot reach Pod target ports.

### Tasks

1. Read the Pod nodeName, node topology.kubernetes.io/zone, PV spec.nodeAffinity and AWS volume AZ. An unscheduled Pod has no assigned node.
2. Inspect PVC/PV binding and VolumeAttachment objects.
3. Check scheduler Events for volume node affinity conflict.
4. Restore eligible same-AZ capacity. WaitForFirstConsumer cannot relocate a bound volume. For AZ loss, fence the old writer and use approved replica promotion or restore to a new volume in the destination AZ. Check recovery point, WAL replay and single-writer ownership before cutover. Never force detach to bypass fencing.
5. Inspect ALB target health and controller logs.
6. Validate security groups and health check ports.
7. Review VPC CNI Pod IP availability.
8. Confirm database integrity before restarting writes.
9. Verify application readiness and synthetic transactions.
10. Record recovery time, root cause and preventive actions.

**Expected:** separate the EBS topology problem from the ALB networking problem and avoid deleting a stateful PVC as a shortcut.

## 15. Monitoring, security and FinOps

### Operational signals

- Subnet free IPs, ENI allocation failures and CNI warm pool usage.
- CoreDNS query latency, errors and restarts.
- Service EndpointSlice availability.
- Track healthy targets by AZ for both. For ALB separate load balancer and target HTTP errors and target response time. For NLB compare client, load balancer and target TCP resets.
- AWS Load Balancer Controller reconciliation errors.
- EBS volume IOPS, throughput, latency and attachment failures.
- EFS throughput, burst credits and client connection health.
- PVC Pending time and PV capacity.
- Unexpected load balancers, volumes, snapshots and data transfer.

### Security controls

- Private nodes and controlled API endpoints.
- Least-privilege controller and CSI IAM roles.
- Security groups and network policies appropriate to threat model.
- TLS and certificate lifecycle.
- KMS encryption and recovery key access.
- Audit logs for load balancer, storage and IAM changes.
- Backup and snapshot retention.

### Cost drivers

```text
ALB/NLB hours and capacity units:
EBS GB-month, provisioned IOPS and throughput:
EFS storage and throughput:
NAT gateway hourly and data processing:
Cross-AZ data transfer:
CloudWatch logs and metrics:
EBS snapshots / EFS backups:
Idle resources and cleanup owner:
```

## 16. Production incident runbooks

### A. Pods cannot obtain IP addresses

1. No assigned node with FailedScheduling points to placement. With an assigned node and FailedCreatePodSandBox, inspect the event text and aws-node on that node before attributing failure to IP exhaustion.
2. Check subnet free IPs and prefix fragmentation.
3. Verify ENI limits, instance types and warm allocation settings.
4. Review IAM and EC2 API throttling.
5. Expand approved subnet capacity or adjust CNI configuration under change control.
6. Validate Pod scheduling and network connectivity.

### B. ALB targets unhealthy

1. Check Service/EndpointSlices and Pod readiness.
2. Inspect ALB target health reason codes.
3. Verify target IP/port, SG, NACL and routes.
4. Check health check configuration and ingress annotations.
5. Review controller reconciliation logs.
6. Validate external SLOs after remediation.

### C. EBS volume attach/mount failure

1. Inspect Pod, PVC, PV and VolumeAttachment Events.
2. Check PV topology and node AZ.
3. Verify EBS CSI IAM/KMS permissions.
4. Check EC2 attachment limits and volume state.
5. Use approved data recovery or scheduling remediation.
6. Validate filesystem/database integrity after recovery.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Pod sandbox creation fails | CNI IP allocation | aws-node logs, subnet IPs |
| DNS lookup timeout | CoreDNS, network policy, upstream DNS | CoreDNS and VPC DNS |
| Service has no endpoints | Selector mismatch or no ready backends | EndpointSlices |
| ALB not created | Controller/IAM/subnet discovery | Controller logs, Ingress Events |
| ALB target unhealthy | SG, path/port, Pod readiness | Target health and Service |
| NLB traffic drops | Target mode, SG, health check | Target group and network |
| PVC Pending | Waiting for consumer, CSI, class or quotas | PVC Events |
| EBS attach conflict | Prior attachment or attachment limit | PV topology, VolumeAttachment |
| EFS mount timeout | Mount target, NFS SG, DNS | EFS CSI and VPC |
| Unexpected storage cost | Orphaned EBS/EFS/snapshots | Tags and AWS inventory |

## 18. Cleanup and change safeguards

**Staging only.** Confirm namespace, PV reclaim policy, cloud volume ownership and any retained snapshot before cleanup.

Inventory first. Stop if ownership changed or any resource is unexpected. The commands assume an exclusive lab with no concurrent editors. For partial runs, reconcile with the staging owner using creation records. Never adopt an existing namespace.

```powershell
Confirm-Ch078Lab
Invoke-Ch078 -n ch078 get 'deployments,pods,services,pvc,ingresses' -o wide
```

Only after the successful optional storage lab, match the recorded PVC UID, PV, EBS ID and writer to the disposable run. Ensure no other consumer or recovery dependency exists.

```powershell
Confirm-Ch078Lab
$current = Invoke-Ch078 -n ch078 get pvc ebs-test -o json | ConvertFrom-Json
$bound = Invoke-Ch078 get pv $current.spec.volumeName -o json | ConvertFrom-Json
if (!$volume -or !$pv.metadata.uid -or $bound.metadata.uid -cne $pv.metadata.uid -or $bound.spec.csi.driver -cne 'ebs.csi.aws.com' -or !$claim.metadata.uid -or $current.metadata.uid -cne $claim.metadata.uid -or $bound.spec.claimRef.uid -cne $claim.metadata.uid -or $bound.spec.csi.volumeHandle -cne $volume -or $bound.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Stop and review storage ownership' }
if ((Read-Host 'Enter disposable volume ID to approve deletion') -cne $volume) { throw 'Deletion cancelled' }
Confirm-Ch078Lab
$recheck = Invoke-Ch078 -n ch078 get pvc ebs-test -o 'jsonpath={.metadata.uid}'
if ($recheck -cne $claim.metadata.uid) { throw 'Claim changed during review' }
Confirm-Ch078Resource 'pod/ebs-writer'
Invoke-Ch078 -n ch078 delete pod/ebs-writer '--timeout=120s'
Confirm-Ch078Lab
$recheck = Invoke-Ch078 -n ch078 get pvc ebs-test -o 'jsonpath={.metadata.uid}'
if ($recheck -cne $claim.metadata.uid) { throw 'Claim changed after writer deletion' }
$pods = Invoke-Ch078 -n ch078 get pods -o json | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $pods.items) { throw 'Missing consumer inventory' }
foreach ($item in $pods.items) {
    if ($item.spec.volumes | Where-Object { $_.persistentVolumeClaim.claimName -ceq 'ebs-test' }) {
        throw 'Another Pod references the claim. Stop and review ownership.'
    }
}
$finalClaim = Invoke-Ch078 -n ch078 get pvc/ebs-test -o json | ConvertFrom-Json -ErrorAction Stop
$finalPv = Invoke-Ch078 get pv $pv.metadata.name -o json | ConvertFrom-Json -ErrorAction Stop
if ($finalClaim.metadata.uid -cne $ids['pvc/ebs-test'] -or $finalClaim.metadata.deletionTimestamp -or
    $finalClaim.spec.volumeName -cne $pv.metadata.name -or $finalClaim.status.phase -ne 'Bound' -or
    $finalPv.metadata.uid -cne $pv.metadata.uid -or $finalPv.metadata.deletionTimestamp -or
    $finalPv.status.phase -ne 'Bound' -or $finalPv.spec.claimRef.uid -cne $finalClaim.metadata.uid -or
    $finalPv.spec.csi.driver -cne 'ebs.csi.aws.com' -or $finalPv.spec.csi.volumeHandle -cne $volume -or
    $finalPv.spec.persistentVolumeReclaimPolicy -ne 'Delete') { throw 'Recheck storage before deletion' }
Invoke-Ch078 -n ch078 delete pvc/ebs-test '--timeout=120s'
Invoke-Ch078 get pv $bound.metadata.name '--ignore-not-found'
$inventory = aws ec2 describe-volumes --filters "Name=volume-id,Values=$volume" @awsOptions --output json
if ($LASTEXITCODE -ne 0) { throw 'Provider inventory unavailable. Check costs separately.' }
$reply = $inventory | ConvertFrom-Json -ErrorAction Stop
if ($null -eq $reply.Volumes -or @($reply.Volumes).Count -ne 0) {
    throw 'EBS deletion unconfirmed. Repeat the inventory read after reconciliation.'
}
```

Repeat only the read commands while deletion is pending. Verify successful reads show no PV and an empty Volumes list after reconciliation. Investigate leftovers with the storage owner. Never strip finalizers. For the Service lab remove only the reviewed objects.

```powershell
Confirm-Ch078Lab
Confirm-Ch078Resource 'service/web'
Confirm-Ch078Resource 'deployment/web'
Invoke-Ch078 -n ch078 delete service/web deployment/web '--cascade=foreground' '--timeout=120s'
Invoke-Ch078 -n ch078 get 'deployments,pods,services,pvc'
```

Leave namespace retirement to the owner after a full inventory. Namespace deletion may delete PVCs and, under `Delete` reclaim policy, backing EBS volumes. Do not remove shared load balancers, EFS file systems, snapshots, KMS keys, security groups or production resources as part of this lab.

## 19. Acceptance checklist

- [ ] AWS account, cluster and staging context verified.
- [ ] VPC/subnet/route/IP capacity inventory completed.
- [ ] VPC CNI and Pod IP allocation reviewed.
- [ ] CoreDNS, Services and EndpointSlices inspected.
- [ ] ALB/NLB controller ownership and target modes understood.
- [ ] Internal Service staging test completed or marked Not run.
- [ ] ALB ingress design reviewed without unintended exposure.
- [ ] Target health troubleshooting evidence documented.
- [ ] EBS CSI, StorageClass, AZ topology and reclaim policy reviewed.
- [ ] EBS PVC test completed or marked Not run.
- [ ] EFS CSI and shared-storage requirements assessed.
- [ ] Combined incident tabletop completed.
- [ ] Monitoring, security and cost controls documented.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 20. References

- [Amazon EKS Networking](https://docs.aws.amazon.com/eks/latest/userguide/eks-networking.html)
- [Amazon VPC CNI](https://docs.aws.amazon.com/eks/latest/userguide/managing-vpc-cni.html)
- [AWS Load Balancer Controller](https://kubernetes-sigs.github.io/aws-load-balancer-controller/latest/)
- [Amazon EKS EBS CSI](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html)
- [Amazon EKS EFS CSI](https://docs.aws.amazon.com/eks/latest/userguide/efs-csi.html)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Kubernetes Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/)
- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes Storage Classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [EKS Best Practices Guide](https://docs.aws.amazon.com/eks/latest/best-practices/introduction.html)
- [ALB subnet and target requirements](https://docs.aws.amazon.com/eks/latest/userguide/alb-ingress.html)
- [NLB provisioning](https://docs.aws.amazon.com/eks/latest/userguide/network-load-balancing.html)
- [IPv4 prefix allocation](https://docs.aws.amazon.com/eks/latest/best-practices/prefix-mode-linux.html)
- [Target health reasons](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/check-target-health.html)
- [EBS attachment constraints](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-attaching-volume.html)
- [EFS network access](https://docs.aws.amazon.com/efs/latest/ug/network-access.html)

---

[← Previous · 077](077-eks-node-groups-and-karpenter.md) · [Chapter index](../README.md) · [Next · Chapter 079 — EKS Security, Identity, Monitoring and Upgrades →](079-eks-security-identity-monitoring-and-upgrades.md)
