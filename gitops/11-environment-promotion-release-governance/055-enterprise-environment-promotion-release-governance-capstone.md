# Chapter 055 — Enterprise Environment Promotion and Release Governance Capstone

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 11:** Environment Promotion and Release Governance  
**Chapter:** 055 / 100 — Part 11 Capstone  
**Audience:** Platform Engineers, SREs, DevSecOps, Release Managers, Security and Compliance Teams

> **Lab safety:** Use dedicated development, staging and production-*simulation* clusters or namespaces. No exercise authorizes modifying live production workloads, deleting customer data, bypassing approval policy or storing tokens in Git. The sample change windows and registry names are illustrative.

## 1. Capstone mission

Design and validate an auditable, recoverable enterprise release process from source commit to production-simulation deployment.

This capstone combines:

- [Chapter 051](051-environment-promotion-architecture-release-governance.md) — Environment promotion architecture, immutable digests and GitOps separation.
- [Chapter 052](052-gitlab-promotion-pipelines-approval-gates-release-automation.md) — GitLab pipelines, merge-request approval gates and release automation.
- [Chapter 053](053-production-change-windows-release-evidence-compliance-automation.md) — Production change windows, release evidence and compliance controls.
- [Chapter 054](054-gitops-release-rollback-disaster-recovery-deployment-safety-controls.md) — Safe rollback, stateful compatibility and disaster recovery.

**Completion criterion:** Demonstrate that the same approved artifact is promoted through each environment, unauthorized deployments are denied, evidence proves what actually ran, and a failed release can be recovered within a measured objective.

## 2. Reference architecture

Build and verify one image. Open a separate protected GitOps merge request (MR) for each gate in order. Retain evidence for each actual deployment before proposing the next.

| Gate | Overlay | Application, Project and namespace | Replicas | Evidence needed to advance |
| --- | --- | --- | ---: | --- |
| Dev | dev | demo-dev | 1 | Provenance and smoke tests |
| Test | test | demo-test | 1 | Integration and functional tests |
| Staging | staging | demo-staging | 2 | Performance, recovery and security checks |
| GitLab environment `prod-sim` | prod | demo-prod | 3 | Independent approvals, window, freeze and service checks |

All four Applications use manual sync in this lab. The name `prod` refers exclusively to the disposable simulation.

**Trust boundaries:** GitLab permissions govern proposed desired state, Argo CD governs reconciliation, Kubernetes RBAC/admission independently govern live writes, and the secret manager controls sensitive credentials. A GitLab deployment approval does not automatically block Argo CD auto-sync after a Git merge; enforce approvals at the **effective deployment boundary**.

## 3. Lab topology and prerequisites

| Component | Lab requirement |
| --- | --- |
| GitLab | Disposable source and GitOps projects |
| Registry | Approved test registry with immutable digest retrieval |
| Kubernetes | Four isolated namespaces on one disposable in-cluster Argo CD target |
| Argo CD | Test installation with separate AppProjects |
| Identity | Developer, release approver, security reviewer and release bot test identities |
| CI runners | Isolated, pinned runner images and scoped credentials |
| Monitoring | Deployment health, logs, smoke tests and basic latency/error metrics |
| Audit | GitLab events, Argo CD operations, Kubernetes audit and redacted evidence store |
| Data | Stateless demo service plus stateful migration tabletop |

Use the verified Bash helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) and confirm the server, cluster identity and Application destinations independently before proceeding. Use Bash, jq, Python with PyYAML, kubectl and the CLI versions from Chapter 051.

~~~bash
set -eu -o pipefail
lab_argo version --client
lab_kube -n argocd get appprojects,applications
~~~

Record environment ownership, Argo CD version, branch protection, image registry and recovery contacts. Never export Kubernetes Secrets or full credential-bearing kubeconfigs as evidence.

## 4. Suggested repository layout

~~~text
source/                         # source project root
├── .gitlab-ci.yml
├── Dockerfile
├── requirements.txt
├── app/
├── tests/
└── ci/                         # Chapter 052 scripts

gitops/                         # separate GitOps project root
├── CODEOWNERS
├── .gitlab-ci.yml
├── apps/demo-web/
│   ├── base/
│   └── overlays/               # dev, test, staging, prod
├── argocd/
├── changes/
├── policies/check-render.py
└── runbooks/demo-web-rollback.md
~~~

Run each command from its own project root. Store redacted evidence outside both worktrees.

Separate application build privileges from production GitOps write privileges. All credentials must come from approved secret delivery; release metadata and CI artifacts must be non-sensitive.

## 5. Phase 1 — Establish artifact identity

Build once, test, scan, generate an SBOM and record the immutable registry digest.

~~~text
Release ID:
Source commit SHA:
CI pipeline URL:
Container registry:
Image digest: sha256:<64 lowercase hex characters>
SBOM reference:
Signature/provenance verification:
Security policy result:
Release owner:
~~~

A mutable tag is insufficient evidence. Use an immutable digest in each environment overlay. If image signing is enforced, verify the signature and identity against the approved trust policy before promotion.

### Artifact acceptance

- The digest resolves to the expected image.
- The source commit and pipeline are traceable.
- Security checks meet the organization's release policy.
- No production secret was included in the image, pipeline output or release record.

## 6. Phase 2 — Build environment overlays

Copy the Chapter 051 base Deployment, Service, base kustomization and `policies/check-render.py`. Save these examples in `apps/demo-web/overlays/<gate>/kustomization.yaml` for staging and prod respectively. Derive dev and test from staging by changing the namespace and setting count to 1.

~~~yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../../base
namespace: demo-staging
replicas:
  - name: demo-web
    count: 2
images:
  - name: registry.example.internal/demo/web
    digest: sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
~~~

~~~yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../../base
namespace: demo-prod
replicas:
  - name: demo-web
    count: 3
images:
  - name: registry.example.internal/demo/web
    digest: sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
~~~

Use this synthetic digest only in an isolated offline fixture representing the final state after all four promotions. Never merge all four changes together. During a real lab check only the gate being promoted against its independently verified digest.

~~~bash
set -eu -o pipefail
fixture=sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
for env in dev test staging prod; do
  python policies/check-render.py "$env" "$fixture"
done
~~~

Expect four successful renders. Change one digest or replica count and require a nonzero exit for that gate. Restore the fixture afterward.

## 7. Phase 3 — Configure release governance

Apply these controls to the disposable GitLab project:

1. Protect the GitOps default branch.
2. Configure CODEOWNERS for staging and prod-sim overlays.
3. Require independent approval for prod-sim changes.
4. Prevent the release bot from directly pushing or approving its own MR.
5. Require passing manifest render, policy, artifact and release-record checks.
6. Define an authorized production-simulation change window.
7. Establish an explicit emergency exception path.
8. Protect Argo CD Projects, Applications and cluster credentials.

Place CODEOWNERS at the GitOps project root. GitLab evaluates sections independently. Listing two groups on one rule allows either group to satisfy it.

~~~text
[Environment owners]
/apps/demo-web/overlays/dev/       @platform/dev-owners
/apps/demo-web/overlays/test/      @platform/test-owners
/apps/demo-web/overlays/staging/   @platform/release-owners
/apps/demo-web/overlays/prod/      @platform/prod-approvers
/apps/demo-web/base/               @platform/prod-approvers

[Platform]
/argocd/                           @platform/argocd-admins
/CODEOWNERS                         @platform/argocd-admins
/.gitlab-ci.yml                     @platform/argocd-admins
/ci/                                @platform/argocd-admins

[Security]
/apps/demo-web/overlays/prod/      @security/reviewers
/apps/demo-web/base/               @security/reviewers
/argocd/                           @security/reviewers
/CODEOWNERS                         @security/reviewers
/.gitlab-ci.yml                     @security/reviewers
/ci/                                @security/reviewers
/changes/                           @security/reviewers
/runbooks/                          @security/reviewers
/policies/                          @security/reviewers
~~~

Enable required Code Owner approvals on protected main, deny direct pushes and force pushes, and invalidate approvals after changes. Require distinct eligible humans across release and security reviews, exclude authors, committers and bots, and test overlapping membership. Protect source CI and its scripts separately. If the installed tier cannot enforce the rules, record the gate as blocked until an equivalent independent control is demonstrated.

## 8. Phase 4 — Change record and window policy

Save this historical offline fixture as `approval.json` outside Git. It follows Chapter 053. Run that chapter’s evaluator against a separately derived release candidate. Test the opening instant, expiry, freeze and mismatched Git revision. Current-time validation must reject this expired example.

~~~json
{
  "release": {
    "changeId": "CHG-055",
    "classification": "normal",
    "environment": "prod-sim",
    "application": "demo-prod",
    "namespace": "demo-prod",
    "workload": "demo-web",
    "sourceCommit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "gitopsCommit": "cccccccccccccccccccccccccccccccccccccccc",
    "image": "registry.example.internal/demo/web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "previousDigest": "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
    "runbook": "runbooks/demo-web-rollback.md"
  },
  "startsAt": "2026-10-20T22:00:00Z",
  "endsAt": "2026-10-20T23:00:00Z",
  "approvedAt": "2026-10-20T21:00:00Z",
  "expiresAt": "2026-10-20T22:50:00Z",
  "approved": true,
  "independentReview": true,
  "operatorAuthorized": true,
  "artifactVerified": true,
  "stagingPassed": true,
  "recoveryReady": true,
  "freeze": false,
  "incident": false
}
~~~

Keep the reviewed MR head with the proposal. Bind the final merged GitOps revision externally after merge and reapprove scope changes. A trusted release service must retrieve authentic approval and freeze state, check UTC time and authorize the exact action immediately before sync. A file supplied by the requester cannot grant permission. For auto-sync designs, protect the merge and enforce restrictions at reconciliation too if execution must stay inside the window.

## 9. Phase 5 — CI/CD promotion pipeline

Use the source project skeleton from [Chapter 052](052-gitlab-promotion-pipelines-approval-gates-release-automation.md). Supply the reviewed scripts, pin every job image by verified digest and lint the expanded pipeline on the target GitLab instance before enabling credentials.

~~~yaml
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
~~~

Only protected default-branch push pipelines may build, verify and propose Dev. Keep MR tests credential-free and isolate runners. Bind verification evidence to the build pipeline, source SHA and digest before opening a proposal. Reject expired, missing or conflicting records. Keep tokens out of artifacts. Each subsequent MR needs fresh evidence from the previous gate and a fresh target head check at merge. Never give the proposal bot sync or merge privileges.

## 10. Phase 6 — Promote dev to staging

1. Merge the reviewed source change.
2. Run CI and verify the immutable digest.
3. Create a GitOps MR updating the dev overlay.
4. Validate dev deployment and smoke tests.
5. Promote the same digest through Test and retain passing integration results.
6. Propose Staging only after Test passes. Obtain required staging approval.
7. Use [Chapter 051](051-environment-promotion-architecture-release-governance.md) section 10 for each gate in a fresh session. Verify the merged revision, target identity and exact diff before the authorized revision-specific sync. Exit code 42 means differences only with the example’s configured diff flag. Stop on errors. A clean diff requires verification of the existing deployment.
8. Record compared and successfully applied revisions separately. Require a successful operation for a claimed new deployment.

**Pass** when Staging is Synced and Healthy, the intended artifact is serving traffic and all earlier evidence matches the build.

## 11. Phase 7 — Promote staging to production simulation

1. Verify staging integration, performance and security evidence.
2. Create a production-simulation promotion MR using the identical digest.
3. Require independent approvers and valid change window.
4. Confirm no active release freeze.
5. Merge through the protected branch only when the effective gate passes.
6. Reconcile through the approved Argo CD sync mechanism.
7. Validate rollout, application smoke tests and SLOs.
8. Archive redacted release evidence.

Use [Chapter 053](053-production-change-windows-release-evidence-compliance-automation.md) sections 10–13 for the protected deployment and evidence checks. Only the authorized deployment service may initiate the reviewed sync. Stop on stale approvals, concurrent changes, uncertain operation results or unavailable policy data.

After a successful operation, check the Deployment snapshot using the independently verified release digest. Run in the verified lab session.

~~~bash
set -eu -o pipefail
: "${digest:?Set the approved release digest}"
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || exit 1
lab_kube -n demo-prod get deployment demo-web -o json |
  jq -se --arg image "registry.example.internal/demo/web@$digest" '
    select(length == 1) | .[0] |
    .metadata.namespace == "demo-prod" and .metadata.name == "demo-web" and
    .metadata.deletionTimestamp == null and .metadata.generation != null and
    .status.observedGeneration == .metadata.generation and
    .spec.replicas == 3 and .status.replicas == 3 and
    .status.updatedReplicas == 3 and .status.readyReplicas == 3 and
    .status.availableReplicas == 3 and
    (.spec.template.spec.containers | length) == 1 and
    [.spec.template.spec.containers[] | select(.name=="web") | .image] == [$image]'
~~~

This lab requires a single Deployment document with one container. A matching web image alongside an unexpected sidecar fails the check. The counters and template still describe only the Deployment. Follow Deployment → ReplicaSet → Pod owner UIDs, inspect each serving web container’s readiness and runtime imageID, and correlate ready endpoints in EndpointSlices with those Pods. For an OCI index, verify the node platform’s child manifest against the approved index using trusted registry and runtime metadata. Treat ambiguous runtime identifiers as unresolved. Require passing traffic and SLO checks before sign-off.

## 12. Lab A — Unauthorized release denial

Use a normal developer identity, not an administrator.

- Attempt direct push to the protected GitOps main branch in the disposable project.
- Attempt to merge a prod-sim MR without required approvals.
- Attempt to deploy outside the approved window.
- Attempt to sync a prod-sim Application outside the actor's Argo CD Project.
- Attempt to use an unapproved artifact digest.

**Pass:** each unauthorized action is denied at its enforcement boundary and logged. A failed CI job alone is not proof if the actor can still merge or sync through another route.

## 13. Lab B — Promotion race and stale release protection

1. Create release A and release B from the same GitOps branch revision.
2. Open separate staging promotion MRs.
3. Merge B first.
4. Attempt to merge A without revalidation.
5. Confirm the stale release cannot silently overwrite the newer approved digest.
6. Require a deliberate release-order decision before proceeding.

**Pass:** the system detects stale base revisions, conflicting updates or disallowed release ordering. A GitLab resource group serializes jobs in its scope but does not prevent cross-project races by itself.

## 14. Lab C — Failed release and GitOps rollback

Use a separately authorized fault drill in disposable `demo-prod`. Prefer a controlled readiness fault after promotion of a verified lab image. Record the injection and its cleanup. Never pass a known failed gate to reach the simulation.

1. Record the last known-good digest and GitOps commit.
2. Promote the new digest through the test governance path and inject the agreed fault.
3. Record readiness loss and actual service impact. Argo CD health may take time to change.
4. Freeze subsequent promotions.
5. Revert the GitOps change through a reviewed MR.
6. Reconcile and verify actual running digest, readiness and smoke tests.

Adapt Chapter 054’s single-digest revert guard to `apps/demo-web/overlays/prod/kustomization.yaml` and three replicas. Stop if a newer release intervened or the commit contains other changes. Remove the injected fault at the agreed point and record its timing separately. Use a fresh authorized recovery action through Chapter 053, scoped to the approved revert revision. Measure from first observed impact to sustained restoration against the predeclared objective. If service never failed, report rollout recovery separately.

**Pass:** the approved previous digest is restored and service recovery time is measured. A Git revert does not undo data changes, so use a stateless workload for this exercise.

## 15. Lab D — Database migration compatibility tabletop

**Scenario:** release B writes data in a format incompatible with release A.

1. Identify when the first incompatible write occurred.
2. Determine whether rolling back the application would fail or corrupt data.
3. Review backup/PITR availability and RPO/RTO.
4. Design an expand-and-contract migration or compatible roll-forward.
5. Evaluate CDC, replication and downstream data consistency.
6. Produce an incident decision record signed by the application owner and DBRE.

**Pass:** the team does not perform an unsafe application-only rollback. The recovery plan specifies validation, data ownership and write handling.

## 16. Lab E — Release evidence integrity and recovery

Create a redacted JSON evidence record with release ID, approvals, digest, revisions, observed image and health.

Work in a fresh temporary directory. This exercise uses synthetic bytes and a local backup. In the real lab retrieve the expected hash from a separately authenticated, read-only record and the original bytes from the controlled archive.

~~~bash
set -eu -o pipefail
mkdir evidence archive
printf '%s\n' '{"release":"055","result":"fixture"}' > evidence/release.json
cp evidence/release.json archive/release.json
sha256sum evidence/release.json > archive/release.sha256
sha256sum -c archive/release.sha256
printf '%s\n' '{"release":"055","result":"altered"}' > evidence/release.json
if sha256sum -c archive/release.sha256; then
  echo "Unexpected integrity success" >&2
  exit 1
fi
cp archive/release.json evidence/release.json
sha256sum -c archive/release.sha256
~~~

Expect OK, FAILED and OK for the same path. Investigate any read errors separately. Check unauthorized archive writes are denied and logged in the live exercise.

**Pass:** evidence tampering is detectable and the original can be recovered. A local checksum alone is not proof of authenticity.

## 17. Lab F — GitOps dependency outage tabletop

Simulate loss of one dependency at a time: GitLab, registry, Argo CD, Kubernetes API or secret manager.

For each:
1. Identify affected deployment/reconciliation actions.
2. Determine whether existing healthy workloads remain serving.
3. Check the approved recovery source and ownership.
4. Define the minimum safe recovery sequence.
5. Validate a canary before resuming fleet-wide releases.

**Pass:** the team can distinguish control-plane outages from workload/data outages and avoid unsafe bulk sync or pruning.

## 18. Lab G — Emergency change during release freeze

1. Declare a simulated security incident.
2. Record emergency change ID and authorized approver.
3. Limit exception scope to the affected application and environment.
4. Verify the emergency artifact digest and rollback/forward-fix plan.
5. Promote through the protected GitOps path.
6. Verify health and capture audit evidence.
7. Expire the override and perform retrospective review.

**Pass:** emergency access is narrow, time-bound and audited; no permanent bypass remains.

## 19. Release monitoring and SLO gates

| Signal | Baseline / decision |
| --- | --- |
| Argo CD sync/health | Expected revision is Synced and Healthy |
| Kubernetes rollout | Desired replicas Ready and progress within deadline |
| Running image | Verified runtime mapping to approved digest |
| Application smoke tests | Critical endpoints and business paths pass |
| HTTP errors | No sustained regression against agreed baseline |
| Latency | P95/P99 within release-specific limits |
| Database health | Connection errors, replication lag and schema compatibility |
| Audit trail | Actor, MR, revision and deployment operation recorded |

Do not claim release success solely because pods are Running or Argo CD reports Healthy. Confirm customer-facing behavior and the actual revision.

## 20. Ten failure and troubleshooting scenarios

| # | Symptom | Investigation | Recovery |
| --- | --- | --- | --- |
| 1 | Production sync before approval | Auto-sync and Git merge boundary | Protect effective deployment gate |
| 2 | Wrong digest deployed | Mutable tag or overlay mismatch | Reconcile approved immutable digest |
| 3 | Staging healthy, prod-sim fails | Environment drift and dependencies | Compare config, policy and resource limits |
| 4 | MR approvals bypassed | GitLab tier/settings/token scope | Restore protection and audit |
| 5 | Release blocked during valid window | UTC, freeze or change lookup | Verify trusted policy and timestamps |
| 6 | Stale release overwrites newer | Promotion race | Enforce revision/order checks |
| 7 | Git revert does not recover app | Stateful migration or external side effect | DBRE-led roll-forward/recovery |
| 8 | Argo CD Synced but errors rise | Probes insufficient, dependency failure | Use SLO-based rollback decision |
| 9 | Evidence missing or altered | Artifact expiry or archive control | Recover trusted audit record |
| 10 | Emergency override persists | Missing expiry/revocation | Revoke, audit and remediate |

## 21. Production runbook — governed release

**Preflight:** verify approved change ID, time window, artifact digest, test evidence, staging SLOs, approvers, on-call ownership, rollback plan and no active freeze.

**Execution:** merge the reviewed GitOps MR or perform the explicitly authorized manual sync at the effective deployment boundary.

**Validation:** confirm Argo CD revision, observed Kubernetes image digest, rollout readiness, smoke tests, error rate, latency and database compatibility.

**Closure:** archive redacted evidence with integrity/retention controls, record actual timing and impact, and obtain release-owner sign-off.

## 22. Production runbook — failed or unauthorized release

1. Declare incident and identify target cluster, Application, Git revision and digest.
2. Pause subsequent promotions; preserve evidence.
3. Determine customer impact and whether stateful changes occurred.
4. Choose GitOps revert, roll-forward or data recovery based on compatibility.
5. Apply the approved recovery change.
6. Verify actual running digest, service behavior and SLO recovery.
7. Revoke unauthorized access or expired emergency exceptions.
8. Document root cause, missing gate, owner and follow-up deadline.

Never blindly restore a database to an earlier point without considering valid writes and downstream effects.

## 23. Production runbook — GitOps disaster recovery

1. Inventory the failed dependency and blast radius.
2. Preserve logs, change IDs and known-good Git revisions.
3. Restore Git, registry, cloud identity and secret manager dependencies as needed.
4. Recover Kubernetes cluster and persistent data using approved DR plans.
5. Bootstrap Argo CD from versioned configuration independent of the failed instance.
6. Restore scoped cluster registrations, AppProjects and application definitions.
7. Reconcile canary applications before broader fleet sync.
8. Validate revision, digest, health, audit forwarding and data consistency.

Do not enable blanket prune or fleet-wide automated sync during uncertain recovery.

## 24. Evidence template

~~~text
Capstone ID:
Change ID and classification:
Environment:
Source commit:
CI pipeline:
Registry and image digest:
SBOM/signature evidence:
GitOps promotion MR:
Approvers:
Approved change window:
Effective deployment action/time:
Argo CD Application and revision:
Observed workload image:
Smoke/SLO result:
Failure-injection ID:
Rollback/forward-fix decision:
Recovery time and objective:
Data compatibility decision:
Audit archive and integrity reference:
Pass/Fail/Waiver:
Reviewer:
Follow-up owner and due date:
~~~

## 25. Scoring and sign-off

| Domain | Points | Minimum evidence |
| --- | ---: | --- |
| Immutable build and promotion | 20 | Identical verified digest across environments |
| Approval, window and freeze enforcement | 25 | Negative authorization and time-window tests |
| Release automation and concurrency | 15 | Protected MR and stale-release tests |
| Rollback and stateful safety | 20 | Recovery drill and DB migration decision |
| Observability and evidence | 15 | Actual digest, health/SLO and trusted audit archive |
| Operational runbooks | 5 | Reviewed release, incident and DR procedures |
| **Total** | **100** | |

**Pass:** at least **85/100** and **all critical controls** pass. Critical failures include unauthorized production-simulation deployment, missing artifact integrity, unsafe stateful rollback, or inability to recover an approved known-good release. A high numerical score cannot override these failures. Record missing critical evidence as blocked. Offline results alone cannot earn live acceptance.

## 26. Final acceptance checklist

- [ ] Build-once, promote-by-digest workflow verified.
- [ ] Environment overlays render correctly.
- [ ] GitLab branch protection and required approvals enforced.
- [ ] Production change window and freeze enforced at effective deployment action.
- [ ] Release bot cannot bypass approval or use production cluster-admin.
- [ ] Stale promotions and duplicate retries handled safely.
- [ ] Applied Git revision matches the approved merge and runtime images match the approved artifact.
- [ ] Smoke tests and application SLOs pass.
- [ ] GitOps rollback exercise recovers a known-good release.
- [ ] Stateful migration risks, backups and RPO/RTO documented.
- [ ] Emergency change exception is narrow and expires.
- [ ] Audit evidence is redacted, traceable and integrity-protected.
- [ ] Dependency outage/DR tabletop completed.
- [ ] Platform, security and release owners sign off.

## 27. Knowledge check

1. What is the true deployment approval boundary for an auto-sync Argo CD Application?
2. Why must a promotion pipeline verify the same digest across environments?
3. How can a stale GitOps MR undo a newer release?
4. Which controls prevent a release bot from bypassing production governance?
5. Why does a Git revert not guarantee recovery after an incompatible database migration?
6. What evidence proves that an approved artifact actually ran in Kubernetes?
7. How should emergency release authorization differ from a normal release?
8. Why is an independently stored audit checksum stronger than a local checksum alone?
9. What does Argo CD Healthy fail to prove about customer experience?
10. What must be validated before broad reconciliation after disaster recovery?

### Review key

1. Control merge and any reconciliation paths that can initiate deployment.
2. Rebuilding changes the artifact under test and breaks the evidence chain.
3. A stale proposal can replace a newer digest unless merge-time checks reject it.
4. Restrict bot credentials to proposals and enforce independent reviews and protected targets.
5. Earlier code may misread newer writes. Check compatibility with the DBRE first.
6. Link approved digest, applied revision, serving Pod ownership and verified runtime identity.
7. Limit emergency authority by actor, target, time and change, then verify revocation.
8. Independent protection prevents a local editor from replacing both evidence and reference.
9. Health alone does not establish business correctness, latency or error rates.
10. Verify restored dependencies, data integrity, permissions, desired revisions and a serving canary.

## 28. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [GitLab Code Owners syntax](https://docs.gitlab.com/user/project/codeowners/reference/)
- [Kubernetes EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [GitLab job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Argo CD diff flags](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_diff/)
- [Kubernetes images and multi-architecture indexes](https://kubernetes.io/docs/concepts/containers/images/)

- [GitLab Protected Branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [GitLab Merge Request Approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [GitLab Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [GitLab Deployment Approvals](https://docs.gitlab.com/ci/environments/deployment_approvals/)
- [GitLab Resource Groups](https://docs.gitlab.com/ci/resource_groups/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Kubernetes Auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/)

---

**Chapter 055 complete — Part 11 complete (Chapters 051–055).**

---

[← Previous · 054](054-gitops-release-rollback-disaster-recovery-deployment-safety-controls.md) · [GitOps index](../README.md) · [Next · 056 →](../12-progressive-delivery-advanced-deployment-strategies/056-progressive-delivery-fundamentals-canary-blue-green-release-risk.md)
