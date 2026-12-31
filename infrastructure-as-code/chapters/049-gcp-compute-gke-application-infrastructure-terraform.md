# Chapter 049 — GCP Compute, GKE and Application Infrastructure with Terraform

[← 048](048-gcp-iam-cloud-kms-secret-manager-secure-infrastructure-terraform.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 049](../labs/chapter-049/) · [050 →](050-gcp-stateful-data-storage-resilience-production-operations-capstone.md)

**Part 10 — Google Cloud Platform | Chapter 049/120**  
**Audience:** SRE, DBRE, platform engineering, cloud security and application operations  
**Prerequisites:** Chapters 046–048, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash, optional approved GCP sandbox.

> **Safety and scope:** Required labs use Terraform's built-in `terraform_data` provider only; no cloud credentials or billing. GCP examples are review-only, not a complete production deployment. A passing declared-control policy fixture is not proof of live GKE, Compute Engine, database or ingress security. Never apply example configurations to production without review and authorization.

## 1. Learning outcomes

Design Compute Engine instances and managed instance groups (MIGs), regional versus zonal capacity, instance templates, autoscaling, health checks, rolling updates, load balancers, private VMs, OS Login and Shielded VM. Design GKE Standard and Autopilot tradeoffs, private clusters, VPC-native alias IPs, node pools, Workload Identity Federation for GKE, RBAC, network policy, Pod Security Standards, workload autoscaling, maintenance windows and upgrade safety. Provision application infrastructure using Terraform with immutable artifacts, secure ingress, monitoring, SLOs, rollback and SRE/DBRE acceptance.

## 2. Reference architecture

| Path | Design and verification |
|---|---|
| Provisioning | CI exchanges a trusted OIDC token for short-lived access. Protect the Terraform state bucket separately from the application. |
| Requests | Route TLS traffic through an approved load balancer to healthy MIG backends or GKE workloads. Verify the intended exposure and policy at each hop. |
| Data | Use private routing from clients to databases. Test DNS, TLS, authentication and pool behavior from both client types. |
| Egress | Use Private Google Access where applicable for Google APIs. Size Public NAT separately for internet destinations. |
| Telemetry | Export logs and metrics to observability services. Restrict access and redact sensitive data. |

Separate state and identities for foundation networking, compute, GKE control plane, node pools and application deployment. Avoid applying Kubernetes manifests before a healthy cluster and credentials exist; a separate `kubernetes`/Helm stage simplifies bootstrap and recovery.

## 3. Compute Engine and instance groups

The example requests one initial node per zone and removes the default pool. Budget for temporary nodes across the selected zones and provision a separate usable node pool before scheduling workloads. Check node readiness and capacity after removal.

For the optional direct gcloud session, export EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER from trusted inventory. Use a clean profile without impersonation or [credential overrides](https://docs.cloud.google.com/sdk/docs/authenticate).

Compute Engine VMs combine machine family/series, image, boot and data disks, metadata, service account, network interface, firewall rules and availability placement. Use hardened images, Shielded VM, OS Login, no default external IP, restricted metadata, least-privilege identity and patch management. Instance templates are immutable specifications used by MIGs; changes typically roll to a new template version. Regional MIGs distribute capacity across zones when supported; design target size, update policy, surge, max unavailable, autohealing health checks, connection draining and disruption budgets. Autoscaling signals include CPU, load-balancer serving capacity and Cloud Monitoring metrics. Spot VMs are interruptible and appropriate only for interruption-tolerant pools.

| Choice | Suitable use | SRE/DBRE tradeoff |
|---|---|---|
| Single VM | disposable lab or narrow legacy workload | single-zone failure risk |
| Zonal MIG | single-zone horizontally scaled service | zonal outage |
| Regional MIG | resilient stateless application | cross-zone cost and capacity |
| GKE Standard | granular node pool, daemon and scheduling control | upgrade and node management |
| GKE Autopilot | managed node operations with supported constraints | reduced node-level control |

**Sizing for one zone down.** If six healthy VMs are needed at peak, nine evenly spread across three zones leave six after losing one zone. Check actual placement, quota and spare capacity before a rollout. Losing another VM during maintenance would leave five. Autoscaling adjusts desired size and cannot guarantee immediate replacement capacity.

Use a fast load balancer health check to stop routing and a more conservative autohealing check to recreate unhealthy instances after an initial delay. A shared database outage should not trigger fleet-wide recreation. Canary a new template, compare request errors and latency against baseline and keep the prior template available for a reverse rollout.

## 4. GKE architecture

GKE control plane runs as a managed service. Standard clusters require explicit decisions for private node pools, control-plane endpoint exposure, authorized networks, master global access where applicable, VPC-native Pod/Service secondary ranges, node auto-provisioning and release channels. Private nodes still require egress design for Google APIs, Artifact Registry and external dependencies. Autopilot changes node-management and workload constraints; verify supported features, billing and release behavior before selection.

Use distinct system/application pools as appropriate, zone spreading, taints/tolerations, topology spread constraints, requests/limits, PDBs and graceful shutdown. Distinguish cluster autoscaler (node count), HPA (pod replicas), VPA (requests recommendations/changes), and KEDA (event-driven workloads); coordinate signals to prevent oscillation. GKE maintenance exclusions and windows are not a substitute for upgrade testing and rollback plans. Some control-plane upgrades cannot simply be rolled back.

**Capacity and isolation checks.** Regional Standard node counts can be per zone. With three node locations, an initial count of one per zone can create three billable nodes even when Terraform removes the default pool. Distinguish per-zone limits from total pool limits. The cluster autoscaler considers unschedulable Pods and their requests. Check affinity, taints, Pod addresses and quota before raising limits.

Private nodes and control-plane reachability are separate decisions. Check external and internal IP access, DNS endpoint access, IAM and authorized networks independently. With Dataplane V2, enforcement is built in. Define policies and test permitted DNS and application flows plus a denied cross-namespace connection. A PDB limits voluntary evictions through the eviction API. It cannot prevent a zone loss, govern Deployment rolling updates or guarantee indefinite protection during a managed upgrade.

## 5. Workload identity, secrets and supply chain

Prefer Workload Identity Federation for GKE and scoped Google service accounts, with explicit Kubernetes service account mappings or direct principal grants as supported. Avoid exporting static service account keys. Use Artifact Registry, image digest pinning, Binary Authorization where justified, vulnerability scanning, SBOM/provenance verification and admission controls. Use Secret Manager runtime integration; do not place secret payloads into Terraform state, ConfigMaps, pod annotations or CI logs. Configure Kubernetes RBAC, namespace isolation, network policy, Pod Security Standards and least-privilege containers.

For Standard, enable the workload pool on the cluster and the GKE metadata server on each intended pool. Verify a permitted API call and a denied call from a Pod using the target Kubernetes service account. For an Artifact Registry pull failure, inspect the node service account, its repository access and scopes, or configured pull credentials. Granting the application identity more access may leave the pull failure unresolved. A digest fixes the content selected. Verify signatures and provenance independently.

## 6. Networking, ingress and application delivery

Choose external or internal Application Load Balancer, GKE Gateway API/Ingress, Cloud Armor, managed TLS certificates, Cloud DNS, health checks and backend policies based on the application. Confirm whether internal services must be private, where TLS terminates, and how traffic reaches the pods/VMs. Cloud NAT handles outbound translation, not inbound access. For database clients, test Cloud SQL private connectivity, DNS, TLS, IAM, connection pooling and maximum connections under HPA/MIG scaling.

## 7. Stateful dependencies and DBRE concerns

Prefer managed Cloud SQL/AlloyDB or approved stateful platform for databases rather than casually placing production PostgreSQL on ephemeral containers. Evaluate backup/PITR, HA, RPO/RTO, regional replication, storage IOPS, connection count, pooler sizing, failover and migration. For Redis/Memorystore, evaluate topology, network and failover. For GKE persistent volumes, understand CSI driver, disk zone affinity, snapshots, reclaim policy, StatefulSet ordering and data recovery. Terraform state does not back up application data.

**Cloud SQL session budget.** Assume direct connections, one pool per process and concurrent traffic from both fleets. Include any still-connected draining replicas in the overlap allowance. At peak, 20 Pods plus five overlapping Pods and six VMs plus three overlapping VMs give 34 replicas. Two processes per replica with eight sessions each need up to 544 sessions. Add 40 for other clients and reserve 60 for operations. The required budget is 644 of 650. One additional overlapping replica raises it to 660. Limit concurrency or reduce pool sizes and load-test before rollout. With a shared pooler, model backend sessions separately and measure queue time, retries and failover recovery.

## 8. Observability, SLOs and cost

Capture GKE control-plane/node/pod health, MIG autohealing, load-balancer latency and 5xx, Cloud NAT ports, DNS, CPU/memory saturation, restart/OOMKill, image pulls, cluster autoscaler events, Cloud SQL connections and latency. Use Cloud Logging, Cloud Monitoring, managed Prometheus/OpenTelemetry as appropriate. Define error-budget burn alerts, dashboards and synthetic probes. Budget for GKE management charges where applicable, VM/node SKUs, persistent disks, load balancers, NAT, logging ingestion and inter-zone/region egress.

## 9. Terraform module boundaries

~~~text
gcp-platform/
  foundations/             # projects, APIs, IAM, remote state
  network/                 # VPC, secondary ranges, NAT, DNS
  compute-mig/             # instance templates, MIG, health checks
  gke-cluster/             # control plane, private endpoints
  gke-node-pools/          # autoscaling, zones, upgrade policy
  application-ingress/     # LB/Gateway, TLS, Cloud Armor
  observability/           # metrics, logs, SLOs, budgets
  app-deployment/          # separate Kubernetes/Helm stage
~~~

Provider resources to review include `google_compute_instance_template`, `google_compute_region_instance_group_manager`, `google_compute_region_autoscaler`, `google_container_cluster`, `google_container_node_pool`, `google_compute_health_check`, `google_compute_backend_service`, `google_compute_url_map`, `google_compute_target_https_proxy`, `google_compute_global_forwarding_rule`, `google_monitoring_alert_policy`. Schema, features and version compatibility must be verified for the pinned provider.

## 10. Executable hands-on labs

### Lab A — Offline Terraform compute and GKE contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The initial plan check requires the Terraform 1.12.2 status fields and exact exercise inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-049"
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
printf '%s\n' terraform_data.{application,compute,gke,operations}_contract > expected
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

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an operations update and three no-ops. In a second exercise, increase max_pods to 21 to trigger the database budget violation. Change just the project number in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider, planned inputs and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Google Cloud compliance, effective access or recovery.

### Lab C — Optional reviewed GCP sandbox

The review sketch pins Google 6.50.0. It creates a template and a cluster with default pool removal. It omits a MIG, replacement node pools, workload manifests, ingress and monitoring. Supply a reviewed boot image, dedicated least-privilege node identity and non-overlapping control-plane range. Validate the isolated root, review the lock file and inspect replacement actions. Keep deletion protection enabled during operation. For approved disposal, review a separate change to turn protection off before planning deletion.

For a direct CLI profile, set EXPECTED_GCP_ACCOUNT, EXPECTED_GCP_PROJECT_ID and EXPECTED_GCP_PROJECT_NUMBER independently from the approved inventory. Run bash examples/gcp-compute-diagnostics.sh.example from the lab directory. Check credential overrides, Terraform ADC and backend identity separately.

1. Validate project ID/number, billing, APIs, quotas, service agents, WIF, VPC secondary ranges and organization policy.
2. Review `examples/google-compute-gke.tf.example` as a separate Terraform root; do not apply blindly.
3. Plan a private VM/instance template and a private-node GKE Standard cluster; verify exact provider version and GKE release availability.
4. Review identity, cost, quota, firewall, API endpoint access, node pool upgrade, logging and destruction/replacement actions.
5. With approvals, deploy only in a disposable project, test workload identity, private API access, image pulls, ingress, autoscaling, DB connectivity and rollback; capture evidence.

## 11. Production SRE/DBRE scenarios

| Incident | Symptom | Investigate | Recovery |
|---|---|---|---|
| VM/MIG unhealthy | 5xx and unhealthy backends | health checks, template, startup logs | rollback template, restore capacity |
| Regional VM quota exhausted | MIG scaling blocked | quota, SKU, zone capacity | rightsize/approved quota |
| GKE private endpoint inaccessible | kubectl timeout | authorized networks, DNS, routing | restore approved management path |
| GKE Pod IP exhaustion | Pending pods / CNI errors | subnet secondary ranges, density | expand via approved migration |
| ImagePullBackOff | app rollout blocked | Artifact Registry IAM, NAT, DNS | restore narrow access |
| Workload identity 403 | API access fails | token audience, KSA/GSA mapping | repair scoped trust |
| Node NotReady | availability drop | kubelet, disk, CNI, VM health | cordon/drain/recover safely |
| HPA ineffective | latency and CPU high | metrics server, requests, scaling limits | fix signals and capacity |
| PDB blocks upgrade | stuck node drain | PDB, replicas, disruption | safely restore headroom |
| Cloud SQL connections saturated | DB errors during scale-out | pool size, max connections | cap fan-out, pool, tune |
| Persistent disk zone mismatch | pod unschedulable | PV topology, node zones | migrate/restore data safely |
| Terraform cluster replacement | destructive plan | immutable fields/state drift | block apply, plan migration |

## 12. Troubleshooting commands

Use a separate shell with approved read-only credentials. Verify the selected kubeconfig server and CA against the cluster inventory before setting KUBE_CONTEXT. Restrict event output to authorized readers.

~~~bash
set -euo pipefail
: "${EXPECTED_GCP_PROJECT_ID:?}" "${CLUSTER:?}" "${LOCATION:?}" "${KUBE_CONTEXT:?}" "${NAMESPACE:?}"
bash infrastructure-as-code/labs/chapter-049/examples/gcp-compute-diagnostics.sh.example
gcloud container node-pools list --cluster="$CLUSTER" --location="$LOCATION" --project="$EXPECTED_GCP_PROJECT_ID"
gcloud compute health-checks list --project="$EXPECTED_GCP_PROJECT_ID"
gcloud compute backend-services list --project="$EXPECTED_GCP_PROJECT_ID"
kubectl --context="$KUBE_CONTEXT" -n "$NAMESPACE" get pods,hpa,pdb
kubectl --context="$KUBE_CONTEXT" -n "$NAMESPACE" get events --sort-by=.metadata.creationTimestamp
~~~

Use approved credentials, cluster contexts and namespaces. Never infer production cluster safety from a successful `kubectl get nodes` alone.

## 13. Production runbooks

**Pre-change:** validate project, cluster location/version, WIF, quotas, private network, node pool capacity, PDBs, backup/DR, change ticket and reviewed Terraform plan. Deny cluster/node pool replacement without migration.

**MIG rollout regression:** pause rollout, inspect backend health, revert instance template version, validate 5xx/latency and connection draining.

**GKE upgrade blocked:** check PDBs, resource headroom, maintenance policy and drain errors; restore safe replica count, reattempt under approved window.

**Workload identity outage:** inspect OIDC/STS and KSA/GSA binding, Cloud Audit Logs and application token use; restore narrow trust, no static-key fallback.

**DB saturation:** coordinate DBRE, measure pool fan-out, rate-limit/reduce app replicas if necessary, repair connection pooling and test read/write.

**Region/zone outage:** fail over stateless workloads and restore data-plane dependencies using tested procedures; measure actual RPO/RTO and service SLO recovery.

**Security event:** freeze changes, isolate affected identity/workload, preserve audit evidence, rotate exposed credentials and validate restored access.

## 14. Acceptance rubric (100 points)

| Gate | Points |
|---|---:|
| Compute Engine/MIG and capacity architecture | 20 |
| GKE networking, identity, security and lifecycle | 20 |
| Ingress, applications and DBRE dependencies | 20 |
| Terraform labs and automated negative tests | 15 |
| SRE/DBRE incidents, recovery and rollback | 15 |
| Observability, SLOs, FinOps and approvals | 10 |

Pass >=85/100 with zero critical failures: public cluster/node access, static keys, unapproved destructive change, absent database recovery, missing PDB/health checks or security approval. Publication is not live acceptance.

## 15. Cleanup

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

Review: How do MIG autohealing and autoscaling differ? Why does HPA not guarantee node capacity? Why can private GKE fail image pulls? What is the DBRE risk when application replicas increase? Why are PDBs necessary during upgrades?

> **Operational check.** A managed instance group can recreate unhealthy VMs. Use a conservative health check for autohealing to avoid needless replacements. [Autohealing](https://docs.cloud.google.com/compute/docs/instance-groups/autohealing-instances-in-migs).

## Official references

- [Autohealing](https://docs.cloud.google.com/compute/docs/instance-groups/autohealing-instances-in-migs)
- [Regional MIGs](https://docs.cloud.google.com/compute/docs/instance-groups/regional-migs)
- [GKE network isolation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/network-isolation)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Dataplane V2](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2)
- [Upgrade strategies](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies)
- [Cluster autoscaling](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler)
- [Image pull failures](https://docs.cloud.google.com/kubernetes-engine/docs/troubleshooting/image-pulls)
- [Cloud NAT](https://docs.cloud.google.com/nat/docs/overview)
- [Cloud SQL connections](https://docs.cloud.google.com/sql/docs/postgres/manage-connections)
- [Regional clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters)
- [Cluster access](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl)
- [Disruption budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Terraform JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Google cluster resource](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/container_cluster.html.markdown)
- [Instance template](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/compute_instance_template.html.markdown)
- [Node pools](https://github.com/hashicorp/terraform-provider-google/blob/v6.50.0/website/docs/r/container_node_pool.html.markdown)

[← 048](048-gcp-iam-cloud-kms-secret-manager-secure-infrastructure-terraform.md) · [Part 10](../README.md#part-10) · [Contents](../README.md) · [Lab 049](../labs/chapter-049/) · [050 →](050-gcp-stateful-data-storage-resilience-production-operations-capstone.md)
