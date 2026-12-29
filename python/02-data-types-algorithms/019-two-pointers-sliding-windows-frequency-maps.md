# Chapter 019 — Algorithmic Patterns: Two Pointers, Sliding Windows and Frequency Maps

## Find the busiest two days

```python
counts = [2, 8, 5, 1]
from itertools import pairwise
print(max((a + b for a, b in pairwise(counts)), default=None))
```

Expected output is `13`.

Pairs overlap. With fewer than two days, there is no complete pair and the result is None. pairwise avoids allocating a copy of the input slice.

The pairwise iterator yields overlapping consecutive pairs. ([1][doc-1]) The default line ending for print is a newline. ([2][doc-2])

The max function returns the largest argument. ([2][doc-2])

## Track the busiest reading period

Keep a running total for each pair of consecutive days. The oldest value leaves when a new one arrives. A deque lets us remove that value from the left efficiently.

```python
# Reading club
from collections import deque

window = deque()
total = 0
for pages in [2, 8, 5, 1]:
    window.append(pages)
    total += pages
    if len(window) > 2:
        total -= window.popleft()
    if len(window) == 2:
        print(list(window), total)
```

```text
[2, 8] 10
[8, 5] 13
[5, 1] 6
```

When 5 arrives, add 5 to 10 and subtract 2. The new total is 13. Each value enters once and leaves at most once. For width k, maintaining totals costs O(n) time and O(k) storage. Printing a copy of each full window adds O(k) work per output. Replace both 2s in the length checks with 3. Expect totals of 15 and 14.

Each entry must represent one day for a two-entry window to mean two days. Include zero for a known day without reading. Decide how to handle a missing day before computing a time-based report.

A deque removes its leftmost element with popleft. ([3][doc-3])

[Python reference](https://docs.python.org/3.12/library/itertools.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/020-sre-telemetry-analyzer-capstone.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 100–140 minutes**

## Learning objectives
Apply two-pointer scanning, fixed and variable sliding windows, and frequency maps; reason about complexity and sorted-input assumptions; build deterministic SRE error-rate analysis; validate event ordering, timestamps and schemas; and test edge cases and production failure modes.

## 1. Why patterns matter
Repeated scans of telemetry can turn an O(n) analysis into O(n²). Algorithmic patterns reuse state to reduce repeated work. Choose the pattern based on the actual input contract, not just a familiar code shape.

| Pattern | Typical problem | Time | Auxiliary space |
|---|---|---|---|
| Two pointers | Merge or scan sorted sequences | O(n + m) | O(1) excluding output |
| Fixed-count sliding window | Last k samples | O(n) | O(k) |
| Time-based sliding window | Events in trailing interval | O(n) for sorted events | O(w) retained events |
| Frequency map | Counts by service or error code | O(n) expected | O(u) distinct keys |

## 2. Two pointers on sorted arrays
```python
def intersect_sorted(left: list[int], right: list[int]) -> list[int]:
    i = j = 0
    result = []
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            result.append(left[i])
            i += 1
            j += 1
        elif left[i] < right[j]:
            i += 1
        else:
            j += 1
    return result

assert intersect_sorted([1, 3, 5], [2, 3, 5]) == [3, 5]
```
This implementation preserves duplicate matches up to the minimum multiplicity of each value. **Both inputs must be sorted.** For unsorted data, sort both lists first if duplicate counts matter. A set intersection would reduce two matches for the same value to one. For example, `[1, 1, 2]` and `[1, 1, 1]` produce `[1, 1]` here.

Set intersection keeps only elements present in both sets. ([4][doc-4])

## 3. Fixed-size sliding window
```python
from collections import deque

def rolling_sums(values, k):
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("k must be a positive integer")
    window = deque()
    total = 0
    for value in values:
        window.append(value)
        total += value
        if len(window) > k:
            total -= window.popleft()
        if len(window) == k:
            yield total

assert list(rolling_sums([2, 4, 6, 8], 2)) == [6, 10, 14]
```
A generator avoids materializing all output windows. The deque retains O(k) values. A window of k samples is **not** the same as a window of k seconds when event arrival is irregular.

## 4. Time-based sliding window
For timestamp-sorted events, keep a deque of records in the trailing interval and evict old records from the left. This lab uses the explicit inclusive interval **[t − window_seconds, t]**. A record at exactly the left boundary is included; evict only when its timestamp is strictly less than the boundary.

```python
from collections import deque

from fractions import Fraction

def rolling_error_counts(events, window_seconds):
    duration = Fraction(str(window_seconds))
    # Caller supplies sorted, validated events and a positive duration.
    pending = deque()
    errors = 0
    for event in events:
        now = event["timestamp"]
        cutoff = Fraction(str(now)) - duration
        pending.append(event)
        errors += int(event["is_error"])
        while pending and Fraction(str(pending[0]["timestamp"])) < cutoff:
            errors -= int(pending.popleft()["is_error"])
        yield now, errors, len(pending)
```
This demonstration assumes already validated, nondecreasing timestamps and positive window size. Production code must also handle out-of-order delivery, duplicate events, lateness, and time-zone conventions.

Use the decimal spelling of each parsed number to decide window membership. With times 0.1 and 0.4 and a duration of 0.3, both events belong in the final window. Binary floating-point subtraction alone can move the cutoff just above 0.1. `Fraction(str(value))` computes the boundary exactly for the displayed values. It cannot recover digits already lost during JSON or command-line conversion. For a high-volume feed, prefer integer timestamps and durations in the same documented unit.

Many decimal fractions have no exact binary floating-point representation. ([5][doc-5]) Fraction represents rational numbers. ([6][doc-6])

## 5. Frequency maps
```python
from collections import Counter
codes = ["timeout", "timeout", "rate-limit", "timeout"]
counts = Counter(codes)
assert counts["timeout"] == 3
```
Use `Counter` for category counts and dictionaries for richer aggregates. Guard against unbounded label cardinality: unique request IDs should not become metric labels.

Counter stores elements as keys and their counts as values. ([3][doc-3])

## 6. Error-rate and SLO interpretation
A rolling error rate is `errors / total_events` within a defined window. It is an event-weighted rate, not necessarily a request-weighted SLO unless every event corresponds to exactly one eligible request. This lab's alert threshold is an educational signal, not a production paging policy. Real burn-rate alerts need traffic floors, multiwindow checks, error-budget context and reliable telemetry.

## 7. Complexity analysis
These complexity bounds assume bounded key and numeric sizes. Exact rational arithmetic on increasingly large values is not constant-cost. The lab keeps the last window for each service. With k services and W retained events across their separate windows, memory is O(k + W). Sorting the final service names adds O(k log k).

A naive time-window implementation may rescan all prior events for each event: O(n²). With sorted timestamps, every event is inserted once and evicted at most once: O(n) total time. Memory is O(w), where w is the maximum number of events simultaneously in the window; a time limit alone does not cap memory during a high-volume burst.

## 8. Validation and ordering
Require strict record schemas, nonnegative finite timestamps, boolean `is_error`, nonempty service names, and nondecreasing timestamps. Reject unsorted input rather than silently sorting: sorting changes streaming semantics and consumes O(n) memory. For distributed systems, event time versus processing time must be defined separately.

## 9. Production SRE use cases
- API gateway rolling error rate and service-level incident triage.
- Kafka consumer retry and failure-event frequency.
- Kubernetes pod restart bursts from synthetic event exports.
- Database connection-failure trends.
- Elasticsearch timeout bursts and slow-query counts.

Additional replicas may increase search throughput depending on available resources. ([7][doc-7])

## 10. Failure modes and troubleshooting
| Symptom | Cause | Remediation |
|---|---|---|
| Wrong window count | Boundary inclusion mismatch | Document inclusive/exclusive interval |
| Negative counts | Incorrect eviction accounting | Update counters exactly once per event |
| Misleading alert | Very low event volume | Require minimum sample count |
| Out-of-order records | Clock skew or mixed streams | Reject or implement event-time buffering |
| Memory spike | High event density | Add bounded state / external aggregation |
| High CPU | Repeated full scans | Use deque and incremental counts |
| Wrong cross-service rate | Mixed service events | Maintain separate windows per service |
| Flaky test | Wall-clock timestamps | Use deterministic fixture timestamps |

A deque supports efficient operations at either end. ([3][doc-3])

## 11. Hands-on lab
Complete [Chapter 019 — Rolling SRE Error Rate Lab](labs/019-rolling-sre-error-rate-lab.md). Build a local read-only JSONL CLI using per-service deques, frequency maps, deterministic reporting, strict validation and automated tests.

## 12. Exercises
1. Implement a fixed-count moving average with a deque.
2. Explain why event ordering is a precondition for the time-window algorithm.
3. Add a count of errors by service and by error category.
4. Compare two-pointer intersection with set intersection.
5. Design a production policy for late-arriving telemetry.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [itertools — Functions creating iterators for efficient looping][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [collections — Container datatypes][doc-3]
4. Python 3.12 — [Built-in Types][doc-4]
5. Python 3.12 — [Floating-Point Arithmetic: Issues and Limitations][doc-5]
6. Python 3.12 — [fractions — Rational numbers][doc-6]
7. Elastic — [Tune Elasticsearch for search speed][doc-7]

### Additional reading for the chapter and lab

8. python/cpython — [3.12 · Objects/dictobject.c][doc-8]
9. Python 3.12 — [Expressions][doc-9]
10. Google SRE — [Google SRE - Defining slo: service level objective meaning][doc-10]
11. Python 3.12 — [Sorting Techniques][doc-11]
12. Python 3.12 — [json — JSON encoder and decoder][doc-12]
13. Apache Kafka 4.1 — [Design][doc-13]
14. Kubernetes — [Pod Lifecycle][doc-14]
15. Python 3.12 — [Built-in Exceptions][doc-15]
16. Python 3.12 — [unittest — Unit testing framework][doc-16]
17. JSON Lines — [JSON Lines][doc-17]
18. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-18]
19. Python 3.12 — [py\_compile — Compile Python source files][doc-19]
20. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-20]

[doc-1]: https://docs.python.org/3.12/library/itertools.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/collections.html
[doc-4]: https://docs.python.org/3.12/library/stdtypes.html
[doc-5]: https://docs.python.org/3.12/tutorial/floatingpoint.html
[doc-6]: https://docs.python.org/3.12/library/fractions.html
[doc-7]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-8]: https://github.com/python/cpython/blob/3.12/Objects/dictobject.c
[doc-9]: https://docs.python.org/3.12/reference/expressions.html
[doc-10]: https://sre.google/sre-book/service-level-objectives/
[doc-11]: https://docs.python.org/3.12/howto/sorting.html
[doc-12]: https://docs.python.org/3.12/library/json.html
[doc-13]: https://kafka.apache.org/41/design/design/
[doc-14]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-15]: https://docs.python.org/3.12/library/exceptions.html
[doc-16]: https://docs.python.org/3.12/library/unittest.html
[doc-17]: https://jsonlines.org/
[doc-18]: https://docs.python.org/3.12/library/argparse.html
[doc-19]: https://docs.python.org/3.12/library/py_compile.html
[doc-20]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 018](018-iterators-generators-lazy-data-processing.md) · [Part 2 directory](../README.md#part-2) · [Next · 020](020-sre-telemetry-analyzer-capstone.md)
