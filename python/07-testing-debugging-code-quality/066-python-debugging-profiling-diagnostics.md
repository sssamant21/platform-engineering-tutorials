# Chapter 066 — Python Debugging, Profiling and Diagnostics

## Measure a function

```python
from timeit import timeit
elapsed = timeit(lambda: sum(range(100)), number=100)
print(elapsed >= 0)
```

Expected output is `True`.

Print the measured duration and repeat. Compare equal workloads across runs.

The timeit method measures elapsed time for the requested number of executions. ([1][doc-1])

## Count calls before comparing speed

Suppose the count is too high. Inspect the blank line first. After the result is correct, use a profiler to see how often the helper runs.

Save this block as `test_example.py`.

```python
import cProfile
import pstats

def has_title(line):
    return bool(line.strip())

lines = ["Atlas", "  ", "Poems"]
profile = cProfile.Profile()
count = profile.runcall(lambda: sum(has_title(line) for line in lines))
assert count == 2
pstats.Stats(profile).sort_stats("cumulative").print_stats("has_title")
```

Run `python test_example.py`. Look for three calls to `has_title` even though only two titles count. Timings vary. Use `python -m pdb test_example.py`, enter `b 5` (the return line in this script), then `c` and `p line`. Repeat `c` and `p line` to see the spaces. Enter `q` to quit. Debuggers reveal values. Profilers help locate work.

[Reference for this lesson](https://docs.python.org/3.12/library/profile.html) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/067-python-logging-structured-diagnostics-observability-testing.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+ | 7–9 hours**

## Learning objectives
Diagnose SRE/DBRE Python incidents with `pdb`, `breakpoint()`, `traceback`, `faulthandler`, `cProfile`, `pstats` and `tracemalloc`; distinguish CPU from I/O bottlenecks; capture safe evidence; test diagnostic paths; and build incident runbooks.

## 1. Debugging discipline
Start with a reproducible symptom, expected behavior, a synthetic fixture and an incident timeline. Record interpreter version, resource limits, process model and configuration *without collecting credentials*. Form a hypothesis, collect the smallest useful evidence, make one change and rerun regression tests. Avoid live production debugging when it can pause critical services.

## 2. pdb and breakpoint()
`python -m pdb script.py` starts interactive debugging. Commands: `l` list, `n` next, `s` step, `c` continue, `p expression` print, `bt` stack and `q` quit. `breakpoint()` invokes the configured debugger (normally pdb). It is safe in a disposable local lab but can block a production worker or reveal secrets; never leave unconditional breakpoints in deployed code. With the default `sys.breakpointhook`, `PYTHONBREAKPOINT=0` makes `breakpoint()` return immediately. It does not disable direct debugger calls.

The built-in breakpoint function can start pdb. ([2][doc-2]) The default line ending for print is a newline. ([3][doc-3])

## 3. traceback and exception diagnostics
`traceback.format_exception` captures exception type, message and frames. Frames and exception messages can expose file paths, SQL, query parameters, tokens or customer data. Capture raw traces only in restricted local debugging or approved incident storage. User-facing reports should emit sanitized error categories and correlation IDs instead.

format_exc returns a formatted exception traceback. ([4][doc-4])

## 4. faulthandler
`faulthandler.enable()` enables traceback dumps for fatal Python faults. `faulthandler.dump_traceback(file=...)` captures thread stacks, and `dump_traceback_later(timeout, repeat=False)` can help diagnose hangs. Keep the target file open for the entire scheduled dump lifetime; call `cancel_dump_traceback_later()` in cleanup. Faulthandler output is low-level and may reveal paths, so store it in a protected location. It is not a substitute for OS crash dumps or native profilers.

Faulthandler can dump Python tracebacks for multiple threads. ([5][doc-5])

## 5. cProfile and pstats
`cProfile.Profile` captures function-call statistics. Use `pstats.Stats(profile).sort_stats("cumulative")` for call chains or `sort_stats("tottime")` for time spent in each function itself. Profiling has overhead and can distort small workloads; measure a representative baseline and compare multiple runs. Call counts and profile paths may be sensitive.

Cumulative time includes callees. The default profiler measures elapsed intervals, including waiting. A slow call alone cannot establish CPU saturation. In the opening `timeit` example, the result covers 100 runs together. Divide by 100 for the mean per run.

cProfile reports call counts and execution times. ([6][doc-6])

## 6. tracemalloc and memory diagnostics
`tracemalloc.start()` tracks Python allocations; `get_traced_memory()` returns current and peak traced bytes. Snapshot diffs can identify allocation growth. `tracemalloc` does not represent total RSS, native extension allocations, mmap usage or all allocator fragmentation. Compare with OS/cgroup RSS metrics, GC activity and workload size. Ensure tracing is stopped only if your code started it.

Tracemalloc snapshots can be compared to locate changes in allocations. ([7][doc-7])

## 7. Diagnostic architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka telemetry
  -> strict input validation
  -> deterministic classifier
  -> exception classification + sanitized JSON
  -> cProfile / pstats function timings
  -> tracemalloc Python allocation measurements
  -> optional local pdb / traceback / faulthandler
  -> incident runbooks and regression tests
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

All telemetry and thresholds are synthetic, not production SLO recommendations.

Kafka exposes consumer lag metrics for monitoring. ([8][doc-8]) PostgreSQL reports backend state and waits through pg_stat_activity. ([9][doc-9])

Additional replicas may increase search throughput depending on available resources. ([10][doc-10])

## 8. Performance and production safety
Do not enable verbose tracing on all production requests by default. Prefer bounded sampling, short profiling windows, restricted artifacts and explicit incident approval. Profile CPU, wall time, I/O wait and memory separately. If a process is unresponsive, inspect event-loop stalls, thread stacks, deadlocks and downstream service latency before increasing capacity. Use noninteractive tools on production hosts whenever possible.

## 9. Troubleshooting
| Symptom | Likely cause | Remedy |
|---|---|---|
| pdb blocks worker | Interactive breakpoint | Remove breakpoint, restart safely |
| Traceback leaks secrets | Unredacted exception | Sanitize logs and rotate exposed secrets |
| Profile results unstable | Small sample / warmup | Repeat representative workloads |
| cProfile shows high cumulative time | Downstream call chain | Inspect callees and I/O |
| tracemalloc flat but RSS rising | Native memory / fragmentation | Inspect OS/cgroup and native allocators |
| faulthandler dump missing | File closed or timer canceled | Keep descriptor open; verify schedule |
| Intermittent hang | Lock, queue, I/O timeout | Capture stacks and add bounded deadlines |
| Profiling slows service | Instrumentation overhead | Sample and reduce collection window |

## 10. Production runbooks
**CPU saturation:** capture short CPU profile, compare cumulative vs total time, inspect hot paths, revert regressions and validate latency.

**Memory growth:** compare tracemalloc snapshots with RSS/cgroup metrics, isolate leak, cap workload and roll back.

**Hung process:** collect protected faulthandler stacks, inspect deadlocks and external I/O, recover using approved restart procedure.

**Sensitive trace exposure:** restrict access, remove leaked artifacts, rotate affected credentials and document incident.

**Rollback:** restore known-good implementation, rerun automated tests, compare baselines and close incident with evidence.

## 11. Lab
[Chapter 066 — Python Debugging and Profiling SRE/DBRE Lab](labs/066-debugging-profiling-diagnostics-sre-dbre-lab.md) provides complete executable source, automated tests, incident simulations, diagnostic commands, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [timeit — Measure execution time of small code snippets][doc-1]
2. Python 3.12 — [pdb — The Python Debugger][doc-2]
3. Python 3.12 — [Built-in Functions][doc-3]
4. Python 3.12 — [traceback — Print or retrieve a stack traceback][doc-4]
5. Python 3.12 — [faulthandler — Dump the Python traceback][doc-5]
6. Python 3.12 — [The Python Profilers][doc-6]
7. Python 3.12 — [tracemalloc — Trace memory allocations][doc-7]
8. Apache Kafka 4.1 — [Monitoring][doc-8]
9. PostgreSQL current — [The Cumulative Statistics System][doc-9]
10. Elastic — [Tune Elasticsearch for search speed][doc-10]

### Additional reading for the chapter and lab

11. Python 3.12 — [sys — System-specific parameters and functions][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-13]
14. Python 3.12 — [unittest.mock — mock object library][doc-14]

[doc-1]: https://docs.python.org/3.12/library/timeit.html
[doc-2]: https://docs.python.org/3.12/library/pdb.html
[doc-3]: https://docs.python.org/3.12/library/functions.html
[doc-4]: https://docs.python.org/3.12/library/traceback.html
[doc-5]: https://docs.python.org/3.12/library/faulthandler.html
[doc-6]: https://docs.python.org/3.12/library/profile.html
[doc-7]: https://docs.python.org/3.12/library/tracemalloc.html
[doc-8]: https://kafka.apache.org/41/operations/monitoring/
[doc-9]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-10]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-11]: https://docs.python.org/3.12/library/sys.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/argparse.html
[doc-14]: https://docs.python.org/3.12/library/unittest.mock.html

---

[Previous · 065](065-python-integration-testing-testcontainers.md) · [Part 7 directory](../README.md#part-7) · [Next · 067](067-python-logging-structured-diagnostics-observability-testing.md)
