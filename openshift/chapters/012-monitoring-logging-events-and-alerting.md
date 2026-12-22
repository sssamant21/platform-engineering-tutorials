# Chapter 012 — Monitoring, Logs, Events and Alerting

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 012](../labs/012-observability-read-only-evidence.md) · [Runbook](../runbooks/monitoring-alert-logging-triage.md) · [Learning path](../README.md)

## Learning objectives and timing
- 0–10 min: OpenShift platform monitoring versus optional user-workload monitoring
- 10–20 min: Prometheus, Alertmanager, monitoring Operators, dashboards
- 20–35 min: read-only cluster and namespace health diagnostics
- 35–50 min: [Lab 012](../labs/012-observability-read-only-evidence.md)
- 50–60 min: [alert triage runbook](../runbooks/monitoring-alert-logging-triage.md) and evidence review

## OpenShift-specific architecture
OpenShift includes core platform monitoring managed by the Cluster Monitoring Operator (CMO). Prometheus collects time series, Thanos Querier provides a query layer; PrometheusRule resources define recording/alerting rules, and Alertmanager groups and routes notifications. Core monitoring includes resource metrics from workloads across namespaces; custom application scrape targets use separately configured user-workload monitoring (UWM). Check whether UWM is enabled, its installed components and whether the project is excluded before treating missing workload metrics as a fault. Configure the stack through its supported interfaces, not directly edited Operator-managed deployments.

| Signal | What it establishes | What it does not establish |
| --- | --- | --- |
| Prometheus target scrape | Collection succeeded at the last scrape | Customer requests or database transactions succeeded |
| Application SLI | Measured user-facing latency or success over a defined window | Every platform component is healthy |
| Pod/container log | A bounded view of available application output | Durable history of replaced pods, all containers or file-based logs |
| API event | A best-effort observation of a state transition or repeated condition | Complete ordered audit history |
| Alert notification | A receiver was notified if delivery is verified | A rule is currently firing or the incident is resolved |

Logging is a separate capability: check the installed Red Hat OpenShift Logging components, supported versions, collection/forwarding configuration, backend and retention. Do not assume Elasticsearch or Loki is present. Logs and metrics may be lost on collector restart, retention expiry or backend failure; a healthy API and a healthy log pipeline are separate checks.

### Diagnose missing user-workload telemetry
Trace the application exporter to the configured monitor and the selected scrape target. A ServiceMonitor matches **Service metadata labels** (not the Service's pod selector); its endpoint port names refer to Service ports. The Service must in turn map to the intended workload and endpoints. In a user namespace, ServiceMonitor discovery is limited to Services in that namespace; setting `namespaceSelector` does not widen it. A PodMonitor instead matches pod labels and scrapes the selected pod endpoints directly. A monitor existing in the API does not prove discovery or scraping. Compare the named objects in [Lab 012](../labs/012-observability-read-only-evidence.md), endpoint readiness using [Lab 009](../labs/009-network-service-route-read-only-audit.md) and the approved console target/metric view. Check path/scheme, network policy, receiver certificates and authentication through the responsible owner; never bypass TLS or inspect credential values to make a target appear healthy.

Scrape interval, retention, number of targets and label cardinality trade off freshness, query cost, storage and availability. Avoid labels derived from user IDs or unbounded request IDs; confirm supported collection limits with platform/observability owners. Missing data can mean collection, query scope, retention, discovery or target failure. Inspect the expected metric schema, units and timestamps before modifying monitoring configuration.

## Prerequisites and RBAC
- Approved identities, isolated target, and independently verified project/context. Check only the named resources and collections required by [Lab 012](../labs/012-observability-read-only-evidence.md); log access also requires the independent named pod and log-subresource check.
- For project queries in Observe > Metrics, use project view permission; `pod-metrics-reader` can be bound to a user project for the documented Thanos API scope. `cluster-monitoring-view` provides broader monitoring access, not a generic permission to list Kubernetes objects. `monitoring-rules-view` permits reading PrometheusRule resources; `monitoring-edit` also grants write capabilities, so it is not a read-only troubleshooting role.
- Check object-read permission independently for each monitor, pod, Service, event and additional namespace. Do not elevate to cluster-admin or bind write roles to diagnose a read-only issue.

## Safe baseline and evidence collection
Use [Lab 012](../labs/012-observability-read-only-evidence.md) for the canonical paired checks; it requires completion of the local target gate before any API operation and distinguishes authorization failure from missing evidence. For complete cluster health and readiness endpoint checks see [Lab 001](../labs/001-read-only-cluster-health-audit.md). The selected lab projections deliberately avoid raw event messages, pod specifications and monitor authentication fields. Use the same oc commands individually in Bash or PowerShell after replacing placeholders.

Container logs require an explicitly approved named pod and container, short time and line/byte limits, and timestamps. `--previous` is only for an available previous instance of that container in the same pod, not the history of a deleted/replaced pod. Verify locally with the installed oc help before use. Do not use exec, debug, broad log selectors, credential dumps, TLS bypass or shared raw logs as a workaround. Even bounded output can contain patient data, identifiers or tokens; inspect privately and record only sanitized conclusions.

## Alert interpretation
In the console use Observe > Alerting > Alerts, Alerting rules and Silences. Check project/source and state filters; the default alert view can omit user alerts. Pending means a rule condition is true but its configured waiting period has not elapsed; firing indicates the rule's firing condition has been reached. Silence/inhibition suppresses notifications without fixing the condition. An alert can fire without a page arriving: separately verify routing, grouping, receiver delivery and acknowledgement through authorized observability evidence. Keep severity and incident impact separate.

In Observe > Metrics select the authorized project first, then one actual target from inventory. Start with an instant/table query or a short interval; avoid wide high-cardinality or all-cluster queries. These are illustrative PromQL expressions, not a guarantee of exporter names/labels:

| Query or signal | Interpretation |
| --- | --- |
| `up{namespace="example-project",job="example-service"}` | 1 = last scrape succeeded; 0 = failed; absent = discovery/visibility/staleness or no matching labels |
| `rate(http_requests_total{namespace="example-project",job="example-service"}[5m])` | Example exporter counter converted to requests/second, accounting for resets; validate metric/labels and choose a window compatible with scrape cadence |
| Database replication lag gauge | Compare the current value in documented units against the service's approved lag/RPO policy; a missing series is not lag zero |

Use a suitable counter-based numerator and denominator for a request error ratio; if the denominator is zero or evidence is missing, do not treat the ratio as zero or success. Compare actual request volume, time window and known deployment events. A quiet alert list, single scrape result or green dashboard cannot certify an SLO.

| Owner | Agree before alert or change approval |
| --- | --- |
| Platform/SRE | API and ingress availability/latency; scrape and alert delivery freshness; monitoring disk headroom and failure-domain coverage |
| Application | Request success/latency SLIs, observation window and minimum traffic; agreed burn-rate and escalation |
| DBRE | Replication lag, quorum/availability, backup freshness and restore RPO/RTO; application/database evidence separate from etcd protection |
| Security/observability | Telemetry access, audit/log retention, data classification, notification destinations and sanitized evidence |

Thresholds must be chosen from owned SLOs, baseline and environment capacity, not copied from examples. Backup age is not restore proof. Log collection failure may obscure evidence but does not itself prove application failure.

## Expected results and failure modes
- Healthy cluster: monitoring ClusterOperator typically Available=True, Progressing=False, Degraded=False; investigate exceptions in context, including planned upgrades.
- `Forbidden`: insufficient RBAC, request narrowly scoped view access; do not elevate yourself.
- `NotFound`: verify namespace, component availability and OCP version.
- `CrashLoopBackOff`: inspect pod status/events, resource pressure and operator conditions before changing resources.
- Missing metrics/logs: distinguish collector/target failures, scrape permissions, optional logging stack absence, retention expiration and query selection.

## Production change gate
Do not modify monitoring ConfigMaps, retention, scrape configuration, Operator subscriptions, Alertmanager routes or silences during this read-only lab. Any state-changing response needs a change ticket, platform/security approval, tested backup or config snapshot, blast-radius analysis, rollback to supported known-good configuration and post-change SLO verification. Configuration reversal cannot reconstruct lost metrics, logs or notifications. Alert silence must have a documented expiry, narrow label scope and accountable incident owner; verify notification delivery when it expires.

## Acceptance and escalation
Capture sanitized timestamps, cluster version, context alias, namespace, command results, alert identifiers and correlated impact. Escalate platform monitoring failures to platform SRE; application alerts to application owner; persistent data service signals to DBRE; log pipeline and retention to observability/security owners. Never declare production readiness without independent review and real cluster evidence.

## References
- [Red Hat OCP 4.22 Observability](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/observability_overview/index)
- [Monitoring stack 4.22 — understanding monitoring](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/discover-monitoring_understanding_the_monitoring_stack)
- [Monitoring stack 4.22 — specify how a service is monitored](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/configure-monitoring_specifying_how_a_service_is_monitored)
- [Monitoring stack 4.22 — permissions to configure user-project monitoring](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/secure-monitoring_granting_users_permission_to_configure_monitoring_for_user_defined_projects)
- [Monitoring stack 4.22 — query project metrics](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/observe-monitoring_querying_metrics_for_user_defined_projects_with_mon_dashboard)
- [Monitoring stack 4.22 — alert and silence filters](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/observe-monitoring_searching_alerts_silences_and_alerting_rules)
- [Red Hat OCP 4.22 — troubleshooting](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/troubleshooting)
- [Red Hat OCP 4.22 — metadata/event APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/metadata_apis/metadata-apis)
- [Kubernetes events.k8s.io/v1 schema (supplementary)](https://kubernetes.io/docs/reference/kubernetes-api/events/event-v1/)
- [Kubernetes log CLI reference (supplementary; confirm installed oc flags)](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [Prometheus — jobs and instances (supplementary)](https://prometheus.io/docs/concepts/jobs_instances/)
- [Prometheus — metric types (supplementary)](https://prometheus.io/docs/tutorials/understanding_metric_types/)
- [Kubernetes fundamentals in this repository](../../kubernetes/README.md)
