# Chapter 044 — Azure Compute, AKS and Application Infrastructure with Terraform

[← 043](043-azure-identity-key-vault-managed-identities-secure-infrastructure-terraform.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 044](../labs/chapter-044/) · [045 →](045-azure-stateful-data-storage-resilience-production-operations-capstone.md)

**Part 09 — Azure Infrastructure as Code · Chapter 044 of 120**  
**Audience:** Platform SRE, DBRE, Cloud Engineering, DevSecOps  
**Prerequisites:** Chapters 041–043; Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash; Azure CLI and approved subscription only for optional integration.

> **Safety boundary:** All required exercises are executable offline using Terraform's built-in `terraform_data` resource. The AzureRM reference configuration is review-only and must not be applied without network, identity, quota, budget, and change approvals.

## 1. Learning outcomes

Design an enterprise Azure application platform integrating VMs, Virtual Machine Scale Sets (VMSS), Azure Kubernetes Service (AKS), Application Gateway and ingress, Azure Container Registry (ACR), managed identities, workload identity, private networking, autoscaling, diagnostics and resilient deployment. Develop IaC controls that reject unreviewed production changes, test SRE/DBRE failure scenarios, and create an auditable operational handoff.

## 2. Reference architecture

| Path | Traffic and authorization |
|---|---|
| Application | Client to Application Gateway over HTTPS, then to healthy application backends. With classic Azure CNI and AGIC, the controller configures the gateway using Ingress and Service information and the gateway can target reachable pod IPs. |
| Administration | Authorized operator or controller to the private Kubernetes API via private DNS and network connectivity. Entra authentication precedes authorization. |
| Image pull | Node kubelet to ACR using the kubelet identity and approved registry network path. |
| Runtime | Pod to Azure services using its federated service account and scoped data permissions. Database connectivity separately requires DNS, TLS and database authorization. |
| VMSS | Load Balancer to healthy VMSS instances on the approved backend port. |

**Control plane versus data plane:** AKS manages Kubernetes control-plane infrastructure; customers remain responsible for node pools, application security, pod disruption budgets, network policies, workloads, secrets and upgrade scheduling. A private AKS API endpoint needs appropriate private DNS and administrative connectivity. Managed identity alone does not grant Kubernetes RBAC or application data-plane permissions.

## 3. Azure compute design

Before running the optional diagnostics, export EXPECTED_AZURE_TENANT_ID, EXPECTED_AZURE_SUBSCRIPTION_ID and EXPECTED_AZURE_USER_OBJECT_ID from approved inventory. Set KUBE_CONTEXT, EXPECTED_AKS_SERVER (the exact HTTPS API URL) and NAMESPACE. Independently verify the trusted kubeconfig, certificate authority, TLS settings and Kubernetes identity. The script compares the server URL before reading namespaced data. The documented November 2026 support window for managed NGINX application routing has passed. Verify the current support policy and plan migration to a supported ingress implementation.

### Virtual machines

Select SKU by vCPU, memory, local/remote storage throughput, architecture, zones, accelerated networking and quota. Prefer trusted launch and disk encryption when supported; use hardened images, managed disks, boot diagnostics, Azure Monitor Agent and Defender recommendations. Avoid public IPs and password authentication. Use Azure Bastion or an approved private access path.

### Virtual Machine Scale Sets

VMSS provides instance scaling and rolling upgrades, but readiness, health probes, image versions, fault domains and graceful termination must be configured explicitly. Separate autoscaling policies from application capacity limits. Scale-out cannot resolve a downstream database connection limit; coordinate concurrency and pool sizing with DBRE.

For rolling upgrades, Flexible orchestration requires the Application Health extension. Uniform supports that extension or a health probe. Set batch and unhealthy thresholds from spare capacity. Stop promotion on failed readiness, confirm the image version on each instance and use a reviewed repair or new rollout. Updating a scale set model alone does not prove every instance adopted it.

### Application Gateway, load balancers and ingress

Azure Load Balancer operates at L4; Application Gateway supports L7 routing and optional WAF. AKS ingress implementation choices vary by version and deployment model. Do not assume an ingress controller is installed automatically. Enforce end-to-end TLS, certificate rotation, health probes, client IP forwarding and WAF tuning.

## 4. AKS architecture and node pools

System pools host critical system workloads and must have sufficient capacity; user pools isolate applications by workload, architecture, taints and node selectors. Design zones, upgrade surge capacity, PodDisruptionBudgets, topology spread, resource requests/limits, cluster autoscaler boundaries and drain timeouts. Validate quota for temporary upgrade nodes.

AKS network models (Azure CNI Overlay and other supported choices) change IP planning and routing requirements. Confirm the chosen model against Chapter 042 subnet and Private DNS design. Protect Kubernetes API access with Microsoft Entra integration, Azure RBAC or Kubernetes RBAC as appropriate, private endpoint connectivity and auditable break-glass.

This production exercise uses three system nodes and a separate user pool. AKS requires at least two nodes for a single production system pool and recommends at least three for resilience. The system pool label alone does not prevent application scheduling. Use the CriticalAddonsOnly taint, constrain application placement and review tolerations. Verify actual node zones and replica distribution after scale-out.

A PodDisruptionBudget (PDB) constrains voluntary evictions. It cannot prevent a zone outage or set Deployment rolling-update behavior. Set maxUnavailable and maxSurge separately. Check disruptionsAllowed, Ready pods, pending replacements, subnet headroom and quota before draining. Keep enough spare capacity for topology constraints and storage placement.

## 5. Identity, registry and secrets

Use kubelet identity for ACR image pulls and workload identity federation for pod access to Azure services. Bind service accounts to narrowly scoped identities and Key Vault permissions. Avoid embedding registry credentials, service-principal secrets or application passwords in Terraform state. CSI Secrets Store and external secret controllers require lifecycle, rotation and failure-mode design; they do not eliminate source-secret security obligations.

Pin images by digest, scan images, restrict registries and use admission policy. Configure image pull fallback behavior and rollout protections. Treat GitOps drift and Terraform ownership separately: Terraform should not fight application controllers for the same Kubernetes fields.

For standard registry RBAC, verify AcrPull on the kubelet identity. For an ABAC-enabled registry, use Container Registry Repository Reader with appropriate repository conditions. The attach-acr integration does not support that mode. Verify private DNS and perform a fresh pull on a node without the image cached.

For pod federation, match the exact AKS issuer, subject `system:serviceaccount:orders:api` and audience `api://AzureADTokenExchange`. Annotate the service account with `azure.workload.identity/client-id`, select it in the workload and label the pod template `azure.workload.identity/use: "true"`. Use a supported SDK and validate access to a synthetic object without displaying credentials.

## 6. Capacity, availability and SLOs

- **Availability:** zones, node pool diversity, pod replicas, PDBs, graceful termination, ingress health and data-tier dependency failover.
- **Performance:** p95/p99 latency, CPU throttling, memory OOMs, disk latency, SNAT exhaustion, ingress queues and PostgreSQL connection saturation.
- **Scaling:** HPA/KEDA or VMSS autoscale, cluster autoscaler, min/max bounds, node provision time and application warm-up.
- **Cost:** node SKU, idle minimums, load balancers, managed disks, network egress, monitoring ingestion and AKS pricing tier.
- **Recovery:** backups and manifests are distinct from database PITR; Kubernetes redeployment does not restore lost persistent data.

Production acceptance needs load testing, upgrade simulation, zone disruption and verified recovery objectives.

### Worked capacity check

The HPA changes pod replicas. KEDA manages scaling for event-driven workloads and can own the HPA. Avoid competing controllers for one target. The cluster autoscaler changes node capacity for unschedulable pods using requests and scheduling constraints. Verify metric availability and CPU requests for CPU utilization targets.

The lab reserves 300 database sessions for the application. With HPA maximum 10, three additional rollout pods, two terminating pods and 20 sessions per pod, peak demand is (10 + 3 + 2) × 20 = 300. At 11 replicas demand rises to 320 and the gate rejects it. The passing example leaves no margin. Measure terminating pod overlap, all process pools, background jobs and failover capacity before choosing a lower operating limit.

For classic Azure CNI with one shared subnet, three system nodes, ten user nodes and one surge node per pool give a conservative peak of 15 nodes. At an assumed 30 pods per node, budget 15 × 31 = 465 addresses plus Azure reservations and other consumers. Recompute for the actual network mode and maxPods.

## 7. Terraform module and state design

~~~text
iac/
  bootstrap/              # identity, remote state
  network/                # VNet, subnet, private DNS
  platform/
    modules/aks/
    modules/vmss/
    modules/identity/
    modules/monitoring/
  applications/           # separately owned delivery/GitOps
~~~

Pin AzureRM provider and Terraform versions, check the lockfile into source control, use per-environment state and secure Azure Blob backend. Separate cluster infrastructure from Kubernetes workload lifecycle when ownership differs. Never apply a saved plan generated against a different state or subscription. Use policy checks and a human review of every delete/replace action.

## 8. Executable hands-on labs

The accompanying directory is `infrastructure-as-code/labs/chapter-044/`.

### Lab A — Offline Terraform platform contract

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-044"
work=$(mktemp -d)
cd "$work"
cp "$lab"/{main,variables,versions,outputs}.tf .
cp "$lab/environments/dev.tfvars" dev.tfvars
terraform fmt -check
terraform init -input=false
terraform validate
[[ $(terraform workspace show) == default ]]
terraform plan -input=false -var-file=dev.tfvars -out=dev.tfplan
terraform show -json dev.tfplan > dev-plan.json
python3 "$lab/compute_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{aks,application,compute,operations}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=dev.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Keep the session for cleanup.

### Lab B — Policy gate and negative tests

~~~bash
bash "$lab/run-preflight.sh"
~~~

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an application update and three no-ops. Change just the repository in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Azure compliance, effective access or recovery.

The synthetic fixture checks the 1.35 minor line and patch syntax, example repository and digest format, integer scaling bounds, PDB availability and session budget. The version and digest are teaching values. Verify regional availability, registry contents, provenance, effective policies and live probes separately. The Terraform node count represents the system pool. The autoscaling limits apply to the user pool.

### Lab C — Optional AzureRM plan-only exercise

The AzureRM 4.50.0 example assumes Chapter 041 federation, pre-registered providers and an existing user-assigned control-plane identity with scoped network rights. Verify the deployer can assign that identity. Supply nonoverlapping service and subnet ranges and a valid DNS service IP inside the service range. The subnet must already have a working egress route through the approved appliance for userDefinedRouting. Verify SKU and zone support. Establish Azure RBAC access for administrators before disabling local accounts.

On the approved runner, check available versions with `az aks get-versions --location "$LOCATION" --subscription "$SUBSCRIPTION_ID" --output table`. The sample omits registry grants, federated credentials, ingress, diagnostics and workloads. It ignores only user pool node count changes after creation so the autoscaler can adjust capacity. Review drift in min and max separately.

1. Confirm tenant/subscription, location, service quotas and budget.
2. Review `examples/azurerm-compute-aks.tf.example` in a **separate** approved root. Confirm AKS supported Kubernetes version in the selected region, API access, subnet permissions, ACR, workload identity and DNS.
3. Configure a secured remote backend and federated identity. Run `terraform init`, `terraform validate`, `terraform plan`; **do not apply automatically**.
4. Review replacement actions, node pool upgrade surge, autoscaler, private ingress, identities and operational cost.
5. After formal approval, deploy only in a sandbox; validate `kubectl get nodes -o wide`, node taints, workloads, ingress TLS, metrics and application database probes.

## 9. SRE/DBRE failure injection scenarios

| Failure | Detection | Response |
|---|---|---|
| AKS node pool upgrade stalls | node Ready, PDB and drain events | inspect disruption budget, quota, surge and failing pods |
| Zone outage | unavailable nodes and ingress errors | reschedule replicas across healthy zones, verify data tier |
| ACR pull denied | ImagePullBackOff | inspect kubelet identity, ACR RBAC and network |
| Workload identity mismatch | 401/403 to Key Vault | verify OIDC issuer, service account annotation and federated subject |
| Cluster autoscaler blocked | Pending pods, scale-up errors | inspect max nodes, subnet IPs and VM quota |
| VMSS rollout unhealthy | probe failures, capacity loss | pause rollout, restore known-good image |
| Application Gateway 502 | backend health and TLS errors | inspect probes, backend DNS and certificates |
| PostgreSQL connection storm | connection saturation, timeouts | cap app concurrency, tune pools with DBRE |
| Private AKS DNS failure | kubectl cannot reach API | restore private zone links and resolver path |
| Monitoring blind spot | absent telemetry | restore diagnostic settings and agent coverage |

## 10. Troubleshooting decision tree

| Symptom | First checks |
|---|---|
| No deployment | Plan, policy, provider registration, permissions, quota and DNS |
| Pending | Scheduler events, resource requests, taints, IP allocation and pool limits |
| CrashLoopBackOff | Previous container termination reason, exit code, OOM, startup and liveness failures. A failed readiness probe alone does not restart a container. |
| Intermittent 5xx | Gateway probes, TLS, endpoints, rollout revision, saturation and DB latency |
| Private service outage | Resolve the normal hostname and test routing, TLS and service authorization independently. Keep public access disabled. |

Use a separate approved session with a verified kubeconfig and namespace. Match the API server to the intended cluster independently. Azure CLI context and kubectl context can differ. Use the following read-only diagnostics only after checking the expected tenant and subscription. Protect output as operational evidence.

~~~bash
set -euo pipefail
: "${CONTEXT:?}" "${NAMESPACE:?}" "${POD:?}" "${DEPLOYMENT:?}" "${TENANT_ID:?}" "${SUBSCRIPTION_ID:?}"
[[ $(az account show --query tenantId -o tsv) == "$TENANT_ID" ]]
[[ $(az account show --query id -o tsv) == "$SUBSCRIPTION_ID" ]]
k=(kubectl --context "$CONTEXT" --namespace "$NAMESPACE")
"${k[@]}" get pods -o wide
"${k[@]}" get pdb
"${k[@]}" get events --sort-by=.metadata.creationTimestamp
"${k[@]}" get pod "$POD" -o jsonpath='{.status.containerStatuses[*].lastState.terminated.reason}'
"${k[@]}" rollout status "deployment/$DEPLOYMENT" --timeout=120s
~~~

Check nodes and metrics separately when authorized. Metrics require a working metrics API.

## 11. Production runbooks

**Deployment:** freeze source revision, verify identity and state lock, inspect plan, approve network/DBRE dependencies, deploy canary, observe p95/p99 latency, error rate, pod restarts, node readiness and DB pool saturation, then promote.

**AKS upgrade incident:** stop parallel upgrades, capture events and PDB violations, restore node capacity and known-good workloads, repair blocked drains and test service availability. Treat application rollback separately from cluster recovery. Prepare a replacement cluster and traffic cutover if the platform version cannot be retained.

**Identity outage:** inspect service-account federation, managed identity and ACR/Key Vault roles; repair narrowly scoped trust without adding static credentials.

**Database overload:** limit worker concurrency and review replica ceilings, pause rollout, tune connection pooling, validate database replication/failover and track recovery to SLO.

**Regional or zonal outage:** invoke DR plan; assess available replicas, private DNS and data-tier failover. Do not claim RPO/RTO until tested with actual data.

**Unexpected Terraform replacement:** halt apply, preserve state and plan, assess service interruption, obtain change authority and execute a safe migration plan rather than deleting production nodes blindly.

## 12. 100-point final acceptance

| Area | Points |
|---|---:|
| VM/VMSS/AKS architecture and capacity | 20 |
| Identity, ACR, secrets and network security | 20 |
| High availability, autoscaling and upgrade safety | 20 |
| Terraform and Python positive/negative tests | 15 |
| SRE/DBRE incident drills and recovery | 15 |
| Monitoring, cost, approvals and audit | 10 |

Pass **>=85/100**, with zero critical failures (public production API, static credentials, unapproved destructive plan, no database connectivity verification, or untested production upgrade/rollback). Attach sanitized CI evidence, reviewed plan, cluster configuration, SLO dashboards, incident runbook results and DBRE sign-off.

## 13. Cleanup and review questions

In the same shell, verify the disposable local inventory.

~~~bash
cd "$work"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=dev.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only if the plan removes exactly the four local contracts.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the temporary directory and its state backups according to your storage policy.

Explain the distinction between cluster autoscaler and HPA; system versus user pools; workload identity versus kubelet identity; ingress versus L4 load balancing; PDB versus replica count; Terraform state recovery versus PostgreSQL PITR.

> **Operational check.** Set the workload identity label on the pod template. Check the resulting pod for injected identity settings. [Workload ID](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview).

## Official references

- [Private AKS](https://learn.microsoft.com/en-us/azure/aks/private-clusters)
- [System pools](https://learn.microsoft.com/en-us/azure/aks/use-system-pools)
- [Workload ID](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [Registry integration](https://learn.microsoft.com/en-us/azure/aks/cluster-container-registry-integration)
- [Cluster autoscaler](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler)
- [AKS upgrades](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane)
- [Upgrade options](https://learn.microsoft.com/en-us/azure/aks/upgrade-options)
- [Address planning](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ip-address-planning)
- [Ingress](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ingress)
- [VMSS upgrades](https://learn.microsoft.com/en-us/azure/virtual-machine-scale-sets/virtual-machine-scale-sets-configure-rolling-upgrades)
- [Application Gateway controller](https://learn.microsoft.com/en-us/azure/application-gateway/ingress-controller-overview)
- [AKS versions](https://learn.microsoft.com/en-us/azure/aks/supported-kubernetes-versions)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [AzureRM cluster](https://registry.terraform.io/providers/hashicorp/azurerm/4.50.0/docs/resources/kubernetes_cluster)
- [AzureRM node pool](https://registry.terraform.io/providers/hashicorp/azurerm/4.50.0/docs/resources/kubernetes_cluster_node_pool)

[← 043](043-azure-identity-key-vault-managed-identities-secure-infrastructure-terraform.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 044](../labs/chapter-044/) · [045 →](045-azure-stateful-data-storage-resilience-production-operations-capstone.md)
