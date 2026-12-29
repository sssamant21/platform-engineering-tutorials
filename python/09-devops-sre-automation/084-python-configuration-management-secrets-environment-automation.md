# Chapter 084 — Python Configuration Management, Secrets and Environment Automation

## Local exercise

Read a language preference from a dictionary of environment settings. Fall back to English and report an invalid language without printing the entire dictionary.

## Choose a language

```python
def language(settings):
    code = settings.get("LANGUAGE", "en")
    if code not in ("en", "es"):
        raise ValueError("Unsupported language")
    return code

print(language({}), language({"LANGUAGE": "es"}))
```

Expected output

```text
en es
```

An absent value gets the default. Try an empty string to trigger the error. Passing the settings in makes the example easy to test. An application could pass `os.environ` without printing the other settings.

A dictionary’s get method supplies a default for a missing key without inserting it. ([1][doc-1])

[Python reference · dictionary lookups](https://docs.python.org/3.12/library/stdtypes.html#mapping-types-dict) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/084-configuration-secrets-environment-automation-sre-dbre-lab.md) · [Next example](085-python-cloud-infrastructure-automation-aws-azure-gcp.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Chapter 084 of 120 | SRE/DBRE**

## Mission

Build a validated, observable and secure configuration pipeline for Python services. Combine TOML, safe YAML, environment variables and explicit command-line overrides with Pydantic Settings v2. Distinguish configuration from secrets, validate before connecting to external services, detect drift, and safely roll out and roll back changes.

**Lab:** [Chapter 084 — Configuration and Secrets Automation](labs/084-configuration-secrets-environment-automation-sre-dbre-lab.md). It contains independently runnable Python files and automated tests. All secrets in the lab are synthetic; no production secret manager or cloud account is required.

Pydantic Settings can read environment variables. ([2][doc-2]) Limit access to secrets to the identities that need them. ([3][doc-3])

## 1. Architecture and trust boundaries

```text
       version-controlled TOML/YAML (nonsecret)
                        |
                 safe parsing
                        |
         defaults < file < environment < CLI
                        |
              Pydantic validation
                        |
       immutable effective configuration
                        |
      redacted diagnostics + config fingerprint
                        |
    service / database client / health readiness
                        |
       audit, canary, rollback, rotation
```

The ordering above is a **deliberate policy** for this chapter. Many libraries choose a different default precedence; document and test yours. Secrets are injected separately from configuration files. A source may be syntactically valid but still unauthorized: validate allowed environments, endpoints, timeouts, feature flags and tenant boundaries.

## 2. TOML and YAML

Python 3.11+ ships `tomllib` for reading TOML; it does not include a TOML writer. TOML is useful for typed application settings:

```toml
service_name = "postgres-health"
environment = "lab"
endpoint = "https://example.invalid/health"
timeout_seconds = 3.0
max_retries = 2
```

YAML is common in Kubernetes, Helm and GitOps. Use `yaml.safe_load` rather than unsafe object construction, reject non-mapping roots and unexpected fields, and bound file size. YAML supports aliases and complex structures; untrusted inputs need additional depth/size and resource controls. Prefer one canonical format for each deployed service and define how merges work. Do not silently combine two conflicting base files.

PyYAML safe_load limits construction to supported safe types. ([4][doc-4]) tomllib.loads parses TOML text into a dictionary. ([5][doc-5])

Chart.yaml contains Helm chart metadata. ([6][doc-6])

## 3. Layered configuration and environment variables

A predictable precedence example:

| Priority | Source | Example | Safety rule |
|---|---|---|---|
| 1 | Typed defaults | `timeout_seconds=3` | Conservative and documented |
| 2 | TOML/YAML file | `max_retries=2` | Reviewed, nonsecret |
| 3 | Environment | `APP_TIMEOUT_SECONDS=5` | Strict allowlist and parsing |
| 4 | Explicit CLI | `--timeout-seconds 6` | Operator-scoped override |

Do not dump the full environment to logs. An unset variable differs from an empty string. Treat boolean parsing explicitly; the string `"false"` is not falsy in Python. Avoid accidental overrides from inherited CI environments. Environment variables are not an ideal place for high-value secrets because they may appear in diagnostics, child processes or debugging tools.

## 4. Pydantic Settings v2

`pydantic-settings` integrates environment-based settings with Pydantic v2 validation. `BaseSettings` normally applies its own source precedence (initialization arguments before environment, dotenv, file secrets and defaults); this chapter's executable loader explicitly merges sources before calling a `BaseModel` so that the policy is visible and testable. Use `ConfigDict(extra="forbid")`, `Field` bounds, `Literal` environment allowlists, `AnyUrl` or custom endpoint validation and `SecretStr` for sensitive values. `SecretStr` masks routine representations but does **not** encrypt data or guarantee secrets cannot leak; never serialize raw values.

The lab merges ordinary values explicitly, then validates them with a Pydantic model. Numeric strings from the environment can be converted. The endpoint check is a syntax policy only. Before any network use, independently authorize the host and destination. Only the fingerprint and list of changed keys reflect an endpoint change in the output. The synthetic token belongs to a separate model.

Pydantic provides SecretStr for handling sensitive strings. ([7][doc-7]) Pydantic can forbid extra input fields. ([8][doc-8])

## 5. Secrets lifecycle

Secrets must be supplied through an approved provider in production (AWS Secrets Manager, Azure Key Vault, HashiCorp Vault, Kubernetes external-secret integration or equivalent). Apply least-privilege IAM/RBAC, scoped identities, short TTLs, rotation, revocation, audit logging and startup fail-closed behavior. Never commit secrets, tokens or production DSNs. File-mounted secrets should have restrictive permissions, a known ownership model and atomic rotation; symlink changes and inode replacement require careful reloading. Avoid printing secret bytes or embedding credentials in URLs.

The lab uses a **synthetic** `SecretStr` value passed in memory. A production secret-provider adapter is an explicit extension; no connector is contacted.

Secrets Manager supports secret rotation. ([9][doc-9]) Kubernetes Secrets store sensitive data and require access controls. ([10][doc-10])

Secret management includes rotation and access control. ([3][doc-3]) Azure Key Vault manages keys, secrets and certificates. ([11][doc-11])

Kubernetes recommends encryption at rest for Secrets. ([12][doc-12]) Vault provides a key-value secrets engine. ([13][doc-13])

## 6. Validation, secure defaults and drift

Validate schema and semantics before opening a network connection. Enforce HTTPS for remote endpoints, prohibit `verify=False`, reject production overrides that disable TLS, and bound retries/timeouts. Configuration drift can be detected by hashing a canonical **redacted, nonsecret** projection; a hash of the entire configuration including secrets risks leakage through offline guessing and is not needed for ordinary drift alerts. Do not infer authorization from a matching fingerprint.

Use a two-phase rollout: validate candidate, emit redacted diff, canary, check error budget and dependent services, promote, then monitor. Roll back to a previously validated version, not an unreviewed file.

Python advises validating parsed URL components before trusting them. ([14][doc-14])

## 7. SRE/DBRE scenarios

- **PostgreSQL:** reject unapproved hosts, validate TLS and connection pool budgets, rotate credentials without exhausting connections.
- **Elasticsearch/OpenSearch:** validate index names, shard/retention thresholds and feature-flagged maintenance windows; do not perform index deletion from a config reload.
- **MongoDB:** validate replica-set and TLS settings; avoid logging connection strings with credentials.
- **Kafka/MSK:** validate SASL/TLS and broker allowlists; treat credentials as secrets.
- **Kubernetes:** compare ConfigMap/Secret mounts, detect rollout drift and avoid printing `Secret` manifests.
- **Snowflake:** validate account/warehouse allowlists and secret-provider identities; reject expensive default concurrency.

A virtual warehouse supplies compute resources. ([15][doc-15]) A ConfigMap holds non-confidential configuration. ([16][doc-16])

serverStatus includes connection statistics. ([17][doc-17]) Kafka reports records-lag-max for the maximum lag across a consumer’s partitions. ([18][doc-18])

## 8. Observability

Track `config_load_success_total`, `config_validation_failure_total`, last successful reload time, config version, approved source, drift events and rotation status. Emit structured events with correlation ID and a redacted fingerprint. Never label metrics with secrets or arbitrary user-provided values. Treat configuration reload as a change with an owner, approval and rollback path.

## 9. Incident simulations

1. Invalid TOML syntax.
2. Unsafe YAML object payload.
3. YAML non-mapping root.
4. Unexpected configuration key.
5. Oversized configuration file.
6. Missing required secret.
7. Secret accidentally printed.
8. Environment override precedence mismatch.
9. Boolean string parsing bug.
10. Timeout outside approved range.
11. Retry storm from excessive retry count.
12. HTTP endpoint without TLS.
13. Wrong production endpoint.
14. Secret rotation without connection refresh.
15. Secret provider outage.
16. Stale ConfigMap mounted into a pod.
17. Drift between staging and production.
18. Inherited CI variable overrides a safe default.
19. Concurrent reload during request processing.
20. Invalid feature flag combination.
21. Rollback to a revoked credential.
22. Database pool exhaustion after config rollout.
23. YAML alias/depth resource exhaustion.
24. Credentials exposed in exception logs.

An incident commander coordinates the response. ([19][doc-19])

## 10. Troubleshooting matrix

| Signal | Likely cause | Response |
|---|---|---|
| Startup validation fails | Missing field, bad type, unknown key | Fix candidate config; do not bypass validator |
| Unexpected endpoint | Override precedence or stale deployment | Inspect redacted source trace and effective endpoint |
| Authentication failure | Expired or rotated secret | Check provider identity and rotation; do not print value |
| TLS error | Trust bundle/hostname mismatch | Repair trust chain; never disable verification |
| Config drift | Multiple rollout versions | Compare approved fingerprints and deployment revisions |
| Increased 5xx after rollout | Unsafe timeout/retry/pool settings | Revert to validated config and check downstream saturation |
| Reload races | Mutable global settings | Use immutable snapshot and controlled swap |

## 11. Runbooks

**Configuration deployment:** review schema, run tests, inspect redacted plan, verify owner and change window, canary, promote and monitor.

**Secret rotation:** confirm provider access, rotate credential, refresh clients/pools, test new identity, revoke old credential after overlap, record audit evidence.

**Validation failure:** fail closed, preserve previous working configuration if already running, alert owner and reject the candidate.

**Config drift:** compare deployment revision and redacted fingerprint, find precedence source, reconcile through GitOps or approved change.

**Incident rollback:** restore last-known-good nonsecret configuration, validate secret references separately, verify SLO and document RCA.

## 12. Hands-on lab and assessment

The [lab](labs/084-configuration-secrets-environment-automation-sre-dbre-lab.md) supplies TOML/YAML examples, `pydantic` v2, `pydantic-settings` v2, an `argparse` CLI, explicit source precedence, redacted JSON output, secret handling, 20+ automated tests, incident exercises, runbooks and a 100-point assessment. Runtime execution and production provider integration are separate validation steps.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. Pydantic — [Settings Management][doc-2]
3. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-3]
4. PyYAML — [PyYAML documentation and safe loading][doc-4]
5. Python 3.12 — [tomllib — Parse TOML files][doc-5]
6. Helm — [Charts][doc-6]
7. Pydantic — [Pydantic Types][doc-7]
8. Pydantic — [Configuration][doc-8]
9. AWS — [What is AWS Secrets Manager? - AWS Secrets Manager][doc-9]
10. Kubernetes — [Secrets][doc-10]
11. Microsoft Learn — [Azure Key Vault Overview - Azure Key Vault][doc-11]
12. Kubernetes — [Good practices for Kubernetes Secrets][doc-12]
13. HashiCorp — [KV - Secrets Engines][doc-13]
14. Python 3 — [urllib.parse — Parse URLs into components][doc-14]
15. Snowflake — [Overview of warehouses][doc-15]
16. Kubernetes — [ConfigMaps][doc-16]
17. MongoDB — [serverStatus (database command) - Database Manual - MongoDB Docs][doc-17]
18. Apache Kafka 4.1 — [Monitoring][doc-18]
19. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-19]

### Additional reading for the chapter and lab

20. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-20]
21. Pydantic — [Strict Mode][doc-21]
22. Pydantic — [Validators][doc-22]
23. Python 3.12 — [hashlib — Secure hashes and message digests][doc-23]
24. Elastic — [Stack monitoring][doc-24]
25. OpenSearch — [Cluster Health API][doc-25]
26. PostgreSQL current — [Connections and Authentication][doc-26]
27. Python 3.12 — [logging — Logging facility for Python][doc-27]
28. Prometheus — [Instrumentation][doc-28]
29. Python 3.12 — [unittest — Unit testing framework][doc-29]
30. Python 3.12 — [venv — Creation of virtual environments][doc-30]
31. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-31]
32. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-32]
33. GitHub — [Secure use reference - GitHub Docs][doc-33]
34. Python 3.12 — [Built-in Types · mapping-types-dict][doc-34]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
[doc-3]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-4]: https://pyyaml.org/wiki/PyYAMLDocumentation
[doc-5]: https://docs.python.org/3.12/library/tomllib.html
[doc-6]: https://helm.sh/docs/topics/charts/
[doc-7]: https://docs.pydantic.dev/latest/api/types/
[doc-8]: https://docs.pydantic.dev/latest/api/config/
[doc-9]: https://docs.aws.amazon.com/secretsmanager/latest/userguide/intro.html
[doc-10]: https://kubernetes.io/docs/concepts/configuration/secret/
[doc-11]: https://learn.microsoft.com/en-us/azure/key-vault/general/overview
[doc-12]: https://kubernetes.io/docs/concepts/security/secrets-good-practices/
[doc-13]: https://developer.hashicorp.com/vault/docs/secrets/kv
[doc-14]: https://docs.python.org/3/library/urllib.parse.html
[doc-15]: https://docs.snowflake.com/en/user-guide/warehouses-overview
[doc-16]: https://kubernetes.io/docs/concepts/configuration/configmap/
[doc-17]: https://www.mongodb.com/docs/manual/reference/command/serverStatus/
[doc-18]: https://kafka.apache.org/41/operations/monitoring/
[doc-19]: https://sre.google/sre-book/managing-incidents/
[doc-20]: https://docs.python.org/3.12/library/os.html
[doc-21]: https://docs.pydantic.dev/latest/concepts/strict_mode/
[doc-22]: https://docs.pydantic.dev/latest/concepts/validators/
[doc-23]: https://docs.python.org/3.12/library/hashlib.html
[doc-24]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-25]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-26]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-27]: https://docs.python.org/3.12/library/logging.html
[doc-28]: https://prometheus.io/docs/practices/instrumentation/
[doc-29]: https://docs.python.org/3.12/library/unittest.html
[doc-30]: https://docs.python.org/3.12/library/venv.html
[doc-31]: https://docs.python.org/3.12/library/argparse.html
[doc-32]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-33]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-34]: https://docs.python.org/3.12/library/stdtypes.html#mapping-types-dict

---

[Previous · 083](083-python-scheduling-background-jobs-reliable-task-automation.md) · [Part 9 directory](../README.md#part-9) · [Next · 085](085-python-cloud-infrastructure-automation-aws-azure-gcp.md)
