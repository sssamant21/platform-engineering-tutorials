# Chapter 096 — Python Google Cloud Infrastructure and Operations Automation

## Local exercise

Group photo metadata by album. Use a fake paginated client and verify that an empty page with a next token does not end the scan.

## Keep scanning after an empty page

```python
from collections import Counter

pages = {1: (["Park"], 2), 2: ([], 3), 3: (["Park", "Lake"], None)}
counts = Counter()
page = 1
seen = set()
while page is not None:
    if page in seen:
        raise ValueError("Repeated page")
    seen.add(page)
    albums, page = pages[page]
    counts.update(albums)
print(dict(counts))
```

Expected output

```text
{'Park': 2, 'Lake': 1}
```

The second page has no photos but still points to page three. Stopping at an empty list would miss Lake. Add the repeated-token check from Chapter 094 before using changing data.

Counter.update adds counts to those already stored. ([1][doc-1]) A set holds distinct hashable objects and supports membership tests. ([2][doc-2])

[Python reference · collections](https://docs.python.org/3.12/library/collections.html)

[Course directory](../README.md) · [Extended lab](labs/096-gcp-infrastructure-operations-sre-dbre-lab.md) · [Next example](097-python-multi-cloud-infrastructure-inventory-governance.md)

## Optional engineering extension

**Part 10 — Kubernetes, AWS, Azure and GCP | Chapter 096/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/096-gcp-infrastructure-operations-sre-dbre-lab.md) · [Executable project](labs/096/README.md)

## Learning objectives

Implement safe Google Cloud operations using Python SDKs, Application Default Credentials (ADC), IAM and Workload Identity Federation, Compute Engine, GKE, Cloud SQL for PostgreSQL, Cloud Monitoring, inventory, capacity, FinOps and incident diagnostics. Apply pagination, bounded retries, approval gates, dry-run, idempotency and audit evidence.

## Architecture

```text
Workstation / CI / GKE workload
   -> ADC / Workload Identity Federation / attached service account
   -> project + region + zone allowlist
   -> read-only Google Cloud Python clients
   -> Compute Engine + GKE + Cloud SQL inventory
   -> Cloud Monitoring observations and cost context
   -> capacity/SLO policy -> advisory change fingerprint
   -> independently approved plan (production extension)
   -> audit JSON / no cloud writes in lab
```

The executable project provides a fully offline fake API and an optional explicitly authorized **read-only** Google Cloud SDK adapter. It does not modify GCP resources.

Google Cloud distinguishes the project ID from the project number. ([3][doc-3])

## 1. Authentication, IAM and Workload Identity

Use `google.auth.default()` for ADC after selecting the correct identity. Workstations may use `gcloud auth application-default login` with approved user credentials. Production workloads should use attached service accounts or **Workload Identity Federation** (including Workload Identity Federation for GKE) rather than downloaded service-account JSON keys. A GKE Kubernetes service account can be authorized through federation and IAM policies; Kubernetes RBAC and Google Cloud IAM are distinct.

Validate `project_id`, quota project, principal and allowed resource scope. Avoid logging tokens or service-account keys. Restrict service account impersonation, use IAM Conditions where appropriate and monitor IAM audit logs.

Workload Identity Federation lets GKE workloads access Google Cloud services. ([4][doc-4]) The gcloud CLI can set up local Application Default Credentials. ([5][doc-5])

Application Default Credentials can use a file specified by GOOGLE_APPLICATION_CREDENTIALS. ([6][doc-6]) Google recommends reducing reliance on service account keys. ([7][doc-7])

## 2. Google Cloud Python SDK clients

Representative packages: `google-cloud-compute`, `google-cloud-container`, `google-cloud-sql-connector` (for database connections, not Cloud SQL Admin inventory), `google-api-python-client` (Cloud SQL Admin API), `google-cloud-monitoring` and `google-auth`.

```python
from google.auth.credentials import AnonymousCredentials
from google.cloud import compute_v1, container_v1, monitoring_v3

# Offline construction only. These credentials cannot authorize cloud calls.
credentials = AnonymousCredentials()
instances = compute_v1.InstancesClient(credentials=credentials)
clusters = container_v1.ClusterManagerClient(credentials=credentials)
metrics = monitoring_v3.MetricServiceClient(credentials=credentials)
for client in (instances, clusters, metrics):
    client.transport.close()
```

The optional live adapter uses Application Default Credentials. Its broad OAuth scope does not grant IAM permissions; IAM roles still determine allowed operations. Prefer the least-privilege roles needed for Compute Viewer, Kubernetes Engine Viewer, Cloud SQL Viewer and Monitoring Viewer, scoped to approved projects.

InstancesClient provides methods for listing VM instances. ([8][doc-8])

## 3. Compute Engine inventory

List VM instances per approved zone using `InstancesClient.list(project=...,zone=...)` or an aggregated list with proper scope filtering. Inspect instance name, machine type, status, zone, disk attachments and labels. VM `RUNNING` is not evidence that the application is healthy. Enforce maximum zones, pages, records and runtime. Never print startup scripts or instance metadata containing secrets.

Compute Engine lists instances by project and zone and supports page tokens. ([9][doc-9])

## 4. GKE inventory and reliability

Use `ClusterManagerClient.list_clusters(parent="projects/PROJECT/locations/LOCATION")` to enumerate GKE clusters. Inspect status, release channel, control-plane version, node-pool health, autoscaling and networking. Distinguish zonal and regional clusters; GKE node pools and Kubernetes workloads require additional API calls and permissions.

For SRE incidents, correlate GKE control plane, nodes, HPA/VPA, Pod scheduling, CNI, persistent disks, Cloud Monitoring and app-level SLIs. Do not blindly delete nodes or restart stateful workloads.

Use a zone such as `us-central1-a` for this adapter. A regional cluster in `us-central1` requires its own query. The GKE list response carries a cluster collection and can report missing zones. Stop on missing coverage. Compute instance listing uses a pager. The lab rejects a different ADC default project as a local safeguard. Matching project IDs alone cannot verify the principal or permissions.

ClusterManagerClient provides list_clusters. ([10][doc-10]) A GKE list response contains cluster records. ([11][doc-11])

A Google Cloud region contains zones. ([12][doc-12]) GKE lists clusters under a project and location. ([13][doc-13])

## 5. Cloud SQL for PostgreSQL

Use Cloud SQL Admin API `instances.list(project=...)` to inspect PostgreSQL engine, instance state, region, tier, HA, backups, storage and flags. The Python Cloud SQL Connector manages database connectivity; it does not replace the Admin API for infrastructure inventory. Before failover or maintenance, verify backup/PITR, replicas, RPO/RTO, storage headroom and application reconnect behavior.

Cloud SQL lists instances by project. ([14][doc-14])

## 6. Cloud Monitoring and SLOs

Use `MetricServiceClient.list_time_series` for resource metric types such as Compute CPU utilization, Cloud SQL CPU/storage and GKE resource metrics where enabled. Specify project, filter, interval, aggregation and view. Reject stale, empty or mismatched time series; missing data means **unknown**, not healthy. For service reliability, correlate request availability, p95/p99 latency, saturation and error-budget burn with infrastructure metrics.

Check the metric descriptor before applying thresholds. For example, a Compute Engine CPU utilization fraction of 0.85 becomes 85 in the lab’s percent inputs. Convert units once at ingestion and retain both the original unit and sample time.

MetricServiceClient provides list_time_series. ([15][doc-15]) A time series query specifies an interval and a filter. ([16][doc-16])

Cloud Monitoring catalogs metric types and their labels. ([17][doc-17])

## 7. Capacity and FinOps

Assess Compute machine type, disk size/IOPS, GKE node-pool capacity, Cloud SQL storage and HA headroom, quotas and regional availability. Billing Export to BigQuery provides detailed cost analysis; Cloud Billing APIs and budgets have distinct capabilities and access. A synthetic hourly-rate cost proxy is **not** actual billed cost. Include network egress, logging, persistent disks, reservations/commitments, licensing and storage backups.

Cloud Billing can export billing data to BigQuery. ([18][doc-18])

## 8. Pagination, retries and idempotency

Google Cloud client iterators may automatically fetch pages. Bound page/item budgets and API deadlines. For reads or safely replayable operations, retry transient 429/500/502/503/504 with exponential backoff and jitter; respect retry hints. Do not retry 403. For mutations, use request IDs where supported, poll long-running operations and reconcile authoritative state after ambiguous results. The lab intentionally has no write API path.

Google’s pagination guidance uses an opaque token to request the next page. ([19][doc-19])

## 9. Dry-run, approval and audit

Bind a plan to project, zone/location, resource ID, action, incident, expected state, owner and rollback evidence. Hash canonical JSON to identify the exact proposal. The digest does **not** authenticate approval. Require externally authenticated, expiring approvals and least-privilege service identities before production writes. All lab actions remain advisory, including when simulated approval is true.

## 10. Production incident simulations

| Incident | Expected investigation |
|---|---|
| ADC resolves wrong project | Stop and verify identity |
| Workload Identity permission denied | Inspect IAM binding and federation |
| Compute API throttling | Bounded retry and quota |
| GKE control-plane degradation | Inspect cluster/node-pool state |
| GKE Pod scheduling failure | Diagnose quota, affinity, CNI and PVC |
| Cloud SQL disk pressure | Check storage growth, IOPS and backups |
| Cloud SQL failover | Validate HA and reconnect |
| Cloud Monitoring missing samples | Mark unknown |
| Cost spike | Reconcile Billing Export and changes |
| Region outage | Apply reviewed DR/RPO/RTO plan |
| Elasticsearch on GCE disk latency | Correlate disk limits and query load |
| PostgreSQL connection exhaustion | Check Cloud SQL limits, pooling, locks |

An incident commander coordinates the response. ([20][doc-20])

## 11. Operational runbooks

**ADC/IAM:** inspect principal, ADC project, quota project, IAM role and federation. Avoid JSON key fallback.

**Compute:** inspect instance state, serial console/operations, disks, quotas and monitoring. No blind restart.

**GKE:** inspect cluster, node pools, Kubernetes events, networking, workloads and control-plane permissions. ()

**Cloud SQL:** inspect storage, CPU, sessions, replication, backup/PITR, HA and maintenance windows.

**Cloud Monitoring:** validate filter, metric type, resource labels, interval, aggregation and sample freshness.

**FinOps:** reconcile project labels, BigQuery Billing Export, commitments and billing delay.

**Change governance:** confirm exact scope, independent approval, rollback, SLO and audit before any write.

## 12. Assessment and validation

The [complete lab](labs/096-gcp-infrastructure-operations-sre-dbre-lab.md) includes executable offline Python, unit tests, optional read-only SDK inventory, incident drills, runbooks and a **100-point final assessment**.

**Boundary:** Cloud SQL Admin, Cloud Monitoring and billing live adapters are explained as extension exercises, not implemented. Live GCP write operations are not provided.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [collections — Container datatypes][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Google Cloud — [Create projects | Resource Manager | Google Cloud Documentation][doc-3]
4. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-4]
5. Google Cloud — [Set up ADC for a local development environment | Authentication | Google Cloud Documentation][doc-5]
6. Google Cloud — [How Application Default Credentials works | Authentication | Google Cloud Documentation][doc-6]
7. Google Cloud — [Best practices for using service accounts securely | Identity and Access Management (IAM) | Google Cloud Documentation][doc-7]
8. Google Cloud — [Class InstancesClient (1.59.0) | Python client libraries | Google Cloud Documentation][doc-8]
9. Google Cloud — [Method: instances.list | Compute Engine | Google Cloud Documentation][doc-9]
10. Google Cloud — [Class ClusterManagerClient (2.67.0) | Python client libraries | Google Cloud Documentation][doc-10]
11. Google Cloud — [Class ListClustersResponse (2.67.0) | Python client libraries | Google Cloud Documentation][doc-11]
12. Google Cloud — [Regions and zones | Compute Engine | Google Cloud Documentation][doc-12]
13. Google Cloud — [Method: projects.locations.clusters.list | Google Kubernetes Engine (GKE) | Google Cloud Documentation][doc-13]
14. Google Cloud — [Method: instances.list | Cloud SQL for PostgreSQL | Google Cloud Documentation][doc-14]
15. Google Cloud — [Class MetricServiceClient (2.32.0) | Python client libraries | Google Cloud Documentation][doc-15]
16. Google Cloud — [Method: projects.timeSeries.list | Cloud Monitoring | Google Cloud Documentation][doc-16]
17. Google Cloud — [Google Cloud metrics: API prefix is C | Cloud Monitoring | Google Cloud Documentation][doc-17]
18. Google Cloud — [Export Cloud Billing data to BigQuery | Google Cloud Documentation][doc-18]
19. Google API Improvement Proposals — [AIP-158: Pagination][doc-19]
20. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-20]

### Additional reading for the chapter and lab

21. Google Cloud — [IAM overview | Identity and Access Management (IAM) | Google Cloud Documentation][doc-21]
22. Google Cloud — [Cloud Audit Logs overview | Cloud Logging | Google Cloud Documentation][doc-22]
23. Google SRE — [Google SRE - Google Automation For Reliability][doc-23]
24. Python 3.12 — [hashlib — Secure hashes and message digests][doc-24]
25. Kubernetes — [Pod Lifecycle][doc-25]
26. Python 3.12 — [unittest — Unit testing framework][doc-26]
27. RFC Editor — [RFC 9110: HTTP Semantics][doc-27]
28. Python 3.12 — [venv — Creation of virtual environments][doc-28]
29. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-29]
30. GitHub — [Secure use reference - GitHub Docs][doc-30]

[doc-1]: https://docs.python.org/3.12/library/collections.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://cloud.google.com/resource-manager/docs/creating-managing-projects
[doc-4]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-5]: https://docs.cloud.google.com/docs/authentication/set-up-adc-local-dev-environment
[doc-6]: https://cloud.google.com/docs/authentication/application-default-credentials
[doc-7]: https://cloud.google.com/iam/docs/best-practices-service-accounts
[doc-8]: https://cloud.google.com/python/docs/reference/compute/latest/google.cloud.compute_v1.services.instances.InstancesClient
[doc-9]: https://cloud.google.com/compute/docs/reference/rest/v1/instances/list
[doc-10]: https://cloud.google.com/python/docs/reference/container/latest/google.cloud.container_v1.services.cluster_manager.ClusterManagerClient
[doc-11]: https://docs.cloud.google.com/python/docs/reference/container/latest/google.cloud.container_v1.types.ListClustersResponse
[doc-12]: https://cloud.google.com/compute/docs/regions-zones
[doc-13]: https://cloud.google.com/kubernetes-engine/docs/reference/rest/v1/projects.locations.clusters/list
[doc-14]: https://cloud.google.com/sql/docs/postgres/admin-api/rest/v1/instances/list
[doc-15]: https://docs.cloud.google.com/python/docs/reference/monitoring/latest/google.cloud.monitoring_v3.services.metric_service.MetricServiceClient
[doc-16]: https://cloud.google.com/monitoring/api/ref_v3/rest/v3/projects.timeSeries/list
[doc-17]: https://docs.cloud.google.com/monitoring/api/metrics_gcp_c
[doc-18]: https://cloud.google.com/billing/docs/how-to/export-data-bigquery
[doc-19]: https://google.aip.dev/158
[doc-20]: https://sre.google/sre-book/managing-incidents/
[doc-21]: https://cloud.google.com/iam/docs/overview
[doc-22]: https://cloud.google.com/logging/docs/audit
[doc-23]: https://sre.google/sre-book/automation-at-google/
[doc-24]: https://docs.python.org/3.12/library/hashlib.html
[doc-25]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-26]: https://docs.python.org/3.12/library/unittest.html
[doc-27]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-28]: https://docs.python.org/3.12/library/venv.html
[doc-29]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-30]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 095](095-python-azure-infrastructure-cloud-operations-automation.md) · [Part 10 directory](../README.md#part-10) · [Next · 097](097-python-multi-cloud-infrastructure-inventory-governance.md)
