# Runbook — OpenShift PVC, PV and CSI Storage Triage

**Scope:** OCP 4.x, storage provisioning and mount/attachment incidents. **Change class:** Read-only diagnosis; all remediation requires separate approved change. **Status:** Draft, not runtime validated.

## Trigger and impact

PVC Pending, failed dynamic provisioning, mount/attach errors, stalled filesystem expansion, unexpected volume loss or database pod unavailability.

Identify affected namespace, application, PV/PVC, cluster, incident severity, recovery objective, business owner and storage/DBRE on-call.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Read-only triage

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use [Lab 008's named selected-field pairs](../labs/008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization) starting with the approved claim and consumer, then only the actual referenced PV/class and owner-supplied attachment/snapshot names where applicable and authorized. Confirm matching claim reference namespace/name/UID; stop dependent investigation if the reference is inconsistent or unknown. Confirm StorageClass volumeBindingMode before interpreting Pending. A Bound claim is not proof of successful mount or database health.

Correlate the consumer and claim with [Lab 016 namespace-only selected workload/event evidence](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) by UID/reason and time. Use separately authorized named Operator evidence and storage-owner backend telemetry for driver health. Do not list every PV, attachment or CSI driver or capture unrestricted object/event output. VolumeAttachment is relevant only to attachable CSI volumes; absence alone is not a fault. Request minimum sanitized messages and writer/attachment details from the owner.

## Decision tree

| Observation | Next action |
| --- | --- |
| `Forbidden` | Record missing RBAC, request scoped investigation by authorized owner |
| Pending PVC + WaitForFirstConsumer | Verify consumer pod, scheduler events, topology; do not provision blindly |
| Pending PVC + provisioner failure | Check StorageClass, CSI Operator/driver availability, backend capacity |
| Bound PVC + pod mount failure | Check pod events, node/zone, CSI driver and backend telemetry |
| Multi-attach or stale attachment | Escalate to storage and workload owners; establish old-node writer/fencing state before considering detachment |
| Expansion blocked | Compare requested and observed capacity and controller/node resize state; check class/driver support and volume mode; do not attempt shrink |
| Snapshot exists but readiness/restore evidence missing | Check named snapshot and bound content under approved access; route driver readiness to storage, data consistency/restore to DBRE |
| Data loss or accidental deletion | Preserve evidence; invoke approved application-consistent restore plan |

Use the [Lab 008 named, selected-field evidence](../labs/008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization) for bounded PVC resize, attachment and snapshot inspection instead of copying raw object dumps. Interpret the indicators and failed-expansion recovery boundary in [Chapter 008](../chapters/008-persistent-storage-pv-pvc-storageclass-and-csi.md#expansion-distinguish-the-requested-size-from-usable-capacity).

### Non-graceful node failure: stop and prove writer isolation

A NotReady/Unknown node or API communication loss is not proof that the physical/virtual machine is powered off or that the old writer cannot access storage. Platform and storage owners must independently establish the machine power/fencing state and current backend attachment; DBRE must establish database writer identity, quorum and durability. If any is unknown, **HOLD**. Red Hat's 4.22 storage guide describes an out-of-service taint for eligible non-graceful shutdowns to trigger automatic detachment; it is a separate, approved recovery action, not a diagnostic step or a substitute for fencing. Do not apply the taint to a merely unreachable or restarting node and do not manually delete VolumeAttachment objects. Where applicable, verify driver/topology support and rehearse recovery in isolation; require post-action single-writer, attachment, mount, data-consistency and application SLO evidence.

## Production guardrails

Do not execute `oc delete pvc`, `oc delete pv`, `oc patch pv`, force detach, manual VolumeAttachment deletion, node drain or database restart as an initial response. Those operations can cause irreversible loss or split-brain. Coordinate with platform/storage, DBRE and application owners; security approves access/encryption or key-management exceptions and the change authority approves the bounded action. Confirm the environment-specific RPO/RTO and latency/free-space/replication thresholds, quorum, application replication, backend snapshots and independently tested restore. Never rely on a volume snapshot as proof of a consistent database backup. etcd recovery alone does not recover underlying PV or database contents.

## Escalation package

Record sanitized context, time window, impacted service, PVC/PV and StorageClass identifiers, event reasons/timestamps and approved sanitized owner findings, CSI/Operator health, node/zone, known changes, current data protection state, and proposed next step. Exclude kubeconfig, credentials and secret values.

## Recovery and rollback

This runbook makes no changes, so rollback is not applicable. A separate approved remediation plan must define success criteria, data-consistency checks, recovery point, change authority and rollback feasibility before any state-changing command.

## References

- [Red Hat OpenShift 4.22 persistent storage](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage)
- [Kubernetes persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [OCP 4.22 Storage guide, chapter 10 (non-graceful node shutdown)](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/storage/index)
