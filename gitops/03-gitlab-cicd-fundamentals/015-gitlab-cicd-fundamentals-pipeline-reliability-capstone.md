# Chapter 015 — GitLab CI/CD Fundamentals and Pipeline Reliability Capstone

**Part 03 — Final Capstone** | **Chapter 015 / 100**  
**Role:** SRE / Infrastructure / Platform Engineering  
**Scope:** GitLab CI configuration, pipeline reliability, runner operations, governance and safe failure recovery  
**Lab environment:** Disposable private GitLab project, unprivileged container runner, Python standard library  
**Reference deployment model:** GitLab CI → immutable artifact → approved GitOps promotion → Argo CD → Dev/Test/Staging/Prod namespaces in one Kubernetes cluster

> **Safety:** This is a nonproduction lab. No cloud keys, real secrets, production kubeconfigs, customer data, privileged runner sockets or actual deployments are needed.

## 1. Capstone objectives

This project integrates Chapters 011–014. By the end, you will demonstrate:

1. Correct `workflow: rules` for merge-request and default-branch pipelines.
2. Job-level rules, stage ordering, and explicit DAG `needs` dependencies.
3. Safe variable handling, including precedence and protected-ref considerations.
4. Genuine unit-test reporting through JUnit XML.
5. Artifact production, checksum verification, access and retention review.
6. Cache isolation and resilience to cache misses.
7. Negative testing for failing tests, policy violations, missing artifacts and runner unavailability.
8. Operational evidence, measurable reliability SLOs, incident response and rollback.

## 2. Architecture and trust boundaries

The merge request (MR) pipeline starts compilation and policy checks independently. Tests can start once compilation passes. Packaging waits for compilation, policy and tests, then verification checks the downloaded files against a fresh checkout. On merge, a push to protected main runs the same five jobs.

A later trusted workflow publishes an image digest and proposes a separate GitOps change. This lab ends at verification.

**Separation of duties:** Passing CI does not authorize production release. GitOps production changes need independent approval, Argo CD RBAC and Kubernetes permissions. Namespace separation is not equivalent to cluster isolation.

## 3. Enterprise acceptance targets

| Domain | Target |
| --- | --- |
| Pipeline creation | MR and default-branch events only, as configured |
| Quality gates | All required jobs must pass before packaging |
| Tests | Actual tests pass; failures surface in JUnit and job status |
| Policy | Synthetic forbidden marker blocks packaging |
| Artifacts | Explicit producer/consumer dependencies and checksum verification |
| Secrets | No real credentials in YAML, jobs, logs, artifacts or caches |
| Runner | Nonprivileged execution, documented capacity and trust tier |
| Reliability | Capture real baseline and define alert thresholds |
| Recovery | Failure injection, diagnosis, recovery and reviewed revert documented |

## 4. Repository layout

Initialize a fresh private training project with a README on protected `main`. Use Git, Bash (Git Bash on Windows), Python 3.12 and an isolated Docker or Kubernetes runner accepting untagged jobs. Arrange an independent reviewer and authorized merger. Enable **Pipelines must succeed**. Replace the URL below and confirm the remote before editing. Stop on any unexpected error.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch015-pipeline-capstone &&
mkdir -p src tests scripts docs &&
touch src/__init__.py tests/__init__.py scripts/__init__.py &&
printf '__pycache__/\n*.pyc\ndist/\nreports/\n.cache/\n' > .gitignore
```

```text
demo-app/
├── .gitignore
├── .gitlab-ci.yml
├── README.md
├── src/
│   ├── __init__.py
│   └── service.py
├── tests/
│   ├── __init__.py
│   └── test_service.py
├── scripts/
│   ├── __init__.py
│   ├── policy.py
│   ├── run_tests.py
│   ├── package.py
│   └── verify.py
└── docs/
    └── RUNBOOK.md
```

Leave the three `__init__.py` files empty. Run Python modules from the project root.

## 5. Application and tests

`src/service.py`:

```python
def normalize_name(name: str) -> str:
    value = name.strip()
    if not value:
        raise ValueError("name cannot be blank")
    return value.lower()


def health() -> dict[str, str]:
    return {"status": "ok"}
```

`tests/test_service.py`:

```python
import unittest
from src.service import normalize_name, health


class ServiceTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_name("  DEMO  "), "demo")

    def test_blank_name(self):
        with self.assertRaises(ValueError):
            normalize_name("  ")

    def test_health(self):
        self.assertEqual(health(), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
```

## 6. Policy check

`scripts/policy.py`:

```python
from pathlib import Path

required = [
    Path("README.md"),
    Path(".gitlab-ci.yml"),
    Path("src/service.py"),
    Path("tests/test_service.py"),
    Path("docs/RUNBOOK.md"),
    Path("scripts/policy.py"),
    Path("scripts/run_tests.py"),
    Path("scripts/package.py"),
    Path("scripts/verify.py"),
]
missing = [str(path) for path in required if path.is_symlink() or not path.is_file() or not path.read_bytes().strip()]
if missing:
    raise SystemExit(f"FAIL: invalid or missing required files: {missing}")

marker = b"DEMO_FORBIDDEN_" + b"MARKER_123"
for folder in ("src", "tests", "scripts"):
    for path in Path(folder).rglob("*.py"):
        if path.is_symlink() or not path.is_file():
            raise SystemExit("FAIL: unexpected Python file type")
        if marker in path.read_bytes():
            raise SystemExit(f"FAIL: synthetic policy marker in {path}")

print("PASS: required files and synthetic policy")
```

This is a deliberately narrow training check, **not** a real secret detector. Production secret detection and supply-chain scanning are separate controls.

## 7. Real JUnit report generator

`scripts/run_tests.py`:

```python
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

names = ("test_normalize", "test_blank_name", "test_health")
group = "tests.test_service.ServiceTests"
root = ET.Element("testsuite", name="demo-app", tests=str(len(names)))
counts = {"failure": 0, "error": 0, "skipped": 0}
runner = unittest.TextTestRunner(verbosity=2)
for name in names:
    suite = unittest.defaultTestLoader.loadTestsFromName(f"{group}.{name}")
    start = time.perf_counter()
    result = runner.run(suite)
    case = ET.SubElement(root, "testcase", classname=group, name=name,
                         file="tests/test_service.py",
                         time=f"{time.perf_counter() - start:.6f}")
    if result.errors or result.testsRun != 1 or result.unexpectedSuccesses:
        outcome = "error"
    elif result.failures or result.expectedFailures:
        outcome = "failure"
    elif result.skipped:
        outcome = "skipped"
    else:
        continue
    counts[outcome] += 1
    ET.SubElement(case, outcome).text = f"Required case {name}: {outcome}"

for key, value in counts.items():
    root.set("skipped" if key == "skipped" else key + "s", str(value))
Path("reports").mkdir(exist_ok=True)
ET.ElementTree(root).write("reports/junit.xml", encoding="utf-8", xml_declaration=True)
raise SystemExit(1 if any(counts.values()) else 0)
```

This fixed list runs the three named cases once each. Missing methods produce errors. Skipped cases are reported and also fail the lab. Add new required tests to the list explicitly. For large production suites, use a maintained JUnit reporting library.

## 8. Package and verify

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
        if Path(name).is_symlink() or not Path(name).is_file():
            raise SystemExit("Expected regular source files")
        tar.add(name, arcname=name)

digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(out / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
(out / "manifest.json").write_text(json.dumps({
    "application": "demo-app",
    "commit": os.environ["CI_COMMIT_SHA"],
    "pipeline": os.environ["CI_PIPELINE_ID"],
    "sha256": digest
}, indent=2) + "\n", encoding="utf-8")
print(f"PASS: packaged training archive SHA256={digest}")
```

`scripts/verify.py`:

```python
import hashlib
import json
import os
from pathlib import Path
import tarfile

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
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
if (out / "SHA256SUMS").read_text(encoding="utf-8") != f"{digest}  {archive.name}\n":
    raise SystemExit("Checksum mismatch")
expected = {
    "application": "demo-app",
    "commit": os.environ["CI_COMMIT_SHA"],
    "pipeline": os.environ["CI_PIPELINE_ID"],
    "sha256": digest,
}
if json.loads((out / "manifest.json").read_text(encoding="utf-8"),
                  object_pairs_hook=unique_fields) != expected:
    raise SystemExit("Manifest differs from this pipeline")
with tarfile.open(archive, "r:gz") as tar:
    if tar.getnames() != ["src/__init__.py", "src/service.py"]:
        raise SystemExit("Unexpected source list")
    for member in tar.getmembers():
        source = Path(member.name)
        if not member.isfile() or source.is_symlink() or not source.is_file():
            raise SystemExit("Expected a regular file")
        stream = tar.extractfile(member)
        if stream is None or stream.read() != source.read_bytes():
            raise SystemExit("Packaged source differs from checkout")
print("PASS: package, manifest and checkout agree")
```

Reject duplicate JSON keys before comparing the manifest. The default Python decoder keeps the final value for a repeated key. Both jobs require nonblank commit and pipeline identifiers. Use the example exports only in the local subshell. In GitLab, retain the predefined values and prevent overrides. Matching metadata establishes consistency with the job environment, not publisher identity.

This is an integrity demonstration, **not** a signature, attestation or production container image.

## 9. Complete GitLab CI pipeline

`.gitlab-ci.yml`:

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate
  - test
  - package
  - verify

default:
  image: python:3.12-slim
  interruptible: true

variables:
  PYTHONDONTWRITEBYTECODE: "1"

lint:
  stage: validate
  script:
    - python -m compileall -q src tests scripts
    - test -s README.md

policy:
  stage: validate
  script:
    - python -B -m scripts.policy

unit_tests:
  stage: test
  needs:
    - job: lint
      artifacts: false
  script:
    - python -B -m scripts.run_tests
  artifacts:
    access: developer
    when: always
    reports:
      junit: reports/junit.xml
    paths:
      - reports/junit.xml
    expire_in: 7 days

package:
  stage: package
  needs:
    - job: lint
      artifacts: false
    - job: policy
      artifacts: false
    - job: unit_tests
      artifacts: false
  script:
    - python -B -m scripts.package
  artifacts:
    access: developer
    paths:
      - dist/demo-app.tar.gz
      - dist/SHA256SUMS
      - dist/manifest.json
    expire_in: 7 days

verify:
  stage: verify
  needs:
    - job: package
      artifacts: true
  script:
    - python -B -m scripts.verify
```

**Important:** `package` depends on all three required gates. `unit_tests` may begin after `lint` while `policy` runs, but `package` waits for `policy` and `unit_tests`. No job deploys anything.

The workflow admits MR events and default-branch pushes only. The `lint` job checks compilation and a nonempty README, without enforcing style. A failing test returns a nonzero status. GitLab collects declared reports on ordinary failures and `when: always` also requests the downloadable XML archive. A missing file or runner interruption can prevent collection.

Use a GitLab version supporting `artifacts:access`. The developer setting limits UI and API downloads. Review job token access separately. Latest successful artifacts can survive beyond seven days. Pin a reviewed container digest outside this training project.

## 10. Operational runbook

`docs/RUNBOOK.md`:

```markdown
# Demo CI Pipeline Reliability Runbook

## Symptoms
- Pipeline not created
- Job stuck pending
- Unit tests fail
- Policy gate fails
- Artifact missing or checksum mismatch

## Initial triage
1. Identify MR URL, pipeline ID, commit SHA and pipeline source.
2. Review workflow rules and CI Lint.
3. Check runner eligibility, tags, protection and concurrency.
4. Find the first failing job and its direct dependencies.
5. Inspect artifact paths, expiry and download settings.
6. Do not print CI credentials while debugging.

## Recovery
- Correct configuration through a reviewed MR.
- Retry only transient infrastructure failures.
- Restore required quality gates before merging.
- Revert a merged faulty change through an approved MR.

## Evidence
Record job status, queue duration, pipeline duration,
runner identity, root cause, mitigation and validation.
```

`README.md`:

```markdown
# demo-app

Disposable GitLab CI/CD fundamentals and pipeline reliability capstone.

No production credentials or deployments.
```

## 11. Lab execution

### Step A — Local validation

Run from the project root. The local identity labels are placeholders.

```bash
(
  set -eu
  export CI_COMMIT_SHA=local-checkout CI_PIPELINE_ID=local-run
  python -m compileall -q src tests scripts
  python -B -m scripts.policy
  python -B -m scripts.run_tests
  python -B -m scripts.package
  python -B -m scripts.verify
)
```

Expect three passing cases in `reports/junit.xml`, the three files under `dist/` and a successful source comparison.

### Step B — Create feature MR

Use GitLab CI Lint before pushing. Review the staged diff. Generated bytecode, reports and archives must be absent.

```bash
git add .gitignore .gitlab-ci.yml README.md src/ tests/ scripts/ docs/ &&
git diff --cached --check &&
git diff --cached
```

```bash
git commit -m "ci: complete pipeline reliability capstone" &&
git push -u origin feature/ch015-pipeline-capstone
```

Open an MR to main. Keep auto-merge disabled and wait for each deliberate failure to finish before pushing its correction. Record each pipeline ID, source and SHA.

Expected five jobs:

```text
lint         passed
policy       passed
unit_tests   passed
package      passed
verify       passed
```

Record the MR URL, pipeline ID, job timings and runner identity.

### Step C — Failure injection 1: test regression

Temporarily change the expected normalized value in `test_normalize` from `"demo"` to `"incorrect"`, commit and push.

Expected: `unit_tests` fails and publishes a JUnit failure; `package` and `verify` are blocked. Restore the correct expectation and verify green.

### Step D — Failure injection 2: synthetic policy violation

Temporarily add a comment containing `DEMO_FORBIDDEN_MARKER_123` to `src/service.py`, commit and push.

Expected: `policy` fails, blocking `package` even if tests pass. Remove marker and rerun.

### Step E — Failure injection 3: missing artifact

Branch from the restored capstone feature tip and open a separate MR for this test. In a clean checkout without any cached or tracked `dist/`, replace only the `needs` block inside `verify` with this fragment, indented under the job.

```yaml
needs:
  - job: package
    artifacts: false
```

Expected: `verify` fails because `dist/` is unavailable in the downstream job. Restore `artifacts: true` and verify recovery. Close the experiment MR without merging. Return to the clean capstone branch.

### Step F — Failure injection 4: runner unavailability

**Do not disable shared or production runners.** Use a disposable training runner, or branch again from the clean capstone tip, open a test MR and add this fragment under `unit_tests` only. First confirm no runner accepts this tag.

```yaml
tags:
  - training-runner-tag-that-does-not-exist
```

Expected: that job remains pending if no eligible runner has the tag. Record the observed pending interval and eligibility message. Cancel the pending pipeline promptly. Remove the tag, push again and verify the replacement job starts. Close the test MR without merging.

### Step G — Variable safety review

On the original feature branch add a temporary validation job. Set the synthetic project variable `LAB_OVERRIDE=project-level` with scope `*`, protection off and no competing higher-priority overrides. Use no credentials.

```yaml
scope_check:
  stage: validate
  variables:
    LAB_OVERRIDE: "job-level"
  script:
    - test "$LAB_OVERRIDE" = "project-level"

cache_check:
  stage: validate
  cache:
    key: "capstone-training-v1"
    paths: [.cache/training/]
    policy: pull-push
  script:
    - mkdir -p .cache/training
    - |
      if test -f .cache/training/marker; then
        echo "Marker present"
      else
        echo "Marker absent"
      fi
      printf '%s\n' training > .cache/training/marker
```

Run two MR pipelines, using a harmless README edit for the second. Check the runner logs for restore and upload evidence. The marker alone cannot prove a cache hit. Change the key to a fresh value and verify a miss leaves the five core jobs working. The marker is synthetic and the jobs never execute its contents. The scope check tests a project value overriding a job value. These temporary jobs sit outside the package dependency graph. Verify the entire pipeline result separately.

Remove both jobs in a reviewed edit before deleting the project variable. Confirm the original five-job pipeline passes again.

Review:
- Protected-variable eligibility on MR vs protected refs.
- Runner trust tier and whether privileged tokens are accessible.
- Artifact, JUnit and job-log access.
- Cache settings (if enabled).
- Pipeline variable override permissions.

Do not add real secrets to the lab.

### Step H — Governance and recovery

Merge the restored five-job pipeline through review. Record the resulting main commit and confirm its pipeline passes. Pause other lab merges. From a clean working tree, create a separate documentation change so the revert leaves CI intact.

```bash
git switch main &&
git pull --ff-only origin main &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
baseline=$(git rev-parse HEAD) &&
fetched=$(git rev-parse FETCH_HEAD) &&
test "$baseline" = "$fetched" &&
git switch -c docs/ch015-recovery &&
printf '\nTemporary recovery exercise.\n' >> README.md &&
git add README.md &&
git commit -m "docs: exercise capstone recovery" &&
change=$(git rev-parse HEAD) &&
printf 'Review change %s\n' "$change" &&
git push -u origin docs/ch015-recovery
```

Open a documentation MR. Review it and merge after CI passes. Verify the merged diff contains only the intended README edit. Create a revert MR using GitLab’s Revert action when available. For the local alternative below use a regular two-parent merge commit, with squashing disabled. Verify the first parent is the baseline and the second is the documentation tip. Stop if the check fails.

```bash
git switch main &&
git pull --ff-only origin main &&
target=$(git rev-parse HEAD) &&
parents=$(git show -s --format=%P "$target") &&
test "$parents" = "${baseline:?Resume the lab session} ${change:?Resume the lab session}" &&
git diff "$baseline" "$target"
```

Only for the verified two-parent case, run the following. Stop on conflicts or a nonempty diff.

```bash
(
  set -eu
  test "$(git rev-parse HEAD)" = "${target:?Resume the lab session}"
  parents=$(git show -s --format=%P "$target")
  test "$parents" = "${baseline:?Resume the lab session} ${change:?Resume the lab session}"
  git switch -c revert/ch015-recovery
  git revert --no-edit -m 1 "$target"
  git diff --exit-code "$baseline" HEAD
  git push -u origin revert/ch015-recovery
)
```

Review the revert MR, confirm all checks, merge and verify the main pipeline. In the same session, compare the final tree with the original baseline.

```bash
git switch main &&
git pull --ff-only origin main &&
git diff --exit-code "${baseline:?Resume the lab session}" HEAD
```

Preserve the MR and pipeline IDs. Remove only disposable branches after confirming recovery.

## 12. Reliability measurements and SLOs

Record a baseline from multiple real pipeline executions before setting operational thresholds.

| Metric | Measurement method | Initial policy |
| --- | --- | --- |
| Pipeline success rate | Successful required pipelines / total required pipelines | Define baseline and target |
| Queue wait p95 | Jobs API `queued_duration` in seconds for started jobs | Alert on sustained growth |
| Pipeline duration p95 | Elapsed seconds from pipeline `created_at` to `finished_at` | Compare against baseline |
| Runner saturation | Active jobs / effective capacity | Scale or rebalance responsibly |
| Infrastructure retry rate | Retries due to runner/system failures | Investigate rising trend |
| Artifact failure rate | Missing/corrupt artifact failures | Target near zero |
| MR gate bypasses | Unauthorized merges or missing checks | Zero tolerated |
| Time to recover CI | Detection to verified pipeline recovery | Set team-specific objective |

Use a fixed window and group by pipeline source and runner pool. Record sample size and exclusions. For nearest-rank p95, sort the seconds and select the one-based position rounded up from 0.95 × count. For 20 observations use the 19th. Report still-pending job age separately. Job creation to start can include waiting for upstream gates, which inflates runner queue time.

For example, propose that 99% of eligible completed pipelines over 30 days avoid an infrastructure failure. Count application test failures separately from runner or infrastructure faults. Document how retries and cancellations are handled, and exclude labelled failure drills from the baseline. This is a proposed objective. Record actual values only after measurement.

## 13. Troubleshooting and incident response

| Symptom | Likely cause | Response |
| --- | --- | --- |
| Pipeline absent | Workflow excluded event | Verify `CI_PIPELINE_SOURCE`, CI Lint and MR settings |
| Pending job | Runner unavailable or tag mismatch | Check runner scope, tags, concurrency and health |
| Tests fail | Code regression or flaky test | Reproduce; do not mask with broad retries |
| Policy bypass | Missing `needs` edge or misconfigured approvals | Block merge and restore required gate |
| Missing artifact | Wrong `needs: artifacts` or expiry | Verify producer, paths and retention |
| JUnit report missing | XML/path/report parsing issue | Inspect report artifact and test runner exit |
| Variable missing | Protection, scope or precedence | Inspect settings without logging values |
| Runner compromise suspected | Untrusted code on privileged executor | Quarantine runner, revoke credentials, investigate |
| Repeated long pipelines | Queue saturation or slow critical path | Measure first, optimize DAG and capacity |
| Production sync unexpectedly triggered | CI has excessive deployment authority | Disable/revoke, investigate GitOps/Argo CD access |

### Incident triage sequence

1. Identify affected pipelines, users, repositories and time window.
2. Check GitLab availability and runner fleet health.
3. Distinguish code/test failure from infrastructure or policy failure.
4. Preserve nonsecret logs, pipeline IDs, MR approvals and relevant audit events.
5. Contain privileged exposure if suspected.
6. Apply the smallest safe fix through a reviewed MR.
7. Rerun validation, monitor recovery and document preventive action.

## 14. Evidence and assessment worksheet

```text
CHAPTER 015 — PIPELINE RELIABILITY CAPSTONE
GitLab version/tier:
Training project:
MR URL:
Merge SHA:
MR pipeline ID:
Default-branch pipeline ID:
Runner identity/trust tier:
Lint result:
Policy result:
Unit tests + JUnit result:
Package artifact checksum:
Verify result:
Test failure blocked package: PASS / FAIL / NOT VERIFIED
Policy failure blocked package: PASS / FAIL / NOT VERIFIED
Missing artifact test: PASS / FAIL / NOT VERIFIED
Runner pending/recovery test: PASS / FAIL / NOT VERIFIED
Variable precedence and cache evidence:
Revert MR and restored tree comparison:
Measurement window, sample count and exclusions:
Protected variable review:
Artifact retention/access:
Observed queue p95:
Observed pipeline duration p95:
Reviewer:
Open risks / remediation owners:
```

## 15. Final acceptance checklist

- [ ] Pipeline YAML validates and clean MR jobs pass.
- [ ] MR and protected-main pipeline sources behave as intended.
- [ ] Required gates cannot be bypassed by DAG scheduling.
- [ ] Real failing tests generate failing JUnit reports and block packaging.
- [ ] Synthetic policy failure blocks packaging.
- [ ] Artifact checksum verified through explicit dependency.
- [ ] Runner pending scenario diagnosed without impacting shared services.
- [ ] Variable and secret boundaries reviewed.
- [ ] No production credentials or deployment operations in MR jobs.
- [ ] Actual reliability measurements captured and SLO proposals documented.
- [ ] Recovery and reviewed revert process validated.
- [ ] MR, pipeline and audit evidence retained according to policy.

**Capstone pass condition:** All mandatory controls are observed and documented. Any failed or unavailable control must be recorded as a gap with an owner; do not claim enterprise readiness based solely on a green pipeline.

## 16. Part 03 completion and next chapter

Keep Part 03 open until the live controls and recovery evidence are verified. Later modules extend it with runner infrastructure, secure container builds, Helm, Argo CD and multi-cloud platform operations.

## Official references

- [GitLab predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)
- [CI/CD YAML reference](https://docs.gitlab.com/ci/yaml/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [JUnit reports](https://docs.gitlab.com/ci/testing/unit_test_reports/)
- [Job artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [Caching](https://docs.gitlab.com/ci/caching/)
- [Runner tags and eligibility](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Variable precedence](https://docs.gitlab.com/ci/variables/)
- [Jobs API](https://docs.gitlab.com/api/jobs/)
- [Pipelines API](https://docs.gitlab.com/api/pipelines/)
- [GitLab revert options](https://docs.gitlab.com/user/project/merge_requests/revert_changes/)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python tarfile](https://docs.python.org/3.12/library/tarfile.html)
- [Python hashlib](https://docs.python.org/3.12/library/hashlib.html)
- [Git revert](https://git-scm.com/docs/git-revert)

---

[← Previous · 014](014-gitlab-cicd-artifacts-caching-reports-pipeline-data-flow.md) · [GitOps index](../README.md) · [Next · 016 →](../04-pipeline-design-testing-artifacts/016-gitlab-runner-architecture-executors-registration-lifecycle.md)
