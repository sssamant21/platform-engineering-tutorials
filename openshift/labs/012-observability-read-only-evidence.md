# Lab 012 — Read-only Monitoring and Event Evidence

**Status:** Draft, not executed. **Duration:** 25–30 minutes. **Environment:** authorized isolated non-production OCP 4.22 cluster. No changes.

## Preconditions
Have `oc` installed, authenticated, known context and namespace, and explicit `get/list` access to required resources. For monitoring namespace access, request a least-privilege view role; no automatic escalation.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Procedure
1. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap. For the named ClusterVersion read, first check `oc auth can-i get clusterversions.config.openshift.io/version`; only on exit 0 and exact `yes`, run `oc get clusterversion version`. Record a sanitized cluster alias only.
2. Check `oc auth can-i get clusteroperators.config.openshift.io/monitoring`, `oc auth can-i list pods -n openshift-monitoring`, `oc auth can-i list pods -n <namespace>`, and `oc auth can-i list events -n <namespace>`. Record each exact result and exit status.
3. After the corresponding named get and collection list checks separately return exit 0 and exact `yes`, run `oc get clusteroperator monitoring` and/or `oc get pods -n openshift-monitoring`. Note Ready, Restarts, status, and Operator conditions.
4. Only after each separate matching namespace list permission succeeds, run `oc get pods -n <namespace>` and/or `oc get events -n <namespace> --sort-by=.lastTimestamp`. Correlate Warning events to workload symptoms.
5. Optionally, with approved named `oc auth can-i get pods/<pod> --subresource=log -n <namespace>` permission, run `oc logs -n <namespace> <pod> -c <container> --since=10m --tail=100`; sanitize output before recording.
6. Inspect Observe > Alerting / Metrics in console if permitted; note unavailable access rather than requesting broad rights. If authorized, compare selected target `up` values and timestamps with an application SLO; classify no data separately from zero/failure and do not conclude service availability from one metric.

## Expected observations (illustrative, not test output)
- `oc auth can-i` returns `yes` or `no`.
- Operator monitoring typically reports Available=True, Progressing=False, Degraded=False when healthy.
- Events may be empty; this does not prove no past failures.
- `Error from server (Forbidden)`: expected for unauthorized scope; stop that check and request scoped access.
- `NotFound`: verify target namespace and component deployment, do not install software.

## Evidence template
| Field | Observation |
| --- | --- |
| Date/time UTC | Not executed |
| Cluster alias / exact OCP version | Not executed |
| Namespace and RBAC checks | Not executed |
| Monitoring operator conditions | Not executed |
| Pod status and warning events | Not executed |
| Alert correlation / user impact | Not executed |
| Sanitization and reviewer | Pending |

**Pass criteria:** identity verified, all permitted checks documented, permission denials classified, no mutations, sanitized evidence and reviewer sign-off. This file does **not** constitute a pass.

[Chapter](../chapters/012-monitoring-logging-events-and-alerting.md) · [Runbook](../runbooks/monitoring-alert-logging-triage.md)
