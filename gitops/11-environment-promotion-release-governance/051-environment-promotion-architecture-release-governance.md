# Chapter 051 — Environment Promotion Architecture and Release Governance

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 11:** Environment Promotion and Release Governance  
**Chapter:** 051 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps Engineers, Release Managers

> **Safety:** All examples target disposable development, test, staging and production-*simulation* namespaces. Do not deploy these sample resources to a live production cluster. Promotion is a controlled change to reviewed GitOps desired state; do not use CI runners to bypass Argo CD and write directly to production clusters.

## 1. Learning objectives

After this chapter you can:

1. Explain the distinction between continuous integration, artifact publication, promotion and GitOps reconciliation.
2. Design a promotion chain from development to production with immutable artifacts.
3. Separate environment configuration from application build artifacts.
4. Implement GitLab protected branches, merge-request approval gates and CODEOWNERS.
5. Promote the same image digest across environments with auditable Git commits.
6. Validate release readiness using tests, health checks and post-deployment evidence.
7. Roll back desired state safely while accounting for database/schema changes.
8. Troubleshoot failed promotions, drift, unauthorized releases and stalled reconciliation.

## 2. Reference architecture

Use one dedicated disposable cluster with four pre-existing namespaces. The application repository builds and signs the candidate. Each promotion MR changes one overlay in the GitOps repository. Four standalone Applications track its protected main branch. Do not overlap earlier labs.

| Gate | Application and namespace | Evidence before advancing |
| --- | --- | --- |
| Dev | `demo-dev` | Build provenance and smoke test |
| Test | `demo-test` | Functional and integration results |
| Staging | `demo-staging` | Performance, rollback and SLO evidence |
| Production simulation | `demo-prod` | Independent approval and recovery owner |

**Key rule:** Build the application image once. Promote the **same verified digest**, not a rebuilt image with the same tag. Changes to Helm values, secrets references, feature flags or infrastructure must also be reviewed and tracked because identical images can behave differently under different configuration.

GitLab performs build, test, attest and review. Argo CD compares desired and live state continuously. Deployment requires manual sync in this exercise. Kubernetes admission controls provide an independent enforcement boundary.

## 3. Promotion models and tradeoffs

| Model | Advantages | Risks and controls |
| --- | --- | --- |
| Directory per environment in one repo | Simple diff, common history | Require CODEOWNERS and path-specific review |
| Branch per environment | Strong branch-level restrictions | Drift and complex merges |
| Separate environment repos | Strong ownership/access boundaries | More automation and cross-repo traceability |
| ApplicationSet generator | Consistent multi-cluster templating | Protect selectors and generator inputs |
| Tag-based promotion | Simple release identity | Immutable tag enforcement and provenance needed |

**Recommended training baseline:** one GitOps repository with explicit environment overlays and path-scoped approvals. For organizations requiring stronger production separation, use a dedicated production repository and/or cluster with separate credentials.

## 4. Repository layout

```text
application-source/
  .gitlab-ci.yml
  Dockerfile
  src/
  tests/

gitops-config/
  CODEOWNERS
  apps/demo-web/
    base/
      deployment.yaml
      service.yaml
      kustomization.yaml
    overlays/
      dev/
        kustomization.yaml
      test/
        kustomization.yaml
      staging/
        kustomization.yaml
      prod/
        kustomization.yaml
  argocd/
    dev-app.yaml
    test-app.yaml
    staging-app.yaml
    prod-app.yaml
  policies/
  evidence/
```

Keep application source and deployment state logically separated. CI should create a promotion merge request to the GitOps repository; it should not have direct permission to mutate the production Kubernetes API.

## 5. Immutable artifact identity

A digest may identify one manifest or a multi-platform index. Verify that the deployed platform manifest belongs to the approved index. Runtime image IDs can use another representation. A mutable tag such as `latest` or `release` is insufficient to prove that the same artifact was tested and deployed.

Save as `apps/demo-web/base/deployment.yaml`. Synthetic digests permit offline rendering only. Use a verified image with a numeric non-root user that serves `/healthz` on port 8080 using a read-only root filesystem.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-web
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo-web
  template:
    metadata:
      labels:
        app: demo-web
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: registry.example.internal/demo/web@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: ["ALL"]}
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /healthz
              port: 8080
            initialDelaySeconds: 2
            periodSeconds: 5
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 250m
              memory: 128Mi
```

Save as `apps/demo-web/base/service.yaml`.

```yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-web
spec:
  type: ClusterIP
  selector:
    app: demo-web
  ports:
    - port: 80
      targetPort: 8080
```

Verify a published digest with the registry's supported tooling (for example `crane digest IMAGE:TAG`) and verify signatures/attestations with your approved policy. Record registry, digest, source commit, CI pipeline and SBOM/provenance references.

## 6. Environment overlays with Kustomize

Create `apps/demo-web/base/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - deployment.yaml
  - service.yaml
```

For each environment, maintain a small overlay. Example `apps/demo-web/overlays/staging/kustomization.yaml`:

```yaml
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
```

Copy the staging overlay into both `dev/` and `test/`, changing their namespaces to `demo-dev` and `demo-test` respectively and setting each replica count to 1. The base digest deliberately differs from the overlay fixture so failed substitution is visible.

**Version compatibility:** Confirm the installed Kustomize supports the chosen `images.digest` syntax. The base Deployment image name should match the `images.name` entry. Alternatively use an explicit reviewed image field patch. Do not blindly substitute digests with shell string replacement.

Example `prod` overlay:

```yaml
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
```

Save as `policies/check-render.py`. Run from the GitOps root with Python 3.10+, PyYAML and kubectl. Supply the expected digest from independent release evidence.

```python
import re
import subprocess
import sys
import yaml

def require(ok, message):
    if not ok:
        raise SystemExit(message)

require(len(sys.argv) == 3, "Supply environment and approved digest")
env, digest = sys.argv[1:]
counts = {"dev": 1, "test": 1, "staging": 2, "prod": 3}
require(env in counts and re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "Invalid input")
path = "apps/demo-web/overlays/" + env
render = subprocess.run(["kubectl", "kustomize", path], capture_output=True,
                        check=True, text=True)
objects = list(yaml.safe_load_all(render.stdout))
require(len(objects) == 2, "Unexpected resource count")
by_kind = {obj["kind"]: obj for obj in objects}
require(set(by_kind) == {"Deployment", "Service"}, "Unexpected resource kind")
for obj in objects:
    require(obj["metadata"]["namespace"] == "demo-" + env and
            obj["metadata"]["name"] == "demo-web", "Wrong resource identity")
dep = by_kind["Deployment"]["spec"]
svc = by_kind["Service"]["spec"]
pod = dep["template"]["spec"]
require(by_kind["Deployment"]["apiVersion"] == "apps/v1" and
        by_kind["Service"]["apiVersion"] == "v1", "Unexpected API")
require(pod.get("automountServiceAccountToken") is False and
        pod.get("securityContext", {}).get("runAsNonRoot") is True, "Pod policy changed")
require(dep["replicas"] == counts[env], "Replica mismatch")
require(dep["selector"]["matchLabels"] == dep["template"]["metadata"]["labels"]
        == svc["selector"] == {"app": "demo-web"}, "Selector mismatch")
require(len(pod["containers"]) == 1 and not pod.get("initContainers"), "Extra container")
web = pod["containers"][0]
require(web["name"] == "web" and web["image"] ==
        "registry.example.internal/demo/web@" + digest, "Wrong artifact")
require(svc["type"] == "ClusterIP" and svc["ports"] == [{"port": 80, "targetPort": 8080}]
        and web["ports"][0]["containerPort"] == web["readinessProbe"]["httpGet"]["port"] == 8080
        and web["readinessProbe"]["httpGet"]["path"] == "/healthz", "Port or probe mismatch")
print("PASS", env, digest)
```

```bash
set -eu -o pipefail
fixture=sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
for env in dev test staging prod; do
  python policies/check-render.py "$env" "$fixture"
done
```

This loop checks the initial offline fixture. During promotion check the target against the candidate and each peer against its own release record. Compare all four renders to the previous approved snapshot. Reject unintended shared or peer changes. Verify Pod security, admission and the actual repo-server render separately.

## 7. Argo CD Applications and promotion control

Save as `argocd/staging-app.yaml`. Copy for each other environment, replacing the literal `staging` with its directory name throughout. Platform owners provision the Projects first, then the standalone Applications after checking for ownership conflicts. Protect the overlay-to-destination mapping independently because a Project cannot restrict the source path.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: demo-staging
  namespace: argocd
spec:
  sourceRepos:
    - https://gitlab.example.internal/platform/gitops-config.git
  destinations:
    - server: https://kubernetes.default.svc
      namespace: demo-staging
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - {group: apps, kind: Deployment}
    - {group: "", kind: Service}
---
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: demo-staging
  namespace: argocd
spec:
  project: demo-staging
  source:
    repoURL: https://gitlab.example.internal/platform/gitops-config.git
    targetRevision: main
    path: apps/demo-web/overlays/staging
  destination:
    server: https://kubernetes.default.svc
    namespace: demo-staging
```

Use a separate production AppProject with approved source repository, destination cluster and namespace. Keep production sync manual where release governance requires explicit approval; with auto-sync, merging can make the change eligible for deployment. A later comparison, sync window or retry can move execution outside the approved period. Enforce any time limit at dispatch too. Argo CD RBAC is not a native two-person approval workflow.

For every environment, verify the Application's expected Git revision, image digest, sync state and health. A Healthy application can still be running an older revision if synchronization has not occurred.

## 8. GitLab CI/CD — build once, then propose promotion

Example conceptual CI pipeline; adapt tools, authentication and registry names to your actual runner images and security controls:

```yaml
stages: [test, build, verify, propose]

unit_tests:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
  stage: test
  image: python:3.12-slim
  script:
    - python -m pip install -r requirements.txt
    - python -m pytest -q

.release_only:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'

build_image:
  extends: .release_only
  stage: build
  image: registry.example.internal/ci/approved-builder:VERSION
  script:
    - ./ci/build-sign-and-push.sh image-digest.txt
  artifacts:
    paths: [image-digest.txt]
    expire_in: 7 days

verify_artifact:
  extends: .release_only
  stage: verify
  image: registry.example.internal/ci/approved-security-tools:VERSION
  needs:
    - job: build_image
      artifacts: true
  script:
    - ./ci/verify-signature-sbom-and-policy.sh image-digest.txt

propose_dev:
  extends: .release_only
  stage: propose
  image: registry.example.internal/ci/approved-gitlab-client:VERSION
  needs:
    - job: build_image
      artifacts: true
    - job: verify_artifact
  script:
    - ./ci/create-dev-promotion-mr.sh image-digest.txt
```

**Important:** The `./ci/` scripts and internal runner images above are interfaces to implement, not built-in GitLab commands. Production CI must use approved isolated runners, least-privilege GitLab API credentials or job-token-based access where supported, protected variables and reviewed merge requests. The proposal job must **not auto-merge production**.

Run unit tests on merge requests and default-branch pushes. Keep MR runners isolated from release credentials. The builder must write the exact pushed digest from its build result. Verify its association with the source commit and require the verifier to exit nonzero on policy failure. Pin trusted job images by digest for live use. Protect the source pipeline, runner and release variables independently. The example proposes Dev only. Later gates consume the same durable release record after evidence from the preceding deployment. Retain the artifact and signed release evidence beyond the rollback window. The seven-day job artifact is temporary transport.

### Promotion MR requirements

Include source commit, image digest, build pipeline, vulnerability/SBOM results, test evidence, target environment, release notes, deployment window, rollback commit and approvers.

## 9. GitLab governance controls

Use protected branches, CODEOWNERS and required approval rules appropriate to your GitLab tier and deployment model.

Example `CODEOWNERS`:

```text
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
/policies/                          @security/reviewers
```

Multiple owners on one line are alternatives. Separate required sections create distinct approval requirements when Code Owner approval is enforced. Use disjoint eligible groups and verify that one person cannot satisfy both. Protect the target branch, explicitly set **Allowed to push and merge** to **No one**, restrict merge access, disable force pushes and require fresh approvals after changes. Review overlapping branch rules, author and committer eligibility and automation permissions. Test the effective rules for the installed GitLab tier. Where required approvals are unavailable, enforce an independent release gate before deployment.

## 10. Hands-on lab A — Promote through Dev, Test and Staging

Build once, verify provenance and open the Dev MR. After each successful deployment, attach its evidence to the next environment's MR. Change only the target digest. Require a protected pipeline, review and approval before merging. Record the **merged GitOps commit** independently of the source build commit. Check out that exact clean snapshot and rerun the render checks. A shared branch can advance for unrelated reasons. Stop and revalidate on any change.

Use the verified in-cluster Bash helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md), jq and Argo CD CLI v3.6.7. Run one authorized gate per session. Use `prod` only for the separately approved simulation in section 11. Adapt the approved repository and registry consistently. Use an independently verified image digest.

```bash
set -eu -o pipefail
read -r -p "Approved lab gate: " env
case "$env" in
  dev|test) count=1 ;;
  staging) count=2 ;;
  prod) count=3 ;;
  *) exit 1 ;;
esac
app="demo-$env"
read -r -p "Merged GitOps commit: " rev
read -r -p "Approved image digest: " digest
[[ "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || exit 1
[[ "$(git rev-parse HEAD)" == "$rev" ]] || exit 1
dirty=$(git status --porcelain --untracked-files=all)
[[ -z "$dirty" ]] || exit 1
python policies/check-render.py "$env" "$digest"
verify_gate() {
  lab_argo app get "$app" --app-namespace argocd --refresh --timeout 60 -o json |
    jq -se --arg app "$app" --arg env "$env" --arg rev "$rev" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == $app and .metadata.namespace == "argocd" and
      (.metadata.ownerReferences // []) == [] and .metadata.deletionTimestamp == null and
      .spec.project == $app and .spec.destination == {server:"https://kubernetes.default.svc",namespace:$app} and
      .spec.source == {repoURL:"https://gitlab.example.internal/platform/gitops-config.git",
        targetRevision:"main",path:("apps/demo-web/overlays/" + $env)} and
      (.spec.sources // []) == [] and (.spec.syncPolicy // {}) == {} and
      (.spec.ignoreDifferences // []) == [] and .operation == null and
      (.metadata.finalizers // []) == [] and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and
      .status.sync.revision == $rev and
      (.status.sync.status == "Synced" or .status.sync.status == "OutOfSync") and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0' >/dev/null
}
verify_gate || exit 1
rc=0
lab_argo app diff "$app" --app-namespace argocd --revision "$rev" --diff-exit-code 42 || rc=$?
case "$rc" in
  0) echo "Clean diff. Skip sync and verify existing release evidence." ;;
  42) echo "Review the exact diff and obtain deployment approval." ;;
  *) exit "$rc" ;;
esac
```

Use one JSON document per lookup. The jq checks reject empty or combined responses. The lab expects a single application container, so review any sidecar injection before adapting the check. Reject unapproved resources, deletions, overrides or changes beyond the agreed scope. Verify the image in the desired manifests. Keep concurrent changes frozen. The check cannot lock the Application. If explicit revision sync requires additional privileges, stop and use the approved release workflow. Never grant a standing override to bypass the restriction.

```bash
[[ "$rc" == 42 ]] || exit 1
read -r -p "Retype approved Application and commit separated by a space: " confirm
[[ "$confirm" == "$app $rev" ]] || exit 1
verify_gate || exit 1
lab_argo app sync "$app" --app-namespace argocd --revision "$rev" --timeout 300
lab_argo app wait "$app" --app-namespace argocd --operation --sync --health --timeout 300
verify_gate || exit 1
lab_argo app get "$app" --app-namespace argocd -o json |
  jq -se --arg rev "$rev" '
    select(length == 1) | .[0] |
    .status.operationState.phase == "Succeeded" and
    .status.operationState.syncResult.revision == $rev and
    .status.sync.revision == $rev and .status.sync.status == "Synced" and
    .status.health.status == "Healthy"'
lab_kube -n "$app" rollout status deployment/demo-web --timeout=5m
lab_kube -n "$app" get deployment demo-web -o json |
  jq -se --arg image "registry.example.internal/demo/web@$digest" --arg namespace "$app" --argjson n "$count" '
    select(length == 1) | .[0] |
    .metadata.namespace == $namespace and .metadata.name == "demo-web" and .metadata.deletionTimestamp == null and
    .metadata.generation != null and .status.observedGeneration == .metadata.generation and
    .status.replicas == $n and .status.availableReplicas == $n and
    .spec.replicas == $n and .status.updatedReplicas == $n and .status.readyReplicas == $n and
    (.spec.template.spec.containers | length) == 1 and
    [.spec.template.spec.containers[] | select(.name == "web") | .image] == [$image]'
lab_kube -n "$app" get pods -l app=demo-web -o json |
  jq '[.items[] | {pod:.metadata.name,images:[.status.containerStatuses[]? |
    select(.name=="web") | {ready,imageID}]}]'
lab_kube -n "$app" get endpointslices -l kubernetes.io/service-name=demo-web
```

Check actual Pod ownership, runtime image evidence, ready endpoints and HTTP results over the agreed window. After a timeout inspect operation history before retrying. A clean diff can reflect an earlier identical deployment. Record its actual applied revision separately and never claim a new sync from a comparison alone.

## 11. Hands-on lab B — Staging-to-production approval gate

Use `demo-prod` as a **production simulation**, not a real production cluster.

1. Verify the staging Application is Synced and Healthy at the candidate digest.
2. Attach integration test, smoke test, performance and security evidence to a production promotion MR.
3. Update only the production overlay digest to the **same** staging-tested digest.
4. Require independent production approvers and protected branch checks.
5. Confirm the production AppProject restricts sources and destinations.
6. Merge in the approved change window.
7. Reconcile and verify production-simulation health, digest and audit history.

**Pass:** unauthorized direct writes or unapproved merges are rejected, and the deployed digest matches the staging-tested digest exactly.

## 12. Hands-on lab C — Roll back a failed promotion

Use a tabletop failure or an independent disposable recovery namespace. Keep known-bad builds out of the approved promotion chain. For a live rehearsal, use two approved, reversible training releases and simulate an SLO alert after the second deployment.

1. Freeze promotions. Record the failed deployment, last known-good image and config, detection time and active operations.
2. Verify database compatibility, external side effects, secret rotations and artifact availability before choosing rollback. Use a reviewed forward fix if rollback is unsafe.
3. Open a targeted revert MR restoring the prior overlay. Preserve later unrelated work. Compare all renders, require the same approval gates and check that no peer workload changes.
4. Use the **new merged revert commit** and the **previous approved digest** in section 10 for the relevant lab target. Recheck the diff and perform an approved manual sync if needed.
5. Verify applied revision, workload digest, replicas, endpoints and sustained SLO recovery. Record detection, mitigation and recovery times. A Git revert alone cannot reverse migrations or prove runtime recovery.

## 13. Hands-on lab D — Detect and block unauthorized production changes

Use only an isolated GitLab test project and test identities. Check direct push restrictions, missing approvals and whether the same person could satisfy both production reviews. Require actual rejection evidence. Use a session intended to have no production permissions for these non-mutating queries.

```bash
lab_argo account can-i update applications demo-prod/demo-prod
lab_argo account can-i sync applications demo-prod/demo-prod
lab_kube auth can-i patch deployments.apps -n demo-prod
```

Run each independently and require an explicit denial. The Kubernetes identity can differ from the Argo CD caller. Record both. Transport errors are inconclusive. A capability query does not generate a denied deployment attempt. Use the isolated [Chapter 048](../10-argocd-security-multitenancy-ha/048-argocd-security-hardening-auditability-operational-governance.md) canary for direct-write auditing.

## 14. Promotion evidence and audit trail

Record the complete chain:

```text
Source commit SHA:
CI pipeline ID:
Image registry and SHA-256 digest:
Signature/provenance/SBOM reference:
Dev and Test MRs, applied revisions and verification:
Staging promotion MR:
Staging deployed Git revision:
Staging tests and SLO evidence:
Production promotion MR:
Required approvers:
Approved deployment window:
Production deployed Git revision:
Observed running image digest:
Argo CD sync/health outcome:
Rollback commit and runbook:
Incident/change ticket:
```

Do not store sensitive tokens, unredacted Kubernetes Secrets or raw credential-bearing logs in evidence repositories.

## 15. Release readiness gates

| Gate | Required evidence | Failure response |
| --- | --- | --- |
| Unit/integration tests | CI results | Block promotion |
| Vulnerability and provenance policy | Approved scan/signature outcome | Block or document approved exception |
| Manifest rendering | Helm/Kustomize render and schema checks | Fix before merge |
| Policy/admission | Namespace, privilege and image rules | Block promotion |
| Staging health | Ready workloads, smoke tests | Stop promotion |
| Staging SLO/performance | Latency, errors, resource use | Investigate regression |
| Approval governance | Protected MR and approver evidence | Reject unauthorized change |
| Production post-deploy | Expected digest, health, monitoring | Initiate rollback/mitigation |

## 16. Production runbook — release promotion

**Preflight:** validate approved change ticket, target cluster/context, image digest, dependency compatibility, migration plan, monitoring, rollback owner and freeze windows.

**Execution:** merge the reviewed GitOps promotion MR, verify the exact revision, review the diff, obtain deployment approval, run the gated sync, verify deployment health and observed digest, then run application smoke tests.

**Post-release:** record actual deployment revision, service-level metrics, customer impact and closure evidence. Avoid running direct `kubectl apply` from CI as an undocumented fallback.

## 17. Production runbook — failed or stalled promotion

Use the verified session and target from section 10. Keep history and events private.

```bash
lab_argo app get "$app" --app-namespace argocd --refresh
lab_argo app history "$app" --app-namespace argocd
lab_kube -n "$app" get deploy,pods,events
lab_kube -n "$app" describe deploy demo-web
```

1. Determine whether the failure is Git/registry access, manifest generation, admission rejection, Kubernetes scheduling, readiness, image pull or Argo CD authorization.
2. Pause subsequent promotions to the affected environment.
3. Assess customer impact and determine rollback versus forward fix.
4. Revert the GitOps desired state through the approved workflow when safe.
5. Verify the previous digest and health; inspect database compatibility before rolling back stateful components.
6. Record incident timeline, corrective action and updated release gate.

## 18. Troubleshooting — ten common promotion failures

| # | Symptom | Likely cause | Recovery |
| --- | --- | --- | --- |
| 1 | Dev passes, staging fails | Environment configuration drift | Diff overlays, secrets and dependencies |
| 2 | Same tag, different behavior | Mutable image tag/rebuild | Pin and verify immutable digest |
| 3 | Argo CD remains OutOfSync | Manual sync, failed render, stale revision | Check app status and sync policy |
| 4 | Production MR bypassed approval | Branch/approval misconfiguration | Restore protection, audit changes |
| 5 | ImagePullBackOff | Registry auth, missing digest, policy | Verify digest and image pull access |
| 6 | Deployment unhealthy | Readiness/startup/resource issue | Inspect pod events and app logs |
| 7 | AppProject rejects deployment | Source/destination not approved | Correct authorized Project configuration |
| 8 | Rollback fails | Schema or external state incompatibility | Follow stateful recovery/forward fix |
| 9 | CI can modify production directly | Overprivileged runner/token | Revoke scope, enforce GitOps boundary |
| 10 | Audit cannot link release to MR | Missing digest/revision evidence | Repair release metadata collection |

## 19. Rollback, recovery and cleanup

Prefer a reviewed Git revert of the promotion commit. Avoid manually changing live resources when Argo CD will immediately reconcile them back. If emergency manual intervention is unavoidable, record the change and promptly reconcile the source of truth afterward.

Clean up only lab-owned staging resources and CI credentials. Preserve release evidence and audit records per organizational retention requirements. Never delete shared Argo CD Projects, cluster registrations or production namespaces to finish a lab.

## 20. Acceptance checklist

- [ ] Application image is built once and promoted by immutable digest.
- [ ] Dev, Test, Staging and production-simulation overlays are version controlled.
- [ ] GitLab protected branches and CODEOWNERS approvals are enforced.
- [ ] CI cannot directly deploy to the production Kubernetes API.
- [ ] Argo CD Projects restrict source repositories and destinations.
- [ ] Promotion MR records tests, digest, approvers and rollback reference.
- [ ] All four deployments use the same approved image digest.
- [ ] Post-deployment health and observed digest are verified.
- [ ] Unauthorized production promotion tests are denied.
- [ ] Failed release rollback exercise succeeds within a measured objective.
- [ ] Database/schema compatibility is included in rollback planning.
- [ ] Audit evidence correlates GitLab, registry, Argo CD and Kubernetes.
- [ ] Runbooks, change windows and release ownership are documented.

## 21. Knowledge check

1. Why must promotion use an immutable digest rather than a mutable tag?
2. What is the difference between CI artifact publication and GitOps deployment?
3. Why does an Argo CD Healthy state alone not prove the latest approved revision is running?
4. Which GitLab controls enforce two-person production review?
5. How should a production release be rolled back when a database migration is not reversible?
6. Why is direct Kubernetes access from a CI runner a governance risk?
7. What evidence links source commit, image digest, promotion MR and live deployment?
8. When does an auto-sync Git merge become the effective production deployment gate?

## 22. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD Applications](https://argo-cd.readthedocs.io/en/stable/user-guide/application-specification/)
- [Argo CD Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [GitLab Protected Branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [GitLab Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [GitLab Merge Request Approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
- [Kubernetes Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)
- [GitLab Code Owners syntax](https://docs.gitlab.com/user/project/codeowners/reference/)
- [GitLab CI configuration](https://docs.gitlab.com/ci/yaml/)
- [Kubernetes image digests](https://kubernetes.io/docs/concepts/containers/images/)
- [Argo CD sync command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_sync/)

---

[← Previous · 050](../10-argocd-security-multitenancy-ha/050-argocd-security-multitenancy-high-availability-production-capstone.md) · [GitOps index](../README.md) · [Next · 052 →](052-gitlab-promotion-pipelines-approval-gates-release-automation.md)
