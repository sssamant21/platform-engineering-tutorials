# Chapter 095 — Python Azure Infrastructure and Cloud Operations Automation

## Local exercise

Use a mock identity that can read a calendar but cannot edit it. Test both actions and deny an unknown action.

## Check calendar permissions

```python
from unittest.mock import Mock

identity = Mock(permissions={"calendar.read"})

def allowed(action):
    return action in identity.permissions

print(allowed("calendar.read"), allowed("calendar.edit"), allowed("other"))
```

Expected output

```text
True False False
```

The mock stands in for a signed-in user. Only listed actions pass. Add edit permission and verify the unknown action still fails. The example assumes that another component verified the identity.

Mock objects can stand in for dependencies in tests. ([1][doc-1])

[Python reference · unittest.mock](https://docs.python.org/3.12/library/unittest.mock.html)

[Course directory](../README.md) · [Extended lab](labs/095-azure-infrastructure-cloud-operations-sre-dbre-lab.md) · [Next example](096-python-google-cloud-infrastructure-operations-automation.md)

## Optional engineering extension

**Part 10 — Kubernetes, AWS, Azure and GCP | Chapter 095 of 120 | Python 3.11+**

[Hands-on lab](labs/095-azure-infrastructure-cloud-operations-sre-dbre-lab.md) · [Executable project](labs/095/README.md)

## Objectives

Build least-privilege Azure operational automation using the Azure SDK for Python, Microsoft Entra ID, managed identities, Azure Resource Manager (ARM), Virtual Machines, AKS, Azure Database for PostgreSQL Flexible Server, Azure Monitor, cost and capacity analysis. Apply pagination, retries, approval gates, idempotency, dry-run and auditability. The lab is **offline by default**; optional live inventory is read-only.

## Architecture

```text
Operator / scheduled workload
   -> Entra ID credential (managed identity / approved az login)
   -> tenant + subscription + resource-group allowlist
   -> Azure SDK clients and ARM pagination
   -> VM / AKS / PostgreSQL Flexible Server inventory
   -> Azure Monitor metrics (design exercise)
   -> capacity and cost policy evaluation
   -> advisory change plan + deterministic SHA-256 digest
   -> external approval and rollback evidence (production extension)
   -> JSON audit; zero mutations in supplied code
```

## 1. Authentication and Microsoft Entra ID

Azure SDK clients accept `TokenCredential`. In Azure-hosted workloads, select `ManagedIdentityCredential` for a managed identity or `WorkloadIdentityCredential` for a configured federated workload. On a workstation, use `AzureCliCredential` after `az login` and explicit `az account set --subscription ...`. `DefaultAzureCredential` is convenient but its chain may select an unexpected identity; verify tenant, subscription, principal and role assignment. Do not store client secrets in code, commit token caches, disable TLS or log bearer tokens.

**Authorization:** Entra ID authenticates the principal; Azure RBAC grants actions at management-group, subscription, resource-group or resource scope. A Reader role can enumerate many resources, while Monitoring Reader supports metrics; some resource-provider operations have additional requirements. Use least privilege, Privileged Identity Management, Azure Policy and scope restrictions. A managed identity cannot automatically access Kubernetes objects: AKS authentication and Kubernetes RBAC/Azure RBAC are separate checks.

WorkloadIdentityCredential supports federated workload authentication. ([2][doc-2]) AzureCliCredential uses an existing Azure CLI sign-in. ([3][doc-3])

DefaultAzureCredential tries a chain of credential sources. ([4][doc-4]) Managed identities let workloads request tokens without handling credentials. ([5][doc-5])

## 2. Azure SDK packages and clients

Install reviewed/pinned versions of `azure-identity`, `azure-mgmt-compute`, `azure-mgmt-containerservice`, `azure-mgmt-postgresqlflexibleservers==3.0.0`, `azure-monitor-querymetrics`, `azure-monitor-query` for logs and `azure-mgmt-resource`. Examples:

```python
from azure.identity import AzureCliCredential
from azure.mgmt.compute import ComputeManagementClient
from azure.mgmt.containerservice import ContainerServiceClient
from azure.mgmt.postgresqlflexibleservers import PostgreSQLManagementClient

# Placeholder for construction only. This example sends no API requests.
subscription_id = "00000000-0000-0000-0000-000000000000"
credential = AzureCliCredential()
compute = ComputeManagementClient(credential, subscription_id)
aks = ContainerServiceClient(credential, subscription_id)
postgres = PostgreSQLManagementClient(credential, subscription_id)
for client in (compute, aks, postgres, credential):
    client.close()
```

SDK import paths and API versions vary; pin and test the chosen releases. The optional adapter implements VM and AKS listing; PostgreSQL Flexible Server collection is a production extension because package compatibility and permissions vary.

PostgreSQLManagementClient exposes Flexible Server management operations. ([6][doc-6])

## 3. VM, AKS and PostgreSQL inventory

**VMs:** `virtual_machines.list(resource_group_name)` returns pageable results. Record VM name, resource ID, location, size and provisioning state; power state may require an instance-view request. Do not assume `provisioning_state` means the VM is running.

**AKS:** `managed_clusters.list_by_resource_group(resource_group_name)` returns managed clusters. Record Kubernetes version, provisioning state, node-pool count and location. Diagnose node pools, identities, networking, upgrades and control-plane API separately.

**PostgreSQL Flexible Server:** use the supported `PostgreSQLManagementClient.servers.list_by_resource_group` for the installed SDK version. Record SKU, storage, HA, backup retention, state and maintenance configuration. Azure Database for PostgreSQL Single Server is retired; do not use old Single Server examples.

Every inventory run must enforce subscription, resource-group, region and item/page/time budgets. SDK pageable iterators may fetch additional pages lazily; limit processing and avoid dumping full resource objects with sensitive configuration.

The lab checks both subscription and resource group in each returned ARM ID, ignoring casing in the prefix. It uses a restricted ASCII subset for resource group names. A successful provisioning operation can leave a VM stopped. Check instance view for power state and a separate application probe for readiness.

Flexible Server is a managed PostgreSQL service. ([7][doc-7]) AKS groups worker nodes into node pools. ([8][doc-8])

Azure distinguishes stopped from deallocated virtual machines for billing. ([9][doc-9]) VirtualMachinesOperations provides list_all for subscription inventory. ([10][doc-10])

AKS workload identity uses federation to access Azure resources. ([11][doc-11])

## 4. Azure Monitor and diagnostics

Use `MetricsClient` from `azure.monitor.querymetrics` with the regional metrics endpoint and `query_resources`. Group resource IDs by subscription, region and resource type. Version 2.0.0 of `azure-monitor-query` removed the metrics clients. Keep `LogsQueryClient` for logs. Depending on resource support, request CPU, memory where available, disk latency/IOPS, AKS node metrics and PostgreSQL CPU/storage/connections. Validate aggregation, unit, time grain, dimension, timestamp freshness, empty series and missing-data policy. Azure Monitor diagnostic settings, Log Analytics and Application Insights provide complementary logs/traces; do not assume metrics are enabled or complete.

For DBRE, correlate PostgreSQL connections, locks, replication, storage and latency with VM/AKS node pressure. For Elasticsearch/OpenSearch on Azure VMs, storage SKU, provisioned IOPS/throughput and disk queue depth are critical; CPU-only scaling is insufficient.

MetricsClient supports querying metrics for multiple resources. ([12][doc-12]) Azure Monitor stores platform metrics as time series. ([13][doc-13])

Azure Monitor Query supports log queries. ([14][doc-14]) Azure Monitor Query Metrics provides a metrics client. ([15][doc-15])

## 5. Capacity and FinOps

Evaluate utilization, storage headroom, quotas, AKS node-pool capacity, VM SKU availability and zone redundancy. Use Cost Management Query/Exports for authoritative subscription costs and budgets, with appropriate permissions and billing latency. A synthetic hourly-rate calculation is a **planning proxy**, not actual Azure billing. Consider disks, snapshots, network egress, Log Analytics ingestion, reservations, savings plans and licensing.

Cost Analysis can group and filter Azure spending. ([16][doc-16])

## 6. Pagination, retries and idempotency

Azure SDK pageable operations should be consumed with explicit resource budgets. For reads or safely replayable operations, handle transient 429/500/502/503/504 with capped exponential backoff and jitter, respecting Retry-After where available. Do not retry authorization failures (401/403) or invalid requests. Use request timeouts and per-service concurrency limits. For real mutations, Azure ARM long-running operations return pollers; record operation IDs, inspect final state, and do not repeat ambiguous writes blindly.

Azure Resource Manager can return HTTP 429 when throttling requests. ([17][doc-17])

## 7. Dry-run, approvals and audit

Bind a proposed change to subscription, resource group, resource ID, action, incident ID, expected state, rollback plan and approver. Hash canonical JSON to produce a deterministic plan fingerprint; **the hash is not authorization**. Require authenticated, expiring approval outside the program, independent change governance, backup and SLO checks. The lab accepts simulated approval flags but **never calls write APIs**.

## 8. Production incident simulations

| Scenario | Required response |
|---|---|
| Wrong subscription/tenant | Stop before inventory |
| Managed identity token unavailable | Diagnose federation/identity, no secret fallback |
| Azure RBAC 403 | Inspect scoped role assignments |
| ARM API 429 | Bounded retry and reduce concurrency |
| Pageable API loop or item flood | Fail closed |
| VM provisioning failed | Check Activity Log, VM extensions, disk/network |
| AKS node pool not ready | Inspect quota, CNI, identity and events |
| AKS API login fails | Check Entra ID and Kubernetes authorization |
| PostgreSQL storage saturation | Validate capacity, HA, backup, IOPS |
| PostgreSQL failover | Inspect HA and replication before remediation |
| Azure Monitor missing metrics | Mark unknown, not healthy |
| Cost spike | Correlate Cost Management and resource changes |
| Elasticsearch on Standard SSD | Investigate IOPS, throughput and queue |
| Unauthorized production change | Reject, audit, escalate |

Azure role assignments apply at a specified scope. ([18][doc-18]) An incident commander coordinates the response. ([19][doc-19])

## 9. Troubleshooting runbooks

**Identity/RBAC:** verify `az account show`, tenant, subscription, managed identity, role scope and token audience. Do not grant Owner to fix read access.

**VM/AKS:** inspect provisioning status, Activity Log, node-pool health, quota, identity, CNI and storage before change.

**PostgreSQL:** inspect HA, storage headroom, active sessions, IOPS/latency, backups and replication. Never restart a primary solely because one metric is high.

**Azure Monitor:** verify resource URI, metric namespace, dimensions, time grain, aggregation and data freshness; label missing telemetry unknown.

**Cost:** verify resource tags, scope, billing delay, disk and egress costs, reservations and budget alerts.

**Change approval:** check exact resource ID, expected state, rollback evidence, expiry and authenticated authorization before any production mutation.

The Azure Activity Log records control plane events. ([20][doc-20])

## 10. Lab and assessment

The [Chapter 095 hands-on lab](labs/095-azure-infrastructure-cloud-operations-sre-dbre-lab.md) provides executable Python, offline tests, optional read-only VM/AKS SDK adapter, incident drills, runbooks and a **100-point assessment**.

**Scope:** Live PostgreSQL inventory, Azure Monitor queries and Cost Management integration are documented extension exercises, not implemented API calls. No live Azure mutation is included.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [unittest.mock — mock object library][doc-1]
2. Microsoft Learn — [azure.identity.WorkloadIdentityCredential class][doc-2]
3. Microsoft Learn — [azure.identity.AzureCliCredential class][doc-3]
4. Microsoft Learn — [azure.identity.DefaultAzureCredential class][doc-4]
5. Microsoft Learn — [Managed identities for Azure resources - Managed identities for Azure resources][doc-5]
6. Microsoft Learn — [azure.mgmt.postgresqlflexibleservers.PostgreSQLManagementClient class][doc-6]
7. Microsoft Learn — [What Is Azure Database for PostgreSQL flexible server? - Azure Database for PostgreSQL][doc-7]
8. Microsoft Learn — [Azure Kubernetes Service (AKS) Core Concepts - Azure Kubernetes Service][doc-8]
9. Microsoft Learn — [States and billing status - Azure Virtual Machines][doc-9]
10. Microsoft Learn — [azure.mgmt.compute.operations.VirtualMachinesOperations class][doc-10]
11. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-11]
12. Microsoft Learn — [azure.monitor.querymetrics.MetricsClient class][doc-12]
13. Microsoft Learn — [Metrics in Azure Monitor - Azure Monitor][doc-13]
14. Microsoft Learn — [Azure Monitor Query client library for Python][doc-14]
15. Microsoft Learn — [Azure Monitor Query Metrics client library for Python][doc-15]
16. Microsoft Learn — [Quickstart - Start using Cost Analysis - Microsoft Cost Management][doc-16]
17. Microsoft Learn — [Understand how Azure Resource Manager throttles requests - Azure Resource Manager][doc-17]
18. Microsoft Learn — [What is Azure role-based access control (Azure RBAC)?][doc-18]
19. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-19]
20. Microsoft Learn — [Activity Log in Azure Monitor - Azure Monitor][doc-20]

### Additional reading for the chapter and lab

21. Python 3.12 — [Built-in Types][doc-21]
22. Microsoft Learn — [Azure built-in roles for General - Azure RBAC][doc-22]
23. Microsoft Learn — [azure.mgmt.containerservice.operations.ManagedClustersOperations class][doc-23]
24. Microsoft Learn — [Naming rules and restrictions for Azure resources - Azure Resource Manager][doc-24]
25. Google SRE — [Google SRE - Google Automation For Reliability][doc-25]
26. Python 3.12 — [hashlib — Secure hashes and message digests][doc-26]
27. PostgreSQL current — [Failover][doc-27]
28. Python 3.12 — [unittest — Unit testing framework][doc-28]
29. Microsoft Learn — [Credential chains in the Azure Identity library for Python - Python on Azure][doc-29]
30. RFC Editor — [RFC 9110: HTTP Semantics][doc-30]
31. Python 3.12 — [venv — Creation of virtual environments][doc-31]
32. Microsoft Learn — [Manage resources - REST - Azure Resource Manager][doc-32]
33. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-33]
34. GitHub — [Secure use reference - GitHub Docs][doc-34]

[doc-1]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-2]: https://learn.microsoft.com/en-us/python/api/azure-identity/azure.identity.workloadidentitycredential?view=azure-python
[doc-3]: https://learn.microsoft.com/en-us/python/api/azure-identity/azure.identity.azureclicredential?view=azure-python
[doc-4]: https://learn.microsoft.com/en-us/python/api/azure-identity/azure.identity.defaultazurecredential?view=azure-python
[doc-5]: https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/overview
[doc-6]: https://learn.microsoft.com/en-us/python/api/azure-mgmt-postgresqlflexibleservers/azure.mgmt.postgresqlflexibleservers.postgresqlmanagementclient?view=azure-python
[doc-7]: https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/overview
[doc-8]: https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts
[doc-9]: https://learn.microsoft.com/en-us/azure/virtual-machines/states-billing
[doc-10]: https://learn.microsoft.com/en-us/python/api/azure-mgmt-compute/azure.mgmt.compute.operations.virtualmachinesoperations?view=azure-python
[doc-11]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-12]: https://learn.microsoft.com/en-us/python/api/azure-monitor-querymetrics/azure.monitor.querymetrics.metricsclient?view=azure-python
[doc-13]: https://learn.microsoft.com/en-us/azure/azure-monitor/metrics/data-platform-metrics
[doc-14]: https://learn.microsoft.com/en-us/python/api/overview/azure/monitor-query-readme?view=azure-python
[doc-15]: https://learn.microsoft.com/en-us/python/api/overview/azure/monitor-querymetrics-readme?view=azure-python
[doc-16]: https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/quick-acm-cost-analysis
[doc-17]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/request-limits-and-throttling
[doc-18]: https://learn.microsoft.com/en-us/azure/role-based-access-control/overview
[doc-19]: https://sre.google/sre-book/managing-incidents/
[doc-20]: https://learn.microsoft.com/en-us/azure/azure-monitor/platform/activity-log
[doc-21]: https://docs.python.org/3.12/library/stdtypes.html
[doc-22]: https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/general
[doc-23]: https://learn.microsoft.com/en-us/python/api/azure-mgmt-containerservice/azure.mgmt.containerservice.operations.managedclustersoperations?view=azure-python
[doc-24]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/resource-name-rules
[doc-25]: https://sre.google/sre-book/automation-at-google/
[doc-26]: https://docs.python.org/3.12/library/hashlib.html
[doc-27]: https://www.postgresql.org/docs/current/warm-standby-failover.html
[doc-28]: https://docs.python.org/3.12/library/unittest.html
[doc-29]: https://learn.microsoft.com/en-us/azure/developer/python/sdk/authentication/credential-chains
[doc-30]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-31]: https://docs.python.org/3.12/library/venv.html
[doc-32]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/manage-resources-rest
[doc-33]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-34]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 094](094-python-aws-infrastructure-cloud-operations-automation.md) · [Part 10 directory](../README.md#part-10) · [Next · 096](096-python-google-cloud-infrastructure-operations-automation.md)
