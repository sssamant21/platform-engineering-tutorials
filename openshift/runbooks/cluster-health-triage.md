# Runbook — OpenShift Cluster Health Triage

**Purpose:** Initial read-only assessment when cluster health warnings or application availability incidents occur.

**Applicability:** OCP 4.22 baseline; verify deployed release and topology.  
**Status:** Draft, not runtime-validated.  
**Risk:** Read-only inspection. Do not perform recovery changes based on this checklist alone.

## Trigger

Alerts such as Cluster Operator Degraded, worker NotReady, stuck MachineConfigPool, failed workloads, or routing/connectivity problems.

Run commands individually after confirming identity/API against inventory. For each read, require `oc auth can-i` exit 0 and `yes` for the exact verb, resource and namespace: `list` for collections, `get resource/name` for named objects, `watch` for watches. A denied or unavailable read is an evidence gap, not proof of health. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Triage

1. Validate incident severity and business impact; identify owner and escalation bridge.
2. Verify intended cluster and credential scope. Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.
3. Follow [Chapter 001's version and health evidence](../chapters/001-ocp-architecture-and-cluster-health.md#3-read-only-cluster-audit) and the named platform evidence in [Lab 016](../labs/016-incident-read-only-triage.md#platform-and-compute-follow-up). Compare conditions with expected topology/release and maintenance state.
4. Use the [approved-project selected fields](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) to assess workload impact and correlate events by object UID. Request aggregate cross-tenant evidence from the platform owner.
5. Check named object conditions, timestamps, permissions and relevant infrastructure evidence. Do not substitute unrestricted object dumps or raw events when the scoped query is denied.
6. Assess whether a recent deployment, upgrade, maintenance change or resource pressure explains the condition.
7. Escalate with sanitized evidence: environment, start time, customer impact, condition transitions, symptoms, suspected change, proposed next step and accountable owner.

## Production safeguards

- No `oc delete`, `oc adm drain`, reboots, cluster updates, or configuration edits within this triage runbook.
- Before any node operation, validate quorum, disruption budgets, workload replicas, StatefulSets, PVCs and storage backend resilience.
- Protect tokens, kubeconfig content and sensitive workload logs.
- Record mitigations separately with change authorization and rollback criteria.

## Recovery / rollback

None; this document does not change cluster state. Follow the appropriate separately approved recovery runbook if diagnostics justify intervention.

## Source

[Red Hat OpenShift 4.22 troubleshooting guide](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/troubleshooting)
