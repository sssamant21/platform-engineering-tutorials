# Chapter 060 — Production Observability and Alerting Project

**Track:** Kubernetes Administration · **Part 12 — Observability and Monitoring (final capstone)**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers, on-call responders  
**Prerequisites:** Chapters 056–059; Kubernetes staging cluster, Windows PowerShell, approved monitoring endpoints, RBAC access

## 1. Production scenario and capstone objective

A customer-facing application running on Kubernetes reports elevated p95 latency, intermittent HTTP 5xx errors and Pod restarts. A Prometheus target disappears, making an aggregate CPU dashboard misleading. At the same time, application traces show a slow database dependency, while Alertmanager sends duplicate pages.

**Goal:** design, validate and operate an end-to-end observability system that combines Kubernetes Events, logs, Metrics Server, Prometheus, Grafana, Alertmanager and OpenTelemetry. Demonstrate that it can detect customer impact, identify telemetry gaps, correlate a request across components, route actionable alerts and support a safe incident response.

### Project deliverables

1. Architecture and telemetry source inventory.
2. SLI/SLO definitions and ownership.
3. Prometheus target and metric-quality acceptance report.
4. Grafana dashboard specification.
5. Alert rules, routing and notification test evidence.
6. Trace/log/Event correlation workflow.
7. Controlled failure-simulation results and incident timeline.
8. Production runbook, data-handling controls and handover checklist.

## 2. Reference architecture

Work through the incident using four independent evidence paths.

| Question | Path | What the evidence establishes |
|---|---|---|
| Are customers affected? | Gateway or application counters and histograms → Prometheus → Grafana | Error and latency trends for measured requests |
| Can we trust the data? | Expected inventory → discovery → scrape results → stored series | Coverage, freshness and missing telemetry |
| Where did the request wait? | SDK → OpenTelemetry Collector → trace backend, correlated with logs and Kubernetes Events | Candidate causes for a particular request |
| Did responders receive a useful notification? | Prometheus rule evaluation → Alertmanager → receiver | Firing time, selected route and delivery time |

Grafana queries the data source independently of Prometheus rule evaluation. Metrics Server supplies recent resource measurements for `kubectl top` and autoscaling. It cannot replace missing historical scrapes. Kubernetes Events can expire or aggregate.

### What each exercise proves

Use Labs 2–5 together for a synthetic metrics and notification exercise. Lab 6 requires an instrumented workload for trace correlation. Lab 7 isolates a restart in Kubernetes. The synthetic counter generator and the crash Pod do not serve the same requests. Keep their records separate. Lab 8 asks you to reason about a combined incident.

## 3. Project safety and change gates

**Default execution is read-only plus isolated staging resources.** Do not deliberately fail production nodes, drop real network traffic, overload databases, suppress customer alerts or route synthetic notifications to real on-call receivers.

Before live staging tests:

- Obtain application/platform owner approval and an agreed maintenance window if needed.
- Confirm namespace isolation, resource quota, rollback authority and monitoring access.
- Define explicit abort conditions: unexpected external impact, missing telemetry, unhealthy cluster or uncontrolled resource consumption.
- Verify production data and sensitive identifiers cannot enter trace/log attributes.
- Record baseline SLIs and alert-routing ownership.

Use an approved read-only context for inventory and a separate disposable context for Lab 7. Run the synthetic metrics, Prometheus and Alertmanager components on an isolated training host without production peers or notification integrations. Skip unavailable paths and record them as untested.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$monitoring = 'REPLACE_WITH_APPROVED_NAMESPACE'
```

## 4. Lab 1 — Inventory the telemetry pipeline

After verifying the context, inspect only authorized resources.

```powershell
[DateTime]::UtcNow.ToString('o')
kubectl --context $ctx version
kubectl --context $ctx -n $monitoring get pods,services
kubectl --context $ctx get apiservice v1beta1.metrics.k8s.io
kubectl --context $ctx top nodes
```

Record access denials separately from component failures. Confirm managed services and external collectors with the platform owner. For Events, capture the affected Pod UID in Lab 6 before querying. A resource name search cannot establish complete coverage.

### Inventory worksheet

| Signal | Source | Collection path | Retention | Owner | Health evidence |
|---|---|---|---|---|---|
| Node metrics | kubelet/node-exporter | Prometheus | Define | Platform | Scrape targets |
| Workload state | kube-state-metrics | Prometheus | Define | Platform | Target + samples |
| App SLIs | Application exporter | Prometheus | Define | Application | Request/error metrics |
| Logs | Container stdout/stderr | Collector/backend | Define | Application | Ingestion status |
| Events | Kubernetes API | Event collector | Define | Platform | Recent Event coverage |
| Traces | OTel SDK | Collector/backend | Define | Application | End-to-end trace |
| Alerts | Prometheus rules | Alertmanager | Define | On-call | Test notification |

## 5. Lab 2 — Establish baseline metrics and SLIs

Use a dedicated single-cluster data source. The following fixture lets you reproduce a known incident without real customer traffic. It exposes cumulative counters and a classic histogram over loopback. It models 100 requests each second. During a simulated incident, ten fail with HTTP 503 and take 800 ms. The other 90 succeed in 100 ms. The values describe synthetic observations, not measured server throughput.

### Local metrics fixture

Save as `ch060_metrics.py`. Prepare the training rules, receiver and scraper in Labs 4–5 before starting the timed run. Use Python 3.11 or newer.

```python
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer


def metrics(seconds):
    elapsed = max(0, int(seconds))
    bad = 10 * min(max(elapsed - 360, 0), 720)
    total = 100 * elapsed
    good = total - bad
    name = "http_request_duration_seconds"
    lines = [
        "# TYPE http_requests_total counter",
        f'http_requests_total{{service="example-api",status="200"}} {good}',
        f'http_requests_total{{service="example-api",status="503"}} {bad}',
        f"# TYPE {name} histogram",
    ]
    for le, count in [("0.1", good), ("0.5", good), ("0.8", total), ("+Inf", total)]:
        lines.append(f'{name}_bucket{{service="example-api",le="{le}"}} {count}')
    lines.append(f'{name}_sum{{service="example-api"}} {(good + 8 * bad) / 10}')
    lines.append(f'{name}_count{{service="example-api"}} {total}')
    return ("\n".join(lines) + "\n").encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return
        data = metrics(time.monotonic() - started)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 18060), Handler) as server:
        started = time.monotonic()
        print("Start UTC", datetime.now(timezone.utc).isoformat(), flush=True)
        server.serve_forever()
```

Run `python ch060_metrics.py` once the stack is ready. Keep it running for at least 25 minutes. Record the UTC start time.

| Elapsed time | Synthetic traffic | Expected five-minute panel behavior |
|---|---|---|
| 0–6 minutes | All successful | Allow enough scrapes to compute a rate and a full five-minute window before judging 100 requests/s |
| 6–18 minutes | 10% errors | Ratio rises toward 0.10 as the window fills |
| After 18 minutes | All successful | Ratio decays toward zero over the next five minutes |

In a real service, define which requests qualify and which failures are counted. A request lost before application instrumentation requires an independent gateway or client signal.

### Request throughput

```promql
sum(rate(http_requests_total{job="ch060-training",service="example-api"}[5m]))
```

### Error ratio

```promql
sum(rate(http_requests_total{job="ch060-training",service="example-api",status=~"5[0-9][0-9]"}[5m]))
/
(sum(rate(http_requests_total{job="ch060-training",service="example-api"}[5m])) > 0)
```

### p95 latency (classic histogram)

```promql
histogram_quantile(0.95,
  sum by (le) (rate(http_request_duration_seconds_bucket{job="ch060-training",service="example-api"}[5m]))
)
```

### Fraction completed within 500 ms

```promql
sum(rate(http_request_duration_seconds_bucket{job="ch060-training",service="example-api",le="0.5"}[5m]))
/
(sum(rate(http_request_duration_seconds_count{job="ch060-training",service="example-api"}[5m])) > 0)
```

During a full incident window, 27,000 of 30,000 requests meet the latency threshold. The bucket fraction is 90%. The classic histogram estimates p95 by interpolation within a bucket. For this fixture, 90% fall at or below 0.5 seconds and 100% at or below 0.8 seconds. The estimate is halfway through that interval, or 0.65 seconds. The fixture actually assigns 0.8 seconds to the slowest 10% of requests. The threshold fraction measures compliance directly when a matching boundary exists. For a 30-day SLO use the ratio of qualifying counts over the whole period. Averaging five-minute percentages weights quiet and busy windows equally.

### Check scrape coverage

```promql
up{job="ch060-training"}
```

```promql
absent_over_time(up{job="ch060-training",instance="127.0.0.1:18060"}[5m])
```

A failed scrape leaves a zero. Absence means the window contains no matching samples. Check both alongside expected inventory. After removing a target from discovery, compare the active target list with the timestamp of the last sample. The five-minute absence check stays empty while even one matching sample remains in the window. A previous successful scrape can still appear in an instant query during lookback. A zero denominator drops the SLI ratio. Missing error series can also leave an empty panel, so the fixture initializes both status counters. Inspect an actual incident against 30–60 minutes of baseline where possible.

### Example SLO worksheet (illustrative)

| SLI | Example objective | Measurement |
|---|---|---|
| Availability | 99.9% successful requests / 30 days | HTTP success ratio |
| Latency | 95% of requests at or below 500 ms | Request duration histogram |
| Monitoring coverage | Critical targets monitored | Target inventory + absence checks |
| Alert delivery | Within 2 min after firing | Receiver time minus first firing time |
| Trace coverage | Sampled traces span key dependencies | Trace backend verification |

Choose actual objectives with service owners. Monitoring coverage and notification delay are operational acceptance goals, not substitutes for customer SLOs.

## 6. Lab 3 — Create the observability dashboard specification

Set a fixed UTC range covering the run. Use the Lab 2 queries for rate, error fraction, p95 and threshold compliance. Select seconds for duration and percent from a 0–1 fraction for ratios. Compare the expanded panel queries in Explore. Use the other rows only where corresponding sources exist.

| Row | Panels | Investigation purpose |
|---|---|---|
| Customer SLIs | RPS, error ratio, p95/p99 | Is the customer affected? |
| Workload | Desired/Ready replicas, restarts, Pending | Are workloads healthy? |
| Compute | CPU usage, throttling, memory working set | Is resource pressure involved? |
| Nodes | Ready, pressure, capacity, disk/network | Is the infrastructure constrained? |
| Dependencies | DB pool wait, query latency, cache errors | Is a downstream service slow? |
| Telemetry health | `up`, missing series, Collector failures | Can we trust the data? |
| Change timeline | Deployments, incidents, config changes | What changed? |

### Dashboard acceptance

- Use explicit cluster, namespace, service and environment variables.
- Display correct units and UTC/local time handling.
- Link dashboard panels to runbooks and logs/traces where supported.
- Validate p95 histogram aggregation, label cardinality and sampling coverage.
- Annotate known deployment and maintenance windows.
- Demonstrate behavior when one exporter target disappears.

## 7. Lab 4 — Validate Prometheus scrape and alert rules

For the local run save `ch060-prometheus.yml` beside the rule file. Use a fresh disposable Prometheus with a separate empty data directory, loopback web listener and no remote write or production destinations. All components must share the host network namespace for these loopback addresses. The receiver and Alertmanager are described in Lab 5.

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 30s
rule_files:
  - ch060-rules.yaml
alerting:
  alertmanagers:
    - static_configs:
        - targets: ["127.0.0.1:19093"]
scrape_configs:
  - job_name: ch060-training
    static_configs:
      - targets: ["127.0.0.1:18060"]
```

Run this block after Lab 5 starts the stack, the fixture has been scraped and the first rule evaluation has completed. An evaluation with no matching series can be healthy, so confirm input coverage separately. A successful HTTP request alone cannot establish that an expected rule is loaded.

```powershell
$prom = 'http://127.0.0.1:19090'
foreach ($path in 'targets?state=active','rules','alerts') {
    $reply = Invoke-RestMethod -Uri "$prom/api/v1/$path" -MaximumRedirection 0 -TimeoutSec 10 -ErrorAction Stop
    if ($reply.status -ne 'success') { throw "Query failed" }
    $reply.data | ConvertTo-Json -Depth 12
    if ($path -eq 'targets?state=active') {
        $targets = @($reply.data.activeTargets | Where-Object {
            $_.labels.job -ceq 'ch060-training' -and $_.labels.instance -ceq '127.0.0.1:18060'
        })
        if ($targets.Count -ne 1 -or $targets[0].health -cne 'up') { throw 'Wait for one healthy fixture target' }
    }
    if ($path -eq 'rules') {
        $group = @($reply.data.groups | Where-Object name -ceq ch060-service)
        if ($group.Count -ne 1) { throw 'Missing or duplicate training rule group' }
        foreach ($name in 'Ch060ServiceHighErrorRatio','Ch060DeploymentUnavailable') {
            $rule = @($group[0].rules | Where-Object name -ceq $name)
            if ($rule.Count -ne 1 -or $rule[0].health -cne 'ok') { throw "Check evaluation of $name" }
        }
    }
}
```

### Isolated training rules

Save `ch060-rules.yaml`:

```yaml
groups:
  - name: ch060-service
    rules:
      - alert: Ch060ServiceHighErrorRatio
        expr: |
          (
            sum(rate(http_requests_total{job="ch060-training",service="example-api",status=~"5[0-9][0-9]"}[5m]))
            /
            (sum(rate(http_requests_total{job="ch060-training",service="example-api"}[5m])) > 0)
          ) > 0.05
        for: 5m
        labels:
          severity: warning
          team: training
          cluster: lab
          service: example-api
        annotations:
          summary: "Example API error ratio above 5%"
          description: "Investigate request errors and correlate traces, logs and deployment changes."
      - alert: Ch060DeploymentUnavailable
        expr: |
          kube_deployment_spec_replicas{job="kube-state-metrics",namespace="ch060",deployment="api"}
          - kube_deployment_status_replicas_available{job="kube-state-metrics",namespace="ch060",deployment="api"} > 0
        for: 10m
        labels:
          severity: warning
          team: training
          cluster: lab
          service: example-api
        annotations:
          summary: "Training deployment has unavailable replicas"
```

The fixture continues serving HTTP 200 on /metrics during the simulated incident. Expect up=1 while the modeled error ratio rises. The service rule is a training threshold, not a 30-day error-budget policy. The Deployment rule requires a separate kube-state-metrics source and Deployment named api. The local stack has neither. Record the Deployment rule as **untested** even when the rule file loads. This is a native Prometheus file. Do not apply it as a Kubernetes resource.

```powershell
promtool check rules ch060-rules.yaml
if ($LASTEXITCODE -ne 0) { throw "Invalid training rules" }
promtool check config ch060-prometheus.yml
if ($LASTEXITCODE -ne 0) { throw "Invalid scraper configuration" }
```

## 8. Lab 5 — Verify delivery without paging production

Use [Chapter 058, Labs 5–6](058-grafana-dashboards-and-alertmanager.md) for the isolated Alertmanager configuration and Python capture service. The rule labels match its training route. The fallback discards unmatched notifications, so validate all three routing labels. Neither direct API injection nor a successful route test proves that Prometheus evaluated the error rule.

1. Verify that the training configuration has no production receivers or peers. Reserve loopback ports 18080, 18060, 19090 and 19093. Use a fresh working directory and separate terminals.
2. Run the following processes in their respective terminals after reviewing all files. The empty cluster listen address disables Alertmanager peer discovery for this standalone exercise. Verify the actual startup logs and bound addresses.
3. Start the Lab 2 fixture. Check the target, expression value, pending state, firing state and receiver output. Use the Prometheus Alerts page or query `ALERTS{alertname="Ch060ServiceHighErrorRatio",alertstate="firing"}` over the run.
4. After recovery confirm a resolved webhook for the same label set. Record any missing stage as a gap. Stop the disposable processes using Section 18.

```powershell
# Terminal 1
python capture.py
```

```powershell
# Terminal 2
amtool check-config ch058-alertmanager.yml
if ($LASTEXITCODE -ne 0) { throw "Invalid Alertmanager configuration" }
alertmanager --config.file=ch058-alertmanager.yml --web.listen-address=127.0.0.1:19093 --cluster.listen-address= --storage.path=./ch060-am-data
```

```powershell
# Terminal 3
prometheus --config.file=ch060-prometheus.yml --web.listen-address=127.0.0.1:19090 --storage.tsdb.path=./ch060-prom-data
```

### Timing worksheet

| Timestamp | What to record |
|---|---|
| T0 | Fixture begins modeling failed application requests at minute 6 |
| T1 | First evaluation with a five-minute error fraction strictly above 5% |
| T2 | First firing evaluation after five continuous minutes above threshold |
| T3 | First firing notification recorded by the capture service |
| T4 | First evaluation clearing the condition after recovery |
| T5 | Receiver records resolution |

With a steady request rate, the rolling error fraction crosses 5% roughly 2.5 minutes after T0. Expect T2 around minute 13.5 or later, depending on scrape and evaluation alignment. The first notification for a new group also waits for the configured 15-second group delay. Measure detection as T2 − T0, delivery as T3 − T2 and total delay as T3 − T0. Apply the two-minute delivery target only to T3 − T2. The start of the pending interval is earlier than the first firing evaluation.

## 9. Lab 6 — Correlate logs, Events and traces

Use an authorized instrumented staging workload for this exercise. The fixture has no database or distributed trace. Select a regular container and record the same UTC observation window in each tool.

```powershell
$ns = 'REPLACE_WITH_STAGING_NAMESPACE'
$pod = 'REPLACE_WITH_STAGING_POD'
$container = 'REPLACE_WITH_CONTAINER'
$raw = kubectl --context $ctx -n $ns get pod $pod -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot read Pod" }
$p = $raw | ConvertFrom-Json
$podUid = $p.metadata.uid
$c = $p.status.containerStatuses | Where-Object { $_.name -eq $container }
if (!$podUid -or !$c) { throw "Check Pod and container identity" }
if (!$c.containerID -or ($c.lastState.terminated -and !$c.lastState.terminated.containerID)) {
    throw 'Cannot attribute all requested logs to container IDs. Record the gap and inspect status and Events.'
}
$c | Select-Object name,restartCount,lastState | ConvertTo-Json -Depth 5
kubectl --context $ctx -n $ns logs $pod -c $container --timestamps --since=30m --tail=200 --limit-bytes=65536
if ($LASTEXITCODE -ne 0) { throw "Current log request failed. Record the evidence gap." }
if ($c.lastState.terminated) {
    kubectl --context $ctx -n $ns logs $pod -c $container --previous --timestamps --tail=100 --limit-bytes=32768
    if ($LASTEXITCODE -ne 0) { throw "Previous log request failed. Check log retention." }
}
$raw = kubectl --context $ctx -n $ns get pod $pod -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot recheck log attribution" }
$check = $raw | ConvertFrom-Json
$latest = $check.status.containerStatuses | Where-Object { $_.name -eq $container }
if ($check.metadata.uid -ne $podUid -or !$latest -or
    $latest.lastState.terminated.containerID -cne $c.lastState.terminated.containerID -or
    $latest.restartCount -ne $c.restartCount -or
    $latest.containerID -ne $c.containerID) { throw "Pod or container changed. Recollect evidence." }
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$podUid"
if ($LASTEXITCODE -ne 0) { throw "Event query failed. Do not record an empty result." }
```

Recheck Pod UID and restart count after collecting logs. If either changed, revisit attribution. Use Chapter 056 for timestamp precedence and Chapter 059 for span parentage. Keep raw output in the approved environment.

### Trace correlation procedure

1. Select a slow request trace from the approved trace backend.
2. Compare root span duration with downstream critical-path spans.
3. Check propagation across ingress, service and DB client boundaries.
4. Search structured logs by trace ID where supported.
5. Compare span timing with database query execution and pool-wait metrics.
6. Inspect Kubernetes Events for restarts, readiness or scheduling changes.
7. State which evidence supports each hypothesis and what remains unknown.

**Expected:** a timestamped correlation worksheet that distinguishes slow DB execution from connection-pool wait, network delay or application processing.

## 10. Lab 7 — Controlled staging application failure

**Isolated staging only.** Create a short-lived Pod that exits nonzero, generating observable logs and Events without touching production workloads.

Save `ch060-failure.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: observability-failure
  namespace: ch060
  labels:
    app: observability-failure
spec:
  nodeSelector:
    kubernetes.io/os: linux
  activeDeadlineSeconds: 180
  automountServiceAccountToken: false
  restartPolicy: Always
  containers:
    - name: demo
      image: busybox:1.36
      command: ["/bin/sh", "-c", "echo 'ch060 simulated application error'; exit 42"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
```

```powershell
$lab = 'REPLACE_WITH_VERIFIED_DISPOSABLE_CONTEXT'
$created = kubectl --context $lab create namespace ch060 -o json
if ($LASTEXITCODE -ne 0) { throw "Use a fresh namespace" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace UID" }
$raw = kubectl --context $lab -n ch060 create -f .\ch060-failure.yaml -o json
if ($LASTEXITCODE -ne 0) { throw "Inspect setup and perform cleanup" }
$demoUid = ($raw | ConvertFrom-Json).metadata.uid
if (!$demoUid) { throw "Missing Pod UID" }
$timer = [Diagnostics.Stopwatch]::StartNew()
do {
    Start-Sleep -Seconds 3
    $raw = kubectl --context $lab --request-timeout=10s -n ch060 get pod observability-failure -o json
    if ($LASTEXITCODE -ne 0) { throw "Check lab context" }
    $demo = $raw | ConvertFrom-Json
    if ($demo.metadata.uid -ne $demoUid) { throw "Pod identity changed" }
    $status = $demo.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
} until (($status.restartCount -ge 1 -and $status.lastState.terminated.exitCode -eq 42) -or $timer.Elapsed.TotalSeconds -ge 90)
$status | Select-Object restartCount,lastState | ConvertTo-Json -Depth 5
if ($timer.Elapsed.TotalSeconds -gt 90 -or $status.restartCount -lt 1 -or
    !$status.lastState.terminated.containerID -or $status.lastState.terminated.exitCode -ne 42) {
    throw "Restart evidence incomplete within 90 seconds. Inspect and clean up the lab."
}
if ($status.restartCount -ge 1) {
    kubectl --context $lab -n ch060 logs observability-failure -c demo --previous --timestamps --tail=30
    if ($LASTEXITCODE -ne 0) { throw "Previous log unavailable. Record the gap and clean up." }
    $raw = kubectl --context $lab -n ch060 get pod observability-failure -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot confirm identity after logs" }
    $check = $raw | ConvertFrom-Json
    $latest = $check.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
    if ($check.metadata.uid -ne $demoUid -or !$latest -or $latest.restartCount -ne $status.restartCount -or
        $latest.lastState.terminated.containerID -ne $status.lastState.terminated.containerID) {
        throw "Log attribution changed. Record the gap and clean up."
    }
}
kubectl --context $lab -n ch060 get events --field-selector "involvedObject.uid=$demoUid"
```

Require restart evidence, exit code 42 and the expected log line. Record any retained Events separately. BackOff timing varies. The active deadline limits runtime after Pod start. It cannot guarantee scheduling or remove the namespace. Perform Section 18 cleanup even if observation fails.

## 11. Lab 8 — Missing-metrics and latency incident tabletop

**Scenario timeline**

| Time (UTC) | Observation |
|---|---|
| 14:00 | API p95 rises from 200 ms to 4 seconds |
| 14:01 | One Prometheus target disappears from discovery |
| 14:02 | Grafana aggregate CPU appears to decrease |
| 14:03 | Application logs show DB connection-pool waits |
| 14:04 | Traces show long database client spans |
| 14:05 | Alertmanager sends two duplicate pages |

### Required decisions

1. Confirm customer impact from independent request SLIs.
2. Identify which telemetry is incomplete and why.
3. Restore scrape visibility or mark missing series explicitly.
4. Correlate slow spans with DB pool and query metrics.
5. Distinguish database execution delay from client-side waiting.
6. Review grouping/inhibition and eliminate duplicate pages safely.
7. Validate recovery using error rate, latency, Ready replicas and telemetry coverage.
8. Document incident timeline, evidence, root-cause confidence and owners.

**Worked conclusion.** The observed latency increase precedes the discovery gap by one minute. Removing one time series can explain a drop in aggregate CPU. Compare the same surviving targets over both intervals. Check whether database spans include checkout time and compare pool waits with server-side query duration before recommending a larger pool. Compare alert names, full label sets, evaluator identities and selected routes before classifying two messages as duplicates. Record the customer-impact hypothesis and monitoring failure separately.

## 12. Lab 9 — Validate telemetry failure modes

Review these conditions in a tabletop or approved isolated observability environment:

| Failure | Expected detection | Safe response |
|---|---|---|
| Metrics Server unavailable | `kubectl top`/HPA resource metric errors | Check APIService, backend and kubelet path |
| Prometheus scrape target down | `up == 0` where target remains discovered | Inspect exporter/network/TLS |
| Prometheus target missing | Inventory/absent-series mismatch | Restore discovery and alert coverage |
| Prometheus TSDB pressure | Series count, WAL/storage/ingestion metrics | Reduce cardinality, scale storage |
| Log collector stalled | Backlog/dropped-log indicators | Restore ingestion, preserve audit needs |
| OTel Collector exporter down | Queue/refused/dropped span metrics | Repair backend, apply backpressure safeguards |
| Trace context lost | Partial traces and new roots | Fix propagation across boundaries |
| Alertmanager receiver down | Delivery failures/retry metrics | Validate fallback and escalation |
| Grafana unavailable | Dashboard query failure | Use Prometheus API/alternate access |

**Expected:** monitoring must itself be monitored. Document out-of-band checks for critical telemetry systems.

## 13. Observability SLO and capacity planning

### Reliability objectives

- Define allowable telemetry ingestion delay for critical signals.
- Define target coverage and alert notification latency.
- Define dashboard query availability and retention requirements.
- Document acceptable sampling rates and trace loss.
- Test alert routing after configuration changes.

### Cost and performance

- Control high-cardinality metric labels and Prometheus series growth.
- Set log retention by operational and compliance needs.
- Sample traces deliberately; retain errors/slow traces where justified.
- Monitor Collector CPU, memory, queues and dropped spans.
- Avoid broad unbounded PromQL queries during incidents.
- Plan long-term metrics storage separately from Metrics Server.

### Security and privacy

Do not put tokens, credentials, patient data, personal identifiers or raw SQL parameters into metric labels, logs or span attributes. Apply least-privilege RBAC, TLS/auth, encryption, redaction and access audits.

## 14. Production incident response runbook

### Phase 1 — Detect and scope

1. Confirm affected service, cluster, namespace, zone and incident window.
2. Measure request success, latency, throughput and customer impact.
3. Check Prometheus target coverage and alert delivery health.

### Phase 2 — Correlate evidence

1. Compare application SLIs with resource and object-state metrics.
2. Review current and previous container logs.
3. Inspect Kubernetes Events and node conditions.
4. Find representative slow traces and identify critical-path spans.
5. Check DB/cache/queue dependencies and recent changes.

### Phase 3 — Mitigate

1. Choose lowest-risk evidence-backed application or infrastructure action.
2. Protect stateful quorum and avoid blind force deletion.
3. Restore missing monitoring without hiding the application incident.
4. Use approved alert silences only with scoped matchers and expiry.
5. Validate SLI and telemetry recovery.

### Phase 4 — Close

Record impact, detection delay, time to mitigate, alert quality, trace/log coverage, monitoring gaps, remediation owners and follow-up test schedule.

## 15. Acceptance matrix

| Acceptance test | Pass criterion | Evidence |
|---|---|---|
| Metrics API | Authorized current sample available | APIService + `kubectl top` |
| Prometheus coverage | All critical targets accounted for | Targets + inventory |
| Grafana dashboard | Customer SLIs and resource health visible | Panel review |
| Alert rules | Syntax valid and relevant metrics present | `promtool` + rule evaluation |
| Notification route | Synthetic alert reaches training receiver only | Delivery timestamps |
| Logs/Events | Staging failure observable | Logs, Events, restart count |
| Trace correlation | One end-to-end trace and linked logs | Trace/log evidence |
| Missing-data detection | Missing target not shown as healthy | Observed coverage gap or labeled tabletop |
| Incident workflow | Timeline and hypotheses documented | Runbook exercise |
| Security | No sensitive telemetry leakage | Review sign-off |

A test marked tabletop is not equivalent to live runtime validation. Mark individual rows **Pass**, **Fail**, **Not run** or **Not applicable**, with an owner and evidence link.

## 16. Capstone deliverable template

```text
Project: Chapter 060 — Production Observability and Alerting
Cluster / environment:
Service / namespace:
Owner / reviewer:
Date and time window:
Change approval:

SLIs and SLOs:
Telemetry sources and retention:
Prometheus target health:
Dashboard links:
Alert rules and routing:
Synthetic notification test:
Trace and log correlation:
Staging failure test:
Missing-metrics tabletop:
RTO / detection / notification results:
Known limitations:
Follow-up actions / owners:
Independent technical review:
```

## 17. Final Part 12 acceptance checklist

- [ ] Chapter 056: metrics, logs and Events correlation demonstrated.
- [ ] Chapter 057: Metrics Server and Prometheus pipeline validated.
- [ ] Chapter 058: Grafana dashboards and Alertmanager routes reviewed.
- [ ] Chapter 059: OpenTelemetry trace context and Collector pipeline reviewed.
- [ ] SLI/SLO dashboard and telemetry quality checks documented.
- [ ] Alert rule evaluation and notification routing tested separately.
- [ ] Isolated staging failure exercise completed or marked not run.
- [ ] Monitoring gap and duplicate-page tabletop completed.
- [ ] Incident runbook, privacy controls and operational handover completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Part 12 milestone** — Chapters 056–060 have completed a first content review. Runtime validation and independent technical review remain pending.

## 18. Cleanup

After recording resolution, stop the disposable Prometheus, metrics generator, Alertmanager and capture script with Ctrl+C in their own terminals. Preserve sanitized results. Only run the following block if Lab 7 created the namespace. Inspect its contents first and stop if unrelated resources are present.

```powershell
kubectl --context $lab -n ch060 get pods
$uid = kubectl --context $lab get namespace ch060 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Check namespace identity" }
kubectl --context $lab delete namespace ch060 --timeout=120s
```

Delete only resources created for this chapter. Do not remove existing Prometheus, Grafana, Alertmanager or OpenTelemetry installations. Archive approved test evidence without sensitive data.

## 19. References

- [Kubernetes Observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [Kubernetes Resource Metrics Pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [Prometheus Overview](https://prometheus.io/docs/introduction/overview/)
- [Prometheus Alerting Rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Alertmanager Configuration](https://prometheus.io/docs/alerting/latest/configuration/)
- [Grafana Documentation](https://grafana.com/docs/grafana/latest/)
- [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/)
- [OpenTelemetry Traces](https://opentelemetry.io/docs/concepts/signals/traces/)
- [Alertmanager Alerts API](https://prometheus.io/docs/alerting/latest/alerts_api/)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [PromQL operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Rule unit testing](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Kubernetes field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [kubectl logs](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [Histogram thresholds and quantiles](https://prometheus.io/docs/practices/histograms/)
- [Pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)

---

[← Previous · 059](059-opentelemetry-and-distributed-tracing.md) · [Chapter index](../README.md) · [Next · Chapter 061 — Kubernetes Troubleshooting Methodology →](061-kubernetes-troubleshooting-methodology.md)
