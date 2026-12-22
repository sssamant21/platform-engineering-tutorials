# Chapter 001 — OpenShift Architecture and Cluster Health

**Audience:** Beginner OpenShift administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 001](../labs/001-read-only-cluster-health-audit.md) · [Runbook](../runbooks/cluster-health-triage.md) · [Learning path](../README.md)

## Learning objectives

By the end, you can distinguish an OpenShift control plane from workers, explain what Cluster Operators and Machine Config Pools do, use `oc` to identify the target cluster, and collect read-only health evidence without changing its state. Requires an explicitly authorized isolated non-production cluster and appropriate read-only permissions, or tabletop-only review.

## 1. OpenShift architecture

OpenShift is a supported Kubernetes distribution with a coordinated platform lifecycle. Core components include:

| Component | Administrator concern |
| --- | --- |
| Kubernetes API server | API availability, admission/authentication, control-plane access |
| etcd | Cluster state and quorum; platform-level backup/recovery |
| Scheduler/controllers | Pod placement and workload reconciliation |
| Red Hat Enterprise Linux CoreOS (RHCOS) | Node OS lifecycle and managed configuration |
| CRI-O | Container runtime on RHCOS nodes |
| Cluster Version Operator (CVO) | Cluster release payload and managed Cluster Operators |
| Cluster Operators | Health and lifecycle of platform capabilities |
| Machine Config Operator / Pools | Managed node configuration and rollout status |
| Worker nodes / pods | Application readiness, resources and disruption exposure |

**Important distinction:** Cluster Operators delivered with OCP and managed by the CVO are not the same thing as optional add-on Operators installed through Operator Lifecycle Manager (OLM).

**Architecture path:** Administrator → OpenShift API → control-plane reconciliation → worker-node workloads and managed cluster services.

### Failure domains and ownership

In a conventional three-member etcd deployment, writes require a majority (two members). Losing two members prevents quorum; a node or zone failure can also affect workers, storage and ingress independently. Confirm the actual topology: compact clusters combine roles, single-node clusters lack node-level redundancy, and hosted control planes have different management boundaries. Platform/SRE owns API, Operators and node health; application teams own user-facing SLIs; DBRE owns database replication, backup and restore; security owns access policy and evidence handling. An etcd snapshot protects cluster API state, not persistent volume contents or external database transactions. Use separately tested application/database backup and restore plans.

## 2. Privileges and safe access

Use a workstation with the version-compatible `oc` CLI and a legitimate cluster login. Do not paste credentials into history or screenshots. Login changes local kubeconfig; record any prior context before login. Subsequent examples are read-only at cluster scope. For authentication, follow [Chapter 002](002-ocp-cli-console-and-access.md#2-authenticate-without-exposing-secrets). Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```bash
oc version --client
```

Use interactive login only against an independently approved HTTPS endpoint; never disable TLS verification. A named object needs `get`; a collection needs `list`, with an explicit namespace for namespaced resources. The permission check and read must match; `watch`, metrics and subresources have separate authorization. Avoid `describe` as a default because it can perform secondary reads.

## 3. Read-only cluster audit

For a first example, enter the permission check separately; continue only if it returns exit 0 and `yes`.

```sh
oc auth can-i get clusterversions.config.openshift.io/version
oc get clusterversions.config.openshift.io version -o 'custom-columns=GEN:.metadata.generation,OBSERVED:.status.observedGeneration,DESIRED:.status.desired.version'
```

The desired release is the reconciliation target, not proof that an update completed. Compare generation and observed generation; establish completed/currently attempted release and conditions using [Lab 014 step 2](../labs/014-upgrade-read-only-preflight.md#procedure).

For approved operator, pool and node names, follow the [named platform and compute checks](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up). For workload readiness, use the [approved-project pod and event projections](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up); a successful Job pod is not a failed workload. Use [Lab 013](../labs/013-capacity-pressure-read-only-audit.md) for separately authorized capacity and metrics evidence. Request aggregate cross-tenant evidence from the platform owner rather than collecting every namespace. A projection reduces displayed fields, not API privileges; retain output only in approved evidence storage. A denied or missing check is unknown, never healthy.

## 4. Interpretation checklist

| Signal | Typical steady-state expectation | Follow-up if different |
| --- | --- | --- |
| ClusterVersion | `Available=True`, `Progressing=False` | Review version conditions and planned changes |
| Cluster Operators | `AVAILABLE=True`, `PROGRESSING=False`, `DEGRADED=False` | Named Operator conditions; request scoped owner evidence |
| Nodes | Expected worker/control-plane nodes `Ready` | Named Node/Lease, conditions, pressure and scoped event evidence |
| MachineConfigPools | `UPDATED=True`, `UPDATING=False`, `DEGRADED=False` | Investigate pending configuration and node rollout |
| Pods | Expected replicas healthy; no unexplained restarts | Identify namespace, owner, events and recent changes |
| Resource usage | Headroom according to organization policy | Correlate CPU/memory with limits, reservations and trends |

Do not treat the table as universal: updates, maintenance and cluster topologies alter conditions. Platform SLOs (API success/latency, ingress availability) and application SLOs must be evaluated against the environment’s agreed measurement windows, error budgets and thresholds; Ready/Available alone is not SLO evidence.

## 5. Troubleshooting scenario: one worker is NotReady

**Do not drain, reboot, delete or restart anything during this initial investigation.**

Follow the named Node and Lease checks in [Lab 016](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up). Correlate Ready and pressure reasons, timestamps and infrastructure reachability with the incident window. A missing or stale lease is not fencing proof. For the affected project, correlate selected pod and event fields with the affected node and object UID. Ask platform owners for approved aggregate evidence of other projects; do not scan unrelated tenants.

If stateful services may be affected, involve DBRE and storage owners to assess replication, PVC attachment, disruption budgets and fencing before proposing action.

## 6. Evidence and acceptance

Complete the dedicated [Lab 001](../labs/001-read-only-cluster-health-audit.md). Capture the following in an internal evidence store:

- Sanitized cluster identifier and exact OCP version;
- Identity and current context (never a token);
- ClusterVersion and Cluster Operator health;
- Node and MachineConfigPool health;
- Count and classification of failing pods in the approved project; identify skipped checks separately;
- Findings, unknowns and escalation owner.

**Completion is not assumed.** This written chapter requires a real authorized test and technical review before being marked verified.

## Production safety

This chapter contains no state-changing cluster administration commands. Later chapters on MachineSets, draining, upgrades, SCC/RBAC changes, etcd recovery or storage mutation must use a non-production lab first and an approved change procedure for production.

## References

- [OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [Cluster Operators](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operators/operator-reference)
- [Node health troubleshooting](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/troubleshooting)
- [Overview of nodes](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/overview-of-nodes)
