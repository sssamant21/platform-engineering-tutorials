# Chapter 081 — Python Infrastructure Automation, CLI Design and Operational Workflows

## Local exercise

Plan a photo rename. Given ["a.jpg", "b.jpg"], return two proposed names without touching disk. Reject two files that would receive the same name.

## Preview a rename

```python
from pathlib import PurePath

def propose(names):
    targets = ["trip-" + PurePath(name).name for name in names]
    if len(set(targets)) != len(targets):
        raise ValueError("Two photos share a destination")
    return targets

print(propose(["a.jpg", "b.jpg"]))
```

Expected output

```text
['trip-a.jpg', 'trip-b.jpg']
```

`PurePath` manipulates names without reading files. Try `["lake/a.jpg", "park/a.jpg"]`. Removing both directory names creates a collision. A real rename would also need to check existing files.

Pure paths manipulate path components without accessing the filesystem. ([1][doc-1]) A set holds distinct hashable objects and supports membership tests. ([2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/pathlib.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/081-safe-infrastructure-cli-automation-sre-devops-dbre-lab.md) · [Next example](082-python-operating-system-process-service-automation.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Python 3.11+ | SRE/DevOps/DBRE**

## Objectives
Build auditable, safe command-line automation using `argparse`, subprocess execution without shell injection, layered configuration, idempotent state reconciliation, dry-run previews, structured logging, bounded retries, tests and production runbooks.

## 1. Operational architecture
```text
operator/CI -> argparse CLI -> validated config -> explicit plan
 -> policy gate / dry-run -> bounded subprocess or file action
 -> verify postcondition -> JSON audit event -> exit status
```
A production automation tool should expose a clear desired state, preconditions, execution budget, idempotency guarantee and rollback strategy. Prefer declarative reconciliation to ad hoc command sequences. Never silently run destructive commands.

Automation can make routine operations more consistent. ([3][doc-3])

## 2. argparse and CLI contracts
Use `ArgumentParser` with subcommands such as `plan`, `apply` and `status`. Document exit codes: 0 success, 2 usage/configuration error, 3 policy violation, 4 transient dependency failure, 5 operation failed. Prefer explicit `--apply` for mutation; default to dry-run. Keep stdout machine-readable and diagnostics on stderr where appropriate. Support `--json`, `--timeout`, `--max-attempts` and scoped targets; validate bounds.

The lab accepts only the full `--apply` flag. By default, argparse accepts unambiguous long-option prefixes, so disable abbreviation on the parser that owns an approval flag. Exit status 3 for a missing approval is a convention of this CLI. Use a private, single-writer workspace.

By default, invalid command-line arguments cause the parser to exit with status 2. ([4][doc-4])

## 3. subprocess safety
Use `subprocess.run(["program", "arg", ...], shell=False, check=True, timeout=...)` with an explicit allowlist and a controlled environment. Do not pass user input into shell strings, `shell=True`, `eval`, or `os.system`. Avoid executing untrusted binaries via `PATH`; in production use a reviewed absolute executable path. Limit stdout/stderr capture and redact secrets. `timeout` terminates the direct child; process groups and descendants may need separate platform-specific cleanup. A subprocess can partially mutate state before timing out: reconcile postconditions before retry.

The default subprocess invocation avoids an implicit shell. ([5][doc-5])

## 4. Configuration and secrets
Use defaults, a validated configuration file and explicit CLI overrides. Do not assume environment variables are safe: they may leak through diagnostics or process inspection. Use secret providers for credentials, least privilege and approved token rotation. Treat JSON/YAML input as untrusted and enforce schema, path constraints, maximum file size and no implicit code execution.

Secret management includes rotation and access control. ([6][doc-6])

## 5. Idempotency and change control
A safe automation function computes a desired state, compares current state, generates a plan, and applies only necessary changes. The lab creates a marker file using atomic replace and a content hash; repeated apply is a no-op. File-level idempotency does not imply concurrent-writer safety: use locks, version checks or distributed coordination when multiple runners may operate on the same resource. Plan/apply drift should be checked immediately before mutation.

A successful replace operation is atomic, but crossing filesystems can fail. ([7][doc-7])

## 6. Dry-run semantics
Dry-run must not modify managed state. It may perform bounded read-only checks and produce a deterministic plan. Separate a preview from a real write path; do not call mutating APIs in plan mode. Explicit approval and a confirmation token may be required for production resources.

## 7. Structured logging and observability
Emit JSON events with timestamp, operation, target alias, outcome, duration, attempt count and correlation ID. Redact tokens, credentials, PII and command arguments. Metrics: success/error counts, p95 duration, retries, drift count, skipped/no-op count, and dependency latency. Propagate trace IDs across CI, API and infrastructure calls.

Log propagation can deliver records to handlers on ancestor loggers. ([8][doc-8])

## 8. Retry and timeout policies
Retry only known transient conditions, using capped exponential backoff, jitter and a total deadline. A failed command can leave partial state; retry only after checking idempotency and the actual resource state. Do not retry permission failures, invalid arguments or destructive operations with ambiguous outcomes. Respect API rate limits and upstream circuit breakers.

## 9. Production use cases
- Kubernetes: verify deployment rollout and compare desired image digest; apply through reviewed GitOps changes.
- PostgreSQL: validate backups, replication lag and maintenance preconditions; never run `DROP` by default.
- Elasticsearch: inspect shard count/size and create a maintenance recommendation without deleting indices.
- Kafka/MSK: audit topic configuration and consumer lag before change.
- AWS/Azure: perform read-only inventory and scoped resource reconciliation with least privilege.
- CI/CD: publish deterministic JSON plans as approval artifacts and attach audit IDs.

Kafka exposes consumer lag metrics for monitoring. ([9][doc-9]) Amazon MSK provides managed Apache Kafka clusters. ([10][doc-10])

## 10. Incident simulations
1. Shell injection payload supplied as target.
2. Unknown command rejected by allowlist.
3. Command times out.
4. Child process returns nonzero.
5. Missing executable.
6. Partial file write interrupted.
7. Repeat apply is a no-op.
8. Dry-run unexpectedly mutates state.
9. Config path traversal attempt.
10. Malformed JSON configuration.
11. Concurrent writers race.
12. Dependency returns 429/503.
13. Expired cloud token.
14. Kubernetes context points to production.
15. PostgreSQL replica lag breaches maintenance threshold.
16. Elasticsearch index owner approval missing.
17. Audit log includes a secret.
18. Unexpected drift between plan and apply.
19. Disk full during atomic replace.
20. Retry storm causes downstream outage.

An incident commander coordinates the response. ([11][doc-11])

## 11. Troubleshooting matrix
| Signal | Likely cause | Response |
|---|---|---|
| Exit 2 | Invalid CLI/config | Correct input; no mutation |
| Timeout | Hung subprocess/API | Inspect state, then bounded retry if safe |
| No-op despite change | Incorrect drift detection | Verify hashes/postconditions |
| Duplicate actions | Missing idempotency | Add stable operation key and locking |
| Permission denied | RBAC/IAM | Request scoped approval, do not bypass |
| Secret in logs | Insufficient redaction | Rotate credential and scrub logs |
| Partial apply | Interrupted write | Reconcile state, rollback or resume safely |
| High retry count | Dependency outage | Shed load and disable unsafe retries |

With check enabled, subprocess.run raises CalledProcessError for a nonzero exit. ([5][doc-5])

## 12. Runbooks
**Preflight:** verify target/environment, approved scope, least-privilege identity, dry-run plan, backup and rollback path.

**Subprocess failure:** record exit code and sanitized stderr, inspect postcondition, classify transient/permanent failure and avoid blind replay.

**Drift:** compare actual/desired state, refresh plan, require new approval when scope changes.

**Credential exposure:** revoke/rotate, restrict logs and artifacts, audit access, rerun approved canary.

**Rollback:** restore previous managed state from verified backup or reapply prior desired configuration; confirm SLO and document change.

## 13. Lab and assessment
[Chapter 081 — Safe Infrastructure CLI Automation SRE/DevOps/DBRE Lab](labs/081-safe-infrastructure-cli-automation-sre-devops-dbre-lab.md) includes executable `argparse` CLI, JSON config, safe subprocess execution, atomic file reconciliation, dry-run, structured logging, bounded retry, automated tests, incident drills and a 100-point assessment. No cloud or production access is required.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Google SRE — [Google SRE - Google Automation For Reliability][doc-3]
4. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-4]
5. Python 3.12 — [subprocess — Subprocess management][doc-5]
6. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-6]
7. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-7]
8. Python 3.12 — [logging — Logging facility for Python][doc-8]
9. Apache Kafka 4.1 — [Monitoring][doc-9]
10. AWS — [Welcome to the Amazon MSK Developer Guide - Amazon Managed Streaming for Apache Kafka][doc-10]
11. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-11]

### Additional reading for the chapter and lab

12. GitHub — [Secure use reference - GitHub Docs][doc-12]
13. Python 3.12 — [sys — System-specific parameters and functions][doc-13]
14. Python 3.12 — [json — JSON encoder and decoder][doc-14]
15. Python 3.12 — [tempfile — Generate temporary files and directories][doc-15]
16. Python 3.12 — [hashlib — Secure hashes and message digests][doc-16]
17. Prometheus — [Instrumentation][doc-17]
18. Python 3.12 — [time — Time access and conversions][doc-18]
19. AWS Boto3 — [Retries][doc-19]
20. Kubernetes — [Deployments][doc-20]
21. Elastic — [Size your Elasticsearch shards][doc-21]
22. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-22]
23. Python 3.12 — [unittest — Unit testing framework][doc-23]
24. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-24]

[doc-1]: https://docs.python.org/3.12/library/pathlib.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://sre.google/sre-book/automation-at-google/
[doc-4]: https://docs.python.org/3.12/library/argparse.html
[doc-5]: https://docs.python.org/3.12/library/subprocess.html
[doc-6]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-7]: https://docs.python.org/3.12/library/os.html
[doc-8]: https://docs.python.org/3.12/library/logging.html
[doc-9]: https://kafka.apache.org/41/operations/monitoring/
[doc-10]: https://docs.aws.amazon.com/msk/latest/developerguide/what-is-msk.html
[doc-11]: https://sre.google/sre-book/managing-incidents/
[doc-12]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-13]: https://docs.python.org/3.12/library/sys.html
[doc-14]: https://docs.python.org/3.12/library/json.html
[doc-15]: https://docs.python.org/3.12/library/tempfile.html
[doc-16]: https://docs.python.org/3.12/library/hashlib.html
[doc-17]: https://prometheus.io/docs/practices/instrumentation/
[doc-18]: https://docs.python.org/3.12/library/time.html
[doc-19]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-20]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-21]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-22]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-23]: https://docs.python.org/3.12/library/unittest.html
[doc-24]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 080](../08-apis-networking-databases/080-python-apis-networking-databases-production-integration-capstone.md) · [Part 9 directory](../README.md#part-9) · [Next · 082](082-python-operating-system-process-service-automation.md)
