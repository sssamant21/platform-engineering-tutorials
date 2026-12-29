# Chapter 015 — Sorting, Searching and Algorithmic Complexity

## Sort by length

```python
print(sorted(["pear", "fig", "plum"], key=len))
```

Expected output is `['fig', 'pear', 'plum']`.

Equal lengths retain their original order. Swap pear and plum.

Sorting preserves the order of records with equal keys. ([1][doc-1])

## Find the first qualifying book

A reader wants books with at least 100 pages. For one question you can scan the list. For many different thresholds on the same data, sorting once lets you use binary search.

```python
# Reading club
from bisect import bisect_left

pages = [120, 80, 100, 100, 40]
ordered = sorted(pages)
cut = bisect_left(ordered, 100)
print(ordered)
print(cut, len(ordered) - cut)
print(sum(1 for n in pages if n >= 100))
```

```text
[40, 80, 100, 100, 120]
2 3
3
```

Index 2 is the first possible insertion point for 100. Subtracting it from 5 counts both 100s and 120. The scan finds the same answer. Try 101 and 121. Expect one match and zero matches. The insertion point can equal the length of the list.

| Operation | Work for n items | Why |
|---|---|---|
| Scan | O(n) | Visit every item |
| Sort once | O(n log n) worst case | Put the items in order |
| Search the sorted list | O(log n) | Halve the remaining search interval at each step |
| Copy the matching suffix | O(m) | Copy m matching references |

These bounds assume constant-time comparisons and list indexing. Counting from the insertion point avoids copying a slice. Inserting into the middle of a Python list still shifts elements.

[Python reference](https://docs.python.org/3.12/library/bisect.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/016-recursion-iteration-recursive-data-structures.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 90–120 minutes**

## Objectives
Analyze algorithmic time and space complexity, distinguish linear and binary search, use stable sorting and multi-key ordering, apply `bisect` safely, benchmark without misleading conclusions, and build a deterministic SRE latency analysis tool.

## 1. Big O and scaling
Big O describes asymptotic upper bounds, not exact elapsed time. Common growth classes include O(1), O(log n), O(n), O(n log n), and O(n²). Real performance also depends on allocation, caching, input distribution, I/O, runtime and hardware.

| Operation | Typical time | Additional memory |
|---|---|---|
| List indexing | O(1) | O(1) |
| Linear scan | O(n) | O(1) |
| Dict/set membership with an existing index | O(1) average | O(1) per lookup, O(n) to store the index |
| Iterative binary search on a sorted list without slicing | O(log n) | O(1) |
| Python `sorted` | O(n log n) worst-case | O(n) worst-case |
| Nested all-pairs comparison | O(n²) | O(1) if streamed |

## 2. Linear search
```python
events = [{"id": "a", "ms": 40}, {"id": "b", "ms": 180}]
match = next((row for row in events if row["id"] == "b"), None)
```
Linear search works without sorting and is often simplest for small datasets. If `None` could be a legitimate value, use a unique sentinel instead.

Calling next advances the iterator by one item when an item is available. ([2][doc-2])

## 3. Stable sorting
```python
events = [
    {"service": "api", "latency_ms": 90},
    {"service": "db", "latency_ms": 90},
    {"service": "cache", "latency_ms": 150},
]
ranked = sorted(events, key=lambda row: (-row["latency_ms"], row["service"]))
```
`sorted()` returns a new list; `list.sort()` mutates and returns `None`. Python sorting is stable: equal keys retain their original relative order. A secondary key makes the result independent of input order when it resolves every remaining tie.

## 4. Binary search with bisect
```python
from bisect import bisect_left, bisect_right
latencies = [12, 30, 30, 80, 200]
assert bisect_left(latencies, 30) == 1
assert bisect_right(latencies, 30) == 3
```
The input **must already be sorted** according to the same ordering. `bisect_left` returns an insertion point; check bounds and equality before treating it as an exact match.

## 5. Range counts with bisect
```python
from bisect import bisect_left
values = sorted([90, 10, 200, 50])
count_at_or_above_90 = len(values) - bisect_left(values, 90)
assert count_at_or_above_90 == 2
```
Sorting takes O(n log n) time in the worst case. Each later binary-search query on a list takes O(log n) time. With `bisect_left(records, target, key=...)`, the key is applied to records only. Supply a target already expressed in key units. For a single threshold scan, O(n) may be cheaper than sorting.

## 6. Percentiles and interpretation
Nearest-rank percentile for n > 0 uses index `ceil(p*n)-1` for p in (0,1]. This is one valid quantile convention; other systems interpolate and can produce different answers. State the method in every report. A point-in-time p95 does not by itself establish an SLO violation.

For the five sorted values `[10, 20, 30, 40, 50]`, nearest-rank p50 selects the third item and p95 selects the fifth. The lab accepts whole percentages P and uses `(P * n - 1) // 100` to compute the same zero-based index without float rounding. Python’s `statistics.quantiles` uses interpolation. Choose the convention before comparing reports.

## 7. Benchmarking
```python
from timeit import repeat
data = list(range(10000))
timings = repeat("9999 in data", globals={"data": data}, number=100, repeat=5)
print(min(timings))
```
The printed minimum is seconds for 100 membership checks in the fastest of five batches. Divide by 100 for the average per check in that batch. Warm up, repeat, vary input sizes and compare equivalent operations. Avoid treating microbenchmarks as production throughput predictions. Never benchmark against production databases or APIs without approval.

timeit can repeat a timing experiment. ([3][doc-3])

## 8. Choosing a data structure
For frequent exact lookup, build a dict keyed by validated unique ID. For membership checks, use a set. For ordered threshold queries, sort once and use bisect. For continuous streaming or memory-constrained processing, consider bounded aggregation rather than materializing all samples.

A set holds distinct hashable objects and supports membership tests. ([4][doc-4])

## 9. Failure modes
- Binary search on unsorted data returns misleading results.
- NaN values can violate ordering assumptions; reject non-finite telemetry.
- Sorting string-form numbers produces lexicographic rather than numeric order.
- `bool` is an `int` subclass; reject booleans for numeric metrics.
- Empty inputs make percentile calculations undefined.
- Ties require documented secondary ordering.
- Do not equate a latency spike with an incident without sustained windows and context.

Many decimal fractions have no exact binary floating-point representation. ([5][doc-5])

## 10. Hands-on lab
[Chapter 015 — SRE Latency Sorting and Search Lab](labs/015-latency-sorting-search-lab.md) builds a local read-only JSON CLI that validates latency samples, ranks slow requests, computes nearest-rank p50/p95/p99, counts requests at or above a threshold using binary search and verifies results with automated tests.

## 11. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| Wrong binary search index | Unsorted data | Sort first |
| `IndexError` in percentile | Empty list | Validate nonempty |
| Unexpected ties | No secondary sort key | Sort by latency and ID |
| `TypeError` during sorting | Mixed types | Validate schema |
| Wrong percentile | Different quantile definition | Document nearest-rank |
| Slow repeated lookups | Repeated O(n) scan | Build index where justified |

An out-of-range sequence index can raise IndexError. ([6][doc-6])

## Exercises
1. Compare a one-off linear scan to sort-plus-bisect.
2. Implement exact-match binary search with a bounds check.
3. Explain the impact of repeated sorting on runtime.
4. Compare nearest-rank p95 with interpolated p95.
5. Design a bounded-memory strategy for a million samples.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Sorting Techniques][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [timeit — Measure execution time of small code snippets][doc-3]
4. Python 3.12 — [Built-in Types][doc-4]
5. Python 3.12 — [Floating-Point Arithmetic: Issues and Limitations][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [bisect — Array bisection algorithm][doc-7]
8. python/cpython — [3.12 · Objects/listobject.c][doc-8]
9. python/cpython — [3.12 · Objects/listsort.txt][doc-9]
10. python/cpython — [3.12 · Objects/dictobject.c][doc-10]
11. Python 3.12 — [statistics — Mathematical statistics functions][doc-11]
12. Python 3.12 — [math — Mathematical functions][doc-12]
13. Python 3.12 — [unittest — Unit testing framework][doc-13]
14. Python 3.12 — [json — JSON encoder and decoder][doc-14]
15. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-15]
16. Python 3.12 — [py\_compile — Compile Python source files][doc-16]
17. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-17]

[doc-1]: https://docs.python.org/3.12/howto/sorting.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/timeit.html
[doc-4]: https://docs.python.org/3.12/library/stdtypes.html
[doc-5]: https://docs.python.org/3.12/tutorial/floatingpoint.html
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://docs.python.org/3.12/library/bisect.html
[doc-8]: https://github.com/python/cpython/blob/3.12/Objects/listobject.c
[doc-9]: https://github.com/python/cpython/blob/3.12/Objects/listsort.txt
[doc-10]: https://github.com/python/cpython/blob/3.12/Objects/dictobject.c
[doc-11]: https://docs.python.org/3.12/library/statistics.html
[doc-12]: https://docs.python.org/3.12/library/math.html
[doc-13]: https://docs.python.org/3.12/library/unittest.html
[doc-14]: https://docs.python.org/3.12/library/json.html
[doc-15]: https://docs.python.org/3.12/library/argparse.html
[doc-16]: https://docs.python.org/3.12/library/py_compile.html
[doc-17]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 014](014-stacks-queues-deques-operational-workflows.md) · [Part 2 directory](../README.md#part-2) · [Next · 016](016-recursion-iteration-recursive-data-structures.md)
