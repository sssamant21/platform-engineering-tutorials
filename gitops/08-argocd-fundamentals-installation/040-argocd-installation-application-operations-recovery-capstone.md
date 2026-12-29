# Chapter 040 — Argo CD Installation, Application Operations and Recovery Capstone

**Part 08 — Argo CD Fundamentals and Installation: Final Capstone**  
**Chapter 040 of 100** | **Audience:** SRE, infrastructure and platform operations engineers  
**Prerequisites:** Chapters 036–039, Helm Chapters 031–035 and GitLab CI/CD foundations.

> **Safety boundary:** This chapter is designed for an authorized disposable Kubernetes environment. The reference topology uses **one cluster** and four namespaces: `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`. Argo CD runs in `argocd`. Do not install cluster-scoped CRDs, modify SSO/RBAC, delete resources, inject failures or enable automated pruning in a shared production cluster without approved change control. Never place real credentials in Git or evidence logs.

## 1. Mission

You are the platform on-call engineer assigned to certify an Argo CD deployment and GitLab-to-Kubernetes GitOps delivery process. The application is a generic HTTP service packaged as a reusable Helm chart. The platform must support reviewed changes, least-privilege access, drift detection, recovery and reliable release evidence.

The capstone integrates:

- **036:** Architecture, controllers, repo-server, Application/AppProject and reconciliation.
- **037:** Installation, namespace/RBAC design, SSO and bootstrap configuration.
- **038:** CLI/UI operations, GitLab repository credentials, TLS and connectivity.
- **039:** Application creation, sync, health, drift and GitOps rollback.

**Exit standard** — A passing assessment requires 85/100 or higher, all critical controls verified and all required evidence present. Mark unperformed exercises **Not Tested**. An offline rehearsal leaves live acceptance incomplete.

## 2. Reference architecture

```text
        GitLab source repository
        build/test/scan/sign ONCE
                  |
     OCI image@sha256:<verified digest>
                  |
        Reviewed GitOps repository
                  |
       +----------+-----------+
       | Argo CD control plane|
       | namespace: argocd    |
       | server + repo-server |
       | application controller
       | Redis + ApplicationSet
       +----------+-----------+
                  |
             Kubernetes API
                  |
           ONE training cluster
        +---------+---------+----------+
        |         |         |          |
     demo-dev  demo-test demo-staging demo-prod
        |         |         |          |
       Application per namespace + Helm values
```

Argo CD is the authoritative controller for these workloads. **Do not independently use `helm upgrade`, `helm rollback` or `kubectl rollout undo` to manage an Argo CD-owned application.** Recovery is through reviewed GitOps desired-state changes.

## 3. Deliverables

Create a working lab repository or copy:

```text
argocd-capstone/
├── charts/
│   ├── demo-app/           # Chart.yaml, Chart.lock, values, schema and templates
│   └── platform-common/    # reviewed local library
├── environments/           # dev, test, staging and prod each have values.yaml
├── projects/demo-platform.yaml
├── apps/
│   ├── demo-app-dev.yaml
│   ├── demo-app-test.yaml
│   ├── demo-app-staging.yaml
│   └── demo-app-prod.yaml
├── tests/
│   ├── trace-apps.py
│   ├── check-apps.py
│   └── preflight.sh
└── docs/
    ├── CHANGE-RECORD.md
    ├── SECURITY-REVIEW.md
    ├── INCIDENT-RUNBOOK.md
    └── EVIDENCE.md
```

Reuse the validated chart from Part 07; do not substitute a minimal chart that omits probes, security contexts, resource requests, configuration checksum or image digest pinning.

## 4. Phase 1 — Preflight and approval

For offline practice use sections 7–9 and 13–14 with synthetic values. Prepare the files in sections 8–9 before running section 7. For the live path, use the verified Bash helpers `lab_kube` and `lab_argo` from [Chapter 038](038-argocd-cli-ui-authentication-repository-connectivity.md) in a dedicated terminal. Check permissions separately. The Dev operator does not automatically have platform inventory or repository access. Use an authorized platform reviewer for those checks.

```bash
lab_kube cluster-info
lab_kube version
lab_kube get namespaces
lab_kube get crd applications.argoproj.io
lab_kube get crd appprojects.argoproj.io
lab_kube get crd applicationsets.argoproj.io
lab_kube get deployments,statefulsets,services -n argocd
argocd version --client
```

If Argo CD is not installed, do not install it without approved cluster-scoped change authorization. Follow [Chapter 037](037-argocd-installation-namespaces-rbac-initial-configuration.md) using a pinned, reviewed artifact and compatibility matrix.

Record:

```text
Cluster/context:
Change ID and approver:
Approved Argo CD version:
Kubernetes version:
Argo CD namespace:
GitLab repository:
Helm chart version:
Chart package/OCI digest:
Verified image digest:
Approved destination namespaces:
SSO/RBAC owner:
Backup/rollback owner:
Application SLO baseline:
```

## 5. Phase 2 — Validate the control plane

```bash
lab_kube get pods -n argocd -o wide
lab_kube get deployments,statefulsets -n argocd
lab_kube get services -n argocd
lab_kube get events -n argocd --sort-by=.metadata.creationTimestamp -o custom-columns=TYPE:.type,REASON:.reason
```

Verify the installed topology rather than assuming component workload kinds. Required roles typically include the API server, repository server and application controller, plus cache and optional controllers.

Inspect capacity, restarts, Pod readiness and availability. Check that Kubernetes API and GitLab connectivity are available. A healthy Argo CD API server alone does not prove reconciliation works.

## 6. Phase 3 — Security and authorization audit

Inspect the approved RBAC configuration without disclosing secrets:

```bash
lab_kube get configmap argocd-rbac-cm -n argocd -o jsonpath='{.data.policy\.default}{"\n"}'
lab_kube get serviceaccounts,roles,rolebindings -n argocd
lab_kube get clusterroles,clusterrolebindings
lab_kube get appprojects.argoproj.io -n argocd
```

Repeat the file-based permission checks in [Chapter 037](037-argocd-installation-namespaces-rbac-initial-configuration.md) and compare their results with live non-admin identities through `lab_argo account can-i`. A local policy test cannot establish the groups asserted by SSO. Check the project-scoped repository connection through the authorized workflow in Chapter 038. Record each result separately.

| Control | Required outcome |
| --- | --- |
| Identity | SSO/OIDC and MFA for human operators |
| Default Argo CD RBAC | Least privilege; no routine shared admin |
| Project restrictions | Approved repos, namespaces and resource kinds |
| Kubernetes RBAC | Controller privileges reviewed independently |
| GitLab access | Read-only scoped repo credentials |
| Secrets | External secret management; no plaintext Git |
| TLS/SSH | Trusted GitLab CA and host keys |
| Registry | Verified immutable image digests |
| CI governance | Protected branches and MR approval |
| Emergency access | Audited, tested break-glass procedure |

**Critical:** An AppProject restriction is not the same as Kubernetes RBAC. A Project cannot remove privileges already held by the controller ServiceAccount.

## 7. Phase 4 — Validate GitLab and Helm rendering

The [Chapter 036](036-argocd-architecture-gitops-reconciliation-core-components.md) trace derives the other Applications from Dev. This capstone also checks all four saved files. Use the training repository URL with the offline fixtures. When adapting to a real repository, review and replace the URL in the Project, Applications and both test scripts together. Keep an independent record of the approved URL.

Save as `tests/check-apps.py` with Python 3.10+ and PyYAML.

```python
from pathlib import Path
import yaml

class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value):
            raise ValueError("duplicate YAML key")
        return mapping

def load(path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueLoader)

envs = ("dev", "test", "staging", "prod")
repo = "https://gitlab.example.com/platform/demo-gitops.git"
api = "argoproj.io/v1alpha1"
server = "https://kubernetes.default.svc"
project = load(Path("projects/demo-platform.yaml"))
spec = project["spec"]
kinds = [("", "Service"), ("", "ServiceAccount"), ("", "ConfigMap"),
         ("apps", "Deployment"), ("autoscaling", "HorizontalPodAutoscaler"),
         ("policy", "PodDisruptionBudget")]
if (set(project) != {"apiVersion", "kind", "metadata", "spec"} or
        spec["namespaceResourceWhitelist"] != [dict(group=g, kind=k) for g, k in kinds] or
        project["kind"] != "AppProject" or project["apiVersion"] != api or
        project["metadata"] != dict(name="demo-platform", namespace="argocd") or
        set(spec) != {"description", "sourceRepos", "destinations",
                      "clusterResourceWhitelist", "namespaceResourceWhitelist"} or
        spec["sourceRepos"] != [repo] or spec["clusterResourceWhitelist"] != [] or
        spec["destinations"] != [dict(server=server, namespace="demo-" + e) for e in envs]):
    raise SystemExit("unexpected Project or destination list")

paths = {Path(f"apps/demo-app-{e}.yaml") for e in envs}
if set(Path("apps").iterdir()) != paths:
    raise SystemExit("unexpected Application inventory")
for e in envs:
    name = "demo-app-" + e
    source = dict(repoURL=repo, targetRevision="main", path="charts/demo-app",
                  helm=dict(valueFiles=[f"../../environments/{e}/values.yaml"]))
    expected = dict(apiVersion=api, kind="Application",
                    metadata=dict(name=name, namespace="argocd"),
                    spec=dict(project="demo-platform", source=source,
                              destination=dict(server=server, namespace="demo-" + e)))
    if load(Path(f"apps/{name}.yaml")) != expected:
        raise SystemExit(f"{name}: unexpected source, destination, policy or metadata")
print("Four manual Application definitions match the training baseline")
```

Save as `tests/preflight.sh` and run `bash tests/preflight.sh` from the repository root. Include `tests/trace-apps.py` from [Chapter 036](036-argocd-architecture-gitops-reconciliation-core-components.md) for the resource allowlist, selector and namespace checks. This strict fixture comparison intentionally requires the listed destination order and no additional Application settings.

```bash
set -eu -o pipefail
test -s charts/demo-app/Chart.lock
python tests/check-apps.py
helm dependency build charts/demo-app --skip-refresh
for env in dev test staging prod; do
  helm lint charts/demo-app --strict --namespace "demo-$env" \
    -f "environments/$env/values.yaml"
done
python tests/trace-apps.py
```

Review the resolved dependency source, image digests, security contexts, resource budgets, probes and scaling policy. Record each rendered image against independently verified release evidence. The lock alone does not authenticate the library. Offline rendering cannot establish GitLab access, admission, image availability or runtime health.

## 8. Phase 5 — Restricted AppProject

`projects/demo-platform.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: demo-platform
  namespace: argocd
spec:
  description: Approved demo applications in a single training cluster
  sourceRepos:
    - https://gitlab.example.com/platform/demo-gitops.git
  destinations:
    - server: https://kubernetes.default.svc
      namespace: demo-dev
    - server: https://kubernetes.default.svc
      namespace: demo-test
    - server: https://kubernetes.default.svc
      namespace: demo-staging
    - server: https://kubernetes.default.svc
      namespace: demo-prod
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - {group: "", kind: Service}
    - {group: "", kind: ServiceAccount}
    - {group: "", kind: ConfigMap}
    - {group: apps, kind: Deployment}
    - {group: autoscaling, kind: HorizontalPodAutoscaler}
    - {group: policy, kind: PodDisruptionBudget}
```

The allowlist covers the baseline resources. Enabling NetworkPolicy or adding Job hooks requires policy review. All four namespaces are allowed by this Project, so the file check must also enforce the environment pairing. Protect Project changes separately. Inspect an existing Project without reapplying it. Only an authorized bootstrap operator may create a missing Project using [Chapter 037](037-argocd-installation-namespaces-rbac-initial-configuration.md) section 12.

## 9. Phase 6 — Define four Applications

Save the Dev example as `apps/demo-app-dev.yaml`.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: demo-app-dev
  namespace: argocd
spec:
  project: demo-platform
  source:
    repoURL: https://gitlab.example.com/platform/demo-gitops.git
    targetRevision: main
    path: charts/demo-app
    helm:
      valueFiles:
        - ../../environments/dev/values.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: demo-dev
```

Repeat the pattern with the following substitutions:

| Application name | Destination | Chart-relative values |
| --- | --- | --- |
| `demo-app-dev` | `demo-dev` | `../../environments/dev/values.yaml` |
| `demo-app-test` | `demo-test` | `../../environments/test/values.yaml` |
| `demo-app-staging` | `demo-staging` | `../../environments/staging/values.yaml` |
| `demo-app-prod` | `demo-prod` | `../../environments/prod/values.yaml` |

Save each definition as `apps/NAME.yaml`, replacing NAME with the Application name. Change the name, destination namespace and values path together. Omit `releaseName` and `automated`. The Application name supplies the default Helm release name. Keep manual sync, with automatic pruning and self-heal off. Only Dev is in scope for live exercises.

## 10. Phase 7 — Manual Dev sync and runtime checks

Use [Chapter 039](039-argocd-application-creation-synchronization-health-drift-detection.md) sections 7–10 in order. Confirm the approved repository and namespace, the real image digest and the exact reviewed commit. Skip creation for an existing approved Application. Stop on ownership uncertainty, a comparison error, an unapproved change or unexpected deletion. The operator must have permission for the specific sync. Do not fall back to an unreviewed branch tip if revision-specific synchronization is denied.

After the authorized sync, use the verified [Chapter 038](038-argocd-cli-ui-authentication-repository-connectivity.md) helpers.

```bash
lab_argo app get demo-app-dev --app-namespace argocd --show-operation
lab_argo app history demo-app-dev --app-namespace argocd
lab_kube rollout status deployment/demo-app-dev-demo-app -n demo-dev --timeout=300s
lab_kube get pods -n demo-dev -l app.kubernetes.io/instance=demo-app-dev
lab_kube get endpointslices.discovery.k8s.io -n demo-dev \
  -l kubernetes.io/service-name=demo-app-dev-demo-app -o yaml
```

Record the operation phase and applied SHA separately from the current comparison revision, sync status and health. Require the approved SHA, successful operation, Synced and Healthy states, two ready replicas, ready endpoints and HTTP error and latency measurements within the agreed gates.

## 11. Phase 8 — Reviewed GitOps promotion

This is the promotion design. Review Test, Staging and Production on paper in this lab.

1. GitLab CI builds, scans and signs the application image once.
2. Record the verified `image@sha256` digest.
3. Update Dev values through an approved GitOps MR.
4. Review Argo CD diff, sync Dev and validate readiness/SLIs.
5. Promote the **same digest** to Test, then Staging, then Production.
6. At each gate, capture source commit, chart version, image digest and approval.
7. Halt promotion on an unresolved comparison, sync, health or SLO failure.

Do not rebuild per environment. During a promotion wave, environments may temporarily run different previously approved digests.

## 12. Phase 9 — Safe drift demonstration

Repeat Chapter 039 section 15. First change only the existing Deployment metadata label `app.kubernetes.io/part-of` in a local render. Confirm the Pod template and selectors remain unchanged, restore the label, then compare with the original. A local match proves reversibility only.

For explicitly approved live Dev testing, use the resource-version check in that exercise and record the Deployment UID. Confirm the label is unused by operational policy. Inspect the actual comparison and restore the original value even if Argo CD ignores the difference. Verify the same object, approved commit, health and SLIs. Record any untested live steps.

## 13. Phase 10 — Failure injection matrix

Complete at least four distinct tests in a disposable copy. For offline practice, try a wrong repository URL, a missing overlay, a Dev destination changed to another allowed namespace and an unexpected automatic sync setting. Run preflight after each single change, confirm failure at the intended check, restore the original and rerun. These simulations test local configuration. Label them separately from the live signals below.

| Test | Fault | Expected signal | Recovery |
| --- | --- | --- | --- |
| GitLab URL | Invalid source URL | Repository connection failure | Restore reviewed URL |
| Helm values | Missing environment values file | Manifest generation error | Fix reviewed path |
| Project boundary | Namespace outside the Project | AppProject destination denial | Restore approved namespace |
| Image digest | Unavailable test image digest | ImagePullBackOff / Degraded | Revert to verified digest |
| Readiness | Bad probe path | Synced but Degraded | Git revert and sync |
| SSO/RBAC | Denied permission check without syncing | Access denied | Keep least privilege |
| Controller capacity | Simulated queue backlog | Slow reconciliation | Capacity/metrics review |
| Prune policy | Dry-run deletion candidate | Destructive diff | Halt and review |

Never inject faults into shared Argo CD controllers or production workloads.

## 14. Phase 11 — GitOps rollback exercise

**Offline rehearsal.** Use only the synthetic Part 07 fixtures after section 7 passes. Run this Bash block from the working copy. It creates a temporary repository without a remote, tracks only the synthetic Dev overlay and renders against the unchanged local chart. It tests a configuration regression and the recovery commit without affecting a cluster. The feature flag starts at true.

```bash
(
  set -eu -o pipefail
  umask 077
  lab=$(mktemp -d)
  printf 'Private evidence directory %s\n' "$lab"
  unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
  git init -q "$lab/rehearsal"
  local_git() {
    git -C "$lab/rehearsal" -c user.name=Training -c user.email=lab@example.invalid \
      -c commit.gpgSign=false -c core.hooksPath=/dev/null "$@"
  }
  overlay="$lab/rehearsal/values.yaml"
  cp environments/dev/values.yaml "$overlay"
  render_dev() {
    helm template demo-app-dev charts/demo-app --namespace demo-dev \
      -f "$overlay" > "$lab/$1.yaml"
  }
  local_git add values.yaml
  local_git commit -qm baseline
  render_dev before
  python - "$overlay" <<'PY'
from pathlib import Path
import sys, yaml
p = Path(sys.argv[1])
values = yaml.safe_load(p.read_text())
if values["config"]["featureEnabled"] is not True:
    raise SystemExit("Expected the original synthetic Dev overlay")
values["config"]["featureEnabled"] = False
p.write_text(yaml.safe_dump(values))
PY
  local_git commit -qm "Simulate Dev regression" -- values.yaml
  fault=$(local_git rev-parse HEAD)
  render_dev changed
  local_git revert --no-edit "$fault"
  render_dev recovered
  python - "$lab" <<'PY'
import sys, yaml
from pathlib import Path
def inspect(name):
    path = Path(sys.argv[1]) / (name + ".yaml")
    resources = [o for o in yaml.safe_load_all(path.read_text()) if o is not None]
    docs = {o["kind"]: o for o in resources}
    if len(resources) != 4 or set(docs) != {"Service", "Deployment", "ServiceAccount", "ConfigMap"}:
        raise SystemExit("Unexpected Dev resource inventory")
    if any(o["metadata"]["namespace"] != "demo-dev" for o in resources):
        raise SystemExit("Unexpected namespace")
    pod = docs["Deployment"]["spec"]["template"]
    container, = pod["spec"]["containers"]
    return (docs["ConfigMap"]["data"]["FEATURE_ENABLED"],
            pod["metadata"]["annotations"]["checksum/config"],
            container["image"])
first, changed, restored = map(inspect, ("before", "changed", "recovered"))
if (first[0] != "true" or changed[0] != "false" or first[1] == changed[1]
        or first[2] != changed[2] or first != restored):
    raise SystemExit("Unexpected configuration, checksum or image")
PY
  # Require a byte-for-byte return to the original render.
  cmp "$lab/before.yaml" "$lab/recovered.yaml"
  local_git log -3 --format='%h %s'
)
```

**Authorized live Dev recovery.** Use a reversible, approved Dev-only configuration change with a defined failure signal. The flag above demonstrates a configuration difference. It does not guarantee an outage. Never edit the shared chart on a common branch to inject a Dev fault. All four Applications can track that branch.

1. Record the last healthy SHA, chart, verified image digest, configuration and service baseline. Confirm a compatible backout path.
2. Observe the regression, pause promotion and preserve sanitized operation, health, endpoint and SLO evidence.
3. Submit a GitLab revert MR limited to the faulty change. Review the actual diff for intervening changes, obtain approval and merge.
4. Repeat [Chapter 039](039-argocd-application-creation-synchronization-health-drift-detection.md) sections 9–10 against the **new revert commit**. Confirm successful synchronization, restored configuration, readiness, routing and user-facing recovery.
5. Record detection and recovery times, unresolved data or migration effects and preventive changes.

Argo CD history rollback is unavailable with automated sync enabled. An independent Helm rollback cannot restore Git desired state. Keep live recovery **Not Tested** until it is observed.

## 15. Operational diagnostic decision tree

```text
Argo CD API unavailable?
  -> server Pods, TLS, SSO, ingress/port-forward
Application comparison fails?
  -> GitLab URL, credentials, DNS, repo-server, Helm path
Application sync fails?
  -> AppProject, Kubernetes RBAC, admission, hooks
Application Synced but Degraded?
  -> Pods, probes, image pull, Service, runtime dependencies
Application OutOfSync unexpectedly?
  -> Git commit, live drift, HPA, mutating webhooks
Application Healthy but user impact?
  -> HTTP errors, latency, dependencies, traffic routing
```

Do not resolve authorization failures by granting cluster-admin or bypassing security admission.

## 16. Security and reliability acceptance gates

| Gate | Required evidence |
| --- | --- |
| GitLab MR approval | Approved commit/change record |
| Artifact immutability | Verified image digest and chart version |
| GitLab credentials | Scoped read-only repo access |
| Argo CD RBAC | Authorized and denied-action tests |
| AppProject | Approved repo/destination restrictions |
| Manifest rendering | Helm lint/template results |
| Kubernetes readiness | Deployment/Pods/Service endpoints |
| Application health | Sync and health independently recorded |
| User-facing SLO | HTTP errors/latency baseline comparison |
| Recovery | Tested Git revert and restored SLIs |
| Control-plane readiness | Components/metrics/backup owner |
| Auditability | Logs, approvers, timestamps and runbook |

## 17. Observability

Monitor:

- Argo CD server, controller and repo-server availability.
- Repository connection and manifest generation failures.
- Application OutOfSync and Degraded duration.
- Reconciliation duration and controller queue/backlog.
- Sync operation failures, unexpected prune candidates and resource deletions.
- Kubernetes Pod restarts, readiness, OOMKills and EndpointSlices.
- Application HTTP 5xx, p95/p99 latency and SLO burn.
- GitLab token/SSO certificate expiration and audit events.

Set thresholds based on measured workloads. A successful sync is not proof of user-facing reliability.

## 18. Backup, HA and recovery readiness

Document owners and tested procedures for:

- Backup/restore of Applications, AppProjects and Argo CD configuration.
- Secure recovery of repository credentials and SSO integration.
- Compatible Argo CD/Kubernetes/CRD versions.
- HA server, controller, repo-server and cache topology.
- GitLab and registry availability dependencies.
- Reconciliation backlog and API throttling.
- Disaster recovery without unintentional pruning.
- Rollback limits for CRD upgrades and data migrations.

An Argo CD outage can delay reconciliation while existing application Pods continue serving. Avoid emergency changes that turn a control-plane outage into an application outage.

## 19. SRE incident runbook

**Incident:** Production Application is Synced but Degraded after a GitOps promotion.

```text
1. Confirm cluster/context, Application, namespace and owner.
2. Stop subsequent promotions.
3. Capture GitOps commit, chart version and image digest.
4. Inspect Argo CD sync/health, resource tree and events.
5. Inspect Kubernetes Deployment, Pods, Service endpoints and logs.
6. Compare HTTP error rate/latency to pre-release baseline.
7. Determine whether the release caused the regression.
8. Revert the reviewed GitOps change when appropriate.
9. Reconcile; validate readiness and SLO recovery.
10. Record impact, root cause, detection/recovery times and action items.
```

Protect secret contents and sensitive logs when collecting evidence.

## 20. Scored assessment

| Category | Points |
| --- | ---: |
| Argo CD architecture and component inventory | 10 |
| Secure installation and compatibility review | 10 |
| SSO/RBAC, AppProject and GitLab access | 15 |
| Helm chart/values and immutable artifact verification | 10 |
| Four-namespace Application design | 10 |
| Manual sync, diff and runtime verification | 10 |
| Drift, prune and self-heal risk management | 10 |
| Failure injection and GitOps rollback | 15 |
| Observability, backup and incident runbook | 5 |
| Evidence and sign-off | 5 |
| **Total** | **100** |

**Critical controls:** Correct cluster context; no plaintext secrets; no unapproved privileged changes; no unauthorized pruning; verified immutable image; single deployment owner; tested GitOps recovery path; required production approval.

Apply the following rules in order. Record each category score within its maximum, the reviewer and a reference to the supporting evidence. Award no points for unperformed work.

1. **NOT READY** if any critical control fails, a required gate fails or a completed assessment scores below 85.
2. **INCOMPLETE** if any mandatory evidence, live test, gate, critical control result or reviewer sign-off is missing or untested. An offline revert cannot satisfy the live recovery gate.
3. **PASS** only if the completed assessment scores at least 85, all required gates and critical controls pass and four distinct failure cases have documented results and recovery.

Use this Python function to check the decision after reviewing the evidence. Use a list or tuple for each ordered input and a list, tuple or set of nonempty case IDs. IDs that differ only in case or surrounding whitespace count once. Supply scores in table order, one result for each of the 12 section 16 gates and eight critical controls in order, and the distinct case IDs with verified recovery. Mark recovery **NOT TESTED** in both lists when only the local rehearsal ran. The reviewer must validate the evidence and signatures independently.

```python
def decision(scores, gates, controls, recovered_cases, evidence_complete, signed_off):
    limits = (10, 10, 15, 10, 10, 10, 10, 15, 5, 5)
    if not all(isinstance(items, (list, tuple)) for items in (gates, controls)):
        return "INCOMPLETE"
    statuses = tuple(gates) + tuple(controls)
    if "FAIL" in statuses:
        return "NOT READY"
    if (len(gates) != 12 or len(controls) != 8 or
            any(status != "PASS" for status in statuses) or
            evidence_complete is not True or signed_off is not True or
            not isinstance(recovered_cases, (list, tuple, set)) or
            any(not isinstance(case, str) or not case.strip() for case in recovered_cases) or
            len({case.strip().casefold() for case in recovered_cases}) < 4):
        return "INCOMPLETE"
    if not isinstance(scores, (list, tuple)) or len(scores) != len(limits):
        return "INCOMPLETE"
    if any(
        type(n) is not int or not 0 <= n <= cap for n, cap in zip(scores, limits)
    ):
        raise ValueError("Check the ten integer category scores")
    return "PASS" if sum(scores) >= 85 else "NOT READY"
```

For this training assessment, evaluate production approval through the documented governance process. Do not deploy to production to earn points.

## 21. Evidence worksheet

Create `docs/EVIDENCE.md`:

```markdown
# Chapter 040 — Argo CD Capstone Evidence

Date:
Reviewer:
Change ID:
Cluster/context:
Argo CD version:
Control-plane namespace:
Component readiness:
CRD/RBAC review:
SSO group mapping:
Denied-action test:
GitLab repository:
Repository authentication method (no secrets):
AppProject:
Dev/Test/Staging/Prod Application names:
Destination namespaces:
Helm chart version:
Chart digest:
Verified image digest:
Offline render results:
GitOps source commit:
Diff review:
Manual sync result:
Sync/health status:
Runtime Pod/Service verification:
SLO baseline and post-change:
Drift exercise:
Failure tests (at least four):
Rollback Git commit:
Recovery duration:
Backup/HA owner:
Open risks:
Score / 100:
Category scores and evidence references:
Required gates PASS / FAIL / NOT TESTED:
Critical controls PASS / FAIL / NOT TESTED:
Live recovery and SLO evidence:
Reviewer sign-off:
Final decision:
```

## 22. Acceptance checklist

- [ ] Correct cluster and namespace inventory verified.
- [ ] Argo CD installation version, integrity and topology reviewed.
- [ ] CRDs, Kubernetes RBAC and Argo CD RBAC audited.
- [ ] SSO and least-privilege access tested.
- [ ] GitLab repo connectivity and TLS trust verified.
- [ ] AppProject source/destination boundaries reviewed.
- [ ] All four Application definitions match one-cluster design.
- [ ] Helm chart renders for all environment overlays.
- [ ] Image digest verified and promotion chain documented.
- [ ] Manual sync and application runtime checks completed.
- [ ] Sync/health differences explained and recorded.
- [ ] Drift test safely performed or explicitly marked untested.
- [ ] At least four fault scenarios validated or simulated with evidence.
- [ ] GitOps revert and SLO recovery validated.
- [ ] Prune/self-heal safeguards documented.
- [ ] Monitoring, backup and incident runbook completed.
- [ ] Acceptance score and reviewer sign-off recorded.

## 23. Cleanup

For disposable lab Applications only, use an approved GitOps change and controlled deletion process. **Do not delete shared namespaces, Argo CD CRDs, the control plane or production Applications.** Inspect ApplicationSet ownership and finalizers first. A resources finalizer can cascade deletion to workloads. Non-cascading deletion can leave workloads behind. Review the intended outcome and verify ownership afterward. Preserve evidence and change records.

## 24. Knowledge assessment

1. What are the distinct responsibilities of the API server, repo-server and application controller?
2. Why are AppProject permissions insufficient without Kubernetes RBAC review?
3. Why does Argo CD not normally create a Helm CLI release?
4. How can an Application be Synced and Degraded simultaneously?
5. What is the operational difference between Git change and live drift?
6. Why is self-heal risky for emergency live changes?
7. What are the consequences of enabling automated prune?
8. Why must GitLab repository credentials be read-only and scoped?
9. Why is Git revert preferred for application rollback?
10. Which SLO signals must pass before production promotion?
11. How can an Argo CD outage affect reconciliation without stopping existing Pods?
12. What evidence proves a safe production release?

## 25. Part 08 completion

Part 08 covers the following chapters. Finishing the reading and offline work leaves live certification separate.

- **036:** Argo CD Architecture, GitOps Reconciliation and Core Components.
- **037:** Argo CD Installation, Namespaces, RBAC and Initial Configuration.
- **038:** Argo CD CLI, UI, Authentication and Repository Connectivity.
- **039:** Argo CD Application Creation, Synchronization, Health and Drift Detection.
- **040:** Argo CD Installation, Application Operations and Recovery Capstone.

## Official references

- [Application specification](https://argo-cd.readthedocs.io/en/stable/user-guide/application-specification/)
- [Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Application deletion](https://argo-cd.readthedocs.io/en/stable/user-guide/app_deletion/)
- [Application sync](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_sync/)
- [Disaster recovery](https://argo-cd.readthedocs.io/en/stable/operator-manual/disaster_recovery/)
- [Diff customization](https://argo-cd.readthedocs.io/en/stable/user-guide/diffing/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Git revert](https://git-scm.com/docs/git-revert)

---

[← Previous · 039](039-argocd-application-creation-synchronization-health-drift-detection.md) · [GitOps index](../README.md) · [Next · 041 →](../09-argocd-applications-applicationsets/041-argocd-application-architecture-sources-destinations-multi-environment-design.md)
