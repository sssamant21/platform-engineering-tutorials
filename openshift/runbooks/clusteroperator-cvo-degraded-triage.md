# Runbook — Cluster Operator / CVO Degraded Triage

**Status:** Educational reference; no live cluster validation or independent review performed; not production-approved.

**Scope:** Read-only first response for Cluster Operator degradation or unexpected cluster update state on OCP 4.x.  
**Reference baseline:** OCP 4.22. Verify target release and topology.  
**Safety:** No restart, patch, upgrade, force-update, delete or rollback actions are authorized by this runbook.

## Triggers

- ClusterOperator `Available=False` or `Degraded=True`.
- ClusterVersion `Failing=True` or unexpected `Progressing=True`.
- Cluster update stalls or Operator condition messages indicate persistent failure.

Run commands individually after confirming identity/API against inventory. For each read, require `oc auth can-i` exit 0 and `yes` for the exact verb, resource and namespace: `list` for collections, `get resource/name` for named objects, `watch` for watches. A denied or unavailable read is an evidence gap, not proof of health. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Procedure

### 1. Confirm impact and identity

Identify affected business services, alert start time, ongoing maintenance/change ID, cluster and incident commander. Verify the active target:

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

### 2. Capture release and Operator conditions

Follow [Chapter 004's named release and scoped Operator evidence](../chapters/004-cluster-operators-cvo-and-update-state.md#3-inspect-the-cluster-release), then its named pool/node configuration checks where authorized. Obtain aggregate counts from the platform owner when list access is denied. Distinguish newest attempted from completed release. Do not collect raw objects or messages; record missing evidence separately.

### 3. Distinguish expected progress from failure

- During an approved update, `Progressing=True` may be expected; check timing and actual condition messages.
- `Degraded=True` represents persistent divergence, but an Operator may remain `Available=True`; validate application impact separately.
- `Available=False` indicates component availability problems; correlate with service health.
- `Upgradeable=False` is a safety gate. Do not force past it.
- `Failing=True` in ClusterVersion requires urgent platform-owner escalation.

### 4. Narrow scope

Use the named Operator reason and transition time. Request required sanitized condition details and related names from its owner. Confirm the actual separately approved namespace, then use [Lab 016 project workload and event projections](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up). Do not infer namespace names from Operator names or collect unredacted logs/events; request a scoped handoff for further evidence. Evaluate node, pool, storage, network or API impact according to the failure domain, with separate authorization for each read.

### 5. Escalate and preserve evidence

Record sanitized environment, version, Operator, condition transitions, upgrade history, workload impact, recent changes, RBAC limitations, relevant events, owner, and recommended next diagnostic action. Engage platform SRE and, for stateful workloads, DBRE/application owners.

## Prohibited shortcuts

Do not directly patch `ClusterVersion`, change channel, force an upgrade, delete ClusterOperators, manually edit CVO-managed objects, restart platform pods or drain nodes as first response. Such actions can worsen quorum, availability or storage attachment problems.

## Recovery decision / rollback

This runbook makes no state changes, so no rollback is needed. If a corrective change is required, obtain a separate supported version-specific remediation runbook with approvals, prerequisites, failure-domain/quorum and PVC checks, backup/recovery readiness, maintenance window, expected conditions, and post-change acceptance. An in-place version downgrade is unsupported; pursue supported update recovery or forward remediation with the platform owner/Red Hat support. The [OCP 4.22 update preparation guide](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster) allows consideration of etcd restoration only as a last-resort response to an unrecoverable catastrophic update failure; involve Red Hat support and verify the topology, matching z-stream backup and documented recovery procedure. This is distinct from a supported routine version rollback and does not restore PV data or external databases.

## References

- [Understanding OpenShift updates](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/understanding-openshift-updates-1)
- [Installation validation and cluster version](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/validation_and_troubleshooting/validating-an-installation)
- [Red Hat Operator troubleshooting](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/getting-support)

[Chapter 004](../chapters/004-cluster-operators-cvo-and-update-state.md)
