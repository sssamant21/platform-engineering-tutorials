# Chapter 011 — GitLab CI/CD YAML Fundamentals, Pipeline Structure and Execution Rules

**Part 03 — GitLab CI/CD Fundamentals**  
**Chapter:** 011 of 100  
**Audience:** Platform Engineers, SREs, DevOps and GitLab Administrators  
**Hands-on:** A disposable GitLab project and nonprivileged runner  
**Reference architecture:** GitLab CI → immutable image → reviewed GitOps promotion → Argo CD → Kubernetes (Dev/Test/Staging/Prod namespaces on a shared cluster)

> This chapter focuses on how GitLab evaluates pipeline YAML and schedules jobs. It does **not** grant production deployment permissions or deploy Kubernetes workloads.

## 1. Learning objectives

After this chapter you can:

1. Explain the purpose and structure of `.gitlab-ci.yml`.
2. Use `workflow: rules`, `rules`, `stages`, `needs`, `default` and `variables`.
3. Distinguish merge-request pipelines from default-branch pipelines.
4. Avoid duplicate pipelines, accidentally skipped jobs and unintended release execution.
5. Understand YAML anchors, `extends`, `include`, `before_script` and `after_script`.
6. Validate pipeline configuration, simulate failures and troubleshoot scheduling.
7. Define production guardrails for runner isolation, identity and GitOps approval.

## 2. GitLab CI/CD execution architecture

1. GitLab resolves included configuration and evaluates the workflow for the event. A rejected event creates no pipeline.
2. For an admitted event, job rules select the jobs. GitLab validates their dependency graph before scheduling any work.
3. A matching runner executes each eligible job and returns its status, logs and configured artifacts.
4. The project’s merge checks determine whether the merge request (MR) may proceed. A later trusted build and a separately approved GitOps change are outside this lab.

**Responsibility split:** GitLab controls pipeline creation and job scheduling; runners execute jobs. GitLab CI must not silently modify production desired state or perform unrestricted `kubectl apply` to the shared Kubernetes cluster.

## 3. Anatomy of `.gitlab-ci.yml`

This example uses the files in Section 7. Treat the examples in Sections 3–6 as separate configurations or fragments. Use only the complete Section 7 configuration for the lab.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate
  - test

default:
  image: python:3.12-slim
  interruptible: true

variables:
  PYTHONDONTWRITEBYTECODE: "1"

syntax_check:
  stage: validate
  script:
    - python -m compileall -q src tests

unit_tests:
  stage: test
  script:
    - python -B -m unittest -v tests.test_calculator.CalculatorTests.test_add tests.test_calculator.CalculatorTests.test_multiply
```

| Keyword | Function | Operational concern |
| --- | --- | --- |
| `workflow` | Controls pipeline creation | Avoid duplicate/unintended pipelines |
| `stages` | Declares stage order | Barriers may delay work |
| `default` | Shares supported job defaults | Review executor image and privileges |
| `variables` | Defines nonsecret configuration | Do not store credentials in YAML |
| `job_name` | Defines a job | Use stable, descriptive names |
| `stage` | Assigns job to stage | Defaults to `test` if omitted |
| `script` | Runs commands | Exit status controls success |
| `rules` | Controls job inclusion/behavior | First matching rule wins |
| `needs` | Defines DAG dependencies | Can start jobs before earlier stages finish |
| `artifacts` | Stores job outputs | Retention and access matter |
| `cache` | Speeds up dependency reuse | Untrusted and potentially stale |

GitLab copies a supported `default` keyword only when the job has no value for that keyword. A job’s own value replaces that default. The quoted variable value is a string. `PYTHONDONTWRITEBYTECODE` suppresses automatic bytecode writes on import. Explicit `compileall` still produces bytecode. The package job later selects only source files.

## 4. Pipeline creation with `workflow: rules`

GitLab evaluates `workflow: rules` before it creates jobs. A common enterprise pattern is to run merge-request pipelines for proposed changes and pipelines on pushes to the default branch. This includes merge results and any permitted direct pushes. Branch protection and review settings establish authorization.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never
```

Expected behavior:

| Event | Pipeline |
| --- | --- |
| Push to a feature branch without MR | Not created |
| Feature branch with an open MR, MR pipeline event | Created |
| Push/merge to default branch | Created |
| Tag push | Not created |
| Schedule | Not created |
| API, web or trigger-token pipeline on main | Not created |
| Feature push event with an open MR | Not created for the push event. The separate MR event is admitted |

Testing the branch name alone would also admit a schedule or an API request targeting main. A tag push has source `push` but lacks `CI_COMMIT_BRANCH`. The explicit source and branch tests work together. These rules are intentional for the lab. In production, teams may need explicit scheduled, tag or security pipelines. Add only required sources, with appropriate authorization and tests.

### Job-level rules

Add this fragment to Section 3 to require a README check for both admitted events. Rules are evaluated in order. The first match sets the job behavior. When no rule matches, GitLab omits that job. Job rules cannot admit an event rejected by the workflow.

```yaml
docs_check:
  stage: validate
  script:
    - test -f README.md
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
```

**Avoid this common error:** Using broad fallback `when: always` rules alongside MR rules without a matching workflow policy can create duplicate push and MR pipelines.

## 5. Stage sequencing versus DAG dependencies

### Stage-based ordering

```yaml
stages: [validate, test, package]

lint:
  stage: validate
  script: ["echo lint"]

test:
  stage: test
  script: ["echo test"]

package:
  stage: package
  script: ["echo package"]
```

All jobs in a stage normally wait for earlier stages to complete successfully.

### Directed acyclic graph (DAG) ordering with `needs`

The following independent example adds a second validation job. Tests can start while documentation checks are running. Packaging must wait for both paths.

```yaml
stages: [validate, test, package]

lint:
  stage: validate
  script: ["echo lint"]

docs:
  stage: validate
  script: ["echo docs"]

test:
  stage: test
  needs: [lint]
  script: ["echo test"]

package:
  stage: package
  needs: [test, docs]
  script: ["echo package"]
```

In the graph above, a failed docs job still blocks packaging. If a required dependency can disappear under `rules`, align the rules or pipeline creation can fail. For a genuinely optional job, a dependency entry can be written as `{job: docs, optional: true}`. If present, the job still has to satisfy the dependency. If all needs are optional and absent, the dependent job can start immediately. Keep mandatory checks required.

A job with `needs` can fetch artifacts only from listed producers. Transfer defaults to true per entry. Use `artifacts: false` inside an entry when only ordering matters.

## 6. Reuse and configuration composition

### `extends`

```yaml
.python_job:
  image: python:3.12-slim
  before_script:
    - python --version

lint:
  extends: .python_job
  script:
    - python -m compileall -q src
```

The leading dot makes `.python_job` a hidden template. `extends` merges mappings by key. Child values win and arrays such as `script` are replaced rather than concatenated. The example runs `python --version` before compilation. Compilation checks syntax, not style.

### YAML anchors

```yaml
.common_steps:
  script: &commands
    - python --version
    - python -m compileall -q src

validate:
  image: python:3.12-slim
  script: *commands
```

Anchors are YAML-level reuse within the same YAML file; they do not provide general cross-file inheritance.

### `include`

Save the complete `extends` example as `ci/quality.yml` in the same repository and revision. Use this root file to load it.

```yaml
include:
  - local: '/ci/quality.yml'
```

Use `include` for maintained templates and reusable jobs. In production, review trust and version pinning for external/project/remote includes. Changes to a shared CI template can affect many projects; apply CODEOWNERS and change governance.

### `before_script` and `after_script`

The runner combines `before_script` and `script` in the same shell. It starts `after_script` in a separate shell before artifact and cache uploads. Shell exports from setup do not carry into that shell. Files in the workspace can persist. A failing `after_script` does not turn an otherwise successful script into a failed job. Put required verification in `script`. Timeouts can prevent cleanup.

## 7. Hands-on lab — rules, stages, dependencies and validation

### Prerequisites

- Disposable private GitLab project such as `https://gitlab.example.com/training/demo-app`.
- Initialize a fresh project with a README on `main`. Use a nonprivileged Docker or Kubernetes runner accepting untagged jobs. Keep earlier labs in their own projects.
- Use Git, Bash (Git Bash on Windows) and Python 3.12. No cloud credentials or Kubernetes access are required.

### Step 1 — Create the branch and application files

Replace the URL, start in a fresh directory and check the remote before editing. Stop on unexpected errors.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch011-ci-yaml &&
mkdir -p src tests &&
touch src/__init__.py tests/__init__.py
```

```text
demo-app/
├── .gitlab-ci.yml
├── README.md
├── src/
│   ├── __init__.py
│   └── calculator.py
└── tests/
    ├── __init__.py
    └── test_calculator.py
```

Leave both `__init__.py` files empty.

`src/calculator.py`:

```python
def add(a: int, b: int) -> int:
    return a + b


def multiply(a: int, b: int) -> int:
    return a * b
```

`tests/test_calculator.py`:

```python
import unittest
from src.calculator import add, multiply


class CalculatorTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_multiply(self):
        self.assertEqual(multiply(3, 4), 12)


if __name__ == "__main__":
    unittest.main()
```

`README.md`:

```markdown
# demo-app

Disposable GitLab CI/CD YAML fundamentals lab.
```

### Step 2 — Add complete pipeline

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

.python_job:
  before_script:
    - python --version

validate_source:
  extends: .python_job
  stage: validate
  script:
    - python -m compileall -q src tests
    - test -s README.md

unit_tests:
  extends: .python_job
  stage: test
  needs:
    - validate_source
  script:
    - |
      python -B - <<'PY'
      import unittest
      names = [
          "tests.test_calculator.CalculatorTests.test_add",
          "tests.test_calculator.CalculatorTests.test_multiply",
      ]
      suite = unittest.defaultTestLoader.loadTestsFromNames(names)
      result = unittest.TextTestRunner(verbosity=2).run(suite)
      if (result.testsRun != len(names) or not result.wasSuccessful()
              or result.skipped or result.expectedFailures):
          raise SystemExit("Required tests did not all pass")
      PY

package:
  extends: .python_job
  stage: package
  needs:
    - unit_tests
  script:
    - mkdir -p dist
    - python -m tarfile -c dist/demo-app-source.tar.gz src/__init__.py src/calculator.py
  artifacts:
    paths:
      - dist/demo-app-source.tar.gz
    expire_in: 7 days

verify:
  extends: .python_job
  stage: verify
  needs:
    - job: package
      artifacts: true
  script:
    - test -s dist/demo-app-source.tar.gz
    - |
      python - <<'PY'
      import tarfile
      from pathlib import Path

      with tarfile.open("dist/demo-app-source.tar.gz", "r:gz") as archive:
          if archive.getnames() != ["src/__init__.py", "src/calculator.py"]:
              raise SystemExit("Unexpected archive contents")
          for entry in archive.getmembers():
              source = Path(entry.name)
              if (not entry.isfile() or Path("src").is_symlink()
                      or source.is_symlink() or not source.is_file()):
                  raise SystemExit("Expected regular files")
              data = archive.extractfile(entry)
              if data is None or data.read() != source.read_bytes():
                  raise SystemExit("Source mismatch")
      print("Archive matches checkout")
      PY
```

The lab requires each named test to run successfully. The result check also rejects skipped cases and expected failures, which can otherwise leave a successful test command.

Expect four jobs in sequence. The named tests fail if either required method disappears. The archive contains just the two source files. Verification checks their names, types and contents against a separate checkout. The exercise rejects symlinks in the source directory or either source file. This does not establish release provenance. The latest successful artifacts on a ref may be retained beyond seven days. Pin a reviewed image digest for production.

### Step 3 — Validate with GitLab CI Lint

Open GitLab's Pipeline Editor or CI Lint page and validate the file. Review:
- YAML syntax.
- Job names and stages.
- `needs` relationships.
- Rules for merge-request and default-branch events.
- Availability of a matching runner.

CI Lint’s pipeline simulation models a default-branch push. Verify MR behavior with a real MR. Check runner assignment separately because configuration validation cannot establish availability or isolation.

### Step 4 — Commit and create MR

```bash
git add .gitlab-ci.yml README.md src/__init__.py src/calculator.py tests/__init__.py tests/test_calculator.py &&
git diff --cached --check &&
git diff --cached
```

After reviewing the staged changes, publish the branch.

```bash
git commit -m "ci: add pipeline rules and DAG fundamentals lab" &&
git push -u origin feature/ch011-ci-yaml
```

Create an MR targeting `main`. Keep it open with auto-merge off through the negative test. A feature push before opening the MR should not create a branch pipeline.

Expected pipeline:

```text
validate_source  passed
unit_tests    passed
package       passed
verify        passed
```

### Step 5 — Negative test: failed unit test

Temporarily change the test expectation from `5` to `6`, commit and push.

Expected:
- `validate_source` passes.
- `unit_tests` fails.
- `package` and `verify` do not run.

Record the failed pipeline ID before restoring `5`. Commit and push the fix. Verify that both tests ran and all four jobs passed for the new SHA.

### Step 6 — Negative test: job rule omission

Add a temporary job to the pipeline:

```yaml
main_only:
  stage: validate
  script:
    - echo "Default branch push"
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
```

Expected:
- On an MR pipeline, the job is omitted.
- After approved merge to `main`, the default-branch pipeline includes it.

Commit and push the additional job while the MR is open. Expect four MR jobs. After review and merge expect five jobs on main. Because `unit_tests` needs only `validate_source`, it can start before `main_only` finishes. Keep this demonstration job informational. Add it as a required dependency with matching rules if it must gate downstream work.

### Step 7 — Verify pipeline source and artifacts

In GitLab inspect:
- Pipeline source: merge request versus push/default branch.
- Commit SHA and MR association.
- Runner assigned to each job.
- Package artifact presence and expiry.
- Job dependencies and total duration.

Do not print protected variables or authentication tokens into logs.

### Step 8 — Cleanup

Remove the temporary job through a follow-up reviewed MR after collecting the default-branch evidence. Delete only merged disposable branches. If the first MR was closed without merging, record the default-branch check as unverified.

## 8. Production design guidance

### Runner trust boundaries

Use distinct runner pools for:
- Untrusted MR validation.
- Trusted default-branch builds.
- Restricted release automation.

Avoid giving untrusted MR jobs cloud credentials, signing keys, privileged Docker sockets or production kubeconfigs. Use short-lived OIDC identity for trusted automation where available.

### GitOps deployment separation

A production-ready pipeline should eventually:
1. Validate and test source.
2. Build a container image **once**.
3. Scan, generate SBOM/provenance, and sign the image.
4. Publish a digest.
5. Open reviewed GitOps promotion MRs for Dev → Test → Staging → Prod.
6. Let Argo CD reconcile approved configuration.

Do not build a different image per environment. Namespaces within one cluster do not fully isolate production; apply node isolation, RBAC, quotas, network policy and admission controls, or separate clusters when necessary.

### Pipeline reliability and performance

- Monitor runner saturation, pending-job age, job failure rates and pipeline duration.
- Use `needs` to reduce safe critical paths.
- Cache dependencies only across appropriate trust boundaries.
- Set artifact retention and pipeline timeout policies.
- Avoid unbounded job fan-out and resource-heavy CI workloads on production nodes.

## 9. Troubleshooting runbook

| Symptom | Likely cause | Investigation / action |
| --- | --- | --- |
| Pipeline not created | `workflow: rules` excluded event | Inspect pipeline source and CI Lint |
| Job omitted | Job-level `rules` | Verify first matching rule |
| Duplicate pipelines | Overlapping push and MR creation | Tighten `workflow: rules` |
| Job stuck pending | Runner offline, tags, scope, concurrency | Check runner availability and capacity |
| Invalid `needs` | Required job omitted by rules | Align rules or use supported optional dependency |
| Unexpected early job | DAG scheduling | Inspect `needs` rather than only stage order |
| Artifact unavailable | `needs: artifacts`, paths, expiry | Check dependency and artifact configuration |
| Included YAML changes unexpectedly | Unpinned shared template | Pin/review include and audit upstream change |
| CI job exposes secret | Untrusted execution or unsafe logging | Revoke/rotate and investigate immediately |

## 10. Enterprise acceptance checklist

- [ ] CI YAML validated with GitLab CI Lint.
- [ ] MR and default-branch pipeline behavior verified.
- [ ] Duplicate pipelines prevented for intended events.
- [ ] Job rules and stage/DAG dependencies documented.
- [ ] Failed unit tests block packaging and verification.
- [ ] Artifacts are accessible only as intended and expire appropriately.
- [ ] Untrusted MR jobs cannot access privileged credentials.
- [ ] Shared CI templates are reviewed and version-controlled.
- [ ] Runner scope, isolation and capacity are documented.
- [ ] Production deployment authority remains separate from CI execution.
- [ ] Evidence includes actual MR URL, pipeline ID and job results.

## 11. Knowledge checks

1. What is the difference between `workflow: rules` and job-level `rules`?
2. Why can `needs` allow a job to start before earlier stages finish?
3. What happens if a job `needs` another job omitted by `rules`?
4. Why should production CI includes be pinned and reviewed?
5. Why does a valid YAML file not prove a secure pipeline?
6. How does GitOps approval differ from successful CI completion?

## 12. Completion criteria

**Pass:** A disposable GitLab MR pipeline successfully executes the four jobs, a failing unit test blocks downstream jobs, a default-branch-only job is omitted from MR pipelines, and you can explain the pipeline creation and runner execution lifecycle.

## Official references

- [CI/CD YAML reference](https://docs.gitlab.com/ci/yaml/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [YAML reuse](https://docs.gitlab.com/ci/yaml/yaml_optimization/)
- [Includes](https://docs.gitlab.com/ci/yaml/includes/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Artifact retention](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [Predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [MR pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Runner configuration](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [Job execution flow](https://docs.gitlab.com/ci/jobs/job_execution/)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python tarfile](https://docs.python.org/3.12/library/tarfile.html)
- [Python compileall](https://docs.python.org/3.12/library/compileall.html)

---

[← Previous · 010](../02-gitlab-repository-administration/010-gitlab-repository-administration-security-governance-capstone.md) · [GitOps index](../README.md) · [Next · 012 →](012-gitlab-ci-jobs-stages-dependencies-dag-optimization.md)
