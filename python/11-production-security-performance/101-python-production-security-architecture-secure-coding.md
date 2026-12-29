# Chapter 101 — Python Production Security Architecture and Secure Coding

## Local exercise

Accept only known export formats. Test csv, json, a blank value and an unsupported format before opening any file.

## Validate an export choice

```python
def export_format(value):
    choices = ("csv", "json")
    if value not in choices:
        raise ValueError("Unsupported format")
    return value

for value in ["csv", "json", "", "html"]:
    try:
        print(export_format(value))
    except ValueError:
        print("rejected")
```

Expected output

```text
csv
json
rejected
rejected
```

The function validates input before any file operation. Try uppercase CSV and decide whether the contract should allow it. When adding a command line, argparse can check a list of choices too.

ValueError represents an inappropriate value of an otherwise acceptable type. ([1][doc-1])

[Python reference · ValueError](https://docs.python.org/3.12/library/exceptions.html#ValueError)

[Course directory](../README.md) · [Extended lab](labs/101-production-security-secure-coding-sre-dbre-lab.md) · [Next example](102-python-identity-authentication-authorization-production-systems.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 101 of 120 | Python 3.11+**

[Executable lab](labs/101/README.md) · [Full SRE/DBRE lab](labs/101-production-security-secure-coding-sre-dbre-lab.md)

## Objectives

Apply defense in depth to production Python services and operational automation. Build a threat model, validate input and output, enforce authentication/authorization boundaries, mitigate common OWASP risks, protect credentials, verify dependency provenance and write regression tests. Distinguish an offline educational control from production-grade enforcement.

## Architecture

```text
Untrusted API / CLI / event / CI input
               |
     strict schema, length, type, encoding
               |
    verified workload identity + authentication
               |
       resource-scoped authorization
               |
      safe business operation / least privilege
               |
      output encoding / secrets redaction
               |
  structured audit, trace IDs, metrics, alerting
               |
  independent change approval for risky actions
```

Separate a data plane (requests and telemetry), a control plane (cloud/Kubernetes/DB administration), and a trust plane (identity, signing, approval and audit). Do not allow low-trust telemetry or LLM output to become privileged instructions.

OWASP recommends keeping access tokens out of logs. ([2][doc-2])

## 1. Threat modeling

Define assets: patient/PII data, DB credentials, cloud IAM roles, Kubernetes tokens, CI artifacts, logs, backups, audit integrity and service availability. Enumerate actors and entry points: external clients, CI runners, build dependencies, webhooks, operators, third-party SDKs and compromised pods.

Use STRIDE:
- **Spoofing:** stolen service tokens; mitigate short-lived workload identity, verified issuers/audience and MFA for humans.
- **Tampering:** altered build artifacts or change plans; verify trusted digests/signatures and protected branches.
- **Repudiation:** missing audit attribution; preserve immutable actor, request, resource, decision and timestamp.
- **Information disclosure:** secrets in logs, stack traces or Kubernetes Secret reads; redact and restrict.
- **Denial of service:** unbounded input, expensive regex, retries and pagination; enforce budgets.
- **Elevation of privilege:** overly broad cloud roles, confused deputy and missing object-level authorization; scope every operation.

Build abuse cases: cross-tenant resource enumeration, unauthorized database failover, cloud metadata SSRF, dependency takeover, SQL injection, path traversal, replayed approval and log poisoning. Assign likelihood/impact, owners, controls, detection and residual risk. Review the model after architectural changes.

Threat modeling identifies threats and possible mitigations. ([3][doc-3])

## 2. Input validation and output safety

Accept only known fields; reject unknown keys, booleans masquerading as integers, invalid types, excessive lengths and unsafe resource identifiers. Validate at trust boundaries, not just UI. Normalize Unicode and encodings deliberately. Parameterize SQL queries; never concatenate user input into SQL identifiers or shell commands. Use subprocess argument arrays with `shell=False` and allowlisted commands; never execute untrusted Python expressions.

For filesystem paths, lexical checks alone cannot defeat symlink races. In production, use restricted directory handles, `openat`-style operations and `O_NOFOLLOW` where supported, plus OS sandboxing. For SSRF, validate the **resolved destination at connection time**, deny private/link-local/loopback/metadata endpoints, handle DNS rebinding, proxies and redirects, and preferably enforce egress network policy. The executable lab deliberately makes no HTTP or filesystem calls.

Escape untrusted output according to context (HTML, JSON, shell, logs). Redaction is defense in depth: prevent secret material from entering telemetry at all. The lab demonstrates key-based redaction, which does not find secrets embedded in arbitrary strings.

The lab parses an IP literal without making a connection. `is_global` classifications vary by Python version and do not authorize a destination. Prefer a fixed list of approved services, validate every resolved address, restrict redirects and enforce outbound network policy. The path exercise accepts simple workspace names only. Rejecting empty components before normalization keeps `logs//stage` from silently becoming `logs/stage`.

Path objects represent filesystem paths. ([4][doc-4]) The is_loopback property tests whether an address is a loopback address. ([5][doc-5])

Server-side request forgery can cause a server to contact unintended destinations. ([6][doc-6])

## 3. Authentication and authorization

Authentication establishes principal identity; authorization checks **this principal may perform this action on this resource in this environment**. Validate token signature, issuer, audience, expiry, nonce/replay properties and key rotation using vetted identity libraries. Do not implement JWT cryptography from scratch. For SRE automation, prefer AWS IAM roles, Azure managed identities, GCP Workload Identity Federation and Kubernetes service-account federation.

Apply deny-by-default, least privilege, separation of duties and object-level authorization. Use distinct roles for read-only inventory, policy review and production remediation. Include tenant/account/subscription/project/namespace scope in every decision. Do not rely solely on group membership or a request-supplied `is_admin` flag. Log allow/deny decisions without logging bearer tokens.

The executable lab models an already-authenticated principal with a tiny role matrix; it does **not** implement an authentication provider or cryptographic token validation.

AWS recommends temporary credentials and least privilege. ([7][doc-7]) Authentication establishes identity. ([8][doc-8])

OWASP recommends checking authorization on every request. ([9][doc-9])

## 4. OWASP-aligned secure coding

| Risk | Production Python mitigation |
|---|---|
| Broken access control | Object-level, tenant-scoped checks and deny-by-default |
| Cryptographic failures | TLS, vetted cryptography, KMS and rotation |
| Injection | SQL parameters, no `eval`, safe subprocess arguments |
| Insecure design | Threat models, abuse cases, security gates |
| Security misconfiguration | Secure defaults, IaC policy, no public debug endpoints |
| Vulnerable/outdated components | Lockfiles, provenance, scanning and patch SLAs |
| Identification/authentication failures | OIDC/OAuth verification, MFA and short-lived tokens |
| Software/data integrity failures | Signed releases, verified artifact provenance |
| Logging/monitoring failures | Structured redacted audit, retention and alerts |
| SSRF | Destination allowlists, egress controls, DNS/redirect protection |

OWASP Top 10 and API Security Top 10 are useful reference taxonomies; they are not a complete security standard or substitute for risk assessment.

OWASP catalogs common API security risks. ([10][doc-10]) The OWASP Top Ten highlights categories of web application risk. ([11][doc-11])

## 5. Dependencies and software supply chain

Pin exact versions with hashes in a lockfile, use approved package indexes, isolate builds and generate SBOMs. Run `pip-audit`, Bandit, Ruff and secret scanners in CI; review results and false positives. Use protected branches, signed provenance/attestations, least-privilege CI tokens and reproducible build strategies. Rotate compromised publishing credentials and quarantine suspicious packages.

A SHA-256 digest proves bytes match a **trusted expected digest**; an attacker-controlled manifest and matching digest prove nothing about publisher authenticity. The lab verifies digest matching and checks dependency metadata but does not fetch packages or perform vulnerability scans.

Dependency management is part of software supply chain security. ([12][doc-12]) pip-audit checks Python dependencies for known vulnerabilities. ([13][doc-13])

Hash-checking mode requires hashes for all requirements. ([14][doc-14])

## 6. Secrets handling

Prefer identity federation over static cloud keys. Retrieve secret values only in a narrow runtime boundary when absolutely necessary, never in CI logs or exception traces. Avoid command-line secrets, environment dumps, core dumps and broad Kubernetes Secret listing. Use cloud secret managers, envelope encryption and restricted KMS access. Kubernetes Secret data is base64 encoded, not inherently encrypted.

Rotation runbook: inventory consumers, stage a new version, validate connection pools, retain rollback path, monitor authentication errors, then revoke the old version. For PostgreSQL, MongoDB, Elasticsearch and Kafka, account for different credentials and application reload behaviors. ()

The redaction helper handles selected keys in JSON-like lists and dictionaries. It cannot recognize a credential embedded in ordinary text. Emit only approved fields and fixed event names. Use the small `audit_event` record as a starting point.

Secret management includes rotation and access control. ([15][doc-15])

## 7. Safe automation and change control

A production change workflow separates observation, advisory plan, independently authenticated approval, execution, verification and rollback. Bind provider, scope, resource ID, action, ticket, expected version and expiry. Idempotency keys, optimistic concurrency and write-side authorization must be enforced by the executor, not merely by a UI. SHA-256 plan fingerprints are not digital signatures.

The Chapter 101 code implements advisory actions only; even valid simulated approval yields zero writes. It rejects `delete`, `restart` and other privileged actions.

hashlib provides SHA-256 digests. ([16][doc-16])

## 8. SRE/DBRE production incident scenarios

| Scenario | Detection and response |
|---|---|
| SQL injection attempt in DBRE API | Reject, parameterize and inspect audit |
| Cross-tenant PostgreSQL inventory request | Enforce resource-scoped authorization |
| Cloud metadata SSRF | Deny link-local and restrict egress |
| Path traversal in log export | Reject, enforce directory containment and no-follow |
| Secret printed in exception | Contain, redact, rotate and review log retention |
| Malicious dependency update | Quarantine, verify provenance, roll back |
| CI token leaked | Revoke, audit pipelines and rotate |
| AWS role privilege escalation | Review STS, IAM and CloudTrail |
| Azure managed identity wrong scope | Deny and verify tenant/subscription |
| GCP workload identity mismatch | Verify issuer, subject, audience and project |
| Kubernetes overbroad RBAC | Reduce Secret/list and pod/exec permissions |
| Approval replay or self-approval | Reject with expiry and separation of duties |
| DB credential rotation outage | Validate consumer refresh and rollback |
| Unsafe regex/large payload DoS | Bound lengths, timeouts and budgets |

Kubernetes Secrets store sensitive data and require access controls. ([17][doc-17]) PostgreSQL reports backend state and waits through pg_stat_activity. ([18][doc-18])

An incident commander coordinates the response. ([19][doc-19])

## 9. Operational runbooks

**Unauthorized access:** identify principal/resource/action and trust boundary; deny, preserve audit, assess blast radius and remediate IAM.

**Secret exposure:** contain logs, revoke compromised tokens, rotate with consumer verification and investigate downstream access.

**Dependency compromise:** freeze builds, verify SBOM/provenance, isolate affected deployments and deploy trusted artifacts.

**Injection/SSRF:** block entry point, inspect telemetry, patch validation, test egress restrictions and perform forensic review.

**Production database access incident:** confirm role, credentials, TLS, pool state, audit and recovery path before changing auth.

**Change gate failure:** verify approved ticket, separate approver, expiry, exact plan digest and rollback; do not proceed.

Limit access to secrets to the identities that need them. ([15][doc-15])

## 10. Labs and assessment

The [complete lab](labs/101-production-security-secure-coding-sre-dbre-lab.md) and [executable project](labs/101/README.md) cover schema validation, RBAC, path and IP guards, redaction, dependency digests, audit records, approval gates and automated unit tests.

**100-point assessment:** threat modeling (20), input/OWASP defenses (20), authn/authz and least privilege (20), dependencies/secrets (15), operational safety and incident response (15), tests and runbooks (10). Passing score ≥90 with test evidence and reviewed production limitations.

**Validation boundary:** The local tests passed on Linux. Hosted CI, live identity providers and production security review remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Exceptions][doc-1]
2. OWASP — [Logging - OWASP Cheat Sheet Series][doc-2]
3. OWASP — [Threat Modeling - OWASP Cheat Sheet Series][doc-3]
4. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-4]
5. Python 3.12 — [ipaddress — IPv4/IPv6 manipulation library][doc-5]
6. OWASP — [API7:2023 Server Side Request Forgery - OWASP API Security Top 10][doc-6]
7. AWS — [Security best practices in IAM - AWS Identity and Access Management][doc-7]
8. OWASP — [Authentication - OWASP Cheat Sheet Series][doc-8]
9. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-9]
10. OWASP — [OWASP API Security Project][doc-10]
11. OWASP — [OWASP Top 10][doc-11]
12. OWASP — [Software Supply Chain Security - OWASP Cheat Sheet Series][doc-12]
13. pypa/pip-audit — [Project documentation][doc-13]
14. pip — [Secure installs - pip documentation v26.3.1][doc-14]
15. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-15]
16. Python 3.12 — [hashlib — Secure hashes and message digests][doc-16]
17. Kubernetes — [Secrets][doc-17]
18. PostgreSQL current — [The Cumulative Statistics System][doc-18]
19. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-19]

### Additional reading for the chapter and lab

20. Python 3.12 — [Built-in Types][doc-20]
21. OWASP — [Input Validation - OWASP Cheat Sheet Series][doc-21]
22. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-22]
23. Python 3 — [ipaddress — IPv4/IPv6 manipulation library][doc-23]
24. OWASP — [OS Command Injection Defense - OWASP Cheat Sheet Series][doc-24]
25. OWASP — [SQL Injection Prevention - OWASP Cheat Sheet Series][doc-25]
26. OWASP — [Deserialization - OWASP Cheat Sheet Series][doc-26]
27. Bandit — [Welcome to Bandit][doc-27]
28. Astral — [Ruff][doc-28]
29. Elastic — [Stack monitoring][doc-29]
30. Apache Kafka 4.1 — [Design][doc-30]
31. MongoDB — [serverStatus (database command) - Database Manual - MongoDB Docs][doc-31]
32. Python 3.12 — [unittest — Unit testing framework][doc-32]
33. OWASP — [Overview][doc-33]
34. Python 3.12 — [venv — Creation of virtual environments][doc-34]
35. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-35]
36. GitHub — [Secure use reference - GitHub Docs][doc-36]
37. Python 3.12 — [Built-in Exceptions · ValueError][doc-37]

[doc-1]: https://docs.python.org/3.12/library/exceptions.html
[doc-2]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-3]: https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html
[doc-4]: https://docs.python.org/3.12/library/pathlib.html
[doc-5]: https://docs.python.org/3.12/library/ipaddress.html
[doc-6]: https://owasp.org/API-Security/editions/2023/en/0xa7-server-side-request-forgery/
[doc-7]: https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html
[doc-8]: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
[doc-9]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-10]: https://owasp.org/www-project-api-security/
[doc-11]: https://owasp.org/www-project-top-ten/
[doc-12]: https://cheatsheetseries.owasp.org/cheatsheets/Software_Supply_Chain_Security_Cheat_Sheet.html
[doc-13]: https://github.com/pypa/pip-audit
[doc-14]: https://pip.pypa.io/en/stable/topics/secure-installs/
[doc-15]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-16]: https://docs.python.org/3.12/library/hashlib.html
[doc-17]: https://kubernetes.io/docs/concepts/configuration/secret/
[doc-18]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-19]: https://sre.google/sre-book/managing-incidents/
[doc-20]: https://docs.python.org/3.12/library/stdtypes.html
[doc-21]: https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html
[doc-22]: https://docs.python.org/3.12/library/os.html
[doc-23]: https://docs.python.org/3/library/ipaddress.html
[doc-24]: https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html
[doc-25]: https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html
[doc-26]: https://cheatsheetseries.owasp.org/cheatsheets/Deserialization_Cheat_Sheet.html
[doc-27]: https://bandit.readthedocs.io/en/latest/
[doc-28]: https://docs.astral.sh/ruff/
[doc-29]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-30]: https://kafka.apache.org/41/design/design/
[doc-31]: https://www.mongodb.com/docs/manual/reference/command/serverStatus/
[doc-32]: https://docs.python.org/3.12/library/unittest.html
[doc-33]: https://owasp.org/www-project-application-security-verification-standard/
[doc-34]: https://docs.python.org/3.12/library/venv.html
[doc-35]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-36]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-37]: https://docs.python.org/3.12/library/exceptions.html#ValueError

---

[Previous · 100](../10-kubernetes-cloud-platform-engineering/100-python-cloud-native-platform-engineering-production-capstone.md) · [Part 11 directory](../README.md#part-11) · [Next · 102](102-python-identity-authentication-authorization-production-systems.md)
