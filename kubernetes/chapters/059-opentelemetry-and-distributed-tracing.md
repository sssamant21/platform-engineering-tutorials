# Chapter 059 — OpenTelemetry and Distributed Tracing

**Track:** Kubernetes Administration · **Part 12 — Observability and Monitoring**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers and application developers  
**Prerequisites:** Chapters 056–058; kubectl, Windows PowerShell; an approved staging cluster; familiarity with HTTP and Prometheus

## 1. Production scenario

A patient-facing API request passes through an ingress controller, an application gateway, two microservices and PostgreSQL. The user experiences 12-second response times, but Pod readiness, node CPU and memory appear normal. Logs are spread across services, and no single log entry explains the end-to-end delay.

**Goal:** instrument the request path with OpenTelemetry, propagate trace context across services, collect spans safely, correlate traces with logs and metrics, and determine whether latency comes from application code, networking or a downstream dependency.

### Learning objectives

1. Explain traces, spans, trace IDs, span IDs and parent-child relationships.
2. Distinguish OpenTelemetry API, SDK, instrumentation, Collector and backend.
3. Propagate W3C Trace Context across HTTP/gRPC and asynchronous boundaries.
4. Configure OTLP ingestion and a Collector pipeline.
5. Choose head-based and tail-based sampling with cost and fidelity tradeoffs.
6. Correlate traces, logs and metrics without leaking sensitive data.
7. Investigate slow requests, missing spans, context loss and exporter failures.

## 2. Distributed tracing architecture

Follow two separate paths through the system.

| Path | What travels | How to verify it |
|---|---|---|
| Request | The gateway calls a service and injects trace context into request metadata. The service extracts it and starts a server span. | Compare the trace ID and the caller span ID with the server's parent ID. |
| Telemetry | Each process exports completed spans through its SDK. A Collector can receive, process and forward them to a backend. | Match the exported span identities with application evidence and check for delivery failures. |

A trace groups related operations under one trace ID. Each span has its own span ID, timing, attributes and status. A span has at most one parent but can link to several other spans. A root has no parent. A missing parent in a backend can indicate a dropped span even when propagation worked. A Collector cannot reconstruct a missing parent relationship from timing alone.

### Signal model

| Signal | Primary purpose | Typical question |
|---|---|---|
| Metrics | Aggregate rates, errors, duration and saturation | How widespread is the slowdown? |
| Logs | Discrete process/application records | What error was recorded? |
| Traces | Per-request operation path | Where was time spent? |
| Profiles | CPU/heap or execution hotspots | Why is this code expensive? |

**Important:** tracing complements metrics and logs; it does not replace service-level SLIs or database diagnostics.

## 3. OpenTelemetry components

| Component | Responsibility | Operational risk |
|---|---|---|
| API | Instrumentation interfaces | Inconsistent semantic attributes |
| SDK | Span creation, processing and export | CPU/memory overhead |
| Auto-instrumentation | Framework/library instrumentation | Missing custom business operations |
| OTLP | Telemetry transport over gRPC or HTTP | TLS, auth, backpressure |
| Collector receiver | Accept spans | Endpoint exposure and overload |
| Collector processor | Batch, filter, redact, sample | Data loss from incorrect rules |
| Collector exporter | Forward to trace backend | Retry queues and connectivity |
| Trace backend | Store/search/display traces | Cost, retention and query latency |

OTLP/gRPC conventionally uses port 4317 and OTLP/HTTP uses port 4318. These are common defaults, not universal endpoints; verify the installed Collector configuration.

## 4. Safety and environment prerequisites

Labs 1–2 are design exercises. Lab 4 runs locally without Kubernetes by default. Lab 3 and the optional export step require a disposable Linux staging environment and permission to create and remove a dedicated namespace. Labs 5–7 cover evidence, capacity and incident analysis.

Use synthetic data only. Exclude patient identifiers, credentials, cookies, request bodies, SQL parameters and raw URLs from telemetry. Prefer an allowlist at instrumentation time. Review resource attributes, exception messages and baggage as well as span attributes. A detailed debug exporter writes to container logs that may be collected centrally. Check log access and retention before proceeding.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
```

Verify that the context belongs to the sandbox before the following checks. If any required permission is missing, use the local exercise only.

```powershell
kubectl --context $ctx auth can-i create namespaces
kubectl --context $ctx auth can-i delete namespaces
kubectl --context $ctx auth can-i create deployments.apps -n ch059
kubectl --context $ctx auth can-i create configmaps -n ch059
kubectl --context $ctx auth can-i get deployments.apps -n ch059
kubectl --context $ctx auth can-i list pods -n ch059
kubectl --context $ctx auth can-i get pods -n ch059
# Verify the streaming verbs used by the approved client and server.
kubectl --context $ctx auth can-i get pods --subresource=portforward -n ch059
kubectl --context $ctx auth can-i create pods --subresource=portforward -n ch059
kubectl --context $ctx auth can-i get pods --subresource=log -n ch059
```

The staging walkthrough also requires read access to the demo Deployment and its Pods. Keep the original session for cleanup.

## 5. Lab 1 — Map a request path and trace model

**Scenario:** `POST /api/orders` calls an inventory service and then a PostgreSQL query.

Use the API server span as time zero. Suppose inventory lookup and validation can run concurrently and the database operation waits for both.

| Operation | Start (ms) | End (ms) | Duration (ms) |
|---|---:|---:|---:|
| API request | 0 | 800 | 800 |
| Inventory HTTP client | 20 | 130 | 110 |
| Local validation | 40 | 80 | 40 |
| PostgreSQL client | 150 | 720 | 570 |
| Serialize response | 740 | 760 | 20 |

The four child durations sum to 740 ms. Validation overlaps inventory completely, so their combined coverage with the remaining children is 700 ms. The parent has 100 ms outside the union of its child intervals. That time could include scheduling, serialization overhead or uninstrumented work. It is not a CPU measurement. Reducing validation by 20 ms would leave the inventory dependency on the critical path.

### Required exercise

1. Identify service boundaries and potential context propagation points.
2. Name root and child spans using low-cardinality operation names.
3. Identify where database calls, queue operations and external APIs occur.
4. Define attributes such as `service.name`, deployment environment, HTTP route and DB system.
5. List attributes that must be excluded or redacted.
6. Decide which traces should be retained during errors and slow requests.

**Expected:** a trace map and data-classification checklist.

## 6. Lab 2 — Understand W3C trace context

W3C Trace Context uses the `traceparent` HTTP header:

```text
traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
```

Version 00 uses a 32-hex-digit trace ID, a 16-hex-digit parent ID and two hex digits for flags. Neither ID may be all zeros. Here the low bit of 01 indicates sampled. This flag cannot guarantee storage or delivery. The parent ID identifies the sending span. The receiving server creates a new span ID under that parent. A subsequent client call injects its own active span ID.

Use the configured propagator for optional `tracestate` and gRPC metadata. Baggage is a separate mechanism for application context and should be restricted at trust boundaries. Reject invalid trace context and start an independent trace when appropriate.

### Common context propagation failures

- HTTP clients omit trace headers.
- Proxies strip or rewrite trace headers.
- Async job publishers fail to inject context into message headers.
- Background workers do not extract context.
- Services use incompatible propagator configuration.
- Custom code creates new root spans instead of child spans.

**Important:** trace context headers are not an authentication mechanism. Do not trust them for authorization, tenant isolation or security decisions.

## 7. Lab 3 — Configure an isolated OpenTelemetry Collector

**Optional staging path.** This Collector accepts only OTLP/HTTP on Pod loopback. Use kubectl port-forward to reach it. No Service or public listener is required. The debug exporter is for inspecting synthetic spans. There is no persistent trace backend. The pinned contrib image is a training example. Verify the approved digest and component compatibility before execution.

```powershell
$created = kubectl --context $ctx create namespace ch059 -o json
if ($LASTEXITCODE -ne 0) { throw "Use a fresh namespace" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace identity" }
```

Save these two resources as `ch059-collector.yaml`.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: otel-collector-config
  namespace: ch059
data:
  config.yaml: |
    receivers:
      otlp:
        protocols:
          http:
            endpoint: 127.0.0.1:4318
    processors:
      memory_limiter:
        check_interval: 1s
        limit_mib: 128
        spike_limit_mib: 32
      batch:
        timeout: 5s
        send_batch_size: 128
    exporters:
      debug:
        verbosity: detailed
    service:
      pipelines:
        traces:
          receivers: [otlp]
          processors: [memory_limiter, batch]
          exporters: [debug]
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: otel-collector
  namespace: ch059
spec:
  replicas: 1
  selector:
    matchLabels:
      app: otel-collector
  template:
    metadata:
      labels:
        app: otel-collector
    spec:
      automountServiceAccountToken: false
      containers:
        - name: collector
          image: otel/opentelemetry-collector-contrib:0.167.0
          args: ["--config=/etc/otelcol/config.yaml"]
          ports:
            - containerPort: 4318
          resources:
            requests:
              cpu: 50m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
          volumeMounts:
            - name: config
              mountPath: /etc/otelcol
              readOnly: true
      volumes:
        - name: config
          configMap:
            name: otel-collector-config
```

```powershell
kubectl --context $ctx create -f .\ch059-collector.yaml
if ($LASTEXITCODE -ne 0) { throw "Inspect partial setup" }
kubectl --context $ctx -n ch059 rollout status deployment/otel-collector --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Inspect Collector startup logs" }
$raw = kubectl --context $ctx -n ch059 get pods -l app=otel-collector -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect Collector' }
$pods = @(($raw | ConvertFrom-Json).items)
if ($pods.Count -ne 1 -or $pods[0].metadata.deletionTimestamp) { throw 'Expected one stable Collector Pod' }
$collector = $pods[0].metadata.name
$collectorUid = $pods[0].metadata.uid
$runtime = $pods[0].status.containerStatuses | Where-Object name -eq collector
if (!$collectorUid -or !$runtime.ready -or !$runtime.containerID) { throw 'Collector not ready' }
kubectl --context $ctx -n ch059 logs $collector -c collector --tail=40
if ($LASTEXITCODE -ne 0) { throw 'Cannot read startup logs' }
kubectl --context $ctx -n ch059 port-forward --address 127.0.0.1 "pod/$collector" 14318:4318
```

Keep this terminal open. Verify the forward started successfully. A successful rollout does not verify ingestion. The memory limiter runs first and can refuse data under pressure. The batch processor delays small exports for up to its configured timeout. Inspect the receiver and exporter evidence after Lab 4.

## 8. Lab 4 — Verify HTTP propagation with Python

Use a separate local PowerShell session with Python 3.12 and a clean environment without inherited OTLP credentials, custom headers or proxies for loopback. The example uses two SDK providers in one process, separate threads and a real HTTP request. It uses manual instrumentation to expose the propagation steps. In a framework with automatic instrumentation, check for existing spans before adding manual client or server spans.

```powershell
python -m venv .venv-ch059
if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed" }
$py = '.\.venv-ch059\Scripts\python.exe'
& $py -m pip install opentelemetry-sdk==1.46.2 opentelemetry-exporter-otlp-proto-http==1.46.2
if ($LASTEXITCODE -ne 0) { throw "Check Python environment" }
```

Save as `trace_demo.py`. The default run needs no Collector. With `--export` both providers send OTLP/HTTP protobuf to the local forward. Simple span processing is synchronous and suitable for this small demonstration. Use batching and explicit shutdown handling when designing a real service.

```python
import argparse
import json
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from opentelemetry.trace import SpanKind
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter


def provider(name, export):
    sdk = TracerProvider(resource=Resource({"service.name": name}), sampler=ALWAYS_ON)
    if export:
        sender = OTLPSpanExporter(endpoint="http://127.0.0.1:14318/v1/traces", timeout=3)
        sdk.add_span_processor(SimpleSpanProcessor(sender))
    return sdk


def identity(span):
    ctx = span.get_span_context()
    if not ctx.is_valid or (span.parent is not None and not span.parent.is_valid):
        raise RuntimeError("Invalid trace or span identifier")
    return {
        "parent_remote": span.parent.is_remote if span.parent else None,
        "trace_id": f"{ctx.trace_id:032x}",
        "span_id": f"{ctx.span_id:016x}",
        "parent_id": f"{span.parent.span_id:016x}" if span.parent else None,
    }


def run(drop, export):
    caller = provider("ch059-client", export)
    api = provider("ch059-api", export)
    propagator = TraceContextTextMapPropagator()
    spans = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            incoming = propagator.extract(self.headers)
            tracer = api.get_tracer("ch059")
            with tracer.start_as_current_span("GET /work", context=incoming,
                                              kind=SpanKind.SERVER) as server:
                spans["server"] = identity(server)
                with tracer.start_as_current_span("validate") as child:
                    spans["child"] = identity(child)
                    print(json.dumps(dict(spans["child"], service="ch059-api",
                                          timestamp=datetime.now(timezone.utc).isoformat(),
                                          message="synthetic validation")))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

    try:
        with HTTPServer(("127.0.0.1", 0), Handler) as http:
            http.timeout = 10
            thread = Thread(target=http.handle_request, daemon=True)
            thread.start()
            tracer = caller.get_tracer("ch059")
            with tracer.start_as_current_span("GET", kind=SpanKind.CLIENT) as client:
                spans["client"] = identity(client)
                headers = {}
                if not drop:
                    propagator.inject(headers)
                conn = HTTPConnection("127.0.0.1", http.server_port, timeout=15)
                try:
                    conn.request("GET", "/work", headers=headers)
                    response = conn.getresponse()
                    if response.status != 200 or response.read() != b"ok":
                        raise RuntimeError("Unexpected HTTP response")
                finally:
                    conn.close()
            thread.join(timeout=15)
            if thread.is_alive():
                raise RuntimeError("Server did not finish")
    finally:
        caller.shutdown()
        api.shutdown()

    c, s, h = (spans[k] for k in ("client", "server", "child"))
    print(json.dumps(spans, indent=2))
    if c["parent_id"] is not None or h["parent_remote"] is not False:
        raise RuntimeError("Expected a root client and a local child")
    if len({span["span_id"] for span in (c, s, h)}) != 3:
        raise RuntimeError("Expected distinct span IDs in this exercise")
    if h["trace_id"] != s["trace_id"] or h["parent_id"] != s["span_id"]:
        raise RuntimeError("Local child context failed")
    if drop:
        if s["parent_id"] is not None or c["trace_id"] == s["trace_id"]:
            raise RuntimeError("Expected a separate server trace")
    elif s["parent_remote"] is not True or c["trace_id"] != s["trace_id"] or s["parent_id"] != c["span_id"]:
        raise RuntimeError("HTTP context failed")
    print("PASS local relationships only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--drop-header", action="store_true")
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    run(args.drop_header, args.export)
```

```powershell
& $py .\trace_demo.py
if ($LASTEXITCODE -ne 0) { throw "Propagation check failed" }
& $py .\trace_demo.py --drop-header
if ($LASTEXITCODE -ne 0) { throw "Dropped-header check failed" }
```

| Run | Expected trace count | Parent relationships |
|---|---:|---|
| Default | 1 | Client → server → validate |
| Dropped header | 2 | Client is a root. Server starts a different trace and remains the parent of validate. |

**Optional export.** While the Lab 3 forward is running, execute `& $py .\trace_demo.py --export`. Wait at least five seconds. Stop the forward with Ctrl+C in the original terminal and read the Collector output there.

```powershell
kubectl --context $ctx -n ch059 logs $collector -c collector --since=5m --tail=200
if ($LASTEXITCODE -ne 0) { throw 'Collector log request failed' }
$raw = kubectl --context $ctx -n ch059 get pod $collector -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot recheck Collector identity' }
$observed = $raw | ConvertFrom-Json
$latest = $observed.status.containerStatuses | Where-Object name -eq collector
if (!$collectorUid -or $observed.metadata.uid -cne $collectorUid -or $observed.metadata.deletionTimestamp -or
    !$latest.ready -or $latest.containerID -cne $runtime.containerID -or $latest.restartCount -ne $runtime.restartCount) {
    throw 'Collector runtime changed. Repeat the test.'
}
```

Find the exact printed trace ID, three distinct span IDs, both service names and the two parent relationships. Exports can arrive out of order. SDK export failures may only appear in diagnostics, so the local PASS message cannot establish delivery.

## 9. Lab 5 — Trace-to-log correlation

Application logs should include trace and span identifiers when a valid active span exists, allowing engineers to pivot between trace waterfall and structured logs.

Use the first JSON line from Lab 4. Match its `trace_id` and `span_id` to the validate span, then follow its parent to the server. Repeat with the dropped header. Searching the client trace alone now misses the server log even though the HTTP response succeeded.

Use low-cardinality dimensions such as service, route and time window to locate the affected population in metrics. Where supported, an exemplar can link a metric observation to a trace. Keep trace IDs out of ordinary metric labels. A sampled-out trace may still leave a correlated log with no stored trace.

### Acceptance questions

1. Does the log collector preserve trace/span IDs?
2. Can the tracing backend link to logs by trace ID?
3. Are trace IDs propagated across synchronous and asynchronous calls?
4. Are log timestamps UTC and synchronized?
5. Are high-cardinality identifiers kept out of metric labels?
6. Are sensitive request and database attributes redacted?

**Expected:** documented correlation fields and a data-handling policy. Trace IDs are correlation identifiers, not proof of user identity.

## 10. Lab 6 — Sampling and collector resilience

### Sampling strategies

| Strategy | Advantage | Risk |
|---|---|---|
| Always on | Maximum trace completeness | High overhead and storage cost |
| Head-based probability | Low cost, simple | Rare failures may be missed |
| Parent-based | Consistent distributed decision | Depends on upstream flags |
| Tail-based | Retain slow/error traces selectively | Buffering, memory, latency, topology complexity |

Tail sampling needs spans for the same trace at one decision point. Route by trace ID before a pool of tail samplers. A generic round-robin load balancer can split a trace. A head sampler can discard evidence before a later tail policy sees it. A tail rule for errors therefore cannot promise retention of all errors. Account for late spans, decision wait and what happens when a sampler restarts.

### Worked sizing exercise

Assume 200 new traces per second, eight spans per trace and 1 KiB of encoded payload per span. The Collector receives 1,600 spans per second. A 10-second decision window represents roughly 2,000 traces and 15.625 MiB of encoded payload at steady state. A 12-second request may finish after that decision. Test a longer window and measure late-span behavior before choosing a policy.

At the same unsampled rate, a 60-second backend outage produces 96,000 spans or 93.75 MiB of encoded payload. This is a separate exporter backlog estimate. Queue units can be requests, items or bytes depending on configuration. Measure actual batch sizes, memory overhead, retry limits and sustained drain throughput. The demo debug pipeline provides no durable outage buffer.

### Collector production safeguards

- Configure memory limiter and batching.
- Size queues and retry policy for exporter outages.
- Monitor refused/dropped spans, queue length and exporter failures.
- Restrict receivers with NetworkPolicy/TLS/auth where appropriate.
- Set sampling and attribute redaction before expensive export.
- Avoid exposing debug exporters in production.

**Expected:** a capacity and failure-mode worksheet for traffic bursts, backend outages and Collector restarts.

## 11. Lab 7 — Slow request investigation tabletop

**Scenario:** p95 API latency increases from 200 ms to 8 seconds. CPU and memory are normal. Trace waterfalls show 6.8 seconds in a PostgreSQL client span, while application logs show connection pool wait warnings.

### Investigation workflow

1. Confirm error rate, throughput and latency from metrics.
2. Locate representative slow and successful traces for the same route.
3. Compare critical-path span durations, not only total summed durations.
4. Distinguish pool wait time from actual database query execution.
5. Correlate DB connection count, lock waits, query latency and application pool metrics.
6. Check whether tracing instrumentation includes connection acquisition.
7. Validate hypothesis with PostgreSQL logs/statistics and application metrics.
8. Apply approved remediation and verify p95, error rate and DB health.

**Worked decision.** For one 8-second trace, suppose the 6.8-second client span includes 5.9 seconds waiting for a pool connection and 0.7 seconds executing a query. That leaves 0.2 seconds within the client span to investigate. Check pool occupancy, checkout duration and long-held connections before increasing the pool. If the client span begins only after checkout, that subtraction is invalid. Instrument acquisition separately. Do not subtract a span from the population p95 unless comparing durations from the same request.

## 12. Trace instrumentation patterns

### HTTP/gRPC

Inject into HTTP headers or gRPC metadata at the client and extract before creating the receiving server span. Verify proxy forwarding. Use bounded HTTP route templates. Do not use raw URLs containing user identifiers as span names.

### Asynchronous messaging

Inject context into message metadata before publishing. Extract it for each delivery. For a batch from multiple producers, associate processing with the contributing contexts using span links. End each consumer scope before processing unrelated work to avoid context leaks. Avoid leaking headers containing credentials.

### Databases

Capture operation type and safe DB system metadata. Avoid raw SQL parameters, credentials and personally identifiable data. For high-throughput systems, tune sampling and instrument pool acquisition separately from query execution.

### Kubernetes metadata

Attach low-cardinality resource attributes such as service name, namespace and cluster where useful. Pod UID and container IDs can be helpful in traces but can increase storage/cardinality; apply retention and privacy controls.

## 13. Production troubleshooting matrix

| Symptom | Likely cause | Safe check |
|---|---|---|
| No traces | SDK/exporter disabled or unreachable | App config, Collector logs |
| Partial traces | Context propagation broken | Traceparent across boundaries |
| Missing child spans | Library not instrumented | SDK and instrumentation versions |
| Collector OOM | Buffering, high volume, tail sampling | Memory and queue metrics |
| Export failures | TLS/auth/network/backend | Collector exporter errors |
| Traces sampled unexpectedly | Head/tail policies | Sampling configuration |
| Trace/log mismatch | IDs not injected or log pipeline drops | Structured log fields |
| Excessive trace cost | Sampling/cardinality too high | Span rate, attributes, retention |
| Backend slow | Indexing/query saturation | Backend storage and query metrics |
| Sensitive attributes | Unsafe instrumentation | Redaction/filtering audit |

## 14. Production tracing runbook

### Detect

1. Confirm customer impact through SLIs and request traces.
2. Verify tracing pipeline health and sampling coverage.
3. Check whether missing traces reflect no traffic or telemetry loss.

### Investigate

1. Compare slow and healthy traces on the same route.
2. Identify the critical path and slow spans.
3. Correlate service metrics, logs, DB stats and deployment changes.
4. Form competing hypotheses; distinguish pool wait, network and execution time.

### Mitigate

1. Fix proven application/dependency issues through approved changes.
2. Preserve telemetry access while protecting sensitive data.
3. Verify request latency, error rate and backend health after remediation.

### Close

Record trace IDs as incident evidence only in approved internal systems, capture telemetry gaps, adjust instrumentation/sampling and assign follow-ups.

## 15. Acceptance checklist

- [ ] Trace, span, trace ID and context propagation understood.
- [ ] OpenTelemetry API, SDK, Collector and backend roles distinguished.
- [ ] W3C Trace Context and async propagation reviewed.
- [ ] Isolated Collector configured and logs inspected.
- [ ] Example service instrumentation reviewed or executed in staging.
- [ ] Trace-to-log correlation and UTC timestamps validated.
- [ ] Sampling and Collector backpressure risks assessed.
- [ ] Sensitive attribute handling and access controls documented.
- [ ] Slow-request incident tabletop completed.
- [ ] Production runbook and SLI acceptance documented.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 16. Cleanup

Skip these commands for local-only runs. Stop port-forwarding and confirm that the original Lab 3 namespace contains only disposable resources. Namespace deletion removes everything in it.

```powershell
kubectl --context $ctx -n ch059 get deployment,configmap,pods
$uid = kubectl --context $ctx get namespace ch059 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Check namespace identity" }
kubectl --context $ctx delete namespace ch059 --timeout=120s
```

This lab does not install or change any production tracing infrastructure.

**Status:** Draft — full runtime validation and independent technical review pending.

## 17. References

- [OpenTelemetry Documentation](https://opentelemetry.io/docs/)
- [OpenTelemetry Traces](https://opentelemetry.io/docs/concepts/signals/traces/)
- [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/)
- [OpenTelemetry Sampling](https://opentelemetry.io/docs/concepts/sampling/)
- [OTLP Specification](https://opentelemetry.io/docs/specs/otlp/)
- [W3C Trace Context](https://www.w3.org/TR/trace-context/)
- [Kubernetes Observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [Python context propagation](https://opentelemetry.io/docs/languages/python/propagation/)
- [Collector configuration](https://opentelemetry.io/docs/collector/configuration/)
- [Collector resiliency](https://opentelemetry.io/docs/collector/resiliency/)
- [Handling sensitive data](https://opentelemetry.io/docs/security/handling-sensitive-data/)
- [Python exporters](https://opentelemetry.io/docs/languages/python/exporters/)
- [Scaling the Collector](https://opentelemetry.io/docs/collector/scaling/)
- [Collector release v0.167.0](https://github.com/open-telemetry/opentelemetry-collector-releases/releases/tag/v0.167.0)

---

[← Previous · 058](058-grafana-dashboards-and-alertmanager.md) · [Chapter index](../README.md) · [Next · Chapter 060 — Production Observability and Alerting Project →](060-production-observability-and-alerting-project.md)
