# Chapter 102 — Python Identity, Authentication and Authorization for Production Systems

## Local exercise

Give authors and readers different permissions in a notebook app. Verify that a reader cannot edit and an unknown role receives no permissions.

## Decide who may edit

```python
permissions = {"author": {"read", "edit"}, "reader": {"read"}}

def allowed(role, action):
    return action in permissions.get(role, set())

print(allowed("author", "edit"), allowed("reader", "edit"))
print(allowed("unknown", "read"))
```

Expected output

```text
True False
False
```

An unknown role gets an empty set. A real application must establish the user’s role from a trusted source. Try checking an unknown action for the author. ([1][doc-1], [2][doc-2])

[Python reference · stdtypes](https://docs.python.org/3.12/library/stdtypes.html)

[Course directory](../README.md) · [Extended lab](labs/102-identity-authentication-authorization-sre-dbre-lab.md) · [Next example](103-python-secrets-management-encryption-key-lifecycle-automation.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 102/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/102-identity-authentication-authorization-sre-dbre-lab.md) · [Executable offline project](labs/102/README.md)

## Objectives

Design production-grade authentication, authorization and identity federation for Python services. Explain OAuth 2.0, OpenID Connect (OIDC), JSON Web Tokens (JWT), role-based and attribute-based access control (RBAC/ABAC), Kubernetes service accounts, AWS IAM, Microsoft Entra ID/Azure managed identity and Google Cloud Workload Identity Federation. Build a **safe offline policy simulator** with denial-by-default, tenant isolation, expiry, replay detection and audit logs.

## Architecture

```text
Human / workload
      |
Identity Provider (OIDC / IAM federation)
      |
OAuth authorization / token issuance
      |
API gateway -> TLS -> JWT signature + iss/aud/exp/nbf verification
      |
Principal (subject, tenant, roles, scopes, auth context)
      |
RBAC + ABAC + resource ownership / environment
      |
Scoped service / database action
      |
Structured audit -> SIEM, SLO, incident investigation
```

The runnable lab models the **post-verification authorization decision**. It does not issue or cryptographically verify JWTs, contact an identity provider, mint cloud credentials, or access production resources.

Sources [3][doc-3], [4][doc-4]

## 1. Authentication versus authorization

Authentication establishes who a principal is; authorization determines what that principal may do on a specific object. Identity proof is not permission. Enforce authorization at every service boundary and every object access (including object-level and tenant-level checks); do not rely only on API gateway filtering or a UI role. ([2][doc-2], [5][doc-5])

A production principal should carry a stable subject, trusted tenant identifier, role assignments, approved scopes, authentication strength, expiry and token identifier. Never trust user-controlled HTTP headers to establish tenant or roles.

## 2. OAuth 2.0

OAuth 2.0 delegates access to resources using scoped access tokens. For interactive browser/mobile applications, prefer authorization code flow with PKCE and a properly validated redirect URI. Confidential backend clients use appropriate client authentication. Machine-to-machine workflows can use client credentials where supported. Avoid implicit grant and resource owner password credentials. Distinguish authorization server, client, resource server and resource owner. ([9][doc-9])

Use narrowly scoped tokens, least privilege, short lifetimes, refresh-token rotation/reuse detection where applicable, and TLS. OAuth access tokens are not necessarily JWTs: they can be opaque and require introspection.

Sources [6][doc-6], [7][doc-7], [8][doc-8], [10][doc-10]

## 3. OpenID Connect

OIDC adds an identity layer, including an ID token intended for the client. Verify issuer, audience, nonce when required, expiration and cryptographic signature. **Do not send ID tokens as API access tokens** unless an explicitly designed protocol requires it. Fetch issuer metadata and signing keys from trusted endpoints; pin the issuer and allowed algorithms. ([11][doc-11], [9][doc-9])

## 4. JWT validation

Production JWT verification must use a maintained library and trusted verification keys from a configured source such as a JWKS endpoint, never a home-grown cryptographic parser. For this service profile, require an approved asymmetric signing algorithm, signature verification, exact issuer, the intended audience, `exp` and the expected token type. Check `nbf` when supplied and require it if the profile mandates it. Use `kid` only to select from trusted keys. These fields vary across JWT profiles. Do not accept `alg=none`, algorithm confusion, untrusted `jku` URLs, unsigned payloads or tokens for another service. Handle clock skew narrowly, rotate keys and cache JWKS with bounded TTL. Validate revocation/session state where required; signature validity alone does not prove authorization. ([13][doc-13], [4][doc-4])

**Offline exercise:** the simulator consumes a synthetic `VerifiedPrincipal` object that represents claims already verified by an upstream trusted verifier. It is **not** a JWT verification implementation.

Choose verification rules for the expected token type. Configure allowed algorithms and the trusted issuer independently of token contents. Require claims mandated by your profile. For example, PyJWT can validate an expiry when present while a missing expiry needs an explicit requirement. The lab consumes a verified identity with one audience. Production token formats can represent several audiences. A trusted key can also be provisioned locally.

Sources [12][doc-12], [14][doc-14]

## 5. RBAC and ABAC

RBAC maps roles to actions; ABAC adds trusted context such as tenant, environment, resource ownership, sensitivity and change-ticket state. Combine both for sensitive operations: role permission AND tenant match AND scope AND environmental policy. Separate operator from approver. Default deny on missing attributes. Keep permission checks centralized, versioned and tested against privilege escalation.

For DBRE, read-only observability can be broadly delegated while credential rotation, PostgreSQL failover, Elasticsearch index deletion and Kubernetes deployment changes require additional approvals and blast-radius constraints. ()

Only `dev`, `staging` and `prod` are valid lab environment labels. An unknown label stops evaluation. Case folding is a rule for simulated approval names only. Preserve the issuer’s exact subject identifier in production. The optional in-memory replay set models one use per issuer and token ID for sensitive operations. It cannot coordinate multiple processes, and ordinary access tokens can be reusable.

Sources [2][doc-2], [3][doc-3], [12][doc-12] · Product documentation [15][doc-15], [16][doc-16]

## 6. AWS, Azure, GCP and Kubernetes workload identity

**AWS:** IAM roles and STS temporary credentials, EKS Pod Identity or IAM Roles for Service Accounts. Validate trust policies, OIDC audience/subject constraints, cross-account roles and CloudTrail attribution. Avoid permanent access keys. ([17][doc-17], [18][doc-18])

**Azure:** Microsoft Entra ID managed identities and federated workload credentials. Restrict federated subject/issuer/audience, subscription and Azure RBAC scope. Verify that a token is intended for the requested resource, not merely issued by a trusted tenant. ([19][doc-19])

**GCP:** Workload Identity Federation / Workload Identity for GKE, service-account impersonation only where necessary, IAM Conditions and audit logs. Avoid service-account JSON keys. ([20][doc-20])

**Kubernetes:** namespace-scoped service accounts, projected bounded-audience tokens, explicit RBAC, workload isolation and admission policy. Do not mount service-account tokens unnecessarily. A Kubernetes token is not a cloud token without a properly configured federation exchange. ([21][doc-21])

Product documentation [22][doc-22], [23][doc-23]

## 7. Threat model

| Threat | Mitigation |
|---|---|
| JWT algorithm confusion | Trusted verification library, algorithm allowlist |
| Token replay | Short expiry, token ID tracking for sensitive actions, sender constraints where supported |
| Cross-tenant IDOR/BOLA | Object-level tenant/owner authorization |
| Privilege escalation | Deny-by-default RBAC/ABAC and independent approval |
| Cloud credential leak | Federation, short-lived credentials, secret redaction |
| Confused deputy | Audience, scope and resource-bound policy |
| JWKS/key rotation outage | Controlled cache, issuer validation, operational runbook |
| Stale permissions | Token TTL, revocation strategy and entitlement synchronization |
| Misconfigured Kubernetes RBAC | Least privilege and namespace restrictions |
| Token in logs | Redaction and incident rotation/revocation |

Sources [24][doc-24], [13][doc-13], [9][doc-9]

## 8. Audit, retries and incident response

Log decision, subject pseudonym, tenant, action, resource, policy version, trace ID and reason code; **never log bearer tokens, secrets or full sensitive claims**. Distinguish authentication failure (401) from authorization denial (403). Do not blindly retry 401/403. Monitor token verification latency, failed authorizations, denied privileged operations and identity-provider availability. Preserve forensic evidence under retention and privacy policy.

Sources [25][doc-25], [26][doc-26], [27][doc-27], [28][doc-28]

## 9. Production security runbooks

**Token verification failure:** inspect issuer, audience, allowed algorithm, JWKS rotation, clock skew and expected token type; do not disable signature validation.

**Cross-tenant access attempt:** deny, preserve audit evidence, assess scope and check all object-level access paths.

**Compromised workload identity:** contain, revoke sessions where supported, rotate trust/credentials, audit API actions and re-establish least privilege.

**Authorization outage:** validate policy deployment, attribute completeness, identity provider and entitlement sync; fail closed for privileged actions.

**DBRE break-glass:** use a time-limited, separately approved, audited process with post-incident review; never embed permanent admin credentials. ([29][doc-29])

Sources [26][doc-26], [9][doc-9]

## 10. Hands-on lab

The [complete lab](labs/102-identity-authentication-authorization-sre-dbre-lab.md) and [Python project](labs/102/README.md) implement synthetic principal expiry, issuer/audience expectations, tenant isolation, RBAC/ABAC, scoped resources, sensitive-action approvals, replay checks and redacted audit decisions. The project includes automated tests, incident drills and a 100-point assessment.

**Validation boundary:** This is an offline policy simulator, **not** a JWT cryptographic verifier or cloud IAM integration. GitHub CI, live identity-provider tests and production security review remain pending.

Sources [30][doc-30], [2][doc-2]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Built-in Types][doc-1]
2. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-2]
3. OWASP — [REST Security - OWASP Cheat Sheet Series][doc-3]
4. RFC Editor — [RFC 9068: JSON Web Token (JWT) Profile for OAuth 2.0 Access Tokens][doc-4]
5. OWASP — [Authentication - OWASP Cheat Sheet Series][doc-5]
6. RFC Editor — [RFC 6749 · OAuth 2.0 authorization framework][doc-6]
7. RFC Editor — [RFC 6750 · Bearer token usage][doc-7]
8. RFC Editor — [RFC 7636 · Proof Key for Code Exchange][doc-8]
9. RFC Editor — [RFC 9700: Best Current Practice for OAuth 2.0 Security][doc-9]
10. RFC Editor — [RFC 8252 · OAuth 2.0 for native apps][doc-10]
11. OpenID Foundation — [Final: OpenID Connect Core 1.0 incorporating errata set 2][doc-11]
12. RFC Editor — [RFC 7519 · JSON Web Token][doc-12]
13. IETF — [RFC 8725 · JSON Web Token Best Current Practices][doc-13]
14. PyJWT — [API Reference][doc-14]
15. Elastic — [Get cluster statistics][doc-15]
16. PostgreSQL current — [Failover][doc-16]
17. AWS — [IAM roles for service accounts - Amazon EKS][doc-17]
18. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-18]
19. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-19]
20. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-20]
21. Kubernetes — [Service Accounts][doc-21]
22. Kubernetes — [Using RBAC Authorization][doc-22]
23. Microsoft Learn — [What is Azure role-based access control (Azure RBAC)?][doc-23]
24. OWASP — [OAuth2 - OWASP Cheat Sheet Series][doc-24]
25. OWASP — [Logging - OWASP Cheat Sheet Series][doc-25]
26. RFC Editor — [RFC 7009 · OAuth token revocation][doc-26]
27. RFC Editor — [RFC 7662 · OAuth token introspection][doc-27]
28. AWS Builders’ Library — [Timeouts, retries, and backoff with jitter][doc-28]
29. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-29]
30. Python 3.12 — [unittest — Unit testing framework][doc-30]

### Additional reading for the chapter and lab

31. Python 3.12 — [venv — Creation of virtual environments][doc-31]
32. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-32]
33. GitHub — [Secure use reference - GitHub Docs][doc-33]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-3]: https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html
[doc-4]: https://www.rfc-editor.org/rfc/rfc9068.html
[doc-5]: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
[doc-6]: https://www.rfc-editor.org/rfc/rfc6749.html
[doc-7]: https://www.rfc-editor.org/rfc/rfc6750.html
[doc-8]: https://www.rfc-editor.org/rfc/rfc7636.html
[doc-9]: https://www.rfc-editor.org/rfc/rfc9700.html
[doc-10]: https://www.rfc-editor.org/rfc/rfc8252.html
[doc-11]: https://openid.net/specs/openid-connect-core-1_0.html
[doc-12]: https://www.rfc-editor.org/rfc/rfc7519.html
[doc-13]: https://datatracker.ietf.org/doc/html/rfc8725
[doc-14]: https://pyjwt.readthedocs.io/en/stable/api.html
[doc-15]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cluster-stats
[doc-16]: https://www.postgresql.org/docs/current/warm-standby-failover.html
[doc-17]: https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html
[doc-18]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-19]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-20]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-21]: https://kubernetes.io/docs/concepts/security/service-accounts/
[doc-22]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-23]: https://learn.microsoft.com/en-us/azure/role-based-access-control/overview
[doc-24]: https://cheatsheetseries.owasp.org/cheatsheets/OAuth2_Cheat_Sheet.html
[doc-25]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-26]: https://www.rfc-editor.org/rfc/rfc7009.html
[doc-27]: https://www.rfc-editor.org/rfc/rfc7662.html
[doc-28]: https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
[doc-29]: https://sre.google/sre-book/managing-incidents/
[doc-30]: https://docs.python.org/3.12/library/unittest.html
[doc-31]: https://docs.python.org/3.12/library/venv.html
[doc-32]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-33]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 101](101-python-production-security-architecture-secure-coding.md) · [Part 11 directory](../README.md#part-11) · [Next · 103](103-python-secrets-management-encryption-key-lifecycle-automation.md)
