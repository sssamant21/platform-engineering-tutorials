# Chapter 051 — Kubernetes Infrastructure as Code Foundations, Terraform Provider and Cluster Resource Management

[← 050](050-gcp-stateful-data-storage-resilience-production-operations-capstone.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 051](../labs/chapter-051/) · [052 →](052-kubernetes-namespaces-rbac-network-policies-multitenancy-terraform.md)

**Part 11 — Kubernetes and Helm | Chapter 051/120**  
**Audience:** SRE, DBRE, Kubernetes platform engineering, security and GitOps teams.  
**Prerequisites:** Chapters 001–035, Kubernetes administration, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash and an optional sandbox cluster.

Part 11 covers Kubernetes and Helm. This chapter introduces the bootstrap sequence and uses an offline contract to practice change review.

> **Safety:** Mandatory exercises are offline Terraform `terraform_data` contracts, not live Kubernetes changes. The example Kubernetes provider resources are review-only. Do not use `terraform apply` against production clusters or store Kubernetes Secrets in Terraform state. Policy fixtures attest to declared inputs, **not actual cluster security**.

## 1. Learning objectives

Understand Kubernetes as a declarative API, Terraform as a tool for planning and applying changes, and the operational boundary between cloud infrastructure, Kubernetes cluster configuration, application deployment, Helm and GitOps. Review Kubernetes provider authentication and Helm ownership, reason about namespaces, service accounts, RBAC, ConfigMaps, Secrets, resource quotas, network policy, deployments, StatefulSets, PV/PVC, CRDs, admission policy, server-side apply and drift. Build a repeatable, offline Terraform contract lab with negative policy tests, troubleshoot production SRE/DBRE incidents, and score an operational acceptance review.

## 2. Architecture and control-plane boundaries

| Stage | Owner and output | Proceed when |
|---|---|---|
| Cloud infrastructure | Infrastructure root creates the cluster, network and access path | The expected endpoint, identity and API readiness are verified |
| Bootstrap | Platform team installs required networking, DNS, storage and admission components | Required controllers are healthy and can serve requests |
| Tenant configuration | Separate Kubernetes root owns namespace metadata and quotas | Authorization, policy enforcement and capacity checks pass |
| Workload delivery | A designated Helm or GitOps owner manages each application | Readiness, traffic, data integrity and rollback tests pass |

Terraform reconciles during runs. Kubernetes controllers continue watching their resources between runs. For teardown, remove dependents while their APIs and controllers are available. Check finalizers, retained volumes and backups before removing a namespace or its cluster.

**Avoid circular bootstrap:** A Terraform root that creates a cluster and configures the Kubernetes provider using outputs unknown until apply can fail during provider initialization. Use separate states and CI stages. Wait for API health, CNI, CoreDNS, CSI and RBAC readiness before the Kubernetes stage. Separate **platform ownership** (cluster and shared policies) from **application ownership** (workload manifests). Do not allow Terraform and Argo CD/Flux to reconcile the same field or resource without an explicit handoff.

## 3. Terraform Kubernetes provider fundamentals

Before using the Kubernetes provider, verify the API endpoint and effective caller. Keep cluster provisioning in a separate root. The offline gate checks four unindexed terraform_data resources, five passing check results and the exact dependency fields that can remain unknown. These checks cover the pinned 1.12.2 exercise only.

The HashiCorp Kubernetes provider talks to the Kubernetes API using credentials and API discovery. Pin provider versions, validate compatibility, and supply an approved kubeconfig context or workload identity. Never rely on an implicit default context in CI. Authenticate with short-lived credentials; distinguish local workstation `kubectl` access from provider authentication. Keep remote state encrypted, access-controlled, locked and isolated by cluster/environment.

Resource examples include `kubernetes_namespace_v1`, `kubernetes_service_account_v1`, `kubernetes_role_v1`, `kubernetes_role_binding_v1`, `kubernetes_resource_quota_v1`, `kubernetes_limit_range_v1`, `kubernetes_network_policy_v1`, `kubernetes_deployment_v1`, `kubernetes_service_v1` and `kubernetes_manifest`. The manifest resource and CRD-backed types may require the CRD to exist **before** planning, so stage CRDs separately. Confirm current schema before applying.

For a custom resource, install the CRD first, verify its Established condition and discovery, and check conversion or admission webhooks. Then plan the custom resource with the target API reachable. A resource dependency alone cannot supply a schema missing during planning. Keep credentials available for refresh and teardown. Commit the reviewed provider lock file and protect plan files like state.

### Provider ownership and drift

Terraform plans against state and observed API objects; Kubernetes controllers can mutate defaulted fields, labels, annotations and replicas. HPA may change replicas while Terraform tries to enforce a fixed value. GitOps controllers can create oscillating drift if they own the same resource. Define field ownership, avoid broad `ignore_changes` that conceals security drift, and use an agreed change process for import, move, delete and replace. Do not use Terraform state as the only inventory or recovery mechanism.

With server-side apply, inspect managedFields before resolving a conflict. Confirm which client owns the affected path. For an HPA-managed Deployment, review transferring the replica field and test for a transient scale-down. Keep Terraform checks on security-sensitive attributes. Record the import address and live object UID, pause competing writers, and require a plan without replacement before resuming delivery.

## 4. Namespace isolation and multitenancy

Namespaces partition namespaced resources but are not security boundaries by themselves. Implement RBAC least privilege, namespace quotas, LimitRanges, network policy with CNI enforcement, Pod Security Admission (restricted where compatible), service-account token handling, resource requests/limits and per-team access. Kubernetes NetworkPolicy is generally additive and requires a supporting CNI; default-deny ingress **and** egress where appropriate, then allow DNS and required application/database paths explicitly. Test real connectivity.

| Control | Failure mode | Verification |
|---|---|---|
| RBAC | accidental cluster-admin grants | `kubectl auth can-i` as target identity |
| NetworkPolicy | default deny breaks DNS or DB | controlled egress probe |
| ResourceQuota | Pod creation rejected with HTTP 403 | `kubectl describe resourcequota` |
| LimitRange | unexpected defaults or rejected pods | admission errors and requests/limits |
| Pod Security | privileged workload rejected | admission audit/warn/enforce |
| Service account | default identity overprivileged | token/automount and role bindings |
| StorageClass/PVC | wrong zone, reclaim or expansion | PVC/PV/CSI events |

**Two different failures.** A request exceeding quota is rejected at admission with HTTP 403. A Deployment can exist while its ReplicaSet reports FailedCreate and no new Pod exists. Inspect the event message and quota usage. For an admitted Pending Pod, inspect scheduling events, node capacity, affinity and volume binding.

**Quota exercise.** The example allows two requested CPU cores, 4 GiB of requested memory and ten non-terminal Pods. At 500m CPU and 512 MiB per Pod, four Pods consume the CPU budget. A fifth identical Pod exceeds it even though memory and Pod count still fit. Include rollout surge and existing workloads. Supply explicit requests or check LimitRange defaults.

**Isolation exercise.** A RoleBinding can grant a ClusterRole within one namespace for namespaced resources. Review all bindings because RBAC grants add together. Inspect Secret read, workload creation and service account selection separately. For a connection between isolated Pods, both source egress and destination ingress must permit it. Test DNS over UDP and TCP, the exact database port and a forbidden cross-tenant path. Record CNI behavior and verify the destination service is healthy before interpreting a timeout.

## 5. Deployments, stateful workloads and reliability

Deployments manage stateless rollout, ReplicaSets and pod replacement. Use readiness, liveness and startup probes appropriately; an aggressive liveness probe can cause restart storms. Use immutable image digests, resource requests, topology spread, PDBs and controlled rollout strategy. StatefulSets provide stable identities and ordered operations but **not database replication or backups**. For PostgreSQL/MongoDB/Kafka on Kubernetes, prefer an approved operator with tested backup/restore, fencing, storage topology, security and DBRE procedures. PV reclaim policies and CSI snapshots must be reviewed; a disk snapshot alone may not be transaction-consistent.

HPA, VPA and cluster autoscaler solve different scaling problems. Coordinate HPA with connection pooling: `replicas × per-pod max connections` must stay under database headroom. For EKS/AKS/GKE, use workload identity rather than static cloud credentials in Secrets.

PDBs constrain voluntary evictions via the eviction API. Deployment rollout safety also requires suitable surge, unavailable replica limits and readiness checks. A failed readiness probe removes a Pod from normal service traffic. Repeated startup or liveness failures can trigger container restarts. Avoid a liveness check that restarts every replica during a shared database outage.

Budget connections for the maximum concurrent processes, including old revisions and draining replicas. For example, 12 Pods plus three overlapping Pods, two processes per Pod and eight sessions per process can use 240 connections. Add other clients and operational reserves before comparing with the database limit.

## 6. Helm and GitOps integration

Helm packages templated Kubernetes resources and tracks releases. Terraform's Helm provider can deploy a release, but upgrades and rollback semantics are not identical to Terraform state transitions. Separate platform Helm charts (CNI, CSI, ingress, cert-manager, monitoring) from app charts and CRDs. Prefer Argo CD/Flux for ongoing application reconciliation where the organization has GitOps operating standards. Avoid using Helm and Terraform to modify the same resource concurrently. Pin chart versions and image digests, review chart values, schema and hooks, and test uninstall behavior, especially for PVCs and CRDs.

Helm installs CRDs from a chart's crds directory before templates and skips existing definitions. Plan CRD upgrades and removal separately. Before rollback, check hooks, database migration compatibility and persistent data. Rolling back a release cannot reverse committed database writes.

## 7. Executable labs

Directory: `infrastructure-as-code/labs/chapter-051/`.

### Lab A — Offline namespace, RBAC, policy and operations contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The initial plan check requires the Terraform 1.12.2 status fields and exact exercise inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-051"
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
python3 "$lab/kubernetes_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{cluster,operations,tenant,workload}_contract > expected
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

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an operations update and three no-ops. Change just the namespace in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider, planned inputs and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Kubernetes compliance, effective access or recovery.

The offline exercise pins the sample dev and production identities separately. The synthetic production manifest uses app-prod. Change its namespace and matching state namespace together to simulate a wrong target. The gate must still deny it. The optional observer profile below is separate from those fictional environments.

### Lab C — Optional sandbox cluster

The example pins hashicorp/kubernetes 2.38.0 and manages only iac-review-sandbox and sandbox-quota. It labels the namespace for restricted Pod Security enforcement. Verify admission support and the version applied. The example omits RBAC grants, network policies, LimitRanges, workloads and persistent storage. Plan those independently before admitting tenants. Use a dedicated provisioning identity with reviewed cluster-scoped namespace permissions. The observer below lacks provisioning privileges by design.

1. Obtain an explicitly approved context and confirm cluster name, API server endpoint, namespace and service identity.
2. Inspect `examples/kubernetes-provider.tf.example`; use it as a **separate root**, never blindly apply.
3. Validate provider version, credentials, RBAC and namespace/quotas in a disposable cluster.
4. Test deny-by-default networking, DNS/DB exceptions, pod security admission, image digest, PDB and rolling deployment.
5. Observe and document actual behavior, rollback and cleanup.

### Lab D — Drift and ownership tabletop

Simulate HPA changing replicas, an admission webhook adding labels, Argo CD restoring a Deployment, a missing CRD and a Terraform delete/replace plan. Decide who owns each field; test safe import/handoff and deny destructive operations. Record approved remediation and an incident timeline.

## 8. Production SRE/DBRE incidents

| Incident | Signals | Investigation | Recovery |
|---|---|---|---|
| Wrong kubeconfig context | changes in unexpected cluster | provider context, audit logs | stop pipeline, contain and restore |
| RBAC denial | forbidden for this identity and verb | authorization response, roles, bindings | scoped role correction |
| CRD missing | manifest plan failure | CRD discovery and ordering | stage CRD installation |
| HPA/Terraform drift | perpetual replica diffs | field ownership, HPA | transfer ownership explicitly |
| NetworkPolicy outage | DNS/DB timeouts | CNI enforcement, policies, egress | restore minimal allowed flows |
| ResourceQuota exhaustion | 403 or ReplicaSet FailedCreate | admission message, quota, requests/limits | approve capacity change |
| Admission rejection | pods denied | PSA, policy webhooks | correct workload security |
| CrashLoopBackOff | restarts, 5xx | probes, OOM, config | rollback and tune |
| PVC zone mismatch | Pending StatefulSet | PV node affinity, CSI | safe reschedule/restore |
| DB connection storm | too many clients | replicas × pool size | throttle, pool and coordinate DBRE |
| Helm release stuck | pending upgrade | hooks, ownership, events | controlled rollback |
| Terraform delete plan | namespace/app deletion | state drift, provider diff | block and review |

## 9. Troubleshooting commands

For an existing sandbox, use a dedicated observer and a trusted, immutable kubeconfig with embedded CA data. Review any exec plugin and referenced files independently. Obtain an absolute file path, approved file SHA-256, context, HTTPS endpoint and authenticated username from trusted inventory. Export them using the variables below. Run from the repository root with a kubectl version supporting auth whoami. The script checks the explicit context instead of relying on the shell default.

~~~bash
set -euo pipefail
: "${KUBE_FILE:?}" "${EXPECTED_FILE_SHA256:?}" "${EXPECTED_KUBE_CONTEXT:?}" "${EXPECTED_SERVER:?}" "${EXPECTED_USER:?}"
export KUBE_FILE EXPECTED_FILE_SHA256 EXPECTED_KUBE_CONTEXT EXPECTED_SERVER EXPECTED_USER
bash infrastructure-as-code/labs/chapter-051/examples/kubernetes-readonly-preflight.sh.example
~~~

The observer needs API readiness access, self-review capabilities and quota listing in iac-review-sandbox. The script expects sandbox-quota to exist and rejects selected excessive permissions. A timeout or unsupported review API fails the check. An authorization probe cannot prove admission, connectivity, provider identity or the absence of other privileges. Check Terraform provider overrides separately. For further investigation, request scoped access to the affected controller events, quota usage and Pod status. Retrieve previous logs only for the identified restarted container under approved handling rules.

Use read-only access for initial diagnosis. Do not print Secret contents or token-bearing kubeconfig. Validate context before every mutating command.

## 10. Production runbooks

**Pre-change:** verify cluster identity, approved context, provider pinning, namespace ownership, RBAC, network policy, quotas, Pod Security, image digests, PDB, backup and DBRE sign-off. Reject unexpected destroy/replace.

**RBAC lockout:** preserve audit logs, verify impersonated effective permissions, use approved break-glass identity and restore least privilege.

**NetworkPolicy outage:** inspect CNI support, namespace labels, DNS and DB egress, test connectivity, restore narrowly scoped rules; do not leave broad allow-all in place.

**Stateful workload disruption:** stop unsafe rollout, assess PVC/CSI/zone and DB quorum, coordinate DBRE, restore from tested backup where required, validate writes.

**GitOps/Terraform conflict:** pause one controller under approval, identify source of truth, reconcile state and ownership, then resume safely.

**Cluster incident:** establish incident command, freeze changes, restore core DNS/CNI/CSI/identity, verify app health and data integrity, measure recovery and record postmortem.

## 11. Acceptance rubric (100 points)

| Domain | Points |
|---|---:|
| Kubernetes provider, state and bootstrap architecture | 20 |
| Namespace isolation, RBAC, policy and identity | 20 |
| Workload reliability, storage and DBRE controls | 20 |
| Terraform labs and automated negative policy tests | 15 |
| Production incidents, drift and recovery runbooks | 15 |
| Observability, FinOps, audit and approvals | 10 |

Pass **>=85/100 with zero critical failures**, including accidental production targeting, wildcard cluster-admin, missing default-deny where required, leaked Secrets, unapproved namespace deletion or untested stateful restore. Publication is **not** operational acceptance.

## 12. Cleanup and review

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

Review: Why split cluster bootstrap from Kubernetes provider? What changes when HPA and Terraform both own replicas? Why is a StatefulSet not a backup? What is the difference between Kubernetes NetworkPolicy and cloud firewall? Why should Helm/GitOps ownership be explicit?

> **Operational check.** ResourceQuota limits aggregate consumption in a namespace. Check quota headroom before a rollout. [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/).

## Official references

- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Limit ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [RBAC practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Network policy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Kubeconfig trust](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Identity checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_whoami/)
- [Server-side apply](https://kubernetes.io/docs/reference/using-api/server-side-apply/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [API readiness](https://kubernetes.io/docs/reference/using-api/health-checks/)
- [Persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Terraform Kubernetes tutorial](https://developer.hashicorp.com/terraform/tutorials/kubernetes/kubernetes-provider)
- [Plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Helm CRDs](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/)
- [Provider configuration](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/index.md)
- [Namespace resource](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/namespace_v1.md)
- [Quota resource](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/resource_quota_v1.md)

[← 050](050-gcp-stateful-data-storage-resilience-production-operations-capstone.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 051](../labs/chapter-051/) · [052 →](052-kubernetes-namespaces-rbac-network-policies-multitenancy-terraform.md)
