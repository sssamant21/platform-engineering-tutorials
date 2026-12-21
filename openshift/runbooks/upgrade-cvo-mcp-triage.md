# Runbook — Upgrade, CVO and MachineConfigPool Triage

**Status:** Draft / not production-certified. **Scope:** Read-only investigation of a failed, blocked or stalled OCP 4.22 update. **Owner:** Platform/SRE incident commander with Red Hat Support escalation as needed.

## Trigger and immediate safety
Trigger: CVO Progressing unexpectedly long, Degraded ClusterOperator, degraded MCP, NotReady nodes or application SLO breach during a planned update. Freeze unrelated changes and further discretionary update stages; do not attempt to halt the CVO reconciliation loop. **Do not** force update, edit ClusterVersion desired version, change MHC/MCP pause state, reboot/drain nodes or restore etcd from this runbook. Declare severity using actual customer impact and change policy.

## Read-only triage and least-privilege preflight
**Prerequisites:** approved incident/change scope, a known cluster context, a compatible `oc` client, and an identity authorized for each requested resource. `oc auth can-i` checks are advisory; a subsequent request can still fail. A denied permission is a stop for that specific query, not a reason to elevate privileges. Use the per-resource manual checks in [Lab 014](../labs/014-upgrade-read-only-preflight.md); production incident reads require a separate approved scope and do not constitute lab execution. Cluster-wide events can expose other tenants and are optional; prefer the affected project or Operator namespace.

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```sh
# Linux/macOS; each collection query needs its own list permission.
oc auth can-i get clusterversions.config.openshift.io/version
oc auth can-i list clusteroperators.config.openshift.io
oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
oc auth can-i list nodes
oc auth can-i list events -n <approved-project>
```

```powershell
# PowerShell; identical checks, no shell-specific variable interpolation.
oc auth can-i get clusterversions.config.openshift.io/version
oc auth can-i list clusteroperators.config.openshift.io
oc auth can-i list machineconfigpools.machineconfiguration.openshift.io
oc auth can-i list nodes
oc auth can-i list events -n <approved-project>
```

Run each command individually after its matching authorization check returns exact `yes` and exit code 0; skip `no`, malformed responses and nonzero status. Substitute an approved project before using the event commands; never paste a whole block without these manual checks.

```sh
oc get clusterversion version -o json
oc get clusteroperators
oc get machineconfigpools
oc get nodes
oc get events -n <approved-project> --sort-by=.metadata.creationTimestamp
```

The ClusterVersion JSON and events may expose infrastructure metadata; sanitize before sharing. If events are denied, omit that query and request scoped evidence from the platform owner. For a named follow-up, independently check `oc auth can-i get clusteroperators.config.openshift.io/<name>`, `oc auth can-i get machineconfigpools.machineconfiguration.openshift.io/<name>` or `oc auth can-i get nodes/<name>` respectively. Describe commands may issue secondary reads (node pod/event data across namespaces, for example); prefer scoped named `oc get` with selected fields, and use describe only when those secondary reads are explicitly approved. Do not collect unrelated tenant metadata.

**Expected:** authorization checks return `yes` or `no`; authorized collection reads return objects or an empty result. **Errors:** `Forbidden` means insufficient RBAC, `Unauthorized` means invalid/expired authentication, missing resource types may indicate API discovery/version mismatch, and timeouts require network/API escalation. Never paste credentials, raw kubeconfig, or unsanitized JSON into tickets.

Read CVO history (newest Completed/Partial), desired target, observed generation and conditions; correlate timestamps/reason/messages with MCP rollout state and node readiness. Events are short-lived; a missing event does not prove nothing happened. Examine MCP pause state, desired/current configuration and machine/ready/updated/unavailable/degraded counts under the authorized scope. Avoid exporting Secrets or sensitive full diagnostic archives.

## Decision tree
- **API unreachable:** verify network, DNS, VPN, endpoint and authorized access; escalate to control-plane/platform owners.
- **CVO Failing / update blocked:** capture exact condition reason, target and timestamps; distinguish stale observation, partial rollout, `Upgradeable=False`, missing recommendation data, conditional risk and payload retrieval/trust issues. Inspect the relevant blocking component and contact Red Hat Support for a failing update. Do not use force or bypass an acknowledgment/risk gate.
- **MCP degraded / node NotReady:** assess rollout counts and current/desired config, unplanned pauses, disruption/PDB or storage/eviction constraints, node health and available failure-domain capacity. A temporarily updating node is not automatically failed. Involve MachineConfig and infrastructure owners; do not alter pool state or MHC policy to clear status.
- **Control plane updated, staged worker pool incomplete:** compare the explicitly approved staged strategy with remaining pools, version and capacity constraints. Do not introduce workloads relying on new node features before nodes are ready. Hold closure until the documented rollout completes and approved steady-state controls are restored.
- **Operator healthy, app degraded:** investigate application rollout, Route, storage and database quorum with owners; healthy Operators do not prove application recovery.
- **Forbidden:** obtain a scoped read-only evidence request, never borrow credentials.

## Approval and recovery boundaries
Incident commander and change authority authorize any intervention. Platform owns supported release recovery and node safety; application owners validate service SLOs and compatible workload rollback; security reviews access, advisories and backup controls; DBRE owns DB-native quorum, replication, fencing, backup and consistency evidence. Define environment-specific escalation/stop conditions before the update: phase duration, API error budget, user-facing availability/latency, minimum healthy replicas/failure domains, DB lag and storage latency. Escalate immediately when quorum or customer availability is threatened; do not wait for a universal elapsed-time threshold.

An in-place OCP downgrade to a prior release is unsupported. Resolve update blockers with the supported recovery/forward-update procedure and Red Hat Support. Catastrophic unrecoverable update conditions may warrant consideration of a destructive last-resort etcd restoration using the supported topology-specific procedure and identical z-stream backup/static-resource pair under Support guidance. A pre-update backup from a different release is not a general rollback mechanism; it cannot restore PV contents or external databases. Use [Chapter 015](../chapters/015-etcd-backup-platform-and-application-recovery.md) for recovery boundaries and do not attempt restoration here.

## Exit criteria and evidence
Record sanitized timestamps, exact source/target version, change ID, CVO and Operator conditions, MCP and node status, impact, database health, owner decisions, escalation ticket and post-incident actions. Exit only after current release/history and every required MCP/node converge as approved, temporarily altered health checks and pool settings are reconciled to the approved steady state, platform and application SLIs remain within the agreed observation window, database consistency/replication is accepted by DBRE, and the designated reviewers approve closure.

References: [Chapter 014](../chapters/014-upgrade-planning-gates-and-post-checks.md), [Lab 014](../labs/014-upgrade-read-only-preflight.md), [OCP 4.22 update preparation](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster), [OCP 4.22 update procedure](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/performing-a-cluster-update), [OCP 4.22 control plane recovery](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore).
