# Chapter 006 — OpenShift Projects, Pods, Deployments and Workload Lifecycle

**Audience:** OpenShift platform administrators, application engineers, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 006](../labs/006-disposable-deployment-lifecycle.md) · [Runbook](../runbooks/workload-deployment-triage.md) · [Learning path](../README.md)

## Learning objectives and prerequisites

Understand the relationship between OpenShift Projects and Kubernetes namespaces, Deployment → ReplicaSet → Pod reconciliation, readiness, events and rollouts. Learn the distinction between a read-only production inspection and a controlled disposable lab deployment.

Requires a compatible `oc` CLI, an authorized account, and a designated *non-production* project where your account may create/delete the lab Deployment and Service and perform limited diagnostic reads. The Deployment controller creates its dependent pods; direct pod creation permission is not required. An administrator must provision this project in advance; do not assume `oc new-project` is permitted. Never reuse an application namespace or privileged service account. Review [Kubernetes workload fundamentals](../../kubernetes/chapters/018-deployments-replicasets-and-rollouts.md) rather than repeating generic Kubernetes architecture.

## 1. OpenShift workload model

- **Project:** OpenShift-facing abstraction over a namespace, with project metadata and access policies.
- **Deployment:** Desired state, replica count, container template and rollout strategy.
- **ReplicaSet:** Maintains the desired number of pods for a Deployment revision.
- **Pod:** Scheduled unit containing one or more containers, with lifecycle and readiness conditions.
- **Service:** Stable virtual network endpoint for a selected set of pods.
- **Route:** OpenShift ingress resource; **not needed** for this introductory internal-only lab.
- **Security Context Constraints (SCC):** OpenShift admission constraints. Avoid fixed UID assumptions, privileged mode, hostPath and elevated capabilities. On a restricted workload, use non-root execution, RuntimeDefault seccomp, no privilege escalation, and drop all capabilities; disable token automount when the app does not need API access. Use an image compatible with arbitrary UIDs and the actual restricted SCC. OCP 4.22 restricted-v3 requires a pod-level Linux user namespace (`hostUsers: false`); the Lab 006 template includes this field. See Chapter 010 and stop if the approved environment cannot meet the reviewed security configuration.

A pod in `Running` is not necessarily `Ready`; check readiness and application-level health. `Completed` may be normal for Jobs.

## 2. Identity, namespace and authorization preflight (read-only)

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Use the approved project explicitly rather than changing the active project. For read-only diagnosis, check only the named or collection permission required by the selected read. The dedicated Lab 006 separately gates its isolated create/delete operations; a diagnostic identity need not have those grants.

## 3. Production-safe workload inventory

Use the [Lab 017 named rollout/owner evidence](../labs/017-stateful-ha-read-only-audit.md#workload-rollout-ownership-and-disruption-budget) for an approved Deployment and the [Lab 016 project workload and event pairs](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up) for its pods. Compare desired/updated/ready/available replicas, generation versus observedGeneration, owner UIDs and selected condition reasons. Running is not Ready, and replica readiness is not an application-transaction SLI. Match events by object UID and time; a rejected admission may leave no pod object. Request sanitized controller admission evidence from the application/platform/security owner.

For further log diagnosis, use the bounded named pod/container log procedure in [Lab 012](../labs/012-observability-read-only-evidence.md), not a deployment-level log request that may select a different pod. Do not collect unrestricted workload object data, event free text, environment variables or raw logs. A rollout observation timeout is not proof of unavailability; compare the approved maintenance/SLO window and actual service telemetry.

## 4. Non-production exercise: minimal Deployment

Complete [Lab 006](../labs/006-disposable-deployment-lifecycle.md) in a disposable, preapproved project. Use an image approved by your organization, pinned to an immutable digest, compatible with restricted SCC and non-root execution. Avoid `:latest`. Set CPU/memory requests and limits and a readiness probe validated for the chosen image. The lab provides a manifest template requiring these choices before deployment.

The authorized test workflow is: verify context → validate permissions → review manifest → `oc create --dry-run=server` → `oc create` (separately per resource; fail on existing names) → inspect Deployment/ReplicaSet/Pods → check rollout and events → remove only resources demonstrably created by this run (record and compare UIDs) → verify cleanup.

## 5. Troubleshooting

| Symptom | Read-only diagnosis | Likely area |
| --- | --- | --- |
| Pending | Named pod conditions/events | Quota, scheduling, PVC or resource requests |
| ImagePullBackOff | Named pod waiting reason/events | Image reference, registry credentials or egress |
| CrashLoopBackOff | Named container restart/termination state and approved bounded logs | Entrypoint, app configuration, probes |
| Running but not Ready | Named pod/container readiness | Readiness probe or app dependency |
| Replica count mismatch | Named Deployment generation, counts and conditions | Admission, scheduling, rollout or quota |
| Forbidden / SCC denial | Inspect events and `oc auth can-i` | RBAC, SCC or service-account restrictions |

Never disable SCC or grant cluster-admin merely to make a training pod start. See [workload triage runbook](../runbooks/workload-deployment-triage.md).

## 6. Production change gates

Before a production rollout: agree application availability/error-rate/latency SLOs and environment-specific observation windows and abort thresholds with the application owner; confirm owner, change approval, image provenance and digest, resource requests, security constraints, dependency health, replicas, PodDisruptionBudget, service selectors, user-impact window, monitoring, backout strategy and who can authorize rollback. `oc rollout undo` is a state-changing action and may not reverse schema/data migrations; it is not an automatic safe rollback.

## Acceptance and evidence

Record sanitized OCP version, target project, RBAC checks, manifest review, admission results, Deployment/ReplicaSet/Pod observations, rollout status, failure scenario and cleanup evidence. **Documentation drafted only; no live cluster execution, review or production approval.**

## References

- [Red Hat OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [Applications and deployments](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/building_applications/deployments)
- [Working with projects](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/building_applications/projects)

- [OCP 4.22 seccomp profiles](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/security_and_compliance/seccomp-profiles)
