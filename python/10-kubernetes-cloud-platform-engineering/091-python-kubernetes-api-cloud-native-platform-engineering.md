# Chapter 091 — Python Kubernetes API and Cloud-Native Platform Engineering

## Local exercise

Read a local JSON list of courses with names and available seats. Return only courses with space and handle a missing seats field explicitly.

## Find open courses

```python
import json

data = '[{"name":"Art","seats":2},{"name":"Math","seats":0},{"name":"Music"}]'
for course in json.loads(data):
    seats = course.get("seats")
    if seats is None:
        print(course["name"], "unknown")
    elif type(seats) is not int or seats < 0:
        raise ValueError("Invalid seat count")
    elif seats > 0:
        print(course["name"], "open")
```

Expected output

```text
Art open
Music unknown
```

The string stands in for a small local file. Math has zero seats. Music has no count. Replacing missing data with zero would incorrectly label Music full. Try adding a count for Music.

json.loads decodes a JSON document into Python values. ([1][doc-1]) A dictionary’s get method supplies a default for a missing key without inserting it. ([2][doc-2])

[Python reference · json](https://docs.python.org/3.12/library/json.html)

[Course directory](../README.md) · [Extended lab](labs/091-kubernetes-api-cloud-native-sre-dbre-lab.md) · [Next example](092-python-kubernetes-controllers-operators-reconciliation-automation.md)

## Optional engineering extension

**Part 10 — Kubernetes, AWS, Azure and GCP | Chapter 091/120 | Python 3.11+**

[Hands-on lab](labs/091-kubernetes-api-cloud-native-sre-dbre-lab.md) · [Executable source and tests](labs/091/README.md)

## Outcomes and architecture

Use the official Kubernetes Python client to discover APIs, authenticate safely, inspect RBAC, list/paginate workloads, reason about declarative resource lifecycle and reconciliation, consume watch streams, and implement bounded retries and read-only dry-runs. Design automation that is observable, idempotent, least-privilege and resilient to API failures.

```text
Operator / automation job
  -> configuration (in-cluster SA or trusted kubeconfig)
  -> identity + RBAC check (SelfSubjectAccessReview)
  -> Kubernetes API discovery
  -> paginated list (namespace, selector, resourceVersion)
  -> inventory + rollout-health evaluation
  -> bounded watch/relist with resourceVersion
  -> JSON report / incident diagnosis / human-approved action
```

**Lab safety:** offline mock client by default; optional live commands are read-only and require an explicitly selected context and namespace. No production cluster mutation is implemented.

The Kubernetes Python client can load a kubeconfig file. ([3][doc-3]) The API server exposes Kubernetes resources over HTTP. ([4][doc-4])

## 1. Kubernetes Python client

Install `kubernetes` from a reviewed/pinned version compatible with your cluster. Use `client.CoreV1Api` for Pods and `client.AppsV1Api` for Deployments. `client.AuthorizationV1Api` submits access reviews. `client.RbacAuthorizationV1Api` manages Roles and bindings. `client.ApisApi` supports discovery, `client.CustomObjectsApi` accesses custom resources, and `client.ApiextensionsV1Api` manages their definitions. `watch.Watch` streams changes. SDK object models change with Kubernetes API versions: test against supported server versions and handle deprecated APIs.

Never enable `verify_ssl=False`, log bearer tokens, or embed kubeconfigs in artifacts. Prefer workload identity / projected service-account tokens in-cluster; on developer workstations use a carefully selected kubeconfig context. In EKS, AKS and GKE, cloud identity must map to Kubernetes RBAC or managed authorization. Authentication success does not imply authorization. ()

Workload Identity Federation lets GKE workloads access Google Cloud services. ([5][doc-5]) AKS workload identity uses federation to access Azure resources. ([6][doc-6])

A kubeconfig context combines a cluster, user and optional namespace. ([7][doc-7]) EKS Pod Identity associates a service account with an IAM role. ([8][doc-8])

## 2. Discovery and resource lifecycle

API discovery starts at `/api`, `/apis` and group/version resource endpoints. Distinguish namespaced and cluster-scoped resources; avoid assuming CRDs behave like Pods. A controller may reconcile an object and update its status. If deletion starts while finalizers remain, the server sets a deletion timestamp and keeps the object until the finalizers are cleared. Kubernetes controllers are level-triggered reconcilers: an event means "recheck desired and observed state", not "execute this action once".

Use optimistic concurrency (`metadata.resourceVersion`) and server-side apply field managers for writes, with conflict handling and explicit owner-approved change gates. Never blindly remove finalizers or force-delete stateful Pods.

## 3. Authentication and RBAC

In-cluster code calls `config.load_incluster_config()`; a workstation uses `config.load_kube_config(context=...)` with an explicitly selected context. The lab's optional live adapter uses an explicit kubeconfig context and refuses mutation. Use `SelfSubjectAccessReview` to check a specific verb/resource/namespace, but remember authorization may change between review and actual request. The following Role is for a collector that gets, lists and watches Pods, core Events and Deployments. For the runnable Pod inventory, use the smaller list-only Role in the project README.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: python-inventory-reader
  namespace: sre-lab
rules:
  - apiGroups: [""]
    resources: ["pods", "events"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch"]
```

Bind to a dedicated service account through a namespace-scoped RoleBinding after owner approval. Discovery and SelfSubjectAccessReview may require additional permissions depending on cluster configuration. No ClusterRoleBinding is needed for a namespace-only inventory lab.

A RoleBinding grants permissions within a namespace. ([9][doc-9]) Authorization checks whether a request is allowed. ([10][doc-10])

## 4. Pagination and consistent snapshots

`list_namespaced_pod(namespace, limit=N, _continue=token)` retrieves pages. Follow the returned `metadata._continue` until empty; impose a maximum page and object budget. Pagination may fail with HTTP 410 when a continue token expires. Restart from a fresh list rather than mixing old and new snapshots. Record `metadata.resource_version` and preserve namespace/selector across pages. Some API objects expose attributes via `_continue`, others may be dictionaries; the lab's fake model is deliberately minimal.

## 5. Watch streams and controller semantics

A watch is not a reliable message queue. Start from a known list resourceVersion; process ADDED/MODIFIED/DELETED/BOOKMARK, honor timeout and reconnect. If the watch reports 410 Gone because its history is unavailable, discard stale state, relist and restart at the new list version. Check the status in streamed ERROR events as well as the HTTP response. Handle network disconnects, duplicate events, out-of-order observations, and `ERROR` events. Do not trigger destructive actions from a single watch event. Production controllers need leader election, bounded work queues, exponential backoff, rate limiting and periodic full reconciliation.

The offline watch consumes simplified dictionaries. For a wire-format event, read the object name and resource version from `object.metadata`, and the status code from `object.code` on errors. The Python client may yield typed objects or raise an API exception. Treat versions as opaque strings. A bookmark advances a checkpoint without changing cached objects. The live adapter only lists Pods and needs just `list` on core Pods. The broader Role above is for additional exercises.

A client may need to relist after a watch returns HTTP 410. ([11][doc-11]) An expired resource version can require a fresh list before resuming a watch. ([11][doc-11])

## 6. Retry policy and rate limiting

Retry transient 429, 500, 502, 503 and 504 responses with capped exponential backoff and jitter, respecting Retry-After and a total deadline. Do not retry 400/401/403/404 or 409 without understanding the operation. Reads are typically safe to retry; writes need idempotency, field ownership, precondition checks and a recovery path for ambiguous outcomes. Set API request timeouts and concurrency limits; avoid overloading control-plane APIs.

## 7. Rollout and workload health

For a Deployment, compare `metadata.generation` with `status.observed_generation`, desired replicas with updated/available replicas, and rollout conditions. Pending rollout is not necessarily failure. For Pods, inspect phases, container readiness, restarts, events and scheduling pressure. A Pod being Ready does not guarantee downstream database health or application SLO compliance.

For the lab, healthy means serving at the requested scale. A terminating Pod or a Pod with a failed readiness gate fails this check even when every container is ready. A valid zero-replica Deployment and a surge with extra replicas also fail this conservative check. Inspect controller conditions separately. The sample retry loop has capped delays but omits jitter, server hints and a whole-scan deadline.

The Deployment spec can set a desired replica count. ([12][doc-12])

## 8. Production SRE/DBRE cases

| Platform | Read-only diagnostics | Guardrail |
|---|---|---|
| EKS / AKS / GKE | Pod placement, rollout, API throttling | Context/namespace explicit |
| PostgreSQL StatefulSet | readiness, PVC events, replica health | No blind primary restart |
| MongoDB Operator | reconciliation status, finalizers, quorum | No unsafe stepdown |
| Elasticsearch Operator | shard allocation, storage and Pod health | No automatic index deletion |
| Kafka/MSK clients | consumer lag and connectivity | Kubernetes view alone insufficient |
| Observability stack | exporter Pods, scrape errors, OTel collector | Missing metrics are unknown |

## 9. Incident simulations

1. Wrong kubeconfig context; 2. expired token; 3. RBAC forbidden; 4. missing namespace; 5. API discovery failure; 6. API 429; 7. API 503; 8. timeout; 9. invalid selector; 10. paginated listing; 11. expired continue token; 12. infinite token loop; 13. inventory budget; 14. missing Pod metadata; 15. stale resourceVersion; 16. watch 410; 17. watch disconnect; 18. duplicate event; 19. unexpected event type; 20. Deployment not observed; 21. insufficient available replicas; 22. terminating Pod; 23. image pull failure; 24. PVC pending; 25. node pressure; 26. CrashLoopBackOff; 27. finalizer stuck; 28. leader-election split brain; 29. cross-namespace leak; 30. mistaken cluster-wide permissions.

A Kubernetes watch can continue from a resource version. ([11][doc-11]) An incident commander coordinates the response. ([13][doc-13])

A paginated Kubernetes collection can return a continuation token. ([11][doc-11])

## 10. Troubleshooting and runbooks

**Authentication:** verify chosen context, cloud identity, token expiration, certificate trust and server endpoint; never disable TLS validation.

**Authorization:** use a narrow SelfSubjectAccessReview and inspect Role/RoleBinding. Do not grant cluster-admin to fix a list permission.

**429/5xx:** inspect API server health, client QPS, Retry-After, request timeouts and concurrency; back off and reduce inventory scope.

**Pagination/watch 410:** discard expired continuation state, relist, reset resourceVersion and reconcile local cache.

**Rollout stuck:** compare desired/updated/available replicas, generation, conditions, Pod events, image pulls and capacity; request approval before rollback.

**Stateful incident:** validate quorum, PVC integrity, backups and RPO/RTO; avoid deleting Pods or finalizers as first response.

## 11. Lab and assessment

The [complete executable lab](labs/091-kubernetes-api-cloud-native-sre-dbre-lab.md) provides standalone Python, fake Kubernetes clients, offline unit tests, optional read-only live inventory adapter, incident drills and a 100-point acceptance rubric. Production use requires independent security review, supported SDK version testing, CI and operator approval.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [json — JSON encoder and decoder][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. kubernetes-client/python — [Project documentation][doc-3]
4. Kubernetes — [The Kubernetes API][doc-4]
5. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-5]
6. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-6]
7. Kubernetes — [Organizing Cluster Access Using kubeconfig Files][doc-7]
8. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-8]
9. Kubernetes — [Using RBAC Authorization][doc-9]
10. Kubernetes — [Authorization][doc-10]
11. Kubernetes — [Kubernetes API Concepts][doc-11]
12. Kubernetes — [Deployment][doc-12]
13. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-13]

### Additional reading for the chapter and lab

14. Kubernetes — [Service Accounts][doc-14]
15. Kubernetes — [Authenticating][doc-15]
16. Python 3.12 — [time — Time access and conversions][doc-16]
17. Kubernetes — [Pod][doc-17]
18. Kubernetes — [Pod Lifecycle][doc-18]
19. Kubernetes — [Deployments][doc-19]
20. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-20]
21. Python 3.12 — [unittest — Unit testing framework][doc-21]
22. Python 3.12 — [venv — Creation of virtual environments][doc-22]
23. Kubernetes — [kubectl auth can-i][doc-23]
24. Kubernetes — [Role Based Access Control Good Practices][doc-24]
25. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-25]
26. GitHub — [Secure use reference - GitHub Docs][doc-26]

[doc-1]: https://docs.python.org/3.12/library/json.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://github.com/kubernetes-client/python
[doc-4]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-5]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-6]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-7]: https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/
[doc-8]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-9]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-10]: https://kubernetes.io/docs/reference/access-authn-authz/authorization/
[doc-11]: https://kubernetes.io/docs/reference/using-api/api-concepts/
[doc-12]: https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/deployment-v1/
[doc-13]: https://sre.google/sre-book/managing-incidents/
[doc-14]: https://kubernetes.io/docs/concepts/security/service-accounts/
[doc-15]: https://kubernetes.io/docs/reference/access-authn-authz/authentication/
[doc-16]: https://docs.python.org/3.12/library/time.html
[doc-17]: https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/pod-v1/
[doc-18]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-19]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-20]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-21]: https://docs.python.org/3.12/library/unittest.html
[doc-22]: https://docs.python.org/3.12/library/venv.html
[doc-23]: https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/
[doc-24]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-25]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-26]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 090](../09-devops-sre-automation/090-python-devops-sre-automation-production-capstone.md) · [Part 10 directory](../README.md#part-10) · [Next · 092](092-python-kubernetes-controllers-operators-reconciliation-automation.md)
