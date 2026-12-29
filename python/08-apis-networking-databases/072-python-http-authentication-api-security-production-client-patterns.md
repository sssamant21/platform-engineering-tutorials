# Chapter 072 — Python HTTP Authentication, API Security and Production Client Patterns

## Inspect request metadata

```python
from urllib.request import Request
request = Request("https://example.org/books", headers={"Authorization": "Bearer demo"})
print(request.has_header("Authorization"))
```

Expected output is `True`.

This constructs a request locally. Header presence alone cannot establish identity. Remove the header and retest.

A Request can check its headers before the client sends it. ([1][doc-1])

## Keep a token out of the URL

Build a request without sending it. Only use the invented token below. A bearer token lets its holder act with its permissions.

```python
from urllib.request import Request

request = Request("https://example.invalid/books",
                  headers={"Authorization": "Bearer demo"})
print(request.get_method(), request.has_header("Authorization"))
print(request.full_url)
```

Expected output

```text
GET True
https://example.invalid/books
```

Remove the header and predict the first line. Constructing a request cannot tell you whether a server will accept it. Use HTTPS, keep credentials out of logs and review where redirects lead.

[RFC 6750 · Bearer token usage](https://www.rfc-editor.org/rfc/rfc6750.html) · [Catalog project](catalog/README.md)

A bearer token can be sent in the Authorization header. ([2][doc-2])

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/073-python-http-requests-sessions-pagination-resilient-api-integrations.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | 10–14 hours**

## Goals
Design secure HTTP clients and service endpoints for SRE/DBRE workflows. Implement API keys and bearer tokens safely, understand OAuth 2.0 client credentials and token lifecycles, enforce TLS and trusted hosts, avoid credential leaks across redirects, classify authentication failures, handle 429/503 with bounded retries, and test the security contract using a disposable local HTTP server.

## Architecture
```text
approved secret manager -> short-lived credential provider
                               |
Python client -> URL allowlist -> TLS/hostname validation -> Authorization header
      |                                                |
      +-- bounded GET retry (429/503) <- 401/403 terminal, no retry
      |                                                |
      +-- JSON contract and size limit <- local simulated API
      |
      +-- sanitized structured diagnostics (never tokens)
```

## 1. API keys
An API key identifies a caller or project; its security properties depend on the provider. Send keys in an approved header such as `X-API-Key` rather than URLs. Restrict scopes, rotate keys, maintain separate credentials per environment and store in an approved secret manager. Do not embed keys in source, shell history, metrics labels or logs. API keys do not automatically provide user-level authorization.

## 2. Bearer tokens and OAuth 2.0
A bearer token grants access to whoever possesses it. The `Authorization: Bearer <token>` header is appropriate only over verified HTTPS in production. OAuth 2.0 is an authorization framework, not an authentication protocol; OpenID Connect adds an identity layer. The client credentials grant is for confidential clients acting on their own behalf or under a prior arrangement. The authorization server normally omits a refresh token. An OAuth client authenticates to a token endpoint, receives an access token, caches it until near expiration and refreshes/reacquires according to provider policy. Do not assume refresh tokens are issued with client credentials. Scope tokens narrowly; verify issuer/audience/expiry at the **resource server** according to token format and trust policy. Do not confuse decoding a JWT with validating its signature.

OpenID Connect conveys authentication information in an ID token. ([3][doc-3]) OAuth 2.0 defines an authorization code grant. ([4][doc-4])

## 3. TLS, mTLS and certificate trust
HTTPS protects tokens in transit only when certificate chain, hostname and protocol validation remain enabled. Use default `ssl.create_default_context()` or provider-approved trust bundles. Never use `verify=False` or unverified contexts. mTLS adds client certificate authentication; protect private keys and rotate certificates. A loopback-only HTTP fixture is acceptable for a synthetic lab; it must not be used as a production security pattern.

create_default_context supplies default TLS settings for a specified purpose. ([5][doc-5])

## 4. Headers and redirects
Avoid tokens in query strings. Send `Accept` to express a preference and check the response `Content-Type` before parsing; set `Cache-Control: no-store` for sensitive responses. Limit allowed hosts and reject redirects unless their destinations are independently verified; cross-origin redirects can leak credentials. Avoid following redirect chains with authorization headers by default. Correlation IDs should be validated and should never contain credentials.

HTTP caching rules govern when a stored response can be reused. ([6][doc-6])

## 5. Authentication failure semantics
`401 Unauthorized` means authentication is absent or invalid and [requires a WWW-Authenticate challenge](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.2); `403 Forbidden` means the request is understood but access is denied. Do not repeatedly retry either status with the same credential. Refresh or rotate credentials through an approved workflow with a strict retry budget and never leak token values to diagnostics. `429` indicates rate limiting; `503` indicates temporary service unavailability. Retry only safe/idempotent requests.

Idempotence concerns the intended server effect of repeated requests. ([7][doc-7])

## 6. Retry, backoff and rate limits
Use a bounded attempt count, exponential delay and jitter. Interpret `Retry-After` as seconds or HTTP-date when supported, defer retries that would exceed the overall request budget. Never retry POST automatically without a provider-supported idempotency key and documented semantics. Control concurrency, prevent retry storms and use circuit breakers where needed.

Retry-After can specify a date or a delay in seconds. ([7][doc-7]) A 429 response can include Retry-After. ([8][doc-8])

## 7. Input validation and SSRF
Never fetch arbitrary user-provided URLs. Allowlist scheme, host, port and path; reject embedded credentials, fragments, redirects, IP literal surprises and DNS rebinding risks. Limit response body size and parse only expected JSON fields. Treat external status messages and error bodies as untrusted, especially in logs.

The loopback client disables environment proxies and redirects, and uses fake credentials only. A redacted `repr` protects that representation alone. The header, instance attributes and a dataclass converted to a dictionary can still expose the value.

Excluding a field from the generated representation does not remove the field. ([9][doc-9]) URL parsing alone does not validate a URL. ([10][doc-10])

## 8. Operational observability
Track status class, latency, attempts, rate limiting and sanitized error categories. Never record raw Authorization, API keys, client secrets, cookies, full URLs with sensitive query strings or complete response bodies. Maintain metrics cardinality using stable route templates. Use alerting on sustained SLO degradation, not individual expected 401 tests.

## 9. SRE/DBRE incident simulations
1. PostgreSQL monitoring API key is invalid: 401, no retry, escalate credential rotation.
2. Elasticsearch telemetry API rejects scope: 403, check least-privilege role assignments.
3. Kafka lag API returns 429: bounded retry and reduced polling.
4. Gateway returns 503 once: retry GET, verify recovery.
5. Service redirects to attacker host: refuse redirect; no token leak.
6. Invalid TLS certificate: fail closed and repair trust chain.
7. Expired OAuth access token: reacquire via approved token provider, not blind retry.
8. Oversized JSON payload: reject before parsing.
9. Unexpected response content type: reject contract drift.
10. Token accidentally appears in logs: block promotion, rotate and investigate.
11. Retry budget exhaustion: emit sanitized failure and preserve service stability.
12. Credential reused across staging and production: separate identities and scopes.

OAuth security guidance restricts redirect URI matching. ([11][doc-11]) Kafka exposes consumer lag metrics for monitoring. ([12][doc-12])

PostgreSQL reports backend state and waits through pg_stat_activity. ([13][doc-13])

## 10. Troubleshooting
| Symptom | Investigation | Safe response |
|---|---|---|
| 401 | Token expiry, key rotation, wrong audience | Reacquire/rotate through approved flow |
| 403 | Missing scope or RBAC | Request least-privilege access |
| 429 | Rate-limit headers and polling load | Bounded backoff, reduce concurrency |
| 503 | Gateway/upstream saturation | Limited GET retries, incident triage |
| TLS verification failure | CA, hostname, certificate lifetime | Fix trust, never disable validation |
| Redirect rejection | Unexpected Location target | Verify destination out of band |
| Malformed JSON | Upstream version/schema | Contract test, no blind retry |
| Unexpected secrets in logs | Handler, proxy or exception serialization | Revoke/rotate, sanitize, audit |

## 11. Runbooks
**Credential compromise:** revoke immediately, rotate in secret manager, review access logs, invalidate caches and document incident.

**OAuth token failure:** verify issuer/audience/scope and clock skew; refresh/reacquire only via trusted provider, cap retries and never log tokens.

**TLS outage:** inspect certificate chain/hostname/CA trust, coordinate rotation, verify mTLS identity and refuse insecure bypass.

**429 storm:** reduce poll frequency/concurrency, apply bounded jittered backoff and coordinate quota changes.

**403 authorization drift:** compare approved role/scope policy with deployment identity, restore least privilege and audit changes.

**Rollback:** restore last approved client and credential configuration, run synthetic integration tests, validate error rates and record approval.

## 12. Lab and assessment
[Chapter 072 — Secure HTTP Authentication and API Client SRE/DBRE Lab](labs/072-secure-http-authentication-api-client-sre-dbre-lab.md) contains complete Python source, a loopback HTTP server, automated tests, fault injection, CI example, security runbooks and a 100-point acceptance rubric. The fixture demonstrates header authentication, **not** a full OAuth provider, JWT validator or TLS endpoint; those require separate provider-specific integration tests.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [urllib.request — Extensible library for opening URLs][doc-1]
2. RFC Editor — [RFC 6750 · Bearer token usage][doc-2]
3. OpenID Foundation — [Final: OpenID Connect Core 1.0 incorporating errata set 2][doc-3]
4. RFC Editor — [RFC 6749 · OAuth 2.0 authorization framework][doc-4]
5. Python 3.12 — [ssl — TLS/SSL wrapper for socket objects][doc-5]
6. RFC Editor — [RFC 9111: HTTP Caching][doc-6]
7. RFC Editor — [RFC 9110: HTTP Semantics][doc-7]
8. RFC Editor — [RFC 6585 · Additional HTTP status codes][doc-8]
9. Python 3.12 — [dataclasses — Data Classes][doc-9]
10. Python 3.12 — [urllib.parse — Parse URLs into components][doc-10]
11. RFC Editor — [RFC 9700: Best Current Practice for OAuth 2.0 Security][doc-11]
12. Apache Kafka 4.1 — [Monitoring][doc-12]
13. PostgreSQL current — [The Cumulative Statistics System][doc-13]

### Additional reading for the chapter and lab

14. RFC Editor — [RFC 8446 · TLS 1.3][doc-14]
15. RFC Editor — [RFC 9525: Service Identity in TLS][doc-15]
16. IETF — [RFC 8725 · JSON Web Token Best Current Practices][doc-16]
17. RFC Editor — [RFC 3986 · URI generic syntax][doc-17]
18. Elastic — [Elasticsearch Python client][doc-18]
19. Python 3.12 — [unittest — Unit testing framework][doc-19]
20. Python 3.12 — [urllib.error — Exception classes raised by urllib.request][doc-20]
21. Python 3.12 — [json — JSON encoder and decoder][doc-21]
22. Python 3.12 — [http.server — HTTP servers][doc-22]
23. Python 3.12 — [venv — Creation of virtual environments][doc-23]
24. Astral — [The Ruff Formatter][doc-24]
25. Astral — [The Ruff Linter][doc-25]
26. Bandit — [bandit][doc-26]
27. pytest — [How to use unittest-based tests with pytest][doc-27]
28. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-28]
29. GitHub — [Secure use reference - GitHub Docs][doc-29]
30. RFC Editor — [RFC 9110: HTTP Semantics · section-15.5.2][doc-30]

[doc-1]: https://docs.python.org/3.12/library/urllib.request.html
[doc-2]: https://www.rfc-editor.org/rfc/rfc6750.html
[doc-3]: https://openid.net/specs/openid-connect-core-1_0.html
[doc-4]: https://www.rfc-editor.org/rfc/rfc6749.html
[doc-5]: https://docs.python.org/3.12/library/ssl.html
[doc-6]: https://www.rfc-editor.org/rfc/rfc9111.html
[doc-7]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-8]: https://www.rfc-editor.org/rfc/rfc6585.html
[doc-9]: https://docs.python.org/3.12/library/dataclasses.html
[doc-10]: https://docs.python.org/3.12/library/urllib.parse.html
[doc-11]: https://www.rfc-editor.org/rfc/rfc9700.html
[doc-12]: https://kafka.apache.org/41/operations/monitoring/
[doc-13]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-14]: https://www.rfc-editor.org/rfc/rfc8446.html
[doc-15]: https://www.rfc-editor.org/rfc/rfc9525.html
[doc-16]: https://datatracker.ietf.org/doc/html/rfc8725
[doc-17]: https://www.rfc-editor.org/rfc/rfc3986.html
[doc-18]: https://www.elastic.co/docs/reference/elasticsearch/clients/python
[doc-19]: https://docs.python.org/3.12/library/unittest.html
[doc-20]: https://docs.python.org/3.12/library/urllib.error.html
[doc-21]: https://docs.python.org/3.12/library/json.html
[doc-22]: https://docs.python.org/3.12/library/http.server.html
[doc-23]: https://docs.python.org/3.12/library/venv.html
[doc-24]: https://docs.astral.sh/ruff/formatter/
[doc-25]: https://docs.astral.sh/ruff/linter/
[doc-26]: https://bandit.readthedocs.io/en/latest/man/bandit.html
[doc-27]: https://docs.pytest.org/en/stable/how-to/unittest.html
[doc-28]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-29]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-30]: https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.2

---

[Previous · 071](071-python-http-fundamentals-rest-apis-reliable-api-clients.md) · [Part 8 directory](../README.md#part-8) · [Next · 073](073-python-http-requests-sessions-pagination-resilient-api-integrations.md)
