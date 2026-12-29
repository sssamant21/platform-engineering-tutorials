# Chapter 005 — Enterprise GitLab CI/CD Foundations Capstone: Secure Pipeline and Release Governance

**Part 01 — Final Capstone**  
**Track:** GitLab CI/CD → Immutable Artifacts → Reviewed GitOps → Argo CD → Kubernetes  
**Lab:** `demo-app` in a disposable GitLab project  
**Reference environment model:** One Kubernetes cluster, separate `demo-dev`, `demo-test`, `demo-staging`, `demo-prod` namespaces  
**Scope:** CI and governance acceptance. Actual Kubernetes delivery, image signing, Helm packaging, Argo CD reconciliation and production promotion are implemented in later modules.

## 1. Learning objectives

On completion you can:

1. Design an auditable GitLab merge-request workflow with branch protection, review and CI checks.
2. Build a repeatable multi-stage pipeline that validates, tests, packages and verifies a release candidate.
3. Produce test reports, checksum manifests and a release metadata manifest linked to the Git commit.
4. Demonstrate failure gating, artifact retention, runner isolation and secret-safe configuration.
5. Explain the separate production GitOps approval boundary and release promotion lifecycle.
6. Collect objective evidence for an enterprise acceptance review.

## 2. Capstone architecture and trust boundaries

1. A developer opens a merge request (MR). A least-privileged runner validates the project, runs three tests, packages the source and verifies the downloaded files.
2. Reviewers examine the changes and pipeline results. After merge, a push to the protected default branch runs the same four jobs against the integrated revision.
3. In later modules a trusted pipeline builds, scans, publishes and signs an image from approved source. It proposes the resulting digest through a separate GitOps MR.
4. Argo CD reconciles each approved promotion. Development, test, staging and production share the reference cluster, so namespace boundaries alone cannot contain a cluster-wide outage.

**Do not treat a successful capstone CI pipeline as production deployment authorization.** A real production release requires additional security, identity, registry, GitOps, Argo CD and operational controls.

## 3. Capstone repository

```text
demo-app/
├── .gitlab-ci.yml
├── .gitignore
├── CODEOWNERS
├── README.md
├── src/
│   ├── __init__.py
│   └── calculator.py
├── tests/
│   ├── __init__.py
│   └── test_calculator.py
└── scripts/
    ├── validate.py
    ├── make_release.py
    └── verify_release.py
```

Initialize a fresh disposable GitLab project with a README on `main`. Have a maintainer add the root CODEOWNERS file and set up the branch rules in Section 6 **before** this exercise. A newly proposed ownership file cannot enforce its own review. Keep other training pipelines intact.

Use Python 3.12 and Bash (Git Bash on Windows). In a clean clone, verify the training remote and an empty status before continuing. Stop on any error.

Confirm the intended project before running this block. Stop on any nonzero result. A clean status alone cannot detect local commits ahead of main. The comparison with the fetched commit catches that case.

```bash
git remote -v &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
{ test -z "$lab_state" || { echo "Stop. Use a clean training checkout." >&2; false; }; } &&
git switch main &&
git pull --ff-only origin main &&
lab_head=$(git rev-parse HEAD) &&
lab_remote=$(git rev-parse FETCH_HEAD) &&
test "$lab_head" = "$lab_remote" &&
git switch -c feature/ch005-foundations-capstone &&
mkdir -p src tests scripts &&
touch src/__init__.py tests/__init__.py
```

Create `.gitignore` in the project root.

```text
__pycache__/
*.pyc
/dist/
/reports/
```

## 4. Build the application and tests

Leave both `__init__.py` files empty.

### `src/calculator.py`

```python
def add(a: int, b: int) -> int:
    return a + b


def divide(a: int, b: int) -> float:
    if b == 0:
        raise ValueError("division by zero")
    return a / b
```

### `tests/test_calculator.py`

```python
import unittest
from src.calculator import add, divide


class CalculatorTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

    def test_divide(self):
        self.assertEqual(divide(9, 3), 3.0)

    def test_divide_by_zero(self):
        with self.assertRaises(ValueError):
            divide(9, 0)


if __name__ == "__main__":
    from pathlib import Path
    from xml.etree import ElementTree as ET

    reports = Path("reports")
    reports.mkdir(exist_ok=True)
    suite = ET.Element("testsuite", name="calculator", tests="3")
    failures = 0
    with (reports / "tests.txt").open("w", encoding="utf-8") as log:
        runner = unittest.TextTestRunner(stream=log, verbosity=2)
        for name in ("test_add", "test_divide", "test_divide_by_zero"):
            case = ET.SubElement(suite, "testcase", classname="CalculatorTests",
                                 name=name, file="tests/test_calculator.py")
            result = runner.run(unittest.defaultTestLoader.loadTestsFromName(
                name, CalculatorTests
            ))
            if (result.testsRun != 1 or not result.wasSuccessful()
                    or result.skipped or result.expectedFailures):
                failures += 1
                details = result.failures + result.errors + result.skipped + result.expectedFailures
                ET.SubElement(case, "failure").text = (
                    details[0][1] if details else "Required test did not pass"
                )
    suite.set("failures", str(failures))
    ET.ElementTree(suite).write(reports / "junit.xml", encoding="utf-8",
                                xml_declaration=True)
    print((reports / "tests.txt").read_text(encoding="utf-8"))
    raise SystemExit(1 if failures else 0)
```

### `scripts/validate.py`

```python
from pathlib import Path

required = [
    Path("src/__init__.py"),
    Path("src/calculator.py"),
    Path("tests/__init__.py"),
    Path("scripts/verify_release.py"),
    Path("CODEOWNERS"),
    Path(".gitignore"),
    Path("README.md"),
    Path("tests/test_calculator.py"),
    Path("scripts/make_release.py"),
    Path(".gitlab-ci.yml"),
]
missing = [str(path) for path in required if not path.is_file()]
if missing:
    raise SystemExit("Missing required files: " + ", ".join(missing))
print("PASS: required project files present")
```

### `scripts/make_release.py`

```python
import gzip
import io
import hashlib
import json
import os
from pathlib import Path
import tarfile

dist = Path("dist")
dist.mkdir(exist_ok=True)
archive = dist / "demo-app-source.tar.gz"

with archive.open("wb") as raw:
    with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w") as tar:
            for name in ("src/__init__.py", "src/calculator.py"):
                path = Path(name)
                if path.is_symlink() or not path.is_file():
                    raise SystemExit(f"Expected a regular file: {name}")
                data = path.read_bytes()
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))

digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(dist / "SHA256SUMS").write_text(
    f"{digest}  {archive.name}\n", encoding="utf-8"
)
manifest = {
    "application": "demo-app",
    "source_commit": os.environ["CI_COMMIT_SHA"],
    "pipeline_id": os.environ["CI_PIPELINE_ID"],
    "artifact": archive.name,
    "sha256": digest,
    "artifact_type": "training-source-archive",
}
(dist / "release-manifest.json").write_text(
    json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(manifest, indent=2))
```

The package contains only the two named files. Fixed order and normalized metadata keep timestamps, owners and bytecode out of the archive. Compare repeat builds with the same toolchain and source bytes. Different compression libraries or checkout line endings can change the digest.

### `scripts/verify_release.py`

```python
import hashlib
import json
import os
from pathlib import Path
import tarfile

dist = Path("dist")
archive = dist / "demo-app-source.tar.gz"
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
expected = {
    "application": "demo-app",
    "source_commit": os.environ["CI_COMMIT_SHA"],
    "pipeline_id": os.environ["CI_PIPELINE_ID"],
    "artifact": archive.name,
    "sha256": digest,
    "artifact_type": "training-source-archive",
}
if not expected["source_commit"] or not expected["pipeline_id"]:
    raise SystemExit("Missing build identity")
if (dist / "SHA256SUMS").read_text(encoding="utf-8") != f"{digest}  {archive.name}\n":
    raise SystemExit("Checksum mismatch")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise SystemExit("Duplicate manifest field")
    return fields


raw = (dist / "release-manifest.json").read_text(encoding="utf-8")
if json.loads(raw, object_pairs_hook=unique_fields) != expected:
    raise SystemExit("Manifest mismatch")
names = ["src/__init__.py", "src/calculator.py"]
with tarfile.open(archive, "r:gz") as tar:
    if tar.getnames() != names:
        raise SystemExit("Unexpected archive contents")
    for member in tar.getmembers():
        if not member.isfile():
            raise SystemExit("Unexpected archive member type")
        stream = tar.extractfile(member)
        if stream is None or stream.read() != Path(member.name).read_bytes():
            raise SystemExit("Archive differs from checkout")
print("PASS: checksum, manifest and source verified")
```

Verification compares the downloaded archive with the current checkout without extracting it to disk. An MR author can also change these scripts. Trusted provenance requires a separate controlled signing and verification process.

## 5. Enterprise-style GitLab CI/CD pipeline

Create `.gitlab-ci.yml`:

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
  PYTHONUNBUFFERED: "1"

validate:
  stage: validate
  script:
    - python -m compileall -q src tests scripts
    - python scripts/validate.py

unit_tests:
  stage: test
  needs:
    - validate
  script:
    - python -m tests.test_calculator
  artifacts:
    when: always
    reports:
      junit: reports/junit.xml
    paths:
      - reports/tests.txt
      - reports/junit.xml
    expire_in: 7 days

package:
  stage: package
  needs:
    - job: unit_tests
      artifacts: false
  script:
    - python scripts/make_release.py
  artifacts:
    paths:
      - dist/demo-app-source.tar.gz
      - dist/SHA256SUMS
      - dist/release-manifest.json
    expire_in: 14 days

verify:
  stage: verify
  needs:
    - job: package
      artifacts: true
  script:
    - python scripts/verify_release.py
```

**How to read the pipeline.** The workflow admits MR events and default-branch pushes. The test module runs each required case once. A failed, skipped or missing required test makes the command fail. GitLab displays JUnit results separately from the job exit code. An early import error may prevent report creation.

Packaging waits for tests without downloading reports. Verification receives the package job’s artifacts and a checkout of the same revision. Keep artifact access restricted. GitLab can retain the latest successful artifacts on each ref beyond the stated expiry.

**Runner requirements:** An authorized, non-privileged runner with a Docker or Kubernetes executor accepting untagged jobs must be available. Production builds should use pinned images and controlled dependency versions; the educational `python:3.12-slim` tag is not an immutable production pin.

## 6. Governance and branch protection

### `CODEOWNERS`

```text
# Replace with existing authorized GitLab groups
/CODEOWNERS           @platform-reviewers
/tests/               @platform-reviewers
/.gitlab-ci.yml       @platform-reviewers
/scripts/             @platform-reviewers
```

Replace the placeholder with an eligible group. GitLab Free approvals are optional. Premium and Ultimate support required approvals and Code Owner enforcement. Verify the actual project settings. Inspect each required approval rule for eligible independent reviewers. An impossible ordinary rule can show **Auto approved**. Treat that as a failed control. An invalid rule created by a merge request approval policy instead blocks the MR with **Action required**.

1. Protect `main`. Set **Allowed to push and merge** to **No one**, **Allowed to merge** to **Maintainers** and disable force pushes. Review overlapping group and wildcard rules. Protect release tags separately.
2. Enable **Pipelines must succeed** and keep skipped pipelines from counting as successful. Confirm the first MR pipeline can run before relying on this check.
3. Require independent review and Code Owner approval where available. Prevent author approval and check whether subsequent changes invalidate earlier approval.
4. Isolate the runner from publishing credentials and production systems. Keep protected resource access for MR pipelines disabled. Do not grant broad project permissions to resolve a pending job.

Keep production GitOps configuration in a separate protected repository or project with its own approval and authorization controls.

## 7. Execute the lab

### Step A — Review and commit

On the branch created in Section 3, run CI Lint on the complete YAML. Inspect the staged diff for unrelated changes or sensitive data.

```bash
git add .gitlab-ci.yml .gitignore src/__init__.py src/calculator.py tests/__init__.py tests/test_calculator.py scripts/validate.py scripts/make_release.py scripts/verify_release.py &&
git diff --cached --check &&
git diff --cached
```

```bash
git commit -m "ci: complete foundations capstone" &&
git push -u origin feature/ch005-foundations-capstone
```

### Step B — Open and validate a merge request

Open a GitLab MR from the feature branch to `main`. Validate the CI configuration with GitLab CI Lint. Confirm the four jobs appear:

```text
validate       passed
unit_tests     passed
package        passed
verify         passed
```

Inspect the job trace and artifact download. The release manifest must contain the current `CI_COMMIT_SHA` and `CI_PIPELINE_ID`.

### Step C — Run the equivalent checks locally

From the clean project root after committing, run the following in Bash. The subshell stops on errors and keeps the local identity separate from the parent shell. For Windows, use Git Bash with Python 3.12 on PATH and verify the local result before relying on it.

```bash
(
  set -eu
  lab_state=$(git status --porcelain=v1 --untracked-files=all)
  test -z "$lab_state"
  CI_COMMIT_SHA=$(git rev-parse HEAD)
  CI_PIPELINE_ID=local-lab
  export CI_COMMIT_SHA CI_PIPELINE_ID
  python scripts/validate.py
  python -m compileall -q src tests scripts
  python -m tests.test_calculator
  python scripts/make_release.py
  python scripts/verify_release.py
)
```

The local ID is a placeholder. Record only real GitLab pipeline IDs as acceptance evidence.

### Step D — Prove failure gating

Temporarily change `self.assertEqual(add(2, 3), 5)` to expect `6`. Commit and push to the feature branch.

Expected:
- Validation passes.
- Unit tests fail.
- Packaging and verification do not run.
- Inspect the failed job’s text log and JUnit XML for the failed assertion. Confirm upload in GitLab. A timeout, missing file or runner interruption can prevent upload.

Restore the test to expect `5`, commit and push. Confirm the MR pipeline is green again.

### Step E — Validate approval enforcement

Inspect the effective permissions for an ordinary Developer account on the disposable project. Check the blocked merge state during the failed pipeline and again with a passing pipeline before required approval. Record each observed reason separately. If policy enforcement cannot be observed, mark it unverified.

### Step F — Merge and verify traceability

After the required approvals, merge through GitLab. Record the MR URL, merged commit SHA, pipeline ID, artifact checksum and release manifest. Confirm the default-branch pipeline passes. Match each manifest to its own pipeline and checkout. The MR and merged revision can have different commit IDs.

### Step G — Cleanup and recovery

Remove only disposable feature branches and lab resources. If the merged change needs to be undone, create a reviewed revert MR. Never force-push protected `main` or delete shared CI artifacts as a cleanup shortcut.

## 8. Evidence collection

| Evidence | Acceptance criterion |
| --- | --- |
| GitLab MR URL | Reviewed and approved change |
| Protected branch settings | Direct push restrictions effective |
| CI pipeline URL and ID | Four stages pass |
| Test logs | Three distinct passing JUnit cases and text output |
| Artifact checksum | `SHA256SUMS` verification passes |
| Release manifest | Source commit and pipeline ID match |
| Failure injection | Failed test blocks package and verify |
| Runner inventory | Runner trust tier and permissions documented |
| Secret audit | No privileged secrets available to MR jobs |
| Revert plan | Safe rollback procedure documented |

**Do not fabricate evidence.** Capture actual job output, links and settings from the disposable project.

## 9. Operational troubleshooting

| Symptom | Investigation | Recovery |
| --- | --- | --- |
| MR pipeline absent | `workflow: rules`, MR pipeline settings | Validate YAML and project configuration |
| Job stuck | Runner online, tags, scope, concurrency | Restore runner capacity or configuration |
| Test failure | Unit-test job log, expected results | Correct code/test and rerun |
| Artifact unavailable | `artifacts.paths`, retention, job status | Fix paths/expiry and rerun |
| Checksum mismatch | Artifact download, unexpected mutation | Rebuild from trusted source; investigate |
| MR merge blocked | Pipeline, approvals, conflicts | Address policy checks; do not bypass |
| Protected push succeeds unexpectedly | Branch rules, role privileges | Correct protection and audit activity |
| Credential leaked | Logs, variables, runner permissions | Revoke and rotate; follow incident process |

## 10. Production readiness gaps intentionally deferred

The foundations capstone is **not a production release pipeline** until these later-module controls are implemented:

- Immutable container image build and registry publishing.
- Software composition analysis, image scanning, SBOM and provenance attestation.
- Image signing and admission verification.
- Versioned Helm charts and tested values per environment.
- Protected GitOps repository with separate promotion approvals.
- Argo CD AppProjects, Applications/ApplicationSets, RBAC and sync policies.
- Kubernetes workload identity, external secrets, NetworkPolicies, ResourceQuotas and Pod Security.
- Progressive rollout, SLO monitoring, rollback drills and disaster recovery.

For a shared cluster, additionally assess dedicated production node pools and cluster-wide failure risks; separate production clusters may be required for stronger isolation.

## 11. Acceptance scorecard

| Control | Pass condition |
| --- | --- |
| Git governance | Protected branch, independent review, auditable merge |
| CI correctness | File checks, compilation, unit tests, packaging and verification all pass |
| Negative testing | Intentional unit-test failure blocks downstream jobs |
| Artifact integrity | Downloaded archive matches recorded SHA-256 |
| Traceability | Manifest records actual source commit and pipeline ID |
| Runner security | No production secrets or privileged deployment access |
| Change recovery | Reviewed revert process available |
| Deployment separation | CI does not directly mutate production Kubernetes resources |

**Completion rule:** All eight controls must pass to close Part 01. If a control cannot be tested because of GitLab tier or permissions, mark it **Not Verified**, not Pass.

## 12. Knowledge assessment

1. Why should CI build once instead of rebuilding per environment?
2. How do merge request approval and production deployment approval differ?
3. Why is SHA-256 not a substitute for artifact signing?
4. What prevents untrusted MR code from accessing production credentials?
5. What does Argo CD add that a CI job running `kubectl apply` does not?
6. Which risks remain when Dev, Test, Staging and Production share a cluster?

## 13. Part 01 completion

Record the result and evidence for each control. Leave Part 01 open until all eight are demonstrated in the training project. Local tests alone cannot establish GitLab enforcement.

## Official references

- [Python JSON repeated names](https://docs.python.org/3.12/library/json.html)
- [GitLab overlapping protection rules](https://docs.gitlab.com/user/project/repository/branches/protection_rules/)
- [Git status and porcelain output](https://git-scm.com/docs/git-status)
- [GitLab YAML reference](https://docs.gitlab.com/ci/yaml/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Artifact downloads and retention](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Branch protection](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [Approval tiers](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Pipeline merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [JUnit reports](https://docs.gitlab.com/ci/testing/unit_test_reports/)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python tarfile](https://docs.python.org/3.12/library/tarfile.html)
- [Python gzip](https://docs.python.org/3.12/library/gzip.html)
- [Python hashlib](https://docs.python.org/3.12/library/hashlib.html)

---

[← Previous · 004](004-gitlab-cicd-variables-secrets-artifacts-caching-secure-configuration.md) · [GitOps index](../README.md) · [Next · 006 →](../02-gitlab-repository-administration/006-enterprise-gitlab-groups-projects-access-control.md)
