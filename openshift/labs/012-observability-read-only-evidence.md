# Lab 012 — Read-only Monitoring and Event Evidence

**Status:** Draft, not executed. **Duration:** 25–30 minutes. **Environment:** authorized isolated non-production OCP 4.22 cluster. No changes.

## Preconditions
Have `oc` installed, authenticated, known context and namespace, and explicit `get/list` access to required resources. For monitoring namespace access, request a least-privilege view role; no automatic escalation.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Procedure
Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Replace placeholders with inventory-approved names (including a known monitored Service and monitor if UWM is enabled); never paste the block as one script.

Run each permission/read pair individually. For each read, require its matching check to return exit 0 and exact yes; for the optional log read, require both the preceding named pod check/read and the separate log-subresource check to succeed, and choose a verified container name. Confirm the installed oc supports the example flags using local help. The command limits below are example collection bounds, not production alert thresholds. Do not execute optional monitor checks if UWM is not enabled or no approved monitor exists.

```bash
oc auth can-i get clusterversions.config.openshift.io/version
oc get clusterversion version -o 'custom-columns=VERSION:.status.desired.version'
oc auth can-i get clusteroperators.config.openshift.io/monitoring
oc get clusteroperator monitoring -o jsonpath='{range .status.conditions[*]}{.type}{"\t"}{.status}{"\t"}{.reason}{"\n"}{end}'
oc auth can-i list pods -n openshift-monitoring
oc get pods -n openshift-monitoring -o 'custom-columns=NAME:.metadata.name,PHASE:.status.phase,READY:.status.containerStatuses[*].ready,RESTARTS:.status.containerStatuses[*].restartCount'
oc auth can-i get pods/<pod-name> -n <namespace>
oc get pod <pod-name> -n <namespace> -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,PHASE:.status.phase,CONTAINERS:.status.containerStatuses[*].name,READY:.status.containerStatuses[*].ready,RESTARTS:.status.containerStatuses[*].restartCount,WAITING:.status.containerStatuses[*].state.waiting.reason'
oc auth can-i list events.events.k8s.io -n <namespace>
oc get events.events.k8s.io -n <namespace> -o 'custom-columns=OBJECT:.regarding.name,UID:.regarding.uid,TYPE:.type,REASON:.reason,FIRST:.eventTime,LAST:.series.lastObservedTime,COUNT:.series.count,LEGACY-LAST:.deprecatedLastTimestamp,LEGACY-COUNT:.deprecatedCount'
oc auth can-i get servicemonitors.monitoring.coreos.com/<monitor-name> -n <namespace>
oc get servicemonitors.monitoring.coreos.com <monitor-name> -n <namespace> -o 'custom-columns=NAME:.metadata.name,SELECTOR:.spec.selector,PORTS:.spec.endpoints[*].port,PATHS:.spec.endpoints[*].path,SCHEMES:.spec.endpoints[*].scheme'
oc auth can-i get services/<service-name> -n <namespace>
oc get service <service-name> -n <namespace> -o 'custom-columns=NAME:.metadata.name,LABELS:.metadata.labels,PORTS:.spec.ports[*].name,TARGETS:.spec.ports[*].targetPort'
oc auth can-i get pods/<pod-name> --subresource=log -n <namespace>
oc logs pod/<pod-name> -n <namespace> -c <container-name> --since=10m --tail=100 --limit-bytes=32768 --timestamps=true
```

1. Record the selected desired version and monitoring Operator condition status/reason. Desired version alone is not evidence of completed update; see [Chapter 004](../chapters/004-cluster-operators-cvo-and-update-state.md).
2. Correlate monitoring pod readiness/restarts with the named workload pod UID and event regarding-object UID. Event first/last timestamps may be missing or expressed in series/legacy fields; compare available times in UTC, not a universal chronological sort. Repeated events are not independent incidents, and the collection may omit older events.
3. For the optional ServiceMonitor, compare its selector with Service metadata labels, the expected endpoint port with the Service port name, and its configured path/scheme with the approved exporter. Match readiness and ports using [Lab 009](009-network-service-route-read-only-audit.md); no request probe or configuration change in this lab.
4. For optional logs, inspect privately, do not save unredacted output, and record only sanitized relevant observations. A missing previous container log is an evidence gap; `--previous` may retrieve a prior instance of the same named container if still available, with fresh matching checks and the same bounds. Never inspect other pods or containers as a fallback.
5. In Observe > Metrics select an authorized project and one known target, then compare an instant `up` query with a short timestamped application SLI window as described in [Chapter 012](../chapters/012-monitoring-logging-events-and-alerting.md#alert-interpretation). Classify absent series separately from 0 and 1. Observe > Alerting: check project/source, alert state, evaluation window and active silence/inhibition; verify actual notification delivery separately with the authorized owner. Do not edit rules or create silences.

## Expected observations (illustrative, not test output)
- `oc auth can-i` returns `yes` or `no`.
- Operator monitoring typically reports Available=True, Progressing=False, Degraded=False when healthy.
- Example: ServiceMonitor selects app=example, port metrics; Service exposes port web only. This is a discovery/configuration mismatch, not a measured scrape failure. An approved target with up=0 is a scrape failure; an absent series is unknown until discovery and query visibility are checked.
- Events may be empty, have missing timestamps/counts or refer to an older pod UID; this does not prove no past failures.
- An example pending alert with a five-minute waiting period has not necessarily sent notifications. A firing but silenced alert still requires impact assessment; a cleared alert does not establish recovery.
- Log output may be empty, truncated, or return an unavailable-container error; do not widen scope or bypass TLS.
- `Error from server (Forbidden)`: expected for unauthorized scope; stop that check and request scoped access.
- `NotFound`: verify target namespace and component deployment, do not install software.

## Evidence template
| Field | Observation |
| --- | --- |
| Date/time UTC | Not executed |
| Cluster alias / exact OCP version | Not executed |
| Namespace and RBAC checks | Not executed |
| Monitoring operator conditions | Not executed |
| Pod status and warning event reasons | Not executed |
| Monitor/Service match; scrape status/time and project scope | Not executed |
| Alert state / notification delivery / user impact | Not executed |
| Log access outcome and sanitized finding (if approved) | Not executed |
| Sanitization and reviewer | Pending |

**Pass criteria:** identity verified, all permitted checks documented, permission denials classified, no mutations, sanitized evidence and reviewer sign-off. This file does **not** constitute a pass.

[Chapter](../chapters/012-monitoring-logging-events-and-alerting.md) · [Runbook](../runbooks/monitoring-alert-logging-triage.md)
