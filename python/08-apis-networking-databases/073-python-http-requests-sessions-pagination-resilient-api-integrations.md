# Chapter 073 — Python HTTP Requests, Sessions, Pagination and Resilient API Integrations

## Combine pages

```python
pages = [["A", "B"], ["C"]]
print([item for page in pages for item in page])
```

Expected output is `['A', 'B', 'C']`.

Simulate an empty middle page. Consider how a real client signals completion.

The order of comprehension clauses corresponds to the order in equivalent nested loops. ([1][doc-1])

## Stop a repeated page

A page can tell you where to look next. The last page uses `None`. Record the pages already visited to detect a loop.

```python
pages = {1: (["Atlas", "Poems"], 2), 2: (["Birds"], None)}
page = 1
seen = set()
while page is not None:
    if page in seen:
        raise ValueError("Repeated page")
    seen.add(page)
    titles, page = pages[page]
    print(", ".join(titles))
```

Expected output

```text
Atlas, Poems
Birds
```

Change the last pointer to 1. The error stops an endless loop. For real requests, also limit the total page count, use a session and set timeouts.

A set holds distinct hashable objects and supports membership tests. ([2][doc-2])

[Reference for this lesson](https://requests.readthedocs.io/en/latest/user/advanced/) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/074-python-async-http-clients-concurrent-api-operations.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | 10–14 hours**

## Outcomes
Build reliable SRE/DBRE HTTP integrations using `requests.Session`, connection pooling, cursor pagination, explicit timeouts, bounded retries with backoff, rate-limit handling, and a circuit breaker. Test each failure mode against a real disposable loopback HTTP service without cloud credentials.

## Architecture
```text
synthetic DBRE collector
  -> trusted endpoint + scoped credential provider
  -> requests.Session + HTTPAdapter(pool_connections, pool_maxsize, pool_block)
  -> GET /v1/telemetry?cursor=...&limit=...
  -> bounded retries: 429/502/503/504 (local delay policy)
  -> cursor validation + duplicate detection + page and item limits
  -> schema validation + sanitized metrics
  -> circuit breaker: CLOSED -> OPEN -> HALF_OPEN -> CLOSED
```

## 1. requests and sessions
`requests.get` is convenient for isolated calls. `requests.Session` reuses connection pools, cookies and default headers, reducing repeated TCP/TLS handshakes. Configure `HTTPAdapter(pool_connections=..., pool_maxsize=..., pool_block=True)` to bound connections under concurrency. Close sessions with a context manager. A `Session` is not a guarantee of thread safety; prefer one session per worker or externally synchronize shared mutable state. Keep sensitive headers scoped to trusted origins.

`pool_connections` counts cached pools. With blocking enabled, `pool_maxsize` limits checked-out connections per pool. The Requests timeout tuple does not bound waiting for a free pool slot. The lab makes sequential calls. Consume the response or close it before sleeping or requesting the next page.

A read timeout limits the wait between incoming bytes. ([3][doc-3])

## 2. Timeouts and deadlines
`requests` accepts a timeout tuple `(connect_seconds, read_seconds)`. These are socket phase/inactivity timeouts, **not** a strict end-to-end deadline. Implement an application-level budget and consider streaming response limits for large bodies. Never omit timeouts in production. Distinguish `ConnectTimeout`, `ReadTimeout`, `ConnectionError`, `HTTPError` and invalid JSON.

Requests accepts separate connect and read timeout values. ([4][doc-4])

## 3. Retries, backoff and idempotency
Only retry safe/idempotent operations under an explicit policy. A `GET` may be retried for transient 429/502/503/504 and connection errors; a POST requires documented idempotency semantics or a server-supported idempotency key. Use exponential backoff, bounded delay, jitter and an overall attempt cap. `Retry-After` can be seconds or an HTTP date; defer the request if that wait exceeds the remaining budget. Avoid nested automatic retries in adapters and application code; choose one owner of retry policy. The lab disables adapter-level retries and implements observable application-level retries.

Retry-After can specify a date or a delay in seconds. ([5][doc-5]) The urllib3 Retry class can limit retries by HTTP method. ([6][doc-6])

## 4. Cursor pagination
A cursor is opaque and must not be interpreted as an offset unless documented. Validate its type and length, detect repeated cursors, cap pages and total items, and deduplicate stable resource identifiers if required. Use a snapshot/version contract where supported to avoid missing/duplicated items during concurrent changes. Treat cursor strings as potentially sensitive and avoid logging them. Do not concatenate raw user-supplied URLs.

The fixture accepts cursors of 1–128 letters, digits, underscores or hyphens. This is a local API contract. Adapt it to the provider. A service identifier uses a separate 64-character limit.

The items view exposes key and value pairs. ([2][doc-2]) URL parsing alone does not validate a URL. ([7][doc-7])

## 5. Circuit breakers
A circuit breaker protects an unhealthy upstream: CLOSED permits calls, OPEN rejects quickly, HALF_OPEN allows a limited probe after cooldown. Count defined transient failures, not every 4xx. Successful probes reset failure counts; failed probes reopen. A breaker is not a substitute for timeouts, rate limiting or retry budgets. Use a monotonic clock; in distributed systems, local breakers may not coordinate globally.

A monotonic clock cannot go backwards. ([8][doc-8])

## 6. Rate limiting
A `429` response signals the caller should slow down. Parse `Retry-After` conservatively, cap wait, use jitter, limit concurrent requests and respect provider quotas. Track `429` frequency and retry amplification. Use a token bucket or shared distributed limiter if many workers target one quota.

A 429 response can include Retry-After. ([9][doc-9])

## 7. Security and observability
Always use HTTPS and verify certificates for remote services. Allowlist scheme, host and path; disable redirects unless targets are reviewed; avoid SSRF and credentials in query strings. Redact authorization headers, cookies, cursors and raw response bodies. Emit only safe route templates, status classes, attempt counts and elapsed time. The lab allows HTTP **only on 127.0.0.1** for its disposable server.

A bearer token can be sent in the Authorization header. ([10][doc-10])

## 8. Production SRE/DBRE scenarios
1. PostgreSQL replication telemetry API returns `503` twice, then recovers.
2. Elasticsearch shard-health endpoint returns `429` under heavy polling.
3. Kafka consumer lag endpoint paginates through multiple cursors.
4. A pagination bug repeats the same cursor indefinitely.
5. Upstream fails repeatedly, opening a circuit breaker.
6. Cooldown elapses and a successful half-open probe restores traffic.
7. `401` or `403` indicates auth/scope failure; no blind retry.
8. A response body is too large; reject before JSON parsing.
9. Invalid metric value NaN/negative or malformed identifier; reject contract.
10. TLS certificate expires; fix trust rather than disable verification.
11. Shared session saturates connection pool; bound concurrency and inspect wait time.
12. Concurrent updates change page membership; use snapshot/cursor contract.
13. Retry-After is huge or invalid; cap or reject conservatively.
14. Gateway redirects to another host; prevent token leakage.

Kafka exposes consumer lag metrics for monitoring. ([11][doc-11]) PostgreSQL reports backend state and waits through pg_stat_activity. ([12][doc-12])

## 9. Troubleshooting
| Symptom | Likely cause | Safe action |
|---|---|---|
| Pool exhaustion | More workers than pool slots | Bound concurrency, size pools |
| Repeated 429 | Quota exceeded | Reduce polling, bounded Retry-After |
| Retry storm | Layered retries and no jitter | One retry owner, cap attempts |
| Cursor loop | Repeated continuation token | Detect and abort |
| Inconsistent pages | Mutable dataset | Snapshot/version contract |
| OPEN breaker | Sustained upstream failures | Inspect error budget, probe after cooldown |
| 401/403 | Credential or RBAC drift | Rotate/repair scope; no blind retry |
| Read timeout | Slow upstream or payload | Measure latency and cap response |
| SSL error | CA/hostname/cert issue | Repair trust chain, never bypass |

## 10. Production runbooks
**Retry storm:** reduce client concurrency, disable duplicate retry layers, set budgets and monitor 429/5xx and upstream saturation.

**Circuit OPEN:** confirm transient failures, check health/SLO, let cooldown pass, permit one controlled probe and escalate if repeated.

**Pagination corruption:** halt ingestion, preserve sanitized cursor sequence, verify stable ordering and snapshot semantics, reconcile duplicates before resuming.

**Pool pressure:** inspect active workers, blocked pool acquisitions and socket states; right-size per-worker pools and rate limits.

**Credential/TLS incident:** revoke or rotate compromised credentials, restore trust and verify approved host policies.

**Rollback:** restore approved client/retry policy, rerun loopback tests and production canaries, verify SLO and record change approval.

## 11. Lab
[Chapter 073 — Resilient HTTP Sessions and Pagination SRE/DBRE Lab](labs/073-resilient-http-sessions-pagination-sre-dbre-lab.md) includes complete client/server Python code, automated tests, deterministic fault injection, incident drills, a CI template and a 100-point acceptance rubric.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Data Structures][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Requests — [Advanced Usage][doc-3]
4. Requests — [Developer Interface][doc-4]
5. RFC Editor — [RFC 9110: HTTP Semantics][doc-5]
6. urllib3 — [Utilities][doc-6]
7. Python 3.12 — [urllib.parse — Parse URLs into components][doc-7]
8. Python 3.12 — [time — Time access and conversions][doc-8]
9. RFC Editor — [RFC 6585 · Additional HTTP status codes][doc-9]
10. RFC Editor — [RFC 6750 · Bearer token usage][doc-10]
11. Apache Kafka 4.1 — [Monitoring][doc-11]
12. PostgreSQL current — [The Cumulative Statistics System][doc-12]

### Additional reading for the chapter and lab

13. Requests — [Quickstart][doc-13]
14. RFC Editor — [RFC 8288 · Web linking][doc-14]
15. Elastic — [Get cluster statistics][doc-15]
16. Python 3.12 — [unittest — Unit testing framework][doc-16]
17. Python 3.12 — [json — JSON encoder and decoder][doc-17]
18. Python 3.12 — [http.server — HTTP servers][doc-18]
19. Python 3.12 — [venv — Creation of virtual environments][doc-19]
20. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-20]
21. GitHub — [Secure use reference - GitHub Docs][doc-21]

[doc-1]: https://docs.python.org/3.12/tutorial/datastructures.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://requests.readthedocs.io/en/latest/user/advanced/
[doc-4]: https://requests.readthedocs.io/en/latest/api/
[doc-5]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-6]: https://urllib3.readthedocs.io/en/stable/reference/urllib3.util.html
[doc-7]: https://docs.python.org/3.12/library/urllib.parse.html
[doc-8]: https://docs.python.org/3.12/library/time.html
[doc-9]: https://www.rfc-editor.org/rfc/rfc6585.html
[doc-10]: https://www.rfc-editor.org/rfc/rfc6750.html
[doc-11]: https://kafka.apache.org/41/operations/monitoring/
[doc-12]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-13]: https://requests.readthedocs.io/en/latest/user/quickstart/
[doc-14]: https://www.rfc-editor.org/rfc/rfc8288.html
[doc-15]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cluster-stats
[doc-16]: https://docs.python.org/3.12/library/unittest.html
[doc-17]: https://docs.python.org/3.12/library/json.html
[doc-18]: https://docs.python.org/3.12/library/http.server.html
[doc-19]: https://docs.python.org/3.12/library/venv.html
[doc-20]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-21]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 072](072-python-http-authentication-api-security-production-client-patterns.md) · [Part 8 directory](../README.md#part-8) · [Next · 074](074-python-async-http-clients-concurrent-api-operations.md)
