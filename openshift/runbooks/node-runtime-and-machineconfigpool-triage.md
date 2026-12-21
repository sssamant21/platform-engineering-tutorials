# Runbook — OpenShift Node Runtime and MachineConfigPool Triage

**Use for:** Unexpected `NotReady` nodes, CRI-O/kubelet symptoms, or MachineConfigPool `Degraded`/stuck `Updating`.  
**OCP baseline:** 4.22, adapt to actual installed version.  
**Risk classification:** Read-only triage; any remediation requires separately approved change.  
**Status:** Draft, not production-certified.

Run commands individually after confirming identity/API against inventory. For each read, require `oc auth can-i` exit 0 and `yes` for the exact verb, resource and namespace: `list` for collections, `get resource/name` for named objects, `watch` for watches. A denied or unavailable read is an evidence gap, not proof of health. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## 1. Establish blast radius and identity

Determine application/customer impact, cluster environment, alert start, recent rollout and affected failure domains. Verify identity and server:

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use the [release projection in Lab 014](../labs/014-upgrade-read-only-preflight.md#procedure) if authorized; stop on target mismatch.

## 2. Collect node and pool conditions

Use [Chapter 003's named runtime pair](../chapters/003-ocp-control-plane-rhcos-crio-and-nodes.md#3-inspect-nodes-roles-and-runtime) and [named configuration convergence checks](../chapters/003-ocp-control-plane-rhcos-crio-and-nodes.md#5-inspect-machineconfigpool-convergence). Check Ready, pressure, lease renewal times, nodeInfo runtime, pool generation/counts/conditions and rollout state; request sanitized failure details from the accountable platform operator owner.

## 3. Correlate workload and control-plane impact

Use [Lab 016's separately authorized project workload and event fields](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up); match selected pod node and object UID with the incident window. Obtain cross-tenant impact and placement as approved aggregate evidence from the platform owner, not an all-namespace scan. For stateful workloads, involve DBRE and storage owners to establish replica placement, attachments, quorum, writer/fencing state and disruption budgets. Stale lease/reachability is not fencing proof. No unredacted event free text, support bundles or credentials in shared records.

## 4. Decision and escalation

| Condition | Recommended next step |
| --- | --- |
| Node NotReady and pool healthy | Investigate node/network/host conditions with platform and infrastructure owners |
| Node Ready and pool Degraded | Diagnose desired/current MachineConfig mismatch and MCO condition |
| Pool Updating during approved maintenance | Check expected rollout stage, timeout and change owner |
| Multiple control-plane failures | Escalate immediately; preserve etcd quorum, avoid ad hoc restarts |
| Read access denied | Record exact resource/action denied and request authorized read scope |

**Do not** use `oc debug node`, `chroot /host`, `oc adm drain`, host reboots, MCO pod deletion, MachineConfig patching or etcd recovery as part of this read-only runbook.

## 5. Required handoff and closure

Escalation package: incident ID, time window, cluster version, sanitized identity, impacted nodes/pools, condition changes, affected applications, recent change, evidence locations, suspected failure domain, recommended next read and named owner.

For remediation, require an approved version-specific runbook with prechecks, maintenance approval, storage and application owner signoff, rollback/forward recovery, and post-change verification. This read-only runbook has **no rollback**, because it makes no cluster changes.

## References

- [Red Hat OCP 4.22 nodes](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/overview-of-nodes)
- [Red Hat OCP 4.22 RHCOS](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/architecture/architecture-rhcos)
