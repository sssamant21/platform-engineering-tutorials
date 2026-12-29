# Chapter 094 — Python AWS Infrastructure and Cloud Operations Automation

## Local exercise

Model a paged library catalog as two lists and a next-page token. Stop on the final page and detect a repeated token.

## Follow a page token

```python
pages = {None: (["Atlas"], "more"), "more": (["Poems"], None)}
token = None
seen = set()
while True:
    titles, token = pages[token]
    print(titles)
    if token is None:
        break
    if token in seen:
        raise ValueError("Repeated token")
    seen.add(token)
```

Expected output

```text
['Atlas']
['Poems']
```

The initial request has no token. Each response tells you how to continue. Replace the final None with `"more"` to see the loop check. For this exercise, add a page limit as a second guard. A set detects repeated tokens, but a service could keep returning new ones.

A set holds distinct hashable objects and supports membership tests. ([1][doc-1])

[Python reference · tracking visited tokens with sets](https://docs.python.org/3.12/library/stdtypes.html#set-types-set-frozenset)

[Course directory](../README.md) · [Extended lab](labs/094-aws-infrastructure-cloud-operations-sre-dbre-lab.md) · [Next example](095-python-azure-infrastructure-cloud-operations-automation.md)

## Optional engineering extension

**Part 10 — Kubernetes, AWS, Azure and GCP | Chapter 094/120 | Python 3.11+**

[Complete hands-on lab](labs/094-aws-infrastructure-cloud-operations-sre-dbre-lab.md) · [Executable project](labs/094/README.md)

## Objectives

Use Python and boto3 to build safe, bounded, least-privilege AWS operational tooling for identity, EC2, EKS, RDS, CloudWatch, capacity, cost and incident diagnostics. Practice pagination, rate limiting, idempotency, approval gates, dry-run, auditability and failure recovery.

## Architecture

```text
Approved operator / scheduled job
    -> AWS SSO / IAM role / STS AssumeRole
    -> account+region+resource scope validation
    -> boto3 session + per-service clients
    -> paginated EC2/EKS/RDS inventory
    -> CloudWatch metric observations
    -> capacity/cost diagnostics + policy evaluation
    -> JSON report + signed change request (production extension)
    -> default dry-run; no mutations in executable lab
```

The included executable project is an **offline AWS-shaped fake-client simulator**. A separate opt-in adapter demonstrates real **read-only** boto3 inventory with explicit AWS profile and region. No AWS mutations are implemented.

## 1. AWS SDK fundamentals

boto3 sessions resolve identity via explicit profiles, environment credentials, instance/task roles or workload identity. For a workstation, use AWS IAM Identity Center (SSO) and named profiles. For EKS Pods, prefer IRSA or EKS Pod Identity, not node-wide credentials. Avoid static access keys, hard-coded secrets and printing credential fields.

Use `boto3.Session(profile_name=...,region_name=...)` and service clients: `sts`, `ec2`, `eks`, `rds`, `cloudwatch` and `ce` (Cost Explorer). `sts.get_caller_identity()` confirms the current account and ARN; do not infer permission from successful authentication. Cross-account `AssumeRole` requires explicit trust and least-privilege role policy. Restrict approved account IDs and regions.

Use botocore `Config(retries={"mode":"standard","total_max_attempts":3},connect_timeout=3,read_timeout=10)` and application-level deadlines. Never stack uncontrolled retries.

In a botocore `Config` object, `total_max_attempts=3` allows the initial request and up to two retries for one SDK operation. In that same object `max_attempts=3` allows three retries after the initial request. The shared AWS configuration file and `AWS_MAX_ATTEMPTS` count the initial call. Each page can require another request, so budget the entire scan separately.

In Botocore configuration, total_max_attempts includes the initial call. ([2][doc-2]) Boto3 can resolve credentials through profiles and environment variables. ([3][doc-3])

EKS Pod Identity associates a service account with an IAM role. ([4][doc-4]) Botocore separates connection and read timeouts. ([5][doc-5])

## 2. Inventory and pagination

**EC2:** `describe_instances` returns Reservations containing Instances; use a paginator and bounded max items/pages. Extract instance ID, state, instance type, VPC/subnet, private IP and tags while redacting sensitive metadata.

**EKS:** `list_clusters` is paginated; `describe_cluster` yields status/version/endpoint and control-plane metadata. Node groups and Fargate profiles are separate APIs. Do not log private endpoint credentials or token data.

**RDS:** `describe_db_instances` is paginated; inspect identifier, engine/version, instance class, Multi-AZ, storage, status and backup retention. Aurora clusters require `describe_db_clusters`; an RDS DB instance alone does not capture Aurora topology. Never stop/delete production databases from inventory automation.

All collectors should enforce account, region, page and record budgets; detect malformed responses and duplicate identifiers. Pagination consistency is not a transactional snapshot.

The live exercise checks an account number before inventory. Confirm the expected role separately. Its read calls need `ec2:DescribeInstances`, `eks:ListClusters`, `eks:DescribeCluster` and `rds:DescribeDBInstances`. EKS listing returns names, so each name costs a separate describe call for status. The item limit stops an oversized scan with an error. The offline page limit does not apply to SDK iterators. Restrict output access because the ARN and resource IDs identify infrastructure.

The EC2 DescribeInstances paginator can iterate over response pages. ([6][doc-6]) EKS ListClusters supports paginated results. ([7][doc-7])

EKS ListClusters uses nextToken to continue a listing. ([8][doc-8]) DescribeDBInstances returns instance metadata. ([9][doc-9])

DescribeCluster returns information about one EKS cluster. ([10][doc-10])

## 3. Monitoring and CloudWatch

CloudWatch `get_metric_data` retrieves metric time series. EC2 CPUUtilization, RDS CPUUtilization, FreeStorageSpace, DatabaseConnections, ReadLatency and WriteLatency can help diagnose incidents. Check dimensions, unit, statistic, period, timestamp freshness, datapoint count and missing-data policy. EKS control-plane metrics and container/node metrics require appropriate add-ons and telemetry setup.

Use Prometheus/OpenTelemetry for app-level latency, errors and SLOs. Do not treat absent CloudWatch data as zero utilization or a healthy service. Correlate CloudWatch with Kubernetes events, PostgreSQL replication/locks, MongoDB WiredTiger, Elasticsearch disk IOPS, and Kafka lag.

RDS FreeStorageSpace is in bytes. Divide by 1,000,000,000 for the exercise’s decimal GB or by 1,073,741,824 for GiB and adjust the threshold accordingly. RDS ReadLatency and WriteLatency use seconds per operation. Multiply by 1,000 before comparing with milliseconds.

RDS publishes CPUUtilization to CloudWatch. ([11][doc-11]) CloudWatch exposes EC2 monitoring metrics. ([12][doc-12])

## 4. Capacity and FinOps

Track EC2 instance type and fleet size, RDS allocated storage and free space, EKS node capacity, CPU utilization and historical demand. Cost Explorer `get_cost_and_usage` is account/permission/region dependent and billing data can lag. Treat a simple hourly estimate as a **planning proxy**, not actual billed cost. Reserved Instances, Savings Plans, storage, data transfer, NAT, licenses and regional prices require authoritative billing data.

Set thresholds for CPU, storage, latency and cost growth; require time-window evidence before recommending rightsizing. Capacity is constrained by peak demand, memory, IOPS, failover headroom and SLOs, not CPU alone.

Cost Explorer queries specify a time period and granularity. ([13][doc-13]) Cost Explorer reports cost and usage over time. ([14][doc-14])

## 5. Retries and idempotency

Use boto3 paginators and SDK retry policy for throttling and transient service failures. Bound retries, page counts and overall execution time. A 403/AccessDenied is an authorization issue, not a retry candidate. For ambiguous writes, reconcile authoritative state before retry; use API idempotency tokens where supported. The lab intentionally has no mutating AWS operations.

In a Boto3 retry configuration, total_max_attempts includes the first attempt. ([15][doc-15])

## 6. Approval gates and dry-run

A production change plan binds account, region, resource ARN, intended action, current state, expected version, rollback, owner, approval expiration and audit correlation. Compute a canonical SHA-256 plan fingerprint, then require **independently authenticated approval**. A fingerprint or CLI flag is not an authorization mechanism.

Default to read-only and dry-run. For high-risk DBRE actions (RDS failover, cluster deletion, storage changes, IAM grants), require human approval, backups, maintenance windows, blast-radius review and recovery evidence.

hashlib provides SHA-256 digests. ([16][doc-16])

## 7. AWS IAM and STS security

- Use dedicated roles with least-privilege actions and resource conditions where supported.
- Grant `ec2:DescribeInstances`, `eks:ListClusters`, `eks:DescribeCluster` and `rds:DescribeDBInstances` only where needed. Add `cloudwatch:GetMetricData` for the separate metrics exercise. `sts:GetCallerIdentity` requires no explicit allow.
- Be aware that many Describe/List APIs require `Resource:"*"`; compensate with account/region boundaries, SCPs, permission boundaries and output filtering.
- Log role ARN and request IDs, never session tokens or secrets.
- Validate assumed account ID and role ARN before collecting cross-account inventory.

GetCallerIdentity returns the caller ARN and account. ([17][doc-17]) AWS recommends temporary credentials and least privilege. ([18][doc-18])

EC2 authorization depends on the action and supported resources and conditions. ([19][doc-19])

## 8. Production incident simulations

| Scenario | Investigation and guardrail |
|---|---|
| STS wrong account | Reject before discovery |
| Expired SSO session | Reauthenticate, do not fall back to static keys |
| AccessDenied | Inspect IAM trust/permission boundary |
| EC2 throttling | Bounded retry and page budget |
| EKS cluster DEGRADED | Check control plane, nodes, events |
| RDS storage pressure | Check FreeStorageSpace, IOPS, backup/maintenance |
| Aurora writer failover | Check cluster writer, replica lag, endpoint |
| CloudWatch missing datapoints | Mark unknown, do not assume healthy |
| EC2 CPU sustained high | Correlate load, scaling and memory |
| Cost spike | Verify CUR/Cost Explorer attribution and lag |
| AWS regional outage | Validate dependencies and DR plan |
| MongoDB/Elasticsearch on EC2 | Correlate IOPS/latency with workload |

An incident commander coordinates the response. ([20][doc-20])

## 9. Runbooks

**Credential/STS failure:** verify AWS SSO profile, session validity, caller identity, approved account and region. Never echo secrets.

**Inventory failure:** verify service permissions, pagination tokens, API throttling, region availability and budgets; preserve partial-data warning.

**EKS incident:** check cluster status, node groups, add-ons, Kubernetes events and API reachability. Avoid blind node termination.

**RDS incident:** check storage/IOPS, connections, replication, backup and failover health. Do not restart a production primary without an approved plan.

**Cost anomaly:** correlate resource inventory with Cost Explorer/CUR, Savings Plans and tags; confirm billing lag before conclusions.

**CloudWatch missing data:** validate metric dimensions, periods, namespace and permissions; escalate unknown telemetry.

## 10. Assessment and next chapter

The [hands-on lab](labs/094-aws-infrastructure-cloud-operations-sre-dbre-lab.md) contains executable offline code, unit tests, opt-in read-only boto3 adapter, incident drills, runbooks and a **100-point assessment**.

**Validation boundary:** Source publication and offline tests are distinct from live AWS validation. No cloud account access or production changes are required for the default lab.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. AWS Boto3 — [Retries][doc-2]
3. AWS Boto3 — [Credentials][doc-3]
4. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-4]
5. AWS Botocore — [Config Reference][doc-5]
6. AWS Boto3 — [DescribeInstances][doc-6]
7. AWS Boto3 — [ListClusters][doc-7]
8. AWS — [ListClusters - Amazon EKS][doc-8]
9. AWS — [DescribeDBInstances - Amazon Relational Database Service][doc-9]
10. AWS — [DescribeCluster - Amazon EKS][doc-10]
11. AWS — [Amazon CloudWatch metrics for Amazon RDS - Amazon Relational Database Service][doc-11]
12. AWS — [CloudWatch metrics that are available for your instances - Amazon Elastic Compute Cloud][doc-12]
13. AWS — [GetCostAndUsage - AWS Billing and Cost Management][doc-13]
14. AWS — [Analyzing your costs and usage with AWS Cost Explorer - AWS Cost Management][doc-14]
15. AWS — [Retries][doc-15]
16. Python 3.12 — [hashlib — Secure hashes and message digests][doc-16]
17. AWS — [GetCallerIdentity - AWS Security Token Service][doc-17]
18. AWS — [Security best practices in IAM - AWS Identity and Access Management][doc-18]
19. AWS — [Actions, resources, and condition keys for Amazon EC2 - Service Authorization Reference][doc-19]
20. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-20]

### Additional reading for the chapter and lab

21. AWS — [DescribeDBClusters - Amazon Relational Database Service][doc-21]
22. AWS — [GetMetricData - Amazon CloudWatch][doc-22]
23. Google SRE — [Google SRE - Google Automation For Reliability][doc-23]
24. AWS — [What Is AWS CloudTrail? - AWS CloudTrail][doc-24]
25. Apache Kafka 4.1 — [Monitoring][doc-25]
26. Elastic — [Stack monitoring][doc-26]
27. MongoDB — [serverStatus (database command) - Database Manual - MongoDB Docs][doc-27]
28. Python 3.12 — [unittest — Unit testing framework][doc-28]
29. Python 3.12 — [venv — Creation of virtual environments][doc-29]
30. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-30]
31. GitHub — [Secure use reference - GitHub Docs][doc-31]
32. Python 3.12 — [Built-in Types · set-types-set-frozenset][doc-32]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-3]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/credentials.html
[doc-4]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-5]: https://botocore.amazonaws.com/v1/documentation/api/latest/reference/config.html
[doc-6]: https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/ec2/paginator/DescribeInstances.html
[doc-7]: https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/eks/paginator/ListClusters.html
[doc-8]: https://docs.aws.amazon.com/eks/latest/APIReference/API_ListClusters.html
[doc-9]: https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_DescribeDBInstances.html
[doc-10]: https://docs.aws.amazon.com/eks/latest/APIReference/API_DescribeCluster.html
[doc-11]: https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-metrics.html
[doc-12]: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/viewing_metrics_with_cloudwatch.html
[doc-13]: https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_GetCostAndUsage.html
[doc-14]: https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/ce-what-is.html
[doc-15]: https://docs.aws.amazon.com/boto3/latest/guide/retries.html
[doc-16]: https://docs.python.org/3.12/library/hashlib.html
[doc-17]: https://docs.aws.amazon.com/STS/latest/APIReference/API_GetCallerIdentity.html
[doc-18]: https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html
[doc-19]: https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonec2.html
[doc-20]: https://sre.google/sre-book/managing-incidents/
[doc-21]: https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_DescribeDBClusters.html
[doc-22]: https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_GetMetricData.html
[doc-23]: https://sre.google/sre-book/automation-at-google/
[doc-24]: https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html
[doc-25]: https://kafka.apache.org/41/operations/monitoring/
[doc-26]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-27]: https://www.mongodb.com/docs/manual/reference/command/serverStatus/
[doc-28]: https://docs.python.org/3.12/library/unittest.html
[doc-29]: https://docs.python.org/3.12/library/venv.html
[doc-30]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-31]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-32]: https://docs.python.org/3.12/library/stdtypes.html#set-types-set-frozenset

---

[Previous · 093](093-python-kubernetes-deployment-gitops-release-automation.md) · [Part 10 directory](../README.md#part-10) · [Next · 095](095-python-azure-infrastructure-cloud-operations-automation.md)
