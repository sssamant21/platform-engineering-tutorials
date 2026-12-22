# Chapter 007 — OpenShift Projects, ResourceQuotas, LimitRanges and Multitenancy

**Audience:** OpenShift platform administrators, SREs, application engineers and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 007](../labs/007-project-quota-and-limitrange-audit.md) · [Runbook](../runbooks/project-quota-limitrange-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites

Understand project governance, the difference between ResourceQuota and LimitRange, how admission affects workload creation, and why project membership does not by itself establish tenant isolation. Requires a compatible `oc` CLI, an authorized read-only cluster/project account, and optionally a separately approved disposable non-production project. Confirm exact cluster version, target, and RBAC before every exercise.

Review the [existing Kubernetes namespace chapter](../../kubernetes/chapters/012-namespaces-labels-and-annotations.md) for generic namespace concepts; this chapter concentrates on OpenShift project operations and governance.

## 1. OpenShift project governance

An OpenShift **Project** is a Kubernetes namespace exposed with OpenShift project metadata and management workflows. Project requests and templates can standardize annotations, labels and policy defaults. Not all users can create projects; organizations may disable self-service project creation.

A production project should have a named application owner, cost center, environment classification, support contact, data classification, SLO, access review schedule, approved image sources, and retention/backup responsibility. Project labels are useful for inventory, but labels alone do not enforce network or data security.

| Control | What it limits | What it does **not** guarantee |
| --- | --- | --- |
| `ResourceQuota` | Aggregate namespace consumption/counts and selected quota-scoped resources | Fair scheduling, CPU throttling or security isolation |
| `ClusterResourceQuota` | Aggregate consumption across projects selected by labels or annotations | Capacity reservation or tenant isolation |
| `LimitRange` | Per-container/pod/PVC min/max and defaults, depending on configured type | Aggregate namespace consumption |
| RBAC | Who may perform API actions | Network separation between tenants |
| SCC | Allowed pod security context at admission | Complete runtime/data isolation |
| NetworkPolicy | Permitted network flows for selected pods | Access to the Kubernetes API or storage data |
| Storage/RBAC policy | Access and provisioning controls | Application-level authorization |

A `LimitRange` default may be injected into new pods at admission; existing pods are not retroactively changed. Quota counts depend on API resource type, and resource-quota usage is admission-controlled rather than a historical capacity forecast.

OpenShift-specific multi-project quotas can be inspected through `AppliedClusterResourceQuota` in a selected project; a cluster-level `ClusterResourceQuota` can be viewed by authorized platform owners. An empty namespace ResourceQuota inventory does not exclude a shared quota. Avoid using highly privileged system projects as tenant sandboxes, and never set reserved `openshift.io/run-level` labels.

## 2. Safe read-only project inventory

Replace all placeholders; do not type literal angle brackets into PowerShell or Bash.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use the [project-only selected-field pairs in Lab 007](../labs/007-project-quota-and-limitrange-audit.md#selected-field-evidence-pairs). Obtain the approved project name independently; do not select a target by enumerating every accessible project. Namespace identity uses an optional named cluster-scoped read, while quota/LimitRange/policy and applied-quota inventory use separately authorized namespace-scoped requests. If cluster-scoped namespace access is denied, rely on approved project inventory and record the gap.

A `Forbidden` response is not proof of absence. An empty ResourceQuota list does not rule out a shared quota. A projected NetworkPolicy inventory does not establish allowed flows or tenant isolation; require separate RBAC, SCC, network and storage review. Do not print full labels/annotations, object dumps or Secrets; use only the selected fields and sanitized owner handoffs.

## 3. Interpret quotas and limit ranges

Example *illustrative* ResourceQuota for a disposable project (not an instruction to apply in production):

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: training-compute-budget
spec:
  hard:
    requests.cpu: "2"
    requests.memory: 4Gi
    limits.cpu: "4"
    limits.memory: 8Gi
    pods: "10"
```

Example *illustrative* LimitRange:

```yaml
apiVersion: v1
kind: LimitRange
metadata:
  name: training-container-bounds
spec:
  limits:
  - type: Container
    min:
      cpu: 50m
      memory: 64Mi
    max:
      cpu: "1"
      memory: 1Gi
    defaultRequest:
      cpu: 100m
      memory: 128Mi
    default:
      cpu: 500m
      memory: 512Mi
```

**Admission interaction:** A new pod with two containers can receive per-container defaults. The resulting summed requests and limits count toward project quota. A request exceeding per-container max may be rejected by LimitRange; a pod whose total would exceed remaining quota may be rejected by ResourceQuota. Quotas do not stop existing pods immediately when usage rises above a changed limit; new admissions are affected. For an SCC-constrained cluster, ensure any test image and pod configuration are compatible with the default restricted SCC.

Use [Lab 007](../labs/007-project-quota-and-limitrange-audit.md#selected-field-evidence-pairs) to compare observed **Used** and enforced **Hard** per resource, and distinguish desired spec.hard from status.hard. Compare Kubernetes quantity units (1000m CPU = 1 CPU, 1024Mi = 1Gi); absent values are unknown/not tracked, not zero. Quota scopes and scope selectors can restrict which workloads count. Ask the policy owner to establish applicable selectors and any shared-quota headroom. Scheduling capacity and admission headroom are separate.

## 4. Non-production lab and governance exercise

Follow [Lab 007](../labs/007-project-quota-and-limitrange-audit.md). The core exercise is read-only. The optional exercise is server-side dry-run only in an isolated authorized training project; actual creation and cleanup are outside this lab. Use `oc create --dry-run=server` rather than `apply` to avoid updating existing objects. Never change quota or LimitRange in a production project merely to unblock a workload.

**Example RBAC prechecks:**

```bash
oc auth can-i create resourcequotas -n <training-project>
oc auth can-i create limitranges -n <training-project>
oc auth can-i get resourcequotas/training-compute-budget -n <training-project>
oc auth can-i get limitranges/training-container-bounds -n <training-project>
```

Permission checks do not replace change approval.

## 5. Common incidents

| Symptom | Diagnosis | Escalation |
| --- | --- | --- |
| `exceeded quota` admission failure | Inspect namespace quota Used/Hard and pod resource requirements | Project owner + platform capacity owner |
| `maximum cpu/memory usage per Container` | Compare pod requests/limits with LimitRange min/max | App owner + platform policy owner |
| New pod rejected despite free node capacity | Admission quota may be exhausted independent of node headroom | Platform team |
| Cross-tenant access concern | Inspect authorized RBAC, network policy and storage boundaries | Security/platform incident response |
| Project creation denied | Inspect self-service project policy and access | Platform provisioning owner |

Do not grant `cluster-admin`, disable SCC, or remove tenant quotas as a quick workaround. For triage use [Project Quota and LimitRange Runbook](../runbooks/project-quota-limitrange-triage.md).

## 6. Change approval and rollback

For any policy change: quantify quota headroom against environment-specific burst/replica requirements and application SLOs (no universal utilization cutoff), distinguish project quota from actual schedulable node capacity, identify affected applications, quota baseline, expected pending admissions, peak demand, resource capacity, tenant boundaries, approvers and maintenance window. Review proposed manifests and perform a server-side dry run in the intended non-production namespace. Capture the previous manifest **without sensitive fields**, and have a documented backout. Restoring previous quotas may not evict already admitted pods and may prevent future workloads from starting; verify post-change admission and utilization. Production rollback requires explicit authorization.

## 7. Acceptance evidence

Record sanitized cluster ID, OCP version, project, read-only command results, quota Used/Hard, LimitRange constraints, identified governance gaps, incident scenarios and accountable owners. Note any permission-denied results. **No live runtime validation or independent production approval has occurred.**

## References

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [Kubernetes Resource Quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Kubernetes Limit Ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [Kubernetes Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)

- [OCP 4.22 project and multi-project quotas](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/building_applications/quotas)
- [OCP 4.22 AppliedClusterResourceQuota API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/schedule_and_quota_apis/appliedclusterresourcequota-quota-openshift-io-v1)
- [OCP 4.22 LimitRange API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/schedule_and_quota_apis/limitrange-v1)
- [OCP 4.22 Schedule and quota API reference](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/schedule_and_quota_apis/schedule-and-quota-apis)
