# Chapter 070 — Kubernetes Performance and Scaling Project

**Track:** Kubernetes Administration · **Part 14 — Autoscaling and Capacity Management (final capstone)**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes platform engineers, application owners  
**Prerequisites:** Chapters 066–069; kubectl; Windows PowerShell; approved staging cluster; Metrics Server; optional Prometheus/Grafana; approved load-generation image

## 1. Capstone scenario and mission

A customer-facing API runs on EKS or AKS with four replicas. Traffic rises by 3×, p95 latency increases from 250 ms to 1.8 s, and 5xx errors reach 4%. HPA recommends twelve replicas, but only eight become Ready; other Pods are Pending. Some nodes are close to memory request saturation. Database connection acquisition latency rises, and a storage-backed batch job competes for throughput. The team must decide whether to change HPA, VPA, node provisioning, workload requests or downstream capacity.

**Mission:** establish a reproducible baseline, identify actual bottlenecks, test bounded scaling changes, verify SLOs and dependency safety, and produce a production-ready scaling plan with cost and failure-zone headroom.

This is a training scenario. Numbers are illustrative, not observed results.

### Learning outcomes

1. Correlate user-facing latency/error rates with resource demand and scheduler state.
2. Measure CPU throttling, memory pressure, network and storage performance.
3. Validate HPA scale decisions and VPA recommendation-only sizing.
4. Diagnose Cluster Autoscaler/Karpenter node provisioning and placement.
5. Model database connections and other downstream scaling limits.
6. Design load tests, rollback triggers and safe production rollout.
7. Calculate zone-loss headroom, forecast growth and estimate cost.
8. Deliver a reviewed performance and scaling acceptance report.

## 2. Safety, ownership and prerequisites

**All load generation and fault exercises are staging-only.** Do not run traffic tests against production services or shared data stores without explicit authorization. Do not change production autoscalers, node pools, database limits or storage provisioning as part of this capstone.

Before proceeding:

- Confirm the correct Kubernetes context and a dedicated namespace.
- Set traffic ceiling, duration, concurrency, maximum replicas and budget.
- Confirm test endpoints do not create sensitive or irreversible records.
- Identify the load-test owner, platform approver, DBRE and incident escalation.
- Ensure node quotas, subnet IPs, resource quotas and monitoring capacity.
- Define abort criteria for error rate, latency, node pressure and database saturation.
- Use pinned, approved container images for executable testing.
- Do not assume HPA scaling can solve network, storage or database bottlenecks.

```powershell
kubectl config get-contexts
$lab = Read-Host 'Approved isolated staging context'
if ([string]::IsNullOrWhiteSpace($lab)) { throw 'Context required' }
kubectl --context $lab cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Check cluster access' }
[DateTime]::UtcNow.ToString('o')
kubectl --context $lab get nodes -L topology.kubernetes.io/zone -o wide
kubectl --context $lab top nodes
kubectl --context $lab api-resources | Select-String -Pattern 'verticalpodautoscaler|nodepool|nodeclaim'
```

Use one PowerShell session. Check the API endpoint with the platform owner. Stop if the context is wrong. Record permissions gaps. For the executable demo require working Pod metrics, permission for a fresh namespace and approved Linux images. For a paper review use the supplied scenarios and mark unexecuted checks pending.

## 3. Reference architecture and scaling boundaries

Treat the following as two separate experiments.

| Experiment | Traffic path | What it can establish |
|---|---|---|
| Application benchmark, sections 5–13 | Approved generator through the staging ingress, API and test dependencies | Customer-facing throughput, latency and dependency limits under a documented traffic mix |
| Controller demonstration, section 14 | One client Pod through an internal Service to CPU workers | Whether measured CPU changes drive a bounded HPA response and recovery |

The HPA writes the target replica count. The Deployment manages ReplicaSets, and the scheduler places their Pods. If an eligible Pod cannot fit, a node autoscaler may provision capacity. VPA in `Off` mode supplies sizing advice. An increase in desired replicas is only the first step. Record admission, scheduling, readiness and successful requests separately.

## 4. Deliverables and evidence

| Artifact | Required content |
|---|---|
| Baseline | Traffic, latency, errors, resources, replica counts |
| Bottleneck register | Competing hypotheses with supporting and contrary evidence |
| HPA analysis | Targets, decisions, conditions, min/max and behavior |
| VPA review | Recommendations, resource policy and disruption risk |
| Node capacity analysis | Allocatable, requests, Pending causes, node provisioning |
| Dependency budget | Database pool, Redis, Kafka and external rate limits |
| Load-test report | Phases, timestamps, results, abort events |
| Resilience plan | Node/zone loss and rollout surge headroom |
| Cost assessment | Node-hour, instance mix and forecast assumptions |
| Acceptance sign-off | SLO, safety, rollback and operational ownership |

## 5. Lab 1 — Establish customer SLOs and the baseline

For the application benchmark, choose an authorized staging service. Capture 15 minutes at steady baseline load after warm-up. Use the same build, request mix, datasets and observation windows for comparison runs. If you only have the demo cluster, proceed to section 14 and use the other labs as tabletop exercises.

```powershell
$ns = Read-Host 'Staging application namespace'
$deployment = Read-Host 'Deployment name'
if (!$ns -or !$deployment) { throw 'Namespace and deployment required' }
kubectl --context $lab -n $ns get deployment $deployment -o wide
kubectl --context $lab -n $ns get pods -o wide
kubectl --context $lab -n $ns get 'services,endpointslices'
kubectl --context $lab -n $ns get hpa
kubectl --context $lab -n $ns top pods --containers
kubectl --context $lab top nodes
```

### Baseline worksheet

```text
Measurement window (UTC):
Requests/sec and peak:
p50 / p95 / p99 latency:
HTTP 5xx and timeout rate:
Current / desired / Ready replicas:
CPU usage / requests / throttling:
Memory working set / requests / limits:
Pending Pods and scheduler reasons:
Node allocatable and requested:
Network bytes/sec, drops, DNS errors:
Storage IOPS / throughput / latency:
DB active connections / pool wait:
Cloud spend per hour:
```

**Expected:** a time-correlated baseline. A snapshot from `kubectl top` is not a substitute for peak historical metrics.

## 6. Lab 2 — Define a safe load-test profile

Use an approved load generator such as k6, Locust, or your organization's standard tool. No load generator is automatically installed by this chapter.

| Phase | Duration | Traffic | Purpose |
|---|---|---|---|
| Baseline | 15 min | 1× | Confirm steady behavior |
| Ramp | 10 min | 1× → 3× | Observe HPA and node response |
| Peak | 10 min | 3× | Measure SLO and capacity |
| Recovery | 10 min | 1× | Observe scale-down and stabilization |

For example, if 1× is 20 requests/s, the linear ramp averages 40 requests/s and peak is 60 requests/s. The four phases offer 18,000 + 24,000 + 36,000 + 12,000 = 90,000 requests in 45 minutes before retries. Disable retries for this example. Use one request per scheduled iteration and bound the number of simultaneous clients. With a k6 arrival-rate executor, record `dropped_iterations` separately. A scheduled iteration that never started produced no HTTP attempt. For this one-request exercise, 90,000 scheduled iterations with 500 dropped and no other interruptions yield 89,500 attempts. Use actual attempts for the HTTP error fraction and report the 500-iteration load shortfall separately. A low error rate at reduced demand cannot prove peak capacity.

**Abort immediately** if staging crosses agreed error, latency, memory, DB pool or spend limits; the thresholds must be set before execution. Keep test data isolated and clean up safely.

### Example decision rules

Replace these hypothetical values with approved thresholds before sending traffic. During each complete one-minute peak window require p95 ≤ 400 ms and fewer than 1% failed attempts. Count each timeout, transport failure or failed HTTP response once. For 3600 attempts, 35 failures pass the error threshold and 36 fail. Report successful throughput and dropped iterations separately. Compare p95 using the same population of completed requests and report timeouts alongside it.

Stop the generator immediately on unexpected destination, dependency distress, lost monitoring or breach of the approved spend cap. Example early-stop thresholds are p95 above 1 s or failures at least 3% in a complete minute. An acceptance failure below an abort threshold still fails the run. Verify traffic subsides, preserve timestamps and review before resuming.

### Test quality controls

- Use consistent request mixes and representative payload sizes.
- Include read and write paths only when test data is safe.
- Separate warm-up from measurement.
- Capture offered load and successful throughput, not just concurrency.
- Keep database capacity and external API rate limits in scope.
- Record exact UTC phase boundaries.

## 7. Lab 3 — Diagnose CPU and memory constraints

```powershell
kubectl --context $lab -n $ns top pods --containers
kubectl --context $lab top nodes
kubectl --context $lab -n $ns describe deployment $deployment
kubectl --context $lab -n $ns get pods -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### Prometheus examples

Use one cluster and deduplicated scrape sources. Narrow the example selectors to the application namespace and Pods. Read the results in cores, bytes and fraction of CPU enforcement periods throttled. Five-minute rates can span phase boundaries. Use the generator's one-minute samples for section 6 decisions.

For a classic Prometheus histogram with the following example name, pool bucket rates across replicas before estimating p95. Replace the metric and labels with the actual instrumented endpoint. The result is seconds. Do not average per-Pod percentiles.

```promql
histogram_quantile(0.95,
  sum by (le) (rate(http_request_duration_seconds_bucket{job="staging-api"}[1m]))
)
```

```promql
sum by (namespace, pod, container) (
  rate(container_cpu_usage_seconds_total{namespace!="",pod!="",container!="",container!="POD"}[5m])
)
```

```promql
sum by (namespace, pod, container) (
  container_memory_working_set_bytes{namespace!="",pod!="",container!="",container!="POD"}
)
```

```promql
sum by (namespace, pod, container) (
  rate(container_cpu_cfs_throttled_periods_total{namespace!="",pod!="",container!="",container!="POD"}[5m])
)
/
(
  sum by (namespace, pod, container) (
    rate(container_cpu_cfs_periods_total{namespace!="",pod!="",container!="",container!="POD"}[5m])
  ) > 0
)
```

Metric names/labels depend on the runtime and monitoring stack. Throttled periods are diagnostic but do not directly quantify lost CPU time.

**Expected:** distinguish CPU saturation, CPU quota throttling, memory working-set growth, OOM kills and scheduler request saturation.

## 8. Lab 4 — Validate HPA scaling decisions

```powershell
kubectl --context $lab -n $ns get hpa -o wide
$hpa = Read-Host 'HPA targeting this Deployment'
kubectl --context $lab -n $ns describe hpa $hpa
kubectl --context $lab -n $ns get hpa $hpa -o yaml
kubectl --context $lab -n $ns get deployment $deployment -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### Worked example

```text
Current replicas = 4
Observed CPU utilization = 90% of CPU request
Target CPU utilization = 60%
Illustrative recommendation = ceil(4 × 90/60) = 6
```

This independent example assumes complete samples and Ready Pods. CPU utilization uses total CPU usage divided by total corresponding requests for the included Pods. For four requests of 200m each and 720m combined usage, utilization is 90%. Check that relevant containers have requests. Missing samples, startup readiness, tolerance, scaling policies and stabilization can alter the result. Inspect `AbleToScale`, `ScalingActive` and `ScalingLimited`. Compare HPA desired replicas with the Deployment's desired and Ready counts.

### HPA acceptance criteria

- Metrics are available and meaningful.
- Scale-up begins before sustained SLO violation where feasible.
- Desired replicas translate into Ready replicas.
- Scale-down avoids oscillation and excessive Pod churn.
- maxReplicas respects downstream connection and cost budgets.
- HPA conditions and Events explain unexpected behavior.

**Expected:** explain both the scaling recommendation and actual application capacity.

## 9. Lab 5 — Review VPA recommendations without disruption

Only run this block if VPA is installed and a matching object exists. Check its target and mode before interpreting changes. Leave the live policy unchanged.

```powershell
kubectl --context $lab -n $ns get vpa
$vpa = Read-Host 'Matching VPA name'
kubectl --context $lab -n $ns get vpa $vpa -o yaml
```

For recommendation-only analysis use an existing `Off` policy. Compare `target` with `uncappedTarget` and inspect bounds. For example, raising the request from 200m to 300m at a constant 180m usage changes CPU utilization from 90% to 60%. Recalculate HPA behavior and placement together. A low CPU request does not itself impose a CPU quota.

### Decision worksheet

| Question | Required answer |
|---|---|
| Are requests oversized? | Compare p95/peak and forecast |
| Are requests too low? | Check OOM, pressure and throttling |
| Will request changes affect HPA? | Evaluate utilization denominator |
| Will replacement Pods fit? | Check allocatable and placement |
| Is disruption safe? | Check PDB, replicas, quorum, storage |
| Should updates be automated? | Document evidence and approval |

**Expected:** a recommendation-only sizing proposal, not automatic production evictions.

## 10. Lab 6 — Investigate Pending Pods and node provisioning

```powershell
kubectl --context $lab -n $ns get pods '--field-selector=status.phase=Pending' -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
kubectl --context $lab get nodes -L topology.kubernetes.io/zone -o wide
kubectl --context $lab -n $ns get replicasets
$pod = Read-Host 'One affected Pod name'
kubectl --context $lab -n $ns describe pod $pod
```

If no Pod was created, inspect ReplicaSet events for admission rejection. For an unbound Pod, check `PodScheduled=False` and the reason. For a bound Pending Pod, inspect sandbox networking, volume mounts, image pulls and init containers. Run this next block only where Karpenter APIs are served.

```powershell
kubectl --context $lab get nodepools.karpenter.sh
kubectl --context $lab get nodeclaims.karpenter.sh -o wide
```

Trace claim launch, registration and initialization. For a self-managed Cluster Autoscaler in kube-system, try the following. The status ConfigMap is optional. Use provider logs for managed controllers.

```powershell
kubectl --context $lab -n kube-system get deployments | Select-String -Pattern 'cluster-autoscaler'
kubectl --context $lab -n kube-system get configmap cluster-autoscaler-status -o yaml
```

### Failure-domain table

| Pending cause | Provisioning investigation |
|---|---|
| Insufficient CPU/memory | Node allocatable, requests, eligible instance types |
| Node-group maximum | CA min/max and cloud group limits |
| Karpenter NodePool limits | NodePool requirements, NodeClaims, limits |
| No cloud instance capacity | Zone/instance availability, quotas |
| Subnet IP exhaustion | CNI allocation, subnet free IPs |
| Taints/affinity | Compatible node labels and tolerations |
| PVC zone mismatch | PV topology and node placement |
| Max Pods per node | Kubelet/CNI Pod density |

**Expected:** distinguish scheduler constraints, autoscaler decisions, cloud launch and node bootstrap.

## 11. Lab 7 — Network and storage performance review

### Network

```promql
sum by (namespace, pod) (rate(container_network_receive_bytes_total{namespace!="",pod!="",interface!="lo"}[5m]))
```

```promql
sum by (namespace, pod) (rate(container_network_transmit_bytes_total{namespace!="",pod!="",interface!="lo"}[5m]))
```

The rates are bytes/s. Verify interface labels, exclude duplicate observations and account for host networking. Inspect packet drops, retransmits, conntrack pressure, CoreDNS timeouts, Pod IP capacity and cloud networking limits where metrics are available.

### Storage

Review PVC topology, cloud volume IOPS, throughput, latency, queue depth and datastore behavior.

```powershell
kubectl --context $lab -n $ns get pvc
kubectl --context $lab get pv
kubectl --context $lab get storageclasses
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

**Expected:** distinguish free disk space from available I/O performance. A disk may have free bytes while being saturated by IOPS or throughput.

## 12. Lab 8 — Model downstream datastore capacity

Assume an API can scale to 20 replicas with a PostgreSQL connection pool maximum of 20 per Pod. Other clients reserve 100 connections, while the database's operational connection budget is 350.

```text
API potential connections = 20 × 20 = 400
Total potential connections = 400 + 100 = 500
Budget = 350
Potential overcommit = 150
```

### Include rollout overlap

The 350 budget already excludes emergency reserves. After other clients, 250 remain. At 20 connections per Pod, at most 12 simultaneous API Pods fit. For a Deployment with 25% maxSurge and two additional terminating Pods holding connections, eight desired replicas fit (8 + 2 + 2 = 12). Nine would require 9 + 3 + 2 = 14. The two terminating Pods are a planning assumption, not a Kubernetes guarantee.

To retain 20 desired replicas under the same assumptions, budget for 20 + 5 + 2 = 27 Pods. At most floor(250 / 27) = 9 connections per Pod fit across all its processes. Test pool waits, throughput and failover before adopting this ceiling. Use the sum of all per-process pool ceilings as the Pod budget. For example, two equal pools of four connections fit the nine-connection ceiling, while two pools of five exceed it. The demo in section 14 opens no database connections.

### Required checks

- PostgreSQL: connection pools, active queries, locks, CPU and I/O.
- Redis: CPU, memory, command latency and eviction.
- Kafka: consumer lag, partitions and broker throughput.
- MongoDB: WiredTiger cache, query latency and replication.
- Elasticsearch/OpenSearch: shard size, thread pools, disk and merge I/O.
- External APIs: rate limits and retry storms.

**Expected:** calculate a safe HPA ceiling and/or pool configuration based on real dependency capacity, not simply CPU utilization.

## 13. Lab 9 — Forecast growth and failure-zone headroom

Assume peak application demand of 60 vCPU, forecast growth of 25%, and a three-zone cluster with 45 vCPU usable per zone.

```text
Forecast demand = 60 × 1.25 = 75 vCPU
Normal usable capacity = 3 × 45 = 135 vCPU
After losing one zone = 2 × 45 = 90 vCPU
Post-failure headroom = 90 - 75 = 15 vCPU
```

Post-failure spare is 15 / 90 = 16.7%. If each zone contains three nodes of 15 usable cores, losing one node leaves 120 cores with 45 spare. For a 20% reserve requirement after zone loss, the two survivors need 75 / 0.8 = 93.75 cores together. The original design fails. Equal zones of identical nodes would need four nodes each. At an illustrative $0.30 per node-hour for 730 hours, three extra nodes add $657 monthly before storage and network charges. Verify per-node request placement separately.

### Validate beyond arithmetic

- Pod scheduling/affinity and topology spread.
- Surviving-zone subnet IPs and instance quotas.
- Persistent volume topology and replication.
- DaemonSet overhead and node allocatable.
- Rolling upgrade surge and deployment availability.
- DB quorum and cross-zone dependency capacity.
- Provisioning time relative to recovery objectives.

**Expected:** a capacity plan that survives a realistic zone loss, not only normal load.

## 14. Lab 10 — Staging-only scaling exercise

Use the [Chapter 066](066-horizontal-pod-autoscaler.md) CPU worker pattern with a separate timed client. Each request consumes approximately 40 ms of worker CPU time. One sequential client waits 200 ms after each attempt, so it cannot sustain more than five attempts per second. This closed-loop design slows down when responses slow down. It tests the controller only.

Use a fresh isolated staging namespace. Verify the context from section 2 even if you skipped the application benchmark. Require DNS, HTTP between demo Pods, resource metrics and enough approved capacity. Replace **both** example Python tags with the same approved digest before creating objects. The tags are mutable. Stop on failed checks. If setup partially succeeds, inspect section 20.

```powershell
$stage = Read-Host 'Re-enter the approved staging context'
if (!$stage -or $stage -cne $lab) { throw 'Verify staging context' }
$demoNsUid = kubectl --context $lab create namespace ch070 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoNsUid) { throw 'A fresh ch070 namespace is required' }
function Confirm-Ch070Namespace {
    $found = kubectl --context $lab get namespace ch070 -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$demoNsUid -or $found -ne $demoNsUid) { throw 'Namespace mismatch' }
}
kubectl --context $lab -n ch070 get 'resourcequota,limitrange'
```

### Create the server, internal Service and HPA

Save `ch070-hpa.yaml`. Leave the replica count to the HPA. With three workers and the client, the listed containers request 175m CPU and 128 MiB of memory. Their limits total 700m and 256 MiB. Account separately for injected containers and overhead.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: scaling-demo
  namespace: ch070
spec:
  selector:
    matchLabels:
      app: scaling-demo
  template:
    metadata:
      labels:
        app: scaling-demo
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
      containers:
        - name: worker
          image: python:3.12-alpine
          securityContext:
            runAsNonRoot: true
            runAsUser: 10001
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
            seccompProfile:
              type: RuntimeDefault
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
  name: scaling-demo
  namespace: ch070
spec:
  selector:
    app: scaling-demo
  ports:
    - port: 80
      targetPort: 8080
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: scaling-demo
  namespace: ch070
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: scaling-demo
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
Confirm-Ch070Namespace
kubectl --context $lab -n ch070 create '--dry-run=server' -f .\ch070-hpa.yaml
if ($LASTEXITCODE -ne 0) { throw 'Check admission' }
kubectl --context $lab -n ch070 create -f .\ch070-hpa.yaml
if ($LASTEXITCODE -ne 0) { throw 'Inspect partial creation' }
kubectl --context $lab -n ch070 rollout status deployment/scaling-demo '--timeout=180s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect placement and readiness' }
kubectl --context $lab -n ch070 get hpa scaling-demo
kubectl --context $lab -n ch070 get endpointslices -l 'kubernetes.io/service-name=scaling-demo'
```

Wait for one Ready worker, a ready Service endpoint and numeric CPU utilization below 60%. If metrics remain unknown, stop and inspect HPA conditions. The target is 30m per worker for the single-container template.

### Generate traffic and record recovery

Save `ch070-load.yaml`. The client opens a fresh connection per request and stops after three cumulative errors, 900 attempts or about 180 seconds. The summary reports nearest-rank p95 for successful requests only. It excludes errors, which are counted separately.

The load loop runs for up to about 180 seconds. The [Pod active deadline](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/) counts from the Pod start time on the node, including image preparation and Python startup. This lab allows 360 seconds in total so a slow start can still leave time for the request loop. Keep the deadline finite. If you see `DeadlineExceeded`, compare the Pod start time, container start time, Events and client summary. Record the run as incomplete if the summary is missing, even when the HPA added replicas.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: load-client
  namespace: ch070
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
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        allowPrivilegeEscalation: false
        capabilities:
          drop: ["ALL"]
        seccompProfile:
          type: RuntimeDefault
      command: ["python", "-u", "-c"]
      args:
        - |
          import http.client
          import time
          import math

          def run(host="scaling-demo", seconds=180, attempts=900):
              start = time.monotonic()
              good = bad = 0
              times = []
              for _ in range(attempts):
                  if time.monotonic() - start >= seconds:
                      break
                  sent = time.monotonic()
                  conn = http.client.HTTPConnection(host, timeout=3)
                  try:
                      conn.request("GET", "/work")
                      reply = conn.getresponse()
                      declared = reply.length
                      if reply.status == 200 and declared in (None, 2) and reply.read(3) == b"ok":
                          good += 1
                          times.append((time.monotonic() - sent) * 1000)
                      else:
                          bad += 1
                  except (OSError, http.client.HTTPException):
                      bad += 1
                  finally:
                      conn.close()
                  if bad >= 3:
                      break
                  time.sleep(0.2)
              elapsed = time.monotonic() - start
              p95 = sorted(times)[math.ceil(0.95 * good) - 1] if good else None
              print("success", good, "errors", bad, "seconds", round(elapsed, 2),
                    "success_rps", good / elapsed if elapsed else 0, "success_p95_ms", p95)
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

If unrelated workloads are affected or monitoring fails, interrupt polling and run the first cleanup block in section 20 immediately. Ctrl+C alone leaves the client running.

The next block samples the named HPA and Deployment for 10 minutes unless a failure interrupts it. Keep the full output. It checks for above-target CPU and at least two updated, Ready and available replicas in the same or a later sample while the client is Running. It rejects a changed HPA generation or serialized Deployment template. A formatting or field-order change can also require rechecking. Scaling changes the Deployment generation, so compare it to its own observed generation at each sample. When the HPA omits observedGeneration, confirm freshness from controller evidence. Above-target CPU alone does not establish a scale decision. It requires a healthy one-replica sample after client completion at the last observed point. If any required phase is missing, record the exercise as inconclusive. Confirm AbleToScale and ScalingActive are both true when scoring a sample. Polls are separate API reads and can miss short transitions. Check scaling Events, rollout history and other writers before attributing the change to the HPA. If any command fails during load, follow section 20 to stop the client.

```powershell
Confirm-Ch070Namespace
function Get-Ch070Scale {
    $raw = kubectl --context $lab -n ch070 '--request-timeout=10s' get hpa scaling-demo -o json
    if ($LASTEXITCODE -ne 0) { throw "HPA read failed. Follow section 20 if traffic is running." }
    $h = $raw | ConvertFrom-Json -ErrorAction Stop
    $raw = kubectl --context $lab -n ch070 '--request-timeout=10s' get deployment scaling-demo -o json
    if ($LASTEXITCODE -ne 0) { throw "Deployment read failed. Follow section 20 if traffic is running." }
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
$baseline = Get-Ch070Scale
$baseline | Select-Object UTC,HpaUid,HpaGeneration,TargetUid,CPU,Desired,Ready,Idle
if (!$baseline.Idle) { throw "Wait for a healthy one-replica baseline before starting traffic" }
$clientUid = kubectl --context $lab -n ch070 create -f .\ch070-load.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$clientUid) { throw "Verify client creation and stop any partial run" }
function Get-Ch070Client {
    $raw = kubectl --context $lab -n ch070 '--request-timeout=10s' get pod load-client -o json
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
    $prior = Get-Ch070Client
    $point = Get-Ch070Scale
    $sample = Get-Ch070Client
    if ($point.HpaUid -ne $baseline.HpaUid -or $point.TargetUid -ne $baseline.TargetUid) {
        throw "Autoscaler or Deployment replaced. Stop traffic using section 20."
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
} while ($timer.Elapsed.TotalSeconds -lt 600)
$summary = @(kubectl --context $lab -n ch070 '--request-timeout=10s' logs load-client -c load '--tail=10')
if ($LASTEXITCODE -ne 0) { throw "Missing client summary. Preserve evidence and clean up." }
$summary
$client = Get-Ch070Client
$result = @($client.status.containerStatuses | Where-Object name -eq load)
if ($client.status.phase -ne 'Succeeded' -or $result.Count -ne 1 -or $result[0].restartCount -ne 0 -or
    $result[0].state.terminated.exitCode -ne 0 -or $summary.Count -ne 1 -or
    $summary[0] -cnotmatch '^success [1-9][0-9]* errors 0 seconds [0-9]+(?:\.[0-9]+)? success_rps [0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)? success_p95_ms [0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?$') {
    throw "Client success unverified. Inspect the client and follow section 20."
}
if (!$recovered) { throw "Incomplete scaling evidence. Inspect samples and Events before cleanup." }
kubectl --context $lab -n ch070 describe hpa scaling-demo
kubectl --context $lab -n ch070 get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

Record the first high CPU sample, desired replica change, additional Ready worker, client finish time and return to one Ready worker. The policy permits one added Pod per 60 seconds. The 120-second downscale window considers recent recommendations, then the removal policy limits reductions. Neither interval promises an exact response time.

A polling error can leave the client running. Follow Section 20 immediately if observations stop. Pass the demonstration only if the client succeeds without errors, at least two workers become Ready under load and the Deployment returns to one Ready worker with healthy metrics after load ends. A missing phase is inconclusive. Preserve evidence and investigate before rerunning. A client exit code of zero alone cannot establish scaling. Clean up before continuing.

## 15. Lab 11 — Production performance incident tabletop

**Scenario:** customer p95 latency reaches 2 s and error rate 5%. HPA recommends 24 replicas, but only 15 are Ready. Six Pods are Pending due to CPU requests and three fail readiness. Karpenter cannot launch instances because a NodePool limit is reached. PostgreSQL pool waits increase and Redis latency rises.

### Investigation plan

1. Declare incident severity from customer impact.
2. Compare request rate, latency, errors and Ready replicas.
3. Inspect HPA metrics and desired replica calculations.
4. Classify Pending Pods and readiness failures separately.
5. Check node provisioning, NodePool limits and cloud quotas.
6. Compare CPU throttling, memory pressure and storage latency.
7. Calculate downstream connection and cache capacity.
8. Test at least three competing causal hypotheses.
9. Choose one bounded mitigation with approver and rollback.
10. Verify application SLIs and dependency stability.

### Worked incident decision

The replica gap balances exactly. Fifteen Ready plus six unscheduled plus three scheduled but unready equals 24. Test three hypotheses independently.

| Hypothesis | Supporting evidence | What would weaken it? |
|---|---|---|
| NodePool ceiling blocks placement | Scheduler CPU shortage and rejected provisioning for that pool | Eligible capacity exists but a required zone or label excludes it |
| Startup or probe failure removes endpoints | Probe failures on the three assigned Pods | Application traces show dependency timeouts behind the failed probes |
| Dependency contention drives latency | Request traces spend most time waiting for a pool slot or Redis | Waits remain small during slow requests |

Use approved load shedding to protect dependencies while checking the pool budget. Restore a small traffic increment only after waits and errors recover. Reverse that increment if latency worsens. Raising the NodePool limit alone cannot restore the three unhealthy endpoints.

## 16. Lab 12 — Performance and scaling acceptance report

### Before/after comparison

| Measure | Baseline | Peak test | Post-change | Acceptance |
|---|---|---|---|---|
| Requests/sec | Record | Record | Record | Target sustained |
| p95 latency | Record | Record | Record | Below agreed SLO |
| HTTP 5xx | Record | Record | Record | Below agreed SLO |
| Desired/Ready replicas | Record | Record | Record | No sustained gap |
| Pending Pods | Record | Record | Record | None from capacity |
| CPU throttling | Record | Record | Record | No harmful regression |
| Memory/OOM | Record | Record | Record | No OOM/eviction |
| DB pool wait | Record | Record | Record | Within budget |
| Network errors | Record | Record | Record | No regression |
| Storage latency | Record | Record | Record | Within dependency SLO |
| Cost/hour | Record | Record | Record | Within approved budget |

Repeat the same peak demand before and after one controlled change. Record offered, attempted and successful rates, retries, dropped iterations, timeout counts and phase durations. Mark each result pass, fail or untested. A missing dependency measurement leaves that gate open. Keep the synthetic demo in a separate evidence row.

### Sign-off

```text
Cluster / namespace:
Load profile / test owner:
Test start and end (UTC):
Build / configuration version:
Metrics and dashboard evidence:
Baseline result:
Peak result:
Recovery result:
Bottlenecks confirmed:
Changes tested:
Rollback triggers:
Dependency safety:
Zone failure headroom:
Estimated monthly cost delta:
Outstanding risks:
SRE approval:
Application owner approval:
DBRE approval:
Technical review:
```

## 17. Operational troubleshooting matrix

| Symptom | Likely domain | Next evidence |
|---|---|---|
| HPA shows unknown metrics | Metrics Server/adapter | HPA Events, Metrics API |
| Desired > Ready replicas | Scheduling/startup | Pod Events, readiness |
| CPU low but latency high | DB/network/storage/locks | Traces, pool waits, I/O |
| CPU throttling | CPU limits | CFS throttling and latency |
| Memory OOM | Memory limit/working set | Previous termination, memory peaks |
| Unbound Pending Pods | Affinity, taints, PVC topology | FailedScheduling and PodScheduled condition |
| Bound Pending Pods | Sandbox, image or mount failure | Kubelet events and CNI or CSI diagnostics |
| NodeClaim stuck | Karpenter/cloud capacity | NodeClaim status, provider errors |
| High DNS timeout rate | CoreDNS/CNI/upstream | Resolver and network metrics |
| Storage p99 rises | IOPS/throughput contention | Cloud volume and DB metrics |
| Costs rise without SLO gain | Scaling inefficiency | Replica, node and cost timelines |

## 18. Production rollout and rollback runbook

### Pre-change

1. Freeze baseline and capture exact versions/configuration.
2. Validate application and datastore capacity budgets.
3. Confirm SLOs, rollout surge, PDBs and graceful termination.
4. Confirm node provisioning, IP headroom and cloud quotas.
5. Establish approvers, maintenance window and rollback trigger.

### Execute

1. Change one control at a time where possible.
2. Use staged rollout/canary with bounded traffic.
3. Observe HPA, scheduler, node autoscaler and dependencies.
4. Stop or roll back if customer SLIs or dependency safety degrade.
5. Preserve change and incident timelines.

### Roll back a failed canary

Return traffic to the known-good version within its capacity. Restore the reviewed HPA policy and workload settings from their respective sources of truth. A Deployment revision rollback does not restore a separate HPA object. Verify effective Pod resources and live endpoints, then compare customer and dependency metrics over the same window as the baseline. Stop if the old version cannot safely handle traffic.

### Verify

1. Sustained successful throughput at target demand.
2. Latency/error SLO compliance.
3. Stable Ready replica count and no capacity-related Pending Pods.
4. Acceptable DB pool wait, Redis latency and storage I/O.
5. Stable autoscaler behavior and approved cloud cost.
6. Document operational ownership and follow-up tests.

**Do not roll back blindly** when schema/data changes or stateful failover make reversal unsafe; obtain application/DBRE approval.

## 19. Final capstone acceptance checklist

- [ ] Cluster and namespace verified; staging safety gates documented.
- [ ] Baseline SLIs, resource usage and dependency metrics captured.
- [ ] Load profile and abort thresholds approved.
- [ ] CPU, memory, network and storage bottlenecks assessed.
- [ ] HPA metrics, scaling behavior and conditions evaluated.
- [ ] VPA recommendation-only sizing reviewed or marked not installed.
- [ ] Cluster Autoscaler/Karpenter provisioning assessed.
- [ ] Pending Pods and readiness issues classified separately.
- [ ] PostgreSQL/Redis/Kafka or other dependency budgets modeled.
- [ ] One-node and one-zone failure headroom calculated.
- [ ] Bounded staging scaling demonstration completed or marked not run.
- [ ] Multi-layer incident tabletop completed.
- [ ] Before/after performance and cost evidence documented.
- [ ] Production rollout and rollback plan reviewed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 20. Cleanup

Use the original session. During a normal run save logs before deleting the client. During an abort prioritize stopping traffic. Verify the resources still belong to this exercise.

```powershell
# Stop on concurrent changes. The identity read and deletion are separate requests.
Confirm-Ch070Namespace
$remaining = kubectl --context $lab -n ch070 get pod load-client --ignore-not-found -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0) { throw "Check client inventory" }
if ($remaining) {
    if (!$clientUid -or $remaining -ne $clientUid) { throw "Confirm client ownership with the staging owner" }
    kubectl --context $lab -n ch070 delete pod/load-client --ignore-not-found '--timeout=60s'
    if ($LASTEXITCODE -ne 0) { throw "Check client termination" }
}
kubectl --context $lab -n ch070 get 'deployments,hpa,services,pods'
```

After preserving HPA events and verifying ownership, remove the controller before its target. Leave the namespace for the staging owner.

```powershell
Confirm-Ch070Namespace
kubectl --context $lab -n ch070 delete hpa/scaling-demo --ignore-not-found '--timeout=60s'
if ($LASTEXITCODE -ne 0) { throw 'Verify HPA deletion' }
kubectl --context $lab -n ch070 delete service/scaling-demo deployment/scaling-demo --ignore-not-found '--cascade=foreground' '--timeout=120s'
if ($LASTEXITCODE -ne 0) { throw 'Check remaining demo resources' }
kubectl --context $lab -n ch070 get 'deployments,hpa,services,pods'
```

Confirm no demo objects remain. Do not delete cluster autoscaler, Karpenter, VPA CRDs, production nodes or monitoring resources.

**Part 14 writing milestone:** Chapters 066–070 drafted. Runtime validation and independent technical review remain pending.

## 21. References

- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Vertical Pod Autoscaler](https://github.com/kubernetes/autoscaler/tree/master/vertical-pod-autoscaler)
- [Cluster Autoscaler](https://github.com/kubernetes/autoscaler/tree/master/cluster-autoscaler)
- [Karpenter Documentation](https://karpenter.sh/docs/)
- [Resource Management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Node-pressure Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes Observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [Deployment rollout and termination](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Service selectors and EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Prometheus histogram functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [k6 dropped iterations](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/)

---

[← Previous · 069](069-cpu-memory-network-and-storage-capacity-planning.md) · [Chapter index](../README.md) · [Next · Chapter 071 — Kubernetes Backup Strategy and RPO/RTO →](071-kubernetes-backup-strategy-and-rpo-rto.md)
