# Chapter 005 — Machine API, MachineSets and Safe Node Operations

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 005](../labs/005-machine-api-node-inventory.md) · [Runbook](../runbooks/machine-api-node-triage.md) · [Learning path](../README.md)

## Learning objectives

Explain the relationship between Machines, MachineSets and Nodes; distinguish installer-provisioned from user-provisioned infrastructure; inventory worker capacity; diagnose an unhealthy Machine without changing cluster state; and design a safe maintenance plan that protects stateful workloads.

**Prerequisite:** Chapters [003](003-ocp-control-plane-rhcos-crio-and-nodes.md) and [004](004-cluster-operators-cvo-and-update-state.md). General Kubernetes node lifecycle is covered in [Kubernetes Chapter 047](../../kubernetes/chapters/047-cordon-drain-and-node-maintenance.md).

## 1. Machine API architecture and scope

A **Node** is the Kubernetes representation of a compute host. A **Machine** is a declarative infrastructure resource, when supported, representing a host/VM that should exist. A **MachineSet** manages a desired number of Machines, broadly analogous to how ReplicaSets manage pods. The **Machine API Operator** provides Machine API components in supported configurations.

Not all OpenShift installations use the Machine API to manage worker nodes. On user-provisioned infrastructure, bare-metal or other configurations, machinesets might be absent or managed differently. **Never infer that a Node is safe to delete because no Machine object matches it.**

| Object | Main purpose | Typical scope |
| --- | --- | --- |
| `nodes` | Kubernetes host status, capacity and pod placement | Cluster |
| `machines.machine.openshift.io` | Provisioning state and infrastructure mapping | `openshift-machine-api` |
| `machinesets.machine.openshift.io` | Desired Machine replica management | `openshift-machine-api` |
| `machinehealthchecks.machine.openshift.io` | Optional remediation rules | `openshift-machine-api` |
| `machineconfigpools` | OS configuration rollout across node pools | Cluster |

MachineSet availability, autoscaling support and provider details are platform-specific. Control-plane Machine management must not be assumed equivalent to worker MachineSet management.

## 2. Before any diagnosis

Verify your cluster identity, access and recent change window. These commands do not mutate cluster state:

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Follow the [authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access) for each named read. The Machine API Operator or resources may be absent on a topology where they are not supported; verify the installation model with the owner before marking **not applicable**. Absence where expected, or authorization failure, is an unresolved finding. Do not request cluster-admin just to make the exercise pass.

## 3. Read-only inventory

Start with the version, named Machine API ClusterOperator and approved Node/Lease and pool evidence from [Lab 016](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up) and [Lab 014 step 2](../labs/014-upgrade-read-only-preflight.md#procedure). Use the [named MachineSet replica fields](../labs/013-capacity-pressure-read-only-audit.md#3-usage-and-machine-scaling-optional) where supported. Ask the platform owner for sanitized aggregate inventory and MachineHealthCheck policy/remediation evidence when necessary.

For one approved Machine, substitute its name in both commands. Execute the second only after exit 0 and `yes` from the first.

```sh
oc auth can-i get machines.machine.openshift.io/example-machine -n openshift-machine-api
oc get machines.machine.openshift.io example-machine -n openshift-machine-api -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,PHASE:.status.phase,NODE:.status.nodeRef.name'
```

Map the Machine's node reference to a separately authorized Node read; resource names need not match. A missing reference can mean the Node is not yet associated; correlate phase, timing and owner/provider evidence before concluding failure. If the API is absent or forbidden, distinguish topology applicability from an evidence gap. Use the approved-project pod and event evidence in [Lab 016](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) to assess workload impact instead of all-namespace queries.

**Security:** Do not collect raw Machine YAML, provider configuration or unrestricted event messages. Selected fields still contain infrastructure identifiers: store them privately and sanitize conclusions. Request any more sensitive provider or remediation evidence through its accountable owner.

## 4. Diagnose discrepancies

| Symptom | Investigation | Avoid |
| --- | --- | --- |
| Machine `Provisioning` for too long | Machine conditions/events, cloud quotas, infrastructure credentials and provider health | Repeatedly deleting the Machine |
| Machine `Failed` | Provider error, quotas, image, network, IAM, bootstrap and remediation events | Assuming the Node can be removed |
| Node `NotReady` while Machine exists | Node conditions, kubelet/network/OS health and Machine state | Rebooting before checking workload placement |
| MachineSet desired differs from available | Check scaling changes, provisioning, capacity and MachineHealthChecks | Blindly increasing replicas |
| Node exists but Machine absent | Check installation model and infrastructure ownership | Treating absence as an automatic defect |
| MachineConfigPool updating/degraded | Inspect MCP and related nodes; check for active upgrade | Manual OS edits or forced configuration changes |

**Important:** A Machine's `Running` phase does not guarantee that its Node is `Ready`, and a Ready Node does not by itself establish storage/application health.

## 5. Node maintenance decision gates (plan only)

This chapter does **not** instruct you to execute a production drain. A separate approved maintenance procedure must validate:

1. **Cluster state:** control-plane and etcd quorum, Cluster Operators, upgrade state, MachineConfigPools, capacity and incident activity.
2. **Workload resilience:** node role, critical DaemonSets, replicas, anti-affinity, topology spread, PodDisruptionBudgets and any local storage.
3. **DBRE impact:** Kafka partition replicas/ISR, PostgreSQL leader/replica roles and replication lag, Redis persistence/replication, PV access modes and CSI attachment.
4. **Drain feasibility:** sufficient destination capacity, tolerations, taints, resource requests, eviction behavior and graceful termination times.
5. **Approval:** named platform, application and DBRE owners, maintenance window, user impact, monitoring, rollback criteria and escalation contacts.

**Reference only — do not execute without approval:**

```bash
# STATE-CHANGING EXAMPLES — NOT PART OF THIS LAB
# oc adm cordon <node-name>
# oc adm drain <node-name> --ignore-daemonsets
# oc adm uncordon <node-name>
```

PodDisruptionBudgets constrain voluntary evictions; they do not guarantee resilience to involuntary failures, and Deployment rolling updates are governed by the Deployment strategy. Drain may block on PodDisruptionBudgets or unmanaged pods. Do not add `--force`, `--delete-emptydir-data`, or disable eviction as a workaround without explicit data-loss and application-owner assessment. A successful drain does not mean a database has successfully failed over.

## 6. Lab and assessment

Complete [Lab 005 — Machine and Node Inventory](../labs/005-machine-api-node-inventory.md). Use [Machine API and Node Triage](../runbooks/machine-api-node-triage.md) for an incident-ready investigation template.

**Acceptance:** Identify topology, match Machines to Nodes where supported, explain any discrepancy, document one simulated node failure, and produce a maintenance go/no-go assessment without executing changes. Runtime evidence and independent review remain pending.

## References

- [OpenShift 4.22: Machine management](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/overview-of-machine-management)
- [OpenShift 4.22: Nodes](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/overview-of-nodes)
- [OpenShift 4.22: Machine Config Operator](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/machine-config-index)
