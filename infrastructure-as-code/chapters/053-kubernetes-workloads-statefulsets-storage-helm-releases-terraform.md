# Chapter 053 — Kubernetes Workloads, StatefulSets, Storage and Helm Releases with Terraform

[← 052](052-kubernetes-namespaces-rbac-network-policies-multitenancy-terraform.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 053](../labs/chapter-053/) · [054 →](054-kubernetes-helm-provider-chart-lifecycle-gitops-policy-automation-terraform.md)

**Part 11 — Kubernetes and Helm | Chapter 053/120**  
**Audience:** SRE, DBRE, platform engineering, application delivery and security.  
**Prerequisites:** Chapters 051–052, Bash, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9 and an optional approved disposable Kubernetes cluster.

> **Execution boundary:** The mandatory lab uses `terraform_data` only: no Kubernetes or Helm provider, cloud credentials, real deployments, databases, PVCs or Secrets. The separate provider examples are review-only. The Python gate checks declared evidence and simplified plan actions; it does **not** verify actual cluster security, real Helm plan semantics or a backup restore. Never run destructive Helm uninstall, StatefulSet or PVC operations against production without DBRE approval.

## 1. Outcomes and production case

Provision and operate Kubernetes Deployments, DaemonSets, Jobs, CronJobs, StatefulSets, Services, ConfigMaps, persistent storage and Helm releases with Terraform while preserving cluster safety, GitOps ownership, application availability and data durability. Model rollouts, scheduling, health probes, PodDisruptionBudgets (PDBs), autoscaling, CSI storage, snapshots, backup, Helm dependencies, chart provenance and rollback.

**Case:** An API Deployment calls PostgreSQL operated by an approved database operator on GKE/EKS/AKS. Prometheus and ingress controllers are installed via pinned Helm charts. A maintenance window must upgrade the application without exceeding its error budget or losing database writes. Recovery objective examples (RPO <=15 min, RTO <=60 min) are design targets, not demonstrated results.

## 2. Reference architecture

| Stage | Output | Required check |
|---|---|---|
| Cluster | Reachable API and scoped identities | Verify endpoint, identity and state isolation |
| Platform | CRDs, operators, CSI and monitoring | Verify discovery, webhook readiness and driver support |
| Tenant | Namespace controls and application identity | Test admission, quota and permitted network flows |
| Application | Deployment, Service and disruption budget | Check ready endpoints, latency, error rate and drain behavior |
| Data | Durable claims, database backup and archived logs | Prove isolated recovery and verify committed transactions |

**Ownership rule:** Terraform, Helm, Argo CD/Flux and Kubernetes controllers must not concurrently own the same resource or field without a documented boundary. Prefer separate cluster, platform add-on and app roots; bootstrap CRDs before custom resources; verify admission and cluster readiness before deploying workloads.

## 3. Kubernetes workload primitives

The Service maps port 80 to 8080 on pods labeled app=web. With two healthy replicas and minAvailable set to one, the example can normally tolerate one voluntary eviction. If one replica is already unavailable, check disruptionsAllowed before draining. The separate Helm ConfigMap records a release marker and provides no evidence of application health.

| Kind | Desired behavior | Operations caution |
|---|---|---|
| Deployment | stateless replicas, rolling updates | readiness, surge/unavailable, HPA field ownership |
| StatefulSet | stable pod identity, ordinal, volume claim templates | not a replication, failover or backup system |
| DaemonSet | one pod per eligible node | taints, tolerations, privileged agents |
| Job | run to completion | retries, idempotency, backoff, deadlines |
| CronJob | scheduled Jobs | concurrency policy, missed schedules, time zone |
| Service | stable virtual endpoint | endpoints, DNS, network policy, selectors |
| PDB | limit voluntary disruptions | does not protect from involuntary failures |
| HPA | adjust replicas from metrics | database connection fan-out and capacity |
| Helm release | package/versioned deployment | hooks, CRDs, drift and uninstall hazards |

**Probes:** Startup delays liveness/readiness until initialization completes. Readiness controls traffic eligibility; liveness restarts unhealthy containers. A liveness probe checking a downstream database can amplify a database outage into a restart storm. Tune termination grace and graceful shutdown to drain connections.

**Availability:** Use topology spread constraints, node affinity, requests/limits, disruption budgets and rollout strategy. PDBs can block voluntary drains when replicas are unhealthy; do not force eviction of quorum-bearing database pods without an operator-approved procedure.

A PDB limits voluntary evictions through the eviction API. A Deployment rolling update follows its rollout strategy. With two replicas, zero unavailable and one surge, reserve capacity for a third Pod plus any terminating Pods. A failed readiness check can stall the rollout. A progress deadline reports failure without automatically restoring the prior image. For a CronJob, concurrencyPolicy applies only to Jobs from that CronJob. Make repeated execution safe.

**Database budget exercise.** For the synthetic production workload allow ten HPA replicas, two surge Pods and two draining Pods still holding connections. Two processes per Pod with eight sessions each give 224 sessions. Reserve another 60 for operations and other clients. The total is 284 of 300. A third draining Pod reaches 300 and a fourth exceeds the budget. Use measured overlap, include Jobs and sidecars, and check backend sessions separately when using a shared pooler. The fixed two-replica sandbox is a different workload.

## 4. StatefulSets and database reliability

StatefulSets provide stable DNS identities and persistent claims, not synchronous replication or automatic backups. For PostgreSQL, MongoDB, Kafka, Redis and Elasticsearch, prefer vetted operators and documented data consistency semantics. Review the following controls.

- Replica quorum, leader election and fencing; zone failure and split-brain risks.
- PV reclaim policy (`Delete` vs `Retain`), dynamic provisioning, StorageClass expansion and topology.
- CSI driver and snapshot-controller prerequisites; `VolumeSnapshotClass` and snapshot deletion policy.
- Transaction-consistent backups (e.g. PostgreSQL WAL plus base backup), tested restore, encryption and retention.
- Database connection pools during Deployment HPA surges; backpressure, retries and failover.
- Snapshot restore in an isolated namespace/cluster before cutover; test RPO/RTO with application writes.

**Important:** `WaitForFirstConsumer` helps bind zonal volumes as part of scheduling a consuming Pod, but does not make a volume multi-zone. A CSI snapshot may not be application-consistent without database-aware coordination.

### StatefulSet retention review

The governing headless Service supplies the network domain. Each ordinal can have its own claim from volumeClaimTemplates. Under the default OrderedReady behavior, a broken update can block progress. After reverting the Pod template, affected Pods may still need controlled recreation. Verify leader fencing, replica health and quorum with the operator before any intervention.

This fragment belongs under a StatefulSet spec. It is a review example and has no standalone apply step.

~~~yaml
serviceName: db-headless
persistentVolumeClaimRetentionPolicy:
  whenDeleted: Retain
  whenScaled: Retain
volumeClaimTemplates:
  - metadata:
      name: data
    spec:
      accessModes: [ReadWriteOnce]
      storageClassName: reviewed-zonal
      resources:
        requests:
          storage: 20Gi
~~~

Verify retention field support on the target API. Inspect three independent decisions.

| Event | Check |
|---|---|
| StatefulSet deleted or scaled down | Inspect whenDeleted and whenScaled for template-generated PVCs. Retaining claims does not protect them from explicit deletion or namespace removal. |
| PVC deleted | Inspect the actual PV reclaim policy. Delete can remove backing storage. Retain leaves manual recovery and cleanup work. |
| VolumeSnapshot deleted | Inspect the VolumeSnapshotContent deletion policy and confirm the underlying snapshot is still recoverable. |

ReadWriteOnce permits read-write mounting by one node and may allow multiple Pods on that node. Never rely on it for database fencing. With WaitForFirstConsumer use scheduler-aware placement constraints. Direct nodeName assignment bypasses scheduling and can leave a claim pending.

For PostgreSQL, restore a verified base backup with the required continuous WAL archive to an isolated target. Verify timeline and recovery point, compare committed markers against an independent ledger, check schema and application transactions, and reconcile changes before approved cutover. Measure the gap to the last contiguous recovered commit and the full outage through application verification. Missing evidence leaves recovery unverified.

## 5. Helm provider lifecycle and supply-chain controls

Pin `hashicorp/helm`, chart repository, chart version and container image digests. Inspect values, CRDs, hooks, permissions and service accounts. Helm chart upgrades can change resources in place, and Helm rollback does not undo external database migrations or lost data. Use atomic upgrades and timeouts where appropriate; test `cleanup_on_fail` and `wait` behavior against the pinned provider version. Do not assume every chart supports `rollback` the same way.

**Secret handling:** Helm values and Terraform state can contain sensitive values even when marked sensitive in output. Do not put database passwords, TLS private keys or Secret payloads in Terraform state. Prefer External Secrets/CSI Secrets Store or approved secret injection with workload identity. Audit chart templates for ClusterRoleBindings, hostPath, privileged pods and broad network permissions.

**CRD ordering:** Installing a CRD and immediately planning `kubernetes_manifest` resources depending on that CRD in the same initial plan may fail API discovery. Split CRD installation and CR creation into separate applies/stages, with readiness checks.

The sandbox pins Kubernetes provider 2.38.0 and Helm provider 2.17.0. Keep the Helm 2.x provider block syntax with that pin. Review provider upgrades independently from Helm CLI changes. Atomic installation can purge a failed release and an atomic upgrade can attempt rollback. cleanup_on_fail can delete newly created resources from a failed upgrade. Neither provides database recovery. Review Job completion, hook cleanup and timeouts separately. Helm skips existing CRDs in the crds directory and does not handle their upgrade or removal through the normal chart lifecycle.

The local chart creates one non-sensitive ConfigMap. Its version check cannot prove chart integrity. Review the entire chart at a pinned commit. For remote packages verify the publisher and signed provenance or approved immutable artifact before promotion.

## 6. Terraform root and state architecture

~~~text
iac/
  cluster/              # cloud cluster, network, IAM
  platform-addons/      # CSI, CNI, DNS, ingress, cert-manager
  tenant-policy/        # namespace, RBAC, quota, PSA, NetworkPolicy
  app-workloads/        # Deployments, Services, Jobs, HPA, PDB
  data-operators/       # vetted DB operator, CRDs and backups
  dr-validation/        # isolated restore and SLO evidence
~~~

Use explicit kubeconfig context and short-lived identity. Do not bootstrap a new cluster and initialize the Kubernetes provider from unknown cluster outputs in the same initial plan. Keep state encrypted, locked and segregated by environment. Review `terraform plan` delete/replace actions independently of `prevent_destroy` (which can be removed with configuration changes). Import existing resources under a documented ownership transfer, not an accidental double-controller takeover.

## 7. Executable labs

Files: `infrastructure-as-code/labs/chapter-053/`.

### Lab A — Offline Terraform workload, storage, Helm and operations contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The initial plan check requires the Terraform 1.12.2 status fields and exact exercise inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-053"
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
python3 "$lab/workload_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{helm,operations,storage,workload}_contract > expected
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

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an Helm contract update and three no-ops. Change just the namespace in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider, planned inputs and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Kubernetes compliance, effective access or recovery.

### Lab C — Offline Helm rendering and optional sandbox

For the optional local check use Helm CLI 3.18.6 from the same shell as Lab A. The chart has no external dependencies. Confirm a single review-marker ConfigMap in iac-helm-sandbox and a failed render for the disallowed stage.

~~~bash
chart="$lab/examples/review-chart"
helm lint --strict "$chart"
helm template review "$chart" --namespace iac-helm-sandbox > "$work/marker.yaml"
cat "$work/marker.yaml"
if helm template review "$chart" --namespace iac-helm-sandbox --set-string stage=prod > /dev/null 2>"$work/negative.log"; then
  echo "Unexpected stage acceptance" >&2
  exit 1
fi
grep -F 'The stage must be sandbox' "$work/negative.log"
~~~

1. For an authorized disposable cluster, copy examples/kubernetes-helm.tf.example to main.tf in a separate root alongside the review-chart directory. Review both provider targets, locks and credentials. Never mix this root with the offline state.
2. Confirm scoped RBAC, admission, quota and network policies. This example creates a restricted namespace but omits its network policies and quotas. Stage those controls before workloads. No database or persistent volume is provisioned.
3. Supply a verified image digest for a numeric non-root app serving /live and /ready on port 8080. Verify SIGTERM draining within 30 seconds. The format check cannot verify image contents or signatures.
4. Inspect the Deployment, dedicated ServiceAccount, Service port 80 to target 8080, PDB and separate Helm marker. Confirm all selectors match. Test healthy endpoints, a failed readiness check and a compatible rollback. Capture latency and errors.
5. Test database recovery separately with disposable data and the approved operator. Preserve storage until restore evidence and cleanup scope are reviewed.

### Lab D — Failure simulations

Use private fixture copies. In separate runs change storage.whenScaled to Delete, helm.version to a wildcard, workload.draining to 4 or storage.loss_seconds to 901. Pair each with the safe plan and unchanged policy. Expect exit 1. The fixture checks a fixed synthetic profile, including a fictional image digest. It never verifies a live backup.

Use a tabletop for PV loss, zone mismatch, failed snapshot recovery and competing controllers. Record the stop condition, owner, evidence and recovery decision. Never delete a real PV to demonstrate the failure.

## 8. Production SRE/DBRE troubleshooting matrix

| Incident | Signals | Triage | Safe remediation |
|---|---|---|---|
| Rollout stalls | unavailable replicas, 5xx | `kubectl rollout status`, events, probes | fix readiness, rollback |
| CrashLoopBackOff | restart spikes | logs, OOMKilled, liveness | correct probe, resources |
| HPA overwhelms database | too many connections | pods × pool, DB max connections | cap pools, backpressure |
| StatefulSet pod Pending | PVC Pending | CSI, topology, StorageClass | align zone/capacity |
| Volume attach conflict | Multi-Attach errors | PV affinity, old pod attachment | coordinate detach safely |
| Snapshot unusable | restore fails | CSI and WAL consistency | database-aware restore |
| PDB blocks drain | cannot evict | healthy replicas and quorum | restore availability first |
| Helm upgrade stuck | pending-upgrade | hooks, chart diff, API events | controlled release recovery |
| Helm CRD missing | no matches for kind | CRD API discovery | stage CRD installation |
| Terraform/Helm/GitOps drift | perpetual plan diffs | resource ownership | handoff and reconcile |
| PVC deletion planned | delete/replace | state and reclaim policy | block, preserve data |
| Secret in Helm values | state exposure | state access, values audit | revoke/rotate and migrate |

## 9. Diagnostic commands

In a separate shell at the repository root, obtain an approved immutable kubeconfig with embedded CA, its independently recorded digest, the API endpoint, context and observer identity. Review external authentication plugins. Use a kubectl client supporting auth whoami. The observer needs readiness and self-review access plus scoped reads in iac-helm-sandbox. A stalled rollout stops the script.

~~~bash
set -euo pipefail
: "${KUBE_FILE:?}" "${EXPECTED_FILE_SHA256:?}" "${EXPECTED_KUBE_CONTEXT:?}" "${EXPECTED_SERVER:?}" "${EXPECTED_USER:?}"
export KUBE_FILE EXPECTED_FILE_SHA256 EXPECTED_KUBE_CONTEXT EXPECTED_SERVER EXPECTED_USER
bash infrastructure-as-code/labs/chapter-053/examples/kubernetes-readonly-diagnostics.sh.example
~~~

The script lists EndpointSlice names. Inspect readiness and serving conditions separately. Request an authorized storage review for cluster-scoped PV, StorageClass and snapshot content. Use a separate release-reader session for Helm history. Helm release metadata can require Secret access. Avoid granting the workload observer broad Secret permissions.

Snapshot CRDs and commands may be unavailable unless the CSI snapshot controller is installed. Never dump Kubernetes Secret values, kubeconfig tokens, database credentials or sensitive Terraform state into tickets.

## 10. Production runbooks

**Pre-change:** verify cluster/context, chart and provider pins, image digests, RBAC, quota, PDB, probes, state backup, DBRE restore point, maintenance ticket and rollback. Deny unexpected StatefulSet/PVC deletion.

**Deployment failure:** inspect rollout, endpoints, events and probes; revert immutable image digest, validate p95 latency and error budget. Do not roll back a schema migration without DBRE compatibility review.

**Database connection storm:** quantify HPA scale × pool size; cap connection fan-out, reduce retry storms, enable backpressure, validate transaction success.

**CSI/PVC incident:** preserve PVC and PV, inspect StorageClass/reclaim policy/topology and snapshot status, restore only under DBRE change control, validate consistency and application access.

**Helm failure:** inspect release history, hooks and CRDs, pause competing GitOps reconciliation if approved, roll back compatible release and revalidate resources; do not uninstall a stateful release blindly.

**Regional or data-loss DR:** freeze unsafe writes, locate last-known-good WAL/backup, restore isolated database, validate integrity, cut over application and measure actual RPO/RTO.

## 11. 100-point operational assessment

| Domain | Points | Required evidence |
|---|---:|---|
| Workload topology, rollout and probes | 20 | rollout test and availability |
| Stateful storage, backups and DBRE recovery | 25 | isolated restore, integrity and RPO/RTO |
| Helm chart, CRD, identity and supply chain | 20 | chart review, release rollback |
| Terraform contracts and negative policy tests | 15 | executed test logs and plan |
| Incident drills, observability and SLOs | 10 | incident timeline and metrics |
| Change, FinOps and security approval | 10 | ticket, cost, sign-off |
| **Total** | **100** | |

**Pass >=85/100 with zero critical failures:** no missing database restore, unapproved PVC deletion, privileged chart, leaked secret, uncontrolled Helm uninstall or missed mandatory RPO/RTO. Publication and authored tests are **not** acceptance evidence.

### Offline cleanup

Return to the Lab A shell. Verify the disposable local inventory.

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

## 12. Review questions and next chapter

How does StatefulSet identity differ from data replication? Why is a CSI snapshot not always transaction-consistent? When can PDBs block maintenance? Why can Helm rollback fail to reverse database changes? Why must Terraform and GitOps ownership be explicit?

> **Operational check.** StatefulSet volume claims are retained by default. Inspect retention settings before scaling down or deleting the workload. [StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/).

## Official references

- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [Persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Storage classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
- [CronJobs](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)
- [Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Helm CRDs](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/)
- [Chart hooks](https://helm.sh/docs/topics/charts_hooks/)
- [Provenance](https://helm.sh/docs/topics/provenance/)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [PostgreSQL recovery](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [Deployment resource](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/deployment_v1.md)
- [Service resource](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/service_v1.md)
- [Disruption budget resource](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/pod_disruption_budget_v1.md)
- [Namespace resource](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/namespace_v1.md)
- [Kubernetes provider](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/index.md)
- [Helm provider](https://github.com/hashicorp/terraform-provider-helm/blob/v2.17.0/docs/index.md)
- [Helm release](https://github.com/hashicorp/terraform-provider-helm/blob/v2.17.0/docs/resources/release.md)

[← 052](052-kubernetes-namespaces-rbac-network-policies-multitenancy-terraform.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 053](../labs/chapter-053/) · [054 →](054-kubernetes-helm-provider-chart-lifecycle-gitops-policy-automation-terraform.md)
