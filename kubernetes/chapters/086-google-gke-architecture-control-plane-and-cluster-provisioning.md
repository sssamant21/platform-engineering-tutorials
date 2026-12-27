# Chapter 086 — Google GKE Architecture, Control Plane and Cluster Provisioning

**Track:** Kubernetes Administration · **Part 18 — Google Kubernetes Engine**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, platform engineers and Google Cloud administrators  
**Prerequisites:** Chapters 001–015, 021–030, 061–070 and 076–085; Google Cloud CLI, gke-gcloud-auth-plugin, kubectl, Windows PowerShell; approved staging project and billing budget

## 1. Production scenario and mission

A team is preparing a Google Kubernetes Engine (GKE) environment for customer-facing APIs and stateful services. It must choose between Standard and Autopilot, determine regional availability, plan VPC-native Pod and Service IP ranges, establish IAM and workload identity, and verify access to a private control plane. An initial design review identifies overlapping secondary CIDRs, insufficient subnet capacity, broad project IAM grants and missing monitoring ownership.

**Mission:** design a secure, observable and cost-governed GKE staging cluster, review its provisioning configuration, validate access and Kubernetes primitives, and produce a production-readiness report.

**Safety:** creating GKE clusters, node pools, load balancers, disks, NAT gateways or monitoring resources can incur charges. Provision only in an approved staging Google Cloud project. Never remove the only cluster administrator or change production network/firewall policies as part of a lab.

### Learning outcomes

1. Explain the GKE control plane and shared responsibility model.
2. Compare Standard and Autopilot cluster operating models.
3. Distinguish regional and zonal cluster failure domains.
4. Size VPC-native Pod ranges and choose a Service addressing model.
5. Plan private cluster endpoint access, Cloud DNS and egress.
6. Separate Google Cloud IAM, Kubernetes RBAC and Workload Identity Federation for GKE.
7. Prepare repeatable cluster provisioning using gcloud and IaC.
8. Validate node and Service health, identify the DNS provider and inspect CSI storage.
9. Establish logging, monitoring, security and cost controls.
10. Deliver provisioning acceptance evidence and troubleshooting runbooks.

## 2. GKE architecture and shared responsibility

| Operation | Path | Evidence |
|---|---|---|
| Manage a cluster | gcloud calls the Google Kubernetes Engine API under Google Cloud IAM | Project, principal, location and operation status |
| Query Pods | kubectl obtains credentials through the auth plugin and contacts the Kubernetes API endpoint | Server URL, authenticated subject and authorization decision |
| Serve an internal request | Cluster DNS resolves the Service. The dataplane selects a ready Pod. | EndpointSlices, backend port and response body |
| Call a Google API from a Pod | The workload obtains short-lived credentials through the GKE metadata server | Kubernetes service account, workload pool and resource grant |
| Mount persistent data | Scheduler, CSI controller and node driver coordinate volume placement and mount | StorageClass, PV topology and restore evidence |

The GKE management API and the Kubernetes API use distinct paths. A successful cluster description can coexist with a blocked private endpoint. Test each path from the network that will actually operate the cluster.

Google operates the managed control plane. Customers remain responsible for workload configuration, application availability, Kubernetes permissions, data protection, network access policy, secrets and operational acceptance. Standard and Autopilot differ in the level of node-management responsibility and workload constraints.

## 3. Lab 1 — Verify tooling, identity, project and billing boundary

Use a dedicated Google Cloud CLI configuration in a private PowerShell session. Authenticate through the approved login flow before starting. This example assumes the active user account with no impersonation, alternate credential file or Application Default Credentials override for the auth plugin. Verify those settings before proceeding. Keep account, billing and network details in the restricted exercise record.

```powershell
$ErrorActionPreference = 'Stop'
gcloud version
if ($LASTEXITCODE -ne 0) { throw 'Check Google Cloud CLI' }
kubectl version --client
if ($LASTEXITCODE -ne 0) { throw 'Check kubectl' }
gke-gcloud-auth-plugin --version
if ($LASTEXITCODE -ne 0) { throw 'Check GKE auth plugin' }
$project = Read-Host 'Approved staging project ID'
$account = Read-Host 'Approved active Google Cloud account'
$billingId = Read-Host 'Approved billing account ID without prefix'
$region = Read-Host 'Approved region'
$cluster = Read-Host 'Approved regional cluster name'
if (!$project -or !$account -or !$billingId -or !$region -or !$cluster) { throw 'Check staging record' }
function Confirm-Ch086Account {
    $active = gcloud auth list '--filter=status:ACTIVE' '--format=value(account)'
    if ($LASTEXITCODE -ne 0 -or !$active -or "$active" -ne $account) { throw 'Check active account' }
}
function Invoke-Ch086Cloud {
    Confirm-Ch086Account
    gcloud @args --project $project --account $account
    if ($LASTEXITCODE -ne 0) { throw 'Google Cloud request failed' }
}
$info = Invoke-Ch086Cloud projects describe $project '--format=json(projectId,lifecycleState)' | ConvertFrom-Json
$bill = Invoke-Ch086Cloud billing projects describe $project '--format=json' | ConvertFrom-Json
if ($info.projectId -cne $project -or $info.lifecycleState -ne 'ACTIVE' -or !$bill.billingEnabled -or $bill.billingAccountName -ne "billingAccounts/$billingId") { throw 'Check project and billing' }
```

Verify the budget, alert recipient and teardown deadline separately. A linked billing account does not establish a spending cap. Stop on failed commands, mismatched identity or an unverified target. Record skipped work as Not run.

## 4. Lab 2 — Inventory existing GKE clusters and cluster modes

There are two paths. Review a proposed regional Standard cluster in sections 5–11 without creating it, or also inspect an existing approved cluster and run sections 12–15. The commands below keep the regional target explicit. A zonal cluster needs its zone as the location throughout.

```powershell
$inventory = Invoke-Ch086Cloud container clusters list '--format=json(name,location,status)' | ConvertFrom-Json
$inventory | Format-Table
$existing = @($inventory | Where-Object { $_.name -ceq $cluster -and $_.location -ceq $region })
function Get-Ch086Cluster {
    $item = Invoke-Ch086Cloud container clusters describe $cluster --location $region '--format=json(name,id,location,status,autopilot,releaseChannel,currentMasterVersion,privateClusterConfig,controlPlaneEndpointsConfig,masterAuthorizedNetworksConfig,networkConfig,network,subnetwork,ipAllocationPolicy,dnsConfig,workloadIdentityConfig,loggingConfig,monitoringConfig,securityPostureConfig)' | ConvertFrom-Json
    if (!$item.id -or $item.name -cne $cluster -or $item.location -cne $region) { throw 'Unexpected cluster' }
    return $item
}
if ($existing.Count -eq 1) {
    $gke = Get-Ch086Cluster
    $gke | Select-Object -Property @('id','location','status','autopilot','releaseChannel','currentMasterVersion','network','subnetwork','ipAllocationPolicy')
}
```

A missing target is not authorization to create it. Confirm scope with the owner. For an existing cluster compare the immutable ID with the exercise charter before continuing.

### Inventory

```text
Project / organization / folder:
Cluster mode (Standard or Autopilot):
Regional or zonal:
Release channel and version:
Control-plane endpoint policy:
VPC / subnet / Pod secondary range:
Service secondary range:
Node service account:
Workload Identity Federation:
Network policy / dataplane:
Cloud Logging / Monitoring:
Cost labels / budget:
```

## 5. Lab 3 — Standard versus Autopilot

| Dimension | GKE Standard | GKE Autopilot |
|---|---|---|
| Node operations | Explicit node pool management | Google manages underlying node infrastructure |
| Scheduling | Broad node configuration flexibility | Workload-driven provisioning with platform constraints |
| Capacity control | Node pool sizing/autoscaling | Resource requests and Autopilot policies |
| Security baseline | Customer must configure more node settings | Stronger managed defaults and restrictions |
| Cost model | Cluster/node infrastructure and resources | Autopilot-specific workload and cluster pricing |
| Typical fit | Specialized node configurations | Reduced infrastructure operations |

These are cluster operating modes. Standard can also run eligible workloads using Autopilot ComputeClasses. Assess the actual workload and compute class when estimating cost. For example, a team that needs direct control of VM configuration and a specialized privileged agent should validate those requirements on Standard. For a stateless API with supported controls, test Autopilot admission and inspect the resources admitted before forecasting cost.

Do not assume that every DaemonSet, privileged container, hostPath, GPU configuration or storage pattern works identically across modes. Verify current supported workloads and regional capabilities before choosing.

### Decision record

```text
Required workload types:
Privileged/host networking requirements:
GPU and specialized VM requirements:
Node-level observability agents:
Spot and batch scheduling:
Persistent storage and CSI:
Availability target:
Operational staffing:
Budget model:
Selected mode and justification:
```

## 6. Lab 4 — Regional versus zonal architecture

A regional control plane has replicas across zones in one region. A zonal control plane depends on its single zone even if worker nodes span several zones. Autopilot clusters are regional. Regional control-plane redundancy does not ensure that a database or its storage can tolerate zone loss.

```powershell
Invoke-Ch086Cloud compute zones list "--filter=name~^$region-" '--format=table(name,status)'
Invoke-Ch086Cloud container get-server-config --region $region '--format=yaml(validMasterVersions,channels)'
```

With one initial Standard node in each of three selected zones, the initial total is three. If each node safely serves 100 requests per second and demand is 240, losing a zone leaves capacity for 200 and a deficit of 40 requests per second. This assumes uniform performance and no immediate replacement. Test the actual workload, spare quota and placement rules.

### Failure-domain design

- Spread critical stateless replicas across available zones.
- Account for PodDisruptionBudgets and graceful shutdown.
- Verify persistent disk regional/zonal capabilities.
- Maintain capacity for node or zone failure.
- Review quotas per region and VM family.
- Distinguish cluster recovery from application/data recovery.

**Expected:** explicit availability and recovery targets with documented cost tradeoffs.

## 7. Lab 5 — VPC-native networking and IP capacity

This worksheet assumes IPv4. In a typical IPv4 VPC-native design, nodes use primary subnet addresses and Pods receive alias addresses from a secondary range. Dual-stack clusters also use alias ranges for IPv4. In a single-stack IPv6 cluster, GKE allocates node and Pod subranges directly from the subnet CIDR. Do not apply the IPv4 secondary-range worksheet to that design.

For IPv4 Services, GKE Standard 1.29 and later and Autopilot 1.27 and later default to the GKE-managed Service range `34.118.224.0/20`. An explicitly selected subnet secondary range for Services is another option. Inspect the actual IP allocation policy. The section 10 template deliberately uses two preallocated secondary ranges.

```powershell
$network = Read-Host 'Approved VPC name in this project'
$subnet = Read-Host 'Approved regional subnet name'
if (!$network -or !$subnet) { throw 'Missing network scope' }
$net = Invoke-Ch086Cloud compute networks subnets describe $subnet --region $region '--format=json(network,ipCidrRange,secondaryIpRanges,privateIpGoogleAccess)' | ConvertFrom-Json
if (!$net.network -or !$net.network.EndsWith("/networks/$network")) { throw 'Wrong VPC' }
$net.ipCidrRange
$net.secondaryIpRanges
$net.privateIpGoogleAccess
```

For Shared VPC, coordinate with the host project network owner and verify the full resource paths and service project grants. This same-project example cannot establish those permissions.

**IPv4 sizing example.** At 110 Pods per node with the usual Standard allocation, budget one /24 per node. Twelve peak nodes plus three concurrent surge nodes and two spare nodes require 17 blocks. A /20 provides 16 and falls short. A /19 provides 32, leaving 15. Changing the maximum Pod count can change the allocation block. Check the primary subnet, Pod ranges, Service capacity, private endpoint and egress addresses separately.

### Address plan

```text
VPC and subnet:
Node primary CIDR:
Pod secondary CIDR/range name:
Service secondary CIDR/range name:
Expected max nodes and Pods:
Upgrade surge headroom:
Network policy / dataplane:
Private Service Connect / private endpoints:
Cloud NAT and egress:
VPN / Interconnect CIDR overlaps:
DNS and hybrid name resolution:
```

**Expected:** nonoverlapping CIDRs and an approved growth plan. Secondary-range sizing is a provisioning decision that should not be left to defaults without review.

## 8. Lab 6 — Private control-plane access and DNS

Private nodes have no external node IPs. Check for Standard node pool or Autopilot workload overrides before applying the cluster default to every workload. The control plane has separate endpoint settings. This lab chooses an internal IP endpoint with external IP access disabled. Verify routes, TCP 443, source CIDRs and regional reachability from the operator and CI networks. Confirm private Google API access and an approved path such as Cloud NAT for necessary public destinations. A NAT gateway does not provide inbound access to the control plane.

```powershell
if ($existing.Count -eq 1) {
    $gke.controlPlaneEndpointsConfig
    $gke.privateClusterConfig
    $gke.masterAuthorizedNetworksConfig
    $privateIp = $gke.controlPlaneEndpointsConfig.ipEndpointsConfig.privateEndpoint
    if (!$privateIp) { $privateIp = $gke.privateClusterConfig.privateEndpoint }
    if (!$privateIp) { throw 'Review endpoint mode' }
    if (!(Test-NetConnection -ComputerName $privateIp -Port 443 -InformationLevel Quiet)) { throw 'Check private route and authorized networks' }
}
```

For DNS-only access, use a separate reviewed path with `get-credentials --dns-endpoint`, DNS resolution, access to Google APIs and the IAM permission `container.clusters.connect`. Do not silently switch endpoints if the internal test fails. A TCP connection alone does not prove TLS trust or Kubernetes authorization.

### Private access gates

1. Operator and CI network paths documented.
2. Control-plane DNS resolution tested from approved hosts.
3. Authorized networks/endpoints constrained appropriately.
4. Firewall and routing allow required control-plane connectivity.
5. Emergency access path is tested and audited.
6. No public endpoint exposure without explicit approval.

**Expected:** a reachable, least-exposed API endpoint design, not merely a private-cluster checkbox.

## 9. Lab 7 — IAM, Kubernetes RBAC and workload identity

Google Cloud IAM controls cluster management and can also authorize Kubernetes API operations. Kubernetes RBAC can grant access within a cluster or namespace. Review both paths for the actual principal. Permission to retrieve cluster details is insufficient evidence of workload access. Run the Kubernetes checks only after section 12 verifies the endpoint.

```powershell
if ($existing.Count -eq 1) {
    $gke.workloadIdentityConfig
    $gke.securityPostureConfig
    if (!$gke.autopilot.enabled) {
        Invoke-Ch086Cloud container node-pools list --cluster $cluster --location $region '--format=table(name,config.serviceAccount,config.workloadMetadataConfig.mode)'
    }
}
```

- **Operator.** Review inherited and conditional grants, group membership and namespace bindings. Record approved verbs, resource types and scopes without exporting the project membership list.
- **Node.** Use a dedicated service account with the required node permissions, including the Kubernetes Engine Default Node Service Account role or equivalent. Verify repository read access separately. The provisioning principal needs permission to act as the selected account.
- **Workload.** Workload Identity Federation for GKE uses short-lived credentials. On Standard, check the cluster workload pool and GKE metadata server on the intended node pool. Autopilot provides federation by default. Verify the Kubernetes service account and a scoped resource grant or an approved IAM service account impersonation path. Use synthetic allowed and denied operations without logging tokens.

### Security acceptance

- Human users have minimum required Google Cloud IAM and Kubernetes RBAC.
- Node service accounts have no unnecessary broad project permissions.
- Workload identity principal bindings are scoped.
- Long-lived JSON service account keys are avoided.
- Audit logging covers privilege changes.
- Break-glass access is documented and tested.

## 10. Lab 8 — Provisioning plan with gcloud

**Review-only regional Standard template.** This block builds an argument list without submitting it. Use a proposed, unused cluster name in the approved project, three distinct zones from section 6, a dedicated node identity and two existing subnet secondary ranges. Review the authorized source CIDRs with the network owner. Never broaden them to work around a failed test.

```powershell
$plannedName = Read-Host 'Proposed unused cluster name'
$zones = (Read-Host 'Three approved zones separated by commas').Split(',')
$podRange = Read-Host 'Existing Pod secondary range name'
$serviceRange = Read-Host 'Existing Service secondary range name'
$nodeAccount = Read-Host 'Approved node service account email'
$approvedCidrs = Read-Host 'Approved operator and CI source CIDRs, comma separated'
if (!$plannedName -or !$nodeAccount -or !$approvedCidrs) { throw 'Check proposed inputs' }
# This plan accepts canonical IPv4 network prefixes only. Compare the whole list with the approval.
$networks = @()
$totalAddresses = 0L
foreach ($cidr in $approvedCidrs.Split(',')) {
    if ($cidr -cnotmatch '^([0-9.]+)/([1-9]|[12][0-9]|3[0-2])$') { throw 'Invalid or unrestricted source range' }
    $address = $Matches[1]
    $prefix = [int]$Matches[2]
    $ip = [Net.IPAddress]::Parse($address)
    if ($ip.AddressFamily -ne 'InterNetwork' -or $ip.ToString() -cne $address) { throw 'Use canonical IPv4' }
    $bytes = $ip.GetAddressBytes()
    $first = 0L
    foreach ($octet in $bytes) { $first = $first * 256 + $octet }
    $size = [long][Math]::Pow(2, 32 - $prefix)
    $last = $first + $size - 1
    foreach ($range in $networks) {
        if ($first -le $range.Last -and $last -ge $range.First) { throw 'Overlapping source ranges' }
    }
    $networks += [pscustomobject]@{First=$first; Last=$last}
    $totalAddresses += $size
    for ($bit = $prefix; $bit -lt 32; $bit++) {
        if ($bytes[$bit -shr 3] -band (128 -shr ($bit % 8))) { throw 'Host bits set in network address' }
    }
}
if ($totalAddresses -ge 4294967296L) { throw 'Combined ranges cover all IPv4 addresses' }
if ($inventory | Where-Object { $_.location -eq $region -and $_.name -eq $plannedName }) { throw 'Name in use' }
if ($zones.Count -ne 3 -or @($zones | Sort-Object -Unique).Count -ne 3) { throw 'Select three distinct zones' }
foreach ($zone in $zones) {
    if (!$zone.StartsWith("$region-")) { throw 'Check zone and region' }
}
$ranges = $net.secondaryIpRanges.rangeName
if ($podRange -eq $serviceRange -or $ranges -notcontains $podRange -or $ranges -notcontains $serviceRange) { throw 'Review secondary ranges' }
$createArgs = @(
    'container','clusters','create',$plannedName,'--project',$project,'--account',$account
    '--region',$region,'--node-locations',($zones -join ','),'--release-channel','regular'
    '--machine-type','e2-standard-4','--num-nodes','1','--default-max-pods-per-node','110'
    '--network',$network,'--subnetwork',$subnet,'--enable-ip-alias'
    '--cluster-secondary-range-name',$podRange,'--services-secondary-range-name',$serviceRange
    '--enable-private-nodes','--enable-ip-access','--enable-private-endpoint'
    '--enable-master-authorized-networks','--master-authorized-networks',$approvedCidrs
    '--enable-authorized-networks-on-private-endpoint','--enable-shielded-nodes'
    '--service-account',$nodeAccount,'--scopes','cloud-platform'
    '--workload-pool',"$project.svc.id.goog"
    '--logging','SYSTEM,WORKLOAD','--monitoring','SYSTEM'
)
$createArgs
```

The example rejects duplicate and overlapping prefixes and combinations that cover all IPv4 addresses, including two complementary /1 ranges. Check every remaining address range against the approved sources. A smaller list can still grant excessive access.

One node in each selected zone means three initial VMs, 12 nominal vCPUs and 72 VM-hours over 24 hours without scaling. Allow for system reservations, disks, cluster fees, logs, NAT and surge. The cloud-platform OAuth scope still requires IAM grants. Confirm the Container API, version, zone availability, CIDR ownership and non-overlap, private endpoint address allocation, DNS endpoint policy, firewall paths, registry egress and maintenance windows before deployment.

Review the arguments against the installed CLI help and the approved IaC plan. For Autopilot use the separate create-auto workflow and review supported controls. Do not reuse the Standard node flags. This exercise creates no cluster.

## 11. Lab 9 — Infrastructure as Code review

Terraform or another approved IaC system should be the system of record for cluster, networking and IAM resources.

### IaC review gates

```text
Project and billing:
Provider and API versions:
VPC/subnet/secondary CIDRs:
Standard vs Autopilot:
Region, zones and release channel:
Private control-plane endpoints:
Node service account / Workload Identity:
Logging, monitoring and audit:
Network policy and security posture:
Persistent storage classes:
Upgrade and maintenance policy:
Budget labels / cleanup ownership:
State encryption and locking:
Plan review and change approval:
```

Optional. Use only an initialized, approved Terraform project in a restricted directory. Verify provider credentials, project, backend and workspace independently of the gcloud session. Skip if there is no Terraform implementation.

```powershell
terraform fmt -check
if ($LASTEXITCODE -ne 0) { throw 'Formatting failed' }
terraform validate
if ($LASTEXITCODE -ne 0) { throw 'Validation failed' }
if (Test-Path -LiteralPath '.\ch086.plan') { throw 'Plan already exists' }
terraform plan '-out=ch086.plan'
if ($LASTEXITCODE -ne 0) { throw 'Plan failed' }
terraform show ch086.plan
if ($LASTEXITCODE -ne 0) { throw 'Plan review failed' }
```

Check for unexpected replacements, broader access or changes to shared networks. A plan may contain cleartext secrets even when the console masks them. Never commit state or plans. Retire the local plan under the approved retention policy. No apply step is included.

## 12. Lab 10 — Configure kubeconfig and verify cluster access

Only for an existing approved regional cluster with an internal IPv4 API endpoint. Use one new kubeconfig file in a private home directory. Restore the previous environment variable even if credential retrieval fails. Never print raw kubeconfig contents.

```powershell
if ($existing.Count -ne 1 -or !$privateIp) { throw 'Complete existing cluster checks first' }
$expectedId = Read-Host 'Verified cluster ID from the staging record'
if (!$expectedId -or $expectedId -cne $gke.id -or $gke.status -ne 'RUNNING') { throw 'Check cluster identity or health' }
$kube = Join-Path $HOME ("ch086-" + [guid]::NewGuid().ToString() + ".yaml")
if (Test-Path -LiteralPath $kube) { throw 'Select a fresh path' }
$previous = $env:KUBECONFIG
try {
    $env:KUBECONFIG = $kube
    Invoke-Ch086Cloud container clusters get-credentials $cluster --location $region --internal-ip
} finally {
    $env:KUBECONFIG = $previous
}
$ctx = kubectl --kubeconfig $kube config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw 'Missing dedicated context' }
function Invoke-Ch086Kube {
    Confirm-Ch086Account
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'Kubernetes request failed' }
}
function Confirm-Ch086Target {
    $live = Get-Ch086Cluster
    $ip = $live.controlPlaneEndpointsConfig.ipEndpointsConfig.privateEndpoint
    if (!$ip) { $ip = $live.privateClusterConfig.privateEndpoint }
    $url = Invoke-Ch086Kube config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
    if ($live.status -ne 'RUNNING' -or $live.id -cne $expectedId -or !$ip -or $ip -ne $privateIp -or $url -notin @("https://$ip","https://${ip}:443")) { throw 'Unexpected API target' }
}
Confirm-Ch086Target
Invoke-Ch086Kube auth whoami
```

Match the Kubernetes subject and groups against the approved mapping before proceeding. In this direct user lab the expected Kubernetes username is the approved Google account email. Stop if a credential override or unexpected principal is detected.

```powershell
function Confirm-Ch086Operator {
    Confirm-Ch086Target
    $subject = Invoke-Ch086Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if (!$subject -or $subject -ne $account) { throw 'Unexpected Kubernetes identity' }
}
Confirm-Ch086Operator
Invoke-Ch086Kube auth can-i list pods --all-namespaces
Invoke-Ch086Kube get nodes -L 'topology.kubernetes.io/zone,cloud.google.com/gke-nodepool' -o wide
Invoke-Ch086Kube get pods -A
Invoke-Ch086Kube get clusterrolebindings
Invoke-Ch086Kube get rolebindings -A
```

The inventory assumes approved read access. A denial leaves the affected check unverified. Review the stage of failure, IAM grants, role bindings and endpoint policy instead of escalating privileges. Verify each required operation independently.

## 13. Lab 11 — Inspect GKE networking and CSI

```powershell
Invoke-Ch086Kube -n kube-system get 'deployments,daemonsets'
Invoke-Ch086Kube -n kube-system get service kube-dns '--ignore-not-found'
Invoke-Ch086Kube get services -A
Invoke-Ch086Kube get endpointslices -A
Invoke-Ch086Kube get csidrivers
Invoke-Ch086Kube get storageclasses -o yaml
Invoke-Ch086Kube get pv
Invoke-Ch086Kube get pvc -A
```

Review `$gke.dnsConfig`. GKE can use kube-dns or Cloud DNS for GKE, with optional NodeLocal DNSCache. A missing kube-dns Service alone cannot establish a DNS outage. Verify actual name resolution in section 14. Check the configured dataplane and effective network policies separately.

### Storage considerations

- Compute Engine Persistent Disk CSI for block storage.
- Filestore CSI for supported shared filesystem workloads.
- Zonal/regional disk topology and node scheduling.
- Volume snapshots, reclaim policy and backup ownership.
- Database-consistent recovery independent of Kubernetes manifests.
- IAM, encryption and network connectivity for storage.

Record driver names, zone restrictions, binding mode and reclaim policy. WaitForFirstConsumer can delay provisioning until a consumer is schedulable. Inventory alone does not prove successful mounts or restores. Mark live storage validation Not run until tested separately.

## 14. Lab 12 — Deploy an isolated smoke test

Optional staging exercise. Confirm namespace creation, workload management and Pod exec permissions for the approved operator. Use an exclusive new namespace and substitute an approved immutable BusyBox digest with httpd and wget support. Confirm registry access from private nodes. Review admitted resource requests and costs, particularly on Autopilot. Save `ch086-smoke.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch086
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
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch086-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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
  namespace: ch086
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
$labUid = Invoke-Ch086Kube create namespace ch086 -o 'jsonpath={.metadata.uid}'
function Confirm-Ch086Lab {
    Confirm-Ch086Operator
    $uid = Invoke-Ch086Kube get namespace ch086 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $uid -cne $labUid) { throw 'Namespace changed' }
}
Confirm-Ch086Lab
Invoke-Ch086Kube -n ch086 create '--dry-run=server' -f .\ch086-smoke.yaml
$ids = @{}
$names = @('deployment/web','service/web')
$records = Invoke-Ch086Kube -n ch086 create -f .\ch086-smoke.yaml -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
$seen = @{}
foreach ($entry in (($records -join '') -split ';')) {
    if (!$entry) { continue }
    $key, $value = $entry -split '=', 2
    $key = $key.ToLowerInvariant()
    if (!$value -or $key -notin $names -or $seen.ContainsKey($key)) { throw 'Unexpected creation record' }
    $seen[$key] = $value
}
if ($seen.Count -ne $names.Count) { throw 'Incomplete creation evidence. Inspect partial setup.' }
foreach ($key in $names) { $ids[$key] = $seen[$key] }
Invoke-Ch086Kube -n ch086 rollout status deployment/web '--timeout=180s'
Invoke-Ch086Kube -n ch086 get pods -o wide
Invoke-Ch086Kube -n ch086 get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
function Confirm-Ch086Web {
    Confirm-Ch086Lab
    $deployment = Invoke-Ch086Kube -n ch086 get deployment/web -o json | ConvertFrom-Json -ErrorAction Stop
    $service = Invoke-Ch086Kube -n ch086 get service/web -o json | ConvertFrom-Json -ErrorAction Stop
    if ($deployment.metadata.uid -cne $ids['deployment/web'] -or $deployment.metadata.deletionTimestamp -or
        $service.metadata.uid -cne $ids['service/web'] -or $service.metadata.deletionTimestamp -or
        $service.spec.type -ne 'ClusterIP' -or !$deployment.metadata.generation -or
        $deployment.status.observedGeneration -ne $deployment.metadata.generation -or
        $deployment.spec.replicas -ne 2 -or $deployment.status.replicas -ne 2 -or
        $deployment.status.updatedReplicas -ne 2 -or $deployment.status.readyReplicas -ne 2 -or
        $deployment.status.availableReplicas -ne 2) { throw 'Recheck the Service and current rollout' }
}
Confirm-Ch086Web
$reply = Invoke-Ch086Kube -n ch086 exec deployment/web -c web '--' wget -T 5 -qO- http://web/
if (@($reply).Count -ne 1 -or $reply -cne 'ch086-ok') { throw 'Unexpected Service response' }
Confirm-Ch086Web
```

Expect two Ready Pods, two distinct ready backend addresses on port 8080 and the expected body through Service port 80. Compare actual node and zone placement. One HTTP request cannot establish zone resilience or external ingress. This ClusterIP Service creates no external load balancer. On partial creation or timeout inspect events and reconcile remaining resources with the owner. Never adopt an existing namespace.

## 15. Lab 13 — Logging, monitoring and security readiness

```powershell
$current = Get-Ch086Cluster
$current | Select-Object -Property @('loggingConfig','monitoringConfig','releaseChannel','securityPostureConfig')
Invoke-Ch086Kube get nodes
Invoke-Ch086Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch086Kube get events -A '--sort-by=.metadata.creationTimestamp'
Invoke-Ch086Kube get networkpolicies -A
```

Verify one recent application log, one cluster metric and one authorized audit event at their destinations. Compare UTC event time with ingestion time. Check collection filters and log exclusions before concluding a component failed. Verify an approved test notification reaches the designated on-call route. Missing samples require a separate telemetry check.

### Monitoring scorecard

| Domain | Signal | Owner |
|---|---|---|
| Control plane | API availability, audit events | Platform/security |
| Nodes | Ready, CPU/memory, pressure | Platform |
| Scheduling | Pending Pods, autoscaler constraints | Platform |
| Network | DNS, CNI, ingress errors | Network |
| Storage | PVC Pending, CSI errors | DBRE |
| Application | Error rate, latency, SLO burn | Application |
| Security | IAM/RBAC changes, suspicious access | Security |
| Cost | Nodes, disks, NAT, logging, LB | FinOps |

Each alert should have an owner, threshold, dashboard and runbook. Log ingestion and metrics retention have cost implications.

## 16. Lab 14 — Provisioning failure tabletop

**Scenario:** the GKE API reports cluster provisioning completed, but nodes are unhealthy, private API access fails from a corporate workstation, and Pods cannot reach a private Google Cloud service.

### Investigation

1. Verify active Google Cloud project and identity.
2. Inspect GKE cluster operations and node pool health.
3. Confirm VPC subnet and secondary CIDR allocations.
4. Check firewall, routes, NAT and private access configuration.
5. Validate control-plane endpoint DNS and corporate connectivity.
6. Check node service account and required IAM permissions.
7. Inspect Pod Events and CNI/CSI health.
8. Confirm private service endpoint and workload identity.
9. Evaluate quota, VM SKU and zone capacity.
10. Record safe remediation and customer-impact assessment.

**Worked decision.** If cluster description succeeds but TCP 443 to the internal endpoint fails only from the corporate network, compare the approved management host, source ranges and return routes. Keep the worker incident separate. Check bootstrap logs and image pull access on a failing node. For a running Pod, distinguish failed private DNS resolution from a Google API permission denial using a synthetic request and sanitized audit result. Record each hypothesis, confirming evidence, owner and recovery check.

## 17. Production provisioning runbook

### Preflight

1. Approve project, billing budget and resource labels.
2. Select Standard or Autopilot with documented workload constraints.
3. Choose regional/zonal availability and release channel.
4. Verify primary and secondary CIDRs, Service addressing, surge and quota.
5. Review private control-plane access and DNS.
6. Approve IAM, Workload Identity and node service account.
7. Configure logging, monitoring, backup and security posture.
8. Review IaC plan, quotas and expected costs.

### Deployment

1. Confirm project and authenticated principal.
2. Have the deployment owner apply the reviewed configuration through the approved workflow outside this lesson.
3. Verify cluster provisioning and control-plane access.
4. Inspect node health and system add-ons.
5. Validate DNS, Services and persistent storage.
6. Run staging smoke tests.
7. Verify workload identity and least privilege.
8. Capture dashboards and acceptance evidence.

### Handover

1. Document on-call ownership and escalation.
2. Record version/release-channel and maintenance policy.
3. Establish upgrade and node lifecycle review.
4. Validate application and database backup procedures.
5. Set cost alerts and capacity forecasts.
6. Obtain platform, security and application sign-off.

## 18. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| gcloud denied | IAM/project mismatch | auth list, project IAM |
| kubectl Unauthorized | Auth plugin/token | gke-gcloud-auth-plugin |
| kubectl Forbidden | IAM, endpoint access or RBAC | Identity, connect permission and bindings |
| Private API unreachable | Endpoint/DNS/routing | cluster endpoint, network |
| Nodes NotReady | VM/network/identity | node conditions, GKE operations |
| Pods Pending | Requests, quota, autoscaling | Events, node pools |
| Pod IP exhaustion | Secondary range sizing | subnet and cluster network config |
| DNS errors | kube-dns, Cloud DNS or network | DNS logs, Services |
| PVC Pending | Delayed binding or CSI | Consumer placement, PVC events and StorageClass |
| Unexpected cost | Nodes, NAT, disks, logging | Billing reports and labels |

## 19. Cleanup and safeguards

Only for a successful section 14 run in the same session. Compare the live inventory with the exercise record. Stop on unexpected resources or concurrent edits. UID checks cannot prevent simultaneous replacement.

```powershell
Confirm-Ch086Lab
Invoke-Ch086Kube -n ch086 get 'deployments,pods,services,pvc,ingresses'
```

After review, remove only the recorded application objects.

```powershell
foreach ($obj in @('service/web','deployment/web')) {
    Confirm-Ch086Lab
    $uid = Invoke-Ch086Kube -n ch086 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$obj]) { throw 'Object changed' }
    Invoke-Ch086Kube -n ch086 delete $obj '--cascade=foreground' '--timeout=120s'
}
Invoke-Ch086Kube -n ch086 get 'deployments,pods,services'
```

Leave namespace retirement to the owner after full inventory. Retire the dedicated kubeconfig under workstation policy. Record any remaining compute, logging and storage charges.

Do not automatically delete shared GKE clusters, node pools, VPCs, firewall rules, service accounts, disks, snapshots or logging resources. If a dedicated staging cluster was created, decommission it only under an approved plan that accounts for data retention and residual charges.

## 20. Acceptance checklist

- [ ] Google Cloud project, identity and billing owner verified.
- [ ] GKE Standard vs Autopilot choice justified.
- [ ] Regional/zonal architecture and availability reviewed.
- [ ] VPC-native subnet and secondary ranges sized.
- [ ] Private control-plane access and DNS designed.
- [ ] IAM, Kubernetes RBAC and Workload Identity boundaries documented.
- [ ] gcloud provisioning plan reviewed or marked Not run.
- [ ] IaC governance and rollback considerations reviewed.
- [ ] kubeconfig access validated or marked Not run.
- [ ] CNI, DNS, Services and CSI storage inspected.
- [ ] Internal HTTP probe and scoped cleanup verified or marked Not run.
- [ ] Logging, monitoring, security and cost ownership defined.
- [ ] Provisioning failure tabletop completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 21. References

- [GKE Overview](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/kubernetes-engine-overview)
- [GKE Standard and Autopilot](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode)
- [GKE Regional Clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters)
- [VPC-native Clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips)
- [GKE network isolation and private nodes](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/network-isolation)
- [GKE Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [GKE Authentication](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl)
- [GKE Release Channels](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/release-channels)
- [GKE Persistent Storage](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes)
- [GKE Logging and Monitoring](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-logs)
- [gcloud container clusters](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters)
- [Cluster creation flags](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/create)
- [Credential retrieval and endpoints](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials)
- [IAM and Kubernetes RBAC](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control)
- [Network isolation settings](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/latest/network-isolation)
- [Pod range allocation](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/flexible-pod-cidr)
- [Node service accounts](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/service-accounts)
- [Project billing status](https://docs.cloud.google.com/sdk/gcloud/reference/billing/projects/describe)
- [Cluster API fields](https://docs.cloud.google.com/kubernetes-engine/docs/reference/rest/v1/projects.locations.clusters)
- [GKE service discovery](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-service-discovery)
- [Terraform plan security](https://developer.hashicorp.com/terraform/cli/commands/plan)

---

[← Previous · 085](085-aks-production-operations-project.md) · [Chapter index](../README.md) · [Next · Chapter 087 — GKE Standard vs Autopilot, Node Pools and Autoscaling →](087-gke-standard-vs-autopilot-node-pools-and-autoscaling.md)
