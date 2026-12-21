# Lab 004 — Read-only CVO and Cluster Operator Audit

**Duration:** 30 minutes  
**Environment:** Authorized OCP 4.x cluster, compatible `oc` CLI, permission to read ClusterVersion, ClusterOperators and (optionally) MachineConfigPools.  
**Risk:** Read-only API inspection; never use an update, patch, delete or restart command in this lab.  
**Status:** Not executed.

## Preflight

Confirm that the target cluster is correct independently of kubeconfig and that your session is authorized:

Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Follow [Chapter 004's scoped and individually gated evidence](../chapters/004-cluster-operators-cvo-and-update-state.md#3-inspect-the-cluster-release). A denied or unavailable read is an evidence gap, not a reason to widen access.

## Exercise

1. Use only the named ClusterVersion pair in Lab 014 as linked in Chapter 004; record requested, desired and newest attempted/completed release evidence, conditions and channel.
2. Follow Chapter 004 section 4 for approved named Operator checks; use the separately authorized selected condition inventory or owner-supplied aggregate counts if available. Counts of Available=False, Progressing=True and Degraded=True may overlap.
3. Record selected condition reason and transition time for one affected Operator. Ask its owner for any required sanitized message/context.
4. Use the named configuration evidence in Chapter 004 section 5 if authorized; compare expected rollout progress to the maintenance window.
5. Classify steady state, approved update, anomaly or insufficient evidence.
6. For a hypothetical ingress Degraded=True alert, write a read-only investigation and escalation plan. Do not induce a failure.

## Expected interpretations

- Steady state typically has `ClusterVersion Available=True`, `Progressing=False`, `Failing=False`, with Cluster Operators `Available=True`, `Progressing=False`, `Degraded=False`.
- An approved update can have `Progressing=True` and MachineConfigPools updating.
- `Degraded=True` needs investigation, but is not alone proof of application outage.
- `Forbidden` means RBAC does not allow inspection; `NotFound` means the resource or name may be absent or context incorrect. Do not bypass access controls.

## Evidence worksheet

| Field | Recorded result |
| --- | --- |
| UTC time | Not executed |
| Sanitized cluster identifier and endpoint | Not executed |
| CLI and server release | Not executed |
| Current context and authorized user | Not executed |
| ClusterVersion conditions | Not executed |
| Operator condition counts | Not executed |
| One Operator's reason/time and sanitized owner context | Not executed |
| MachineConfigPool status (if permitted) | Not executed |
| Assessment and escalation owner | Not executed |
| Reviewer and approval | Pending |

Store sanitized evidence in an approved internal location; do not commit tokens, raw kubeconfigs or sensitive logs.

## Pass criteria

- The target cluster and authorization were verified.
- Condition assessment distinguishes progress from persistent degradation.
- The learner names a safe next diagnostic step and escalation owner.
- No cluster mutation occurred.
- Actual evidence is recorded and independently reviewed.

**Current result:** Not run; pass criteria not yet met.

[Return to Chapter 004](../chapters/004-cluster-operators-cvo-and-update-state.md).
