# Chapter 029 — Command-line Interfaces with argparse

## Parse arguments

```python
import argparse
parser = argparse.ArgumentParser()
parser.add_argument("--copies", type=int)
print(parser.parse_args(["--copies", "3"]).copies)
```

Expected output is `3`.

Supplying an argument list makes the parser testable. Try a nonnumeric value.

ArgumentParser parses command-line arguments with parse_args. ([1][doc-1])

## Parse a command without changing the terminal

A command-line interface (CLI) turns text typed after the program name into values. Save as `readclub/arguments.py`. The pages argument is required. The days option is optional.

```python
import argparse

def make_parser():
    parser = argparse.ArgumentParser(
        prog="readclub", description="Calculate a daily reading goal",
        allow_abbrev=False,
    )
    parser.add_argument("pages", type=int, help="pages remaining")
    parser.add_argument("--days", type=int, help="number of reading days")
    return parser
```

Save as `check_args.py` in the project root. Run `python check_args.py`.

```python
from readclub.arguments import make_parser

parser = make_parser()
first = parser.parse_args(["31"])
second = parser.parse_args(["31", "--days", "5"])
print(first.pages, first.days)
print(second.pages, second.days)
```

```text
31 None
31 5
```

Passing a list lets you test several commands in one script. With no list, parse_args reads arguments from the running process. Try "five" in place of "5". The parser prints usage and exits with code 2. The integer 0 parses successfully. The settings function checks whether that integer is allowed.

[Python reference](https://docs.python.org/3.12/library/argparse.html) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/030-functions-modules-packaging-production-ready-sre-cli-capstone.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages | Python 3.10+ | 2–3 hours**

## Outcomes
Design an operational CLI with `argparse`, subcommands, validated options, stable machine-readable JSON, human-readable output, clear exit codes, dry-run and confirmation safeguards, predictable stderr/stdout contracts, offline unit tests, and release/runbook guidance.

## 1. CLI is an operational API
A command-line interface is an API for humans, cron jobs, GitLab pipelines and incident automation. Changing exit codes or JSON field names can break downstream alerting. Design contracts before implementation.

```text
operator/CI → argparse → strict validation → policy decision → read-only adapter
                                    |
                                    +→ stdout: JSON result
                                    +→ stderr: diagnostics
                                    +→ exit status: machine contract
```

Never let `--help` import cloud clients or contact a production cluster.

GitLab pipelines organize jobs into stages. ([2][doc-2]) By default, invalid command-line arguments cause the parser to exit with status 2. ([1][doc-1])

## 2. argparse fundamentals
```python
import argparse
parser = argparse.ArgumentParser(prog="srectl")
sub = parser.add_subparsers(dest="command", required=True)
check = sub.add_parser("check", help="classify synthetic latency")
check.add_argument("--latency-ms", type=float, required=True)
args = parser.parse_args(["check", "--latency-ms", "300"])
```

Prefer named flags for high-risk inputs. Add descriptions, examples and meaningful validation errors. `argparse` normally exits 0 for `--help` and 2 for usage errors.

By default `argparse` accepts unambiguous long-option prefixes. The planner disables this so `--da 5` fails even when `--days` is the only match. Each subparser has its own setting. The labs disable abbreviations on the main parser and every subparser to keep the accepted spellings stable.

## 3. Subcommands and discoverability
Subcommands separate actions with different contracts: `check`, `batch`, `config` and `version`. Keep names consistent and support `--help` at the root and subcommand levels. A CLI should not silently infer an environment or target.

## 4. stdout, stderr and JSON
Send successful structured results to stdout, errors to stderr, and avoid progress messages in JSON output. Use `json.dumps(..., sort_keys=True, allow_nan=False)` and a documented schema version. Never serialize secrets, environment dumps or raw credentials. Deterministic key and record ordering supports testing and reproducible incident artifacts.

The sort_keys option sorts dictionary keys in JSON output. ([3][doc-3])

## 5. Exit codes
| Code | Meaning | Automation response |
|---|---|---|
| 0 | Command completed; status healthy or dry-run plan produced | Continue |
| 2 | Invalid usage or input | Correct invocation |
| 3 | Valid data, but health threshold breached | Investigate |
| 4 | Approved action blocked by safety policy | Request review |
| 5 | Read or parsing failure | Investigate data source |

Document exit codes rather than relying on an exception's string. Keep exit semantics stable across versions. `argparse` uses 2 for usage errors; the lab maps file failures to 5.

## 6. Dry-run and safety
`--dry-run` must show the intended operation without performing a mutation. It is not a guarantee unless **every side-effecting adapter** honors it. Prefer a pure planner and a separate executor. This lab contains no executor: `plan` is always non-mutating and explicitly rejects requests to execute.

For production changes, require independent authorization, least-privilege identity, explicit environment/cluster selection, idempotency and rollback. Do not rely solely on a confirmation prompt in CI.

## 7. Input validation
Reject negative latency, booleans passed through APIs, NaN/infinity, invalid thresholds, malformed JSON, duplicate service IDs and unknown keys. Validate **before** filtering or planning. Avoid accepting arbitrary code, shell snippets or paths with unclear semantics.

Invalid JSON can raise JSONDecodeError. ([3][doc-3])

## 8. CLI UX guidelines
- Show units in flags: `--latency-ms`, `--timeout-seconds`.
- Use explicit environment and action flags.
- Provide examples in `--help`.
- Offer a stable JSON mode for automation.
- Avoid interactive prompts in CI; fail with actionable errors.
- Make dry-run plans visible and deterministic.
- Ensure terminal output is safe to paste into tickets.

## 9. Production SRE/DBRE examples
- `srectl check --service api --latency-ms 350`: offline classification.
- `srectl batch --input metrics.json`: synthetic multi-service report.
- `srectl plan --environment staging --target elasticsearch`: non-mutating maintenance preview.
- Similar patterns extend to PostgreSQL diagnostics, Kafka consumer checks, Kubernetes inventory and Snowflake metadata audit.

PostgreSQL reports backend state and waits through pg_stat_activity. ([4][doc-4]) The API server exposes Kubernetes resources over HTTP. ([5][doc-5])

## 10. Troubleshooting
| Symptom | Root cause | Response |
|---|---|---|
| Exit 0 despite threshold breach | Health state conflated with execution success | Define distinct code 3 |
| JSON cannot be parsed | Progress output mixed into stdout | Send diagnostics to stderr |
| NaN accepted | Float parser without finite validation | Validate with `math.isfinite` |
| Dry-run accidentally mutates | Shared execution path | Separate pure planner from executor |
| CLI blocks CI | Interactive confirmation | Fail closed; use approved noninteractive workflow |
| Wrong subcommand | Parser design ambiguity | Required subparsers and help |
| Secrets in logs | Raw exception/config printing | Sanitize and allowlist fields |

Exception is the base class for most application errors. ([6][doc-6])

## 11. Runbook
1. Verify command version and `--help`.
2. Confirm input units and target environment.
3. Run `plan` for any potentially mutating workflow.
4. Capture stdout JSON and exit code separately.
5. Treat exit 3 as a health signal, not a parser error.
6. Preserve sanitized results for audit.
7. On unexpected behavior, stop automation, pin the known-good CLI artifact, and investigate schema/exit-code changes.

## 12. Lab and acceptance
[Chapter 029 — Operational SRE CLI Lab](labs/029-operational-sre-cli-argparse-lab.md) provides a complete single-file CLI, fixture, 30 unit tests, failure injection and operational guidance. It is entirely offline and read-only.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-1]
2. GitLab — [CI/CD pipelines][doc-2]
3. Python 3.12 — [json — JSON encoder and decoder][doc-3]
4. PostgreSQL current — [The Cumulative Statistics System][doc-4]
5. Kubernetes — [The Kubernetes API][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [sys — System-specific parameters and functions][doc-7]
8. Elastic — [Stack monitoring][doc-8]
9. Apache Kafka 4.1 — [Design][doc-9]
10. Snowflake — [Overview of warehouses][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [venv — Creation of virtual environments][doc-12]
13. pip — [pip install - pip documentation v26.3.1][doc-13]

[doc-1]: https://docs.python.org/3.12/library/argparse.html
[doc-2]: https://docs.gitlab.com/ci/pipelines/
[doc-3]: https://docs.python.org/3.12/library/json.html
[doc-4]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-5]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://docs.python.org/3.12/library/sys.html
[doc-8]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-9]: https://kafka.apache.org/41/design/design/
[doc-10]: https://docs.snowflake.com/en/user-guide/warehouses-overview
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/venv.html
[doc-13]: https://pip.pypa.io/en/stable/cli/pip_install/

---

[Previous · 028](028-python-project-configuration-environment-variables-secrets-hygiene.md) · [Part 3 directory](../README.md#part-3) · [Next · 030](030-functions-modules-packaging-production-ready-sre-cli-capstone.md)
