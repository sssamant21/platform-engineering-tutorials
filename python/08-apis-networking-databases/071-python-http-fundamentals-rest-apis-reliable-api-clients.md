# Chapter 071 — Python HTTP Fundamentals, REST APIs and Reliable API Clients

## Encode a query

```python
from urllib.parse import urlencode
print(urlencode({"title": "Art & Music"}))
```

Expected output is `title=Art+%26+Music`.

The ampersand is data. Decode the string with parse_qs.

The default urlencode behavior encodes spaces as plus signs. ([1][doc-1])

## Read a request and a response

A query string tells the server what you want. JSON carries the answer. Practice both conversions with a saved response.

```python
from urllib.parse import parse_qs, urlencode
import json

query = urlencode({"title": "Art & Music"})
print(parse_qs(query)["title"][0])
reply = json.loads('{"books": ["Art & Music"]}')
print(len(reply["books"]))
```

Expected output

```text
Art & Music
1
```

Replace the list with `[]`. A successful search can return zero matches. With a real response, check its status before decoding the body.

json.loads decodes a JSON document into Python values. ([2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/urllib.parse.html) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/072-python-http-authentication-api-security-production-client-patterns.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | 8–12 hours**

## Learning objectives
Understand HTTP/HTTPS, DNS, TLS, REST conventions, status codes, headers, authentication, JSON contracts, idempotency, timeouts, retries, exponential backoff with jitter, pagination, rate limits, observability and secure API client design. Build a standard-library SRE/DBRE client that works with an in-process HTTP server, then apply production runbooks.

## 1. Network architecture
```text
SRE/DBRE Python client
  -> URL validation and HTTPS policy
  -> DNS -> TCP -> TLS -> HTTP request
  -> gateway / load balancer / auth / rate limiting
  -> PostgreSQL/Elasticsearch/Kafka telemetry API
  -> JSON schema validation and safe structured diagnostics
  -> bounded retry and alert/report
```
The diagram shows a new HTTPS connection over TCP. A pooled connection can skip setup. The loopback lab uses plain HTTP, and some responses have no body. Distinguish DNS failures, connection refusals, timeouts, HTTP errors, malformed JSON and schema violations. A `200` response does not guarantee that its payload is valid.

TLS 1.3 negotiates connection parameters during the handshake. ([3][doc-3]) HTTP/1.1 defines rules for determining message body length. ([4][doc-4])

## 2. HTTP fundamentals
- Methods: GET reads, HEAD inspects metadata, POST submits, PUT replaces, PATCH modifies, DELETE removes. A safe method requests a read-only action. An idempotent method has the same intended effect after one or more identical requests. PUT and DELETE are idempotent even when a repeat returns a different status. POST and PATCH have no general idempotency guarantee.
- Status families: 1xx informational, 2xx success, 3xx redirection (including 304 cache validation); 4xx client/auth/rate-limit; 5xx server failures. `429` commonly means throttling; `503` may indicate temporary unavailability.
- Headers: `Accept`, `Content-Type`, `Authorization`, `Retry-After`, `ETag`, `If-None-Match`, `X-Request-ID`. Avoid logging sensitive header values.
- REST resources should use consistent URIs and documented contracts. Never rely on arbitrary JSON keys without validation.

Idempotence concerns the intended server effect of repeated requests. ([5][doc-5]) A 429 response can include Retry-After. ([6][doc-6])

PATCH applies changes described by a patch document. ([7][doc-7]) HTTP caching rules govern when a stored response can be reused. ([8][doc-8])

## 3. urllib.request and urllib.error
Python's standard library provides `urllib.request.Request`, `urlopen`, `HTTPError`, `URLError` and `urllib.parse`. Always set a finite timeout, enforce maximum response size and validate JSON types. `HTTPError` is an exception that also exposes the HTTP response status. Avoid disabling TLS verification. The lab accepts uncompressed UTF-8 JSON. It rejects an incomplete response when the declared length exceeds the bytes received, even if those bytes form valid JSON. It uses a local `ThreadingHTTPServer` on loopback; it does not make external network calls.

urlopen accepts a timeout for blocking operations. ([9][doc-9]) HTTPError is a subclass of URLError. ([10][doc-10])

## 4. Timeouts and retries
A timeout limits a blocking operation, but `urllib`'s timeout is not a guaranteed total end-to-end deadline across all phases. Enforce an application-level budget where appropriate. Retry only **safe/idempotent** operations or requests with a server-supported idempotency key. Use bounded attempts, exponential backoff, optional jitter and a maximum delay. Handle `429`, `502`, `503`, `504` and transient transport failures according to a documented policy. Avoid retrying malformed payloads, `401`, `403`, or `404` without a specific contract.

## 5. TLS, credentials and SSRF
Use HTTPS with default certificate validation for remote APIs. Keep tokens in approved secret stores and avoid printing them. Construct URLs from a trusted fixed base and allowlisted relative paths. Do not follow arbitrary user-provided URLs, redirects or hosts. The lab intentionally restricts requests to `http://127.0.0.1` for a disposable local server; production clients must enforce HTTPS and trusted hosts.

URL parsing alone does not validate a URL. ([1][doc-1])

## 6. Pagination and rate limits
Prefer bounded pagination with explicit page size and total page caps. Validate continuation tokens and avoid infinite loops. Treat `Retry-After` as a server hint, bound its value and keep within a global retry budget. Use client-side concurrency limits and respect API quotas.

For example, a server may ask you to wait 30 seconds when only five seconds remain. Stop or defer the operation. Retrying after five seconds would ignore the requested delay. The local labs use synthetic backoff and do not parse `Retry-After`.

Retry-After can specify a date or a delay in seconds. ([5][doc-5])

## 7. Observability and reliability
Record method, trusted endpoint template, response status class, retry count, elapsed duration and sanitized correlation ID. Do not label metrics by raw URL/query/token or log raw response bodies. Track request success rate, latency percentiles, timeouts, retry amplification, 429s, schema errors and upstream saturation. Use SLO-based alerts rather than alerting on every transient retry.

## 8. SRE/DBRE scenarios
1. PostgreSQL replica lag endpoint returns `503` once then succeeds: bounded GET retry recovers.
2. Elasticsearch latency endpoint returns invalid JSON: reject without retry.
3. Kafka lag endpoint returns `429`: honor bounded backoff and avoid retry storm.
4. API token expires: `401` is terminal; rotate credential through approved workflow.
5. Upstream responds slowly: finite timeout and incident evidence prevent indefinite hang.
6. Gateway returns `302` to an untrusted host: reject redirect and prevent credential leakage.
7. A payload exceeds configured size: stop reading and fail safely.
8. DNS resolution fails: classify as transport error; do not report a healthy metric.
9. API returns `200` with negative lag: reject at the contract boundary.
10. Repeated `503` errors exhaust retries: return sanitized failure and escalate.

Kafka exposes consumer lag metrics for monitoring. ([11][doc-11]) PostgreSQL reports backend state and waits through pg_stat_activity. ([12][doc-12])

Invalid JSON can raise JSONDecodeError. ([2][doc-2]) Additional replicas may increase search throughput depending on available resources. ([13][doc-13])

## 9. Troubleshooting
| Symptom | Likely cause | Action |
|---|---|---|
| `URLError` | DNS/TCP/TLS/transport failure | Check resolver, route, certificates and timeout |
| `HTTPError 401/403` | Auth/authorization | Validate identity and permissions; do not blind retry |
| `429` | Rate limiting | Honor bounded backoff and reduce concurrency |
| `502/503/504` | Gateway/upstream unavailable | Check upstream SLO, retry budget and circuit policy |
| Invalid JSON | Contract or proxy error | Capture sanitized status/content type, fail closed |
| Schema mismatch | Version/metric drift | Verify API version and update contract/tests |
| Payload too large | Unexpected response or abuse | Enforce cap and investigate |
| Redirect rejected | Unexpected target | Review trusted host and redirect policy |
| Certificate error | TLS trust/hostname mismatch | Repair CA/hostname; never disable verification |

## 10. Production runbooks
**API degradation:** identify impacted endpoint and error classes, compare SLO and retry amplification, reduce concurrency and apply safe failover if approved.

**Credential incident:** rotate/revoke through secret management, avoid logging token, verify scopes and audit access.

**Schema drift:** pin API version, compare sanitized response schema, patch validation and deploy through tests.

**Rate-limit incident:** stop aggressive polling, apply jittered backoff, adjust workload scheduling and coordinate with API owner.

**Rollback:** restore approved client version/configuration, rerun integration tests, validate SLO and document change approval.

## 11. Lab
[Chapter 071 — Reliable HTTP API Client SRE/DBRE Lab](labs/071-reliable-http-api-client-sre-dbre-lab.md) includes an executable loopback HTTP fixture server, a retrying API client, strict JSON validation, 20+ automated tests, fault injection, production runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [urllib.parse — Parse URLs into components][doc-1]
2. Python 3.12 — [json — JSON encoder and decoder][doc-2]
3. RFC Editor — [RFC 8446 · TLS 1.3][doc-3]
4. RFC Editor — [RFC 9112: HTTP/1.1][doc-4]
5. RFC Editor — [RFC 9110: HTTP Semantics][doc-5]
6. RFC Editor — [RFC 6585 · Additional HTTP status codes][doc-6]
7. RFC Editor — [RFC 5789 · PATCH method][doc-7]
8. RFC Editor — [RFC 9111: HTTP Caching][doc-8]
9. Python 3.12 — [urllib.request — Extensible library for opening URLs][doc-9]
10. Python 3.12 — [urllib.error — Exception classes raised by urllib.request][doc-10]
11. Apache Kafka 4.1 — [Monitoring][doc-11]
12. PostgreSQL current — [The Cumulative Statistics System][doc-12]
13. Elastic — [Tune Elasticsearch for search speed][doc-13]

### Additional reading for the chapter and lab

14. Python 3.12 — [http.client — HTTP protocol client][doc-14]
15. Python 3.12 — [ssl — TLS/SSL wrapper for socket objects][doc-15]
16. RFC Editor — [RFC 6750 · Bearer token usage][doc-16]
17. Python 3.12 — [http.server — HTTP servers][doc-17]
18. RFC Editor — [RFC 8259 · JSON data interchange][doc-18]
19. Python 3.12 — [threading — Thread-based parallelism][doc-19]
20. Python 3.12 — [unittest — Unit testing framework][doc-20]
21. Python 3.12 — [venv — Creation of virtual environments][doc-21]
22. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-22]
23. GitHub — [Secure use reference - GitHub Docs][doc-23]
24. Astral — [The Ruff Formatter][doc-24]
25. Astral — [The Ruff Linter][doc-25]
26. pytest — [How to use unittest-based tests with pytest][doc-26]

[doc-1]: https://docs.python.org/3.12/library/urllib.parse.html
[doc-2]: https://docs.python.org/3.12/library/json.html
[doc-3]: https://www.rfc-editor.org/rfc/rfc8446.html
[doc-4]: https://www.rfc-editor.org/rfc/rfc9112.html
[doc-5]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-6]: https://www.rfc-editor.org/rfc/rfc6585.html
[doc-7]: https://www.rfc-editor.org/rfc/rfc5789.html
[doc-8]: https://www.rfc-editor.org/rfc/rfc9111.html
[doc-9]: https://docs.python.org/3.12/library/urllib.request.html
[doc-10]: https://docs.python.org/3.12/library/urllib.error.html
[doc-11]: https://kafka.apache.org/41/operations/monitoring/
[doc-12]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-13]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-14]: https://docs.python.org/3.12/library/http.client.html
[doc-15]: https://docs.python.org/3.12/library/ssl.html
[doc-16]: https://www.rfc-editor.org/rfc/rfc6750.html
[doc-17]: https://docs.python.org/3.12/library/http.server.html
[doc-18]: https://www.rfc-editor.org/rfc/rfc8259.html
[doc-19]: https://docs.python.org/3.12/library/threading.html
[doc-20]: https://docs.python.org/3.12/library/unittest.html
[doc-21]: https://docs.python.org/3.12/library/venv.html
[doc-22]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-23]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-24]: https://docs.astral.sh/ruff/formatter/
[doc-25]: https://docs.astral.sh/ruff/linter/
[doc-26]: https://docs.pytest.org/en/stable/how-to/unittest.html

---

[Previous · 070](../07-testing-debugging-code-quality/070-testing-debugging-code-quality-capstone.md) · [Part 8 directory](../README.md#part-8) · [Next · 072](072-python-http-authentication-api-security-production-client-patterns.md)
