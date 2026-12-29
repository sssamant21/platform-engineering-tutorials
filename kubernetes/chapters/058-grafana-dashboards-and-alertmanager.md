# Chapter 058 — Grafana Dashboards and Alertmanager

**Track:** Kubernetes Administration · **Part 12 — Observability and Monitoring**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers, on-call engineers  
**Prerequisites:** Chapters 056–057; read-only Kubernetes access; approved Grafana, Prometheus and Alertmanager endpoints; Windows PowerShell

## 1. Production scenario

A customer-facing API's 5xx error rate rises while two replicas become unavailable. Grafana displays a latency spike, but one dashboard panel silently excludes an unhealthy Prometheus target. Alertmanager sends duplicate pages to two teams, while a maintenance window was missing its scoped silence.

**Goal:** build trustworthy dashboards, implement SLO-oriented alert rules, configure reliable notification routing, and prove the entire detection-to-response path with a controlled test.

### Learning objectives

1. Explain the roles of Grafana, Prometheus, Prometheus alert rules and Alertmanager.
2. Build workload, node, control-plane and application dashboards.
3. Use Grafana variables, time ranges, annotations and data-source health.
4. Design alerts for customer impact, burn rates and infrastructure symptoms.
5. Configure Alertmanager routes, receivers, grouping, inhibition and silences.
6. Validate alert lifecycle and delivery without paging real responders.
7. Troubleshoot missing panels, duplicate notifications and noisy alerts.

## 2. Architecture and responsibility boundaries

Follow one request failure through two paths. Grafana queries the configured data source and renders a panel. Independently, Prometheus evaluates rules at scheduled intervals and sends firing alerts to Alertmanager. Alertmanager groups and routes notifications, applies inhibition and silences, and calls the receiver. A dashboard refresh does not trigger Prometheus evaluation.

| Checkpoint | Evidence to collect |
|---|---|
| Instrumentation and scrape | Expected target inventory, scrape outcome and fresh samples |
| Grafana | Data source UID, expanded query, UTC interval and raw response |
| Prometheus | Rule owner, evaluation health, pending or firing state and alert labels |
| Alertmanager | Received labels, selected receiver, group and suppression state |
| Receiver | Delivery timestamp, alert identities and resolved status |

Grafana-managed alerts have their own evaluation and notification configuration. Identify the evaluator and destination Alertmanager for each alert. Running equivalent rules in two engines can generate duplicate incidents.

## 3. Safety and access

Use approved read access for inventory. Build panels in an unsaved sandbox and validate files locally. Lab 6 is optional and restricted to an isolated training stack with no production integrations. Lab 7 is a tabletop. Never paste credentials, internal target addresses or customer data into a shared dashboard or ticket.

## 4. Lab 1 — Inspect observability components and access

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$monitoring = 'REPLACE_WITH_APPROVED_NAMESPACE'
```

Verify the context and namespace before continuing.

```powershell
kubectl --context $ctx -n $monitoring get pods,services
kubectl --context $ctx api-resources --api-group=monitoring.coreos.com
```

If the corresponding Prometheus Operator resources exist, inspect selected PrometheusRules and AlertmanagerConfigs in authorized namespaces. Managed installations may keep rules outside Kubernetes. Record the actual configuration owner and version.

Use your approved authenticated gateway or client. The example assumes the gateway already authenticates this session.

```powershell
$prom = 'https://REPLACE_WITH_APPROVED_PROMETHEUS'
$query = [uri]::EscapeDataString('up{job="ch058-training"}')
$result = Invoke-RestMethod -Uri "$prom/api/v1/query?query=$query" -TimeoutSec 15 -ErrorAction Stop
if ($result.status -ne 'success') { throw "Query failed" }
$result.warnings
$result.data.result
```

Compare the same query at the same evaluation time in Grafana Explore. A successful direct request verifies your client path. Grafana can use different credentials, a different tenant or a different backend. Confirm the expected target labels in Prometheus before diagnosing an empty result.

## 5. Lab 2 — Design a Kubernetes workload dashboard

Choose a single-cluster Prometheus data source and one scrape source per metric. The examples assume a dedicated namespace `ch058`, a Deployment `api` and a training scrape job. Replace these values with verified labels. In a shared backend scope every selector by cluster. Aggregation across duplicate scrape sources can double the result.

1. In a new sandbox dashboard choose the Prometheus data source. Set UTC and a fixed incident window that includes a healthy baseline.
2. Add a time-series panel with the desired and available queries. Set legends to Desired and Available. Compare the latest values with the Deployment status at the same time.
3. Add the remaining panels. For Pod series use a Pod legend and verify the ReplicaSet owner before attributing a spike to a Deployment.
4. Show missing samples as gaps. Compare the panel inspector's expanded query and response with Explore. Add deployment annotations and link the relevant runbook.

| Panel | PromQL | Unit |
|---|---|---|
| Desired | `kube_deployment_spec_replicas{job="kube-state-metrics",namespace="ch058",deployment="api"}` | Replicas |
| Available | `kube_deployment_status_replicas_available{job="kube-state-metrics",namespace="ch058",deployment="api"}` | Replicas |
| CPU by Pod | `sum by (pod) (rate(container_cpu_usage_seconds_total{job="kubelet",namespace="ch058",container!="",container!="POD"}[5m]))` | Cores |
| Working set by Pod | `sum by (pod) (container_memory_working_set_bytes{job="kubelet",namespace="ch058",container!="",container!="POD"})` | Bytes |
| Restarts | `sum by (pod,uid) (increase(kube_pod_container_status_restarts_total{job="kube-state-metrics",namespace="ch058"}[15m]))` | Estimated count |
| Scrape health | `up{job="ch058-training"}` | 1 success, 0 failure |

### Verify variables and coverage

Create a query variable named `namespace` using label values for `namespace` on `kube_deployment_spec_replicas`. Start with a single selection. Replace the literal namespace matcher with `namespace="$namespace"`. For multi-value selection use `namespace=~"${namespace:regex}"` and preserve namespace in aggregations and legends. Inspect the expanded expression for two selections. Dashboard variables are unavailable in standalone Prometheus rules.

Compare targets with an independent inventory. If two of three expected instances return one and the third disappears, observed scrapes are green while coverage is only two thirds. Use Chapter 057's instance-specific absence check. Do not fill missing data with zero.

## 6. Lab 3 — Build a customer-impact dashboard

Assume one eligible request per counter increment, a three-digit HTTP status label, and a classic duration histogram in seconds with identical buckets across instances. Count all eligible responses and classify 5xx as failures. Requests that never reach this instrumentation need a separate edge or synthetic signal.

### Request rate in requests per second

```promql
sum(rate(http_requests_total{job="ch058-training",service="example-api"}[5m]))
```

### Error ratio

```promql
sum(rate(http_requests_total{job="ch058-training",service="example-api",status=~"5[0-9][0-9]"}[5m]))
/
(sum(rate(http_requests_total{job="ch058-training",service="example-api"}[5m])) > 0)
```

Choose Grafana's percent unit for fractions from zero to one. A rate of two errors per second among 200 requests per second gives 0.01, displayed as 1%. The denominator filter drops zero traffic. If the exporter creates error series only after the first failure, a missing numerator can also produce an empty panel. Verify instrumentation and initialize known counters before interpreting absence as success.

### p95 latency in seconds

```promql
histogram_quantile(
  0.95,
  sum by (le) (rate(http_request_duration_seconds_bucket{job="ch058-training",service="example-api"}[5m]))
)
```

Apply rate before aggregation, retain the bucket boundary label and check for the cumulative +Inf bucket. The percentile is estimated from the combined distribution. Averaging instance percentiles gives a different statistic. For native histograms use the base histogram metric without the bucket suffix or boundary grouping.

### Acceptance questions

- Does the dashboard show error rate, latency and throughput together?
- Can it identify affected region/zone, workload version and namespace?
- Does it expose scrape gaps and target failures?
- Are time ranges, time zones and deployment annotations consistent?
- Are dashboard variables safe against expensive high-cardinality queries?

## 7. Lab 4 — Design actionable Prometheus alert rules

Save `ch058-rules.yaml` for **review and validation only**:

```yaml
groups:
  - name: ch058-application-availability
    interval: 30s
    rules:
      - alert: Ch058DeploymentUnavailable
        expr: |
          kube_deployment_spec_replicas{job="kube-state-metrics",namespace="ch058",deployment="api"}
          - kube_deployment_status_replicas_available{job="kube-state-metrics",namespace="ch058",deployment="api"} > 0
        for: 10m
        labels:
          severity: warning
          team: training
          cluster: lab
          service: example-api
        annotations:
          summary: "Training deployment has unavailable replicas"
          description: "Check scheduling, readiness, events and recent changes."
          runbook_url: "https://kubernetes.io/docs/tasks/debug/debug-application/"
      - alert: Ch058ScrapeTargetDown
        expr: up{job="ch058-training"} == 0
        for: 5m
        labels:
          severity: warning
          team: training
          cluster: lab
          service: example-api
        annotations:
          summary: "Training scrape target is down"
```

**Important:** this file is a **Prometheus rule-file format**, not a Kubernetes `PrometheusRule` custom resource. If using Prometheus Operator, wrap the groups under `spec.groups` of a `monitoring.coreos.com/v1` `PrometheusRule` and ensure the Prometheus rule selector selects it. Do not apply this example to production without a reviewed route and actual test namespace.

Run `promtool check rules ch058-rules.yaml`. Evaluate the expressions independently in the isolated environment. A missing operand yields no Deployment alert. A vanished target can make the down alert disappear. Keep inventory and rule evaluation health checks separate. The fixed training labels assume a dedicated single-cluster evaluator. Preserve true source identity when adapting rules.

### Alert design principles

- Page on actionable customer-impacting conditions; use warning/ticket for lower urgency.
- Apply a `for` period to avoid transient noise when appropriate.
- Include severity, service, team, cluster, runbook and useful labels.
- Do not embed credentials or personally identifiable data in alert labels.
- Use SLO error-budget burn alerts for important services.
- Check rule evaluation and scrape completeness before assuming a missing alert means health.

## 8. Lab 5 — Alertmanager routing, grouping and inhibition

Save as `ch058-alertmanager.yml` for a **disposable, isolated** Alertmanager only. The receiver is a local capture service with no forwarding integration. It must share the Alertmanager network namespace. The empty fallback discards unmatched training notifications. Never replace a shared configuration with this file.

```yaml
route:
  receiver: training-null
  group_by: [alertname, cluster, service, exercise]
  group_wait: 15s
  group_interval: 1m
  repeat_interval: 1h
  routes:
    - receiver: training-webhook
      matchers:
        - 'team="training"'
        - 'cluster="lab"'
        - 'service="example-api"'
      continue: false
receivers:
  - name: training-null
  - name: training-webhook
    webhook_configs:
      - url: 'http://127.0.0.1:18080/alerts'
        send_resolved: true
inhibit_rules:
  - source_matchers:
      - 'alertname="Ch058ParentIncident"'
      - 'team="training"'
      - 'cluster="lab"'
      - 'service="example-api"'
      - 'exercise=~".+"'
    target_matchers:
      - 'alertname="Ch058SyntheticAlert"'
      - 'severity="warning"'
      - 'team="training"'
      - 'cluster="lab"'
      - 'service="example-api"'
      - 'exercise=~".+"'
    equal: [cluster, service, exercise]
```

Run `amtool check-config ch058-alertmanager.yml` locally. Confirm the effective configuration before sending anything.

- **Routing.** The root matches everything. The first matching child stops sibling evaluation unless it enables `continue`. A second route can create an intentional or accidental second delivery.
- **Grouping.** Different instance labels can share a notification when the grouping labels match. Different alert names remain separate in this configuration. The initial wait is 15 seconds. Changes to a notified group are checked at one-minute intervals. Unchanged firing groups can repeat after one hour.
- **Inhibition.** One rule contains both matcher sets and the equality list. Missing and empty labels can compare equal. Requiring a nonempty exercise ID prevents unrelated alerts without IDs from suppressing each other. The parent suppresses only a matching synthetic warning. It cannot suppress the deployment or scrape alerts in Lab 4.
- **Silence.** Use narrowly scoped matchers, an owner, a reason and an expiration for planned maintenance. Silences and inhibition suppress notifications while rule evaluation continues.

## 9. Lab 6 — Test alert lifecycle without production paging

### Prerequisites and stop conditions

Use only a disposable local stack. Verify that the API on loopback port 19093 belongs to this isolated instance, the loaded configuration matches Lab 5, there are no production peers and the only delivery integration is the local capture service. If any check fails, stop at offline validation. Never use a production port-forward. Run these examples only with synthetic data.

### Capture the webhook

Save as `capture.py` and run `python capture.py` in the same network namespace as Alertmanager. This short-lived Python 3 listener prints a limited summary. Stop it with Ctrl+C after the lab.

```python
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer


class Capture(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != "/alerts":
            self.send_error(404)
            return
        try:
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                raise ValueError
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 65536:
                raise ValueError
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError
            data = json.loads(raw)
            if (data["version"] != "4" or data["receiver"] != "training-webhook" or
                    type(data["truncatedAlerts"]) is not int or data["truncatedAlerts"] != 0
                    or not isinstance(data["alerts"], list) or not data["alerts"]):
                raise ValueError
            rows = []
            for alert in data["alerts"]:
                labels = alert["labels"]
                if (alert["status"] not in ("firing", "resolved") or not labels.get("alertname")
                        or labels.get("team") != "training" or labels.get("cluster") != "lab"
                        or labels.get("service") != "example-api"):
                    raise ValueError
                rows.append([alert["status"], labels["alertname"],
                             labels.get("exercise"), labels.get("instance")])
            expected = "firing" if any(row[0] == "firing" for row in rows) else "resolved"
            if data["status"] != expected:
                raise ValueError
        except (KeyError, ValueError, TypeError, AttributeError, TimeoutError):
            self.send_error(400)
            return
        print(datetime.now(timezone.utc).isoformat(), json.dumps(rows), flush=True)
        self.send_response(200)
        self.end_headers()


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 18080), Capture) as server:
        server.serve_forever()
```

### Start the isolated receiver stack

This training receiver expects an untruncated Alertmanager v4 webhook payload with a single Content-Length and the three training route labels on every alert. A rejected delivery is a test failure. Keep the capture service running. In a second terminal use a fresh directory containing only the reviewed configuration. Reserve ports 18080 and 19093 on loopback. Run the API examples in a third terminal after verifying the listeners and active configuration.

```powershell
amtool check-config ch058-alertmanager.yml
if ($LASTEXITCODE -ne 0) { throw "Invalid training configuration" }
alertmanager --config.file=ch058-alertmanager.yml --web.listen-address=127.0.0.1:19093 --cluster.listen-address= --storage.path=./ch058-am-data
```

The empty cluster address disables peer communication. Stop both processes with Ctrl+C when finished.

### Submit a bounded test batch

The v2 API expects a JSON array even for a single alert. Passing the array through `-InputObject` preserves that shape in Windows PowerShell. Each new run uses a unique exercise label. The instance label identifies distinct alerts inside a group.

```powershell
$am = 'http://127.0.0.1:19093'
$exercise = [guid]::NewGuid().ToString('N')
$start = [DateTime]::UtcNow
function New-Ch058Alert {
    param([string]$Name, [string]$Instance, [string]$Severity)
    @{
        labels = @{
            alertname = $Name
            team = 'training'
            cluster = 'lab'
            service = 'example-api'
            severity = $Severity
            exercise = $exercise
            instance = $Instance
        }
        annotations = @{ summary = 'Isolated notification test' }
        startsAt = $start.ToString('o')
        endsAt = $start.AddMinutes(5).ToString('o')
    }
}
function Send-Ch058Batch {
    param([hashtable[]]$Batch)
    if (!$Batch -or $am -ne 'http://127.0.0.1:19093') { throw "Check training destination" }
    $body = ConvertTo-Json -InputObject $Batch -Depth 6 -Compress
    if (!$body.StartsWith('[')) { throw "Expected JSON array" }
    Invoke-RestMethod -Method Post -Uri "$am/api/v2/alerts" -ContentType 'application/json' -Body $body -TimeoutSec 10 -MaximumRedirection 0 -ErrorAction Stop
}
$batch = @(
    New-Ch058Alert 'Ch058SyntheticAlert' 'a' 'warning'
    New-Ch058Alert 'Ch058SyntheticAlert' 'b' 'warning'
)
Send-Ch058Batch -Batch $batch
```

Look for both instances in a single firing group after the initial wait. Confirm receipt before resolving. A successful API response alone does not prove delivery. To resolve the group, keep the labels identical and update the end time.

```powershell
$end = [DateTime]::UtcNow.ToString('o')
foreach ($item in $batch) { $item.endsAt = $end }
Send-Ch058Batch -Batch $batch
```

Allow a group interval and delivery time. Confirm both alerts resolve at the receiver. These one-off posts are for a short, uninterrupted demonstration. Real clients refresh firing alerts and resend resolutions to tolerate restarts and transport failures.

### Test inhibition separately

Start a fresh exercise after the first batch has resolved. Send the following three alerts together. After observing the result, repeat the resolution block for this batch.

```powershell
$exercise = [guid]::NewGuid().ToString('N')
$start = [DateTime]::UtcNow
$batch = @(
    New-Ch058Alert 'Ch058ParentIncident' 'parent' 'critical'
    New-Ch058Alert 'Ch058SyntheticAlert' 'child' 'warning'
    New-Ch058Alert 'Ch058SyntheticAlert' 'control' 'critical'
)
Send-Ch058Batch -Batch $batch
```

Expect the parent and critical control to reach the receiver. Verify the warning child's inhibition in Alertmanager before classifying an absent notification as intentional. Check the status of each alert in each webhook. Group status stays firing while any included alert fires. The receiver rejects an inconsistent group status and requires an untruncated batch. A later group update can include a resolved child even when its firing notification was inhibited. Record the suppression state while the parent is active. A child in a different exercise must remain eligible. For a separate silence exercise, match the exact exercise ID, alert name and instance, set a short expiry and confirm the control instance remains visible. Remove the test silence afterward.

### Verify the evaluator separately

Direct posts skip Prometheus. To verify the full path, use a disposable Prometheus configured to send only to this training Alertmanager. In an isolated fixture, use one dedicated `ch058-training` scrape target and the Lab 4 rule file. Verify `up=1` first. Stop only the disposable fixture exporter while keeping it in discovery. Inspect `up=0`, pending state, firing after five continuous minutes and receipt by the local listener. Restart the fixture, verify a successful scrape and confirm resolution. Restore the training configuration and shut down disposable services. Record each timestamp. If the fixture is unavailable, mark this path untested.

## 10. Lab 7 — Dashboard gap and duplicate paging tabletop

**Scenario:** API p95 latency rises at 10:00 UTC. One Prometheus target disappears from discovery at 10:01. A dashboard incorrectly shows lower total CPU. At 10:02, the same customer incident triggers both `ApiHighErrorRate` and `DeploymentUnavailable`, paging two teams separately.

### Investigation sequence

1. Verify Prometheus target discovery, `up` and absent-series coverage.
2. Inspect Grafana query labels, data-source health and No Data handling.
3. Correlate request success, latency, throughput, restarts and deployment revisions.
4. Determine alert ownership and whether grouping labels align with service identity.
5. Decide whether a parent incident alert should inhibit symptom alerts.
6. Review route matchers, `continue`, grouping and receiver configuration.
7. Verify any active silences are scoped and time-bounded.
8. Test revised rules and routes in non-production.
9. Confirm dashboards show missing telemetry as unknown, not healthy.

**Expected:** one clear primary incident page with supporting diagnostic alerts, while unrelated critical failures remain visible.

## 11. SLO burn-rate alerting

For a request-based 99.9% availability objective, the allowed error fraction is 0.001. Divide the observed bad-request fraction by 0.001. A 1% error fraction burns budget at 10 times the sustainable rate.

### Five-minute burn rate

```promql
(
  sum(rate(http_requests_total{job="ch058-training",service="example-api",status=~"5[0-9][0-9]"}[5m]))
  /
  (sum(rate(http_requests_total{job="ch058-training",service="example-api"}[5m])) > 0)
) / 0.001
```

### Worked two-window decision

For a 30-day objective, 2% of the budget over one hour corresponds to a burn rate of 0.02 × 720 = 14.4 under steady traffic. This is a 1.44% error fraction. Actual budget consumption for a request-based objective depends on the share of requests served in that hour.

Save the five-minute expression as a recording rule named `ch058:api_burn:ratio5m` and a second expression with **both** ranges changed to `[1h]` as `ch058:api_burn:ratio1h`. The following illustration assumes one service in a single-cluster evaluator and matching labels on both records.

```promql
(ch058:api_burn:ratio1h > 14.4)
and
(ch058:api_burn:ratio5m > 14.4)
```

For a one-hour burn of 16 and a five-minute burn of 20, investigate immediately. If the short window has recovered to 2, this condition clears. A missing window also removes the result. Verify scrape coverage and traffic before declaring recovery. Calibrate thresholds, minimum traffic and any slower warning windows against the service's paging policy.

## 12. Production dashboard and alert standards

### Dashboard minimum

- Customer SLIs: request rate, errors, latency and saturation.
- Workload state: desired/available replicas, restarts and Pending Pods.
- Resource pressure: CPU, throttling, memory, storage and network.
- Infrastructure dependencies: nodes, ingress, DNS, database and external services.
- Data quality: target health, scrape freshness and No Data behavior.
- Change context: deployment annotations and incident markers.
- Navigation: ownership, runbook and escalation links.

### Alert minimum

- Clear condition, severity, owner and customer-impact interpretation.
- Correct cluster/namespace/service labels.
- Evaluation duration and appropriate thresholds.
- Route/receiver ownership and fallback.
- Grouping/inhibition review.
- Test evidence and safe silence process.
- Runbook link and documented expected responder action.

## 13. Troubleshooting matrix

| Symptom | Likely cause | Verification |
|---|---|---|
| Grafana panel empty | Wrong data source/labels or no scrape | Explore query, target health |
| Grafana displays zero for missing data | Query transform/fill behavior | Compare raw PromQL |
| Alert never fires | Expression, `for`, scrape gap | Rule evaluation and series |
| Duplicate pages | Multiple rules/routes/grouping | Alertmanager status and routing tree |
| Alert sent to wrong team | Matcher/label mismatch | Route test and alert labels |
| Alerts suppressed unexpectedly | Silence/inhibition | Active silences and source alerts |
| Alert resolves too quickly | Flapping condition | Evaluation interval and `for` |
| Notification delayed | Group wait or receiver outage | Alertmanager logs and metrics |
| Alertmanager cluster unhealthy | Peer/network/config issue | Cluster status and peer logs |
| Prometheus rule invalid | YAML/PromQL syntax | `promtool check rules` |

## 14. Production incident runbook

### Detect

1. Verify customer impact through SLI panels and independent probes.
2. Confirm Prometheus scrape and rule evaluation health.
3. Inspect active alerts, grouping and receiver delivery status.

### Correlate

1. Match service/cluster labels across dashboards and alerts.
2. Compare error rate, latency, replicas, throttling and restarts.
3. Review deployment changes, logs and Kubernetes Events.
4. Identify missing telemetry and avoid false conclusions.

### Mitigate

1. Address the application or infrastructure issue using approved runbooks.
2. Adjust notification routing only through authorized incident procedures.
3. Use narrowly scoped, expiring silences for justified maintenance.
4. Verify recovery in SLIs, dashboards and resolved alerts.

### Close

Record alert detection delay, notification latency, false positives, duplicate pages, monitoring blind spots and follow-up owners.

## 15. Acceptance checklist

- [ ] Grafana, Prometheus and Alertmanager responsibilities documented.
- [ ] Data-source and scrape health verified.
- [ ] Workload dashboard with resource and readiness panels designed.
- [ ] Customer SLI dashboard with errors, latency and throughput designed.
- [ ] Prometheus alert rules reviewed and syntax-validated.
- [ ] Alertmanager route, grouping, inhibition and silence behavior understood.
- [ ] Synthetic alert delivered only to non-production receiver.
- [ ] Rule evaluation distinguished from direct Alertmanager API injection.
- [ ] No Data and missing-series behavior explicitly handled.
- [ ] Duplicate paging tabletop completed.
- [ ] SLO burn-rate strategy and runbook ownership recorded.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — full runtime validation and independent technical review pending.

## 16. References

- [Grafana Documentation](https://grafana.com/docs/grafana/latest/)
- [Grafana Dashboard Variables](https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/)
- [Prometheus Alerting Rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Prometheus Recording Rules](https://prometheus.io/docs/prometheus/latest/configuration/recording_rules/)
- [Alertmanager Configuration](https://prometheus.io/docs/alerting/latest/configuration/)
- [Alertmanager management API](https://prometheus.io/docs/alerting/latest/management_api/)
- [Prometheus Best Practices for Alerting](https://prometheus.io/docs/practices/alerting/)
- [Alertmanager Alerts API](https://prometheus.io/docs/alerting/latest/alerts_api/)
- [Alertmanager v2 schema](https://github.com/prometheus/alertmanager/blob/main/api/v2/openapi.yaml)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Google SRE Workbook on SLO alerts](https://sre.google/workbook/alerting-on-slos/)
- [Grafana Prometheus variables](https://grafana.com/docs/grafana/latest/datasources/prometheus/template-variables/)
- [Windows PowerShell JSON serialization](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertto-json?view=powershell-5.1)
- [Alertmanager concepts](https://prometheus.io/docs/alerting/latest/alertmanager/)

---

[← Previous · 057](057-metrics-server-and-prometheus.md) · [Chapter index](../README.md) · [Next · Chapter 059 — OpenTelemetry and Distributed Tracing →](059-opentelemetry-and-distributed-tracing.md)
