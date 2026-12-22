# Chapter 014 — OpenShift Upgrade Planning, Gates and Post-Checks

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 014](../labs/014-upgrade-read-only-preflight.md) · [Runbook](../runbooks/upgrade-cvo-mcp-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites
Understand CVO-managed updates, distinguish recommended/available updates from supported paths, build a change plan, and interpret upgrade health without changing the cluster. Prerequisites: approved read-only access to ClusterVersion, ClusterOperators, nodes and MachineConfigPools; installed compatible `oc`; identified cluster, platform type, maintenance owner, change ticket, SLOs and support contacts. Start with [Kubernetes fundamentals](../../kubernetes/README.md), [Chapter 004](004-cluster-operators-cvo-and-update-state.md) and [Chapter 013](013-capacity-resource-pressure-and-autoscaling.md).

## Update model and safety boundaries
The Cluster Version Operator (CVO) reconciles the platform release payload recorded in `clusterversion/version`. Individual Cluster Operators reconcile their own platform components; the Machine Config Operator (MCO) manages node OS/configuration rollouts through MachineConfigPools (MCPs). OLM-installed add-ons have their own lifecycle and compatibility requirements (see [Chapter 011](011-olm-addon-operators-and-machineconfig.md)). A payload transition and a node-pool rollout are different observations; neither alone proves application availability.

### Choose a supported update path

| Strategy | Implications |
| --- | --- |
| Patch (z-stream) | Apply a currently supported edge in the same minor release; patch updates can still disrupt components or nodes. A higher patch number is not proof of eligibility. |
| Minor (y-stream) | Follow sequential supported minor edges, including required intermediate patches; check removed APIs, administrative acknowledgments, add-on compatibility and `Upgradeable` conditions. |
| Control Plane Only (formerly EUS-to-EUS) | Where Red Hat offers the documented path between even-numbered minors, control-plane updates remain sequential. An approved staged worker strategy can reduce worker reboots; this is not a direct two-minor skip or a generic permission to pause pools. |
| Canary worker rollout | Where applicable, the documented custom-pool strategy lets owners test updated workers before expanding exposure. Reserve sufficient remaining capacity, preserve failure-domain/quorum placement and strictly limit time in a paused or mixed-version state. Never improvise a control-plane pause. |

Red Hat's update graph represents permissible source-to-target paths, not every tag in a registry. In production select a supported `stable-*`, `fast-*` or applicable `eus-*` channel through change control; candidate releases may not be supported. The channel influences recommendations, not the currently installed release. Confirm graph, architecture, topology, provider and current advisories; conditional risk changes can invalidate an earlier approval. For disconnected environments follow the dedicated documented path, including mirrored payload integrity/digests, image signatures, registry reachability and credentials and update-service availability as applicable. Do not reinterpret an empty recommendation list as permission to use an arbitrary release image.

**This chapter and lab authorize no cluster mutation.** No update initiation, channel change, MachineHealthCheck/MCP edits, drains/reboots, force flags or manual Operator overrides. Distinguish the read-only update-risk inquiry `oc adm upgrade recommend` from update-request commands. For PostgreSQL, Kafka, MongoDB and Redis, require owners to validate replica placement, quorum (where applicable), disruption budgets, storage performance, backups and application-level recovery.

## Read-only baseline (Linux, macOS, PowerShell and console)

Use [Lab 014](../labs/014-upgrade-read-only-preflight.md) as the canonical per-resource authorization and collection workflow. Check the named ClusterVersion with `get`, separately check `list` for ClusterOperators, MachineConfigPools and nodes, and scope workload observations to approved projects. Avoid blanket collection of tenant pod metadata; a non-Running pod list includes completed jobs and is not an outage count. Sanitize output before sharing.

In the web console use **Administration → Cluster Settings** with an authorized identity to observe update availability, conditions and rollout progress. Observe only; do not save a different channel or select/start an update. The documented `oc adm upgrade recommend` subcommand is a read-only diagnostic available with the appropriate 4.22 CLI and access. It needs a token-based session and permission to query alert data via Thanos for full risk checks. A certificate-only session can omit alert prechecks, so treat that output as incomplete; do not retrieve/export a token or change authentication merely to run it. Use an authorized platform evidence collector if necessary.

A typical healthy ClusterOperator has Available true, Progressing false and Degraded false, but interpret component-specific conditions, reason/message and transition time. A CVO condition/history snapshot should agree with MCP desired/current rollout state: no unexplained paused pool, expected machine, ready and updated counts aligned, no degraded or unavailable members, and node readiness confirmed. Never infer safety solely from green conditions.

## Read-only update eligibility evidence and decision rules

Use the named ClusterVersion field projection in Lab 014; preserve the grouping of the target release and its conditions. Review additional condition messages, risk links and accepted-risk details locally with the designated owner only as necessary:

- `spec.channel` and `spec.desiredUpdate`: record the configured update channel and any desired release; a desired update is not evidence of successful completion.
- `status.desired`, `status.history` and `status.conditions`: distinguish the current reconciliation target, completed/partial history and the CVO's actual state. History is newest-first and bounded; the latest attempted release may be `Partial`. An earlier `Completed` entry is not evidence that the current attempt completed. Compare the requested version **and** release image/digest with `status.desired` and the first history entry. A completed history entry with `verified=false` raises a trust issue; verification of the payload does not certify upgrade preconditions or service health. Blank history, version or verification is an evidence gap, not success.
- `status.availableUpdates`: releases recommended for this cluster by the current graph. `status.conditionalUpdates`: evaluate the risk description, links and `Recommended` condition under the **same** `release.version` and `release.image`. A target found only here may have a known or unassessed risk; a missing condition cannot be interpreted as approval. A conditional entry may also appear in the recommended list after successful risk evaluation, so presence in the conditional list alone does not establish NO-GO. `Recommended=False`/`Unknown` requires a hold, documented risk evaluation and supported-path confirmation with Red Hat if needed. A false recommendation can sometimes be accepted through the documented conditional-update process, but only with explicit owner/change/security approval; it is not the same as forcing an arbitrary unsupported release. Missing graph data or target is NO-GO under this tutorial.
- `status.conditions`: investigate `Failing`, `Progressing`, `Available`, `RetrievedUpdates` and `Upgradeable` when reported (check reason/message, not just the value). `Upgradeable=False` can block a minor update; it does not by itself prove whether any patch is safe. For `AdminAckRequired`, inventory removed APIs and validate/migrate affected workloads before separate approved acknowledgment. Never acknowledge solely to clear a blocker.
- `status.observedGeneration` versus `metadata.generation`: if the controller has not observed the latest configuration, treat the snapshot as potentially stale and investigate before making a decision.

Do not paste raw ClusterVersion JSON or unredacted release pull specifications into public tickets. Record the relevant fields and condition messages in a restricted, sanitized change record. Verify the target's supported update edge and applicable advisories against the exact source version and architecture; disconnected or restricted-network clusters may require additional update-service and release-image checks.

**Go/no-go rule:** Hold if the current transition is partial or still progressing unexpectedly, a required Operator/MCP is degraded, a pool is unintentionally paused, mandatory evidence is incomplete, update preconditions/risks are unresolved, recovery evidence is missing or approvals are absent. Record blocker owner and review time. A healthy CVO is necessary but not sufficient for GO. Re-collect time-stamped evidence immediately before a separately approved update and at each stage boundary; an earlier conditional-risk or capacity decision is not a perpetual approval.

### Worked interpretation (synthetic API excerpt)

The numbers below are fictional release examples for interpreting fields, not a graph recommendation or a complete API object.

```json
{
  "metadata": {"generation": 7},
  "status": {
    "observedGeneration": 7,
    "desired": {"version": "4.22.2", "image": "registry.example.invalid/ocp/release@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
    "history": [{"version": "4.22.2", "image": "registry.example.invalid/ocp/release@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "state": "Completed", "verified": true}],
    "availableUpdates": [{"version": "4.22.4", "image": "registry.example.invalid/ocp/release@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}],
    "conditionalUpdates": [{
      "release": {"version": "4.22.5", "image": "registry.example.invalid/ocp/release@sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"},
      "conditions": [{"type": "Recommended", "status": "False"}]
    }]
  }
}
```

In this fictional snapshot the observed generation matches, and the newest entry for 4.22.2 has the same illustrative image digest and reports Completed and verified. This does not establish cluster or application health. The 4.22.4 candidate can proceed *to evaluation*, not directly to execution. The 4.22.5 candidate is not in the recommended list; hold and examine its risks. If the newest history entry were `Partial`, verification were false, the image differed, or observed generation did not match, further update planning would stop pending clarification. Verify this reasoning against fresh cluster observations before any real decision.

## Production change gates (planning only)
1. **Compatibility (Platform/Security):** Record source/target release and digest, supported edges, recommendations and conditions, provider/architecture, advisory and CVEs, removed APIs, required acknowledgments and any manually maintained cloud credentials.
2. **Dependencies (Platform and application owners):** Qualify classic OLM and cluster extension/add-on compatibility and supported update sequence, storage CSI, ingress/network, APIs/webhooks, external dependencies and certificates. Remove or resolve unsupported overrides through approved supported remediation, not in this lab.
3. **Capacity and data (Platform/DBRE):** Confirm per-zone headroom under node loss/drain, actual PDB selectors and disruption allowance, database quorum/fencing, replication, restore tests and independent platform/data backups. A pre-update etcd backup captures platform API state, not the database/PV bytes. See [Chapter 015](015-etcd-backup-platform-and-application-recovery.md) and [Chapter 017](017-stateful-services-ha-and-data-safety.md).
4. **Governance (change authority):** Named platform, security, application and DBRE approvals; maintenance window, communication, support escalation and stopping rules. Record expected duration per rollout phase, API error budget, app latency/error SLOs, minimum redundant healthy replicas/failure domains, DB lag and storage latency limits, backup age and RPO/RTO. Set values from measured environment baselines and service contracts; no universal timing or CPU threshold. Single-node deployments lack redundant failover capacity and require specific outage/recovery acceptance. In the 4.22 update procedure, Red Hat specifically warns that recovery of a failed single-node update by etcd backup is not officially supported; do not extrapolate the separate topology-specific restore documentation into a guaranteed SNO upgrade recovery mechanism. Confirm the exact support case before approving the change.
5. **Execution (separately approved procedure):** Follow the exact Red Hat guide. Account for MachineHealthCheck handling where applicable before update (not needed for SNO in the regular update procedure), and verify the required checks are restored after successful update. Ordinary updates require applicable pools ready and unpaused; intentionally paused canary pools are a separate documented strategy. No mutation command is provided in this chapter.
6. **Post-check:** Match intended release/digest to the current CVO reconciliation target and **first** history entry, which must be Completed and verified; confirm fresh generation, Operator health, MCP desired/current configuration and counts (including all approved staged pools), node readiness, scoped workload rollout and restart/recovery trends, routes, storage attachment/latency, user SLIs and DB-native health. Verify that any temporarily modified health checks or rollout controls are returned to their approved steady state. Observe through the agreed window and obtain application/DBRE sign-off before closure.
7. **Failure decision:** Halt further discretionary changes and next-stage updates, not the CVO reconciliation loop itself. Preserve evidence and escalate to Red Hat Support. See the recovery boundaries below.

### Recovery is not an OCP version downgrade

- A routine version rollback (changing the desired payload to a prior OCP release) is unsupported. Support-directed recovery normally diagnoses and resolves the component blocking reconciliation, or follows a specifically supported forward/recovery path. If an update is failing to finish, contact Red Hat Support rather than force it, disable guards or edit version history.
- For an update that causes catastrophic unrecoverable conditions, Red Hat's update preparation guide permits consideration of etcd restoration only as a last resort. The recovery procedure requires a matching z-stream backup and static resources from the same backup, applicable topology and support guidance; a pre-update snapshot from a different installed release is **not** a general downgrade method. Document data-loss and external-state divergence risk. The platform backup is distinct from application/PV/database backups.
- A separately approved rollback of a compatible application or configuration may be possible, but database schema changes, data writes or evictions can make it irreversible. Only application/DBRE owners can attest to the consistency and recoverability of their data. Follow the [upgrade runbook](../runbooks/upgrade-cvo-mcp-triage.md) and [recovery chapter](015-etcd-backup-platform-and-application-recovery.md) rather than treating cluster downgrade as a safety net.

## Expected observations and common errors
- `Forbidden`: RBAC scope insufficient; request a scoped read-only evidence collector.
- `Unable to connect to the server`: verify VPN/API endpoint, context and certificate trust without bypassing TLS.
- `Progressing=True`: could indicate ongoing reconciliation; compare messages and timestamps, not an automatic failure.
- `Degraded=True` or MCP degraded: hold change gate; use [upgrade triage runbook](../runbooks/upgrade-cvo-mcp-triage.md).
- No `availableUpdates`: may reflect graph connectivity, channel, eligibility or current version; **do not** invent a target or force an update.

## Practice and validation
Complete [Lab 014](../labs/014-upgrade-read-only-preflight.md) with sanitized evidence, a go/no-go decision and failure scenarios. Lab pass requires commands and interpretation recorded in an authorized isolated cluster; documentation review alone is not a runtime pass.

## References
- [OCP 4.22 — Understanding OpenShift updates](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/understanding-openshift-updates-1)
- [OCP 4.22 — Preparing to update (risk recommendations and recovery)](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster)
- [OCP 4.22 — Performing a cluster update (CLI/console and staged pools)](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/performing-a-cluster-update)
- [OCP 4.22 — ClusterVersion API](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/config_apis/clusterversion-config-openshift-io-v1)
- [OCP 4.22 — Machine configuration and pool status](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/machine-config-index)
- [OCP 4.22 — Updating a disconnected cluster](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/disconnected_environments/updating-a-cluster-in-a-disconnected-environment)
- [OCP 4.22 — Control plane backup and restore](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore)

**Validation status:** Scoped version-specific source and offline syntax/structure review; live execution and independent approval remain pending. Check current official support guidance at change time; this draft is not an upgrade authorization.
