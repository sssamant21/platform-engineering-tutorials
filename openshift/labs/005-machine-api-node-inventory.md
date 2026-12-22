# Lab 005 — Machine API and Node Inventory (Read-only)

**Duration:** ~25 minutes, within Chapter 005.  
**Target:** Authorized isolated non-production OCP environment (or tabletop-only review); OCP 4.22 documentation baseline.  
**Status:** Drafted; execution not performed.

## Prerequisites

- `oc` installed, an approved login, and explicit permission to view cluster and Machine API metadata.
- Know whether the installation is installer-provisioned or user-provisioned. Machine API may be absent; the lab remains valid as a Node-only inventory when the platform owner confirms Machine API is not applicable.
- Do not request elevated credentials to work around RBAC.

Run commands individually after confirming identity/API against inventory. For each read, require `oc auth can-i` exit 0 and `yes` for the exact verb, resource and namespace: `list` for collections, `get resource/name` for named objects, `watch` for watches. A denied or unavailable read is an evidence gap, not proof of health. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Procedure

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

1. Follow the [selected-field inventory in Chapter 005](../chapters/005-machine-api-machinesets-and-node-operations.md#3-read-only-inventory), including the version, named Node, pool, MachineSet and Machine checks when applicable and authorized.
2. Map the named Machine's node reference to its approved Node. Record missing references, phase and owner handoff.
3. Use the approved-project workload evidence linked in Chapter 005. Obtain aggregate exposure from platform and DBRE owners, including PVC and replication risk, without enumerating unrelated projects.

## Expected observations (not fabricated output)

- Named Node condition: expected Ready status during steady state.
- Named MachineSet: when applicable, desired/current/ready/available values can be compared.
- Named pool: observed/current configuration and ready, updated, degraded and unavailable machine counts explain rollout progress.
- A `Forbidden` error indicates insufficient permissions; `the server doesn't have a resource type` indicates API discovery/topology differences.
- Missing Machine resources on a user-provisioned topology are not automatically a failure.

## Simulated incident question

A worker is `NotReady`, the MachineSet shows fewer available than desired, and one Kafka broker has a PVC on the node. Write an investigation and **go/no-go** decision; do not run drain or delete. Include Kafka availability/ISR, PDBs, storage and capacity checks, plus escalation to DBRE and application owners.

## Evidence template

| Field | Recorded result |
| --- | --- |
| UTC time and sanitized cluster | Not executed |
| OCP version and infrastructure model | Not executed |
| Authorized user/context | Not executed |
| Machine API supported? | Not executed |
| Named Node readiness / owner-supplied aggregate counts | Not executed |
| MachineSet desired/current/ready (if applicable) | Not executed |
| MCP health | Not executed |
| Workload/PVC exposure | Not executed |
| Maintenance decision and owner | Not executed |
| Reviewer and sign-off | Pending |

## Pass criteria

Read-only collection, correct interpretation of Machine API applicability, no secrets in evidence, no infrastructure mutation, and a defensible maintenance decision. Record RBAC failures as constraints rather than bypassing them.

**Actual lab result:** Not run. Do not mark verified without recorded cluster evidence.
