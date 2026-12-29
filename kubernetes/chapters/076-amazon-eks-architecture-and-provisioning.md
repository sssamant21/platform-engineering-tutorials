# Chapter 076 — Amazon EKS Architecture and Provisioning

**Track:** Kubernetes Administration · **Part 16 — Amazon EKS Administration**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes platform engineers, AWS cloud engineers  
**Prerequisites:** Chapters 001–015, 026–030, 061–070; AWS account with approved permissions; Windows PowerShell; AWS CLI v2; kubectl; optional eksctl and Terraform

## 1. Production scenario and objectives

A platform team needs to deploy a new Amazon EKS cluster for a customer-facing application and stateful services. The cluster must use private networking, controlled API access, auditable IAM authentication, supported add-ons, and node capacity across availability zones. The design must support future autoscaling, disaster recovery, cost governance and controlled Kubernetes version upgrades.

**Mission:** understand EKS architecture, design a secure and operable cluster, produce a reviewed provisioning plan, and validate the resulting cluster without assuming cloud provisioning succeeded.

### Learning outcomes

1. Explain the EKS control plane and shared-responsibility model.
2. Design VPC/subnets, routing, IP capacity and API endpoint access.
3. Understand IAM cluster roles, node roles and Kubernetes authorization.
4. Choose managed node groups, Fargate and Karpenter appropriately.
5. Plan VPC CNI, CoreDNS, kube-proxy and CSI add-ons.
6. Compare eksctl, AWS CLI, Terraform and GitOps provisioning workflows.
7. Provision an isolated EKS staging cluster only after approval.
8. Validate node readiness, access, network, storage, observability and cost.
9. Establish operational runbooks, upgrade policy and disaster recovery prerequisites.

## 2. EKS architecture and responsibility boundaries

The AWS EKS management API describes clusters, node groups and managed add-ons. The Kubernetes API serves objects such as Deployments. A user can describe an EKS cluster while lacking a route to its Kubernetes API or permission to list Pods.

| Layer | AWS responsibility | Platform team verifies |
|---|---|---|
| Regional control plane | API servers, scheduler, controllers and etcd across Availability Zones (AZs) | Version lifecycle, endpoint exposure, logging, access and recovery plans |
| Customer VPC | EKS creates network interfaces in selected cluster subnets | Subnets, security groups, DNS, routes and IP headroom |
| Compute | Depends on managed groups, Fargate or Auto Mode | Workload placement, disruption, node updates where applicable and capacity |
| Applications | Underlying cloud services according to their service model | Pod security, authorization, observability, backups and tested recovery |

### Choose a lab path

For an existing staging cluster run sections 3–9, skip provisioning and continue at section 12. For a new cluster complete sections 3–5, read sections 6–9 as design guidance, then choose one provisioning owner in section 10 or 11. After creation run the commands in sections 6–9 before section 12. Without account access complete only the design and tabletop.

## 3. Lab 1 — Verify tools, AWS identity and region

Use one dedicated PowerShell session and approved short-lived credentials. Avoid conflicting environment credentials. PowerShell uses `$PROFILE` for its own profile path. Keep the AWS selection in a separate variable.

```powershell
$env:AWS_PAGER = ''  # Disable paging in this dedicated lab shell
aws --version
kubectl version --client
aws configure list-profiles
$awsProfile = Read-Host 'Approved staging AWS profile'
$region = Read-Host 'Approved AWS Region'
$account = Read-Host 'Expected staging account ID'
if (!$awsProfile -or !$region -or $account -notmatch '^[0-9]{12}$') { throw 'Check staging inputs' }
$approvedCaller = Read-Host 'Exact approved STS caller ARN for this session'
if (!$approvedCaller) { throw 'Approved caller required' }
function Confirm-Ch076Account {
    $raw = aws sts get-caller-identity --profile $awsProfile --region $region --output json
    if ($LASTEXITCODE -ne 0 -or !$raw) { throw 'Check credentials and STS connectivity' }
    $caller = $raw | ConvertFrom-Json
    if ($caller.Account -ne $account -or $caller.Arn -cne $approvedCaller) { throw 'Unexpected AWS account or session' }
    $caller.Arn
}
Confirm-Ch076Account
```

Match the displayed principal to the approved role. Account equality alone cannot establish the role. Use `eksctl version` or `terraform version` only on the corresponding path.

## 4. Lab 2 — Inventory existing EKS and AWS prerequisites

```powershell
aws eks list-clusters --region $region --profile $awsProfile
aws eks describe-cluster-versions --version-status STANDARD_SUPPORT --region $region --profile $awsProfile --query 'clusterVersions[].clusterVersion' --output table
aws ec2 describe-vpcs --region $region --profile $awsProfile --query 'Vpcs[].{VpcId:VpcId,Cidr:CidrBlock,State:State}' --output table
$vpcId = Read-Host 'Approved staging VPC ID'
if ($vpcId -notmatch '^vpc-[0-9a-f]+$') { throw 'Check VPC ID' }
aws ec2 describe-subnets --region $region --profile $awsProfile --filters "Name=vpc-id,Values=$vpcId" --query 'Subnets[].{Id:SubnetId,AZ:AvailabilityZone,Cidr:CidrBlock,Free:AvailableIpAddressCount}' --output table
aws ec2 describe-route-tables --region $region --profile $awsProfile --filters "Name=vpc-id,Values=$vpcId"
aws ec2 describe-vpc-endpoints --region $region --profile $awsProfile --filters "Name=vpc-id,Values=$vpcId"
```

Stop on failed inventory. Confirm that the selected version is supported by the provisioning tool, node image and add-ons. Trace each subnet to its actual route table, including implicit main-table associations.

### Inventory worksheet

```text
AWS account / environment:
Region and availability zones:
VPC ID / CIDR:
Private subnet IDs / free IPs:
Public subnet IDs / ingress plan:
NAT gateway or private VPC endpoints:
DNS resolution / hostnames:
Security groups / NACLs:
KMS key and policy:
Cluster IAM role:
Node IAM role:
EKS access administrator:
Kubernetes version:
Node operating system/AMI:
Cost owner / tags:
```

**Expected:** existing infrastructure and CIDR/IP limits are understood before cluster design.

## 5. Lab 3 — Design VPC and subnet topology

A production EKS design commonly places worker nodes in private subnets across at least two or three availability zones, with carefully controlled ingress and egress.

### Design considerations

- VPC CIDR and subnet sizes must accommodate node and Pod IP growth.
- For a regional IPv4 cluster, select cluster subnets in at least two distinct supported AZs. Each needs at least six available IP addresses for EKS. AWS recommends at least 16.
- Cluster subnets for control-plane interfaces and worker subnets can overlap. Allow room for both demands and upgrades.
- NAT gateways can create substantial hourly and per-GB charges.
- Private VPC endpoints can reduce NAT dependency for supported AWS services.
- EBS volumes are availability-zone scoped; schedule stateful Pods accordingly.
- Internal/external load balancers require correct subnet discovery and routing.
- Use dedicated security groups and least-privilege traffic rules.
- Avoid CIDR overlap with on-premises, peered VPCs or recovery regions.

### IP planning worksheet

```text
Peak EC2 nodes:
Max Pods per node:
Estimated Pod IPs:
Warm IP/prefix allocation:
Control-plane ENI headroom:
Load balancer ENIs:
Zone-failure spare IPs:
Growth reserve:
Available subnet IPs:
```

### Worked IPv4 exercise

A shared subnet has 120 free addresses. Assume four additional EC2 nodes in secondary-IP mode, each needing one ENI primary address, 20 Pod addresses and five warm addresses. Assume a compatible instance type. That consumes 4 × (1 + 20 + 5) = 104 addresses. Reserving 16 for EKS leaves zero growth margin. One extra replacement node needs 26 more addresses. This fails the surge test.

Recalculate per AZ using actual interface counts, Pod limits, load balancers and failover demand. IPv4 prefix delegation needs contiguous /28 blocks. Sixteen scattered addresses cannot supply a prefix.

## 6. Lab 4 — Understand EKS API endpoint access

Private nodes and private Kubernetes API access are separate choices. An EKS management interface VPC endpoint serves AWS API requests. The cluster has its own Kubernetes API endpoint. For private access verify VPC DNS support and hostnames, operator routing and cluster security group access to TCP 443. Public CIDR restrictions apply only to the public endpoint.

For nodes without internet egress, map dependencies to reachable services. Examples include ECR API and registry endpoints plus S3 for image layers, regional STS for IRSA, EKS Auth for Pod Identity and CloudWatch Logs for log shipping. Mirror public images to an accessible registry when required.

Run only after the cluster exists. Keep the returned metadata for later checks.

```powershell
$cluster = Read-Host 'Approved existing cluster name'
if (!$cluster) { throw 'Cluster name required' }
$raw = aws eks describe-cluster --name $cluster --region $region --profile $awsProfile --query cluster --output json
if ($LASTEXITCODE -ne 0 -or !$raw) { throw 'Cannot inspect cluster' }
$eks = $raw | ConvertFrom-Json
if ($eks.status -ne 'ACTIVE' -or $eks.resourcesVpcConfig.vpcId -ne $vpcId) { throw 'Check status and VPC' }
$eks.arn
$eks.version
$eks.endpoint
$eks.resourcesVpcConfig
$eks.accessConfig
$eks.logging
```

Match the ARN, version, subnets and endpoint settings to the independent approval record. ACTIVE alone says nothing about usable node capacity.

## 7. Lab 5 — IAM roles, EKS access entries and authorization

Separate the EKS cluster service role, EC2 node role, operator role and application role. For IAM-based operator access, the AWS CLI obtains a token, EKS authenticates the principal and Kubernetes RBAC or EKS access policies can authorize the request.

| Mode | IAM identity mapping |
|---|---|
| `CONFIG_MAP` | Legacy aws-auth mappings |
| `API_AND_CONFIG_MAP` | Both stores. An access entry takes precedence for the same principal. |
| `API` | EKS access entries |

Enabling access entries is a one-way change. Inventory existing mappings and test an independent recovery administrator before migration. Use a listed IAM role ARN, not an STS session ARN.

```powershell
if ($eks.accessConfig.authenticationMode -in @('API', 'API_AND_CONFIG_MAP')) {
    aws eks list-access-entries --cluster-name $cluster --region $region --profile $awsProfile
    if ($LASTEXITCODE -ne 0) { throw 'Check access entry permissions' }
    $principal = Read-Host 'Listed IAM role ARN'
    aws eks describe-access-entry --cluster-name $cluster --principal-arn $principal --region $region --profile $awsProfile
    aws eks list-associated-access-policies --cluster-name $cluster --principal-arn $principal --region $region --profile $awsProfile
}
```

Review group bindings and policy scopes. Test specific verbs and namespaces with the actual intended identity.

### Security principles

- Prefer IAM Identity Center and short-lived credentials.
- Use least-privilege cluster access and namespace RBAC.
- Separate break-glass cluster admin from routine operators.
- On supported Linux EC2 nodes, EKS Pod Identity needs the agent or equivalent Auto Mode capability and a role association. IAM roles for service accounts (IRSA) use an IAM OIDC provider and scoped trust. Use a supported path such as IRSA for Fargate.
- Never grant node IAM roles broad application permissions.
- Audit access entries, CloudTrail and Kubernetes audit logs.

## 8. Lab 6 — Select compute: managed nodes, Fargate or Karpenter

| Option | Strength | Operational consideration |
|---|---|---|
| EKS managed node groups | AWS-managed node group lifecycle | Node sizing, updates and capacity still require planning |
| Self-managed EC2 nodes | Customization and control | Greater bootstrap and patching responsibility |
| EKS Fargate | No customer-managed worker EC2 nodes for supported Pods | Workload/daemon/storage limitations and pricing |
| Self-managed Karpenter | Flexible EC2 provisioning | Operate the controller, NodePools, EC2NodeClasses and disruption policy |
| EKS Auto Mode | AWS manages additional compute, networking and storage capabilities | Check feature compatibility and the Auto Mode NodeClass API |

Fargate does not support DaemonSets or EBS volume mounts. For DBRE workloads, assess storage attachment, local storage, networking, kernel requirements, Pod placement and graceful shutdown. Stateful services may need more controlled placement than stateless APIs.

```powershell
aws eks list-nodegroups --cluster-name $cluster --region $region --profile $awsProfile
aws eks list-fargate-profiles --cluster-name $cluster --region $region --profile $awsProfile
```

These lists do not enumerate every compute type. Inspect nodes and discover NodePool APIs in section 12. A maximum group size alone does not enable demand-based scaling.

## 9. Lab 7 — Plan and verify EKS add-ons

Common cluster components include Amazon VPC CNI, CoreDNS, kube-proxy, EBS CSI, EFS CSI, load balancer controller, metrics and observability agents.

```powershell
aws eks list-addons --cluster-name $cluster --region $region --profile $awsProfile
aws eks describe-addon-versions --addon-name vpc-cni --kubernetes-version $eks.version --region $region --profile $awsProfile --query 'addons[].addonVersions[].addonVersion' --output table
```

The list covers EKS-managed add-ons. Compare it with section 12. Check platform compatibility, architecture, configuration and health. Auto Mode supplies several capabilities directly. Its EBS provisioner is `ebs.csi.eks.amazonaws.com`, while the standard EBS CSI driver uses `ebs.csi.aws.com`. Use AWS compatibility information and release notes; do not automatically install the newest version without review.

### Operational checks

- VPC CNI Pod IP allocation and ENI limits.
- CoreDNS availability and autoscaling.
- kube-proxy version compatibility.
- EBS CSI permissions, snapshots and topology.
- EFS CSI availability for shared file use cases.
- AWS Load Balancer Controller identity and subnet discovery.
- Metrics Server and observability pipeline.

## 10. Lab 8 — Provisioning with eksctl (design and optional staging execution)

**Cost and change warning:** creating an EKS cluster provisions billable AWS resources, potentially including EKS control plane, EC2, EBS, NAT and load balancers. Run only in an approved isolated AWS account with an owner, budget and teardown plan.

### Choose one provisioning owner

The AWS CLI exposes individual service operations. eksctl orchestrates resources through CloudFormation. Terraform tracks declared infrastructure in state. GitOps reconciles selected Kubernetes objects once the cluster is accessible. Record who owns each resource to prevent two tools from overwriting one another.

### Review the design before creating resources

Save `ch076-eksctl.yaml`. This example is for an existing IPv4 VPC in us-east-1 with two private subnets. Replace all placeholders, including the public administrator egress address. Match the AZ keys to the subnets and the Region to section 3. The example deliberately permits a restricted public management path alongside private access. If policy requires private-only access from creation, skip this design and use a supported private provisioning workflow with a connected runner.

```yaml
apiVersion: eksctl.io/v1alpha5
kind: ClusterConfig
metadata:
  name: ch076-eks-lab
  region: us-east-1
  version: "REPLACE_VERSION"
  tags:
    environment: staging
    owner: platform-team
accessConfig:
  authenticationMode: API
vpc:
  id: "REPLACE_VPC_ID"
  subnets:
    private:
      us-east-1a:
        id: "REPLACE_SUBNET_A"
      us-east-1b:
        id: "REPLACE_SUBNET_B"
  clusterEndpoints:
    publicAccess: true
    privateAccess: true
  publicAccessCIDRs:
    - "REPLACE_APPROVED_EGRESS_IPV4/32"
managedNodeGroups:
  - name: general
    instanceType: t3.large
    amiFamily: AmazonLinux2023
    desiredCapacity: 2
    minSize: 2
    maxSize: 3
    privateNetworking: true
    labels:
      workload: general
    tags:
      environment: staging
      owner: platform-team
```

The Region comes from the file. Check that the AZs support EKS in this account. Validate egress, cluster creator privileges, recovery admin access, required roles, logging and add-on ownership before running. The example relies on eksctl to create supporting resources and does not configure every production control. Two desired nodes do not guarantee one node in each AZ.

```powershell
eksctl version
$cfg = '.\ch076-eksctl.yaml'
$reviewHash = $null
$initialHash = (Get-FileHash -LiteralPath $cfg -Algorithm SHA256 -ErrorAction Stop).Hash
$design = Get-Content -LiteralPath $cfg -Raw -ErrorAction Stop
if ($design -match 'REPLACE_|0\.0\.0\.0/0|::/0') { throw 'Resolve placeholders and public exposure' }
if ($design -notmatch "(?m)^  region: $region\s*$" -or !$design.Contains($vpcId)) { throw 'Reconcile Region and VPC' }
Confirm-Ch076Account
if ($design -cnotmatch '(?m)^  name: ch076-eks-lab[ \t]*\r?$') { throw 'Check the cluster name in metadata' }
if ($env:AWS_ACCESS_KEY_ID -or $env:AWS_SECRET_ACCESS_KEY -or $env:AWS_SESSION_TOKEN) {
    throw 'Use a clean profile-based session for the eksctl dry run'
}
$savedProfile = $env:AWS_PROFILE
try {
    $env:AWS_PROFILE = $awsProfile
    eksctl create cluster --config-file $cfg --dry-run
    if ($LASTEXITCODE -ne 0) { throw 'Review eksctl configuration' }
    if ((Get-FileHash -LiteralPath $cfg -Algorithm SHA256 -ErrorAction Stop).Hash -cne $initialHash) { throw 'File changed during review' }
    $reviewHash = $initialHash
} finally {
    $env:AWS_PROFILE = $savedProfile
}
```

eksctl dry-run requires the AWS profile through the environment. The block restores the previous value. The text checks alone cannot validate the schema. Review the expanded configuration, including endpoint CIDRs, subnets, IAM, AMI and defaults. Dry-run output is not a cost estimate or a guarantee of successful creation.

### Optional billable execution

Run only with a reviewed configuration, authorized staging role, approved budget and teardown owner. Verify the role printed above and check that the cluster name is unused. Suppress the automatic kubeconfig write so section 12 can create an isolated file.

```powershell
Confirm-Ch076Account
if ((Read-Host 'Type the approved cluster name to create') -cne 'ch076-eks-lab') { throw 'Cancelled' }
if (!$reviewHash -or (Get-FileHash -LiteralPath $cfg -Algorithm SHA256).Hash -ne $reviewHash) { throw 'Repeat review after any file change' }
eksctl create cluster --profile $awsProfile --config-file $cfg '--write-kubeconfig=false'
if ($LASTEXITCODE -ne 0) { throw 'Inspect CloudFormation events and residual resources before retrying' }
```

Return to sections 6–9 and inspect `ch076-eks-lab`. If creation failed, inventory partial stacks and charges with the platform owner.

## 11. Lab 9 — Provisioning with Terraform and IaC governance

Use this as an alternative to section 10. Work only in a reviewed, initialized Terraform project. The AWS CLI profile variable does not automatically configure the Terraform provider or state backend. Confirm both identities, workspace and Region. Configure provider account restrictions and inspect any assumed roles.

### IaC design checklist

```text
Provider/account/region pinned:
Terraform/module versions pinned:
Remote state encrypted and locked:
VPC and subnet inputs validated:
Cluster Kubernetes version pinned:
Control-plane logging configured:
API endpoint restrictions:
Cluster and node IAM roles:
EKS access entries:
Node group scaling bounds:
Add-on versions:
KMS and secret management:
Tags and budget:
Plan review and approval:
Drift detection:
Destroy protection and teardown:
```

```powershell
terraform workspace show
terraform fmt -check
terraform validate
terraform plan '-out=ch076.plan'
terraform show ch076.plan
```

Run these commands only in a reviewed Terraform project with initialized providers and state. A plan is not evidence of successful provisioning. Never commit state files, secrets or sensitive plan output.

## 12. Lab 10 — Validate cluster creation and kubeconfig

After sections 6–9, create a new local kubeconfig under a private user directory. AWS CLI writes the current context inside the specified file. Pass both the file and context to every subsequent kubectl command. Keep the same authenticated session and check the actual principal before making changes.

```powershell
Confirm-Ch076Account
$approvedArn = Read-Host 'Expected staging cluster ARN from inventory'
if (!$approvedArn -or $approvedArn -cne $eks.arn -or $cluster -cne $eks.name) { throw 'Cluster mismatch' }
$kube = Join-Path $HOME ('ch076-' + [guid]::NewGuid().ToString('N') + '.yaml')
$ctx = 'ch076-staging'
aws eks update-kubeconfig --name $cluster --region $region --profile $awsProfile --kubeconfig $kube --alias $ctx
if ($LASTEXITCODE -ne 0) { throw 'Check EKS permissions' }
$kubeHash076 = (Get-FileHash -LiteralPath $kube -Algorithm SHA256 -ErrorAction Stop).Hash
function Confirm-Ch076Cluster {
    if (!$kubeHash076 -or (Get-FileHash -LiteralPath $kube -Algorithm SHA256 -ErrorAction Stop).Hash -cne $kubeHash076) {
        throw 'Staging kubeconfig changed'
    }
    Confirm-Ch076Account
    $fresh = aws eks describe-cluster --name $cluster --region $region --profile $awsProfile --query cluster --output json --no-cli-pager
    if ($LASTEXITCODE -ne 0 -or !$fresh) { throw 'Cannot verify cluster' }
    $active = $fresh | ConvertFrom-Json
    if (!$approvedArn -or $active.arn -cne $approvedArn -or $active.status -ne 'ACTIVE' -or
        !$eks.createdAt -or $active.createdAt -ne $eks.createdAt -or $active.endpoint -cne $eks.endpoint -or $active.resourcesVpcConfig.vpcId -cne $vpcId) { throw 'Cluster changed' }
    $url = kubectl --kubeconfig $kube --context $ctx config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
    if ($LASTEXITCODE -ne 0 -or !$url -or $url -cne $eks.endpoint) { throw 'Unexpected API endpoint' }
}
Confirm-Ch076Cluster
kubectl --kubeconfig $kube --context $ctx cluster-info
kubectl --kubeconfig $kube --context $ctx get nodes -L topology.kubernetes.io/zone -o wide
kubectl --kubeconfig $kube --context $ctx -n kube-system get 'pods,daemonsets,deployments'
kubectl --kubeconfig $kube --context $ctx get csidrivers
kubectl --kubeconfig $kube --context $ctx get storageclasses
kubectl --kubeconfig $kube --context $ctx api-resources | Select-String -Pattern 'nodepool|nodeclaim'
kubectl --kubeconfig $kube --context $ctx auth can-i get pods -n kube-system
```

Expect access only within the approved role scope. A denied operation under a restricted identity may be the intended result. Record missing evidence and ask the authorized administrator to perform the inventory. During a connectivity failure, distinguish AWS service access, private DNS, TCP routing and TLS from authentication and authorization.

### Acceptance checks

- EKS status ACTIVE.
- Expected Kubernetes version and cluster endpoint policy.
- Node group capacity and nodes Ready.
- CoreDNS, CNI and kube-proxy healthy.
- CSI driver and StorageClass available where required.
- Access entries/RBAC match approved role design.
- Control-plane logs, audit and alerts configured.
- Cluster tagging, budgets and inventory recorded.

Keep the dedicated kubeconfig private and unchanged throughout this session. The checks compare the EKS creation timestamp and local file digest with the session baseline. They cannot authenticate the first download or detect a credential change outside the file. Reconfirm the approved Kubernetes identity with `kubectl auth whoami` using this file and context before writes.

## 13. Lab 11 — Test scheduling, DNS and internal HTTP

Use an approved staging cluster with Linux EC2 nodes. Save the two files below. Replace both mutable BusyBox tags with the same approved, reachable image digest containing `httpd` and `wget`. The server writes a synthetic response to its disposable container filesystem and listens on an unprivileged port. It creates no load balancer or persistent disk.

### Server and internal Service

Save `ch076-smoke.yaml`.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch076
spec:
  replicas: 2
  selector:
    matchLabels:
      app: ch076-web
  template:
    metadata:
      labels:
        app: ch076-web
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: web
          image: busybox:1.36
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
          command: ["/bin/sh", "-ec"]
          args:
            - |
              mkdir /tmp/site
              echo ch076-ok > /tmp/site/index.html
              exec httpd -f -p 8080 -h /tmp/site
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /
              port: 8080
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
  namespace: ch076
spec:
  type: ClusterIP
  selector:
    app: ch076-web
  ports:
    - port: 80
      targetPort: 8080
```

Confirm the recorded role and endpoint, then create a fresh namespace. Stop on an existing namespace, an unexpected identity or any failed command. Review partially created objects before cleanup.

```powershell
Confirm-Ch076Account
Confirm-Ch076Cluster
$nsUid = kubectl --kubeconfig $kube --context $ctx create namespace ch076 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$nsUid) { throw 'Fresh namespace required' }
function Confirm-Ch076Namespace {
    Confirm-Ch076Cluster
    $found = kubectl --kubeconfig $kube --context $ctx get namespace ch076 -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$nsUid -or $found -ne $nsUid) { throw 'Namespace mismatch' }
}
Confirm-Ch076Namespace
kubectl --kubeconfig $kube --context $ctx -n ch076 create -f .\ch076-smoke.yaml
if ($LASTEXITCODE -ne 0) { throw 'Inspect admission or partial setup' }
kubectl --kubeconfig $kube --context $ctx -n ch076 rollout status deployment/web '--timeout=180s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect placement and readiness' }
kubectl --kubeconfig $kube --context $ctx -n ch076 get pods -o wide
kubectl --kubeconfig $kube --context $ctx -n ch076 get endpointslices -l 'kubernetes.io/service-name=web'
```

Check for two Ready backends and record actual node and zone placement. A replica count alone does not enforce distribution.

### One-shot client

Save `ch076-check.yaml`. The client resolves the Service name inside the namespace and compares the body. It stops after success, a command failure or the Pod deadline.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: check
  namespace: ch076
  labels:
    app: ch076-check
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 90
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: busybox:1.36
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop: ["ALL"]
      command: ["/bin/sh", "-ec"]
      args:
        - |
          reply=$(wget -T 5 -qO- http://web/)
          test "$reply" = ch076-ok
          echo ch076-ok
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
```

```powershell
Confirm-Ch076Namespace
$checkUid = kubectl --kubeconfig $kube --context $ctx -n ch076 create -f .\ch076-check.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$checkUid) { throw 'Client creation failed' }
kubectl --kubeconfig $kube --context $ctx -n ch076 wait '--for=jsonpath={.status.phase}=Succeeded' pod/check '--timeout=120s'
if ($LASTEXITCODE -ne 0) {
    kubectl --kubeconfig $kube --context $ctx -n ch076 describe pod check
    throw 'Inspect DNS, endpoints, network policy and client logs'
}
function Confirm-Ch076Client {
    Confirm-Ch076Namespace
    $raw = kubectl --kubeconfig $kube --context $ctx -n ch076 get pod check -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot verify client' }
    $client = $raw | ConvertFrom-Json -ErrorAction Stop
    $state = @($client.status.containerStatuses | Where-Object name -eq client)
    if (!$checkUid -or $client.metadata.uid -cne $checkUid -or $client.metadata.deletionTimestamp -or
        $client.status.phase -ne 'Succeeded' -or $state.Count -ne 1 -or $state[0].restartCount -ne 0 -or
        $state[0].state.terminated.exitCode -ne 0) { throw 'Client evidence changed' }
}
Confirm-Ch076Client
$reply = kubectl --kubeconfig $kube --context $ctx -n ch076 logs check -c client
if ($LASTEXITCODE -ne 0 -or @($reply).Count -ne 1 -or [string]$reply -cne 'ch076-ok') { throw 'Unexpected HTTP result' }
Confirm-Ch076Client
```

A pass proves one working in-cluster name and HTTP path. It does not establish traffic distribution, cross-AZ resilience, external ingress or storage durability. For a separate authorized storage check, use a disposable claim, verify the driver and zone, write a unique marker and verify it after remounting on a replacement Pod. Check reclaim policy and charges first. Record storage as untested until that succeeds.

## 14. Lab 12 — Production readiness and failure tabletop

**Scenario:** a newly provisioned EKS cluster has healthy nodes but Pods remain Pending, DNS lookups time out, and the private API endpoint is unreachable from the SRE workstation.

### Investigation steps

1. Verify AWS account, cluster status and endpoint configuration.
2. Confirm VPC routes, DNS and security groups.
3. Inspect node Ready conditions and VPC CNI health.
4. Check Pod IP/subnet capacity and max Pods per node.
5. Review scheduler Events, taints, affinity and requests.
6. Inspect CoreDNS and kube-proxy.
7. Validate EKS access entries and Kubernetes RBAC.
8. Check private endpoint connectivity through approved network path.
9. Review IAM permissions for add-ons and Pod identities.
10. Record corrective actions, rollback and change approval.

### Worked response

From an approved connected runner, check the private Kubernetes endpoint first. A workstation timeout with successful access from the runner points toward workstation DNS, routing or firewall policy. Next distinguish unbound Pods with FailedScheduling from bound Pods with FailedCreatePodSandBox. The former call for scheduler evidence and the latter for CNI and IP allocation checks. For a running client compare Service-name access with access to its ClusterIP. If only the name fails, inspect resolver settings, DNS policy and CoreDNS endpoints. If both fail, check Service selectors, EndpointSlices and network policy before assigning a cause.

## 15. Operational observability and cost controls

### Metrics and alerts

- API server availability and control-plane logging.
- Node Ready state and allocatable/requested resources.
- VPC CNI IP allocation failures and subnet capacity.
- CoreDNS latency/errors and DNS availability.
- Pending Pods and FailedScheduling Events.
- Managed node group health and update failures.
- EBS/EFS latency, throughput and attachment errors.
- Load balancer health and ingress error rates.
- CloudTrail access changes and unexpected IAM grants.
- AWS Cost Explorer/Budgets anomalies.

### Cost inventory

```text
EKS cluster hourly charge:
EC2 node instance-hours:
EBS/EFS storage and snapshots:
NAT gateways and data processing:
Load balancers and traffic:
CloudWatch logs and metrics:
Cross-AZ and cross-region data transfer:
Backup/object storage:
Expected monthly budget:
Cost owner:
```

For a six-hour lab with two nodes, budget six cluster-hours and twelve node-hours. A third node for two hours adds two node-hours. Apply current regional prices and include disks, network processing, private endpoints and logs. Check Kubernetes support tier because extended support can raise cluster cost. A budget alert does not stop resources.

## 16. EKS production provisioning runbook

### Before change

1. Approve architecture, Kubernetes version, VPC/subnets and endpoint access.
2. Validate IAM cluster/node roles and access-entry strategy.
3. Review node capacity, Pod IP budget and failure-zone headroom.
4. Pin add-on versions and IaC dependencies.
5. Establish budgets, tags, monitoring and recovery ownership.
6. Capture Terraform/eksctl plan and rollback procedure.

### Provision

1. Confirm AWS account, region and credentials.
2. Apply approved IaC/eksctl changes.
3. Verify cluster status and control-plane endpoint.
4. Provision managed nodes or approved Karpenter baseline.
5. Configure access entries and add-ons.
6. Enable audit/logging and cluster monitoring.
7. Execute staging smoke and dependency tests.

### Handover

1. Record cluster configuration and runbooks.
2. Assign on-call ownership and escalation.
3. Schedule version/add-on lifecycle review.
4. Verify backups, GitOps, disaster recovery and cost reporting.
5. Obtain application/platform/security acceptance.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Cluster creation fails | IAM, quota, VPC/subnet config | EKS/CloudFormation events |
| kubectl timeout | API endpoint network path | Public/private endpoint, DNS, SG |
| kubectl Unauthorized | AWS auth/token/role | STS, kubeconfig, access entries |
| kubectl Forbidden | Kubernetes authorization | RBAC/access policy |
| Nodes NotReady | Bootstrap, CNI, IAM, network | Node conditions, kubelet/CNI |
| Pods Pending | Placement or startup | PodScheduled, node assignment, scheduler and kubelet events |
| Pods cannot resolve DNS | CoreDNS/CNI/network | CoreDNS logs and Service |
| PVC Pending | CSI role, StorageClass, topology | PVC Events, EBS CSI logs |
| LoadBalancer Pending | Controller/IAM/subnet tags | Controller logs and Events |
| Cost exceeds budget | NAT, EC2, EBS, LB, logs | Cost Explorer, tags and usage |

## 18. Cleanup and safeguards

Use the original session. Inspect ownership and stop on any mismatch. Clean up only the objects created by the drill. Leave namespace removal to the staging owner after reviewing any residual resources.

```powershell
Confirm-Ch076Namespace
kubectl --kubeconfig $kube --context $ctx -n ch076 get 'pods,services,deployments,pvc' -o wide
```

After the ownership check, remove the named objects and verify their absence.

```powershell
Confirm-Ch076Namespace
kubectl --kubeconfig $kube --context $ctx -n ch076 delete pod/check service/web deployment/web --ignore-not-found '--cascade=foreground' '--timeout=120s'
if ($LASTEXITCODE -ne 0) { throw 'Review remaining smoke-test resources' }
kubectl --kubeconfig $kube --context $ctx -n ch076 get 'pods,services,deployments'
```

Retire the dedicated local kubeconfig under the workstation policy when finished. These commands leave the billable cluster and node group running. Track the teardown owner, deadline and final billing review.

**Do not delete an EKS cluster, VPC, node group, KMS key or shared IAM role as routine tutorial cleanup.** A lab-owned cluster can be decommissioned only under a separate reviewed plan that checks PVC reclaim policies, snapshots, load balancers, Terraform state, CloudFormation stacks and residual AWS charges.

## 19. Chapter acceptance checklist

- [ ] AWS account/region and short-lived identity verified.
- [ ] EKS architecture and responsibility boundaries documented.
- [ ] VPC, subnets, routing and Pod IP capacity modeled.
- [ ] API endpoint exposure and access paths reviewed.
- [ ] IAM roles, access entries and RBAC designed.
- [ ] Managed node groups/Fargate/Karpenter selection justified.
- [ ] VPC CNI, CoreDNS, kube-proxy and CSI add-ons planned.
- [ ] eksctl configuration reviewed or marked not run.
- [ ] Terraform/IaC governance and drift strategy documented.
- [ ] Cluster/kubeconfig validation performed or marked not run.
- [ ] Staging smoke test performed or marked not run.
- [ ] Operational alerts, budgets and ownership assigned.
- [ ] Failure tabletop and troubleshooting completed.
- [ ] Independent technical review and runtime validation completed before marking Lab Validated.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 20. References

- [Amazon EKS User Guide](https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html)
- [EKS architecture](https://docs.aws.amazon.com/eks/latest/userguide/eks-architecture.html)
- [EKS network requirements](https://docs.aws.amazon.com/eks/latest/userguide/network-reqs.html)
- [Private cluster dependencies](https://docs.aws.amazon.com/eks/latest/userguide/private-clusters.html)
- [IPv4 prefix delegation](https://docs.aws.amazon.com/eks/latest/best-practices/prefix-mode-linux.html)
- [IAM authentication modes](https://docs.aws.amazon.com/eks/latest/userguide/grant-k8s-access.html)
- [Pod Identity limitations](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [Fargate constraints](https://docs.aws.amazon.com/eks/latest/userguide/fargate.html)
- [EBS CSI and Auto Mode](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html)
- [AWS CLI kubeconfig behavior](https://docs.aws.amazon.com/cli/latest/reference/eks/update-kubeconfig.html)
- [eksctl VPC configuration](https://docs.aws.amazon.com/eks/latest/eksctl/vpc-configuration.html)
- [eksctl endpoint access](https://docs.aws.amazon.com/eks/latest/eksctl/vpc-cluster-access.html)
- [eksctl access entries](https://docs.aws.amazon.com/eks/latest/eksctl/access-entries.html)
- [EKS Cluster Endpoint Access](https://docs.aws.amazon.com/eks/latest/userguide/cluster-endpoint.html)
- [EKS Access Entries](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html)
- [EKS Managed Node Groups](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-groups.html)
- [EKS VPC CNI](https://docs.aws.amazon.com/eks/latest/userguide/managing-vpc-cni.html)
- [EKS Add-ons](https://docs.aws.amazon.com/eks/latest/userguide/eks-add-ons.html)
- [eksctl dry-run and profile selection](https://docs.aws.amazon.com/eks/latest/eksctl/dry-run.html)
- [eksctl Documentation](https://docs.aws.amazon.com/eks/latest/eksctl/what-is-eksctl.html)
- [Karpenter Documentation](https://karpenter.sh/docs/)
- [Terraform AWS Provider](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)

---

[← Previous · 075](075-disaster-recovery-simulation-project.md) · [Chapter index](../README.md) · [Next · Chapter 077 — EKS Node Groups and Karpenter →](077-eks-node-groups-and-karpenter.md)
