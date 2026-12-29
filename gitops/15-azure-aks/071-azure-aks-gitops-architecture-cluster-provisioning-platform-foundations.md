# Chapter 071 — Azure AKS GitOps Architecture, Cluster Provisioning and Platform Foundations

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 15:** Azure Kubernetes Service (AKS)  
**Chapter:** 071 / 100  
**Audience:** Platform Engineers, SREs, Cloud Engineers, DevSecOps, Kubernetes Administrators

> **Safety:** Run labs in a dedicated, budget-controlled Azure subscription and nonproduction resource group. AKS, NAT Gateway, Azure Firewall, Private DNS, Log Analytics and node VMs may incur charges. Do not run Terraform destroy against shared or production resources. Confirm the active Azure subscription and kubectl context before any write.

## 1. Learning objectives

By the end of this chapter, you will be able to:

1. Explain AKS control-plane, node-pool and networking responsibilities.
2. Design a resilient multi-AZ AKS landing zone with private API access.
3. Provision AKS using reviewed Terraform and managed identities.
4. Compare Azure CNI Overlay, Azure CNI Pod Subnet and kubenet migration considerations.
5. Configure Microsoft Entra integration, Azure RBAC and Kubernetes RBAC.
6. Configure AKS workload identity and Azure Container Registry access.
7. Bootstrap GitLab CI/CD and Argo CD without granting CI broad cluster credentials.
8. Establish system/user node-pool separation, add-ons and observability.
9. Troubleshoot cluster creation, authentication, networking and image pulls.
10. Validate enterprise operational readiness and a safe teardown plan.

## 2. AKS production reference architecture

| Path | Responsibility |
| --- | --- |
| Provisioning | Federated Terraform identity → resource group, VNet, roles, AKS and pools |
| Administration | Operator → private DNS and routing → AKS API → Entra authentication and scoped authorization |
| Image pull | Node kubelet identity → ACR repository |
| Application access | Labeled Pod → federated ServiceAccount token → Entra → permitted Azure resource |
| Delivery | GitLab test, scan and sign → approved GitOps revision → Argo CD → AKS |
| Diagnostics | Azure management events, Kubernetes audit logs and workload telemetry → separate evidence streams |

**Ownership boundary:** Terraform owns Azure infrastructure and foundational AKS configuration. Argo CD owns explicitly delegated Kubernetes applications and controllers. AKS owns the managed control plane. Never assign Terraform and Argo CD conflicting ownership of the same Kubernetes resource.

## 3. AKS versus EKS operational differences

| Domain | AKS | EKS |
| --- | --- | --- |
| Cloud identity | Microsoft Entra / Azure managed identity | AWS IAM |
| Workload identity | Microsoft Entra Workload ID federation | IRSA / EKS Pod Identity |
| Networking | Azure CNI Overlay or Pod Subnet | Amazon VPC CNI |
| Image registry | Azure Container Registry | Amazon ECR |
| Node scaling | Cluster Autoscaler; node auto-provisioning where supported | Managed node groups / Karpenter |
| Logging | Azure Monitor / Log Analytics | CloudWatch / CloudTrail |
| Control-plane access | Private/public API endpoint modes | Private/public endpoint modes |
| Storage | Azure Disk CSI / Azure Files CSI | EBS CSI / EFS CSI |

Feature support, defaults and supported Kubernetes versions change. Check the selected AKS region, API version and cluster mode before deploying.

## 4. Enterprise design requirements

- Separate production and nonproduction subscriptions or resource groups as required by policy.
- Define Azure region, supported AZs and recovery region.
- Choose private API access and authorized operational connectivity.
- Use a dedicated system node pool with sufficient resilient capacity.
- Use user node pools for applications with scoped labels, taints and autoscaling.
- Size node subnets for nodes, surge and other subnet consumers. Reserve separate Service and overlay ranges.
- Design private DNS, outbound egress and Azure service endpoints.
- Restrict control-plane and node access using Microsoft Entra and least privilege.
- Use OIDC issuer and workload identity federation for cloud access.
- Integrate ACR with narrowly scoped image-pull permissions.
- Enforce protected GitOps changes, admission policies and observability.
- Set SLO, RPO/RTO, cost allocation and incident ownership before go-live.

## 5. Prerequisites

- Azure subscription with permission to create AKS, VNets, managed identities and role assignments.
- Azure CLI, Terraform, kubectl, Helm and kubelogin installed.
- GitLab project with protected default branch and approved CI identity.
- Argo CD bootstrap plan and protected GitOps repository.
- Approved IP address ranges, Azure region, Kubernetes version and VM SKUs.
- Azure Policy, Log Analytics and cost budget design.

Each jq check below requires exactly one JSON response. Stop on an empty or combined response. The CA check trusts only the embedded certificate data. Protect the generated file and verify the exec plugin, arguments and environment before use.

Use a private Bash session with jq, tracing disabled and an isolated Azure CLI configuration. Populate the four APPROVED variables from the change record before login. This example uses a human Azure public cloud user and the exact account name reported by Azure CLI. Keep the session for later checks. CI uses a separate federated principal.

~~~bash
set -eu -o pipefail
umask 077
sub=${APPROVED_SUBSCRIPTION_ID:?required}
tenant=${APPROVED_TENANT_ID:?required}
operator=${APPROVED_OPERATOR_UPN:?required}
region=${APPROVED_REGION:?required}
rg=rg-aks-staging
cluster=aks-staging
az login --tenant "$tenant" --output none
az account set --subscription "$sub"
account71() {
  az account show --output json |
    jq -se --arg sub "$sub" --arg tenant "$tenant" --arg who "$operator" 'if length != 1 then error("expected one JSON document") else .[0] end |
      .id == $sub and .tenantId == $tenant and .state == "Enabled" and
      .environmentName == "AzureCloud" and .user.type == "user" and
      .user.name == $who' >/dev/null
}
account71 || exit 1
[[ "$(az provider show --subscription "$sub" --namespace Microsoft.ContainerService \
  --query registrationState -o tsv)" == Registered ]] || exit 1
terraform version
kubectl version --client
helm version
kubelogin --version
~~~

**Stop:** if the subscription, tenant, environment or resource ownership differs from the approved change.

## 6. Azure landing-zone decisions

Create dedicated resource groups for environment-level infrastructure and avoid mixing test and production AKS clusters. Apply required tags such as Environment, Owner, CostCenter and DataClassification.

Use Azure Policy and resource locks deliberately; a lock can also block legitimate Terraform changes or cleanup. Use centrally approved key management, audit retention and budget alarms.

## 7. AKS networking selection

**Azure CNI Overlay:** Pods use an overlay address space distinct from VNet node IPs. It can reduce pressure on VNet subnet IP allocations, but requires correct service and egress planning.

**Azure CNI Pod Subnet:** Pod addresses come from delegated or configured Azure networking subnets under the supported model; plan capacity, routes and policies carefully.

**Kubenet migration:** Microsoft schedules AKS kubenet retirement for 31 March 2028. Inventory existing clusters, route-table dependencies and address ranges. Check eligibility for the documented Overlay migration, test disruption and have a replacement-cluster path if needed.

Avoid assuming that changing networking modes is a simple in-place toggle. Migration may require cluster replacement or documented supported steps.

## 8. VNet, subnet and DNS layout

~~~text
vnet-aks-staging (10.40.0.0/16)
  aks-nodes       10.40.0.0/20
  ingress         10.40.16.0/24
  private-endpoints 10.40.17.0/24

Overlay Pod CIDR: 10.244.0.0/16
Service CIDR:     10.96.0.0/16
DNS service IP:   10.96.0.10
~~~

Overlay allocates one /24 per node. This /16 supplies 256 such blocks, independent of the configured Pod limit. Three system nodes plus six application nodes and an illustrative one surge node per pool require 11 blocks. The /20 node subnet has 4,091 addresses after Azure reservations, before other consumers. Count private endpoint and load balancer addresses where allocated. Service IPs come from the Service CIDR. The DNS IP must be inside it and distinct from the first service address. The two /24 infrastructure subnets below the node subnet in the diagram are reserved only.

These ranges are illustrative. Validate they do not overlap on-premises networks, peered VNets, VPN/ExpressRoute routes or connected clusters. Actual AKS configuration must follow supported Azure CNI Overlay and private cluster requirements.

## 9. Private cluster connectivity

Private AKS requires a supported network path and DNS resolution for the private API endpoint. Choose an approved management network, VPN, ExpressRoute, private runner or jump-host architecture.

Never work around a private DNS issue by making the production API broadly public. Review private DNS zone ownership and VNet links. A public DNS name for a private endpoint does not by itself expose a public API. The example disables that name and relies on AKS-managed private DNS.

## 10. Terraform project structure

~~~text
aks-foundations/
  terraform/
    versions.tf
    providers.tf
    variables.tf
    network.tf
    identity.tf
    aks.tf
    outputs.tf
    environments/
      staging.tfvars
      staging.backend.hcl
  gitops/
    bootstrap/
    clusters/aks-staging/
      platform/
      applications/
  ci/
    validate-aks-security.sh
    validate-network-ranges.sh
    create-approved-plan.sh
  runbooks/
    cluster-access.md
    node-pool-recovery.md
    network-dns.md
    gitops-bootstrap.md
~~~

Use remote Terraform state with encryption, access control and locking. Never commit state files, plan files containing secrets or client credentials.

## 11. Terraform provider and variables

~~~hcl
terraform {
  required_version = ">= 1.7.0, < 2.0.0"
  backend "azurerm" {}

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "= 4.40.0"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
  tenant_id       = var.tenant_id
}

variable "subscription_id" { type = string }
variable "location" { type = string }
variable "resource_group_name" { type = string }
variable "cluster_name" { type = string }
variable "tenant_id" { type = string }
variable "kubernetes_version" { type = string }
~~~

Use this provider version as a reproducible example. Verify it against your approved matrix, generate and review the provider lock file in a trusted environment and commit it. Supply the tenant and subscription IDs, region, resource group and cluster from section 5 plus an exact supported Kubernetes patch in environments/staging.tfvars. Configure a separate, pre-created remote state container and environment key through a nonsecret backend file. Authenticate the backend separately with Entra credentials. Version examples are not a substitute for testing against the selected AKS region and Azure API.

## 12. Terraform resource group and network

~~~hcl
resource "azurerm_resource_group" "aks" {
  name     = var.resource_group_name
  location = var.location
  tags = {
    Environment = "staging"
    ManagedBy   = "terraform"
  }
}

resource "azurerm_virtual_network" "aks" {
  name                = "vnet-aks-staging"
  address_space       = ["10.40.0.0/16"]
  location            = azurerm_resource_group.aks.location
  resource_group_name = azurerm_resource_group.aks.name
}

resource "azurerm_subnet" "nodes" {
  name                 = "snet-aks-nodes"
  resource_group_name  = azurerm_resource_group.aks.name
  virtual_network_name = azurerm_virtual_network.aks.name
  address_prefixes     = ["10.40.0.0/20"]
}
~~~

Network security groups, route tables, NAT and private DNS resources must be added according to the organization's approved network design; this fragment alone is not a hardened landing zone.

## 13. AKS managed identity and role assignments

Use system-assigned or user-assigned managed identity as appropriate. AKS cluster identity and kubelet identity have different permissions and lifecycles.

For a bring-your-own subnet, grant the minimum required subnet permissions to the cluster identity. For ACR pulls, grant the kubelet identity appropriate registry pull permissions under the chosen ACR authorization mode.

Create the control-plane identity before AKS so that its network permissions can be assigned first. This example scopes Network Contributor to the node subnet. Confirm the required actions for your routing, DNS and load balancer design. The provisioning identity needs role-assignment permissions at the target scope and permission to attach the identity. Allow for propagation. Terraform ordering alone cannot ensure effective access.

~~~hcl
resource "azurerm_user_assigned_identity" "control" {
  name                = "id-aks-staging-control"
  location            = azurerm_resource_group.aks.location
  resource_group_name = azurerm_resource_group.aks.name
}

resource "azurerm_role_assignment" "subnet" {
  scope                = azurerm_subnet.nodes.id
  role_definition_name = "Network Contributor"
  principal_id         = azurerm_user_assigned_identity.control.principal_id
  principal_type       = "ServicePrincipal"
}
~~~

Avoid granting Contributor across an entire subscription.

## 14. Terraform AKS cluster example

~~~hcl
resource "azurerm_kubernetes_cluster" "aks" {
  name                = var.cluster_name
  location            = azurerm_resource_group.aks.location
  resource_group_name = azurerm_resource_group.aks.name
  dns_prefix          = "aks-staging"

  depends_on                          = [azurerm_role_assignment.subnet]
  kubernetes_version                  = var.kubernetes_version
  role_based_access_control_enabled   = true
  local_account_disabled              = true
  private_cluster_enabled             = true
  private_cluster_public_fqdn_enabled = false
  private_dns_zone_id                 = "System"
  oidc_issuer_enabled                 = true
  workload_identity_enabled           = true

  default_node_pool {
    name                         = "system"
    vm_size                      = "Standard_D4s_v5"
    node_count                   = 3
    vnet_subnet_id               = azurerm_subnet.nodes.id
    zones                        = ["1", "2", "3"]
    only_critical_addons_enabled = true
  }

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.control.id]
  }

  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    outbound_type       = "loadBalancer"
    load_balancer_sku   = "standard"
    pod_cidr            = "10.244.0.0/16"
    service_cidr        = "10.96.0.0/16"
    dns_service_ip      = "10.96.0.10"
  }

  azure_active_directory_role_based_access_control {
    azure_rbac_enabled = true
    tenant_id          = var.tenant_id
  }

  tags = {
    Environment = "staging"
    ManagedBy   = "terraform"
  }
}
~~~

**Important:** this is a teaching fragment, not a complete deployable enterprise module. Private DNS configuration, subnet role assignments, cluster Kubernetes version, managed add-ons, diagnostics, outbound connectivity, maintenance windows, node OS hardening and provider-specific schema must be reviewed before apply. AZ availability and VM SKU support vary by region. Ensure Terraform arguments are supported by the pinned provider release.

## 15. User node pool example

~~~hcl
resource "azurerm_kubernetes_cluster_node_pool" "apps" {
  name                  = "apps"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.aks.id
  vm_size               = "Standard_D4s_v5"
  mode                  = "User"
  auto_scaling_enabled  = true
  node_count            = 2
  min_count             = 2
  max_count             = 6
  vnet_subnet_id        = azurerm_subnet.nodes.id
  zones                 = ["1", "2", "3"]

  lifecycle {
    ignore_changes = [node_count]
  }

  node_labels = {
    "workload-tier" = "applications"
  }
}
~~~

The autoscaler owns the live count after creation. Keep min_count and max_count under review. Two nodes cannot occupy all three zones. Check actual placement and plan for zone loss. The loadBalancer outbound option can create a public egress IP even with a private API. If that violates policy, redesign egress before applying. Confirm Linux Overlay and Cilium support and verify enforcement with both allowed and denied traffic. Do not use Spot for all system components. Plan max surge, PodDisruptionBudgets and safe node image updates.

## 16. Terraform review and deployment

Use a dedicated provisioning session. Verify provider, backend and tfvars independently against the change record. The operator checks do not constrain Terraform credentials. Set PRIVATE_PLAN_ROOT to an approved encrypted directory outside Git. Review sensitive output privately with recording disabled.

Run from a fresh trusted repository root with a clean Terraform environment. Set PRIVATE_PLAN_ROOT to an existing absolute, encrypted, operator-only directory outside all checkouts. Disable terminal capture before starting. Verify the backend, identity and workspace separately. Treat plan output as sensitive and expire saved plans under the approved retention policy.

~~~bash
set -eu -o pipefail
umask 077
set +x
# Supply the physical directory path with no symlinks or trailing slash.
[[ ${PRIVATE_PLAN_ROOT:?required} == /* ]] || exit 1
root=$(cd -- "$PRIVATE_PLAN_ROOT" && pwd -P)
[[ "$root" == "$PRIVATE_PLAN_ROOT" && "$root" != / ]] || exit 1
repo=$(git rev-parse --show-toplevel)
repo=$(cd -- "$repo" && pwd -P)
[[ "$root" != "$repo" && "$root" != "$repo/"* ]] || exit 1
if git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then exit 1; fi
plans=$(mktemp -d "$root/aks.XXXXXXXX")
plans=$(cd "$plans" && pwd -P)
terraform -chdir=terraform fmt -check
terraform -chdir=terraform init -lockfile=readonly -backend-config=environments/staging.backend.hcl
terraform -chdir=terraform validate
terraform -chdir=terraform plan -var-file=environments/staging.tfvars -out="$plans/staging.tfplan"
terraform -chdir=terraform show "$plans/staging.tfplan"
~~~

Bind approval to the reviewed plan, source commit and state key. Reject stale plans. Dispose of private artifacts according to retention policy.

Apply the approved plan through a protected pipeline. Ensure the executing principal has only the permissions necessary for the infrastructure being created.

## 17. AKS authentication with kubelogin

Arrange management-plane access to read the AKS resource and obtain user credentials (Azure Kubernetes Service Cluster User Role) separately from Kubernetes API permissions. For the observer use Azure Kubernetes Service RBAC Reader scoped to the cluster resource ID plus /namespaces/demo-staging. Review inherited grants and group memberships. Use an independently authorized platform operator for node and webhook inventory. Keep an audited emergency Entra access path tested before disabling local accounts.

Return to the section 5 operator shell. Use only a fresh Azure-generated file, never admin credentials. The example checks the private host against Azure Resource Manager and requires embedded CA data with TLS verification enabled. Supply APPROVED_CA_SHA256 as the lowercase SHA-256 of the decoded CA file from a separately trusted cluster inventory. Use GNU base64 and sha256sum. On CA rotation, reconcile the authorized change and renew that inventory before continuing. This check assumes a trusted kubelogin binary and private config directory.

~~~bash
set -eu -o pipefail
umask 077
rid="/subscriptions/$sub/resourceGroups/$rg/providers/Microsoft.ContainerService/managedClusters/$cluster"
private71() {
  account71 || return 1
  az aks show --subscription "$sub" -g "$rg" -n "$cluster" -o json |
    jq -ser --arg id "$rid" --arg region "$region" 'if length != 1 then error("expected one JSON document") else .[0] end |
      select((.id | ascii_downcase) == ($id | ascii_downcase) and
        .location == $region and .provisioningState == "Succeeded" and
        .apiServerAccessProfile.enablePrivateCluster == true and
        .disableLocalAccounts == true and .aadProfile.managed == true and
        (.aadProfile.enableAzureRbac // .aadProfile.enableAzureRBAC) == true) |
      .privateFqdn | select(type == "string" and length > 0) | ascii_downcase'
}
host71=$(private71)
pin71=${APPROVED_CA_SHA256:?required}
[[ $pin71 =~ ^[0-9a-f]{64}$ ]]
work71=$(mktemp -d)
cfg71="$work71/config"
az aks get-credentials --subscription "$sub" -g "$rg" -n "$cluster" \
  --file "$cfg71" --context "$cluster" --format exec
KUBECONFIG="$cfg71" kubelogin convert-kubeconfig -l azurecli
k71() {
  local live ca
  live=$(private71) || return 1
  [[ -n "$live" && "$live" == "$host71" && -s "$cfg71" ]] || return 1
  ca=$(kubectl --kubeconfig "$cfg71" config view --minify --raw -o json |
    jq -ser --arg name "$cluster" --arg url "https://$live" 'if length != 1 then error("expected one JSON document") else .[0] end |
      select(."current-context" == $name and (.clusters | length) == 1 and
      (.contexts | length) == 1 and .contexts[0].name == $name and
      (.users | length) == 1 and .users[0].user.exec.command == "kubelogin" and
      .contexts[0].context.user == .users[0].name and
      .contexts[0].context.cluster == .clusters[0].name and
      (.clusters[0].cluster |
        ((.server | ascii_downcase) == $url or (.server | ascii_downcase) == ($url + ":443")) and
        .["insecure-skip-tls-verify"] != true and
        .["certificate-authority"] == null and .["tls-server-name"] == null and .["proxy-url"] == null and
        (.["certificate-authority-data"] | type == "string" and length > 0))) |
      .clusters[0].cluster["certificate-authority-data"]' |
    base64 --decode | sha256sum) || return 1
  [[ ${ca%% *} == "$pin71" ]] || return 1
  kubectl --kubeconfig "$cfg71" --context "$cluster" "$@"
}
k71 get nodes -L agentpool,topology.kubernetes.io/zone
~~~

For the observer repeat the setup in a separate approved user session and omit the last node query. Run k71 auth can-i list pods -n demo-staging expecting yes, then k71 auth can-i get secrets -n demo-staging expecting no. The latter normally returns status 1. Capture the reply inside an if statement under errexit. Treat transport and authentication errors as inconclusive. Delete the temporary kubeconfig and its private directory after the session. Never print the raw view or enable shell tracing.

For a private cluster, these commands must run from an authorized network. Microsoft Entra authentication and Kubernetes authorization are distinct; successfully obtaining a token does not guarantee cluster permissions.

## 18. AKS workload identity federation

Enable the AKS OIDC issuer and workload identity. Create a user-assigned managed identity and federated credential matching the exact Kubernetes ServiceAccount namespace and name.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-azure-reader
  namespace: demo-staging
  annotations:
    azure.workload.identity/client-id: REPLACE_WITH_MANAGED_IDENTITY_CLIENT_ID
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-azure-reader
  namespace: demo-staging
spec:
  replicas: 1
  selector:
    matchLabels:
      app: demo-azure-reader
  template:
    metadata:
      labels:
        app: demo-azure-reader
        azure.workload.identity/use: "true"
    spec:
      serviceAccountName: demo-azure-reader
      nodeSelector:
        workload-tier: applications
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: app
          image: registry.example.internal/demo/azure-reader@sha256:REPLACE_WITH_REAL_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              memory: 256Mi
~~~

Use the exact cluster OIDC issuer URL including its trailing slash, subject system:serviceaccount:demo-staging:demo-azure-reader and audience api://AzureADTokenExchange. Put the workload identity client ID in the annotation. Assign the required data role to its principal ID on the test resource. Use a non-root image with a supported Azure Identity SDK and a known synthetic read operation. Confirm the intended identity and repeat with an unrelated ServiceAccount. Allow for propagation and cached tokens. Both client ID and image digest are placeholders. The Pod label is important for supported Azure Workload Identity webhook injection behavior. Configure exact federated credential subject and narrow Azure resource permissions before testing.

## 19. Azure Container Registry integration

Use a private ACR and approved pull authorization for the kubelet identity. For registry RBAC use AcrPull at the registry. For RBAC Registry + ABAC Repository Permissions use Container Registry Repository Reader with an approved repository condition. Do not use attach-acr for ABAC registries. Grant access to the kubelet object ID, separate from the control plane and Pod identities. Verify the registry's permission mode.

~~~bash
set -eu -o pipefail
account71 || exit 1
az acr show --subscription "$sub" --name "${APPROVED_ACR_NAME:?required}" \
  --query '{id:id,loginServer:loginServer,mode:roleAssignmentMode}' -o json
az aks show --subscription "$sub" -g "$rg" -n "$cluster" \
  --query '{identity:identity,kubeletIdentity:identityProfile.kubeletidentity}' -o json
k71 -n demo-staging get pods
~~~

Check private endpoint DNS and TCP/443 from the node network. Replace the example image host with the approved registry login server. An absent roleAssignmentMode warrants a separate registry check. Never put registry admin credentials in application manifests or Git.

## 20. Argo CD bootstrap and GitOps ownership

Install Argo CD using a pinned, tested Helm chart or approved manifest release. For the tainted system pool, verify the node labels and configure a nodeSelector for agentpool=system plus a CriticalAddonsOnly toleration with operator Exists and effect NoSchedule on each intended component and bootstrap Job. A toleration alone does not select a pool. Check resource reservations, replica spread and the ability to restart without application nodes. Configure SSO, scoped AppProjects, repository credentials and audit logging.

~~~text
Terraform -> AKS cluster, identities, networking, system node pool
       |
Approved bootstrap -> Argo CD CRDs and controller
       |
Argo CD platform AppProject -> networking/security/monitoring add-ons
       |
Argo CD app AppProjects -> namespaces and application workloads
       |
GitLab CI -> signed image digest -> reviewed GitOps MR
       |
Argo CD -> AKS desired state
~~~

Do not configure overlapping Terraform and Argo CD control of the same Helm release or Kubernetes resource.

## 21. GitLab CI validation example

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
stages: [validate, policy, plan]

terraform_validate:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/terraform@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - terraform -chdir=terraform fmt -check
    - terraform -chdir=terraform init -backend=false -lockfile=readonly
    - terraform -chdir=terraform validate

policy_check:
  rules:
    - when: on_success
  stage: policy
  image: registry.example.internal/ci/policy-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/validate-aks-security.sh
    - ./ci/validate-network-ranges.sh

terraform_plan:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
  stage: plan
  image: registry.example.internal/ci/terraform-azure@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/create-approved-plan.sh
~~~

Run validation and policy checks on isolated runners without Azure credentials. Bind any federated planning identity to the protected project and ref, then verify the tenant, subscription and state before planning. Use fresh working directories so backend-disabled initialization cannot inherit earlier state. Scripts and internal images are illustrative. Use short-lived GitLab-to-Azure workload identity federation where supported and restrict plan artifacts because they may contain sensitive values. Require manual approval for infrastructure apply.

## 22. Platform observability

Configure Azure Monitor Container Insights or approved managed Prometheus/Grafana stack, AKS diagnostic settings, Azure Activity Logs and workload tracing.

Minimum alerts:

- AKS API reachability and authentication errors.
- System node pool insufficient Ready nodes.
- Pod Pending duration and autoscaler failures.
- CoreDNS errors and Azure CNI networking failures.
- Ingress target health and TLS errors.
- Disk/Files CSI provisioning and attachment errors.
- Argo CD Degraded/OutOfSync beyond grace period.
- Workload identity token exchange failures.
- Unexpected Azure role assignment changes.
- Cost budget threshold and log ingestion failures.

Metric names and capabilities vary by Azure Monitor configuration. Validate deployed data before creating alerts.

## 23. AKS security baseline

Use private API access, Microsoft Entra integration, least-privilege Azure/Kubernetes RBAC, workload identity, Azure Policy and Pod Security Admission where compatible. Enforce signed image policy through an approved admission controller, encrypt disks and secrets, restrict egress and protect cluster admin credentials.

Do not assume Azure RBAC alone enforces all Kubernetes admission and Pod security requirements.

## 24. AKS upgrades and maintenance

Before upgrades, check target Kubernetes version availability, deprecated APIs, admission webhooks, CNI/CSI compatibility, node pool surge capacity, PodDisruptionBudgets and backups.

~~~bash
set -eu -o pipefail
account71 || exit 1
az aks get-upgrades --subscription "$sub" -g "$rg" -n "$cluster" -o table
az aks show --subscription "$sub" -g "$rg" -n "$cluster" \
  --query '{requested:kubernetesVersion,current:currentKubernetesVersion}' -o json
k71 get nodes -o wide
k71 get validatingwebhookconfigurations,mutatingwebhookconfigurations
~~~

AKS control-plane downgrade is not a routine rollback strategy. Follow the supported upgrade path returned for this cluster. Rehearse the control plane first and rotate pools in batches, checking surge quota, drain events, DNS, admission and workload SLOs before continuing. If an update stalls, stop subsequent batches and inspect the operation before retrying. Maintain a forward fix or tested replacement-cluster path.

For every lab, record the owner, baseline, cost and time limit, stop criteria and recovery revision. Stop on unexpected access, public exposure, unapproved resources or loss of isolation. Keep simulated outcomes separate from live acceptance. Complete the registry preflight before the workload identity lab if the test image uses private ACR.

## 25. Lab A — Azure subscription and security preflight

1. Authenticate to the approved tenant.
2. Confirm subscription, region, resource group and permissions.
3. Inspect quota and regional AZ support.
4. Verify cost budget and tags.
5. Review private API connectivity.
6. Archive redacted evidence.

**Pass:** all resources target the approved nonproduction subscription.

## 26. Lab B — Terraform landing zone

1. Create staging VNet and node subnet using Terraform.
2. Verify CIDRs do not overlap peered/on-prem networks.
3. Review NSG, routing and outbound connectivity design.
4. Validate tags and remote state controls.
5. Review plan through protected MR.
6. Confirm expected Azure resources.

**Pass:** network is reviewable, repeatable and isolated.

## 27. Lab C — AKS cluster provisioning

1. Pin approved Terraform provider and AKS version.
2. Provision private AKS with managed identity.
3. Enable OIDC issuer and workload identity.
4. Verify control-plane provisioning status.
5. Check system node readiness.
6. Record cluster version and configuration.

**Pass:** private AKS is reachable from authorized network.

## 28. Lab D — Microsoft Entra access and kubelogin

1. Obtain kubeconfig from approved operator workstation.
2. Convert kubeconfig to Azure CLI login mode.
3. Verify read-only namespace access.
4. Check Secret read permission without retrieving data as in section 17.
5. Confirm the denial. For a real audit 403 use a harmless synthetic resource outside the authorized namespace and verify the reason.
6. Confirm break-glass procedure without using it routinely.

**Pass:** authentication and authorization boundaries are proven.

## 29. Lab E — System and user node pools

1. Verify system node pool and AZ placement.
2. Verify the Terraform-managed user pool and its autoscaling bounds. Avoid creating a duplicate.
3. Deploy a synthetic workload selecting workload-tier=applications and request more than current application capacity within the approved budget.
4. Observe scheduling and scale-up.
5. Verify critical system Pods remain on stable capacity.
6. Record scale-down and cost impact.

**Pass:** workloads and system controllers have clear capacity ownership.

## 30. Lab F — Azure CNI and DNS

1. Inspect Azure CNI networking mode.
2. Record VNet subnet, Pod CIDR and Service CIDR.
3. Deploy disposable DNS test Pod.
4. Resolve internal Service and approved external name.
5. Test network policy where enforced.
6. Document IP and DNS failure signatures.

**Pass:** Pod networking and DNS function as designed.

## 31. Lab G — Managed identity workload federation

1. Create user-assigned managed identity.
2. Configure federated credential for exact ServiceAccount subject.
3. Apply labeled Pod and ServiceAccount.
4. Test authorized Azure API operation.
5. Test denied operation and unrelated ServiceAccount.
6. Revoke test association.

**Pass:** no static Azure client secret is required.

## 32. Lab H — ACR pull integration

1. Create or identify approved private ACR.
2. Grant kubelet identity narrowly scoped pull access.
3. Push synthetic digest-pinned image.
4. Deploy it to AKS.
5. Use a dedicated denied test repository or separate registry with a valid, uncached digest and imagePullPolicy Always. Confirm the actual authorization error in Pod events. A pull backoff can also indicate DNS, image or routing errors.
6. Restore the permitted reference, verify the Pod becomes Ready and preserve redacted evidence. Never revoke shared kubelet permissions for this trial.

**Pass:** image pulls depend on controlled identity, not registry admin credentials.

## 33. Lab I — Argo CD bootstrap

1. Install pinned Argo CD release.
2. Configure SSO and restricted AppProjects.
3. Register approved GitOps repository.
4. Deploy synthetic application through Argo CD.
5. Observe sync, health and Git revision.
6. Verify unauthorized project destination is rejected.

**Pass:** GitOps reconciliation is operational and scoped.

## 34. Lab J — GitLab protected promotion

1. Build and test synthetic application.
2. Scan and sign immutable image digest.
3. Propose GitOps manifest update through MR.
4. Obtain CODEOWNERS approval.
5. Merge and verify Argo CD sync.
6. Revert via reviewed MR.

**Pass:** no direct unreviewed CI cluster-admin deployment occurs.

## 35. Lab K — Private API connectivity failure

1. Verify private AKS endpoint DNS and authorized access path.
2. Simulate a DNS misconfiguration in an isolated test resolver.
3. Observe kubectl connectivity failure.
4. Confirm AKS control plane remains healthy.
5. Restore private DNS path.
6. Record incident evidence.

**Pass:** connectivity is restored without exposing the API publicly.

## 36. Lab L — Workload identity failure injection

1. Use a dedicated test identity and synthetic resource. Pre-stage recovery, then remove only the test assignment.
2. Trigger authorized synthetic API request.
3. Observe authorization failure.
4. Distinguish failed token exchange from a denied resource operation. Check Entra sign-in evidence, Activity Log for the role change and the target resource’s data-plane diagnostics. Allow for propagation.
5. Restore minimum required permission.
6. Verify successful request.

**Pass:** failure is diagnosed without broad Contributor grants.

## 37. Lab M — Node pool pressure and recovery

1. Increase synthetic CPU requests to create scheduling pressure. Requests reserve capacity and do not produce actual CPU utilization.
2. Observe Pending Pods and autoscaler behavior.
3. Review VM SKU availability and Azure quota.
4. Simulate a constrained max-count setting.
5. Restore approved scaling limit.
6. Measure scheduling recovery.

**Pass:** capacity recovery meets staging objective.

## 38. Lab N — Audit and monitoring

1. Enable approved AKS diagnostic settings.
2. Generate authorized and denied API requests.
3. Use AKS kube-audit diagnostics for Kubernetes requests, including reads. Separately correlate an approved Azure management change in Activity Log.
4. Validate node and Pod metrics.
5. Trigger a synthetic alert.
6. Verify alert routing and retention.

**Pass:** security and reliability events are observable.

## 39. Lab O — AKS bootstrap recovery

1. Verify protected state version recovery and record only its reference and approved GitOps revision.
2. Use a separate disposable bootstrap environment. Hold sync and prune and never delete live Applications or CRDs to simulate loss.
3. Reinstall pinned Argo CD release.
4. Restore repository and AppProject configuration.
5. Reconcile synthetic application.
6. Verify no data or secret leakage.

**Pass:** GitOps bootstrap can be recovered from documented sources.

## 40. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe remediation |
| --- | --- | --- | --- |
| 1 | AKS creation fails | Region, quota, permission | Inspect Azure operation |
| 2 | Subnet join fails | Missing network role | Grant scoped subnet permission |
| 3 | Private API unreachable | DNS/routing/VPN | Restore private access path |
| 4 | kubectl authentication fails | kubelogin/tenant mismatch | Verify Azure CLI identity |
| 5 | kubectl Forbidden | Azure/Kubernetes RBAC | Correct scoped assignment |
| 6 | System Pods Pending | System pool pressure | Restore system capacity |
| 7 | User nodes do not scale | Autoscaler limit/quota | Review max count and quota |
| 8 | Pod networking fails | Azure CNI/subnet/routing | Inspect CNI and IP plan |
| 9 | DNS resolution fails | CoreDNS/private DNS | Repair DNS dependency |
| 10 | ACR ImagePullBackOff | Kubelet identity/pull role | Restore registry access |
| 11 | Workload identity fails | Federation subject/client ID | Fix exact identity binding |
| 12 | Azure API AccessDenied | Missing resource role | Grant minimum required role |
| 13 | Argo CD sync denied | AppProject/admission | Correct GitOps policy |
| 14 | Ingress not reachable | LB/NSG/DNS/TLS | Trace target health |
| 15 | PVC Pending | CSI/storage class/zone | Repair provisioning |
| 16 | Audit logs missing | Diagnostic settings | Restore log export |
| 17 | Node upgrade blocked | PDB/capacity | Restore surge headroom |
| 18 | Terraform drift | Manual Azure changes | Reconcile through reviewed IaC |

## 41. Runbook — AKS cluster provisioning failure

1. Verify subscription, region, resource provider registration and quota.
2. Inspect Azure deployment operation and Terraform plan.
3. Check VNet/subnet role assignments and DNS prerequisites.
4. Validate selected VM SKU and AZ support.
5. Repair only failed dependencies.
6. Refresh inventory after partial creation. Generate and review a fresh plan before retrying.
7. Record root cause and cost impact.

## 42. Runbook — AKS private API access outage

1. Confirm AKS control-plane provisioning state.
2. Check operator identity, kubelogin and current context.
3. Resolve private endpoint DNS from approved management network.
4. Validate VNet links, routing and VPN/ExpressRoute.
5. Restore private connectivity without public CIDR bypass.
6. Verify kubectl and Argo CD access.
7. Record recovery evidence.

## 43. Runbook — workload identity incident

1. Identify ServiceAccount, federated credential and managed identity.
2. Check issuer, subject, audience and client ID.
3. Inspect Azure role assignments and token exchange errors.
4. Restore narrowly scoped identity configuration.
5. Validate permitted and denied operations.
6. Rotate any exposed credentials and preserve audit trail.
7. Record preventive checks.

## 44. Runbook — node pool and autoscaling failure

1. Identify Pending Pods, requests, taints and topology.
2. Inspect system/user node pool health and autoscaler events.
3. Validate Azure quota, VM SKU availability and subnet capacity.
4. Restore approved scaling range or compatible SKU.
5. Check PodDisruptionBudgets and application readiness.
6. Verify cost and availability objectives.
7. Update capacity forecast.

## 45. Runbook — GitOps bootstrap recovery

1. Freeze unauthorized direct cluster modifications.
2. Confirm AKS access and healthy system capacity.
3. Restore pinned Argo CD controller and CRDs.
4. Reapply approved AppProjects, repository trust and Applications.
5. Reconcile platform components before applications.
6. Validate admission, secrets and workload identities.
7. Confirm application SLO and record Git revision.

### Teardown after acceptance testing

Remove synthetic workloads through Git. Keep controllers running until load balancer and storage cleanup is verified. Check retained disks, snapshots, DNS links, role assignments, private endpoints and log retention separately. Review a fresh teardown plan against the dedicated state and approved inventory. Preserve the state backend, shared identities, registries and required backups. Verify resource inventory and residual charges after cleanup.

## 46. Evidence template

~~~text
Change / lab ID:
Azure tenant and subscription:
Resource group, region and AKS cluster:
Protected state version and reviewed plan reference:
AKS version and private endpoint mode:
System/user node pools and VM SKUs:
VNet, subnets, Pod CIDR and Service CIDR:
Microsoft Entra and Kubernetes RBAC:
Managed identity and federated credential:
ACR pull permission and image digest:
Argo CD project and Git revision:
GitLab pipeline, signing and approval:
Azure Monitor / audit evidence:
Incident simulation and recovery time:
Cost estimate and cleanup status:
Owner and reviewer:
~~~

## 47. Scored operational readiness

| Domain | Points | Required evidence |
| --- | ---: | --- |
| Azure landing zone and Terraform | 20 | Approved IaC, network, remote state |
| AKS cluster and node-pool design | 20 | Healthy control plane, capacity |
| Identity, RBAC and ACR security | 20 | Authorized/denied access tests |
| GitLab/Argo CD governance | 15 | Protected promotion and rollback |
| Networking and private API access | 10 | DNS and connectivity tests |
| Observability and recovery | 10 | Alerts and bootstrap recovery |
| FinOps and documentation | 5 | Budget and cleanup |
| **Total** | **100** | |

**Pass:** at least 85/100 with no critical failures: wrong subscription, unreviewed public API exposure, unscoped administrator access, leaked credentials, or inability to recover GitOps bootstrap.

## 48. Final acceptance checklist

- [ ] Approved subscription, region and budget confirmed.
- [ ] Terraform state secured and reviewed.
- [ ] VNet/subnet and nonoverlapping CIDRs validated.
- [ ] AKS private API connectivity tested.
- [ ] System/user node pool separation established.
- [ ] Azure CNI and CoreDNS health verified.
- [ ] Microsoft Entra authentication and RBAC tested.
- [ ] Workload identity federation scoped and verified.
- [ ] ACR pull permission restricted to required identities.
- [ ] Argo CD bootstrap and AppProjects protected.
- [ ] GitLab CI promotes reviewed signed image digests.
- [ ] Azure Monitor and audit logging enabled.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five production runbooks validated.
- [ ] Cost and teardown plan approved.

## 49. Knowledge check

1. How do AKS and EKS workload identities differ?
2. Why separate system and user node pools?
3. When would Azure CNI Overlay be preferable to Pod Subnet?
4. Why is private DNS essential for a private AKS cluster?
5. How do Microsoft Entra authentication and Kubernetes RBAC interact?
6. Why must the workload identity federated credential match the ServiceAccount?
7. What role does the kubelet identity play in ACR pulls?
8. Why should GitLab CI not have persistent cluster-admin credentials?
9. What is the safe recovery approach for a failed AKS upgrade?
10. Which evidence demonstrates that the AKS foundation is production-ready?

### Answer guide

1. AKS uses Entra federation with the cluster issuer. EKS supports IRSA and EKS Pod Identity.
2. Dedicated capacity and placement rules protect critical services from application pressure.
3. Overlay conserves VNet addresses when workloads do not need directly routable VNet Pod addresses.
4. Clients need the API name to resolve to a reachable private address.
5. Entra authenticates the principal. Check the configured Azure authorization roles and applicable Kubernetes bindings separately.
6. The issuer, subject and audience identify the trusted token. Incorrect values prevent exchange.
7. The kubelet pulls the container image before workload code can use its own identity.
8. A persistent administrative credential increases exposure and bypasses reviewed delivery controls.
9. Stop further changes, check operation state and compatibility, then repair forward or use a tested replacement.
10. Retain private endpoint checks, scoped grant and denial evidence, signed release history, measured recovery, operational telemetry and independent review.

## 50. References

- [Terraform saved plans and sensitive values](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [GitLab job rules and merge request defaults](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Azure Kubernetes Service documentation](https://learn.microsoft.com/azure/aks/)
- [AKS baseline architecture](https://learn.microsoft.com/azure/architecture/reference-architectures/containers/aks/baseline-aks)
- [AKS private clusters](https://learn.microsoft.com/azure/aks/private-clusters)
- [Azure CNI Overlay](https://learn.microsoft.com/azure/aks/azure-cni-overlay)
- [AKS workload identity](https://learn.microsoft.com/azure/aks/workload-identity-overview)
- [AKS Microsoft Entra integration](https://learn.microsoft.com/azure/aks/entra-id-control-plane-authentication)
- [AKS Azure RBAC](https://learn.microsoft.com/azure/aks/entra-id-authorization)
- [AKS node pools](https://learn.microsoft.com/azure/aks/create-node-pools)
- [AKS monitoring](https://learn.microsoft.com/azure/aks/monitor-aks)
- [Terraform AzureRM provider](https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)

- [AKS and ACR permissions](https://learn.microsoft.com/azure/aks/cluster-container-registry-integration)
- [System node pools](https://learn.microsoft.com/azure/aks/use-system-pools)
- [Managed identities](https://learn.microsoft.com/azure/aks/managed-identity-overview)
- [Workload ID federation](https://learn.microsoft.com/azure/aks/workload-identity-deploy-cluster)
- [AKS control-plane upgrade](https://learn.microsoft.com/azure/aks/upgrade-aks-control-plane)
- [Kubenet retirement](https://learn.microsoft.com/azure/aks/configure-kubenet)
- [Overlay address planning](https://learn.microsoft.com/azure/aks/concepts-network-azure-cni-overlay)
- [Kubelogin authentication](https://learn.microsoft.com/azure/aks/kubelogin-authentication)
- [Azure CLI AKS reference](https://learn.microsoft.com/cli/azure/aks?view=azure-cli-latest)
- [Azure CNI powered by Cilium](https://learn.microsoft.com/azure/aks/azure-cni-powered-by-cilium)
- [jq input handling and slurp mode](https://jqlang.org/manual/)

---

[← Previous · 070](../14-amazon-eks/070-eks-enterprise-gitops-production-operations-disaster-recovery-capstone.md) · [GitOps index](../README.md) · [Next · 072 →](072-aks-node-pools-autoscaling-scheduling-production-capacity-management.md)
