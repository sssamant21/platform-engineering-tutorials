# Chapter 103 — Python Secrets Management, Encryption and Key Lifecycle Automation

## Local exercise

Use a placeholder token in a fake settings object. Verify that neither normal output nor an error message reveals the placeholder.

## Keep a placeholder out of messages

```python
from dataclasses import dataclass, field

@dataclass
class Settings:
    token: str = field(repr=False)

settings = Settings("DEMO_ONLY")
try:
    raise ValueError("Settings unavailable")
except ValueError as error:
    message = str(error)
assert settings.token not in repr(settings) + message
print(settings, message)
```

Expected output

```text
Settings() Settings unavailable
```

The generated representation omits the field. The attribute is still accessible and a dictionary conversion could expose it. Use only the fake value here and log a small set of approved fields. ([1][doc-1], [2][doc-2])

[Python reference · dataclasses](https://docs.python.org/3.12/library/dataclasses.html)

[Course directory](../README.md) · [Extended lab](labs/103-secrets-encryption-key-lifecycle-sre-dbre-lab.md) · [Next example](104-python-security-auditing-compliance-automation-policy-as-code.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 103/120 | Python 3.11+**

[Complete hands-on lab](labs/103-secrets-encryption-key-lifecycle-sre-dbre-lab.md) · [Executable offline project](labs/103/README.md)

## Learning outcomes

Design secrets management, encryption at rest/in transit, envelope encryption, KMS/key vault integrations, rotation, workload identity, incident response and safe DBRE credential lifecycles across AWS, Azure, GCP and Kubernetes. Build a **metadata-only, no-crypto/no-write simulator** for policy validation, version-bound advisory plans and simulated approval gates.

## Architecture

```text
AWS Secrets Manager / KMS ───┐
Azure Key Vault / Managed HSM ├──> metadata-only scoped inventory
GCP Secret Manager / Cloud KMS ┤             |
Kubernetes Secrets / KMS plugin ─┘            v
                            identity + version + rotation + audit
                                            |
                                policy-as-code findings
                                            |
                            version-bound advisory rotation plan
                                            |
                           independent approval + consumer readiness
                                            |
                              dry-run report / zero mutations
```

Sources [3][doc-3], [4][doc-4], [5][doc-5]

## 1. Cryptography fundamentals

**Encryption vs hashing vs signing:** encryption provides confidentiality; cryptographic hashes support integrity fingerprints but do not prove provenance; MACs and digital signatures authenticate integrity under appropriate key management. Never invent a cipher or construct your own crypto protocol. Use maintained, reviewed libraries and platform cryptographic services. ([6][doc-6], [7][doc-7])

**Symmetric encryption:** AES-GCM is an authenticated-encryption construction. Use a fresh, unique nonce per encryption under the same key; protect associated data and verify authentication tags. Nonce reuse can catastrophically compromise security. Do not use ECB or unauthenticated CBC for new designs. Prefer KMS envelope-encryption APIs or reviewed libraries. ([8][doc-8])

**Asymmetric cryptography:** public/private key pairs support signatures and key exchange. Avoid assuming that encryption and signing keys are interchangeable. Enforce algorithm policies, secure random generation, rotation and separation of duties.

**Hashing:** SHA-256 is suitable for deterministic plan identifiers, not password storage. Passwords require purpose-built, salted, memory-hard password hashing such as Argon2id with an appropriate work factor and rate limiting. Never use plain SHA-256 for passwords. ([9][doc-9], [10][doc-10])

## 2. Encryption at rest and in transit

At rest: database/storage encryption, key access policies, backups, snapshots and log/telemetry handling all matter. KMS-backed storage encryption does not automatically encrypt every application-level secret or prevent authorized plaintext reads.

In transit: TLS 1.2+ with strong configurations (prefer TLS 1.3), hostname and certificate validation, mTLS where appropriate and controlled trust roots. Do not disable certificate verification to fix an outage. TLS does not replace application authorization. ([11][doc-11], [14][doc-14])

Sources [12][doc-12], [13][doc-13]

## 3. Envelope encryption

```text
KMS-managed key-encryption key (KEK)
         |
         +-- Generate / wrap data-encryption key (DEK)
                       |
                 AES-GCM encrypt data
                       |
           store ciphertext + wrapped DEK + metadata
```

Decrypt only within an authorized service boundary; use KMS to unwrap the DEK, then authenticated-decrypt the data. Avoid plaintext DEK logging, caching beyond necessity or storing it alongside ciphertext without wrapping. Distinguish **KEK rotation**, **DEK rewrapping**, and **data re-encryption**; changing the KEK version does not necessarily re-encrypt existing data. Design key revocation carefully to avoid irreversible data loss. ([4][doc-4], [8][doc-8], [15][doc-15])

Associated data is authenticated but remains visible. Use only nonsecret metadata there. Keep the nonce, authentication tag or combined ciphertext, algorithm and key reference needed by the supported decrypt operation. Before retiring a key version, verify restore access for older backups as well as current data.

## 4. AWS KMS and Secrets Manager

Use IAM roles/STS and least-privilege resource/key policies. AWS KMS supports key policies, grants, encryption context, rotation configurations and CloudTrail audit. Secrets Manager supports version staging and managed rotation patterns, including Lambda workflows. Distinguish `DescribeSecret` metadata from `GetSecretValue` payload retrieval. Encryption context is authenticated associated metadata, not a secret. ([3][doc-3], [16][doc-16], [17][doc-17])

Validate region/account, cross-account grants, key state, deletion waiting periods and downstream consumers before rotating or disabling keys. The executable lab does not call boto3.

Sources [18][doc-18], [19][doc-19] · Product documentation [20][doc-20], [21][doc-21], [22][doc-22]

## 5. Azure Key Vault and Managed HSM

Use Microsoft Entra ID managed identities and scoped RBAC. Key Vault stores secrets, keys and certificates; Managed HSM provides distinct isolation/governance options. Plan key/secret versioning, expiry, Event Grid-based lifecycle notifications and diagnostic logs. Azure data-plane permissions differ from management-plane roles. Never log values returned by `get_secret`; the lab never calls it.

Sources [23][doc-23], [24][doc-24], [25][doc-25], [26][doc-26], [27][doc-27] · Product documentation [28][doc-28]

## 6. GCP Cloud KMS and Secret Manager

Use Workload Identity Federation or GKE Workload Identity and least-privilege IAM. Cloud KMS manages CryptoKeys/CryptoKeyVersions with primary versions and lifecycle states; Secret Manager manages secret versions and replication. Distinguish KMS cryptographic operations from Secret Manager payload access. Cloud Audit Logs, key rotation schedules, destroy/disable states and regional availability are essential. ([4][doc-4], [29][doc-29], [30][doc-30])

Sources [31][doc-31], [32][doc-32] · Product documentation [33][doc-33]

## 7. Kubernetes Secrets and encryption

Kubernetes Secret `data` is base64-encoded, **not inherently encrypted**. Enable encryption at rest for API-server-managed resources, control etcd and backup access, restrict RBAC and avoid unnecessarily mounting tokens/secrets. External Secrets Operator, Secrets Store CSI Driver and workload identity can reduce static secret distribution, but each adds reconciliation, refresh and failure-mode considerations. Secret volume updates and environment-variable updates have different refresh behavior; application reload may be required. ([34][doc-34], [35][doc-35])

A key version change and a database password change have different consumers. Google Cloud KMS rotation selects a new primary for future symmetric encryption. Google Secret Manager rotation schedules send notifications to a separate workflow. For Kubernetes, verify the API server storage configuration and migration of existing records. Enabling a provider alone leaves older records unchanged. ([5][doc-5])

Product documentation [36][doc-36]

## 8. Credential and key lifecycle

Inventory → assign owner → define expiry/rotation → stage new version → validate consumers → promote new version → observe errors/latency → retire old version after overlap → audit. For PostgreSQL, test connection pools, replication/HA, backup agents and emergency accounts; for MongoDB, Elasticsearch, Kafka and Redis validate application auth and connection refresh. ([31][doc-31])

Rotation must be **idempotent, version-aware and rollback-capable**. Avoid disabling a KMS key before confirming all historical ciphertext/backup dependencies. For compromised keys, containment and emergency re-encryption may be necessary; normal periodic rotation is not sufficient. ([7][doc-7], [27][doc-27])

Sources [37][doc-37], [18][doc-18]

## 9. Policy-as-code and governance

Example controls: production owner required; TLS and at-rest encryption enabled; workload identities preferred; audit enabled; secret age known and within policy; key/version state and resource scope verified. A missing inventory segment must produce **unknown**, not compliant. Map evidence to actual CIS/NIST/SOC 2 requirements rather than claiming certification from synthetic checks.

Sources [38][doc-38], [39][doc-39], [40][doc-40]

## 10. Security incidents and runbooks

| Scenario | Safe response |
|---|---|
| KMS access denied | Verify identity, key policy, grants and scope |
| Azure Key Vault 403 | Check Entra principal, RBAC, firewall/private endpoint |
| GCP KMS key disabled | Stop and inspect version/decrypt dependencies |
| Kubernetes secret in logs | Contain, redact, rotate and audit |
| PostgreSQL password rotation outage | Validate consumers and restore tested rollback |
| TLS certificate expired | Restore valid certificate chain; never bypass verification |
| Old encrypted backup unreadable | Verify historical KEK/DEK lifecycle |
| KMS throttling | Bound retries, backoff and circuit breaker |
| Unowned secret | Escalate and assign owner |
| Partial inventory | Mark unknown and preserve evidence |

**Runbook — key disable/compromise:** contain, preserve audit, map ciphertext and backup dependencies, validate recovery, rotate/re-encrypt if required, monitor and document. ([41][doc-41], [30][doc-30])

**Runbook — credential rotation failure:** stop revocation, verify version state, refresh connection pools, validate database HA and rollback safely.

**Runbook — TLS failure:** check expiry, chain, SAN/hostname, trust store, cipher policy and clock; no insecure fallback.

**Runbook — Kubernetes secret exposure:** assess RBAC/etcd/backups, revoke exposed credentials, enable encryption and audit.

**Runbook — compliance:** validate collection completeness, policy version, exceptions, ownership and evidence.

Sources [37][doc-37]

## 11. Hands-on lab and validation

The [full lab](labs/103-secrets-encryption-key-lifecycle-sre-dbre-lab.md) and [offline project](labs/103/README.md) provide synthetic AWS/Azure/GCP/Kubernetes metadata, rotation checks, policy findings, bounded pagination, version-bound SHA-256 advisory plans, simulated independent approval, consumer readiness, incident exercises, runbooks and a 100-point assessment.

**Critical distinction:** This lab **does not implement cryptographic encryption/decryption, live KMS/Secrets Manager calls, secret payload access or real key rotation**. Its purpose is to safely practice lifecycle governance and incident decisions. Runtime test execution, CI, live integration and security acceptance remain pending.

Sources [42][doc-42], [37][doc-37]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [dataclasses — Data Classes][doc-1]
2. Python 3.12 — [Built-in Exceptions][doc-2]
3. AWS — [AWS KMS keys - AWS Key Management Service][doc-3]
4. Google Cloud — [Envelope encryption | Cloud Key Management Service | Google Cloud Documentation][doc-4]
5. Kubernetes — [Using a KMS provider for data encryption][doc-5]
6. OWASP — [Cryptographic Storage - OWASP Cheat Sheet Series][doc-6]
7. OWASP — [Key Management - OWASP Cheat Sheet Series][doc-7]
8. PyCA cryptography — [Authenticated encryption][doc-8]
9. OWASP — [Password Storage - OWASP Cheat Sheet Series][doc-9]
10. RFC Editor — [RFC 9106: Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications][doc-10]
11. Python 3.12 — [ssl — TLS/SSL wrapper for socket objects][doc-11]
12. OWASP — [Transport Layer Security - OWASP Cheat Sheet Series][doc-12]
13. RFC Editor — [RFC 8446 · TLS 1.3][doc-13]
14. RFC Editor — [RFC 9325: Recommendations for Secure Use of Transport Layer Security (TLS) and Datagram Transport Layer Security (DTLS)][doc-14]
15. AWS — [GenerateDataKey - AWS Key Management Service][doc-15]
16. AWS — [Rotate AWS KMS keys - AWS Key Management Service][doc-16]
17. AWS — [DescribeSecret - AWS Secrets Manager][doc-17]
18. AWS — [Rotate AWS Secrets Manager secrets - AWS Secrets Manager][doc-18]
19. AWS — [Encryption context - AWS Key Management Service][doc-19]
20. AWS — [KMS][doc-20]
21. AWS — [SecretsManager][doc-21]
22. AWS — [What is AWS Secrets Manager? - AWS Secrets Manager][doc-22]
23. Microsoft Learn — [Configure cryptographic key auto-rotation in Azure Key Vault][doc-23]
24. Microsoft Learn — [Azure Key Vault soft-delete][doc-24]
25. Microsoft Learn — [Azure Key Vault Managed HSM Overview - Azure Key Vault Managed HSM][doc-25]
26. Microsoft Learn — [Grant permission to applications to access an Azure key vault using Azure RBAC][doc-26]
27. Microsoft Learn — [Rotation tutorial for resources with one set of authentication credentials stored in Azure Key Vault][doc-27]
28. Microsoft Learn — [Azure Key Vault Overview - Azure Key Vault][doc-28]
29. Google Cloud — [Key rotation | Cloud Key Management Service | Google Cloud Documentation][doc-29]
30. Google Cloud — [Destroy and restore key versions | Cloud Key Management Service | Google Cloud Documentation][doc-30]
31. Google Cloud — [About rotation schedules | Secret Manager | Google Cloud Documentation][doc-31]
32. Google Cloud — [Access control with IAM | Secret Manager | Google Cloud Documentation][doc-32]
33. Google Cloud — [Secret Manager overview | Google Cloud Documentation][doc-33]
34. Kubernetes — [Encrypting Confidential Data at Rest][doc-34]
35. Kubernetes — [Good practices for Kubernetes Secrets][doc-35]
36. Kubernetes — [Secrets][doc-36]
37. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-37]
38. Open Policy Agent — [Policy Language][doc-38]
39. Open Policy Agent — [Open Policy Agent (OPA)][doc-39]
40. Kubernetes — [Validating Admission Policy][doc-40]
41. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-41]
42. Python 3.12 — [unittest — Unit testing framework][doc-42]

### Additional reading for the chapter and lab

43. Python 3.12 — [venv — Creation of virtual environments][doc-43]
44. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-44]
45. Python 3.12 — [hashlib — Secure hashes and message digests][doc-45]
46. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-46]
47. GitHub — [Secure use reference - GitHub Docs][doc-47]

[doc-1]: https://docs.python.org/3.12/library/dataclasses.html
[doc-2]: https://docs.python.org/3.12/library/exceptions.html
[doc-3]: https://docs.aws.amazon.com/kms/latest/developerguide/concepts.html
[doc-4]: https://cloud.google.com/kms/docs/envelope-encryption
[doc-5]: https://kubernetes.io/docs/tasks/administer-cluster/kms-provider/
[doc-6]: https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html
[doc-7]: https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html
[doc-8]: https://cryptography.io/en/latest/hazmat/primitives/aead/
[doc-9]: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
[doc-10]: https://www.rfc-editor.org/rfc/rfc9106.html
[doc-11]: https://docs.python.org/3.12/library/ssl.html
[doc-12]: https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html
[doc-13]: https://www.rfc-editor.org/rfc/rfc8446.html
[doc-14]: https://www.rfc-editor.org/rfc/rfc9325.html
[doc-15]: https://docs.aws.amazon.com/kms/latest/APIReference/API_GenerateDataKey.html
[doc-16]: https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html
[doc-17]: https://docs.aws.amazon.com/secretsmanager/latest/apireference/API_DescribeSecret.html
[doc-18]: https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html
[doc-19]: https://docs.aws.amazon.com/kms/latest/developerguide/encrypt_context.html
[doc-20]: https://docs.aws.amazon.com/boto3/latest/reference/services/kms.html
[doc-21]: https://docs.aws.amazon.com/boto3/latest/reference/services/secretsmanager.html
[doc-22]: https://docs.aws.amazon.com/secretsmanager/latest/userguide/intro.html
[doc-23]: https://learn.microsoft.com/en-us/azure/key-vault/keys/how-to-configure-key-rotation
[doc-24]: https://learn.microsoft.com/en-us/azure/key-vault/general/soft-delete-overview
[doc-25]: https://learn.microsoft.com/en-us/azure/key-vault/managed-hsm/overview
[doc-26]: https://learn.microsoft.com/en-us/azure/key-vault/general/rbac-guide
[doc-27]: https://learn.microsoft.com/en-us/azure/key-vault/secrets/tutorial-rotation
[doc-28]: https://learn.microsoft.com/en-us/azure/key-vault/general/overview
[doc-29]: https://cloud.google.com/kms/docs/key-rotation
[doc-30]: https://cloud.google.com/kms/docs/destroy-restore
[doc-31]: https://cloud.google.com/secret-manager/docs/rotation-recommendations
[doc-32]: https://docs.cloud.google.com/secret-manager/docs/access-control
[doc-33]: https://cloud.google.com/secret-manager/docs/overview
[doc-34]: https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/
[doc-35]: https://kubernetes.io/docs/concepts/security/secrets-good-practices/
[doc-36]: https://kubernetes.io/docs/concepts/configuration/secret/
[doc-37]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-38]: https://www.openpolicyagent.org/docs/policy-language
[doc-39]: https://www.openpolicyagent.org/docs
[doc-40]: https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/
[doc-41]: https://sre.google/sre-book/managing-incidents/
[doc-42]: https://docs.python.org/3.12/library/unittest.html
[doc-43]: https://docs.python.org/3.12/library/venv.html
[doc-44]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-45]: https://docs.python.org/3.12/library/hashlib.html
[doc-46]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-47]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 102](102-python-identity-authentication-authorization-production-systems.md) · [Part 11 directory](../README.md#part-11) · [Next · 104](104-python-security-auditing-compliance-automation-policy-as-code.md)
