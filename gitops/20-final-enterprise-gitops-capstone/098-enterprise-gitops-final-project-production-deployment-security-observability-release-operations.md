# Chapter 098 — Enterprise GitOps Final Project: Production Deployment, Security, Observability and Release Operations

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 20:** Final Enterprise GitOps Capstone  
**Chapter:** 098 / 100  
**Audience:** SRE, Platform Engineering, Security, Release Engineering and On-Call Operations

> **Safety:** “Production” in the chapter title describes production-grade practices, not permission to modify a live environment. All exercises use approved disposable staging workloads. Promotion, secrets changes and incident simulations require explicit change control.

## 1. Learning objectives

Operate the [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) platform through a secure release lifecycle: signed image provenance, GitLab protected CI gates, Argo CD policy, Kubernetes least privilege, network/secret security, Helm validation, progressive delivery, service-level monitoring, incident response and reversible rollback.

## 2. End-to-end release control plane

| Stage | Required decision | Stop condition |
|---|---|---|
| Build | Bind tests, SBOM and signature to the image digest | Identity or subject mismatch |
| Prepare | Verify both versions can use the current schema and data | Irreversible migration or unsafe fallback |
| Authorize | Approve the exact GitOps revision, target and recovery plan | Changed revision or missing approval |
| Reconcile | Compare Argo CD output with reviewed manifests | Unexpected object, hook, destination or privilege |
| Observe | Compare candidate and stable cohorts under matched load | Missing telemetry, transaction failure or regression |
| Expand | Recheck controls before each traffic change | Expired evidence or unresolved incident |

[Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) provides a rolling Deployment behind one ClusterIP Service. A weighted canary requires separate stable and candidate backends with disjoint selectors, version-labelled telemetry and a controller or router that can split traffic. Do not reuse the stable Service selector on candidate Pods. Platform owners manage routing outside the restricted application project. Without this infrastructure, run the offline exercise and leave live progressive delivery pending.

**Never** allow a generic CI runner to bypass protected GitOps state by applying directly to production. Separate application developers, release approvers, Argo CD controller identities and incident responders.

## 3. Production readiness gates

| Gate | Evidence | Hard stop |
|---|---|---|
| G1 Source integrity | Protected commit, approved PR | Unreviewed code |
| G2 Artifact provenance | Signed immutable digest and SBOM | Signature or policy failure |
| G3 CI quality | Unit/integration/security tests | Required check failed |
| G4 Cluster policy | AppProject, RBAC, PodSecurity, network isolation | Privilege or destination violation |
| G5 Secrets | Workload identity, External Secrets and KMS | Missing or leaked credential |
| G6 Reliability | SLO baseline, canary and synthetic transactions | Burn-rate or user journey failure |
| G7 Observability | Metrics, logs, traces, paging | Blind release |
| G8 Rollback | Compatible prior digest, Git revert and owner | No safe recovery path |

A release cannot pass with a high numeric score if a hard-stop gate fails.

## 4. Security reference manifests

### Restricted workload security context

Compare this expected render with [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md). Maintain the Helm chart as the sole workload source. Do not apply a second copy. The Service targets the named port http. The image must implement /ready and /live on 8080, run as a numeric non-root user and support read-only storage. Replace the placeholder with the verified digest before rendering.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: synthetic-api
  namespace: enterprise-gitops-lab
spec:
  replicas: 2
  selector:
    matchLabels: {app: synthetic-api}
  template:
    metadata:
      labels: {app: synthetic-api}
    spec:
      serviceAccountName: synthetic-api
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: api
          image: "registry.example.invalid/lab/synthetic-api@sha256:REPLACE_WITH_VERIFIED_DIGEST"
          ports:
            - {name: http, containerPort: 8080}
          readinessProbe:
            httpGet: {path: /ready, port: http}
          livenessProbe:
            httpGet: {path: /live, port: http}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {memory: 256Mi}
```

### Platform-owned network controls

The [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) AppProject allows only Deployments and Services. Review the following pair separately with the platform team. Scope isolation to the API Pods in a disposable namespace. The sample assumes a dedicated client namespace with tightly controlled labels and no API-initiated connections.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: isolate-api
  namespace: enterprise-gitops-lab
spec:
  podSelector:
    matchLabels: {app: synthetic-api}
  policyTypes: [Ingress, Egress]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-lab-client
  namespace: enterprise-gitops-lab
spec:
  podSelector:
    matchLabels: {app: synthetic-api}
  policyTypes: [Ingress]
  ingress:
    - from:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: lab-clients}
          podSelector:
            matchLabels: {role: synthetic-probe}
      ports: [{protocol: TCP, port: 8080}]
```

The two selectors inside one peer must both match. Confirm source egress separately. Reply traffic for allowed connections is implicit. Policies combine additively, so another policy can allow additional paths. Require an enforcing network plugin. Check node and host-network exceptions. Inventory DNS, gateway, database, metrics and trace paths before enabling isolation. Add narrowly scoped allowances for actual dependencies and test with new connections. Stop if monitoring or rollback access is lost.

## 5. SLO and canary decision model

For a rolling 30-day 99.9% success objective, count eligible completed requests including failures and timeouts exactly once. At 200,000 eligible requests the budget is 200 failures. With 150 failures, 50 remain at that traffic volume. Track independent probes separately. Define burn rate as observed bad fraction divided by 0.001. A 1.5% bad fraction burns at 15 times the target rate.

### Fast-burn page

Assume an instrumented gateway exports monotonically increasing eligible_requests_total with service, environment and outcome labels. Initialize both good and bad counters even at zero. Restrict both denominators to those outcomes. Alert separately on any other classification and block review until counts reconcile with the gateway ledger. Define the two recording rules below at the same aggregation level. This illustrative page requires both windows to exceed 14.4 times the allowed error fraction. Also design slower alerts and an independent missing-data signal. Zero traffic, missing series and stale scrapes cannot establish health.

```yaml
groups:
  - name: capstone-staging
    interval: 30s
    rules:
      - record: service:bad_fraction:rate5m
        expr: |
          sum by (service, environment) (rate(eligible_requests_total{service="synthetic-api",environment="staging",outcome="bad"}[5m]))
          /
          sum by (service, environment) (rate(eligible_requests_total{service="synthetic-api",environment="staging",outcome=~"good|bad"}[5m]))
      - record: service:bad_fraction:rate1h
        expr: |
          sum by (service, environment) (rate(eligible_requests_total{service="synthetic-api",environment="staging",outcome="bad"}[1h]))
          /
          sum by (service, environment) (rate(eligible_requests_total{service="synthetic-api",environment="staging",outcome=~"good|bad"}[1h]))
      - alert: StagingFastBurn
        expr: |
          (service:bad_fraction:rate1h{service="synthetic-api",environment="staging"} > 0.0144)
          and on (service, environment)
          (service:bad_fraction:rate5m{service="synthetic-api",environment="staging"} > 0.0144)
        labels:
          severity: page
        annotations:
          summary: "Staging synthetic API is consuming its error budget rapidly"
```

Save as rules.yaml. Run `promtool check rules rules.yaml` and exercise both windows with rule fixtures before loading. Expect a page for 1.5% in both windows, none for 1.5% in only one and none at exactly 1.44%. Route exercises to a dedicated staging receiver.

### Candidate decision

Compare concurrent five-minute windows for the same route and traffic mix. Use integer request counts, pooled successful-request p95 in milliseconds rounded up and an independent transaction result. Require at least 1,000 eligible requests per cohort. The example permits at most 0.1% failures and 300 ms p95 in either cohort, with at most 20% candidate latency regression. These are illustrative release thresholds. One window cannot prove the monthly objective. Hold expansion for a positive sample below 1,000 only when all safety checks pass. Stop on zero volume, an invalid percentile, a failed transaction, lost telemetry or any threshold breach, even with a small sample. Require fresh evidence before every expansion.

Save as scripts/canary.py. A trusted observer supplies the JSON document for one staging release. The script evaluates a single window and does not control traffic.

```python
import json
import os
import re
import time
from pathlib import Path


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate evidence field")
    return obj


def decide(report, revision, digest, now, stable_digest, ready_at):
    fields = {"revision", "digest", "stable_digest", "environment", "start", "end",
              "transaction", "telemetry", "stable", "candidate"}
    if (type(report) is not dict or set(report) != fields
            or not re.fullmatch("[0-9a-f]{40}", revision)
            or not re.fullmatch("sha256:[0-9a-f]{64}", digest)
            or not re.fullmatch("sha256:[0-9a-f]{64}", stable_digest)
            or digest == stable_digest or report["stable_digest"] != stable_digest
            or report["revision"] != revision or report["digest"] != digest
            or report["environment"] != "staging"
            or report["transaction"] is not True or report["telemetry"] is not True):
        return "STOP"
    start, end = report["start"], report["end"]
    if (any(type(t) is not int or t < 0 for t in (ready_at, start, end, now))
            or start < ready_at
            or end - start != 300 or not 0 <= now - end <= 120):
        return "STOP"
    hold = False
    for name in ("stable", "candidate"):
        x = report[name]
        if (type(x) is not dict or set(x) != {"total", "bad", "p95_ms"}
                or any(type(v) is not int or v < 0 for v in x.values())
                or x["bad"] > x["total"]):
            return "STOP"
        if x["total"] == 0:
            return "STOP"
        if not 0 < x["p95_ms"] <= 300 or 1000 * x["bad"] > x["total"]:
            return "STOP"
        if x["total"] < 1000:
            hold = True
    if 5 * report["candidate"]["p95_ms"] > 6 * report["stable"]["p95_ms"]:
        return "STOP"
    return "HOLD" if hold else "REVIEW"


if __name__ == "__main__":
    raw = Path(os.environ["WINDOW_FILE"]).read_text(encoding="utf-8")
    result = decide(json.loads(raw, object_pairs_hook=unique),
                    os.environ["CI_COMMIT_SHA"], os.environ["APPROVED_DIGEST"],
                    int(time.time()), os.environ["APPROVED_STABLE_DIGEST"],
                    int(os.environ["ROLLOUT_READY_AT"]))
    print(result)
    raise SystemExit(0 if result == "REVIEW" else 1)
```

Example offline fixture with Unix seconds. For a deterministic unit test call decide with the matching revision, candidate digest, now equal to 1400, stable digest and ready_at equal to 995, in that order. Expect REVIEW. Historical fixture timestamps must fail a current pipeline.

```json
{
  "environment": "staging",
  "revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "digest": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "stable_digest": "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "start": 1000, "end": 1300,
  "transaction": true, "telemetry": true,
  "stable": {"total": 2000, "bad": 1, "p95_ms": 200},
  "candidate": {"total": 2000, "bad": 2, "p95_ms": 240}
}
```

## 6. GitLab protected promotion pattern

Use this separate review pipeline on the approved chart commit after the staging canary has started. The default branch tip must still match the deployed chart commit. In this workflow the platform bootstrap definition lives in a separate protected project. Require [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) build, provenance and policy evidence before starting. Independently authenticate the observer and validate its report against the deployed stable and candidate identities. Supply WINDOW_FILE as a protected GitLab file variable containing that JSON and APPROVED_DIGEST as the protected verified candidate digest. Supply APPROVED_STABLE_DIGEST independently from the approved baseline and ROLLOUT_READY_AT as integer Unix seconds from the trusted deployment record. Use the latest time at which both cohorts were ready and routing was confirmed for this rollout. Invalidate evidence on any subsequent revision, identity or routing change. This exercise requires distinct images. A window starting before readiness must stop the review. The script cannot detect a route or traffic mix change from these counts. Match the route and cohort assignments against the independent routing history for the entire window. Discard a mixed window even when the script returns REVIEW.

Keep these jobs in a dedicated review configuration. When integrating them into Chapter 097, combine workflow rules explicitly and test both push and web pipelines before enabling promotion. Restrict pipeline and manual variable overrides. Only trusted automation should update the evidence. Never accept a report from the candidate repository itself.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "web" && $CI_COMMIT_BRANCH && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
    - when: never
stages: [observe, review]
default:
  image: registry.example.invalid/ci/security-toolchain@sha256:REPLACE_WITH_VERIFIED_DIGEST
  tags: [protected-capstone]
observe:
  stage: observe
  script:
    - python scripts/canary.py
review_staging:
  stage: review
  environment:
    name: staging-review
  when: manual
  allow_failure: false
  script:
    - python scripts/canary.py
```

Pin the Python image, restrict the runner and protect staging-review with authorized approvers. Both jobs must have access to the nonsecret evidence inputs. Recheck report freshness in the manual job. If it expires, collect a new window and start a new pipeline. Archive the exact report, timestamps, approval and pipeline ID in restricted evidence storage. REVIEW allows human review only. Check all eight gates and the current live revision again before a separate protected GitOps traffic change. Neither job signs an artifact, verifies provenance or deploys.

## 7. Lab preflight

Follow [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) Section 9 with trusted inventory and the dedicated read-only identity. Match the staging account, API endpoint, cluster and namespace UIDs, Argo CD destination and private client route. Require independent monitoring, a change ticket, an active rollback owner and a tested stop path. Keep write-capable dry-run credentials separate. Stop on any mismatch.

## 8. Eighteen hands-on release and operations labs

Record the baseline, approved scope, operator, UTC timeline, redacted evidence and rollback decision for each exercise. Halt traffic expansion on missing evidence, unexpected impact, unclear data authority or a failed gate. Preserve stable service and escalate before destructive action.

### Lab 01 — Deployment readiness review

Match the release ticket, named approvers, protected commits, signed digest and prior compatible revision. Check the change window.

**Acceptance.** Reject a changed commit or expired approval.

### Lab 02 — Baseline SLIs

Capture the full SLO window and a recent matched stable baseline. Record successful order rate, p95, p99, capacity headroom and telemetry freshness.

**Acceptance.** Reconcile totals with independent client counts before using the budget.

### Lab 03 — Supply-chain attestation

Verify the expected signer and issuer against the exact immutable digest. Check SBOM subject, source, builder and platform-specific image mapping.

**Acceptance.** Reject a substituted digest even when its tag is unchanged.

### Lab 04 — Argo CD project policy

Compare the capstone-lab project and Application to [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md). Review generated destinations, project selection, permitted kinds and override privileges.

**Acceptance.** Require rejection of an unrelated repository, cluster resource and foreign namespace.

### Lab 05 — Kubernetes RBAC audit

With an authorized auditor test the effective synthetic-api identity including its service account groups. Check reading Secrets, creating workloads, modifying bindings and creating ClusterRoles. Verify an expected allowed request separately with the correct identity.

**Acceptance.** Require explicit authorization denials. Impersonation failure, timeouts and wrong credentials are inconclusive.

### Lab 06 — Pod security posture

Compare rendered and admitted Pods, including injected containers, security context, volumes and token projections. Try an isolated denied privilege fixture.

**Acceptance.** Require the intended identity, non-root execution and successful probes. Confirm admission actually rejects the unsafe Pod.

### Lab 07 — NetworkPolicy enforcement

Test a new TCP connection from the labelled client, an unlabelled client in the same namespace and a labelled client elsewhere. Verify other applicable policies and control endpoint reachability.

**Acceptance.** Only the authorized client should reach the API. Test each required egress exception separately.

### Lab 08 — Secret rotation rehearsal

[Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md)’s minimal API has no secret consumer. Use a dedicated test consumer with an isolated provider. Rotate a synthetic credential and track provider, controller and process versions. Restart environment-variable consumers under change control.

**Acceptance.** Verify new access and old credential rejection without displaying secret values.

### Lab 09 — TLS and ingress validation

Provision an approved private gateway separately. Check hostname, certificate chain, route and expected site identity. Test an authorized transaction and denial of an unauthorized request.

**Acceptance.** Require the expected status and response contents. A redirect or a healthy probe cannot establish authorization.

### Lab 10 — Helm pre-release validation

Repeat [Chapter 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) Section 6 with release name capstone-lab and the chart defaults. Compare the exact render with Argo CD output and follow its Lab 12 server dry run using the separate scoped identity.

**Acceptance.** Block unexpected hooks, images, destinations and admission errors.

### Lab 11 — GitLab release pipeline

Use GitLab CI Lint, then test protected default branch review, rejected unprotected refs, unauthorized manual users and expired evidence in an isolated project.

**Acceptance.** Record who could start and approve the review. Confirm no cluster credentials are available.

### Lab 12 — Canary release rehearsal

First run the Section 5 fixture. In an approved staging experiment route a small share to a distinct candidate. Compare observed traffic fractions and matched cohorts before each increase.

**Acceptance.** Require sufficient volume and passing gates. A rolling update alone cannot demonstrate weighted routing.

### Lab 13 — Progressive delivery abort

Change only the offline fixture to report three bad candidate requests in 2,000. Repeat with missing telemetry and then with 999 eligible requests and no failures.

**Acceptance.** Expect STOP, STOP and HOLD. Reset the fixture before each case. With 999 requests and one failure expect STOP because 1/999 exceeds 0.1%. Verify the live abort mechanism separately against a disposable route.

### Lab 14 — Argo CD drift review

Compare the pinned revision and rendered desired resources with live fields and field managers. Distinguish defaulting and autoscaler ownership from unauthorized changes.

**Acceptance.** Resolve the owner conflict through review without blanket diff exclusions or forced pruning.

### Lab 15 — Metrics/logs/traces

Send a uniquely identified synthetic order through an instrumented fixture. Correlate redacted logs and trace spans with aggregate request counters. Keep order IDs out of metric labels.

**Acceptance.** Check ingestion delay, retention, sampling and missing-signal behavior.

### Lab 16 — Alert routing and escalation

Trigger a staging-only test alert. Confirm the route, grouping, acknowledgement deadline, escalation and resolution notice with the exercise receiver.

**Acceptance.** Record delivery and recovery times and link the responsible runbook.

### Lab 17 — Rollback and recovery

Check database and event compatibility before restoring traffic or code. Repin the Application to the approved earlier chart commit through the platform workflow. Verify the live digest and reconcile writes since the release.

**Acceptance.** Require a successful idempotent transaction and restored service indicators. Escalate incompatible reversals to the data owner.

### Lab 18 — Release acceptance and handoff

Review every gate with security, operations and the release owner. Include unresolved findings, the next observation deadline and a named on-call handoff.

**Acceptance.** Record a signed decision and preserve all negative results.

## 9. Twenty troubleshooting scenarios

| # | Failure | Investigation | Recovery verification |
|---|---|---|---|
| 1 | Release approval absent | Approval missing for current revision | Reopen review and match ticket to exact commit |
| 2 | Protected branch bypass | Direct push in audit history | Freeze promotion and retest branch protections |
| 3 | Unsigned image digest | Signer or subject absent | Quarantine and verify newly signed digest |
| 4 | SBOM policy violation | Prohibited dependency or expired exception | Rebuild and recheck the new SBOM |
| 5 | Argo CD repo authentication | Repository TLS or identity error | Restore scoped access and fetch pinned revision |
| 6 | AppProject destination denied | Server or namespace differs | Correct target without widening project scope |
| 7 | RBAC privilege escalation | Unexpected allowed identity test | Contain excess binding and repeat effective permission checks |
| 8 | PodSecurity admission denial | Rejected Pod field and policy version | Fix chart and verify admitted Pod |
| 9 | NetworkPolicy DNS blocked | Resolver IP, protocol and applicable rules | Test narrowly allowed DNS over required transports |
| 10 | ExternalSecret sync failed | Provider grant and refresh condition | Confirm version adoption by consumer |
| 11 | TLS certificate invalid | Served chain, expiry and hostname | Renew and verify each address with TLS validation |
| 12 | Ingress route misconfigured | Host, route and backend endpoints | Verify intended site with an authenticated request |
| 13 | Helm chart rendering failure | Chart commit and value overrides | Repeat exact CI render and compare controller output |
| 14 | Canary error-rate spike | Stable versus candidate counts | Stop expansion and retest stable route under load |
| 15 | Readiness probe misconfigured | Named port, path and response timing | Verify ready endpoints and independent traffic |
| 16 | Argo CD drift loop | Field managers and generated values | Restore single ownership and observe convergence |
| 17 | Metrics missing | Scrape health, labels and last sample | Hold release until fresh end-to-end telemetry returns |
| 18 | Alert storm or missing page | Grouping, silences and receiver route | Send controlled firing and resolution events |
| 19 | Rollback DB incompatibility | Migration history and old reader compatibility | Hold downgrade and verify a forward repair |
| 20 | Production capacity insufficient | Requests, surge room and zone headroom | Require representative staging load evidence before expansion |

## 10. Eight operational runbooks

For each runbook capture change ID, owner, UTC timeline, approved actions, source revision, image digest, client result, SLO impact and rollback state.

### RB-01 Release go/no-go

**Trigger and actions:** Confirm protected commit, signed digest, pipeline tests, change approval, SLO baseline, rollback and on-call staffing; block on failed gate.

### RB-02 Security incident containment

**Trigger and actions:** Freeze release, revoke compromised CI identity, quarantine artifacts, preserve logs and verify provenance before restoring deployment.

### RB-03 Argo CD reconciliation recovery

**Trigger and actions:** Inspect repo-server, controller, AppProject, sync windows and diff; resolve policy or source errors without force-pruning.

### RB-04 Canary rollback

**Trigger and actions:** Stop promotion on burn-rate, error, latency or transaction failure. Verify stable capacity and schema compatibility before switching traffic or repinning Git. If unsafe, contain writes and engage the data owner.

### RB-05 Secret and identity outage

**Trigger and actions:** Inspect workload identity, KMS and External Secrets conditions; rotate only through approved vault, never expose plaintext.

### RB-06 Observability outage

**Trigger and actions:** Use independent synthetic probes, restore metrics/log pipelines, verify alert routing and avoid declaring release success while blind.

### RB-07 Kubernetes workload degradation

**Trigger and actions:** Inspect events, probes, quotas, PDB, autoscaling, node capacity and network policy; mitigate and prove user-journey recovery.

### RB-08 Release closeout

**Trigger and actions:** Archive approvals, revisions, SBOM/signature, SLO results, incident notes, rollback and operational owner handoff.


## 11. Release acceptance scorecard (100 points)

| Category | Points |
|---|---:|
| GitLab change control and pipeline quality | 15 |
| Image provenance and supply-chain security | 15 |
| Argo CD/Kubernetes authorization and policy | 15 |
| Secrets, workload identity and network isolation | 15 |
| Canary, rollback and release safety | 15 |
| Observability, SLOs and incident response | 15 |
| Audit, documentation and on-call handoff | 10 |
| **Total** | **100** |

**Pass:** at least 90/100 and all hard-stop gates G1–G8, including a successful synthetic business transaction and verified rollback.

Only award full points for demonstrated categories. Unknown gates block approval. Offline exercises cannot satisfy live staging requirements.

## 12. Release evidence template

```text
Release ID / environment / change ticket:
Approver and on-call owner:
Git commit / GitOps revision:
Signed OCI digest / SBOM / vulnerability exceptions:
Helm chart version and rendered diff:
AppProject / RBAC / NetworkPolicy checks:
Secret provider and workload identity status:
Stable and candidate identities / window UTC / counts / latency:
Baseline SLI / remaining error budget / gate results G1–G8:
Synthetic transaction:
Rollback target and DB migration compatibility:
Alerts / incident escalation:
Go/no-go decision and UTC timestamps:
Final score / risks / corrective actions:
```

## 13. Definition of done

The release is ready only when a protected GitOps change produces a verified immutable workload in an isolated staging environment, security gates hold, the canary stays within SLO, telemetry and paging are actionable, rollback is safe and operational evidence is signed. A completed tutorial is not a production deployment claim.

### Primary references

- [NetworkPolicy behavior](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes Service ports](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [GitLab manual jobs](https://docs.gitlab.com/ci/jobs/job_control/)
- [SLO burn-rate alerts](https://sre.google/workbook/alerting-on-slos/)
- [Prometheus functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Argo CD Helm releases](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Kubernetes probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/)

---

[← Previous · 097](097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md) · [GitOps index](../README.md) · [Next · 099 →](099-enterprise-gitops-final-project-failure-simulation-disaster-recovery-production-reliability-validation.md)
