# Chapter 016 — Recursion, Iteration and Recursive Data Structures

## Sum nested lists

Read `def total(x)` as “define a function named total that takes one input.” The word `return` sends a result back to the caller. For a list, this function asks for the total of each smaller part. For a number it returns that number directly. Trace `[2, 3]` first, then add 1.

```python
def total(x):
    if isinstance(x, list):
        return sum(total(v) for v in x)
    return x

print(total([1, [2, 3]]))
```

Expected output is `6`.

Numbers end the recursion. Test an empty list and explain why deeply nested inputs need care.

isinstance tests whether an object belongs to a specified type or one of its subclasses. ([1][doc-1]) The recursion limit protects the interpreter stack from excessive recursion. ([2][doc-2])

## Visit nested shelves

A shelf contains titles or smaller shelves. A string ends the search along that branch. An empty shelf contributes no titles. Only use lists and strings in this small, acyclic example.

```python
# Reading club
shelf = ["Atlas", ["Poems", ["Stories"]], []]

def count_books(item):
    if isinstance(item, str):
        return 1
    total = 0
    for child in item:
        total += count_books(child)
    return total

pending = [shelf]
count = 0
while pending:
    item = pending.pop()
    if isinstance(item, str):
        count += 1
    else:
        pending.extend(reversed(item))

print(count_books(shelf))
print(count)
```

```text
3
3
```

The outer shelf contributes 1 + 2 + 0. Each recursive call waits for its children to return. The loop stores unfinished work in a list. Reversing the children places the leftmost one on top of the stack.

Both visit each item once. With n items and h levels, recursion uses O(h) active calls. The explicit stack can hold O(n) pending items on a wide shelf. Try a single title, then an empty list. Expect 1 and 0. Never put a shelf inside itself.

The order of comprehension clauses corresponds to the order in equivalent nested loops. ([3][doc-3])

[Python reference](https://docs.python.org/3.12/library/sys.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/017-hashing-lookup-tables-deduplication.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 90–120 minutes**

## Learning outcomes
Explain recursion and base cases, compare recursive and iterative depth-first traversal, use explicit stacks and breadth-first queues, reason about complexity and recursion limits, validate nested JSON trees, and build a safe read-only SRE configuration-tree analyzer.

## 1. Recursion and base cases
A recursive function calls itself on a smaller subproblem and must reach a base case.

```python
def factorial(n: int) -> int:
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("n must be a nonnegative integer")
    if n <= 1:
        return 1
    return n * factorial(n - 1)
```

There are O(n) calls and multiplications with O(n) active frames at peak. Large factorials require growing integers, so multiplication cost and storage per value are not constant. Python does not guarantee tail-call optimization; deeply nested input can raise `RecursionError`.

An if statement runs the first suite whose condition is true. ([4][doc-4])

## 2. Iteration as an alternative
```python
def factorial_iterative(n: int) -> int:
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("n must be a nonnegative integer")
    result = 1
    for value in range(2, n + 1):
        result *= value
    return result
```
This version avoids recursive stack growth. Prefer iterative algorithms when input depth is untrusted or potentially large.

The range type represents an integer sequence. ([1][doc-1])

## 3. Trees as operational models
A service-dependency or configuration hierarchy can be modeled as nested nodes:
```json
{
  "name": "platform",
  "children": [
    {"name": "api", "children": []},
    {"name": "data", "children": [
      {"name": "postgres", "children": []},
      {"name": "redis", "children": []}
    ]}
  ]
}
```
A tree has one root and each non-root node has one parent. Arbitrary service dependency graphs can have shared nodes and cycles; do not treat all dependency graphs as trees.

PostgreSQL reports backend state and waits through pg_stat_activity. ([5][doc-5])

## 4. Recursive depth-first traversal
```python
def names_recursive(node: dict) -> list[str]:
    result = [node["name"]]
    for child in node["children"]:
        result.extend(names_recursive(child))
    return result
```
This form copies child results into each ancestor. On a chain of V nodes it copies 1 + 2 + … + (V − 1) references, taking quadratic time. The iterative version below appends each name once. Both examples assume trusted, acyclic input. For untrusted data, validate types and depth and avoid recursion on very deep trees.

## 5. Iterative depth-first traversal
```python
def names_iterative(root: dict) -> list[str]:
    stack = [root]
    result = []
    while stack:
        node = stack.pop()
        result.append(node["name"])
        stack.extend(reversed(node["children"]))
    return result
```
Reversing children preserves left-to-right pre-order traversal with a LIFO stack. Time complexity is O(V) for V tree nodes; the explicit stack uses O(1 + height × maximum branching factor) in the worst case, bounded by O(V).

Appending adds an item to the end of a list. ([3][doc-3])

## 6. Breadth-first traversal
```python
from collections import deque

def names_bfs(root: dict) -> list[str]:
    pending = deque([root])
    result = []
    while pending:
        node = pending.popleft()
        result.append(node["name"])
        pending.extend(node["children"])
    return result
```
BFS visits nodes level by level and may retain an entire wide level in memory.

Breadth-first traversal enqueues and removes each tree node once. With a deque this costs O(V) time and O(w) auxiliary queue space for maximum level width w, excluding the O(V) result list. During a level transition the queue can contain parts of two levels. These tree examples assume no cycles or shared subtrees.

A deque removes its leftmost element with popleft. ([6][doc-6])

## 7. Depth, node count and leaf count
The lab also builds full paths. If P counts the characters in all paths, traversal and path construction take O(V + P) time and the report uses O(V + P) space for bounded-size node labels. Even with one-character labels a chain can produce quadratic output. JSON decoding occurs before traversal budgets apply.

Depth is measured from root depth 0. A leaf has no children. Define these terms explicitly in reports: maximum depth 2 means the deepest node is two edges below the root.

## 8. Operational safety
- Use a node-count and maximum-depth budget to reject unexpectedly large inputs.
- Validate every node's schema, including child types and required fields.
- Never run shell commands or perform remediation from tree labels.
- Keep output order deterministic.
- Do not assume that static dependency inventory reflects current production state.
- Never raise Python's global recursion limit just to accommodate untrusted data.

## 9. Failure scenarios
| Symptom | Cause | Mitigation |
|---|---|---|
| `RecursionError` | Excessive recursive depth | Iterative traversal and depth budget |
| `KeyError` | Missing name/children | Schema validation |
| `TypeError` | Child not a mapping | Validate node types |
| Excess memory | Very broad tree | Node limit and streaming strategy |
| Unexpected order | Stack child order reversed | Push children in reverse |
| Duplicate labels | Names not unique globally | Use path-based identities |
| Infinite traversal in graphs | Cyclic references | Track visited identities for graph inputs |

A missing mapping key can raise KeyError. ([7][doc-7])

## 10. Hands-on lab
[Chapter 016 — SRE Configuration Tree Analyzer Lab](labs/016-configuration-tree-analyzer-lab.md) provides a complete Python CLI using iterative DFS, validated JSON tree input, maximum depth and node limits, deterministic summaries, automated tests and failure injection.

## 11. Exercises
1. Run the supplied BFS and DFS on a root with two children and a grandchild under the first child. Predict which traversal reaches the grandchild first.
2. Explain why a repeated service name is not necessarily a duplicate identity.
3. Analyze time and space for a chain versus a wide tree.
4. Add a search function that returns all paths matching a label.
5. Explain why cycles require graph-aware traversal.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [sys — System-specific parameters and functions][doc-2]
3. Python 3.12 — [Data Structures][doc-3]
4. Python 3.12 — [Compound statements][doc-4]
5. PostgreSQL current — [The Cumulative Statistics System][doc-5]
6. Python 3.12 — [collections — Container datatypes][doc-6]
7. Python 3.12 — [Built-in Exceptions][doc-7]

### Additional reading for the chapter and lab

8. Python 3.12 — [Expressions][doc-8]
9. Python 3.12 — [json — JSON encoder and decoder][doc-9]
10. Redis — [INFO][doc-10]
11. python/cpython — [3.12 · Objects/listobject.c][doc-11]
12. Python 3.12 — [Built-in Types][doc-12]
13. Python 3.12 — [unittest — Unit testing framework][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [py\_compile — Compile Python source files][doc-15]
16. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-16]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/library/sys.html
[doc-3]: https://docs.python.org/3.12/tutorial/datastructures.html
[doc-4]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-5]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-6]: https://docs.python.org/3.12/library/collections.html
[doc-7]: https://docs.python.org/3.12/library/exceptions.html
[doc-8]: https://docs.python.org/3.12/reference/expressions.html
[doc-9]: https://docs.python.org/3.12/library/json.html
[doc-10]: https://redis.io/docs/latest/commands/info/
[doc-11]: https://github.com/python/cpython/blob/3.12/Objects/listobject.c
[doc-12]: https://docs.python.org/3.12/library/stdtypes.html
[doc-13]: https://docs.python.org/3.12/library/unittest.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/py_compile.html
[doc-16]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 015](015-sorting-searching-algorithmic-complexity.md) · [Part 2 directory](../README.md#part-2) · [Next · 017](017-hashing-lookup-tables-deduplication.md)
