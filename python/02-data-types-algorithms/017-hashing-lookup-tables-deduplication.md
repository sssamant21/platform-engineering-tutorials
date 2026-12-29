# Chapter 017 — Hashing, Lookup Tables and Deduplication

## Remove repeats in order

```python
print(list(dict.fromkeys(["a", "b", "a"])))
```

Expected output is `['a', 'b']`.

Dictionary keys are unique and preserve insertion order. Try a repeated tuple.

Dictionaries retain key insertion order. ([1][doc-1])

## Tell a repeated request from a new one

The same book can be requested by two readers. Choose the pair of reader and title as the identity for this batch. A set answers whether the pair has appeared. A list preserves the order of the first requests.

```python
# Reading club
requests = [("Ana", "Atlas"), ("Bo", "Atlas"), ("Ana", "Atlas")]
seen = set()
accepted = []
for request in requests:
    if request not in seen:
        seen.add(request)
        accepted.append(request)
print(accepted)
print(len(requests) - len(accepted))
```

```text
[('Ana', 'Atlas'), ('Bo', 'Atlas')]
1
```

The pair is a tuple of hashable strings. Python uses hashes to narrow the search and equality to distinguish keys. A shared hash alone cannot establish that two requests are equal. With bounded key lengths the loop takes O(n) expected time and O(u) extra space for u unique requests. Add another title for Ana and predict the new list.

A tuple can serve as a dictionary key if all its elements are hashable. ([1][doc-1])

[Python reference](https://docs.python.org/3.12/glossary.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/018-iterators-generators-lazy-data-processing.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 90–120 minutes**

## Outcomes
Explain hashing, equality and collision handling; use sets and dictionaries for efficient lookups; distinguish Python's process-dependent `hash()` from stable cryptographic digests; choose deduplication keys and retention windows; and build a safe, deterministic SRE event deduplication tool.

## 1. What hashing does
A hash function maps a key to an integer used by hash tables. Python dictionaries and sets provide average-case O(1) insertion, membership and lookup, with possible worst-case degradation under adversarial collisions. Equal keys must have equal hashes; unequal keys may share a hash.

```python
owners = {"api": "platform", "db": "data"}
assert owners["api"] == "platform"
assert "cache" not in owners
seen = {"INC-001", "INC-002"}
assert "INC-001" in seen
```

## 2. Hashable keys and equality
Immutable strings, integers and tuples of hashable values can be dictionary keys. Lists and dictionaries cannot.

```python
key = ("prod", "api")
index = {key: {"replicas": 3}}
```

With default equality and frozen=True, the generated hash requires hashable values for all fields included in that hash. Do not mutate fields that participate in equality or hashing while objects are used as keys.

## 3. Collisions and complexity
Python manages collisions internally; do not assume unique hashes. Lookup is generally O(1) average but can degrade toward O(n) in pathological cases. Hash-table indexes consume additional O(n) memory.

CPython 3.12 implements dictionaries with a hash table. ([2][doc-2]) CPython 3.12 uses hash-based lookup for sets. ([3][doc-3])

## 4. Why `hash()` is not a durable ID
`hash("example")` is not stable across all interpreter runs or machines due to randomized hashing and implementation differences. Do not store it as an event fingerprint. Use an explicit canonical identity or, when needed, a digest such as SHA-256 of canonical serialized data.

```python
import hashlib
import json
payload = {"service": "api", "event": "timeout"}
canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

A digest is not a substitute for deciding which fields define event identity. Cryptographic hashes have theoretical collisions, and a digest alone does not establish authenticity.

The serialization example makes string-key order predictable for this simple payload. It does not define a universal canonical JSON format. Agree on field types, text normalization, numeric representation and encoding when independent systems need matching identifiers.

The sort_keys option sorts dictionary keys in JSON output. ([4][doc-4]) hashlib provides SHA-256 digests. ([5][doc-5])

## 5. Event identity versus occurrence
Two alerts may have the same service and signature but represent separate occurrences. Deduplication policy must define scope and window. For this lab, identity is the tuple `(environment, service, signature)` and duplicates are collapsed **within one input batch**. This is not temporal suppression, persistent deduplication or delivery assurance.

## 6. First-seen versus last-seen policy
```python
events = [("api", "timeout"), ("db", "slow"), ("api", "timeout")]
seen = set()
unique = []
for event in events:
    if event not in seen:
        seen.add(event)
        unique.append(event)
```
This preserves first occurrence order. For counts, use a dictionary indexed by the same key. Always document whether the first, last or most severe occurrence wins.

The append method adds one item at the end of a list. ([1][doc-1])

## 7. Common mistakes
- Deduplicating on message text alone may merge unrelated incidents.
- Including timestamps in the key may prevent any deduplication.
- Dropping duplicates without counts destroys useful frequency evidence.
- Unbounded `seen` sets cause memory growth.
- Python's `hash()` is unsuitable for persisted fingerprints.
- Normalization (case folding, trimming) must follow a documented identifier policy.
- Deduplication must not silently acknowledge or delete production alerts.

## 8. Production SRE considerations
For event streams, define a time window, key schema/version, eviction policy, durable storage, concurrency semantics, replay handling, auditability and metrics for suppressed occurrences. For Kafka or other brokers, deduplication is distinct from exactly-once processing guarantees and must account for retries and replays. ()

## 9. Complexity
Counting n events by u unique identities takes O(n) expected time and O(u) space for bounded-size keys. Sorting the keys adds O(u log u). The lab also validates all IDs and retains each occurrence. Sorting IDs within groups adds up to O(n log n) time in the worst case. The lab uses O(n) space even when every event falls into one group.

## 10. Lab
[Chapter 017 — SRE Event Deduplication Lab](labs/017-sre-event-deduplication-lab.md) provides a full JSON CLI, strict validation, composite-key deduplication, counts, deterministic reports, 16 unit tests and failure injection.

## 11. Troubleshooting
| Problem | Cause | Fix |
|---|---|---|
| `TypeError: unhashable type` | Mutable key | Use tuple of validated strings |
| Duplicate not detected | Inconsistent key normalization | Establish policy |
| Unrelated events merged | Key too broad | Include environment/service/signature |
| Huge memory use | Unbounded identity index | Add bounded windows/eviction |
| Unstable output | Unsorted set/dict-derived keys | Sort report |
| Different fingerprint across runs | Using `hash()` | Use canonical SHA-256 if persistent digest needed |

A tuple is an immutable sequence that can still refer to mutable objects. ([1][doc-1]) TypeError can indicate an operation on an inappropriate type. ([6][doc-6])

## Exercises
1. Compare first-seen and last-seen policies.
2. Add a count threshold for noisy event groups.
3. Design a time-windowed policy without dropping critical alerts.
4. Explain hash collision versus duplicate event identity.
5. Describe safe Kafka replay and idempotency behavior.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. python/cpython — [3.12 · Objects/dictobject.c][doc-2]
3. python/cpython — [3.12 · Objects/setobject.c][doc-3]
4. Python 3.12 — [json — JSON encoder and decoder][doc-4]
5. Python 3.12 — [hashlib — Secure hashes and message digests][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [Data model][doc-7]
8. Python 3.12 — [Built-in Functions][doc-8]
9. Python 3.12 — [dataclasses — Data Classes][doc-9]
10. Python 3.12 — [Sorting Techniques][doc-10]
11. Apache Kafka 4.1 — [Design][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-13]
14. Python 3.12 — [py\_compile — Compile Python source files][doc-14]
15. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-15]
16. Python 3.12 — [Glossary][doc-16]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://github.com/python/cpython/blob/3.12/Objects/dictobject.c
[doc-3]: https://github.com/python/cpython/blob/3.12/Objects/setobject.c
[doc-4]: https://docs.python.org/3.12/library/json.html
[doc-5]: https://docs.python.org/3.12/library/hashlib.html
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://docs.python.org/3.12/reference/datamodel.html
[doc-8]: https://docs.python.org/3.12/library/functions.html
[doc-9]: https://docs.python.org/3.12/library/dataclasses.html
[doc-10]: https://docs.python.org/3.12/howto/sorting.html
[doc-11]: https://kafka.apache.org/41/design/design/
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/argparse.html
[doc-14]: https://docs.python.org/3.12/library/py_compile.html
[doc-15]: https://docs.python.org/3.12/library/pathlib.html
[doc-16]: https://docs.python.org/3.12/glossary.html

---

[Previous · 016](016-recursion-iteration-recursive-data-structures.md) · [Part 2 directory](../README.md#part-2) · [Next · 018](018-iterators-generators-lazy-data-processing.md)
