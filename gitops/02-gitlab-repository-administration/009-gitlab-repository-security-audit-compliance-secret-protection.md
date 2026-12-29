# Chapter 009 — GitLab Repository Security, Audit Events, Compliance and Secret Protection

**Part 02 — GitLab Repository Administration**  
**Chapter:** 009 of 100  
**Audience:** Platform Engineers, SREs, DevSecOps, GitLab Administrators  
**Reference architecture:** GitLab CI/CD → immutable image → approved GitOps change → Argo CD → Kubernetes  
**Lab:** Disposable private GitLab project `demo-app`, with no real secrets

> **Safety and privacy:** Never paste real credentials into source, job logs, examples, tickets, or this tutorial. All demonstrations use synthetic markers. Security features, audit event availability, and policy enforcement depend on GitLab version, edition, licensing, and administrator configuration; verify your actual deployment.

## 1. Learning objectives

After this chapter, you should be able to:

1. Build a repository security threat model across Git, GitLab, runners, tokens, artifacts, and GitOps.
2. Apply least privilege, protected branches, merge approvals, and controlled project visibility.
3. Understand secret scanning, push protection, dependency and container scanning, and their limitations.
4. Inventory audit events and establish evidence retention, escalation, and compliance ownership.
5. Define safe credential lifecycle and an incident response playbook for suspected leaks.
6. Perform a hands-on security verification lab without exposing real credentials.
7. Validate security controls using positive and negative tests.

## 2. Enterprise threat model

A developer opens a merge request (MR) in a private project. An isolated runner validates the proposed change without production credentials. After approval and merge, a trusted build publishes an image digest and records its provenance. Production promotion requires separate review in the GitOps repository. Argo CD syncs the approved revision to the target namespace.

For each handoff, identify who can change the inputs, what the receiving job can access and which evidence would show an unauthorized change.

**Critical boundary:** Namespace separation is logical, not equivalent to separate clusters. Restrict production GitOps and Kubernetes access independently from GitLab source permissions. CI pipelines should not possess unrestricted production Kubernetes credentials.

### Threats and controls

| Threat | Impact | Primary controls |
| --- | --- | --- |
| Stolen developer token | Unauthorized source changes | SSO/MFA, scoped tokens, expiration, revocation |
| Malicious MR pipeline | Secret exfiltration or supply-chain compromise | Untrusted runner isolation, no protected secrets |
| CI config modification | Bypass validation or run privileged code | CODEOWNERS, approval gates, protected refs |
| Accidental secret commit | Credential exposure in Git history | Secret detection, push protection, rotation |
| Overprivileged runner | Registry/cloud/Kubernetes compromise | Runner trust tiers, short-lived identity, least privilege |
| Leaked artifact or job log | Data/credential disclosure | Restricted access, redaction, retention |
| Unauthorized GitOps update | Production misdeployment | Protected paths, release approvals, Argo CD RBAC |
| Tampered dependency/image | Supply-chain compromise | Dependency pinning, scanning, SBOM, provenance, signatures |
| Missing audit retention | Incomplete investigation | Central export, retention policy, clock synchronization |

## 3. Repository hardening baseline

### Identity and access

- Prefer centrally managed SSO and MFA with joiner/mover/leaver processes.
- Review direct, inherited, and shared group/project membership.
- Restrict Owner and Maintainer roles and maintain a break-glass process.
- Use private project visibility for internal source and GitOps repositories.
- Inventory personal, group, project, deploy and CI job tokens.
- Apply least-privilege scopes, expiration, rotation, and audit for automation.
- Use OIDC workload identity for short-lived cloud credentials where supported.

### Change governance

- Protect `main` with **Allowed to push and merge** set to **No one**, restrict merging and disable force pushes. Protect release tag creation separately.
- Require passing MR pipelines, independent review, and effective CODEOWNERS approval.
- Restrict modifications to `.gitlab-ci.yml`, Dockerfiles, Helm templates, policy, and GitOps production paths.
- Review overlapping protected-branch rules for unexpectedly permissive outcomes.
- Ensure approval rules cannot be bypassed by unauthorized project maintainers or tokens.

### CI and runner security

- Treat fork/MR code as untrusted.
- Isolate untrusted and privileged runners, ideally with ephemeral executors.
- Never expose protected production secrets to untrusted pipeline code.
- Prevent privileged runner workloads from sharing unrestricted caches with untrusted jobs.
- Restrict outbound network access where practical and monitor abnormal exfiltration.
- Prefer pinned container images and dependencies for trusted builds.
- Keep runners patched. Review runner authentication tokens, project assignments and executor settings. Retire legacy registration tokens through the supported migration process.

## 4. Secret protection: prevention, detection, response

### Prevention

1. Do not commit credentials to Git.
2. Use a secret manager and workload identity for production credentials.
3. Configure GitLab secret detection and, where available, push protection.
4. Use approved local pre-commit scanners as defense in depth.
5. Protect CI variables, including scope, masking and eligible refs.
6. Do not include secrets in job arguments, tracing, caches, artifacts, Docker layers, or test fixtures.

**Important:** Masking is a log-display control, not a confidentiality boundary. A job that can read a secret may deliberately transmit it. Secret scanners also have false negatives and cannot replace secure identity design.

### Detection

| Control | When it acts | Evidence to collect |
| --- | --- | --- |
| Secret push protection (Ultimate) | Before GitLab accepts a covered push | Confirm effective settings and an authorized synthetic test result |
| Pipeline secret detection (all tiers) | After a push, in the `secret_detection` job | Confirm the job ran for the intended revision and review the JSON report under verified artifact access controls |
| Chapter 009 policy job | After a push, in the training pipeline | Confirm the exact synthetic marker causes a nonzero exit |

A completed scan is separate from a decision to block merging. Verify that the applicable policy actually prevents a merge. Review scan scope and exclusions. When first enabling pipeline detection, plan a historic scan because routine scans do not guarantee coverage of earlier commits. The lab below does not enable either native control.

Possible signals include the following.

- GitLab secret-detection finding.
- Push-protection rejection.
- Security dashboard finding.
- Audit event for token creation or permission change.
- Suspicious pipeline behavior or unusual registry/cloud API access.
- Secret detected in a public artifact or job trace.

### Response to a suspected leak

1. **Contain:** Disable or revoke exposed credentials immediately.
2. **Rotate:** Issue replacement credentials and update trusted consumers.
3. **Investigate:** Determine exposure scope (Git commits, forks, mirrors, artifacts, caches, logs, CI jobs).
4. **Eradicate:** Remove leaked material from current configuration and restrict access to retained copies.
5. **Recover:** Validate application access, redeploy/restart affected consumers if necessary, and monitor for abuse.
6. **Document:** Preserve incident evidence, timeline, approvals and follow-up actions.

**Do not assume deleting a Git commit eliminates exposure.** Clones, forks, mirrors, caches and logs may retain the secret. Credential revocation/rotation is the primary immediate control. History rewriting is exceptional, disruptive, and requires coordinated authorization.

## 5. Audit events and compliance evidence

### Events worth monitoring

| Event category | Example | Operational response |
| --- | --- | --- |
| Identity | User added to privileged group | Validate approval and business need |
| Repository | Branch/tag protection changed | Review for unauthorized bypass |
| Merge governance | Approval setting modified | Verify controls and audit change |
| Token lifecycle | Token created, rotated, revoked | Validate owner, scope, expiry |
| CI/CD | Runner or variable settings changed | Inspect privilege and secret exposure |
| Project governance | Visibility changed or project shared | Review data classification |
| GitOps | Production desired-state change merged | Correlate release approval and Argo CD sync |

Successful sign-in events are available across tiers. Project and group audit event views require Premium or Ultimate. Viewing all users’ project events requires at least Maintainer access. Top-level group audit streaming requires Ultimate.

GitLab documents indefinite retention of stored audit events. Some event types are streamed only. Check the event type catalog for the installed version, scope and database availability before treating a missing record as a control failure. Correlate production MRs with Argo CD history and Kubernetes audit logs separately.

For a training check, select a supported event such as a project membership change. With authorization, use an existing lab event or a planned test membership change. Record UTC time, actor, action, target and event ID where available. Compare the source record with the central destination, check ingestion delay and confirm the expected alert. If coverage or access is missing, record the gap.

### Minimum evidence package

For a production release or security-sensitive change, capture:
- MR URL, approvers, approval state and merge SHA.
- Pipeline ID, status, runner identity and relevant security results.
- Artifact digest, SBOM, provenance/signature where implemented.
- GitOps commit and environment path.
- Argo CD application revision, sync and health status.
- Change ticket or incident ID, release window and rollback evidence.
- Access or policy changes relevant to the event.

Set evidence access, retention and deletion policies with the responsible security and compliance owners. GitLab audit retention does not determine the lifetime of job logs, artifacts or external exports. Retain sanitized identifiers and links instead of copying sensitive payloads.

## 6. Hands-on lab — safe repository security validation

### Prerequisites

- A disposable private GitLab project: `https://gitlab.example.com/training/demo-app`.
- Administrator/Maintainer authorized to configure training settings.
- Separate Developer and Reviewer test identities.
- Bash, Git, Python 3.12 and an isolated unprivileged Docker or Kubernetes runner accepting untagged jobs.
- No real cloud, registry, database, or Kubernetes credentials.

### Step A — Establish a safe repository

Initialize a fresh private project on `main` with the following README and root CODEOWNERS through the approved setup process. This puts the ownership rules on the target branch before the security MR. Keep existing projects and CI checks intact.

Create `README.md`:

```markdown
# demo-app

Disposable repository security lab. Never store real credentials here.
```

Create `CODEOWNERS`:

```text
[Platform]
/.gitlab-ci.yml  @platform-reviewers
/CODEOWNERS      @platform-reviewers

[Security]
/security/       @security-reviewers
```

Replace placeholders with actual authorized training groups. Use separate mandatory sections on the target branch and disjoint eligible reviewer groups. For a change touching both CI and security files, verify that one platform approval leaves Security pending and a different security reviewer clears it. One person eligible for both sections can satisfy both rules. Verify effective CODEOWNERS enforcement; a file alone does not create mandatory approval.

Protect main as in [Chapter 007](007-gitlab-protected-branches-tags-codeowners-approval-policies.md). On Premium or Ultimate require independent approval and enforce Code Owner review on the target. On Free, record review as manual. Enable **Pipelines must succeed** and keep skipped pipelines from counting as successful. If a required setup pipeline already exists, integrate its jobs instead of replacing them.

### Step B — Add a safe repository policy check

As the Developer, replace the URL and start in a fresh directory. Confirm the remote before writing files. Stop at unexpected errors.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch009-security-controls &&
mkdir -p security
```

Create `security/check_repository.py`:

```python
import os
from pathlib import Path

# Construct the harmless marker at runtime so the checker can scan itself.
marker = b"DEMO_FORBIDDEN_" + b"MARKER_123"
required = {"README.md", "CODEOWNERS", ".gitlab-ci.yml",
            "security/check_repository.py"}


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

Run this from the root of the small lab checkout. It reads ordinary files, including untracked files and the checker itself, without printing matches. It excludes root Git metadata and rejects symlinks and large files by design. It does not examine history, recognize real credentials or enforce its own integrity. Keep this tutorial outside the clone because the lesson contains the literal test marker.

Create `.gitlab-ci.yml`:

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate

repository_policy:
  stage: validate
  image: python:3.12-slim
  script:
    - python security/check_repository.py
```

### Step C — Commit and open an MR

Check the full YAML in CI Lint. This workflow admits MR events and default-branch pushes. The training image tag can change. Pin a reviewed digest for production.

```bash
python security/check_repository.py &&
git add .gitlab-ci.yml security/check_repository.py &&
git diff --cached --check &&
git diff --cached
```

After reviewing the staged changes, publish the feature branch.

```bash
git commit -m "security: add training repository policy check" &&
git push -u origin feature/ch009-security-controls
```

Open an MR to main. Leave auto-merge off and keep the MR open. Confirm both expected owner groups resolve and the initial pipeline passes.

### Step D — Exercise the failure and recovery paths

Create a disposable file with this harmless value. Stop if the filename already exists.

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

Run `python security/check_repository.py` separately. Expect a nonzero exit with `FAIL: synthetic marker detected`. If the result differs, stop and investigate. Only commit the synthetic fixture in the isolated exercise.

```bash
git add security/lab-marker.txt &&
git commit -m "test: exercise synthetic marker rejection" &&
git push origin feature/ch009-security-controls
```

Wait for the failed job. Check that the MR cannot merge and record its pipeline ID and SHA. Remove only the test fixture and confirm recovery.

```bash
git rm -- security/lab-marker.txt &&
python security/check_repository.py &&
git commit -m "test: remove synthetic marker" &&
git push origin feature/ch009-security-controls
```

Confirm a new passing pipeline for the latest commit. The synthetic value remains in history. This exercise demonstrates a checkout policy, not a native scanner or push rejection.

### Step E — Validate branch and approval controls

1. As the Developer, use an approved authenticated read-only client to inspect `GET /api/v4/projects/:id/repository/branches/main`. Use the numeric training project ID. Expect `protected: true` and `can_push: false`. Record the reported capability separately from observed push denials.
2. With CI passing, check the outstanding platform and security ownership rules before approval. Where enforced, verify an eligible non-owner cannot satisfy the owner requirement.
3. Confirm the project remains private. Inspect inherited membership, runner isolation and effective variable access. Obtain independent review of the final revision before any merge.

### Step F — Inspect native security features

In the training project, inspect the availability and effective configuration of:
- Secret detection and push protection.
- Dependency and container scanning.
- Security findings dashboards.
- Audit events and audit streaming.
- Token inventories and expiration settings.

**Record each as Enabled, Disabled, Unavailable, or Not Verified.** Do not claim that a capability is active solely because it appears in documentation.

### Step G — Audit evidence collection

Record:

```text
Project:
GitLab version / tier:
MR URL:
Pipeline URL / ID:
Policy negative-test result:
Developer branch capability and project ID:
Baseline, failing and restored pipeline SHAs:
Audit event type, UTC timestamp and delivery evidence:
Code-owner enforcement result:
Runner trust tier:
Secret detection status:
Audit event availability:
Token inventory review:
Reviewer:
Date:
```

### Step H — Cleanup

Remove the synthetic marker, merge or close the training MR, and delete only disposable branches/resources. Do not delete shared audit logs, runners, project groups or evidence under retention.

## 7. Enterprise operational runbooks

### Runbook A — Unexpected Maintainer access

1. Confirm effective membership, including inherited/shared groups.
2. Identify when and by whom access was granted.
3. Remove unauthorized access and revoke related tokens.
4. Review repository, CI/CD and GitOps changes during exposure.
5. Preserve audit evidence and escalate per incident severity.

### Runbook B — Suspected CI token abuse

1. Cancel affected jobs and confirm termination. GitLab invalidates `CI_JOB_TOKEN` when the job ends. Separately revoke any exposed long-lived access tokens and contain the affected runner.
2. Inspect pipeline source, commit SHA, job logs, runner identity and network access.
3. Rotate downstream credentials and verify cloud/registry activity.
4. Restore least-privilege scopes and trusted runner boundaries.
5. Document impact, detection gaps and prevention actions.

### Runbook C — Unauthorized production GitOps change

1. Preserve the GitOps commit, MR and Argo CD event history.
2. Assess active production health and incident severity.
3. Check data and schema compatibility. Restore an approved digest and configuration through the authorized GitOps rollback process so reconciliation uses the corrected revision.
4. Investigate GitLab token, approval and Argo CD/Kubernetes permissions.
5. Confirm sync/health recovery and perform a post-incident review.

## 8. Troubleshooting matrix

| Symptom | Check | Corrective action |
| --- | --- | --- |
| Secret detection not running | GitLab tier, templates, rules, pipeline source | Configure supported scanner and verify execution |
| Push protection not blocking | Feature availability, settings, bypass policies | Enable and negative-test in training |
| CODEOWNERS ignored | File path, syntax, group access, enforcement tier | Fix rules and validate |
| Audit event missing | Event coverage, permissions, retention | Verify support and central export |
| Unexpected repo access | Inherited membership and project shares | Remove unauthorized access |
| Protected variable exposed | Pipeline source, protected ref, runner trust | Revoke/rotate and fix scope |
| Artifact contains sensitive data | Paths, logs, reports, retention | Revoke/rotate; restrict and remove exposed copies |
| GitOps changed without approval | Token scope, branch rules, merge policy | Restrict permissions and investigate |
| Scanner flags false positive | Detection evidence and context | Triage with documented exception process |

## 9. Production acceptance checklist

- [ ] Project and group access reviewed for least privilege.
- [ ] Protected branches/tags and approval policies tested.
- [ ] CODEOWNERS enforcement verified for sensitive paths.
- [ ] Untrusted CI jobs cannot access privileged secrets.
- [ ] Token inventory, expiration and rotation defined.
- [ ] Native secret detection and push protection status documented.
- [ ] Dependency/image scanning and supply-chain controls planned or active.
- [ ] Artifact, cache and job-log retention/access reviewed.
- [ ] Audit events are collected and retained according to policy.
- [ ] Security incident playbooks cover token leaks and unauthorized changes.
- [ ] Production GitOps approvals are separate from application code approval.
- [ ] Argo CD and Kubernetes RBAC enforce independent boundaries.
- [ ] All unavailable features and compensating controls are recorded.

## 10. Knowledge checks

1. Why is a masked CI variable not a sufficient defense against malicious pipeline code?
2. Why must exposed credentials be revoked even if a Git commit is removed?
3. Which evidence links a production deployment to an approved source change?
4. How can inherited GitLab group membership undermine a project security review?
5. Why must native scanner availability be verified against the deployed GitLab tier?
6. Which controls protect production when Dev/Test/Staging/Prod share a Kubernetes cluster?

## 11. Chapter completion

**Pass:** The disposable project enforces its documented branch/review controls; the synthetic marker is blocked by the training pipeline; effective token, runner, scanner and audit configurations are inventoried; and the team can explain credential incident response and production GitOps separation.

## Official references

- [Python exclusive file creation](https://docs.python.org/3.12/library/functions.html)
- [GitLab MR pipeline eligibility](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [GitLab multiple approval rules](https://docs.gitlab.com/user/project/merge_requests/approvals/rules/)
- [GitLab CODEOWNERS sections](https://docs.gitlab.com/user/project/codeowners/reference/)
- [GitLab overlapping protection rules](https://docs.gitlab.com/user/project/repository/branches/protection_rules/)
- [Pipeline secret detection](https://docs.gitlab.com/user/application_security/secret_detection/pipeline/)
- [Secret push protection](https://docs.gitlab.com/user/application_security/secret_detection/secret_push_protection/)
- [Audit events and retention](https://docs.gitlab.com/user/compliance/audit_events/)
- [Audit event types](https://docs.gitlab.com/user/compliance/audit_event_types/)
- [Audit event streaming](https://docs.gitlab.com/user/compliance/audit_event_streaming/)
- [CI job token lifecycle](https://docs.gitlab.com/ci/jobs/ci_job_token/)
- [CI/CD variables](https://docs.gitlab.com/ci/variables/)
- [Runner registration migration](https://docs.gitlab.com/ci/runners/new_creation_workflow/)
- [Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [Approval tiers](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [Dependency scanning](https://docs.gitlab.com/user/application_security/dependency_scanning/)
- [Container scanning](https://docs.gitlab.com/user/application_security/container_scanning/)
- [Branches API](https://docs.gitlab.com/api/branches/)
- [Protected branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [Secret detection overview](https://docs.gitlab.com/user/application_security/secret_detection/)

---

[← Previous · 008](008-gitlab-merge-request-workflows-branching-strategies-release-governance.md) · [GitOps index](../README.md) · [Next · 010 →](010-gitlab-repository-administration-security-governance-capstone.md)
