# Chapter 056 — Progressive Delivery Fundamentals: Canary, Blue-Green and Release Risk

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 12:** Progressive Delivery and Advanced Deployment Strategies  
**Chapter:** 056 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Kubernetes Administrators and Release Managers

> **Safety:** Execute rollout experiments only in disposable development or staging environments. Traffic routing, analysis, rollback and resource deletion must be reviewed for your controller, service mesh and ingress versions. Never run failure injection against customer-serving workloads.

## 1. Learning objectives

After completing this chapter, you can:

1. Compare rolling, recreate, canary and blue-green deployment strategies.
2. Explain progressive delivery as a risk-reduction process rather than merely a Kubernetes rollout mechanism.
3. Describe Argo Rollouts architecture, controller ownership and integration with Argo CD.
4. Configure a basic staged canary rollout with manual approval and analysis.
5. Implement blue-green Services, promotion and preview validation.
6. Distinguish replica-weighted canaries from true traffic-weighted canaries.
7. Define release metrics, abort thresholds, rollback and post-release evidence.
8. Troubleshoot common rollout failures using Kubernetes and Argo Rollouts tooling.

## 2. Why progressive delivery matters

Continue from [Chapter 055](../11-environment-promotion-release-governance/055-enterprise-environment-promotion-release-governance-capstone.md). A conventional Deployment updates Pods according to a rollout strategy. Progressive delivery adds deliberate **exposure management** and **automated verification**: release a candidate to a controlled subset of users or traffic, observe health and business metrics, and only then increase exposure.

~~~text
Build + scan + sign -> immutable image digest
                           |
                     GitOps promotion MR
                           |
                       Argo CD sync
                           |
                     Argo Rollouts
                           |
              +------------+------------+
              |                         |
         stable version            candidate version
              |                         |
           baseline             canary / preview
              +------------+------------+
                           |
                   metrics + analysis
                           |
                   promote or abort
~~~

Argo CD is the GitOps reconciliation controller; Argo Rollouts is a separate Kubernetes controller that manages Rollout resources and related ReplicaSets/Services. They are complementary, not interchangeable.

## 3. Strategy comparison

| Strategy | Release exposure | Primary advantage | Main risk |
| --- | --- | --- | --- |
| Recreate | During a Deployment upgrade, old Pods terminate before replacement Pods start | Simple state transition | Downtime likely |
| RollingUpdate | Pods replaced gradually | Built into Deployments | Limited traffic/metric control |
| Canary | Small fraction of replicas or routed traffic receives candidate | Limits blast radius and enables analysis | Routing and metric complexity |
| Blue-green | Stable and preview stacks; Service cutover | Fast switch and pre-cutover testing | Double capacity and session/state risks |
| Feature flags | Feature enabled for selected users | Decouples deploy from feature release | Flag governance and inconsistent behavior |

**Important:** A basic Argo Rollouts canary without a traffic router approximates a requested weight by replica proportions. It cannot guarantee an exact percentage of user requests, particularly with sticky sessions or uneven load. Configured routing weights still allow sampling variation. Traffic-weighted canaries require a supported ingress controller, service mesh or other traffic router.

## 4. Prerequisites and version checks

- A disposable Kubernetes staging cluster and namespace.
- Argo Rollouts controller installed from a version-pinned, supported manifest or Helm chart.
- The matching Argo Rollouts kubectl plugin, if using its plugin commands.
- Argo CD Application and restrictive AppProject, if testing GitOps reconciliation.
- Two real, tested immutable image digests: stable and candidate.
- An HTTP demo app exposing a working readiness endpoint.
- Metrics backend for automated analysis (Prometheus or supported provider).
- Enough capacity to run stable and candidate replicas simultaneously.

Use a dedicated context and two pre-created, empty namespaces named `pd56-canary` and `pd56-bluegreen`. Keep Chapter 051’s Deployment and Services out of both. Confirm the API server and cluster identity against the independent lab inventory. Use a namespace-scoped test identity for changes and ask the lab administrator to verify the controller and CRDs if read access is restricted. The offline examples target Argo Rollouts v1.8.3. Verify support and repeat validation for your installed versions.

Run the following Bash blocks in the same session. Plugin flags follow `kubectl argo rollouts`.

~~~bash
set -eu -o pipefail
read -r -p "Verified disposable context: " ctx
[[ -n "$ctx" && "$ctx" == "$(kubectl config current-context)" ]] || exit 1
k56() { kubectl --context "$ctx" "$@"; }
r56() { kubectl argo rollouts --context "$ctx" "$@"; }
k56 get namespaces pd56-canary pd56-bluegreen
k56 -n argo-rollouts get deploy,pods
k56 get crd rollouts.argoproj.io analysistemplates.argoproj.io analysisruns.argoproj.io
r56 version --short
for ns in pd56-canary pd56-bluegreen; do
  k56 -n "$ns" get rollout,deploy,rs,pods,svc
done
~~~

Stop on an unexpected target, existing workload or missing prerequisite. These labs use direct apply only in unmanaged namespaces. In GitOps mode submit each change via an approved MR and authorized sync instead of applying it yourself. Never run the command blocks as one script.

## 5. Recommended GitOps repository layout

~~~text
gitops/
  apps/pd56/
    base/
      rollout.yaml
      service.yaml
      kustomization.yaml
    overlays/
      canary/
        kustomization.yaml
      bluegreen/
        kustomization.yaml
  analysis/
    http-success-rate.yaml
  argocd/
    pd56.yaml
  runbooks/
    canary-abort.md
    blue-green-rollback.md
  evidence/
    release-template.md
~~~

This layout illustrates GitOps ownership. The direct lab uses standalone files. Render each overlay independently and check the image explicitly because custom resource fields may need Kustomize transformer configuration. Use separate restricted Applications and allow the required namespaced Rollout and AnalysisTemplate kinds only where needed. The [Chapter 051](../11-environment-promotion-release-governance/051-environment-promotion-architecture-release-governance.md) Project is insufficient unchanged.

Treat traffic-routing resources and AnalysisTemplates as privileged release controls. Protect their Git paths with CODEOWNERS, policy validation and independent review.

## 6. Argo Rollouts objects and controller responsibilities

| Object | Role |
| --- | --- |
| Rollout | Defines canary or blue-green strategy and manages ReplicaSets |
| AnalysisTemplate | Reusable metric-based verification policy |
| AnalysisRun | Concrete execution and result of an analysis |
| Experiment | Runs controlled comparative tests |
| Service | Routes stable/active or canary/preview traffic |
| Ingress/service mesh | Optional true weighted traffic routing |
| Argo CD Application | Tracks desired manifests in Git and reconciles them |

The Rollouts controller manages rollout-specific changes such as ReplicaSets and, depending on strategy, Service selectors and routing resources. Do not add unrelated automation that fights those controller-owned fields.

## 7. Lab A — Deploy a basic canary Rollout

**Goal:** use replica-weighted staging with manual pauses and a safe abort path. Replace the image placeholder with a real digest before applying.

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: demo-web
  namespace: pd56-canary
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
      maxSurge: 1
      maxUnavailable: 0
      steps:
        - setWeight: 25
        - pause: {}
        - setWeight: 50
        - pause: {}
        - setWeight: 100
~~~

Save as `canary.yaml`. The repeated digest is synthetic. Use a verified non-root image that supports the security settings, serves /readyz on 8080 and exposes a version endpoint. Save the shared Service as `canary-service.yaml`.

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-web
  namespace: pd56-canary
spec:
  selector:
    app: demo-web
  ports:
    - port: 80
      targetPort: 8080
~~~

~~~bash
r56 lint -f canary.yaml
k56 -n pd56-canary apply --dry-run=server -f canary-service.yaml -f canary.yaml
~~~

Review the rendered objects and admission output before the approved initial install.

~~~bash
k56 -n pd56-canary apply -f canary-service.yaml -f canary.yaml
r56 -n pd56-canary get rollout demo-web
k56 -n pd56-canary get rs,pods -l app=demo-web
k56 -n pd56-canary get endpointslices -l kubernetes.io/service-name=demo-web
~~~

Initial creation skips upgrade steps and establishes the full baseline. Wait for Healthy, four ready stable Pods, matching ready endpoints and a successful version check from an approved in-cluster client at `http://demo-web.pd56-canary.svc/version`. Check that the endpoint really exists on your image. Record the baseline digest and stable ReplicaSet hash.

Change only the image digest in canary.yaml to a second approved version. Repeat lint, server dry-run and review. Apply only the Rollout after approval. At the first pause expect approximately one candidate among four Pods after convergence. At the second expect two. Surge, readiness and termination can affect transient counts. Sample new connections and record observed versions. Pod counts cannot establish exact request shares.

### Manual promotion

Freeze other writers. Confirm the current revision, candidate digest, pause, health, telemetry and approval before each single advance. Stop on unexpected progression or missing evidence. A pause alone provides no identity or approval enforcement.

~~~bash
r56 -n pd56-canary get rollout demo-web
~~~

For one approved step only, run the following command once, then reassess. Never use full promotion to skip checks. Use Lab D for a separate abort exercise.

~~~bash
r56 -n pd56-canary promote demo-web
~~~

**Pass** when both pauses are observed, each advance is authorized and the new stable ReplicaSet serves the approved version.

## 8. Lab B — Blue-green deployment

**Goal:** separate active traffic from preview traffic using two Services.

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-active
  namespace: pd56-bluegreen
spec:
  selector:
    app: demo-web
  ports:
    - port: 80
      targetPort: 8080
---
apiVersion: v1
kind: Service
metadata:
  name: demo-preview
  namespace: pd56-bluegreen
spec:
  selector:
    app: demo-web
  ports:
    - port: 80
      targetPort: 8080
---
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: demo-web
  namespace: pd56-bluegreen
spec:
  replicas: 3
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
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {cpu: 500m, memory: 512Mi}
  strategy:
    blueGreen:
      activeService: demo-active
      previewService: demo-preview
      autoPromotionEnabled: false
      scaleDownDelaySeconds: 60
~~~

Save the three documents as `bluegreen.yaml`. Substitute the verified stable image. Validate the bundle with a server dry-run, review it and install it only after approval.

~~~bash
k56 -n pd56-bluegreen apply --dry-run=server -f bluegreen.yaml
~~~

~~~bash
k56 -n pd56-bluegreen apply -f bluegreen.yaml
r56 -n pd56-bluegreen get rollout demo-web
k56 -n pd56-bluegreen get svc demo-active demo-preview -o yaml
k56 -n pd56-bluegreen get endpointslices,rs,pods
~~~

Wait for the full initial stable revision. Save just the Rollout document as `bg-update.yaml`, change its digest and lint it. Repeat the dry-run and approved apply using only that file to preserve controller-managed Service selectors. Recheck selectors, ReplicaSet hashes and ready endpoints. From an in-cluster test client, request /version on both Services in pd56-bluegreen. Require stable responses on demo-active and candidate responses on demo-preview. Test functionality and data compatibility before authorizing cutover.

~~~bash
r56 -n pd56-bluegreen promote demo-web
~~~

**Pass** when the active selector and fresh requests move to the approved candidate. Record the old ReplicaSet scale-down time. The 60-second delay allows propagation but does not guarantee draining.

**Caution:** Service selector cutover does not instantly terminate existing client connections. DNS, ingress, connection draining and stateful sessions may affect observed behavior. Size the cluster for overlapping stacks.

## 9. Lab C — Add an automated analysis gate

Use a fresh canary update after establishing stable. Require a dedicated lab Prometheus data source with one cluster, one scrape per target and an HTTP counter labelled by namespace, app, revision and status. Map the Pod label `rollouts-pod-template-hash` to the Prometheus label `revision` at scrape time. Verify against the latest ReplicaSet before trusting the query. Use a restricted approved metrics endpoint. The sample URL is for an isolated lab.

Save as `analysis.yaml`. The gate requires at least 100 estimated requests over two minutes and at least 99% HTTP 2xx responses. The count uses extrapolated counter increases. Choose thresholds with service owners.

The two-minute gate requires at least two samples per matching counter series in the range. A new error series with a single sample cannot contribute an increase and could otherwise make the success rate look too high. This minimum cannot detect a completely missing series. Verify target coverage independently. The linked v1.8.3 install manifest supplies the schema examples but references a controller image tagged `latest`. Use an independently reviewed, digest-pinned controller for a live installation.

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: demo-success-rate
  namespace: pd56-canary
spec:
  args:
    - name: hash
  metrics:
    - name: success-rate
      initialDelay: 3m
      interval: 30s
      count: 5
      successCondition: "len(result) == 1 && result[0] >= 0.99 && result[0] <= 1.0"
      failureLimit: 0
      provider:
        prometheus:
          address: http://prometheus.monitoring.svc.cluster.local:9090
          query: |
            (
              sum(increase(http_requests_total{namespace="pd56-canary",app="demo-web",revision="{{args.hash}}",status=~"2[0-9][0-9]"}[2m]))
              /
              (sum(increase(http_requests_total{namespace="pd56-canary",app="demo-web",revision="{{args.hash}}"}[2m])) >= 100)
              and (time() - min(timestamp(http_requests_total{namespace="pd56-canary",app="demo-web",revision="{{args.hash}}"})) <= 45)
              and (min(count_over_time(http_requests_total{namespace="pd56-canary",app="demo-web",revision="{{args.hash}}"}[2m])) >= 2)
              and (time() - min(timestamp(http_requests_total{namespace="pd56-canary",app="demo-web",revision="{{args.hash}}",status=~"2[0-9][0-9]"})) <= 45)
            ) or vector(-1)
~~~

With a 15-second scrape interval, require a visible sample no older than 45 seconds for both the total and 2xx series. The comparison filters out small denominators. An absent numerator or insufficient total volume returns −1. A present 2xx counter with zero increase and enough total traffic returns 0. Both fail. Partial loss of error series can inflate the ratio. The first failed measurement exceeds the zero failure limit. Provider errors have separate retry and error handling. Investigate Error or Inconclusive results and block release. The five windows overlap. They are correlated observations. A historical sample can persist after scraping stops, so verify target availability, scrape freshness, complete status coverage, actual request volume and stable comparison independently before every manual advance.

Replace only `spec.strategy.canary.steps` in Lab A with the following mapping’s steps. The controller supplies the latest ReplicaSet hash. Use a new candidate digest to trigger the update.

~~~yaml
steps:
  - setWeight: 25
  - analysis:
      templates:
        - templateName: demo-success-rate
      args:
        - name: hash
          valueFrom:
            podTemplateHashValue: Latest
  - pause: {}
  - setWeight: 50
  - pause: {}
  - setWeight: 100
~~~

Validate and review the template before installing it, then repeat Lab A’s lint, dry-run and approval for the changed Rollout. Generate controlled traffic throughout the delay and measurements. Keep the manual gates because this analysis runs only at 25%.

~~~bash
k56 -n pd56-canary apply --dry-run=server -f analysis.yaml
~~~

~~~bash
k56 -n pd56-canary apply -f analysis.yaml
~~~

After the approved update, inspect the generated run’s owner, arguments, timestamps and measurements. Choose its actual name from the listing.

~~~bash
k56 -n pd56-canary get analysisruns
read -r -p "Verified AnalysisRun name: " run
[[ "$run" =~ ^[a-z0-9][a-z0-9.-]*$ ]] || exit 1
k56 -n pd56-canary describe analysisrun "$run"
~~~

**Pass** when sufficient healthy traffic reaches the pause and a separate failing or low-volume trial cannot advance. For example, 9,900 successful stable requests plus 100 failed candidate requests give 99% combined success while the candidate has 0% success.

## 10. Traffic-weighted canaries

For configured HTTP traffic splits, integrate Argo Rollouts with a supported traffic router such as a supported Istio release. The controller may manage weighted routing while stable and canary ReplicaSet sizes are controlled independently.

~~~text
Client -> ingress/service mesh
                |
           weighted route
             /       \
          stable     canary
          90%         10%
~~~

**Do not assume** an arbitrary Ingress controller supports the same traffic-routing configuration. Validate the exact Rollouts version, ingress/service-mesh version, Service names, route resources and RBAC before deploying.

When evaluating a canary, consider request count, user cohorts, geographic concentration, sticky sessions, retry amplification and the possibility that a low-traffic candidate cannot produce statistically meaningful metrics.

## 11. Release risk and guardrails

| Guardrail | Why it matters |
| --- | --- |
| Small initial exposure | Limits blast radius |
| Manual pause | Allows human inspection |
| Candidate-specific metrics | Prevents stable traffic masking failures |
| Minimum sample size | Avoids false confidence from sparse data |
| Timeout/failure policy | Prevents indefinite stuck rollouts |
| Immutable image digest | Pins content for separate provenance verification |
| GitOps revert plan | Ensures durable desired-state recovery |
| Database compatibility | Avoids unsafe application rollback |
| Capacity reserve | Supports stable and candidate replicas |
| Change-window approval | Aligns release with operational governance |

## 12. Lab D — Simulate canary failure and abort

1. Deploy a known-good stable revision.
2. Start an approved fault exercise in pd56-canary with a second stateless test revision. Use a controlled readiness fault or an HTTP error response on synthetic traffic.
3. Inspect status, ready endpoints and customer-path probes. Readiness failure can prevent the analysis step from starting.
4. Capture any AnalysisRun decision. A failed inline analysis may already have aborted progression.

~~~bash
r56 -n pd56-canary get rollout demo-web
k56 -n pd56-canary get pods,rs,analysisruns
~~~

Only for the confirmed in-progress fault trial, with other writers frozen and an authorized abort decision, run once if still needed.

~~~bash
r56 -n pd56-canary abort demo-web
~~~

Verify stable capacity, traffic and recovery time. Abort leaves the candidate in desired state and can leave the Rollout Degraded. In GitOps mode revert through a reviewed MR and reconcile the approved revision. In direct mode restore the verified stable manifest after dry-run and review. Confirm Healthy, serving Pod identities and successful requests. A completed promotion requires a separate recovery decision.

**Pass:** stable service remains healthy within the agreed objective, candidate exposure is stopped, and GitOps desired state is restored to an approved digest.

## 13. Lab E — Compare rolling, canary and blue-green

Using separate disposable namespaces, run the same demo application under:

- A standard Kubernetes RollingUpdate Deployment.
- An Argo Rollouts canary with manual pauses.
- An Argo Rollouts blue-green with active/preview Services.

Measure:

| Metric | Rolling | Canary | Blue-green |
| --- | --- | --- | --- |
| Additional peak Pods | Record | Record | Record |
| Time to first candidate exposure | Record | Record | Record |
| Ability to preview before full cutover | Limited | Yes | Yes |
| Manual promotion point | Optional workflow | Yes | Yes |
| Recovery duration | Record | Record | Record |
| Application error rate | Record | Record | Record |

**Pass:** comparison is based on actual observations, not claims of universal zero downtime.

## 14. GitLab and Argo CD integration

A recommended flow is:

1. GitLab builds, scans and publishes an immutable image.
2. A protected GitOps MR changes the Rollout image digest.
3. CI renders and validates the Rollout and analysis resources.
4. Reviewers approve the release and change window.
5. Argo CD syncs the approved Git revision.
6. Argo Rollouts controls canary/blue-green progression.
7. Metrics and health checks determine promotion or abort.
8. Release evidence captures actual digest, analysis and outcomes.

**Ownership rule:** Do not simultaneously let multiple controllers or CI jobs mutate the same Rollout strategy/Service selector fields. Protect Argo Rollouts controller-managed fields from accidental GitOps drift loops by following the documented Argo CD/Rollouts integration guidance for your versions.

## 15. Monitoring and release evidence

Capture:

~~~text
Release ID and change ticket:
Source commit and CI pipeline:
Image digest:
GitOps promotion MR and approvers:
Argo CD Application and sync revision:
Rollout name and strategy:
Stable/candidate ReplicaSet revisions:
Canary step or blue-green cutover time:
Traffic-router configuration (if used):
AnalysisTemplate/AnalysisRun result:
Candidate request count and error rate:
Application latency and smoke tests:
Abort/promotion actor and timestamp:
Recovery time and observed stable digest:
Rollback Git commit:
Evidence location (redacted):
~~~

## 16. Production runbook — canary release

**Preflight:** confirm digest, rollout strategy, controller health, capacity, metrics quality, approved change window and rollback owner.

**Start:** merge approved GitOps MR and sync via authorized workflow. Verify candidate revision, traffic exposure and readiness.

**Observe:** monitor candidate-specific 5xx, P95/P99, saturation, application transactions and AnalysisRun status. Do not promote on missing telemetry.

**Promote:** advance only when minimum sample size, health and approval conditions pass.

**Close:** confirm stable/candidate transition, final digest, desired revision, SLOs and audit evidence.

## 17. Production runbook — failed canary or blue-green cutover

1. Declare incident and freeze further promotions.
2. Record actual candidate digest, traffic weight and error metrics.
3. Check schema and write compatibility before directing traffic to old code. If unsafe, isolate writes and coordinate a forward fix or data recovery with the DBRE.
4. For a compatible in-progress release, use the authorized abort path. After completed cutover plan a reviewed recovery release. Avoid editing controller-owned selectors.
5. If compatible, revert the GitOps image digest/configuration to the approved stable state.
6. Verify application health, observed digest, connections and business transactions.
7. Preserve AnalysisRun, controller logs and GitLab/Argo CD evidence.
8. Record root cause, recovery time and missing guardrail.

## 18. Troubleshooting — twelve scenarios

| # | Symptom | Diagnostic focus | Safe response |
| --- | --- | --- | --- |
| 1 | Rollout CRD not found | Controller/CRD installation | Install pinned supported release |
| 2 | kubectl plugin command unavailable | Plugin installation/version | Use matching plugin or kubectl |
| 3 | Canary stuck at pause | Manual gate or analysis pending | Review approval and metrics |
| 4 | Weight not equal to HTTP percentage | Replica-based canary | Configure supported traffic router |
| 5 | Candidate unhealthy | Image, readiness, resources | Abort and inspect Pod events |
| 6 | AnalysisRun Failed | Low volume or stale samples produced −1 | Verify coverage and volume before retrying |
| 7 | Metrics show success despite errors | Service-wide query masks canary | Add candidate-specific labels |
| 8 | Blue-green preview unreachable | Service selectors/endpoints | Inspect Services and ReplicaSets |
| 9 | Cutover causes session errors | Connection draining/state | Review ingress and app sessions |
| 10 | Abort followed by bad rollout again | GitOps desired state unchanged | Revert Git and reconcile |
| 11 | Rollout consumes too much capacity | Overlapping stable/candidate Pods | Adjust capacity and surge |
| 12 | Argo CD and Rollouts appear to fight | Controller ownership/drift | Review integration and managed fields |

## 19. Rollback and cleanup

For durable recovery, revert the approved GitOps digest and let Argo CD reconcile. A Rollouts abort is an immediate mitigation but is not a replacement for updating the Git source of truth. A blue-green cutover rollback must account for connections, migrations and any state changes after promotion.

Clean up only disposable test namespaces, Rollouts, AnalysisRuns and Services. For Git-managed labs remove desired resources through an approved change with explicit prune review. Before deleting a Rollout, inspect finalizers, Service selector ownership and persistent dependencies. Preserve redacted evidence according to policy.

## 20. Acceptance criteria

- [ ] Differences between rolling, canary and blue-green are understood.
- [ ] Argo Rollouts controller/CRD/plugin versions are validated.
- [ ] Basic canary Rollout starts from a healthy stable revision.
- [ ] Manual pause, promote and abort are exercised.
- [ ] Blue-green active and preview Services are validated.
- [ ] AnalysisRun executes against known-good metrics.
- [ ] Candidate-specific analysis limitations are documented.
- [ ] Replica weighting is not misrepresented as precise traffic routing.
- [ ] GitLab/Argo CD approval and immutable digest traceability are enforced.
- [ ] Failed candidate is aborted and GitOps desired state reverted.
- [ ] Release evidence records actual exposure, health and recovery.
- [ ] Production runbooks and rollback owners are documented.

## 21. Knowledge check

1. What is the difference between replica-weighted and traffic-weighted canaries?
2. Why is a manual pause useful even when metrics are automated?
3. How do active and preview Services behave in blue-green deployments?
4. Why might a service-wide success-rate metric hide a bad canary?
5. Why does aborting a Rollout not guarantee a durable GitOps rollback?
6. What risks remain after switching a blue-green active Service?
7. When is automatic rollback unsafe for a database-backed application?
8. How do GitLab, Argo CD and Argo Rollouts divide responsibilities?

### Answer key

1. Replica proportions approximate exposure. Routers allocate traffic according to rules, with observed variation.
2. Pauses allow independent review of evidence outside automated gates.
3. Active serves stable while preview tests the candidate before promotion.
4. Stable request volume can dominate the combined error rate.
5. Abort changes progression while Git still requests the candidate.
6. Existing connections, session state and incompatible writes can outlive a cutover.
7. Old code may misinterpret new writes or encounter an incompatible schema.
8. GitLab builds and governs changes, Argo CD syncs desired resources and Rollouts manages progression.

## 22. References

- [PromQL comparison and set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)

- [Initial deployment and updates](https://argo-rollouts.readthedocs.io/en/stable/getting-started/)
- [Prometheus metric provider](https://argo-rollouts.readthedocs.io/en/stable/analysis/prometheus/)
- [Prometheus counter functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Rollouts v1.8.3 schemas](https://github.com/argoproj/argo-rollouts/blob/v1.8.3/manifests/install.yaml)

- [Argo Rollouts Documentation](https://argo-rollouts.readthedocs.io/en/stable/)
- [Argo Rollouts Canary Strategy](https://argo-rollouts.readthedocs.io/en/stable/features/canary/)
- [Argo Rollouts Blue-Green Strategy](https://argo-rollouts.readthedocs.io/en/stable/features/bluegreen/)
- [Argo Rollouts Analysis](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)
- [Argo Rollouts Traffic Management](https://argo-rollouts.readthedocs.io/en/stable/features/traffic-management/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)

---

[← Previous · 055](../11-environment-promotion-release-governance/055-enterprise-environment-promotion-release-governance-capstone.md) · [GitOps index](../README.md) · [Next · 057 →](057-argo-rollouts-canary-analysis-traffic-routing-automated-promotion.md)
