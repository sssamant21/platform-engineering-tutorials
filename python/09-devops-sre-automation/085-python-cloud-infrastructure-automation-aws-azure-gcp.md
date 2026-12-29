# Chapter 085 — Python Cloud Infrastructure Automation with AWS, Azure and GCP

## Local exercise

Represent two book suppliers with different field names. Write adapters so both return the same title and quantity for equivalent input.

## Compare supplier records

```python
from collections.abc import Mapping

def unpack(row: Mapping, title_key, count_key):
    if (not isinstance(row, Mapping) or not isinstance(row.get(title_key), str)
            or count_key not in row):
        raise ValueError("Missing or invalid field")
    title = row[title_key].strip()
    count = row[count_key]
    if not title or type(count) is not int or count < 0:
        raise ValueError("Invalid record")
    return title, count

first = unpack({"title": "Atlas", "stock": 3}, "title", "stock")
second = unpack({"name": " Atlas ", "copies": 3}, "name", "copies")
print(first, first == second)
```

Expected output

```text
('Atlas', 3) True
```

Each supplier uses its own column names. The rest of the program now sees one common pair. Try a negative count or the text `"3"` and decide where conversion belongs.

The Mapping interface describes key-based access, iteration and length. ([1][doc-1]) The word boundaries used by str.title can produce unexpected capitalization after an apostrophe. ([2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/collections.abc.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/085-multicloud-inventory-automation-sre-devops-dbre-lab.md) · [Next example](086-python-kubernetes-container-automation.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation · Chapter 085/120 · Python 3.11+**

## Learning outcomes

Implement safe, read-only multicloud inventory automation using AWS boto3, Azure Resource Management SDK, and Google Cloud Resource Manager SDK. Explain identity, API pagination, throttling, bounded retries, regional and project scope, idempotency, dry-run and operational auditing. Build and test a **credential-free, mocked** SRE/DBRE lab before opting into live inventory.

[Chapter 085 hands-on lab](labs/085-multicloud-inventory-automation-sre-devops-dbre-lab.md) | [Executable project directory](labs/085/README.md)

## 1. Architecture

```text
Operator / CI with least-privilege identity
    -> CLI (provider, scope, dry-run, page/record budgets)
    -> provider adapter (AWS / Azure / GCP)
    -> SDK credential chain + endpoint policy
    -> paginated, bounded inventory
    -> canonical normalized records + stable deduplication
    -> redacted structured report / metrics / change evidence
    -> approval-gated remediation (OUT OF SCOPE for lab)
```

Inventory is not remediation. Treat every account, subscription, project and region as an explicit scope boundary. Do not automatically delete, restart or mutate cloud resources based on inventory findings.

## 2. AWS boto3

`boto3.Session(profile_name=..., region_name=...)` uses the standard AWS credential-provider chain; in CI prefer role assumption or workload identity instead of long-lived static access keys. Use STS `GetCallerIdentity` to compare the active account and ARN with the approved scope. This call needs no IAM grant. For EC2 inventory, `ec2:DescribeInstances` uses `Resource: *`. Restrict the role, account and permitted regions separately. The lab does not enforce an account allowlist. EC2 `describe_instances` supports `NextToken` pagination and `MaxResults` with caveats depending on filters. The lab enumerates EC2 instance IDs using the `describe_instances` paginator. Real AWS quotas and throttling differ by API. Set `botocore.config.Config(retries={"mode":"standard","total_max_attempts":3},connect_timeout=3,read_timeout=10)` and understand that SDK retries are already enabled; avoid stacking unbounded application retries.

In a botocore `Config` object, `total_max_attempts=3` allows the initial request and up to two retries for one SDK operation. In that same object `max_attempts=3` allows three retries after the initial request. The shared AWS configuration file and `AWS_MAX_ATTEMPTS` count the initial call. Each page can require another request, so budget the entire scan separately.

In Botocore configuration, total_max_attempts includes the initial call. ([3][doc-3]) GetCallerIdentity returns the caller ARN and account. ([4][doc-4])

The EC2 DescribeInstances paginator can iterate over response pages. ([5][doc-5]) Botocore separates connection and read timeouts. ([6][doc-6])

## 3. Azure SDK

Use `DefaultAzureCredential` locally or in approved workloads; in production prefer a managed identity or federated workload identity with a narrow `Reader` assignment. `ResourceManagementClient(credential, subscription_id)` can enumerate resources through `resources.list()`, which returns a paged iterable. Azure `DefaultAzureCredential` can try multiple identities; configure and audit the intended identity rather than accidentally using a developer login in CI. Subscription and tenant boundaries must be verified separately. Respect `Retry-After`, SDK retry configuration and per-subscription throttling.

DefaultAzureCredential tries a chain of credential sources. ([7][doc-7]) ResourceManagementClient provides Azure resource management operations. ([8][doc-8])

The Reader role permits viewing resources without modifying them. ([9][doc-9])

## 4. Google Cloud SDK

Use Application Default Credentials with Workload Identity Federation or attached workload identity; avoid exported service-account keys. The `google-cloud-resource-manager` v3 `ProjectsClient` uses `list_projects` with `parent="organizations/123456"` and an iterable pager. Grant `resourcemanager.projects.list` on the approved parent. This lists direct child projects only. Projects inside folders require a separate, authorized traversal. **This lab uses project inventory rather than VM inventory on GCP**; normalize record types accordingly. Use `google.auth.default()` for identity troubleshooting without printing tokens. Set per-call timeouts and API retry policies and test organization/folder visibility.

The record cap limits distinct results kept in memory. Checking for an extra distinct result can fetch another page. Repeated records and SDK retries still consume time. Set a separate deadline for the whole job and treat any partial inventory as unsafe for removal decisions.

ProjectsClient supports listing projects. ([10][doc-10]) Resource Manager lists projects under a specified parent. ([11][doc-11])

Application Default Credentials can use a file specified by GOOGLE_APPLICATION_CREDENTIALS. ([12][doc-12])

## 5. Pagination, memory and consistency

Cloud inventory APIs are eventually consistent and pages may change during a scan. Use paginators or iterators; enforce a maximum record budget, not only a page budget. Deduplicate by a stable provider-qualified resource key and record scan start/end times. Avoid collecting an entire organization into memory. A `max_records` cap produces a **partial** result and must be clearly labeled as such; never present it as a complete inventory. For massive fleets stream normalized JSON Lines to an approved sink with bounded buffers and checkpointing.

## 6. Retries and rate limiting

Handle throttling, transient 5xx and connection timeouts with capped exponential backoff and jitter, a total request deadline, and respect provider `Retry-After` guidance. Avoid retrying invalid credentials, authorization failures, malformed scope, or schema errors. SDKs already retry some failures. Prefer a single coordinated retry budget across layers; track retries, throttling and latency by provider. Limit concurrency by account, subscription or project rather than globally assuming unlimited quotas.

In a Boto3 retry configuration, total_max_attempts includes the first attempt. ([13][doc-13])

## 7. Idempotency and dry-run

Read-only inventory is naturally non-mutating but not necessarily repeatable: resources change. Dry-run must describe intended provider, scope and record budget **without making network calls**. For future write automation, require a desired-state diff, explicit approval, immutable change ID, precondition checks, provider-native conditional operations, reconciliation after ambiguous timeouts and a rollback plan. Do not equate a retry-safe HTTP method with an exactly-once workflow.

Automation can make routine operations more consistent. ([14][doc-14])

## 8. Security

- Never embed credentials in code, config files, CLI arguments, logs or GitHub Actions output.
- Restrict cloud roles to read-only inventory for this lab. Verify tenant/account/project scope.
- Use approved TLS trust roots, endpoint validation and workload identities.
- Do not print resource tags, metadata or names without checking sensitivity; this lab prints only selected identifiers.
- Do not enable broad organization discovery unless explicitly approved.
- Record who ran the scan, what scope was approved, what was returned, and whether results are partial.

Boto3 can resolve credentials through profiles and environment variables. ([15][doc-15]) Workflow permissions control the scope of the GitHub token. ([16][doc-16])

## 9. SRE/DBRE applications

**AWS/EKS/RDS/MSK:** inventory EC2 nodes, tags and account boundaries before maintenance; add service-specific adapters for RDS or MSK rather than treating EC2 enumeration as full infrastructure coverage. ()

**Azure/AKS:** enumerate scoped Azure Resource Manager resources, reconcile resource group ownership and planned maintenance windows.

**GCP/GKE:** enumerate visible projects before expanding to Compute Engine, GKE or Cloud SQL; project visibility does not imply access to every service.

**FinOps:** join normalized inventory with separately authorized billing exports, ownership metadata and retention policies. Do not infer cost solely from resource count.

## 10. Troubleshooting

| Symptom | Likely cause | Response |
|---|---|---|
| AWS AccessDenied | IAM policy, SCP, wrong role/account | Check caller identity and approved role; do not bypass |
| Azure 403 | Wrong tenant, subscription or RBAC | Check token audience and Reader scope |
| GCP PermissionDenied | IAM role or hierarchy visibility | Verify ADC identity and project list permissions on the parent |
| Missing resources | Pagination, filters, eventual consistency | Check scan completeness and next tokens |
| 429/Throttling | Too much concurrency | Respect Retry-After, cap scan rate |
| Expired token | Identity provider/rotation | Refresh credential through supported chain |
| Partial inventory | Record budget exhausted | Mark partial; resume in approved window |
| Duplicate records | Page overlap or eventual consistency | Deduplicate by provider-qualified ID |
| Long scan | Large fleet or slow API | Use bounded timeouts, streaming and checkpoints |

## 11. Incident simulations

1. AWS wrong account; 2. Azure wrong subscription; 3. GCP missing project visibility; 4. expired credential; 5. permission denied; 6. AWS throttling; 7. Azure 429; 8. GCP 503; 9. connection timeout; 10. page overlap; 11. missing next token; 12. record budget exceeded; 13. partial result misreported as complete; 14. duplicate resource ID; 15. invalid region; 16. malformed resource object; 17. cloud API schema change; 18. SDK retry amplification; 19. secret leaked in exception; 20. unexpectedly large resource group; 21. IAM scope escalation; 22. concurrent scan overload; 23. API endpoint/TLS failure; 24. inventory drift during maintenance.

Azure Resource Manager can return HTTP 429 when throttling requests. ([17][doc-17]) An incident commander coordinates the response. ([18][doc-18])

## 12. Runbooks

**Preflight:** identify account/subscription/project, approved identity, region and record budget. Run dry-run, then check caller identity and permission scope before live collection.

**Throttling:** stop parallel scans, inspect SDK retry metrics and provider headers, lower concurrency and reschedule.

**Authorization:** do not retry 401/403 indefinitely. Confirm identity, tenant and least-privilege role; escalate to resource owner.

**Partial inventory:** label output partial, retain scan scope/time and deduplication key, and request another authorized window.

**Incident/rollback:** disable automation, revoke compromised credentials, preserve sanitized audit evidence and revert only through approved infrastructure-as-code changes.

## 13. Lab, validation and assessment

The [lab](labs/085-multicloud-inventory-automation-sre-devops-dbre-lab.md) provides **standalone** Python modules, requirements, deterministic fake SDK clients, unit tests, a CLI and a 100-point assessment. It exercises real boto3/Azure/GCP adapter call shapes against mocked clients, without cloud credentials. Live provider integration is optional and not executed by publication. **Next** Chapter 086 — Python Kubernetes and Container Automation.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [collections.abc — Abstract Base Classes for Containers][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. AWS Boto3 — [Retries][doc-3]
4. AWS — [GetCallerIdentity - AWS Security Token Service][doc-4]
5. AWS Boto3 — [DescribeInstances][doc-5]
6. AWS Botocore — [Config Reference][doc-6]
7. Microsoft Learn — [azure.identity.DefaultAzureCredential class][doc-7]
8. Microsoft Learn — [azure.mgmt.resource.resources.ResourceManagementClient class][doc-8]
9. Microsoft Learn — [Azure built-in roles for General - Azure RBAC][doc-9]
10. Google Cloud — [Class ProjectsClient (1.19.0) | Python client libraries | Google Cloud Documentation][doc-10]
11. Google Cloud — [Method: projects.list | Resource Manager | Google Cloud Documentation][doc-11]
12. Google Cloud — [How Application Default Credentials works | Authentication | Google Cloud Documentation][doc-12]
13. AWS — [Retries][doc-13]
14. Google SRE — [Google SRE - Google Automation For Reliability][doc-14]
15. AWS Boto3 — [Credentials][doc-15]
16. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-16]
17. Microsoft Learn — [Understand how Azure Resource Manager throttles requests - Azure Resource Manager][doc-17]
18. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-18]

### Additional reading for the chapter and lab

19. AWS — [Actions, resources, and condition keys for Amazon EC2 - Service Authorization Reference][doc-19]
20. Microsoft Learn — [azure.mgmt.resource.resources.operations.ResourcesOperations class][doc-20]
21. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-21]
22. AWS — [Welcome to the Amazon MSK Developer Guide - Amazon Managed Streaming for Apache Kafka][doc-22]
23. Python 3.12 — [unittest — Unit testing framework][doc-23]
24. Python 3.12 — [unittest.mock — mock object library][doc-24]
25. Microsoft Learn — [Credential chains in the Azure Identity library for Python - Python on Azure][doc-25]
26. Python 3.12 — [venv — Creation of virtual environments][doc-26]
27. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-27]
28. GitHub — [Secure use reference - GitHub Docs][doc-28]

[doc-1]: https://docs.python.org/3.12/library/collections.abc.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-4]: https://docs.aws.amazon.com/STS/latest/APIReference/API_GetCallerIdentity.html
[doc-5]: https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/ec2/paginator/DescribeInstances.html
[doc-6]: https://botocore.amazonaws.com/v1/documentation/api/latest/reference/config.html
[doc-7]: https://learn.microsoft.com/en-us/python/api/azure-identity/azure.identity.defaultazurecredential?view=azure-python
[doc-8]: https://learn.microsoft.com/en-us/python/api/azure-mgmt-resource/azure.mgmt.resource.resources.resourcemanagementclient?view=azure-python
[doc-9]: https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles/general
[doc-10]: https://cloud.google.com/python/docs/reference/cloudresourcemanager/latest/google.cloud.resourcemanager_v3.services.projects.ProjectsClient
[doc-11]: https://cloud.google.com/resource-manager/reference/rest/v3/projects/list
[doc-12]: https://cloud.google.com/docs/authentication/application-default-credentials
[doc-13]: https://docs.aws.amazon.com/boto3/latest/guide/retries.html
[doc-14]: https://sre.google/sre-book/automation-at-google/
[doc-15]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/credentials.html
[doc-16]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-17]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/request-limits-and-throttling
[doc-18]: https://sre.google/sre-book/managing-incidents/
[doc-19]: https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonec2.html
[doc-20]: https://learn.microsoft.com/en-us/python/api/azure-mgmt-resource/azure.mgmt.resource.resources.operations.resourcesoperations?view=azure-python
[doc-21]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-22]: https://docs.aws.amazon.com/msk/latest/developerguide/what-is-msk.html
[doc-23]: https://docs.python.org/3.12/library/unittest.html
[doc-24]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-25]: https://learn.microsoft.com/en-us/azure/developer/python/sdk/authentication/credential-chains
[doc-26]: https://docs.python.org/3.12/library/venv.html
[doc-27]: https://docs.python.org/3.12/library/argparse.html
[doc-28]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 084](084-python-configuration-management-secrets-environment-automation.md) · [Part 9 directory](../README.md#part-9) · [Next · 086](086-python-kubernetes-container-automation.md)
