# Chapter 049 — Python Serialization, Data Validation and Configuration Integration

## Check a record

```python
import json
record = json.loads('{"pages": 12}')
n = record.get("pages")
print(type(n) is int and n >= 0)
```

Expected output is `True`.

Try true in the JSON. A Boolean is an int subclass but is inappropriate here.

json.loads decodes a JSON document into Python values. ([1][doc-1])

## Save a date as JSON text

JSON has no date type. Agree on a string format and restore the date when reading the record.

```python
from datetime import date
import json

due = date(2024, 2, 29)
text = json.dumps({"due": due.isoformat()})
record = json.loads(text)
print(text)
print(date.fromisoformat(record["due"]) == due)
```

Expected output

```text
{"due": "2024-02-29"}
True
```

Try replacing the date in the decoded dictionary with `"2024-02-31"` before conversion. The text fits in JSON but the calendar rejects it.

The date.fromisoformat method parses supported ISO calendar dates. ([2][doc-2])

[Python reference · json](https://docs.python.org/3.12/library/json.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/050-files-exceptions-logging-configuration-production-capstone.md)

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+ | 5–7 hours**

## Learning outcomes
Design a versioned JSON data contract, serialize deterministically, parse untrusted files with size and encoding limits, reject duplicate keys and nonfinite numbers, validate configuration and telemetry schemas, avoid secret leakage, and test safe SRE/DBRE reporting.

## 1. Serialization versus validation
Serialization converts in-memory values into a transport/storage representation. Deserialization recreates values from that representation. Neither proves the input is safe or semantically correct. A syntactically valid JSON document can contain wrong field names, unexpected types, invalid units, or excessive resource demands.

Prefer explicit allowlisted schemas and reject unknown fields. In production, use a schema registry or validated JSON Schema/Pydantic contracts when the dependency and governance model permit them. The lab intentionally uses only the Python standard library.

## 2. JSON formats and canonical output
`json.dumps(..., sort_keys=True, separators=(',', ':'), allow_nan=False)` produces deterministic compact JSON for the same Python values. A SHA-256 digest detects accidental changes to those bytes, **not authenticity**. It is not a signature or a replacement for HMAC or a digital signature.

JSON object key order is not semantically meaningful. A production canonicalization standard is needed for cross-language cryptographic interoperability. Python float formatting and schema evolution must be considered before using canonical bytes as a protocol.

JSON canonicalization produces a deterministic representation. ([3][doc-3]) The sort_keys option sorts dictionary keys in JSON output. ([1][doc-1])

hashlib provides SHA-256 digests. ([4][doc-4])

## 3. Safe deserialization
The lab rejects duplicate object keys with `object_pairs_hook`, rejects `NaN`/`Infinity` with `parse_constant`, limits files to 64 KiB, enforces UTF-8, rejects symlink inputs, and checks the root shape. It does not claim protection against all adversarial filesystem races or arbitrary JSON nesting complexity. For hostile inputs, add bounded depth, isolation and resource limits.

Never use `pickle` on untrusted data: deserializing a malicious pickle can execute code. Do not treat YAML or other permissive formats as safe without appropriate safe loaders and schema checks.

Unpickling untrusted data can execute arbitrary code. ([5][doc-5]) Setting allow_nan to false rejects non-finite floats during serialization. ([1][doc-1])

## 4. Schema contracts
The configuration object has exactly `schema_version`, `environment`, `max_events`, and `secret_ref`. Only schema version 1 is supported. The telemetry record requires `service`, `engine`, `metric`, `value`, `unit`, and `timestamp`.

| Engine | Metric | Unit | Synthetic critical threshold |
|---|---|---|---:|
| PostgreSQL | replication_lag | seconds | 120 |
| Elasticsearch | search_latency | milliseconds | 500 |
| Kafka | consumer_lag | messages | 10,000 |

These are educational thresholds, **not production SLOs**. Validate metric/unit pairs before interpreting numeric values.

Chapter 049 uses `normal` and `critical`. Chapter 050 adds a warning threshold and calls the lowest level `healthy`. The two exercises have different report contracts. In this lab the digest covers the compact UTF-8 encoding of the inner `report` only. Preserve array order when re-encoding. Sorting object keys does not sort lists.

JSON exchanged outside closed ecosystems must use UTF-8. ([6][doc-6])

## 5. Configuration integration
A frozen `dataclass` represents validated configuration. The report exposes only `secret_configured`, not `secret_ref`; it never resolves or retrieves a real credential. A secret reference may reveal internal resource names, so do not log it.

Treat schema versions as explicit compatibility boundaries. Reject unknown versions, introduce new versions with tests, and migrate consumers deliberately. Do not silently coerce string metrics to numbers or accept booleans as integers.

The dataclass decorator identifies fields through variable annotations. ([7][doc-7])

## 6. Architecture
```text
synthetic config.json + events.json
    -> bounded file reader
    -> strict JSON decoder
    -> allowlisted schema validation
    -> immutable configuration + typed events
    -> safe, deterministic JSON report
    -> SHA-256 content fingerprint
```

## 7. SRE/DBRE scenarios
- PostgreSQL replication-lag incident summaries.
- Elasticsearch latency ingestion and threshold classification.
- Kafka consumer-lag operational reports.
- Kubernetes ConfigMap validation before deployment.
- CI configuration contract checks and schema compatibility testing.

The lab performs **no live infrastructure calls or mutations**.

## 8. Troubleshooting
| Symptom | Likely cause | Response |
|---|---|---|
| Duplicate-key error | Ambiguous producer JSON | Correct exporter |
| Invalid JSON / encoding | Corrupted export | Re-export UTF-8 |
| Unknown field | Schema drift | Coordinate schema migration |
| Wrong severity | Metric/unit mismatch | Verify contract and threshold |
| Invalid timestamp | Naive or malformed time | Require UTC seconds |
| Different hash | Data or serialization changed | Compare sanitized canonical report |
| Secret appears in output | Unsafe serialization | Stop distribution, rotate if exposed |
| File exceeds limit | Unexpected payload growth | Batch safely or adjust approved contract |

Invalid JSON can raise JSONDecodeError. ([1][doc-1])

## 9. Production runbooks
**Schema incompatibility:** stop ingestion, capture sanitized schema version and error category, deploy compatible parser or revert producer, replay fixtures and verify.

**Data corruption:** quarantine affected export, validate UTF-8 and record counts, re-export from trusted source and compare fingerprints.

**Secret exposure:** restrict access to affected artifacts, rotate compromised credentials and audit serialization paths.

**Deployment rollback:** restore last known-good schema and parser, run regression tests, and verify telemetry quality before enabling automation.

**Fingerprint mismatch:** investigate source and schema differences; do not treat a bare SHA-256 digest as proof of tampering.

## 10. Hands-on lab
[Chapter 049 — Safe Serialization and Configuration Contract SRE/DBRE Lab](labs/049-safe-serialization-configuration-contract-sre-dbre-lab.md) contains full source, CLI, synthetic fixtures, **54 automated tests**, failure injection and a 100-point acceptance rubric.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [json — JSON encoder and decoder][doc-1]
2. Python 3.12 — [datetime — Basic date and time types][doc-2]
3. RFC Editor — [RFC 8785: JSON Canonicalization Scheme (JCS)][doc-3]
4. Python 3.12 — [hashlib — Secure hashes and message digests][doc-4]
5. Python 3.12 — [pickle — Python object serialization][doc-5]
6. RFC Editor — [RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format][doc-6]
7. Python 3.12 — [dataclasses — Data Classes][doc-7]

### Additional reading for the chapter and lab

8. Python 3.12 — [Built-in Types][doc-8]
9. Pydantic — [Strict Mode][doc-9]
10. Pydantic — [Validators][doc-10]
11. Python 3.12 — [codecs — Codec registry and base classes][doc-11]
12. Python 3.12 — [Built-in Exceptions][doc-12]
13. Python 3.12 — [unittest — Unit testing framework][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [venv — Creation of virtual environments][doc-15]
16. Python 3.12 — [py\_compile — Compile Python source files][doc-16]

[doc-1]: https://docs.python.org/3.12/library/json.html
[doc-2]: https://docs.python.org/3.12/library/datetime.html
[doc-3]: https://www.rfc-editor.org/rfc/rfc8785
[doc-4]: https://docs.python.org/3.12/library/hashlib.html
[doc-5]: https://docs.python.org/3.12/library/pickle.html
[doc-6]: https://www.rfc-editor.org/rfc/rfc8259
[doc-7]: https://docs.python.org/3.12/library/dataclasses.html
[doc-8]: https://docs.python.org/3.12/library/stdtypes.html
[doc-9]: https://docs.pydantic.dev/latest/concepts/strict_mode/
[doc-10]: https://docs.pydantic.dev/latest/concepts/validators/
[doc-11]: https://docs.python.org/3.12/library/codecs.html
[doc-12]: https://docs.python.org/3.12/library/exceptions.html
[doc-13]: https://docs.python.org/3.12/library/unittest.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/venv.html
[doc-16]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 048](048-python-dates-times-time-zones-scheduling-fundamentals.md) · [Part 5 directory](../README.md#part-5) · [Next · 050](050-files-exceptions-logging-configuration-production-capstone.md)
