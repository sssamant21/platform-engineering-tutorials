# Chapter 057 — Argo Rollouts Canary Analysis, Traffic Routing and Automated Promotion

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 12:** Progressive Delivery and Advanced Deployment Strategies  
**Chapter:** 057 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Release Managers

> **Safety:** All manifests and fault-injection labs target a disposable staging cluster. Example image digests, hostnames and metrics must be replaced and validated. Never use a canary experiment to send faulty responses to real customers.

## 1. Objectives

By the end of this chapter, you can:

1. Design a traffic-weighted canary using Argo Rollouts and a supported ingress or service mesh.
2. Separate stable and canary Services and understand controller ownership.
3. Implement Prometheus-backed AnalysisTemplates and AnalysisRuns.
4. Use success, failure, inconclusive and error outcomes to control rollout progression.
5. Apply minimum-sample, metric freshness, SLO and latency checks.
6. Integrate promotion with GitLab CI/CD, GitOps and Argo CD.
7. Test abort, recovery and stable-digest restoration safely.
8. Produce release evidence and operate troubleshooting runbooks.

## 2. Architecture

Build on [Chapter 056](056-progressive-delivery-fundamentals-canary-blue-green-release-risk.md). This exercise automates intermediate exposure changes and reserves final promotion for an authorized operator.

~~~text
GitLab source pipeline
   -> build, test, scan, sign immutable digest
   -> protected GitOps promotion MR
   -> Argo CD reconciles Rollout manifest
   -> Argo Rollouts controller
      -> stable ReplicaSet + stable Service
      -> canary ReplicaSet + canary Service
      -> supported ingress/service-mesh weighted routing
      -> Prometheus AnalysisRun
         -> success: next step / promote
         -> failure: abort and return traffic to stable
         -> inconclusive: pause / operator investigation
   -> observed digest + SLO + audit evidence
~~~

**Separation of concerns:** Argo CD reconciles desired state from Git. Argo Rollouts orchestrates ReplicaSets, traffic routing and analysis. The routing provider handles request distribution. Prometheus supplies metric observations. A GitLab job that succeeds is not proof of successful traffic migration.

## 3. Key distinctions

| Concept | Meaning | Operational caution |
| --- | --- | --- |
| setWeight | Desired canary exposure | Routed weights are targets. Measure the actual split. |
| setCanaryScale | Explicit canary replica scaling with supported traffic routing | Insufficient replicas can overload candidate |
| pause | Human or timed progression boundary | Indefinite pause requires an owner |
| AnalysisTemplate | Reusable metric definition | Validate query semantics and freshness |
| AnalysisRun | Actual metric evaluation execution | Retain outcome and diagnostic detail |
| failureLimit | Allowed failed measurements before failure | Does not override error/inconclusive handling |
| consecutiveSuccessLimit | Consecutive passing measurements required | Version support and interaction with count must be verified |
| abort | Stop failed rollout and restore stable traffic | Git desired image must still be repaired |

An AnalysisRun may become Successful, Failed, Inconclusive, Error or Running. Treat missing data and provider errors as potentially unsafe, not as implicit success.

## 4. Prerequisites

- Disposable staging Kubernetes cluster with a healthy Argo Rollouts controller and CRDs.
- Matching kubectl Argo Rollouts plugin.
- Argo CD staging Application with appropriately restricted AppProject.
- Prometheus accessible from the Rollouts controller.
- An instrumented test HTTP service exposing request count and latency metrics.
- Two signed/verified immutable image digests: known-good and candidate.
- Istio control plane and approved isolated ingress Gateway for the traffic-weighted lab.
- Sufficient capacity for stable and canary ReplicaSets concurrently.

Use a new, empty namespace `pd57` in an independently verified disposable cluster. Compare the API endpoint and cluster identity with the lab inventory before starting. Run Bash examples in one session. The offline schema examples use Rollouts v1.8.3 and Istio 1.26.2. Check support, installed CRDs, controller permissions and actual provider endpoints before choosing live versions.

~~~bash
set -eu -o pipefail
read -r -p "Verified disposable context: " ctx
[[ -n "$ctx" && "$ctx" == "$(kubectl config current-context)" ]] || exit 1
k57() { kubectl --context "$ctx" -n pd57 "$@"; }
r57() { kubectl argo rollouts --context "$ctx" -n pd57 "$@"; }
r57 version --short
kubectl --context "$ctx" -n argo-rollouts get deploy,pods
kubectl --context "$ctx" get crd rollouts.argoproj.io analysistemplates.argoproj.io analysisruns.argoproj.io virtualservices.networking.istio.io
k57 get rollout,deploy,svc,analysisruns,virtualservices.networking.istio.io
k57 get gateways.networking.istio.io demo-gateway
~~~

Stop on missing prerequisites, conflicting workloads or unknown ownership. Have an administrator verify restricted reads if needed. Use a dedicated Argo CD Application with a scoped AppProject for the namespaced resources below. Keep CRDs, Gateway and monitoring installation under platform control.

## 5. Safe repository structure

~~~text
gitops/
  apps/pd57/
    base/
      rollout.yaml
      services.yaml
      analysis-template.yaml
      virtualservice.yaml
    overlays/
      staging/kustomization.yaml
  policies/
    progressive-delivery.rego
  runbooks/
    canary-abort.md
    telemetry-failure.md
  evidence/
    canary-release-template.md
~~~

Protect traffic-routing manifests, AnalysisTemplates, Argo CD Applications and rollout parameters with required review. Do not allow a release bot to modify both policy and release digest without independent approval.

## 6. Instrumentation contract

Use one cluster, one scrape per Pod every 15 seconds, and a stateless test image serving /readyz and /version on port 8080. Map the Pod label `rollouts-pod-template-hash` to `revision` during discovery. Keep namespace, app and revision on both metrics. Confirm the values on the live target and compare the revision with the generated AnalysisRun argument.

~~~text
http_requests_total{namespace="pd57",app="demo-web",revision="abc123",status="200"}
http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="abc123",le="0.5"}
http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="abc123",le="+Inf"}
~~~

The example hash is illustrative. Count each completed synthetic request once in the counter and classic histogram. Include multiple finite buckets around the latency objective. Exclude probes, scrapes and unrelated traffic. Verify ingress failures separately because requests lost before reaching the app may never increment its counters. Check expected Pod coverage against discovery, ready endpoints and independent ingress totals. Missing targets can leave only healthy series behind.

## 7. Canary traffic routing with Istio

This example assumes Istio is installed, sidecar or ambient traffic interception is correctly configured, and the Rollouts controller has permissions to modify the referenced VirtualService.

### Stable and canary Services

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-stable
  namespace: pd57
spec:
  selector:
    app: demo-web
  ports:
    - name: http
      port: 80
      targetPort: 8080
---
apiVersion: v1
kind: Service
metadata:
  name: demo-canary
  namespace: pd57
spec:
  selector:
    app: demo-web
  ports:
    - name: http
      port: 80
      targetPort: 8080
~~~

The Rollouts controller adjusts Service selectors to stable and canary ReplicaSets. Do not hard-code ReplicaSet hashes or independently mutate controller-managed selectors.

### Istio VirtualService

~~~yaml
apiVersion: networking.istio.io/v1
kind: VirtualService
metadata:
  name: demo-web
  namespace: pd57
spec:
  hosts:
    - demo-web.example.test
  gateways:
    - demo-gateway
  http:
    - name: primary
      route:
        - destination:
            host: demo-stable
          weight: 100
        - destination:
            host: demo-canary
          weight: 0
~~~

This host-level routing example uses same-namespace Service names and no subset DestinationRule. The referenced Istio Gateway must exist in pd57, allow the test host and accept only isolated synthetic traffic. The host must resolve through the test ingress. The controller manages weights for the named route. Verify the precise VirtualService schema against the installed Istio version.

## 8. Canary Rollout manifest

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: demo-web
  namespace: pd57
spec:
  replicas: 4
  revisionHistoryLimit: 3
  selector:
    matchLabels:
      app: demo-web
  template:
    metadata:
      labels:
        app: demo-web
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: web
          image: registry.example.internal/demo/web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /readyz
              port: 8080
            periodSeconds: 5
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
  strategy:
    canary:
      stableService: demo-stable
      canaryService: demo-canary
      trafficRouting:
        istio:
          virtualService:
            name: demo-web
            routes:
              - primary
      maxSurge: 1
      maxUnavailable: 0
      steps:
        - setWeight: 5
        - analysis:
            templates:
              - templateName: demo-canary-success
            args:
              - name: hash
                valueFrom:
                  podTemplateHashValue: Latest
        - setWeight: 20
        - analysis:
            templates:
              - templateName: demo-canary-success
            args:
              - name: hash
                valueFrom:
                  podTemplateHashValue: Latest
        - setWeight: 50
        - analysis:
            templates:
              - templateName: demo-canary-success
            args:
              - name: hash
                valueFrom:
                  podTemplateHashValue: Latest
        - pause: {}
        - setWeight: 100
~~~

The synthetic digest is for linting only. Supply a verified non-root image compatible with read-only storage. Install the dependencies first. Initial creation establishes the full stable baseline and skips upgrade steps. Change only the approved image for each subsequent trial. The controller pauses at 50% after the third successful inline analysis. Verify traffic and SLOs again after full promotion. There is no post-promotion analysis in this manifest.

## 9. Prometheus AnalysisTemplate

Each inline analysis step creates a separate run. The Latest argument binds queries to the candidate hash. Adopt team-approved thresholds after baseline testing. This isolated example uses at least 100 estimated requests per two-minute window, at least 99% HTTP 2xx responses and at least 95% of observations at or below 500 ms. Replace the sample address with the approved internal endpoint.

The two-minute gate requires at least two samples per matching counter series in the range. A new error series with a single sample cannot contribute an increase and could otherwise make the success rate look too high. This minimum cannot detect a completely missing series. Verify target coverage independently. For classic histograms, apply the same minimum to both the 500 ms and total buckets.

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: demo-canary-success
  namespace: pd57
spec:
  args:
    - name: hash
  metrics:
    - name: candidate-success-rate
      initialDelay: 3m
      interval: 30s
      count: 5
      failureLimit: 0
      successCondition: "len(result) == 1 && result[0] >= 0.99 && result[0] <= 1.0"
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc.cluster.local:9090
          query: |
            (
              sum(increase(http_requests_total{namespace="pd57",app="demo-web",revision="{{args.hash}}",status=~"2[0-9][0-9]"}[2m]))
              /
              (sum(increase(http_requests_total{namespace="pd57",app="demo-web",revision="{{args.hash}}"}[2m])) >= 100)
              and (time() - min(timestamp(http_requests_total{namespace="pd57",app="demo-web",revision="{{args.hash}}"})) <= 45)
              and (min(count_over_time(http_requests_total{namespace="pd57",app="demo-web",revision="{{args.hash}}"}[2m])) >= 2)
              and (time() - min(timestamp(http_requests_total{namespace="pd57",app="demo-web",revision="{{args.hash}}",status=~"2[0-9][0-9]"})) <= 45)
            ) or vector(-1)
    - name: candidate-latency-slo
      initialDelay: 3m
      interval: 30s
      count: 5
      failureLimit: 0
      successCondition: "len(result) == 1 && result[0] >= 0.95 && result[0] <= 1.0"
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc.cluster.local:9090
          query: |
            (
              sum(increase(http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="{{args.hash}}",le="0.5"}[2m]))
              /
              (sum(increase(http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="{{args.hash}}",le="+Inf"}[2m])) >= 100)
              and (time() - min(timestamp(http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="{{args.hash}}",le="+Inf"})) <= 45)
              and (min(count_over_time(http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="{{args.hash}}",le="+Inf"}[2m])) >= 2)
              and (time() - min(timestamp(http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="{{args.hash}}",le="0.5"})) <= 45)
              and (min(count_over_time(http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="{{args.hash}}",le="0.5"}[2m])) >= 2)
            ) or vector(-1)
~~~

All aggregations produce an unlabelled result. Filtering comparisons remove low volume or stale observations and the fallback yields −1 for an empty result. A measured zero also fails. The age check tests the oldest visible sample timestamp across matching series. It cannot detect every vanished series or a freshly scraped exporter serving cached data. Monitor target completeness, clocks and upstream freshness independently, and stop exposure if coverage is uncertain.

A false success condition alone counts as a failed measurement. With zero failures allowed, the first such result fails that metric. Provider errors follow separate error handling. Both metrics must succeed. The first evaluation follows a three-minute delay, then four more at 30-second intervals for a healthy run. The windows overlap. Budget about five minutes per gate plus readiness, routing and controller delays. Maintain an independent stop procedure throughout.

## 10. Metric design: volume, errors and latency

The 5% and 20% stages can advance automatically. If policy requires human review at either weight, insert an indefinite pause after its analysis and test the revised sequence. The 50% pause is the last manual gate. After the 100% step, verify full-load behavior separately because this example has no inline analysis at that weight.

At 5% weight and 20 requests per second, the expected candidate volume in two minutes is 120 requests. Actual volume varies. At 5 requests per second it is only 30. Increase isolated test load within the approved capacity budget or redesign the window before starting. Prometheus increase extrapolates counter changes, so this is an estimate.

### Diagnostic queries

Replace `abc123` with the verified hash in Prometheus. The first query computes the fraction outside 2xx with sufficient traffic. The second estimates P95 in seconds from classic histogram buckets. A P95 estimate depends on bucket layout. The automated latency gate directly checks the cumulative fraction at 0.5 seconds.

~~~promql
1 - (
  sum(increase(http_requests_total{namespace="pd57",app="demo-web",revision="abc123",status=~"2[0-9][0-9]"}[2m]))
  /
  (sum(increase(http_requests_total{namespace="pd57",app="demo-web",revision="abc123"}[2m])) >= 100)
)
~~~

~~~promql
histogram_quantile(0.95,
  sum by (le) (
    rate(http_request_duration_seconds_bucket{namespace="pd57",app="demo-web",revision="abc123"}[2m])
  )
)
~~~

Treat absent, nonfinite or stale results as insufficient evidence. Check raw status counts if the entire 2xx series is missing. Repeat for stable using its own hash and compare similar cohorts.

## 11. AnalysisRun outcomes and safety policy

| Result | Meaning | Release action |
| --- | --- | --- |
| Successful | Required metric conditions satisfied | Proceed to next step |
| Failed | Metric failure threshold reached | Abort candidate rollout |
| Inconclusive | No definitive outcome | Pause for operator decision |
| Error | Provider/query/controller error | Block promotion and verify inline abort and stable recovery |
| Running | Analysis not finished | Wait; do not promote early |

Set timeouts and escalation owners. Never treat Prometheus unavailability as a reason to silently skip an SLO gate.

## 12. Lab A — Verify controller, CRDs and metrics

1. Confirm controller and CRDs are healthy. Use an isolated instrumented fixture for preflight or the stable baseline in Lab B before attempting an upgrade.
2. Confirm test service produces request/latency metrics.
3. Execute the candidate-specific PromQL in Prometheus.
4. Verify expected time series and sample volume.
5. Stop synthetic traffic and wait beyond the rate window. Verify insufficient volume even if counters remain exposed.
6. Record the chosen missing-data behavior.

~~~bash
k57 get analysistemplates,rollouts,analysisruns
~~~

**Pass:** metric queries are grounded in real series and failure/missing-data behavior is documented.

## 13. Lab B — Traffic-weighted canary

1. Save the two Services together as `services.yaml`, then the VirtualService, Rollout and template as `virtualservice.yaml`, `rollout.yaml` and `analysis-template.yaml`. Replace the fixture image. Validate from a clean rendered snapshot in the verified session.

~~~bash
r57 lint -f rollout.yaml
k57 apply --dry-run=server -f services.yaml -f virtualservice.yaml -f analysis-template.yaml -f rollout.yaml
~~~

2. Through approved GitOps changes, reconcile the Services, VirtualService and template before the Rollout. Keep ingress traffic off until the controller sets selectors. Verify four healthy stable Pods and ready stable endpoints. Complete Lab A before increasing exposure.
3. Start bounded synthetic requests through the actual Gateway using the approved TLS hostname and test client. Record returned versions, timeouts and errors. Direct Service requests bypass the weighted route.
4. Approve the new digest and authorization window for the entire automatic sequence. Reconcile the reviewed revision. Observe each weight, the generated run hash, results and endpoint membership. Stop on drift, missing targets or a breached SLO.
5. At 50% use Lab E for the final decision. Record service behavior after promotion and confirm the controller settles on the new stable revision. Steady-state routing may return to 100% stable with the new Pods behind that Service.

~~~bash
k57 get virtualservices.networking.istio.io demo-web -o yaml
k57 get svc demo-stable demo-canary -o yaml
k57 get endpointslices,rs,pods
r57 get rollout demo-web
k57 get analysisruns
~~~

**Pass:** requested routing weights change as expected and test traffic is distributed approximately according to policy. Measure actual exposure instead of assuming a perfect split.

## 14. Lab C — Automated failure and abort

1. Establish a healthy stable image.
2. Start an approved stateless fault trial. Return HTTP 500 for synthetic candidate requests while keeping readiness healthy.
3. Generate sufficient requests during the first analysis window. Compare ingress and application counts to distinguish failure from insufficient volume.
4. Observe AnalysisRun failure.
5. Verify the Rollout aborts and stable routing is restored.
6. Revert the GitOps image digest to the known-good revision.
7. Validate the running image and smoke tests.

~~~bash
k57 get analysisruns
read -r -p "Verified run name from this trial: " run
[[ "$run" =~ ^[a-z0-9][a-z0-9.-]*$ ]] || exit 1
k57 describe analysisrun "$run"
r57 get rollout demo-web
k57 get virtualservices.networking.istio.io demo-web -o yaml
~~~

**Pass:** failure is detected, candidate exposure stops, and GitOps desired state is corrected. Record detection time and recovery time.

## 15. Lab D — Missing telemetry / inconclusive analysis

1. Use a disposable metrics query with a deliberately nonexistent candidate label.
2. Start a test analysis against the missing series.
3. Expect −1 and Failed for a successful query with no matching series. Separately test provider failure. To exercise Inconclusive in an isolated template copy, define both success and failure conditions with a gap and feed a result in that gap until the configured inconclusive limit is exceeded.
4. Confirm the release does not automatically promote on missing evidence.
5. Restore the real metric query and re-run analysis.

**Pass:** the release is held safely, operators can diagnose the missing telemetry, and no silent fail-open path exists.

## 16. Lab E — Manual promotion and approval boundary

1. Continue the healthy Lab B trial or start another approved digest update.
2. Confirm staging approval and the merged revision.
3. Pause the canary at the configured manual step.
4. Confirm approval and release evidence are complete.
5. Promote the Rollout only with the authorized staging operator identity.
6. Confirm final stable revision, observed image digest and SLOs.

Verify an unauthorized identity lacks promotion rights in the disposable environment. Use a controlled negative test with an inert fixture. Freeze concurrent writers and recheck the exact Rollout UID, generation, candidate digest, successful runs and authorized window just before advancing. If review was delayed, require current telemetry again. Never use full promotion to bypass steps.

~~~bash
r57 promote demo-web
r57 get rollout demo-web
~~~

**Pass:** manual promotion is denied for unauthorized actors and succeeds only after approved evidence is available.

## 17. Lab F — Capacity and overload testing

In a disposable environment:

1. Record baseline stable Pod CPU/memory and response time.
2. Start at 5% and record actual ready candidate replicas.
3. Generate representative synthetic traffic.
4. Observe whether candidate saturation differs from stable.
5. Adjust replica count or setCanaryScale under reviewed configuration.
6. If using explicit scaling, restore weight-based scaling with `setCanaryScale: {matchTrafficWeight: true}` before raising weight. Repeat and record candidate-specific latency and errors.

**Pass:** the team understands that low traffic weight does not guarantee low per-Pod load if the candidate has too few replicas.

## 18. GitLab CI/CD and GitOps promotion workflow

A release pipeline should:

1. Build once, test, scan, sign and publish an immutable digest.
2. Open a GitOps MR changing only the intended Rollout image digest.
3. Run manifest/schema/policy validation.
4. Require approvals and check the effective release window.
5. Merge protected GitOps state.
6. Allow Argo CD to reconcile the approved revision.
7. Observe Rollouts steps and AnalysisRuns.
8. Promote only when analysis and authorization pass.
9. Archive actual routing weights, observed digest and SLO results.
10. Revert GitOps desired state after abort when necessary.

A GitLab manual job cannot stop an already running Rollout. Check policy at sync and promotion and provide a stop control for a freeze during automatic steps. Scope any Argo CD diff exceptions to controller-owned route weights and Service hash selectors on these exact objects. Test both comparison and sync behavior, including whether the installation requires `RespectIgnoreDifferences=true`. Never suppress the destination hosts or whole strategy.

## 19. Production release evidence

~~~text
Change ID:
Source commit:
Image digest:
GitOps MR and approvers:
GitOps commit:
Argo CD Application and revision:
Rollout name:
Stable/canary ReplicaSet hashes:
Traffic router and VirtualService route:
Requested and observed canary exposure:
AnalysisTemplate version:
AnalysisRun ID and result:
Candidate request count:
Candidate 5xx rate:
Candidate P95 latency:
Stable baseline:
Promotion/abort actor and time:
Observed final image digest:
Rollback Git commit:
Recovery duration:
Audit archive reference:
~~~

Retain redacted evidence in an approved, access-controlled archive. Do not store service-mesh credentials, API tokens or customer payloads.

## 20. Production runbook — canary release

**Preflight:** confirm stable baseline, candidate digest, controller health, route ownership, Prometheus query validity, sample volume, capacity and rollback plan.

**Execute:** merge the approved GitOps MR and confirm Argo CD sync. Watch the candidate ReplicaSet and traffic route.

**Analyze:** evaluate candidate-specific errors, P95/P99 latency, saturation, business transaction success and AnalysisRun outcome.

**Promote:** advance only when analysis succeeds and approval policy is satisfied.

**Close:** confirm final revision, observed image, service health and evidence retention.

## 21. Production runbook — failed analysis

1. Stop additional promotions.
2. Record current traffic weights, candidate digest and AnalysisRun status.
3. Distinguish actual application failure from missing/bad telemetry.
4. For stateful systems assess compatibility before starting any automatic rollback workflow. For the stateless lab confirm whether abort already occurred. If impact continues, invoke the authorized incident procedure.
5. Revert the GitOps desired digest to a reviewed known-good version.
6. Confirm stable traffic routing, application health and observed digest.
7. Preserve metrics, controller logs, GitLab and Argo CD evidence.
8. Correct the underlying metric or application defect before retry.

## 22. Troubleshooting — twelve scenarios

| # | Symptom | Likely cause | Response |
| --- | --- | --- | --- |
| 1 | VirtualService weight never changes | Router integration or RBAC | Verify Rollout trafficRouting and controller permissions |
| 2 | Canary receives no requests | Gateway/host/routing mismatch | Trace ingress and Service endpoints |
| 3 | Observed traffic differs from weight | Low sample size/sticky sessions | Measure sufficient requests and cohorts |
| 4 | AnalysisRun Error | Prometheus unreachable/query invalid | Repair provider and hold release |
| 5 | AnalysisRun Inconclusive | Neither condition met | Review conditions and measurements |
| 6 | Canary failures hidden | Stable+canary metrics combined | Add candidate-specific selectors |
| 7 | Candidate P95 spikes | Too few replicas/CPU throttling | Inspect capacity and scale |
| 8 | Rollout stuck at pause | Manual approval or analysis pending | Review policy and ownership |
| 9 | Rollout repeatedly fails after abort | Git desired digest unchanged | Revert GitOps and reconcile |
| 10 | Argo CD OutOfSync during rollout | Controller-managed fields/drift | Review integration and diff configuration |
| 11 | Promotion occurred during freeze | Gate not at effective boundary | Enforce protected merge/sync |
| 12 | Analysis succeeds on stale metrics | Query freshness/traffic labels | Add freshness and minimum-volume checks |

## 23. Rollback and cleanup

Aborting an Argo Rollouts canary is an immediate mitigation, not a permanent GitOps revert. Restore the approved stable digest in Git, merge through the correct workflow, reconcile, and verify actual running image and application health.

Delete only disposable staging resources. Inspect Services, VirtualServices, finalizers and controller ownership before cleanup. Do not remove shared Istio gateways or Prometheus installations.

## 24. Acceptance criteria

- [ ] Argo Rollouts, Istio and Prometheus compatibility verified.
- [ ] Stable and canary Services route to correct ReplicaSets.
- [ ] Traffic weights are controlled by Argo Rollouts.
- [ ] Candidate-specific metrics exist and are validated.
- [ ] Minimum traffic/sample and metric freshness policies defined.
- [ ] Successful analysis advances a healthy canary.
- [ ] Failed analysis aborts a faulty canary.
- [ ] Missing telemetry cannot silently approve promotion.
- [ ] Manual approval boundary is tested with unauthorized identity.
- [ ] GitOps desired state is restored after abort.
- [ ] Capacity testing identifies candidate saturation risk.
- [ ] Release evidence includes routing, analysis and actual digest.
- [ ] Runbooks have an owner and measurable recovery objective.

## 25. Knowledge check

1. Why can replica weighting differ from HTTP traffic weighting?
2. Which component changes Istio VirtualService weights?
3. What happens when candidate-specific Prometheus labels do not exist?
4. Why must a success-rate gate also consider minimum request volume?
5. What distinguishes Failed from Inconclusive analysis?
6. Why does abort not guarantee a durable rollback?
7. How can a small canary percentage still overload the candidate?
8. What evidence is needed before promoting a canary to 100%?

### Answer key

1. Connection reuse, readiness and request imbalance affect per-Pod traffic.
2. Rollouts updates route weights and Istio distributes requests.
3. The sample gate returns −1 on an empty query and fails.
4. A few successful requests can hide a high underlying failure rate.
5. Failed exceeds the failure budget. Inconclusive needs investigation when evidence does not decide the outcome.
6. Git still contains the candidate digest.
7. Compare total traffic times actual candidate share divided by ready candidate replicas with tested per-Pod capacity.
8. Verify identity, routing, fresh and complete telemetry, SLOs, recovery readiness and current approval.

## 26. References

- [PromQL comparison and set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)

- [Argo Rollouts Canary Strategy](https://argo-rollouts.readthedocs.io/en/stable/features/canary/)
- [Argo Rollouts Traffic Management](https://argo-rollouts.readthedocs.io/en/stable/features/traffic-management/)
- [Argo Rollouts Istio Integration](https://argo-rollouts.readthedocs.io/en/stable/features/traffic-management/istio/)
- [Argo Rollouts Analysis](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)
- [Prometheus provider](https://argo-rollouts.readthedocs.io/en/stable/analysis/prometheus/)
- [Prometheus functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Istio VirtualService](https://istio.io/latest/docs/reference/config/networking/virtual-service/)
- [Argo CD sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Prometheus Querying](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Istio Traffic Management](https://istio.io/latest/docs/concepts/traffic-management/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)

---

[← Previous · 056](056-progressive-delivery-fundamentals-canary-blue-green-release-risk.md) · [GitOps index](../README.md) · [Next · 058 →](058-blue-green-deployment-preview-validation-zero-downtime-cutover-operations.md)
