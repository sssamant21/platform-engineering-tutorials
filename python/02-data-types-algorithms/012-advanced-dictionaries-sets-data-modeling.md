# Chapter 012 — Advanced Dictionaries, Sets and Data Modeling

## Find shared interests

```python
likes = {"Ana": {"art", "sport"}, "Bo": {"art", "music"}}
print(sorted(likes["Ana"] & likes["Bo"]))
```

Expected output is `['art']`.

Intersection keeps common values. Try union and sort the result.

Set intersection keeps only elements present in both sets. ([1][doc-1])

## Match readers to books

A dictionary answers “which books did this person request?” A set answers “which titles occurred?” Combine them to find both shared and missing books.

```python
# Reading club
requests = {"Ana": {"Atlas", "Poems"}, "Bo": {"Poems", "Stories"}}
shelf = {"Poems", "Atlas"}
shared = requests["Ana"] & requests["Bo"]
wanted = requests["Ana"] | requests["Bo"]
print(sorted(shared))
print(sorted(wanted - shelf))
```

```text
['Poems']
['Stories']
```

The ampersand keeps members in both sets. The vertical bar combines them. Subtraction removes available books from the requested titles. Sorting makes the printed order predictable. Try adding Stories to the shelf. The missing list should become empty.

A set discards repeats. To order one copy per reader, count the requests instead.

[Python reference](https://docs.python.org/3.12/library/stdtypes.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/013-tuples-namedtuples-dataclasses-structured-records.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 75–100 minutes**

## Learning objectives
Model operational inventory with nested dictionaries, apply set algebra for reconciliation, aggregate data safely, avoid duplicate-key overwrites, choose deterministic output, understand shallow copying and hashability, and test a read-only SRE configuration drift detector.

## 1. Dictionary internals and semantics
Dictionaries map unique hashable keys to values and preserve insertion order (Python 3.7+ language guarantee). Lookup, insert and delete are typically O(1) average, but hash collisions can degrade performance. Reassigning a key replaces its value without changing its insertion position.

```python
inventory = {"api": {"replicas": 3, "tier": "critical"}}
inventory["worker"] = {"replicas": 2, "tier": "standard"}
print(inventory["api"]["replicas"])
print(inventory.get("scheduler"))  # None
```
Use `key in mapping` to distinguish a missing key from a key whose value is `None`.

Dictionaries retain key insertion order. ([1][doc-1]) CPython 3.12 implements dictionaries with a hash table. ([2][doc-2])

A tuple can serve as a dictionary key if all its elements are hashable. ([1][doc-1])

## 2. Nested mappings and safe access
```python
node = {"name": "node-a", "labels": {"environment": "prod"}}
# This shorthand assumes labels is a dictionary whenever present.
environment = node.get("labels", {}).get("environment", "unknown")
```
This shortcut assumes `labels` is a mapping. If it is `None` or a list, an exception occurs. For untrusted JSON, validate the schema first rather than chaining `.get()` calls.

A dictionary’s get method supplies a default for a missing key without inserting it. ([1][doc-1])

## 3. Dictionary comprehensions
```python
nodes = [{"name": "a", "cpu": 4}, {"name": "b", "cpu": 8}]
by_name = {node["name"]: node for node in nodes}
```
Duplicate names are silently overwritten. Explicitly reject duplicates when keys represent unique resources.

## 4. Set algebra for drift
```python
expected = {"api", "worker", "scheduler"}
actual = {"api", "worker", "debug"}
missing = expected - actual
unexpected = actual - expected
common = expected & actual
combined = expected | actual
symmetric = expected ^ actual
print(sorted(missing), sorted(unexpected), sorted(common))
```
Sets are unordered. Sort for stable CI and audit output. Membership is typically O(1) average. Use `frozenset` when an immutable set is needed as a key.

A set holds distinct hashable objects and supports membership tests. ([1][doc-1])

## 5. Aggregation with collections
```python
from collections import Counter, defaultdict
statuses = ["healthy", "warning", "healthy", "critical"]
print(Counter(statuses))
by_environment = defaultdict(list)
for name, env in [("api", "prod"), ("worker", "staging")]:
    by_environment[env].append(name)
print(dict(by_environment))
```
`Counter` is useful for totals; `defaultdict` avoids repeated initialization. Validate input types before aggregation.

A missing key read through `by_environment[key]` creates and stores an empty list. Calling `by_environment.get(key)` alone leaves the mapping unchanged. For counts, adding one item takes expected constant time with short keys. Sorting k distinct labels for display adds O(k log k) time.

Counter stores elements as keys and their counts as values. ([3][doc-3])

## 6. Merging and conflict policy
```python
defaults = {"replicas": 2, "timeout": 30}
overrides = {"replicas": 4}
merged = defaults | overrides
print(merged)  # overrides win
```
The `|` mapping union operator requires Python 3.9+. A merge is shallow. For production configuration, document override precedence and never silently merge conflicting security settings.

## 7. Copying and aliasing
```python
original = {"api": {"labels": ["prod"]}}
shallow = original.copy()
shallow["api"]["labels"].append("tier1")
assert original["api"]["labels"] == ["prod", "tier1"]
```
For nested lists and dictionaries, `copy.deepcopy` normally copies the child containers too. It preserves shared references within the copied structure through a memo. Some objects define custom copy behavior. Test the particular mutation you need to isolate.

Shallow copies retain references to nested objects. ([4][doc-4])

## 8. Data modeling for SRE/DBRE
A service record can include `name`, `environment`, `owner`, `replicas`, and `tier`. Make identity explicit: a resource name alone may not be globally unique across environments. For reconciliation, use a composite key such as `(environment, name)` and validate uniqueness.

Do not automatically remove unexpected services or apply configuration changes. Differences may reflect autoscaling, maintenance, staged rollouts or an outdated source of truth. Seek owner approval and a change ticket before remediation.

The remove method of a set raises KeyError for a missing member. ([1][doc-1])

## 9. Practical example: composite keys
```python
records = [
    {"environment": "prod", "name": "api", "replicas": 3},
    {"environment": "staging", "name": "api", "replicas": 1},
]
index = {(row["environment"], row["name"]): row for row in records}
assert len(index) == 2
```

## 10. Common failures
| Symptom | Cause | Resolution |
|---|---|---|
| `KeyError` | Missing mapping key | Validate or use explicit fallback |
| `TypeError: unhashable type` | Mutable key | Use tuple or immutable identifier |
| Lost inventory entry | Duplicate key overwrite | Reject duplicates |
| Nondeterministic report | Unsorted set iteration | Sort output |
| Nested mutation affects source | Shallow copy | Deep-copy deliberately |
| Unexpected override | Merge precedence | Document conflict policy |
| False drift | Stale inventory | Validate timestamps and ownership |

A missing mapping key can raise KeyError. ([5][doc-5]) A tuple is an immutable sequence that can still refer to mutable objects. ([1][doc-1])

## 11. Hands-on lab
Complete [Chapter 012 — Configuration Drift and Inventory Reconciliation](labs/012-configuration-drift-inventory-lab.md). It builds a local, read-only CLI that compares two JSON service inventories, detects missing/unexpected services and changed configuration, and emits deterministic JSON with unit tests.

## 12. Exercises
1. Change only the observed owner of a shared service and check that the report shows the owner difference without reporting a new service.
2. Explain why a composite key is safer than service name alone.
3. Compare `Counter` and a manual dictionary accumulator.
4. Write tests for duplicates and nested schema errors.
5. Explain why configuration drift should not automatically trigger deletion.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. python/cpython — [3.12 · Objects/dictobject.c][doc-2]
3. Python 3.12 — [collections — Container datatypes][doc-3]
4. Python 3.12 — [copy — Shallow and deep copy operations][doc-4]
5. Python 3.12 — [Built-in Exceptions][doc-5]

### Additional reading for the chapter and lab

6. Python 3.12 — [Sorting Techniques][doc-6]
7. Python 3.12 — [Data Structures][doc-7]
8. python/cpython — [3.12 · Objects/setobject.c][doc-8]
9. Python 3.12 — [Data model][doc-9]
10. Python 3.12 — [json — JSON encoder and decoder][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-12]
13. Python 3.12 — [py\_compile — Compile Python source files][doc-13]
14. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-14]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://github.com/python/cpython/blob/3.12/Objects/dictobject.c
[doc-3]: https://docs.python.org/3.12/library/collections.html
[doc-4]: https://docs.python.org/3.12/library/copy.html
[doc-5]: https://docs.python.org/3.12/library/exceptions.html
[doc-6]: https://docs.python.org/3.12/howto/sorting.html
[doc-7]: https://docs.python.org/3.12/tutorial/datastructures.html
[doc-8]: https://github.com/python/cpython/blob/3.12/Objects/setobject.c
[doc-9]: https://docs.python.org/3.12/reference/datamodel.html
[doc-10]: https://docs.python.org/3.12/library/json.html
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/argparse.html
[doc-13]: https://docs.python.org/3.12/library/py_compile.html
[doc-14]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 011](011-advanced-list-operations-comprehensions.md) · [Part 2 directory](../README.md#part-2) · [Next · 013](013-tuples-namedtuples-dataclasses-structured-records.md)
