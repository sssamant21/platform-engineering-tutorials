# Chapter 045 — Python Configuration Management and Environment Variables

## Layer preferences

```python
from collections import ChainMap
options = ChainMap({"font": 14}, {"font": 10, "theme": "dark"})
print(options["font"], options["theme"])
```

Expected output is `14 dark`.

The first matching setting wins. Reverse the mappings.

ChainMap searches the supplied mappings in sequence. ([1][doc-1])

## Choose a default

Environment variables arrive as strings. Pass a dictionary into the function so you can test each setting without changing your computer.

```python
import os

def verbose(settings):
    return settings.get("LOAN_VERBOSE", "0") == "1"

print(verbose({}), verbose({"LOAN_VERBOSE": "1"}))
print(verbose({"LOAN_VERBOSE": "0"}))
```

Expected output

```text
False True
False
```

The program can call `verbose(os.environ)`. Try `bool("0")`. It returns True because the string contains a character, which is why we compare the text explicitly.

[Python reference · os](https://docs.python.org/3.12/library/os.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/046-python-command-line-arguments-argparse-operations.md)

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+ | 5–7 hours**

## Learning outcomes

Build an immutable validated configuration model, merge default/file/environment/CLI layers predictably, validate types and operational bounds, avoid leaking secrets, detect configuration drift, test precedence and failures, and prepare safe deployment/rollback runbooks.

## 1. Configuration as an operational contract

Configuration is part of the production system, not an unvalidated dictionary. A single incorrect timeout, retry budget or datastore endpoint can cause a reliability incident. Explicit schemas and allowlisted values reduce accidental behavior.

## 2. Precedence

The lab applies **defaults → JSON file → environment variables → explicit CLI overrides**. Each later layer replaces an earlier value for the same key. Record the *source* of each setting without recording secret values.

| Layer | Example | Priority |
|---|---|---:|
| Defaults | `timeout_seconds=5` | Lowest |
| File | `timeout_seconds=10` | 2 |
| Environment | `SRE_TIMEOUT_SECONDS=15` | 3 |
| CLI override | `timeout_seconds=20` | Highest |

This order is an intentional application contract, not a universal rule. Document precedence and make it consistent across deployments.

## 3. Environment variables

Use `os.environ` with a specific allowlist, not a dump of all environment variables. Variables arrive as strings; convert explicitly. Reject `True` as an integer, negative values, out-of-range timeouts, invalid service names, and unexpected keys. Environment variables can be visible to processes and diagnostics; avoid using them as a general-purpose secret store.

Only `None` means a file or override layer was omitted. An empty dictionary is a valid layer, while an empty list is an input error. The example checks each layer for unknown keys, then validates the winning values. A CLI override can therefore replace an invalid file value. The baseline is resolved with defaults and the baseline file alone.

os.environ maps environment variable names to values. ([2][doc-2]) A positive-step range excludes its stop value. ([3][doc-3])

## 4. Immutable configuration

Use `@dataclass(frozen=True, slots=True)` to represent validated effective settings. Immutable objects prevent accidental in-process mutation but do not prevent external configuration changes or eliminate the need for rollout coordination.

The dataclass decorator identifies fields through variable annotations. ([4][doc-4])

## 5. Secrets

The lab stores **secret references**, not credentials. Supported synthetic reference schemes are `vault:`, `aws-sm:`, and `azure-kv:`. It never resolves those references or contacts a secret manager. In production, use managed identity, least-privilege secret retrieval, rotation, audited access, short-lived credentials and redacted diagnostics. A reference string may itself reveal sensitive resource naming; keep it out of reports.

OWASP recommends keeping access tokens out of logs. ([5][doc-5])

## 6. Configuration drift

Compare a desired baseline to the effective configuration. Emit a sorted list of changed *public* fields. The lab reports only whether a secret reference is configured, never its value; it intentionally cannot detect changes between two nonempty secret references. Production secret-version drift requires a separate authorized check.

A SHA-256 fingerprint of sanitized public settings supports change detection; it is **not a security signature**, and it does not prove integrity of secret values.

hashlib provides SHA-256 digests. ([6][doc-6])

## 7. Architecture

```text
defaults -----+
JSON file ----+--> merge --> schema validation --> immutable Config
environment --+                                   |
CLI overrides -+                            safe report + provenance
                                                  |
                                          baseline drift analysis
```

## 8. SRE/DBRE use cases

- PostgreSQL: validate synthetic replication-check timeout and retry budget.
- Elasticsearch: validate query probe configuration before rollout.
- Kafka: compare consumer-monitoring settings between staging and production.
- Redis: review logging and probe settings without exposing credentials.
- Kubernetes: map approved ConfigMap settings and secret references to an application schema.

All labs are offline; there are no real cloud or database connections.

A ConfigMap holds non-confidential configuration. ([7][doc-7]) Kubernetes Secrets store sensitive data and require access controls. ([8][doc-8])

## 9. Troubleshooting matrix

| Symptom | Likely cause | Response |
|---|---|---|
| Wrong effective value | Unexpected precedence | Inspect safe source provenance |
| Startup validation failure | Missing/unknown field | Fix schema or source |
| Invalid timeout | String conversion or bounds | Reject and correct |
| Secret in logs | Unsafe serialization | Contain, rotate, use safe report |
| Unexpected drift | File/env/CLI mismatch | Compare approved baseline |
| Configuration differs across pods | Partial rollout | Check rollout state and revision |
| Drift fingerprint mismatch | Public setting changed | Review diff; don't assume compromise |
| Configuration file rejected | Oversized or malformed JSON | Validate file and encoding |
| Duplicate JSON keys | Silent last-value-wins risk | Reject duplicate keys |
| Unknown env variable | Typo or unsupported name | Confirm documented prefix/allowlist |

Setting allow_nan to false rejects non-finite floats during serialization. ([9][doc-9])

## 10. Production runbooks

**Misconfiguration incident:** freeze rollout, inspect sanitized effective values and source provenance, restore approved baseline, validate and redeploy incrementally.

**Secret exposure:** restrict log/config artifact access, rotate affected credentials, audit retrieval, and remove unsafe serialization paths.

**Drift alert:** compare desired and effective public settings, identify owner and deployment revision, confirm whether change is approved; do not automatically overwrite production configuration.

**Configuration rollback:** retain last known-good version, validate in staging, roll back through GitOps or deployment controls, verify metrics and error budgets.

**Schema migration:** introduce new keys compatibly, test old and new configuration formats, enforce deprecation windows and coordinate with service owners.

## 11. Hands-on lab and acceptance

[Chapter 045 — Configuration Precedence, Secrets and Drift SRE/DBRE Lab](labs/045-configuration-precedence-secrets-drift-sre-dbre-lab.md) includes a complete executable project, CLI, synthetic fixtures, **50 automated tests**, failure injection and operational runbooks. The 50 tests passed in the Linux authoring sandbox.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [collections — Container datatypes][doc-1]
2. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-2]
3. Python 3.12 — [Built-in Types][doc-3]
4. Python 3.12 — [dataclasses — Data Classes][doc-4]
5. OWASP — [Logging - OWASP Cheat Sheet Series][doc-5]
6. Python 3.12 — [hashlib — Secure hashes and message digests][doc-6]
7. Kubernetes — [ConfigMaps][doc-7]
8. Kubernetes — [Secrets][doc-8]
9. Python 3.12 — [json — JSON encoder and decoder][doc-9]

### Additional reading for the chapter and lab

10. Python 3.12 — [Built-in Exceptions][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-12]
13. Python 3.12 — [sys — System-specific parameters and functions][doc-13]
14. Python 3.12 — [venv — Creation of virtual environments][doc-14]
15. Python 3.12 — [py\_compile — Compile Python source files][doc-15]

[doc-1]: https://docs.python.org/3.12/library/collections.html
[doc-2]: https://docs.python.org/3.12/library/os.html
[doc-3]: https://docs.python.org/3.12/library/stdtypes.html
[doc-4]: https://docs.python.org/3.12/library/dataclasses.html
[doc-5]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-6]: https://docs.python.org/3.12/library/hashlib.html
[doc-7]: https://kubernetes.io/docs/concepts/configuration/configmap/
[doc-8]: https://kubernetes.io/docs/concepts/configuration/secret/
[doc-9]: https://docs.python.org/3.12/library/json.html
[doc-10]: https://docs.python.org/3.12/library/exceptions.html
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/argparse.html
[doc-13]: https://docs.python.org/3.12/library/sys.html
[doc-14]: https://docs.python.org/3.12/library/venv.html
[doc-15]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 044](044-python-logging-structured-logs-operational-observability.md) · [Part 5 directory](../README.md#part-5) · [Next · 046](046-python-command-line-arguments-argparse-operations.md)
