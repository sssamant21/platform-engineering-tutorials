# Chapter 100 — Python Cloud-Native Platform Engineering Production Capstone

## Local exercise

Combine two mock suppliers into a stock report. Mark it incomplete if one supplier fails and avoid treating missing items as sold out.

## Report missing stock

```python
def stock(read):
    try:
        return read()
    except TimeoutError:
        return None

def offline():
    raise TimeoutError

counts = [stock(lambda: 0), stock(offline)]
print(counts)
print(all(count is not None for count in counts))
```

Expected output

```text
[0, None]
False
```

Zero is a known quantity. None signals a missing response. [Run the stock report](stock-report/README.md) to combine both suppliers and keep their item numbers distinct.

[Python reference · TimeoutError](https://docs.python.org/3.12/library/exceptions.html#TimeoutError)

[Course directory](../README.md) · [Extended lab](labs/100-cloud-native-platform-engineering-production-capstone-lab.md) · [Next example](../11-production-security-performance/101-python-production-security-architecture-secure-coding.md)

For the optional lab, distinguish meeting a target from having budget left. Nine successes in ten meet a 90% target exactly. The remaining error budget is zero.

Sources [1][doc-1], [2][doc-2]

## Optional engineering extension

**Part 10 final chapter | Chapter 100/120 | Python 3.11+**

[Complete hands-on lab](labs/100-cloud-native-platform-engineering-production-capstone-lab.md) · [Executable capstone project](labs/100/README.md)

## Learning outcomes and scope

Integrate Chapters 091–099 into an enterprise SRE/DevOps/DBRE operating model spanning Kubernetes, AWS, Azure and GCP. Design reliable read-only cloud inventory, GitOps reconciliation, OpenTelemetry and cloud monitoring, SLO/error-budget analysis, IAM and secrets governance, capacity/FinOps, incident correlation, approval-gated remediation and reproducible runbooks. ([4][doc-4], [5][doc-5])

**Execution boundary:** The runnable capstone is an **offline, deterministic simulation**, not a live production controller. It contains no provider SDK integrations, Kubernetes API writes, secret value retrieval or cloud mutation functions. Real production adapters are an explicitly separate engineering phase.

Sources [3][doc-3]

## Architecture

```text
AWS STS / EC2 / EKS / RDS / CloudWatch ──┐
Azure Entra / AKS / PostgreSQL / Monitor ├─> scoped collectors (design)
GCP IAM / GKE / Cloud SQL / Monitoring ──┤             |
Kubernetes API / Argo CD / Flux ─────────┘             v
                                     normalized resource inventory
                                               |
                     ┌─────────────────────────┼──────────────────────┐
                     v                         v                      v
             GitOps revision drift     telemetry/SLO/incident   IAM/secrets audit
                     |                         |                      |
                     └─────────────────────────┼──────────────────────┘
                                               v
                              capacity + synthetic FinOps + policy
                                               |
                              SHA-256 scoped advisory change plan
                                               |
                     owner + independent approver + expiry + rollback
                                               |
                        immutable report; ZERO writes in published lab
```

Sources [6][doc-6], [3][doc-3], [7][doc-7] · Product documentation [8][doc-8]

## 1. Inventory and cloud identity

AWS boto3 STS `GetCallerIdentity`, EC2/RDS/EKS read-only paginators; Azure `azure-identity` and management clients scoped by tenant/subscription/resource group; GCP ADC and Compute/GKE/Cloud SQL read-only SDKs scoped by project/zone. Kubernetes Python client lists workloads with explicit cluster context and namespace. **These SDK integrations are architectural exercises, not executable code in the published simulator.**

Use a composite identity of provider, scope and native ID; preserve original resource IDs, audit provenance and collection completeness. A partial inventory must never imply a resource was deleted. Bound pages/items, deadlines and retries; retry transient 429/5xx with jitter and respect Retry-After, not authorization failures. ([9][doc-9], [10][doc-10], [11][doc-11])

Sources [6][doc-6] · Product documentation [12][doc-12]

## 2. Kubernetes and GitOps reconciliation

Represent desired Git revision and observed workload revision. Argo CD can detect differences without automatically applying them. Review automated sync and self-heal settings. Flux Kustomizations reconcile on their configured interval unless suspended. Detect drift, health degradation, failed syncs, unhealthy Pods, readiness failures, insufficient PDBs and rollback constraints. Use immutable image digests, change ownership, promotion gates and staged canaries. ([14][doc-14])

**Do not blindly auto-revert drift:** production emergencies and uncommitted hotfixes require human reconciliation. The offline lab compares two revision strings and raises a finding; it does not connect to Argo CD, Flux or Kubernetes.

Sources [13][doc-13], [15][doc-15], [16][doc-16]

## 3. Observability, OpenTelemetry and SLOs

AWS CloudWatch, Azure Monitor and Google Cloud Monitoring expose different dimensions, time grains and quotas. Normalize metric semantics, validate freshness and preserve source evidence. Use OpenTelemetry traces to correlate dependencies; a shared timestamp or service name is **not proof of causality**. ([18][doc-18])

For request availability, `SLI = (total−bad)/total`. For target `T`, budget events `= total × (1−T)`. A measured-window consumption ratio `= bad/budget`. Production SLO paging should use multi-window burn-rate thresholds and appropriate minimum traffic, not only a single-window consumption ratio. Treat missing data as unknown, not zero or healthy.

For this exercise, use disjoint traffic for one service and one objective. Supply one aggregate per provider, scope, service and interval end. Identical replays count once and contradictory counts are rejected. The three sample feeds have 26 failures in 30,000 requests. At 99.9% that allows 30 failures and consumes about 86.7% of this window’s budget. A positive failure count creates an investigation candidate even when the SLO passes. Real paging needs a separate policy.

Sources [4][doc-4], [17][doc-17], [19][doc-19] · Product documentation [20][doc-20]

## 4. Incident automation and deduplication

Normalize provider, scope, service and time. Deduplicate exact repeated signals and group service/time buckets to propose incident clusters. Preserve tenant/environment, trace IDs and source alerts in production. Correlate with deployment timeline, database latency, storage throughput and application SLIs before attributing root cause. ([21][doc-21])

Examples: RDS PostgreSQL connection exhaustion; Azure AKS Pod scheduling failure; GCP Cloud SQL disk saturation; Elasticsearch shard/merge pressure; cross-cloud API latency and Kafka backlog. Always establish impact and blast radius before action. ()

Sources [22][doc-22] · Product documentation [23][doc-23]

## 5. IAM, secrets and compliance

Prefer AWS IAM roles, Azure managed identities, GCP Workload Identity Federation and Kubernetes workload identities over static keys. Review RBAC and policy scopes. Never log credentials or fetch secret payloads merely to assess compliance. Enforce production ownership, audit logging, credential age and reviewed rotation policy. Kubernetes Secret base64 encoding is not encryption. ([24][doc-24], [25][doc-25], [26][doc-26])

A real rotation requires staged issuance, consumer validation, overlapping credentials when supported, version-aware rollback, application connection pool refresh and post-rotation monitoring. The simulator reports metadata-only policy findings.

Sources [5][doc-5], [27][doc-27] · Product documentation [28][doc-28]

## 6. Capacity and FinOps

Review CPU, memory, storage headroom, IOPS, throughput, quota, HA/replica headroom, backup retention and workload growth. For DBRE, differentiate query latency from storage saturation and account for large Elasticsearch shards, PostgreSQL WAL/replication lag and MongoDB cache behavior. ()

The lab sums **synthetic** monthly cost estimates; it does not query AWS CUR/Cost Explorer, Azure Cost Management or GCP Billing Export. Production rightsizing requires billing reconciliation, reserved/committed discounts, egress, backups, observability charges and SLO evidence.

Sources [29][doc-29], [30][doc-30], [31][doc-31], [7][doc-7] · Product documentation [32][doc-32]

## 7. Approval, idempotency, safety and audit

Separate `observe → propose → approve → execute → verify → rollback`. The published simulator implements **observe/propose** and a simulated approval gate only. A SHA-256 plan fingerprint binds provider, scope, resource, action, ticket and expected revision; it is not an authenticated signature. Require independent approver, expiry, reviewed rollback and blast-radius constraints. Even if `dry_run=False` and simulated approval succeeds, the lab returns zero writes.

Production integration must add authenticated approvals, scoped write adapters, leader election/leases, conflict detection, audit retention, bounded retry, idempotency keys, verification, rollback and security review.

Sources [21][doc-21], [33][doc-33], [34][doc-34]

## 8. Production incident scenarios

| Scenario | Safe investigation |
|---|---|
| AWS STS wrong account | Stop, validate role and account allowlist |
| Azure wrong subscription | Stop before collection |
| GCP ADC wrong project | Verify principal and project |
| Kubernetes API 403 | Review context, namespace and RBAC |
| Partial inventory | Mark unknown, suppress deletion conclusions |
| GitOps revision mismatch | Review deployment, drift and sync health |
| SLO budget exhaustion | Validate traffic, burn window and impact |
| Repeated multi-cloud alerts | Deduplicate and preserve provenance |
| RDS PostgreSQL storage pressure | Inspect storage, WAL, IOPS and backup |
| Azure AKS scheduling failure | Inspect node capacity, taints, quotas, PVCs |
| GCP Cloud SQL latency | Inspect CPU, storage, connections and HA |
| Elasticsearch shard pressure | Review shard size, merge, IOPS and queries |
| Credential rotation outage | Stop revocation, validate consumer rollback |
| Audit logging disabled | Open compliance incident and investigate gap |
| Cost anomaly | Reconcile cloud billing and resource ownership |
| Unauthorized remediation | Hold and audit |

Sources [21][doc-21], [35][doc-35], [17][doc-17] · Product documentation [36][doc-36], [37][doc-37]

## 9. Operational runbooks

**Collector outage:** validate scope, IAM/RBAC, quota, API latency, clock skew, pagination and completeness. Keep last good snapshot with freshness metadata.

**GitOps deployment failure:** check desired revision, controller sync, rollout health, probes, PDBs, canary SLO and rollback feasibility.

**SLO/incident response:** establish customer impact, telemetry completeness, trace/deployment context and escalation. Document uncertain causality. ([21][doc-21])

**DBRE saturation:** review disk latency, IOPS, connections, locks, replica lag, shard pressure, backups and RPO/RTO before failover or scaling.

**Secrets incident:** contain, audit, identify consumers, rotate with staged validation and rollback; never print values. ([5][doc-5])

**Cost/capacity:** compare provider billing exports, demand, headroom, discounts and service SLO before rightsizing.

**Approval failure:** check plan digest, exact resource, ticket, expected revision, approver independence, expiry and rollback; no writes.

Sources [7][doc-7]

## 10. Capstone deliverables and acceptance

The [hands-on lab](labs/100-cloud-native-platform-engineering-production-capstone-lab.md) and [executable project](labs/100/README.md) include a deterministic offline multi-cloud inventory, drift, SLO, incident, IAM/secrets and FinOps pipeline, **55 automated tests**, production simulations, runbooks and a 100-point assessment.

See the [validation record](../STATUS.md) for local test results and pending integrations. ([38][doc-38], [33][doc-33])

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Built-in Exceptions][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. OpenGitOps — [OpenGitOps principles][doc-3]
4. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-4]
5. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-5]
6. OpenTelemetry — [Cloud][doc-6]
7. FinOps Foundation — [Allocation FinOps Framework Capability][doc-7]
8. PostgreSQL current — [The Cumulative Statistics System][doc-8]
9. AWS — [Identify AWS resources with Amazon Resource Names (ARNs) - AWS Identity and Access Management][doc-9]
10. Microsoft Learn — [Manage resources - REST - Azure Resource Manager][doc-10]
11. Google Cloud — [AIP-122: Resource names][doc-11]
12. AWS Boto3 — [Credentials][doc-12]
13. Kubernetes — [Controllers][doc-13]
14. Argo CD — [Automated Sync Policy - Argo CD - Declarative GitOps CD for Kubernetes][doc-14]
15. Flux — [Kustomization][doc-15]
16. Flux — [Helm Releases][doc-16]
17. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-17]
18. OpenTelemetry — [Tracing API][doc-18]
19. Python 3.12 — [decimal — Decimal fixed-point and floating-point arithmetic][doc-19]
20. OpenTelemetry — [Traces][doc-20]
21. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-21]
22. Prometheus — [Alertmanager][doc-22]
23. Apache Kafka 4.1 — [Design][doc-23]
24. Kubernetes — [Good practices for Kubernetes Secrets][doc-24]
25. AWS — [IAM roles for service accounts - Amazon EKS][doc-25]
26. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-26]
27. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-27]
28. AWS — [Security best practices in IAM - AWS Identity and Access Management][doc-28]
29. AWS — [Analyzing your costs and usage with AWS Cost Explorer - AWS Cost Management][doc-29]
30. Microsoft Learn — [Quickstart - Start using Cost Analysis - Microsoft Cost Management][doc-30]
31. Google Cloud — [Export Cloud Billing data to BigQuery | Google Cloud Documentation][doc-31]
32. MongoDB — [serverStatus (database command) - Database Manual - MongoDB Docs][doc-32]
33. Google SRE — [Google SRE - Google Automation For Reliability][doc-33]
34. Python 3.12 — [hashlib — Secure hashes and message digests][doc-34]
35. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-35]
36. Elastic — [Size your Elasticsearch shards][doc-36]
37. Kubernetes — [Using RBAC Authorization][doc-37]
38. Python 3.12 — [unittest — Unit testing framework][doc-38]

### Additional reading for the chapter and lab

39. Google SRE — [Google SRE - Defining slo: service level objective meaning][doc-39]
40. Python 3.12 — [Execution model][doc-40]
41. OpenTelemetry — [Signals][doc-41]
42. Python 3.12 — [venv — Creation of virtual environments][doc-42]
43. AWS — [What Is AWS Config? - AWS Config][doc-43]
44. Microsoft Learn — [Overview of Azure Resource Graph - Azure Resource Graph][doc-44]
45. Google Cloud — [Cloud Asset Inventory overview | Google Cloud Documentation][doc-45]
46. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-46]
47. GitHub — [Secure use reference - GitHub Docs][doc-47]
48. Python 3.12 — [Built-in Types][doc-48]
49. Python 3.12 — [Built-in Exceptions · TimeoutError][doc-49]

[doc-1]: https://docs.python.org/3.12/library/exceptions.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://opengitops.dev/
[doc-4]: https://sre.google/workbook/implementing-slos/
[doc-5]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-6]: https://opentelemetry.io/docs/specs/semconv/resource/cloud/
[doc-7]: https://www.finops.org/framework/capabilities/cost-allocation/
[doc-8]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-9]: https://docs.aws.amazon.com/IAM/latest/UserGuide/reference-arns.html
[doc-10]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/manage-resources-rest
[doc-11]: https://cloud.google.com/apis/design/resource_names
[doc-12]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/credentials.html
[doc-13]: https://kubernetes.io/docs/concepts/architecture/controller/
[doc-14]: https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/
[doc-15]: https://fluxcd.io/flux/components/kustomize/kustomizations/
[doc-16]: https://fluxcd.io/flux/components/helm/helmreleases/
[doc-17]: https://sre.google/workbook/alerting-on-slos/
[doc-18]: https://opentelemetry.io/docs/specs/otel/trace/api/
[doc-19]: https://docs.python.org/3.12/library/decimal.html
[doc-20]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-21]: https://sre.google/sre-book/managing-incidents/
[doc-22]: https://prometheus.io/docs/alerting/latest/alertmanager/
[doc-23]: https://kafka.apache.org/41/design/design/
[doc-24]: https://kubernetes.io/docs/concepts/security/secrets-good-practices/
[doc-25]: https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html
[doc-26]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-27]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-28]: https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html
[doc-29]: https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/ce-what-is.html
[doc-30]: https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/quick-acm-cost-analysis
[doc-31]: https://cloud.google.com/billing/docs/how-to/export-data-bigquery
[doc-32]: https://www.mongodb.com/docs/manual/reference/command/serverStatus/
[doc-33]: https://sre.google/sre-book/automation-at-google/
[doc-34]: https://docs.python.org/3.12/library/hashlib.html
[doc-35]: https://sre.google/workbook/incident-response/
[doc-36]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-37]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-38]: https://docs.python.org/3.12/library/unittest.html
[doc-39]: https://sre.google/sre-book/service-level-objectives/
[doc-40]: https://docs.python.org/3.12/reference/executionmodel.html
[doc-41]: https://opentelemetry.io/docs/concepts/signals/
[doc-42]: https://docs.python.org/3.12/library/venv.html
[doc-43]: https://docs.aws.amazon.com/config/latest/developerguide/WhatIsConfig.html
[doc-44]: https://learn.microsoft.com/en-us/azure/governance/resource-graph/overview
[doc-45]: https://cloud.google.com/asset-inventory/docs/overview
[doc-46]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-47]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-48]: https://docs.python.org/3.12/library/stdtypes.html
[doc-49]: https://docs.python.org/3.12/library/exceptions.html#TimeoutError

---

[Previous · 099](099-python-cloud-platform-security-secrets-compliance-automation.md) · [Part 10 directory](../README.md#part-10) · [Next · 101](../11-production-security-performance/101-python-production-security-architecture-secure-coding.md)
