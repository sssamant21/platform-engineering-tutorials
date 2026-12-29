# Chapter 011 — Advanced List Operations and Comprehensions

## Select and square even numbers

```python
print([n * n for n in range(6) if n % 2 == 0])
```

Expected output is `[0, 4, 16]`.

The filter applies before squaring. Rewrite it as a loop.

A comprehension can filter items before evaluating the result expression. ([1][doc-1]) The range type represents an integer sequence. ([2][doc-2])

## Choose days for a reading club

Keep the page counts for days when the club read at least ten pages. Start with a loop. Then read the comprehension as “keep each count from days if it reaches ten.”

```python
# Reading club
days = [0, 12, 8, 10, 12]
selected = []
for pages in days:
    if pages >= 10:
        selected.append(pages)

short_form = [pages for pages in days if pages >= 10]
print(selected)
print(short_form)
```

```text
[12, 10, 12]
[12, 10, 12]
```

Both versions look at every item once. For n days and m matches, each takes O(n) time and stores O(m) results. O(n) means the work grows at most linearly here. Repeated counts stay in order. Change >= to > in both versions. The day with exactly ten pages should disappear.

[Python reference](https://docs.python.org/3.12/tutorial/datastructures.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/012-advanced-dictionaries-sets-data-modeling.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 75–100 minutes**

## Learning objectives
Manipulate lists safely, use slicing and unpacking, distinguish in-place methods from functions returning new lists, apply comprehensions and generator expressions, understand aliasing and complexity, and implement a deterministic SRE metric transformation.

## 1. Lists and mutability
```python
nodes = ["node-a", "node-b"]
nodes.append("node-c")
nodes.extend(["node-d", "node-e"])
nodes.insert(1, "node-x")
removed = nodes.pop()
print(nodes, removed)
```
`append` adds one object; `extend` iterates over its argument. `pop` raises `IndexError` on an empty list. Appending is amortized O(1); inserting at the front is O(n).

Appending adds an item to the end of a list. ([1][doc-1])

## 2. Slicing and unpacking
```python
latencies = [20, 50, 90, 150, 300]
print(latencies[:3], latencies[-2:], latencies[::-1])
first, *middle, last = latencies
print(first, middle, last)
```
Slicing produces a shallow copy. For a very large dataset, copying slices repeatedly can waste memory.

## 3. Sorting
```python
hosts = [{"name": "b", "cpu": 80}, {"name": "a", "cpu": 30}]
ordered = sorted(hosts, key=lambda row: (row["cpu"], row["name"]))
print(ordered)
hosts.sort(key=lambda row: row["name"])
```
`sorted()` creates a new list. `list.sort()` sorts in place and returns `None`. Python's sort is stable, preserving original order for equal keys.

Sorting preserves the order of records with equal keys. ([3][doc-3])

## 4. List comprehensions
```python
cpu_values = [15, 75, 90, 40]
warnings = [cpu for cpu in cpu_values if cpu >= 75]
labels = ["high" if cpu >= 75 else "normal" for cpu in cpu_values]
print(warnings, labels)
```
Comprehensions are concise for simple transformations. Prefer explicit loops when validation, exception handling, logging or multi-step business logic would make a comprehension difficult to read.

## 5. Nested comprehensions and flattening
```python
regions = [[{"name": "a"}], [{"name": "b"}, {"name": "c"}]]
flat = [node for region in regions for node in region]
```
The iteration order follows the equivalent nested loops: outer `for region`, then inner `for node`.

The order of comprehension clauses corresponds to the order in equivalent nested loops. ([1][doc-1])

## 6. Generator expressions
```python
cpu = [20, 85, 91]
critical_count = sum(1 for value in cpu if value >= 90)
any_critical = any(value >= 90 for value in cpu)
```
Generator expressions yield items lazily; `any` and `all` short-circuit. `all([])` is `True` and `any([])` is `False`; validate empty telemetry sets explicitly.

A generator expression produces an iterator that evaluates its elements lazily. ([4][doc-4])

## 7. Aliasing and copying
```python
original = [[1], [2]]
shallow = original.copy()
shallow[0].append(9)
assert original[0] == [1, 9]
```
A shallow copy does not clone nested objects. Use `copy.deepcopy` selectively when independent nested state is needed.

Shallow copies retain references to nested objects. ([5][doc-5])

## 8. Common pitfalls
```python
# BAD: every row refers to the same inner list
bad = [[]] * 3
bad[0].append("x")
# GOOD: independent inner lists
good = [[] for _ in range(3)]
```
Avoid modifying a list while iterating over it; build a new list or iterate over a deliberate snapshot.

A positive-step range excludes its stop value. ([6][doc-6])

## 9. Complexity and operational considerations
The table models CPython lists. Assume constant-cost element comparisons and key extraction. Amortized cost spreads an occasional resize across many appends. Searching for a missing item can visit the entire list.

| Operation | Typical cost |
|---|---|
| Index access | O(1) |
| Append | Amortized O(1) |
| Membership | O(n) |
| Front insert/delete | O(n) |
| Sort | O(n log n) worst case, O(n) for an already ordered run |
| Full copy | O(n) |
| Slice containing k items | O(k) time and extra space |

For large metrics files, streaming iteration and bounded memory may be preferable to constructing intermediate lists. Use deterministic sorting for reproducible CI and incident reports.

CPython 3.12 uses an adaptive stable sorting algorithm for lists. ([7][doc-7])

## 10. SRE example
```python
samples = [
    {"node": "a", "cpu_pct": 45},
    {"node": "b", "cpu_pct": 88},
    {"node": "c", "cpu_pct": 96},
]
high = [sample["node"] for sample in samples if sample["cpu_pct"] >= 80]
top = sorted(samples, key=lambda sample: (-sample["cpu_pct"], sample["node"]))
print(high, top)
```
Validate missing, non-finite or out-of-range values **before** calculating rankings.

The stop value of range is excluded. ([8][doc-8])

## 11. Hands-on lab
[Chapter 011 — SRE Fleet Metrics Transformation Lab](labs/011-fleet-metrics-transformation-lab.md) builds a read-only JSON metrics ranking CLI with explicit validation, deterministic ordering, filters and unit tests.

## 12. Troubleshooting
| Problem | Cause | Fix |
|---|---|---|
| `TypeError: NoneType is not iterable` | Assigned `list.sort()` result | Use `sorted()` or sort then read list |
| `IndexError` | Empty list access | Validate nonempty input |
| Incorrect shared data | Nested list multiplication | Use comprehension |
| `KeyError` | Missing metric key | Validate schema |
| Unexpected NaN sorting | Non-finite values | Reject non-finite metrics |
| Excess memory | Repeated full copies | Stream or batch |

A missing mapping key can raise KeyError. ([9][doc-9]) The sort method changes a list in place. ([6][doc-6])

## Exercises
1. Compare `append` and `extend`.
2. Remove the node-name tie breaker, reverse the input and compare the order of equal CPU readings. Restore the secondary key and run both inputs again.
3. Explain why `all([])` should not mean healthy fleet.
4. Refactor a complex comprehension into a loop.
5. Analyze time and memory costs for one million samples.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Data Structures][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [Sorting Techniques][doc-3]
4. Python 3.12 — [Expressions][doc-4]
5. Python 3.12 — [copy — Shallow and deep copy operations][doc-5]
6. Python 3.12 — [Built-in Types][doc-6]
7. python/cpython — [3.12 · Objects/listsort.txt][doc-7]
8. Python 3.12 — [More Control Flow Tools][doc-8]
9. Python 3.12 — [Built-in Exceptions][doc-9]

### Additional reading for the chapter and lab

10. python/cpython — [3.12 · Objects/listobject.c][doc-10]
11. Python 3.12 — [json — JSON encoder and decoder][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-13]
14. Python 3.12 — [py\_compile — Compile Python source files][doc-14]
15. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-15]

[doc-1]: https://docs.python.org/3.12/tutorial/datastructures.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/howto/sorting.html
[doc-4]: https://docs.python.org/3.12/reference/expressions.html
[doc-5]: https://docs.python.org/3.12/library/copy.html
[doc-6]: https://docs.python.org/3.12/library/stdtypes.html
[doc-7]: https://github.com/python/cpython/blob/3.12/Objects/listsort.txt
[doc-8]: https://docs.python.org/3.12/tutorial/controlflow.html
[doc-9]: https://docs.python.org/3.12/library/exceptions.html
[doc-10]: https://github.com/python/cpython/blob/3.12/Objects/listobject.c
[doc-11]: https://docs.python.org/3.12/library/json.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/argparse.html
[doc-14]: https://docs.python.org/3.12/library/py_compile.html
[doc-15]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 010](../01-python-fundamentals/010-python-fundamentals-system-health-checker-capstone.md) · [Part 2 directory](../README.md#part-2) · [Next · 012](012-advanced-dictionaries-sets-data-modeling.md)
