# Lab 013 — Read-only Capacity and Scheduling Audit

**Time:** 30 minutes. **Environment:** authorized isolated OCP 4.22 test/staging cluster; no production lab execution. **Status:** Draft, not executed.

## Access and scope
Use an authenticated `oc` client in the isolated cluster. Record sanitized cluster ID, OCP version (if permitted), UTC timestamp, namespace and reviewer. Never save kubeconfig, token or Secret objects.

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

### 1. Inventory and scheduling

Every pair below is a **manual gate**, not a script: run the authorization command first, inspect exact yes and exit status 0, and only then run its corresponding read. Skip no, error, malformed output, unknown target or missing API. Read authorization is also subject to the approved data scope. Replace each angle-bracket placeholder with an approved object name before running either Bash or PowerShell commands; do not paste the entire block as a script. `echo $?` (Bash) or `$LASTEXITCODE` (PowerShell) checks the preceding native command's exit code. Use the inventory-approved node, namespace and workload names; optional PDB, HPA, Deployment, metrics and Machine API reads only when applicable. Capture sanitized outputs privately; do not copy entire object specs, node addresses, event messages or provider credentials.

```sh
oc auth can-i get nodes/<node-name>
oc get node <node-name> -o 'jsonpath={.metadata.name}{"\t"}{.status.allocatable.cpu}{"\t"}{.status.allocatable.memory}{"\t"}{.status.allocatable.ephemeral-storage}{"\t"}{.status.allocatable.pods}{"\t"}{.spec.unschedulable}{"\n"}{range .status.conditions[*]}{.type}{"\t"}{.status}{"\t"}{.reason}{"\n"}{end}'
oc auth can-i list pods -n <project>
oc get pods -n <project> --field-selector=status.phase=Pending -o 'custom-columns=NAME:.metadata.name,NODE:.spec.nodeName,PHASE:.status.phase'
oc auth can-i get pods/<pod-name> -n <project>
oc get pod <pod-name> -n <project> -o 'jsonpath={.metadata.uid}{"\t"}{.spec.nodeName}{"\t"}{.spec.overhead}{"\t"}{.spec.resources.requests}{"\n"}{range .spec.containers[*]}{.name}{"\t"}{.resources.requests}{"\t"}{.resources.limits}{"\n"}{end}{range .spec.initContainers[*]}{.name}{"\t"}{.restartPolicy}{"\t"}{.resources.requests}{"\n"}{end}{range .status.conditions[*]}{.type}{"\t"}{.status}{"\t"}{.reason}{"\n"}{end}'
oc auth can-i list events.events.k8s.io -n <project>
oc get events.events.k8s.io -n <project> -o 'custom-columns=OBJECT:.regarding.name,UID:.regarding.uid,TYPE:.type,REASON:.reason,FIRST:.eventTime,LAST:.series.lastObservedTime,LEGACY-LAST:.deprecatedLastTimestamp'
```

### 2. Disruption and workload scaling (optional)

```sh
oc auth can-i get poddisruptionbudgets.policy/<pdb-name> -n <project>
oc get poddisruptionbudgets.policy <pdb-name> -n <project> -o 'custom-columns=GEN:.metadata.generation,OBSERVED:.status.observedGeneration,ALLOWED:.status.disruptionsAllowed,HEALTHY:.status.currentHealthy,DESIRED:.status.desiredHealthy,EXPECTED:.status.expectedPods'
oc auth can-i get horizontalpodautoscalers.autoscaling/<hpa-name> -n <project>
oc get horizontalpodautoscalers.v2.autoscaling <hpa-name> -n <project> -o 'jsonpath={.metadata.generation}{"\t"}{.status.observedGeneration}{"\t"}{.spec.scaleTargetRef.apiVersion}{"\t"}{.spec.scaleTargetRef.kind}{"\t"}{.spec.scaleTargetRef.name}{"\t"}{.spec.minReplicas}{"\t"}{.spec.maxReplicas}{"\t"}{.status.currentReplicas}{"\t"}{.status.desiredReplicas}{"\t"}{.status.lastScaleTime}{"\t"}{.spec.behavior.scaleUp.stabilizationWindowSeconds}{"\t"}{.spec.behavior.scaleDown.stabilizationWindowSeconds}{"\n"}{range .spec.metrics[*]}{.type}{"\t"}{.resource.name}{"\t"}{.resource.target.type}{"\t"}{.resource.target.averageUtilization}{"\t"}{.resource.target.averageValue}{"\t"}{.containerResource.container}{"\t"}{.containerResource.name}{"\t"}{.containerResource.target.type}{"\t"}{.containerResource.target.averageUtilization}{"\t"}{.containerResource.target.averageValue}{"\n"}{end}{range .status.currentMetrics[*]}{.type}{"\t"}{.resource.name}{"\t"}{.resource.current.averageUtilization}{"\t"}{.resource.current.averageValue}{"\t"}{.containerResource.container}{"\t"}{.containerResource.name}{"\t"}{.containerResource.current.averageUtilization}{"\t"}{.containerResource.current.averageValue}{"\n"}{end}{range .status.conditions[*]}{.type}{"\t"}{.status}{"\t"}{.reason}{"\n"}{end}'
oc auth can-i get deployments.apps/<deployment-name> -n <project>
oc get deployment <deployment-name> -n <project> -o 'custom-columns=GEN:.metadata.generation,OBSERVED:.status.observedGeneration,DESIRED:.spec.replicas,CURRENT:.status.replicas,READY:.status.readyReplicas,AVAILABLE:.status.availableReplicas'
```

### 3. Usage and machine scaling (optional)

```sh
oc auth can-i get nodes.metrics.k8s.io/<node-name>
oc get nodes.metrics.k8s.io <node-name> -o 'custom-columns=TIME:.timestamp,WINDOW:.window,CPU:.usage.cpu,MEMORY:.usage.memory'
oc auth can-i get pods.metrics.k8s.io/<pod-name> -n <project>
oc get pods.metrics.k8s.io <pod-name> -n <project> -o 'jsonpath={.timestamp}{"\t"}{.window}{"\n"}{range .containers[*]}{.name}{"\t"}{.usage.cpu}{"\t"}{.usage.memory}{"\n"}{end}'
oc auth can-i get clusterautoscalers.autoscaling.openshift.io/<cluster-autoscaler>
oc get clusterautoscalers.autoscaling.openshift.io <cluster-autoscaler> -o 'custom-columns=NAME:.metadata.name,NODES_MAX:.spec.resourceLimits.maxNodesTotal,CORES_MAX:.spec.resourceLimits.cores.max,MEMORY_MAX:.spec.resourceLimits.memory.max,PRIORITY:.spec.podPriorityThreshold,DOWN:.spec.scaleDown.enabled,CORDON:.spec.scaleDown.cordonNodeBeforeTerminating,THRESHOLD:.spec.scaleDown.utilizationThreshold,UNNEEDED:.spec.scaleDown.unneededTime'
oc auth can-i get machineautoscalers.autoscaling.openshift.io/<machine-autoscaler> -n <machine-api-project>
oc get machineautoscalers.autoscaling.openshift.io <machine-autoscaler> -n <machine-api-project> -o 'custom-columns=MIN:.spec.minReplicas,MAX:.spec.maxReplicas,TARGET_API:.spec.scaleTargetRef.apiVersion,TARGET_KIND:.spec.scaleTargetRef.kind,TARGET:.spec.scaleTargetRef.name'
oc auth can-i get machinesets.machine.openshift.io/<machineset-name> -n <machine-api-project>
oc get machinesets.machine.openshift.io <machineset-name> -n <machine-api-project> -o 'custom-columns=GEN:.metadata.generation,OBSERVED:.status.observedGeneration,DESIRED:.spec.replicas,CURRENT:.status.replicas,READY:.status.readyReplicas,AVAILABLE:.status.availableReplicas'
```

1. Inspect the named eligible node allocatable CPU/memory/ephemeral storage/pod slots, cordon state and Ready/pressure conditions. Use the approved platform aggregate of effective scheduled requests for that node and pool; it must include DaemonSets, init-container semantics and overhead. Do **not** infer headroom from the optional usage samples. Without approved aggregate evidence, mark requested headroom unknown. Compare actual taint/affinity/topology policy via the responsible owner rather than listing other tenants' pods or retrieving unrestricted describe output.
2. Inspect Pending pod list and named affected pod: PodScheduled=False and no node assignment suggest scheduler placement; assigned pod Pending can be image/volume/startup related. Confirm admitted requests/limits including applicable init or pod-level requests and correlate event referring UID and available timestamps. A missing pod after controller admission failure calls for [Lab 007](007-project-quota-and-limitrange-audit.md); PVC binding/topology uses [Lab 008](008-persistent-storage-read-only-audit.md).
3. Read the intended PDB only for disruption planning; compare observed generation and generation before interpreting disruptionsAllowed. For an HPA, match the actual scaleTargetRef from inventory; the Deployment read applies only to a Deployment target. Other scalable target kinds require separately approved, matching named resource checks. Compare current/desired vs ready/available and generation; the HPA projection covers Resource/ContainerResource metrics, type-only for other metrics. For custom/external types or additional scale rate/policy details, ask the owning team for approved selected configuration and metric-path evidence rather than assuming a resource-metric target.
4. Optional usage samples: compare timestamps and window to an authorized dashboard. CPU quantity may be expressed in nanocores or millicores; memory is working set, not requests. Missing or stale metrics are unknown. Compare like units and a representative SLO window.
5. Optional machine scaling: use the verified Machine API namespace and names (typically openshift-machine-api for machine resources). ClusterAutoscaler is cluster-scoped; MachineAutoscaler and its target MachineSet are namespaced. Verify the kind, API and name of the scale target before the separate MachineSet authorization and read. Absent optional/defaulted fields do not prove a setting is disabled; verify documented defaults and realized status through the platform owner. A desired-count increase without ready capacity can reflect provisioning delay/failure, quota or zone constraints. Do not change bounds or provisioning policy.

## Expected observations (not test evidence)

- Named node has allocatable and Ready/pressure conditions; the approved aggregate supplies requests. Without the aggregate, headroom is unknown.
- An unscheduled pod can have `FailedScheduling` events indicating insufficient requested capacity, taints, affinity or volume topology. Illustrative: `0/3 nodes are available: 3 Insufficient cpu`; calculate per-node fit before escalating. A `Forbidden` quota rejection can occur before any pod exists; inspect the owning workload's events with scope-approved access.
- A PDB observed generation mismatch is stale disruption evidence; a desired MachineSet count above ready count is not delivered capacity.
- An HPA may have unavailable metrics (`ScalingActive=False`, e.g. `FailedGetResourceMetric`) or be limited by its configured replica bounds. Distinguish missing requests/metrics from a genuine pool capacity problem.
- Named metrics may be missing, stale or Forbidden; this is a separate instrumentation/access gap, not measured zero.
- `Forbidden` means insufficient RBAC; missing autoscaler API may mean unsupported/not installed for this topology. Neither is proof of cluster failure.
- `NotFound` for a named HPA/PDB/autoscaler is possible; distinguish absent objects from unknown API/denied read.

## Evidence checklist

Record: context and sanitized cluster ID; RBAC outcome; number of eligible nodes; allocatable and requested CPU/memory for one approved node; pod scheduling event reason; quota/PDB generation observations; optional metrics timestamp/window, HPA desired versus ready target and machine-pool requested versus delivered capacity; any permission/API failures; conclusion and escalation owner. Do **not** calculate a definitive cluster headroom percentage by summing heterogeneous pools.

**Pass criteria:** matching authorization checks applied (skip denied reads), one scoped node/pool comparison calculated with consistent units or explicitly marked unavailable, actual scheduling/HPA/metrics findings distinguished from illustrative output, read-only boundary respected, limitations and escalation owner recorded. **Pending:** actual runtime outputs, peer review, approval. Never execute scaling, cordon, drain or taint removal as part of this lab.

[Chapter 013](../chapters/013-capacity-resource-pressure-and-autoscaling.md) · [Runbook](../runbooks/capacity-scheduling-autoscaling-triage.md)

References: [OCP 4.22 nodes](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-nodes) · [OCP 4.22 pods and HPA](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-pods) · [OCP 4.22 machine autoscaling](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/applying-autoscaling).
