# Chapter 003 — OpenShift Control Plane, RHCOS, CRI-O and Node Architecture

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** 60 minutes (15 min concepts, 30 min read-only lab, 15 min triage and evidence)  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 003](../labs/003-control-plane-rhcos-crio-node-inventory.md) · [Runbook](../runbooks/node-runtime-and-machineconfigpool-triage.md) · [Learning path](../README.md)

## Learning objectives

1. Identify control-plane and worker-node roles in the real cluster.
2. Explain how the Kubernetes API, etcd, scheduler and controllers relate to OpenShift platform Operators.
3. Understand Red Hat Enterprise Linux CoreOS (RHCOS), Ignition, CRI-O, kubelet and Machine Config Operator (MCO) responsibilities.
4. Trace a node from its API object to its MachineConfigPool without modifying configuration.
5. Distinguish read-only inspection from privileged node-debug or configuration operations.

For generic Kubernetes architecture and etcd concepts, refer to [Kubernetes Chapter 004](../../kubernetes/chapters/004-control-plane-worker-nodes-and-etcd.md). This chapter focuses on **OpenShift-specific operational surfaces**.

## 1. Production architecture and responsibility boundaries

On a standard standalone deployment control-plane nodes use RHCOS; supported worker OS options depend on release and platform. See [OCP 4.22 installation architecture](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/architecture/architecture-installation). Typical OpenShift control-plane nodes host components that implement cluster state and reconciliation. Worker nodes run scheduled workloads. Compact, single-node, hosted-control-plane and provider-managed topologies differ; **do not assume a three-control-plane / three-worker deployment**.

| Component | Function | Operator diagnostic surface |
| --- | --- | --- |
| kube-apiserver | Authenticated cluster API | Named kube-apiserver ClusterOperator conditions |
| etcd | Durable cluster state, quorum-sensitive | Named etcd ClusterOperator conditions |
| scheduler and controller-manager | Placement and reconciliation | Related Cluster Operators and control-plane pod health |
| CVO (Cluster Version Operator) | Manages release and platform Operator lifecycle | Selected release and Operator condition fields |
| RHCOS | OpenShift node operating system on standard supported installations | Node OS image, node conditions and MachineConfigPool status |
| CRI-O | Container runtime integrated with kubelet | Node runtime version and kubelet/node symptoms |
| MCO | Reconciles managed OS and kubelet-related configuration | Named MachineConfigPool and Machine Config Operator conditions |
| Machine API (when installed) | Infrastructure-backed machine lifecycle | Machine/MachineSet objects; not universally present |

**Key distinction:** A Kubernetes `Node` is not the same resource as a Machine API `Machine`; a MachineConfigPool describes managed node configuration convergence, not the availability of a particular application. Do not conflate CVO-managed Cluster Operators with OLM-installed add-on Operators.

RHCOS is designed for cluster-managed operation. Ignition provisions first-boot configuration; ongoing supported node configuration changes normally use MachineConfig and other supported OpenShift APIs. Manual host changes can be overwritten or conflict with reconciliation.

## 2. Preflight: identity, version, authorization

All commands in this chapter after an existing authorized login are read-only. Confirm your target cluster from an independent inventory.

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use the [Chapter 001 authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access) and [Lab 014 release evidence](../labs/014-upgrade-read-only-preflight.md#procedure). Named reads require their own `get` checks; approved collection reads require `list`. Do not elevate to obtain missing evidence.

## 3. Inspect nodes, roles and runtime

Ask the platform owner for the approved node name, role/topology mapping and sanitized aggregate counts. Role labels describe configured roles, not proof of placement. For named runtime information, substitute the same approved node in both commands; run the second only when the permission check returns exact `yes` and exit 0.

```sh
oc auth can-i get nodes/example-node
oc get nodes example-node -o 'custom-columns=NAME:.metadata.name,OS:.status.nodeInfo.osImage,RUNTIME:.status.nodeInfo.containerRuntimeVersion,KUBELET:.status.nodeInfo.kubeletVersion,KERNEL:.status.nodeInfo.kernelVersion'
```

The [named Node and Lease checks in Lab 016](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up) add readiness, pressure, heartbeat and scheduling state. The runtime projection omits system UUIDs, boot/machine IDs, addresses and full labels. Output still contains private infrastructure identifiers. If native PowerShell quoting or any read fails, record the gap and request scoped owner evidence rather than substituting a broader read.

**Expected interpretation:** On a conventional RHCOS node, OS image identifies RHCOS and container runtime commonly reports `cri-o://...`. Compare with the exact release, topology and configured node roles. A reported version does not prove runtime health.

## 4. Map the control plane to Operators and pods

Use [Lab 016's named ClusterOperator condition pair](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up) separately for approved names such as kube-apiserver, etcd, kube-scheduler and kube-controller-manager. Use the [approved-project workload and event fields](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) only for a separately authorized control-plane namespace (for example, openshift-kube-apiserver or openshift-etcd on conventional installations). Do not infer the namespace from the Operator name; confirm topology and ownership.

Cluster Operator `Available=True`, `Progressing=False`, `Degraded=False` is a typical steady-state expectation, **not a universal requirement during approved updates**. A control-plane namespace may contain static-pod revision management and supporting pods; a successful Job or revision-management pod is not automatically a failure. Compare the approved change record with condition times; request selected revision/owner details from the platform owner. Never attempt direct etcd access, static-pod deletion or manual manifest editing as a diagnostic shortcut.

## 5. Inspect MachineConfigPool convergence

Use [Lab 011's named pool and node configuration evidence](../labs/011-olm-machineconfig-read-only-audit.md#selected-field-evidence-pairs) for the independently approved existing pool and node, and Lab 016's named machine-config ClusterOperator pair. Compare observed generation, paused state, desired/current configuration, counts and Updated/Updating/Degraded conditions. During a controlled rollout, `Updating=True` may be expected; an intentionally paused pool can delay convergence. Selected reasons are not full failure messages; obtain sanitized specific causes only through the authorized component owner.

**Do not create or patch MachineConfigs in this lab.** A seemingly small change can cause node reconfiguration, drains and reboots, impacting StatefulSets, PVC attachment, availability and quorum.

## 6. Diagnostic scenario: worker Ready but pool Degraded

A worker is `Ready`, but the named pool reports `Degraded=True`.

1. Confirm the cluster and whether a rollout is approved/in progress.
2. Repeat the named pool/configuration and machine-config Operator checks from section 5.
3. Correlate the selected configuration annotations, conditions, scoped project events and owner-supplied workload placement.
4. Capture the exact degraded reason, change identifier and timestamp.
5. Escalate to the OpenShift platform owner; do not edit annotations, restart MCO components or reboot the node without an approved procedure.

A `Ready` node does not prove that desired OS configuration has converged. Conversely, a temporarily `UPDATING` pool may be normal during a rollout.

## 7. Failure patterns and safe responses

| Symptom | Possible cause | Read-only next step |
| --- | --- | --- |
| `Forbidden` | RBAC lacks cluster scope | `oc auth can-i`; request least privilege |
| Node `NotReady` | Kubelet, network, resource pressure, host failure | Named Node/Lease and scoped workload/event evidence |
| CRI-O runtime version missing/unexpected | Runtime reporting or node type difference | Inspect nodeInfo and cluster release |
| MachineConfigPool `Degraded` | Configuration rollout failure | Named pool/configuration and machine-config Operator conditions |
| API/etcd Operator `Degraded` | Control-plane availability or reconciliation issue | Named Operator conditions; escalate with sanitized evidence |
| `NotFound` for MachineConfigPool | Different pool names or restricted resource visibility | Verify approved pool name, topology, context and permissions |

## 8. Production change and recovery boundaries

This chapter performs **no cluster mutations**. Local login and context selection can update kubeconfig; restore the prior context if needed. If an investigation suggests node replacement, MCO intervention, control-plane restart or etcd recovery, stop and obtain the separate approved runbook with:

- current quorum/replica and failure-domain assessment;
- change owner, impact and maintenance window;
- application/DBRE review for stateful workloads;
- backup/recovery evidence and forward-recovery decision (do not treat etcd restore as a release downgrade or a database/PV backup);
- post-change validation of Operators, MachineConfigPools, nodes, application readiness and storage.

Complete [Lab 003](../labs/003-control-plane-rhcos-crio-node-inventory.md) and use the [node configuration triage runbook](../runbooks/node-runtime-and-machineconfigpool-triage.md). No actual cluster validation is implied.

## References

- [Red Hat OCP 4.22 RHCOS architecture](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/architecture/architecture-rhcos)
- [Red Hat OCP 4.22 node overview](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/overview-of-nodes)
- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OCP 4.22 Node API (nodeInfo fields)](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/node_apis/node-v1)
