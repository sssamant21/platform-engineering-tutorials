# Chapter 014 — Stacks, Queues and Deques

## Serve a waiting list

```python
from collections import deque
queue = deque(["Ana", "Bo"])
print(queue.popleft())
```

Expected output is `Ana`.

Compare pop() on a fresh queue to see last-in, first-out behavior.

A deque removes its leftmost element with popleft. ([1][doc-1])

## Serve requests and undo a change

A queue serves the earliest request first. A stack removes the latest entry first. The left end of this queue is the front of the line.

```python
# Reading club
from collections import deque

waiting = deque(["Ana", "Bo", "Cy"])
served = []
served.append(waiting.popleft())
served.append(waiting.popleft())
print(served, list(waiting))
waiting.appendleft(served.pop())
print(served, list(waiting))
```

```text
['Ana', 'Bo'] ['Cy']
['Ana'] ['Bo', 'Cy']
```

Undo returns Bo to the front because Bo was served last. Removing from an empty deque or list raises IndexError. Add a check before undoing again. Explain why removing the first item of a long list repeatedly causes more work than using popleft on a deque.

[Python reference](https://docs.python.org/3.12/library/collections.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/015-sorting-searching-algorithmic-complexity.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 90 minutes**

## Objectives
Understand LIFO and FIFO processing; choose between lists, `collections.deque`, `queue.Queue`, `LifoQueue` and `PriorityQueue`; model bounded incident backlogs; reason about fairness, ordering, retries and overload; implement a deterministic, read-only incident dispatcher.

## 1. Stacks: last in, first out (LIFO)
A stack processes the most recently added item first. It is useful for undo operations, nested traversal and rollback plans. A rollback plan must still respect dependencies and approvals.

```python
stack = ["step-1", "step-2"]
stack.append("step-3")
last = stack.pop()
assert last == "step-3"
```
List `append()` and `pop()` at the end are amortized O(1). Popping from an empty list raises `IndexError`.

The order of comprehension clauses corresponds to the order in equivalent nested loops. ([2][doc-2])

## 2. Queues: first in, first out (FIFO)
FIFO queues preserve arrival order and can help prevent starvation when all work has equal priority.

```python
from collections import deque
pending = deque(["incident-a", "incident-b"])
pending.append("incident-c")
first = pending.popleft()
assert first == "incident-a"
```
`deque.append()` and `deque.popleft()` are O(1) at their respective ends. Avoid repeated `list.pop(0)`, which shifts remaining elements and costs O(n).

## 3. Double-ended queues
```python
from collections import deque
recent = deque(maxlen=3)
for event in ("a", "b", "c", "d"):
    recent.append(event)
assert list(recent) == ["b", "c", "d"]
```
When a bounded deque is full, appending to one end discards from the opposite end. In the example, adding d removes a. An insert that would exceed maxlen raises IndexError. That behavior is useful for rolling histories but **unsafe for lossless work queues** unless eviction is explicitly intended.

A deque supports efficient operations at either end. ([1][doc-1])

## 4. Thread-safe queues
```python
from queue import Queue, Empty, Full
q = Queue(maxsize=2)
q.put_nowait("task-a")
try:
    task = q.get_nowait()
except Empty:
    task = None
else:
    # Processing is complete for this demonstration.
    q.task_done()
q.join()
```
`queue.Queue` coordinates threads and supports blocking operations, `maxsize`, `task_done()` and `join()`. A plain `deque` does not replace a full producer/consumer coordination protocol. `queue.Queue` is not a distributed durable broker.

Consumers can signal completed work with task_done. ([3][doc-3])

## 5. LIFO and priority queues
```python
from queue import LifoQueue, PriorityQueue
recovery = LifoQueue()
recovery.put("last-change")
restored = recovery.get()
assert restored == "last-change"
recovery.task_done()

alerts = PriorityQueue()
alerts.put((0, "critical"))
alerts.put((2, "informational"))
first = alerts.get()
assert first[1] == "critical"
alerts.task_done()
second = alerts.get_nowait()
assert second[1] == "informational"
alerts.task_done()
alerts.join()
```
Lower numeric priority comes out first. Use a sequence number as a tie breaker for stable ordering; otherwise equal-priority payloads may be compared or processed in an unintended order. Prioritization may starve low-priority work.

## 6. Queueing and capacity
Bounded queues provide a backpressure point. Decide what happens when capacity is reached: reject with a visible error, block with a timeout, or persist to a durable store. Do **not** silently discard incidents. Track queue depth, oldest age, enqueue rate, processing rate, rejects and dead-letter counts.

A queue slot becomes free at `get()`. The unfinished-task counter decreases at `task_done()`. Match one completion to each successful retrieval. A failed worker needs a defined retry or failure policy before acknowledging the item. A full bounded deque can discard an item from the opposite end when appending, whereas `Queue.put_nowait` raises `Full`.

## 7. Complexity
| Operation | List | deque |
|---|---:|---:|
| Append right | Amortized O(1) | O(1) |
| Pop right | Amortized O(1) | O(1) |
| Pop left | O(n) | O(1) |
| Random index | O(1) | O(n) in the middle |
| Membership | O(n) | O(n) |

For a small ordered set of incidents, a list may suffice. For FIFO dispatch, prefer a deque or thread-safe Queue depending on concurrency.

The lab drains n FIFO items in O(n) time. Its priority mode builds a heap in O(n) time, then removes n entries in O(n log n) worst-case time. Both reports store O(n) items. The sequence number preserves arrival order for equal priorities.

The smallest item in a nonempty Python 3.12 min-heap is at index zero. ([4][doc-4])

## 8. SRE incident workflow
A safe incident dispatcher validates records, enforces unique IDs, accepts only known severities, queues in arrival order, and emits a deterministic report. The accompanying lab supports FIFO and severity-priority modes. Priority mode is intentionally a **batch simulation**, not a claim of fair or durable real-time dispatch.

## 9. Safety and failure modes
- Never use a volatile in-memory queue as the only record of critical incidents.
- Do not acknowledge work as complete before durable downstream processing.
- Add retry limits, idempotency keys and dead-letter handling in production.
- Avoid unbounded queues and uncontrolled worker concurrency.
- Avoid auto-remediation without authorization.
- Redact secrets and personal data from incident summaries.
- Make shutdown and cancellation behavior explicit.

## 10. Troubleshooting
| Symptom | Cause | Mitigation |
|---|---|---|
| `IndexError` | Pop from empty list/deque | Check or catch |
| `queue.Empty` | Nonblocking read on empty queue | Handle or use timeout |
| `queue.Full` | Bounded queue at capacity | Backpressure and alert |
| `join()` never returns | Missing `task_done()` | Balance successful `get()` calls |
| Starved low-priority tasks | Strict priority ordering | Aging/fairness policy |
| Lost incidents | Silent eviction or process crash | Durable queue and acknowledgments |
| Unstable ordering | Missing tie breaker | Monotonic sequence number |

An out-of-range sequence index can raise IndexError. ([5][doc-5])

## 11. Hands-on lab
Complete [Chapter 014 — Incident Queue and Priority Dispatcher Lab](labs/014-incident-queue-priority-dispatcher-lab.md). It uses a synthetic local JSON fixture, FIFO and severity-priority dispatch, capacity validation, deterministic reports and unit tests.

## Exercises
1. Explain why `deque(maxlen=N)` is dangerous for lossless incident queues.
2. Compare FIFO with strict severity priority for a busy on-call rotation.
3. Design idempotency and durable acknowledgment requirements.
4. Add a fourth severity with a documented priority.
5. Discuss backpressure under sustained producer overload.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [collections — Container datatypes][doc-1]
2. Python 3.12 — [Data Structures][doc-2]
3. Python 3.12 — [queue — A synchronized queue class][doc-3]
4. Python 3.12 — [heapq — Heap queue algorithm][doc-4]
5. Python 3.12 — [Built-in Exceptions][doc-5]

### Additional reading for the chapter and lab

6. python/cpython — [3.12 · Objects/listobject.c][doc-6]
7. Python 3.12 — [unittest — Unit testing framework][doc-7]
8. Python 3.12 — [json — JSON encoder and decoder][doc-8]
9. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-9]
10. Python 3.12 — [py\_compile — Compile Python source files][doc-10]
11. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-11]

[doc-1]: https://docs.python.org/3.12/library/collections.html
[doc-2]: https://docs.python.org/3.12/tutorial/datastructures.html
[doc-3]: https://docs.python.org/3.12/library/queue.html
[doc-4]: https://docs.python.org/3.12/library/heapq.html
[doc-5]: https://docs.python.org/3.12/library/exceptions.html
[doc-6]: https://github.com/python/cpython/blob/3.12/Objects/listobject.c
[doc-7]: https://docs.python.org/3.12/library/unittest.html
[doc-8]: https://docs.python.org/3.12/library/json.html
[doc-9]: https://docs.python.org/3.12/library/argparse.html
[doc-10]: https://docs.python.org/3.12/library/py_compile.html
[doc-11]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 013](013-tuples-namedtuples-dataclasses-structured-records.md) · [Part 2 directory](../README.md#part-2) · [Next · 015](015-sorting-searching-algorithmic-complexity.md)
