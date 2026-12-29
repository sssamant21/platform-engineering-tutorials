# Chapter 020 — Enterprise GitLab Pipeline Design, Testing and Runner Operations Capstone

**Part 04 — Final Capstone** | **Chapter 020 of 100**  
**Audience:** SRE, infrastructure, platform, DevSecOps and CI operations engineers  
**Prerequisites:** Chapters 016–019, GitLab 18.2 or newer, CI Lint, local Python 3.12, a disposable private GitLab project and an isolated nonprivileged runner  
**Outcome:** Build, break, recover and assess an enterprise-style CI pipeline without deploying anything to production.

> **Safety:** All names and data are synthetic. This exercise requires no cloud credentials, cluster-admin access, Docker socket, production namespace access or privileged runner. Conduct disruption tests only on disposable jobs and runners.

## 1. Capstone mission

You are the on-call platform engineer responsible for a GitLab CI service used by multiple teams. Your task is to demonstrate a reliable pipeline that:

- Checks the identity of the tagged training runner on every script job.
- Reuses centrally understandable CI configuration.
- Executes mandatory syntax, policy, security-sentinel and unit-test gates.
- Starts a downstream child pipeline **only after all required parent checks pass**.
- Creates and verifies an archive with SHA-256 integrity evidence.
- Produces a genuine JUnit report.
- Propagates downstream failures to the parent pipeline.
- Supports repeatable troubleshooting and safe recovery.
- Records operational evidence for an SRE readiness review.

A green pipeline alone is **not** the acceptance criterion: you must show that deliberate failures are detected, enforced and recovered.

## 2. Reference architecture

```mermaid
flowchart TD
    P["MR or default-branch push"] --> L["Lint"]
    P --> R["Repository policy"]
    P --> S["Security sentinel"]
    L --> U["Unit tests and JUnit"]
    L --> T["Child trigger"]
    R --> T
    S --> T
    U --> T
    T --> C["Child contract"]
    C --> B["Package source"]
    B --> V["Verify archive and manifest"]
```

**Execution order:** Lint, policy and the sentinel can run concurrently. Only lint must finish before unit tests start. The trigger waits for all four gates. GitLab handles this trigger without allocating a runner. The trigger mirrors the child status. A later approved merge starts a new default-branch pipeline. Trusted image builds, GitOps promotion and Argo CD reconciliation are outside this exercise.

**Trust model:** Merge request jobs are untrusted. No production secrets are exposed to them. Release authority remains separate from source validation. Shared Kubernetes namespaces do not provide the same isolation as dedicated clusters.

## 3. Operational controls and acceptance criteria

| Control | Expected behavior | Evidence |
| --- | --- | --- |
| Pipeline source | MR and default-branch push parents, child source `parent_pipeline` | Pipeline source and CI Lint |
| Runner eligibility | Training-tagged jobs use training runner | Job details, runner ID |
| Runner privilege | Nonprivileged, no host Docker socket | Runner configuration review |
| Mandatory gates | Failure blocks child trigger | Failed-job pipeline graph |
| Unit tests | Real JUnit output and nonzero failure exit | GitLab test report |
| Child pipeline | Correct source rules and mirrored status | Parent/child IDs |
| Artifact integrity | SHA-256 and manifest checked | Child verify job |
| Cache correctness | Build succeeds without cache | Runner/cache observation |
| Recovery | Revert/fix via reviewed commit and rerun | Before/after pipelines |
| Governance | Protected branch and approvals verified | Project settings review |
| Reliability | Baseline queue and execution times recorded | Job timestamps |
| Security | No sensitive output in logs/artifacts | Access and content review |

## 4. Lab repository layout

```text
demo-app/
├── .gitlab-ci.yml
├── README.md
├── ci/
│   ├── common.yml
│   ├── validation.yml
│   └── child.yml
├── src/
│   ├── __init__.py
│   └── service.py
├── tests/
│   └── test_service.py
├── scripts/
│   ├── __init__.py
│   ├── policy.py
│   ├── security_sentinel.py
│   ├── run_tests.py
│   ├── package.py
│   └── verify.py
└── docs/
    └── RUNBOOK.md
```

Start with a fresh training project initialized with a README on `main`. Substitute your authorized training URL. Use Bash from here through section 10.

```bash
git clone https://gitlab.example.com/training/demo-app.git &&
cd demo-app &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch020-enterprise-capstone &&
mkdir -p ci src tests scripts docs &&
touch src/__init__.py scripts/__init__.py
```

Leave both `__init__.py` files empty. Save each example at the indicated path from the repository root.

### Application: `src/service.py`

```python
def normalize(value: str) -> str:
    result = value.strip().lower()
    if not result:
        raise ValueError("blank input")
    return result


def health() -> dict[str, str]:
    return {"status": "ok"}
```

### Tests: `tests/test_service.py`

```python
import unittest
from src.service import health, normalize


class ServiceTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("  DEMO  "), "demo")

    def test_empty(self):
        with self.assertRaises(ValueError):
            normalize(" ")

    def test_health(self):
        self.assertEqual(health(), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
```

### Policy: `scripts/policy.py`

```python
from pathlib import Path

required = [
    ".gitlab-ci.yml", "README.md", "ci/common.yml",
    "ci/validation.yml", "ci/child.yml",
    "src/__init__.py", "scripts/__init__.py", "scripts/run_tests.py",
    "scripts/package.py", "scripts/verify.py", "scripts/security_sentinel.py",
    "src/service.py", "tests/test_service.py", "docs/RUNBOOK.md",
]
missing = [p for p in required if not Path(p).is_file()]
if missing:
    raise SystemExit(f"FAIL: missing files: {missing}")
print("PASS: repository structure policy")
```

### Synthetic security sentinel: `scripts/security_sentinel.py`

```python
from pathlib import Path

# Training-only sentinel, NOT a real security scanner.
marker = "DEMO_FORBIDDEN_MARKER_123"
for folder in ("src", "tests"):
    for file in Path(folder).rglob("*.py"):
        if marker in file.read_text(encoding="utf-8"):
            raise SystemExit(f"FAIL: synthetic violation: {file}")
print("PASS: synthetic security sentinel")
```

**Production requirement:** Replace the sentinel with actual supported SAST, dependency, secret, container and IaC scanners plus enforceable approval policies. A scanner report by itself may be informational rather than blocking.

## 5. Genuine JUnit reporting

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
    "test_service.ServiceTests.test_health",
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

Run the module from the repository root so Python can import `src`. The exit code enforces the gate. GitLab uses XML for display. The extra `policy.required_tests` case reports any required test that failed, was skipped or disappeared. Update the required IDs under review when renaming tests. In production use a maintained JUnit reporter for larger suites.

## 6. Artifact packaging and verification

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

digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(out / "SHA256SUMS").write_text(
    f"{digest}  {archive.name}\n", encoding="utf-8"
)
(out / "manifest.json").write_text(
    json.dumps({
        "application": "demo-app",
        "commit": os.environ["CI_COMMIT_SHA"],
        "pipeline": os.environ["CI_PIPELINE_ID"],
        "sha256": digest,
    }, indent=2) + "\n",
    encoding="utf-8",
)
print(f"PASS: packaged archive SHA256={digest}")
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
print("PASS: archive and manifest verified")
```

Reject duplicate JSON keys before comparing the manifest. The default Python decoder keeps the final value for a repeated key. Both jobs require nonblank commit and pipeline identifiers. Use the example exports only in the local subshell. In GitLab, retain the predefined values and prevent overrides. Matching metadata establishes consistency with the job environment, not publisher identity.

The verifier compares the archive member list, file types and bytes with the child checkout. The manifest records the **child** pipeline ID. The parent shares its commit SHA but has a different pipeline ID. The local exercise supplies synthetic identifiers explicitly. Checks survive `python -O`. A producer that can replace all three files can forge consistent metadata, so release trust still requires independent provenance verification.

## 7. Reusable pipeline configuration

### `ci/common.yml`

```yaml
.python_base:
  image: python:3.12-slim
  tags:
    - ci-training
  variables:
    PYTHONDONTWRITEBYTECODE: "1"
  before_script:
    - test "${CI_RUNNER_ID:-}" = "12345"
    - python --version

.parent_rules:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

.parent_python:
  extends: [.python_base, .parent_rules]
```

**Runner setup:** Create or select an authorized nonprivileged training runner with tag `ci-training`. If reusing the Chapter 017 runner, substitute `ci-training-k8s` for `ci-training` in this template after confirming eligibility. Replace `12345` in the shared template with the numeric ID of the approved runner. Both pipelines include this file. Use a tag unique to that runner and check its eligibility for MR and default-branch jobs. A tag selects eligible runners, and the ID check catches accidental misrouting after scheduling. Neither protects against malicious YAML or a compromised runner. Verify the actual runner in job details. Do not enable untagged execution on privileged release runners.

### `ci/validation.yml`

```yaml
lint:
  extends: .parent_python
  stage: validate
  script:
    - python -m compileall -q src tests scripts
    - test -s README.md

policy:
  extends: .parent_python
  stage: validate
  script:
    - python scripts/policy.py

security_sentinel:
  extends: .parent_python
  stage: validate
  script:
    - python scripts/security_sentinel.py
```

### Parent: `.gitlab-ci.yml`

```yaml
include:
  - local: ci/common.yml
  - local: ci/validation.yml

workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate
  - test
  - downstream

unit_tests:
  extends: .parent_python
  stage: test
  needs:
    - job: lint
      artifacts: false
  script:
    - python -m scripts.run_tests
  retry:
    max: 1
    when:
      - runner_system_failure
  timeout: 10m
  artifacts:
    when: always
    reports:
      junit: reports/junit.xml
    paths:
      - reports/junit.xml
    expire_in: 7 days

child_pipeline:
  extends: .parent_rules
  stage: downstream
  needs:
    - job: lint
      artifacts: false
    - job: policy
      artifacts: false
    - job: security_sentinel
      artifacts: false
    - job: unit_tests
      artifacts: false
  trigger:
    include:
      - local: ci/child.yml
    strategy: mirror
```

GitLab introduced `strategy: mirror` in 18.2. It makes the trigger reflect downstream status. Keep the MR rule directly in the root workflow and give all parent jobs matching rules. A feature push alone does not create a pipeline. Only `unit_tests` retries once for `runner_system_failure`. From GitLab 19.1 some runner failures have separate reasons such as `runner_interrupted`, outside this retry list.

### Child: `ci/child.yml`

```yaml
include:
  - local: ci/common.yml

workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "parent_pipeline"'
    - when: never

stages: [contract, package, verify]

child_contract:
  extends: .python_base
  stage: contract
  script:
    - |
      python - <<'PY'
      from src.service import normalize
      if normalize(" DEMO ") != "demo":
          raise SystemExit("contract failed")
      print("PASS: contract")
      PY

child_package:
  extends: .python_base
  stage: package
  needs:
    - job: child_contract
      artifacts: false
  script:
    - python scripts/package.py
  artifacts:
    paths:
      - dist/demo-app.tar.gz
      - dist/SHA256SUMS
      - dist/manifest.json
    expire_in: 7 days

child_verify:
  extends: .python_base
  stage: verify
  needs:
    - job: child_package
      artifacts: true
  script:
    - python scripts/verify.py
```

The child pipeline creates and consumes its own artifacts. Parent artifacts are **not** automatically available to child jobs.

## 8. Runbook and README

`docs/RUNBOOK.md`:

```markdown
# CI Operations Runbook

## Triage
1. Record project, MR, commit, parent/child pipeline IDs and runner.
2. Determine whether failure is syntax, policy, test, runner or artifact related.
3. Inspect the first failed job and its required dependencies.
4. Check runner tags, protected status, concurrency and queue duration.
5. Verify child pipeline source rules and trigger status.
6. Preserve authorized nonsecret evidence.

## Recovery
- Fix deterministic code/policy failures in a reviewed MR.
- Retry only documented transient infrastructure failures.
- Re-enable required quality gates before merging.
- Quarantine compromised runners and rotate exposed credentials.
- Revert protected-branch changes using an approved MR.
- Validate both parent and child pipelines after recovery.

## Escalation
Escalate suspected secret exposure, runner compromise, missing security
gates, repeated runner outages and unauthorized deployment access.
```

`README.md`:

```markdown
# demo-app

Disposable GitLab CI runner and pipeline reliability capstone.
No production deployment or credentials.
```

## 9. Local validation

From the repository root:

```bash
(
set -e
export CI_COMMIT_SHA=local-checkout CI_PIPELINE_ID=local-run
python -m compileall -q src tests scripts
python scripts/policy.py
python scripts/security_sentinel.py
python -m scripts.run_tests
python scripts/package.py
python scripts/verify.py
)
```

Expected:

```text
PASS: repository structure policy
PASS: synthetic security sentinel
Ran 3 tests
OK
PASS: packaged archive SHA256=...
PASS: archive and manifest verified
```

Continue only if the subshell exits successfully. Use a clean checkout to avoid stale output. On Windows use Git Bash or WSL with Python 3.12 available as `python`. This local sequence omits runner selection, child scheduling, contract execution and artifact transfer.

## 10. GitLab execution procedure

1. Confirm the runner ID, unique tag and absence of privileged variables in the project from section 4.
2. Commit and push using the commands below.
3. Validate the parent and child configurations separately with CI Lint at the feature ref. Inspect merged jobs and dependencies. Default-branch push simulation cannot establish MR or downstream behavior.
4. Open an MR and wait for the parent and child pipelines.
5. Confirm the parent includes `lint`, `policy`, `security_sentinel`, `unit_tests`, `child_pipeline`.
6. Confirm the child includes `child_contract`, `child_package`, `child_verify`.
7. Inspect the JUnit test report and downloadable child package artifacts.
8. Record runner ID, job durations and artifact SHA-256.

Example Git commands:

```bash
git add .gitlab-ci.yml README.md ci/*.yml src/*.py tests/*.py scripts/*.py docs/RUNBOOK.md &&
git diff --cached --check &&
git diff --cached
```

Stop if the staged diff contains unexpected changes. After reviewing it, publish the training branch.

```bash
git commit -m "ci: complete enterprise runner and pipeline capstone" &&
git push -u origin feature/ch020-enterprise-capstone
```

**Expected clean result:** 5 parent jobs and 3 child jobs pass, with a real JUnit report and verified archive.

## 11. Failure-injection acceptance matrix

Use an open disposable MR and clean workspaces without cached or tracked `dist/` files. Push one change at a time. Record the result, cancel pending runs, push the restoration and confirm recovery. Never merge the experiments.

| Test | Injection | Expected result | Recovery |
| --- | --- | --- | --- |
| A — Unit regression | Expect `normalize(" DEMO ")` to equal `"wrong"` | Unit job fails, JUnit failure, child not triggered | Restore assertion |
| B — Policy gate | Temporarily remove `docs/RUNBOOK.md` | Policy fails, child blocked | Restore file |
| C — Security sentinel | Add marker comment to `src/service.py` | Sentinel fails, child blocked | Remove marker |
| D — Child contract | Change the child condition to `if normalize(" DEMO ") != "wrong":` | Child fails, parent trigger mirrors failure | Restore condition |
| E — Artifact dependency | Set child verify `artifacts: false` | Verify fails with missing files | Restore `true` |
| F — Runner mismatch | Override `security_sentinel.tags` with a unique unmatched tag | Job pending | Restore tag |
| G — Include error | Point local include to missing file | CI Lint rejects config | Restore path |
| H — Gate bypass | Repeat F, then remove only the sentinel edge from the trigger in a second run | Child may start before sentinel finishes | Restore both the dependency and tag |

**Important nuance for Test H:** The test demonstrates that the trigger no longer waits for the sentinel. It does not guarantee that the parent pipeline overall reports success after a required job fails. A centrally enforced, protected security policy is still needed to prevent contributor-authored YAML from bypassing release controls.

For Test F, do not pause shared runners or alter production tags. For all tests, retain only sanitized logs and artifacts.

## 12. Runner security and Kubernetes operations review

For a Docker runner, confirm `privileged = false`, no host Docker socket, bounded concurrency, restricted scope and no production credentials.

For a Kubernetes executor, confirm:

- Dedicated CI namespace and preferably dedicated node pool.
- Namespaced least-privilege manager RBAC.
- Separate manager and job pod service-account permissions.
- ResourceQuota and LimitRange, pod requests/limits and appropriate Pod Security admission.
- NetworkPolicy with tested CNI enforcement and explicit required egress.
- No access to production namespace Secrets or Deployments.
- Cloud workload identity narrowly scoped on EKS, AKS or GKE.
- Runner capacity and node autoscaling are independently monitored.

Do not claim a cluster is isolated solely because jobs run in a different namespace.

## 13. Runner capacity and reliability exercise

For a mirrored pipeline measure elapsed time from parent creation to parent completion. Adding child duration double-counts downstream time. For queue p95 use available `queued_duration` values from runner jobs across both pipelines, excluding the trigger. Report missing samples separately and track still-pending jobs by age. Sort observations and use rank `ceil(0.95 × n)` starting at 1. With five observations this selects the maximum. Separate clean runs from fault injections.

Capture at least five **actual** disposable pipeline runs if resources permit. Record each run's parent and child durations and runner queue times.

| Indicator | Formula or observation | SRE action |
| --- | --- | --- |
| Queue p95 | 95th percentile of job pending time | Investigate eligible runner capacity |
| Pipeline p95 | 95th percentile of end-to-end duration | Inspect DAG critical path |
| Runner utilization | Running jobs / configured effective capacity | Right-size and scale |
| Infrastructure failure rate | Runner/system failures / total jobs | Review runner health |
| Gate coverage | Required checks executed / expected checks | Investigate skipped checks |
| Artifact verification success | Verified archives / attempted verifications | Investigate integrity failures |
| CI recovery time | Detection to successful rerun | Improve runbook |

A sample of five runs is a **lab exercise**, not a statistically reliable production SLO baseline. Use a longer observation window and distinguish code failures from infrastructure availability before setting production objectives.

## 14. Incident scenario — runner saturation and downstream failures

**Scenario:** Multiple MRs queue, a runner is unavailable, and an unrelated child verification job fails.

Triage sequence:

1. Record the affected pipeline IDs and timestamps.
2. Check GitLab runner online state, tags, protection and project eligibility.
3. Inspect runner `concurrent`, per-runner `limit` and host/Kubernetes capacity.
4. Separate queue delay from execution failure.
5. Inspect child pipeline failure independently; do not retry deterministic checksum errors.
6. Restore runner capacity safely without granting new privileges.
7. Fix the child artifact issue via reviewed MR.
8. Verify the complete parent-child pipeline and record recovery time.

**Escalation:** If a runner may be compromised, pause/quarantine it, revoke credentials, preserve approved evidence and rebuild from a trusted image. Never debug by exposing masked variables.

## 15. Governance review

A production-ready CI service needs controls **outside** contributor-editable YAML:

- Protect the default branch, set **Allowed to push and merge** to **No one**, restrict **Allowed to merge**, enable **Pipelines must succeed** and require approvals where supported.
- CODEOWNERS for CI configuration and reusable templates.
- Trusted, version-pinned shared CI components.
- Mandatory security policies enforced independently where supported.
- Restricted runner scopes, protected refs and workload identities.
- Separation between MR validation and trusted release/promotion jobs.
- Approved GitOps promotion of immutable image digests.
- Audit logs, artifact access restrictions and retention policies.

**No automatic production deployment** is part of this capstone.

## 16. Operational troubleshooting reference

| Symptom | Probable cause | Investigation |
| --- | --- | --- |
| No pipeline | `workflow: rules` mismatch | Check source and CI Lint |
| Job pending | Runner tag/protection/capacity | Inspect eligible runners |
| Runner manager healthy, jobs fail | Executor, image, RBAC or network issue | Inspect runner and job events |
| Child not created | Missing include or child source rule | Validate child `parent_pipeline` workflow |
| Parent green while child red | Trigger status strategy | Verify supported `mirror` behavior |
| JUnit empty | XML/path/early script exit | Inspect generated report |
| Archive missing | `needs: artifacts` disabled or expiry | Inspect producer and consumer |
| Security job skipped | Rules or YAML bypass | Restore gate and enforce policy |
| Unexpected variable access | Protected/scoped variable mismatch | Review identity and variable sources |
| Slow pipelines | Runner queue, serial dependencies or capacity | Measure queue and critical path |

## 17. Evidence worksheet

```text
CHAPTER 020 — ENTERPRISE CI / RUNNER OPERATIONS CAPSTONE
Date:
GitLab version/tier:
Training project:
MR URL:
Commit SHA:
Parent pipeline ID:
Child pipeline ID:
Runner ID / executor / trust tier:
CI Lint result:
Parent required jobs:
Child required jobs:
JUnit report:
Archive SHA-256:
Runner privilege review:
Variable/secret review:
Protected branch / CODEOWNERS review:
Failure A unit regression:
Failure B policy:
Failure C security sentinel:
Failure D child contract:
Failure E artifact:
Failure F runner tag:
Failure G include:
Failure H gate bypass review:
Observed queue p95:
Observed pipeline p95:
Incident scenario outcome:
Recovery commit / pipeline:
Reviewer:
Unresolved risks, owners and due dates:
```

## 18. Final scoring and acceptance

| Category | Points |
| --- | ---: |
| Parent pipeline and reusable templates | 15 |
| Runner security and eligibility | 15 |
| Mandatory quality gates and JUnit | 15 |
| Child pipeline and status propagation | 15 |
| Artifact integrity | 10 |
| Failure injection and recovery | 15 |
| Observability and SRE runbook | 10 |
| Governance and evidence | 5 |
| **Total** | **100** |

**Pass:** At least 85/100 **and** all critical controls pass: required gates block downstream execution, JUnit reflects real failures, child failures propagate, artifact verification works, and no privileged production credentials are exposed. A critical-control failure is an automatic **Not Ready**, regardless of score.

## 19. Part 04 completion

Record Part 04 as complete only after scoring the live lab and verifying every critical control. Mark missing evidence as pending. Local tests alone cannot establish runner isolation, GitLab scheduling or downstream status propagation.

## Official references

- [GitLab predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)
- [Python archive member inspection](https://docs.python.org/3.12/library/tarfile.html)
- [GitLab YAML reference](https://docs.gitlab.com/ci/yaml/)
- [JUnit reports](https://docs.gitlab.com/ci/testing/unit_test_reports/)
- [Job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Job artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [Merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [Runner tags and eligibility](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Protected branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Downstream pipelines](https://docs.gitlab.com/ci/pipelines/downstream_pipelines/)
- [Kubernetes executor](https://docs.gitlab.com/runner/executors/kubernetes/)
- [Jobs API](https://docs.gitlab.com/api/jobs/)
- [Merge request pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)

---

[← Previous · 019](019-gitlab-cicd-pipeline-testing-quality-gates-security-scanning-failure-recovery.md) · [GitOps index](../README.md) · [Next · 021 →](../05-container-builds-supply-chain-security/021-secure-container-image-builds-registries-immutable-tags.md)
