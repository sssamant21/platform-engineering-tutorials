# Runbook — OpenShift Deployment and Pod Triage

**Status:** Educational reference; no live cluster validation or independent review performed; not production-approved.

**Scope:** OCP 4.x, namespace-scoped workloads. **Read-only investigation only.** Do not restart, scale, delete or roll back resources without an approved change.

## Trigger and ownership

Deployment unavailable, pod stuck Pending, repeated restarts, image pull failures, SCC admission denials or unexpected rollout behavior. Application team owns image/configuration and app-level diagnosis; platform/SRE owns cluster scheduling, networking and admission infrastructure; DBRE owns database dependency health when relevant. Escalate to the incident commander for cross-team impact.

Run commands individually after confirming identity/API against inventory. For each read, require `oc auth can-i` exit 0 and `yes` for the exact verb, resource and namespace: `list` for collections, `get resource/name` for named objects, `watch` for watches. A denied or unavailable read is an evidence gap, not proof of health. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Step 1 — Confirm identity and scope

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Keep the approved namespace explicit. Do not change active project or elevate privileges just to retrieve evidence.

## Step 2 — Inspect desired and actual state

Use [Chapter 006 scoped workload inventory](../chapters/006-projects-pods-deployments-and-workload-lifecycle.md#3-production-safe-workload-inventory), including Lab 017's named rollout/ownership and Lab 016's project workload/event evidence. Compare observedGeneration, desired/updated/available/ready counts, owner UIDs, condition reasons, event UID/times and the approved rollout window. A controller admission failure can prevent Pod creation; request the specific sanitized rejection from app/platform/security. Do not treat Completed Jobs as failed. Correlate user-facing SLI and dependency evidence with owner handoff rather than collecting full workload objects, raw events or environment variables.

## Step 3 — Diagnose by symptom

| Symptom | Next safe inspection | Escalation |
| --- | --- | --- |
| Pending | Named pod condition and scoped event evidence | Capacity, quota, node taints, PVC |
| ImagePullBackOff | Pod events; image ref and registry policy | Application owner / registry team |
| CrashLoopBackOff | Pod events; approved limited logs | Application owner; config/probe review |
| Running, not Ready | Pod readiness condition and app health | Application / dependency owner |
| SCC forbidden | Pod/ReplicaSet admission events | Security/platform team; never bypass SCC |
| Rollout stalled | Deployment conditions, ReplicaSet, events | Application and platform owners |

For logs follow the [Lab 012 bounded named pod/container gate](../labs/012-observability-read-only-evidence.md) only with separate approved scope. A role allowing pod read is not permission to read logs. Logs may contain credentials or PHI; do not copy raw results into shared records.

## Step 4 — Recovery decision gate

Before any mutation, document incident severity, application owner, approved change, blast radius, rollback criteria, database/stateful dependencies, PDBs, replica availability, image digest, configuration drift, and monitoring. `oc rollout undo` may be insufficient when database schema or external dependencies changed.

## Evidence and closeout

Capture sanitized cluster identity, OCP version, namespace, timestamps, desired versus actual replicas, selected events, hypothesis, owner, and action/approval. Record recovery separately from triage. **No runtime test or production certification has been performed for this runbook.**

## Reference

[Red Hat OpenShift 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
