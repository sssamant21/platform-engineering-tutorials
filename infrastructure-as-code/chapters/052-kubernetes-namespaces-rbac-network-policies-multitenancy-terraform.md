# Chapter 052 — Kubernetes Namespaces, RBAC, Network Policies and Multitenancy with Terraform

[← 051](051-kubernetes-terraform-provider-cluster-bootstrap-resource-management.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 052](../labs/chapter-052/) · [053 →](053-kubernetes-workloads-statefulsets-storage-helm-releases-terraform.md)

**Part 11 — Kubernetes and Helm | Chapter 052/120**  
**Audience:** Platform engineers, Kubernetes administrators, SRE, DBRE and security engineers.  
**Prerequisites:** Chapter 051, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9 and Bash. Live exercises require an explicitly approved disposable Kubernetes cluster.

> **Evidence and safety:** The required Terraform lab uses only `terraform_data`, with no Kubernetes API or credentials. Optional `*.tf.example` manifests are review-only and must be validated separately. The policy gate checks declared evidence and a simplified plan fixture, **not actual Kubernetes admission, RBAC or network enforcement**. Never run the examples against production without approval.

## 1. Learning outcomes

Design tenant isolation using namespaces, Kubernetes RBAC, ServiceAccounts, NetworkPolicy, ResourceQuota, LimitRange and Pod Security Admission (PSA); implement Terraform ownership and safe dependency ordering; build negative automated policy tests; validate effective permissions and network flows in a sandbox; troubleshoot production SRE/DBRE incidents and execute an audited multitenancy runbook.

## 2. Enterprise reference architecture

| Boundary | Platform responsibility | Evidence |
|---|---|---|
| Cluster | Approve the API target, state location and provisioning identity | Check endpoint, identity and reviewed Terraform plan |
| Tenant namespace | Protect governance labels, quota, limits and Pod Security mode | Confirm workload admission and rejection cases |
| Workload identity | Scope each binding and credential to its purpose | Compare allowed and denied API requests |
| Data plane | Restrict traffic to required endpoints and ports | Verify permitted flows and negative controls with the installed CNI |
| Data lifecycle | Separate storage ownership from workload delivery | Verify backups, restore evidence and deletion controls |

**Threat model:** accidental cross-tenant reads, service-account privilege escalation, wildcard RBAC, namespace deletion, data exfiltration, unrestricted egress, DNS failures, noisy-neighbor resource exhaustion, insecure admission, leaked tokens and Terraform/GitOps ownership conflict. Namespaces alone do not isolate nodes, kernel or cluster-scoped resources. For strong adversarial tenant isolation, evaluate dedicated clusters or stronger runtime isolation.

## 3. Namespace and identity architecture

The sample permits DNS to matching CoreDNS pods and PostgreSQL traffic to one example IPv4 address from payments-client pods. Check the actual resolver, destination address and network plugin. Test both a permitted connection and a denied connection from the selected pods. A successful RBAC check says nothing about packet delivery.

Use a stable naming convention `<team>-<environment>`, e.g. `payments-prod`. Label namespaces with owner, environment, cost center and PSA mode; do not let tenants alter platform governance labels. Apply resource quotas and LimitRanges before workloads. Namespace deletion can delete **all namespaced objects** and cause data loss; treat deletion/replacement as a destructive change requiring incident-command approval.

Create a dedicated ServiceAccount per workload. Set `automount_service_account_token = false` when Kubernetes API access is unnecessary. Avoid static service-account tokens, long-lived cloud keys and the default ServiceAccount. Use EKS Pod Identity/IRSA, AKS Workload Identity or GKE Workload Identity Federation as applicable. Restrict access to Secrets, the pods/exec subresource and RoleBindings. Review the special verbs impersonate, escalate and bind separately. Pod-level token automount settings take precedence over ServiceAccount defaults. An explicit projected token can still provide API credentials.

## 4. RBAC policy design

RBAC grants permissions through Role/ClusterRole and RoleBinding/ClusterRoleBinding. A Role is namespaced; ClusterRole may describe namespaced permissions but ClusterRoleBinding can grant cluster-wide scope. Prefer RoleBinding scoped to a namespace, with precise API groups, resources and verbs. Kubernetes RBAC is additive: no explicit deny. The `*` wildcard can unintentionally include future resource types and subresources; avoid it.

~~~yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: app-reader
  namespace: payments-prod
rules:
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: app-reader-binding
  namespace: payments-prod
subjects:
  - kind: ServiceAccount
    name: app-observer
    namespace: payments-prod
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: app-reader
~~~

This production naming example grants deployment reads within payments-prod. A RoleBinding can name a ServiceAccount from another namespace. Its permissions apply in the binding namespace, so check both namespaces and the role reference. A RoleBinding to a ClusterRole grants only applicable namespaced rights there. Changing roleRef requires replacement of the binding. Review other bindings, group memberships and authorization mechanisms for additional access.

The optional sandbox uses payments-sandbox and an actual short-lived observer identity. If authorized impersonation is used separately, account for the subject's groups and compare with the real identity. An authorization result alone cannot establish admission or network reachability.

## 5. NetworkPolicy and CNI enforcement

NetworkPolicy is implemented by a supporting CNI; simply creating policy objects is not evidence of enforcement. Standard Kubernetes NetworkPolicy rules are additive. A namespace's default-deny ingress and egress policies should be followed by narrowly scoped DNS, application ingress and private database egress allowances. Egress DNS may need both UDP and TCP port 53 and the correct CoreDNS namespace/pod labels. Consider kube-dns NodeLocal DNSCache, service mesh, Cilium/Calico features and cloud firewalls separately.

~~~yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny
  namespace: payments-prod
spec:
  podSelector: {}
  policyTypes: ["Ingress", "Egress"]
~~~

For private PostgreSQL, validate actual destination IP/port and CNI behavior. IPBlock policies may interact with service NAT, external gateways and pod IP ranges. Avoid broad `0.0.0.0/0` exceptions. NetworkPolicy does not replace Kubernetes RBAC, TLS, database authentication or cloud network controls.

**Selector exercise.** This additional policy targets only payments-client Pods. The namespace and Pod selectors in one peer must both match. Moving them into separate list items would allow either match and expand access. Protect client labels with admission controls. A tenant able to create arbitrarily labeled Pods could otherwise acquire the same egress.

~~~yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: payments-client-egress
  namespace: payments-prod
spec:
  podSelector:
    matchLabels: {app: payments-client}
  policyTypes: [Egress]
  egress:
    - to:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: kube-system}
          podSelector:
            matchLabels: {k8s-app: kube-dns}
      ports:
        - {protocol: UDP, port: 53}
        - {protocol: TCP, port: 53}
    - to:
        - ipBlock: {cidr: 10.42.8.10/32}
      ports:
        - {protocol: TCP, port: 5432}
~~~

Treat the private address as a fictional external database endpoint. Verify routing, DNS topology, CNI translation order and destination ownership before use. Source egress and destination ingress must each permit the connection when isolated. Default deny cannot override another policy's allowance. No application ingress is opened here.

| Test from approved sandbox workloads | Expected observation |
|---|---|
| Selected client to actual DNS resolver | UDP and TCP queries both succeed |
| Selected client to approved database | TCP 5432 succeeds, then validate TLS and an authorized read |
| Unselected client to the same database | New connection blocked |
| Selected client to an unauthorized but healthy test endpoint | New connection blocked |
| Other tenant to a listening payments Pod | Ingress blocked |

Use an independent positive control for the listener, record CNI flow evidence and start fresh connections after policy propagation. A timeout alone cannot identify the cause.

## 6. Resource governance and Pod Security

ResourceQuota limits namespace aggregate requests, limits, object counts and PVC storage where configured. LimitRange sets defaults/min/max per container or PVC; quota and limit violations can reject admission with HTTP 403. A Deployment may exist while its ReplicaSet reports FailedCreate. If a Pod exists and is Pending, inspect scheduling events, capacity and storage binding separately. Choose requests from observed p95/p99 usage and HPA behavior, not arbitrary maximums. Apply Pod Security Admission `restricted` where workloads are compatible; use `warn` and `audit` before enforcement during migrations. PSA does not replace image provenance, policy engines, kernel isolation or runtime detection.

**Rollout calculation.** Assume a clean namespace and one container per Pod. The sandbox defaults requests to 250m CPU and 256 MiB memory. Eight Pods consume two CPU cores and 2 GiB of requests. The quota permits ten Pods and 4 GiB but only two requested cores. A ninth surge Pod needs 2.25 cores in total and fails admission. Seven steady replicas plus one surge fit. Include sidecars, admission defaults, existing workloads and terminating Pods when computing real headroom.

## 7. Terraform patterns and ownership

Use separate platform roots for cluster/bootstrap, shared add-ons and tenant resources. Pin `hashicorp/kubernetes` provider and explicit context, isolate state by cluster and environment, and avoid mixing cluster creation and Kubernetes API resources in the same initial plan. Terraform resource types include `kubernetes_namespace_v1`, `kubernetes_service_account_v1`, `kubernetes_role_v1`, `kubernetes_role_binding_v1`, `kubernetes_resource_quota_v1`, `kubernetes_limit_range_v1`, and `kubernetes_network_policy_v1`.

Never allow Terraform and Helm/Argo CD/Flux to control the same resource without explicit handoff. Do not put Kubernetes Secret values in Terraform state. Plan deletes and replacements must be reviewed independently of `prevent_destroy`, which can be removed with configuration changes.

## 8. Executable hands-on labs

Lab directory `infrastructure-as-code/labs/chapter-052/`.

### Lab 1 — Offline Terraform tenant contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The initial plan check requires the Terraform 1.12.2 status fields and exact exercise inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-052"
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
python3 "$lab/tenant_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{namespace,network,operations,rbac}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=dev.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Keep the session for cleanup.

### Lab 2 — Policy gate and negative tests

~~~bash
bash "$lab/run-preflight.sh"
~~~

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an operations update and three no-ops. Change just the namespace in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider, planned inputs and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Kubernetes compliance, effective access or recovery.

The four local contracts cover namespace governance, RBAC, networking and operations. The production fixture keeps the namespace name in namespace and the settings in namespace_controls. Its exact Role, subject, network and quota profile is intentionally narrow. Only the three workload sizing inputs vary within the fixed budget. The offline checks do not parse arbitrary Kubernetes manifests or provider plans.

### Lab 3 — Optional sandbox integration

1. Review the separate examples/kubernetes-tenancy.tf.example root with provider 2.38.0. Verify the disposable cluster, provider credentials, lock file, namespace ownership and actual DNS and database endpoints. Production names in the YAML are illustrative.
2. Inspect the eight resources. Gate workload admission until the namespace labels, quotas, LimitRange, ServiceAccount, RBAC and both policies are established and verified. Terraform references establish object dependencies but cannot prove CNI enforcement.
3. Run the observer checks in Section 10. Use a separate approved workload for network testing. The observer has no automatic API token mount or general egress. The example includes no application, API egress exception or inbound allow rule.
4. Verify restricted Pod admission with compliant and rejected test cases. Check quota failure events and rollout recovery. Record the flow matrix and test a fresh connection after each policy change.
5. Inventory namespaced objects, persistent storage, backups and external dependencies before authorized teardown. Keep namespace destruction protection in place until a separate cleanup review.

### Lab 4 — Offline isolation failure tests

Change one field at a time in private copies of fixtures/tenant-safe.json. Pair each with fixtures/plan-safe.json and the original policy. Run python3 tenant_gate.py with those three paths in that order. Expect exit 1 for each mutation and exit 0 after reverting it. Do not apply weakened policies to a cluster.

| Mutation | Expected reason for rejection |
|---|---|
| Replace rbac.verbs with a wildcard list | Excessive API grant |
| Change rbac.subject_namespace to orders-prod | Cross-tenant principal |
| Set rbac.subject to default | Shared identity |
| Change network.db_cidr to 0.0.0.0/0 | Broad database access |
| Remove TCP/53 from network.dns_ports | Missing resolver transport |
| Set namespace_controls.peak_pods to 9 | CPU quota exceeded |
| Pair the original manifest with fixtures/plan-destructive.json | Replacement denied |

## 9. Production SRE/DBRE scenarios

| Scenario | Detection | Diagnosis | Recovery |
|---|---|---|---|
| Cross-tenant RBAC exposure | audit reads from wrong namespace | RoleBinding subjects and effective rights | revoke scoped grant, audit access |
| Cluster-admin wildcard | privilege escalation alert | ClusterRole/ClusterRoleBinding | revoke and rotate affected credentials |
| Default-deny breaks DNS | DNS timeouts, app 5xx | egress to CoreDNS UDP/TCP 53 | allow minimal DNS traffic |
| Database access blocked | connection timeouts | policy, service NAT, private CIDR, TLS | scoped DB egress and validation |
| Quota exhausted | HTTP 403, ReplicaSet FailedCreate | ResourceQuota, requests/limits | approve quota/capacity changes |
| Noisy neighbor | CPU throttling, p99 latency | requests, limits, node contention | rightsize, topology, capacity |
| PSA rejects Pod creation | forbidden admission | restricted profile violations | correct pod security context |
| Secret leaked into state | audit finding | Terraform state history | revoke secret, secure state, rotate |
| Namespace delete in plan | planned delete/replace | state drift, ownership | block, restore config, incident review |
| GitOps and Terraform conflict | perpetual drift | managed fields and controller logs | transfer ownership, reconcile |
| Stateful pod eviction | database unavailable | PDB, PV affinity, quorum | halt rollout, DBRE recovery |
| ServiceAccount token abuse | anomalous API calls | audit logs, bound roles | revoke, reduce token exposure |

## 10. Troubleshooting commands

Use the approved immutable kubeconfig for system:serviceaccount:payments-sandbox:app-observer with a short-lived credential, trusted embedded CA and reviewed authentication plugins. Obtain the absolute path, file digest, context and HTTPS server independently from trusted inventory. Run from the repository root with a kubectl version supporting auth whoami. The observer needs access to API readiness and self-review endpoints. Investigate any missing prerequisite separately.

~~~bash
set -euo pipefail
: "${KUBE_FILE:?}" "${EXPECTED_FILE_SHA256:?}" "${EXPECTED_KUBE_CONTEXT:?}" "${EXPECTED_SERVER:?}"
export KUBE_FILE EXPECTED_FILE_SHA256 EXPECTED_KUBE_CONTEXT EXPECTED_SERVER
export EXPECTED_USER=system:serviceaccount:payments-sandbox:app-observer
bash infrastructure-as-code/labs/chapter-052/examples/kubernetes-tenant-diagnostics.sh.example
~~~

Require get, list and watch for deployments in payments-sandbox and reject the same actions in orders-sandbox. Expect Secret reads and selected mutation permissions to be denied. An API failure or empty response cannot count as a denial. For further investigation use an authorized platform identity to inspect bindings, additive policies, quota usage, events and volume ownership.

Avoid dumping Secrets, access tokens or production kubeconfig contents. Validate current context before any mutation.

## 11. Production runbooks

**Pre-change:** verify cluster and namespace, tenant owner, state location, service identity, RBAC diff, policy enforcement, quotas, PSA, network flow matrix, backups, change ticket and Security/DBRE approval. Block delete/replace.

**RBAC exposure:** freeze access changes, capture audit events, identify affected principals/resources, remove offending binding, revoke credentials, validate effective permissions and notify incident command.

**NetworkPolicy outage:** inspect CNI enforcement and DNS/DB allow rules, use approved connectivity probes, restore minimum flows and validate SLOs. Never leave an allow-all emergency policy untracked.

**Quota exhaustion:** assess namespace utilization and application requests, verify cluster capacity and fair-share policy, adjust only with owner approval, observe Pending pods and p95 latency.

**Stateful disruption:** check PDBs, PVC topology, database quorum, replication and backup. Coordinate DBRE before any eviction, PVC deletion or namespace cleanup.

**Drift and rollback:** identify Terraform/GitOps ownership, halt competing reconciler under approval, restore reviewed configuration and reconcile live objects, run a reviewed plan, validate audit logs and tenant isolation.

## 12. 100-point operational assessment

| Area | Points | Evidence |
|---|---:|---|
| Tenant architecture and isolation design | 20 | diagrams and threat model |
| RBAC and service-account least privilege | 20 | effective permission tests |
| NetworkPolicy, DNS, DB connectivity and PSA | 20 | actual enforcement probes |
| Terraform contracts and automated negative tests | 15 | test output and reviewed plan |
| SRE/DBRE incident drills and recovery | 15 | timeline and runbooks |
| Monitoring, FinOps, audit and approvals | 10 | SLO/cost/sign-off |

**Pass:** >=85/100 with zero critical failures: no wildcard cluster-admin, exposed Secret, public/broad tenant access, unapproved namespace deletion or missing stateful recovery evidence. Authored tests alone do not count as executed evidence.

## 13. Cleanup and chapter review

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

Questions: Why is namespace isolation insufficient by itself? Why is Kubernetes RBAC additive? What breaks when default-deny egress omits DNS? How does quota exhaustion affect a rollout? Why does Terraform state need a separate security review?

> **Operational check.** When both directions are isolated, source egress and destination ingress policies must both allow the connection. [Network policy](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

## Official references

- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Limit ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [RBAC practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Network policy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Kubeconfig trust](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Identity checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_whoami/)
- [RBAC authorization](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [ServiceAccount tokens](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/)
- [Cluster networking](https://kubernetes.io/docs/concepts/cluster-administration/networking/)
- [API readiness](https://kubernetes.io/docs/reference/using-api/health-checks/)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Provider configuration](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/index.md)
- [Namespace](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/namespace_v1.md)
- [Quota](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/resource_quota_v1.md)
- [LimitRange](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/limit_range_v1.md)
- [NetworkPolicy](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/network_policy_v1.md)
- [Role](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/role_v1.md)
- [RoleBinding](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/role_binding_v1.md)
- [ServiceAccount](https://github.com/hashicorp/terraform-provider-kubernetes/blob/v2.38.0/docs/resources/service_account_v1.md)

[← 051](051-kubernetes-terraform-provider-cluster-bootstrap-resource-management.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 052](../labs/chapter-052/) · [053 →](053-kubernetes-workloads-statefulsets-storage-helm-releases-terraform.md)
