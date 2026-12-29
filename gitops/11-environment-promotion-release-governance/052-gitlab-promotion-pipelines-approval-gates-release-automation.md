# Chapter 052 — GitLab Promotion Pipelines, Approval Gates and Release Automation

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 11:** Environment Promotion and Release Governance  
**Chapter:** 052 / 100  
**Audience:** Platform Engineers, DevSecOps, SREs and Release Managers

> **Safety:** Use a disposable GitLab project, registry and staging Kubernetes cluster for labs. Example tokens, URLs and image digests are placeholders. Never give a CI runner direct production cluster-admin credentials or allow an automated job to bypass protected production branch approvals.

## 1. Learning objectives

By the end of this chapter, you can:

1. Design a pipeline that builds an artifact once and promotes its immutable digest.
2. Separate application-source pipelines from GitOps configuration changes.
3. Create promotion merge requests using scoped GitLab API credentials.
4. Enforce protected environments, branches, CODEOWNERS and approval rules.
5. Validate deployment state after Argo CD reconciliation.
6. Implement idempotency, concurrency controls and safe retries.
7. Troubleshoot common CI, approval, Git and Argo CD failures.
8. Demonstrate rollback and audit evidence in a staging release exercise.

## 2. Enterprise release workflow

Continue the four gates from [Chapter 051](051-environment-promotion-architecture-release-governance.md). The application pipeline builds, signs and verifies one image. A bot proposes a Dev change in the GitOps repository. After each approved deployment, the release owner verifies the deployed revision, artifact and workload evidence before proposing the next overlay.

| Proposal | Required input |
| --- | --- |
| Dev | Signed build record and passing artifact policy |
| Test | Dev deployment and smoke test for that digest |
| Staging | Test deployment and integration results for that digest |
| Production simulation | Staging SLO evidence, rollback plan, window and independent approvals |

The CI system proposes changes; GitOps defines desired state; Argo CD reconciles it. **Do not equate a successful pipeline with a successful Kubernetes rollout.** Promotion success requires verifying the intended revision and actual running digest.

## 3. Prerequisites and version-sensitive controls

- GitLab repository with protected default branch and merge-request approvals.
- Separate GitOps repository or protected environment paths.
- A container registry with immutable digest access.
- Argo CD staging Application and restrictive AppProject.
- Approved runner images with pinned versions and no privileged Docker socket by default.
- Scoped GitOps project credential authorized to create MRs. The documented CI job token permissions for the merge requests API cover list and get operations. Do not assume POST is permitted.
- Optional GitLab protected environments and deployment approvals, depending on edition/tier.
- Bash, Python 3.10+, PyYAML, `kubectl`, `argocd`, `jq` and `git` for local validation.

GitLab features and API permissions vary by version, tier and token type. Confirm supported protected-environment deployment approvals and API access in your installation before relying on them.

## 4. Recommended repositories

```text
demo-web-source/
  .gitlab-ci.yml
  Dockerfile
  ci/
    build.sh
    verify.sh
    propose-dev.sh
    validate-release.py
    open-staging-mr.py
  tests/

gitops-config/
  CODEOWNERS
  apps/demo-web/base/
  apps/demo-web/overlays/
    dev/kustomization.yaml
    test/kustomization.yaml
    staging/kustomization.yaml
    prod/kustomization.yaml
  argocd/
    dev-app.yaml
    test-app.yaml
    staging-app.yaml
    prod-app.yaml
  policies/
    check-render.py
```

Use immutable image digests in overlays, and store non-sensitive release metadata such as source commit, registry digest, CI pipeline URL and change ticket.

## 5. Promotion state machine

| State | Entry condition | Next step | Failure handling |
| --- | --- | --- | --- |
| Built | CI published immutable image | Verify artifact | Stop on build error |
| Verified | Tests, scan, signature/provenance pass | Propose Dev MR | Block on policy failure |
| Proposed | GitOps MR opened | Review and approve | Leave MR open for correction |
| Approved | Required checks and reviewers passed | Merge protected branch | Block unauthorized merge |
| Reconciled | Argo CD synced expected Git revision | Check health and digest | Diagnose sync failure |
| Validated | Smoke/SLO checks pass | Propose next environment | Hold on regression |
| Released | Production approval and validation pass | Archive evidence | Monitor and close |
| Revert merged | Reviewed rollback approved and merged | Reconcile and verify the restored digest | Escalate if rollback fails |

Never automatically promote to the next environment solely because an earlier CI job completed. The previous environment must have verifiable deployment and health evidence.

## 6. Example GitLab CI pipeline

This source-repository skeleton automates the first proposal only. Implement and review the builder, verifier and Dev proposal scripts before running. Use trusted runner images pinned by digest in place of the illustrative tags. The GitOps repository needs its own required MR validation pipeline.

```yaml
stages: [test, build, verify, propose]

.release_only:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'

unit_test:
  stage: test
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
  interruptible: true
  image: python:3.12-slim
  script:
    - python -m pip install -r requirements.txt
    - python -m pytest -q

build_image:
  extends: .release_only
  stage: build
  image: registry.example.internal/ci/secure-builder:PINNED_VERSION
  script:
    - ./ci/build.sh release.json
    - python ci/validate-release.py release.json "$CI_COMMIT_SHA" "$CI_PIPELINE_ID"
  artifacts:
    paths: [release.json]
    expire_in: 7 days

verify_image:
  extends: .release_only
  stage: verify
  image: registry.example.internal/ci/security-tools:PINNED_VERSION
  needs:
    - job: build_image
      artifacts: true
  script:
    - python ci/validate-release.py release.json "$CI_COMMIT_SHA" "$CI_PIPELINE_ID"
    - ./ci/verify.sh release.json
  artifacts:
    paths: [verification.json]
    expire_in: 7 days

propose_dev:
  extends: .release_only
  stage: propose
  interruptible: false
  image: registry.example.internal/ci/gitlab-client:PINNED_VERSION
  needs:
    - job: build_image
      artifacts: true
    - job: verify_image
      artifacts: true
  resource_group: demo-web-dev
  script:
    - python ci/validate-release.py release.json "$CI_COMMIT_SHA" "$CI_PIPELINE_ID"
    - ./ci/propose-dev.sh release.json verification.json
```

The build waits for the test stage. All three release jobs use the same protected default-branch push condition. The verifier must check the exact repository and digest, signature, SBOM, scan and provenance, then emit authenticated evidence bound to the build commit, pipeline ID and digest. The proposer must verify that binding again. A retried build could otherwise supply a different artifact than the one verified.

Use isolated runners without a privileged Docker socket. Restrict credentials to the protected jobs that need them. Keep MR and fork pipelines unprivileged. Never source artifacts as shell code or include secrets in artifacts. Store signed release records and gate evidence in a protected durable system beyond the rollback window. The seven-day job artifact is temporary transport. Later gates retrieve the original build record, never substitute their own pipeline ID or rebuild the candidate.

Use CI Lint on the installed GitLab version. Simulate MR, fork, tag, unprotected branch, scheduled and protected default-branch push cases. Only the last should include the release jobs. MR pipelines should include the unprivileged test job. Some excluded sources may produce no pipeline. A failed test or verifier must prevent proposal.

## 7. Release metadata contract

The example `release.json` contains synthetic data for local tests. Keep environment-specific reviews and change tickets in separate gate records keyed by the original build and target.

```json
{
  "application": "demo-web",
  "sourceCommit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "image": "registry.example.internal/demo/web",
  "digest": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "buildPipeline": "123"
}
```

Save as `ci/validate-release.py`. This lab uses 40-character Git commit IDs and a numeric pipeline ID encoded as a string. The caller supplies independent expected identifiers.

```python
import json
import re
import sys
from pathlib import Path

def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SystemExit("Duplicate release field")
    return result

if len(sys.argv) != 4:
    raise SystemExit("Supply record path, build commit and pipeline ID")
path, sha, pipeline = sys.argv[1:]
record = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
fields = {"application", "sourceCommit", "image", "digest", "buildPipeline"}
if not isinstance(record, dict) or set(record) != fields:
    raise SystemExit("Unexpected release fields")
if not all(isinstance(v, str) for v in record.values()):
    raise SystemExit("Expected strings")
if not (record["application"] == "demo-web"
        and record["image"] == "registry.example.internal/demo/web"
        and re.fullmatch(r"sha256:[0-9a-f]{64}", record["digest"])
        and re.fullmatch(r"[0-9a-f]{40}", sha) and sha != "0" * 40
        and re.fullmatch(r"[1-9][0-9]*", pipeline)
        and record["sourceCommit"] == sha and record["buildPipeline"] == pipeline):
    raise SystemExit("Release identity mismatch")
print("Release format and build identifiers match")
```

A valid record can still describe an unpublished or unsigned image. Verify its provenance independently. Bind the environment proposal to the expected GitOps base commit, overlay path, approved digest, source project, completed prior gate and release order.

## 8. Create a promotion merge request via GitLab API

This staging example covers the final API step only. Keep it separate from the Dev job. Use a dedicated test GitOps project and inject a narrowly scoped project access token from the protected runner's secret manager. The identity must be permitted to create proposal branches and MRs while being unable to merge, approve its own change, push to main or deploy. Review the fixed HTTPS host and numeric GitOps project ID in trusted code. Never accept a destination URL from the release artifact.

Before calling the example, the trusted staging orchestrator must perform these steps.

1. Validate the original record and signature. Require passing Dev and Test evidence for the same digest. Confirm this release is still eligible in the release ledger.
2. Fetch current protected `main` and record its SHA. Create `promote/staging/demo-web-<buildPipeline>` from that commit in the GitOps project. Use one source project for this naming convention.
3. Change only the staging overlay digest using a structured YAML editor. Render and compare all four environments. Require a one-file diff and authenticated release evidence.
4. Commit and push the proposal branch without force using approved Git authentication. Record the reviewed proposal SHA. On retry verify the existing branch and commit against the stored evidence. Never silently repoint a branch.
5. Supply the original build pipeline ID, expected main SHA and expected proposal SHA to `ci/open-staging-mr.py`. Retain the release ledger after branch cleanup.

```python
import json
import os
import re
import sys
from http.client import HTTPSConnection
from urllib.parse import quote, urlencode

HOST = "gitlab.example.internal"
PROJECT = 1234

def require(ok, reason):
    if not ok:
        raise SystemExit(reason)

def unique_response(pairs):
    fields = dict(pairs)
    require(len(fields) == len(pairs), "Duplicate GitLab response field")
    return fields

def api(method, path, payload=None):
    conn = HTTPSConnection(HOST, timeout=15)
    headers = {"PRIVATE-TOKEN": os.environ["GITLAB_TOKEN"],
               "Content-Type": "application/json"}
    try:
        body = None if payload is None else json.dumps(payload)
        conn.request(method, f"/api/v4/projects/{PROJECT}/" + path, body, headers)
        response = conn.getresponse()
        expected = 201 if method == "POST" else 200
        require(response.status == expected, f"GitLab HTTP {response.status}, reconcile before retry")
        return json.loads(response.read(), object_pairs_hook=unique_response)
    finally:
        conn.close()

def propose(pipeline, base, head):
    require(re.fullmatch(r"[1-9][0-9]*", pipeline), "Invalid pipeline")
    require(base != head and all(re.fullmatch(r"[0-9a-f]{40}", value)
            and value != "0" * 40 for value in (base, head)), "Invalid commit pair")
    branch = "promote/staging/demo-web-" + pipeline
    for ref, expected in (("main", base), (branch, head)):
        info = api("GET", "repository/branches/" + quote(ref, safe=""))
        require(info["commit"]["id"] == expected, "Branch moved")
    query = urlencode(dict(state="all", scope="all", source_branch=branch,
                           target_branch="main", per_page=2))
    matches = api("GET", "merge_requests?" + query)
    require(isinstance(matches, list) and len(matches) <= 1, "Ambiguous MR history")
    if matches:
        mr = matches[0]
    else:
        mr = api("POST", "merge_requests",
                 dict(source_branch=branch, target_branch="main",
                      title="Promote demo-web to staging, build " + pipeline,
                      remove_source_branch=True))
    require(type(mr) is dict and type(mr.get("source_project_id")) is int
            and type(mr.get("target_project_id")) is int, "Invalid project IDs")
    require(mr["source_project_id"] == mr["target_project_id"] == PROJECT
            and mr["source_branch"] == branch and mr["target_branch"] == "main"
            and mr["state"] == "opened" and mr.get("sha") == head
            and type(mr["iid"]) is int and mr["iid"] > 0, "Review MR state or revision")
    # A concurrent merge or force update can invalidate the earlier snapshot.
    for ref, expected in (("main", base), (branch, head)):
        current = api("GET", "repository/branches/" + quote(ref, safe=""))
        require(current["commit"]["id"] == expected, "Branch moved during proposal")
    print("Staging proposal IID", mr["iid"])

if __name__ == "__main__":
    require(len(sys.argv) == 4, "Supply build pipeline ID, GitOps base and proposal SHA")
    propose(*sys.argv[1:])
```

The client rejects duplicate response keys and requires integer project IDs. Python otherwise accepts the last duplicate field and compares an integer equal to a float of the same value. The client checks both branch tips before and after the proposal. It cannot atomically lock either branch or guarantee exactly-once creation. It stops on ambiguous, closed or merged records, mismatched commits, redirects and unexpected responses. If GitLab has not populated the MR SHA yet, inspect the existing record after a bounded delay. A timeout after POST can mean the MR already exists. Reconcile by branch, project, IID and recorded commit before any retry. After branch removal consult the ledger first. Never recreate a completed release automatically.

## 9. Protected branches, CODEOWNERS and approvals

Use the GitOps repository's root `CODEOWNERS` file from Chapter 051. In the separate source repository protect its own CI and release scripts too.

```text
[CI owners]
/.gitlab-ci.yml @platform/ci-admins
/ci/ @platform/ci-admins
/CODEOWNERS @platform/ci-admins

[Security]
/.gitlab-ci.yml @security/reviewers
/ci/ @security/reviewers
/CODEOWNERS @security/reviewers
```

Protect the default branches, explicitly set direct push access to **No one**, restrict merges and enforce Code Owner approvals where supported. Verify disjoint reviewer groups and prevent author or committer self-approval. Recheck approvals after source changes and review overlapping rules. Two names on one line do not require both people to approve.

The protected GitOps MR controls desired state. A protected GitLab deployment environment controls a job targeting that environment. The proposal job above does not declare an environment and has no deployment gate. Where GitLab deployment approvals are configured, an approved deployment job still needs to be run. An independent Argo CD auto-sync can deploy a merged change without waiting for that job. This lab uses manual Argo CD sync and separate deployment authorization. Test the effective path end to end.

## 10. Promotion concurrency and retry design

Use GitLab `resource_group` for promotion proposal jobs that target the same environment. This serializes those jobs within the relevant project; it does **not** serialize independent Argo CD reconciliations or jobs in other projects.

The final branch reads can detect movement during the API call. They cannot lock either branch. If they fail after creation, inspect the existing MR and block its merge until reviewed. The group lock ends when the job finishes. Require a protected merge-time check tied to the latest source and target commits. Use a tested merge train or coordinated release controller where available. A successful branch comparison during proposal cannot close the race at merge time.

Additional safeguards include the following.

- Reject stale base commits and invalidate approvals when the proposed SHA changes.
- Ensure a candidate release is still the intended next release.
- Prevent an older retry from overwriting a newer approved digest.
- Avoid mixing infrastructure and application promotions in one unreviewable MR.
- Add a release lock or policy check at the GitOps merge boundary if multiple pipelines target the same environment.

For 401 or 403 stop and verify identity and permissions. Investigate validation failures before retrying. For 429 respect the retry delay. Retry transient reads with bounded backoff and jitter. Reconcile uncertain writes before retrying them. Never force-push to resolve a release conflict.

## 11. Hands-on lab A — Build and verify an immutable release

Use the section 7 fixture for an offline format check.

```bash
python ci/validate-release.py release.json aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 123
```

Change one field at a time. Require rejection for a different source commit, pipeline ID or registry, an invalid digest, duplicate keys or unexpected fields. Then restore the fixture. For a live trial, publish a real image once from the protected build, verify it and retain authenticated evidence. Replace the synthetic inputs with the independently approved build identifiers. Never log tokens or the entire job environment.

## 12. Hands-on lab B — Staging promotion MR

Complete the Dev and Test gates in [Chapter 051](051-environment-promotion-architecture-release-governance.md) first. Verify the two successful deployments use the original digest. Follow section 8 to prepare the staging proposal and run the API step only on the approved disposable project.

```bash
set -eu -o pipefail
python ci/open-staging-mr.py "$BUILD_PIPELINE_ID" "$GITOPS_BASE_SHA" "$PROPOSAL_SHA"
```

Require approval of the final MR head and a passing pipeline for the current target. Record the merged GitOps SHA separately. In the clean GitOps checkout run the Chapter 051 section 10 workflow for `staging` using that merged SHA and the original digest. Verify the desired revision, last successful applied revision, ready replicas, runtime image identity, Service endpoints and HTTP evidence. Do not advance on a cached success, missing evidence or another branch change.

## 13. Hands-on lab C — Production approval denial test

Use an isolated GitLab simulation with no production connection. With dedicated non-administrator identities verify that direct pushes, merges without independent approvals and bot self-approval are blocked. Test unauthorized execution of a protected deployment job only if one actually exists. Otherwise record that mechanism as inapplicable and verify manual sync authorization independently. Use the [Chapter 051](051-environment-promotion-architecture-release-governance.md) section 13 permission probes without initiating an unauthorized sync.

Require explicit denial evidence for each applicable action. Transport failures and nonexistent targets are inconclusive. Stop immediately if a prohibited change succeeds, preserve the evidence and invoke the recovery procedure.

## 14. Hands-on lab D — Retry and race-condition exercise

Simulate two staging promotions, release A and release B, both based on the same GitOps HEAD.

1. Open A's promotion MR.
2. Open B's promotion MR.
3. Merge B first after review.
4. Attempt to complete A with stale assumptions.
5. Verify the system detects a conflict or rejects an outdated release.
6. Verify that rebasing A alone cannot restore its eligibility. Require a new release decision, evidence and approval if the older digest is intentionally needed.

The following offline model uses a temporary local repository. It demonstrates why checking only branch freshness is insufficient. The two numbers represent a trusted per-environment release sequence, independent of GitLab job IDs. A real implementation must enforce both checks atomically with the protected merge or under a shared lock.

```bash
set -eu -o pipefail
(
  sandbox=$(mktemp -d)
  cd "$sandbox"
  git init -q -b main
  git config user.name "Release lab"
  git config user.email "lab@example.invalid"
  git commit -qm baseline --allow-empty
  base=$(git rev-parse HEAD)
  git branch proposal-a "$base"
  git switch -q -c proposal-b "$base"
  git commit -qm "Approved release B" --allow-empty
  git switch -q main
  git merge -q --ff-only proposal-b
  current=$(git rev-parse HEAD)
  last_approved=2
  eligible() { [[ "$1" == "$current" && "$2" -gt "$last_approved" ]]; }
  if eligible "$base" 1; then exit 1; fi
  if eligible "$current" 1; then exit 1; fi
  eligible "$current" 3
  printf 'Stale and reordered candidates blocked. Disposable repository: %s\n' "$sandbox"
)
```

Remove the disposable repository after inspection. This model does not exercise GitLab merge enforcement.

**Pass:** an old retry cannot silently overwrite a newer approved digest.

## 15. Hands-on lab E — Rollback and release evidence

Use two independently approved reversible training releases and simulate an SLO alert in the isolated production simulation. Freeze promotion. Confirm schema compatibility and the availability of the previous artifact. Follow [Chapter 051](051-environment-promotion-architecture-release-governance.md) section 12 to revert only the affected overlay through an approved MR. Deploy the **new revert commit** with the **previous digest** using the same reviewed sync procedure.

Measure time to detection, mitigation and sustained recovery. Confirm the other three renders remained unchanged. A revert cannot undo database migrations, external side effects or rotated secrets. If the old binary is incompatible, use the reviewed forward-recovery plan.

## 16. Release evidence and post-deployment verification

Record:

```text
Release ID and target environment:
Prior gate evidence and release order:
GitOps base and approved proposal SHAs:
Source commit:
CI pipeline ID:
Image registry and digest:
SBOM / signature / scan outcome:
Promotion MR URL and reviewers:
GitOps merge commit:
Argo CD Application and deployed revision:
Observed running image digest:
Smoke test / SLO outcome:
Deployment time and recovery objective:
Rollback commit:
Change ticket:
Evidence links (redacted):
```

A successful `argocd app wait --health` is necessary but insufficient by itself. Compare expected and actual revision, verify workload image digests and run application-level tests.

## 17. Troubleshooting matrix — ten failures

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Promotion API returns 401/403 | Token scope or protected resource | Verify identity and project permissions |
| 2 | MR creation returns 409 | Duplicate branch/MR | Reconcile state and verify source SHA before reuse |
| 3 | MR cannot merge | Approval or pipeline policy | Resolve required gates; do not bypass |
| 4 | CODEOWNERS not enforced | Approval settings/tier misconfigured | Configure and test enforcement |
| 5 | Old digest overwrites new | Stale branch/race condition | Add HEAD check and release ordering |
| 6 | Argo CD remains OutOfSync | Manual sync or render error | Inspect Application and sync policy |
| 7 | Deployment is Synced but unhealthy | Readiness, image, admission, resource failure | Investigate Kubernetes events/logs |
| 8 | Artifact digest unavailable | Registry publish/retention issue | Restore verified artifact, block promotion |
| 9 | CI job passes but production never deploys | Approval boundary or Argo CD issue | Trace Git revision and reconciliation |
| 10 | Rollback restores image but not service | Stateful/schema incompatibility | Follow data migration recovery plan |

## 18. Production runbook — approved promotion

**Preflight:** confirm immutable digest, verified signature/SBOM, staging tests, change window, production approvers, expected Git revision and rollback plan.

**Execute:** create the promotion MR, pass render/policy checks, obtain approvals, merge the protected branch and allow the approved Argo CD sync path to reconcile.

**Validate:** verify target revision, observed digest, Kubernetes rollout, smoke tests, latency/errors and audit records. Record release completion only after deployment validation.

## 19. Production runbook — failed release automation

Use the verified [Chapter 051](051-environment-promotion-architecture-release-governance.md) session for the affected lab target. Inspect only approved evidence in a private terminal.

```bash
case "$app" in demo-dev|demo-test|demo-staging|demo-prod) ;; *) exit 1 ;; esac
lab_argo app get "$app" --app-namespace argocd --refresh
lab_argo app history "$app" --app-namespace argocd
lab_kube -n "$app" get deploy,pods,events
```

1. Identify whether failure occurred in build, registry, GitLab API, MR policy, Git merge, Argo CD reconciliation or Kubernetes rollout.
2. Pause additional promotions to the affected environment.
3. Preserve pipeline, MR, Git commit and Argo CD operation evidence.
4. Fix the specific dependency or revert desired state through reviewed Git.
5. Validate the restored revision, running digest and service-level health.
6. Document detection gap, root cause and prevention owner.

Never temporarily grant cluster-admin to the CI runner as a workaround.

## 20. Rollback and cleanup

Use a reviewed Git revert to restore a previously verified digest. Re-check database and API compatibility before reverting stateful changes. If an emergency manual change is required, record the exception and reconcile Git to the final desired state.

Delete only lab-created promotion branches, disposable Applications and temporary CI identities after confirming no other team depends on them. Preserve redacted release evidence under the approved retention policy.

## 21. Acceptance criteria

- [ ] Build-once/promote-by-digest workflow implemented.
- [ ] Pipeline does not expose credentials in artifacts or logs.
- [ ] Promotion job creates a reviewed GitOps MR, not a direct Kubernetes deployment.
- [ ] Protected branch and CODEOWNERS approvals are tested.
- [ ] Production approval cannot be bypassed by release automation.
- [ ] Environment concurrency and stale-release handling are tested.
- [ ] All four gates use the same independently approved digest.
- [ ] Argo CD revision, workload digest and health are validated.
- [ ] Unauthorized promotion tests are denied and audited.
- [ ] Failed deployment rollback is measured and documented.
- [ ] Stateful rollback limitations and release owners are recorded.
- [ ] End-to-end audit evidence is retained without secrets.

Record each control as PASS, FAIL or NOT TESTED with its execution mode and redacted evidence. Local simulation cannot certify GitLab enforcement or workload recovery.

## 22. Knowledge check

1. Why is a GitLab pipeline success not sufficient to declare a release complete?
2. How can auto-sync bypass an intended GitLab deployment approval gate?
3. What prevents a retry from overwriting a newer release?
4. Why should promotion metadata exclude secrets?
5. How do protected branches and CODEOWNERS work together?
6. Which GitLab API errors are safe to retry?
7. How do you verify the deployed image is the approved artifact?
8. What does Git revert fail to recover for stateful applications?

## 23. References

- [Python JSON decoding and duplicate names](https://docs.python.org/3.12/library/json.html)

- [GitLab CI/CD YAML](https://docs.gitlab.com/ci/yaml/)
- [GitLab CI/CD Resource Groups](https://docs.gitlab.com/ci/resource_groups/)
- [GitLab Merge Requests API](https://docs.gitlab.com/api/merge_requests/)
- [GitLab Protected Branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [GitLab Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [GitLab Merge Request Approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD Sync Options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [GitLab CI job token permissions](https://docs.gitlab.com/ci/jobs/ci_job_token/)
- [Deployment approvals](https://docs.gitlab.com/ci/environments/deployment_approvals/)
- [Code Owners syntax](https://docs.gitlab.com/user/project/codeowners/reference/)
- [GitLab Branches API](https://docs.gitlab.com/api/branches/)

---

[← Previous · 051](051-environment-promotion-architecture-release-governance.md) · [GitOps index](../README.md) · [Next · 053 →](053-production-change-windows-release-evidence-compliance-automation.md)
