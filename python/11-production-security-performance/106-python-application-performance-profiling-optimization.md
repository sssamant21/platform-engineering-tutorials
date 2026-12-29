# Chapter 106 — Python Application Performance Profiling and Optimization

## Local exercise

Time two ways of counting repeated words on the same input. Assert equal counts before comparing repeated timings.

## Measure equivalent work

```python
from collections import Counter
from timeit import repeat

words = "red blue red".split() * 100

def direct():
    return {word: words.count(word) for word in set(words)}

def counted():
    return dict(Counter(words))

assert direct() == counted()
for method in (direct, counted):
    times = repeat(method, number=100, repeat=3)
    print(method.__name__, len(times))
```

Expected output

```text
direct 3
counted 3
```

Each timing covers 100 calls. The printed number counts the trials. Print `min(times) / 100` inside the loop to inspect seconds per call. Repeat with more distinct words before drawing conclusions.

timeit can repeat a timing experiment. ([1][doc-1]) Counter stores elements as keys and their counts as values. ([2][doc-2])

[Python reference · timeit](https://docs.python.org/3.12/library/timeit.html)

[Course directory](../README.md) · [Extended lab](labs/106-application-performance-profiling-optimization-sre-dbre-lab.md) · [Next example](107-python-high-performance-concurrency-async-parallel-processing.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 106/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/106-application-performance-profiling-optimization-sre-dbre-lab.md) · [Executable Python project](labs/106/README.md)

## Objectives

Measure CPU, memory, I/O, async and concurrency bottlenecks with reproducible benchmarks. Use `cProfile`, `pstats`, `tracemalloc`, `py-spy`, latency percentiles, profiling and SLO-based change decisions. Diagnose real-world Python services that operate PostgreSQL, Elasticsearch, MongoDB and Kubernetes without unsafe production experiments.

## Architecture

```text
Client / scheduled job / Kubernetes service
                  |
     OpenTelemetry tracing + RED/USE metrics
                  |
     latency p50/p95/p99 + throughput + errors
                  |
      isolate CPU / memory / I/O / lock / network
                  |
     representative replay + profiler + benchmark
                  |
   baseline -> controlled optimization -> A/B comparison
                  |
        canary + SLO gate + rollback decision
```

A canary exposes a change to a limited population for evaluation. ([3][doc-3])

## 1. Performance engineering principles

Measure first. Define request classes, workload mix, concurrency, warmup, resource limits, dataset size, target SLO and failure budget. Distinguish latency, throughput, CPU utilization, memory residency, queue depth, error rate and tail latency. A microbenchmark win may worsen production throughput, correctness or memory.

Use a scientific cycle: baseline → hypothesis → profiler evidence → one change → repeated measurements → statistical uncertainty → canary → verify/rollback. Record Python version, OS, CPU, GIL behavior, dependencies, container limits and load-generator saturation.

## 2. CPU profiling: cProfile and pstats

`cProfile` instruments Python function calls and reports call counts, total internal time (`tottime`) and cumulative time (`cumtime`). Sort by cumulative time to find costly call chains, then inspect hot functions. Instrumentation adds overhead, so do not treat measured timings as precise production latency. Use `pstats` for call graph analysis and focused output.

```bash
# From the Part 11 directory, use a disposable copy of the text importer.
cd text-import
python -m cProfile -s cumulative importer.py
python -m cProfile -o profile.prof importer.py
python -m pstats profile.prof
```

At the `pstats` prompt, enter `sort cumulative`, `stats 10` and `quit`. This small importer demonstrates the commands. Imports can dominate its timings. The larger lab uses its own profiler. For production, prefer carefully controlled low-overhead sampling with operational approval. Sampling profiles are not equivalent to deterministic instrumentation.

cProfile reports call counts and execution times. ([4][doc-4])

## 3. py-spy and sampling profilers

`py-spy` can sample a running Python process without modifying application code. Typical commands include `py-spy top --pid PID` and `py-spy record -o profile.svg --pid PID`. Access may require OS ptrace permissions or elevated container privileges; do not loosen production security controls casually. Sampling frequency, native frame support, thread selection and profiler overhead affect interpretation. `py-spy` is **not installed or invoked by the executable lab**.

py-spy samples a running Python program. ([5][doc-5])

## 4. Memory profiling: tracemalloc and RSS

`tracemalloc` tracks Python memory allocations and can compare snapshots by traceback. It does **not** represent total process RSS, native allocator allocations, memory-mapped pages, database buffers or all C-extension allocations. Combine it with OS/container metrics such as RSS, working set, page faults, cgroup memory usage, OOM events and heap/GC observations.

```python
import tracemalloc
tracemalloc.start()
before=tracemalloc.take_snapshot()
rows = [str(i) for i in range(1000)]  # keep them alive for the comparison
after=tracemalloc.take_snapshot()
for stat in after.compare_to(before, "lineno")[:10]:
    print(stat)
tracemalloc.stop()
```

Avoid interpreting a temporary peak as a leak. Confirm retained allocations across GC cycles and representative traffic.

Run the snapshot snippet in a fresh interpreter. The lab helper reports a peak only when it starts its own tracing session. An existing peak could predate the call. Other threads can allocate during measurement too. The two lab counting functions return the total count for profiling. For real totals use `len` on a list. The introductory word example checks the entire frequency mapping.

Tracemalloc snapshots can be compared to locate changes in allocations. ([6][doc-6])

## 5. Benchmarking and statistical rigor

Use `time.perf_counter_ns()` for elapsed timing. Warm up interpreter caches and connections, run repeated trials, isolate competing workloads and capture variance. Use `pyperf` for more rigorous benchmarks when permitted. Compare medians/distributions and confidence intervals; do not rely on a single timing or tiny synthetic dataset. The executable project provides a small illustrative benchmark, **not production-calibrated results**.

Two perf_counter_ns readings give an elapsed interval in nanoseconds by subtraction. ([7][doc-7]) pyperf can run benchmarks in multiple worker processes. ([8][doc-8])

## 6. Percentiles and tail latency

For sorted samples, the lab uses **linear interpolation between adjacent order statistics** (type-7 style). p50 describes the median, p95/p99 describe high-end samples. Percentiles depend on sampling method and aggregation window. **Never average p99 values across hosts** to calculate fleet p99; merge underlying histograms or request-level samples instead.

Tail latency can be driven by queueing, GC, CPU throttling, noisy neighbors, retries, storage latency, database locks, network timeouts and fanout. Track p95/p99 alongside request rate, errors and saturation.

For sorted values 10 and 30, the lab’s linear interpolation puts p95 at 10 + 0.95 × (30 − 10) = 29. The nearest-rank convention in Chapter 093 gives 30. State the estimator before comparing reports. Two observations illustrate the calculation but cannot establish a reliable production tail.

The median is the middle value or the mean of the middle pair. ([9][doc-9])

## 7. Python concurrency and async

- **Threads:** useful for overlapping blocking I/O; CPython's traditional GIL constrains parallel execution of Python bytecode in typical builds. Native libraries and free-threaded Python builds have different behavior.
- **Processes:** enable CPU parallelism with serialization, startup, IPC and memory costs; benchmark under container quotas.
- **asyncio:** cooperative concurrency for nonblocking I/O. Blocking functions, CPU loops and synchronous database drivers inside the event loop cause latency spikes. Use bounded concurrency, timeouts, cancellation and backpressure.
- **Task queues:** separate long-running jobs from request paths and enforce idempotency/retry budgets.

Use async-aware PostgreSQL/HTTP drivers when appropriate, but check pool sizes and downstream connection limits. Increasing concurrency can overwhelm a database and reduce overall throughput. ()

Some extension modules can re-enable the GIL in a free-threaded build. ([10][doc-10])

## 8. SRE/DBRE workload bottlenecks

**PostgreSQL:** inspect query plans, locks, connection pools, network RTT and storage IOPS before tuning Python loops. Avoid unbounded connection creation and N+1 queries.

**Elasticsearch/OpenSearch:** watch deep pagination, large `size`, oversized scrolls, shard fanout, search threadpool rejections and retries. Profile application serialization and response parsing separately from cluster execution. ()

**MongoDB:** assess cursor batch sizes, index coverage, pool wait time, read preference and slow-query traces. ()

**Kubernetes:** inspect CPU throttling, memory limits, restarts, node contention, HPA decisions and application saturation. Use per-pod metrics rather than conflating node CPU with process CPU.

Elasticsearch thread pools can queue work before execution. ([11][doc-11])

## 9. SLOs, canaries and optimization guardrails

Define representative request SLOs, p95/p99 budgets, error rate, throughput and memory/cost limits. Compare baseline and candidate under equivalent load. Reject optimization if correctness fails, tail latency worsens, downstream load exceeds safe thresholds or error budget burns too quickly. Use immutable releases, gradual rollout and tested rollback. Keep incident remediation approval-gated.

Burn rate describes how quickly a service consumes its error budget. ([12][doc-12]) An SLO leaves an error budget for events that miss the target. ([13][doc-13])

## 10. Production incident response runbooks

**CPU saturation:** identify process/pod CPU, cgroup throttling, hot functions and request class; profile a safe replica before changing capacity.

**Memory leak/OOM:** compare RSS and tracemalloc snapshots, investigate native allocations, retained objects, cache growth and GC; roll back leaking releases.

**Async event-loop stall:** inspect blocking synchronous calls, task duration, pool wait and cancellation; bound concurrency and offload blocking work.

**Database latency:** correlate Python spans with query plans, locks, storage metrics and pool queue time. Do not blindly raise pool size.

**p99 regression:** compare distribution and traffic mix, trace slow requests, validate retry storms and rollback criteria.

**Profiler permissions:** use staging or approved ephemeral debugging; never weaken ptrace/container isolation without review.

Google’s four golden signals are latency, traffic, errors and saturation. ([14][doc-14]) An incident commander coordinates the response. ([15][doc-15])

## 11. Hands-on lab

The [complete lab](labs/106-application-performance-profiling-optimization-sre-dbre-lab.md) and [project](labs/106/README.md) include deterministic percentile calculations, latency SLO evaluation, CPU cProfile, Python-allocation tracemalloc, microbenchmarks, thread/async examples, synthetic incident diagnosis, automated tests, a 40-row mix of automated cases and guided drills, troubleshooting and a 100-point assessment.

**Validation boundary:** The project is an offline local teaching workload; no production profiling, real DB connections, live py-spy runs, CI or production performance acceptance are performed. The local simulator tests passed on Linux. See the course status for remaining integration and independent review work.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [timeit — Measure execution time of small code snippets][doc-1]
2. Python 3.12 — [collections — Container datatypes][doc-2]
3. Google SRE — [Google SRE - Canary Release: Deployment Safety and Efficiency][doc-3]
4. Python 3.12 — [The Python Profilers][doc-4]
5. benfred/py-spy — [Project documentation][doc-5]
6. Python 3.12 — [tracemalloc — Trace memory allocations][doc-6]
7. Python 3.12 — [time — Time access and conversions][doc-7]
8. pyperf — [Python pyperf module][doc-8]
9. Python 3.12 — [statistics — Mathematical statistics functions][doc-9]
10. Python 3 — [Python support for free threading][doc-10]
11. Elastic — [Thread pool settings][doc-11]
12. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-12]
13. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-13]
14. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-14]
15. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-15]

### Additional reading for the chapter and lab

16. OpenTelemetry — [Instrumentation][doc-16]
17. psutil — [psutil: Process and System Utilities for Python][doc-17]
18. Prometheus — [Histograms and summaries][doc-18]
19. Python 3.12 — [concurrent.futures — Launching parallel tasks][doc-19]
20. Python 3.12 — [Coroutines and Tasks][doc-20]
21. PostgreSQL current — [Connections and Authentication][doc-21]
22. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-22]
23. OpenSearch — [Cluster Health API][doc-23]
24. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-24]
25. Kubernetes — [Resource Management for Pods and Containers][doc-25]
26. Python 3.12 — [unittest — Unit testing framework][doc-26]
27. Python 3.12 — [venv — Creation of virtual environments][doc-27]
28. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-28]
29. GitHub — [Secure use reference - GitHub Docs][doc-29]

[doc-1]: https://docs.python.org/3.12/library/timeit.html
[doc-2]: https://docs.python.org/3.12/library/collections.html
[doc-3]: https://sre.google/workbook/canarying-releases/
[doc-4]: https://docs.python.org/3.12/library/profile.html
[doc-5]: https://github.com/benfred/py-spy
[doc-6]: https://docs.python.org/3.12/library/tracemalloc.html
[doc-7]: https://docs.python.org/3.12/library/time.html
[doc-8]: https://pyperf.readthedocs.io/en/latest/
[doc-9]: https://docs.python.org/3.12/library/statistics.html
[doc-10]: https://docs.python.org/3/howto/free-threading-python.html
[doc-11]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-12]: https://sre.google/workbook/alerting-on-slos/
[doc-13]: https://sre.google/workbook/implementing-slos/
[doc-14]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-15]: https://sre.google/sre-book/managing-incidents/
[doc-16]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-17]: https://psutil.readthedocs.io/en/latest/
[doc-18]: https://prometheus.io/docs/practices/histograms/
[doc-19]: https://docs.python.org/3.12/library/concurrent.futures.html
[doc-20]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-21]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-22]: https://sre.google/sre-book/handling-overload/
[doc-23]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-24]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-25]: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
[doc-26]: https://docs.python.org/3.12/library/unittest.html
[doc-27]: https://docs.python.org/3.12/library/venv.html
[doc-28]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-29]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 105](105-python-secure-software-supply-chain-dependency-risk-automation.md) · [Part 11 directory](../README.md#part-11) · [Next · 107](107-python-high-performance-concurrency-async-parallel-processing.md)
