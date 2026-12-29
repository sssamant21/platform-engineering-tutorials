# Chapter 020 — Reading Club Project — Collections and Algorithms

## Summarize a poll

A Counter maps items to their frequencies. The call to `most_common(1)` selects one item and its count.

```python
from collections import Counter
votes = ["Red", " blue", "red"]
counts = Counter(v.strip().casefold() for v in votes)
print(counts.most_common(1))
```

Expected output is `[('red', 2)]`.

Normalize before counting. Extend the report to show all tied winners and ignore blank votes.

Counter stores elements as keys and their counts as values. ([1][doc-1])

## Project — Choose the next club book

Each reader has one vote. Keep the first valid vote from a reader, skip blank fields and count later votes from that reader as repeats. Ignore differences in capitalization and surrounding spaces. Report every tied winner in Python’s default string order after case folding. This compares Unicode code points and may differ from the order in a local dictionary.

Save the program as `club.py` and run `python club.py`. Each input row must be a pair of strings.

```python
# Reading club
from collections import Counter

def summarize(rows):
    seen = set()
    counts = Counter()
    blank = repeated = 0
    for reader, title in rows:
        reader = reader.strip().casefold()
        title = title.strip().casefold()
        if not reader or not title:
            blank += 1
            continue
        if reader in seen:
            repeated += 1
            continue
        seen.add(reader)
        counts[title] += 1

    best = max(counts.values(), default=0)
    winners = sorted(title for title, n in counts.items() if n == best)
    return winners, best, blank, repeated

votes = [
    ("Ana", " Atlas "), ("Bo", "Poems"), ("ana", "Stories"),
    ("Cy", " "), ("Cy", "ATLAS"), ("Dee", "poems"),
]
print(summarize(iter(votes)))
```

```text
(['atlas', 'poems'], 2, 1, 1)
```

Read the result as winners, votes per winner, blank rows and repeated votes. Ana's second vote is ignored. Cy's blank vote leaves Cy eligible to vote later. The first example in this chapter used most_common(1), which returns just one result in a tie.


### Check the rules

Replace the votes list with each input and compare the returned tuple.

| Votes | Expected result |
|---|---|
| `[]` | `([], 0, 0, 0)` |
| `[("A", " ")]` | `([], 0, 1, 0)` |
| `[("A", "X"), ("a", "Y")]` | `(["x"], 1, 0, 1)` |
| `[("A", "Y"), ("B", "X")]` | `(["x", "y"], 1, 0, 0)` |
| `[("A", "X"), ("B", "x")]` | `(["x"], 2, 0, 0)` |

For n rows, r distinct accepted readers, b distinct accepted books and t tied winners, the expected running time is O(n + b + t log t) and the extra storage is O(r + b). These bounds assume short strings of bounded length. The loop accepts a one-pass iterator, but the set and counter grow as new names appear.

Try changing the rule to allow one vote per reader per book. Which key needs to change? Explain why using a display name as a reader ID could merge two different people.

The most_common method orders elements by count. ([1][doc-1]) A set holds distinct hashable objects and supports membership tests. ([2][doc-2])

[Python reference](https://docs.python.org/3.12/library/json.html) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/021-functions-reusable-interfaces-parameters-returns-contracts.md)

## Optional engineering extension — Telemetry analyzer

**Part 02 — Data Types, Collections and Algorithms | Python 3.10+ | 2–3 hours**

## Capstone mission
Build an offline, read-only telemetry analyzer for synthetic SRE events. Combine the previous chapters into a single reproducible workflow: validated records, tuple identities, dictionaries and sets, lazy JSONL parsing, deques for sliding windows, frequency maps, stable sorting, and deterministic JSON output.

**Safety:** No Kubernetes, cloud, database, paging, or network access. Never put secrets or patient data in fixtures.

json.loads decodes a JSON document into Python values. ([3][doc-3])

## Architecture

```text
local synthetic JSONL
        |
        v
  line-by-line iterator
        |
        v
 strict schema validator ----> line-numbered fail-closed error
        |
        v
 streaming aggregation
   |          |          |
   v          v          v
Counter     set/tuple   deque per service
severity    identity    rolling error window
   |          |          |
   +----------+----------+
              |
              v
 deterministic sorted report
              |
              v
 stdout JSON (only after full validation)
```

The is operator tests object identity. ([4][doc-4]) A deque supports efficient operations at either end. ([1][doc-1])

## Functional requirements
1. Parse one JSON object per nonblank line using a generator, without `readlines()` or materializing all events.
2. Require `timestamp`, `environment`, `service`, `severity`, `latency_ms`, and `is_error`.
3. Reject booleans in numeric fields, negative/non-finite numbers, unknown severities, malformed JSON, out-of-order timestamps and unexpected fields.
4. Use `(environment, service)` as the composite service identity; reject excessive identity cardinality.
5. Count total events and severity frequencies; compute per-service maximum latency and slow-event count.
6. Use a trailing inclusive time window `[t - window_seconds, t]` to calculate error rates.
7. Report rolling windows **as of each service's last event**, not as a synchronized global snapshot.
8. Generate stable ordering by environment then service; do not emit a success report if any line fails.
9. Limit the combined retained event count across all service windows and the byte length of each physical line. Reject overflow. A quiet service retains its last window until its next event.
10. Include automated tests, failure injection, and a production-readiness discussion.

Setting allow_nan to false rejects non-finite floats during serialization. ([3][doc-3])

## Data structures and why they fit

| Requirement | Structure | Reason |
|---|---|---|
| JSONL traversal | generator | Lazy, one record at a time |
| Composite service identity | tuple | Hashable and unambiguous |
| Group summaries | dict | Average O(1) lookup |
| Unique identities | set / dict keys | Detect cardinality growth |
| Severity totals | Counter | Compact frequency map |
| Sliding error window | deque | O(1) append and left eviction |
| Final ranking | sorted list | Deterministic O(k log k) output |

Assume bounded record and numeric sizes and ordinary hash behavior. For n records, k unique services, and maximum retained window occupancy w across services, expected processing is O(n), final sorting O(k log k), and auxiliary memory O(k + w). Window duration does not by itself cap memory: a burst can contain many events. The lab enforces a configurable event-capacity limit.

## Algorithm: streaming event-time window
For each event in nondecreasing timestamp order:
1. Validate the event and its timestamp.
2. Find the per-service bucket using its composite key.
3. Append the event's timestamp and error flag to that service's deque.
4. Evict entries strictly older than `timestamp - window_seconds`.
5. Update the rolling error count and derive error rate from current deque length.
6. Update cumulative severity counts, slow counts and maximum latency.

Each event enters and leaves its deque at most once. A record exactly on the left boundary remains in the window.

## Operational interpretation
- **Slow event:** `latency_ms >= slow_threshold_ms`.
- **Rolling error rate:** errors / events in the service's current window.
- **Candidate alert:** window sample count >= `min_samples` and error rate >= `alert_rate`.
- **Freshness:** each service's report is anchored to its last observed timestamp. A stale service must not be interpreted as healthy.
- **Percentiles:** not calculated in this streaming capstone; exact ranks can be obtained by sorting retained samples or using exact frequency counts over a bounded domain. Common streaming quantile sketches approximate ranks and have an error bound that depends on the algorithm.
- **No actual paging:** `would_alert` is a simulation flag.

## Production SRE/DBRE scenarios
- Compare synthetic Elasticsearch timeout and latency bursts by cluster service.
- Summarize exported Kubernetes warning/error events by namespace-equivalent environment.
- Review PostgreSQL query error/latency events from sanitized fixtures.
- Detect repeated Kafka consumer errors in an offline incident exercise.
- Generate a deterministic artifact for incident review without touching production.

Additional replicas may increase search throughput depending on available resources. ([5][doc-5])

## Failure modes and troubleshooting

| Symptom | Root cause | Safe response |
|---|---|---|
| Wrong window count | Boundary or eviction error | Assert inclusive boundary with tests |
| Negative/NaN latency accepted | Weak validation | Reject non-finite and boolean numeric values |
| Memory growth | Unbounded labels or event bursts | Enforce identity and window-event caps |
| Silent partial report | Output emitted during iteration | Emit only after successful completion |
| Out-of-order events | Event-time skew | Reject; design explicit lateness buffering later |
| Inconsistent results | Nondeterministic dict/set traversal | Sort report by composite identity |
| Stale rate appears current | Per-service last-event anchoring | Add freshness policy for production |
| Duplicate data | Replayed events | Define event IDs and idempotency separately |
| Sensitive output | Raw production logs | Use sanitized synthetic data |

## Operational acceptance
- All input-validation tests pass.
- Fixture output matches documented counts and rates.
- Repeated runs produce byte-identical JSON output.
- Malformed input exits nonzero without a success JSON document.
- No network, infrastructure mutation or alert delivery.
- Document remaining gaps: durable ingestion, idempotency, late events, common-time windows, telemetry sampling, alert policy, retention and observability.

## Hands-on implementation
Follow the complete [Chapter 020 — SRE Telemetry Analyzer Capstone Lab](labs/020-sre-telemetry-analyzer-capstone-lab.md), which includes a fixture, full executable Python source, unit tests, commands, expected results, failure injection, and acceptance checklist.

## Part 02 review questions
1. Why are tuple composite keys safer than service name alone?
2. How does a deque reduce repeated work in rolling windows?
3. When does streaming aggregation still grow without bound?
4. Why is `hash()` not a durable event fingerprint?
5. What is the distinction between a batch-local simulated alert and a production SLO alert?
6. How would you incorporate late events without changing prior reports silently?

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [collections — Container datatypes][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Python 3.12 — [json — JSON encoder and decoder][doc-3]
4. Python 3.12 — [Expressions][doc-4]
5. Elastic — [Tune Elasticsearch for search speed][doc-5]

### Additional reading for the chapter and lab

6. Python 3.12 — [Sorting Techniques][doc-6]
7. Python 3.12 — [fractions — Rational numbers][doc-7]
8. Python 3.12 — [statistics — Mathematical statistics functions][doc-8]
9. Google SRE — [Google SRE - Defining slo: service level objective meaning][doc-9]
10. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-10]
11. Apache Kafka 4.1 — [Design][doc-11]
12. Kubernetes — [Namespaces][doc-12]
13. Python 3.12 — [Built-in Exceptions][doc-13]
14. Python 3.12 — [unittest — Unit testing framework][doc-14]
15. JSON Lines — [JSON Lines][doc-15]
16. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-16]
17. Python 3.12 — [py\_compile — Compile Python source files][doc-17]
18. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-18]

[doc-1]: https://docs.python.org/3.12/library/collections.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.python.org/3.12/library/json.html
[doc-4]: https://docs.python.org/3.12/reference/expressions.html
[doc-5]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-6]: https://docs.python.org/3.12/howto/sorting.html
[doc-7]: https://docs.python.org/3.12/library/fractions.html
[doc-8]: https://docs.python.org/3.12/library/statistics.html
[doc-9]: https://sre.google/sre-book/service-level-objectives/
[doc-10]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-11]: https://kafka.apache.org/41/design/design/
[doc-12]: https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/
[doc-13]: https://docs.python.org/3.12/library/exceptions.html
[doc-14]: https://docs.python.org/3.12/library/unittest.html
[doc-15]: https://jsonlines.org/
[doc-16]: https://docs.python.org/3.12/library/argparse.html
[doc-17]: https://docs.python.org/3.12/library/py_compile.html
[doc-18]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 019](019-two-pointers-sliding-windows-frequency-maps.md) · [Part 2 directory](../README.md#part-2) · [Next · 021](../03-functions-modules-packages/021-functions-reusable-interfaces-parameters-returns-contracts.md)
