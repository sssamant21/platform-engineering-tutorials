# Chapter 099 — Python Cloud Platform Security, Secrets and Compliance Automation

## Local exercise

Create a sharing policy for draft and published articles. Reject public access to a draft and test an unknown visibility setting.

## Check article visibility

```python
from enum import Enum

class Visibility(Enum):
    PRIVATE = "private"
    PUBLIC = "public"

def allowed(state, value):
    try:
        visibility = Visibility(value)
    except ValueError:
        return False
    return state == "published" or (state == "draft" and visibility is Visibility.PRIVATE)

print(allowed("draft", "public"), allowed("published", "public"))
print(allowed("published", "unknown"))
```

Expected output

```text
False True
False
```

Check the visibility first so an unknown value never slips through for a published article. Try a private draft. For real approval records use verified account identifiers. The lab compares simulated names after trimming and case folding.

An enumeration associates names with values. ([1][doc-1])

[Python reference · enum](https://docs.python.org/3.12/library/enum.html)

[Course directory](../README.md) · [Extended lab](labs/099-cloud-security-secrets-compliance-sre-dbre-lab.md) · [Next example](100-python-cloud-native-platform-engineering-production-capstone.md)

## Optional engineering extension

**Part 10 — Kubernetes, AWS, Azure and GCP | Chapter 099/120 | Python 3.11+**

[Complete hands-on lab](labs/099-cloud-security-secrets-compliance-sre-dbre-lab.md) · [Executable project](labs/099/README.md)

## Objectives

Build security-first SRE/DBRE automation for AWS IAM and Secrets Manager, Microsoft Entra ID and Azure Key Vault, Google Cloud IAM and Secret Manager, Kubernetes Secrets and workload identities. Evaluate credential rotation, policy-as-code, least privilege, audit trails, drift, dry-run and approval gates without reading or changing real secrets.

## Architecture

```text
AWS IAM / Secrets Manager metadata ───┐
Azure Entra / Key Vault metadata ─────┼─> read-only scoped adapters
GCP IAM / Secret Manager metadata ────┤          |
Kubernetes RBAC / Secrets metadata ───┘          v
                                normalized resource + provenance
                                            |
                              policy-as-code / age / owner / audit
                                            |
                            finding severity + evidence + exceptions
                                            |
                         version-bound SHA-256 advisory rotation plan
                                            |
                    independently authenticated expiring approval
                                            |
                         dry-run report / zero cloud writes in lab
```

Kubernetes Secrets store sensitive data and require access controls. ([2][doc-2]) Secret Manager supports pagination when listing secrets. ([3][doc-3])

## 1. Identity and trust boundaries

**AWS:** Use boto3 Sessions with short-lived role credentials, STS GetCallerIdentity, resource-scoped IAM policies and CloudTrail. Prefer IAM roles for EC2/EKS and IRSA/EKS Pod Identity where supported. Distinguish Secrets Manager metadata (`describe_secret`, `list_secrets`) from value retrieval (`get_secret_value`), which is intentionally excluded from the lab.

**Azure:** Use Entra ID managed identities and workload identity federation with Azure SDK `DefaultAzureCredential` only after confirming the intended principal. Azure Key Vault supports RBAC-based authorization and secret versioning. Use `azure-keyvault-secrets` for metadata/version listing, and avoid `get_secret` when secret values are unnecessary. Azure Activity Logs and Key Vault diagnostic logs have different coverage; configure appropriate audit sinks.

**GCP:** Use ADC with Workload Identity Federation and least-privilege Secret Manager roles. Metadata listing through Secret Manager API is distinct from `access_secret_version`, which returns secret payloads and is excluded. Use Cloud Audit Logs and project/service-account allowlists.

**Kubernetes:** The `data` values in Secret JSON are base64 encoded. Anyone who can read them can decode them. Verify at-rest encryption separately for your cluster. Enable encryption at rest, least-privilege RBAC, audit logs and workload identities. Kubernetes API read permission for Secret objects may reveal sensitive data. Prefer metadata-only access through a carefully reviewed controller or inventory mechanism, or use external secrets operators with an explicit threat model. Do not run `kubectl get secret -o yaml` as a routine diagnostic.

Workload Identity Federation lets GKE workloads access Google Cloud services. ([4][doc-4]) AKS workload identity uses federation to access Azure resources. ([5][doc-5])

Kubernetes recommends encryption at rest for Secrets. ([6][doc-6]) EKS Pod Identity associates a service account with an IAM role. ([7][doc-7])

IRSA associates an IAM role with a Kubernetes service account. ([8][doc-8])

## 2. Metadata-only normalized model

Track provider, scope/account/project, native resource ID, owner, environment, rotation policy, age, workload identity, public exposure indicator and audit status. Retain provider-native IDs and raw evidence references; do not store credentials, access tokens, secret values or plaintext configuration in inventory. Do not treat missing age as zero. Account for key vault version expiry, AWS rotation scheduling, GCP secret version lifecycle and Kubernetes external-secret sync.

Choose metadata operations deliberately. AWS `DescribeSecret` returns properties, Azure `list_properties_of_secrets` returns properties without values, and Google Secret Manager lists secrets and versions separately. A Kubernetes Secret list can expose every returned payload. Never grant Secret list or watch to this lab. Start with synthetic records or an approved upstream metadata export. Even names and tags can reveal sensitive context.

Secret Manager stores secret values in versions. ([9][doc-9]) Azure Key Vault manages keys, secrets and certificates. ([10][doc-10])

The versions list method returns information about secret versions. ([11][doc-11]) DescribeSecret returns metadata without returning the secret value. ([12][doc-12])

The Boto3 Secrets Manager client provides list_secrets. ([13][doc-13])

## 3. Policy-as-code and compliance

Representative rules: production secrets require owner; public access requires security review; workloads should use identity federation rather than static credentials; audit must be enabled; age must not exceed approved rotation policy. Version policy bundles, document scope and exceptions, set exemption expiration and require security approval. A finding is evidence for investigation, not proof of exploitability.

Frameworks such as CIS Benchmarks, NIST 800-53 and SOC 2 can inform controls, but passing the toy rules does **not** establish regulatory compliance. Map evidence to actual organization policies and audit requirements.

Azure Policy evaluates resources for compliance. ([14][doc-14])

## 4. Rotation lifecycle and DBRE safeguards

Plan **discover → dependency map → issue new version → dual-credential overlap where supported → validate consumers → revoke old version → monitor → rollback**. The exact process depends on provider and credential type. For PostgreSQL/RDS/Azure PostgreSQL/Cloud SQL, validate connection pools, application reloads, replica credentials, failover behavior and recovery access before revocation. MongoDB, Elasticsearch and Kafka may have separate application/service-account rotation mechanisms. Never rotate production database credentials from an unreviewed example.

AWS Secrets Manager rotation Lambda workflows, Azure Key Vault Event Grid/automation, GCP Secret Manager version updates and Kubernetes External Secrets Operator each require provider-specific implementation and failure handling.

A Google Secret Manager rotation schedule publishes a notification. A separate worker must create, distribute and verify the new credential. If a consumer fails before revocation, stop and restore its previous reference only if the previous credential is still valid and safe. After revocation, issue a replacement for recovery. For a suspected leak, follow the incident policy for urgent revocation.

Rotation updates credentials in both the secret and the target service. ([15][doc-15]) An application must handle the rotation workflow after notification. ([16][doc-16])

Secret rotation can use events and an Azure function. ([17][doc-17]) External Secrets Operator synchronizes external values into Kubernetes Secrets. ([18][doc-18])

Secret management includes rotation and access control. ([19][doc-19])

## 5. Least privilege, retries and audit

Use read-only listing where feasible; avoid payload retrieval. Scope by AWS account/region, Azure tenant/subscription/vault, GCP project and Kubernetes namespace. Enforce pagination, deadlines and rate budgets. Retry transient 429/5xx with bounded backoff; do not retry 403 as a transient failure. Preserve audit event IDs, resource/version IDs, change tickets, actor identity and timestamp. Redact sensitive payloads and never log authorization headers.

Kubernetes recommends granting only the RBAC permissions needed. ([20][doc-20]) The Azure Activity Log records control plane events. ([21][doc-21])

Key Vault can use Azure RBAC for data access. ([22][doc-22])

## 6. Approval gates, dry-run and idempotency

Bind each advisory plan to provider, scope, resource ID, action, incident ticket and expected secret version. Canonicalize JSON and hash it using SHA-256. The digest is a change identifier, **not** a signature or authenticated approval. Require a separate authenticated approver, approval expiry, resource owner, rollback rehearsal and maintenance window before production execution. The offline lab simulates these checks but **never performs secret reads or mutations**, even when approval passes.

Limit access to secrets to the identities that need them. ([19][doc-19]) hashlib provides SHA-256 digests. ([23][doc-23])

## 7. Production incident scenarios

| Incident | Safe response |
|---|---|
| AWS IAM role lacks DescribeSecret | Inspect IAM and resource policy; no broad wildcard grant |
| Azure Key Vault 403 | Verify tenant, RBAC/data-plane roles and network controls |
| GCP Secret Manager denied | Validate ADC, IAM and project |
| Kubernetes Secret exposed in logs | Contain, revoke, investigate access and rotate |
| Production PostgreSQL credential expired | Coordinate safe dual-credential rollout and rollback |
| MongoDB application loses access after rotation | Verify user roles, connection string and pool refresh |
| Elasticsearch service account token compromised | Revoke scoped token and inspect audit |
| Rotation job partially succeeds | Halt revocation and recover with tested rollback |
| Unknown owner | Escalate to service inventory/CMDB owner |
| Secret value appears in telemetry | Quarantine/redact and assess incident scope |
| API 429 | Backoff and preserve cursor |
| Incomplete inventory | Mark coverage unknown; do not claim compliance |
| Unauthorized change | Hold and audit |

An incident commander coordinates the response. ([24][doc-24])

## 8. Runbooks

**Credential compromise:** restrict access, preserve audit evidence, identify consumers, rotate safely, verify downstream health and document incident.

**Rotation failure:** identify version state, consumer errors, connection pool behavior and rollback options. Do not delete prior versions before validating consumers.

**Cloud authorization:** verify principal, provider scope, role/resource policy, private endpoint and service-account federation; avoid static keys.

**Kubernetes:** check namespace/RBAC and encryption-at-rest posture without reading payloads.

**Compliance drift:** validate collector completeness, policy version, exemption status and ownership before remediation.

**Approval:** verify independent identity, expiry, exact plan fingerprint, expected version and rollback. The lab cannot mutate real secrets.

## 9. Hands-on lab and assessment

The [full lab](labs/099-cloud-security-secrets-compliance-sre-dbre-lab.md) includes an offline Python 3.11+ metadata-only simulator, 37 local automated tests, policy checks, rotation advisory planning, pagination, audit boundaries, incident drills, runbooks and a 100-point assessment.

**Validation boundary:** Local Python syntax compilation and 37 tests passed on Linux. No real AWS, Azure, GCP or Kubernetes secret API integration, credential rotation or CI run has been performed.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [enum — Support for enumerations][doc-1]
2. Kubernetes — [Secrets][doc-2]
3. Google Cloud — [Method: projects.secrets.list | Secret Manager | Google Cloud Documentation][doc-3]
4. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-4]
5. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-5]
6. Kubernetes — [Good practices for Kubernetes Secrets][doc-6]
7. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-7]
8. AWS — [IAM roles for service accounts - Amazon EKS][doc-8]
9. Google Cloud — [Secret Manager overview | Google Cloud Documentation][doc-9]
10. Microsoft Learn — [Azure Key Vault Overview - Azure Key Vault][doc-10]
11. Google Cloud — [Method: projects.secrets.versions.list | Secret Manager | Google Cloud Documentation][doc-11]
12. AWS — [DescribeSecret - AWS Secrets Manager][doc-12]
13. AWS — [SecretsManager][doc-13]
14. Microsoft Learn — [Overview of Azure Policy - Azure Policy][doc-14]
15. AWS — [Rotate AWS Secrets Manager secrets - AWS Secrets Manager][doc-15]
16. Google Cloud — [About rotation schedules | Secret Manager | Google Cloud Documentation][doc-16]
17. Microsoft Learn — [Rotation tutorial for resources with one set of authentication credentials stored in Azure Key Vault][doc-17]
18. External Secrets Operator — [Overview - External Secrets Operator][doc-18]
19. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-19]
20. Kubernetes — [Role Based Access Control Good Practices][doc-20]
21. Microsoft Learn — [Activity Log in Azure Monitor - Azure Monitor][doc-21]
22. Microsoft Learn — [Grant permission to applications to access an Azure key vault using Azure RBAC][doc-22]
23. Python 3.12 — [hashlib — Secure hashes and message digests][doc-23]
24. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-24]

### Additional reading for the chapter and lab

25. Python 3.12 — [Built-in Types][doc-25]
26. Microsoft Learn — [azure.keyvault.secrets.SecretClient class][doc-26]
27. Kubernetes — [Service Accounts][doc-27]
28. Google Cloud — [Access control with IAM | Secret Manager | Google Cloud Documentation][doc-28]
29. Open Policy Agent — [Policy Language][doc-29]
30. AWS — [What Is AWS CloudTrail? - AWS CloudTrail][doc-30]
31. Google Cloud — [Cloud Audit Logs overview | Cloud Logging | Google Cloud Documentation][doc-31]
32. Python 3.12 — [hmac — Keyed-Hashing for Message Authentication][doc-32]
33. Python 3.12 — [unittest — Unit testing framework][doc-33]
34. Python 3.12 — [venv — Creation of virtual environments][doc-34]
35. AWS Boto3 — [Retries][doc-35]
36. Microsoft Learn — [Understand how Azure Resource Manager throttles requests - Azure Resource Manager][doc-36]
37. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-37]
38. GitHub — [Secure use reference - GitHub Docs][doc-38]

[doc-1]: https://docs.python.org/3.12/library/enum.html
[doc-2]: https://kubernetes.io/docs/concepts/configuration/secret/
[doc-3]: https://cloud.google.com/secret-manager/docs/reference/rest/v1/projects.secrets/list
[doc-4]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-5]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-6]: https://kubernetes.io/docs/concepts/security/secrets-good-practices/
[doc-7]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-8]: https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html
[doc-9]: https://cloud.google.com/secret-manager/docs/overview
[doc-10]: https://learn.microsoft.com/en-us/azure/key-vault/general/overview
[doc-11]: https://cloud.google.com/secret-manager/docs/reference/rest/v1/projects.secrets.versions/list
[doc-12]: https://docs.aws.amazon.com/secretsmanager/latest/apireference/API_DescribeSecret.html
[doc-13]: https://docs.aws.amazon.com/boto3/latest/reference/services/secretsmanager.html
[doc-14]: https://learn.microsoft.com/en-us/azure/governance/policy/overview
[doc-15]: https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html
[doc-16]: https://cloud.google.com/secret-manager/docs/rotation-recommendations
[doc-17]: https://learn.microsoft.com/en-us/azure/key-vault/secrets/tutorial-rotation
[doc-18]: https://external-secrets.io/latest/introduction/overview/
[doc-19]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-20]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-21]: https://learn.microsoft.com/en-us/azure/azure-monitor/platform/activity-log
[doc-22]: https://learn.microsoft.com/en-us/azure/key-vault/general/rbac-guide
[doc-23]: https://docs.python.org/3.12/library/hashlib.html
[doc-24]: https://sre.google/sre-book/managing-incidents/
[doc-25]: https://docs.python.org/3.12/library/stdtypes.html
[doc-26]: https://learn.microsoft.com/en-us/python/api/azure-keyvault-secrets/azure.keyvault.secrets.secretclient?view=azure-python
[doc-27]: https://kubernetes.io/docs/concepts/security/service-accounts/
[doc-28]: https://docs.cloud.google.com/secret-manager/docs/access-control
[doc-29]: https://www.openpolicyagent.org/docs/policy-language
[doc-30]: https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html
[doc-31]: https://cloud.google.com/logging/docs/audit
[doc-32]: https://docs.python.org/3.12/library/hmac.html
[doc-33]: https://docs.python.org/3.12/library/unittest.html
[doc-34]: https://docs.python.org/3.12/library/venv.html
[doc-35]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-36]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/request-limits-and-throttling
[doc-37]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-38]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 098](098-python-multi-cloud-observability-incident-automation.md) · [Part 10 directory](../README.md#part-10) · [Next · 100](100-python-cloud-native-platform-engineering-production-capstone.md)
