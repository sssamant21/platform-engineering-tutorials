# Chapter 057 — Metrics Server and Prometheus

**Track:** Kubernetes Administration · **Part 12 — Observability and Monitoring**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapter 056; kubectl, Windows PowerShell; read-only access to Metrics API and an approved Prometheus endpoint if available

## 1. Production scenario

An API's p95 latency rises during a batch workload. `kubectl top` shows modest CPU use, yet the application reports throttling and memory pressure. Meanwhile, a Prometheus dashboard has missing data for one node because a scrape target is down. The SRE must distinguish short-term resource metrics from historical time series, validate scrape health and use PromQL to correlate application impact with infrastructure behavior.

**Goal:** understand Metrics Server, Prometheus, kube-state-metrics and the metrics pipeline; execute safe diagnostics; design production-grade recording rules, alerts and monitoring acceptance criteria.

### Learning objectives

1. Explain the Kubernetes resource metrics pipeline and Metrics API.
2. Diagnose Metrics Server health and `kubectl top` failures.
3. Explain Prometheus pull-based scraping, service discovery, labels, TSDB and retention.
4. Differentiate node-exporter, kubelet/cAdvisor, kube-state-metrics and application metrics.
5. Write PromQL for CPU usage, throttling, memory, Pod readiness and restart trends.
6. Detect missing targets and stale data without misinterpreting zero values.
7. Design reliable metrics collection, alerting and production troubleshooting runbooks.

## 2. Metrics architecture

Follow two independent data paths.

| Path | Producer and collection | Consumer | Diagnostic question |
|---|---|---|---|
| Recent resource usage | Metrics Server collects CPU and memory from kubelets and serves the aggregated `metrics.k8s.io` API | `kubectl top` and resource-based Horizontal Pod Autoscalers (HPAs) | Is a recent sample available for this Pod? |
| Historical monitoring | Prometheus discovers targets, scrapes endpoints and stores labeled samples in its time-series database (TSDB) | Dashboards, recording rules and alert rules | What changed over the incident window, and was coverage complete? |

Prometheus sends firing alerts to Alertmanager for routing. Remote write can forward samples to another system. Installing Prometheus alone does not register the resource Metrics API. Custom and external HPA metrics require their own adapters or integrations. If a dashboard loses one node while `kubectl top` still works, investigate each collection path independently.

## 3. Component responsibilities

| Component | Main role | Common operational question |
|---|---|---|
| Metrics Server | Aggregate kubelet resource metrics for Metrics API | Why does `kubectl top` fail? |
| kubelet/cAdvisor | Container CPU, memory and filesystem metrics | Is the container throttled or memory-constrained? |
| node-exporter | Host OS metrics | Is disk I/O or host network saturated? |
| kube-state-metrics | Kubernetes object-state metrics | Are desired and Ready replicas diverging? |
| Prometheus | Scrape, store and query time series | What changed over the incident window? |
| Alertmanager | Route, group and silence alerts | Who should be paged and when? |
| Grafana | Visualize and correlate metrics | How did latency, CPU and restarts change? |

Metrics exposure and names vary by Kubernetes version, container runtime, managed provider and installed exporters. Do not assume all component metrics are accessible on managed EKS/AKS/GKE clusters.

## 4. Safety and prerequisites

Core labs are read-only. Do not deploy monitoring agents or expose metrics endpoints to the internet in production without change approval. Prometheus endpoints can reveal internal topology, workloads and labels; use least-privilege authentication and approved network paths.

Use the same PowerShell session for the Kubernetes checks. Replace the placeholders with an approved workload. Check the displayed context before continuing.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$ns = 'REPLACE_WITH_NAMESPACE'
$pod = 'REPLACE_WITH_POD'
```

```powershell
kubectl --context $ctx version
kubectl --context $ctx auth can-i get pods -n $ns
kubectl --context $ctx auth can-i get pods.metrics.k8s.io -n $ns
kubectl --context $ctx auth can-i list nodes.metrics.k8s.io
kubectl --context $ctx auth can-i list nodes
kubectl --context $ctx auth can-i get apiservices.apiregistration.k8s.io/v1beta1.metrics.k8s.io
```

A named resource read uses `get`. A collection request uses `list`. Skip checks outside your authorized scope. A denied request tells you about access, not backend health.

## 5. Lab 1 — Verify Metrics Server and Metrics API

```powershell
kubectl --context $ctx get apiservice v1beta1.metrics.k8s.io
kubectl --context $ctx describe apiservice v1beta1.metrics.k8s.io
kubectl --context $ctx get --raw "/apis/metrics.k8s.io/v1beta1/namespaces/$ns/pods/$pod"
kubectl --context $ctx -n $ns top pod $pod --containers
kubectl --context $ctx top nodes
```

Inspect the APIService Available condition and the sample's timestamp, window and container names. An available APIService can still have gaps for individual kubelets. For 403 verify permission. For 404 distinguish a missing API registration from a newly started or deleted Pod. For 503 check the aggregation path and backend availability.

### Troubleshooting path

1. Confirm APIService availability and backend Service and its EndpointSlices.
2. Identify the Metrics Server namespace and Deployment if installed.
3. Inspect Pod readiness and recent logs with appropriate permissions.
4. Check Metrics Server-to-kubelet connectivity, TLS and certificate trust.
5. Check aggregation-layer authentication and APIService registration.
6. Recheck `kubectl top` and HPA metrics after remediation.

Avoid bypassing kubelet certificate validation as a default production fix; correct certificate trust and address selection.

## 6. Lab 2 — Compare resource usage with requests and limits

```powershell
$raw = kubectl --context $ctx -n $ns get pod $pod -o json
if ($LASTEXITCODE -ne 0) { throw "Pod unavailable" }
$p = $raw | ConvertFrom-Json
$p.metadata | Select-Object name,uid,creationTimestamp
$p.spec.containers | Select-Object name,resources | ConvertTo-Json -Depth 6
kubectl --context $ctx -n $ns top pod $pod --containers
```

Read the Pod again after sampling. Discard the comparison if the UID changed, the sample predates this Pod or container identity is uncertain. Match container names and compare timestamps. CPU is an average over the reported window. Memory estimates the working set at collection time. A recent restart can make the current reading unrepresentative of a previous spike.

| Signal | Meaning | Pitfall |
|---|---|---|
| CPU usage | Recent consumed CPU | Does not directly reveal throttling |
| Memory usage | Recent reported memory metric | Not equivalent to RSS, limit or peak |
| CPU request | Scheduling and CPU-share input | Not a usage cap |
| CPU limit | CPU quota enforcement | Can throttle bursty apps |
| Memory request | Scheduling reservation | Not a hard memory cap |
| Memory limit | Container memory boundary | Exceeding can cause OOM kill |

### Incident question

If `kubectl top` reports 400m CPU on a container with a 500m CPU limit, could throttling still occur? **Yes.** Short bursts can hit quota despite modest averaged usage. Use cumulative throttling counters and `rate()` over a suitable window.

## 7. Lab 3 — Discover Prometheus installation and targets

Ask the monitoring owner for the relevant namespace and query endpoint. Some managed services expose queries without the collector's target API.

```powershell
$monitoring = 'REPLACE_WITH_MONITORING_NAMESPACE'
kubectl --context $ctx -n $monitoring get pods,services
kubectl --context $ctx api-resources --api-group=monitoring.coreos.com
```

If the Prometheus Operator custom resources exist and access permits, inspect ServiceMonitors and PodMonitors in the namespaces selected by the Prometheus resource. The presence of a monitor object alone does not establish discovery. Check its selectors against Service or Pod labels and its endpoint against the intended port.

Use an approved HTTPS endpoint through an authenticated gateway or your organization's authenticated client. The example assumes the gateway already authenticates this session. Never place credentials in the URL.

```powershell
$prom = 'https://REPLACE_WITH_APPROVED_PROMETHEUS'
$targets = Invoke-RestMethod -Uri "$prom/api/v1/targets?state=active" -TimeoutSec 15 -ErrorAction Stop
if ($targets.status -ne 'success') { throw "Target lookup failed" }
$targets.data.activeTargets | Where-Object { $_.labels.job -eq 'node-exporter' } |
    Select-Object @{Name='Instance';Expression={$_.labels.instance}},health,lastScrape,lastError
```

Review error strings locally and redact sensitive details. Inspect the Targets page for the scrape URL and labels. If the expected target is missing from active results, check dropped targets and discovery before diagnosing connectivity.

### Scrape failure checklist

- Service discovery and label selectors.
- Endpoint IP, port, scheme and metrics path.
- NetworkPolicy, TLS, auth and certificates.
- Exporter readiness and scrape timeout.
- Relabeling rules and dropped targets.
- Resource pressure or excessive metric cardinality.

## 8. Lab 4 — Query basic PromQL and target health

Use one cluster and one nonduplicated scrape source for these examples. Substitute the actual job, namespace and instance labels. If your backend merges clusters, select a single cluster explicitly on **every** selector before aggregating. Inspect label sets first. Repeated scrapes of the same source can double totals. Run each expression separately.

### Count failed scrapes

```promql
sum by (job) (up{job="node-exporter"} == bool 0)
```

A successful scrape has `up=1`. A failed scrape has `up=0`. Ordinary `== 0` retains only failed samples with their original zero values. Summing those values gives zero even during an outage. The `bool` comparison converts each failure to one and success to zero. With samples 1, 0, 0 the sum is two. With no series the result is empty.

### Find coverage gaps

```promql
absent_over_time(up{job="node-exporter",instance="node-b:9100"}[5m])
```

This returns one when the entire window lacks matching samples. A failed scrape still supplies a sample. Check the expected instance label against discovery. A job-wide absence check misses a single lost node when peers remain. Track expected inventory separately. A healthy scrape can also omit a particular metric after filtering or exporter changes.

### Query through PowerShell

```powershell
$query = [uri]::EscapeDataString('up{job="node-exporter"}')
$reply = Invoke-RestMethod -Uri "$prom/api/v1/query?query=$query" -TimeoutSec 15 -ErrorAction Stop
if ($reply.status -ne 'success' -or $reply.data.resultType -ne 'vector') { throw "Unexpected query response" }
$reply.warnings
$reply.infos
if (!$reply.data.result) { throw "Empty result. Verify discovery and labels." }
$reply.data.result | ForEach-Object {
    [pscustomobject]@{ Instance = $_.metric.instance; Value = $_.value[1] }
}
```

Use the range query API with explicit start, end and step for historical analysis. Inspect warnings and gaps before comparing aggregates. Compare scrape duration with the configured timeout, then check sample counts before and after metric relabeling.

## 9. Lab 5 — CPU, throttling and memory PromQL

The examples assume Linux cAdvisor counters, a single kubelet scrape of those metrics and application namespace `shop`. Exclude empty and infrastructure container labels. Inspect your series before applying these filters.

### CPU usage in cores

```promql
sum by (namespace, pod, container) (
  rate(container_cpu_usage_seconds_total{job="kubelet",namespace="shop",container!="",container!="POD"}[5m])
)
```

Apply `rate` to each counter before aggregation so Prometheus can account for resets. A sustained 120 CPU-seconds over 300 seconds corresponds to 0.4 cores or 400m. Choose a window with enough samples for your scrape interval.

### Fraction of throttled enforcement periods

```promql
sum by (namespace, pod, container) (
  rate(container_cpu_cfs_throttled_periods_total{job="kubelet",namespace="shop",container!="",container!="POD"}[5m])
)
/
(
  sum by (namespace, pod, container) (
    rate(container_cpu_cfs_periods_total{job="kubelet",namespace="shop",container!="",container!="POD"}[5m])
  ) > 0
)
```

The denominator comparison keeps the original positive rate. A zero or missing denominator yields no ratio. For 30 throttled periods among 300, the fraction is 10%. It says nothing about how long each stall lasted. Check throttled seconds, CPU limits, application latency and host contention before recommending changes.

### Working set in bytes

```promql
container_memory_working_set_bytes{job="kubelet",namespace="shop",container!="",container!="POD"}
```

This gauge can fall after a restart. Match the same container and time window to its limit and termination reason. Investigate duplicate series before summing memory.

### Restart increase

```promql
sum by (namespace, pod, uid) (
  increase(kube_pod_container_status_restarts_total{job="kube-state-metrics",namespace="shop"}[15m])
)
```

Check that your exporter provides the Pod UID. A recreated Pod starts a new identity. The extrapolated increase can be fractional. Use termination details and previous logs from Chapter 056 to identify the failure.

## 10. Lab 6 — Workload availability and scheduling PromQL

### Deployment shortfall

```promql
clamp_min(
  kube_deployment_spec_replicas{job="kube-state-metrics",namespace="shop"}
  - kube_deployment_status_replicas_available{job="kube-state-metrics",namespace="shop"},
  0
)
```

The two gauges must have matching labels apart from the metric name. A missing operand produces no result. A rollout can temporarily have extra available replicas, so floor the shortfall at zero. Compare with rollout status and customer impact.

### Pending Pods

```promql
sum by (namespace) (
  kube_pod_status_phase{job="kube-state-metrics",namespace="shop",phase="Pending"}
)
```

Sum the phase indicators to preserve zero when all observed Pods are in other phases. An unassigned Pending Pod and an assigned Pod waiting on an image need different investigations.

### Find nodes without a true Ready condition

```promql
kube_node_status_condition{job="kube-state-metrics",condition="Ready",status="true"} == 0
```

The filter returns zero-valued samples for nodes whose Ready condition is False or Unknown. Ready nodes drop out. To distinguish the two cases, inspect the active condition below.

```promql
kube_node_status_condition{job="kube-state-metrics",condition="Ready",status=~"false|unknown"} == 1
```

A missing node series appears in neither result. Avoid a bare `== bool 0` as an alert expression. Alert rules treat **every returned series** as active, including those with value zero.

### Regular container CPU requests

```promql
sum by (namespace) (
  kube_pod_container_resource_requests{job="kube-state-metrics",namespace="shop",resource="cpu",unit="core"}
)
```

This sums exported container requests, including any completed Pods still represented. Effective scheduling demand can also depend on init containers, Pod overhead and Pod-level resources. Compare the same workload population and time interval before interpreting a usage-to-request ratio.

## 11. Lab 7 — Monitoring gap and incident tabletop

**Scenario:** a node exporter target disappears from Prometheus discovery at 14:03 UTC, while the API's p95 latency increases at 14:05 UTC. Metrics Server continues to serve `kubectl top` data. A dashboard shows an apparent reduction in total node CPU.

### Required investigation

1. Verify whether the missing target is down or undiscovered.
2. Inspect `up`, `absent()`/inventory checks and target health.
3. Confirm whether aggregate CPU dropped only because a node series vanished.
4. Compare `kubectl top` with Prometheus node/container metrics.
5. Check exporter Service/Endpoint, network policy, TLS and scrape errors.
6. Correlate application latency, request errors and deployment changes.
7. Restore observability and annotate the dashboard's missing-data interval.
8. Document whether customer impact and monitoring failure have a common cause.

**Worked decision.** Three nodes each consumed four cores before the incident. The dashboard then shows eight cores from two nodes. Compare the same two nodes before and after. If both still use four cores, their combined usage is unchanged. The missing node's consumption is unknown. Keep the latency investigation open and flag the gap in the aggregate.

## 12. Prometheus collection and scaling architecture

### Service discovery

Prometheus can discover targets through Kubernetes API metadata and, with Prometheus Operator, `ServiceMonitor`, `PodMonitor` and `Probe` resources. The Operator's CRDs require correct namespace selectors, label selectors and RBAC.

### Retention and capacity

Estimate time-series cardinality, samples per second, scrape interval, retention, WAL/storage growth and query load. High-cardinality labels such as request IDs or user IDs can cause severe TSDB memory and storage pressure. Prefer bounded labels and aggregation.

For example, 200 targets with 1,000 retained series each and a 15-second scrape interval produce roughly 13,333 samples per second, or 1.152 billion samples per day per replica. This estimate excludes recording rules, churn and scrape failures. Measure actual WAL, block and memory growth before sizing retention.

### HA and remote storage

Two Prometheus replicas improve scrape/alert availability but do not automatically provide deduplicated long-term storage. Remote write/long-term storage systems require their own availability, ingestion lag, retention and query consistency design.

### Security

Use TLS/authentication, least-privilege Kubernetes discovery permissions, network isolation and restricted dashboard access. Never expose unprotected metrics endpoints containing sensitive labels.

## 13. Production alerts and recording rules

### Rule file

Save as `ch057.rules.yml` for local testing. These examples use a single-cluster Prometheus. A recording rule stores a reusable result. An alert stays pending while its expression continuously returns the same label set for less than the configured duration. A healthy sample clears this failure condition.

```yaml
groups:
  - name: kubernetes-observability
    interval: 1m
    rules:
      - record: job:node_exporter_failed_targets:sum
        expr: sum by (job) (up{job="node-exporter"} == bool 0)
      - alert: PrometheusTargetDown
        expr: up{job="node-exporter"} == 0
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Scrape failed for {{ $labels.instance }}"
      - alert: DeploymentUnavailableReplicas
        expr: |
          kube_deployment_spec_replicas{job="kube-state-metrics",namespace="shop"}
          - kube_deployment_status_replicas_available{job="kube-state-metrics",namespace="shop"} > 0
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Replica shortfall for {{ $labels.namespace }}/{{ $labels.deployment }}"
```

A target removed from discovery can stop matching the down alert once the series goes stale. Pair this rule with coverage checks against expected inventory. For Deployment alerts, account for planned rollouts, label changes, collector outages and maintenance. Verify rule state in Prometheus separately from notification delivery in Alertmanager.

### Local rule tests

Save as `ch057.test.yml` beside the rule file. At minute zero node B starts failing. It remains down through minute five, recovers at minute six and node C is absent throughout. In a separate case node D reports once at minute zero. The underscores represent missing samples. At minute four the last success is still inside the five-minute window. On Prometheus 3.x the range excludes its left boundary. At minute five the sample at minute zero has left the window. Minute six confirms continued absence. Test with the deployed engine before assuming identical behavior on older releases.

```yaml
rule_files:
  - ch057.rules.yml
evaluation_interval: 1m
tests:
  - interval: 1m
    input_series:
      - series: 'up{job="node-exporter",instance="node-a:9100"}'
        values: '1 1 1 1 1 1 1'
      - series: 'up{job="node-exporter",instance="node-b:9100"}'
        values: '0 0 0 0 0 0 1'
    alert_rule_test:
      - eval_time: 4m
        alertname: PrometheusTargetDown
        exp_alerts: []
      - eval_time: 5m
        alertname: PrometheusTargetDown
        exp_alerts:
          - exp_labels:
              job: node-exporter
              instance: node-b:9100
              severity: warning
            exp_annotations:
              summary: "Scrape failed for node-b:9100"
      - eval_time: 6m
        alertname: PrometheusTargetDown
        exp_alerts: []
    promql_expr_test:
      - expr: job:node_exporter_failed_targets:sum
        eval_time: 5m
        exp_samples:
          - labels: 'job:node_exporter_failed_targets:sum{job="node-exporter"}'
            value: 1
      - expr: job:node_exporter_failed_targets:sum
        eval_time: 6m
        exp_samples:
          - labels: 'job:node_exporter_failed_targets:sum{job="node-exporter"}'
            value: 0
      - expr: absent_over_time(up{job="node-exporter",instance="node-c:9100"}[5m])
        eval_time: 5m
        exp_samples:
          - labels: '{job="node-exporter",instance="node-c:9100"}'
            value: 1
  - interval: 1m
    input_series:
      - series: 'kube_deployment_spec_replicas{job="kube-state-metrics",namespace="shop",deployment="api"}'
        values: '3+0x11'
      - series: 'kube_deployment_status_replicas_available{job="kube-state-metrics",namespace="shop",deployment="api"}'
        values: '2+0x10 3'
    alert_rule_test:
      - eval_time: 9m
        alertname: DeploymentUnavailableReplicas
        exp_alerts: []
      - eval_time: 10m
        alertname: DeploymentUnavailableReplicas
        exp_alerts:
          - exp_labels:
              job: kube-state-metrics
              namespace: shop
              deployment: api
              severity: warning
            exp_annotations:
              summary: "Replica shortfall for shop/api"
      - eval_time: 11m
        alertname: DeploymentUnavailableReplicas
        exp_alerts: []
  - interval: 1m
    input_series:
      - series: 'up{job="node-exporter",instance="node-d:9100"}'
        values: '1 _ _ _ _ _ _'
    promql_expr_test:
      - expr: absent_over_time(up{job="node-exporter",instance="node-d:9100"}[5m])
        eval_time: 4m
        exp_samples: []
      - expr: absent_over_time(up{job="node-exporter",instance="node-d:9100"}[5m])
        eval_time: 5m
        exp_samples:
          - labels: '{job="node-exporter",instance="node-d:9100"}'
            value: 1
      - expr: absent_over_time(up{job="node-exporter",instance="node-d:9100"}[5m])
        eval_time: 6m
        exp_samples:
          - labels: '{job="node-exporter",instance="node-d:9100"}'
            value: 1
```

Run locally with a promtool release matching the intended Prometheus deployment.

```powershell
promtool check rules ch057.rules.yml
if ($LASTEXITCODE -ne 0) { throw "Rule validation failed" }
promtool test rules ch057.test.yml
if ($LASTEXITCODE -ne 0) { throw "Rule tests failed" }
```

Expect both commands to succeed. The tests cover the pending, firing and resolved states, a recorded zero and a missing instance. A passing fixture cannot establish that actual discovery labels, scrape intervals or notification routes match these examples.

## 14. Troubleshooting matrix

| Symptom | Candidate cause | Safe checks |
|---|---|---|
| `kubectl top` unavailable | Metrics API/Server unhealthy | APIService, Metrics Server logs |
| Metrics API 503 | Aggregation or backend issue | APIService conditions, TLS, endpoints |
| Prometheus target DOWN | Exporter/network/auth | Targets API, Service, NetworkPolicy |
| Missing metrics | Discovery/relabeling/retention | Target inventory, `absent()`, labels |
| High CPU throttling | Tight CPU limit | CFS throttling ratio and usage |
| Memory near limit | Workload pressure | Working set, OOM, node condition |
| Prometheus OOM | High cardinality/query load | TSDB series, memory, queries |
| Slow PromQL | Expensive cardinality/range | Query plan, aggregation, retention |
| Alert not firing | Rule evaluation/routing | Rule status, Alertmanager, silence |
| False low CPU aggregate | Missing target | Scrape completeness and inventory |

## 15. Incident runbook

### Detect

1. Confirm application/customer SLIs and investigation window.
2. Verify Metrics API and Prometheus health separately.
3. Identify missing targets, stale series and scrape failures.

### Correlate

1. Compare CPU/memory, throttling, restarts and scheduling metrics.
2. Inspect workload/Node Events and application logs.
3. Match Pod, Node, namespace, zone and deployment revision labels.
4. Form and test competing root-cause hypotheses.

### Mitigate

1. Fix scrape visibility gaps without masking customer-impacting incidents.
2. Remediate proven resource/capacity constraints using approved changes.
3. Validate application request success, latency and data safety.
4. Confirm telemetry and alerting recover after mitigation.

### Close

Record SLI impact, monitoring blind spots, query/rule changes, ownership and follow-up capacity actions.

## 16. Acceptance checklist

- [ ] Metrics Server and Prometheus roles distinguished.
- [ ] Metrics API health and `kubectl top` verified.
- [ ] Resource usage compared with requests, limits and allocatable.
- [ ] Prometheus targets and scrape health inspected.
- [ ] PromQL for CPU, throttling, memory and restarts reviewed.
- [ ] kube-state-metrics object-state queries validated.
- [ ] Missing-series versus zero-value behavior understood.
- [ ] Monitoring gap incident tabletop completed.
- [ ] Retention, cardinality, security and HA architecture reviewed.
- [ ] Alert and recording rules checked against actual metric labels.
- [ ] Incident runbook and SLO acceptance documented.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — full runtime validation and independent technical review pending.

## 17. References

- [Kubernetes Resource Metrics Pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [Metrics Server](https://github.com/kubernetes-sigs/metrics-server)
- [Prometheus Overview](https://prometheus.io/docs/introduction/overview/)
- [PromQL Basics](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Prometheus Functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus Alerting Rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [kube-state-metrics](https://github.com/kubernetes/kube-state-metrics)
- [Prometheus Operator](https://prometheus-operator.dev/)
- [PromQL comparison and matching operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Prometheus HTTP API](https://prometheus.io/docs/prometheus/latest/querying/api/)
- [Rule unit tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Recording rules](https://prometheus.io/docs/prometheus/latest/configuration/recording_rules/)
- [Kubernetes authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Prometheus jobs and instances](https://prometheus.io/docs/concepts/jobs_instances/)
- [cAdvisor metric definitions](https://github.com/google/cadvisor/blob/master/docs/storage/prometheus.md)
- [kube-state-metrics node conditions](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/cluster/node-metrics.md)

---

[← Previous · 056](056-kubernetes-metrics-logs-and-events.md) · [Chapter index](../README.md) · [Next · Chapter 058 — Grafana Dashboards and Alertmanager →](058-grafana-dashboards-and-alertmanager.md)
