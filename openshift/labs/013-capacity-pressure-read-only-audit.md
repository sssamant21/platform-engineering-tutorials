# Lab 013 — Read-only Capacity and Scheduling Audit

**Time:** 30 minutes. **Environment:** authorized isolated OCP 4.22 test/staging cluster; no production lab execution. **Status:** Draft, not executed.

## Access and scope
Use an authenticated `oc` client in the isolated cluster. Record sanitized cluster ID, OCP version (if permitted), UTC timestamp, namespace and reviewer. Never save kubeconfig, token or Secret objects.

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

### 1. Inventory and scheduling

Every pair below is a **manual gate**, not a script: run the authorization command first, inspect exact `yes` and exit status 0, and only then run its corresponding read. Skip `no`, error, malformed output or missing API. Read authorization is also subject to the approved data scope. Replace each angle-bracket placeholder with an approved object name before running either Bash or PowerShell commands; do not paste the entire block as a script. `echo $?` (Bash) or `$LASTEXITCODE` (PowerShell) checks the preceding native command's exit code.

```sh
oc auth can-i list nodes
oc get nodes -o wide
oc auth can-i get nodes/<node-name>
oc get node <node-name> -o custom-columns='NAME:.metadata.name,ALLOCATABLE_CPU:.status.allocatable.cpu,ALLOCATABLE_MEMORY:.status.allocatable.memory,UNSCHEDULABLE:.spec.unschedulable'
oc auth can-i list pods -n <project>
oc get pods -n <project> --field-selector=status.phase=Pending -o wide
oc auth can-i list events -n <project>
oc get events -n <project> --sort-by=.metadata.creationTimestamp
```

If an affected pod exists, check `oc auth can-i get pods/<pod-name> -n <project>` before `oc describe pod <pod-name> -n <project>`; the describer may issue secondary reads (events, for example), so check their authorization too. A Pending phase does not always mean an unscheduled pod; distinguish `PodScheduled=False` from an assigned pod waiting for image or volume setup. For allocated-resource totals, `oc describe node <node-name>` may list pods across namespaces and retrieve events: additionally require explicitly approved cluster-wide `list pods` / `list events` access (`oc auth can-i list pods -A`, `oc auth can-i list events -A`). Otherwise use approved aggregated telemetry or record requested headroom as unknown. Do not collect full describe output; redact node addresses, workload names, sensitive annotations, environment details and event messages.

### 2. Namespace policy and workload scaling

```sh
oc auth can-i list resourcequotas -n <project>
oc get resourcequotas -n <project>
oc auth can-i list limitranges -n <project>
oc get limitranges -n <project>
oc auth can-i list poddisruptionbudgets.policy -n <project>
oc get poddisruptionbudgets.policy -n <project>
oc auth can-i list horizontalpodautoscalers.autoscaling -n <project>
oc get horizontalpodautoscalers.autoscaling -n <project>
```

For a discovered HPA, separately check `oc auth can-i get horizontalpodautoscalers.autoscaling/<hpa-name> -n <project>` before `oc describe hpa <hpa-name> -n <project>` (namespace event permission above also applies). Inspect target/current metrics, desired/current replicas and conditions; do not edit the HPA. If placement points to volumes, follow the authorization checks in [Lab 008](008-persistent-storage-read-only-audit.md).

### 3. Optional metrics and machine autoscaling

```sh
oc auth can-i list nodes.metrics.k8s.io
oc adm top nodes
oc auth can-i list pods.metrics.k8s.io -n <project>
oc adm top pods -n <project>
oc auth can-i list clusterautoscalers.autoscaling.openshift.io
oc get clusterautoscalers.autoscaling.openshift.io
oc auth can-i list machineautoscalers.autoscaling.openshift.io -n <machine-api-project>
oc get machineautoscalers.autoscaling.openshift.io -n <machine-api-project>
```

Use the verified machine API namespace (typically `openshift-machine-api` for Machine API managed compute pools). Inspect pool min/max and scale target, cluster global limits and actual provisioning status only when supported. A missing API, no configured object and denied access are distinct observations. For resource usage compare recent metrics with an authorized historical dashboard; missing metrics are not zero. Never change any autoscaler, node or workload during this lab.

## Expected observations (not test evidence)

- Nodes show Ready/NotReady and roles; `describe` shows Capacity, Allocatable, Conditions and Allocated resources.
- An unscheduled pod can have `FailedScheduling` events indicating insufficient requested capacity, taints, affinity or volume topology. Illustrative: `0/3 nodes are available: 3 Insufficient cpu`; calculate per-node fit before escalating. A `Forbidden` quota rejection can occur before any pod exists; inspect the owning workload's events with scope-approved access.
- An HPA may have unavailable metrics (`ScalingActive=False`, e.g. `FailedGetResourceMetric`) or be limited by its configured replica bounds. Distinguish missing requests/metrics from a genuine pool capacity problem.
- `oc adm top` may show usage; metrics unavailable is a separate instrumentation limitation.
- `Forbidden` means insufficient RBAC; missing autoscaler API may mean unsupported/not installed for this topology. Neither is proof of cluster failure.
- `No resources found` for HPA or quotas is possible; never fabricate resources.

## Evidence checklist

Record: context and sanitized cluster ID; RBAC outcome; number of eligible nodes; allocatable and requested CPU/memory for one approved node; pod scheduling event reason; quota/PDB observations; optional metrics timestamp; any permission/API failures; conclusion and escalation owner. Do **not** calculate a definitive cluster headroom percentage by summing heterogeneous pools.

**Pass criteria:** matching authorization checks applied (skip denied reads), one scoped node/pool comparison calculated with consistent units or explicitly marked unavailable, actual scheduling/HPA/metrics findings distinguished from illustrative output, read-only boundary respected, limitations and escalation owner recorded. **Pending:** actual runtime outputs, peer review, approval. Never execute scaling, cordon, drain or taint removal as part of this lab.

[Chapter 013](../chapters/013-capacity-resource-pressure-and-autoscaling.md) · [Runbook](../runbooks/capacity-scheduling-autoscaling-triage.md)

References: [OCP 4.22 nodes](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-nodes) · [OCP 4.22 pods and HPA](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-pods) · [OCP 4.22 machine autoscaling](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/applying-autoscaling).
