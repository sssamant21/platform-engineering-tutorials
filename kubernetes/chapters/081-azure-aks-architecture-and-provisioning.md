# Chapter 081 — Azure AKS Architecture and Provisioning

**Track:** Kubernetes Administration · **Part 17 — Azure Kubernetes Service**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, Kubernetes platform, Azure cloud and security engineers  
**Prerequisites:** Chapters 001–015, 021–030, 036–040, 061–070, 076–080; Azure CLI, kubectl, Windows PowerShell, kubelogin, optional Terraform; approved Azure staging subscription

## 1. Production scenario and mission

A platform team is migrating a regulated application from self-managed Kubernetes to Azure Kubernetes Service (AKS). The new cluster must provide highly available worker capacity, private network access, Microsoft Entra authentication, managed identities, auditable permissions, CSI storage and repeatable provisioning. A failed provisioning attempt has already exposed three common risks: subnet IP exhaustion, missing identity permissions and inaccessible private API endpoints.

**Mission:** understand AKS architecture, design the Azure landing-zone dependencies, prepare a secure provisioning configuration, validate cluster access and node readiness, and document production acceptance criteria.

**Safety:** AKS cluster creation can incur charges for VM scale sets, disks, public IPs, NAT gateways, load balancers, monitoring and optional cluster tiers. Never run provisioning commands outside an approved staging subscription and budget. All labs distinguish read-only inspection from mutating operations.

### Learning outcomes

1. Explain AKS control plane, node pools and shared responsibilities.
2. Design Azure VNet, subnet, IP allocation and private API access.
3. Compare Azure CNI Overlay and VNet-based Pod addressing.
4. Understand managed identities, Microsoft Entra and Kubernetes/Azure RBAC.
5. Plan system and user node pools and zone distribution.
6. Prepare an Azure CLI deployment and review an optional Terraform plan.
7. Configure kubeconfig and kubelogin safely.
8. Test internal Service routing and assess ingress, DNS and CSI readiness.
9. Design Azure Monitor, logging, alerting and upgrade ownership.
10. Produce an operational readiness checklist and cost-aware cleanup plan.

## 2. AKS architecture and shared responsibility

| Path | Components | Evidence |
|---|---|---|
| Azure management | Operator, Azure Resource Manager and AKS resource | Tenant, subscription, role scope and provisioning state |
| Kubernetes management | Private DNS, network route, API server, Entra token and authorization | Resolved address, TLS connection, authenticated subject and access review |
| Application traffic | Client, internal or external listener, Service and ready backends | Listener health, EndpointSlices and HTTP response |
| Storage | PVC, StorageClass, CSI controller and node plugin | Binding mode, topology, mount and restore results |
| Operations | Node pools, monitoring, diagnostic settings and backup repository | Zone spread, alert delivery, audit events and tested recovery |

Microsoft operates the AKS managed control plane; customers own workload security, node pool configuration, networking, identity assignments, application lifecycle, data protection, monitoring, capacity and upgrade coordination. Managed AKS does not automatically guarantee application high availability or database recovery.

### Cluster and node resource groups

An AKS cluster has a user-managed resource group containing the cluster resource and a **node resource group** containing AKS-managed infrastructure such as VM scale sets and networking resources. Avoid directly editing AKS-managed resources in the node resource group unless Azure documentation explicitly supports the change.

## 3. Lab 1 — Verify Azure identity, subscription and tools

Use a fresh PowerShell session in the approved Azure cloud. Authenticate through your organization’s interactive login flow first. This exercise uses a human account with a verified sign-in name. Select the approved subscription in this dedicated CLI session because kubelogin will use it too. Keep account identifiers, logs and configuration files private.

```powershell
$ErrorActionPreference = 'Stop'
az version
if ($LASTEXITCODE -ne 0) { throw 'Azure CLI missing' }
kubectl version --client
if ($LASTEXITCODE -ne 0) { throw 'Check kubectl' }
kubelogin --version
if ($LASTEXITCODE -ne 0) { throw 'Check AKS kubelogin' }
$subscription = Read-Host 'Approved subscription GUID'
$tenant = Read-Host 'Approved tenant GUID'
$principal = Read-Host 'Approved Azure CLI sign-in name'
$cloud = Read-Host 'Approved cloud name such as AzureCloud'
if (!$subscription -or !$tenant -or !$principal -or !$cloud) { throw 'Missing approval details' }
az account set --subscription $subscription
if ($LASTEXITCODE -ne 0) { throw 'Cannot select subscription' }
function Confirm-Ch081Account {
    $raw = az account show --output json
    if ($LASTEXITCODE -ne 0 -or !$raw) { throw 'Check Azure login' }
    $acct = $raw | ConvertFrom-Json
    if ($acct.id -ne $subscription -or $acct.tenantId -ne $tenant -or $acct.environmentName -ne $cloud -or $acct.user.type -ne 'user' -or $acct.user.name -ne $principal -or $acct.state -ne 'Enabled') { throw 'Account mismatch' }
}
function Invoke-Ch081Azure {
    Confirm-Ch081Account
    az @args --subscription $subscription --output json
    if ($LASTEXITCODE -ne 0) { throw 'Azure request failed' }
}
Confirm-Ch081Account
```

Stop on any error or mismatch. Record the approved tenant, subscription and identity in the restricted exercise log. Do not export credentials.

## 4. Lab 2 — Inventory existing AKS clusters and networking

Choose an existing staging resource group and an existing approved subnet in the same subscription. The network resource group can differ from the cluster resource group.

```powershell
$location = Read-Host 'Approved region code'
$resourceGroup = Read-Host 'Existing staging resource group'
$cluster = Read-Host 'Approved AKS name'
$networkGroup = Read-Host 'Network resource group'
$vnet = Read-Host 'Virtual network name'
$subnet = Read-Host 'Node subnet name'
if (!$location -or !$resourceGroup -or !$cluster -or !$networkGroup -or !$vnet -or !$subnet) { throw 'Missing target' }
$expectedId = "/subscriptions/$subscription/resourceGroups/$resourceGroup/providers/Microsoft.ContainerService/managedClusters/$cluster"
Invoke-Ch081Azure group show --name $resourceGroup
$inventory = @(Invoke-Ch081Azure aks list --resource-group $resourceGroup | ConvertFrom-Json)
$existing = @($inventory | Where-Object { $_.id -eq $expectedId })
Invoke-Ch081Azure aks get-versions --location $location
```

With an existing target, skip the creation blocks in section 9. For a new deployment, complete design reviews in sections 5–10 before executing any creation step. Return to the existing-cluster checks after creation. A missing list result is not proof of permission to deploy.

### Architecture worksheet

```text
Subscription and tenant:
Region / availability zones:
AKS resource group:
AKS node resource group:
VNet ID and CIDR:
Node subnet IDs and IP headroom:
Pod network mode and CIDR:
Service CIDR and DNS service IP:
API endpoint public/private:
Private DNS design:
Outbound egress method:
System node pool size and zones:
User node pool requirements:
Managed identities:
Entra/RBAC ownership:
Log Analytics workspace:
Key Vault/KMS-equivalent requirements:
Cost owner and tags:
```

## 5. Lab 3 — Design VNet, subnet and Pod IP capacity

AKS networking choices materially affect IP consumption, security and routing.

### Networking options

| Design | Pod addressing | Operational consideration |
|---|---|---|
| Azure CNI Overlay | Pods use overlay CIDR distinct from VNet | Conserves VNet subnet IPs; requires correct routing/egress design |
| Azure CNI Pod Subnet | Pods receive addresses from a dedicated Pod subnet | Direct VNet IP consumption; subnet sizing matters |
| Other supported Azure CNI/dataplane configurations | Varies by cluster mode | Validate current support and limitations |

Azure CNI Overlay and Azure CNI Pod Subnet are not interchangeable after deployment without migration planning. Confirm compatibility with network policies, ingress, service mesh, private endpoints and on-premises routing.

### IP planning

```text
Maximum system nodes:
Maximum user nodes:
Max Pods per node:
Node IP requirements:
Pod IP requirements by network mode:
Upgrade surge nodes:
Zone failure headroom:
Private endpoint IPs:
Load balancer/frontend IPs:
Subnet free IP reserve:
CIDR overlap with VPN/ExpressRoute:
```

```powershell
$net = Invoke-Ch081Azure network vnet show -g $networkGroup -n $vnet | ConvertFrom-Json
$nodeNet = Invoke-Ch081Azure network vnet subnet show -g $networkGroup --vnet-name $vnet -n $subnet | ConvertFrom-Json
$nodeSubnetId = $nodeNet.id
if (!$nodeSubnetId -or $net.location -ne $location) { throw 'Review subnet and region' }
$net.addressSpace
$nodeNet | Select-Object -Property @('id','addressPrefix','addressPrefixes','networkSecurityGroup','routeTable','natGateway')
```

**Worked IPv4 example.** A /26 node subnet has 64 addresses. Azure reserves five, leaving 59 before other allocations. Three system nodes, twelve user nodes at maximum scale and three simultaneous surge nodes consume 18 node addresses. Reserving another six for other uses leaves 35. Reconcile the estimate with actual interfaces, private endpoints and internal frontends in that subnet.

Overlay allocates one /24 Pod block per node regardless of the configured Pod limit. A /20 has only 16 blocks and falls short by two. A /19 supplies 32 blocks, leaving 14. Overlay traffic leaving the cluster normally uses the node IP as its source before any further egress translation. For flat Pod subnet networking, size the separate Pod allocation using its actual allocation mode.

**Expected:** VNet/subnet and Pod CIDRs are approved and do not overlap with connected networks.

## 6. Lab 4 — Private cluster and API endpoint design

AKS supports private cluster configurations and controlled public API exposure. The choice changes operator connectivity, DNS requirements and CI/CD deployment paths.

### Private API acceptance

1. Private DNS resolution from approved operator networks.
2. VPN, ExpressRoute, peered VNet or approved jump-host connectivity.
3. NSG, firewall and route-table rules for required traffic.
4. Azure CLI and kubelogin access to the API.
5. Recovery path if corporate network access is unavailable.
6. Documented DNS and identity ownership.

For the private-cluster path below use AKS-managed private DNS. A public DNS name and public API reachability are separate settings. Confirm DNS forwarding from the actual operator and CI networks. Management API access alone cannot demonstrate Kubernetes API connectivity.

```powershell
function Get-Ch081Cluster {
    $item = Invoke-Ch081Azure aks show -g $resourceGroup -n $cluster | ConvertFrom-Json
    if ($item.id -ne $expectedId -or $item.location -ne $location -or $item.provisioningState -ne 'Succeeded' -or !$item.apiServerAccessProfile.enablePrivateCluster -or !$item.privateFqdn) { throw 'Check private AKS target' }
    return $item
}
if ($existing.Count -gt 0) {
    $aks = Get-Ch081Cluster
    Resolve-DnsName -Name $aks.privateFqdn
    if (!(Test-NetConnection -ComputerName $aks.privateFqdn -Port 443 -InformationLevel Quiet)) { throw 'Private API unreachable' }
}
```

Define the function even for a planned cluster. Compare the resolved address to the approved private endpoint. TCP success does not establish TLS trust or API permissions.

## 7. Lab 5 — Understand Microsoft Entra, Azure RBAC and managed identities

### Permission layers

1. **Azure RBAC:** permission to manage Azure AKS resources, VNet, identities and disks.
2. **AKS authentication:** Microsoft Entra integration and kubeconfig token acquisition.
3. **Kubernetes authorization:** Kubernetes RBAC or Azure RBAC for Kubernetes Authorization, depending on cluster setup.
4. **Workload identity:** federated identity credentials and managed identity for Pod access to Azure APIs.

An Azure subscription Owner role does not necessarily grant all Kubernetes API permissions under every AKS authorization configuration.

For an existing target, distinguish the Azure Kubernetes Service Cluster User Role, which can retrieve user credentials, from data-plane roles such as Azure Kubernetes Service RBAC Reader. A kubeconfig alone does not grant Pod access. With Azure RBAC for Kubernetes enabled, Entra subjects use Azure authorization and Kubernetes service accounts still use Kubernetes RBAC.

```powershell
if ($existing.Count -gt 0) {
    $aks | Select-Object -Property @('identity','identityProfile','aadProfile','disableLocalAccounts','oidcIssuerProfile','securityProfile')
    Invoke-Ch081Azure role assignment list --scope $expectedId --include-inherited
}
```

Review group membership, activation status and effective permissions separately. The control-plane identity manages Azure dependencies such as subnet operations. The kubelet identity can pull images from a registry. An application uses its own federated identity with an exact service account subject, issuer and audience. Enabling the issuer alone grants no application permissions.

### Identity design

- Prefer Microsoft Entra groups over individual access grants.
- Use short-lived credentials and approved Conditional Access.
- Separate cluster administration from application deployment.
- Use workload identity rather than embedding client secrets in Pods.
- Scope managed identities to required Key Vault, Storage or other resources.
- Record break-glass access and audit ownership.

## 8. Lab 6 — Plan system and user node pools

AKS distinguishes **system node pools** intended for critical system Pods and **user node pools** for application workloads.

| Node pool | Primary responsibility | Design considerations |
|---|---|---|
| System | CoreDNS and critical system services | Regular priority capacity, size and availability |
| User/general | Stateless applications | Autoscaling, AZ spread, requests |
| User/stateful | Databases and stateful workloads | Storage topology, graceful disruption |
| User/Spot | Interruption-tolerant batch | Eviction, retry and cost |
| User/GPU | ML and GPU inference | GPU drivers, quotas and taints |

Plan at least two Linux system nodes and use three for the example. Check the system SKU minimum of four vCPUs and 4 GB of memory, the supported zones and regional quota. Each system pool must support at least 30 Pods per node. B-series VMs are unsupported. The four-vCPU workers in this exercise are for staging. For large clusters, evaluate Microsoft’s recommendation of three eight-vCPU nodes or two nodes with at least sixteen vCPUs each. System mode alone does not exclude applications. To dedicate the pool, plan a CriticalAddonsOnly=true:NoSchedule taint after providing suitable user capacity. Verify placement and disruption budgets after section 11.

```powershell
if ($existing.Count -gt 0) {
    Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster
}
```

**Expected:** node pool ownership, min/max bounds, VM size, zone coverage, OS image and upgrade settings are recorded.

## 9. Lab 7 — Prepare Azure CLI provisioning configuration

**New private AKS Standard cluster only.** Review this example before execution. It assumes a region and VM SKU supporting zones 1, 2 and 3, a preauthorized user-assigned control-plane identity, AKS-managed private DNS and approved Standard Load Balancer egress. Private API access does not prevent public outbound IP creation. If policy requires a firewall or NAT gateway, redesign the outbound path before provisioning. This is not a complete regulated workload baseline.

### Mandatory preflight

- Match the subnet ID, region, availability zones, version from section 4, VM family quota and six initial worker VMs plus surge to the approved change.
- Confirm provider registration, permissions to assign the identity, subnet join and management permissions for that identity, private DNS resolution and necessary outbound destinations. Wait for role propagation.
- Verify that the operator can retrieve user credentials and that a separate authorized administrator can assign scoped Kubernetes access through Azure after creation. Local accounts will be disabled.
- Check the sample ranges against all connected networks. The DNS IP must lie within the Service range and cannot be its first address. Replace the example addresses as a set.
- Confirm support for every flag with the installed CLI help. Record cost ceiling, teardown owner, recovery path and expected network policy, diagnostics and backup follow-up work.

### Prepare arguments without provisioning

```powershell
$identityId = Read-Host 'Approved user-assigned identity resource ID'
$kubernetesVersion = Read-Host 'Approved supported Kubernetes version'
$sshKey = Read-Host 'Approved SSH public key file ending in .pub'
if (!$identityId -or !$kubernetesVersion -or $sshKey -notlike '*.pub' -or !(Test-Path -LiteralPath $sshKey -PathType Leaf)) { throw 'Check provisioning inputs' }
$createArgs = @(
    'aks','create','-g',$resourceGroup,'-n',$cluster,'--location',$location
    '--tier','standard','--kubernetes-version',$kubernetesVersion
    '--nodepool-name','sys','--node-count','3','--node-vm-size','Standard_D4s_v5'
    '--zones','1','2','3','--network-plugin','azure','--network-plugin-mode','overlay'
    '--vnet-subnet-id',$nodeSubnetId,'--pod-cidr','10.240.0.0/19'
    '--service-cidr','10.241.0.0/20','--dns-service-ip','10.241.0.10'
    '--load-balancer-sku','standard','--outbound-type','loadBalancer'
    '--enable-private-cluster','--disable-public-fqdn','--private-dns-zone','system'
    '--enable-managed-identity','--assign-identity',$identityId
    '--enable-aad','--enable-azure-rbac','--disable-local-accounts'
    '--enable-oidc-issuer','--enable-workload-identity','--ssh-key-value',$sshKey
)
$poolArgs = @(
    'aks','nodepool','add','-g',$resourceGroup,'--cluster-name',$cluster
    '--name','apps','--mode','User','--node-count','3','--node-vm-size','Standard_D4s_v5'
    '--zones','1','2','3','--vnet-subnet-id',$nodeSubnetId,'--labels','workload=ch081'
)
```

### Optional billable creation

Skip if using an existing cluster or IaC. Review the prepared arrays and verify exclusive control of this resource name. Execute only after the preflight and change approval.

```powershell
$clusterNames = Invoke-Ch081Azure aks list -g $resourceGroup --query '[].name' | ConvertFrom-Json
if ($clusterNames -contains $cluster -or $existing.Count -gt 0) { throw 'Cluster already exists' }
if ((Read-Host 'Enter approved new AKS resource ID') -ine $expectedId) { throw 'Creation cancelled' }
Invoke-Ch081Azure @createArgs | Out-Null
$aks = Get-Ch081Cluster
if ($aks.networkProfile.networkPluginMode -ne 'overlay' -or !$aks.aadProfile.enableAzureRbac -or !$aks.disableLocalAccounts) { throw 'Review created cluster' }
Invoke-Ch081Azure @poolArgs | Out-Null
$existing = @(Get-Ch081Cluster)
```

If either request fails, inspect Activity Log and actual resources before retrying. Partial deployment may still incur charges. Verify the intended role assignments through the approved access process, then repeat sections 6–8. Check pool provisioning state and subnet IDs before continuing.

## 10. Lab 8 — Infrastructure as Code governance

Terraform, Bicep or ARM can manage AKS resources. Select one system of record per resource to avoid unmanaged drift.

### IaC review checklist

```text
Subscription/tenant/provider pinned:
Region and availability zones:
VNet/subnet and outbound design:
AKS version and SKU/tier:
Managed identities and role assignments:
System and user node pools:
Autoscaler min/max:
Private API and DNS:
Azure RBAC / Entra integration:
Workload identity / OIDC issuer:
CSI and storage classes:
Azure Monitor / Log Analytics:
Key Vault integration:
Tags, budgets and policy:
State encryption and locking:
Plan approval and rollback:
```

Skip the following commands unless you have an initialized and reviewed Terraform project with the intended provider identity, backend and workspace.

```powershell
terraform fmt -check
if ($LASTEXITCODE -ne 0) { throw 'Formatting failed' }
terraform validate
if ($LASTEXITCODE -ne 0) { throw 'Validation failed' }
if (Test-Path -LiteralPath '.\ch081.plan') { throw 'Plan already exists' }
terraform plan '-out=ch081.plan'
if ($LASTEXITCODE -ne 0) { throw 'Plan failed' }
terraform show ch081.plan
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect plan' }
```

The saved plan can contain cleartext secrets. Restrict its directory and retire it after review. Do not commit state files, secrets or sensitive plan output.

## 11. Lab 9 — Configure kubectl and kubelogin

Use a private directory and the same Azure CLI session. This path assumes managed Entra authentication and a private cluster with the private FQDN in its user credentials. Never print the kubeconfig. Verify the private DNS path first.

```powershell
# The Kubernetes username can differ from the Azure CLI sign-in name.
# Use a separately verified identity mapping. Stop if SelfSubjectReview is unavailable.
$aks = Get-Ch081Cluster
if (!$aks.aadProfile.managed) { throw 'Expected managed Entra integration' }
$kube = Join-Path $HOME ("ch081-" + [guid]::NewGuid().ToString() + ".yaml")
$ctx = 'ch081-private'
if (Test-Path -LiteralPath $kube) { throw 'Choose an unused file' }
Invoke-Ch081Azure aks get-credentials -g $resourceGroup -n $cluster --file $kube --context $ctx --format exec
kubelogin convert-kubeconfig -l azurecli --kubeconfig $kube
if ($LASTEXITCODE -ne 0) { throw 'Credential conversion failed' }
function Invoke-Ch081Kube {
    Confirm-Ch081Account
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'Kubernetes command failed' }
}
$approvedSubject = Read-Host 'Expected Kubernetes username from the approved access record'
if (!$approvedSubject) { throw 'Missing approved subject' }
function Confirm-Ch081Target {
    $live = Get-Ch081Cluster
    $url = Invoke-Ch081Kube config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
    if (!$url -or $url -notin @("https://$($live.privateFqdn)","https://$($live.privateFqdn):443")) { throw 'Unexpected API server' }
    $actualSubject = Invoke-Ch081Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($actualSubject -cne $approvedSubject) { throw 'Unexpected Kubernetes subject' }
}
Confirm-Ch081Target
Invoke-Ch081Kube auth whoami
Invoke-Ch081Kube auth can-i list pods --all-namespaces
Invoke-Ch081Kube get nodes -L 'kubernetes.azure.com/agentpool,kubernetes.azure.com/mode,topology.kubernetes.io/zone' -o wide
Invoke-Ch081Kube get pdb -A
```

Verify the Kubernetes identity against the approved mapping. The inventory requires cluster-wide read access. If denied, record that gap and stop the affected steps. Do not switch to administrator credentials. A valid control-plane resource does not establish that any worker has joined.

## 12. Lab 10 — Validate cluster networking and add-ons

```powershell
Invoke-Ch081Azure aks show --resource-group $resourceGroup --name $cluster --query '{Network:networkProfile,Addons:addonProfiles}'
Invoke-Ch081Kube -n kube-system get 'deployments,daemonsets'
Invoke-Ch081Kube -n kube-system get service kube-dns
Invoke-Ch081Kube get services -A
Invoke-Ch081Kube get endpointslices -A
Invoke-Ch081Kube get csidrivers
Invoke-Ch081Kube get storageclasses
```

For a configured ingress, record the controller, listener scope, TLS hostname, backend health and an approved synthetic request. Mark absent ingress as Not run. Compare an allowed and denied network flow using approved test clients before claiming policy enforcement.

### Validation gates

1. CoreDNS Pods Ready and distributed.
2. CNI Pods/dataplane healthy.
3. Nodes have correct Pod CIDRs and zone labels.
4. ClusterIP service routing works.
5. Private DNS and egress function as designed.
6. Azure Disk/Files CSI drivers are present when required.
7. Network policy enforcement is tested, not assumed.

## 13. Lab 11 — Deploy an isolated application smoke test

Optional staging write test. Use a new exclusive namespace with no concurrent editors. Verify an approved Linux user pool has the label `workload=ch081` and sufficient capacity. Skip if missing. Confirm permissions to create the namespace, manage the two test objects and execute the HTTP check. Use an approved immutable BusyBox digest after verifying applet support. Save `ch081-smoke.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch081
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
        workload: ch081
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: busybox:1.36
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch081-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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
  namespace: ch081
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
$labUid = Invoke-Ch081Kube create namespace ch081 -o 'jsonpath={.metadata.uid}'
function Confirm-Ch081Lab {
    Confirm-Ch081Target
    $actual = Invoke-Ch081Kube get namespace ch081 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $actual -cne $labUid) { throw 'Namespace changed' }
}
Confirm-Ch081Lab
Invoke-Ch081Kube -n ch081 create '--dry-run=server' -f .\ch081-smoke.yaml
$ids = @{}
$names = @('deployment/web','service/web')
$records = Invoke-Ch081Kube -n ch081 create -f .\ch081-smoke.yaml -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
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
Invoke-Ch081Kube -n ch081 rollout status deployment/web '--timeout=180s'
Invoke-Ch081Kube -n ch081 get pods -o wide
Invoke-Ch081Kube -n ch081 get endpointslices -l 'kubernetes.io/service-name=web' -o yaml
function Confirm-Ch081Web {
    Confirm-Ch081Lab
    $deployment = Invoke-Ch081Kube -n ch081 get deployment/web -o json | ConvertFrom-Json -ErrorAction Stop
    $service = Invoke-Ch081Kube -n ch081 get service/web -o json | ConvertFrom-Json -ErrorAction Stop
    if ($deployment.metadata.uid -cne $ids['deployment/web'] -or $deployment.metadata.deletionTimestamp -or
        $service.metadata.uid -cne $ids['service/web'] -or $service.metadata.deletionTimestamp -or
        $service.spec.type -ne 'ClusterIP' -or !$deployment.metadata.generation -or
        $deployment.status.observedGeneration -ne $deployment.metadata.generation -or
        $deployment.spec.replicas -ne 2 -or $deployment.status.replicas -ne 2 -or
        $deployment.status.updatedReplicas -ne 2 -or $deployment.status.readyReplicas -ne 2 -or
        $deployment.status.availableReplicas -ne 2) { throw 'Recheck the Service and current rollout' }
}
Confirm-Ch081Web
$reply = Invoke-Ch081Kube -n ch081 exec deployment/web -c web '--' wget -T 5 -qO- http://web/
if (@($reply).Count -ne 1 -or $reply -cne 'ch081-ok') { throw 'Unexpected Service response' }
Confirm-Ch081Web
```

Expect two Ready Pods on approved nodes, two distinct ready endpoints on port 8080 and the expected body through Service port 80. Record actual zone placement. One HTTP request does not establish balanced traffic, zone resilience, ingress health or storage durability. No public listener is created. Stop on partial creation and reconcile with the owner instead of adopting an existing namespace.

## 14. Lab 12 — Validate storage, monitoring and security baseline

```powershell
Invoke-Ch081Kube get csidrivers
Invoke-Ch081Kube get storageclasses -o yaml
Invoke-Ch081Kube get pvc -A
Invoke-Ch081Kube get pv
Invoke-Ch081Kube get networkpolicies -A
Invoke-Ch081Kube get rolebindings -A
Invoke-Ch081Kube get clusterrolebindings
Invoke-Ch081Azure aks show --resource-group $resourceGroup --name $cluster --query '{ContainerInsights:addonProfiles.omsagent,Metrics:azureMonitorProfile.metrics,Identity:identity,Security:securityProfile}'
Invoke-Ch081Azure monitor diagnostic-settings list --resource $expectedId
```

A driver or StorageClass listing establishes inventory only. Record a separate approved PVC mount and restore test or mark it Not run. For delayed binding, check for a schedulable consumer before diagnosing a CSI failure.

### Storage design

- Azure Disk CSI for block storage and typical ReadWriteOnce workloads.
- Azure Files CSI for shared filesystem use cases.
- Disk zone topology, snapshots and encryption.
- StorageClass reclaim policies and retention.
- Database-consistent backup procedures independent of CSI snapshots.
- Appropriate Key Vault/managed identity permissions.

### Monitoring design

- Azure Monitor/Container Insights or approved Prometheus/Grafana stack.
- Node Ready, CPU/memory and Pod restart signals.
- API availability and application SLOs.
- CNI/IP capacity, CoreDNS and ingress health.
- Disk attachment and storage latency.
- Azure Activity Logs and Kubernetes audit logs.
- Azure Cost Management and budget alerts.

Check the destination for a recent control-plane audit event and an actual metric sample. Correlate Azure Activity Log management operations separately. Test alert delivery and record the receiving team, timestamp and escalation route.

**Expected:** storage, identity, monitoring and audit dependencies have named owners.

## 15. Lab 13 — Provisioning failure tabletop

**Scenario:** an AKS resource reports Succeeded. Replacement nodes fail to join, the operator cannot reach the private endpoint and a previously deployed application has a Pending claim. Use the last known telemetry or an independently approved management path until access is restored.

### Investigation sequence

1. Verify subscription, region and cluster provisioning state.
2. Check managed identity permissions on VNet/subnet.
3. Inspect VMSS instance health and node bootstrap.
4. Validate NSGs, UDRs, NAT/firewall and outbound access.
5. Confirm private DNS zone linkage and operator network path.
6. Review node subnet free IPs and Pod IP model.
7. Check consumer scheduling events, StorageClass binding mode and CSI errors. If no eligible node exists, WaitForFirstConsumer may explain the Pending claim.
8. Verify Azure Disk topology and managed identity permissions.
9. Confirm quota, VM SKU availability and AZ restrictions.
10. Document safe remediation, rollback and cost impact.

**Expected:** distinguish identity, networking, node provisioning and storage failures without rebuilding the cluster blindly.

## 16. Production provisioning runbook

### Pre-change

1. Approve architecture, subscription, region and cost.
2. Review VNet, subnet, CIDR and private API design.
3. Confirm Entra, Azure RBAC and managed identity ownership.
4. Select a supported Kubernetes version and record managed image, add-on and upgrade channel behavior.
5. Confirm system/user node pools and autoscaling bounds.
6. Validate backup, observability and DR requirements.
7. Review IaC plan and change rollback constraints.

### Provision

1. Confirm Azure subscription and authenticated principal.
2. Apply approved IaC or Azure CLI configuration.
3. Verify cluster provisioning state and API endpoint.
4. Configure the dedicated kubeconfig and verify the authenticated subject.
5. Validate system and user pools, zone placement and Kubernetes add-ons.
6. Verify workload identity, storage and network controls.
7. Run staging smoke tests and collect evidence.

### Handover

1. Record resource group, node resource group and ownership.
2. Register dashboards, alerts and on-call escalation.
3. Establish Kubernetes/AKS upgrade lifecycle review.
4. Validate data backup and disaster recovery.
5. Review cost, capacity and policy compliance.
6. Obtain application, platform and security acceptance.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| AKS creation fails | Permissions, quota, VNet | Azure Activity Log, AKS operations |
| Private API unreachable | DNS, route, VPN/ExpressRoute | Private DNS and connectivity |
| kubectl Unauthorized | Entra token/kubelogin | az account, kubeconfig |
| kubectl Forbidden | Azure RBAC/Kubernetes RBAC | Role assignments and auth checks |
| Nodes NotReady | VMSS, subnet, outbound network | Node conditions, VMSS health |
| Pods Pending | Placement or sandbox failure | Check node assignment, scheduler and CNI events |
| DNS failure | CoreDNS, CNI, VNet DNS | CoreDNS logs and routes |
| PVC Pending | Delayed binding, CSI or identity | Consumer placement, PVC events and CSI logs |
| LoadBalancer Pending | Azure identity, subnet, quota | Service Events, Azure LB |
| Unexpected charges | VMSS, disks, NAT, logs | Cost Management and tags |

## 18. Cleanup and cost safeguards

Only after a successful section 13 run, review the two objects in the same exclusive session and save evidence. Stop if ownership changed or another operator is editing the resources. UID checks cannot prevent simultaneous replacement.

```powershell
Confirm-Ch081Lab
Invoke-Ch081Kube -n ch081 get 'deployments,pods,services,pvc,ingresses'
```

After confirming the inventory, remove only the recorded Service and Deployment.

```powershell
foreach ($obj in @('service/web','deployment/web')) {
    Confirm-Ch081Lab
    $uid = Invoke-Ch081Kube -n ch081 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $ids[$obj]) { throw 'Object changed' }
    Invoke-Ch081Kube -n ch081 delete $obj '--cascade=foreground' '--timeout=120s'
}
Invoke-Ch081Kube -n ch081 get 'deployments,pods,services'
```

Leave namespace retirement to the owner after a full inventory. Retire the isolated kubeconfig under workstation policy. The cluster and both pools remain billable until separately retired. Record a deadline and verify residual charges.

**Do not automatically delete an AKS cluster, node resource group, VNet, managed identity, disks, private DNS zones or shared resources.** A lab-owned cluster may be decommissioned only under an approved teardown plan that accounts for PV reclaim policies, retained disks, load balancers, Log Analytics, snapshots and residual charges.

## 19. Chapter acceptance checklist

- [ ] Subscription, tenant and authenticated principal verified.
- [ ] AKS control-plane and node responsibilities documented.
- [ ] Resource group and node resource group design understood.
- [ ] VNet/subnet, Pod CIDR and upgrade surge capacity planned.
- [ ] Private/public API access and DNS paths reviewed.
- [ ] Microsoft Entra, Azure RBAC and workload identity mapped.
- [ ] System/user node pool design and availability documented.
- [ ] Azure CLI provisioning plan reviewed or marked Not run.
- [ ] IaC plan and drift governance reviewed or marked Not run.
- [ ] kubelogin and kubeconfig access validated or marked Not run.
- [ ] CNI, CoreDNS, Services and CSI checked.
- [ ] Application smoke test completed or marked Not run.
- [ ] Storage, monitoring, security and cost controls reviewed.
- [ ] Provisioning failure tabletop completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 20. References

- [Azure Kubernetes Service Documentation](https://learn.microsoft.com/en-us/azure/aks/)
- [AKS Concepts](https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts)
- [AKS Networking Concepts](https://learn.microsoft.com/en-us/azure/aks/concepts-network)
- [Azure CNI Overlay](https://learn.microsoft.com/en-us/azure/aks/azure-cni-overlay)
- [AKS Private Clusters](https://learn.microsoft.com/en-us/azure/aks/private-clusters)
- [AKS Managed Identities](https://learn.microsoft.com/en-us/azure/aks/managed-identity-overview)
- [AKS Microsoft Entra Integration](https://learn.microsoft.com/en-us/azure/aks/entra-id-control-plane-authentication)
- [AKS Workload Identity](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [AKS Node Pools](https://learn.microsoft.com/en-us/azure/aks/create-node-pools)
- [AKS Storage Concepts](https://learn.microsoft.com/en-us/azure/aks/concepts-storage)
- [Azure CLI AKS Reference](https://learn.microsoft.com/en-us/cli/azure/aks?view=azure-cli-latest)
- [kubelogin](https://azure.github.io/kubelogin/)
- [AKS address planning](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ip-address-planning)
- [Azure subnet reservations](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-networks-faq)
- [System pool requirements](https://learn.microsoft.com/en-us/azure/aks/use-system-pools)
- [AKS node pool CLI](https://learn.microsoft.com/en-us/cli/azure/aks/nodepool?view=azure-cli-latest)
- [Kubeconfig access](https://learn.microsoft.com/en-us/azure/aks/control-kubeconfig-access)
- [Azure RBAC for Kubernetes](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization)
- [kubelogin conversion options](https://azure.github.io/kubelogin/cli/convert-kubeconfig.html)
- [AKS monitoring](https://learn.microsoft.com/en-us/azure/aks/monitor-aks)
- [Terraform plan handling](https://developer.hashicorp.com/terraform/cli/commands/plan)

---

[← Previous · 080](080-eks-production-operations-project.md) · [Chapter index](../README.md) · [Next · Chapter 082 — AKS Node Pools and Autoscaling →](082-aks-node-pools-and-autoscaling.md)
