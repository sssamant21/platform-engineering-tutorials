# Lab 001 — Read-Only OpenShift Cluster Health Audit

**Status:** Educational reference; no live cluster validation or independent review performed; not production-approved.

**Prerequisites:** Authorized isolated non-production cluster (or tabletop-only review), approved OCP login, compatible `oc` CLI, approval to inspect cluster metadata, knowledge of which cluster is safe to access. No administrative changes are part of this lab.

Run commands individually after confirming identity/API against inventory. For each read, require `oc auth can-i` exit 0 and `yes` for the exact verb, resource and namespace: `list` for collections, `get resource/name` for named objects, `watch` for watches. A denied or unavailable read is an evidence gap, not proof of health. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Exercise

1. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.
2. Execute the [named ClusterVersion permission/read pair](../chapters/001-ocp-architecture-and-cluster-health.md#3-read-only-cluster-audit), then [Lab 014 step 2](014-upgrade-read-only-preflight.md#procedure) if separately authorized. Distinguish desired from completed version.
3. Follow the [named platform checks](016-incident-read-only-triage.md#platform-and-compute-follow-up) for approved Operator, Node and MachineConfigPool names; compare conditions with the topology and maintenance baseline.
4. Use the [project-only selected fields](016-incident-read-only-triage.md#project-workload-and-event-follow-up) for the approved project; classify pods needing investigation. Do not count successful Job pods as failures.
5. If applicable, obtain authorized capacity/metrics evidence using [Lab 013](013-capacity-pressure-read-only-audit.md). Record any omissions.
6. Select one actual anomaly, or explicitly state 'no anomaly observed.' Document how you would investigate it without making changes.

## Evidence sheet

| Field | Value |
| --- | --- |
| Date/time (UTC) | _Not executed_ |
| Sanitized cluster/environment | _Not executed_ |
| `oc` client version | _Not executed_ |
| OCP server version | _Not executed_ |
| Identity/context verified | _Not executed_ |
| ClusterVersion assessment | _Not executed_ |
| Cluster Operators assessment | _Not executed_ |
| Node / MachineConfigPool assessment | _Not executed_ |
| Workload anomaly assessment | _Not executed_ |
| Remediation recommended? | _Not executed_ |
| Reviewer | _Pending_ |

## Acceptance criteria

- All executed commands are read-only and target the verified cluster.
- Any RBAC or metrics unavailability is recorded without escalating privileges ad hoc.
- Outputs and interpretations are stored securely and secrets are redacted.
- Each finding has a next diagnostic step or explains why no action is needed.

**Current result:** Not run. Example command correctness does not establish runtime validation.
