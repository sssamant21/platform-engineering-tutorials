# Chapter 069 — Python Security Testing and Dependency Auditing

## Reject an unexpected value

```python
allowed = {"csv", "json"}
print("html" in allowed)
```

Expected output is `False`.

Turn this check into a test that rejects empty input and unsupported formats.

The in operator checks whether an element belongs to a set. ([1][doc-1])

## Reject unsupported export choices

Give the function a clear contract. Only lowercase CSV and JSON format names are valid. Raise an exception even when Python runs with assertions disabled.

Save this block as `test_example.py`. Run `python -m pytest -q test_example.py` after the [one-time setup](reading-goal/README.md).

```python
import pytest

def export_format(name):
    if not isinstance(name, str) or name not in {"csv", "json"}:
        raise ValueError("Unsupported format")
    return name

@pytest.mark.parametrize("name", ["", "html", None, []])
def test_rejected(name):
    with pytest.raises(ValueError, match="Unsupported format"):
        export_format(name)

def test_allowed():
    assert export_format("csv") == "csv"
```

Expect five passes. Checking the type first keeps an unhashable list out of the set lookup. Dependency auditing answers a separate question. From the project directory install `pip-audit` and run `python -m pip_audit -r requirements.txt`. This queries known advisories for the resolved packages. An unavailable advisory service leaves the check incomplete.

pytest.raises checks an expected exception. ([2][doc-2]) pip-audit reports known vulnerabilities in Python packages. ([3][doc-3])

Parametrization runs one test with multiple input sets. ([4][doc-4])

[Reference for this lesson](https://pypi.org/project/pip-audit/) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/070-testing-debugging-code-quality-capstone.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+ | 9–12 hours**

## Objectives
Build secure SRE/DBRE automation and enforce layered controls: Bandit static security scanning, pip-audit dependency vulnerability checks, secrets detection, secure subprocess invocation, strict input validation, artifact provenance, automated tests, and fail-closed CI gates.

## Architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka inputs
  -> schema validation + numeric bounds + allowlisted command templates
  -> subprocess.run(argv, shell=False, timeout=..., check=True)
  -> redacted event summaries + offline unit tests
  -> Bandit SAST -> pip-audit SCA -> secrets scanner
  -> trusted CI + review + signed/pinned dependency provenance
  -> controlled release (no live cluster access in this lab)
```

The default subprocess invocation avoids an implicit shell. ([5][doc-5]) PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6])

## 1. Threat model and trust boundaries
A maintenance automation tool may consume tickets, configuration files, environment variables, command output and network responses. Treat all of these as untrusted. Protect credentials, database data, operational privileges and CI tokens. Key risks: shell injection, path traversal, secret disclosure, dependency compromise, malicious packages, unsafe deserialization, privilege escalation, SSRF and accidental destructive execution.

## 2. Bandit security linting
Bandit statically inspects Python source for common security anti-patterns. Run `bandit -r . -x .venv -ll` for medium/high findings and `bandit -r . -x .venv` for full review. Rules such as subprocess-shell usage, hardcoded credentials, insecure temporary files and unsafe pickle deserve triage. A clean Bandit report **does not prove** absence of vulnerabilities. Treat suppression comments as reviewable exceptions with owner, justification and expiry.

## 3. pip-audit dependency auditing
`pip-audit -r requirements.txt` checks declared packages against vulnerability advisories; `python -m pip_audit` can audit the current environment. Network access and advisory availability may affect results. Avoid `--ignore-vuln` unless documented and time-limited. Audit direct and transitive dependencies, include lockfiles and SBOMs, and maintain a response plan for critical CVEs. Advisory findings are not automatically exploitable in your usage, but require triage.

Only audit trusted requirements. Resolving dependencies may execute build code and contact external services. Review skipped packages and errors separately from findings. A successful audit covers known advisories for the versions resolved at that time. It cannot certify that packages are benign.

## 4. Secrets detection
Secrets may appear in source, configuration, test fixtures, commit history and CI logs. Use a dedicated scanner such as Gitleaks or detect-secrets with reviewed baselines and canary tests. Keep real credentials out of lab data. Redact both field names and values where practical, but prefer an allowlist of safe fields over attempting to scrub arbitrary free text. If exposure occurs, rotate credentials; deleting a Git line does not erase leaked Git history.

Gitleaks scans for exposed secrets. ([7][doc-7])

## 5. Safe subprocess execution
Avoid `shell=True`, string-built shell commands and `os.system`. Construct a fixed executable and argv list from allowlisted options. Use `subprocess.run(..., shell=False, check=True, timeout=..., capture_output=True, text=True)`; set a trusted executable path and constrained environment for production. Do not rely on quoting to secure untrusted shell fragments. Apply least privilege and resource/time limits; handle `TimeoutExpired`, `CalledProcessError` and `OSError` without leaking command output or credentials.

`capture_output=True` buffers both streams. A length check after completion limits what you return, not peak memory. Use the example only with the fixed, small-output commands. Process creation can also delay timeout reporting.

The subprocess module reports an expired timeout with TimeoutExpired. ([5][doc-5])

## 6. Runtime input validation
Type hints are not runtime validation. Reject unknown keys, invalid identifiers, booleans masquerading as numbers, NaN/Infinity, negative values, oversized batches and unrecognized metric units. Use explicit policy tables and bound maximum input size. Do not log raw payloads or return sensitive errors.

Type annotations alone do not enforce argument types at runtime. ([8][doc-8])

## 7. Supply-chain security
Pin dependencies and hashes in approved lockfiles, verify package provenance, review maintainers and licenses, minimize dependencies, produce an SBOM and retain build attestations. Pin GitHub Actions to reviewed commit SHAs, restrict workflow permissions and never expose production secrets to untrusted PRs. Run SAST, SCA and secret scans in CI before artifact promotion. Keep the lab offline and synthetic; any installation/audit step may require package-index or advisory network access.

Restrict workflow token permissions to those required by the job. ([9][doc-9]) Workflow permissions control the scope of the GitHub token. ([10][doc-10])

Hash-checking mode requires hashes for all requirements. ([11][doc-11])

## 8. Production incident scenarios
1. PostgreSQL cleanup ticket contains a malicious index identifier: validate against a strict allowlist and require human approval.
2. Elasticsearch diagnostic script interpolates a user query into a shell: replace with argv and fixed templates.
3. Kafka lag exporter includes an API token in stderr: return sanitized error codes, not raw output.
4. New transitive package has a critical CVE: block release pending risk review or approved exception.
5. Credential appears in a commit: revoke and rotate it, investigate history and affected systems.
6. CI job runs with broad write permission: reduce to `contents: read` and isolate privileged deployment.
7. External command hangs: enforce a timeout and bounded output.
8. Malformed telemetry includes NaN: reject before alert calculations.
9. Malicious dependency tries to run during install: use approved mirrors and isolated builders.
10. Security scan is bypassed locally: required CI status checks remain authoritative.

Kafka exposes consumer lag metrics for monitoring. ([12][doc-12]) Additional replicas may increase search throughput depending on available resources. ([13][doc-13])

## 9. Troubleshooting
| Symptom | Root cause | Response |
|---|---|---|
| Bandit warning | Potential unsafe API | Investigate, remediate, document exception |
| pip-audit reports CVE | Vulnerable dependency | Patch/pin, test compatibility, triage |
| pip-audit cannot reach advisory source | Network/proxy outage | Fail closed for release; retry on trusted runner |
| Secrets scan false positive | Test fixture looks like key | Use synthetic fixture and narrowly scoped allowlist |
| Command timeout | Hung child process | Enforce timeout, inspect safe metadata, retry under policy |
| Command not found | Incorrect executable path | Verify approved executable and PATH |
| Input rejected | Schema/metric drift | Fix upstream contract; do not disable validation |
| CI differs from laptop | Tool/version drift | Use approved lockfile and reproducible runner |
| Dependency confusion | Untrusted index configuration | Pin index and verify artifact provenance |

Bandit can scan directories recursively. ([14][doc-14])

## 10. Production runbooks
**Security gate failure:** stop promotion, preserve sanitized evidence, assign severity/owner, remediate and rerun tests and scans.

**Critical dependency advisory:** identify affected versions and usage, assess exposure, upgrade or apply a time-bound exception with compensating controls, rebuild and verify.

**Secret exposure:** revoke/rotate immediately, restrict logs and artifacts, review access and Git history, notify security and document impact.

**Suspected command injection:** disable affected automation, remove shell interpolation, constrain executable/arguments, rerun adversarial tests and restore only after approval.

**Rollback:** revert to approved source and dependency lock, rerun quality/security gates, verify service health and record change authorization.

## 11. Hands-on lab
[Chapter 069 — Security Testing and Dependency Auditing SRE/DBRE Lab](labs/069-security-testing-dependency-auditing-sre-dbre-lab.md) includes complete executable code, unit tests, scanner commands, CI template, 12 failure exercises, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. pytest — [How to write and report assertions in tests][doc-2]
3. PyPI — [pip-audit · PyPI][doc-3]
4. pytest — [How to parametrize fixtures and test functions][doc-4]
5. Python 3.12 — [subprocess — Subprocess management][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. gitleaks/gitleaks — [Project documentation][doc-7]
8. Python 3.12 — [typing — Support for type hints][doc-8]
9. GitHub — [Secure use reference - GitHub Docs][doc-9]
10. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-10]
11. pip — [Secure installs - pip documentation v26.3.1][doc-11]
12. Apache Kafka 4.1 — [Monitoring][doc-12]
13. Elastic — [Tune Elasticsearch for search speed][doc-13]
14. Bandit — [bandit][doc-14]

### Additional reading for the chapter and lab

15. Python 3.12 — [math — Mathematical functions][doc-15]
16. Python 3.12 — [re — Regular expression operations][doc-16]
17. Python 3.12 — [unittest — Unit testing framework][doc-17]
18. Python 3.12 — [unittest.mock — mock object library][doc-18]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.pytest.org/en/stable/how-to/assert.html
[doc-3]: https://pypi.org/project/pip-audit/
[doc-4]: https://docs.pytest.org/en/stable/how-to/parametrize.html
[doc-5]: https://docs.python.org/3.12/library/subprocess.html
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://github.com/gitleaks/gitleaks
[doc-8]: https://docs.python.org/3.12/library/typing.html
[doc-9]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-10]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-11]: https://pip.pypa.io/en/stable/topics/secure-installs/
[doc-12]: https://kafka.apache.org/41/operations/monitoring/
[doc-13]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-14]: https://bandit.readthedocs.io/en/latest/man/bandit.html
[doc-15]: https://docs.python.org/3.12/library/math.html
[doc-16]: https://docs.python.org/3.12/library/re.html
[doc-17]: https://docs.python.org/3.12/library/unittest.html
[doc-18]: https://docs.python.org/3.12/library/unittest.mock.html

---

[Previous · 068](068-python-static-analysis-linting-code-quality-automation.md) · [Part 7 directory](../README.md#part-7) · [Next · 070](070-testing-debugging-code-quality-capstone.md)
