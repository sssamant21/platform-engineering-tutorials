# Chapter 002 — Git, GitLab Repositories, Branching and Enterprise Merge Request Governance

**Part 01 — Foundations and Enterprise Architecture**  
**Platform:** GitLab source control + GitLab CI/CD; GitHub hosts this tutorial  
**Lab application:** `demo-app` (generic example)  
**Difficulty:** Foundation to production operations  
**Prerequisites:** Git 2.23 or newer, Bash (Git Bash on Windows), a disposable GitLab project, a reviewer and a compatible runner

> **Scope:** This chapter governs the **application source repository**. Production GitOps configuration is maintained separately, and deployments are reconciled by Argo CD rather than CI jobs directly changing Kubernetes resources.

## 1. Learning objectives

By the end of this chapter, you can:

1. Explain Git history, commits, branches, merge requests and protected branches.
2. Implement a trunk-based GitLab workflow with short-lived feature branches.
3. Protect `main`, require review and passing pipelines, and define CODEOWNERS.
4. Distinguish application source approvals from production GitOps promotion approvals.
5. Perform a safe local lab, validate branch protection, and recover from mistakes.
6. Identify governance gaps and operational troubleshooting steps.

## 2. Architecture and ownership boundaries

1. A developer proposes a source change in the application project. The merge request (MR) runs tests and scans.
2. After review and merge, a trusted pipeline builds and scans the release, pushes the image and signs its digest.
3. Automation opens a separate MR in the GitOps project to promote that digest. Approval of the application MR does not authorize this change.
4. Argo CD reads the merged desired state and syncs the target namespace according to the environment policy.

**Separation of duties:** CI can propose a GitOps merge request, but production deployment configuration must not be silently rewritten without the required approval. Production Argo CD sync requires an explicitly chosen control policy.

**Shared cluster caveat:** Namespaces are logical boundaries; they do not protect against cluster-wide outages or misconfiguration. Apply namespace RBAC, quotas, policy, and appropriate node isolation, and evaluate separate production clusters for critical workloads.

## 3. Git fundamentals for platform engineers

| Term | Meaning | Operational relevance |
| --- | --- | --- |
| Repository | Versioned files and history | Auditability and recovery |
| Commit | Immutable history object identified by SHA | Trace releases to exact source |
| Branch | Movable reference to commits | Isolate proposed changes |
| Merge request (MR) | Proposal to integrate changes | Policy and human approval gate |
| Protected branch | Restricted branch updates and merges | Prevent bypass of required checks |
| CODEOWNERS | Path-based review ownership | Require platform/security review for sensitive files |
| Tag | Named revision, ideally protected for releases | Can move unless updates are restricted |
| Revert | New commit undoing an earlier change | Auditable rollback without rewriting history |

Prefer short-lived branches and frequent integration to `main`. Avoid using long-lived `dev`, `test`, `staging`, and `prod` branches to represent deployment environments. **Use GitOps environment directories and reviewed promotion commits instead.** Branches describe code development; environment paths describe deployment state.

## 4. Recommended GitLab project governance

### Application repository

- Protect `main`: disable direct pushes for developers; require merge requests.
- Require successful CI pipelines before merging.
- Require at least one independent reviewer; add security/platform owners for high-risk changes.
- Use CODEOWNERS for `.gitlab-ci.yml`, Dockerfiles, dependency manifests, and infrastructure code.
- Restrict force-push and deletion on protected branches and protected release tags.
- Prefer squash merge for short-lived feature branches when the team's audit policy permits it.
- Enforce signed commits/tags if required by organizational policy.
- Use least-privilege GitLab project/group membership; audit bot tokens and runner permissions.
- Configure approval settings so authors cannot approve their own changes where supported.
- Prevent approval bypass by pipeline configuration changes; validate the effective project settings.

### GitOps repository

- Restrict changes to `environments/prod/**` and Argo CD Projects/ApplicationSets.
- Require production platform or release-owner approval for production paths.
- Block image tags such as `latest`; promote pinned image digests.
- Verify Helm chart version, image provenance, policy validation, and deployment plan before merging.
- Do not let an untrusted CI job push directly to protected production branches.
- Use Argo CD Project restrictions for repositories, clusters, namespaces, and resource types.

**GitLab tiers.** On Free, MR approvals are optional. Premium and Ultimate support required approvals and Code Owner enforcement. Assigning a reviewer alone never proves that merging is blocked. On Free, document manual review separately and mark the enforced approval exercise unavailable.

## 5. Reference repository layout

```text
demo-app/
├── .gitlab-ci.yml
├── .gitignore
├── CODEOWNERS
├── README.md
├── Dockerfile
├── src/
│   └── app.py
├── tests/
│   └── test_app.py
└── docs/
    ├── health-checks.md
    └── operations.md
```

`CODEOWNERS` example:

```text
# Replace example groups with actual GitLab groups before use
/CODEOWNERS        @platform-reviewers
/docs/health-checks.md @platform-reviewers
/.gitlab-ci.yml    @platform-reviewers
/Dockerfile        @platform-reviewers
/docs/operations.md @platform-reviewers
```

The group references are placeholders. Check that groups exist, have project access, and are configured as required approvers.

## 6. Hands-on lab — branch, merge request, review and recovery

### Prepare a passing baseline

Use an isolated training project without deployment credentials. Ask the lab maintainer to initialize `main` with a README, the root CODEOWNERS example above with a real eligible group where supported, and the following two files. Use the existing review process for setup. If you cannot edit CI settings, use a project prepared by the instructor.

Start `docs/health-checks.md` with this content so that the original revision and the reverted revision both pass the same test.

```markdown
# Health checks

Record probe behavior here.
```

Use this root `.gitlab-ci.yml` with a Linux container runner and an approved image. The floating Alpine tag is for training. Pin a verified digest for a reproducible pipeline.

```yaml
stages: [validate]

validate_docs:
  stage: validate
  image: alpine:3.23
  script:
    - test -s docs/health-checks.md
    - grep -Fxq '# Health checks' docs/health-checks.md
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
```

Use GitLab CI Lint and confirm a successful default-branch pipeline. The job checks for an exact heading line, not the accuracy of the text. The first rule includes MR pipelines and the second includes only default-branch pushes. A schedule or a web run on main also has a branch value, so the push check matters. A standard MR pipeline tests the source revision. Use merged results pipelines where available to test integration with the target.

### Step 1 — Configure the gates

Have a maintainer check these settings before the exercise.

1. Under **Settings → Repository → Branch rules**, protect `main`. Set **Allowed to push and merge** explicitly to **No one**, **Allowed to merge** to **Maintainers**, and disable force pushes. Inspect overlapping wildcard and group rules because matching push and merge grants combine permissively. Code Owner approval follows the stricter rule if any match requires it. Configure protected release tags separately.
2. Under **Settings → Merge requests**, enable **Pipelines must succeed**. Leave the option allowing skipped pipelines to count as successful disabled. An absent pipeline also blocks merging under this gate. Confirm that the required job appears in the relevant pipeline. A successful pipeline that omitted the job does not establish that the job ran.
3. On Premium or Ultimate, require Code Owner approval for the protected branch, verify eligible reviewers and prevent author approval. Check the target branch’s CODEOWNERS file. For this lab use a squash merge with fast-forward or a normal merge commit. Record the method.

### Step 2 — Clone and inspect

Replace the URL with the disposable project URL. Run each block in order in one Bash session in a fresh directory. Stop at any error or unexpected output. Configure your Git author name and email locally if needed. Never put a token in the URL.

A fast-forward-only pull can succeed when local main is ahead. Check the fetched commit before continuing. A two-commit diff compares committed trees. Use porcelain status separately to detect staged, modified and untracked files. Ignored files remain outside that check. Stop at any failed command before starting another block.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git status &&
git branch -a &&
git log --oneline -5 &&
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
cat docs/health-checks.md
```

Confirm the project URL, a clean worktree, the expected baseline and an up-to-date main branch. A failed fast-forward requires investigation.

### Step 3 — Propose a documentation change

```bash
git switch -c feature/add-health-documentation &&
printf '\nReadiness controls traffic eligibility. Repeated liveness failures can trigger a container restart.\n' >> docs/health-checks.md &&
git add docs/health-checks.md &&
git diff --cached --check &&
git diff --cached
```

Confirm that only the intended paragraph changed.

```bash
git commit -m "docs: explain readiness and liveness" &&
git push -u origin feature/add-health-documentation
```

### Step 4 — Open and review the MR

Under **Code → Merge requests**, open an MR from `feature/add-health-documentation` to `main`. Describe purpose, impact, validation and recovery. Assign an independent reviewer. Confirm that the pipeline for the latest MR commit contains `validate_docs` and that the expected owner appears where supported.

### Step 5 — Verify protection

Inspect effective permissions for a Developer account without pushing to main. Check that the MR is blocked while the pipeline is pending and, where enforced, while the required owner approval is missing. If you cannot observe a gate, record it as unverified. A green pipeline alone does not demonstrate review enforcement.

### Step 6 — Merge and verify

After review and successful CI, have an authorized maintainer merge. Record the MR URL, pipeline, approvals, resulting commit ID and branch settings. Pause other merges until the recovery exercise ends.

```bash
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
git log --oneline -5 &&
git show --stat --oneline HEAD &&
git show -s --format='%H %P' HEAD
```

The last line shows the commit followed by its parents. Compare the first ID with the merged result in GitLab. Stop if another change has landed.

### Step 7 — Recover through a new MR

Start with a clean worktree. For this single-change exercise, verify the target again and confirm the first parent is the previous main revision.

```bash
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git switch -c revert/health-documentation &&
target=$(git rev-parse HEAD) &&
git diff "$target^1" "$target" -- docs/health-checks.md
```

Run **exactly one** of the next two commands. For a one-parent squash or ordinary commit, use

```bash
git revert --no-edit "${target:?Resume the verified lab session}"
```

For a two-parent merge commit, only after verifying parent 1 was main, use

```bash
git revert --no-edit -m 1 "${target:?Resume the verified lab session}"
```

If conflicts occur, stop. Use `git revert --abort` to cancel an in-progress revert. Reverting a merge affects what later merges can reintroduce. Review the Git documentation before reusing the original branch.

```bash
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
test "$(git branch --show-current)" = revert/health-documentation &&
head_parent=$(git rev-parse --verify HEAD^1) &&
test "$head_parent" = "${target:?Resume the verified lab session}" &&
git diff --exit-code "$target^1" HEAD &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git push -u origin revert/health-documentation
```

The diff must be empty in this isolated exercise. A difference or a command error prevents the push. Stop and inspect the target and worktree if either command fails. Open a new MR to main, obtain the same reviews and passing pipeline, merge and verify the restored file on main. Never force-push shared history.

### Step 8 — Cleanup

After both MRs have merged, remove their source branches in GitLab if needed. Refresh local main and check the restored tree.

```bash
git switch main &&
git pull --ff-only origin main &&
main_tip=$(git rev-parse --verify HEAD) &&
fetched_tip=$(git rev-parse --verify FETCH_HEAD) &&
test "$main_tip" = "$fetched_tip" &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
test -z "$lab_state" &&
git diff --exit-code "${target:?Resume the verified lab session}^1" HEAD &&
git branch --merged main
```

Only for branches listed as merged into main, use `git branch -d` with the individual branch name. Squash merges can leave original commits outside main’s ancestry. Preserve those local branches for inspection. The deletion command can check an upstream other than main, so it is insufficient evidence of integration.

## 7. Production release and environment policy

| Change | Approval | Deployment behavior |
| --- | --- | --- |
| Feature MR | Code owner + passing CI | Build artifact; no direct production deploy |
| Dev GitOps update | Automated after policy checks | Argo CD automated sync |
| Test GitOps update | Integration test gate | Argo CD automated/controlled sync |
| Staging GitOps update | Release gate | Controlled sync |
| Prod GitOps update | Authorized production approval | Controlled Argo CD sync with health monitoring |

Use **one immutable image digest** throughout promotion. Only configuration explicitly intended to vary by environment should differ. Treat secret values as external secret references rather than plaintext committed to Git.

## 8. Operational troubleshooting

| Problem | Diagnosis | Resolution |
| --- | --- | --- |
| Push rejected | Protected branch policy | Push a feature branch and open an MR |
| MR cannot merge | Failed pipeline, missing approval or conflicts | Inspect MR checks; address failures |
| CODEOWNERS ignored | File location, group permissions or tier | Verify path patterns and enforced rules |
| Pipeline missing | Workflow or job rules exclude the event | Check CI Lint and MR rules |
| Job pending | No matching available runner | Check tags, protected status and runner capacity |
| Diverged local branch | Remote changes | Fetch and rebase/merge carefully; avoid force-push |
| GitOps update not deployed | Argo CD sync/health and policy gates | Check desired revision, project restrictions, app events |
| Secret leaked into Git | Credential exposure | Revoke/rotate immediately; follow incident process |

Inspect local state with the commands below. If needed, run `git fetch origin` first to refresh remote-tracking refs. Fetch updates local repository state. Redact remote URLs before sharing output.

```bash
git status
git remote -v
git log --oneline --decorate --graph -15
git diff origin/main...HEAD
```

## 9. Enterprise acceptance criteria

- [ ] `main` is protected; direct push and force-push are restricted.
- [ ] MRs require passing pipelines and appropriate independent review.
- [ ] CODEOWNERS rules are effective for CI and deployment-sensitive paths.
- [ ] Build artifacts can be traced to a source commit and pipeline.
- [ ] GitOps production paths require release authorization.
- [ ] GitLab CI cannot silently deploy or alter production desired state.
- [ ] Argo CD deployment permissions are constrained by Project and Kubernetes RBAC.
- [ ] A revert MR has been tested in a disposable environment.
- [ ] Audit evidence is retained according to policy.

## 10. Knowledge checks

1. Why do we use short-lived feature branches instead of a branch per environment?
2. How is a merge request approval different from Argo CD synchronization?
3. Why must CODEOWNERS enforcement be verified rather than assumed?
4. How can an organization prevent CI jobs from bypassing production release approval?
5. Why is `git revert` generally safer than rewriting shared branch history?

## 11. Chapter completion

Record the evidence for each gate, including any tier limitations. Claim an enforced review only after observing the block and subsequent approval. A local Git test alone cannot verify GitLab controls.

## Official references

- [GitLab overlapping protection rules](https://docs.gitlab.com/user/project/repository/branches/protection_rules/)
- [Git status and porcelain output](https://git-scm.com/docs/git-status)
- [GitLab CI job rules](https://docs.gitlab.com/ci/yaml/)
- [Kubernetes image digests](https://kubernetes.io/docs/concepts/containers/images/)
- [Kubernetes tenant isolation](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [GitLab runner matching](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Kubernetes readiness and liveness](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [GitLab merged results pipelines](https://docs.gitlab.com/ci/pipelines/merged_results_pipelines/)
- [Git merge and squash behavior](https://git-scm.com/docs/git-merge)
- [Git diff exit codes](https://git-scm.com/docs/git-diff)
- [GitLab branch rules](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [Merge request approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Merge request pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Pipeline merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Git revert and merge parent selection](https://git-scm.com/docs/git-revert)
- [Git branch deletion](https://git-scm.com/docs/git-branch)
- [Git fetch](https://git-scm.com/docs/git-fetch)
- [Git pull](https://git-scm.com/docs/git-pull)
- [GitLab revert options](https://docs.gitlab.com/user/project/merge_requests/revert_changes/)
- [Argo CD Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)

---

[← Previous · 001](001-enterprise-devops-gitlab-cicd-gitops-helm-argocd-fundamentals.md) · [GitOps index](../README.md) · [Next · 003 →](003-gitlab-cicd-architecture-pipelines-jobs-stages-runners.md)
