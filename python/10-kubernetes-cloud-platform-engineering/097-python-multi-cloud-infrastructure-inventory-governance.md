# Chapter 097 — Python Multi-Cloud Infrastructure Inventory and Governance

## Local exercise

Merge two bookstore catalogs that both use item 42. Preserve both records by keying each on the store and item number.

## Keep both stores’ records

```python
stock = {}
for store, item, count in [("East", 42, 3), ("West", 42, 0)]:
    key = (store, item)
    if key in stock:
        raise ValueError("Repeated record")
    stock[key] = count
print(stock[("East", 42)], stock[("West", 42)])
```

Expected output

```text
3 0
```

A tuple lets the store and item number identify a record together. Using only 42 would overwrite one store’s count. If the previous snapshot was incomplete, a newly visible item might already have existed. ([1][doc-1])

[Python reference · stdtypes](https://docs.python.org/3.12/library/stdtypes.html)

[Course directory](../README.md) · [Extended lab](labs/097-multi-cloud-inventory-governance-sre-dbre-lab.md) · [Next example](098-python-multi-cloud-observability-incident-automation.md)

## Optional engineering extension

**Part 10 | Chapter 097 of 120 | Python 3.11+**

[Complete hands-on lab](labs/097-multi-cloud-inventory-governance-sre-dbre-lab.md) · [Executable project](labs/097/README.md)

## Learning objectives

Build a safe inventory and governance system across **AWS, Azure and Google Cloud**. Normalize resource identity, scope, tags/labels, ownership, configuration and capacity; detect inventory drift, compliance violations, cost exposure and orphaned assets; enforce pagination, retry budgets, deterministic reporting, dry-run, approval and idempotency.

## Reference architecture

```text
AWS boto3 read-only APIs  ──┐
Azure management SDK      ──┼──> scoped adapters / bounded pagination
GCP Python SDK            ──┘                  |
                         provider-specific records
                                    |
                      normalization + provenance
                                    |
               stable IDs / ownership / tags / policies
                                    |
                snapshot diff + compliance + FinOps
                                    |
             deterministic JSON report / advisory plan
                                    |
           authenticated approval (production extension)
                                    |
                 NO MUTATIONS in published lab
```

Sources [2][doc-2], [3][doc-3]

## 1. Normalized resource model

Use `provider`, `account_or_project`, `region`, `resource_id`, `kind`, `name`, `state`, `owner`, `environment`, `cost_center`, `monthly_cost_usd`, `capacity`, `tags` and `observed_at`. Keep original provider identifiers unchanged: AWS ARNs/instance IDs, Azure ARM IDs and GCP full resource names. A normalized identity must include provider, account/project and native ID to prevent cross-cloud collisions. Separate missing attributes from known-empty attributes. ([4][doc-4], [5][doc-5], [6][doc-6])

Do not interpret AWS tags, Azure tags and GCP labels as identical. GCP labels have naming constraints and are not a substitute for IAM. Tag casing and inherited governance vary. Normalize only after defining explicit precedence rules and preserving raw metadata.

Sources [7][doc-7], [8][doc-8], [9][doc-9]

## 2. Authentication and least privilege

**AWS:** boto3 Session, STS GetCallerIdentity, scoped IAM roles and cross-account AssumeRole with external ID where appropriate. Verify account and region before inventory. Use paginators for EC2, RDS and EKS. ([11][doc-11], [13][doc-13])

**Azure:** Microsoft Entra ID, managed identity or workload identity, Azure SDK and resource-group/subscription scoped Reader. Validate tenant, subscription and RBAC. Azure ARM resource IDs are case-insensitive for comparison, but preserve originals for audit. ([12][doc-12], [15][doc-15])

**GCP:** Application Default Credentials, Workload Identity Federation and least-privilege Compute/GKE/Cloud SQL Viewer roles. Verify project and quota project. Avoid long-lived service-account keys. ([10][doc-10], [14][doc-14])

A successful token exchange does not establish authorization to read all assets. Fail closed on unexpected account/project, and explicitly mark partial inventories caused by 403, throttling or API outages.

Product documentation [16][doc-16]

## 3. Inventory collectors and pagination

Build a provider adapter contract: `collect(scope, deadline, max_pages, max_items) -> records, warnings`. Collect only approved resource groups/projects/regions. Use SDK-native pagination with item and time budgets. AWS examples: EC2 DescribeInstances, RDS DescribeDBInstances, EKS ListClusters. Azure examples: VirtualMachines.list, ManagedClusters.list_by_resource_group, PostgreSQL Flexible Server list. GCP examples: InstancesClient.list, ClusterManagerClient.list_clusters, Cloud SQL Admin instances.list. ([17][doc-17], [18][doc-18], [19][doc-19])

The executable lab uses **synthetic records** and fake pagination for all three providers; it makes no real cloud API calls. Real adapters are documented as opt-in extensions and should be read-only.

Sources [20][doc-20]

## 4. Drift detection

Compare two complete, time-stamped snapshots using stable composite keys. Classify **added**, **removed**, **changed** and **unchanged** resources. Treat resource disappearance during partial or stale collection as **unknown**, not deletion. Ignore volatile telemetry fields when computing configuration drift; include owner, environment, cost center, state and capacity when policy-relevant. ([22][doc-22], [5][doc-5])

Use Git or a versioned CMDB as an approved desired-state source; a prior observed snapshot is not necessarily desired state. Never automatically revert a cloud resource based only on snapshot difference.

Compare snapshots only when the scope and collection filters agree. The lab normalizes Azure subscription and ARM ID case for identity, comparison and fingerprints while retaining original records. Keep case-sensitive keys for other providers. Use a region-qualified scope or full ARN for regional AWS IDs. Two incomplete scans cannot establish deletion. Observed differences can still be useful, but their counts may be lower bounds.

Sources [21][doc-21], [23][doc-23]

## 5. Compliance, ownership and tagging

Illustrative policies: production assets require owner, environment and cost center; critical databases require a backup review; public exposure needs security review; unknown owner is a governance violation. Define policy-as-code with versioned exemptions, expiration, approval and audit. Separate missing metadata from a real security vulnerability.

For SRE/DBRE, correlate ownership and lifecycle with Elasticsearch/OpenSearch clusters, PostgreSQL/RDS/Azure PostgreSQL/Cloud SQL, MongoDB and Kafka. Never delete untagged or allegedly unused resources automatically. ([7][doc-7], [8][doc-8], [24][doc-24])

Sources [9][doc-9] · Product documentation [25][doc-25], [26][doc-26], [27][doc-27]

## 6. Capacity and FinOps

Collect CPU, storage headroom, provisioned IOPS, throughput, memory, HA/replication and observed peak demand. AWS CloudWatch, Azure Monitor and GCP Cloud Monitoring have different units, time grains and metric availability. Missing telemetry is unknown. Cost proxies must be labeled as estimates, not billing: use AWS CUR/Cost Explorer, Azure Cost Management and GCP Billing Export for actual attribution. Factor reservations/commitments, network egress, storage, backups, observability and cross-region traffic. ([28][doc-28], [29][doc-29], [30][doc-30])

Sources [3][doc-3]

## 7. Retry, idempotency and governance

Retry only transient 429/5xx with bounded exponential backoff, jitter, deadlines and provider rate limits. Do not retry 401/403 without fixing authorization. Use deterministic sorted JSON, snapshot digests and idempotent reports. A proposed change should bind the exact scope, resources, action, reason, owner, rollback evidence and SHA-256 digest. The hash is not approval. Require externally authenticated, expiring approval and change-management controls for production modifications. ([32][doc-32])

**Safety:** This chapter implements advisory plans only, even if simulated approval is true.

Sources [31][doc-31], [33][doc-33]

## 8. Production incident scenarios

| Scenario | Investigation |
|---|---|
| AWS STS wrong account | Abort, verify role and account allowlist |
| Azure wrong subscription | Abort before collection |
| GCP ADC wrong project | Abort, validate project and principal |
| Cross-cloud duplicate native IDs | Use composite identity |
| Missing owner on production RDS | Raise governance finding, do not delete |
| Partial API response | Mark incomplete and suppress deletion claims |
| Pagination loop | Fail closed with bounded budget |
| Provider API 429 | Backoff with deadline |
| Stale metrics | Mark unknown, avoid rightsizing |
| Cost spike | Verify billing exports and commitment effects |
| Elasticsearch disk saturation | Check IOPS, throughput, latency and queue |
| PostgreSQL HA/failover risk | Validate backups, replicas and RPO/RTO |
| Unapproved tag remediation | Hold for approval |
| Conflicting CMDB desired state | Require owner review |

Sources [34][doc-34], [35][doc-35], [36][doc-36], [37][doc-37] · Product documentation [38][doc-38], [39][doc-39]

## 9. Operational runbooks

**Collector outage:** identify provider/scope, permission and pagination failure; preserve last good snapshot with freshness label.

**Drift spike:** validate snapshot completeness and normalizer version before opening change tickets.

**Orphaned asset:** verify ownership, application dependencies, backups, retention and change approval before any action.

**Cost anomaly:** reconcile cost with provider billing, tagging and committed discounts; check network and observability charges.

**DBRE pressure:** investigate IOPS, storage, locks, replication and workload before recommending scaling or failover.

**Approval failure:** verify signed plan, exact resource IDs, owner, rollback and expiry; no mutation.

Sources [34][doc-34], [3][doc-3]

## 10. Lab and assessment

The [Chapter 097 lab](labs/097-multi-cloud-inventory-governance-sre-dbre-lab.md) includes a complete executable Python simulator, automated tests, drift/compliance/FinOps drills, runbooks and a 100-point assessment.

**Validation boundary:** Published code is offline and uses fake providers. Real SDK integrations, CI and production validation are separate acceptance gates.

Sources [40][doc-40], [2][doc-2]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Built-in Types][doc-1]
2. OpenTelemetry — [Cloud][doc-2]
3. FinOps Foundation — [Allocation FinOps Framework Capability][doc-3]
4. AWS — [Identify AWS resources with Amazon Resource Names (ARNs) - AWS Identity and Access Management][doc-4]
5. Microsoft Learn — [Manage resources - REST - Azure Resource Manager][doc-5]
6. Google Cloud — [AIP-122: Resource names][doc-6]
7. AWS — [Tags for AWS Identity and Access Management resources - AWS Identity and Access Management][doc-7]
8. Microsoft Learn — [Use tags to organize your Azure resources and management hierarchy - Azure Resource Manager][doc-8]
9. Google Cloud — [Create and update labels for projects | Resource Manager | Google Cloud Documentation][doc-9]
10. AWS Boto3 — [Credentials][doc-10]
11. AWS — [GetCallerIdentity - AWS Security Token Service][doc-11]
12. Microsoft Learn — [Managed identities for Azure resources - Managed identities for Azure resources][doc-12]
13. Google Cloud — [Best practices for using service accounts securely | Identity and Access Management (IAM) | Google Cloud Documentation][doc-13]
14. Google Cloud — [How Application Default Credentials works | Authentication | Google Cloud Documentation][doc-14]
15. Microsoft Learn — [Azure built-in roles for General - Azure RBAC][doc-15]
16. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-16]
17. AWS Boto3 — [DescribeInstances][doc-17]
18. Microsoft Learn — [azure.mgmt.compute.operations.VirtualMachinesOperations class][doc-18]
19. Google Cloud — [Method: instances.list | Compute Engine | Google Cloud Documentation][doc-19]
20. AWS — [GetResources - Resource Groups Tagging API][doc-20]
21. AWS — [What Is AWS Config? - AWS Config][doc-21]
22. Microsoft Learn — [Overview of Azure Resource Graph - Azure Resource Graph][doc-22]
23. Google Cloud — [Cloud Asset Inventory overview | Google Cloud Documentation][doc-23]
24. Microsoft Learn — [Overview of Azure Policy - Azure Policy][doc-24]
25. OpenSearch — [Cluster Health API][doc-25]
26. Apache Kafka 4.1 — [Design][doc-26]
27. MongoDB — [serverStatus (database command) - Database Manual - MongoDB Docs][doc-27]
28. AWS — [Analyzing your costs and usage with AWS Cost Explorer - AWS Cost Management][doc-28]
29. Microsoft Learn — [Quickstart - Start using Cost Analysis - Microsoft Cost Management][doc-29]
30. Google Cloud — [Export Cloud Billing data to BigQuery | Google Cloud Documentation][doc-30]
31. AWS Boto3 — [Retries][doc-31]
32. Microsoft Learn — [Understand how Azure Resource Manager throttles requests - Azure Resource Manager][doc-32]
33. Google SRE — [Google SRE - Google Automation For Reliability][doc-33]
34. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-34]
35. AWS — [What Is AWS CloudTrail? - AWS CloudTrail][doc-35]
36. Microsoft Learn — [Activity Log in Azure Monitor - Azure Monitor][doc-36]
37. Google Cloud — [Cloud Audit Logs overview | Cloud Logging | Google Cloud Documentation][doc-37]
38. Elastic — [Tune Elasticsearch for search speed][doc-38]
39. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-39]
40. Python 3.12 — [unittest — Unit testing framework][doc-40]

### Additional reading for the chapter and lab

41. Google API Improvement Proposals — [AIP-158: Pagination][doc-41]
42. Python 3.12 — [venv — Creation of virtual environments][doc-42]
43. Python 3.12 — [hashlib — Secure hashes and message digests][doc-43]
44. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-44]
45. GitHub — [Secure use reference - GitHub Docs][doc-45]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://opentelemetry.io/docs/specs/semconv/resource/cloud/
[doc-3]: https://www.finops.org/framework/capabilities/cost-allocation/
[doc-4]: https://docs.aws.amazon.com/IAM/latest/UserGuide/reference-arns.html
[doc-5]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/manage-resources-rest
[doc-6]: https://cloud.google.com/apis/design/resource_names
[doc-7]: https://docs.aws.amazon.com/IAM/latest/UserGuide/id_tags.html
[doc-8]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/tag-resources
[doc-9]: https://docs.cloud.google.com/resource-manager/docs/creating-managing-labels
[doc-10]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/credentials.html
[doc-11]: https://docs.aws.amazon.com/STS/latest/APIReference/API_GetCallerIdentity.html
[doc-12]: https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/overview
[doc-13]: https://cloud.google.com/iam/docs/best-practices-service-accounts
[doc-14]: https://cloud.google.com/docs/authentication/application-default-credentials
[doc-15]: https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/general
[doc-16]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-17]: https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/ec2/paginator/DescribeInstances.html
[doc-18]: https://learn.microsoft.com/en-us/python/api/azure-mgmt-compute/azure.mgmt.compute.operations.virtualmachinesoperations?view=azure-python
[doc-19]: https://cloud.google.com/compute/docs/reference/rest/v1/instances/list
[doc-20]: https://docs.aws.amazon.com/resourcegroupstagging/latest/APIReference/API_GetResources.html
[doc-21]: https://docs.aws.amazon.com/config/latest/developerguide/WhatIsConfig.html
[doc-22]: https://learn.microsoft.com/en-us/azure/governance/resource-graph/overview
[doc-23]: https://cloud.google.com/asset-inventory/docs/overview
[doc-24]: https://learn.microsoft.com/en-us/azure/governance/policy/overview
[doc-25]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-26]: https://kafka.apache.org/41/design/design/
[doc-27]: https://www.mongodb.com/docs/manual/reference/command/serverStatus/
[doc-28]: https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/ce-what-is.html
[doc-29]: https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/quick-acm-cost-analysis
[doc-30]: https://cloud.google.com/billing/docs/how-to/export-data-bigquery
[doc-31]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-32]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/request-limits-and-throttling
[doc-33]: https://sre.google/sre-book/automation-at-google/
[doc-34]: https://sre.google/sre-book/managing-incidents/
[doc-35]: https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html
[doc-36]: https://learn.microsoft.com/en-us/azure/azure-monitor/platform/activity-log
[doc-37]: https://cloud.google.com/logging/docs/audit
[doc-38]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-39]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-40]: https://docs.python.org/3.12/library/unittest.html
[doc-41]: https://google.aip.dev/158
[doc-42]: https://docs.python.org/3.12/library/venv.html
[doc-43]: https://docs.python.org/3.12/library/hashlib.html
[doc-44]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-45]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 096](096-python-google-cloud-infrastructure-operations-automation.md) · [Part 10 directory](../README.md#part-10) · [Next · 098](098-python-multi-cloud-observability-incident-automation.md)
