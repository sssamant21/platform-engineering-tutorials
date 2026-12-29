# Chapter 007 — GitLab Protected Branches, Tags, CODEOWNERS and Approval Policies

**Part 02 — GitLab Repository Administration**  
**Platform:** GitLab CI/CD + Helm + Argo CD + Kubernetes (EKS, AKS, GKE)  
**Lab environment:** Disposable GitLab group/project, generic `demo-app`  
**Reference deployment:** Dev, Test, Staging and Production are separate namespaces within the same Kubernetes cluster.

## 1. Learning objectives

By completing this chapter, you will be able to:

1. Explain protected branches and protected tags and distinguish push, merge, and release permissions.
2. Configure merge request approvals and path-based CODEOWNERS.
3. Identify bypass risks arising from inherited roles, overlapping branch rules, CI credentials and untrusted pipeline execution.
4. Apply distinct approval requirements to application source, Helm charts, and production GitOps configuration.
5. Validate branch, tag and code-owner protections using a safe, repeatable lab.
6. Diagnose and respond to governance failures without rewriting protected Git history.

## 2. Why repository protection matters

A developer opens a merge request (MR). CI checks the revision while reviewers inspect the change. An authorized merger checks the results and approvals before merging into protected `main`. A trusted build publishes an image digest. A separate GitOps MR promotes that digest, and Argo CD reconciles the approved revision.

**Key distinction:** Approval to merge application source is not the same as authorization to deploy to production. Production changes must pass separate GitOps and Argo CD controls.

## 3. Protected branch governance

A protected branch controls which actors may push, merge and (where supported) force-push or delete a branch. Use the current GitLab UI and effective permissions to verify behavior, because role mappings, group-level rules and overlapping protections vary by version and tier.

### Recommended policy

| Branch / ref | Direct push | Merge | Review / checks |
| --- | --- | --- | --- |
| `main` in application repo | No one | Authorized maintainers / eligible merge roles | Passing CI and independent review |
| `main` in Helm repo | No one | Chart maintainers | Lint, rendering, policy and owner review |
| `main` in GitOps repo | No one | Restricted release maintainers | Policy checks, path owners, approved promotion |
| `release/*` | Explicitly restricted | Approved release operators | Release verification |
| `feature/*` | Authorized contributors | Merge via MR to protected target | Standard CI and review |

Set **Allowed to push and merge** explicitly to **No one**. Configure **Allowed to merge** separately. In the GitLab UI a new branch rule preselects Maintainers for direct pushes. Clearing all push selections on an existing rule denies pushes under that rule. Check every matching rule and test the effective access with a disposable branch. A user who can push directly can skip MR checks. If `main` denies pushes but `*` allows Developers, the wildcard can still grant access. GitLab combines matching push, merge and force-push rules permissively. Required Code Owner approval is an exception. If any matching rule requires it, that requirement applies to the MR.

### Minimum requirements

- No direct push to production-sensitive protected branches except documented emergency procedures.
- No force-push on protected release branches.
- Require successful pipelines and resolved discussions before merging where configured.
- Use short-lived feature branches rather than one branch per deployment environment.
- Audit users, groups, access tokens, deploy keys and automation with effective write permissions.

## 4. Protected tags and release provenance

Tags label Git revisions. Protect release tag patterns such as `v*` so unauthorized users cannot create or overwrite release references.

A protected tag does **not** by itself guarantee a signed, immutable release artifact. Combine it with:
- Authorized tag creation.
- Signed tags or other approved attestations where required.
- CI pipeline checks on release refs.
- Immutable image digest publication and provenance.
- Registry retention and artifact-signing controls.

Branch and tag protections are separate. Check every matching tag pattern because another wildcard can grant creation. Deleting a protected tag requires Maintainer or Owner access and permission to create that tag. Use the GitLab UI or API for authorized cleanup. Deleting a tag leaves its protection rule in place.

Inspect the remote from a verified clone without updating local refs.

```bash
git ls-remote --tags --refs origin 'refs/tags/v*'
```

For annotated tags the listed ID identifies a tag object. Listing refs does not verify signatures.

## 5. CODEOWNERS and approval policies

GitLab uses the first file found on the target branch in this order — `CODEOWNERS`, `docs/CODEOWNERS`, then `.gitlab/CODEOWNERS`. Additional files are ignored. Introduce ownership rules on the target before testing them in a subsequent MR.

### Example for an application repository

```text
# Replace placeholder groups with actual authorized GitLab groups
/CODEOWNERS             @platform-reviewers
/.gitlab-ci.yml         @platform-reviewers
/Dockerfile             @platform-reviewers
/scripts/               @platform-reviewers
/security/              @security-reviewers
```

### Example for a GitOps repository

```text
[Platform]
/CODEOWNERS             @platform-reviewers
/.gitlab-ci.yml         @platform-reviewers
/environments/          @platform-reviewers
/argocd/                @platform-reviewers

[Production]
/environments/prod/     @release-approvers
```

The last matching entry wins within each section. Distinct sections apply independently. With mandatory Code Owner approval enabled and eligible groups, expect these requirements.

| Changed path | Required sections |
| --- | --- |
| `environments/dev/demo-app-values.yaml` | Platform |
| `environments/prod/demo-app-values.yaml` | Platform and Production |
| `argocd/projects/demo.yaml` | Platform |
| `CODEOWNERS` | Platform |

**One approval can count toward several rules.** If policy requires two people, use disjoint eligible reviewer groups and verify the first approval leaves the other requirement pending. Only eligible direct members of a referenced group count as its Code Owners.

### Approval policy requirements

- Independent review: do not count the author as the required approver.
- Re-evaluate approvals after new commits, according to organizational policy.
- Prevent users from overriding approval rules without authorization.
- Apply additional security review for CI configuration, identity, credentials and production desired state.
- Require passing validation before merge.
- Maintain a documented emergency change path with audit and retrospective review.

**GitLab tier note:** Required approvals, code-owner enforcement, approval-rule customization and approval reset behaviors vary by GitLab version, tier and settings. A CODEOWNERS file alone is **not proof** of enforced owner approval.

## 6. Example repository layout

```text
platform-environments/
├── CODEOWNERS
├── .gitlab-ci.yml
├── argocd/
│   ├── projects/
│   └── applications/
└── environments/
    ├── dev/
    │   └── demo-app-values.yaml
    ├── test/
    │   └── demo-app-values.yaml
    ├── staging/
    │   └── demo-app-values.yaml
    └── prod/
        └── demo-app-values.yaml
```

All four environments may share the same Kubernetes cluster, but have distinct namespaces and Argo CD Applications. Namespace separation is not equivalent to independent cluster isolation.

## 7. Hands-on lab — verify branch, tag and approval controls

### Prerequisites and safety

- Disposable private GitLab project `training-platform/demo-app`.
- Administrator or Maintainer authorized to configure project rules.
- Separate sessions for the Developer author, an eligible non-owner reviewer and a platform Code Owner. Use a distinct release owner for the optional two-group exercise.
- Bash, Git and an isolated Docker or Kubernetes runner accepting untagged jobs. Git Bash works on Windows.
- No production secrets, projects or real release tags.

If your GitLab tier cannot enforce an approval policy, record it as **Not Verified** and do not represent the lab as a successful enforcement test.

### Step 1 — Initialize the project

Initialize the private project on `main` through an approved setup change. Create `README.md`:

```markdown
# demo-app

Training repository for branch, tag and review governance.
```

Add `.gitlab-ci.yml`:

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate

validate_repository:
  stage: validate
  image: alpine:3.23
  script:
    - test -s README.md
    - test -s CODEOWNERS
```

Add `CODEOWNERS`:

```text
/.gitlab-ci.yml @platform-reviewers
/CODEOWNERS @platform-reviewers
```

Use the full group path, for example `@training-platform/platform-reviewers`. Invite the group to the project with Developer access if needed. Verify direct membership and owner eligibility. Validate the YAML with CI Lint and confirm a passing main pipeline. The job checks file presence and size only. The workflow admits MR events and default-branch pushes. It excludes tag pipelines. Pin an approved image digest in production.

### Step 2 — Configure protected main

In GitLab, open the project branch-rule settings (menu location varies).

1. Set **Allowed to push and merge** to **No one**, **Allowed to merge** to **Maintainers** and disable force pushes.
2. Enable **Pipelines must succeed**. Keep skipped pipelines from counting as successful.
3. On Premium or Ultimate, require one independent approval on main. Include the non-owner reviewer as an eligible general approver. Prevent author approval and editing approval rules in individual MRs. Enable mandatory Code Owner approval on the protected target.
4. Record the approval reset setting. Inspect each required approval rule for eligible independent reviewers. An impossible ordinary rule can show **Auto approved**. Treat that as a failed control. An invalid rule created by a merge request approval policy instead blocks the MR with **Action required**. GitLab Free approvals are optional. Mark unavailable enforcement unverified.

Inspect other branch rules and wildcard patterns to ensure they do not accidentally broaden access.

### Step 3 — Configure protected release tags

Create a protected tag pattern `v*` and restrict tag creation to a release-maintainer test group or approved role.

Choose Maintainers under **Allowed to create** for this lab. Confirm no additional grant applies to the Developer. Check external integrations and hooks. Run Step 7 only when unexpected tag creation cannot publish or deploy anything.

### Step 4 — Create a feature branch

As the Developer, replace the URL with the disposable project URL. Start in a fresh directory. Stop on errors and verify the remote before pushing.

```bash
git clone https://gitlab.example.com/training-platform/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch007-branch-protection &&
printf '\nReview and governance test.\n' >> README.md &&
git add README.md &&
git commit -m "docs: validate repository governance"
```

Confirm the training URL and inspect the commit before publishing it.

```bash
git push -u origin feature/ch007-branch-protection
```

Open an MR targeting `main`. The lab file assigns no owner to README. Confirm the general approval is pending after CI passes, obtain review and merge through GitLab. Keep this clone.

### Step 5 — Check direct push permission

As the Developer, use an approved authenticated read-only client for `GET /api/v4/projects/:id/repository/branches/main` with the numeric project ID. Verify `protected: true` and `can_push: false`. This describes the caller’s reported permission. Do not record it as a rejected push. If `can_push` is true, stop and inspect all matching rules and memberships.

### Step 6 — Test CODEOWNERS enforcement

As the Developer, branch from the merged main and change a covered file.

```bash
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch007-owner-review &&
printf '\n# Exercise platform review\n' >> .gitlab-ci.yml &&
git add .gitlab-ci.yml &&
git diff --cached --check &&
git commit -m "ci: exercise platform review" &&
git push -u origin feature/ch007-owner-review
```

Open a second MR targeting main. Leave auto-merge off and keep it open through Step 8. Verify the non-owner’s approval clears the general rule while the platform requirement still blocks merging. Obtain the owner’s approval and record the source SHA, successful pipeline and remaining requirements.

For the optional two-group test, use a separate disposable GitOps project initialized with the Section 5 GitOps file, an appropriate pipeline and the same protections. Change a production values file in an MR. Verify both sections appear, one approval leaves the other pending and a distinct eligible reviewer clears it.

### Step 7 — Test protected tag creation

Use the same Developer clone after Step 3’s isolation checks. This Bash function creates an annotated local tag on the fetched main commit and attempts to push only that tag.

```bash
check_training_tag() (
  set -eu
  tag=v0.0.0-training
  ref="refs/tags/$tag"
  git fetch --no-tags origin main || exit 2
  git tag -a "$tag" FETCH_HEAD -m "Disposable permission test" || exit 2
  trap 'git tag -d "$tag"' EXIT
  before=$(git ls-remote --refs origin "$ref") || exit 2
  if test -n "$before"; then
    echo "Remote tag already exists. Stop."
    exit 2
  fi
  if git push --no-follow-tags origin "$ref:$ref"; then
    echo "Unexpected tag creation. Stop and notify the administrator."
    exit 1
  fi
  after=$(git ls-remote --refs origin "$ref") || exit 2
  test -z "$after" || exit 1
  echo "Tag absent. Check the server message for a protected-tag denial."
  exit 2
)
check_training_tag
```

This negative probe deliberately returns nonzero. Run it separately. Status 1 flags an unexpected remote change. Status 2 requires inspection of the setup and server response, even when the remote tag is absent. Neither status alone proves enforcement. The fetch suppresses automatic tag following. The push disables automatic following of other annotated tags. An existing local tag stops creation before the cleanup trap is installed. The trap removes only the newly created local tag. Require both an explicit server policy denial and remote tag absence. Authentication, transport or unrelated hook errors are inconclusive. Unexpected creation fails the control. Preserve evidence and have an authorized maintainer review the remote tag before cleanup.

### Step 8 — Validate approval reset behavior

After the initial approvals on the second MR, change the owned file again.

```bash
test "$(git branch --show-current)" = feature/ch007-owner-review &&
  printf '\n# Verify approval reset on a changed diff\n' >> .gitlab-ci.yml &&
  git add .gitlab-ci.yml &&
  git commit -m "ci: verify approval reset" &&
  git push origin feature/ch007-owner-review
```

Wait for GitLab to process the new diff. Compare the approval state and pipeline SHA with Step 6. With **Remove all approvals** enabled, expect fresh approvals. With selective Code Owner reset, expect the platform approval to clear because its file changed. With retention configured, record what remained. GitLab uses patch IDs when assessing changes, so an unchanged rebase is a poor reset test.

### Step 9 — Collect evidence

| Test | Expected evidence |
| --- | --- |
| Branch protection | Screenshot/export of effective rule |
| Developer push capability | Protected main reports `can_push: false` for the Developer |
| MR CI gate | Observe pending pipeline blocking merge and successful latest pipeline clearing that gate |
| Owner approval | Required approval not satisfied by non-owner |
| Protected tag | Unauthorized tag push rejected |
| Approval reset | Behavior matches documented project policy |
| Audit | MR approval history and relevant settings |

### Step 10 — Cleanup

Close any outstanding lab MRs first. Delete only disposable feature branches and local test tags. Keep evidence according to the training policy. Remove the training project only when authorized and no shared users depend on it.

## 8. GitOps production change governance

A production promotion should update a pinned image digest in the **GitOps repository**, not run an unreviewed `kubectl set image` from CI.

Example promotion:

```text
Image built once -> digest sha256:...
     |
     +--> dev values update + checks
     +--> test promotion MR + integration tests
     +--> staging promotion MR + validation
     +--> prod promotion MR + release-owner approval
                                  |
                                  v
                          Argo CD controlled sync
```

Use protected paths, appropriate reviewer separation, automated policy validation, Argo CD Project restrictions, sync controls and operational rollback plans.

## 9. Troubleshooting runbook

| Symptom | Likely cause | Response |
| --- | --- | --- |
| Developer can push to main | Allowed-to-push rule or overlapping protection | Inspect all matching branch rules |
| Required owner approval absent | Tier, syntax, owner group membership, settings | Validate CODEOWNERS and enforced approval policy |
| MR approved without expected reviewers | Rule override or ineffective settings | Audit effective approval configuration |
| Tag push unexpectedly succeeds | Protected-tag pattern or role issue | Correct rule and audit tag creation |
| Legitimate MR blocked | CI failure, stale approvals, conflict, rule mismatch | Resolve underlying gate, do not bypass |
| Automation can rewrite production GitOps | Over-scoped token or role | Revoke/rotate and restrict identity |
| CI bypasses protected branch | Privileged job/token or workflow flaw | Audit CI trust boundaries and credentials |
| Production drift despite approval | Argo CD permissions or manual cluster change | Review Argo CD and Kubernetes audit events |

## 10. Production acceptance checklist

- [ ] Protected branch rules deny ordinary direct pushes and force-pushes.
- [ ] Overlapping wildcard rules have been reviewed for permissive outcomes.
- [ ] Protected release tags restrict unauthorized creation.
- [ ] CODEOWNERS paths and groups resolve correctly.
- [ ] Required owner approvals are **enforced**, not merely requested.
- [ ] Independent review and pipeline gates are effective.
- [ ] New commits trigger the intended approval re-evaluation policy.
- [ ] Service accounts and CI tokens cannot bypass production GitOps approval.
- [ ] Production promotion uses immutable image digests and approved GitOps changes.
- [ ] Argo CD and Kubernetes permissions provide independent enforcement.
- [ ] Negative access tests and audit evidence are recorded.
- [ ] Emergency override procedures are limited, auditable and reviewed.

## 11. Knowledge checks

1. Why might a wildcard branch rule undermine a more restrictive rule?
2. Why does CODEOWNERS not automatically guarantee mandatory owner approval?
3. How do protected tags differ from signed release artifacts?
4. Why must production GitOps approval be separate from application MR approval?
5. How can CI tokens bypass an otherwise well-designed repository policy?
6. How does reported branch permission differ from a server-rejected push?

## 12. Chapter completion

**Pass:** You have verified protected branches, protected tags, effective CODEOWNERS approvals, pipeline gating, independent review and documented negative access tests in a disposable GitLab project.

## Official references

- [Git fetch and automatic tag following](https://git-scm.com/docs/git-fetch)
- [GitLab MR pipeline eligibility](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Protected branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [Protected tags](https://docs.gitlab.com/user/project/protected_tags/)
- [Code Owners and file locations](https://docs.gitlab.com/user/project/codeowners/)
- [CODEOWNERS syntax](https://docs.gitlab.com/user/project/codeowners/reference/)
- [Advanced ownership rules](https://docs.gitlab.com/user/project/codeowners/advanced/)
- [Approval tiers](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Approval reset settings](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/)
- [Approval rules and eligibility](https://docs.gitlab.com/user/project/merge_requests/approvals/rules/)
- [Pipeline merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Branches API](https://docs.gitlab.com/api/branches/)
- [Protected tags API](https://docs.gitlab.com/api/protected_tags/)
- [Overlapping branch rules](https://docs.gitlab.com/user/project/repository/branches/protection_rules/)
- [Git remote reference listing](https://git-scm.com/docs/git-ls-remote)
- [Git tags](https://git-scm.com/docs/git-tag)
- [Git push refspecs](https://git-scm.com/docs/git-push)

---

[← Previous · 006](006-enterprise-gitlab-groups-projects-access-control.md) · [GitOps index](../README.md) · [Next · 008 →](008-gitlab-merge-request-workflows-branching-strategies-release-governance.md)
