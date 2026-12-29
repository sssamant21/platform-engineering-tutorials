# Chapter 093 — Python Kubernetes Deployment, GitOps and Release Automation

## Local exercise

Publish a new draft to a simulated two-version catalog. If the draft lacks a title, keep the previous version active.

## Keep the last good draft

```python
from copy import deepcopy

def publish(active, draft):
    if not isinstance(draft.get("title"), str) or not draft["title"].strip():
        return active
    return deepcopy(draft)

active = {"title": "First"}
active = publish(active, {"title": "Second"})
active = publish(active, {"title": " "})
print(active["title"])
```

Expected output

```text
Second
```

Validate the draft before changing the active copy. A blank title leaves the second version in place. Try changing a valid draft after publishing and check that the active copy stays independent.

A deep copy recursively copies nested components, subject to type-specific behavior. ([1][doc-1]) The word boundaries used by str.title can produce unexpected capitalization after an apostrophe. ([2][doc-2])

[Python reference · copy](https://docs.python.org/3.12/library/copy.html)

[Course directory](../README.md) · [Extended lab](labs/093-kubernetes-gitops-release-sre-dbre-lab.md) · [Next example](094-python-aws-infrastructure-cloud-operations-automation.md)

## Optional engineering extension

**Part 10 — Kubernetes, AWS, Azure and GCP | Chapter 093/120 | Python 3.11+**

[Hands-on lab](labs/093-kubernetes-gitops-release-sre-dbre-lab.md) · [Executable project](labs/093/README.md)

## Learning outcomes

Build a safe, Git-driven Kubernetes release workflow using immutable image digests, declarative desired state, Kubernetes Python client concepts, Argo CD and Flux reconciliation, progressive delivery, rollout status checks, error-rate and latency gates, approval controls, rollback proposals, dry-run, idempotency and auditability.

## Architecture

```text
Pull request -> reviewed Git commit -> image digest -> GitOps repository
  -> Argo CD / Flux reconciler -> Kubernetes API -> Deployment/ReplicaSet/Pods
                                         |
                              observed generation, replicas
                                         |
                            canary telemetry + SLO gates
                                         |
                      approval + plan digest + rollback evidence
                                         |
                     promote / hold / rollback proposal (offline)
```

The accompanying **offline lab** evaluates synthetic deployments and canary metrics. It never connects to or mutates a Kubernetes cluster. A production system needs authenticated approval, Git provider integration, verified metrics, change governance, controller permissions and audit retention.

## 1. Kubernetes Python client and deployment orchestration

The official `kubernetes` Python package exposes `AppsV1Api`, `CoreV1Api`, `Watch` and `config`. Use explicit kubeconfig context in development and projected service-account identity in-cluster. List/get Deployments and Pods to inspect rollout state. For writes, use a GitOps source-of-truth workflow rather than patching live Deployment specs outside Git. Direct writes can be overwritten by GitOps reconciliation.

Readiness must compare `metadata.generation` with `status.observed_generation`, desired replicas with updated and available replicas, the running image digest with the intended image digest, and the deployed Git revision with the intended commit. Also inspect conditions, events, image pulls, scheduling, PVCs and app-level SLOs. A Deployment showing available replicas does not guarantee application health.

The Deployment spec can set a desired replica count. ([3][doc-3]) A container image digest identifies a specific image version. ([4][doc-4])

## 2. GitOps architecture: Argo CD and Flux

**Argo CD:** An ApplicationSet generates Applications. The application controller compares rendered desired state with live objects and reports sync and health separately. Automatic correction of live drift depends on the sync policy and self-heal settings. Sync windows, RBAC, Projects, sync waves and hooks constrain change rollout. Avoid unreviewed automated prune/self-heal for stateful resources.

**Flux:** source-controller fetches Git/OCI/Helm sources; kustomize-controller and helm-controller reconcile desired state. Suspend/resume, dependency ordering and health checks support maintenance and recovery.

Git remains authoritative. A rollback is normally a **reviewed Git revert or promotion of a known-good immutable image digest**; a live kubectl rollback can be immediately undone by the GitOps controller. Validate repository revision, deployment health and metrics after rollback. ()

Automated sync can prune resources removed from Git when pruning is enabled. ([5][doc-5]) Argo CD evaluates resource health separately from synchronization. ([6][doc-6])

ApplicationSets generate Argo CD Applications. ([7][doc-7]) kubectl sends commands to the Kubernetes API. ([8][doc-8])

Flux Kustomization objects specify resources to reconcile. ([9][doc-9]) Flux reconciles a HelmRelease with its desired release state. ([10][doc-10])

## 3. Release artifact and idempotency

A release plan should bind environment, namespace, service, image by `sha256` digest, replica count, Git revision, expected current revision, approval identity, expiration and rollback reference. Canonical JSON plus SHA-256 provides an idempotency fingerprint; the fingerprint itself is **not** authentication. Require branch protections, signed/verified provenance where applicable, and independently authorized changes.

The lab rejects mutable image tags, invalid namespace/service names and malformed release revisions. It produces only advisory proposals.

A Git revision can match while a rollout is still progressing. The lab models sync using only the release revision and image. A real GitOps comparison also checks rendered manifests. The simulator stores just the digest. A Pod image reference needs the repository too, for example `registry.example.invalid/catalog@sha256:<64 hex digits>`. The canary uses nearest-rank p95 across individual observations. Never average per-Pod percentiles.

hashlib provides SHA-256 digests. ([11][doc-11])

## 4. Progressive delivery

Canary strategy: baseline -> 5% -> 20% -> 50% -> 100% (illustrative; real stages depend on traffic and risk). Gate each step using enough eligible requests, error rate, latency p95, availability SLI, saturation and telemetry freshness. Compare with baseline and control for low-traffic services. Hold if telemetry is missing or sample volume is insufficient; propose rollback when guardrails fail. Avoid treating one-minute averages as statistical proof.

Blue/green strategies switch traffic after health checks, requiring backward-compatible schema changes and fast rollback paths. Stateful DB migrations should use expand/migrate/contract; never automatically roll back destructive schema changes.

## 5. Approval and release gates

Require an authenticated owner-approved plan, exact immutable digest, tested rollback, capacity readiness, fresh telemetry, no active Sev1, adequate error budget, and policy-compliant change window. Dry-run must be default. The offline lab uses booleans to *simulate* approval and emits no writes. Production enforcement belongs in CI/CD and GitOps policy, not user-supplied flags.

## 6. Watch and retry semantics

Kubernetes watch streams can disconnect or return 410 Gone; relist and rebuild cache from a fresh resourceVersion. Handle API 429 and transient 5xx with bounded exponential backoff, jitter and Retry-After. Do not retry 403. Avoid duplicate actions: re-read authoritative Git and Kubernetes state before applying changes.

A client may need to relist after a watch returns HTTP 410. ([12][doc-12])

## 7. SRE/DBRE incident simulations

| Scenario | Diagnostic response |
|---|---|
| Git revision drift | Halt promotion; inspect sync |
| Observed generation behind | Wait or investigate rollout |
| Insufficient available replicas | Inspect scheduling, probes and image pull |
| Canary 5xx spike | Hold, propose reviewed rollback |
| Latency p95 regression | Hold/rollback proposal |
| Missing/low-volume metrics | Hold, never assume healthy |
| Approval digest mismatch | Deny promotion |
| Rollback untested | Block promotion |
| Argo CD out-of-sync | Inspect Application conditions, repo access |
| Flux reconciliation stalled | Inspect source/Kustomization/HelmRelease |
| Kubernetes API 429 | Rate limit, backoff |
| Kubernetes API 410 | Relist, recover watch |
| PostgreSQL migration failure | Protect schema/data and rollback plan |
| Elasticsearch query latency spike | Correlate IOPS, shard pressure and rollout |
| MongoDB primary election | Preserve quorum; no blind restart |
| Kafka consumer lag | Diagnose broker/client/backpressure |

Kafka exposes consumer lag metrics for monitoring. ([13][doc-13]) A replica set elects a new primary when an election succeeds. ([14][doc-14])

Argo Rollouts uses AnalysisRuns to evaluate rollout metrics. ([15][doc-15]) PostgreSQL reports backend state and waits through pg_stat_activity. ([16][doc-16])

An incident commander coordinates the response. ([17][doc-17]) Additional replicas may increase search throughput depending on available resources. ([18][doc-18])

## 8. Operational runbooks

**Pre-release:** verify immutable image, signed/approved Git change, namespace scope, capacity, rollback, SLOs, backup/restore evidence, paging route and on-call ownership.

**Stalled rollout:** inspect desired/updated/available replicas, observed generation, conditions, Pod events, quota, PVC and readiness. Pause risky promotion and escalate.

**GitOps drift:** compare desired Git revision with cluster state, inspect Argo CD or Flux controller status, confirm whether emergency changes are being reverted. Repair in Git rather than fighting reconciliation.

**Canary failure:** validate sample size and metric freshness; stop traffic increase, request reviewed rollback to known-good Git commit/image digest, and verify SLO recovery.

**Stateful DBRE failure:** validate backups, replication/quorum, migration compatibility, disk IOPS and RPO/RTO before any change.

**API failure:** bound retries and concurrency, preserve context/namespace, investigate 403/429/410 separately.

## 9. Acceptance and limitations

The [executable lab](labs/093-kubernetes-gitops-release-sre-dbre-lab.md) includes deterministic Python, offline automated tests, 20+ incident exercises, runbooks and a **100-point assessment**.

The implementation does **not** call the Kubernetes Python SDK, Argo CD, Flux or a Git provider: those integrations are taught conceptually and are production extension exercises. Offline simulation is not a production-ready deployment controller.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [copy — Shallow and deep copy operations][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Kubernetes — [Deployment][doc-3]
4. Kubernetes — [Images][doc-4]
5. Argo CD — [Automated Sync Policy - Argo CD - Declarative GitOps CD for Kubernetes][doc-5]
6. Argo CD — [Resource Health - Argo CD - Declarative GitOps CD for Kubernetes][doc-6]
7. Argo CD — [Introduction - Argo CD - Declarative GitOps CD for Kubernetes][doc-7]
8. Kubernetes — [Command line tool (kubectl)][doc-8]
9. Flux — [Kustomization][doc-9]
10. Flux — [Helm Releases][doc-10]
11. Python 3.12 — [hashlib — Secure hashes and message digests][doc-11]
12. Kubernetes — [Kubernetes API Concepts][doc-12]
13. Apache Kafka 4.1 — [Monitoring][doc-13]
14. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-14]
15. Argo Rollouts — [Overview - Argo Rollouts - Kubernetes Progressive Delivery Controller][doc-15]
16. PostgreSQL current — [The Cumulative Statistics System][doc-16]
17. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-17]
18. Elastic — [Tune Elasticsearch for search speed][doc-18]

### Additional reading for the chapter and lab

19. OpenGitOps — [OpenGitOps principles][doc-19]
20. Kubernetes — [Deployments][doc-20]
21. Helm — [Charts][doc-21]
22. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-22]
23. GitHub — [Secure use reference - GitHub Docs][doc-23]
24. Argo CD — [Sync Options - Argo CD - Declarative GitOps CD for Kubernetes][doc-24]
25. Python 3.12 — [unittest — Unit testing framework][doc-25]
26. Python 3.12 — [Execution model][doc-26]
27. Python 3.12 — [venv — Creation of virtual environments][doc-27]
28. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-28]

[doc-1]: https://docs.python.org/3.12/library/copy.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/deployment-v1/
[doc-4]: https://kubernetes.io/docs/concepts/containers/images/
[doc-5]: https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/
[doc-6]: https://argo-cd.readthedocs.io/en/stable/operator-manual/health/
[doc-7]: https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/
[doc-8]: https://kubernetes.io/docs/reference/kubectl/
[doc-9]: https://fluxcd.io/flux/components/kustomize/kustomizations/
[doc-10]: https://fluxcd.io/flux/components/helm/helmreleases/
[doc-11]: https://docs.python.org/3.12/library/hashlib.html
[doc-12]: https://kubernetes.io/docs/reference/using-api/api-concepts/
[doc-13]: https://kafka.apache.org/41/operations/monitoring/
[doc-14]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-15]: https://argo-rollouts.readthedocs.io/en/stable/features/analysis/
[doc-16]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-17]: https://sre.google/sre-book/managing-incidents/
[doc-18]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-19]: https://opengitops.dev/
[doc-20]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-21]: https://helm.sh/docs/topics/charts/
[doc-22]: https://sre.google/workbook/alerting-on-slos/
[doc-23]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-24]: https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/
[doc-25]: https://docs.python.org/3.12/library/unittest.html
[doc-26]: https://docs.python.org/3.12/reference/executionmodel.html
[doc-27]: https://docs.python.org/3.12/library/venv.html
[doc-28]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 092](092-python-kubernetes-controllers-operators-reconciliation-automation.md) · [Part 10 directory](../README.md#part-10) · [Next · 094](094-python-aws-infrastructure-cloud-operations-automation.md)
