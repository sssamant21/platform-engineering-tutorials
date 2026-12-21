# Chapter 012 — Monitoring, Logs, Events and Alerting (60 minutes)

**Audience:** OCP platform administrators, SREs, DBREs. **Baseline:** Red Hat OCP 4.22; check installed version and supported observability components before applying guidance. **Status:** Draft; not cluster-tested.

## Objectives and timing
- 0–10 min: OpenShift platform monitoring versus optional user-workload monitoring
- 10–20 min: Prometheus, Alertmanager, monitoring Operators, dashboards
- 20–35 min: read-only cluster and namespace health diagnostics
- 35–50 min: [Lab 012](../labs/012-observability-read-only-evidence.md)
- 50–60 min: [alert triage runbook](../runbooks/monitoring-alert-logging-triage.md) and evidence review

## OpenShift-specific architecture
OpenShift includes a platform monitoring stack managed by the Cluster Monitoring Operator (CMO), with Prometheus, Alertmanager and related components. The web console exposes Observe views subject to permissions. User-workload monitoring is a distinct, optionally configured capability; do not assume it is enabled. Where supported and enabled, ServiceMonitor/PodMonitor resources select workload scrape targets; PrometheusRule defines rules. Inspect selectors, namespace scope, port names, target freshness and scrape errors before diagnosing missing metrics. Do not confuse a metrics-query role with permission to read Kubernetes objects in monitoring namespaces. Logging and log aggregation are not interchangeable with monitoring: the availability and architecture of the Red Hat OpenShift Logging Operator, log collection, and any external log backend depend on installed components and their versions. Do not assume Elasticsearch or Loki is deployed.

Cluster events are short-lived diagnostic records, not a durable audit trail. Pod logs can rotate and disappear after replacement. Export only sanitized evidence in accordance with retention and privacy policy. Avoid downloading full pod logs indiscriminately.

## Prerequisites and RBAC
- Approved read-only access, installed `oc`, correct kubeconfig context, and an identified namespace.
- `get/list` permissions on clusteroperators, clusterversions and nodes for cluster-wide checks; namespace `get/list` for pods, events, deployments and services; `get` on `pods/log` only if specifically authorized.
- Monitoring namespace inspection requires explicit access; Use the least-privilege documented metrics/alert role for the query scope; `cluster-monitoring-view` provides broader monitoring API/federation access and is not a generic grant to list pods. Check object-read permissions independently. Do not grant `cluster-admin` to run this lab.
- Confirm RBAC with `oc auth can-i` before each restricted resource.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. Require `oc auth can-i` exit 0 and exact `yes` for every matching read: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. A `describe` may attempt additional related-object/event reads. Denied or inconclusive checks are evidence gaps; skip them. See [Chapter 001 authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Safe baseline commands
Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```bash
oc version
oc auth can-i get clusterversions.config.openshift.io/version
oc auth can-i list clusteroperators.config.openshift.io
oc auth can-i list pods -n <approved-namespace>
oc auth can-i list events -n <approved-namespace>
oc auth can-i get /readyz
oc get clusterversion version
oc get clusteroperators
oc auth can-i list pods -n openshift-monitoring
oc auth can-i get pods/<pod-name> --subresource=log -n <approved-namespace>
oc get pods -n <approved-namespace>
oc get events -n <approved-namespace> --sort-by=.lastTimestamp
oc get --raw /readyz
```
Replace placeholders before execution; the last endpoint may be forbidden by policy. Never paste `oc config view --raw` or login tokens into evidence.

To inspect platform monitoring where authorized:
```bash
oc auth can-i get clusteroperators.config.openshift.io/monitoring
oc auth can-i list deployments.apps -n openshift-monitoring
oc auth can-i list statefulsets.apps -n openshift-monitoring
oc get clusteroperator monitoring
oc get pods -n openshift-monitoring
oc get deployments,statefulsets -n openshift-monitoring
```
Monitoring components vary by platform version and topology. Missing components are not automatically failures.

For targeted logs, obtain approval and use a named pod/container, a short tail and time range:
```bash
oc logs -n <approved-namespace> <pod-name> -c <container-name> --since=10m --tail=100
```
Review output for credentials, patient data, identifiers and tokens before sharing.

PowerShell: the same `oc` commands run in PowerShell; use `$env:KUBECONFIG` only for a pre-existing approved local kubeconfig path. Avoid shell redirection into shared folders.

## Alert interpretation
Correlate firing alerts with ClusterOperator conditions, node pressure, namespace events and workload symptoms. Alertmanager silence or inhibition is not incident resolution. Querying metrics in the console requires monitoring permissions and may be restricted. A quiet alert list does not establish healthy service-level objectives. No series, stale series, zero samples and a measured zero are distinct outcomes. In an approved console query context, inspect `up` for selected targets: 1 = most recent scrape succeeded, 0 = failed, and absent series may indicate missing discovery or visibility. A successful scrape does not prove app health. Define platform/application/DBRE SLOs and owners: API/route success and latency, workload request errors, database replication lag and backup freshness. Compare environment-specific thresholds, evaluation windows and traffic volume; use error-budget burn or other agreed alert logic, rather than one fixed CPU threshold. Log collection failure may obscure evidence but does not itself prove app failure.

## Expected results and failure modes
- Healthy cluster: monitoring ClusterOperator typically Available=True, Progressing=False, Degraded=False; investigate exceptions in context, including planned upgrades.
- `Forbidden`: insufficient RBAC, request narrowly scoped view access; do not elevate yourself.
- `NotFound`: verify namespace, component availability and OCP version.
- `CrashLoopBackOff`: inspect pod status/events, resource pressure and operator conditions before changing resources.
- Missing metrics/logs: distinguish collector/target failures, scrape permissions, optional logging stack absence, retention expiration and query selection.

## Production change gate
Do not modify monitoring ConfigMaps, retention, scrape configuration, Operator subscriptions, Alertmanager routes or silences during this read-only lab. Any state-changing response needs a change ticket, platform/security approval, tested backup or config snapshot, blast-radius analysis, rollback procedure and post-change SLO verification. Alert silence must have a documented expiry and incident owner.

## Acceptance and escalation
Capture sanitized timestamps, cluster version, context alias, namespace, command results, alert identifiers and correlated impact. Escalate platform monitoring failures to platform SRE; application alerts to application owner; persistent data service signals to DBRE; log pipeline and retention to observability/security owners. Never declare production readiness without independent review and real cluster evidence.

## References
- [Red Hat OCP 4.22 Observability](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/observability_overview/index)
- [Red Hat OCP 4.22 monitoring overview](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/monitoring/about-ocp-monitoring)
- [Kubernetes fundamentals in this repository](../../kubernetes/README.md)

- [Monitoring stack 4.22 — configuring user-workload metrics](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/html/configuring_user_workload_monitoring/configuring-metrics-uwm)
- [Monitoring stack 4.22 — accessing metrics](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/html/accessing_metrics/accessing-metrics-as-a-developer)
