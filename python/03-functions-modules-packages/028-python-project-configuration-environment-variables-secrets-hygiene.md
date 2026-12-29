# Chapter 028 — Python Project Configuration, Environment Variables and Secrets Hygiene

## Choose a default

```python
settings = {"language": "es"}
print(settings.get("theme", "light"))
```

Expected output is `light`.

Add a theme key. Compare a missing key with an explicit None.

A dictionary’s get method supplies a default for a missing key without inserting it. ([1][doc-1])

## Choose a default from an environment variable

Return to the project folder. Save as `readclub/settings.py`. A dictionary stands in for the environment during tests. The program will pass the real environment explicitly in Chapter 030.

```python
def get_days(options, override=None):
    if override is not None:
        if type(override) is not int:
            raise TypeError("days must be an integer")
        days = override
    else:
        try:
            days = int(options.get("READCLUB_DAYS", "7"))
        except ValueError as exc:
            raise ValueError("READCLUB_DAYS must be a whole number") from exc
    if days < 1:
        raise ValueError("days must be positive")
    return days
```

Save the following as `check_settings.py` beside the readclub folder. Run `python check_settings.py`.

```python
from readclub.settings import get_days

print(get_days({}))
print(get_days({"READCLUB_DAYS": "5"}))
print(get_days({"READCLUB_DAYS": "5"}, override=3))
```

```text
7
5
3
```

An explicit argument wins over the environment, which wins over the default. An override of zero must fail. Testing for None keeps zero distinct from an absent option. Try a blank environment value and then a valid override. Only the chosen value is parsed. Use strings for environment values and keep credentials out of these examples.

The int constructor converts a valid integer string to a number. ([2][doc-2])

[Python reference](https://docs.python.org/3.12/library/os.html) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/029-python-cli-design-argparse-operational-user-experience.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages | Python 3.10+ | 2–3 hours**

## Learning objectives
Design layered configuration for operational Python tools; distinguish defaults, TOML files, environment variables and CLI overrides; validate types and cross-field constraints; protect credentials; implement safe redaction; test precedence and error paths; and prepare SRE change-management runbooks.

## 1. Configuration is an operational interface
Configuration controls which environment a script inspects, what timeout applies, and whether a potentially dangerous action is enabled. A safe automation program must **fail closed** on malformed or contradictory configuration and avoid silent fallback to production. Separate configuration **values** from credentials, policy decisions, and executable code.

Typical layers (lowest to highest precedence):
```text
built-in safe defaults → reviewed TOML file → explicitly supplied environment map → CLI flags
```
Do not silently read every environment variable in the host process. Use a documented prefix and allowlist. Distinguish an **absent** override from an explicitly empty value: empty secrets, targets and environments should fail validation.

## 2. Python sources
- `os.environ`: process environment strings; values may be inherited from parent processes, CI jobs or container configuration.
- `argparse`: explicit operator overrides with clear help and errors.
- `tomllib` (Python 3.11+): read-only TOML parser. For Python 3.10, install an approved, pinned `tomli` dependency or use JSON; this lab uses **JSON** so it runs on Python 3.10+ with no third-party dependencies.
- `dataclasses`: immutable typed configuration objects.
- Secret manager clients: separate, authenticated interfaces; not demonstrated with live credentials in this offline lab.

Environment values in `os.environ` are strings. For the planner, a missing `READCLUB_DAYS` selects seven days. An empty string is present and fails integer conversion. An explicit `--days 5` takes priority even over a malformed environment value. Checking `override is not None` keeps zero visible for validation. Using `override or default` would silently replace zero.

os.environ maps environment variable names to values. ([3][doc-3]) The default integer decoder is subject to the interpreter’s integer string conversion limit. ([4][doc-4])

tomllib.loads parses TOML text into a dictionary. ([5][doc-5])

## 3. Safe precedence example
```python
defaults = {"environment": "staging", "timeout_seconds": 5}
file_config = {"timeout_seconds": 8}
env_overrides = {"timeout_seconds": 12}
cli_overrides = {"environment": "dev"}
effective = defaults | file_config | env_overrides | cli_overrides
assert effective == {"environment": "dev", "timeout_seconds": 12}
```
For Python 3.10+, `dict | dict` produces a new mapping. Never mutate a shared defaults dictionary.

A dictionary maps hashable keys to values. ([1][doc-1])

## 4. Types and validation
Environment variables are strings; do not use `bool(os.getenv("FLAG"))` because `bool("false")` is true. Use a strict parser for `true/false`, reject unknown fields, reject booleans as numeric values, validate ranges and allowed environment names, and avoid treating `NaN` as a valid timeout.

```python
def parse_bool(value: str) -> bool:
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError("expected true or false")
```

ValueError represents an inappropriate value of an otherwise acceptable type. ([6][doc-6])

## 5. Secrets hygiene
- Never put credentials in `pyproject.toml`, committed `.env` files, GitHub examples, screenshots, issue tickets or exception strings.
- Environment variables reduce hardcoding but **are not a secret vault**: child processes, diagnostic dumps and privileged process inspection can expose them.
- Prefer workload identity or approved secret managers with least privilege and rotation.
- Avoid logging entire `os.environ`, full CLI arguments, HTTP authorization headers, connection URLs or exception objects containing secrets.
- Keep secret references separate from secret values. This lab accepts a placeholder secret reference (e.g., `vault://team/service`) and never retrieves its contents.
- Do not assume `repr()`, stack traces or JSON serialization automatically redact secrets.

Secret management includes rotation and access control. ([7][doc-7]) OWASP recommends keeping access tokens out of logs. ([8][doc-8])

## 6. Production design
```text
operator CLI ─┐
prefixed env ─┤
reviewed file ├─> merge → validate → immutable Config → read-only SRE check
safe defaults ┘                     |
                                    └─> sanitized summary
```
Prefer explicit configuration injection into functions instead of accessing global environment variables deep inside business logic. This makes tests deterministic and avoids hidden dependencies.

## 7. Configuration drift and change control
Treat configuration as versioned operational policy. Record which **sources** provided values, not secret values. Require review for production targets, endpoint changes, credential scope and destructive flags. Add validation to CI and verify that staging and production use intentionally different identities and endpoints.

## 8. SRE/DBRE use cases
- Elasticsearch diagnostics: choose staging/prod endpoint via an allowlisted profile; never infer prod from missing settings.
- PostgreSQL lag checks: strict positive timeouts and read-only connection identity.
- Kubernetes inventory: namespace allowlist, read-only credentials and explicit cluster context.
- Kafka consumer health: configured bootstrap endpoints and sanitized logs.
- Snowflake metadata checks: external secret reference and bounded query timeout.

PostgreSQL reports backend state and waits through pg_stat_activity. ([9][doc-9])

## 9. Troubleshooting
| Symptom | Cause | Safe action |
|---|---|---|
| `false` enables a flag | Incorrect string-to-bool conversion | Use strict parser |
| Production selected unexpectedly | Unsafe default or override | Default staging; require explicit prod approval |
| Unknown environment key | Typo or unexpected injection | Reject unknown prefixed variables |
| Secret appears in error output | Printing raw config | Use sanitized summaries and fixed errors |
| Empty secret reference | Empty override replaced valid file value | Fail validation |
| Timeout accepts NaN | Missing finite-number check | Use `math.isfinite` |
| Different local and CI behavior | Hidden host environment | Inject explicit environment map |
| Config file missing | Incorrect path or deployment packaging | Use explicit path and fail clearly |

## 10. Operational runbook
1. Identify source layers and expected precedence.
2. Validate file schema, environment keys, types and cross-field constraints.
3. Confirm read-only identity and non-production default.
4. Run `--show-config` and inspect only sanitized output.
5. Execute synthetic or staging test with failure injection.
6. Record change approval for production profiles.
7. On failure, roll back the reviewed file or environment deployment, not a credential value copied into logs.

## 11. Lab and acceptance
[Chapter 028 — Layered SRE Configuration and Secrets Hygiene Lab](labs/028-layered-sre-configuration-secrets-hygiene-lab.md) provides executable code, synthetic JSON fixtures, 31 unit tests, failure injection and CLI validation. The lab never contacts a secret manager or real cluster.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-3]
4. Python 3.12 — [json — JSON encoder and decoder][doc-4]
5. Python 3.12 — [tomllib — Parse TOML files][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]
7. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-7]
8. OWASP — [Logging - OWASP Cheat Sheet Series][doc-8]
9. PostgreSQL current — [The Cumulative Statistics System][doc-9]

### Additional reading for the chapter and lab

10. Elastic — [Stack monitoring][doc-10]
11. Apache Kafka 4.1 — [Design][doc-11]
12. Snowflake — [QUERY\_HISTORY view][doc-12]
13. Kubernetes — [Namespaces][doc-13]
14. Python 3.12 — [unittest — Unit testing framework][doc-14]
15. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-15]
16. Python 3.12 — [venv — Creation of virtual environments][doc-16]
17. pip — [pip install - pip documentation v26.3.1][doc-17]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/os.html
[doc-4]: https://docs.python.org/3.12/library/json.html
[doc-5]: https://docs.python.org/3.12/library/tomllib.html
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-8]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-9]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-10]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-11]: https://kafka.apache.org/41/design/design/
[doc-12]: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
[doc-13]: https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/
[doc-14]: https://docs.python.org/3.12/library/unittest.html
[doc-15]: https://docs.python.org/3.12/library/argparse.html
[doc-16]: https://docs.python.org/3.12/library/venv.html
[doc-17]: https://pip.pypa.io/en/stable/cli/pip_install/

---

[Previous · 027](027-python-packaging-publishing-artifact-supply-chain-security.md) · [Part 3 directory](../README.md#part-3) · [Next · 029](029-python-cli-design-argparse-operational-user-experience.md)
