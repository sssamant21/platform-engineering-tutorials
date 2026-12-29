# Chapter 104 — Python Security Auditing, Compliance Automation and Policy-as-Code

## Local exercise

Check a list of submissions for missing consent flags. Return record numbers only and distinguish missing from an explicit refusal.

## Distinguish refusal from missing consent

```python
rows = [{"consent": True}, {}, {"consent": False}]
for number, row in enumerate(rows, start=1):
    if "consent" not in row:
        print(number, "missing")
    elif row["consent"] is False:
        print(number, "refused")
    elif row["consent"] is not True:
        print(number, "invalid")
```

Expected output

```text
2 missing
3 refused
```

A single truthiness check would merge missing and refused. Add a fourth row with the text `"yes"` and verify that the output reports only the number and category. ([1][doc-1], [2][doc-2])

[Python reference · functions](https://docs.python.org/3.12/library/functions.html)

[Course directory](../README.md) · [Extended lab](labs/104-security-auditing-compliance-policy-as-code-sre-dbre-lab.md) · [Next example](105-python-secure-software-supply-chain-dependency-risk-automation.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 104/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/104-security-auditing-compliance-policy-as-code-sre-dbre-lab.md) · [Executable offline project](labs/104/README.md)

## Learning objectives

Design reliable multi-cloud audit evidence pipelines and policy-as-code checks for AWS, Azure, GCP and Kubernetes. Map technical controls to CIS Benchmarks, NIST SP 800-53 and SOC 2 criteria without claiming certification. Detect drift, preserve evidence integrity, manage exceptions and approvals, and build fail-closed SRE/DBRE automation.

## Architecture

```text
AWS CloudTrail / Config / IAM ──────┐
Azure Activity / Policy / Entra ────┼──> scoped read-only collectors (design)
GCP Cloud Audit Logs / SCC / IAM ──┤                 |
Kubernetes audit / RBAC / admission┘                 v
                            normalized evidence + provenance
                                            |
                             freshness / completeness / dedup
                                            |
                         versioned policy-as-code + control mapping
                                            |
                             findings / exception expiry / drift
                                            |
                        canonical SHA-256 evidence report fingerprint
                                            |
                       approval-gated advisory plan / audit export
```

Sources [3][doc-3], [4][doc-4], [5][doc-5], [6][doc-6]

## 1. Governance, risk and compliance foundations

Compliance is an ongoing evidence and control process, not a one-time scanner result. Distinguish policy intent, technical implementation, operating effectiveness, audit evidence, exceptions and independent assessment. Inventory gaps, inaccessible accounts and missing telemetry must be reported as **unknown**, never passing.

**CIS Benchmarks:** prescriptive configuration recommendations, versioned by product and release; apply only the applicable benchmark and profile.

**NIST SP 800-53:** a catalog of security and privacy controls (for example AC, AU, CM, IA, SC, SI families), not an automatic compliance certification. Map control implementations to selected baselines and organizational overlays. ([7][doc-7])

**SOC 2:** an attestation based on Trust Services Criteria, control design/operation and auditor testing. A Python rule cannot independently establish SOC 2 compliance. ([9][doc-9])

Sources [8][doc-8]

## 2. Example control mappings

| Technical check | CIS-style configuration objective | NIST family | SOC 2 theme |
|---|---|---|---|
| Audit logging enabled | Centralized activity logging | AU | Security monitoring |
| Least-privilege IAM/RBAC | Restrict broad permissions | AC | Logical access |
| Encryption at rest | Protect stored information | SC | Confidentiality/security |
| Resource owner assigned | Accountable asset inventory | CM/PM | Governance |
| Backup restore tested | Recovery readiness | CP | Availability |

These are **illustrative mappings**, not normative control identifiers or audit opinions. Map precise benchmark versions, NIST controls and Trust Services Criteria with a qualified compliance owner. ([7][doc-7], [9][doc-9])

Sources [10][doc-10]

## 3. AWS audit evidence

Use scoped CloudTrail trails/event selectors, AWS Config configuration history/rules, IAM Access Analyzer, Security Hub findings and AWS Organizations account inventory. Verify CloudTrail coverage, organization trails, management/data event selection, log retention, access controls and evidence timestamp. S3 Object Lock and CloudTrail log file validation can strengthen tamper resistance when properly configured. The executable lab does not call boto3. ([11][doc-11], [12][doc-12], [13][doc-13])

Sources [14][doc-14], [15][doc-15] · Product documentation [16][doc-16]

## 4. Azure audit evidence

Collect Azure Activity Logs, Azure Policy assignments/compliance states, Microsoft Entra sign-in/audit logs, Defender for Cloud recommendations and relevant resource diagnostic logs. Activity Logs alone do not cover all data-plane access. Validate tenant/subscription scope, RBAC, retention, Log Analytics export and private endpoints. The lab does not call Azure SDKs.

Sources [4][doc-4], [17][doc-17], [18][doc-18], [19][doc-19], [20][doc-20]

## 5. GCP audit evidence

Collect Cloud Audit Logs (Admin Activity, Data Access when enabled, System Event and Policy Denied as applicable), Cloud Asset Inventory, IAM policy analysis, Security Command Center and organization policies. Data Access logs can require explicit configuration and have different cost/coverage. Validate folder/project scope, log sinks, exclusions and retention. The lab does not call GCP SDKs.

Sources [5][doc-5], [21][doc-21], [22][doc-22], [23][doc-23]

## 6. Kubernetes evidence

Collect Kubernetes API audit logs, RBAC/ClusterRoleBindings, admission policy results, Pod Security Admission settings, encryption-at-rest configuration, service-account token policy and workload inventory. Cluster audit configuration and managed-control-plane access vary by provider. Do not expose Secret payloads in evidence collection. ([6][doc-6], [24][doc-24], [25][doc-25])

AWS CloudTrail event history covers management events. Data events need separate selection. Azure Activity Log records control-plane operations. Check resource logs for data-plane evidence. Google Cloud Data Access logging defaults vary, including the BigQuery exception. For Kubernetes, use a reviewed audit policy and limit sensitive resource events to metadata. Confirm the destination received the events before declaring coverage. ()

Sources [26][doc-26], [27][doc-27] · Product documentation [28][doc-28]

## 7. Python policy engines and evidence schema

A policy engine should ingest normalized evidence with provider, scope, resource ID, control ID, outcome, collection time, source reference, owner and policy version. Use strict validation, deny-by-default on missing/invalid data, stable rule IDs and versioned policy bundles. Python is appropriate for deterministic control checks and orchestration; consider OPA/Rego or CEL when cross-language policy portability is important. ([29][doc-29], [30][doc-30])

Separate **evidence collection** from **policy evaluation**. Preserve raw source references, provenance and collection completeness, and bound pagination/retries. A failed collector must not silently turn findings into passes.

Sources [31][doc-31]

## 8. Integrity, provenance and audit trail

Canonical JSON plus SHA-256 detects accidental or malicious modifications **only when the expected digest is independently trusted**. A hash is not an authenticated signature or immutable log. Production evidence integrity should use signed manifests, KMS-backed signing where appropriate, append-only/WORM retention, trusted timestamps, access controls and independent verification. Redact credentials and personal data. ([32][doc-32], [33][doc-33])

A stale or future record stays unknown even if its owner is missing. Exceptions apply only to fresh failures. The lab digest covers evidence and exception fingerprints, coverage, evaluation time and maximum age. Compare at a fixed time for repeatable tests. A sorted Python JSON encoding here is a local convention. Cross-language systems need an agreed canonical representation and independently trusted provenance.

Sources [34][doc-34]

## 9. Compliance drift and exceptions

Compare complete snapshots using stable resource/control identities. Mark incomplete snapshots unknown rather than asserting deletion or resolution. Exceptions require a ticket, independent risk owner, documented reason, scope, compensating controls and expiry. An approved exception changes disposition, **not the underlying technical failure**. Automatically re-evaluate expired exceptions and escalate. ([7][doc-7], [35][doc-35])

## 10. Least privilege and change approvals

Inventory AWS IAM roles, Azure RBAC, GCP IAM and Kubernetes RBAC by effective scope; inspect wildcard permissions, role trust, identity federation and privileged service accounts. Avoid granting broad read permissions merely to run an auditor. Use separate collection identities and scoped resource allowlists. Remediation should follow observe → propose → independent approval → execute → verify → rollback. The offline lab stops at advisory approval; no cloud mutations.

Sources [36][doc-36], [37][doc-37], [38][doc-38]

## 11. SRE/DBRE incident scenarios

| Incident | Response |
|---|---|
| CloudTrail stopped or incomplete | Preserve last good evidence, inspect account/region coverage |
| Azure diagnostic log missing | Verify resource data-plane logging and sink |
| GCP Data Access logs absent | Validate service-specific configuration and cost |
| Kubernetes audit disabled | Restore audit policy and investigate gap |
| Overprivileged production database role | Review actual permissions, owner and approval |
| PostgreSQL backup not restore-tested | Schedule isolated restore and record evidence |
| Elasticsearch access policy drift | Inspect role mapping and API keys |
| Expired exception | Reopen finding and escalate |
| Evidence checksum mismatch | Quarantine evidence and verify trusted manifest |
| Collector throttled | Bounded retry and incomplete status |

Sources [39][doc-39], [6][doc-6], [5][doc-5] · Product documentation [40][doc-40], [41][doc-41]

## 12. Operational runbooks

**Audit outage:** establish blast radius, identify missing providers/accounts, preserve last complete snapshot, restore sinks, verify freshness and document blind spots. ([39][doc-39])

**Unauthorized access:** contain, preserve logs, validate identity/RBAC and audit all affected resources. ([21][doc-21])

**Compliance drift:** compare control versions, source freshness, exception status and owner; create an evidence-backed change ticket.

**Evidence tampering:** validate signatures/trusted digests, isolate storage, preserve immutable copies and involve incident response.

**Exception expiry:** notify risk owner, re-evaluate control and remove exception only through approved workflow.

**DBRE backup evidence:** test restore in isolation, verify RPO/RTO and record reproducible checks without exposing data.

Sources [3][doc-3], [17][doc-17]

## 13. Hands-on lab

The [full lab](labs/104-security-auditing-compliance-policy-as-code-sre-dbre-lab.md) and [executable project](labs/104/README.md) implement synthetic AWS/Azure/GCP/Kubernetes evidence, control checks, freshness, completeness, drift, SHA-256 reports, expiring exceptions, bounded pagination, independent advisory approval, incident exercises, troubleshooting and a 100-point assessment.

**Validation boundary:** The simulator does not call real cloud APIs, attest compliance, digitally sign evidence or perform remediation. The local simulator tests passed on Linux. See the course status for remaining integration and independent review work.

Sources [42][doc-42], [7][doc-7]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Built-in Types][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. AWS — [What Is AWS CloudTrail? - AWS CloudTrail][doc-3]
4. Microsoft Learn — [Activity Log in Azure Monitor - Azure Monitor][doc-4]
5. Google Cloud — [Cloud Audit Logs overview | Cloud Logging | Google Cloud Documentation][doc-5]
6. Kubernetes — [Auditing][doc-6]
7. NIST — [SP 800-53 Rev. 5, Security and Privacy Controls for Information Systems and Organizations][doc-7]
8. NIST — [Cybersecurity Framework][doc-8]
9. AICPA & CIMA — [System and Organization Controls: SOC Suite of Services][doc-9]
10. Center for Internet Security — [CIS Benchmarks®][doc-10]
11. AWS — [Logging management events - AWS CloudTrail][doc-11]
12. AWS — [Logging data events - AWS CloudTrail][doc-12]
13. AWS — [What Is AWS Config? - AWS Config][doc-13]
14. AWS — [Using AWS Identity and Access Management Access Analyzer - AWS Identity and Access Management][doc-14]
15. AWS — [Introduction to AWS Security Hub CSPM - AWS Security Hub][doc-15]
16. AWS Boto3 — [Credentials][doc-16]
17. Microsoft Learn — [Diagnostic Settings in Azure Monitor - Azure Monitor][doc-17]
18. Microsoft Learn — [Overview of Azure Policy - Azure Policy][doc-18]
19. Microsoft Learn — [Learn about the audit logs in Microsoft Entra ID - Microsoft Entra ID][doc-19]
20. Microsoft Learn — [Review Security Recommendations in Microsoft Defender for Cloud - Microsoft Defender for Cloud][doc-20]
21. Google Cloud — [Enable Data Access audit logs | Cloud Logging | Google Cloud Documentation][doc-21]
22. Google Cloud — [Cloud Asset Inventory overview | Google Cloud Documentation][doc-22]
23. Google Cloud — [Choose the services to enable | Security Command Center | Google Cloud Documentation][doc-23]
24. Kubernetes — [Using RBAC Authorization][doc-24]
25. Kubernetes — [Validating Admission Policy][doc-25]
26. Kubernetes — [Pod Security Admission][doc-26]
27. Kubernetes — [Encrypting Confidential Data at Rest][doc-27]
28. Kubernetes — [Logging Architecture][doc-28]
29. Open Policy Agent — [Policy Language][doc-29]
30. Open Policy Agent — [Open Policy Agent (OPA)][doc-30]
31. Python 3.12 — [dataclasses — Data Classes][doc-31]
32. Python 3.12 — [hashlib — Secure hashes and message digests][doc-32]
33. RFC Editor — [RFC 8785: JSON Canonicalization Scheme (JCS)][doc-33]
34. OWASP — [Logging - OWASP Cheat Sheet Series][doc-34]
35. Google SRE — [Google SRE - Google Automation For Reliability][doc-35]
36. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-36]
37. Kubernetes — [Role Based Access Control Good Practices][doc-37]
38. AWS — [Security best practices in IAM - AWS Identity and Access Management][doc-38]
39. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-39]
40. Elastic — [Elasticsearch Python client][doc-40]
41. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-41]
42. Python 3.12 — [unittest — Unit testing framework][doc-42]

### Additional reading for the chapter and lab

43. Python 3.12 — [venv — Creation of virtual environments][doc-43]
44. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-44]
45. GitHub — [Secure use reference - GitHub Docs][doc-45]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html
[doc-4]: https://learn.microsoft.com/en-us/azure/azure-monitor/platform/activity-log
[doc-5]: https://cloud.google.com/logging/docs/audit
[doc-6]: https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/
[doc-7]: https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final
[doc-8]: https://www.nist.gov/cyberframework
[doc-9]: https://www.aicpa-cima.com/topic/audit-assurance/audit-and-assurance-greater-than-soc-2
[doc-10]: https://www.cisecurity.org/cis-benchmarks
[doc-11]: https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-management-events-with-cloudtrail.html
[doc-12]: https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html
[doc-13]: https://docs.aws.amazon.com/config/latest/developerguide/WhatIsConfig.html
[doc-14]: https://docs.aws.amazon.com/IAM/latest/UserGuide/what-is-access-analyzer.html
[doc-15]: https://docs.aws.amazon.com/securityhub/latest/userguide/what-is-securityhub.html
[doc-16]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/credentials.html
[doc-17]: https://learn.microsoft.com/en-us/azure/azure-monitor/platform/diagnostic-settings
[doc-18]: https://learn.microsoft.com/en-us/azure/governance/policy/overview
[doc-19]: https://learn.microsoft.com/en-us/entra/identity/monitoring-health/concept-audit-logs
[doc-20]: https://learn.microsoft.com/en-us/azure/defender-for-cloud/review-security-recommendations
[doc-21]: https://cloud.google.com/logging/docs/audit/configure-data-access
[doc-22]: https://cloud.google.com/asset-inventory/docs/overview
[doc-23]: https://cloud.google.com/security-command-center/docs/concepts-security-sources
[doc-24]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-25]: https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/
[doc-26]: https://kubernetes.io/docs/concepts/security/pod-security-admission/
[doc-27]: https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/
[doc-28]: https://kubernetes.io/docs/concepts/cluster-administration/logging/
[doc-29]: https://www.openpolicyagent.org/docs/policy-language
[doc-30]: https://www.openpolicyagent.org/docs
[doc-31]: https://docs.python.org/3.12/library/dataclasses.html
[doc-32]: https://docs.python.org/3.12/library/hashlib.html
[doc-33]: https://www.rfc-editor.org/rfc/rfc8785.html
[doc-34]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-35]: https://sre.google/sre-book/automation-at-google/
[doc-36]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-37]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-38]: https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html
[doc-39]: https://sre.google/sre-book/managing-incidents/
[doc-40]: https://www.elastic.co/docs/reference/elasticsearch/clients/python
[doc-41]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-42]: https://docs.python.org/3.12/library/unittest.html
[doc-43]: https://docs.python.org/3.12/library/venv.html
[doc-44]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-45]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 103](103-python-secrets-management-encryption-key-lifecycle-automation.md) · [Part 11 directory](../README.md#part-11) · [Next · 105](105-python-secure-software-supply-chain-dependency-risk-automation.md)
