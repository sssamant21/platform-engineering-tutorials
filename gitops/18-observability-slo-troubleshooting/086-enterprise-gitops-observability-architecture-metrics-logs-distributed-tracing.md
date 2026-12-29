# Chapter 086 — Enterprise GitOps Observability Architecture, Metrics, Logs and Distributed Tracing

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 18:** Observability, SLOs and Troubleshooting  
**Chapter:** 086 / 100  
**Audience:** SREs, Platform Engineers, DevOps, Observability Engineers, Security Engineers and Incident Commanders

> **Safety:** Run labs on isolated staging clusters with synthetic data. Do not enable verbose production logs containing tokens, export sensitive traces, disable audit logging, or deploy unbounded metric labels. Verify telemetry retention, access control, data residency, cardinality and cost before rollout.

## 1. Mission and learning outcomes

Build an observable enterprise GitOps delivery system covering GitLab CI/CD, container registries, Argo CD controllers, ApplicationSets, Kubernetes, ingress/Gateway, applications, databases and provider APIs.

At completion, you can design telemetry pipelines, instrument services, build service and platform dashboards, correlate releases with incidents, detect collector outages, define monitoring ownership and validate an end-to-end troubleshooting workflow.

## 2. Observability reference architecture

~~~text
GitLab pipeline / runners / registry
               |
       CI events and audit
               |
Argo CD API / repo-server / controller / ApplicationSet
               |
         GitOps metrics and logs
               |
Kubernetes nodes / API / CNI / CSI / Gateway
               |
       metrics / logs / traces
               |
     OpenTelemetry collectors
       /         |         \
 Prometheus   log backend   trace backend
       \         |         /
          Grafana dashboards
               |
       SLO and alert routing
               |
        SRE incident command
~~~

The diagram groups signals by source. In this lab Prometheus scrapes the application directly, a separate log agent reads application output, and a Collector sidecar forwards traces. The traces pipeline does not configure metrics or log ingestion.

Keep local collection and critical alerting available if central telemetry aggregation fails. A central dashboard is not a substitute for independent cloud-provider and cluster-level monitoring.

## 3. Telemetry signals

| Signal | Purpose | Typical sources |
| --- | --- | --- |
| Metrics | Trends, rates, saturation and SLOs | Prometheus, cloud metrics |
| Logs | Discrete errors, state transitions | CI jobs, controllers, apps |
| Traces | Distributed request dependency timing | OpenTelemetry SDKs |
| Events | Kubernetes scheduling and reconciliation | Kubernetes API |
| Audit | Actor, action, time and resource | GitLab, Argo CD, cloud IAM |
| Synthetic | User journey and endpoint validation | External/internal probes |
| Profiles | CPU and allocation investigation | Approved profiling tools |

Correlate these signals using service name, cluster, namespace, environment, region, provider, revision and trace identifiers. Avoid placing personally identifying data in labels.

## 4. Golden signals and USE/RED methods

For user-facing services: latency, traffic, errors and saturation. For resources: utilization, saturation and errors (USE). For services: rate, errors and duration (RED).

A healthy controller or Pod is not proof that user requests succeed. Instrument ingress, application and dependencies.

## 5. Label and attribute contract

~~~yaml
service.name: demo-api
deployment.environment.name: staging
k8s.cluster.name: eks-staging
k8s.namespace.name: demo-staging
cloud.provider: aws
cloud.region: us-east-1
service.version: git-sha-placeholder
team: platform-sre
~~~

Use these OpenTelemetry resource attributes for logs and traces. The team field is a local convention. Treat service.version as the deployed build version. Record the separate GitOps revision in deployment events. For Prometheus use the bounded [Chapter 084](../17-multicloud-multicluster/084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) labels service_name, environment, cluster_id, provider and region. Map them explicitly using the Service in Section 12. Do not assume automatic renaming. Keep service.version, commit hashes, trace IDs, request IDs, raw URLs and Pod UIDs out of high-volume metric dimensions. Access-control logs and traces and exclude customer data.

## 6. GitLab CI/CD observability

Capture pipeline duration, queue time, runner saturation, failure rate, deployment frequency, artifact digest, job retry count and release approval latency.

Build a release record linking source commit, pipeline and job IDs, artifact digest, GitOps MR and commit, generated Application, destination cluster and observed runtime digest. Never assume the source commit equals the GitOps commit. Verify each link before attributing an incident to a release. Never export masked CI variables or OIDC tokens.

## 7. GitLab runner telemetry

Monitor runner manager and executor resource utilization, concurrent job limits, Kubernetes executor Pod Pending time, image pull errors, cache availability and job failures.

For a self-managed runner, inspect the runner manager's listen_address and /metrics endpoint. Limit access to authorized scrapers and keep the diagnostics listener off public networks. Runner metrics alone cannot supply every project or approval event. Use scoped GitLab API or webhook data with deduplication by event ID. Distinguish waiting for a runner from waiting for a Kubernetes executor Pod and from a later deployment failure.

## 8. Argo CD observability

Collect controller, repo-server, API server, ApplicationSet controller and notifications component telemetry according to the installed version.

Run this read-only Bash script against the approved management cluster. Supply a trusted single-file kubeconfig, context and independently recorded kube-system UID. The example assumes Argo CD runs in the argocd namespace.

Use jq and supply EXPECTED_SERVER from independent inventory. Match the full HTTPS URL including any explicit port. This example rejects TLS name and proxy overrides. Verify the CA and credentials independently before use.

Use [jq slurp mode](https://jqlang.org/manual/) to reject empty or combined responses. The minified kubeconfig must contain one context linked to one named user and one cluster. This checks local references only. Verify the authenticated principal separately.

~~~bash
set -euo pipefail
: "${KUBECONFIG:?}" "${MGMT_CONTEXT:?}" "${EXPECTED_UID:?}"
k=(kubectl --kubeconfig "$KUBECONFIG" --context "$MGMT_CONTEXT" --request-timeout=15s)
: "${EXPECTED_SERVER:?}"
[[ "$EXPECTED_SERVER" == https://* ]]
"${k[@]}" config view --minify -o json |
  jq -se --arg server "$EXPECTED_SERVER" --arg context "$MGMT_CONTEXT" 'if length != 1 then error("expected one response") else .[0] end |
    ."current-context" == $context and (.clusters | length) == 1 and
    (.contexts | length) == 1 and .contexts[0].name == $context and
    (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
    .contexts[0].context.user == .users[0].name and
    .contexts[0].context.cluster == .clusters[0].name and
    (.clusters[0].cluster | .server == $server and
      .["insecure-skip-tls-verify"] != true and
      .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null
uid=$("${k[@]}" get namespace kube-system -o jsonpath='{.metadata.uid}')
[[ "$uid" == "$EXPECTED_UID" ]]
"${k[@]}" -n argocd get deployment,statefulset,pod,service
"${k[@]}" -n argocd get applications.argoproj.io,applicationsets.argoproj.io,appprojects.argoproj.io
"${k[@]}" -n argocd get events --sort-by=.metadata.creationTimestamp
~~~

Creation time orders event objects, not every occurrence of a repeated event. Compare event times, last observed times and controller logs in UTC. Select the actual Pod and container from discovery. For authorized inspection in the same verified session, use `"${k[@]}" -n argocd logs "$POD" -c "$CONTAINER" --since=15m --tail=200`. Inspect previous container logs after a restart when available. Redact before sharing. Check all relevant replicas.

Look for argocd_app_info on the application controller metrics endpoint. Inspect sync_status and health_status together with the observed revision and last operation. Verify actual Services and ports from the installed chart. A missing series could mean failed discovery, access or scraping.

## 9. Argo CD health versus sync

**Synced** indicates desired-state comparison, while **Healthy** reflects supported resource health assessments. Both can be green during an application-level outage.

Track OutOfSync age, sync failures, repo fetch failures, application health, cluster API connectivity and actual synthetic user checks.

## 10. ApplicationSet observability

Record generator type, target count, expected versus actual Applications, reconciliation errors, controller restarts and unexpected deletion events.

Compare expected and observed Application names, owners, servers, namespaces and revisions with the independently approved inventory. A valid selector can replace a target without changing the count or causing a reconciliation error. Detect retained Applications separately from newly generated results.

## 11. Kubernetes infrastructure metrics

Track node Ready, CPU, memory, disk pressure, Pod Pending, restart counts, HPA, autoscaler, API server availability, kubelet, the configured DNS resolver, CNI, CSI, ingress/Gateway and PVC capacity.

The scheduler uses resource requests for placement. CPU limits can cause throttling. For a CPU utilization HPA, check requests on all relevant containers and verify the resource metrics API. Scraping Prometheus alone does not provide an HPA metrics API.

## 12. Prometheus Operator monitoring

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-api-metrics
  namespace: demo-staging
  labels:
    observability: demo-api
    service_name: demo-api
    environment: staging
    cluster_id: eks-staging
    provider: aws
    region: us-east-1
spec:
  selector:
    app: demo-api
  ports:
    - name: metrics
      port: 9090
      targetPort: 9090
---
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: demo-api
  namespace: monitoring
spec:
  targetLabels: [service_name, environment, cluster_id, provider, region]
  namespaceSelector:
    matchNames: [demo-staging]
  selector:
    matchLabels:
      observability: demo-api
  endpoints:
    - port: metrics
      interval: 30s
      path: /metrics
~~~

Reuse [Chapter 084](../17-multicloud-multicluster/084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) resources if already present. Avoid a second scrape of the same endpoint. Substitute approved per-cluster labels. The demo-api Pod must expose /metrics on TCP 9090. This example uses HTTP on an isolated synthetic network. Restrict traffic to approved scrapers and configure trusted HTTPS when required.

1. Verify the installed Prometheus instance selects the monitoring namespace and ServiceMonitor labels. Add any required release label to the monitor.
2. The monitor selects Services in demo-staging by observability. The Service selects Pods by app. The endpoint references the Service port name.
3. Check EndpointSlices, discovery RBAC, source egress, destination ingress and scrape errors. Confirm the actual sample labels and one scrape per intended endpoint. A missing target differs from a discovered target with up equal to zero.

## 13. OpenTelemetry Collector

~~~yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 127.0.0.1:4317
processors:
  memory_limiter:
    check_interval: 1s
    limit_mib: 256
  batch:
    send_batch_size: 256
    send_batch_max_size: 512
    timeout: 5s
exporters:
  otlp_grpc:
    endpoint: telemetry-gateway.example.internal:4317
    tls:
      insecure: false
      ca_file: /etc/otel/tls/ca.crt
      cert_file: /etc/otel/tls/client.crt
      key_file: /etc/otel/tls/client.key
    sending_queue:
      enabled: true
      queue_size: 100
    retry_on_failure:
      enabled: true
      max_elapsed_time: 60s
service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [otlp_grpc]
~~~

Run this as a traces-only sidecar in a trusted test Pod. The local SDK sends plaintext OTLP/gRPC to 127.0.0.1:4317. There is no HTTP receiver here. Other Pods cannot use this loopback endpoint. A shared gateway needs its own reachable listener, client authentication, TLS and ingress controls.

For the core Collector 0.167.0, save the block as traces.yaml and run `otelcol validate --config=traces.yaml`. The receiver and exporter have different trust boundaries. Test a rejected client certificate at the gateway and monitor dropped spans during an outage before rollout.

Use a pinned distribution with the otlp_grpc exporter. Some releases use otlp instead. Verify component names with the installed build and validate the file with its validate command before starting. Replace the gateway hostname and mount the CA, client certificate and private key read-only. Require the gateway to verify client identity and check that the server certificate covers the hostname. A successful config check cannot establish connectivity or trust.

## 14. Collector deployment patterns

| Pattern | Benefit | Risk |
| --- | --- | --- |
| DaemonSet | Local node collection | Node pressure |
| Deployment gateway | Central filtering/batching | Shared bottleneck |
| Sidecar | Per-workload isolation | High overhead |
| Agent plus gateway | Balanced topology | More moving parts |

The batch trigger is 256 spans and the maximum batch size is 512 spans. Neither bounds bytes per span. Leave container memory headroom above the 256 MiB limiter setting. The limiter can refuse data and the in-memory queue can overflow or disappear on restart. Track accepted, refused, exported and failed spans plus queue occupancy. Test recovery after a bounded outage with a known input count. A successful retry can duplicate data. Compare distinct span IDs after draining.

## 15. PromQL essentials

Use the [Chapter 084](../17-multicloud-multicluster/084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) demo_requests_total counter. Initialize both good and bad outcome series for every target, increment exactly once per eligible request, and include timeouts in the bad outcome at the chosen measurement boundary. The classic latency histogram below is an additional application metric in seconds. Run each query separately.

**Eligible requests per second**

~~~promql
sum by (cluster_id, environment, service_name) (
  rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[5m])
)
~~~

**Failed requests per second**

~~~promql
sum by (cluster_id, environment, service_name) (
  rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[5m])
)
~~~

**Estimated 99th percentile in seconds**

~~~promql
histogram_quantile(
  0.99,
  sum by (le, cluster_id, environment, service_name) (
    rate(demo_request_duration_seconds_bucket{environment="staging",service_name="demo-api"}[5m])
  )
)
~~~

Apply rate before aggregation to handle counter resets per target. Keep le for classic histograms and use compatible cumulative bucket boundaries including +Inf across replicas. Native histograms use the histogram metric directly. Aggregate distributions before computing percentiles. Averaging Pod percentiles gives an invalid fleet estimate. Display observation volume with p99. Use the exact threshold bucket divided by count for a latency objective when the bucket exists.

## 16. Alert rule example

This native Prometheus rule warns when the five-minute bad fraction stays above 5% with at least 100 estimated requests per window. It complements [Chapter 084](../17-multicloud-multicluster/084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md)'s multi-window SLO alert. Save the groups document as rules.yml. With Prometheus Operator, place groups under spec of a selected PrometheusRule.

~~~yaml
groups:
  - name: demo-api
    interval: 30s
    rules:
      - record: demo:eligible_requests:increase5m
        expr: |
          sum by (cluster_id, environment, service_name) (
            increase(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[5m])
          )
      - alert: DemoApiHighErrorRate
        expr: |
          (
            sum by (cluster_id, environment, service_name) (
              increase(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[5m])
            )
            / demo:eligible_requests:increase5m{environment="staging",service_name="demo-api"}
          ) > 0.05
          and on (cluster_id, environment, service_name)
          (demo:eligible_requests:increase5m{environment="staging",service_name="demo-api"} >= 100)
        for: 10m
        labels:
          severity: warning
          team: platform-sre
        annotations:
          summary: 'Demo API bad fraction above 5% on {{ $labels.cluster_id }}'
          runbook_url: https://runbooks.example.internal/demo-api-errors
~~~

Replace the runbook URL with an accessible team resource. At 100 eligible requests, five failures do not exceed the threshold and six do. At 99 requests even a total outage is below the volume gate. Use an independent synthetic alert for sparse or silent services. Detect missing outcomes, missing targets and rule evaluation failures separately. Do not treat an absent warning as evidence of availability.

Prometheus estimates increase at range boundaries. The pending timer starts at the first qualifying evaluation for each label set and resets when the condition disappears. A five-minute window can produce values before five full minutes of history exist. Alertmanager grouping and notification delays are additional. Check for label collisions if a rule engine injects extra labels.

Run `promtool check rules rules.yml` and `promtool test rules tests.yml` with this synthetic fixture. EKS has six bad requests per hundred. AKS stays below threshold. The first check is inside the pending period.

~~~yaml
rule_files: [rules.yml]
evaluation_interval: 30s
tests:
  - interval: 30s
    input_series:
      - series: 'demo_requests_total{cluster_id="eks-staging",environment="staging",service_name="demo-api",outcome="bad"}'
        values: '0+6x40'
      - series: 'demo_requests_total{cluster_id="eks-staging",environment="staging",service_name="demo-api",outcome="good"}'
        values: '0+94x40'
      - series: 'demo_requests_total{cluster_id="aks-staging",environment="staging",service_name="demo-api",outcome="bad"}'
        values: '0+1x40'
      - series: 'demo_requests_total{cluster_id="aks-staging",environment="staging",service_name="demo-api",outcome="good"}'
        values: '0+99x40'
    alert_rule_test:
      - eval_time: 5m
        alertname: DemoApiHighErrorRate
        exp_alerts: []
      - eval_time: 15m
        alertname: DemoApiHighErrorRate
        exp_alerts:
          - exp_labels:
              cluster_id: eks-staging
              environment: staging
              service_name: demo-api
              severity: warning
              team: platform-sre
            exp_annotations:
              summary: Demo API bad fraction above 5% on eks-staging
              runbook_url: https://runbooks.example.internal/demo-api-errors
~~~

## 17. Grafana dashboard design

Provide fleet overview, GitLab delivery, Argo CD reconciliation, Kubernetes health, ingress, application RED, database dependencies, security audit, backup and cost views.

Every dashboard should include owner, datasource, time range, units, query links and relevant runbook. Prefer ratios and rates over raw counter values.

## 18. Structured application logging

~~~json
{
  "timestamp": "2026-10-15T10:00:00Z",
  "level": "ERROR",
  "service_name": "demo-api",
  "environment": "staging",
  "cluster_id": "eks-staging",
  "release": "demo-2026-10-15",
  "span_id": "0000000000000002",
  "trace_id": "00000000000000000000000000000001",
  "message": "dependency timeout",
  "dependency": "synthetic-database",
  "duration_ms": 1800
}
~~~

This is application JSON. Map its fields explicitly to the backend's timestamp, severity, resource, trace ID and span ID fields. Use the active span context in real systems. Keep identifiers in searchable fields without creating a separate indexed log stream for each trace. Never log passwords, bearer tokens, session cookies or raw patient/customer data.

## 19. Log collection and retention

Use approved collectors and backends (for example Fluent Bit, OpenTelemetry Collector or provider agents). Set parsing, redaction, retention, access and storage tiers.

Avoid infinite retry loops and unbounded disk buffers. Protect audit evidence from ordinary application operators.

## 20. Distributed tracing

Instrument ingress, API, database calls and queue consumers. Propagate W3C trace context and capture service/dependency span timing.

For a synthetic synchronous request, the upstream caller can send this W3C traceparent header.

~~~text
00-00000000000000000000000000000001-0000000000000003-01
~~~

The API keeps the 32-hex trace ID and records the incoming 16-hex parent ID as its parent. Its new server span uses its own ID, illustrated by the log in Section 18. A downstream call propagates the current outgoing span ID. Neither ID may be all zeroes. Treat inbound context as untrusted and avoid credentials or personal data in baggage.

Head sampling can discard a request before its error is known. For tail sampling route spans for a trace to the same decision instance and account for late spans, memory limits and decision latency. Tail sampling cannot recover spans already discarded upstream. A valid log trace ID does not guarantee a stored trace.

## 21. Trace propagation failures

Missing parent spans may indicate proxy header stripping, SDK mismatch, sampling, async context loss or exporter outage. Confirm propagation at each hop with a synthetic request.

## 22. Synthetics and black-box probes

Probe health and critical user workflows from approved regions. Distinguish liveness from real business transaction success.

Use non-sensitive synthetic accounts and ensure tests do not mutate production data or create costly workloads.

## 23. Security and audit telemetry

Monitor cloud IAM changes, Kubernetes RBAC changes, GitLab protected branch events, Argo CD AppProject edits, ApplicationSet changes, admission denials and secret access failures.

Preserve who, what, when, where and approved change reference. Audit logging must be tested, not assumed enabled.

## 24. Telemetry reliability and FinOps

Set sampling, retention, cardinality budgets, collector capacity, compression and egress constraints. For 20 targets with 10 existing series each, adding four values of a new dimension to every combination can grow 200 series to 800. At 30-second scrapes this changes the daily sample estimate from 576,000 to 2,304,000 before replication and recording rules. Estimate cost per provider and region.

Monitoring infrastructure is production infrastructure: give it SLOs, backup/recovery procedures, ownership and safe change management.

## 25. Operational acceptance

The system should detect a synthetic bad rollout, identify its GitLab revision, show Argo CD drift/sync state, trace user latency to a dependency, retain cloud/Kubernetes audit context and support recovery with documented evidence.

Before fault injection, document the healthy baseline, a single disposable target, time and resource limits, a rollback owner and an independent observation path. Stop if evidence disappears or a shared service is affected. Restore and verify baseline between tests.

## 26. Lab A — Telemetry inventory

1. List GitLab, Argo CD, Kubernetes and app telemetry sources.
2. Record provider, cluster and environment.
3. Identify missing metrics/logs/traces/audit.
4. Check retention and access.
5. Review collector resources and costs.
6. Archive redacted inventory.

**Pass:** coverage and ownership documented.

## 27. Lab B — GitLab pipeline instrumentation

1. Run protected synthetic pipeline.
2. Record queue, execution and retry duration.
3. Associate commit SHA and MR ID.
4. Capture artifact digest.
5. Simulate a failing test.
6. Verify dashboard attribution.

**Pass:** delivery failure traceable to pipeline.

## 28. Lab C — Argo CD metrics

1. Inspect installed Argo CD chart/version.
2. Discover actual metrics Services.
3. Configure supported scraping.
4. Change a tracked top-level annotation on a disposable Deployment under an approved self-heal pause.
5. Observe sync and health metrics.
6. Reconcile the approved revision and restore the prior self-heal setting.

**Pass:** reconciliation visible.

## 29. Lab D — ApplicationSet telemetry

1. Record expected target count.
2. Reconcile disposable ApplicationSet.
3. Observe generated Applications.
4. Test a malformed selector and a valid same-count target substitution in offline copies.
5. Require rejection of the malformed input and an inventory mismatch for the substituted destination.
6. Restore inventory.

**Pass:** fleet placement anomalies observable.

## 30. Lab E — Kubernetes metrics

1. Inspect node and Pod metrics.
2. Deploy synthetic resource-constrained workload.
3. Confirm CPU requests, metrics availability, HPA bounds and quota before capped CPU demand.
4. Observe requests, limits and HPA.
5. Verify alerts.
6. Remove workload.

**Pass:** saturation and scheduling correlated.

## 31. Lab F — Prometheus ServiceMonitor

1. Expose synthetic /metrics endpoint.
2. Verify named Service port.
3. Apply ServiceMonitor.
4. Confirm target Up.
5. On a disposable endpoint verify a scoped policy change blocks the scraper. Check for overlapping allows and confirm the discovered target reports up equal to zero.
6. Restore and verify samples.

**Pass:** discovery and failure detection work.

## 32. Lab G — OpenTelemetry collector

1. Deploy supported collector.
2. Configure OTLP receiver and TLS exporter.
3. Generate synthetic spans.
4. Inspect collector memory and queue.
5. Simulate destination outage.
6. Restore export and verify queue drain, deduplicated delivery, dropped spans and application latency.

**Pass:** telemetry pipeline bounded and resilient.

## 33. Lab H — Structured logs

1. Emit synthetic JSON application logs.
2. Add service, cluster, release and trace_id.
3. Verify parsing and search.
4. Use a nonsecret sentinel in a disposable sensitive field before the redaction stage.
5. Confirm the sentinel is absent from exported data, buffers and error paths while a benign control field survives.
6. Check retention controls.

**Pass:** logs searchable without secret exposure.

## 34. Lab I — Distributed tracing

1. Instrument frontend and API.
2. Propagate W3C trace context.
3. Add synthetic slow dependency.
4. Identify high-latency span.
5. Correlate log by trace ID.
6. Verify sampling and redaction.

**Pass:** latency root cause traceable.

## 35. Lab J — Grafana service dashboard

1. Build RED panels.
2. Add deployment revision annotation.
3. Display error fraction and p99 latency.
4. Link logs and traces.
5. Link runbook.
6. Review with service owner.

**Pass:** dashboard supports incident triage.

## 36. Lab K — Alert routing

1. Create staging error alert.
2. Generate bounded synthetic 5xx classified as bad above the Section 16 threshold and volume gate for the full pending period.
3. Verify threshold and duration.
4. Confirm team routing.
5. Recover workload.
6. Check resolution in Prometheus and verify delivery if the receiver enables resolved notifications.

**Pass:** alerts actionable and deduplicated.

## 37. Lab L — Synthetic user journey

1. Create approved synthetic endpoint.
2. Run regional black-box probe.
3. Record TLS, DNS and request timing.
4. Simulate endpoint failure.
5. Verify alert.
6. Restore and compare metrics.

**Pass:** user impact detectable.

## 38. Lab M — Audit correlation

1. Use an approved disposable read-only Role change through the platform workflow and restore its previous state.
2. Trigger denied cloud IAM access.
3. Find GitLab/Argo CD change context.
4. Correlate actor, cluster and timestamp.
5. Verify audit retention.
6. Archive redacted evidence.

**Pass:** change history attributable.

## 39. Lab N — Cardinality and cost

1. Measure current series count and ingestion.
2. Use a separate synthetic metric family with exactly four fixed label values, a series cap and an automatic stop time.
3. Observe growth and cost proxy.
4. Stop the fixture. Never drop a distinguishing label if doing so would merge separate time series into identical label sets.
5. Check active series and ingestion after staleness. Historical series remain until retention removes them.
6. Document guardrail.

**Pass:** cardinality explosion controlled.

## 40. Lab O — End-to-end incident

1. Deploy synthetic bad revision through GitLab.
2. Observe Argo CD sync and application regression.
3. Trigger user-facing error alert.
4. Trace failing request to dependency.
5. Revert the affected cohort through a reviewed GitOps MR and manually sync where automation is disabled.
6. Verify recovery and write RCA.

**Pass:** all telemetry supports a complete incident timeline.

## 41. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Discovered target Down | Endpoint, TLS or traffic failure | Inspect last scrape error |
| 2 | Metrics absent | Exporter/port mismatch | Inspect endpoint |
| 3 | Metrics cardinality spikes | Unbounded labels | Bound dimensions at source |
| 4 | Incorrect p99 | Histogram aggregation | Correct query |
| 5 | Argo CD metrics missing | Component service/version | Inspect chart |
| 6 | ApplicationSet drift invisible | Missing target metric | Add diff checks |
| 7 | GitLab pipeline dashboard empty | No exporter/API | Restore source |
| 8 | Collector OOM | Queue/batch pressure | Bound memory |
| 9 | OTLP export fails | TLS/endpoint/auth | Repair trust |
| 10 | Trace parent missing | Context propagation | Check sanitized context IDs |
| 11 | Logs unparseable | Schema mismatch | Fix parser |
| 12 | Secret appears in logs | Redaction gap | Contain and rotate |
| 13 | Alerts never fire | Query/route mismatch | Test rule |
| 14 | Alert storm | Grouping/silence issue | Tune routing |
| 15 | Synthetics false positive | Probe dependency | Cross-check |
| 16 | Cloud audit missing | Sink/category disabled | Restore collection |
| 17 | Dashboard slow | Expensive query | Reduce cardinality |
| 18 | Telemetry cost spike | Retention/egress | Apply budget |

## 42. Runbook — GitLab pipeline observability incident

1. Identify project, pipeline, runner and commit.
2. Inspect queue time, runner health and job logs.
3. Verify artifact digest and registry availability.
4. Distinguish CI failure from Argo CD deployment failure.
5. Restore scoped runner or pipeline dependency.
6. Confirm new synthetic job succeeds.
7. Document RCA.

## 43. Runbook — Argo CD reconciliation monitoring failure

1. Identify affected controller and cluster.
2. Check Argo CD component health and metrics Services.
3. Inspect repo-server and controller logs.
4. Verify scrape permissions and NetworkPolicy.
5. Restore metrics without altering app desired state.
6. Test OutOfSync detection.
7. Record evidence.

## 44. Runbook — metrics or collector outage

1. Determine affected signals and clusters.
2. Inspect collector Pods, CPU, memory and queues.
3. Verify endpoints, TLS, credentials and egress.
4. Restore provider-local critical alerts.
5. Apply bounded retry/memory configuration.
6. Generate synthetic metrics/traces.
7. Document missing-data window.

## 45. Runbook — distributed tracing gap

1. Identify service and trace propagation boundary.
2. Inspect W3C trace context at each hop.
3. Verify SDK sampling and exporter status.
4. Restore context and secure export.
5. Generate synthetic transaction.
6. Confirm full span tree and log correlation.
7. Record prevention.

## 46. Runbook — alert noise or blind spot

1. Identify service SLI and alert rule.
2. Review numerator, denominator and windows.
3. Inspect routing, grouping and inhibition.
4. Test synthetic degradation.
5. Tune thresholds without hiding user impact.
6. Verify alert resolution and configured receiver behavior.
7. Update runbook.

## 47. Runbook — telemetry data exposure

1. Contain affected logs/traces and restrict access.
2. Identify secret or sensitive field and affected retention.
3. Rotate exposed credentials through approved security process.
4. Repair application redaction and collector filters.
5. Verify negative tests.
6. Preserve compliant audit evidence.
7. Complete incident review.

## 48. Evidence template

~~~text
Change/incident ID:
GitLab pipeline, MR, commit and artifact digest:
Argo CD ApplicationSet/Application and revision:
Provider, region, cluster, namespace and service:
Metric source, query and retention:
Log source, parsing and redaction:
Trace ID, sampling and dependency:
Synthetic check and endpoint:
Alert rule, threshold and routing:
Audit event and actor:
Collector status and missing-data window:
Recovery timeline and SLO:
Cost, owner and approval:
~~~

## 49. Scored observability readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| Architecture and source inventory | 15 | Ownership and topology |
| Metrics and GitOps monitoring | 20 | Prometheus/Argo CD |
| Logs, traces and correlation | 20 | End-to-end trace |
| Dashboards and synthetics | 15 | User-facing health |
| Alerting and incident response | 20 | Synthetic failure |
| Security, cost and recovery | 10 | Redaction and budget |
| **Total** | **100** | |

**Pass:** at least 85/100 with mandatory gates: user-impacting outage detectable, GitOps change traceable, sensitive fields redacted, required audit logs available and critical alerts not dependent on a single telemetry backend.

## 50. Final acceptance checklist

- [ ] GitLab, Argo CD, Kubernetes and application signals inventoried.
- [ ] Provider/cluster/environment label contract enforced.
- [ ] Prometheus targets and Argo CD metrics verified.
- [ ] ApplicationSet target count monitored.
- [ ] OpenTelemetry collector bounded and secured.
- [ ] Structured logs parsed and redacted.
- [ ] Distributed traces correlate dependencies.
- [ ] Grafana dashboards include release annotations.
- [ ] Synthetic checks validate user journeys.
- [ ] Alerts tested and routed to owners.
- [ ] Cloud and Kubernetes audit evidence collected.
- [ ] Telemetry failure and cardinality limits tested.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Six production runbooks validated.
- [ ] Readiness score signed off.

## 51. Knowledge check

1. How do metrics, logs and traces complement each other?
2. Why does Argo CD Synced not prove user-facing availability?
3. What labels should be normalized across EKS, AKS and GKE?
4. Why are unbounded metric labels dangerous?
5. How does a ServiceMonitor select scrape targets?
6. What does the OpenTelemetry Collector memory limiter protect?
7. How can you correlate a GitLab release with a slow request?
8. Why do you need independent synthetic checks?
9. How should audit data be protected from ordinary application operators?
10. What happens when central telemetry aggregation fails?

## 52. References

- [Kubernetes context inspection](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [GitLab Runner monitoring](https://docs.gitlab.com/runner/monitoring/)
- [Prometheus Operator API](https://prometheus-operator.dev/docs/api-reference/api/)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus alert state](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Collector configuration](https://opentelemetry.io/docs/collector/configuration/)
- [Collector resiliency](https://opentelemetry.io/docs/collector/resiliency/)
- [Gateway trace routing](https://opentelemetry.io/docs/collector/deploy/gateway/)
- [W3C Trace Context](https://www.w3.org/TR/trace-context/)
- [OpenTelemetry log fields](https://opentelemetry.io/docs/specs/otel/logs/data-model/)
- [Deployment environment attributes](https://opentelemetry.io/docs/specs/semconv/resource/deployment-environment/)
- [Kubernetes log options](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [Prometheus rule unit testing](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)

- [OpenTelemetry](https://opentelemetry.io/docs/)
- [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/)
- [Prometheus](https://prometheus.io/docs/introduction/overview/)
- [Prometheus alerting](https://prometheus.io/docs/alerting/latest/overview/)
- [Grafana dashboard best practices](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/)
- [Argo CD metrics](https://argo-cd.readthedocs.io/en/stable/operator-manual/metrics/)
- [Argo CD ApplicationSet](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [Kubernetes observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [Google SRE workbook](https://sre.google/workbook/table-of-contents/)

---

**Chapter 086 complete — Part 18 started.**

---

[← Previous · 085](../17-multicloud-multicluster/085-multicloud-gitops-enterprise-operations-reliability-disaster-recovery-capstone.md) · [GitOps index](../README.md) · [Next · 087 →](087-gitops-slis-slos-error-budgets-reliability-alerting.md)
