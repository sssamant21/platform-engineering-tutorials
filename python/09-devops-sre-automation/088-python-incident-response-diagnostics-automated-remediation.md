# Chapter 088 — Python Incident Response, Diagnostics and Automated Remediation

## Local exercise

Given a failed document conversion, collect the file type and error category. Produce a suggested action while preserving the original file.

## Suggest a recovery step

```python
from pathlib import PurePath

def diagnose(filename, problem):
    actions = {"unsupported": "Choose a different converter",
               "busy": "Try again later"}
    return PurePath(filename).suffix, problem, actions.get(problem, "Ask for help")

print(diagnose("essay.odt", "unsupported"))
```

Expected output

```text
('.odt', 'unsupported', 'Choose a different converter')
```

Only the extension and category appear alongside the suggested action. The function opens no file. Try an unknown category and check the fallback before considering any automatic action.

The suffix property gives the final file extension. ([1][doc-1]) The get method can return a fallback for an absent dictionary key. ([2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/pathlib.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/088-incident-response-diagnostics-remediation-sre-dbre-lab.md) · [Next example](089-python-reliability-engineering-slo-automation-operational-readiness.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Chapter 088 of 120 | Python 3.11+**

## Mission and learning objectives

Build a safety-first incident-response pipeline that collects redacted diagnostics, correlates signals, proposes a remediation, requires explicit approval, verifies preconditions, applies a narrowly allowlisted **lab-only** action, records a durable audit trail, and supports idempotent retries and recovery. The project uses standard-library Python and synthetic incident fixtures. No production services are changed.

[Hands-on lab](labs/088-incident-response-diagnostics-remediation-sre-dbre-lab.md) · [Standalone executable project](labs/088/README.md).

An explicit handoff keeps responsibility clear when incident command changes. ([3][doc-3])

## 1. Incident automation architecture

```text
Alert / ticket / operator
  -> validated incident ID, service, scope, severity
  -> bounded diagnostic collection (redact credentials/PHI)
  -> correlation by service, incident window and evidence
  -> rule-based candidate action + confidence / blast radius
  -> policy: allowlist + approval + expiry + change window
  -> dry-run plan -> explicit apply
  -> precondition recheck + durable idempotency key
  -> bounded action execution -> postcondition verification
  -> append-only audit events + rollback/escalation
```

**Safety invariant:** a diagnostic signal is never sufficient authorization to change a production system. The chapter lab's only automated action writes a marker into a sandbox directory, demonstrating the control plane without touching external systems.

Automation can make routine operations more consistent. ([4][doc-4])

## 2. Diagnostic collection

Collect the minimum evidence needed to distinguish symptom from cause: service status, time window, deployment version, saturation, error rate, dependencies, database health, and recent changes. Use timeouts and record budgets. Preserve UTC timestamps, provenance, trace/incident IDs and explicit gaps in evidence. Redact tokens, authorization headers, DSNs, private keys and sensitive patient/customer data. A redaction regex is a teaching control, not a substitute for structured allowlisting and data classification.

Python tooling:
- `pathlib` for safe lab paths and evidence artifacts; `json` for structured events.
- `subprocess.run(..., shell=False, timeout=..., check=...)` for narrowly allowlisted diagnostics only; never concatenate user-supplied shell commands.
- `logging` or JSONL audit events for traceability; never log secret-bearing environment variables.
- `psutil` and cloud SDKs can supply metrics, but permissions and resource budgets still apply.

Limit access to secrets to the identities that need them. ([5][doc-5])

## 3. Correlation and causality

Correlate by service, incident ID, time window and dependency. A spike in disk usage alongside query latency is a **hypothesis**, not proof of storage root cause. Compare baseline and post-change data, check whether the signal precedes the symptom, and inspect confounders. For example, Elasticsearch search latency and queue depth may rise together due to storage IOPS pressure; a separate load change may drive both. Do not automate an index deletion from that correlation.

A deterministic scoring function can rank candidate diagnoses. Scores are advisory; explain supporting evidence and missing data. Distinguish event correlation, root-cause hypothesis, approved remediation and verified recovery.

An incident commander coordinates the response. ([3][doc-3])

## 4. Policy and approval gates

Each candidate action requires:
1. A narrowly defined action name, service and environment.
2. Explicit scope and blast-radius estimate.
3. A change ticket or incident ID and authorized approver.
4. A time-bounded approval bound to the **exact plan digest**.
5. Fresh precondition checks immediately before apply.
6. Idempotency and audit evidence.
7. Verification and rollback/escalation.

Never treat an approval flag supplied by an untrusted client as authentication. The lab's `--approval` string is a **simulation**; production requires independently authenticated identity, separation of duties, a signed/recorded approval and an authorization service.

Use an existing private sandbox with trusted parent directories and one writer. Approval must still be valid at the check, with at most one hour left. A matching digest binds the plan fields only. Anyone can supply the simulated approver name. A crash can leave an incomplete marker or a missing audit record. Stop and reconcile both before any retry.

## 5. Idempotency and durable state

An idempotency key identifies a logical operation across retries. Persist the key and plan digest before executing; distinguish `planned`, `approved`, `running`, `succeeded`, `failed` and `unknown`. If a worker crashes after an external side effect but before recording success, a retry can duplicate the action unless the downstream system supports conditional writes or reconciliation. The lab uses exclusive marker-file creation as a local idempotent side effect; it is **not** a distributed exactly-once guarantee.

Use SQLite/PostgreSQL with unique keys and transactional claims for a real coordinator; distributed workers need leases, fencing tokens and recovery of unknown outcomes. ()

## 6. Dry-run and change safety

Dry-run is the default. It validates the plan and emits a redacted JSON proposal without performing remediation. An explicit `--apply` must pass an approved plan digest and a scoped approval. All actions are allowlisted; arbitrary shell commands, Kubernetes deletion, database restart, cloud mutation and credential rotation are excluded from the lab. Enforce a hard execution budget and an emergency stop.

OWASP recommends keeping access tokens out of logs. ([6][doc-6])

## 7. SRE/DBRE production scenarios

| Platform | Diagnostics | Why remediation needs approval |
|---|---|---|
| PostgreSQL | replication lag, lock waits, connection saturation, WAL, disk | Restart/failover can lose availability or data |
| Elasticsearch/OpenSearch | search/fetch latency, rejections, shard allocation, IOPS | Deleting indices or force-merging is irreversible or costly |
| MongoDB | replication lag, WiredTiger cache, elections, disk | Stepdown and reconfig can affect quorum |
| Kafka/MSK | ISR, under-replicated partitions, consumer lag | Broker restart can amplify partition unavailability |
| Kubernetes/EKS/AKS | Pod events, probes, rollout, node pressure | Blind restarts can worsen stateful incidents |
| Snowflake | queueing, warehouse usage, task failures | Warehouse resizing and task changes affect costs/data freshness |

Kafka exposes consumer lag metrics for monitoring. ([7][doc-7]) Google’s four golden signals are latency, traffic, errors and saturation. ([8][doc-8])

## 8. Retry and failure classification

Retry only transient, idempotent reads or actions with verified downstream idempotency. Use capped exponential backoff with jitter and total deadlines; honor Retry-After. Do **not** retry authorization errors, invalid scopes, schema failures or ambiguous external side effects blindly. A timeout during apply produces `unknown` until reconciliation proves whether the action occurred.

## 9. Audit logging and security

Audit each state transition with UTC time, incident ID, service, action, plan digest, actor reference, result and evidence checksum. Use append-only protected storage with restricted access and retention. JSONL on a local filesystem is educational; a production audit store needs tamper evidence, durable writes, access control, central retention and reconciliation. Never include raw secrets, kubeconfigs, DSNs, patient records or token contents.

## 10. Incident simulations

1. Invalid incident ID; 2. invalid service; 3. unauthorized action; 4. stale diagnostic; 5. conflicting evidence; 6. missing diagnostic; 7. secret-bearing evidence; 8. dry-run side-effect check; 9. missing approval; 10. approval-plan mismatch; 11. expired approval; 12. precondition drift; 13. duplicate apply; 14. concurrent apply race; 15. process crash before marker; 16. process crash after marker; 17. audit-write failure; 18. disk full; 19. path traversal; 20. tampered marker; 21. false-positive correlation; 22. dependency outage; 23. rollback failure; 24. alert storm; 25. API 429; 26. PostgreSQL failover risk; 27. Elasticsearch index-deletion risk; 28. MongoDB quorum risk; 29. Kubernetes rollout regression; 30. Snowflake cost spike.

## 11. Troubleshooting and runbooks

**Triage:** establish incident commander, impact and start time; collect sanitized evidence and verify alert freshness.

**Approval failure:** stop; confirm authenticated approver, exact plan digest, scope, expiry and separation of duties. Never bypass.

**Duplicate action:** inspect idempotency record and downstream state; do not blindly re-execute.

**Ambiguous outcome:** mark unknown, reconcile state, inspect durable audit and require human escalation before retry.

**Unexpected side effect:** stop automation, isolate credentials, invoke approved rollback, verify service SLO and document RCA.

**Database incident:** preserve backups and quorum; never automate destructive cleanup or primary restart from a single metric.

## 12. Assessment

The [lab](labs/088-incident-response-diagnostics-remediation-sre-dbre-lab.md) provides real Python files, a JSONL audit trail, simulated approvals, a sandbox-only idempotent action, offline tests, incident drills and a 100-point final assessment. **Publication is not runtime or production certification.**

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-3]
4. Google SRE — [Google SRE - Google Automation For Reliability][doc-4]
5. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-5]
6. OWASP — [Logging - OWASP Cheat Sheet Series][doc-6]
7. Apache Kafka 4.1 — [Monitoring][doc-7]
8. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-8]

### Additional reading for the chapter and lab

9. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-9]
10. psutil — [psutil: Process and System Utilities for Python][doc-10]
11. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-11]
12. Python 3.12 — [hashlib — Secure hashes and message digests][doc-12]
13. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-13]
14. Elastic — [Thread pool settings][doc-14]
15. OpenSearch — [Cluster Health API][doc-15]
16. PostgreSQL current — [Explicit Locking][doc-16]
17. MongoDB — [replSetGetStatus (database command) - Database Manual - MongoDB Docs][doc-17]
18. Snowflake — [WAREHOUSE\_LOAD\_HISTORY][doc-18]
19. Kubernetes — [Deployments][doc-19]
20. AWS Boto3 — [Retries][doc-20]
21. Python 3.12 — [logging — Logging facility for Python][doc-21]
22. Python 3.12 — [unittest — Unit testing framework][doc-22]
23. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-23]
24. Python 3.12 — [json — JSON encoder and decoder][doc-24]
25. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-25]
26. GitHub — [Secure use reference - GitHub Docs][doc-26]

[doc-1]: https://docs.python.org/3.12/library/pathlib.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://sre.google/sre-book/managing-incidents/
[doc-4]: https://sre.google/sre-book/automation-at-google/
[doc-5]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-6]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-7]: https://kafka.apache.org/41/operations/monitoring/
[doc-8]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-9]: https://sre.google/workbook/incident-response/
[doc-10]: https://psutil.readthedocs.io/en/latest/
[doc-11]: https://docs.python.org/3.12/library/os.html
[doc-12]: https://docs.python.org/3.12/library/hashlib.html
[doc-13]: https://docs.python.org/3.12/library/sqlite3.html
[doc-14]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-15]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-16]: https://www.postgresql.org/docs/current/explicit-locking.html
[doc-17]: https://www.mongodb.com/docs/manual/reference/command/replSetGetStatus/
[doc-18]: https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history
[doc-19]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-20]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-21]: https://docs.python.org/3.12/library/logging.html
[doc-22]: https://docs.python.org/3.12/library/unittest.html
[doc-23]: https://docs.python.org/3.12/library/argparse.html
[doc-24]: https://docs.python.org/3.12/library/json.html
[doc-25]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-26]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 087](087-python-infrastructure-monitoring-metrics-alert-automation.md) · [Part 9 directory](../README.md#part-9) · [Next · 089](089-python-reliability-engineering-slo-automation-operational-readiness.md)
