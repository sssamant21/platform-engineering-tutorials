# Chapter 008 — GitLab Merge Request Workflows, Branching Strategies and Release Governance

**Part 02 — GitLab Repository Administration**  
**Chapter:** 008 / 100  
**Stack:** GitLab CI/CD, Helm, Argo CD, Kubernetes  
**Lab:** Disposable GitLab project `demo-app`  
**Environment architecture:** Dev, Test, Staging, Prod in separate namespaces of one shared Kubernetes cluster.

> **Safety:** All write operations in this chapter target a disposable training project. No real internal organization names, credentials, customer identifiers or production resources are used.

## 1. Learning objectives

After completing this chapter, you will be able to:

1. Compare trunk-based development, GitFlow and release-branch models and select an appropriate enterprise strategy.
2. Implement a short-lived feature-branch and merge-request workflow in GitLab.
3. Configure MR descriptions, approval gates, pipelines, CODEOWNERS and merge controls.
4. Distinguish application code integration from environment promotion through GitOps.
5. Practice conflict resolution, safe rebase, revert and hotfix governance.
6. Trace an approved change from commit to release candidate and deployment decision.
7. Collect operational evidence and validate release governance.

## 2. Branches and environments

A short-lived feature branch carries a proposed change. A merge request (MR) integrates the change into protected `main` after review and CI. A trusted build produces the image digest. In the GitOps repository, separate promotion MRs update the desired state under `environments/dev/`, `test/`, `staging/` and `prod/` using that same digest. Argo CD reconciles the approved revision for each environment.

A maintenance branch represents a supported software version. In this architecture environment directories represent deployment state. Production promotion requires its own approval.

## 3. Branching strategy trade-offs

| Strategy | Advantages | Risks | Best fit |
| --- | --- | --- | --- |
| Trunk-based, short-lived feature branches | Fast integration, smaller changes, simpler promotion | Needs fast tests and a way to isolate unfinished changes | Recommended default for continuously delivered services |
| GitFlow (`develop`, `release/*`, `hotfix/*`) | Explicit release stabilization | Long-lived divergence, merge complexity | Products with infrequent coordinated releases |
| Release branches from `main` | Supports patching supported versions | Backport overhead | Multi-version supported software |
| Direct commits to `main` | Minimal branching | Weak review/audit when unrestricted | Not recommended for enterprise protected source |

**Recommendation:** Protected `main` with short-lived `feature/*`, `fix/*` and time-limited `release/*` or `hotfix/*` only where needed. Use feature flags for incomplete features rather than long-running branches.

### Branch naming and commit conventions

```text
feature/add-health-endpoint
fix/handle-empty-response
hotfix/recover-timeout
release/v1.4-maintenance
```

Example commit subjects:

```text
feat: add health endpoint
fix: handle missing configuration
test: add regression coverage
ci: validate merge requests
docs: document rollback
```

These conventions improve traceability but do not replace required review.

## 4. Merge request lifecycle

Link an issue, open a draft MR and request feedback. Resolve discussions, rerun CI on the latest change and check the required approvals before marking the change ready for integration. After merge, record the integrated revision and its pipeline separately from the MR pipeline.

### Required MR contents

Every significant MR should document:

- **Why:** change purpose and linked issue.
- **What:** affected services, configuration and dependencies.
- **How tested:** unit, integration, policy, security and manual checks.
- **Risk:** backward compatibility, data impact, deployment blast radius.
- **Rollback:** code revert, feature flag or approved release reversal.
- **Operational readiness:** observability, alerts, capacity and runbook changes.

### Sample `.gitlab/merge_request_templates/Standard.md`

```markdown
## Purpose
Describe the problem and proposed change.

## Scope
- Components changed:
- Out-of-scope items:

## Validation
- [ ] Unit tests
- [ ] Integration tests where applicable
- [ ] CI pipeline passes
- [ ] Security and dependency checks where applicable

## Release and operational impact
- Risk level:
- Feature flag:
- Monitoring:
- Rollback plan:
- Database or API compatibility:

## Approvals
- [ ] Independent reviewer
- [ ] CODEOWNERS / platform / security reviewers when required
```

Commit the template on the default branch before opening the feature MR. Select **Standard** in the description template menu. Checkboxes document the review. Configure enforceable requirements in project settings.

## 5. Enterprise merge policy

| Control | Recommended policy |
| --- | --- |
| Protected default branch | Set Allowed to push and merge to No one, and restrict Allowed to merge |
| Review | Independent review before merge |
| CODEOWNERS | Required owner approval for sensitive paths, where supported |
| Pipeline | Required passing MR checks |
| Discussions | Resolve blocking discussions |
| Approval freshness | Re-evaluate after new commits according to policy |
| Merge method | Select merge commit, semi-linear history or fast-forward according to audit needs |
| Squashing | Configure separately and retain the mapping from MR commits to the integrated revision |
| Merge trains | Consider for high-concurrency repositories |
| Release tags | Restricted creation, verified provenance |
| Emergency changes | Time-limited exception, documented authorization, retrospective |

GitLab capabilities differ by tier and version. **Do not mark CODEOWNERS or approval enforcement as passing until verified with negative tests.** Overlapping protected branch rules and privileged tokens can create unexpected bypass paths.

### Which revision passed CI?

| Pipeline | What GitLab tests |
| --- | --- |
| Standard MR | Source branch contents, without automatically combining the current target |
| Merged results | Temporary merge of the source and target when they can merge cleanly |
| Merge train | Proposed integration including earlier queued changes |
| Default-branch push | The revision that actually landed |

Merged results and merge trains require Premium or Ultimate. If the branches conflict, GitLab can run a standard MR pipeline instead of a merged results pipeline. Confirm the pipeline type and SHA before interpreting a green result.

A merge commit records both parents. Semi-linear merging additionally requires that a fast-forward be possible. Fast-forward merging advances the target without adding a merge commit. Squashing can produce a single new commit or a squash commit plus a merge commit, depending on the method. Inspect the actual history before choosing a revert.

## 6. Release governance and digest promotion

The lab ends at source integration and recovery. In a production workflow, a separate release decision follows integration.

1. The default-branch pipeline produces a single immutable container image and records its digest.
2. Trusted build jobs perform scanning, SBOM generation, signing and provenance controls (implemented in later chapters).
3. A GitOps change proposes the digest for `dev`.
4. The same digest progresses through `test` and `staging` after required validation.
5. A separate production GitOps MR receives authorized release approval.
6. Argo CD reconciles the approved production desired state under controlled sync policy.

**Rollback.** Check schema and configuration compatibility first. Restore a previously approved digest and compatible configuration through a reviewed GitOps change, then verify sync, health and service metrics. Reverting source alone does not change a running deployment or restore data.

**Shared-cluster risk:** Namespace separation is not a full security or failure boundary. Enforce RBAC, resource quotas, network policies, Pod Security, admission policy and appropriate node isolation. For highly critical production systems, consider dedicated clusters.

## 7. Hands-on lab — complete MR workflow

### Step 1 — Prepare a passing baseline on main

Use a fresh private training project, Git 2.23 or later, Bash (Git Bash on Windows), Python 3.12 and an isolated unprivileged Docker or Kubernetes runner accepting untagged jobs. Use separate Developer, reviewer and authorized merger sessions. Apply the controls from Chapters 006–007. Use **Merge commit** with squashing disabled for this exercise. Keep auto-merge off. Do not change shared project settings.

Have the maintainer prepare the following files on main through the approved setup process. Include the Standard template from Section 4, empty `src/__init__.py` and `tests/__init__.py`, and a root `CODEOWNERS` with a real eligible reviewer group in place of the placeholder. Use a fresh project so the examples cannot replace other labs’ checks.

`README.md` must initially contain exactly this line.

```text
Health response: status
```

`CODEOWNERS`

```text
/CODEOWNERS @platform-reviewers
/.gitlab-ci.yml @platform-reviewers
/src/ @platform-reviewers
/tests/ @platform-reviewers
```

`src/app.py`:

```python
def health():
    return {"status": "ok"}
```

`tests/test_app.py`:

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

default:
  image: python:3.12-slim

validate:
  stage: validate
  script:
    - python -m compileall -q src tests

unit_tests:
  stage: test
  script:
    - python -B -m tests.test_app
```

Use CI Lint and confirm the default-branch pipeline passes before starting. This workflow admits MR events and default-branch pushes. The test job requires the named test even if the rest of the suite is empty. Pin a reviewed image digest for production. The example implements a Python function only. It starts no HTTP server.

### Step 2 — Add a version field

Replace the example URL with your disposable project. Work in one Bash session from a fresh directory. Stop on errors except for the deliberate merge conflict in Step 5. Check the remote, branch and README before changing files.

A fast-forward-only pull can succeed when local main is ahead. Check the fetched commit before continuing. A two-commit diff compares committed trees. Use porcelain status separately to detect staged, modified and untracked files. Ignored files remain outside that check. Stop at any failed command before starting another block.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
cat README.md &&
git switch -c feature/health-version
```

Change the function in `src/app.py` to the following.

```python
def health():
    return {"status": "ok", "version": "1"}
```

Run `python -B -m tests.test_app` before updating the test. Expect an assertion failure because the response gained a field. Replace the method inside `HealthTests` with this version.

```python
    def test_health(self):
        self.assertEqual(health(), {"status": "ok", "version": "1"})
```

```bash
printf 'Health response: status and version\n' > README.md &&
python -B -m tests.test_app &&
git add README.md src/app.py tests/test_app.py &&
git diff --cached --check &&
git diff --cached
```

After inspecting the diff, publish only the feature branch.

```bash
git commit -m "feat: include version in health response" &&
git push -u origin feature/health-version
```

### Step 3 — Open the MR

Open a draft MR from `feature/health-version` to `main`. Select Standard, link the training issue and document the new field and compatibility impact. Request an independent review. Verify CI and owner eligibility. On GitLab Free approvals are optional. Record unavailable gates as unverified. Keep the MR open through Step 5.

### Step 4 — Respond to feedback

The reviewer asks whether one caller can change the next caller’s result. Replace the test method with this version.

```python
    def test_health(self):
        first = health()
        self.assertEqual(first, {"status": "ok", "version": "1"})
        first["status"] = "changed"
        self.assertEqual(health(), {"status": "ok", "version": "1"})
```

```bash
python -B -m tests.test_app &&
git add tests/test_app.py &&
git commit -m "test: check that health responses are independent" &&
git push origin feature/health-version
```

Confirm the new pipeline SHA. If an approval was previously given, check the configured reset behavior.

### Step 5 — Produce and resolve a real conflict

Start a second branch from the original main, without the feature changes. This branch edits the same README line.

```bash
git fetch origin &&
git switch -c docs/health-format origin/main &&
printf 'JSON health response: status\n' > README.md &&
git add README.md &&
git commit -m "docs: identify JSON health format" &&
git push -u origin docs/health-format
```

Open a separate documentation MR. Review it, run CI and merge it first. Keep the original feature MR open. Pause other lab merges until the revert is complete. Confirm that `origin/main` now contains the JSON wording.

```bash
git fetch origin &&
docs_tip=$(git rev-parse origin/main) &&
git show "$docs_tip:README.md" &&
git switch feature/health-version &&
git status --short
```

Start from a clean working tree. The next command should exit with a conflict in README only.

```bash
git merge --no-edit origin/main
```

```bash
git diff --name-only --diff-filter=U
git diff -- README.md
```

Stop if the unmerged list differs from `README.md`. To cancel an in-progress merge, use `git merge --abort`. After reviewing both versions, preserve both edits in the single-line file.

```bash
printf 'JSON health response: status and version\n' > README.md &&
git add README.md &&
git diff --cached --check &&
python -B -m tests.test_app &&
git commit -m "merge: retain JSON format and version documentation" &&
git push origin feature/health-version &&
feature_tip=$(git rev-parse HEAD) &&
printf '%s\n' "$feature_tip"
```

**Private rebase practice.** Use an unpublished scratch branch to see how rebase changes a commit ID. These commands replay one local file addition from the original main onto the new main. Do not push this scratch branch. If rebase stops unexpectedly, inspect the state and use `git rebase --abort` for an active rebase.

```bash
git switch -c practice/local-rebase main &&
printf 'Local exercise only\n' > rebase-note.txt &&
git add rebase-note.txt &&
git commit -m "docs: practice local rebase" &&
git rev-parse HEAD &&
git rebase origin/main &&
git rev-parse HEAD &&
git switch feature/health-version
```

### Step 6 — Merge and capture evidence

Mark the feature MR ready. Check the latest CI run and current approvals. Confirm that the draft state and unresolved discussions are cleared. Record the feature SHA, MR URL, pipeline type, tested SHA, reviewer decisions and rollback plan. Merge through GitLab using the configured merge commit method.

```bash
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
git show -s --format='%H %P' HEAD &&
git show HEAD^1:README.md &&
git diff HEAD^1 HEAD -- README.md src/app.py tests/test_app.py
```

Find the line from `git show` containing three full commit IDs after the pull output. It lists the resulting commit followed by its parents. Confirm this commit matches GitLab’s merge result, its first parent is the integrated documentation revision and its second parent is the recorded feature tip. Verify the main pipeline and record its ID independently. No image is produced by this lab.

### Step 7 — Revert only the feature

Continue only after the parent checks above. A fast-forward, squash-only commit or a newer unrelated change requires a different target analysis. This exercise relies on the outer merge into main, not the conflict-resolution commit inside the feature.

```bash
target=$(git rev-parse HEAD) &&
parents=$(git show -s --format=%P "$target") &&
test "$parents" = "${docs_tip:?Resume the verified lab session} ${feature_tip:?Resume the verified lab session}" &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git switch -c revert/health-version &&
git revert --no-edit -m 1 "$target" &&
git diff --exit-code "$target^1" HEAD &&
cat README.md &&
python -B -m tests.test_app
```

Stop on conflicts. Use `git revert --abort` to cancel an in-progress revert. The diff must be empty and the README must say `JSON health response: status`. The baseline test must pass. Reverting a merge affects what future merges can reintroduce. Review any follow-up fix as a new change.

```bash
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
test "$(git branch --show-current)" = revert/health-version &&
git diff --exit-code "${docs_tip:?Resume the verified lab session}" HEAD &&
python -B -m tests.test_app &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git push -u origin revert/health-version
```

Open a separate revert MR. Obtain review and passing CI, then merge it through GitLab. Verify the restored main tree in the same session.

```bash
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git diff --exit-code "${target:?Resume the verified lab session}^1" HEAD &&
python -B -m tests.test_app
```

### Step 8 — Cleanup

After confirming all three MR results, remove only the merged training branches in GitLab. The local rebase exercise remains unpublished and unmerged. Inspect it before discarding the disposable clone. Preserve review evidence separately.

## 8. Hotfix workflow and incident controls

For urgent production defects:

1. Declare incident/change severity and incident owner.
2. Branch from the approved source revision or supported release branch.
3. Implement the smallest safe fix with a regression test.
4. Run expedited but documented CI/security checks.
5. Obtain designated emergency approval.
6. Build and publish a new immutable artifact once.
7. Promote the artifact through the authorized emergency GitOps path.
8. Verify service health and SLOs. Roll back if needed.
9. Reconcile the hotfix into the primary development line and document the incident.

**Do not bypass GitOps governance merely because the incident is urgent.** Use a pre-approved emergency procedure with auditability.

## 9. Troubleshooting

| Problem | Likely cause | Response |
| --- | --- | --- |
| MR not created | Wrong branch, permissions, missing push | Check remote, project and branch |
| Duplicate pipelines | Push and MR rules overlap | Tighten `workflow: rules` |
| MR cannot merge | CI, approvals, conflicts or discussions | Inspect merge widget and address gate |
| Approval unexpectedly retained | Project approval reset policy | Verify configured behavior |
| CODEOWNERS not enforced | Tier, syntax, membership or settings | Validate owner rules with negative test |
| Conflicts recur | Long-lived feature branch | Integrate frequently; reduce scope |
| Hotfix missing from main | Branch reconciliation omitted | Backport/merge through reviewed MR |
| Deployment differs by environment | Rebuilds or mutable tags | Promote same immutable image digest |
| Unauthorized production change | Overprivileged token or Argo CD access | Revoke access, investigate audit logs |

## 10. Acceptance checklist

Record the observed evidence for each control. The source lab does not publish an image or perform a deployment. Mark release and promotion checks pending until a release exercise supplies evidence.

- [ ] Default branch protected; direct push permissions verified.
- [ ] Short-lived feature branches and MR templates used.
- [ ] Independent approval and CI checks enforced.
- [ ] CODEOWNERS effective for sensitive paths.
- [ ] Approval behavior after new commits verified.
- [ ] Conflicts resolved without rewriting protected history.
- [ ] Release metadata links source, pipeline and artifact.
- [ ] Production approval distinct from code merge approval.
- [ ] GitOps environment paths represent Dev/Test/Staging/Prod, not source branches.
- [ ] Same immutable digest is promoted through environments.
- [ ] Emergency hotfix and rollback process documented.
- [ ] Actual MR/pipeline/approval evidence retained.

## 11. Knowledge checks

1. Why is trunk-based development a good default for continuously delivered services?
2. Why should environments be represented in GitOps directories rather than long-lived source branches?
3. What controls must be satisfied before merging an MR?
4. When should a release branch be used?
5. How does an emergency hotfix maintain release governance?
6. Why is a reviewed GitOps revert preferable to rebuilding an older image?

## 12. Completion criteria

**Pass:** You can create, review, validate and merge a feature MR, handle a conflict, practice a reviewed revert, and explain the distinction between application merge approval and production GitOps promotion approval.

## Official references

- [Git porcelain status](https://git-scm.com/docs/git-status)
- [GitLab overlapping protection rules](https://docs.gitlab.com/user/project/repository/branches/protection_rules/)
- [Merge methods](https://docs.gitlab.com/user/project/merge_requests/methods/)
- [Squash and merge](https://docs.gitlab.com/user/project/merge_requests/squash_and_merge/)
- [Description templates](https://docs.gitlab.com/user/project/description_templates/)
- [Reverting changes in GitLab](https://docs.gitlab.com/user/project/merge_requests/revert_changes/)
- [MR pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Merged results pipelines](https://docs.gitlab.com/ci/pipelines/merged_results_pipelines/)
- [Merge trains](https://docs.gitlab.com/ci/pipelines/merge_trains/)
- [Approval settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- [Approval tiers](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [Pipeline merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Branching strategies](https://docs.gitlab.com/user/project/repository/branches/strategies/)
- [Git merge](https://git-scm.com/docs/git-merge)
- [Git rebase](https://git-scm.com/docs/git-rebase)
- [Git revert](https://git-scm.com/docs/git-revert)
- [Git diff](https://git-scm.com/docs/git-diff)
- [Git pull](https://git-scm.com/docs/git-pull)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python compileall](https://docs.python.org/3.12/library/compileall.html)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)

---

[← Previous · 007](007-gitlab-protected-branches-tags-codeowners-approval-policies.md) · [GitOps index](../README.md) · [Next · 009 →](009-gitlab-repository-security-audit-compliance-secret-protection.md)
