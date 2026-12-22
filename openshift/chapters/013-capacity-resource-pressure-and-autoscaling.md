# Chapter 013 — Capacity, Resource Pressure and Autoscaling

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** 60 minutes (15 min theory, 30 min read-only lab, 15 min review)  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 013](../labs/013-capacity-pressure-read-only-audit.md) · [Runbook](../runbooks/capacity-scheduling-autoscaling-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites

Distinguish CPU/memory requests from actual usage, calculate schedulable headroom, interpret node pressure and Pending pods, and identify whether Cluster Autoscaler/MachineAutoscaler and workload HPA are applicable. Prerequisites: authorized `oc` session; known cluster identity and topology; read permissions for nodes, pods, events and namespaces; optional permission to inspect autoscaler APIs. Follow [Kubernetes fundamentals](../../kubernetes/README.md) for generic scheduler/HPA theory.

**Before collecting evidence:** confirm identity, context, target cluster and approved project. Use the per-resource authorization checks in [Lab 013](../labs/013-capacity-pressure-read-only-audit.md); listing a collection requires `list`, not merely `get` on a named object. Avoid cluster-wide pod/event inspection unless specifically authorized. Never export credentials or request cluster-admin merely to complete the lab.

## OpenShift capacity model

- **Capacity** is the total reported resource supply; **allocatable** is what is available for pods after node reservations and applicable eviction thresholds. Size using allocatable and the scheduler's effective pod requests, not raw VM hardware or current utilization. Include existing DaemonSets, system pods, init-container resource accounting (including restartable sidecars, where applicable), pod-level requests if supported and configured, and runtime pod overhead; do not count system reservations again.
- Requests are scheduling commitments, not usage caps. Under-requesting may admit too much workload; over-requesting can create Pending pods on otherwise quiet nodes. Linux CPU limits can throttle a container; memory-limit enforcement may terminate it with OOM and node-level pressure can evict pods independently. An OOMKilled container is not by itself proof of node MemoryPressure. Inspect the admitted pod, because defaults from LimitRange or limits can differ from the original workload template.
- Requested headroom per node = allocatable − effective requests for scheduled pods. Compare CPU (1 core = 1000m), memory (Mi/Gi), ephemeral storage, pod slots and any extended resources separately. Aggregate only within eligible node pools; a cluster-wide sum does **not** prove any individual pod fits.
- Readiness, taints, affinity, topology and PVC binding can prevent placement even with spare CPU. Quota/LimitRange can reject admission before a pod exists. Node pressure can trigger eviction or scheduling constraints. A PDB constrains voluntary eviction, not ordinary initial placement, and does not protect against node failure or guarantee application quorum; scheduler preemption respects PDBs only on a best-effort basis.
- `oc adm top nodes` and `oc adm top pods -n <project>` report recent consumption, not reservations or a historical trend. A missing/stale metric is unknown, not zero. Compare time-correlated usage, CPU throttling, memory/OOM events, storage latency and application SLOs. Metrics Server reports a recent CPU measurement and memory working set; it is not a historical database or the same as scheduler reservations. Use the optional named metrics API checks in Lab 013 with timestamp and window, or an authorized monitoring dashboard.

### Worked example: schedulability versus failure capacity

Illustrative homogeneous compute pool across three zones, one node per zone. Compute each dimension independently; Gi below means GiB (1 Gi = 1024 Mi). Assume all work can relocate, except per-node DaemonSets, and no storage/placement restriction for this arithmetic only.

| Per node | CPU cores | Memory Gi |
| --- | ---: | ---: |
| Hardware capacity | 8 | 32 |
| Reported allocatable | 7 | 28 |
| Resident DaemonSet requests | 0.5 | 2 |
| Other scheduled effective requests | 4.5 | 18 |
| Requested headroom | 2 | 8 |

- Normal: 3 × (2 cores, 8 Gi) = 6 cores, 24 Gi aggregate headroom. A new pod requesting 3 cores and 6 Gi fits **no** node; aggregate capacity is not per-pod placement.
- Single-zone loss: surviving headroom is 4 cores and 16 Gi. Relocatable requests from the failed node are 4.5 cores and 18 Gi, so even aggregate feasibility fails by 0.5 core and 2 Gi. Do not add the lost node's DaemonSet requests again to the survivors.
- A replacement node also needs its own resident DaemonSet requests; quota/zone provisioning delays, scheduler constraints and attachment limits can make recovery slower or impossible. Capacity planning must model actual replica size, topology, recovery time and rollout surge in each surviving pool rather than promise availability from this calculation.

### Which control loop to use?

| Mechanism | Decision signal | Boundaries and tradeoffs |
| --- | --- | --- |
| HPA (`autoscaling/v2`) | Workload metric relative to the configured target | Changes replicas, not node size. Utilization targets require relevant container requests and healthy metrics. Check readiness, scaling policies, stabilization and min/max; more replicas can increase pressure or downstream DB load. |
| ClusterAutoscaler | Unschedulable pods that can fit on an eligible scalable node group | The documented Machine API path requires a functioning Machine API Operator and at least one configured MachineAutoscaler; verify the platform and topology before using it. Global `resourceLimits` cap total cluster capacity, including control-plane resources, although this autoscaler manages worker capacity. |
| MachineAutoscaler | Cluster autoscaler requests for a targeted compute machine set | Per-compute-MachineSet min/max and exact target reference bound machine count; it is not a control-plane scaling tool. Cloud quota, zone capacity, provisioning latency and matching node attributes must permit growth. Do not run competing cloud node autoscalers or manually resize an autoscaled pool as a routine fix. |
| Planned pool sizing or workload right-sizing | Measured peak demand, headroom, SLO and failure-domain model | Change reviewed requests or pool capacity only after load testing, storage and cost review. Scale-down can evict pods and change placement; PDBs and local data may constrain removal. |

### HPA evidence and interaction with node capacity

For four equally loaded pods with a 500m CPU request and 350m measured CPU each, utilization is 70% of the request. With a 50% target, the simplified recommendation is `ceil(4 × 70/50) = 6` replicas, before tolerance, missing/unready metrics, bounds and scaling behavior. This is not 70% node CPU. Reducing the request to 250m at the same demand changes the utilization to 140% and the simplified recommendation to 12; a request change also changes the control loop.

Resource utilization targets require the relevant requests and metric availability; raw-value targets and supported custom/external metrics use different inputs. Missing metrics or unready pods can dampen scaling. With multiple metrics HPA uses the largest valid recommendation; a missing metric can block a proposed scale-down. Check configured metric type, observed generation, conditions, lastScaleTime, stabilization and min/max. Desired replicas are not necessarily ready replicas: inspect the scale target's status, scheduler and downstream load. Memory-based HPA is suitable only where additional replicas reduce per-pod working set; it is not a general fix for database memory pressure. Custom/external metrics need their supported adapter and configuration, not simply a Prometheus series in a dashboard.

### Machine API scaling boundaries

ClusterAutoscaler reacts to unschedulable pods that a new eligible node could accommodate, subject to configured bounds and provisioning feasibility. Pods below the configured priority cutoff can be excluded. MachineAutoscaler must reference the actual compute MachineSet in its namespace. Check MachineSet desired/current/ready/available replicas and provider provisioning failures through the authorized owners. The global maximum includes control plane and other existing nodes; e.g., a three-control-plane cluster with six workers and a global node ceiling of twelve can add at most three nodes before other limits, not twelve workers.

Do not use scale-to-zero as a default: OCP 4.22 restricts it to supported providers and warns against setting the three installer-created compute MachineSets to zero on installer-provisioned infrastructure. Scale-down considers requested resource ratios and whether workloads can be relocated, PDBs, local storage and scale-down policy, not merely low observed CPU. Review the supported `spec.scaleDown.cordonNodeBeforeTerminating` setting; the 4.22 guide recommends enabling pre-termination cordon for production. That is a change requiring separate approval and workload/DBRE testing, not a substitute for eviction safety or fault-domain reserve. No machine-count, priority, or scale-down settings are changed in this lab.

## Read-only triage workflow

Use [Lab 013](../labs/013-capacity-pressure-read-only-audit.md) for individually authorized CLI reads. Begin with the affected project and one eligible node, then correlate pod scheduling events, node requests, quotas, PVC topology and HPA conditions. Inspect the named cluster/pool autoscaler, target compute MachineSet and actual replica status only when supported and authorized. PDB status is evidence only when its observed generation equals its object generation. In the console, use the cluster dashboard for authorized utilization and **Observe → Dashboards** for authorized time-series evidence (or project-scoped Observe where available), and compare the same time window against your CLI observations. Console visibility does not grant access to additional resources. Check installed APIs and permissions before treating missing data or an empty list as an incident. The [runbook](../runbooks/capacity-scheduling-autoscaling-triage.md) gives the diagnostic decisions and ownership.

## Example interpretation (illustrative, not actual cluster output)

A Pending pod event `0/6 nodes are available: 3 Insufficient cpu, 3 node(s) had untolerated taint` shows two distinct placement constraints. Increasing an HPA maximum does not resolve either. Check pod requests, topology, eligible node pools, quotas and node taints before proposing capacity or scheduling changes.

For PostgreSQL/Kafka/Redis and other stateful services, preserve topology constraints, quorum (where applicable), storage attach limits, disruption budgets, replication and data recovery. Kubernetes readiness is not database-native availability. Do not scale stateful replicas, alter requests, drain nodes or remove taints as a diagnostic shortcut.

## Change and recovery gate

Read-only audit requires approved access. State changes (MachineAutoscaler limits, node scaling, requests/limits, HPA settings, taints, drain) require owner approval, change window, capacity/cost estimate, workload and storage impact assessment, baseline SLOs, rollback owner and explicit stop conditions. Set environment-specific limits from observed peaks, provisioning time, failure-domain reserve and error budget; e.g., a team may alert when Pending duration exceeds its approved workload-start SLO, not a universal CPU percentage. Security approves changes to isolation/taint policy, application owners validate latency/error-budget impact, and DBRE approves stateful safety including platform-independent database recovery evidence. A rollback to old replica counts or MachineSet sizes is **not** guaranteed to restore evicted stateful data; validate recoverability before any action. Escalate scheduling policy to platform, application demand to application owners, data replication/quorum to DBRE, and cloud quota to infrastructure.

## Validation

Review [Lab 013](../labs/013-capacity-pressure-read-only-audit.md) and [capacity triage runbook](../runbooks/capacity-scheduling-autoscaling-triage.md). Content is drafted only: no live cluster execution, independent review or production certification.

## References

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OCP 4.22 — Applying autoscaling to a cluster](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/machine_management/applying-autoscaling)
- [OCP 4.22 — Working with pods (HPA, PDB and scheduling)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/nodes/working-with-pods)
- [OCP 4.22 — Working with nodes (allocatable and resource usage)](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/working-with-nodes)
- [OCP 4.22 — HPA v2 API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/autoscale_apis/horizontalpodautoscaler-autoscaling-v2)
- [OCP 4.22 — ClusterAutoscaler API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/autoscale_apis/clusterautoscaler-autoscaling-openshift-io-v1)
- [OCP 4.22 — MachineAutoscaler API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/autoscale_apis/machineautoscaler-autoscaling-openshift-io-v1beta1)
- [OCP 4.22 — MachineSet API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/machine_apis/machineset-machine-openshift-io-v1beta1)
- [OCP 4.22 — Policy APIs (PDB status)](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/policy_apis/poddisruptionbudget-policy-v1)
- [Kubernetes resource requests and limits (supplementary)](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Kubernetes HPA algorithm (supplementary; verify installed version)](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Kubernetes metrics API v1beta1 schema (supplementary)](https://kubernetes.io/docs/reference/external-api/metrics.v1beta1/)
- [OCP 4.22 — Cluster dashboard and utilization](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/web_console/using-dashboard-to-get-cluster-info)
