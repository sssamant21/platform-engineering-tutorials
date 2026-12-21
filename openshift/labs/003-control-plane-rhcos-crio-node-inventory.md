# Lab 003 — Control Plane, RHCOS, CRI-O and Node Inventory

**Type:** Read-only administration exercise. **Duration:** 30–40 minutes.  
**Environment:** Authorized OCP 4.x cluster, compatible `oc`, cluster-level read access as granted.  
**Status:** Not executed. Use an authorized isolated non-production cluster; otherwise complete the tabletop only.

## Safety preflight

Record a sanitized cluster name, environment, exact OCP version and change/incident context. Never commit kubeconfig, credentials, full sensitive node metadata or raw logs. All commands below are reads; login may update local kubeconfig.

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Follow the [named release evidence in Lab 014](014-upgrade-read-only-preflight.md#procedure) only where authorized. Treat denied reads as gaps, not permission to widen scope.

## Exercise A — Node and runtime inventory

Use [Chapter 003's named runtime pair](../chapters/003-ocp-control-plane-rhcos-crio-and-nodes.md#3-inspect-nodes-roles-and-runtime) and [Lab 016's named Node/Lease evidence](016-incident-read-only-triage.md#platform-and-compute-follow-up). Record approved role/topology, Ready, OS/runtime and kubelet version; request aggregate counts from the platform owner.

## Exercise B — Control-plane visibility

Follow [Chapter 003's scoped control-plane evidence](../chapters/003-ocp-control-plane-rhcos-crio-and-nodes.md#4-map-the-control-plane-to-operators-and-pods). Inspect each approved Operator and separately authorized namespace. Distinguish condition state from application availability and an expected update from unplanned degradation.

## Exercise C — Configuration convergence

Follow [Chapter 003's named configuration checks](../chapters/003-ocp-control-plane-rhcos-crio-and-nodes.md#5-inspect-machineconfigpool-convergence). Compare desired/current configuration, observed generation, paused state, node counts and conditions; note the reason/time and owner handoff for deviations. Do not collect all labels, annotations or raw messages.

## Evidence template

| Field | Observed result |
| --- | --- |
| Execution timestamp UTC | Not executed |
| Sanitized cluster ID / OCP release | Not executed |
| Identity and API server verified | Not executed |
| Node count / roles / Ready count | Not executed |
| RHCOS and CRI-O observation | Not executed |
| Control-plane Operator conditions | Not executed |
| MachineConfigPool conditions | Not executed |
| Anomaly and read-only next action | Not executed |
| Permission limitations | Not executed |
| Independent reviewer | Pending |

## Acceptance gates

- Identity, context and target environment verified against inventory.
- Node, runtime, control-plane and MachineConfigPool signals interpreted without assuming a fixed topology.
- Every denied/unsupported command documented accurately.
- Evidence is sanitized and independently reviewed before the lab is marked verified.
- No node debug, host shell, drains, MachineConfig patches or control-plane recovery actions performed.

**Outcome at publication:** Documentation drafted, runtime not run, production approval not granted.
