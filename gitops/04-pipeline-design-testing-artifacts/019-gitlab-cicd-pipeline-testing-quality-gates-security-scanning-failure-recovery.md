# Chapter 019 — GitLab CI/CD Pipeline Testing, Quality Gates, Security Scanning and Failure Recovery

**Part 04 — Pipeline Design, Testing and Artifacts** | **Chapter 019 / 100**  
**Audience:** SRE, DevSecOps, platform and release engineers  
**Hands-on:** Disposable GitLab project, unprivileged container runner, Python standard library  
**Architecture:** GitLab CI checks source → trusted build publishes immutable image digest → approved GitOps promotion → Argo CD reconciles Dev, Test, Staging and Production namespaces in one Kubernetes cluster.

> **Security note:** This lab uses a synthetic policy check, not a substitute for real SAST, dependency, secret, container or IaC scanning. Do not put real credentials or production deployment access in MR pipelines.

## 1. Objectives

By completing this chapter you will:

1. Design a layered CI quality strategy: syntax, unit, integration, policy and security.
2. Build mandatory gates using explicit DAG dependencies and branch protection.
3. Generate real JUnit results and preserve failure evidence.
4. Distinguish scanning execution, findings, enforcement and approval policy.
5. Configure targeted retries, timeouts, failure handling and recovery.
6. Perform controlled failure injections and confirm release artifacts are blocked.
7. Troubleshoot flaky tests, runner failures, false positives and policy bypasses.
8. Produce a release-readiness evidence record.

## 2. Quality gate architecture

```text
Feature MR
   |
   +--> lint -------------+
   |                      |
   +--> policy -----------+--> package --> verify
   |                      |
   +--> unit tests -------+
   |                      |
   +--> security scan ----+
   |
   +--> nonblocking diagnostics (informational only)
   |
   v
Approved merge to protected main
   |
   v
Trusted build / publish (later chapters)
   |
   v
Reviewed GitOps change with immutable image digest
   |
   v
Argo CD reconciliation
```

A required gate must be both **executed** and **enforced**. A security job that produces a report but uses `allow_failure: true`, is omitted by `rules`, or is not a dependency of the package/release path may not block unsafe changes.

## 3. Testing layers and operational purpose

| Layer | What it catches | Example |
| --- | --- | --- |
| YAML and syntax | Invalid CI or application syntax | GitLab CI Lint, Python compilation |
| Unit | Logic regressions | Python `unittest` |
| Integration | Service and dependency behavior | Disposable test database/API |
| Contract | API/schema incompatibilities | Consumer/provider contract |
| Security | Vulnerabilities and exposed credentials | SAST, dependency, secret scanning |
| Policy | Organization-specific controls | Protected branch, signing, IaC policy |
| Package verification | Missing or corrupted build output | SHA-256, manifest checks |
| Deployment verification | Runtime behavior after release | Argo CD health, smoke tests, SLOs |

This chapter implements syntax, unit, a synthetic policy/security check, and artifact verification. Full integration environments, container scanning and Kubernetes release validation are developed in later chapters.

## 4. Gate semantics

This fragment illustrates the package job only. Use the complete pipeline in Step E for the lab. It defines all four required jobs and the package stage. If you adapt the fragment, verify that the rules include every required job whenever the package job runs.

```yaml
package:
  stage: package
  needs:
    - job: lint
      artifacts: false
    - job: unit_tests
      artifacts: false
    - job: policy_check
      artifacts: false
    - job: security_check
      artifacts: false
  script:
    - python scripts/package.py
```

This makes package creation depend on all four checks. For the protected default branch, set **Allowed to push and merge** to **No one** and grant **Allowed to merge** only to authorized reviewers. Enable **Pipelines must succeed**, keep skipped pipelines blocking and configure required approvals where supported. Review overlapping branch rules and enforce mandatory checks independently of contributor-editable YAML. A `needs` edge controls job scheduling, not merge permissions.

### Failure behavior

- A failed required job blocks dependent jobs by default.
- `allow_failure: true` is suitable only for explicitly informational checks, never an enforcement gate.
- Use `retry` for transient runner/system failures, not deterministic test regressions.
- Use `timeout` to bound hangs.
- Set `when: always` under `artifacts` for ordinary diagnostic paths on success and failure. GitLab attempts to upload report artifacts regardless of job success. Timeouts, runner loss or a missing XML file can still leave no evidence. Keep secrets out of reports.
- Avoid automatic deployment on a green MR; production promotion remains a reviewed GitOps operation.

## 5. Real security scanning integration

GitLab offers CI security templates and reports, with availability, supported analyzers and UI/approval features varying by GitLab edition, version and licensing. Examples include SAST, dependency scanning, secret detection and container scanning. A real enterprise implementation must:

1. Confirm that a supported scanner executes on the intended pipeline source.
2. Inspect its analyzer logs, exit status and produced report.
3. Decide how findings become blocking policy, including severity thresholds, exceptions and approvals.
4. Ensure protected branches cannot bypass enforcement by modifying YAML.
5. Validate with a safe, approved test finding in a disposable project.
6. Track scanner version, signature/database freshness, false positives and scan coverage.

**Critical distinction:** A scanner report displayed in GitLab is not necessarily a blocking gate. Some templates intentionally permit findings without failing the job. Enforcement may require security approval policies or explicit evaluated gates. Never assume a passing scan job means zero vulnerabilities.

### Illustrative template inclusion

```yaml
# Check compatibility, tier and current GitLab documentation before use.
include:
  - template: Jobs/SAST.gitlab-ci.yml
```

The SAST template normally needs a `test` stage. Verify MR support and analyzer rules in your installed release. Inspect the expanded configuration and confirm that an analyzer ran on the intended commit. The lab’s `security_check` dependency only covers the synthetic marker. Adding a template creates no dependency from `package` to the analyzer or its findings policy.

Do not add this illustrative include to the executable standard-library lab unless you have confirmed the analyzer support and runner capacity. Do not use a homegrown text search as a replacement for an actual scanner.

## 6. Hands-on lab — gated pipeline with failure evidence

### Prerequisites

- Fresh private training project initialized with a README on `main`, separate from Chapter 018. Replace the example URL below. Use Python 3.12 locally.
- Nonprivileged runner supporting `python:3.12-slim` and untagged MR and default-branch jobs. For a tagged training runner, set `tags` under `default` to its approved tag.
- GitLab CI Lint access and merge request permissions.
- No real credentials or privileged cluster access.

### Step A — Repository structure

```text
demo-app/
├── .gitlab-ci.yml
├── README.md
├── src/
│   ├── __init__.py
│   └── service.py
├── tests/
│   └── test_service.py
└── scripts/
    ├── __init__.py
    ├── run_tests.py
    ├── policy_check.py
    ├── security_check.py
    ├── package.py
    └── verify.py
```

```bash
git clone https://gitlab.example.com/training/demo-app.git &&
cd demo-app &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch019-quality-gates &&
mkdir -p src tests scripts &&
touch src/__init__.py scripts/__init__.py
```

Keep both `__init__.py` files empty. Save the examples below and run commands from the project root.

`README.md`:

```markdown
# demo-app

Disposable CI quality gates and failure recovery lab.
```

`src/service.py`:

```python
def normalize(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned:
        raise ValueError("value must not be empty")
    return cleaned


def status() -> dict[str, str]:
    return {"status": "ok"}
```

`tests/test_service.py`:

```python
import unittest
from src.service import normalize, status


class ServiceTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("  DEMO  "), "demo")

    def test_empty(self):
        with self.assertRaises(ValueError):
            normalize("  ")

    def test_status(self):
        self.assertEqual(status(), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
```

### Step B — Generate genuine JUnit results

`scripts/run_tests.py`:

```python
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test)


required = {
    "test_service.ServiceTests.test_normalize",
    "test_service.ServiceTests.test_empty",
    "test_service.ServiceTests.test_status",
}
suite = unittest.defaultTestLoader.discover("tests")
result = unittest.TextTestRunner(resultclass=RecordingResult, verbosity=2).run(suite)
missing = required - {case.id() for case in result.passed}
root = ET.Element("testsuite", name="demo-app")


def record(case_id, kind=None, detail=""):
    classname, _, name = case_id.rpartition(".")
    node = ET.SubElement(root, "testcase", classname=classname, name=name)
    if kind:
        ET.SubElement(node, kind, message=kind).text = detail


for case in result.passed:
    record(case.id())
for case, details in result.failures:
    record(case.id(), "failure", details)
for case, details in result.errors:
    record(case.id(), "error", details)
for case, reason in result.skipped:
    record(case.id(), "skipped", reason)
for case, details in result.expectedFailures:
    record(case.id(), "skipped", details)
for case in result.unexpectedSuccesses:
    record(case.id(), "failure", "unexpected success")
if missing:
    message = "Required tests did not pass: " + ", ".join(sorted(missing))
    print(message, file=sys.stderr)
    record("policy.required_tests", "failure", message)

root.set("tests", str(len(root)))
for kind in ("failure", "error", "skipped"):
    key = "skipped" if kind == "skipped" else kind + "s"
    root.set(key, str(len(root.findall("testcase/" + kind))))

Path("reports").mkdir(exist_ok=True)
ET.ElementTree(root).write("reports/junit.xml", encoding="utf-8", xml_declaration=True)
sys.exit(0 if result.wasSuccessful() and not missing else 1)
```

Run `python -m scripts.run_tests` from the repository root so `src` is importable without a custom `PYTHONPATH`. JUnit XML displays results. The exit code controls the job. This small reporter adds a separate `policy.required_tests` failure when any named test fails, skips or disappears, including zero discovered tests. Update the reviewed list when renaming tests. Use a maintained JUnit reporter for large production test suites.

### Step C — Policy and synthetic security checks

`scripts/policy_check.py`:

```python
from pathlib import Path

required = [
    Path("README.md"),
    Path(".gitlab-ci.yml"),
    Path("src/__init__.py"),
    Path("src/service.py"),
    Path("scripts/__init__.py"),
    Path("scripts/run_tests.py"),
    Path("scripts/package.py"),
    Path("scripts/verify.py"),
    Path("tests/test_service.py"),
]
missing = [str(path) for path in required if not path.is_file()]
if missing:
    raise SystemExit(f"FAIL: required files missing: {missing}")
print("PASS: repository policy")
```

`scripts/security_check.py`:

```python
from pathlib import Path

# Synthetic training sentinel only: not a real secret scanner.
marker = "DEMO_FORBIDDEN_MARKER_123"
for folder in ("src", "tests"):
    for path in Path(folder).rglob("*.py"):
        if marker in path.read_text(encoding="utf-8"):
            raise SystemExit(f"FAIL: synthetic marker in {path}")
print("PASS: synthetic security policy")
```

### Step D — Package and verify

`scripts/package.py`:

```python
import hashlib
import json
import os
from pathlib import Path
import tarfile

if any(not os.environ.get(key, "").strip() for key in ("CI_COMMIT_SHA", "CI_PIPELINE_ID")):
    raise SystemExit("Missing commit or pipeline identity")
if Path("src").is_symlink():
    raise SystemExit("Use the regular source directory in this checkout")

out = Path("dist")
out.mkdir(exist_ok=True)
archive = out / "demo-app.tar.gz"
with tarfile.open(archive, "w:gz") as tar:
    for name in ("src/__init__.py", "src/service.py"):
        path = Path(name)
        if path.is_symlink() or not path.is_file():
            raise SystemExit(f"Invalid source: {name}")
        tar.add(path, arcname=name, recursive=False)

sha = hashlib.sha256(archive.read_bytes()).hexdigest()
(out / "SHA256SUMS").write_text(f"{sha}  {archive.name}\n", encoding="utf-8")
(out / "manifest.json").write_text(json.dumps({
    "application": "demo-app",
    "commit": os.environ["CI_COMMIT_SHA"],
    "pipeline": os.environ["CI_PIPELINE_ID"],
    "sha256": sha,
}, indent=2) + "\n", encoding="utf-8")
print("PASS: package created")
```

`scripts/verify.py`:

```python
import hashlib
import tarfile
import json
import os
from pathlib import Path

def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise SystemExit("Duplicate manifest field")
    return fields


if any(not os.environ.get(key, "").strip() for key in ("CI_COMMIT_SHA", "CI_PIPELINE_ID")):
    raise SystemExit("Missing commit or pipeline identity")
if Path("src").is_symlink():
    raise SystemExit("Use the regular source directory in this checkout")

out = Path("dist")
archive = out / "demo-app.tar.gz"
manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"),
                  object_pairs_hook=unique_fields)
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
expected = {
    "application": "demo-app",
    "commit": os.environ["CI_COMMIT_SHA"],
    "pipeline": os.environ["CI_PIPELINE_ID"],
    "sha256": digest,
}
if manifest != expected:
    raise SystemExit("package manifest mismatch")
if (out / "SHA256SUMS").read_text(encoding="utf-8") != f"{digest}  {archive.name}\n":
    raise SystemExit("checksum file mismatch")
with tarfile.open(archive, "r:gz") as tar:
    if tar.getnames() != ["src/__init__.py", "src/service.py"]:
        raise SystemExit("Unexpected archive contents")
    for member in tar.getmembers():
        source = Path(member.name)
        if not member.isfile() or source.is_symlink() or not source.is_file():
            raise SystemExit("Expected regular source files")
        stream = tar.extractfile(member)
        if stream is None or stream.read() != source.read_bytes():
            raise SystemExit("Package differs from checkout")
print("PASS: package integrity")
```

Reject duplicate JSON keys before comparing the manifest. The default Python decoder keeps the final value for a repeated key. Both jobs require nonblank commit and pipeline identifiers. Use the example exports only in the local subshell. In GitLab, retain the predefined values and prevent overrides. Matching metadata establishes consistency with the job environment, not publisher identity.

The verifier checks the expected regular files against the checkout without extracting them to disk. A matching checksum detects accidental changes. A compromised producer can replace the archive and its metadata together. Treat MR artifacts as untrusted and verify independently signed provenance before release.

### Step E — GitLab CI configuration

`.gitlab-ci.yml`:

```yaml
workflow:
  rules: &lab_rules
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages: [validate, test, package, verify]

default:
  image: python:3.12-slim
  interruptible: true

variables:
  PYTHONDONTWRITEBYTECODE: "1"

lint:
  rules: *lab_rules
  stage: validate
  script:
    - python -m compileall -q src tests scripts
    - test -s README.md
  timeout: 5m

policy_check:
  rules: *lab_rules
  stage: validate
  script:
    - python scripts/policy_check.py

security_check:
  rules: *lab_rules
  stage: validate
  script:
    - python scripts/security_check.py

unit_tests:
  rules: *lab_rules
  stage: test
  needs:
    - job: lint
      artifacts: false
  script:
    - python -m scripts.run_tests
  timeout: 10m
  retry:
    max: 1
    when:
      - runner_system_failure
  artifacts:
    when: always
    reports:
      junit: reports/junit.xml
    paths:
      - reports/junit.xml
    expire_in: 7 days

package:
  rules: *lab_rules
  stage: package
  needs:
    - job: lint
      artifacts: false
    - job: policy_check
      artifacts: false
    - job: security_check
      artifacts: false
    - job: unit_tests
      artifacts: false
  script:
    - python scripts/package.py
  artifacts:
    paths:
      - dist/demo-app.tar.gz
      - dist/SHA256SUMS
      - dist/manifest.json
    expire_in: 7 days

verify:
  rules: *lab_rules
  stage: verify
  needs:
    - job: package
      artifacts: true
  script:
    - python scripts/verify.py
```

The YAML anchor applies the same MR and default-branch push rules to the workflow and all six jobs. A feature push without an open MR is excluded. Tests can start once lint succeeds while the other two validation jobs are still running. Only `runner_system_failure` on `unit_tests` gets one automatic retry.

**Enforcement:** `package` cannot run until all four mandatory checks pass. No job has `allow_failure: true`; no job deploys or publishes to production.

### Step F — Local validation

```bash
(
set -e
export CI_COMMIT_SHA=local-checkout CI_PIPELINE_ID=local-run
python -m compileall -q src tests scripts
python scripts/policy_check.py
python scripts/security_check.py
python -m scripts.run_tests
python scripts/package.py
python scripts/verify.py
)
```

Check the exit status before continuing. A failed run can leave older local output in `dist/`. Use a clean checkout for each failure experiment.

Expected:

```text
PASS: repository policy
PASS: synthetic security policy
Ran 3 tests
OK
PASS: package created
PASS: package integrity
```

### Step G — MR pipeline

```bash
git add .gitlab-ci.yml README.md src/*.py tests/*.py scripts/*.py &&
git diff --cached --check &&
git diff --cached
```

Stop if the staged diff contains unexpected changes. After reviewing it, publish the training branch.

```bash
git commit -m "ci: implement mandatory quality gates and recovery tests" &&
git push -u origin feature/ch019-quality-gates
```

Open an MR into `main` and validate the configuration with GitLab CI Lint. Default-branch push simulation cannot establish MR behavior. Check the actual MR pipeline before accepting the result.

Expected:

```text
lint             passed
policy_check     passed
security_check   passed
unit_tests       passed
package          passed
verify           passed
```

Inspect the DAG graph and the JUnit report. Record pipeline ID, job durations, artifact checksum and runner identity.

## 7. Failure-injection experiments

Use disposable MRs only. Push one change per experiment, capture the job states and evidence, then push the restoration and confirm a green pipeline. Never merge these experiments.

### Experiment 1 — Unit-test regression

Change the expected normalized result in `test_normalize` from `"demo"` to `"wrong"`. Commit and push.

Expected: `unit_tests` fails and produces a JUnit failure; `package` and `verify` do not run. Restore and rerun.

### Experiment 2 — Security gate violation

Add the harmless marker `DEMO_FORBIDDEN_MARKER_123` to a comment in `src/service.py`. Commit and push.

Expected: `security_check` fails and blocks packaging. Remove marker and rerun.

### Experiment 3 — Missing artifact

In a separate disposable MR with a clean runner checkout and no cached or tracked `dist/`, temporarily set `verify.needs[0].artifacts` to `false`.

Expected: verification fails due to missing `dist` files. Restore `true` and confirm recovery.

### Experiment 4 — Runner outage

Give `lint` a unique tag that no project, group or instance runner matches. Confirm the job stays pending, inspect runner eligibility, cancel that pipeline and restore the tag configuration. This simulates unavailable capacity without pausing runners. A pending job has not started and does not exercise the job retry policy.

### Experiment 5 — Gate bypass attempt

In a disposable MR, assign only `security_check` the unmatched tag from Experiment 4. Confirm `package` waits. Cancel that run, then remove only the `security_check` edge from `package.needs` and push again. With sufficient runner capacity the other three gates can finish and `package` can run while the security job remains pending. The overall pipeline still cannot succeed. Cancel the experiment and restore both the tag configuration and dependency.

**Important:** A contributor able to edit `.gitlab-ci.yml` can alter MR checks. Protected branch rules, required approvals, centrally governed security policies and trusted release validation must defend against such modifications.

## 8. Failure classification and retry policy

| Failure | Retry? | Response |
| --- | --- | --- |
| Assertion failure | No automatic retry | Fix code or test |
| Deterministic policy violation | No | Fix violation |
| Runner system failure | Limited retry | Inspect runner health |
| Registry transient 5xx | Limited, bounded retry | Check registry status |
| Authentication denied | No blind retry | Fix identity/permissions |
| Resource quota exceeded | Usually no | Review requests and capacity |
| Timeout | Investigate first | Identify slow/hung work |
| Flaky integration test | Quarantine with owner and expiry, not silent bypass | Remove flakiness |

Use retries sparingly; repeated retries can hide infrastructure degradation and increase CI costs.

## 9. Observability and quality SLOs

Track these independently:

- **CI infrastructure availability:** Ability to create and execute jobs, excluding code failures.
- **Quality gate coverage:** Percentage of required MRs with all mandated checks present and enforced.
- **Security scanner coverage:** Repositories, languages, dependencies and artifact types actually scanned.
- **Pipeline duration p95:** Time from pipeline creation to terminal state.
- **Runner queue time p95:** Time waiting for eligible runner.
- **Flaky-test rate:** Tests that fail then pass without source changes.
- **Artifact integrity failures:** Missing/corrupt output incidents.
- **Mean time to restore CI:** Time from infrastructure fault detection to validated recovery.

Set numeric thresholds from observed baselines. Do not interpret a passing pipeline as proof of zero security risk.

## 10. Troubleshooting runbook

| Symptom | Likely cause | Safe action |
| --- | --- | --- |
| Scan job succeeds despite findings | Informational template/report-only behavior | Verify enforcement/approval policy |
| Package starts too early | Missing `needs` edge | Restore dependency and review changes |
| Unit tests fail intermittently | Flaky test or nondeterministic environment | Reproduce and isolate root cause |
| JUnit report missing | Wrong path/XML or early failure | Inspect artifact upload and test runner |
| Pipeline not created | `workflow: rules` mismatch | CI Lint and source verification |
| Job pending | Runner tags, protection or capacity | Inspect runner eligibility |
| Artifact checksum mismatch | Corruption or wrong artifact | Stop release, rebuild and investigate |
| Security job skipped | `rules`, unsupported analyzer or policy issue | Fix coverage and block release |
| Secrets in logs | Unsafe debugging or untrusted code | Revoke/rotate, contain and investigate |
| Retry storm | Broad retry configuration | Limit retries and diagnose root cause |

## 11. Incident response and rollback

1. Identify affected MR, commit, pipeline, first failed job and runner.
2. Determine whether failure is code, infrastructure, security or policy related.
3. Preserve authorized nonsecret logs and test reports.
4. For suspected credential exposure, quarantine runner and revoke/rotate identities.
5. Correct the issue through a reviewed MR.
6. Rerun required gates and verify artifacts.
7. If an unsafe change reached protected main, use an approved revert MR.
8. If an image has already been promoted, restore the last known-good **immutable digest** via approved GitOps rollback, and verify Argo CD/application health.

Do not rely on CI reruns alone to undo changes already reconciled into Kubernetes.

## 12. Acceptance checklist

- [ ] CI YAML validates in GitLab CI Lint.
- [ ] All six jobs pass on a clean MR.
- [ ] Unit regression fails with genuine JUnit evidence.
- [ ] Security synthetic marker blocks packaging.
- [ ] Missing artifact causes verification failure.
- [ ] Runner unavailability diagnosed without disrupting shared infrastructure.
- [ ] Removing a required gate is recognized as a governance vulnerability.
- [ ] Retry policy distinguishes transient and deterministic failures.
- [ ] Security scanning and enforcement are understood as separate controls.
- [ ] Protected branch approvals and centrally governed policies reviewed.
- [ ] No production credentials or deployment access in MR jobs.
- [ ] Actual job timings, runner details and checksums recorded.
- [ ] Recovery and reviewed rollback documented.

## 13. Evidence template

```text
CHAPTER 019 — QUALITY GATES AND FAILURE RECOVERY
GitLab version/tier:
Project / MR:
Commit SHA:
Pipeline ID:
Runner:
CI Lint:
Lint:
Policy:
Security:
Unit tests / JUnit:
Package:
Verify / SHA256:
Test regression negative test:
Security marker negative test:
Missing artifact negative test:
Runner outage negative test:
Gate bypass review:
Scanner execution vs enforcement review:
Observed queue p95:
Observed pipeline duration p95:
Recovery MR:
Reviewer:
Open risks and owners:
```

## 14. Knowledge checks

1. Why is a successful security scanning job not necessarily a blocking security policy?
2. How can `allow_failure` undermine a mandatory quality gate?
3. Why must packaging explicitly depend on all required checks?
4. When is automatic retry appropriate?
5. Why should real test failures be reflected in both job status and JUnit?
6. What prevents contributors from removing security checks from their own CI YAML?
7. How is CI recovery different from rolling back an Argo CD deployment?

## 15. Completion

**Pass:** You validate a six-job pipeline, demonstrate mandatory quality gates with controlled failures, verify artifacts, distinguish scanning from enforcement, and document an actionable recovery procedure.

## Official references

- [GitLab predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)
- [Python archive member inspection](https://docs.python.org/3.12/library/tarfile.html)
- [GitLab CI/CD YAML reference](https://docs.gitlab.com/ci/yaml/)
- [Unit test reports](https://docs.gitlab.com/ci/testing/unit_test_reports/)
- [Job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Job artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [GitLab SAST](https://docs.gitlab.com/user/application_security/sast/)
- [Merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [Runner configuration](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Protected branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [Python 3.12 unittest](https://docs.python.org/3.12/library/unittest.html)

---

[← Previous · 018](018-gitlab-cicd-reusable-pipelines-includes-templates-child-pipelines.md) · [GitOps index](../README.md) · [Next · 020 →](020-enterprise-gitlab-pipeline-design-testing-runner-operations-capstone.md)
