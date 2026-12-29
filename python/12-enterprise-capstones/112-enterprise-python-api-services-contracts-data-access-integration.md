# Chapter 112 — Enterprise Python API Services, Contracts and Data Access Integration

## Local exercise

Define a reservation request using title and member ID. Reject a missing field and verify a valid request returns one reservation ID.

## Validate a reservation

```python
from uuid import uuid4

def reserve(request):
    for field in ("title", "member"):
        value = request.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Missing {field}")
    return {"reservation_id": uuid4().hex}

try:
    reserve({"title": "Atlas"})
except ValueError as error:
    print(error)
result = reserve({"title": "Atlas", "member": "M1"})
print(list(result), len(result["reservation_id"]))
```

Expected output

```text
Missing member
['reservation_id'] 32
```

The ID changes each time. Check its presence and length instead of predicting the value. This function assumes a dictionary. A retry would create another ID, so a real reservation service needs a way to recognize the same request.

uuid4 generates a random UUID. ([1][doc-1]) A dictionary’s get method supplies a default for a missing key without inserting it. ([2][doc-2])

[Python reference · uuid](https://docs.python.org/3.12/library/uuid.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/112-enterprise-python-api-contracts-data-access-sre-dbre-lab.md) · [Next example](113-enterprise-python-event-driven-workers-kafka-reliable-data-pipelines.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 112/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/112-enterprise-python-api-contracts-data-access-sre-dbre-lab.md) · [Offline executable project](labs/112/README.md)

## Learning objectives

Design reliable Python REST APIs with explicit request/response contracts, validation, authentication/authorization, idempotency, transactions, connection pooling, timeout budgets, caching, search projections and observability. Compare PostgreSQL, Elasticsearch/OpenSearch, MongoDB and Redis adapters and failure semantics. Implement and test a standard-library **offline API simulator** while designing separately approved live integration paths.

## Architecture

```text
Clients -> Ingress/WAF/TLS -> Python API replicas
                   |       AuthN / AuthZ / rate limit / request IDs
                   |       schema validation / versioned REST contract
                   v
             domain service + deadline + idempotency
                |          |           |         |
        PostgreSQL     Search       MongoDB     Redis
        authoritative  projection   documents   TTL cache
                |
       transactional outbox / CDC -> index projection and cache invalidation
                |
     OTel spans + JSON logs + Prometheus RED/USE -> SLO alerting
```

**Ownership:** A transactional write to PostgreSQL is not automatically atomic with Elasticsearch indexing or Redis cache updates. Production integrations should use an outbox, CDC, replay/reconciliation and idempotent consumers where required. The offline simulator performs an in-memory sequential projection to illustrate behavior, **not distributed transaction guarantees**.

The outbox pattern stores the event and business update in one transaction. ([3][doc-3])

## 1. REST contracts and API versioning

Define resource-oriented routes such as `POST /v1/records`, `GET /v1/records/{id}` and `GET /v1/search?q=...`. Use consistent JSON schema, status codes, error envelopes, pagination, ETags or revision preconditions, deprecation policy and backward-compatible changes. OpenAPI 3.1 with reviewed request/response schemas and generated contract tests is recommended for production; the lab validates a limited handcrafted schema.

| Case | Typical status | Client behavior |
|---|---:|---|
| Create | 201 | Record canonical response |
| Successful read | 200 | Honor cache policy |
| Malformed request | 400 | Check syntax and framing |
| Valid syntax but invalid fields | 422 | Correct the data before retrying |
| Unauthorized/forbidden | 401/403 | Reauthenticate/request access |
| Missing resource | 404 | Resolve ID or lifecycle |
| Revision/idempotency conflict | 409 | Reconcile current state |
| Dependency unavailable/pool exhausted | 503 | Bounded retry if safe |
| Rate limited | 429 | Honor `Retry-After` when supplied and apply bounded backoff |

A 429 response can include Retry-After. ([4][doc-4]) Retry-After can specify a date or a delay in seconds. ([5][doc-5])

## 2. Validation and error handling

Validate path IDs, field types, length limits, numeric bounds, Unicode/control characters, query parameters and body size **before** calling adapters. Treat `bool` separately from `int` in Python. Never concatenate untrusted SQL; use parameterized queries. Limit search query complexity, pagination depth and output size. Return stable machine-readable errors without leaking credentials, SQL statements or stack traces.

Empty containers and numeric zero are false in a Boolean context. ([2][doc-2])

## 3. Authentication, authorization and tenancy

For JWT access tokens, validate issuer, audience, signature, expiration, scopes and tenant context using reviewed OIDC/OAuth2 libraries and trusted JWKS; rotate signing keys. Apply authorization at the service/domain boundary, not only in a gateway. Enforce row-level or tenant filters consistently across PostgreSQL, Elasticsearch, MongoDB and Redis. Audit privileged writes with trace/request IDs and privacy-safe fields.

**Lab limitation:** `role="reader"/"writer"` is a teaching-only authorization switch; it is not authentication, token verification, tenancy isolation or a secure identity implementation.

## 4. PostgreSQL adapter and transactions

Use a reviewed driver (`psycopg` or `asyncpg` as appropriate), prepared/parameterized statements, schema migrations, transactions, isolation levels, optimistic concurrency and a connection pool. Budget total connections as `replicas × max_pool_size + workers + admin reserve`; configure pool acquisition, statement and transaction timeouts. Avoid holding transactions open across remote calls. Use a transactional outbox for durable cross-system event propagation.

The offline `MemoryPostgres` adapter models a bounded pool and revision-based optimistic updates; it does not provide ACID guarantees, SQL execution, crash recovery or concurrency safety.

The max_connections setting limits concurrent database connections. ([6][doc-6])

## 5. Elasticsearch/OpenSearch adapter

Index denormalized search projections with versioned mappings and aliases. Query with explicit filters, bounded `size`, source filtering, request timeout and `search_after` for deep pagination. Handle partial results and retryable rejections with capped backoff/jitter; monitor shard fanout, query/fetch latency, disk IOPS and threadpool rejections. Do not use search results as proof of transactional consistency. The offline `MemorySearch` adapter supports bounded substring search only.

The search_after parameter uses sort values from the previous page. ([7][doc-7])

## 6. MongoDB adapter

Define collection schemas, indexes, tenant boundaries, retryable write semantics, read/write concerns, pool limits and driver timeouts. Understand replica elections, oplog and consistency. Use document validation and reject unexpected fields. The offline `MemoryMongo` adapter stores bounded JSON-like documents only; it does not simulate real MongoDB query semantics, transactions or replication.

A MongoDB write is atomic at the single-document level. ([8][doc-8])

## 7. Redis adapter

Use cache-aside with bounded TTL, namespaced keys, invalidation on updates, stampede prevention and clear failure policies. Monitor cache hit ratio, memory/evictions, hot keys and origin database pressure. Never assume cache persistence or atomicity matches PostgreSQL. The offline `MemoryRedis` adapter implements deterministic TTL and defensive copies but no real Redis server.

Redis provides a Python client for running Redis commands. ([9][doc-9]) The eviction policy controls how Redis handles its memory limit. ([10][doc-10])

## 8. Timeouts, retries and idempotency

Use an end-to-end deadline encompassing pool acquisition, connect, query, serialization and any retries. Propagate cancellation and cap retry amplification. Retry only operations known to be safe or protected by server-side idempotency keys and durable deduplication. For uncertain writes, verify the commit outcome; do not blindly replay. The offline API requires an idempotency key on POST and prevents reuse with a different request fingerprint. Production deduplication must be durable and atomic across replicas.

## 9. Observability and reliability

Instrument HTTP request count, error rate, duration histograms, inflight requests, pool wait, backend timeout/error classification, cache hit ratio, search rejections and transaction conflicts. Use OTel spans across API/adapters, W3C context propagation and redacted structured logs. Apply RED for requests and USE for resources; define SLO eligible events and burn-rate alerts. Avoid per-user or per-request Prometheus labels. The offline `Telemetry` class counts requests and 5xx and reports a simple sample percentile; it does not export Prometheus/OTLP.

A trace consists of spans describing related operations. ([11][doc-11]) An SLO leaves an error budget for events that miss the target. ([12][doc-12])

## 10. Production incident troubleshooting

**PostgreSQL pool exhaustion:** inspect pool wait, active sessions, locks, slow SQL and aggregate replica pools; shed load before scaling replicas.

**Elasticsearch 429/search slowness:** inspect threadpool rejections, shard fanout, page size, disk latency and fetch phase; narrow queries and apply bounded backoff. ()

**MongoDB primary election:** inspect driver retry semantics, write concern and uncertain commits; reconcile before replay. ()

**Redis stampede:** cap cache-miss concurrency, use TTL jitter/singleflight and protect PostgreSQL.

**API p99 regression:** correlate traces, pool wait, event-loop blocking, CPU throttling, search fetch latency and deployments.

**401/403 spike:** inspect token issuer/audience/key rotation, policy and tenant context without logging tokens.

**Inconsistent search projection:** replay outbox/CDC, compare source revision and repair index alias safely.

A replica set elects a new primary when an election succeeds. ([13][doc-13]) Elasticsearch thread pools can queue work before execution. ([14][doc-14])

## 11. Lab and validation

The [full lab](labs/112-enterprise-python-api-contracts-data-access-sre-dbre-lab.md) and [offline project](labs/112/README.md) provide typed request validation, stable error envelopes, role gates, optimistic revisions, idempotency, bounded pools, search, MongoDB documents, Redis TTL, timeouts, request telemetry, automated tests and guided incidents.

**Security/validation boundary:** No HTTP server, real credentials, JWT verification, actual DB drivers, TLS, production network, durable transaction, real exporter or live writes are included. CI, security review and staging integrations remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [uuid — UUID objects according to RFC 4122][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. AWS — [Transactional outbox pattern - AWS Prescriptive Guidance][doc-3]
4. RFC Editor — [RFC 6585 · Additional HTTP status codes][doc-4]
5. RFC Editor — [RFC 9110: HTTP Semantics][doc-5]
6. PostgreSQL current — [Connections and Authentication][doc-6]
7. Elastic — [Paginate search results][doc-7]
8. MongoDB — [Atomicity and Transactions - Database Manual - MongoDB Docs][doc-8]
9. Redis — [redis-py guide (Python)][doc-9]
10. Redis — [Key eviction][doc-10]
11. OpenTelemetry — [Traces][doc-11]
12. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-12]
13. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-13]
14. Elastic — [Thread pool settings][doc-14]

### Additional reading for the chapter and lab

15. PostgreSQL current — [Transaction Isolation][doc-15]
16. Redis — [EXPIRE][doc-16]
17. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-17]
18. IETF — [RFC 8725 · JSON Web Token Best Current Practices][doc-18]
19. PostgreSQL current — [PostgreSQL: Documentation: 19: INSERT][doc-19]
20. Elastic — [Bulk index or delete documents][doc-20]
21. OpenSearch — [Bulk API][doc-21]
22. Elastic — [Run a search][doc-22]
23. Elastic — [Elasticsearch Python client][doc-23]
24. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-24]
25. AWS Builders’ Library — [Timeouts, retries, and backoff with jitter][doc-25]
26. OpenTelemetry — [Instrumentation][doc-26]
27. Prometheus — [Histograms and summaries][doc-27]
28. Prometheus — [Metric and label naming][doc-28]
29. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-29]
30. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-30]
31. Python 3.12 — [unittest — Unit testing framework][doc-31]
32. OWASP — [Input Validation - OWASP Cheat Sheet Series][doc-32]
33. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-33]
34. GitHub — [Building and testing Python - GitHub Docs][doc-34]
35. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-35]

[doc-1]: https://docs.python.org/3.12/library/uuid.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
[doc-4]: https://www.rfc-editor.org/rfc/rfc6585.html
[doc-5]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-6]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-7]: https://www.elastic.co/docs/reference/elasticsearch/rest-apis/paginate-search-results
[doc-8]: https://www.mongodb.com/docs/manual/core/write-operations-atomicity/
[doc-9]: https://redis.io/docs/latest/develop/clients/redis-py/
[doc-10]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-11]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-12]: https://sre.google/workbook/implementing-slos/
[doc-13]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-14]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-15]: https://www.postgresql.org/docs/current/transaction-iso.html
[doc-16]: https://redis.io/docs/latest/commands/expire/
[doc-17]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-18]: https://datatracker.ietf.org/doc/html/rfc8725
[doc-19]: https://www.postgresql.org/docs/current/sql-insert.html
[doc-20]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-21]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-22]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-search
[doc-23]: https://www.elastic.co/docs/reference/elasticsearch/clients/python
[doc-24]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-25]: https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
[doc-26]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-27]: https://prometheus.io/docs/practices/histograms/
[doc-28]: https://prometheus.io/docs/practices/naming/
[doc-29]: https://sre.google/workbook/incident-response/
[doc-30]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-31]: https://docs.python.org/3.12/library/unittest.html
[doc-32]: https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html
[doc-33]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-34]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-35]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 111](111-enterprise-python-sre-dbre-capstone-architecture-project-foundations.md) · [Part 12 directory](../README.md#part-12) · [Next · 113](113-enterprise-python-event-driven-workers-kafka-reliable-data-pipelines.md)
