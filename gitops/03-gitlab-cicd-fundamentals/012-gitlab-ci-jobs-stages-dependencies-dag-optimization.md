# Chapter 012 — GitLab CI/CD Jobs, Stages, Dependencies and DAG Optimization

**Part 03 — GitLab CI/CD Fundamentals** | **Chapter 012 / 100**  
**Audience:** SREs, infrastructure engineers, platform engineers, GitLab administrators  
**Hands-on:** Nonprivileged GitLab Runner, Python standard library, disposable private GitLab project  
**Architecture:** GitLab CI builds and validates; a separate approved GitOps workflow promotes immutable image digests to Dev, Test, Staging and Prod namespaces in a shared Kubernetes cluster.

## 1. Outcomes

You will be able to:

1. Explain the job lifecycle and how stages differ from a directed acyclic graph (DAG).
2. Configure `needs`, optional dependencies, artifacts and failure behavior correctly.
3. Reduce critical-path latency without bypassing security or quality gates.
4. Understand `parallel`, resource contention, `interruptible`, `resource_group` and runner capacity.
5. Diagnose blocked, pending, skipped and failed jobs.
6. Benchmark a sequential pipeline against a safe DAG and document acceptance evidence.

## 2. Execution model

GitLab evaluates workflow and job rules, validates the graph and makes eligible jobs available to runners. In the lab, compilation and the security check can run in parallel. Unit tests need compilation. Packaging needs both checks and the tests. Verification needs the package artifact. Documentation runs independently as an advisory check.

With default stage ordering, jobs wait for previous stages to complete successfully. Allowed failures and skipped optional manual jobs can count as successful for scheduling. With `needs`, jobs may begin as soon as **their own declared dependencies** succeed, even if unrelated earlier-stage jobs are still running.

**Security principle:** A DAG is an optimization, not an authorization mechanism. Every mandatory gate must block packaging through a direct or transitive dependency. Keep mandatory jobs present and leave `allow_failure` false.

## 3. Jobs and runner lifecycle

A GitLab job has a name, optional `stage`, execution environment, commands, conditions and dependencies.

```yaml
unit_tests:
  stage: test
  image: python:3.12-slim
  script:
    - python -B -m unittest -v tests.test_math_service.MathServiceTests.test_total tests.test_math_service.MathServiceTests.test_average tests.test_math_service.MathServiceTests.test_empty_average
  timeout: 10m
  retry:
    max: 1
    when:
      - runner_system_failure
```

Operational considerations:

- **Pending:** Runner unavailable, incompatible tags, runner protection, capacity or project scope.
- **Running:** Executor acquired; script executes in its job context.
- **Success/failure:** Shell exit status normally determines result.
- **Canceled/interrupted:** Can occur due to manual cancellation or newer pipelines.
- **Retry:** Restrict automatic retries to transient infrastructure failures. Do not hide deterministic test failures with blanket retries.
- **Timeout:** Bound runaway jobs and investigate consistently slow work.

Use pinned images and controlled dependencies in trusted production pipelines. The moving `python:3.12-slim` tag here is for training.

## 4. Stage barriers versus DAG

### Stage-based pipeline

```yaml
stages: [validate, test, package]

lint:
  stage: validate
  script: ["echo lint"]

docs:
  stage: validate
  script: ["echo docs"]

unit_tests:
  stage: test
  script: ["echo tests"]

package:
  stage: package
  script: ["echo package"]
```

Here `unit_tests` waits for both `lint` and `docs` because they share the previous stage.

### DAG optimization

Replace only `unit_tests` in the preceding example. Leave the other jobs and stage list intact.

```yaml
unit_tests:
  stage: test
  needs:
    - lint
  script: ["echo tests"]
```

Now `unit_tests` can begin after `lint`, without waiting for unrelated `docs`. This is appropriate only if `docs` is not a required gate for tests.

### Critical-path calculation

For a dependency chain, the theoretical minimum completion time is the longest path through the DAG, **before** runner queueing and overhead.

Example durations:

| Job | Duration | Dependency |
| --- | ---: | --- |
| lint | 1 min | none |
| security | 4 min | none |
| unit tests | 3 min | lint |
| docs | 6 min | none |
| package | 2 min | lint, security, unit tests |
| verify | 1 min | package |

Assume sufficient execution slots, no retries, no queueing and no setup overhead. Three validation jobs start together. Tests start at minute 1. Security and tests both finish at minute 4.

| Design | Earliest package start | Verification complete |
| --- | ---: | ---: |
| Stage barriers | 6 + 3 = 9 min | 12 min |
| DAG with advisory docs | max(1, 4, 1 + 3) = 4 min | 7 min |
| DAG with docs required before packaging | max(4, 6) = 6 min | 9 min |

Each row adds two minutes for packaging and one for verification. The full pipeline finishes when its last job finishes, including independent work. These are modeled times. The lab does not add artificial delays.

**Do not claim performance improvements without measuring actual runner queue time, cache behavior and job durations.**

## 5. Correct dependency semantics

Sections 5 and 6 contain separate examples. The first two package fragments assume the named prerequisite jobs and stages are defined elsewhere. Use the complete configuration in Section 7 for the lab.

### Required dependencies

```yaml
package:
  stage: package
  needs:
    - job: lint
    - job: unit_tests
    - job: security_check
  script:
    - echo "All required gates passed"
```

Under the default `when: on_success` policy, failure of a required job blocks packaging unless its failure is allowed.

### Optional dependencies

```yaml
package:
  stage: package
  needs:
    - job: lint
    - job: security_check
    - job: unit_tests
    - job: optional_docs_check
      optional: true
  script:
    - echo "Packaging after mandatory checks"
```

Use `optional: true` when a job can be omitted by rules. If present, the job still participates in scheduling and a non-allowed failure blocks the dependent job. If absent, GitLab waits only for the remaining dependencies. With only absent optional dependencies, a job can start immediately. Use `allow_failure: true` separately for an advisory result.

### Artifact dependencies

```yaml
stages: [package, verify]

package:
  stage: package
  image: python:3.12-slim
  script:
    - mkdir -p dist
    - python -m tarfile -c dist/demo-app.tar.gz src/__init__.py src/math_service.py
  artifacts:
    paths: [dist/demo-app.tar.gz]

verify:
  stage: verify
  image: python:3.12-slim
  needs:
    - job: package
      artifacts: true
  script:
    - test -s dist/demo-app.tar.gz
```

This example uses the source files from Section 7. With `needs`, artifact downloads are limited to listed producers and default to true for each entry. Use `artifacts: false` to wait without transferring files. The separate `dependencies` keyword selects artifact sources from earlier stages without changing scheduling. Avoid combining it with `needs` on the same job.

### Special `needs: []`

A job with `needs: []` is eligible to start immediately when the pipeline is created, independent of stage barriers. This is useful for standalone checks, but dangerous for release jobs if used accidentally.

## 6. Parallelism, concurrency and resource protection

### Parallel jobs

```yaml
smoke_test:
  stage: test
  parallel: 3
  script:
    - echo "Shard $CI_NODE_INDEX of $CI_NODE_TOTAL"
```

This creates three job instances. **It does not automatically split tests.** Implement deterministic sharding in the test runner, or all three jobs will execute the same tests.

### Resource groups

```yaml
staging_change:
  stage: deploy
  resource_group: training-staging
  script:
    - echo "Serialized non-production training change"
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
```

A resource group serializes jobs using the same key across pipelines in one project. The default process mode is unordered. Separate projects need separate coordination for shared infrastructure. It is **not** an approval mechanism and does not replace GitOps change review. This sample performs no deployment.

### Interruptible work

`interruptible: true` is appropriate for disposable MR lint/test work, but avoid blindly applying it to publishing, migrations, signing or state-changing jobs. The flag alone does not cancel jobs. Check redundant-pipeline auto-cancellation settings. Under conservative auto-cancellation, a started non-interruptible job prevents cancellation of that pipeline by a newer commit.

### Runner capacity

Monitor pending job count, queue age, CPU, memory, executor concurrency and per-project quotas. Parallelizing ten jobs on a two-runner fleet may **increase** queueing and total cost.

## 7. Hands-on lab — optimize a real pipeline

### Prerequisites

- Disposable private project `https://gitlab.example.com/training/demo-app`.
- GitLab Runner with a Docker/container executor, no privileged socket or cloud credentials.
- Git, Bash (Git Bash on Windows) and Python 3.12 for the local exercise.
- Merge-request pipelines enabled and protected default branch.

### Step A — Create the branch and files

Initialize a fresh project with a README on `main`. Use an isolated Docker or Kubernetes runner accepting untagged jobs. Replace the placeholder URL. Stop at unexpected errors and verify the remote before editing.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch012-dag-optimization &&
mkdir -p src tests scripts &&
touch src/__init__.py tests/__init__.py &&
printf 'dist/\n__pycache__/\n*.pyc\n' > .gitignore
```

Use the following project layout.

```text
demo-app/
├── .gitignore
├── .gitlab-ci.yml
├── README.md
├── src/
│   ├── __init__.py
│   └── math_service.py
├── tests/
│   ├── __init__.py
│   └── test_math_service.py
└── scripts/
    ├── check_security.py
    ├── package.py
    └── verify.py
```

Keep both `__init__.py` files empty. Give README.md one nonempty line such as `Chapter 012 training project`.

`src/math_service.py`:

```python
def total(values: list[int]) -> int:
    return sum(values)


def average(values: list[int]) -> float:
    if not values:
        raise ValueError("empty values")
    return sum(values) / len(values)
```

`tests/test_math_service.py`:

```python
import unittest
from src.math_service import total, average


class MathServiceTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total([2, 3, 5]), 10)

    def test_average(self):
        self.assertEqual(average([2, 4]), 3.0)

    def test_empty_average(self):
        with self.assertRaises(ValueError):
            average([])


if __name__ == "__main__":
    unittest.main()
```

`scripts/check_security.py`:

```python
from pathlib import Path

# Harmless lab sentinel, not a production secrets scanner.
for path in list(Path("src").rglob("*.py")) + list(Path("tests").rglob("*.py")):
    if path.is_symlink():
        raise SystemExit("Unexpected symbolic link")
    if "DEMO_FORBIDDEN_MARKER_123" in path.read_text(encoding="utf-8"):
        raise SystemExit(f"FAIL: synthetic forbidden marker in {path}")
print("PASS: synthetic security policy")
```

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
    for name in ("src/__init__.py", "src/math_service.py"):
        if Path(name).is_symlink() or not Path(name).is_file():
            raise SystemExit("Expected a regular source file")
        tar.add(name, arcname=name)

sha = hashlib.sha256(archive.read_bytes()).hexdigest()
(out / "SHA256SUMS").write_text(f"{sha}  {archive.name}\n", encoding="utf-8")
(out / "manifest.json").write_text(
    json.dumps({
        "application": "demo-app",
        "commit": os.environ["CI_COMMIT_SHA"],
        "pipeline": os.environ["CI_PIPELINE_ID"],
        "sha256": sha
    }, indent=2) + "\n", encoding="utf-8"
)
print(f"Packaged {archive} with SHA256 {sha}")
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
    if tar.getnames() != ["src/__init__.py", "src/math_service.py"]:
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

### Step B — Create the DAG pipeline

`.gitlab-ci.yml`:

```yaml
workflow:
  rules:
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
  stage: validate
  script:
    - python -m compileall -q src tests scripts

security_check:
  stage: validate
  script:
    - python scripts/check_security.py

docs_check:
  stage: validate
  allow_failure: true
  script:
    - grep -q '[^[:space:]]' README.md

unit_tests:
  stage: test
  needs:
    - job: lint
      artifacts: false
  script:
    - |
      python -B - <<'PY'
      import unittest
      names = [
          "tests.test_math_service.MathServiceTests.test_total",
          "tests.test_math_service.MathServiceTests.test_average",
          "tests.test_math_service.MathServiceTests.test_empty_average",
      ]
      suite = unittest.defaultTestLoader.loadTestsFromNames(names)
      result = unittest.TextTestRunner(verbosity=2).run(suite)
      if (result.testsRun != len(names) or not result.wasSuccessful()
              or result.skipped or result.expectedFailures):
          raise SystemExit("Required tests did not all pass")
      PY

package:
  stage: package
  needs:
    - job: lint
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
  stage: verify
  needs:
    - job: package
      artifacts: true
  script:
    - python scripts/verify.py
```

The lab requires each named test to run successfully. The result check also rejects skipped cases and expected failures, which can otherwise leave a successful test command.

**Gate policy.** The job named `lint` checks compilation only. The package waits for compilation, the synthetic security check and all three named tests. The marker check covers Python files under src and tests only. Use a dedicated scanner for real secrets. The documentation job requires at least one non-whitespace character and can fail with a warning. To make it mandatory, remove `allow_failure: true` and add `docs_check` to the package needs list. Verification downloads the three declared files. Review actual expiry because latest successful artifacts can be retained longer.

### Step C — Validate locally

Run in the project root. The local labels identify an uncommitted training run. The local smoke command checks the named methods, but plain unittest can return success with skips. Require three passing cases in its output. CI rejects skips automatically. The local README presence check is a prerequisite here, while the CI documentation job remains advisory. The verifier compares metadata, checksum and source contents. It cannot authenticate who produced the archive.

```bash
(
  set -eu
  export CI_COMMIT_SHA=local-checkout CI_PIPELINE_ID=local-run
  python -m compileall -q src tests scripts
  python scripts/check_security.py
  test -s README.md
  python -B -m unittest -v tests.test_math_service.MathServiceTests.test_total tests.test_math_service.MathServiceTests.test_average tests.test_math_service.MathServiceTests.test_empty_average
  python scripts/package.py
  python scripts/verify.py
)
```

### Step D — Open a merge request

Run CI Lint on the full YAML. Its default-branch simulation cannot establish merge request (MR) behavior. Review the staged files before publishing the branch.

```bash
git add .gitignore .gitlab-ci.yml README.md src/__init__.py src/math_service.py tests/__init__.py tests/test_math_service.py scripts/check_security.py scripts/package.py scripts/verify.py &&
git diff --cached --check &&
git diff --cached
```

```bash
git commit -m "ci: implement gated DAG pipeline" &&
git push -u origin feature/ch012-dag-optimization
```

Open an MR targeting main. The workflow admits MR events and default-branch pushes only. Keep the MR open with auto-merge disabled during the exercises.

Expected:

```text
lint            passed
security_check  passed
docs_check     passed
unit_tests     passed
package        passed
verify         passed
```

Inspect the pipeline graph. `unit_tests` can begin after `lint`, while `security_check` and `docs_check` may still be running. Packaging waits for all three mandatory gates.

### Step E — Failure injection: unit test

Temporarily change the expected total in `test_total` from `10` to `11`. Commit and push.

Expected: `unit_tests` fails; `package` and `verify` do not run. Restore `10` and push again.

### Step F — Failure injection: security gate

Add the harmless string `DEMO_FORBIDDEN_MARKER_123` to a temporary comment in `src/math_service.py`, commit and push.

Expected: `security_check` fails; packaging is blocked even if unit tests pass. Remove the marker and confirm recovery.

### Step G — Benchmark stage barrier vs DAG

In the same disposable project, capture the current DAG pipeline job start/end times and total duration.

Once the DAG branch is clean and restored, create a second branch from its latest commit. Remove the entire `needs` lists from `unit_tests` and `package` only. Leave `verify` unchanged because the package is its only producer. Keep the same jobs, scripts, advisory status and runner configuration.

```bash
git switch feature/ch012-dag-optimization &&
git switch -c experiment/ch012-stages
```

After editing the file, confirm only the two dependency lists changed and rerun CI Lint.

```bash
git diff -- .gitlab-ci.yml &&
git add .gitlab-ci.yml &&
git commit -m "ci: measure stage barriers with the same checks" &&
git push -u origin experiment/ch012-stages
```

Open a second MR to main. Compare successful pipelines of the same type. From job details or the Jobs API, record `started_at`, `finished_at`, `duration` and `queued_duration`. Subtract the lint finish time from the test start time to measure the wait. A stage-based run waits for documentation to finish even when its result is advisory. Compare elapsed pipeline times separately from summed job times because jobs can overlap.

| Metric | Stage barrier | DAG |
| --- | --- | --- |
| Pipeline ID | Record | Record |
| Runner queue time | Record | Record |
| Total pipeline duration | Record | Record |
| Unit-test start relative to lint completion | Record | Record |
| Packaging gate outcome | Record | Record |
| Runner count and concurrency | Record | Record |

Run more than once if practical and compare similar runner load. **Do not invent a speedup**: a small pipeline may show little improvement, and runner contention can erase the benefit.

### Step H — Cleanup

Close the stage comparison MR without merging and remove its branch. Remove temporary failure-injection changes from the DAG branch. Merge only after approvals and a passing pipeline. If a merged training change needs reversal, use a reviewed revert MR, never a force-push to protected `main`.

## 8. Operational troubleshooting

| Symptom | Cause to investigate | Safe response |
| --- | --- | --- |
| Pipeline creation fails | `needs` references a job excluded by rules | Align rules or use `optional: true` only when truly optional |
| Package starts before security completes | Missing security dependency | Add required `needs` edge |
| Artifact missing in verify | Producer absent from needs, transfer disabled, wrong path or expiry | Declare producer artifacts explicitly |
| Pipeline slower after DAG | Runner saturation, queueing, cache misses | Inspect metrics and tune concurrency |
| Job never starts | Runner tags, protection, offline status | Validate runner eligibility and capacity |
| Retries hide flaky tests | Blanket retry policy | Fix flaky tests; retry only transient infra failures |
| Duplicate work across parallel jobs | No sharding implementation | Implement deterministic shard assignment |
| Interrupted publishing job | Unsafe `interruptible` default | Make state-changing jobs noninterruptible and idempotent |
| Resource-group bottleneck | Serialized job contention | Inspect queue, reduce lock scope safely |
| Production change bypasses approval | Privileged CI credentials | Revoke access, enforce reviewed GitOps and Argo CD policy |

## 9. Enterprise production practices

- Pin runner images and dependencies; patch and isolate runners.
- Treat merge-request code as untrusted.
- Use `needs` only for genuine dependencies; do not bypass required security checks.
- Protect artifacts, caches and logs by trust boundary.
- Separate test execution from image signing/publishing and production release authority.
- Measure critical path and runner queueing before increasing parallelism.
- Use resource groups only for operations requiring serialization, not as access control.
- Publish an immutable image once, then promote its digest via reviewed GitOps MRs.
- Enforce Kubernetes RBAC, quotas, NetworkPolicies, Pod Security and appropriate node isolation across shared-cluster namespaces.

## 10. Acceptance checklist

- [ ] Stage-barrier and DAG semantics understood and demonstrated.
- [ ] CI YAML validated with GitLab CI Lint.
- [ ] All six lab jobs succeed on a clean MR.
- [ ] Unit-test failure blocks packaging.
- [ ] Security-gate failure blocks packaging.
- [ ] Artifact verification succeeds with declared dependency.
- [ ] Pipeline duration and queueing compared using real observations.
- [ ] Runner privileges, job retries and interruption behavior reviewed.
- [ ] No production credentials or cluster write access in MR jobs.
- [ ] GitOps promotion approval remains separate from CI completion.

## 11. Knowledge checks

1. When does `needs` improve latency compared with stage barriers?
2. Why is `needs: []` inappropriate for an unguarded release job?
3. What does `optional: true` mean when a dependency is omitted?
4. Why does `parallel: 3` not automatically split tests?
5. What is the difference between a resource group and an approval gate?
6. Which metrics distinguish DAG gains from runner contention?
7. Why must security checks be explicit dependencies of packaging?

## 12. Completion

**Pass:** The clean DAG pipeline succeeds, deliberate unit/security failures block packaging, artifacts are verified, and actual pipeline timing evidence is recorded.

## Official references

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)
- [GitLab CI/CD YAML reference](https://docs.gitlab.com/ci/yaml/)
- [DAG scheduling](https://docs.gitlab.com/ci/yaml/needs/)
- [Job artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [Resource groups](https://docs.gitlab.com/ci/resource_groups/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Pipeline settings](https://docs.gitlab.com/ci/pipelines/settings/)
- [Runner configuration](https://docs.gitlab.com/ci/runners/configure_runners/)
- [MR pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Jobs API](https://docs.gitlab.com/api/jobs/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python tarfile](https://docs.python.org/3.12/library/tarfile.html)
- [Python compileall](https://docs.python.org/3.12/library/compileall.html)
- [Python hashlib](https://docs.python.org/3.12/library/hashlib.html)

---

[← Previous · 011](011-gitlab-ci-yaml-fundamentals-pipeline-structure-execution-rules.md) · [GitOps index](../README.md) · [Next · 013 →](013-gitlab-cicd-variables-environments-secrets-configuration-precedence.md)
