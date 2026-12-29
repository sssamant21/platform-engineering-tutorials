# Chapter 086 — Python Kubernetes and Container Automation

## Local exercise

Compare a desired number of print copies with a completed count. Request only the difference and return zero when the counts match.

## Print only missing copies

```python
def needed(desired, completed):
    if any(type(n) is not int or n < 0 for n in (desired, completed)):
        raise ValueError("Use nonnegative whole numbers")
    return max(0, desired - completed)

print([needed(5, done) for done in (2, 5, 6)])
```

Expected output

```text
[3, 0, 0]
```

The difference is never negative. If two copies are still printing, counting completed copies alone can cause duplicates. Extend the calculation to subtract pending copies too.

The max function returns the largest argument. ([1][doc-1]) Set difference keeps elements that occur in the first set but not the second. ([2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/functions.html#max) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/086-kubernetes-container-automation-sre-devops-dbre-lab.md) · [Next example](087-python-infrastructure-monitoring-metrics-alert-automation.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Chapter 086/120 | Python 3.11+**

## Outcomes

Build a read-only Kubernetes and Docker inventory tool with Kubernetes Python client, Docker SDK for Python, scoped API authentication, namespace pagination, Deployment rollout readiness, Pod health, watch-stream recovery, rate limiting, retries, dry-run and automated tests. Understand why reconciliation and idempotency matter before adding write operations.

[Hands-on lab](labs/086-kubernetes-container-automation-sre-devops-dbre-lab.md) | [Standalone project](labs/086/README.md)

The record cap limits distinct results kept in memory. Checking for an extra distinct result can fetch another page. Repeated records and SDK retries still consume time. Set a separate deadline for the whole job and treat any partial inventory as unsafe for removal decisions.

## Architecture

```text
SRE operator / CI service account
  -> validated CLI / explicit scope / dry-run
  -> Kubernetes adapter (CoreV1Api, AppsV1Api)
      -> list pods + deployments (continue token pagination)
      -> resourceVersion watch (bounded timeout and 410 recovery)
      -> desired vs observed rollout health
  -> Docker adapter (Docker Engine API)
      -> local container inventory (authorized socket)
  -> canonical records + partial / errors / JSON report
  -> metrics, alerts, runbook and approved remediation
```

This lab is **read-only** and its default execution uses injected fake clients. It does not change deployments, restart containers or require a live cluster. An optional live client performs explicitly approved read-only calls.

A Kubernetes watch can continue from a resource version. ([3][doc-3])

## 1. Kubernetes client and authentication

Install the official `kubernetes` Python package. For local approved use, `config.load_kube_config(context=...)` reads kubeconfig; in Pods, `config.load_incluster_config()` uses a mounted service account. Use only trusted kubeconfig files. The live lab requires either an explicit context or `--in-cluster`. Its namespaced Role needs only `list` on core `pods` and `apps` group `deployments`. Add `watch` or `get` only for separate features that use those verbs. Avoid cluster-admin, long-lived static tokens and arbitrary context selection. Kubernetes RBAC is enforced by the API server, not by CLI dry-run. Never log kubeconfig, tokens or certificate private keys.

Python Kubernetes client versions generally follow Kubernetes API release lines; validate compatibility with the server. Some client calls are synchronous; do not block an `asyncio` event loop with them without appropriate thread offloading.

The Kubernetes Python client can load a kubeconfig file. ([4][doc-4]) Kubernetes recommends granting only the RBAC permissions needed. ([5][doc-5])

## 2. Pods and Deployment inventory

`CoreV1Api.list_namespaced_pod(namespace=...,limit=...,_continue=...)` and `AppsV1Api.list_namespaced_deployment` return list objects with `items` and `metadata._continue`. Continue until the token is empty; a 410 ResourceExpired may require a fresh list and deduplication. Kubernetes list responses may represent a consistent snapshot when following continue tokens, but a restarted list after expiry is a new snapshot. Bound pages, objects, wall-clock time and output size.

For Pods inspect `metadata.name`, `status.phase`, container statuses, readiness and restart counts; `Running` alone does not imply Ready. For Deployments compare `status.observed_generation` with `metadata.generation`, `status.updated_replicas`, `status.ready_replicas`, `status.available_replicas` and `spec.replicas`. Do not call a rollout healthy until the controller has observed the intended generation and desired updated/available replicas are reached. Zero-replica Deployments are valid but should be classified as intentionally scaled down rather than serving traffic.

The Deployment spec can set a desired replica count. ([6][doc-6]) A paginated Kubernetes collection can return a continuation token. ([3][doc-3])

A Pod phase summarizes its lifecycle state. ([7][doc-7])

## 3. Docker SDK

`docker.from_env()` connects to the configured Docker daemon and `client.containers.list(all=True)` enumerates containers. Docker socket access is highly privileged and often effectively root-equivalent. Never mount `/var/run/docker.sock` into an untrusted workload or expose it over unauthenticated TCP. Use Docker SDK only on authorized local hosts; Kubernetes production workloads should be inspected through Kubernetes APIs rather than assuming Docker is the node runtime. Modern Kubernetes uses CRI runtimes such as containerd.

The exercise marks a terminating Pod unhealthy even if a previous Ready condition remains. Its conservative Deployment check requires a positive desired count and equal total, updated, ready and available counts for an observed generation. A valid scale-to-zero or a rolling update with surge can fail this local policy. Docker `running` describes process state only. Verify the daemon selected by `docker.from_env()`, which can be remote.

The Docker SDK can start a container with containers.run. ([8][doc-8]) The Docker SDK can read connection settings from the environment. ([9][doc-9])

Docker daemon access is security-sensitive. ([10][doc-10])

## 4. Watch streams and resourceVersion

The Kubernetes watch API streams `ADDED`, `MODIFIED`, `DELETED` and `BOOKMARK` events. A robust watcher performs an initial list, records the list resourceVersion, watches with a finite timeout, handles disconnects and 410 Gone by relisting, and reconnects with bounded exponential backoff. Watch events are **not** a durable exactly-once queue. Reconcile desired state and use stable object UID/resourceVersion to deduplicate. Avoid unbounded in-memory event accumulation.

## 5. Retry, rate limiting and API load

Use short connect/read timeouts, bounded retries for 429/5xx/network failures and honor `Retry-After`. Do not retry 401/403 as transient errors. Watch/list requests can put load on kube-apiserver and etcd; limit QPS, concurrency, pages and namespace scope. In Kubernetes Python client, configuration can set `client_side_validation`, connection pool sizing and request timeouts; these are not substitutes for server-side RBAC. Coordinate SDK-level and application-level retries.

## 6. Idempotency, dry-run and safety

Dry-run must not initialize a network client or perform API calls. Read-only inventory can be repeated without mutating cluster state, but observations may change between scans. For future writes, use server-side dry-run where supported, resourceVersion preconditions, server-side apply field ownership, rollout checkpoints, policy admission and explicit change approval. Never implement a generic "delete unhealthy pod" action based only on status.

## 7. SRE/DBRE scenarios

- **PostgreSQL StatefulSets:** inspect PVC mount health, readiness and storage pressure; do not restart a primary without replication/failover planning.
- **Elasticsearch/OpenSearch:** correlate Pod readiness with shard allocation and storage IOPS, not Pod state alone.
- **MongoDB:** identify operator-managed members and avoid manual Pod deletion that bypasses quorum/backup checks.
- **Kafka:** check broker Pods, partitions and lag before rolling maintenance.
- **AKS/EKS/GKE:** verify workload identity, namespace RBAC, rollout generations, autoscaler events and managed-control-plane API quotas.

Workload Identity Federation lets GKE workloads access Google Cloud services. ([11][doc-11]) AKS workload identity uses federation to access Azure resources. ([12][doc-12])

Kafka exposes consumer lag metrics for monitoring. ([13][doc-13]) EKS Pod Identity associates a service account with an IAM role. ([14][doc-14])

PostgreSQL reports backend state and waits through pg_stat_activity. ([15][doc-15]) Yellow health means primary shards are assigned but some replicas are missing. ([16][doc-16])

## 8. Incident drills

1. kubeconfig missing; 2. wrong context; 3. expired token; 4. namespace 403; 5. list pagination; 6. 410 expired continue token; 7. Pod Running but not Ready; 8. CrashLoopBackOff; 9. image pull failure; 10. Deployment observedGeneration lag; 11. insufficient available replicas; 12. zero desired replicas; 13. watch disconnect; 14. watch 410 Gone; 15. duplicate watch event; 16. API 429; 17. apiserver 503; 18. TLS certificate failure; 19. Docker socket permission denied; 20. Docker daemon unavailable; 21. large namespace memory pressure; 22. Pod eviction; 23. StatefulSet quorum risk; 24. accidental cross-namespace scan.

An expired resource version can require a fresh list before resuming a watch. ([3][doc-3]) An incident commander coordinates the response. ([17][doc-17])

## 9. Troubleshooting

| Signal | Investigate | Response |
|---|---|---|
| 403 Forbidden | service-account RBAC and namespace | Check list on pods and deployments |
| Pod Running, not Ready | probes, container statuses, dependencies | Inspect events and application logs |
| Deployment stalled | generation, updated/ready/available replicas | Check scheduling, probes, quota and PDB |
| 410 Gone | expired continue token / resourceVersion | Re-list and restart bounded watch |
| API throttling | QPS, pagination, concurrent scanners | Reduce rate and respect Retry-After |
| Docker connection refused | daemon/socket access | Validate authorized local daemon |
| Large inventory | page and record budgets | Emit partial and scope smaller |
| TLS failure | CA bundle, hostname, kubeconfig | Repair trust; never disable verification |

A kubeconfig context combines a cluster, user and optional namespace. ([18][doc-18])

## 10. Runbooks

**Inventory preflight:** verify context, cluster identity, namespace, approved service account and read-only verbs. Run offline dry-run before any live access.

**Stalled rollout:** inspect generation, replicas, Pod events, quota, scheduling and dependencies; use approved rollback procedure rather than blind restart.

**Watch recovery:** bound stream timeout, handle 410 by relist, reset resourceVersion and deduplicate.

**API overload:** stop excessive scans, reduce concurrency/QPS and check control-plane latency.

**Docker daemon incident:** check authorized socket and daemon health; never expose daemon TCP endpoint without proper TLS and access controls.

A client may need to relist after a watch returns HTTP 410. ([3][doc-3])

## 11. Lab and assessment

[Chapter 086 lab](labs/086-kubernetes-container-automation-sre-devops-dbre-lab.md) provides actual source files, deterministic fake clients, offline tests, optional live read-only adapters, incident simulations, runbooks and a 100-point assessment. Tests and live integration are not assumed executed merely because files were published.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Kubernetes — [Kubernetes API Concepts][doc-3]
4. kubernetes-client/python — [Project documentation][doc-4]
5. Kubernetes — [Role Based Access Control Good Practices][doc-5]
6. Kubernetes — [Deployment][doc-6]
7. Kubernetes — [Pod Lifecycle][doc-7]
8. Docker SDK for Python — [Containers][doc-8]
9. Docker SDK for Python — [Client][doc-9]
10. Docker — [Docker Engine security][doc-10]
11. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-11]
12. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-12]
13. Apache Kafka 4.1 — [Monitoring][doc-13]
14. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-14]
15. PostgreSQL current — [The Cumulative Statistics System][doc-15]
16. OpenSearch — [Cluster Health API][doc-16]
17. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-17]
18. Kubernetes — [Organizing Cluster Access Using kubeconfig Files][doc-18]

### Additional reading for the chapter and lab

19. Kubernetes — [Using RBAC Authorization][doc-19]
20. Kubernetes — [Lease][doc-20]
21. Kubernetes — [Deployments][doc-21]
22. Google SRE — [Google SRE - Google Automation For Reliability][doc-22]
23. Elastic — [Get cluster statistics][doc-23]
24. MongoDB — [Backup Methods for a Self-Managed Deployment - Database Manual - MongoDB Docs][doc-24]
25. Python 3.12 — [unittest — Unit testing framework][doc-25]
26. Kubernetes — [Object Names and IDs][doc-26]
27. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-27]
28. GitHub — [Secure use reference - GitHub Docs][doc-28]
29. Python 3.12 — [Built-in Functions · max][doc-29]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://kubernetes.io/docs/reference/using-api/api-concepts/
[doc-4]: https://github.com/kubernetes-client/python
[doc-5]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-6]: https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/deployment-v1/
[doc-7]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-8]: https://docker-py.readthedocs.io/en/stable/containers.html
[doc-9]: https://docker-py.readthedocs.io/en/stable/client.html
[doc-10]: https://docs.docker.com/engine/security/
[doc-11]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-12]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-13]: https://kafka.apache.org/41/operations/monitoring/
[doc-14]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-15]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-16]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-17]: https://sre.google/sre-book/managing-incidents/
[doc-18]: https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/
[doc-19]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-20]: https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/lease-v1/
[doc-21]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-22]: https://sre.google/sre-book/automation-at-google/
[doc-23]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cluster-stats
[doc-24]: https://www.mongodb.com/docs/manual/core/backups/
[doc-25]: https://docs.python.org/3.12/library/unittest.html
[doc-26]: https://kubernetes.io/docs/concepts/overview/working-with-objects/names/
[doc-27]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-28]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-29]: https://docs.python.org/3.12/library/functions.html#max

---

[Previous · 085](085-python-cloud-infrastructure-automation-aws-azure-gcp.md) · [Part 9 directory](../README.md#part-9) · [Next · 087](087-python-infrastructure-monitoring-metrics-alert-automation.md)
