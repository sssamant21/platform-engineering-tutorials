# Chapter 058 — Blue-Green Deployment, Preview Validation and Zero-Downtime Cutover Operations

**Part 12 — Progressive Delivery and Advanced Deployment Strategies | Chapter 058 / 100**

> All commands are for disposable staging environments. Zero downtime is an objective, not a guarantee. Cutover can disrupt connections, sessions, database compatibility, and external side effects.

## Objectives

Continue from [Chapter 057](057-argo-rollouts-canary-analysis-traffic-routing-automated-promotion.md). Implement Argo Rollouts blue-green delivery with active and preview Services, manual promotion, pre/post-promotion analysis, GitOps change control, connection draining, failure simulation, evidence collection, and recovery runbooks.

## Architecture

~~~text
GitLab build -> immutable image digest -> reviewed GitOps MR
  -> Argo CD -> Argo Rollouts
       |               |
   stable ReplicaSet  candidate ReplicaSet
       |               |
   active Service     preview Service
       |               |
  customer traffic    pre-release validation
                     /
          approved promotion
                |
       active Service cutover
                |
       SLO checks + audit evidence
~~~

Argo CD reconciles Git; Argo Rollouts manages ReplicaSets and Service selectors. Avoid competing writers for controller-managed fields.

## Strategy comparison

| Dimension | Blue-green | Canary |
| --- | --- | --- |
| Exposure | Preview endpoint before cutover | Gradual traffic share |
| Promotion | Switch active Service | Increase canary weight |
| Capacity | Often two overlapping stacks | Depends on scale and router |
| Validation | Preview tests and post-cutover SLO | Candidate metrics at partial exposure |
| Rollback | Restore known-good active revision | Abort candidate and restore stable |

Preview tests cannot fully reproduce real customer load, sessions or state mutations.

## Prerequisites and validation

Use an empty `pd58` namespace in an independently verified disposable cluster, a dedicated restricted Argo CD Application and AppProject, matching Rollouts CRDs, controller and plugin, Prometheus, and two approved immutable images. The offline reference is Rollouts v1.8.3. Confirm the installed version’s behavior before deploying. Compare cluster identity and API endpoint with the lab inventory. Run operator Bash blocks in one session.

~~~bash
set -eu -o pipefail
read -r -p "Verified disposable context: " ctx
[[ -n "$ctx" && "$ctx" == "$(kubectl config current-context)" ]] || exit 1
k58() { kubectl --context "$ctx" -n pd58 "$@"; }
r58() { kubectl argo rollouts --context "$ctx" -n pd58 "$@"; }
r58 version --short
kubectl --context "$ctx" -n argo-rollouts get deploy,pods
kubectl --context "$ctx" get crd rollouts.argoproj.io analysistemplates.argoproj.io analysisruns.argoproj.io
k58 get rollout,deploy,svc,pods,analysisruns
~~~

Stop on conflicts or missing prerequisites. Have the administrator confirm restricted reads as needed. Use a stateless app with a numeric non-root user, read-only filesystem support, HTTP on 8080, and the three endpoints below. Isolate preview access to approved test clients and disable real external writes, queue consumption and scheduled work. A Service selector alone cannot prevent side effects. Only use automatic traffic reversal where both versions can safely process all writes and sessions.

## Repository layout

~~~text
gitops/apps/pd58/base/
  rollout.yaml
  services.yaml
  analysis.yaml
  kustomization.yaml
gitops/apps/pd58/overlays/staging/
gitops/apps/pd58/overlays/prod-sim/
gitops/runbooks/blue-green-release.md
gitops/runbooks/blue-green-rollback.md
gitops/evidence/release-template.md
~~~

Protect Rollout strategies, AnalysisTemplates, Services and production overlays with independent review.

## Active and preview Services

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-active
  namespace: pd58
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
  namespace: pd58
spec:
  selector:
    app: demo-web
  ports:
    - name: http
      port: 80
      targetPort: 8080
~~~

The initial selectors are bootstrap values. Argo Rollouts updates them to select stable and preview ReplicaSets. Do not commit ReplicaSet hashes or continually overwrite controller-managed selectors.

## Blue-green Rollout

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: demo-web
  namespace: pd58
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

The digest is synthetic. Replace it in the rendered manifest with a verified image. Initial creation establishes the full stable baseline. Use a new digest for the upgrade trial. A normal update runs preview analysis before the manual pause. Promotion changes the active selector and starts post-promotion analysis. The new revision becomes stable after that analysis succeeds. A fast rollback to a retained revision can skip steps. Check the actual run history.

Leave `scaleDownDelaySeconds` unset in this example. With post-promotion analysis configured, Rollouts holds the old stack through analysis with a minimum delay of 30 seconds. An explicit delay can cancel a running analysis at scale-down. The five measurements below take about five minutes including warm-up. Do not assume the old stack will remain available indefinitely.

## Preview analysis and health gates

Use a trusted synthetic probe or gateway counter with one observation per completed request. Label the destination Service path as `preview` or `active` and map the responding Pod’s `rollouts-pod-template-hash` to `revision`. Verify both independently against EndpointSlices and Pod UIDs. Rollouts supplies the Latest hash argument but does not create these metric labels. Keep synthetic traffic flowing through both Services before the update and through final verification. Account separately for timeouts and failures with no responding Pod.

Save as `analysis.yaml`. The example assumes a dedicated cluster data source, 15-second scrapes and the approved Prometheus address. Substitute your actual endpoint. Confirm labels, counter coverage and sample freshness before relying on the gate.

The two-minute gate requires at least two samples per matching counter series in the range. A new error series with a single sample cannot contribute an increase and could otherwise make the success rate look too high. This minimum cannot detect a completely missing series. Verify target coverage independently.

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AnalysisTemplate
metadata:
  name: demo-phase-analysis
  namespace: pd58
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
              sum(increase(http_requests_total{namespace="pd58",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}",status=~"2[0-9][0-9]"}[2m]))
              /
              (sum(increase(http_requests_total{namespace="pd58",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}"}[2m])) >= 100)
              and (time() - min(timestamp(http_requests_total{namespace="pd58",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}",status=~"2[0-9][0-9]"})) <= 45)
              and (time() - min(timestamp(http_requests_total{namespace="pd58",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}"})) <= 45)
              and (min(count_over_time(http_requests_total{namespace="pd58",app="demo-web",revision="{{args.hash}}",traffic="{{args.traffic}}"}[2m])) >= 2)
            ) or vector(-1)
~~~

The two age checks cover all responses and the 2xx subset separately. A historical 2xx increase can remain in the range after that series disappears from the instant vector. Each overlapping window requires at least 100 estimated requests and 99% 2xx. The first failed measurement fails the metric. Missing matches, insufficient volume or visible samples older than 45 seconds yield −1. Scrape timestamps alone cannot expose all missing targets, cached metrics or requests lost before the app. Monitor target completeness and client-side failures independently. Block promotion on incomplete evidence, provider errors or inconclusive results. Post-promotion Failed or Error can automatically switch traffic back. Verify the actual routing outcome immediately.

### Version and readiness checks

Run this Bash block in a separate approved in-cluster test client with curl, Python 3 and cluster DNS. Each image must expose a unique build identifier as JSON, for example `{"version":"build-42"}`. Use the signed release record to map versions to digests. Use separate connections for fresh routing observations.

~~~bash
set -eu -o pipefail
check58() {
  local service=$1 expected=$2 path base file code
  case "$service" in demo-active|demo-preview) ;; *) return 1 ;; esac
  [[ -n "$expected" ]] || return 1
  base="http://$service.pd58.svc"
  file=$(mktemp) || return 1
  for path in healthz readyz api/version; do
    code=$(curl --silent --show-error --max-time 5 --output "$file" \
      --write-out '%{http_code}' "$base/$path") || { rm -f "$file"; return 1; }
    [[ "$code" == 200 ]] || { rm -f "$file"; return 1; }
  done
  if ! python3 - "$file" "$expected" <<'PYVERSION'
import json
import sys
from pathlib import Path

def unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Repeated build response key")
    return fields

doc = json.loads(Path(sys.argv[1]).read_bytes(), object_pairs_hook=unique)
if not isinstance(doc, dict) or doc.get("version") != sys.argv[2]:
    raise SystemExit("Unexpected build")
PYVERSION
  then
    rm -f "$file"
    return 1
  fi
  rm -f "$file"
}
read -r -p "Expected active build: " active
read -r -p "Expected preview build: " preview
check58 demo-active "$active"
check58 demo-preview "$preview"
~~~

Require a single JSON object with an unambiguous version field. Before cutover expect stable on active and candidate on preview. After successful cutover expect candidate on both. Repeat across ready endpoints and correlate with serving Pod owner references and runtime image IDs. The version string alone cannot prove artifact identity. Inspect both runs with the operator session.

~~~bash
k58 get analysisruns
read -r -p "Verified AnalysisRun name: " run
[[ "$run" =~ ^[a-z0-9][a-z0-9.-]*$ ]] || exit 1
k58 describe analysisrun "$run"
~~~

Match each run to the Rollout UID, phase, hash and traffic argument. Capture measurement timestamps, status and error details. Review latency, dependency health, sessions and business behavior in addition to the automated success rate.

## Cutover, draining and capacity

Changing the active Service selector does not instantly close existing TCP connections. Kubernetes EndpointSlice propagation, ingress caches, keep-alive/HTTP2, WebSockets, terminationGracePeriodSeconds and application SIGTERM handling all matter.

Recommended safeguards:

- Accurate readiness/startup probes.
- Graceful shutdown that stops accepting new work before exit.
- A scale-down delay and termination grace period matched to measured drain time.
- Ingress and load-balancer drain settings aligned with application behavior.
- Explicit handling of sticky sessions, WebSockets and background consumers.
- Sufficient node headroom for both revisions.

For this manifest, three old and three new Pods request 600m CPU and 768Mi memory in total. Their combined limits are 3 CPU and 3Gi. Add sidecars, terminating Pods, additional retained revisions and failure-domain reserve. The 60-second grace period begins during Pod termination and includes preStop execution if configured. It is separate from the old ReplicaSet retention interval.

Larger example: 6 stable + 6 preview Pods at 500m CPU and 1Gi memory each require **6 vCPU and 12Gi memory** of application requests, before sidecars, system reservations and headroom.

## GitLab and Argo CD integration

1. Build, test, scan and sign one immutable image.
2. Open a protected GitOps promotion MR changing the Rollout digest.
3. Validate rendered manifests, policy, approvals and change window.
4. Merge only at the effective deployment boundary.
5. Argo CD reconciles the approved candidate revision.
6. Argo Rollouts exposes the preview Service and runs analysis.
7. Authorized operator promotes the Rollout after validation.
8. Verify the active Service and post-cutover SLOs.
9. Archive release evidence and retain rollback digest.

A GitLab manual job cannot stop Argo CD auto-sync after merge. Enforce authorization at sync and again at promotion. Scope drift exceptions to the controller-managed hash key on these two Services. Validate both diff and sync behavior without masking the application selector. Keep unrelated writers frozen throughout.

## Seven hands-on labs

### Lab A — Establish a stable active revision

From the reviewed rendered directory validate the exact three files. The first contains both Services. Use server dry-run with a lab identity authorized for that operation. No direct apply is needed in this GitOps lab.

~~~bash
r58 lint -f rollout.yaml
k58 apply --dry-run=server -f services.yaml -f analysis.yaml -f rollout.yaml
~~~

Reconcile the Services and template through approved GitOps changes before the Rollout. Confirm the applied commit and wait for three ready stable Pods with matching endpoints. Record stable digest, hash and version.

~~~bash
r58 get rollout demo-web
k58 get svc,endpointslices,rs,pods
~~~

**Pass:** the active Service routes to the known-good revision.

### Lab B — Preview candidate without customer cutover

Start bounded synthetic traffic and reconcile a reviewed change to the image digest alone. Follow the preview checks above. Verify that active remains stable while preview changes. Wait for successful pre-promotion analysis and the blue-green pause.

~~~bash
k58 get svc demo-active demo-preview -o yaml
k58 get endpointslices,rs,pods,analysisruns
r58 get rollout demo-web
~~~

**Pass:** candidate validated in preview; stable still active.

### Lab C — Authorized manual promotion

Recheck the exact Rollout UID, generation, candidate digest, successful preview run, fresh service metrics, approval, current window and freeze state. Stop on drift. Use the authorized operator once at the verified pause. Avoid full promotion because it skips gates.

~~~bash
r58 promote demo-web
r58 get rollout demo-web
k58 get svc demo-active -o yaml
k58 get endpointslices,analysisruns
~~~

Repeat the reads until post-promotion analysis succeeds and the new hash is stable. On timeout investigate before retrying. If analysis fails follow Lab E.

**Pass:** active Service selects approved candidate; observed digest and application smoke tests pass.

### Lab D — Failed preview

Use a new stateless fault trial. Simulate readiness failure or preview-only 500 responses. Readiness failure may prevent analysis from starting. Failed preview analysis can already have aborted the update.

~~~bash
k58 get rollout,analysisruns,pods
r58 get rollout demo-web
~~~

Only if still progressing and the authorized operator confirms the same fault trial needs intervention, abort once.

~~~bash
r58 abort demo-web
~~~

Confirm stable selector, endpoints and application responses. Revert the desired digest through a reviewed GitOps change, reconcile and verify Healthy.

**Pass:** unhealthy candidate never becomes active.

### Lab E — Post-cutover regression

Use a stateless candidate that passes preview and returns controlled HTTP 500 responses only on the active synthetic path. Keep both versions compatible. Confirm post-promotion failure and automatic traffic reversal by inspecting the run, active selector, ready endpoints and fresh responses. Stop the fault and reconcile a reviewed GitOps recovery. A regression after the new revision becomes stable needs a separate recovery release. Measure from observed impact to sustained service restoration against the agreed recovery time objective (RTO).

**Pass:** actual running digest and business tests prove recovery; RTO measured.

### Lab F — Long-lived connections

Generate sustained requests and long-lived connections across cutover. Measure resets, latency and drain duration. Adjust app shutdown and delay settings and retest.

**Pass:** interruption rate is measured; zero downtime is not claimed without evidence.

### Lab G — Capacity/failure-domain drill

Measure allocatable resources, deploy overlapping stacks, verify topology spread, and test one disposable worker failure if safe.

**Pass:** active availability and capacity headroom meet the agreed objective.

## Twelve troubleshooting scenarios

| # | Symptom | Diagnosis | Response |
| --- | --- | --- | --- |
| 1 | Preview has no endpoints | Candidate readiness/selectors | Inspect Pods, ReplicaSets and Services |
| 2 | Active changes early | Auto-promotion/selector ownership | Review strategy and controller |
| 3 | Promotion blocked | Manual pause or failed analysis | Inspect AnalysisRuns and policy |
| 4 | Preview healthy, active unhealthy | Load/ingress/session differences | Compare actual traffic |
| 5 | Cutover 5xx spike | Drain/readiness mismatch | Tune shutdown and proxy |
| 6 | Old Pods exit too soon | Delay or grace period too short | Extend tested drain interval |
| 7 | Preview Pods Pending | Capacity, quota, scheduling | Reserve headroom |
| 8 | Argo CD selector drift | Competing writers | Correct field ownership |
| 9 | Inconclusive analysis | Ambiguous outcome or unresolved gate | Inspect conditions and provider results |
| 10 | Revert breaks database | Incompatible migration | DBRE-led recovery or roll-forward |
| 11 | Unauthorized promotion | Broad RBAC | Restrict and audit actor |
| 12 | Missing release evidence | Incomplete collector | Repair archive and correlation |

## Production runbook — planned cutover

**Preflight:** verify window, approvers, stable/candidate digests, backup and data compatibility, preview tests, analysis metrics, capacity and rollback owner.

**Preview:** merge approved GitOps MR, reconcile, validate candidate endpoints and pre-promotion analysis.

**Cutover:** authorized Rollouts promotion, capture selector change and timestamp.

**Observe:** active 5xx, P95/P99, connection resets, business transactions, readiness and database writes.

**Close:** verify running digest, GitOps revision and SLOs; archive redacted evidence.

## Production runbook — failed cutover

1. Declare incident and freeze subsequent promotions.
2. Record active/preview Service selectors, ReplicaSet hashes and digests.
3. Classify routing, capacity, application, session or database failure.
4. Assess whether reverting active traffic is safe.
5. Use supported Rollouts controls and reviewed GitOps revert/forward fix.
6. Verify actual running digest, sessions, transactions and SLO recovery.
7. Preserve analysis, controller, GitLab and Argo CD evidence.

Do not blindly revert irreversible database migrations or external side effects.

## Evidence template

~~~text
Change ID and approved window:
Source commit / CI pipeline:
Immutable image digest:
GitOps MR, approvers and revision:
Rollout and stable/candidate ReplicaSet IDs:
Preview Service endpoints and smoke tests:
Pre-promotion AnalysisRun:
Promotion actor and timestamp:
Active Service selector after promotion:
Observed running digest:
Post-promotion AnalysisRun and final stable hash:
Post-promotion 5xx and P95/P99:
Connection-drain test:
Database compatibility:
Rollback/forward-fix decision:
Recovery duration:
Audit archive reference:
~~~

## Acceptance checklist

- [ ] Active/preview Services correctly managed by Argo Rollouts.
- [ ] Healthy stable revision established before candidate update.
- [ ] Preview validates candidate without unintended active exposure.
- [ ] AnalysisTemplate uses real preview-specific metrics.
- [ ] Missing telemetry cannot silently authorize promotion.
- [ ] Manual promotion requires authorized identity and approval.
- [ ] Active cutover points to the approved immutable digest.
- [ ] Post-promotion smoke tests, errors and latency are validated.
- [ ] Long-lived connection draining is measured.
- [ ] Stable/preview overlapping capacity is validated.
- [ ] Failed preview cannot become active.
- [ ] Regression recovery includes database compatibility checks.
- [ ] Release evidence and production runbooks reviewed.

## Knowledge check

1. How do active and preview Services differ?
2. Why is a second revision necessary to exercise blue-green?
3. Why might preview tests pass but active traffic fail?
4. What does scaleDownDelaySeconds not guarantee?
5. Why are graceful termination and readiness both necessary?
6. How do overlapping ReplicaSets affect cluster capacity?
7. Why must an abort be followed by a GitOps source-of-truth review?
8. How can database writes make a traffic rollback unsafe?

### Answer key

1. Active serves ordinary traffic while preview exposes the latest revision for testing.
2. Initial installation has no prior stable revision to protect.
3. Sessions, load, dependencies and write patterns can differ.
4. A delay cannot guarantee propagation or completed connection draining.
5. Readiness controls eligibility for new traffic. Shutdown must also handle existing work.
6. Reserve resources for both stacks, extra revisions and failure headroom.
7. Abort can restore traffic while Git still requests the failed revision.
8. Old code can misinterpret new writes. Resolve compatibility before enabling automatic reversal.

## References

- [Python JSON object decoding](https://docs.python.org/3.12/library/json.html)

- [PromQL comparison and set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)

- [Blue-green analysis and rollback](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)
- [Prometheus functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)

- [Argo Rollouts Blue-Green](https://argo-rollouts.readthedocs.io/en/stable/features/bluegreen/)
- [Argo Rollouts kubectl Plugin](https://argo-rollouts.readthedocs.io/en/stable/features/kubectl-plugin/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Kubernetes EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Kubernetes Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)

---

[← Previous · 057](057-argo-rollouts-canary-analysis-traffic-routing-automated-promotion.md) · [GitOps index](../README.md) · [Next · 059 →](059-feature-flags-experimentation-progressive-release-observability.md)
