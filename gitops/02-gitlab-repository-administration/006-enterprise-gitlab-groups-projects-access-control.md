# Chapter 006 — Enterprise GitLab Repository Administration, Groups, Projects and Access Control

**Part 02 — GitLab Repository Administration**  
**Track:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Reference:** EKS / AKS / GKE; shared Kubernetes cluster with separate `demo-dev`, `demo-test`, `demo-staging`, `demo-prod` namespaces  
**Lab:** Disposable GitLab group and project with generic names only

## 1. Learning objectives

After this chapter, you can:

1. Design a GitLab group/subgroup/project hierarchy for application, platform, and GitOps responsibilities.
2. Explain inheritance, direct membership, role permissions, service accounts and least privilege.
3. Configure safe project visibility, branch rules, merge approval policies and CI runner boundaries.
4. Separate development, build, and production release permissions.
5. Audit membership, tokens, project settings and access changes.
6. Validate access boundaries using a practical non-production lab.
7. Troubleshoot access-denied and unintended-permission scenarios.

## 2. Enterprise architecture

```text
GitLab instance
└── platform-engineering/                  # Top-level group
    ├── applications/                      # Product teams
    │   └── demo-app/                      # Application source + CI
    ├── helm-charts/                       # Chart maintainers
    │   └── demo-app-chart/                # Versioned Helm chart
    ├── gitops/                            # Deployment desired state
    │   └── platform-environments/         # dev/test/staging/prod
    └── platform-automation/               # Privileged automation
        └── release-orchestration/         # Restricted service identity
```

**Boundary principle:** A developer who can merge application code should not automatically be able to change production GitOps configuration or Argo CD administration.

| Area | Primary owners | Allowed operations |
| --- | --- | --- |
| Application source | Application maintainers | Develop, review, merge under branch rules |
| Helm charts | Platform maintainers | Version, review and publish charts |
| GitOps Dev/Test | Application + platform teams | Reviewed environment configuration changes |
| GitOps Staging | Release/platform owners | Controlled promotion |
| GitOps Production | Restricted release/platform owners | Approved production desired-state changes |
| GitLab runners | CI platform administrators | Register, scope, secure and monitor runners |
| Argo CD control plane | Platform administrators | Manage Projects, sync policies, credentials |

GitLab project permissions, GitOps approvals, Argo CD RBAC and Kubernetes RBAC are **different enforcement layers**. All must be configured and tested.

## 3. Groups, subgroups and projects

### Group

A group organizes projects, memberships, runners, settings, access tokens and governance. A standard role granted at a parent flows down to its subgroups and projects. Keep broad grants away from the common parent when production requires separate membership.

### Subgroup

A subgroup enables delegation and separation by business capability, trust boundary or operational ownership. Do not assume a subgroup blocks access inherited from a parent group.

### Project

A project holds Git repositories, merge requests, CI/CD configuration, registries, settings, issues and access policies. Apply project-specific protections to sensitive GitOps or release repositories.

### Visibility

- **Private:** Access limited to authorized members; recommended default for internal enterprise projects.
- **Internal:** On GitLab Self-Managed and Dedicated, signed-in internal users can generally clone an internal project even without direct membership. External users are excluded from this default. GitLab.com does not offer this visibility for new projects.
- **Public:** Suitable only for intentionally public content, with no confidential files or secrets.

**Governance:** Set a restrictive default visibility, prevent unauthorized visibility changes, and audit external sharing.

## 4. GitLab roles and effective permissions

Common GitLab roles include Guest, Planner (where available), Reporter, Developer, Maintainer and Owner; exact role names and capabilities depend on version, deployment and tier.

| Role | Illustrative purpose | Guidance |
| --- | --- | --- |
| Guest | Issue collaboration | Standard Guest access does not permit cloning a private project |
| Planner | Planning and tracking | From GitLab 18.7, Planners can view private repository content. Verify the installed version before granting this role |
| Reporter | Read source, create issues and view reports | Review artifact and registry exposure |
| Developer | Branch development and merge requests | No direct protected production push |
| Maintainer | Project administration and approvals | Small, accountable set |
| Owner | Broad group or project administration | Very restricted, audited |

**Do not rely on this table as a permission matrix.** Consult the GitLab version's role-permissions reference and verify effective access. Inherited membership, shared groups, custom roles and project settings can change what an individual can do.

### Worked example — two routes to one project

Suppose Mina has Developer access in `applications` and Reporter access through a group invited to `demo-app`. She retains Developer capabilities through the parent. Removing the invitation will not remove her inherited access. Read-only access to repository content is still data access, especially for roles such as Planner. To reduce access, change the grant at its source after reviewing the impact on every descendant.

For a project shared with a group, the share contributes the lower of the member’s role in that group and the share’s maximum role. An independent, stronger grant still applies. Check specialized and custom roles by capability. A protected branch can restrict writes even when the user has project-level Developer access.

### Effective-access investigation

For each sensitive project, review:

1. Direct project membership.
2. Parent group and subgroup inherited membership.
3. Group/project shares and invited groups.
4. Custom roles and service accounts.
5. Personal, project and group access tokens.
6. Deploy tokens and deploy keys.
7. Protected branch/tag rules and approval requirements.
8. Runner assignments and CI/CD variable scopes.

## 5. Enterprise identity and access standard

- Use enterprise SSO/SAML or supported centralized identity integration.
- Enforce MFA and lifecycle-based access provisioning/deprovisioning.
- Map teams to GitLab groups; avoid granting permissions user by user unless justified.
- Restrict Owner and Maintainer roles.
- Use dedicated service accounts or supported project/group access tokens for automation.
- Give automation the minimum API scope and shortest practical token lifetime.
- Rotate credentials and audit inactive tokens, unused memberships and external collaborators.
- Restrict privileged runners to trusted protected refs and authorized projects.
- Enforce independent reviewers for production GitOps paths.
- Maintain break-glass access with time limits, logging and post-incident review.

### Choose an automation identity

| Mechanism | Suitable use | Review during offboarding |
| --- | --- | --- |
| CI job token | Supported GitLab operations during the job | Triggering user, target allowlist and endpoint permissions |
| Project or group access token | Automation with a scoped bot identity | Bot role, scopes, expiry and inherited reach of a group token |
| Service account | A dedicated non-human identity with explicit memberships | Memberships, owner, credentials and rotation |
| Deploy token | Repository reads or registry operations within granted scopes | Expiration, consumers and allowed registries |
| Deploy key | SSH repository access, optionally writable | Enabled projects, branch grants and key revocation |

Removing a deploy key owner from a project or group can leave the key usable. Blocking the owner causes GitLab to reject the key. Check every project where the key is enabled, and explicitly revoke obsolete access. Inventory these credentials separately. Confirm replacement consumers are working before retiring a shared credential during routine offboarding.

### Why CI identities need special treatment

Pipeline code is executable code. A token available to an untrusted merge-request job can be stolen or abused. A protected branch alone is insufficient if untrusted pipeline configuration can be executed with privileged credentials. Verify runner isolation, protected variables, pipeline source, merge request provenance and token permissions.

## 6. Repository and release governance

### Application repository

- Protected default branch.
- Short-lived feature branches.
- Passing MR pipeline and independent review.
- CODEOWNERS for CI, container build and security-sensitive paths.
- No production deployment credentials in untrusted jobs.

### Helm repository

- Versioned charts and review of templates.
- Lint/template tests and security checks.
- Restricted chart publication permissions.
- Pinned dependencies and chart provenance where supported.

### GitOps repository

- Separate directories for environment desired state.
- Protected target branch with required Code Owner review for production paths where supported. Directories alone do not restrict repository reads. Use separate projects when read access must differ.
- Production image digests and chart versions pinned.
- Release approval distinct from application code approval.
- Argo CD Project restrictions and controlled production synchronization.

**Production note:** CODEOWNERS is not automatically an enforced approval rule on every GitLab tier. Verify the project actually requires the expected code-owner approval.

## 7. Hands-on lab — group/project access and permission testing

### Prerequisites

- GitLab test instance or a disposable group where you have permission to manage memberships.
- A lab administrator, Developer A and Reporter B using separate authorized test sessions. The administrator can act as the independent reviewer for A if eligible. Use a separate reviewer if the policy requires one.
- An isolated runner accepting untagged jobs with a Docker or Kubernetes executor, no production credentials and no privileged access.
- Bash and Git for the branch exercise. Python 3.12 is optional for the inventory example.
- No production projects, secrets or real users should be modified.
- The lab assumes GitLab web UI; labels may vary by version.

### Step A — Create a disposable group

Create a group such as `training-platform` with **Private** visibility.

Create subgroups:

```text
training-platform/
├── applications/
├── helm-charts/
└── gitops/
```

Create projects:

```text
training-platform/applications/demo-app
training-platform/helm-charts/demo-app-chart
training-platform/gitops/platform-environments
```

Keep all three projects private and initialize each with a README on `main`. If top-level group creation is restricted, use an authorized disposable training subgroup. Inspect all ancestors and shares before assigning roles. If either test account already has elevated access, use another clean training identity or record the exercise as blocked. Do not modify shared parent memberships.

### Step B — Configure membership

- Grant test user A **Developer** in `applications/demo-app`.
- Grant test user B **Reporter** in `applications/demo-app`.
- Do **not** grant either test user access to `gitops/platform-environments` unless needed for a specific read-only test.
- Keep group/project Owner access limited to the lab administrator.

Inspect each project’s **Members** page. Record direct, inherited and shared routes. For the baseline, A and B should have direct access only to the application. Do not put either identity in the common parent.

### Step C — Protect the default branch

In `applications/demo-app`, configure a protected `main` branch:

1. Under **Settings → Repository → Branch rules**, set **Allowed to push and merge** to **No one** explicitly. Set **Allowed to merge** to **Maintainers** and disable force pushes. Check overlapping wildcard and group rules because more permissive grants can apply.
2. Require independent review. GitLab Free approvals are optional. On Premium or Ultimate configure a required approval rule, prevent author approval and confirm reviewer eligibility. Record any unavailable enforcement as unverified.
3. As administrator, introduce the following root `.gitlab-ci.yml` through a setup MR. Use GitLab CI Lint, verify the MR pipeline, obtain review and merge. Confirm a passing default-branch pipeline. Keep existing protections intact.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages: [validate]

validate:
  stage: validate
  image: alpine:3.23
  script:
    - echo "Validating training repository"
    - test -s README.md
```

4. Under **Settings → Merge requests**, enable **Pipelines must succeed** and leave skipped pipelines disallowed. The training tag can move. Pin a reviewed image digest in production.

### Step D — Test effective permissions

Use separate authenticated sessions. Verify the account and the training project before each check. Never copy a token into a command, URL or evidence file.

**Developer A.** In a fresh workspace, replace the placeholder URL and stop on errors. Check that the remote is the private application project before pushing.

```bash
git clone https://gitlab.example.com/training-platform/applications/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git switch -c feature/ch006-access-check &&
printf '\nTraining access check\n' >> README.md &&
git add README.md &&
git diff --cached --check &&
git diff --cached
```

After reviewing the change, run the following from the same directory.

```bash
git commit -m "docs: exercise application review" &&
git push -u origin feature/ch006-access-check
```

Open an MR to `main`. Check that the validation job runs. As the reviewer, inspect merge checks before approving. Observe the pipeline gate while pending and the approval gate after CI passes. If a state changes too quickly to observe, record it as unverified.

**Read-only branch checks.** Use the branches endpoint in Section 8 as each named user with an approved authenticated client. The response field `can_push` describes the caller. An administrator’s response cannot establish A’s or B’s rights. Use the existing feature branch for both identities.

| Identity | Application read | Feature branch can_push | main can_push | Private GitOps read |
| --- | --- | --- | --- | --- |
| A, Developer | Yes | true | false | Denied |
| B, Reporter | Yes | false | false | Denied |

As B, open the README and confirm the MR cannot be merged by B. For both users, confirm the GitOps project is inaccessible using its verified URL. A 404 alone can mean an incorrect path. Have the administrator confirm that the same project exists, and verify each test session can still read the application. Authentication failures and network errors are inconclusive. These branch responses establish reported permissions only. Do not record a rejected push unless one occurred.

**Inheritance exercise.** After recording the baseline, grant B Reporter in the disposable `applications` subgroup only. Confirm the inherited membership before removing B’s direct application grant. If the UI does not allow duplicate grants, remove the direct grant first, verify loss of access, then grant Reporter in the subgroup. B should now be able to read the application through the subgroup while remaining unable to read the sibling GitOps project. Remove only the temporary subgroup grant and verify loss of application access in a fresh session. An existing local clone remains readable.

### Step E — Collect evidence

Capture:

```text
[ ] Group/subgroup/project hierarchy
[ ] Private visibility settings
[ ] Direct and inherited membership inventory
[ ] Developer feature-branch push succeeds
[ ] A and B show can_push=false on main
[ ] B can read the application but cannot push the feature branch or merge
[ ] B retains inherited read access and loses it after final removal
[ ] Private GitOps access denied for unauthorized user
[ ] Merge request approvals and pipeline status
[ ] Runner scope and privileged token inventory
```

An unexpected permission grant is a failed test. Investigate inherited roles, shares and custom role permissions before proceeding.

### Step F — Cleanup

Close the training MR if it will not be merged. Remove the feature branch after review. Remove the remaining lab grants at their source, verify revocation and retain only sanitized evidence. Delete a disposable project or group only after confirming authorization, ownership and absence of shared dependencies.

## 8. Optional read-only GitLab API inventory

For authorized projects, an administrator may inventory project membership and protected branches using the GitLab REST API. Use a token with only the scopes required by your instance, and keep it out of terminal history, CI logs and shared files.

Example endpoints (replace placeholders and authenticate through your approved secure method):

```text
GET /api/v4/projects/:id/members
GET /api/v4/projects/:id/members/all
GET /api/v4/projects/:id/repository/branches/:branch
GET /api/v4/projects/:id/protected_branches
GET /api/v4/projects/:id/access_tokens
GET /api/v4/groups/:id/members
GET /api/v4/groups/:id/members/all
```

Use the numeric ID of the relevant project or group. Encode the branch as one URL path segment, for example `feature%2Fch006-access-check`. For lists, follow the server’s next-page links until exhausted. Check every status code before parsing. An unavailable endpoint, insufficient access or incomplete pagination is an evidence gap.

- `members` lists direct members. `members/all` adds inherited and visible invited memberships. Duplicate ancestor grants can collapse to the highest access level, so inspect the ancestor groups and shares to reconstruct the routes.
- The project access-token list covers project tokens only. Review group tokens, personal credentials, deploy tokens, deploy keys and job token permissions separately. Never publish raw membership or token inventories.
- Use the following offline example to compare two **synthetic** membership lists. It highlights accounts needing investigation. Compare snapshots from the same project and principal. This helper checks integer shape and duplicate IDs, without ranking specialized roles or deciding access from the numbers. It cannot identify a particular ancestor, detect every equal-level grant or establish branch permissions.

```python
def compare_members(direct, effective):
    def index(rows):
        if type(rows) is not list:
            raise ValueError("Expected a list of membership records")
        result = {}
        for row in rows:
            if type(row) is not dict or not {"id", "access_level"} <= row.keys():
                raise ValueError("Incomplete membership record")
            uid, level = row["id"], row["access_level"]
            if (type(uid) is not int or uid <= 0 or type(level) is not int
                    or level < 0 or uid in result):
                raise ValueError("Invalid or duplicate membership row")
            result[uid] = level
        return result

    local = index(direct)
    visible = index(effective)
    if local.keys() - visible.keys():
        raise ValueError("Recheck snapshot timing, visibility and pagination")
    return {
        "only_in_all": sorted(visible.keys() - local.keys()),
        "different_level": sorted(
            uid for uid in local if local[uid] != visible[uid]
        ),
    }


if __name__ == "__main__":
    direct = [{"id": 101, "access_level": 20}]
    effective = [{"id": 101, "access_level": 30},
                 {"id": 102, "access_level": 20}]
    print(compare_members(direct, effective))
```

Two empty lists indicate no differences in the supplied snapshots. They cannot establish that pagination finished or that the caller could see all grants. An empty JSON object is invalid input.

Expect 102 under `only_in_all` and 101 under `different_level`. For 101, investigate which path supplies Developer (30) instead of the direct Reporter (20). For 102, look for an indirect grant.

## 9. Troubleshooting runbook

| Symptom | Likely cause | Investigation |
| --- | --- | --- |
| Unexpected repository access | Inherited group membership or shared group | Review `Members` and `members/all` |
| Developer cannot push feature branch | Role, branch rule, token scope | Check effective permissions and push rules |
| Developer can push to `main` | Branch protection misconfigured | Verify allowed-to-push policy |
| CODEOWNERS not enforced | Tier, file location, approval settings | Confirm required approval rule |
| Pipeline absent | Event excluded or configuration invalid | Inspect workflow rules and CI Lint |
| Job pending | Runner unavailable or restricted | Inspect runner tags, scope and protection |
| Bot token can modify production | Excessive role or token scope | Revoke/rotate and reduce permissions |
| GitOps repo inaccessible to Argo CD | Repository credential or project restriction | Check repository credentials and Argo CD Project policy |
| Access persists after removal | Other inherited/share membership or active tokens | Inventory all access paths; revoke as needed |

## 10. Production acceptance checklist

- [ ] Groups and projects follow a documented ownership hierarchy.
- [ ] Sensitive projects are private by default.
- [ ] Identity lifecycle and MFA/SSO policies are enforced.
- [ ] Group inheritance and project shares are reviewed.
- [ ] Owner/Maintainer assignments are restricted and audited.
- [ ] Protected branch and tag rules are tested.
- [ ] CI runners and privileged variables are restricted to trusted jobs.
- [ ] Bot tokens have minimum scopes, expiration and rotation.
- [ ] Production GitOps permissions are separate from application development permissions.
- [ ] CODEOWNERS and required approvals are actually enforced.
- [ ] Argo CD and Kubernetes access controls are independently verified.
- [ ] Break-glass and access revocation procedures are documented and tested.

## 11. Knowledge checks

1. Why can a user retain project access after being removed from direct membership?
2. What is the difference between a GitLab group role and a protected-branch rule?
3. Why is Developer access to source code not sufficient justification for production GitOps access?
4. Why are CI/CD runner and token permissions part of repository administration?
5. Why must CODEOWNERS approval enforcement be verified?
6. What evidence proves that an access-control boundary is effective?

## 12. Completion criteria

**Pass:** You can create an authorized group/project hierarchy, verify inherited versus direct access, demonstrate application access, GitOps denial and the effect of removing inherited access using distinct test identities, enforce branch protections, and document a least-privilege release governance model.

Keep the lab open if a required control is unverified. Distinguish observed operations, API-reported capabilities and manual review in the evidence record.

## Official references

- [GitLab MR pipeline eligibility](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [GitLab overlapping protection rules](https://docs.gitlab.com/user/project/repository/branches/protection_rules/)
- [Roles and permissions](https://docs.gitlab.com/user/permissions/)
- [Membership sources](https://docs.gitlab.com/user/project/members/)
- [Visibility levels](https://docs.gitlab.com/user/public_access/)
- [Branch rules](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [Approval tiers](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [Project members API](https://docs.gitlab.com/api/project_members/)
- [Protected branches API](https://docs.gitlab.com/api/protected_branches/)
- [Project access tokens API](https://docs.gitlab.com/api/project_access_tokens/)
- [REST pagination and encoding](https://docs.gitlab.com/api/rest/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [Runner configuration](https://docs.gitlab.com/ci/runners/configure_runners/)
- [CI job tokens](https://docs.gitlab.com/ci/jobs/ci_job_token/)
- [Pipeline merge checks](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)
- [Subgroups](https://docs.gitlab.com/user/group/subgroups/)
- [Deploy tokens](https://docs.gitlab.com/user/project/deploy_tokens/)
- [Deploy keys](https://docs.gitlab.com/user/project/deploy_keys/)
- [Service accounts](https://docs.gitlab.com/user/profile/service_accounts/)
- [Project access tokens](https://docs.gitlab.com/user/project/settings/project_access_tokens/)
- [Group access tokens](https://docs.gitlab.com/user/group/settings/group_access_tokens/)
- [Group members API](https://docs.gitlab.com/api/group_members/)
- [Branches API](https://docs.gitlab.com/api/branches/)
- [Group sharing and role limits](https://docs.gitlab.com/user/project/members/sharing_projects_groups/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)

---

[← Previous · 005](../01-foundations/005-enterprise-gitlab-cicd-foundations-capstone.md) · [GitOps index](../README.md) · [Next · 007 →](007-gitlab-protected-branches-tags-codeowners-approval-policies.md)
