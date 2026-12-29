# Chapter 042 — File Formats, CSV, JSON and Structured Data Processing

## Read quoted fields

```python
import csv
row = next(csv.reader(['"Lee, Ana",4']))
print(row[0], int(row[1]) + 1)
```

Expected output is `Lee, Ana 5`.

The comma inside quotes belongs to the name. Compare split(",").

The default CSV reader returns strings and respects quoted delimiters. ([1][doc-1])

## Read a loan by column name

The first line names the columns. A dictionary lets you ask for the title even if its position changes.

```python
import csv
import json

lines = ["id,title,due", 'BK-012,"Birds, Volume 1",2024-02-28']
loan = next(csv.DictReader(lines))
print(json.dumps(loan))
```

Expected output

```text
{"id": "BK-012", "title": "Birds, Volume 1", "due": "2024-02-28"}
```

The date is still text. Replace the last line with `print(loan["title"])`. Check that the comma survives. For files, open with `newline=""` so the CSV reader handles line endings.

Open CSV files with newline set to the empty string. ([1][doc-1]) The dumps function serializes a Python object to JSON text. ([2][doc-2])

[Python reference · csv](https://docs.python.org/3.12/library/csv.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/043-python-exceptions-custom-errors-resilient-failure-handling.md)

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+**

## Outcomes

Parse and validate CSV, JSON, and JSON Lines operational exports; enforce explicit schemas and metric units; normalize heterogeneous telemetry; produce deterministic, privacy-conscious reports; implement streaming input and atomic output; test data-quality failure modes.

## 1. Why formats matter in SRE/DBRE

PostgreSQL query/replication exports, Elasticsearch slow-log extracts, Kafka consumer-lag snapshots, Kubernetes events and cloud cost reports frequently arrive as CSV or JSON. Correct parsing is an operational safety control: a malformed value, unknown unit, or silently dropped row can turn an incident report into misinformation.

## 2. CSV semantics

Use `csv.DictReader` with `newline=""` and `encoding="utf-8-sig"` when accepting optional UTF-8 BOM. CSV has no intrinsic types: values arrive as strings and require explicit conversion. Check required headers, duplicates, extra columns, missing values and line counts. Never assume `split(",")` handles quoted commas.

```python
import csv
with open("telemetry.csv", newline="", encoding="utf-8-sig") as source:
    reader = csv.DictReader(source)
    for row in reader:
        print(row["service"], row["value"])
```

A spreadsheet may interpret untrusted CSV cells as formulas. CSV quoting alone does not prevent this. For spreadsheet use, import untrusted columns explicitly as text and test the target application. This lab emits JSON.

Spreadsheet software can interpret CSV cells as formulas. ([3][doc-3])

## 3. JSON and JSONL

`json.load` materializes an entire document. JSON Lines supports incremental processing of one object per line. Reject NaN/Infinity via `parse_constant`; Python's default decoder accepts them despite strict JSON forbidding them. Limit line sizes and file sizes, reject duplicate JSON keys when data integrity matters, and validate schema after parsing.

```python
def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result
```

The telemetry format requires one object per nonblank line. Its reader requests at most 4,097 characters to detect a line longer than 4,096, including its line ending. CSV can contain newlines inside quoted fields. A CSV record number can therefore differ from the physical line number. The CSV example assumes a small, trusted file and imposes no overall file limit.

json.loads decodes a JSON document into Python values. ([2][doc-2])

## 4. Schema contracts

The lab normalizes each record to:

```json
{"service":"pg-replica","kind":"postgresql_lag","unit":"seconds","value":45}
```

Required keys must match exactly. Numeric values must be finite, nonnegative and not booleans. Valid kinds/units are PostgreSQL lag in seconds, Elasticsearch latency in milliseconds and Kafka lag in messages. Synthetic warning/critical thresholds are not universal SLO recommendations.

## 5. Data quality gates

- **Completeness:** reject missing columns, fields and empty required values.
- **Uniqueness:** reject duplicate JSON object keys; allow repeated telemetry samples by design.
- **Validity:** reject unknown metrics, units, NaN, infinity, negative values and malformed rows.
- **Consistency:** normalize CSV strings and JSON numeric types to one canonical model.
- **Freshness:** real systems must verify observation timestamps and sampling gaps; the lab uses untimestamped synthetic records.
- **Volume:** cap record sizes and output preview; do not load an entire export unnecessarily.

## 6. Architecture

```text
CSV / JSONL / bounded JSON
        |
   strict decoder
        |
   schema validation
        |
 normalized Observation
        |
 one-pass severity counters
        |
 deterministic JSON report
```

A format adapter yields observations. A common classifier and report builder make behavior independent of input encoding.

## 7. Operational scenarios

| Input | Example | Risk |
|---|---|---|
| CSV | PostgreSQL replication export | Quoted values and missing columns |
| JSONL | Elasticsearch latency events | Corrupt line halfway through |
| JSON array | Kafka lag snapshot | Oversized document and duplicate keys |
| Mixed source | Daily datastore inventory | Unit mismatch |
| Spreadsheet CSV | Incident evidence | Formula injection on export |

Kafka exposes consumer lag metrics for monitoring. ([4][doc-4]) PostgreSQL reports backend state and waits through pg_stat_activity. ([5][doc-5])

Additional replicas may increase search throughput depending on available resources. ([6][doc-6])

## 8. Troubleshooting

| Symptom | Likely cause | Mitigation |
|---|---|---|
| Unexpected column count | Quoting or delimiter issue | Use `csv.DictReader`, reject extras |
| Invalid numeric value | Empty, NaN, bool, negative | Strict conversion |
| Silent JSON overwrite | Duplicate key | `object_pairs_hook` rejection |
| Wrong severity | Incorrect unit | Enforce kind/unit contract |
| Memory growth | Full-file materialization | Prefer JSONL or CSV streaming |
| Encoding failure | BOM or non-UTF-8 | Specify encoding; reject invalid bytes |
| Truncated report | Output written before validation | Complete validation before publishing |
| Sensitive fields leak | Unreviewed schema | Allowlist fields only |

DictReader uses the first row for field names when none are supplied. ([1][doc-1])

## 9. Production runbooks

**Schema drift:** halt report publication, identify safe row/line number, compare producer contract, fix parser or upstream data, replay sanitized fixture.

**Data quality incident:** preserve counts and rejected reasons without sensitive payloads; determine whether a bad sample is isolated or systematic; do not silently skip bad records.

**Memory pressure:** inspect eager parsing and retained rows; use JSONL/CSV streaming, line-size limits, capped preview and bounded counters.

**CSV formula risk:** ensure any future CSV export applies a reviewed spreadsheet-cell escaping policy, and test with leading `=`, `+`, `-`, `@` values.

**Release:** run tests, review schema version, sample representative sanitized exports, pin dependency versions, and verify rollback.

## 10. Hands-on lab

[Chapter 042 — Structured SRE/DBRE Telemetry Ingestion Lab](labs/042-structured-sre-dbre-telemetry-ingestion-lab.md) provides executable Python, CSV/JSON/JSONL fixtures, automated tests, failure injection, CLI and production runbooks.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [csv — CSV File Reading and Writing][doc-1]
2. Python 3.12 — [json — JSON encoder and decoder][doc-2]
3. OWASP — [CSV Injection][doc-3]
4. Apache Kafka 4.1 — [Monitoring][doc-4]
5. PostgreSQL current — [The Cumulative Statistics System][doc-5]
6. Elastic — [Tune Elasticsearch for search speed][doc-6]

### Additional reading for the chapter and lab

7. Kubernetes — [Pod Lifecycle][doc-7]
8. Python 3.12 — [codecs — Codec registry and base classes][doc-8]
9. RFC Editor — [RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format][doc-9]
10. Python 3.12 — [io — Core tools for working with streams][doc-10]
11. Python 3.12 — [math — Mathematical functions][doc-11]
12. Python 3.12 — [Built-in Exceptions][doc-12]
13. Python 3.12 — [unittest — Unit testing framework][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [sys — System-specific parameters and functions][doc-15]
16. Python 3.12 — [venv — Creation of virtual environments][doc-16]
17. Python 3.12 — [py\_compile — Compile Python source files][doc-17]

[doc-1]: https://docs.python.org/3.12/library/csv.html
[doc-2]: https://docs.python.org/3.12/library/json.html
[doc-3]: https://owasp.org/www-community/attacks/CSV_Injection
[doc-4]: https://kafka.apache.org/41/operations/monitoring/
[doc-5]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-6]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-7]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-8]: https://docs.python.org/3.12/library/codecs.html
[doc-9]: https://www.rfc-editor.org/rfc/rfc8259
[doc-10]: https://docs.python.org/3.12/library/io.html
[doc-11]: https://docs.python.org/3.12/library/math.html
[doc-12]: https://docs.python.org/3.12/library/exceptions.html
[doc-13]: https://docs.python.org/3.12/library/unittest.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/sys.html
[doc-16]: https://docs.python.org/3.12/library/venv.html
[doc-17]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 041](041-files-paths-filesystem-operations.md) · [Part 5 directory](../README.md#part-5) · [Next · 043](043-python-exceptions-custom-errors-resilient-failure-handling.md)
