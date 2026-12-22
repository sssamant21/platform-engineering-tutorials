# Runbook — OCP Capacity, Scheduling and Autoscaling Triage

**Status:** Draft; not runtime-validated or approved for production remediation. **Applies to:** OCP 4.22 subject to deployment-specific review.

## Trigger and severity
Pending pods, `FailedScheduling`, node MemoryPressure/DiskPressure/PIDPressure, HPA unable to scale, or autoscaler capacity ceiling. Declare incident severity using application SLO and quorum impact, not just pod count.

## Read-only first response
1. Confirm identity, context and approved scope. Use the [Lab 013 per-resource RBAC gates](../labs/013-capacity-pressure-read-only-audit.md) before reads; no escalation of privilege for diagnostics. In an incident, production reads require separate authorization; the lab itself is isolated only.
2. Inspect the affected project's Pending pods and events. A pod with a node assignment may be stuck in image pull or volume setup, not scheduler placement. Check whether a controller failed to create a pod at all (admission/quota).
3. For eligible nodes, compare allocatable to effective scheduled requests, Ready/pressure conditions and taints; evaluate topology and PVC constraints. Use approved aggregated evidence rather than collecting other tenants' pod metadata. Check PDB status only when its observed generation matches and when considering evictions, not as a generic scheduling cause.
4. Compare HPA target/current metrics, min/max, desired/current replicas and conditions (`AbleToScale`, `ScalingActive`, `ScalingLimited`). Check HPA observed generation, resource request denominator, metric type and freshness, then actual scale-target ready/available counts. Check Machine API support, MachineAutoscaler exact target, MachineSet desired versus ready capacity, pool bounds, global limits and provider quota if growth is warranted.
5. Correlate recent resource samples and historical dashboards with user-facing latency, error rates, backlog, storage and DB-native health; record time window, missing telemetry and capacity reserve by failure domain.

## Decision tree
- **Insufficient cpu/memory:** compare *requested* resources to eligible-node allocatable and existing allocations; involve platform and application owners.
- **Taint/affinity/topology:** validate intended placement policy and fault-domain design; do not bypass it to force a pod to schedule.
- **PVC unbound or volume topology:** coordinate with storage/DBRE; see [storage triage](pvc-csi-storage-triage.md).
- **Quota exceeded:** confirm project policy and workload request; see [quota triage](project-quota-limitrange-triage.md).
- **HPA scaling limited or inactive:** inspect its conditions and metric freshness; confirm requests for utilization-based targets, replica bounds and workload readiness. Platform owns metric path; application engineering owns target, readiness and load-test evidence. Do not just increase maximum replicas.
- **Cluster autoscaler inactive/maxed:** confirm support and target group eligibility, global `maxNodesTotal` (including control plane), resource limits, pool min/max, cloud quota, zone capacity and machine provisioning errors. A new node must actually make the pod schedulable; more nodes cannot solve an incompatible placement policy or admission rejection. No blind scaling. Review scale-down eligibility (requested resource ratio, relocation, PDB and storage constraints), pre-termination cordon policy, and minimum capacity per surviving failure domain. Never use scale-to-zero or remove protection solely to make the autoscaler proceed.
- **Node pressure:** correlate disk/memory/PID condition with events and telemetry; avoid deleting runtime files or restarting nodes.

## Ownership and safe change gate
Platform/SRE leads scheduler, node pools and Machine API; application owner validates requests/HPA and user SLO; DBRE approves stateful placement, replication/quorum and data-risk assessment; infrastructure/FinOps validates cloud limits/cost; security reviews any proposed relaxation of tenant isolation or access. Before any mutation require ticket, explicit approvals, impact/maintenance window, baseline, known-good configuration, rollback feasibility, and abort criteria. For stateful services confirm replica quorum, anti-affinity, PDB, zone capacity, backups and restore plan. Escalate immediately on data unavailability, lost database quorum or multi-zone loss. Define SLO-based abort thresholds before a change (workload-start duration, latency/error-budget burn, infrastructure provisioning delay, minimum surviving zone capacity, replication lag and storage latency); use measured environment baselines and agreed service-specific values, not a universal utilization target. Confirm separate application/database-native backup and recoverability; an etcd snapshot covers cluster state, not database/PV data.

**Rollback:** Revert approved configuration through normal change control only after verifying whether rescheduling, eviction, storage attachment or persistent data changed. Reverting autoscaler values does not automatically undo data-plane effects. Validate node readiness, Pending count, pod readiness, service SLO and storage/quorum health; attach sanitized evidence.

## Expected errors
`Forbidden`: RBAC issue; `Metrics API not available`: telemetry unavailable; `No resources found`: potentially no configured autoscaler; `FailedScheduling`: inspect full event and eligibility constraints. Never classify solely from an isolated message.

[Chapter 013](../chapters/013-capacity-resource-pressure-and-autoscaling.md) · [Lab 013](../labs/013-capacity-pressure-read-only-audit.md) · [OCP 4.22 autoscaling](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/machine_management/applying-autoscaling) · [OCP 4.22 nodes](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/working-with-nodes) · [OCP 4.22 pods](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/nodes/working-with-pods).
