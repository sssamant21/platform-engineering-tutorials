# Chapter 060 — Enterprise Progressive Delivery and Automated Recovery Capstone

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 12:** Progressive Delivery and Advanced Deployment Strategies  
**Chapter:** 060 / 100 — Part 12 Capstone  
**Audience:** Platform Engineers, SREs, DevSecOps, Release Managers and Application Engineers

> **Safety:** All executable labs use isolated staging or production-simulation systems, synthetic traffic and disposable data. Do not run failure injection or uncontrolled traffic cutovers against customer workloads. A deployment rollback cannot undo database writes or external side effects.

## 1. Mission and learning objectives

Build and validate a governed progressive-delivery platform that can:

1. Build, scan, sign and promote a single immutable application artifact.
2. Deploy through Argo CD while Argo Rollouts controls release exposure.
3. Run traffic-weighted canaries with candidate-specific Prometheus analysis.
4. Execute blue-green preview validation and authorized cutover.
5. Control runtime feature exposure with deterministic cohorts and kill switches.
6. Detect unhealthy releases and abort without blindly reverting stateful changes.
7. Restore GitOps desired state and verify actual running digests.
8. Produce auditable evidence, SLO measurements and recovery acceptance results.

**Chapters integrated:** [056](056-progressive-delivery-fundamentals-canary-blue-green-release-risk.md) fundamentals, [057](057-argo-rollouts-canary-analysis-traffic-routing-automated-promotion.md) traffic routing and analysis, [058](058-blue-green-deployment-preview-validation-zero-downtime-cutover-operations.md) blue-green cutover, [059](059-feature-flags-experimentation-progressive-release-observability.md) feature flags and experimentation.

## 2. Architecture

~~~text
Source MR -> GitLab CI test/scan/sign -> OCI immutable digest
                         |
                 GitOps promotion MR
                         |
               Protected branch + approvals
                         |
                       Argo CD
                         |
                  Argo Rollouts
                  /           \
             stable RS      candidate RS
                  \           /
                Istio traffic routing
                         |
              Synthetic / test requests
                         |
              Prometheus + AnalysisRun
                         |
             +-----------+------------+
             |                        |
         pass/approve             fail/inconclusive
             |                        |
         promote                 hold / abort
             |                        |
        feature flag ramp       GitOps revert or
             |                  approved roll-forward
         SLO validation                |
             +-----------+------------+
                         |
                   evidence archive
~~~

Argo CD reconciles Git; Argo Rollouts manages progressive exposure and controller-owned routing; the flag provider governs runtime behavior; monitoring verifies actual user-facing outcomes. Do not give multiple controllers write ownership over the same Service selector or traffic weights.

## 3. Capstone prerequisites

| Component | Minimum staging requirement |
| --- | --- |
| Kubernetes | Disposable cluster/namespaces, adequate headroom |
| Argo Rollouts | Healthy controller, CRDs and matching kubectl plugin |
| Argo CD | Test Application and scoped AppProject |
| GitLab | Protected GitOps branch, reviewers, CI runners |
| Registry | Two or more verifiable immutable image digests |
| Istio | Supported traffic-routing installation for canary exercise |
| Prometheus | Candidate/stable error, latency and volume metrics |
| Feature flags | Staging provider or test adapter with audit and kill switch |
| Observability | Logs, events, dashboards, synthetic smoke tests |
| Data safety | Stateless demo plus database migration tabletop |

Use two empty, pre-created namespaces in one independently verified lab cluster. Give each its own Argo CD Application and restricted AppProject. Match each Application name to its destination namespace. Check the API endpoint, cluster identity, source repository and destination against the lab inventory. In one Bash session run these read-only checks.

~~~bash
set -eu -o pipefail
read -r -p "Verified disposable context: " ctx
[[ -n "$ctx" && "$ctx" == "$(kubectl config current-context)" ]] || exit 1
k60() { kubectl --context "$ctx" "$@"; }
r60() { kubectl argo rollouts --context "$ctx" "$@"; }
r60 version --short
k60 -n argo-rollouts get deploy,pods
k60 get crd rollouts.argoproj.io analysistemplates.argoproj.io analysisruns.argoproj.io virtualservices.networking.istio.io
for ns in pd60-canary pd60-bluegreen; do
  k60 -n "$ns" get rollouts,svc,analysisruns,pods
done
k60 -n pd60-canary get gateways.networking.istio.io demo-gateway
~~~

Stop on unknown ownership or conflicting workloads. Ask the platform administrator to verify restricted reads if necessary. The offline examples target Rollouts v1.8.3 and Istio 1.26.2 schemas. Verify support for your installed versions. Use a dedicated test Gateway allowing only synthetic clients and the host `pd60.example.test`.

## 4. Repository design

~~~text
capstone/
  source/
    ci/               # build, verification and proposal scripts
    app/
    tests/
    Dockerfile
    .gitlab-ci.yml
  gitops/
    apps/demo-web/
      canary/
        rollout.yaml
        stable-canary-services.yaml
        virtualservice.yaml
        analysis-template.yaml
      bluegreen/
        rollout.yaml
        active-preview-services.yaml
        analysis.yaml
      overlays/staging/
      overlays/prod-sim/
    argocd/
    policies/
    changes/
  flags/
    staging.json
    experiment-plan.md
  runbooks/
    canary-abort.md
    bluegreen-recovery.md
    feature-kill-switch.md
  evidence/
    capstone-template.md
~~~

Treat source and GitOps as separate projects. Each Application renders only its strategy directory. Both Rollouts are named `demo-web` and isolated by namespace. The flag example is provider data stored outside the Kubernetes manifests. Use reviewed GitOps changes throughout. Preserve controller ownership of the Service hash selectors and Istio weights during sync.

## 5. Artifact and change-control contract

Record:

~~~text
Release ID:
Source SHA and GitLab pipeline:
Immutable OCI image digest:
Signature/provenance/SBOM reference:
GitOps MR and approvers:
Approved environment and change window:
Argo CD Application and target revision:
Stable and candidate digest:
Release strategy:
Rollback owner:
Database compatibility:
SLO thresholds and sample-size policy:
Evidence retention location:
~~~

A mutable image tag is not acceptable proof of artifact identity. The GitOps MR must change the approved digest, not rebuild a different artifact for each environment.

Protected Git merge and Argo CD sync authorization are distinct boundaries. A GitLab manual job does not automatically prevent Argo CD auto-sync after merge.

## 6. GitLab CI/CD skeleton

This example is an integration skeleton. Internal build/sign/verification scripts and approved pinned CI images must be supplied.

~~~yaml
stages: [test, build, verify, propose]

.protected_release:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'

unit_tests:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
  stage: test
  image: python:3.12-slim
  script:
    - python -m pip install -r requirements.txt
    - python -m pytest -q

build_image:
  extends: .protected_release
  stage: build
  image: registry.example.internal/ci/secure-builder:PINNED_VERSION
  script:
    - ./ci/build-image.sh
  artifacts:
    paths: [release.env]
    reports:
      dotenv: release.env
    expire_in: 7 days

verify_release:
  extends: .protected_release
  stage: verify
  image: registry.example.internal/ci/security-tools:PINNED_VERSION
  needs:
    - job: build_image
      artifacts: true
  script:
    - ./ci/verify-digest.sh
    - ./ci/validate-manifests.sh
  artifacts:
    paths: [verification.json]
    expire_in: 7 days

propose_staging:
  extends: .protected_release
  stage: propose
  image: registry.example.internal/ci/gitlab-client:PINNED_VERSION
  resource_group: staging-promotion
  needs:
    - job: build_image
      artifacts: true
    - job: verify_release
      artifacts: true
  script:
    - ./ci/propose-promotion.sh staging release.env verification.json
~~~

Pin all images by approved digest before enabling jobs. The verification scripts must fetch the exact reviewed GitOps base, render the proposed change and bind verification.json to the pipeline, source SHA, target, base SHA and verified digest. Revalidate that binding before opening an MR and again at merge. Parse the metadata file as data. Never source it as shell code. Keep MR tests credential-free and restrict the proposal bot to proposals. The dotenv artifact must contain only non-secret metadata. Never export registry passwords, GitLab tokens, signing keys or kubeconfigs as artifacts. Resource groups serialize jobs within their scope, but do not replace cross-project promotion ordering and stale-revision checks.

## 7. Release safety controls

| Control | Enforcement point | Validation |
| --- | --- | --- |
| Artifact signature/digest | CI verification and admission | Reject unknown digest |
| Protected production overlay | GitLab branch/MR rules | Unauthorized merge denied |
| AppProject destination | Argo CD | Unauthorized cluster/namespace denied |
| Traffic route ownership | Rollouts controller and RBAC | Manual mutation denied |
| Metrics gate | AnalysisRun and release policy | Bad candidate aborts |
| Flag activation | Feature provider RBAC | Unauthorized targeting denied |
| Emergency change | Approved release exception | Time-bound, audited |
| Data compatibility | DBRE/application review | Unsafe rollback prohibited |

A successful CI job or Argo CD Healthy status alone does not prove an application is safe for customers.

## 8. Canary Rollout reference

Save the following as `stable-canary-services.yaml`, `virtualservice.yaml` and `rollout.yaml` in the canary directory. Use Chapter 057’s Gateway and instrumentation prerequisites with the new namespace and hostname. The image digest is synthetic in both strategies. Use the same verified non-root app supporting /healthz, /readyz and /api/version with read-only storage. Install dependencies through reviewed changes before the Rollout. Establish stable before changing only the digest.

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-stable
  namespace: pd60-canary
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
  namespace: pd60-canary
spec:
  selector:
    app: demo-web
  ports:
    - name: http
      port: 80
      targetPort: 8080
~~~

~~~yaml
apiVersion: networking.istio.io/v1
kind: VirtualService
metadata:
  name: demo-web
  namespace: pd60-canary
spec:
  hosts:
    - pd60.example.test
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

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: demo-web
  namespace: pd60-canary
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

The 5% and 20% stages can advance automatically. If policy requires human review at either weight, insert an indefinite pause after its analysis and test the revised sequence. The 50% pause is the last manual gate. After the 100% step, verify full-load behavior separately because this example has no inline analysis at that weight.

The first installation skips upgrade steps. On an update, every weight increase through 50% is followed by inline analysis. At 50% a successful result leads to a manual pause. Verify actual exposure through the Gateway and repeat service checks after full promotion.

## 9. Candidate-specific Prometheus analysis

Save as `analysis-template.yaml`. Configure one scrape per target every 15 seconds. Map the Rollouts Pod hash to revision. Collect HTTP counters and a classic duration histogram in seconds. Use the approved internal Prometheus address.

The two-minute gate requires at least two samples per matching counter series in the range. A new error series with a single sample cannot contribute an increase and could otherwise make the success rate look too high. This minimum cannot detect a completely missing series. Verify target coverage independently. For classic histograms, apply the same minimum to both the 500 ms and total buckets.

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: demo-canary-success
  namespace: pd60-canary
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
              sum(increase(http_requests_total{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",status=~"2[0-9][0-9]"}[2m]))
              /
              (sum(increase(http_requests_total{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}"}[2m])) >= 100)
              and (time() - min(timestamp(http_requests_total{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}"})) <= 45)
              and (min(count_over_time(http_requests_total{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}"}[2m])) >= 2)
              and (time() - min(timestamp(http_requests_total{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",status=~"2[0-9][0-9]"})) <= 45)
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
              sum(increase(http_request_duration_seconds_bucket{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",le="0.5"}[2m]))
              /
              (sum(increase(http_request_duration_seconds_bucket{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",le="+Inf"}[2m])) >= 100)
              and (time() - min(timestamp(http_request_duration_seconds_bucket{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",le="+Inf"})) <= 45)
              and (min(count_over_time(http_request_duration_seconds_bucket{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",le="+Inf"}[2m])) >= 2)
              and (time() - min(timestamp(http_request_duration_seconds_bucket{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",le="0.5"})) <= 45)
              and (min(count_over_time(http_request_duration_seconds_bucket{namespace="pd60-canary",app="demo-web",revision="{{args.hash}}",le="0.5"}[2m])) >= 2)
            ) or vector(-1)
~~~

The example requires at least 100 estimated observations per two-minute window, 99% HTTP 2xx and 95% of requests within 500 ms. Missing matches or insufficient volume produce −1. Visible samples older than 45 seconds fail the age check. Each gate takes roughly five minutes when healthy. At 5% exposure, 20 requests per second gives about 120 candidate requests per window. Confirm capacity before generating traffic.

Check scrape coverage, client failures, comparable stable metrics and business SLOs independently. Timestamp checks cannot detect all missing targets. The first failed measurement fails its metric. Provider errors follow separate handling. Stop on any ambiguous evidence and verify actual routing after an abort.

## 10. Blue-green reference

Save as `active-preview-services.yaml`, `rollout.yaml` and `analysis.yaml` in the bluegreen directory. Use the synthetic client and instrumentation contract from Chapter 058 with namespace pd60-bluegreen. Map the two Service paths to preview and active, and verify actual serving Pod hashes.

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-active
  namespace: pd60-bluegreen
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
  name: demo-preview
  namespace: pd60-bluegreen
spec:
  selector:
    app: demo-web
  ports:
    - name: http
      port: 80
      targetPort: 8080
~~~

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: demo-web
  namespace: pd60-bluegreen
spec:
  replicas: 3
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
      terminationGracePeriodSeconds: 60
      containers:
        - name: web
          image: registry.example.internal/demo/web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          ports:
            - name: http
              containerPort: 8080
          startupProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 2
            failureThreshold: 30
          readinessProbe:
            httpGet:
              path: /readyz
              port: http
            periodSeconds: 5
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
  strategy:
    blueGreen:
      activeService: demo-active
      previewService: demo-preview
      autoPromotionEnabled: false
      prePromotionAnalysis:
        templates:
          - templateName: demo-phase-analysis
        args:
          - name: hash
            valueFrom:
              podTemplateHashValue: Latest
          - name: traffic
            value: preview
      postPromotionAnalysis:
        templates:
          - templateName: demo-phase-analysis
        args:
          - name: hash
            valueFrom:
              podTemplateHashValue: Latest
          - name: traffic
            value: active
~~~

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: demo-phase-analysis
  namespace: pd60-bluegreen
spec:
  args:
    - name: hash
    - name: traffic
  metrics:
    - name: phase-success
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
              sum(increase(http_requests_total{namespace="pd60-bluegreen",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}",status=~"2[0-9][0-9]"}[2m]))
              /
              (sum(increase(http_requests_total{namespace="pd60-bluegreen",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}"}[2m])) >= 100)
              and (time() - min(timestamp(http_requests_total{namespace="pd60-bluegreen",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}",status=~"2[0-9][0-9]"})) <= 45)
              and (time() - min(timestamp(http_requests_total{namespace="pd60-bluegreen",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}"})) <= 45)
              and (min(count_over_time(http_requests_total{namespace="pd60-bluegreen",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}"}[2m])) >= 2)
            ) or vector(-1)
~~~

Require fresh total and 2xx samples separately for each phase. Run synthetic traffic through both Services before the upgrade and through post-promotion analysis. Pre-promotion success leads to a manual pause. After cutover the active path must pass before declaring the new revision stable. Leave the explicit scale-down delay unset to avoid cancelling the analysis prematurely. A failed or errored post-promotion run can switch traffic back. Require compatible writes before permitting this behavior. Measure connection continuity independently.

## 11. Feature-flag contract

Validate the following historical fixture with [Chapter 059](059-feature-flags-experimentation-progressive-release-observability.md)’s staging validator. Expect rejection because the expiry has passed. For a positive trial obtain a reviewed future UTC expiry and begin with zero eligibility. This file targets a provider adapter and must stay out of Kubernetes sync.

~~~json
{
  "name": "new-search",
  "environment": "staging",
  "owner": "search-platform",
  "assignmentId": "new-search-v1",
  "keyReference": "secret-manager://staging/assignment-v1",
  "defaultEnabled": false,
  "enabledBps": 500,
  "prerequisite": "search-v2-api-healthy",
  "expiresAt": "2026-11-30T00:00:00Z",
  "killSwitchEnabled": false
}
~~~

Use the [Chapter 059](059-feature-flags-experimentation-progressive-release-observability.md) assignment function with a fixed key version and stable pseudonymous identifier. The fixture illustrates 500 basis points (5%). Check authorization first. Enforce the kill switch, expiry, prerequisites and provider fallback before applying eligibility. A kill switch should disable new exposures after propagation. It cannot reverse writes or queued actions. Keep identity data out of Prometheus labels.

## 12. Observability and SLO gates

| Metric | Canary | Blue-green | Feature flag |
| --- | --- | --- | --- |
| Observed digest | Stable/candidate | Active/preview | Application revision |
| 5xx rate | Candidate-specific | Preview then active | Control/treatment |
| P95/P99 | Candidate versus stable | Preview then active | Variant-specific |
| Request volume | Minimum sample | Preview test and active load | Exposure count |
| Readiness | Candidate ReplicaSet | Active/preview Pods | Dependency health |
| Business metric | Canary transactions | Post-cutover success | Experiment outcome |
| Missing data | Hold/abort | Deny promotion | Pause ramp |
| Rollback action | Abort + Git revert | Cutover recovery + Git revert | Kill switch; possibly code rollback |

Record metric labels, units, time windows, expected baseline and owners. Low-traffic experiments need explicit inconclusive handling.

## 13. Lab A — Platform readiness and baseline

1. Verify Argo CD, Rollouts, Istio, Prometheus and registry connectivity.
2. Verify controller and CRD versions are compatible.
3. Deploy a healthy stable digest to both staging namespaces.
4. Run synthetic requests and capture errors, P95/P99 and capacity.
5. Confirm unauthorized users cannot mutate routing resources.

~~~bash
for ns in pd60-canary pd60-bluegreen; do
  k60 -n "$ns" get rollouts,svc,pods,rs,endpointslices,analysisruns
  r60 -n "$ns" get rollout demo-web
done
~~~

Match the approved merge to the applied Argo CD revision, Rollout UID, ReplicaSet and ready Pod owner chain. Resolve runtime image IDs to the verified digest, including the platform-specific manifest for a multi-platform index. Check synthetic responses and ready endpoints. An image string in a template alone is insufficient.

**Pass:** baseline is healthy and the exact stable digest is recorded.

## 14. Lab B — Traffic-weighted canary

1. Validate stable/canary Services and Istio VirtualService.
2. Prepare a staging GitOps MR with the reviewed candidate digest.
3. Begin bounded synthetic traffic before reconciliation and maintain it throughout the trial.
4. Merge and sync with approval. Observe 5%, 20% and 50% steps and compare actual distribution.
5. Verify candidate-specific metrics and AnalysisRun outcome.
6. Promote after authorized approval.

~~~bash
r60 -n pd60-canary get rollout demo-web
k60 -n pd60-canary get virtualservices.networking.istio.io demo-web -o yaml
k60 -n pd60-canary get analysisruns,svc,endpointslices
~~~

At the verified 50% pause recheck all three successful runs, candidate identity, window and authorization. Freeze concurrent changes. Only then may the authorized operator run `r60 -n pd60-canary promote demo-web` once. Verify final stable identity and actual service health.

**Pass:** routing follows reviewed steps, analysis is grounded in actual candidate metrics and final digest is verified.

## 15. Lab C — Faulty canary and automated abort

1. Establish known-good stable revision.
2. Start a separate stateless trial with a fresh digest and a controlled HTTP 500 fault for candidate synthetic traffic. Keep readiness healthy.
3. Generate synthetic traffic until analysis has sufficient samples.
4. Verify the candidate error threshold is exceeded.
5. Observe failed AnalysisRun and aborted Rollout.
6. Revert GitOps to the approved stable digest.
7. Confirm stable routing and service recovery.

~~~bash
k60 -n pd60-canary get analysisruns
r60 -n pd60-canary get rollout demo-web
k60 -n pd60-canary get virtualservices.networking.istio.io demo-web -o yaml
~~~

Preserve the controller decision before manual intervention. If automation fails, protect the lab using the approved incident procedure and mark automated recovery failed. Measure detection and sustained restoration separately from the Git repair time.

**Pass:** faulty candidate exposure stops, desired GitOps state is repaired and recovery time is measured.

## 16. Lab D — Blue-green preview and manual cutover

1. Confirm the blue-green baseline from Lab A and start both synthetic traffic streams.
2. Update to a second immutable candidate digest.
3. Confirm preview Service routes to candidate while active stays stable.
4. Run preview smoke tests and pre-promotion analysis.
5. Require independent staging approval.
6. Promote and observe active Service selector.
7. Verify running digest, latency and business tests.

~~~bash
k60 -n pd60-bluegreen get svc demo-active demo-preview -o yaml
r60 -n pd60-bluegreen get rollout demo-web
k60 -n pd60-bluegreen get analysisruns,endpointslices
~~~

Use the inspection commands before and after the change. Once the preview analysis succeeds, recheck the paused revision, owner approval, freeze state and time window. Only then run `r60 -n pd60-bluegreen promote demo-web` once. Confirm active analysis succeeds and new connections reach the approved revision. Repeat with a separate active-only synthetic fault and verify automatic reversal, followed by GitOps repair.

**Pass:** active traffic changes only after authorization and preview validation.

## 17. Lab E — Connection-draining regression

1. Generate long-lived synthetic connections and steady request load.
2. Record connection resets and response latency.
3. Perform an authorized blue-green cutover.
4. Observe EndpointSlice updates and old ReplicaSet lifetime.
5. Compare drain settings with termination grace period.
6. Tune and retest.

**Pass:** cutover interruption rate is measured and documented; zero downtime is not asserted without evidence.

## 18. Lab F — Progressive feature activation

1. Deploy application code with feature disabled.
2. Enable for synthetic allowlist only.
3. Increase eligible cohorts to 100, 500 and 1,000 basis points in separate approved changes.
4. Verify stable deterministic assignment.
5. Compare control/treatment errors, latency and business success.
6. Record approval and actual exposure at every step.

**Pass:** each ramp is evidence-based, and missing telemetry pauses the rollout.

## 19. Lab G — Kill switch versus deployment rollback

1. Inject a staging-only feature defect.
2. Detect treatment error regression.
3. Activate authorized kill switch and measure propagation.
4. Confirm new evaluations are disabled.
5. Separately simulate a code defect not controlled by the flag.
6. Check compatibility and persistent effects before directing work back to older code.
7. Abort only an in-progress compatible rollout when needed. After completion use an approved recovery release. Verify serving identity and data integrity.

**Pass:** operators select the appropriate mitigation for each defect class.

## 20. Lab H — Missing telemetry and inconclusive analysis

1. Intentionally use a nonexistent candidate metric label in a disposable AnalysisTemplate.
2. Start a candidate rollout and observe the AnalysisRun.
3. Expect a failed measurement on −1. For a separate inconclusive exercise use [Chapter 057](057-argo-rollouts-canary-analysis-traffic-routing-automated-promotion.md) Lab D with a deliberately undecided condition. Verify neither trial promotes.
4. Repair instrumentation and re-run the test.
5. Record timeout and escalation policy.

**Pass:** the system fails safely and surfaces missing telemetry.

## 21. Lab I — Stateful rollback tabletop

**Scenario:** candidate application writes a schema incompatible with the stable version.

1. Identify the first incompatible write.
2. Determine whether traffic rollback would cause data corruption.
3. Check database backups/PITR, RPO and RTO.
4. Design expand-and-contract or compatible roll-forward.
5. Account for CDC, consumers, queues and external effects.
6. Produce a DBRE-approved recovery decision.

**Pass:** the team does not blindly revert an incompatible data change.

## 22. Lab J — Governance, recovery and evidence drill

1. Use a normal test identity and inert disposable targets. Attempt an unauthorized production-simulation GitOps merge.
2. Attempt unauthorized Rollouts promotion.
3. Attempt direct modification of controller-owned routing fields.
4. Verify each action is denied at its effective boundary.
5. Simulate a failed release and perform approved recovery.
6. Archive redacted metrics, revision/digest, approvals and recovery timing.

**Pass:** enforcement and evidence are independently verifiable, not merely documented.

## 23. Ten troubleshooting scenarios

| # | Symptom | Investigation | Safe recovery |
| --- | --- | --- | --- |
| 1 | Canary weight never changes | Istio route/RBAC/controller | Fix routing integration |
| 2 | Analysis says success but canary fails | Aggregated metrics | Use candidate-specific series |
| 3 | Analysis is Inconclusive | Undecided analysis conditions | Hold and investigate |
| 4 | Candidate overload at 5% | Too few candidate replicas | Scale and retest |
| 5 | Blue-green preview unreachable | Service selectors/readiness | Inspect endpoints and ReplicaSets |
| 6 | 5xx spike during cutover | Connection draining | Tune shutdown and proxy behavior |
| 7 | Flag disable not propagated | SDK cache/provider outage | Verify revision and fallback |
| 8 | Rollout reintroduces bad image | Git desired state unchanged | Revert GitOps and reconcile |
| 9 | Rollback breaks database reads | Incompatible migration | DBRE-led roll-forward/recovery |
| 10 | Unauthorized release succeeds | Wrong approval boundary | Protect Git merge and runtime RBAC |

## 24. Production runbook — governed progressive release

**Preflight:** verify artifact digest/signature, protected GitOps MR, approvers, change window, metrics, sample-size policy, capacity, database compatibility and rollback owner.

**Start:** merge approved GitOps revision and reconcile Argo CD. Observe Argo Rollouts candidate, route and analysis.

**Progress:** advance canary weight or blue-green promotion only after valid analysis and authorization. Ramp feature exposure independently after deployment health is established.

**Observe:** monitor candidate/active errors, P95/P99, saturation, business transactions, sample ratios and flag provider health.

**Close:** confirm final running digest, healthy service, expected feature state, evidence archive and release-owner sign-off.

## 25. Production runbook — automated failure and recovery

1. Declare incident and freeze further promotions.
2. Record Git revision, stable/candidate digests, traffic weights and AnalysisRun.
3. Identify whether failure is code, configuration, traffic routing, telemetry, feature or stateful.
4. Confirm old code and flag-off behavior remain compatible with current writes. If unsafe, contain writes and coordinate recovery with the DBRE.
5. Inspect automatic actions and actual traffic. Use authorized mitigation only if compatible and still needed.
6. Revert GitOps to approved digest or roll forward with reviewed fix.
7. Verify observed workload digest, traffic route, smoke tests and SLO recovery.
8. Preserve evidence and document root cause and prevention work.

Do not equate an Argo Rollouts abort or a flag disable with permanent GitOps or data rollback.

## 26. Production runbook — progressive-delivery controller outage

1. Determine whether existing application traffic is healthy.
2. Inspect Argo Rollouts controller health, leader election, CRDs and permissions.
3. Preserve Rollout/AnalysisRun state and logs.
4. Avoid direct edits to managed Service selectors unless following an approved emergency runbook.
5. Assume reconciliation may resume immediately. Isolate a canary scope or establish safe controls across all managed applications before restart.
6. Restore the controller from a tested pinned version and configuration.
7. Confirm traffic weights, ReplicaSet health and audit events.

## 27. Evidence template

~~~text
Capstone ID and change ticket:
Source commit / CI pipeline:
Signed image digest and SBOM:
GitOps MR, reviewers and commit:
Argo CD Application and revision:
Rollout strategy and stable/candidate ReplicaSets:
Traffic router and actual weights:
AnalysisTemplate/AnalysisRun IDs and outcomes:
Candidate/active request count, errors and P95/P99:
Blue-green preview test and cutover timestamp:
Feature flag config revision and cohort exposure:
Kill switch state and actor:
Database compatibility decision:
Failure injection and mitigation:
Observed final running digest:
Recovery duration versus RTO:
Evidence archive location:
Reviewer and follow-up owner:
~~~

## 28. Scored acceptance assessment

| Domain | Points | Required evidence |
| --- | ---: | --- |
| Immutable artifact, CI and GitOps governance | 15 | Signed digest, protected promotion MR |
| Canary routing and analysis | 20 | Actual weights and candidate-specific metrics |
| Blue-green preview and cutover | 15 | Active/preview proof, drain measurements |
| Feature flags and experiment safety | 15 | Deterministic cohorts and kill switch |
| Automated failure detection and recovery | 20 | Abort, GitOps revert and measured recovery |
| Observability and audit evidence | 10 | SLO dashboard, revision/digest correlation |
| Runbooks and operational ownership | 5 | Reviewed procedures and contacts |
| **Total** | **100** | |

**Pass:** at least **85/100** plus every critical control: no unauthorized promotion, no unverified artifact, no fail-open missing telemetry, no unsafe stateful rollback, and a demonstrated known-good recovery. Numeric score cannot override a critical failure.

### Offline scoring exercise

Use this helper on independently reviewed evidence. Points follow the table order. A missing critical decision blocks acceptance. The function cannot verify evidence authenticity or authorize deployment.

~~~python
def assess(points, controls):
    limits = (15, 20, 15, 15, 20, 10, 5)
    required = {"authorized", "verified_artifact", "missing_data_blocked",
                "safe_reversal", "recovery_demonstrated"}
    if type(points) not in (list, tuple) or len(points) != len(limits):
        raise ValueError("seven domain scores required")
    if any(type(p) is not int or not 0 <= p <= limit
           for p, limit in zip(points, limits)):
        raise ValueError("invalid domain score")
    if type(controls) is not dict or set(controls) != required:
        return "BLOCKED"
    if any(controls[key] is not True for key in required):
        return "BLOCKED"
    return "PASS" if sum(points) >= 85 else "FAIL"
~~~

Test 85 and 84 points with all controls confirmed. Then remove recovery evidence from a 100-point submission and require BLOCKED. Keep all live checklist items open until demonstrated.

## 29. Final acceptance checklist

- [ ] One immutable artifact is promoted through protected GitOps.
- [ ] Argo CD and Argo Rollouts responsibilities are separated.
- [ ] Canary routing weights and actual exposure are measured.
- [ ] Candidate-specific Prometheus analysis is validated.
- [ ] Failed and inconclusive analyses do not silently promote.
- [ ] Blue-green preview and authorized cutover are exercised.
- [ ] Connection-draining impact and capacity are measured.
- [ ] Feature cohorts are deterministic and privacy-conscious.
- [ ] Kill switch is tested and propagation measured.
- [ ] Failed candidate is aborted and GitOps desired state restored.
- [ ] Stateful rollback safety and RPO/RTO are reviewed.
- [ ] Unauthorized changes are denied and audited.
- [ ] Ten labs have pass/fail results and owners.
- [ ] Release evidence and recovery runbooks are complete.
- [ ] Platform, security and release owners sign off.

## 30. Knowledge check

1. Why do Argo CD and Argo Rollouts have separate responsibilities?
2. What is the difference between replica and traffic weighting?
3. Why must analysis isolate the candidate revision?
4. Why can a blue-green preview pass while cutover fails?
5. What is the effect of sticky sessions and connection draining?
6. Why is feature assignment different from actual exposure?
7. Why does a kill switch not reverse committed data writes?
8. What is the correct recovery after an Argo Rollouts abort under GitOps?
9. Why must missing telemetry fail safely?
10. Which evidence proves that the approved digest actually ran?

### Answer key

1. Argo CD reconciles Git. Rollouts manages progression and traffic changes.
2. Pod proportions approximate exposure while a router selects destinations.
3. Stable traffic can conceal a failing candidate.
4. Preview may miss load, sessions and write patterns.
5. Existing connections can outlive selector changes and skew traffic observations.
6. Assignment selects an arm. Exposure records delivered behavior.
7. A runtime switch has no transaction history to undo prior effects.
8. Verify actual traffic, repair Git through review and check the resulting service and data.
9. Missing observations can conceal failures. Stop progression and restore evidence.
10. Correlate signed digest, applied commit, serving Pod ownership, runtime image IDs and verified registry metadata.

## 31. References

- [PromQL sample counts and counter increases](https://prometheus.io/docs/prometheus/latest/querying/functions/)

- [PromQL comparison and set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)

- [Argo Rollouts Canary](https://argo-rollouts.readthedocs.io/en/stable/features/canary/)
- [Argo Rollouts Blue-Green](https://argo-rollouts.readthedocs.io/en/stable/features/bluegreen/)
- [Argo Rollouts Analysis](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)
- [Argo Rollouts Istio Integration](https://argo-rollouts.readthedocs.io/en/stable/features/traffic-management/istio/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [OpenFeature Specification](https://openfeature.dev/specification/)
- [Prometheus Querying](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [GitLab Protected Branches](https://docs.gitlab.com/user/project/repository/branches/protected/)

---

**Chapter 060 complete — Part 12 complete (Chapters 056–060).**

---

[← Previous · 059](059-feature-flags-experimentation-progressive-release-observability.md) · [GitOps index](../README.md) · [Next · 061 →](../13-secrets-policy-workload-identity/061-gitops-secrets-management-external-secrets-workload-identity-fundamentals.md)
