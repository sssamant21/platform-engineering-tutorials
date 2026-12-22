# Chapter 004 — Cluster Operators, CVO and Update State

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** 60 minutes (15 min concepts, 30 min read-only lab, 15 min incident triage)  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 004](../labs/004-clusteroperator-cvo-read-only-audit.md) · [Runbook](../runbooks/clusteroperator-cvo-degraded-triage.md) · [Learning path](../README.md)

## Learning objectives

1. Explain how the Cluster Version Operator (CVO) reconciles the cluster release payload and collects Cluster Operator status.
2. Distinguish `ClusterVersion`, `ClusterOperator`, and OLM-installed add-on Operators.
3. Interpret `Available`, `Progressing`, `Degraded`, `Upgradeable`, and `Failing` in context.
4. Perform a safe read-only health investigation and document escalation evidence.
5. Identify why update initiation, force updates and manual spec patches are outside this lab.

For Kubernetes controllers and reconciliation basics, see [Kubernetes Chapter 003](../../kubernetes/chapters/003-kubernetes-architecture-and-components.md). For node and MachineConfigPool relationships, see [Chapter 003](003-ocp-control-plane-rhcos-crio-and-nodes.md).

## 1. OpenShift lifecycle model

The CVO monitors the singleton `ClusterVersion` object, reconciles the desired release and manages OpenShift platform components delivered with the release payload. A `ClusterOperator` object reports conditions for a platform capability such as `authentication`, `ingress`, `network`, `etcd`, or `machine-config`. The CVO aggregates health and update progress.

**Do not confuse these with OLM add-on Operators:** OLM-managed Operators generally use Subscriptions, InstallPlans and ClusterServiceVersions (CSVs). Default platform Cluster Operators are CVO-managed and do not have OLM Subscriptions. See Chapter 011 for OLM administration.

| Resource | What it describes | Read-only inspection |
| --- | --- | --- |
| `clusterversion.config.openshift.io/version` | Desired/current release, update channel, history and conditions | Lab 014 named release projection |
| `clusteroperators.config.openshift.io` | Availability, progression and degradation of platform components | Lab 014 selected condition inventory (when authorized) |
| `machineconfigpools.machineconfiguration.openshift.io` | Node configuration rollout and convergence | Lab 011 named pool evidence |

### Condition semantics

| Condition | Interpretation | Important nuance |
| --- | --- | --- |
| ClusterOperator `Available=True` | Operator's managed capability is available | Does not prove every application is healthy |
| ClusterOperator `Progressing=True` | Component moving toward a new state | May be normal during an approved update |
| ClusterOperator `Degraded=True` | Persistent deviation from required state | Investigate; not proof of immediate user downtime |
| ClusterOperator `Upgradeable=False` | An update-related safety concern | Read exact reason/message; can block minor-version updates; do not infer a supported patch path |
| ClusterVersion `Available=True` | Current release available | Pair with `Progressing` and `Failing` |
| ClusterVersion `Failing=True` | Cannot reach desired state | Escalate urgently with impact and condition details |
| ClusterVersion `Invalid=True` | Invalid desired state | Do not manually patch the object as a shortcut |

**Steady-state baseline:** Typically ClusterVersion `Available=True`, `Progressing=False`, `Failing=False`; Cluster Operators `Available=True`, `Progressing=False`, `Degraded=False`. During approved updates, transient progression is expected. An Operator can be degraded but still available, so correlate with user impact and condition messages.

## 2. Safe preflight

All `oc` operations below are read-only and require the corresponding RBAC grants. Use the approved cluster inventory to confirm the endpoint.

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use the [Chapter 001 authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access). Use separate named checks for the specific Operator, pool or node; collection grants are optional only with explicit scope approval. Record denials without privilege escalation.

## 3. Inspect the cluster release

Use only the [named ClusterVersion permission/read pair in Lab 014 step 2](../labs/014-upgrade-read-only-preflight.md#procedure). Compare generation and observed generation, requested target, reconciliation target, first (newest attempted) history row, verified/completed state, channel, and Available/Progressing/Failing conditions.

The desired version is not proof of completion. Recommended or conditional targets are not approval. Compare the exact image/version and risks through the authorized update owner. Do not print full condition messages, extension data or raw object output; a selected-field report can still contain sensitive image locations and identifiers. If quoting fails, record the gap rather than broadening output.

**Illustrative interpretation, not observed:** a newest history row marked Partial with Progressing=True is not a completed release; compare elapsed time and rollout status to the approved maintenance window.

## 4. Inspect Cluster Operators

Use the [named ClusterOperator pair in Lab 016](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up) for the affected component. The optional [Lab 014 Operator inventory](../labs/014-upgrade-read-only-preflight.md#procedure) has its own list check; request aggregate counts from platform if collection access is not approved. Check type/status, reason and transition time. A Degraded Operator may remain Available; correlate with update state and user-facing SLIs.

Related object references are clues, not a grant to inspect them. Confirm actual operand namespaces and names from the component owner and official documentation. Use [Lab 016 project workload and event projections](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) only in the separately authorized namespace; do not collect raw event text or assume the Operator name maps to a namespace. Request the minimum sanitized message/related-object evidence when necessary.

## 5. Check node configuration convergence

Follow [Lab 011's named pool and node configuration pairs](../labs/011-olm-machineconfig-read-only-audit.md#selected-field-evidence-pairs) and Lab 016 Node/Lease checks. Compare generation, pause state, current/desired configuration, counts, reasons and rollout timing to the approved window. A stuck pool, unexpected node NotReady, or persistent Operator Degraded condition requires investigation, not an immediate reboot or force update.

## 6. Incident scenario: ingress Degraded, cluster Available

A hypothetical alert reports `clusteroperator/ingress` with `Degraded=True` while ClusterVersion remains `Available=True`.

1. Verify the current context, release and change window.
2. Capture the named ingress Operator conditions and the authorized release evidence from sections 3–4.
3. Compare the selected reason and transition time; request the sanitized exact cause or related-resource evidence from the owner if required.
4. Correlate ingress/router pod readiness and externally observed route availability; a degraded condition alone does not establish outage scope.
5. Document business impact, cluster version, recent changes, evidence and escalation owner.
6. Do not patch the ClusterOperator, restart router pods, or change the update channel without an approved recovery procedure.

Use [the Cluster Operator triage runbook](../runbooks/clusteroperator-cvo-degraded-triage.md) and [Lab 004](../labs/004-clusteroperator-cvo-read-only-audit.md).

## 7. Production change boundary

**No update or configuration mutation is performed here.** Updating the cluster, changing `ClusterVersion.spec`, bypassing `Upgradeable=False`, modifying release channels, deleting Operator resources or restarting platform pods requires separate supported procedures and change approval. Before any such change, record compatibility, upgrade path, control-plane health, etcd recovery readiness, storage and stateful-workload risks, rollback/forward-recovery strategy and validation owners. Red Hat does not support reverting an updated cluster to an earlier OCP version as an in-place rollback. For failed/stalled updates, diagnose the blocking condition and use the supported recovery/forward-update procedure with Red Hat support when needed. The [OCP 4.22 update preparation guide](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster) allows consideration of etcd restoration only as a last-resort response to an unrecoverable catastrophic update failure; involve Red Hat support and verify the topology, matching z-stream backup and documented recovery procedure. This is distinct from a supported routine version rollback and does not restore PV data or external databases. See [OCP 4.22 etcd recovery](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore).

## Acceptance

A learner must explain CVO vs OLM, classify each relevant condition, collect sanitized version/Operator evidence, identify a non-mutating next step, and state when to escalate. This chapter is **drafted only** until a permitted cluster lab and independent review are completed.

## References

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [Understanding OpenShift updates — 4.22](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/understanding-openshift-updates-1)
- [Cluster version and status validation — 4.22](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/validation_and_troubleshooting/validating-an-installation)
- [Troubleshooting Operator issues — 4.22](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/getting-support)
- [OCP 4.22 ClusterOperator API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/config_apis/clusteroperator-config-openshift-io-v1)
