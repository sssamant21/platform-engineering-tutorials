# Runbook — Monitoring, Alerts, Logs and Events Triage

**Status:** Draft only. **Scope:** read-only first response on OCP 4.22-compatible deployments. **Owners:** Platform SRE; application/DBRE/observability teams according to impact.

## Trigger and severity
Use for missing metrics, firing platform alerts, monitoring Operator degradation, log gaps, or absent dashboard data. Prioritize customer impact, failed availability SLOs, and data durability alerts over cosmetic dashboard errors.

## Safety and access
Confirm approved context and incident ticket. Require scoped `get/list` for Operator, pod and event diagnostics; log access only with explicit authorization. Do not expose Secrets, raw kubeconfigs, personal data, log payloads or bearer tokens.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Read-only sequence
Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```bash
oc auth can-i get clusterversions.config.openshift.io/version
oc auth can-i get clusteroperators.config.openshift.io/monitoring
oc auth can-i list events -n openshift-monitoring
oc get clusterversion version
oc get clusteroperator monitoring
oc auth can-i list pods -n openshift-monitoring
oc get pods -n openshift-monitoring
oc get events -n openshift-monitoring --sort-by=.lastTimestamp
```
If RBAC denies an operation, document and stop that scope. Compare alert timestamps to cluster updates, node pressure, storage, DNS, and workload symptoms. For application-specific alerts inspect only approved namespaces. Confirm whether user-workload monitoring and OpenShift Logging are actually installed before diagnosing missing components.

## Decision guide
| Symptom | Check | Escalation |
| --- | --- | --- |
| Monitoring Operator Degraded | Operator conditions, monitoring pod states, recent updates | Platform SRE and vendor support |
| Target down / metrics gap | Discovery/selector/port and scrape freshness, permissions, network and certificates (metadata only); missing series is not zero | Platform + workload owner |
| Alert firing, app healthy | Alert expression, evaluation window, silences and SLO context | Alert owner |
| Log gap | Collector deployment, backend availability, retention, pipeline permissions | Observability owner |
| Forbidden | `oc auth can-i`, role scope | IAM/platform owner |
| Stateful database alert | DB health, PVC and node correlation without disruptive probes | DBRE and app owner |

## Change/rollback decision
No `oc patch`, `oc delete`, rollout restart, Alertmanager silence, retention adjustment or Operator reconfiguration as first response. For approved changes: capture baseline configuration safely, verify vendor-supported procedure and dependency impact, obtain change and service-owner approval, define rollback to known-good configuration (which may not restore lost telemetry), schedule a window, and validate metrics freshness, alert delivery and application SLOs. Escalate urgent unapproved changes through incident command.

## Closure
Record UTC timeline, sanitized evidence, affected scope, alert identifiers, operator conditions, customer impact, remediation approval, and post-change monitoring. A cleared alert is not sufficient evidence of recovery. Validate expected measurement freshness and alert delivery, application SLOs and DBRE data-durability signals against agreed environment-specific thresholds.

[Chapter](../chapters/012-monitoring-logging-events-and-alerting.md) · [Lab](../labs/012-observability-read-only-evidence.md)
