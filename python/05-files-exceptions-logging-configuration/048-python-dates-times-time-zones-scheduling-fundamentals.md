# Chapter 048 — Python Dates, Times, Time Zones and Scheduling Fundamentals

## Calculate a return date

```python
from datetime import date, timedelta
print(date(2024, 2, 28) + timedelta(days=2))
```

Expected output is `2024-03-01`.

Date arithmetic accounts for leap years. Compare 2025.

A timedelta represents a duration that can be added to a date. ([1][doc-1])

## Pick the right calendar day

A library closes its borrowing day at local midnight. Convert the instant to the library’s time zone before taking its date.

```python
from datetime import date, datetime, timedelta, timezone

instant = datetime(2024, 3, 1, 1, tzinfo=timezone.utc)
local = instant.astimezone(timezone(timedelta(hours=-5)))
due = date(2024, 2, 29)
print(instant.date(), local.date())
print(due < local.date())
```

Expected output

```text
2024-03-01 2024-02-29
False
```

At a fixed offset of minus five hours, the clock still reads 8 pm on the due day. Try 06:00 UTC. For a region with seasonal changes use a named `ZoneInfo` zone. The project accepts a local day directly.

[Python reference · datetime](https://docs.python.org/3.12/library/datetime.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/049-python-serialization-data-validation-configuration-integration.md)

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+ | 5–7 hours**

## Learning objectives

Work safely with aware `datetime` values, UTC timestamps, IANA time zones using `zoneinfo`, daylight-saving gaps and folds, elapsed durations, half-open maintenance windows, deterministic schedule calculations, operational error handling and automated tests.

## 1. Time models for SRE/DBRE

- **Instant:** a unique point on the UTC timeline. Persist aware UTC timestamps.
- **Local civil time:** human wall-clock time in an IANA zone, such as `America/New_York`.
- **Elapsed duration:** calculate by converting instants to UTC before subtraction. Subtracting two datetimes with the same `tzinfo` may use wall-clock arithmetic across DST transitions.
- **Monotonic time:** use `time.monotonic()` for elapsed timeout measurement, not `datetime.now()`.
- **Calendar schedule:** local recurrence rules are different from adding 24 elapsed hours.

```python
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

instant = datetime(2026, 11, 1, 5, 30, tzinfo=timezone.utc)
local = instant.astimezone(ZoneInfo("America/New_York"))
assert local.fold == 0
```

An aware datetime carries usable time zone information. ([1][doc-1]) A monotonic clock cannot go backwards. ([2][doc-2])

## 2. Aware versus naive datetimes

A naive datetime does not uniquely identify an instant. Never silently interpret naive timestamps as local server time. Require RFC 3339-like ISO strings with `Z` or a numeric offset. Normalize to UTC before comparing or persisting.

The exercise accepts whole seconds with uppercase `T` and either `Z` or a signed `HH:MM` offset. This is a subset of RFC 3339. Fractional seconds and leap seconds are outside the lab format. An offset identifies the difference from UTC at one instant. It cannot supply the future transition rules of a named zone.

RFC 3339 timestamps include a UTC designator or numeric offset. ([3][doc-3])

## 3. ZoneInfo and deployment dependencies

`zoneinfo.ZoneInfo` uses system IANA timezone data or the optional `tzdata` package. Windows and minimal containers may need `tzdata` installed. Keep timezone databases current, pin test fixtures and record the time zone explicitly.

ZoneInfo uses IANA time zone data. ([4][doc-4])

## 4. Daylight saving time

**Fall-back fold:** 2026-11-01 01:30 occurs twice in `America/New_York`, once at UTC−04:00 (`fold=0`) and once at UTC−05:00 (`fold=1`). Local timestamps alone cannot distinguish them.

**Spring-forward gap:** 2026-03-08 02:30 does not exist in `America/New_York`. Merely attaching `tzinfo=ZoneInfo(...)` does **not** reject this nonexistent local time. The lab validates by round-tripping both folds through UTC and back. For ambiguous times it requires an explicit `fold` choice.

ZoneInfo uses fold to distinguish ambiguous local times. ([4][doc-4]) The fold attribute distinguishes repeated local times. ([5][doc-5])

## 5. Operational time windows

Represent windows as `[start_utc, end_utc)` to avoid double-counting adjacent boundaries. Reject zero/negative durations and impose a maximum duration for the lab. Store the original IANA zone for operator display.

Both endpoints in this lab use the same local date. A window crossing midnight needs a separate end date in an extended model. On November 1, 2026 in New York, 01:30 at fold 0 and 01:30 at fold 1 are one elapsed hour apart. Convert both to UTC before subtracting. With the same `tzinfo` object, direct subtraction ignores the fold distinction.

## 6. Schedule calculations

The lab computes the next **daily local wall-clock** occurrence after a supplied UTC instant. On a DST spring gap, it rejects that local time rather than silently shifting it. On a fall fold, operators choose the first or second occurrence explicitly. This example is an educational daily schedule calculator, not a durable scheduler or cron replacement. It does not persist jobs, retry missed runs, enforce leader election or guarantee exactly-once execution.

## 7. Architecture

```text
JSON synthetic maintenance request
  -> strict schema and size checks
  -> aware timestamp and IANA zone validation
  -> local gap/fold resolution
  -> UTC half-open window or next occurrence
  -> deterministic JSON report (no infrastructure mutations)
```

## 8. SRE/DBRE use cases

- PostgreSQL: choose a backup/restore validation window without DST ambiguity.
- Elasticsearch: compare index maintenance times across regions.
- Kafka: avoid consumer-drain scheduling in nonexistent local time.
- Kubernetes: communicate a UTC maintenance window to globally distributed responders.
- Incident analysis: calculate elapsed time from UTC instants rather than local wall-clock subtraction.

## 9. Troubleshooting matrix

| Symptom | Cause | Response |
|---|---|---|
| Off-by-one-hour incident | DST transition | Convert to UTC, verify fold |
| Nonexistent scheduled time | Spring-forward gap | Reject and choose a valid local time |
| Duplicate execution | Fall-back repeated hour | Define first/second fold policy |
| ZoneNotFoundError | Missing IANA tzdata | Install/update system data or `tzdata` |
| Negative elapsed time | Naive or mixed timestamps | Normalize aware instants to UTC |
| Wrong recurrence | Adding 24 hours to UTC | Recalculate local calendar occurrence |
| Missed schedule | Host clock / scheduler restart | Use durable scheduling infrastructure |
| Bad timestamps | Offset absent or malformed | Fail closed with a clear error |

## 10. Production runbooks

**DST-related maintenance failure:** stop further execution, verify original IANA zone, UTC instants, fold policy and audit timestamps. Reschedule through change control.

**Clock skew:** compare host/NTP status and monotonic elapsed measurements; do not rewrite incident timestamps without preserving evidence.

**Timezone-data drift:** identify runtime and tzdata versions, test upcoming transitions in staging, roll out updated data consistently.

**Scheduling rollback:** cancel pending production jobs using the actual scheduler, restore prior schedule definition and verify next run in UTC and local time.

**Incident timeline reconstruction:** collect offset-aware timestamps, normalize to UTC, annotate clock-skew uncertainty and correlate traces/logs.

## 11. Hands-on lab

[Chapter 048 — DST-Safe Maintenance Windows and Scheduling SRE/DBRE Lab](labs/048-dst-safe-maintenance-windows-scheduling-sre-dbre-lab.md) provides complete standard-library Python source, CLI, synthetic fixtures, automated tests, failure injection, runbooks and a 100-point acceptance rubric.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [datetime — Basic date and time types][doc-1]
2. Python 3.12 — [time — Time access and conversions][doc-2]
3. RFC Editor — [RFC 3339: Date and Time on the Internet: Timestamps][doc-3]
4. Python 3.12 — [zoneinfo — IANA time zone support][doc-4]
5. Python PEPs — [PEP 495 – Local Time Disambiguation][doc-5]

### Additional reading for the chapter and lab

6. Python 3.12 — [json — JSON encoder and decoder][doc-6]
7. Elastic — [Get cluster statistics][doc-7]
8. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-8]
9. Apache Kafka 4.1 — [Design][doc-9]
10. Kubernetes — [The Kubernetes API][doc-10]
11. Python 3.12 — [Built-in Exceptions][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-13]
14. Python 3.12 — [venv — Creation of virtual environments][doc-14]
15. Python 3.12 — [py\_compile — Compile Python source files][doc-15]

[doc-1]: https://docs.python.org/3.12/library/datetime.html
[doc-2]: https://docs.python.org/3.12/library/time.html
[doc-3]: https://www.rfc-editor.org/rfc/rfc3339
[doc-4]: https://docs.python.org/3.12/library/zoneinfo.html
[doc-5]: https://peps.python.org/pep-0495/
[doc-6]: https://docs.python.org/3.12/library/json.html
[doc-7]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cluster-stats
[doc-8]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-9]: https://kafka.apache.org/41/design/design/
[doc-10]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-11]: https://docs.python.org/3.12/library/exceptions.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/argparse.html
[doc-14]: https://docs.python.org/3.12/library/venv.html
[doc-15]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 047](047-python-regular-expressions-operational-text-parsing.md) · [Part 5 directory](../README.md#part-5) · [Next · 049](049-python-serialization-data-validation-configuration-integration.md)
