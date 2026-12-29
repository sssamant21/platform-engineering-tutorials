# Chapter 010 — GitLab Repository Administration, Security and Governance Capstone

**Part 02 — Final Enterprise Capstone**  
**Chapter:** 010 / 100  
**Platform:** GitLab CI/CD + Helm + Argo CD + Kubernetes (EKS / AKS / GKE)  
**Lab:** Disposable GitLab group and repositories using generic `demo-app` names  
**Environment architecture:** Dev, Test, Staging and Production use separate namespaces in a shared Kubernetes cluster.

> **Scope:** This is a repository-governance acceptance project. It does not create a production cluster, deploy applications, provision cloud infrastructure or grant production credentials. Those workflows are implemented in later chapters.

## 1. Capstone goals

Demonstrate, with actual evidence, that an enterprise GitLab setup can:

1. Separate application, Helm, GitOps and platform automation repositories.
2. Enforce least-privilege group/project access and prevent unauthorized inherited permissions.
3. Protect default branches and release tags from direct changes.
4. Require successful MR validation and independent CODEOWNERS approval where supported.
5. Prevent untrusted CI jobs from receiving production secrets or privileged runner access.
6. Inventory tokens, runner trust boundaries and security scanning configuration.
7. Collect auditable evidence for changes and access.
8. Execute negative security tests and demonstrate a safe recovery workflow.

## 2. Reference architecture

```text
GitLab group: training-platform/
├── applications/
│   └── demo-app/                # Source, tests, untrusted MR CI
├── helm-charts/
│   └── demo-app-chart/          # Chart owners, lint and release
├── gitops/
│   └── platform-environments/   # Dev/Test/Staging/Prod desired state
└── platform-automation/
    └── release-orchestration/   # Restricted automation
```

The source merge request (MR) runs CI before review and integration. Later modules build an immutable image, promote its digest through a separate GitOps MR and use Argo CD to sync each namespace.

**Production boundary:** A developer's permission to merge application code must not imply permission to approve production GitOps changes. GitLab repository permissions, Argo CD Projects/RBAC and Kubernetes RBAC are independently enforced.

## 3. Prerequisites and safety

- Authorized administrative access to a **disposable** GitLab group or training subgroup.
- Separate test accounts for the Developer author, a non-owner reviewer, eligible platform, security and release reviewers, and an authorized merger. Keep platform reviewers disjoint from both security and release reviewers for the two-person tests.
- An isolated unprivileged Docker or Kubernetes runner accepting untagged jobs. No production identity or shared privileged cache.
- Git, Bash (Git Bash on Windows) and Python 3.12.
- A known GitLab version/tier, recorded in the evidence sheet.
- No production secrets, tokens, clusters, runners or actual organization-specific names.

If your tier does not support enforced CODEOWNERS approval or certain audit/security features, mark the relevant acceptance control **Not Verified / Unavailable**, never Pass.

## 4. Lab 1 — Create the repository governance structure

Create private GitLab subgroups/projects:

```text
training-platform/applications/demo-app
training-platform/helm-charts/demo-app-chart
training-platform/gitops/platform-environments
training-platform/platform-automation/release-orchestration
```

Record owners and purpose:

| Project | Responsible team | Trust level |
| --- | --- | --- |
| demo-app | Application team | Untrusted MRs; protected main |
| demo-app-chart | Platform team | Trusted chart maintenance |
| platform-environments | Release/platform owners | Restricted production desired state |
| release-orchestration | CI platform owners | Privileged automation, restricted refs |

### Membership tests

1. Give the Developer direct Developer access only to the application project. Avoid granting that role at the common parent.
2. Grant Reviewer identity the appropriate review rights.
3. Confirm the Developer cannot read or write the private GitOps project unless intentionally granted.
4. Review direct, inherited and shared membership on all projects.
5. Restrict Owner/Maintainer assignments and inventory service identities.

**Expected:** Application development permission does not grant production GitOps write access.

## 5. Lab 2 — Protect branches, tags and sensitive paths

Initialize all four private projects on `main` with a nonempty README, a root CODEOWNERS and a passing baseline pipeline through the approved setup process. Use the application ownership file in Section 6 and the GitOps file below. For the chart and automation projects, assign a real eligible team with a catch-all rule such as `* @platform-reviewers`.

Use this minimal root `.gitlab-ci.yml` on the fresh training projects. It only checks that two files have content. The application MR in Lab 3 replaces this training job with a stricter check covering both files. Preserve any other existing checks. Use CI Lint and confirm that an eligible runner completes the pipeline before requiring it.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

baseline:
  image: python:3.12-slim
  script:
    - test -s README.md
    - test -s CODEOWNERS
```

Configure all four projects as follows.

- Protect main. Set **Allowed to push and merge** explicitly to **No one**, restrict **Allowed to merge** to Maintainers and disable force pushes. Inspect overlapping group and project rules.
- Enable **Pipelines must succeed** and keep skipped pipelines from counting as successful. Inspect each required approval rule for eligible independent reviewers. An impossible ordinary rule can show **Auto approved**. Treat that as a failed control. An invalid rule created by a merge request approval policy instead blocks the MR with **Action required**. Use **Merge commit** without squashing for the application recovery lab.
- Require independent review. On Premium or Ultimate require Code Owner approval on main, prevent author approval and restrict MR rule edits. Free approvals are optional.
- Protect `v*` tags separately. Restrict creation to Maintainers and review overlapping tag patterns.

In the GitOps repository, create a generic layout:

```text
platform-environments/
├── CODEOWNERS
├── environments/
│   ├── dev/demo-app-values.yaml
│   ├── test/demo-app-values.yaml
│   ├── staging/demo-app-values.yaml
│   └── prod/demo-app-values.yaml
└── argocd/
    ├── applications/
    └── projects/
```

For the lab, each values file can contain non-deployable illustrative metadata:

```yaml
# Training-only placeholder; not a complete Helm values schema.
environmentName: dev
applicationName: demo-app
```

Replace `dev` with the corresponding environment in each file. Git does not track empty directories. Add a training README under each Argo CD folder if you need the folders in the checkout. Do not connect this project to a live reconciler.

### CODEOWNERS

```text
[Platform]
/environments/       @platform-reviewers
/argocd/             @platform-reviewers
/CODEOWNERS          @platform-reviewers
/.gitlab-ci.yml      @platform-reviewers

[Production]
/environments/prod/  @release-approvers
```

Within one section only the last matching rule applies. Separate sections retain both production requirements. A single approval can count toward multiple rules, so confirm disjoint eligible membership. Use the actual invited group paths and verify direct membership. With the file already on main, have an authorized GitOps contributor propose a harmless comment in the production values file. Verify platform approval leaves release approval outstanding, then verify a different release reviewer clears it. Close the test MR after collecting evidence.

## 6. Lab 3 — Implement a security and repository CI gate

Use the Developer account in a fresh directory. Replace the URL and verify the remote, branch and existing setup files before continuing. Stop on unexpected errors.

A fast-forward-only pull can succeed when local main is ahead. Check the fetched commit before continuing. A two-commit diff compares committed trees. Use porcelain status separately to detect staged, modified and untracked files. Ignored files remain outside that check. Stop at any failed command before starting another block.

```bash
git clone https://gitlab.example.com/training-platform/applications/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
git switch -c feature/ch010-governance-capstone &&
mkdir -p security src tests &&
touch src/__init__.py tests/__init__.py
```

Prepare this layout in the disposable application clone.

```text
demo-app/
├── README.md
├── CODEOWNERS
├── .gitlab-ci.yml
├── security/
│   └── check.py
├── src/
│   ├── __init__.py
│   └── app.py
└── tests/
    ├── __init__.py
    └── test_app.py
```

### `src/app.py`

```python
def health() -> dict:
    return {"status": "ok"}
```

### `tests/test_app.py`

```python
import unittest
from src.app import health


class HealthTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(health(), {"status": "ok"})


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromName("test_health", HealthTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = (result.testsRun == 1 and result.wasSuccessful()
              and not result.skipped and not result.expectedFailures)
    raise SystemExit(0 if passed else 1)
```

Run the test module from the project root as shown below. Its entry point requires one successful execution of the named test. A skip or an expected failure also blocks the lab. Generic discovery bypasses this entry point.

Keep both `__init__.py` files empty.

### `security/check.py`

```python
import os
from pathlib import Path

# Construct the harmless marker at runtime so the checker can scan itself.
marker = b"DEMO_FORBIDDEN_" + b"MARKER_123"
required = {"README.md", "CODEOWNERS", ".gitlab-ci.yml",
            "security/check.py", "src/app.py", "tests/test_app.py"}


def stop_on_error(error):
    raise SystemExit("FAIL: cannot inspect directory") from error


for root, dirs, files in os.walk(".", onerror=stop_on_error, followlinks=False):
    if root == "." and ".git" in dirs:
        dirs.remove(".git")
    for name in dirs + files:
        path = Path(root, name)
        if path.is_symlink():
            raise SystemExit("FAIL: symlinks are outside the lab policy")
    for name in files:
        path = Path(root, name)
        if path.as_posix() == ".git":
            continue
        if not path.is_file():
            raise SystemExit("FAIL: unexpected file type")
        if path.stat().st_size > 1_048_576:
            raise SystemExit("FAIL: file exceeds the 1 MiB lab limit")
        data = path.read_bytes()
        if marker in data:
            raise SystemExit("FAIL: synthetic marker detected")
        if data.strip():
            required.discard(path.as_posix())

if required:
    raise SystemExit("FAIL: missing or empty required files: " + ", ".join(sorted(required)))
print("PASS: required files present and no synthetic marker found")
```

Run the checker from the small lab repository root. It reads regular files including its own source, excludes root Git metadata and rejects symlinks and files larger than 1 MiB. Keep this tutorial outside the clone. This exercise tests a synthetic checkout policy only. It does not inspect history or provide native secret detection.

### `.gitlab-ci.yml`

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

repository_policy:
  stage: validate
  script:
    - python security/check.py

unit_tests:
  stage: test
  needs:
    - repository_policy
  script:
    - python -B -m tests.test_app
```

### `CODEOWNERS` in the application repository

```text
[Platform]
/.gitlab-ci.yml  @platform-reviewers
/CODEOWNERS      @platform-reviewers

[Security]
/security/       @security-reviewers
```

Confirm this file already exists on main with eligible training groups. Use separate mandatory sections on the target branch and disjoint eligible reviewer groups. For a change touching both CI and security files, verify that one platform approval leaves Security pending and a different security reviewer clears it. One person eligible for both sections can satisfy both rules. Both workflows admit MR events and default-branch pushes. Pin reviewed image digests outside the lab.

### Commit and run

```bash
python security/check.py &&
python -B -m tests.test_app &&
git add .gitlab-ci.yml security/check.py src/__init__.py src/app.py tests/__init__.py tests/test_app.py &&
git diff --cached --check &&
git diff --cached
```

Review the staged changes and check the YAML with CI Lint before pushing.

```bash
git commit -m "security: add repository governance capstone" &&
git push -u origin feature/ch010-governance-capstone
```

Open a GitLab MR targeting `main`. Expected jobs:

```text
repository_policy  passed
unit_tests         passed
```

Keep the MR open with auto-merge disabled through Lab 4. Verify runner isolation separately. YAML alone cannot establish the runner’s privileges.

## 7. Lab 4 — Negative security and access tests

### Test A — Synthetic marker rejection

Create a harmless marker only in the training clone. Stop if the file already exists.

```bash
python - <<'PYTHON'
from pathlib import Path

folder = Path("security")
if folder.is_symlink() or not folder.is_dir():
    raise SystemExit("Expected the regular lab directory")
with (folder / "lab-marker.txt").open("xb") as marker:
    marker.write(b"DEMO_FORBIDDEN_MARKER_123\n")
PYTHON
```

Run `python security/check.py` separately. Require a nonzero result with the synthetic marker message. Commit only the training fixture.

```bash
git add security/lab-marker.txt &&
git commit -m "test: demonstrate synthetic policy failure" &&
git push origin feature/ch010-governance-capstone
```

Wait for the latest MR pipeline. Confirm the policy job fails, unit tests do not run and merging is blocked. Record the SHA and pipeline ID before restoring the clean state.

```bash
git rm -- security/lab-marker.txt &&
python security/check.py &&
git commit -m "test: restore clean training checkout" &&
git push origin feature/ch010-governance-capstone
```

Confirm both jobs pass on the new SHA. The harmless marker remains in history. This exercise does not demonstrate native push protection.

### Test B — Developer branch permissions

As the Developer, inspect `GET /api/v4/projects/:id/repository/branches/main` with the numeric application project ID using an authorized read-only client. Require `protected: true` and `can_push: false`. This records the caller’s reported capability. Do not report an observed push rejection from this check. If a real denial is required by your organization, keep that evidence pending until observed.

### Test C — Protected tag creation denied

As the Developer, follow [Chapter 007, Step 7](007-gitlab-protected-branches-tags-codeowners-approval-policies.md) in the application clone. First verify there are no tag-triggered publishing integrations. Require an explicit protected-tag denial and confirm the remote tag remains absent. Authentication failures are inconclusive. Unexpected creation fails the control and requires authorized cleanup.

### Test D — CODEOWNERS enforcement

Use the open application MR that changes `.gitlab-ci.yml` and `security/check.py`. Verify both Platform and Security are required, a non-owner satisfies neither, and each eligible reviewer clears only their section. If enforcement is unavailable, record the limitation and compensating control.

### Test E — Production GitOps access denied

With the Developer test identity, attempt to open the private `platform-environments` project. Verify that the administrator can open the same URL and the Developer can still open the application. Unexpected access fails this exercise. Investigate ancestor groups and shares.

### Test F — Audit visibility

Inspect available audit events for membership, branch-rule or token changes. Record actual event coverage, time range and retention. GitLab documents indefinite retention for stored audit events. Check event coverage separately from export retention. Project and group audit views require Premium or Ultimate. Record an observed actor, event type, UTC timestamp and target using sanitized identifiers.

After collecting the results, obtain the required approvals, merge the recovered application MR through GitLab and confirm its main pipeline passes before Lab 5 and recovery.

## 8. Lab 5 — Token, runner and secret governance review

Use the GitLab UI to inspect:

| Control | Validation |
| --- | --- |
| Personal/project/group tokens | Owner, scope, expiration, last use |
| Deploy keys and deploy tokens | Write permissions, project scope |
| CI variables | Protection, masking, environment scope |
| Runner assignments | Trust tier, tags, protected status |
| Project visibility | Private |
| Secret detection | Enabled / Disabled / Unavailable / Not Verified |
| Push protection | Enabled / Disabled / Unavailable / Not Verified |
| Audit events | Available categories and retention |
| MR approval settings | Independent review and owner enforcement |

Record native scanner availability separately. Pipeline secret detection can run on all tiers. Secret push protection requires Ultimate. Check actual reports and settings independently of the training job. Never copy credential values into the evidence sheet. Prefer short-lived OIDC-based credentials for later trusted build and cloud operations.

## 9. Evidence template

Complete with actual GitLab results:

```text
CAPSTONE: CHAPTER 010
Date:
GitLab version/tier:
Training group:
Application MR URL:
Application pipeline ID:
Developer protected / can_push values:
Observed direct push denial, if tested: PASS / FAIL / NOT VERIFIED
GitOps two-reviewer evidence:
Baseline, failed and restored pipeline IDs and SHAs:
Recovery MR and restored tree comparison:
Protected tag test: PASS / FAIL / NOT VERIFIED
CODEOWNERS enforcement: PASS / FAIL / UNAVAILABLE
Independent approval gate: PASS / FAIL / NOT VERIFIED
Synthetic marker rejection: PASS / FAIL / NOT VERIFIED
Unprivileged runner isolation: PASS / FAIL / NOT VERIFIED
Developer GitOps access denial: PASS / FAIL / NOT VERIFIED
Token inventory: COMPLETE / INCOMPLETE
Audit event inventory: COMPLETE / INCOMPLETE
Secret detection/push protection status:
Reviewer:
Open risks:
Follow-up owner/date:
```

## 10. Recovery and rollback exercise

Revert a separate README change so the policy and CI remain in force. Keep the same Bash session, use the configured merge commit method and pause other merges during this exercise. Start from a clean clone of the integrated application.

```bash
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
baseline=$(git rev-parse HEAD) &&
fetched=$(git rev-parse FETCH_HEAD) &&
test "$baseline" = "$fetched" &&
git switch -c docs/ch010-recovery &&
printf '\nTemporary recovery exercise.\n' >> README.md &&
git add README.md &&
git commit -m "docs: exercise controlled recovery" &&
change=$(git rev-parse HEAD) &&
printf 'Recovery change %s\n' "$change" &&
git push -u origin docs/ch010-recovery
```

Open a documentation MR, obtain review and passing CI, then merge through GitLab. Check that main contains the expected two-parent merge with the baseline first. Stop if the comparison fails.

```bash
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
target=$(git rev-parse HEAD) &&
test "$(git show -s --format=%P "$target")" = "${baseline:?Resume the verified lab session} ${change:?Resume the verified lab session}"
```

The first parent preserves the governance baseline. If the revert conflicts, stop and use `git revert --abort` to cancel the in-progress operation.

```bash
test "$(git rev-parse HEAD)" = "${target:?Resume the verified lab session}" &&
test "$(git show -s --format=%P "${target:?Resume the verified lab session}")" = "${baseline:?Resume the verified lab session} ${change:?Resume the verified lab session}" &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git switch -c revert/ch010-governance &&
git revert --no-edit -m 1 "${target:?Resume the verified lab session}" &&
git diff --exit-code "${baseline:?Resume the verified lab session}" HEAD &&
python security/check.py &&
python -B -m tests.test_app
```

Require an empty diff and both checks passing before pushing.

```bash
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
test "$(git branch --show-current)" = revert/ch010-governance &&
git diff --exit-code "${baseline:?Resume the verified lab session}" HEAD &&
python security/check.py &&
python -B -m tests.test_app &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git push -u origin revert/ch010-governance
```

Open a revert MR and repeat review and CI. After merging, confirm the main pipeline passes and the tree matches the baseline.

```bash
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git diff --exit-code "${baseline:?Resume the verified lab session}" HEAD
```

Keep sanitized evidence. Remove only disposable branches and grants after confirming ownership and dependencies.

For a suspected real secret exposure, **revoke and rotate immediately**; deleting a Git commit does not erase clones, mirrors, caches or logs.

## 11. Troubleshooting runbook

| Failure | Likely reason | Action |
| --- | --- | --- |
| Developer can access GitOps repo | Inherited/shared group membership | Inspect all effective access paths |
| Direct main push succeeds | Misconfigured or overlapping branch rules | Correct rules and rerun negative test |
| Tag creation succeeds | Missing/incorrect protected tag rule | Restrict pattern and retest |
| CODEOWNERS not mandatory | Tier or approval configuration | Record limitation; enforce supported compensating control |
| MR pipeline missing | Workflow rules, MR pipeline settings | Validate YAML and pipeline source |
| Runner job pending | Runner unavailable, tags, scope | Restore safe runner capacity |
| Synthetic marker not detected | Wrong revision or fixture | Confirm job SHA, working directory and test file |
| Audit events unavailable | Tier, permission or retention | Document and centralize supported logs |
| Privileged token exposed | Incorrect CI scope or untrusted runner | Revoke/rotate, investigate, tighten identity |

## 12. Enterprise acceptance scorecard

| Domain | Required outcome |
| --- | --- |
| Group architecture | Application, charts, GitOps and automation ownership separated |
| Access | Least privilege, inherited membership reviewed |
| Branch/tag protection | Developer lacks main push permission and protected tag creation is rejected |
| MR governance | Independent review and passing pipeline |
| CODEOWNERS | Enforced where supported; otherwise explicitly unresolved |
| CI security | Untrusted jobs have no production secrets or privileged runners |
| Policy testing | Synthetic forbidden marker blocks MR |
| Audit | Evidence coverage and retention documented |
| Recovery | Safe revert procedure verified |
| Deployment separation | CI source merge does not itself authorize production sync |

**Acceptance rule:** Do not mark the capstone fully accepted if a required security control fails or cannot be verified. Document limitations and remediation owners rather than substituting assumptions.

## 13. Part 02 completion

**Deliverable:** A governed training GitLab hierarchy with validated branch/tag protection, review and pipeline controls, least-privilege membership, security/audit inventory, negative test evidence and a documented recovery process.

## Official references

- [Git pull and fast-forward behavior](https://git-scm.com/docs/git-pull)
- [Python exclusive file creation](https://docs.python.org/3.12/library/functions.html)
- [Git diff exit status](https://git-scm.com/docs/git-diff)
- [GitLab MR pipeline eligibility](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [GitLab invalid approval rules](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Git status and porcelain output](https://git-scm.com/docs/git-status)
- [CODEOWNERS syntax](https://docs.gitlab.com/user/project/codeowners/reference/)
- [Approval rules](https://docs.gitlab.com/user/project/merge_requests/approvals/rules/)
- [Branch rule precedence](https://docs.gitlab.com/user/project/repository/branches/protection_rules/)
- [Protected tags](https://docs.gitlab.com/user/project/protected_tags/)
- [Pipeline merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [Merge methods](https://docs.gitlab.com/user/project/merge_requests/methods/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Audit event access and retention](https://docs.gitlab.com/user/compliance/audit_events/)
- [Pipeline secret detection](https://docs.gitlab.com/user/application_security/secret_detection/pipeline/)
- [Secret push protection](https://docs.gitlab.com/user/application_security/secret_detection/secret_push_protection/)
- [Project membership](https://docs.gitlab.com/user/project/members/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [Branches API](https://docs.gitlab.com/api/branches/)
- [Git revert](https://git-scm.com/docs/git-revert)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)

---

[← Previous · 009](009-gitlab-repository-security-audit-compliance-secret-protection.md) · [GitOps index](../README.md) · [Next · 011 →](../03-gitlab-cicd-fundamentals/011-gitlab-ci-yaml-fundamentals-pipeline-structure-execution-rules.md)
