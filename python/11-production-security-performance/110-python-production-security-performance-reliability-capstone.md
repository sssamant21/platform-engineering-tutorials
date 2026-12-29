# Chapter 110 — Python Production Security, Performance and Reliability Capstone

## Local exercise

Build an offline text importer. Reject oversized input, omit private text from logs and measure processing time on two input sizes.

## Count without printing content

```python
from time import perf_counter_ns

def measure(data):
    if not isinstance(data, bytes):
        raise TypeError("Expected bytes")
    if len(data) > 4096:
        raise ValueError("Too large")
    start = perf_counter_ns()
    words = len(data.decode("utf-8").split())
    elapsed = perf_counter_ns() - start
    return words, elapsed

for size in (1, 100):
    words, elapsed = measure(b"one two " * size)
    print(words, elapsed >= 0)
```

Expected output

```text
2 True
200 True
```

The clock measures decoding and splitting. The printed flag checks that elapsed time is nonnegative. [Run the text importer](text-import/README.md) to test malformed data, the exact size limit and output that excludes the original text.

Two perf_counter_ns readings give an elapsed interval in nanoseconds by subtraction. ([1][doc-1]) ValueError represents an inappropriate value of an otherwise acceptable type. ([2][doc-2])

[Python reference · time](https://docs.python.org/3.12/library/time.html)

[Course directory](../README.md) · [Extended lab](labs/110-production-security-performance-reliability-capstone-sre-dbre-lab.md) · [Next example](../12-enterprise-capstones/111-enterprise-python-sre-dbre-capstone-architecture-project-foundations.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 110/120 | Python 3.11+**

[Complete SRE/DBRE capstone lab](labs/110-production-security-performance-reliability-capstone-sre-dbre-lab.md) · [Executable project](labs/110/README.md)

## Capstone mission

Integrate the controls and operational methods of Chapters 101–109 into a coherent Python production-readiness workflow for SRE, DevOps, DBRE and platform engineers. Evaluate a fictional Python API and worker stack backed by PostgreSQL, Elasticsearch/OpenSearch, MongoDB, Redis, Kafka and Kubernetes. The offline project produces evidence and a **non-executing** release decision; it does not deploy or change resources.

## Reference architecture

```text
Git commit -> dependency manifest / SBOM / provenance / security checks
                |
       identity + least privilege + secret lifecycle
                |
       compliance evidence + policy-as-code gates
                |
   profiling + latency budgets + bounded concurrency
                |
     OTel traces + structured logs + Prometheus RED/USE
                |
       SLI/SLO + error budget + resilience controls
                |
       advisory release gate + independent approval
                |
   staging canary -> progressive production release
                |
      monitoring, rollback, incident runbooks
```

A canary exposes a change to a limited population for evaluation. ([3][doc-3]) An SLO leaves an error budget for events that miss the target. ([4][doc-4])

## Integration map: Chapters 101–109

| Chapter | Capability | Capstone acceptance |
|---|---|---|
| 101 | Secure coding and threat modeling | Input validation, data classification and risk register |
| 102 | Identity, authentication and authorization | Least-privilege workload roles, denied unauthorized action |
| 103 | Secrets, encryption and key lifecycle | Metadata-only rotation check; no secrets exported |
| 104 | Security auditing, compliance and policy-as-code | Evidence completeness, fail/unknown control handling |
| 105 | Secure software supply chain | Dependency metadata, hashes, SBOM/provenance review |
| 106 | Performance profiling and optimization | p50/p95/p99, representative benchmark and regression budget |
| 107 | Async, threading and parallel processing | Bounded workers/queues and overload rejection |
| 108 | Observability, tracing and reliability | Structured logs, RED/USE, SLI/SLO and burn-rate alert design |
| 109 | Resilience and fault injection | Bounded retries, circuit breakers, bulkheads and safe chaos gates |

Secret management includes rotation and access control. ([5][doc-5]) Executor.map can overlap calls while yielding results in input order. ([6][doc-6])

## 1. Threat model and security boundaries

Document trust boundaries: user -> API -> service identity -> data stores; developer -> source repository -> CI runner -> artifact registry -> Kubernetes admission. Assess injection, privilege escalation, secrets exposure, dependency compromise, lateral movement, unsafe deserialization and audit-log tampering. Apply least privilege, authentication, authorization, network policy, TLS, encryption and immutable release artifacts. No single check proves security.

## 2. Identity, secrets and key management

Use workload identities and short-lived tokens instead of static shared credentials. Validate role assignment and separation of duties; never treat possession of a service token as permission to perform arbitrary database administration. Store secrets in approved vaults, audit access, rotate based on risk and test rollback across versions. The executable simulator inspects metadata only; it never reads or rotates real secrets.

Key management includes storage and recovery planning. ([7][doc-7]) Limit access to secrets to the identities that need them. ([5][doc-5])

## 3. Compliance and evidence governance

Map illustrative CIS, NIST SP 800-53 and SOC 2 controls to evidence owners, systems, collection timestamps, provenance and retention. Missing evidence is **unknown**, not pass. Track approved exceptions with scope, reason, expiry and compensating controls. A technical evidence report is not an audit certification; confirm mapping with compliance owners.

SOC 2 concerns controls at service organizations. ([8][doc-8]) NIST SP 800-53 catalogs security and privacy controls. ([9][doc-9])

## 4. Software supply chain

Use pinned dependency versions and hashes, reviewed indexes, SBOMs (CycloneDX/SPDX), vulnerability scanning and SLSA-style provenance. Validate publisher identity, build provenance, signatures and release digest through approved tooling. A SHA-256 digest detects changes; it **does not authenticate the publisher**. The offline simulator validates hash syntax and trust flags only, not actual artifact bytes or cryptographic signatures.

Build provenance describes how an artifact was produced. ([10][doc-10]) Hash-checking mode requires hashes for all requirements. ([11][doc-11])

Cosign verifies signatures against a key or identity. ([12][doc-12])

## 5. Performance and concurrency

Baseline request classes, load, throughput, p95/p99 and errors. Use `cProfile`, `tracemalloc` and approved sampling profilers to isolate CPU/memory bottlenecks; do not mistake a microbenchmark for production proof. Size `asyncio` semaphores, thread/process pools and database connections within Kubernetes quotas and backend limits. Reject overload rather than creating unbounded queues.

cProfile reports call counts and execution times. ([13][doc-13])

## 6. Observability and SLOs

Instrument OpenTelemetry spans with safe context propagation; structured logs with redaction; Prometheus counters/histograms/gauges; RED/USE dashboards; and actionable SLO burn-rate alerts. Compare trace and resource evidence across PostgreSQL locks/pool waits, Elasticsearch search rejections/IOPS, MongoDB pool waits, Kafka consumer lag and Kubernetes CPU throttling. Never average per-pod p99 into fleet p99.

Burn rate describes how quickly a service consumes its error budget. ([14][doc-14])

## 7. Resilience and change management

Apply deadlines, idempotent retries, bounded exponential backoff with jitter, circuit breakers, bulkheads, queue admission and graceful degradation. Define canary thresholds, rollback conditions, owner approval and data consistency checks. Fault injection belongs in approved isolated environments with explicit stop conditions. The capstone has no live chaos or release operations.

Jitter spreads retries over time. ([15][doc-15])

## 8. Release-readiness decision

Treat identity, secrets, compliance, supply chain, latency and SLOs as separate gates. Unknown evidence blocks readiness. Approval is an independent requirement; no automatic deployment occurs even if the advisory gate is ready. Preserve immutable evidence, code commit, change ticket, environment, timestamps and human decision.

The simulated decision uses six local summaries plus approval. Missing sections and invalid flags cause a hold. A package marked trusted is a fixture, and no signature is verified. The concurrency and retry outputs illustrate separate scenarios and do not affect this decision. A real release needs current evidence from authenticated sources. Define whether zero remaining budget pauses changes even when the measured target is exactly met.

Google illustrates how a team can tie release decisions to its error budget. ([16][doc-16])

## 9. Production incident playbooks

**Credential compromise:** restrict access, rotate/revoke through approved workflows, preserve logs and verify workload recovery.

**Dependency compromise:** block artifact promotion, compare SBOM/provenance, rebuild from trusted sources and revoke affected credentials.

**PostgreSQL pool exhaustion:** inspect aggregate connections, locks, query latency and retry amplification; cap inflight work. ()

**Elasticsearch latency:** inspect search fanout, shard size, disk IOPS and rejections before changing concurrency. ()

**MongoDB failover:** validate retryable writes, driver behavior and data consistency. ()

**Kafka lag:** investigate CPU-bound consumers, partition ordering, rebalance and offset commits. ()

**Kubernetes regression:** inspect rollout, resource limits, OOM/throttling, readiness and revert if SLO gates fail. ()

**Telemetry outage:** classify evidence coverage as unknown; protect request path from exporter failures.

Kafka exposes consumer lag metrics for monitoring. ([17][doc-17]) An incident commander coordinates the response. ([18][doc-18])

## 10. Hands-on assessment

The [complete lab](labs/110-production-security-performance-reliability-capstone-sre-dbre-lab.md) and [executable project](labs/110/README.md) include identity, secret metadata, compliance, package metadata, latency, bounded concurrency, SLO, retry, log redaction and release gate modules, automated tests, incident simulations, troubleshooting and a 100-point final assessment.

**Limitations:** The code is an educational offline simulator, not a production-grade security scanner, identity provider, cryptographic verifier, profiler, OTel SDK, CI pipeline or deployment controller. The local simulator tests passed on Linux. See the course status for remaining integration and independent review work.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [time — Time access and conversions][doc-1]
2. Python 3.12 — [Built-in Exceptions][doc-2]
3. Google SRE — [Google SRE - Canary Release: Deployment Safety and Efficiency][doc-3]
4. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-4]
5. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-5]
6. Python 3.12 — [concurrent.futures — Launching parallel tasks][doc-6]
7. OWASP — [Key Management - OWASP Cheat Sheet Series][doc-7]
8. AICPA & CIMA — [System and Organization Controls: SOC Suite of Services][doc-8]
9. NIST — [SP 800-53 Rev. 5, Security and Privacy Controls for Information Systems and Organizations][doc-9]
10. SLSA — [SLSA • Provenance][doc-10]
11. pip — [Secure installs - pip documentation v26.3.1][doc-11]
12. Sigstore — [Verifying Signatures - Sigstore][doc-12]
13. Python 3.12 — [The Python Profilers][doc-13]
14. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-14]
15. AWS Builders’ Library — [Timeouts, retries, and backoff with jitter][doc-15]
16. Google SRE — [Google SRE - Error Budget Policy for Service Reliability][doc-16]
17. Apache Kafka 4.1 — [Monitoring][doc-17]
18. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-18]

### Additional reading for the chapter and lab

19. Python 3.12 — [Built-in Types][doc-19]
20. NIST — [SP 800-218, Secure Software Development Framework (SSDF) Version 1.1: Recommendations for Mitigating the Risk of Software Vulnerabilities][doc-20]
21. OWASP — [Threat Modeling - OWASP Cheat Sheet Series][doc-21]
22. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-22]
23. OpenTelemetry — [Instrumentation][doc-23]
24. OWASP — [Input Validation - OWASP Cheat Sheet Series][doc-24]
25. Center for Internet Security — [CIS Benchmarks®][doc-25]
26. Python Packaging Authority — [Names and normalization - Python Packaging User Guide][doc-26]
27. Python 3.12 — [tracemalloc — Trace memory allocations][doc-27]
28. Prometheus — [Histograms and summaries][doc-28]
29. Microsoft Learn — [Circuit Breaker Pattern - Azure Architecture Center][doc-29]
30. Microsoft Learn — [Bulkhead Pattern - Azure Architecture Center][doc-30]
31. Google SRE — [Google SRE - Google Automation For Reliability][doc-31]
32. Google SRE — [Google SRE - Cascading Failures: Reducing System Outage][doc-32]
33. Elastic — [Size your Elasticsearch shards][doc-33]
34. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-34]
35. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-35]
36. Kubernetes — [Deployments][doc-36]
37. Python 3.12 — [unittest — Unit testing framework][doc-37]
38. OWASP — [Logging - OWASP Cheat Sheet Series][doc-38]
39. Python 3.12 — [venv — Creation of virtual environments][doc-39]
40. Python 3.12 — [Queues][doc-40]
41. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-41]
42. GitHub — [Secure use reference - GitHub Docs][doc-42]

[doc-1]: https://docs.python.org/3.12/library/time.html
[doc-2]: https://docs.python.org/3.12/library/exceptions.html
[doc-3]: https://sre.google/workbook/canarying-releases/
[doc-4]: https://sre.google/workbook/implementing-slos/
[doc-5]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-6]: https://docs.python.org/3.12/library/concurrent.futures.html
[doc-7]: https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html
[doc-8]: https://www.aicpa-cima.com/topic/audit-assurance/audit-and-assurance-greater-than-soc-2
[doc-9]: https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final
[doc-10]: https://slsa.dev/spec/v1.2/provenance
[doc-11]: https://pip.pypa.io/en/stable/topics/secure-installs/
[doc-12]: https://docs.sigstore.dev/cosign/verifying/verify/
[doc-13]: https://docs.python.org/3.12/library/profile.html
[doc-14]: https://sre.google/workbook/alerting-on-slos/
[doc-15]: https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
[doc-16]: https://sre.google/workbook/error-budget-policy/
[doc-17]: https://kafka.apache.org/41/operations/monitoring/
[doc-18]: https://sre.google/sre-book/managing-incidents/
[doc-19]: https://docs.python.org/3.12/library/stdtypes.html
[doc-20]: https://csrc.nist.gov/pubs/sp/800/218/final
[doc-21]: https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html
[doc-22]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-23]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-24]: https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html
[doc-25]: https://www.cisecurity.org/cis-benchmarks
[doc-26]: https://packaging.python.org/en/latest/specifications/name-normalization/
[doc-27]: https://docs.python.org/3.12/library/tracemalloc.html
[doc-28]: https://prometheus.io/docs/practices/histograms/
[doc-29]: https://learn.microsoft.com/en-gb/azure/architecture/patterns/circuit-breaker
[doc-30]: https://learn.microsoft.com/en-us/azure/architecture/patterns/bulkhead
[doc-31]: https://sre.google/sre-book/automation-at-google/
[doc-32]: https://sre.google/sre-book/addressing-cascading-failures/
[doc-33]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-34]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-35]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-36]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-37]: https://docs.python.org/3.12/library/unittest.html
[doc-38]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-39]: https://docs.python.org/3.12/library/venv.html
[doc-40]: https://docs.python.org/3.12/library/asyncio-queue.html
[doc-41]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-42]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 109](109-python-resilience-engineering-fault-injection-chaos-testing.md) · [Part 11 directory](../README.md#part-11) · [Next · 111](../12-enterprise-capstones/111-enterprise-python-sre-dbre-capstone-architecture-project-foundations.md)
