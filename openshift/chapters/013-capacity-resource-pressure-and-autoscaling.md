# 013 — Capacity, Resource Pressure and Autoscaling (OCP 4.22)

**Audience:** Platform administrators, SREs and DBREs. **Duration:** ~60 minutes (15 theory, 30 read-only lab, 15 review). **Status:** Draft; not cluster-tested or production-approved.

## Outcomes and prerequisites

Distinguish CPU/memory requests from actual usage, calculate schedulable headroom, interpret node pressure and Pending pods, and identify whether Cluster Autoscaler/MachineAutoscaler and workload HPA are applicable. Prerequisites: authorized `oc` session; known cluster identity and topology; read permissions for nodes, pods, events and namespaces; optional permission to inspect autoscaler APIs. Follow [Kubernetes fundamentals](../../kubernetes/README.md) for generic scheduler/HPA theory.

**Before collecting evidence:** confirm identity, context, target cluster and approved project. Use the per-resource authorization checks in [Lab 013](../labs/013-capacity-pressure-read-only-audit.md); listing a collection requires `list`, not merely `get` on a named object. Avoid cluster-wide pod/event inspection unless specifically authorized. Never export credentials or request cluster-admin merely to complete the lab.

## OpenShift capacity model

- **Capacity** is the total reported resource supply; **allocatable** is what is available for pods after node reservations and applicable eviction thresholds. Size using allocatable and the scheduler's effective pod requests, not raw VM hardware or current utilization. Include existing DaemonSets, system pods, init-container resource accounting and pod overhead where applicable; do not count system reservations again.
- Requested headroom per node = allocatable − effective requests for scheduled pods. Compare CPU (1 core = 1000m), memory (Mi/Gi), ephemeral storage, pod slots and any extended resources separately. Aggregate only within eligible node pools; a cluster-wide sum does **not** prove any individual pod fits.
- Readiness, taints, affinity, topology and PVC binding can prevent placement even with spare CPU. Quota/LimitRange can reject admission before a pod exists. Node pressure can trigger eviction or scheduling constraints. A PDB constrains voluntary eviction, not ordinary initial placement, and does not protect against node failure or guarantee application quorum; scheduler preemption respects PDBs only on a best-effort basis.
- `oc adm top nodes` and `oc adm top pods -n <project>` report recent consumption, not reservations or a historical trend. A missing/stale metric is unknown, not zero. Compare time-correlated usage, CPU throttling, memory/OOM events, storage latency and application SLOs.

### Worked example: schedulability versus failure capacity

Illustrative homogeneous worker pool across three zones (one node per zone): each node has 8 CPU and 32 Gi capacity, but reports 7 CPU and 28 Gi allocatable. Existing effective requests per node are 5 CPU and 20 Gi, including resident DaemonSets. Each has 2 CPU and 8 Gi free; the pool has 6 CPU and 24 Gi free in aggregate. A new pod requiring 3 CPU and 6 Gi cannot fit on any of these nodes, even if actual CPU usage is low. The 3 CPU request exceeds each node's 2 CPU remainder. If a zone is lost, only 4 CPU and 16 Gi of pre-failure headroom remain on the two survivors; this is not enough to relocate the failed node’s full 5 CPU/20 Gi requested load even before placement or storage constraints are applied. Recalculate per surviving failure domain, account for non-relocating DaemonSets and identify which replicas must actually recover; do not treat this simplified bound as an availability commitment.

### Which control loop to use?

| Mechanism | Decision signal | Boundaries and tradeoffs |
| --- | --- | --- |
| HPA (`autoscaling/v2`) | Workload metric relative to the configured target | Changes replicas, not node size. Utilization targets require relevant container requests and healthy metrics. Check readiness, scaling policies, stabilization and min/max; more replicas can increase pressure or downstream DB load. |
| ClusterAutoscaler | Unschedulable pods that can fit on an eligible scalable node group | Supported Machine API must be operational for the documented Machine API path; confirm topology and authoritative machine API before enabling. Global `resourceLimits` cap total cluster capacity, including control-plane resources, although this autoscaler manages worker capacity. |
| MachineAutoscaler | Cluster autoscaler requests for a targeted compute machine set | Per-pool min/max (and target reference) bound machine count. Cloud quota, zone capacity, provisioning latency and matching node attributes must permit growth. Do not run competing cloud node autoscalers or manually resize an autoscaled pool as a routine fix. |
| Planned pool sizing or workload right-sizing | Measured peak demand, headroom, SLO and failure-domain model | Change reviewed requests or pool capacity only after load testing, storage and cost review. Scale-down can evict pods and change placement; PDBs and local data may constrain removal. |

For a scale target whose four equally loaded pods have 70% CPU utilization on average against a 50% target, the simplified HPA estimate is `ceil(4 × 70/50) = 6` replicas before tolerance, readiness/missing metrics, scaling limits and behavior policies. Utilization is relative to requests, not the node's CPU percentage. Memory-based HPA is appropriate only when adding replicas reduces per-pod memory use; it is not a generic solution to database memory pressure. Neither node nor pod autoscaling proves quorum, durability or I/O capacity.

## Read-only triage workflow

Use [Lab 013](../labs/013-capacity-pressure-read-only-audit.md) for individually authorized CLI reads. Begin with the affected project and one eligible node, then correlate pod scheduling events, node requests, quotas, PVC topology and HPA conditions. Inspect cluster/pool autoscaler objects only when supported and authorized. In the console, use **Observe → Dashboards** for authorized time-series evidence (or project-scoped Observe where available), and compare the same time window against your CLI observations. Console visibility does not grant access to additional resources. Check installed APIs and permissions before treating missing data or an empty list as an incident. The [runbook](../runbooks/capacity-scheduling-autoscaling-triage.md) gives the diagnostic decisions and ownership.

## Example interpretation (illustrative, not actual cluster output)

A Pending pod event `0/6 nodes are available: 3 Insufficient cpu, 3 node(s) had untolerated taint` shows two distinct placement constraints. Increasing an HPA maximum does not resolve either. Check pod requests, topology, eligible node pools, quotas and node taints before proposing capacity or scheduling changes.

For PostgreSQL/Kafka/Redis and other stateful services, preserve topology constraints, quorum (where applicable), storage attach limits, disruption budgets, replication and data recovery. Kubernetes readiness is not database-native availability. Do not scale stateful replicas, alter requests, drain nodes or remove taints as a diagnostic shortcut.

## Change and recovery gate

Read-only audit requires approved access. State changes (MachineAutoscaler limits, node scaling, requests/limits, HPA settings, taints, drain) require owner approval, change window, capacity/cost estimate, workload and storage impact assessment, baseline SLOs, rollback owner and explicit stop conditions. Set environment-specific limits from observed peaks, provisioning time, failure-domain reserve and error budget; e.g., a team may alert when Pending duration exceeds its approved workload-start SLO, not a universal CPU percentage. Security approves changes to isolation/taint policy, application owners validate latency/error-budget impact, and DBRE approves stateful safety including platform-independent database recovery evidence. A rollback to old replica counts or MachineSet sizes is **not** guaranteed to restore evicted stateful data; validate recoverability before any action. Escalate scheduling policy to platform, application demand to application owners, data replication/quorum to DBRE, and cloud quota to infrastructure.

## Validation and references

Review [Lab 013](../labs/013-capacity-pressure-read-only-audit.md) and [capacity triage runbook](../runbooks/capacity-scheduling-autoscaling-triage.md). Content is drafted only: no live cluster execution, independent review or production certification.

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OCP 4.22 — Applying autoscaling to a cluster](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/applying-autoscaling)
- [OCP 4.22 — Working with pods (HPA, PDB and scheduling)](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-pods)
- [OCP 4.22 — Working with nodes (allocatable and resource usage)](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-nodes)
- [OCP 4.22 — Autoscale APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/pdf/autoscale_apis/index)
- [OCP 4.22 — Validation and troubleshooting (console dashboards)](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/pdf/validation_and_troubleshooting/index)
