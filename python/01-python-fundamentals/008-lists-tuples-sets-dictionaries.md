# Chapter 008 — Lists, Tuples, Sets and Dictionaries

## Count distinct choices

```python
votes = ["tea", "juice", "tea"]
print(len(votes), len(set(votes)))
```

Expected output is `3 2`.

The list preserves repeats. A set retains distinct values. Add "Tea" and compare. ([2][doc-2])

Sources [1][doc-1], [3][doc-3]

## Keep one count per book

A list can hold several sessions for the same book. A dictionary associates each unique key with a value. Use the title as a key for this small project. In a larger catalog, different books might share a title.

```python
sessions = [("Atlas", 12), ("Poems", 5), ("Atlas", 8)]
books = {}
for title, pages in sessions:
    books[title] = books.get(title, 0) + pages
print(books)
```

The pairs are tuples. The loop unpacks each into two names. The first time a title appears, `get` supplies zero. The third entry adds 8 to the existing 12. Expect `{'Atlas': 20, 'Poems': 5}`. A plain assignment of `pages` would overwrite the first session.

Add `("Stories", 0)`. Compare `"Stories" in books` with `books["Stories"] > 0`. Which question tells you whether a record exists?

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/tutorial/datastructures.html) · [Next chapter](009-user-input-output-formatting.md)

Sources [4][doc-4]

## Optional extension

**Part 01 — Python Fundamentals | Python 3.10+ | Study: 75–100 minutes**

Sources [5][doc-5], [6][doc-6]

## Learning objectives
Choose the appropriate collection for a task; understand mutability, iteration, membership, sorting, comprehensions, shallow copying, dictionary keys and sets; build an inventory validator with tests.

## 1. Choosing a collection
| Type | Ordered? | Mutable? | Duplicate elements? | Example use |
|---|---|---|---|---|
| `list` | Yes | Yes | Yes | Ordered node inventory |
| `tuple` | Yes | No | Yes | Fixed host/port pair |
| `set` | No guaranteed order | Yes | No | Deduplicate service names |
| `dict` | Insertion ordered | Yes | Keys unique | Node name → metadata |

These are typical CPython costs for inexpensive comparisons and hashes. Membership in a list is typically O(n); dictionary and set membership are typically O(1) average, with worst cases dependent on hashing. Lists support O(1) amortized append, but insertion at the front shifts elements. ([7][doc-7], [3][doc-3])

## 2. Lists
```python
nodes = ["node-a", "node-b"]
nodes.append("node-c")
nodes.extend(["node-d"])
print(nodes[0], nodes[-1], nodes[1:3])
for node in nodes:
    print(node)
```
Indexing an empty list raises `IndexError`. Slicing creates a new list. `list.sort()` modifies the list in place; `sorted(list)` creates a new list. ([7][doc-7], [3][doc-3])

## 3. Tuples and unpacking
```python
endpoint = ("api.internal", 443)
host, port = endpoint
print(host, port)
```
Tuple immutability does not freeze mutable objects stored inside a tuple. ([7][doc-7], [8][doc-8])

## 4. Sets
```python
expected = {"api", "worker", "scheduler"}
observed = {"api", "worker", "worker"}
print(sorted(expected - observed))  # ['scheduler']
print(sorted(expected & observed))  # common elements
print(sorted(expected | observed))  # union
```
Do not rely on set iteration order for reports. Sort before emitting deterministic results. ([2][doc-2], [9][doc-9])

## 5. Dictionaries
```python
inventory = {
    "node-a": {"region": "us-east-1", "cpu": 4},
    "node-b": {"region": "us-west-2", "cpu": 8},
}
for name, info in inventory.items():
    print(name, info["region"])
print(inventory.get("node-c"))  # None
```
Use `in` to distinguish a missing key from a key mapped to `None`. Dictionary keys must be hashable; lists and dictionaries cannot be keys. ([4][doc-4])

## 6. Comprehensions
```python
nodes = [{"name": "a", "cpu": 4}, {"name": "b", "cpu": 8}]
large_nodes = [item["name"] for item in nodes if item["cpu"] >= 8]
by_name = {item["name"]: item for item in nodes}
```
**Caution:** The dictionary comprehension above silently overwrites duplicate names. Validate duplicates before indexing. Avoid dense nested comprehensions in incident tooling. ([7][doc-7])

## 7. Copying and aliasing
```python
original = {"node": {"labels": ["prod"]}}
shallow = original.copy()
shallow["node"]["labels"].append("critical")
assert original["node"]["labels"] == ["prod", "critical"]
```
A shallow copy preserves references to nested objects. Use `copy.deepcopy` only when you need independent nested structures and understand the cost. ([10][doc-10])

## 8. Sorting and determinism
```python
nodes = [{"name": "b", "cpu": 8}, {"name": "a", "cpu": 4}]
for node in sorted(nodes, key=lambda item: item["name"]):
    print(node["name"])
```
Deterministic output makes CI diffs, incident evidence and audits easier to review. ([9][doc-9])

## 9. Inventory reconciliation
A reconciliation process compares expected versus observed resources, identifies missing/unexpected entries, validates unique identifiers, and reports discrepancies. Do not automatically delete unexpected resources: reconcile with owners and approved change controls first. ([4][doc-4], [2][doc-2])

## 10. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| `KeyError` | Missing dictionary key | Validate required keys |
| `IndexError` | Invalid list position | Check bounds |
| `TypeError: unhashable type` | Mutable set/dict key | Use immutable hashable key |
| Lost duplicate entries | Dict overwrite | Detect duplicates first |
| Nondeterministic report | Unsorted set iteration | Use `sorted()` |
| Accidental nested mutation | Shallow copy | Copy nested data intentionally |
| Slow repeated membership | Linear list scans | Use set/dict for lookup |

Sources [11][doc-11]

## 11. Hands-on lab
Complete [Chapter 008 — Inventory Reconciliation Lab](labs/008-sre-inventory-reconciliation-lab.md). It uses local JSON fixtures, validates schema and duplicates, reports missing/unexpected resources, and includes ten unit tests. ([12][doc-12], [13][doc-13])

## Exercises
1. Extend the inventory comparison with an optional environment filter.
2. Compare the runtime cost of list versus set membership.
3. Explain why dict key uniqueness requires explicit duplicate detection.
4. Sort reconciliation results for stable CI output.
5. Design a safe owner-approval step before any remediation.

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [Built-in Types · set-types-set-frozenset][doc-2]
3. Python 3.12 — [Built-in Types][doc-3]
4. Python 3.12 — [Built-in Types · mapping-types-dict][doc-4]
5. Python 3.12 — [Using the Python Interpreter][doc-5]
6. Python Developer’s Guide — [Status of Python versions][doc-6]
7. Python 3.12 — [Data Structures][doc-7]
8. Python 3.12 — [Data model][doc-8]
9. Python 3.12 — [Sorting Techniques][doc-9]
10. Python 3.12 — [copy — Shallow and deep copy operations][doc-10]
11. Python 3.12 — [Built-in Exceptions][doc-11]
12. Python 3.12 — [json — JSON encoder and decoder][doc-12]
13. Python 3.12 — [unittest — Unit testing framework][doc-13]

### Additional reading for the chapter and lab

14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [py\_compile — Compile Python source files][doc-15]
16. OWASP — [Logging - OWASP Cheat Sheet Series][doc-16]
17. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-17]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html#set-types-set-frozenset
[doc-3]: https://docs.python.org/3.12/library/stdtypes.html
[doc-4]: https://docs.python.org/3.12/library/stdtypes.html#mapping-types-dict
[doc-5]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-6]: https://devguide.python.org/versions/
[doc-7]: https://docs.python.org/3.12/tutorial/datastructures.html
[doc-8]: https://docs.python.org/3.12/reference/datamodel.html
[doc-9]: https://docs.python.org/3.12/howto/sorting.html
[doc-10]: https://docs.python.org/3.12/library/copy.html
[doc-11]: https://docs.python.org/3.12/library/exceptions.html
[doc-12]: https://docs.python.org/3.12/library/json.html
[doc-13]: https://docs.python.org/3.12/library/unittest.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/py_compile.html
[doc-16]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-17]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 007](007-strings-text-processing.md) · [Part 1 directory](../README.md#part-1) · [Next · 009](009-user-input-output-formatting.md)
