# Chapter 045 — Argo CD Applications and ApplicationSets Production Operations Capstone

**Part 09 — Argo CD Applications and ApplicationSets: Final Capstone**  
**Chapter 045 of 100** | **Audience:** SRE, infrastructure, platform engineering and security operations  
**Prerequisites:** Chapters 036–044, GitLab CI/CD fundamentals and enterprise Helm chart engineering  
**Reference topology:** ONE Kubernetes cluster, four namespaces (`demo-dev`, `demo-test`, `demo-staging`, `demo-prod`), Argo CD control plane in `argocd`.

> **Safety boundary:** All changes and fault injection require an approved disposable environment and change record. Production is represented by a lab namespace, not permission to operate a real production workload. Keep Application sync manual, automated pruning and self-heal disabled. Never delete ApplicationSets, Applications, namespaces, CRDs, PVCs or shared controllers as a cleanup shortcut. Do not expose credentials in Git or logs.

## 1. Mission and operational scenario

Your platform team must certify a GitLab-driven Argo CD deployment model that can generate, govern, deploy and recover a sample service across four environments **inside one cluster**. The service is packaged as a versioned Helm chart; configuration is stored in a separately governed GitLab values repository. An ApplicationSet creates the four Applications, while individual environment promotion requires an approved change and explicit sync.

You must prove:

- The chart, values Git revision and image digest are reproducible.
- The ApplicationSet generates exactly four expected Applications.
- AppProject policy restricts repositories and destinations. Kubernetes RBAC and admission independently restrict API changes.
- Only the approved environment is synchronized at each promotion gate.
- Runtime readiness and application SLOs are validated independently of Argo CD sync.
- Git and Helm source errors are detected and recovered without destructive workarounds.
- Unexpected generated Applications, shared resources and deletion risks are contained.
- A GitOps revert restores last-known-good desired state and user-facing service.

**Exit standard:** Score at least 85/100, pass all critical controls, attach evidence, and obtain reviewer sign-off. Mark unperformed live tests **NOT TESTED** rather than claiming completion.

## 2. Integrated architecture

The build pipeline signs an image once. The values repository selects that image by digest. A separate release repository records the chart version and values commit in the ApplicationSet. The List generator creates four Applications. The Application controller requests manifests from repo-server, compares each result with the cluster and performs authorized syncs. Helm renders templates without creating a Helm release history for this workflow. Recover through reviewed desired-state changes.

## 3. Required artifacts and lab time

Budget 3–5 hours plus change windows. Reuse the three sibling directories from [Chapter 044](../09-argocd-applications-applicationsets/044-argocd-multi-source-applications-helm-values-repositories-applicationset-governance.md) section 4. Start in `release/` with this layout.

```text
platform-helm-charts/charts/
    demo-app/
    platform-common/
demo-gitops-values/environments/
    dev/values.yaml
    test/values.yaml
    staging/values.yaml
    prod/values.yaml
release/
    argocd/projects/demo-platform.yaml
    argocd/applicationsets/demo-multisource.yaml
    tools/validate-inventory.py
    docs/
```

Save sections 6 and 7 before validation. Keep change records, ownership, security review, promotion evidence, incident runbook and redacted assessment in `docs/`. Keep private renders outside Git. Example domains, the all-zero values commit and synthetic image digest are offline fixtures. Before live use replace them consistently in manifests and checks with approved endpoints, a real values commit and a verified image. Use an immutable, provenance-verified chart package. Never create the standalone Dev Application alongside this parent.

## 4. Phase 1 — Read-only preflight

For live sections use the verified Bash helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) and jq. Confirm the Kubernetes and Argo CD contexts target the same disposable lab. Use a platform identity for setup and an authorized environment operator for each sync. Offline reviewers can run sections 5–8 without a cluster.

```bash
lab_kube cluster-info
lab_kube get namespaces
lab_kube get crd applications.argoproj.io appprojects.argoproj.io applicationsets.argoproj.io
lab_kube get deployments,statefulsets,pods -n argocd
lab_kube get applications.argoproj.io -n argocd
lab_kube get applicationsets.argoproj.io -n argocd
lab_kube get appprojects.argoproj.io -n argocd
lab_argo version
lab_argo repo list
```

Record Argo CD version, controller readiness, cluster context, approved repo endpoints, chart version, Git commit, image digest, available namespaces, quota and baseline application SLOs. Do not display Secret data or token values.

**Stop conditions:** Unexpected cluster context, existing ownership collision, missing approvals, insecure repository credentials, unreviewed chart source or inability to identify a recovery owner.

## 5. Phase 2 — Validate GitLab inventory

The four approved environment records are:

| Environment | Destination | Values path | Application |
| --- | --- | --- | --- |
| Dev | `demo-dev` | `environments/dev/values.yaml` | `demo-app-dev` |
| Test | `demo-test` | `environments/test/values.yaml` | `demo-app-test` |
| Staging | `demo-staging` | `environments/staging/values.yaml` | `demo-app-staging` |
| Production | `demo-prod` | `environments/prod/values.yaml` | `demo-app-prod` |

Save as `tools/validate-inventory.py` and run from `release/` with Python 3.10+ and PyYAML. Protect the validator and CI configuration separately. This exercise permits exactly one regular overlay per environment and one fixed List. It checks the source pair against independently supplied revision evidence.

```python
import re
import sys
from pathlib import Path
import yaml

def check(ok, message):
    if not ok:
        raise SystemExit(message)

class Unique(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        check(len(result) == len(node.value), "Duplicate YAML key")
        return result

def read(path):
    check(path.is_file() and not path.is_symlink(), f"Invalid file {path}")
    return yaml.load(path.read_text(encoding="utf-8"), Loader=Unique)

check(len(sys.argv) == 2, "Supply --offline or the approved values commit")
arg = sys.argv[1]
rev = "0" * 40 if arg == "--offline" else arg
check(arg == "--offline" or (re.fullmatch("[0-9a-f]{40}", rev) and rev != "0" * 40),
      "Invalid release revision")
envs = ["dev", "test", "staging", "prod"]
base = Path("../demo-gitops-values/environments")
check(base.resolve() == Path.cwd().parent / "demo-gitops-values/environments",
      "Redirected inventory root")
check({p.name for p in base.iterdir()} == set(envs), "Environment inventory")
for env in envs:
    folder = base / env
    check(folder.is_dir() and not folder.is_symlink(), "Invalid environment directory")
    check([p.name for p in folder.iterdir()] == ["values.yaml"], "Overlay inventory")
    overlay = read(folder / "values.yaml")
    check(overlay["config"]["appEnv"] == env, "Wrong environment overlay")

def platform_file(path):
    p = Path(path)
    check(p.resolve(strict=True) == Path.cwd() / p, "Redirected platform file")
    return read(p)

project = platform_file("argocd/projects/demo-platform.yaml")
parent = platform_file("argocd/applicationsets/demo-multisource.yaml")
check(set(parent) == {"apiVersion", "kind", "metadata", "spec"}, "Unexpected parent field")
check(parent["metadata"] == dict(name="demo-multisource", namespace="argocd") and
      parent["kind"] == "ApplicationSet" and parent["apiVersion"] == "argoproj.io/v1alpha1",
      "Parent identity")
spec = parent["spec"]
check(set(spec) == {"goTemplate", "goTemplateOptions", "generators", "template", "syncPolicy"}
      and spec["goTemplate"] is True and spec["goTemplateOptions"] == ["missingkey=error"],
      "Template options")
check(spec["generators"] == [{"list": {"elements": [{"name": e} for e in envs]}}],
      "List changed")
check(spec["syncPolicy"] == dict(applicationsSync="create-update", preserveResourcesOnDeletion=True)
      and spec["syncPolicy"]["preserveResourcesOnDeletion"] is True, "Retention")
chart = "https://charts.example.com"
values = "https://gitlab.example.com/platform/demo-gitops-values.git"
server = "https://kubernetes.default.svc"
kinds = [("", "Service"), ("", "ServiceAccount"), ("", "ConfigMap"),
         ("apps", "Deployment"), ("autoscaling", "HorizontalPodAutoscaler"),
         ("policy", "PodDisruptionBudget")]
rules = dict(sourceRepos=[chart, values], clusterResourceWhitelist=[],
             destinations=[dict(server=server, namespace="demo-" + e) for e in envs],
             namespaceResourceWhitelist=[dict(group=g, kind=k) for g, k in kinds])
check(project == dict(apiVersion="argoproj.io/v1alpha1", kind="AppProject",
                      metadata=dict(name="demo-platform", namespace="argocd"), spec=rules),
      "Unexpected Project boundary")
sources = [
    dict(repoURL=chart, chart="demo-app", targetRevision="0.1.0",
         helm=dict(valueFiles=["$values/environments/{{ .name }}/values.yaml"])),
    dict(repoURL=values, targetRevision=rev, ref="values"),
]
expected = dict(project="demo-platform", sources=sources,
                destination=dict(server=server, namespace="demo-{{ .name }}"))
meta = dict(name="demo-app-{{ .name }}", namespace="argocd")
check(spec["template"] == dict(metadata=meta, spec=expected), "Unexpected child template")
print("PASS: local inventory, Project and template", arg)
```

```bash
python tools/validate-inventory.py --offline
```

For live review use a clean detached values checkout. Verify its origin and full HEAD against the approved commit, including untracked files and local changes. Pass that SHA in place of `--offline`. The script cannot authenticate Git, check Project permissions, validate the chart schema or certify an image.

## 6. Phase 3 — AppProject security policy

`argocd/projects/demo-platform.yaml`

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: demo-platform
  namespace: argocd
spec:
  sourceRepos:
    - https://charts.example.com
    - https://gitlab.example.com/platform/demo-gitops-values.git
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

Confirm both sources, all destinations and only the required kinds. The Project cannot enforce the environment-to-file pairing. Verify platform ownership of the Project and parent, Argo CD operator permissions, controller ServiceAccount rights and admission restrictions independently.

## 7. Phase 4 — Multi-source ApplicationSet

`argocd/applicationsets/demo-multisource.yaml`

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: demo-multisource
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions:
    - missingkey=error
  generators:
    - list:
        elements:
          - name: dev
          - name: test
          - name: staging
          - name: prod
  template:
    metadata:
      name: 'demo-app-{{ .name }}'
      namespace: argocd
    spec:
      project: demo-platform
      sources:
        - repoURL: https://charts.example.com
          chart: demo-app
          targetRevision: 0.1.0
          helm:
            valueFiles:
              - '$values/environments/{{ .name }}/values.yaml'
        - repoURL: https://gitlab.example.com/platform/demo-gitops-values.git
          targetRevision: '0000000000000000000000000000000000000000'
          ref: values
      destination:
        server: https://kubernetes.default.svc
        namespace: 'demo-{{ .name }}'
  syncPolicy:
    applicationsSync: create-update
    preserveResourcesOnDeletion: true
```

The Git input supplies values only. The `$values` prefix points to its repository root. The default Helm release follows the Application name. A single reviewed name determines the namespace and overlay. All four children share one snapshot, so every pin change requires four comparisons even if only one workload is promoted.

Check effective controller policy and per-set override settings before creation. With effective `create-update`, removed inputs can leave stale Applications. Parent deletion can still garbage-collect children. For newly created children, `preserveResourcesOnDeletion: true` suppresses the workload deletion finalizer. Check actual finalizers and plan for retained resources.

## 8. Phase 5 — Helm chart and values validation

Run in a private disposable Bash session with Helm and the local dependency available. This packages the training chart once and renders that archive four times. For a live review use the actual verified release archive instead of rebuilding it.

```bash
set -eu -o pipefail
umask 077
out=$(mktemp -d)
chart=../platform-helm-charts/charts/demo-app
test -s "$chart/Chart.lock"
helm dependency build "$chart" --skip-refresh
helm package "$chart" --destination "$out"
package="$out/demo-app-0.1.0.tgz"
test -s "$package"
for env in dev test staging prod; do
  overlay="../demo-gitops-values/environments/$env/values.yaml"
  test -s "$overlay"
  helm lint "$chart" --strict --namespace "demo-$env" -f "$overlay"
  helm template "demo-app-$env" "$package" --namespace "demo-$env" \
    --include-crds -f "$overlay" > "$out/$env.yaml"
done
```

Compare the objects with the [Chapter 043](043-argocd-applicationset-git-cluster-generators-multi-environment-operations.md) baseline. Expect four resources each for Dev and Test and six each for Staging and Prod. Check namespace, release identity, selectors, probes, image, security context and resource limits. Block unexpected hooks, Secrets, cluster resources or duplicate ownership. Keep renders private and dispose of them according to policy. This test cannot verify the remote package, Git checkout, repo-server path resolution or cluster admission.

## 9. Phase 6 — Dry-run and ownership review

Use a fresh disposable installation. Stop if the Project, parent, any expected child or any target resource already has an owner. Confirm there are no other controllers targeting the same names. Do not run these creation steps during recovery.

```bash
set -eu -o pipefail
project=argocd/projects/demo-platform.yaml
parent=argocd/applicationsets/demo-multisource.yaml
lab_kube create -n argocd --dry-run=server --validate=strict -f "$project"
lab_kube create -n argocd --dry-run=server --validate=strict -f "$parent"
```

Admission dry run cannot evaluate the generator or fetch artifacts. After platform approval, provision the reviewed Project once and preview the parent on the verified server.

```bash
lab_kube create -n argocd -f "$project"
lab_argo appset generate "$parent" --appset-namespace argocd -o yaml
```

Compare the complete preview with sections 5–7. Require four unique names, correct destinations and ordered sources, no automated sync, unexpected overrides or extra resources. Review both revisions and ensure the controller can access the approved artifacts.

## 10. Phase 7 — Generate four Applications

After separate authorization and a fresh conflict check, create the parent once.

```bash
created_uid=$(lab_kube create -n argocd -f "$parent" -o jsonpath='{.metadata.uid}')
printf 'Record parent UID: %s\n' "${created_uid:?missing parent UID}"
```

Wait for reconciliation. Check parent conditions and compare its UID with the creation record. Run the following read-only check before every promotion and after recovery using the independently reviewed values commit.

Require one inventory response and check the controller API version as well as its UID. If the controller adds an unfamiliar spec field, review it before continuing.

```bash
read -r -p "Approved values commit: " rev
[[ "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
uid=$(lab_kube get applicationsets.argoproj.io demo-multisource -n argocd \
  -o jsonpath='{.metadata.uid}')
[[ "$uid" == "${created_uid:?restore recorded parent UID}" ]] || exit 1
lab_kube get applications.argoproj.io -n argocd -o json |
  jq -se --arg uid "${uid:?missing parent UID}" --arg rev "$rev" '
    select(length == 1) | .[0] |
    [.items[] | select(any(.metadata.ownerReferences[]?;
      .apiVersion == "argoproj.io/v1alpha1" and .kind == "ApplicationSet" and .name == "demo-multisource" and
      .controller == true and .uid == $uid))] as $children |
    ([$children[].metadata.name] | sort) ==
      ["demo-app-dev","demo-app-prod","demo-app-staging","demo-app-test"] and
    all($children[];
      (.metadata.name | sub("^demo-app-"; "")) as $e |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.namespace == "argocd" and (.metadata.ownerReferences | length) == 1 and
      .metadata.deletionTimestamp == null and (.metadata.finalizers // []) == [] and
      .operation == null and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and .spec.project == "demo-platform" and
      .spec.destination == {server:"https://kubernetes.default.svc",namespace:("demo-" + $e)} and
      .spec.source == null and (.spec.syncPolicy // {}) == {} and
      (.spec.ignoreDifferences // []) == [] and
      .spec.sources == [
        {repoURL:"https://charts.example.com",chart:"demo-app",targetRevision:"0.1.0",
         helm:{valueFiles:[("$values/environments/" + $e + "/values.yaml")]}},
        {repoURL:"https://gitlab.example.com/platform/demo-gitops-values.git",
         targetRevision:$rev,ref:"values"}] and
      .status.sync.revisions == ["0.1.0",$rev] and
      (.status.sync.status == "Synced" or .status.sync.status == "OutOfSync") and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0)'
```

Stop on false, missing output or errors. Investigate unexpected defaults and pending comparisons. This verifies selected child fields and compared revisions. It cannot prove which revisions were deployed or detect all unrelated owners.

## 11. Phase 8 — Manual Dev deployment

Use [Chapter 044](044-argocd-multi-source-applications-helm-values-repositories-applicationset-governance.md) section 12 in the same verified session. Run its diff and approval steps for the generated Dev child only. Skip standalone creation. Supply the verified parent UID at the ownership prompt. Confirm both compared revisions and inspect the exact diff. A clean diff requires no sync. Recheck ownership, pins and permissions before the approved operation. Verify the successful operation's applied revision pair, rollout, ready endpoints and HTTP behavior. Investigate timeouts before retrying.

Before testing, record request path, expected response, minimum sample size, observation window, latency and error thresholds. Report failed requests separately and compute latency percentiles on the stated population. Missing traffic cannot establish an SLO pass.

## 12. Phase 9 — Promotion gates

GitLab CI builds, scans, signs and verifies the image **once**. Promote its same immutable digest through the four environments:

| Gate | Required evidence | Approver |
| --- | --- | --- |
| Dev | Helm render, manual sync, readiness and SLIs | Dev/platform owner |
| Test | Functional/regression checks and unchanged digest | Test owner |
| Staging | Load/security/reliability evidence | Release owner |
| Production | Change approval, SLO baseline and rollback plan | Authorized production owner |

For each gate, change only the intended overlay through a protected MR. Validate the merged snapshot and record its full commit. In a separate release MR update the second source's targetRevision to that SHA. Run section 5 with the new SHA and compare all four renders against the previous snapshot. Stop if another environment's workloads change. After approval reconcile the existing parent through its authorized platform workflow and confirm the live template matches the release commit. A Git merge alone cannot update this manually created parent.

Repeat section 10's read-only check. Use the environment owner's approved workflow with the same two revision checks as Dev, binding the exact Application, namespace and values path from section 5. The Dev script is deliberately restricted to Dev. Verify sync history for the other three children stayed unchanged. Record both applied revisions and runtime evidence for each approved gate.

Do not bypass an environment merely because the ApplicationSet already created its Application object.

## 13. Phase 10 — Failure injection matrix

Use offline copies or isolated single-child Dev fixtures for template and inventory faults. Never change the shared template to inject a Dev-only fault. Keep production scenarios tabletop.

| Drill | Injected condition | Expected signal | Safe recovery |
| --- | --- | --- | --- |
| A | Wrong `$values` ref | Manifest generation error | Restore matching `ref` |
| B | Missing values path | Repo-server/Helm render error | Revert path |
| C | Unapproved chart repo | AppProject source denial | Restore approved source |
| D | Invalid chart version | Chart fetch/render failure | Restore pinned version |
| E | Unauthorized destination | AppProject destination denial | Restore approved namespace |
| F | Malformed or unavailable digest | Schema rejection or pull errors and stalled rollout | Git revert digest |
| G | Broken readiness probe | Sync may succeed while readiness fails | Git revert probe |
| H | Unexpected generator element | Validator rejects change, unexpected child possible if bypassed | Follow section 15 |
| I | Duplicate resource identity | Shared-resource or repeated-resource warning | Remove collision |
| J | Controller outage (tabletop) | Delayed reconciliation | Restore control plane, verify backlog |

For each drill record the fault, expected and actual status, logs/events, recovery, elapsed time and residual risk. Do not disable RBAC, TLS or admission to force success.

## 14. Phase 11 — Controlled GitOps recovery

**Scenario:** A reviewed Dev values change deploys an unavailable image digest.

1. Stop promotion and identify the affected Application.
2. Capture Application source revisions, chart version, image digest and change record.
3. Inspect Argo CD sync/health and Kubernetes Pod events.
4. Confirm the image digest cannot be pulled; distinguish registry outage from wrong digest.
5. Open a GitLab revert MR to restore the last-known-good values.
6. Merge after approval. Verify the restored Dev render and unchanged peers. Follow section 12 to advance the release pin to the new revert commit and reconcile the existing parent. Confirm all four comparisons in section 10. An old snapshot can unintentionally undo other environments' changes.
7. Repeat section 11 for the approved recovery diff. Verify applied revisions, sync and health.
8. Verify Deployment image digest, ready replicas, Service endpoints and HTTP SLIs.
9. Record detection time, recovery time, root cause and preventive checks.

Do not use `helm rollback` or untracked `kubectl rollout undo` as the standard recovery path for Argo CD-owned resources.

## 15. Phase 12 — Unexpected Application generation

**Scenario:** An ApplicationSet inventory change creates a fifth Application.

1. Identify the live parent UID, release commit, List inputs and values commit. Restrict sync access to the unexpected child immediately.
2. Compare expected and actual generated Application names/destinations.
3. Confirm auto-sync remains disabled.
4. Verify AppProject and Kubernetes RBAC prevent unauthorized deployment.
5. Stop promotion. Revert the generator change via an approved release MR and reconcile the parent. Effective `create-update` can retain the fifth child.
6. Inspect owner references, deletion policy and finalizers **before** deleting anything.
7. Obtain separate approval for targeted retirement or ownership transfer of the stale child and any affected resources. Verify section 10 and audit actual sync history and remaining workloads before closure.
8. Add CI allowlist checks and an alert on generated Application count.

Never delete the entire ApplicationSet as a quick fix. Generator and Application deletion behavior can be destructive.

## 16. Troubleshooting decision tree

```text
Unexpected generated Application count?
  -> ApplicationSet generator, template, Git inventory, ownership
Application source comparison failed?
  -> Chart URL/version, Git ref, $values path, credentials, TLS
Application destination denied?
  -> AppProject and Kubernetes RBAC
Application OutOfSync but Healthy?
  -> Pending manual sync, live drift, desired changes
Application Synced but Degraded?
  -> Image, probes, Pods, Service endpoints, runtime dependencies
Application Healthy but user impact?
  -> HTTP errors, latency, traffic path, dependencies, SLO
Unexpected delete/prune candidate?
  -> STOP: source changes, finalizers, ownership, PVC retention
```

Avoid force sync, disabling security controls or unapproved production patches.

## 17. Operational observability

| Metric or event | Why it matters |
| --- | --- |
| ApplicationSet controller availability | Generated Application lifecycle |
| Expected vs actual generated Application count | Inventory integrity |
| GitLab source fetch errors | Repository access failures |
| Helm chart fetch/render duration | Repo-server bottlenecks |
| Application comparison errors | Desired-state resolution failures |
| Application OutOfSync duration | Pending sync or drift |
| Application Degraded duration | Runtime reliability |
| AppProject denials | Policy enforcement |
| Unexpected resource deletion | Destructive change detection |
| Kubernetes Pod/endpoint health | Workload availability |
| HTTP error rate/p95/p99 | User-facing SLO |
| GitLab MR and Argo CD audit events | Change accountability |

Set thresholds from measured baselines. Pending manual sync is not automatically an incident.

## 18. Reliability, HA and capacity review

Check Argo CD controller and repo-server CPU/memory, reconciliation queues, GitLab API load, registry availability, network egress, DNS/TLS trust and Kubernetes API throttling. Validate backup/recovery of Applications, AppProjects, ApplicationSets and controller configuration. Secrets must be recoverable through the approved external secret store.

An Argo CD control-plane outage can stop reconciliation while existing Pods continue serving. Avoid emergency changes that create an application outage.

## 19. Security review

**Critical controls:**

- Protected GitLab branches and CODEOWNERS for ApplicationSet/Project files.
- Read-only, scoped GitLab/Helm repository credentials.
- Trusted TLS/SSH endpoints and restricted egress.
- Approved chart versions and immutable image digests.
- AppProject source and destination allowlists.
- Kubernetes RBAC/admission enforced independently.
- Manual production sync and reviewed change approvals.
- No unauthorized ApplicationSet generators or cluster registrations.
- No shared-resource ownership collisions.
- Manual sync only throughout this exercise.
- No plaintext secrets in Git, Helm values or evidence.

Failure of any critical control means **NOT READY**, regardless of numeric score.

## 20. EKS, AKS and GKE alignment

The ApplicationSet and multi-source design is cloud-independent. Run this same one-cluster/four-namespace lab on EKS, AKS or GKE. Cloud-specific implementation differs for workload identity, private network access, registries, DNS, secrets and admission.

| Concern | EKS | AKS | GKE |
| --- | --- | --- | --- |
| Identity | Pod Identity / IRSA | Entra Workload ID | Workload Identity Federation |
| Registry | ECR | ACR | Artifact Registry |
| Secrets | AWS Secrets Manager | Azure Key Vault | Secret Manager |
| Cluster connectivity | VPC/IAM/Kubernetes RBAC | VNet/Entra/Kubernetes RBAC | VPC/IAM/Kubernetes RBAC |

Do not interpret Dev/Test/Staging/Prod as separate clusters. Fleet deployment and cross-cluster governance are covered later.

## 21. Scored SRE assessment

| Category | Points |
| --- | ---: |
| Architecture and ownership boundaries | 10 |
| GitLab source, chart version and image integrity | 10 |
| AppProject, RBAC and repository security | 15 |
| ApplicationSet generator correctness | 15 |
| Multi-source Helm values and rendering | 10 |
| Four-environment promotion governance | 10 |
| Sync, health, runtime and SLO validation | 10 |
| Failure injection and GitOps recovery | 10 |
| Observability, HA and runbook | 5 |
| Evidence and reviewer sign-off | 5 |
| **Total** | **100** |

Require live lab generation, Dev deployment, runtime measurements and controlled Dev recovery. Document all four promotion decisions and perform at least four drills, including recovery. Label offline and tabletop results explicitly. Record any unexecuted promotion as NOT TESTED. Do not claim a four-environment rollout without live evidence for every gate.

Apply these rules in order.

1. **NOT READY** if a critical control or required test fails.
2. **INCOMPLETE** if required tests, critical checks, evidence or sign-off are missing.
3. **NOT READY** if the completed assessment scores below 85.
4. **PASS** otherwise. A capstone pass does not authorize production deployment.

## 22. Evidence worksheet

Create `docs/capstone-evidence.md`:

```markdown
# Chapter 045 — Application Operations Capstone Evidence

Date:
Operator:
Reviewer:
Change ID:
Cluster/context:
Argo CD version:
AppProject:
ApplicationSet:
Generator type:
Expected Application count:
Actual Application count:
Generated Application names:
Destination namespaces:
Helm chart source and version:
Chart package digest/provenance:
GitLab values source and resolved commit:
Verified image digest:
Repo credentials/TLS review:
AppProject/Kubernetes RBAC review:
Offline Helm render:
Source collision check:
Dev diff review:
Dev sync status:
Dev health status:
Deployment/Service endpoints:
Application HTTP SLO:
Test/Staging/Prod promotion gates:
Failure tests completed:
Values revert commit and release pin commit:
Compared and applied revision pairs per environment:
Recovery duration:
ApplicationSet deletion/finalizer review:
Monitoring and backup owners:
Open risks:
Score / 100:
Critical controls PASS/FAIL/NOT TESTED:
Decision: PASS / NOT READY / INCOMPLETE
```

## 23. Acceptance checklist

- [ ] Correct cluster context and four-namespace topology verified.
- [ ] Argo CD and ApplicationSet controllers healthy.
- [ ] Approved Helm chart and GitLab values sources accessible.
- [ ] Chart version, Git commit and image digest captured.
- [ ] AppProject and Kubernetes RBAC reviewed.
- [ ] Exactly four Applications generated without ownership collisions.
- [ ] ApplicationSet deletion/finalizer risks documented.
- [ ] Four Helm values overlays render and validate.
- [ ] Dev sync/health/runtime SLOs tested.
- [ ] Promotion gates require independent approvals.
- [ ] All children remain manual with no automated prune or self-heal.
- [ ] At least four drills performed with execution mode and evidence recorded.
- [ ] GitOps revert restores last-known-good runtime state.
- [ ] Monitoring, HA, backup and recovery owners assigned.
- [ ] Reviewer records score and final decision.

## 24. Cleanup and handoff

Preserve evidence, GitLab MRs, audit logs and runbooks. For disposable resources, use an approved cleanup plan that checks ApplicationSet ownership, Application finalizers, cascade behavior, PVC retention and shared-resource dependencies. **Never delete the Argo CD namespace, CRDs or production resources as routine lab cleanup.**

Handoff to the on-call team must include repository owners, chart/version locking policy, generator inventory validation, AppProject boundaries, alerts, escalation contacts and tested GitOps recovery steps.

## 25. Knowledge assessment

1. What is the distinction between ApplicationSet generation and Application reconciliation?
2. Why is one cluster with four namespaces not equivalent to four independent clusters?
3. How does `$values` resolve across sources?
4. Why must chart version and values Git commit be recorded together?
5. What security risks arise from a Git file or Cluster generator?
6. Why must AppProject controls be backed by Kubernetes RBAC?
7. Why can an Application be Synced and Degraded?
8. What happens when multiple sources render the same resource?
9. Why does `applicationsSync: create-update` not guarantee deletion safety?
10. How do you stop an unauthorized fifth Application from reaching production?
11. Why should Argo CD-owned Helm applications recover through Git revert?
12. What evidence proves a production promotion meets its SLO?

## 26. Part 09 completion

Part 09 — Argo CD Applications and ApplicationSets:

- **041:** Application Architecture, Sources, Destinations and Multi-Environment Design.
- **042:** ApplicationSets, Generators, Templates and Automated Application Provisioning.
- **043:** ApplicationSet Git and Cluster Generators for Multi-Environment Operations.
- **044:** Multi-Source Applications, Helm Values Repositories and ApplicationSet Governance.
- **045:** Applications and ApplicationSets Production Operations Capstone.

## Official references

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Multiple sources](https://argo-cd.readthedocs.io/en/stable/user-guide/multiple_sources/)
- [Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Sync command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_sync/)
- [Diff command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_diff/)
- [Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Controller policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Deletion and retention](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)
- [List generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-List/)

---

[← Previous · 044](044-argocd-multi-source-applications-helm-values-repositories-applicationset-governance.md) · [GitOps index](../README.md) · [Next · 046 →](../10-argocd-security-multitenancy-ha/046-argocd-enterprise-rbac-sso-appproject-security-multitenancy.md)
