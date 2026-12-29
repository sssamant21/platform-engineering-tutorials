# Chapter 014 — GitLab CI/CD Artifacts, Caching, Reports and Pipeline Data Flow

**Part 03 — GitLab CI/CD Fundamentals** | **Chapter 014 of 100**  
**Audience:** SREs, DevOps, platform engineers and CI/CD administrators  
**Lab:** Disposable private GitLab project, Python standard library, nonprivileged runner  
**Reference architecture:** GitLab CI validates and packages → trusted build publishes immutable image → approved GitOps promotion → Argo CD → Dev/Test/Staging/Prod namespaces on a shared Kubernetes cluster.

> **Safety:** Do not store passwords, tokens, kubeconfigs, signing keys or customer data in artifacts, caches, dotenv reports or job traces. Use synthetic training data only.

## 1. Learning objectives

You will learn to:

1. Distinguish artifacts, caches, job logs and GitLab reports.
2. Pass files safely between jobs using `needs: artifacts`.
3. Configure artifact paths, expiration, access and retention.
4. Cache nonsecret dependencies with appropriate keys and fallback strategies.
5. Publish test results and distinguish coverage percentages from line annotations.
6. Troubleshoot missing, stale, expired or unauthorized pipeline data.
7. Apply enterprise data-flow and supply-chain controls.

## 2. Pipeline data-flow architecture

1. GitLab creates a merge request (MR) pipeline. The validation job checks Python syntax.
2. The test job runs three required cases and writes JUnit XML for GitLab. A failed test blocks packaging through its exit status.
3. Packaging waits for tests without downloading the report. It archives source from its own checkout and publishes the archive, checksum and manifest.
4. Verification downloads those three files and compares them with its checkout. The optional cache experiment runs independently.
5. Later modules cover trusted builds, signed image digests and reviewed GitOps promotion.

**Key distinction:** Artifacts transfer or preserve outputs from a specific job/pipeline; caches accelerate reuse across jobs/pipelines and must be treated as untrusted performance hints.

## 3. Artifact scope and lifecycle

Sections 3–6 contain separate examples. Use the full pipeline from Section 7 for the lab.

```yaml
stages: [package]

package:
  stage: package
  script:
    - mkdir -p dist
    - echo "training-only" > dist/result.txt
  artifacts:
    name: "demo-app-$CI_COMMIT_SHA-$CI_PIPELINE_ID"
    access: developer
    paths:
      - dist/result.txt
    expire_in: 7 days
    when: on_success
```

| Setting | Purpose | Operational consideration |
| --- | --- | --- |
| `paths` | Files uploaded from job workspace | Use narrow paths; avoid secret-bearing directories |
| `exclude` | Omit matching files | Pattern matching is not a substitute for data classification |
| `expire_in` | Retention period | Some artifacts may be kept longer by instance/project retention behavior |
| `when` | Upload on success/failure/always | Failure diagnostics may expose sensitive data |
| `name` | Human-readable artifact archive name | Include commit or pipeline identifier |
| `access` | Restrict download visibility where supported | Verify version-specific behavior and API access |
| `reports` | Structured GitLab report ingestion | Report formats and UI features differ |

Artifact retention and access settings are subject to GitLab instance configuration, project policy and feature availability. **Do not assume `expire_in` is an absolute deletion deadline** without checking keep-latest-successful-pipeline and retention policies.

On versions supporting `artifacts:access`, `developer` limits UI and API downloads to Developer or higher. This setting does not prevent downstream artifact forwarding or necessarily block runner API access with job tokens. Review job-token access and CI/CD visibility separately. The setting also applies to report artifacts. Plan for retention of the latest successful artifacts per ref.

## 4. Downloading artifacts with DAG dependencies

```yaml
stages: [package, verify]

package:
  stage: package
  script:
    - mkdir -p dist
    - printf 'hello\n' > dist/output.txt
  artifacts:
    paths:
      - dist/output.txt

verify:
  stage: verify
  needs:
    - job: package
      artifacts: true
  script:
    - test -s dist/output.txt
```

Without explicit dependencies, jobs normally fetch earlier-stage artifacts. A job with `needs` can download artifacts only from listed producers. Download defaults to true for each entry. Set `artifacts: false` when only ordering matters. Avoid mixing `needs` and `dependencies` in the same job; use one consistent supported pattern.

If an upstream job may be omitted by `rules`, evaluate whether an optional dependency is appropriate. Never mark a required security or provenance producer optional simply to make pipeline creation succeed.

## 5. Cache dependencies safely

This separate example assumes an approved, fully pinned and hashed requirements file. The cache path is inside the project directory. The fallback is useful only if another trusted job has populated that key in the same cache partition.

```yaml
install_dependencies:
  image: python:3.12-slim
  variables:
    PIP_CACHE_DIR: "$CI_PROJECT_DIR/.cache/pip"
  cache:
    key:
      prefix: "pip-python312"
      files: [requirements.txt]
    fallback_keys:
      - pip-python312-baseline
    paths: [.cache/pip/]
    policy: pull-push
  script:
    - python -m pip install --require-hashes -r requirements.txt
```

Fallback keys are checked in order after a miss. If none exists, installation must still work. A pull-push job writes to the primary key on success. Keep cache and artifact paths separate because the runner restores caches before downloading artifacts.

Cache guidance:

- Cache dependency downloads, not secrets, source-of-truth deployment manifests or signed release evidence.
- Use lockfiles and stable keys to reduce stale dependency reuse.
- Understand runner storage: local cache may not be shared across runner hosts; distributed cache requires compatible object storage configuration.
- Restrict sharing between protected and unprotected branches and between trusted/untrusted runners.
- Treat cache content as untrusted; package integrity and dependency lock validation still apply.
- Use `policy: pull` for jobs that should consume but not mutate a shared cache, where appropriate.
- Do not rely on caches for required cross-job output transfer.

**Security risk:** Cache poisoning is possible when untrusted code can write cache data later consumed by trusted jobs. Separate trust domains and prefer immutable, verified dependencies.

## 6. GitLab report artifacts

### JUnit test report

```yaml
unit_tests:
  stage: test
  image: python:3.12-slim
  script:
    - python -B -m scripts.run_tests
  artifacts:
    when: always
    reports:
      junit: reports/junit.xml
    paths:
      - reports/junit.xml
```

This example uses the runner in Section 7. GitLab attempts to upload declared reports on both success and failure. `when: always` also requests the ordinary downloadable archive under `paths` after a failed test. Including the XML in both places can store it twice. Missing files, timeouts or runner failures can prevent collection. The report displays outcomes while the script exit status determines the job result.

### Coverage

Use `coverage` with a matching regular expression to extract a percentage from actual tool output. Use `artifacts:reports:coverage_report` with Cobertura or JaCoCo XML for line annotations in the MR diff. Configure both for both views. The standard-library lab does not generate coverage data.

### Dotenv

```yaml
stages: [package, verify]

build_metadata:
  stage: package
  script:
    - mkdir -p dist
    - echo "BUILD_CHANNEL=training" > dist/build.env
  artifacts:
    reports:
      dotenv: dist/build.env

read_metadata:
  stage: verify
  needs:
    - job: build_metadata
      artifacts: true
  script:
    - test "$BUILD_CHANNEL" = "training"
```

GitLab makes the value available to the downstream job at runtime. It arrives too late for pipeline creation rules. Avoid a conflicting project or pipeline variable of the same name. Dotenv reports are intended for small, nonsecret runtime metadata. They have format, size and variable-count limits and can be downloaded or propagated depending on job permissions. **Never store credentials in dotenv artifacts.**

### Other reports

Depending on supported GitLab features, pipelines can ingest code quality, security, dependency, container, SAST and other report formats. Verify template compatibility, licensing and actual UI behavior. A report file existing on disk does not guarantee GitLab parsed or surfaced it.

## 7. Hands-on lab — artifact transfer, cache and JUnit report

### Prerequisites

- Disposable private GitLab project `https://gitlab.example.com/training/demo-app`.
- Nonprivileged runner with Python 3.12 container image support.
- Git CLI, optional local Python 3.12.
- No production credentials.

### Step A — Prepare the project

Initialize a fresh project with a README on main. Use Bash (Git Bash on Windows), Python 3.12 and an isolated Docker or Kubernetes runner accepting untagged jobs. Replace the URL and verify the remote before editing. Stop on unexpected errors.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch014-artifacts &&
mkdir -p src tests scripts &&
touch src/__init__.py tests/__init__.py scripts/__init__.py &&
printf '__pycache__/\n*.pyc\ndist/\nreports/\n.cache/\n' > .gitignore
```

Use this layout.

```text
demo-app/
├── .gitignore
├── .gitlab-ci.yml
├── README.md
├── src/
│   ├── __init__.py
│   └── calculator.py
├── tests/
│   ├── __init__.py
│   └── test_calculator.py
└── scripts/
    ├── __init__.py
    ├── run_tests.py
    ├── package.py
    └── verify.py
```

Leave all three `__init__.py` files empty. Run the scripts as modules from the project root.

`src/calculator.py`:

```python
def add(a: int, b: int) -> int:
    return a + b


def divide(a: float, b: float) -> float:
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return a / b
```

`tests/test_calculator.py`:

```python
import unittest
from src.calculator import add, divide


class CalculatorTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_divide(self):
        self.assertEqual(divide(8, 2), 4.0)

    def test_zero_division(self):
        with self.assertRaises(ZeroDivisionError):
            divide(1, 0)


if __name__ == "__main__":
    unittest.main()
```

`README.md`:

```markdown
# demo-app

Disposable GitLab artifacts, caching and reports lab.
```

### Step B — Test runner that writes genuine JUnit XML

`scripts/run_tests.py`:

```python
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

names = ("test_add", "test_divide", "test_zero_division")
group = "tests.test_calculator.CalculatorTests"
root = ET.Element("testsuite", name="demo-app", tests=str(len(names)))
counts = {"failure": 0, "error": 0, "skipped": 0}
runner = unittest.TextTestRunner(verbosity=2)
for name in names:
    suite = unittest.defaultTestLoader.loadTestsFromName(f"{group}.{name}")
    start = time.perf_counter()
    result = runner.run(suite)
    case = ET.SubElement(root, "testcase", classname=group, name=name,
                         file="tests/test_calculator.py",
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

The runner executes each named case once and records its outcome immediately. A skipped required case also fails this lab. A missing method is reported as an error. The fixed list does not discover additional tests. Use a maintained JUnit reporter for larger suites and restrict access to test logs.

### Step C — Packaging and manifest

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
    for name in ("src/__init__.py", "src/calculator.py"):
        if Path(name).is_symlink() or not Path(name).is_file():
            raise SystemExit("Expected regular source files")
        tar.add(name, arcname=name)

digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(out / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
(out / "manifest.json").write_text(
    json.dumps({
        "name": "demo-app",
        "commit": os.environ["CI_COMMIT_SHA"],
        "pipeline": os.environ["CI_PIPELINE_ID"],
        "sha256": digest
    }, indent=2) + "\n",
    encoding="utf-8"
)
print(f"Created training archive sha256={digest}")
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
    "name": "demo-app",
    "commit": os.environ["CI_COMMIT_SHA"],
    "pipeline": os.environ["CI_PIPELINE_ID"],
    "sha256": digest,
}
if json.loads((out / "manifest.json").read_text(encoding="utf-8"),
                  object_pairs_hook=unique_fields) != expected:
    raise SystemExit("Manifest differs from this pipeline")
with tarfile.open(archive, "r:gz") as tar:
    if tar.getnames() != ["src/__init__.py", "src/calculator.py"]:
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

### Step D — Complete pipeline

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

unit_tests:
  stage: test
  needs:
    - job: lint
      artifacts: false
  script:
    - python -B -m scripts.run_tests
  artifacts:
    when: always
    reports:
      junit: reports/junit.xml
    paths:
      - reports/junit.xml
    access: developer
    expire_in: 7 days

package:
  stage: package
  needs:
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

This pipeline uses only standard-library Python, so it deliberately does **not** require dependency caching. In Step H, you will add a safe cache experiment separately; a cache with no reusable inputs is not a useful optimization.

The workflow admits MR events and pushes to the default branch. The training image tag can move. Pin a reviewed digest in production. Use a GitLab version supporting `artifacts:access` and confirm the intended users can download the files.

### Step E — Run locally

Use the project root. These local labels are placeholders. Verification checks consistency with the current source, not publisher identity.

```bash
(
  set -eu
  export CI_COMMIT_SHA=local-checkout CI_PIPELINE_ID=local-run
  python -m compileall -q src tests scripts
  python -B -m scripts.run_tests
  python -B -m scripts.package
  python -B -m scripts.verify
)
```

### Step F — Create MR and inspect reports

Check the complete pipeline in GitLab CI Lint. Review the staged diff and ensure generated reports and archives are absent.

```bash
git add .gitignore .gitlab-ci.yml README.md src/ tests/ scripts/ &&
git diff --cached --check &&
git diff --cached
```

```bash
git commit -m "ci: add artifact transfer and JUnit reporting lab" &&
git push -u origin feature/ch014-artifacts
```

Open an MR to main and keep it open during the exercises.

Expected:

```text
lint         passed
unit_tests   passed (3 tests)
package      passed
verify       passed
```

Inspect the test report and download `dist/demo-app.tar.gz`, `dist/SHA256SUMS`, `dist/manifest.json` and `reports/junit.xml`. Confirm the report reflects actual executed tests.

### Step G — Negative test: genuine failing test

Change the expected `test_add` value from `5` to `6`, commit and push.

Expected:
- `unit_tests` fails.
- Check that the failed job produced JUnit XML and GitLab received both the report and downloadable file.
- The report includes a failure, not a fabricated success.
- `package` and `verify` do not run.

Restore `5`, push and confirm green.

### Step H — Safe cache experiment

Add a standalone job that caches **only synthetic, reproducible data**:

```yaml
cache_demo:
  stage: validate
  cache:
    key: "demo-cache-v1"
    paths:
      - .cache/demo/
    policy: pull-push
  script:
    - mkdir -p .cache/demo
    - |
      if test -f .cache/demo/marker.txt; then
        echo "Marker present"
      else
        echo "Marker absent"
      fi
      printf '%s\n' synthetic-cache-data > .cache/demo/marker.txt
```

Append the job to the lab YAML. Run two MR pipelines on the same branch and inspect runner logs for cache restoration and upload. A marker alone cannot prove a restore because a reused workspace may retain files. Cache availability depends on runner storage, branch protection, the triggering user’s role and configuration. On GitLab 18.4.5 and later, a Maintainer or Owner can receive the protected suffix even on an unprotected branch. Use the same test role for both runs. Even then, the second run may miss. **Never make a required build result depend on a cache hit.**

For a production dependency cache, use dependency lockfile keys, separate protected/unprotected cache scopes and verify downloaded packages independently.

### Step I — Negative test: missing producer artifact

Use a fresh checkout with no tracked or cached `dist/` files. In a separate disposable MR based on the working lab, change only the `package` entry under `verify.needs` to `artifacts: false`. Keep the verification script unchanged. The job still waits for packaging.

Expected: `verify` cannot find the required `dist` files and fails. Restore `artifacts: true` and confirm recovery.

### Step J — Cleanup

Close the negative-test MR without merging. Remove the optional cache job and failure edits from the original MR before final review. Delete disposable branches. Do not delete audit evidence under retention or modify shared runners.

## 8. Enterprise data governance

| Data type | Appropriate destination | Avoid |
| --- | --- | --- |
| Unit test results | JUnit report artifacts | Secrets or customer records |
| Source package for lab | Short-lived artifact | Treating archive as signed release |
| Production container image | Controlled registry with digest | Mutable tag-only promotion |
| SBOM/provenance | Governed artifact/registry system | Unreviewed, editable evidence |
| Dependency downloads | Isolated cache | Sharing across untrusted/trusted runners |
| Runtime credentials | Secret manager/workload identity | Artifacts, caches, dotenv and logs |
| Environment desired state | Reviewed GitOps repository | CI-local files as source of truth |

For enterprise use, classify artifacts, enforce access, review retention, and audit downloads where supported. Pipeline artifacts alone do not establish tamper-proof supply-chain provenance.

## 9. Troubleshooting runbook

| Symptom | Likely cause | Safe action |
| --- | --- | --- |
| Artifact missing | Wrong path, `needs` config or expiry | Inspect producer logs, paths and download rules |
| JUnit UI empty | Malformed XML, incorrect path, unsupported report | Validate actual XML and GitLab parser |
| Failed tests appear successful | Test runner swallowed nonzero exit | Propagate genuine test result |
| Cache always misses | Runner storage, key changes or branch partition | Inspect cache backend and key |
| Cache contaminated | Untrusted writers share trusted cache | Separate trust domains and invalidate |
| Artifacts kept too long | Retention/keep-latest policy | Review instance/project settings |
| Download forbidden | Permissions or artifact access policy | Check authorized identity and project |
| Dotenv unexpectedly overrides value | Variable precedence | Remove secret data and inspect effective sources |
| Report includes sensitive data | Unsafe test output | Contain, revoke/rotate if necessary, investigate |

## 10. Production acceptance checklist

- [ ] Artifact producer/consumer dependencies explicitly configured.
- [ ] Job artifacts contain only classified nonsecret outputs.
- [ ] Artifact expiry and actual retention behavior verified.
- [ ] JUnit report reflects real passing and failing tests.
- [ ] Failed tests block packaging.
- [ ] Cache used only as an optimization, not a correctness dependency.
- [ ] Protected and unprotected cache trust boundaries reviewed.
- [ ] Dotenv artifacts do not contain credentials.
- [ ] Runner, artifact and report permissions documented.
- [ ] Release image digests and GitOps approvals remain separate from training archives.
- [ ] Actual MR/pipeline IDs, report status and artifact checksums recorded.

## 11. Knowledge checks

1. Why are artifacts appropriate for passing a package between jobs, but caches are not?
2. How does `when: always` affect the ordinary archive when JUnit is also declared under `reports`?
3. What does `needs: artifacts: true` accomplish?
4. Why can an artifact survive longer than its configured `expire_in`?
5. How can cache poisoning cross CI trust boundaries?
6. Why should dotenv reports never contain secrets?
7. Why is a checksum not the same as a cryptographic signature?

## 12. Completion criteria

**Pass:** You run a four-job MR pipeline, produce a genuine JUnit report, verify an archive via explicit artifact transfer, observe a failed test correctly reported, and demonstrate that caching is optional.

## Official references

- [GitLab predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)
- [Job artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [GitLab YAML reference](https://docs.gitlab.com/ci/yaml/)
- [Report types](https://docs.gitlab.com/ci/yaml/artifacts_reports/)
- [Cache policies and fallback keys](https://docs.gitlab.com/ci/caching/)
- [JUnit reports](https://docs.gitlab.com/ci/testing/unit_test_reports/)
- [Coverage reporting](https://docs.gitlab.com/ci/testing/code_coverage/)
- [Dotenv reports](https://docs.gitlab.com/ci/variables/dotenv_variables/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Runner execution order](https://docs.gitlab.com/ci/jobs/job_execution/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python tarfile](https://docs.python.org/3.12/library/tarfile.html)
- [Python hashlib](https://docs.python.org/3.12/library/hashlib.html)
- [ElementTree XML](https://docs.python.org/3.12/library/xml.etree.elementtree.html)

---

[← Previous · 013](013-gitlab-cicd-variables-environments-secrets-configuration-precedence.md) · [GitOps index](../README.md) · [Next · 015 →](015-gitlab-cicd-fundamentals-pipeline-reliability-capstone.md)
