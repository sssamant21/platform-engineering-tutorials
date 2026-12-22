# Runbook — Machine API, MachineSet and Node Failure Triage

**Scope:** OCP 4.x Machine API installations and Node-only topologies.  
**Classification:** Read-only diagnostics; no infrastructure changes.  
**Baseline:** Red Hat OpenShift 4.22.  
**Status:** Drafted, not runtime-validated.

Run commands individually after confirming identity/API against inventory. For each read, require `oc auth can-i` exit 0 and `yes` for the exact verb, resource and namespace: `list` for collections, `get resource/name` for named objects, `watch` for watches. A denied or unavailable read is an evidence gap, not proof of health. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Trigger and first response

Machine provisioning stalled, MachineSet below desired capacity, node NotReady, unexpected MachineHealthCheck remediation or worker failure.

1. Establish business impact, incident severity, on-call owners and any recent maintenance/upgrade.
2. Verify the active cluster and current user. Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

3. Follow the [Chapter 005 selected-field inventory](../chapters/005-machine-api-machinesets-and-node-operations.md#3-read-only-inventory), only for supported and separately authorized resources. Compare release, Operator, pool, Node/Lease and MachineSet state.
4. Inspect the approved Machine name/reference and phase; correlate with separately authorized Node evidence. Request sanitized provider, quota, MachineHealthCheck and aggregate cross-project evidence from accountable owners. Do not collect full Machine objects, provider specs or raw event messages. Use the scoped project checks linked in Chapter 005 for workload impact.

## Workload and data-safety assessment

- Identify StatefulSets, Kafka brokers, PostgreSQL instances, Redis replicas, PVCs, local PVs, CSI attach/detach dependencies and data-loss exposure.
- Confirm application owners, PDB constraints (voluntary eviction only), node scheduling capacity and multi-zone failure domains.
- Record impact of a further node loss before considering any repair.
- A MachineSet below desired capacity does not automatically justify scaling or deleting a Machine; identify root cause first.

## Escalation

| Condition | Primary contact | Additional stakeholders |
| --- | --- | --- |
| Cloud provisioning / quota / machine credentials | Platform / infrastructure SRE | Cloud provider, security |
| Node runtime / RHCOS / MachineConfigPool | Platform SRE | Red Hat support when appropriate |
| Stateful pod or volume at risk | DBRE / storage owner | Application owner, platform SRE |
| Production change required | Change owner | Incident commander and affected service owners |

## Change approval and recovery

**No state-changing commands are authorized by this runbook.** If a drain, cordon, replacement, MachineSet scale, remediation pause or node reboot is proposed, use a separate approved procedure with prerequisites, quorum and data-safety checks, tested rollback and post-change acceptance criteria.

If a change is approved elsewhere, verify restored Node readiness, Machine/MachineSet reconciliation, MCP status, critical pod readiness, storage mounts, application SLIs and database replication health. Document residual risk and incident timeline.

## Evidence to preserve

Sanitized cluster and provider identity, UTC timestamps, affected Machine/Node references, Machine and Node conditions, events, relevant operator health, workloads at risk, change timeline and named escalation owners. Never include Secrets or bearer tokens.

## Reference

[Red Hat OpenShift 4.22 Machine management](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/overview-of-machine-management)
