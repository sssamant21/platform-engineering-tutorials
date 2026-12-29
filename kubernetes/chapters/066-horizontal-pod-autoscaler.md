# Chapter 066 — Horizontal Pod Autoscaler

**Track:** Kubernetes Administration · **Part 14 — Autoscaling and Capacity Management**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform and application engineers  
**Prerequisites:** Chapters 001–065; kubectl; Windows PowerShell; approved staging namespace; Metrics Server or supported metrics adapter

## 1. Production scenario

A customer-facing API experiences predictable demand spikes. CPU rises, p95 latency breaches the SLO, and request queues grow. The Deployment has three replicas and sufficient node headroom for additional Pods. The team wants to configure Horizontal Pod Autoscaler (HPA) so replica counts respond to demand without triggering excessive scaling, overwhelming PostgreSQL or exhausting Kubernetes node capacity.

**Goal:** design, deploy, observe and troubleshoot HPA using `autoscaling/v2`, with safe staging validation and production readiness gates.

### Learning objectives

1. Explain HPA architecture, controller reconciliation and metrics sources.
2. Calculate CPU utilization against **resource requests**, not CPU limits.
3. Configure CPU, memory and custom/external metric targets.
4. Interpret desired replica calculation and scaling tolerances.
5. Tune scale-up/scale-down policies and stabilization windows.
6. Diagnose missing metrics, Pending Pods, readiness effects and max replica constraints.
7. Plan HPA alongside node autoscaling, PDBs, connection pools and downstream capacity.
8. Verify autoscaling behavior using observable acceptance criteria.

## 2. Architecture and prerequisites

The Horizontal Pod Autoscaler is a controller that periodically reads metrics and updates the target's scale subresource. The default sync period is 15 seconds and can be changed by the cluster operator. A sync does not guarantee fresh samples or an immediate change in serving capacity.

| Stage | What changes | Evidence |
|---|---|---|
| Measurement | Kubelets report resource usage or an adapter supplies a demand signal | Sample timestamps and values |
| Recommendation | HPA evaluates targets, tolerance and behavior policies | HPA status, conditions and Events |
| Reconciliation | The Deployment controller adjusts ReplicaSets | Deployment desired and updated replicas |
| Placement | Scheduler finds suitable nodes. A node autoscaler may provision more capacity. | PodScheduled condition, placement and Events |
| Serving | New containers initialize and pass readiness checks | Ready endpoints, latency and successful requests |

A database-bound service can be slow at low CPU. Check that the scaling signal responds predictably when more healthy replicas share the same demand.

### Metrics APIs

| Metric type | Typical source | Use case |
|---|---|---|
| Resource CPU | Metrics API / Metrics Server | CPU-bound service |
| Resource memory | Metrics API / Metrics Server | Memory-driven scaling with caution |
| Pods custom metric | Custom Metrics API adapter | Requests per Pod |
| Object custom metric | Custom Metrics API adapter | Queue depth associated with an object |
| External metric | External Metrics API adapter | Kafka lag, cloud queue depth |

Metric adapters and labels vary by implementation; do not assume a custom metric is available simply because Prometheus is installed.

## 3. CPU utilization and desired replicas

For a complete set of eligible Pods, use this simplified starting point.

```text
utilization (%) = 100 × sum(CPU usage) / sum(CPU requests)
raw replicas = ceil(current replicas × utilization / target utilization)
```

The upstream resource utilization helper uses integer percentages for the ratio. For example, 101m divided by 150m gives about 67.33%, represented as 67% before comparison. Use the controller version and actual samples when reproducing boundary decisions.

Four equal Pods at 90% of request with a 60% target give six replicas. For unequal requests use the ratio of totals. A Pod using 100m against 100m and a second using 100m against 300m give 200m / 400m = 50%. Averaging their individual percentages would incorrectly give about 66.7%.

### Why an observed ratio may not produce a resize

- A 250m request and 200m usage give 80% utilization. A limit affects available CPU. The request sets the utilization denominator. Check admitted requests, including sidecars.
- With the default 10% tolerance, 63% against 60% gives a ratio of 1.05. The controller can stay at four replicas even though rounding the raw calculation would suggest five.
- Missing usage samples can dampen a proposed change. For CPU scale-up, the controller can also set aside initializing Pods and conservatively account for them. If the adjusted ratio reverses direction or falls within tolerance, the controller skips the change. Displayed utilization can still show the original measurement.
- A missing request on a relevant container can prevent utilization calculation altogether. A missing request and a temporarily missing usage sample require different fixes.
- Recommendations are subject to replica bounds, recent recommendations and scale-rate limits. HPA status, Deployment desired replicas and Ready Pods can legitimately differ.

## 4. Lab 1 — Verify HPA prerequisites

Use one PowerShell session with a verified disposable Linux cluster. The CPU lab needs the resource Metrics API. A custom metrics adapter alone cannot supply it. Confirm permission to create and delete the dedicated namespace, create and inspect its resources and remove the test client. Verify DNS, registry access, available CPU and memory, quota and applicable network policy before loading the Service.

```powershell
$lab = 'REPLACE_WITH_VERIFIED_DISPOSABLE_CONTEXT'
kubectl --context $lab version
kubectl --context $lab get apiservice v1beta1.metrics.k8s.io
kubectl --context $lab top nodes
kubectl --context $lab auth can-i create namespaces
kubectl --context $lab auth can-i delete namespaces
foreach ($kind in 'deployments.apps','services','pods','horizontalpodautoscalers.autoscaling') {
    kubectl --context $lab auth can-i create $kind -n ch066
}
[DateTime]::UtcNow.ToString('o')
```

Stop if the environment or required access is uncertain. If node metrics are restricted, verify workload metrics with the platform owner. For a failed Metrics API check, distinguish authorization, APIService availability and individual kubelet collection failures using Chapter 057. Do not disable certificate validation.

### Create an isolated workspace

```powershell
$created = kubectl --context $lab create namespace ch066 -o json
if ($LASTEXITCODE -ne 0) { throw "Use a fresh namespace" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace UID" }
function Confirm-Ch066Namespace {
    $uid = kubectl --context $lab get namespace ch066 -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Namespace changed" }
}
```

## 5. Lab 2 — Deploy a CPU-bound test workload

Save `ch066-hpa.yaml`. The server spends approximately 40 milliseconds of process CPU per work request. It stays idle between requests. The health endpoint skips the computation. This single-threaded server is only for a controlled experiment. Use approved training images and record their resolved digests.

The Deployment omits `spec.replicas` so subsequent configuration updates do not repeatedly reset the scale. For an existing workload, plan the handoff from the current replica owner to avoid a transient reset to one. Verify GitOps policy and ensure only one autoscaler controls the target.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: cpu-demo
  namespace: ch066
spec:
  selector:
    matchLabels:
      app: cpu-demo
  template:
    metadata:
      labels:
        app: cpu-demo
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
      containers:
        - name: worker
          image: python:3.12-alpine
          command: ["python", "-u", "-c"]
          args:
            - |
              import time
              from http.server import BaseHTTPRequestHandler, HTTPServer

              class Handler(BaseHTTPRequestHandler):
                  def log_message(self, *args):
                      pass

                  def do_GET(self):
                      if self.path == "/work":
                          until = time.process_time() + 0.04
                          while time.process_time() < until:
                              pass
                      elif self.path != "/ready":
                          self.send_error(404)
                          return
                      self.send_response(200)
                      self.end_headers()
                      self.wfile.write(b"ok")

              if __name__ == "__main__":
                  HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /ready
              port: 8080
            timeoutSeconds: 2
            periodSeconds: 5
          resources:
            requests:
              cpu: 50m
              memory: 32Mi
            limits:
              cpu: 200m
              memory: 64Mi
---
apiVersion: v1
kind: Service
metadata:
  name: cpu-demo
  namespace: ch066
spec:
  selector:
    app: cpu-demo
  ports:
    - port: 80
      targetPort: 8080
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: cpu-demo
  namespace: ch066
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: cpu-demo
  minReplicas: 1
  maxReplicas: 3
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 60
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 0
      policies:
        - type: Pods
          value: 1
          periodSeconds: 60
    scaleDown:
      stabilizationWindowSeconds: 120
      policies:
        - type: Pods
          value: 1
          periodSeconds: 60
```

```powershell
Confirm-Ch066Namespace
kubectl --context $lab -n ch066 create -f .\ch066-hpa.yaml
if ($LASTEXITCODE -ne 0) { throw "Inspect partial setup before cleanup" }
kubectl --context $lab -n ch066 rollout status deployment/cpu-demo '--timeout=180s'
if ($LASTEXITCODE -ne 0) { throw "Inspect placement and readiness" }
kubectl --context $lab -n ch066 get hpa cpu-demo
kubectl --context $lab -n ch066 top pods -l 'app=cpu-demo' --containers
```

Wait for one Ready server and a numeric HPA CPU sample below target. If the value remains unknown, use Lab 6 before starting load. The 60% target corresponds to 30m per 50m request. At three replicas the worker containers alone request 150m and can use up to a combined 600m under their CPU limits.

## 6. Lab 3 — Observe a complete load cycle

Save `ch066-load.yaml`. This separate Pod sends sequential requests, opening a new connection each time so the Service can choose a backend. It pauses between requests and exits after at most 900 attempts or roughly three minutes. Its labels exclude it from the Service and HPA target. The request stream is bounded but its achieved rate depends on response time.

The load loop runs for up to about 180 seconds. The [Pod active deadline](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/) counts from the Pod start time on the node, including image preparation and Python startup. This lab allows 360 seconds in total so a slow start can still leave time for the request loop. Keep the deadline finite. If you see `DeadlineExceeded`, compare the Pod start time, container start time, Events and client summary. Record the run as incomplete if the summary is missing, even when the HPA added replicas.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: load-client
  namespace: ch066
  labels:
    app: load-client
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  activeDeadlineSeconds: 360
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: load
      image: python:3.12-alpine
      command: ["python", "-u", "-c"]
      args:
        - |
          import http.client
          import time

          def run(host="cpu-demo", seconds=180, attempts=900):
              start = time.monotonic()
              good = bad = 0
              for _ in range(attempts):
                  if time.monotonic() - start >= seconds:
                      break
                  conn = http.client.HTTPConnection(host, timeout=3)
                  try:
                      conn.request("GET", "/work")
                      reply = conn.getresponse()
                      declared = reply.length
                      if reply.status == 200 and declared in (None, 2) and reply.read(3) == b"ok":
                          good += 1
                      else:
                          bad += 1
                  except (OSError, http.client.HTTPException):
                      bad += 1
                  finally:
                      conn.close()
                  if bad >= 3:
                      break
                  time.sleep(0.2)
              print("success", good, "errors", bad, "seconds", round(time.monotonic() - start))
              return good > 0 and bad == 0

          if __name__ == "__main__":
              raise SystemExit(0 if run() else 1)
      resources:
        requests:
          cpu: 25m
          memory: 32Mi
        limits:
          cpu: 100m
          memory: 64Mi
```

Start the client and record the observations. If node pressure, unexpected traffic or unrelated impact occurs, interrupt polling and follow Section 17 immediately. Interrupting PowerShell does not terminate the client Pod.

The next block samples the named HPA and Deployment for 8 minutes unless a failure interrupts it. Keep the full output. It checks for above-target CPU and at least two updated, Ready and available replicas in the same or a later sample while the client is Running. It rejects a changed HPA generation or serialized Deployment template. A formatting or field-order change can also require rechecking. Scaling changes the Deployment generation, so compare it to its own observed generation at each sample. In Kubernetes 1.37 the HPAGeneration feature gate controls whether the controller reports observedGeneration. When omitted, confirm freshness from controller evidence. Above-target CPU alone does not establish a scale decision. It requires a healthy one-replica sample after client completion at the last observed point. If any required phase is missing, record the exercise as inconclusive. Confirm AbleToScale and ScalingActive are both true when scoring a sample. Polls are separate API reads and can miss short transitions. Check scaling Events, rollout history and other writers before attributing the change to the HPA. If any command fails during load, follow section 17 to stop the client.

```powershell
Confirm-Ch066Namespace
function Get-Ch066Scale {
    $raw = kubectl --context $lab -n ch066 '--request-timeout=10s' get hpa cpu-demo -o json
    if ($LASTEXITCODE -ne 0) { throw "HPA read failed. Follow section 17 if traffic is running." }
    $h = $raw | ConvertFrom-Json -ErrorAction Stop
    $raw = kubectl --context $lab -n ch066 '--request-timeout=10s' get deployment cpu-demo -o json
    if ($LASTEXITCODE -ne 0) { throw "Deployment read failed. Follow section 17 if traffic is running." }
    $d = $raw | ConvertFrom-Json -ErrorAction Stop
    $ref = $h.spec.scaleTargetRef
    $metric = @($h.spec.metrics)
    if (!$h.metadata.uid -or !$d.metadata.uid -or $h.metadata.deletionTimestamp -or
        $d.metadata.deletionTimestamp -or $ref.name -cne $d.metadata.name -or
        $ref.kind -cne 'Deployment' -or $ref.apiVersion -cne 'apps/v1' -or
        !$h.metadata.generation -or $metric.Count -ne 1 -or $metric[0].type -cne 'Resource' -or
        $metric[0].resource.target.type -cne 'Utilization' -or $metric[0].resource.name -ne 'cpu' -or
        $metric[0].resource.target.averageUtilization -ne 60 -or
        $h.spec.minReplicas -ne 1 -or $h.spec.maxReplicas -ne 3) {
        throw "Unexpected HPA or target. Reassess the exercise."
    }
    $cpu = @($h.status.currentMetrics | Where-Object { $_.type -eq 'Resource' -and $_.resource.name -eq 'cpu' })
    $pct = if ($cpu.Count -eq 1) { $cpu[0].resource.current.averageUtilization }
    $active = @($h.status.conditions | Where-Object { $_.type -eq 'ScalingActive' -and $_.status -eq 'True' })
    $able = @($h.status.conditions | Where-Object { $_.type -eq 'AbleToScale' -and $_.status -eq 'True' })
    # Some controller versions omit observedGeneration. Never accept an explicit mismatch.
    $observed = $null -eq $h.status.observedGeneration -or $h.status.observedGeneration -eq $h.metadata.generation
    $healthy = $observed -and $able.Count -eq 1 -and $active.Count -eq 1 -and $null -ne $pct -and $pct -ge 0
    $current = $d.metadata.generation -and $d.status.observedGeneration -eq $d.metadata.generation
    $idle = $healthy -and $pct -lt 60 -and $current -and $h.status.desiredReplicas -eq 1 -and
        $h.status.currentReplicas -eq 1 -and $d.spec.replicas -eq 1 -and $d.status.replicas -eq 1 -and
        $d.status.updatedReplicas -eq 1 -and $d.status.readyReplicas -eq 1 -and $d.status.availableReplicas -eq 1
    [pscustomobject]@{
        UTC = [DateTime]::UtcNow.ToString('o')
        HpaUid = $h.metadata.uid
        HpaGeneration = $h.metadata.generation
        Template = ($d.spec.template | ConvertTo-Json -Depth 100 -Compress)
        TargetUid = $d.metadata.uid
        CPU = $pct
        Desired = $h.status.desiredReplicas
        Ready = $d.status.readyReplicas
        HighCPU = ($healthy -and $current -and $pct -gt 60)
        Expanded = ($healthy -and $current -and $h.status.desiredReplicas -ge 2 -and
            $d.spec.replicas -ge 2 -and $d.status.readyReplicas -ge 2 -and $d.status.updatedReplicas -ge 2 -and
            $d.status.availableReplicas -ge 2)
        Idle = $idle
    }
}
$baseline = Get-Ch066Scale
$baseline | Select-Object UTC,HpaUid,HpaGeneration,TargetUid,CPU,Desired,Ready,Idle
if (!$baseline.Idle) { throw "Wait for a healthy one-replica baseline before starting traffic" }
$clientUid = kubectl --context $lab -n ch066 create -f .\ch066-load.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$clientUid) { throw "Verify client creation and stop any partial run" }
function Get-Ch066Client {
    $raw = kubectl --context $lab -n ch066 '--request-timeout=10s' get pod load-client -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot verify client. Inspect the lab before cleanup." }
    $client = $raw | ConvertFrom-Json
    if (!$clientUid -or $client.metadata.uid -ne $clientUid -or $client.metadata.deletionTimestamp) {
        throw "Client identity changed. Reassess before any deletion."
    }
    $client
}
$highSeen = $expandedSeen = $recovered = $false
$timer = [Diagnostics.Stopwatch]::StartNew()
do {
    $prior = Get-Ch066Client
    $point = Get-Ch066Scale
    $sample = Get-Ch066Client
    if ($point.HpaUid -ne $baseline.HpaUid -or $point.TargetUid -ne $baseline.TargetUid) {
        throw "Autoscaler or Deployment replaced. Stop traffic using section 17."
    }
    if ($point.HpaGeneration -ne $baseline.HpaGeneration -or $point.Template -cne $baseline.Template) {
        throw 'HPA generation or Deployment template changed. Stop the client using the cleanup procedure.'
    }
    $phase = $sample.status.phase
    $point | Select-Object UTC,CPU,Desired,Ready,Idle,@{Name='Client';Expression={$phase}} | Format-List
    if ($phase -eq 'Failed') { break }
    if ($prior.status.phase -eq 'Running' -and $phase -eq 'Running') {
        if ($point.HighCPU) { $highSeen = $true }
        if ($highSeen -and $point.Expanded) { $expandedSeen = $true }
    }
    if ($prior.status.phase -eq 'Succeeded' -and $phase -eq 'Succeeded') {
        $recovered = $expandedSeen -and $point.Idle
    }
    Start-Sleep -Seconds 15
} while ($timer.Elapsed.TotalSeconds -lt 480)
$summary = @(kubectl --context $lab -n ch066 '--request-timeout=10s' logs load-client -c load '--tail=10')
if ($LASTEXITCODE -ne 0) { throw "Missing client summary. Preserve evidence and clean up." }
$summary
$client = Get-Ch066Client
$result = @($client.status.containerStatuses | Where-Object name -eq load)
if ($client.status.phase -ne 'Succeeded' -or $result.Count -ne 1 -or $result[0].restartCount -ne 0 -or
    $result[0].state.terminated.exitCode -ne 0 -or $summary.Count -ne 1 -or
    $summary[0] -cnotmatch '^success [1-9][0-9]* errors 0 seconds [0-9]+$') {
    throw "Client success unverified. Inspect the client and follow section 17."
}
if (!$recovered) { throw "Incomplete scaling evidence. Inspect samples and Events before cleanup." }
```

| Stage | Evidence to record |
|---|---|
| Baseline | One Ready replica, numeric CPU below 60% |
| Load | Successful client requests, utilization above target, rescale Event and at least two Ready servers |
| Recovery | Client completed successfully, CPU fell, desired and Ready counts returned to one |

A raw recommendation of four from one current Pod at 240% utilization is capped by maxReplicas and the one-Pod scale policy. With no earlier changes, the first increase can reach only two. The 120-second downscale window retains recent high recommendations. Collection delays and the one-Pod reduction policy can push recovery beyond the observation period. Mark any unobserved stage pending. A successful rollout alone cannot establish that autoscaling worked.

## 7. Lab 4 — Inspect HPA conditions and Events

```powershell
$raw = kubectl --context $lab -n ch066 get hpa cpu-demo -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot read HPA" }
$hpa = $raw | ConvertFrom-Json
$hpa.status | Select-Object -Property @('currentReplicas','desiredReplicas','lastScaleTime')
$hpa.status.conditions | Select-Object -Property @('type','status','reason','message')
kubectl --context $lab -n ch066 get events --field-selector "involvedObject.uid=$($hpa.metadata.uid)"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### HPA conditions

| Condition | Interpretation |
|---|---|
| AbleToScale | HPA can access/adjust target scale |
| ScalingActive | Valid metrics available for scaling |
| ScalingLimited | Desired replicas constrained by min/max or policy |

These conditions are diagnostic, not a substitute for checking Pod readiness and customer SLIs.

### Common Events

- `FailedGetResourceMetric`
- `FailedComputeMetricsReplicas`
- `SuccessfulRescale`
- `FailedRescale`

Event names/messages can vary by Kubernetes version and adapter.

## 8. Lab 5 — Analyze scale-up and scale-down behavior

HPA behavior supports separate scaleUp and scaleDown policies.

```yaml
behavior:
  scaleUp:
    stabilizationWindowSeconds: 0
    selectPolicy: Max
    policies:
      - type: Percent
        value: 100
        periodSeconds: 60
      - type: Pods
        value: 4
        periodSeconds: 60
  scaleDown:
    stabilizationWindowSeconds: 300
    selectPolicy: Min
    policies:
      - type: Percent
        value: 10
        periodSeconds: 60
      - type: Pods
        value: 1
        periodSeconds: 60
```

This fragment belongs under HPA spec and differs from the lab configuration. Assume 20 replicas, no recent changes, permissive bounds and sufficient demand. Max selects the larger allowed increase, 20 rather than four. Min selects the smaller allowed decrease, one rather than two. The 300-second downscale window can still hold the higher recommendation. A policy period is a rolling lookback for scale changes, not a polling interval.

### Tradeoffs

| Setting | Too aggressive | Too conservative |
|---|---|---|
| Scale up | Capacity spikes, downstream overload | Slow recovery under traffic |
| Scale down | Oscillation, cold-start churn | Higher steady cost |
| CPU target | Too many Pods | Late scaling / SLO breaches |
| maxReplicas | Database and node saturation | Insufficient application capacity |

## 9. Lab 6 — Diagnose HPA that does not scale

```powershell
kubectl --context $lab -n ch066 describe hpa cpu-demo
kubectl --context $lab -n ch066 get 'deployment,replicasets,pods' -o wide
kubectl --context $lab -n ch066 top pods -l 'app=cpu-demo' --containers
kubectl --context $lab -n ch066 get events
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

| Observation | Next check |
|---|---|
| Cannot read target scale | Verify target kind, namespace, scale support and controller access |
| Unknown utilization | Check metrics freshness, admitted CPU requests and injected containers |
| Metric near target | Compare tolerance, rounding and recent recommendations |
| Desired count capped | Inspect ScalingLimited reason, bounds and policy history |
| Deployment desired count rises but no Pod appears | Inspect ReplicaSet FailedCreate and admission quota |
| Pod exists but lacks a node | Read scheduler Events for requests, taints, topology and storage |
| Assigned Pod remains unready | Check startup, probe, image and dependency evidence |
| Repeated scale reversals | Check signal choice, warmup, competing writers and stabilization |

## 10. Lab 7 — Custom and external metrics design

For request-driven applications, CPU may not reflect the true bottleneck. A service waiting on database connections can show low CPU despite high latency.

### Memory resource metric

```yaml
metrics:
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 75
```

With equal 256 MiB memory requests, 75% corresponds to 192 MiB per Pod. Test whether memory per replica falls as work spreads. A retained heap or per-process cache may remain large after load subsides. Adding replicas can then increase total memory without addressing the cause.

### Example custom Pods metric

```yaml
metrics:
  - type: Pods
    pods:
      metric:
        name: requests_per_second
      target:
        type: AverageValue
        averageValue: "50"
```

### Example external queue metric

```yaml
metrics:
  - type: External
    external:
      metric:
        name: queue_depth
        selector:
          matchLabels:
            queue: orders
      target:
        type: AverageValue
        averageValue: "100"
```

Place each example under spec to test separately. To combine them, use one metrics list. CPU and memory require the resource Metrics API. The Pods and External examples require their respective adapters. Verify label scope, aggregation, freshness and units.

For four healthy Pods averaging 75 requests per second against 50, the raw recommendation is six. For one queue with 750 outstanding items and a target of 100 per worker, the external AverageValue recommendation is eight. Verify that the adapter returns the intended backlog once. Duplicate series or a selector spanning multiple queues can inflate the total.

### Multiple metrics

When multiple metrics are configured, HPA generally uses the largest desired replica recommendation. If a metric cannot be converted into a desired replica count, scale-down may be skipped even if another metric suggests fewer replicas; scale-up may still proceed when a valid metric recommends it.

## 11. Lab 8 — HPA and cluster/node autoscaling

HPA updates the workload's desired replica count. The workload controller creates Pods. A node autoscaler can respond to unschedulable Pods only if a suitable node configuration is available.

```powershell
kubectl --context $lab -n ch066 get pods -o wide
kubectl --context $lab get nodes -L topology.kubernetes.io/zone
kubectl --context $lab -n ch066 get events
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### Failure modes

- HPA scales Deployment but Pods remain Pending.
- Node autoscaler cannot provision due to cloud quota, subnet IPs, limits or affinity.
- Pods schedule but remain NotReady because of dependency or startup issues.
- Excessive scaling overwhelms PostgreSQL connection pools, Redis, Kafka or upstream APIs.
- Scale-down can interrupt work. A PodDisruptionBudget limits voluntary API evictions such as drains. It does not impose a minimum on HPA-driven Deployment scale-down. Set minReplicas deliberately and verify graceful termination.

**Important:** HPA alone cannot solve a database bottleneck, an unavailable external dependency or a cluster without eligible node capacity.

## 12. Lab 9 — Production SRE/DBRE capacity modeling

Assume:

- Per-Pod maximum database connections: 20
- HPA maxReplicas: 15
- Other services reserve 100 database connections
- Database practical connection budget: 300

```text
Potential application connections = 15 × 20 = 300
Total potential connections = 300 + 100 = 400
Practical budget = 300
Potential overcommit = 100 connections
```

### Include transient connections

Reserve 20 more connections for administration and assume two surge Pods plus one terminating Pod still hold pools. With 20 connections per Pod, the workload has room for nine simultaneous pools, leaving six steady replicas under these assumptions. This is a planning estimate. Multiple processes per Pod, unbounded termination overlap or a percentage-based surge can change it. Recalculate with measured concurrency and query capacity.

### Safe design choices

1. Reduce per-Pod pool size based on concurrency and query behavior.
2. Set HPA maxReplicas from both application and dependency capacity.
3. Apply connection pooling/proxying where appropriate.
4. Rate-limit or shed load rather than scaling into downstream saturation.
5. Monitor DB pool wait, active connections, queue depth and request SLIs.
6. Test realistic load with autoscaling and graceful termination.

**Expected:** a capacity model linking replica count to dependency budgets.

## 13. Lab 10 — HPA incident tabletop

**Scenario:** API p95 latency breaches the SLO. HPA increases desired replicas from 4 to 12, but only 7 Pods become Ready. Five are Pending due to insufficient node capacity. PostgreSQL connection wait rises as Ready Pods increase, while CPU falls below the HPA target.

### Investigation tasks

1. Confirm current HPA target, metrics and desired replicas.
2. Inspect scheduler Events and node autoscaler limits.
3. Correlate Ready replica count with p95 latency and error ratio.
4. Estimate database connections at maxReplicas.
5. Determine whether additional Pods would help or worsen DB saturation.
6. Select a mitigation with approval and rollback.
7. Verify customer SLIs, database health and stable replica behavior.
8. Record corrective actions for capacity, metrics and alerting.

**Worked decision.** Only seven of twelve desired replicas are Ready. Verify the five scheduler failures and compare pool checkout time with database execution and lock waits. Using the original 20-connection assumption and 100 other connections, seven pools can consume 240 connections in total. Twelve can consume 340, exceeding the 300 budget by 40 even before surge. Confirm actual pool counts, including unready processes, before adding capacity. Protect database reserves, limit excess concurrency through approved controls and restore the previous setting if errors rise. Require stable latency, request success, queue depth and database headroom before declaring recovery.

## 14. Production troubleshooting matrix

| Symptom | Likely cause | First check |
|---|---|---|
| HPA TARGETS `<unknown>` | Metrics unavailable or missing requests | `describe hpa`, Metrics API |
| HPA scales but no Ready Pods | Pending or probe failures | Scheduler Events, Pod readiness |
| HPA stuck at max | Demand or target too low | Metrics, maxReplicas, SLO |
| HPA oscillates | Metric noise, scale-down behavior | HPA behavior and history |
| CPU low but latency high | I/O, DB, queue or lock waits | Traces, dependency metrics |
| Memory HPA never scales down | Memory not reclaimed | Memory profile and metric design |
| HPA fights manual replicas | Competing desired replica writers | GitOps and scale ownership |
| Sudden DB overload after scaling | Per-Pod connection multiplication | Pool budget and maxReplicas |

## 15. Production deployment checklist

- CPU/memory requests are defined and justified.
- Metrics API/adapter availability is monitored.
- HPA target reflects measured workload behavior.
- minReplicas and maxReplicas match SLO and capacity requirements.
- Scale-up/down behavior is tested under load.
- Scheduler and node autoscaler can supply eligible capacity.
- Readiness, startup and graceful termination are validated.
- PDB and rollout surge interactions are reviewed.
- PostgreSQL/Redis/Kafka and external dependency budgets are modeled.
- Dashboards cover desired/Ready replicas, HPA conditions, Pending Pods, latency and error rate.
- Rollback and emergency traffic-shaping procedures are documented.

## 16. Acceptance checklist

- [ ] HPA architecture and metrics APIs understood.
- [ ] CPU utilization relative to requests calculated correctly.
- [ ] Metrics Server and HPA prerequisites verified.
- [ ] Isolated staging workload deployed or marked not run.
- [ ] HPA scaling behavior and conditions observed.
- [ ] Scale-up/down policies and stabilization explained.
- [ ] Missing metrics and Pending Pod failure paths diagnosed.
- [ ] Custom/external metric designs reviewed.
- [ ] HPA and node autoscaler responsibilities distinguished.
- [ ] Database capacity model completed.
- [ ] Incident tabletop and recovery criteria completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 17. Cleanup

Verify namespace identity first. Stop the client immediately if the test affects other workloads. Save the client log before deletion when safe.

```powershell
# Stop on concurrent changes. The identity read and deletion are separate requests.
Confirm-Ch066Namespace
kubectl --context $lab -n ch066 get 'hpa,deployments,services,pods'
$remaining = kubectl --context $lab -n ch066 get pod load-client --ignore-not-found -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0) { throw "Check client inventory" }
if ($remaining) {
    if (!$clientUid -or $remaining -ne $clientUid) { throw "Confirm client ownership with the staging owner" }
    kubectl --context $lab -n ch066 delete pod load-client --ignore-not-found '--timeout=60s'
    if ($LASTEXITCODE -ne 0) { throw "Check client termination" }
}
```

Check that no unrelated resources have been added. Namespace deletion removes all contents.

```powershell
Confirm-Ch066Namespace
kubectl --context $lab delete namespace ch066 '--timeout=120s'
```

**Status:** Draft — full runtime validation and independent review pending.

## 18. References

- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [HPA Walkthrough](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale-walkthrough/)
- [Resource Metrics Pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Node autoscaling](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/)
- [HPA v2 API fields](https://kubernetes.io/docs/reference/kubernetes-api/autoscaling/horizontal-pod-autoscaler-v2/)
- [Deployment scale and rollout behavior](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Resource quota admission](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Controller utilization calculation](https://github.com/kubernetes/kubernetes/blob/master/pkg/controller/podautoscaler/metrics/utilization.go)

---

[← Previous · 065](065-production-incident-investigation-project.md) · [Chapter index](../README.md) · [Next · Chapter 067 — Vertical Pod Autoscaler →](067-vertical-pod-autoscaler.md)
