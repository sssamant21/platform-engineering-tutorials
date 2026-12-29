# Chapter 042 — Argo CD ApplicationSets, Generators, Templates and Automated Application Provisioning

**Part 09 — Argo CD Applications and ApplicationSets** | **Chapter 042 of 100**  
**Audience:** SRE, platform infrastructure and Kubernetes administrators  
**Prerequisites:** Chapters 036–041, the [Chapter 040](../08-argocd-fundamentals-installation/040-argocd-installation-application-operations-recovery-capstone.md)–041 checkout and an approved GitOps repository. Live work also requires an authorized Argo CD installation  
**Reference design:** One Kubernetes cluster, Argo CD in `argocd`, workloads in `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`.

> **Safety:** ApplicationSets create and update Application resources automatically. A template or generator change can affect many environments at once. First inspect generator output, use a disposable lab, keep Application sync manual, disable pruning and self-heal, and do not delete a production ApplicationSet without understanding Application ownership and deletion policy. Never put credentials in generator templates or Git.

## 1. Learning objectives

By completing this chapter you will:

1. Explain the ApplicationSet controller and its relationship to Application reconciliation.
2. Choose List, Git, Cluster and Matrix/Merge generators appropriately.
3. Design a deterministic template that creates four Applications in one cluster.
4. Separate environment metadata, Helm values and promotion policy.
5. Validate generated Applications and avoid naming/destination collisions.
6. Understand requeue intervals, Git polling/webhooks and generator refresh.
7. Control ApplicationSet modification and generated Application permissions.
8. Troubleshoot generator errors, template rendering and reconciliation.
9. Recover from bad generator changes through GitOps.
10. Produce an operational acceptance record with safety evidence.

## 2. Architecture and ownership

```text
GitLab CI: build/test/scan/sign ONCE
             |
    image@sha256:<digest>
             |
      Reviewed GitOps repo
             |
   ApplicationSet definition
             |
   ApplicationSet controller
      generator + template
             |
       FOUR Applications
          |   |   |   |
       dev test stage prod
             |
    Argo CD application controller
             |
      Kubernetes API
             |
         ONE cluster
```

**ApplicationSet controller:** Generates and maintains `Application` objects. **Application controller:** Compares each Application's rendered desired manifests with Kubernetes and performs authorized sync. ApplicationSet itself does not deploy Pods.

An AppProject constrains allowed source repositories and destination namespaces; Kubernetes RBAC and admission policies must independently constrain controller permissions.

## 3. When to use ApplicationSets

Use ApplicationSets when a platform manages many similarly structured Applications across environments, clusters, tenants or repositories. For four fixed namespaces, a List generator is an understandable starting point. ApplicationSets are not mandatory: four explicitly reviewed Application manifests may be simpler when production requires different ownership or approval gates.

| Method | Best use | Operational risk |
| --- | --- | --- |
| Explicit Applications | Few Apps, highly individualized policy | Repetitive configuration |
| List generator | Fixed approved environment inventory | Wrong list entry impacts destination |
| Git directory/file generator | App inventory in Git | Untrusted Git changes can create Apps |
| Cluster generator | Fleet inventory based on registered clusters | Label/credential drift, unintended targets |
| Matrix generator | Cartesian product of generator outputs | Unexpected multiplication of Applications |
| Merge generator | Combine generator parameter sets | Override precedence and missing keys |

Choose the least complex generator that meets governance requirements.

## 4. Generator mechanics

ApplicationSet evaluation follows:

1. Read generator configuration and discover parameter sets.
2. Render an Application template once for each parameter set.
3. Create/update/delete generated Applications according to ApplicationSet reconciliation and policy.
4. Let the Application controller compare/sync those Applications separately.

**Important:** Application deletion and workload pruning are separate operations. Depending on finalizers, ownership and policy, removing an Application may cascade to managed resources. Test deletion behavior in a disposable environment before adopting it.

## 5. Reference GitOps repository layout

```text
demo-gitops/
├── charts/
│   ├── demo-app/         # chart, lock, schema, defaults and templates
│   └── platform-common/  # reviewed library
├── environments/         # dev, test, staging and prod each have values.yaml
├── projects/demo-platform.yaml
├── apps/                 # four offline reference files only
├── applicationsets/demo-environments.yaml
├── tests/                # previous preflight scripts and check-set.py
└── docs/
    ├── promotion-policy.md
    ├── generator-change-runbook.md
    └── evidence.md
```

Use the [Chapter 041](041-argocd-application-architecture-sources-destinations-multi-environment-design.md) checkout. Keep `apps/` as offline comparison fixtures, outside any path reconciled by a parent Application. If explicit Applications already exist, do not run the live creation exercise in that instance. Use an empty disposable instance or follow a separately reviewed migration. Editing the List definition in Git affects the controller only when the updated definition reaches Kubernetes.

## 6. Lab A — Preflight (read-only)

For live checks use the verified Bash helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md). Use an authorized platform identity. The Dev operator in Chapter 037 has no ApplicationSet management grant.

```bash
lab_kube get crd applicationsets.argoproj.io
lab_kube get pods,deployments -n argocd
lab_kube get appprojects.argoproj.io demo-platform -n argocd
lab_kube get applications.argoproj.io -n argocd
lab_kube get applicationsets.argoproj.io -n argocd
```

Review controller permissions, effective policy flags and the installed CRD. Check the four namespaces and confirm the Project allows the repository, destinations and required kinds. Stop if inventory is incomplete or existing owners overlap. Offline users can skip this section.

## 7. Lab B — First List generator

`applicationsets/demo-environments.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: demo-environments
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions: ["missingkey=error"]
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
      source:
        repoURL: https://gitlab.example.com/platform/demo-gitops.git
        targetRevision: main
        path: charts/demo-app
        helm:
          valueFiles:
            - '../../environments/{{ .name }}/values.yaml'
      destination:
        server: https://kubernetes.default.svc
        namespace: 'demo-{{ .name }}'
  syncPolicy:
    applicationsSync: create-update
    preserveResourcesOnDeletion: true
```

The only variable is the environment name. Keep the Project, cluster, repository and chart fixed. The Helm release defaults to each generated Application name. Replace the training URL consistently in all approved definitions and checks before live use.

Two policies act at different levels.

- **ApplicationSet policy** under `spec.syncPolicy` requests creation and updates without routine deletion of Applications removed from the list. Verify the controller's effective `--policy` and `--enable-policy-override` settings. An explicit controller policy can take precedence. Per-set overrides are disabled by default. If the requested policy is ineffective, stop before creation.
- **Application sync policy** belongs under `spec.template.spec.syncPolicy`. This template omits it, keeping workload sync manual. Manual sync does not prevent the generator from changing Application definitions.

Deleting the parent can still garbage-collect child Applications through owner references. For new children, `preserveResourcesOnDeletion: true` prevents the controller from adding the Argo CD resource deletion finalizer. Inspect actual finalizers, especially on existing children. Retained workloads can become unmanaged. Neither policy protects against every pruning or deletion path.

## 8. Understand the generated output

The List generator yields:

| Generator `name` | Generated Application | Destination | Helm values |
| --- | --- | --- | --- |
| dev | `demo-app-dev` | `demo-dev` | `../../environments/dev/values.yaml` |
| test | `demo-app-test` | `demo-test` | `../../environments/test/values.yaml` |
| staging | `demo-app-staging` | `demo-staging` | `../../environments/staging/values.yaml` |
| prod | `demo-app-prod` | `demo-prod` | `../../environments/prod/values.yaml` |

All four Applications target **the same Kubernetes cluster** via `https://kubernetes.default.svc`. They are not four clusters or four Argo CD installations.

## 9. Lab C — Compare template output offline

Save as `tests/check-set.py`. This small checker accepts only the literal `{{ .name }}` substitution in section 7. It deliberately rejects changes to the four-element list or its order. Keep new ApplicationSet-specific test files outside the reference `apps/` directory. The independently checked Chapter 040 files are the expected output. This is a fixture comparison, not an implementation of the ApplicationSet controller.

```python
from pathlib import Path
import yaml

class Unique(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError("Duplicate YAML key")
        return result

def load(path):
    file = Path(path)
    if file.resolve(strict=True) != Path.cwd() / file:
        raise ValueError("Redirected fixture")
    return yaml.load(file.read_text(encoding="utf-8"), Loader=Unique)

def check(ok, reason):
    if not ok:
        raise SystemExit(reason)

def expand(value, env):
    if isinstance(value, str):
        value = value.replace("{{ .name }}", env)
        check("{{" not in value and "}}" not in value, "Unsupported expression")
    elif isinstance(value, list):
        return [expand(item, env) for item in value]
    elif isinstance(value, dict):
        return {k: expand(v, env) for k, v in value.items()}
    return value

doc = load("applicationsets/demo-environments.yaml")
check(set(doc) == {"apiVersion", "kind", "metadata", "spec"} and
      doc["apiVersion"] == "argoproj.io/v1alpha1" and doc["kind"] == "ApplicationSet" and
      doc["metadata"] == dict(name="demo-environments", namespace="argocd"), "Identity")
spec = doc["spec"]
check(set(spec) == {"goTemplate", "goTemplateOptions", "generators", "template", "syncPolicy"}
      and spec["goTemplate"] is True and spec["goTemplateOptions"] == ["missingkey=error"],
      "Unexpected template settings")
check(spec["syncPolicy"].get("preserveResourcesOnDeletion") is True and
      spec["syncPolicy"] == dict(applicationsSync="create-update", preserveResourcesOnDeletion=True),
      "Retention policy")
envs = ("dev", "test", "staging", "prod")
expected = [{"name": e} for e in envs]
check(spec["generators"] == [{"list": {"elements": expected}}], "Inventory or order changed")
for env in envs:
    name = "demo-app-" + env
    generated = expand(spec["template"], env)
    check(set(generated) == {"metadata", "spec"}, "Unexpected template fields")
    generated.update(apiVersion=doc["apiVersion"], kind="Application")
    expected_source = dict(repoURL="https://gitlab.example.com/platform/demo-gitops.git",
                           path="charts/demo-app", targetRevision="main",
                           helm=dict(valueFiles=[f"../../environments/{env}/values.yaml"]))
    target = dict(server="https://kubernetes.default.svc", namespace="demo-" + env)
    check(generated["metadata"] == dict(name=name, namespace="argocd") and
          generated["spec"] == dict(project="demo-platform", source=expected_source,
                                    destination=target), "Unexpected child contract")
    check(generated == load(f"apps/{name}.yaml"), f"{name}: template mismatch")
    print(name, generated["spec"]["destination"]["namespace"])
```

Run in a disposable checkout with Bash, Python 3.10+, PyYAML and Helm. Use the scripts from Chapters 040 and 041.

```bash
set -eu -o pipefail
bash tests/preflight.sh
python tests/check-set.py
python tests/ownership.py
```

Expect four matching definitions and 20 distinct rendered workload resources across all environments. Do not deploy the synthetic image.

## 10. Lab D — Preview and inspect generation (disposable only)

Server-side dry run checks API validation and admission. It does not execute the controller. In Argo CD v3.6.7, `argocd appset generate` requires a configured Argo CD server. Only send an approved manifest to the verified lab endpoint. Keep output in a private terminal.

```bash
setfile=applicationsets/demo-environments.yaml
lab_kube create --dry-run=server --validate=strict -n argocd -f "$setfile"
lab_argo appset generate "$setfile" --appset-namespace argocd -o yaml
```

Compare all four results with section 8, including repository, revision, chart, values, project and manual policy. Verify the effective retention settings. Confirm no matching Application or ApplicationSet exists, including objects managed by another controller. If an object exists, stop. The following block is for a new, explicitly authorized disposable installation only.

```bash
created_uid=$(lab_kube create -n argocd -f "$setfile" -o jsonpath='{.metadata.uid}')
printf 'Record parent UID: %s\n' "${created_uid:?missing parent UID}"
lab_kube get applicationsets.argoproj.io demo-environments -n argocd \
  -o jsonpath='{.metadata.uid}{"\n"}{.status.conditions[*].type}{"\n"}'
```

Wait for reconciliation. Use jq to check the child inventory against the parent's UID. Retry the read after investigating any mismatch. Do not retry creation.

The API should return one list of children. With jq, `-s` collects all input documents so the check can reject an empty or combined response. Require the expected ApplicationSet API version, controller and UID on each child.

```bash
parent_uid=$(lab_kube get applicationsets.argoproj.io demo-environments -n argocd \
  -o jsonpath='{.metadata.uid}')
[[ "$parent_uid" == "${created_uid:?use the recorded parent UID}" ]] || exit 1
lab_kube get applications.argoproj.io -n argocd -o json |
  jq -se --arg uid "${parent_uid:?missing parent UID}" '
    select(length == 1) | .[0] |
    [.items[] | select(any(.metadata.ownerReferences[]?;
      .apiVersion == "argoproj.io/v1alpha1" and .kind == "ApplicationSet" and .name == "demo-environments" and
      .controller == true and .uid == $uid))] as $children |
    ([$children[].metadata.name] | sort) ==
      ["demo-app-dev","demo-app-prod","demo-app-staging","demo-app-test"] and
    all($children[];
      (.metadata.name | sub("^demo-app-"; "")) as $e |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.namespace == "argocd" and .metadata.deletionTimestamp == null and
      (.metadata.ownerReferences | length) == 1 and .operation == null and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and
      .spec.project == "demo-platform" and
      .spec.destination == {server:"https://kubernetes.default.svc",namespace:("demo-" + $e)} and
      .spec.source == {repoURL:"https://gitlab.example.com/platform/demo-gitops.git",
        path:"charts/demo-app",targetRevision:"main",
        helm:{valueFiles:[("../../environments/" + $e + "/values.yaml")]}} and
      (.spec.sources // []) == [] and (.spec.syncPolicy // {}) == {} and
      (.spec.ignoreDifferences // []) == [] and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0 and
      ((.metadata.finalizers // []) | length) == 0)'
```

A true result confirms only these fields. Also check controller conditions, resolved sources, tracking configuration and pending operations. Generated Applications may be OutOfSync before the first authorized deployment.

## 11. Lab E — Review and sync Dev only

Chapter 039 checks a standalone Application and rejects any owner. For this generated child, replace only its entire `verify_target` function in section 9 with the version below before running the block. Keep the other functions, approval prompts and revision checks. Use the UID verified against the original creation record above. If you changed the example repository URL, update the exact source checks consistently.

```bash
verify_target() {
  lab_argo app get "$app" --app-namespace argocd --refresh -o json |
    jq -se --arg uid "${parent_uid:?verify the parent first}" --arg repo "$repo" --arg rev "$revision" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == "demo-app-dev" and .metadata.namespace == "argocd" and
      .metadata.deletionTimestamp == null and
      (.metadata.ownerReferences | length) == 1 and
      (.metadata.ownerReferences[0] | .controller == true and .apiVersion == "argoproj.io/v1alpha1" and .kind == "ApplicationSet" and
       .name == "demo-environments" and .uid == $uid) and
      (.metadata.finalizers // []) == [] and
      .spec.project == "demo-platform" and
      .spec.destination == {server:"https://kubernetes.default.svc",namespace:"demo-dev"} and
      .spec.source == {repoURL:$repo,targetRevision:"main",path:"charts/demo-app",
        helm:{valueFiles:["../../environments/dev/values.yaml"]}} and
      (.spec.sources // [] | length) == 0 and
      (.spec.syncPolicy // {}) == {} and
      (.spec.ignoreDifferences // [] | length) == 0 and
      .operation == null and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and
      .status.sync.revision == $rev and
      (.status.sync.status == "Synced" or .status.sync.status == "OutOfSync") and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0
    ' >/dev/null
}
```

Use the reviewed SHA and diff procedure in [Chapter 039](../08-argocd-fundamentals-installation/039-argocd-application-creation-synchronization-health-drift-detection.md) sections 9–10 for the generated Dev Application. Set `app=demo-app-dev`, `ns=demo-dev` and `workload=demo-app-dev-demo-app` in the verified session. Skip standalone Application creation. The ApplicationSet owns the definition. Stop if an unexpected source override, automated sync, pending operation or destructive change appears. Obtain separate approval for the exact Dev sync and confirm the applied revision, endpoints and user-facing health.

Leave Test, Staging and Production unsynchronized in this exercise. Fix generated specifications through the reviewed parent or its input, since direct edits can be overwritten.

## 12. Git directory generator

The following sections describe alternative generator fragments. Do not append them to the List exercise. To try directory discovery in a separate training copy, create one directory per environment under `inventory/`, each with a tracked file. Replace the `generators` field under `spec` and change every `{{ .name }}` in the template to `{{ .path.basename }}`.

```yaml
generators:
  - git:
      repoURL: https://gitlab.example.com/platform/demo-gitops.git
      revision: main
      directories:
        - path: inventory/*
```

This can discover application directories automatically. **Security:** A Git change adding a directory could create a new Application. Restrict who can modify generator configuration and discovered paths. Validate generated names, destinations and Project constraints.

Use a deterministic naming convention; avoid directory names that could produce invalid Kubernetes resource names.

## 13. Git file generator

An alternative is one JSON file per environment in a dedicated directory, for example `inventory/dev.json` containing `{"name":"dev"}`. Keep the original `{{ .name }}` template and replace the generator list.

```yaml
generators:
  - git:
      repoURL: https://gitlab.example.com/platform/demo-gitops.git
      revision: main
      files:
        - path: inventory/*.json
```

Require exactly one string field `name` with a value in the approved inventory. Reject extra fields and duplicate or missing environments in CI. Test the actual matched paths because file globbing can include unintended files.

**Governance:** Do not let arbitrary Git file contents choose privileged AppProjects, cluster API servers or sensitive namespaces.

## 14. Cluster generator

The Cluster generator discovers Argo CD-registered clusters, often filtered by labels. This is useful for EKS, AKS and GKE fleet operations but is **not needed** for the four-namespace single-cluster reference lab.

This independent fragment requires a fleet-specific template using the registered cluster parameters. Cluster names are not environment names.

```yaml
generators:
  - clusters:
      selector:
        matchLabels:
          platform.example.com/gitops-enabled: "true"
```

A label change or cluster registration change can affect many generated Applications. Protect cluster Secrets, labels and generator configuration. The local cluster may not appear in label-selected results unless it is explicitly represented by a cluster Secret; verify the installed version's behavior.

## 15. Matrix and Merge generators

**Matrix** combines two child generators. For independent inputs it produces a Cartesian product. For example, three apps × four environments can create twelve Applications. Before rollout, calculate the expected count and verify that no combination targets a prohibited namespace.

**Merge** starts with the first generator. Later matching records override earlier fields. Unmatched override records are discarded. Use unique top-level merge keys. Nested merge keys are unsupported with Go templating.

Prefer a simple List generator until the number of Applications and governance requirements justify more complex composition.

## 16. Go templates and missing keys

The section 7 template uses these settings.

```yaml
spec:
  goTemplate: true
  goTemplateOptions:
    - missingkey=error
```

Go templates evaluate each string field independently. Use `{{ .name }}` for the List element. A direct missing key fails with this option. An empty string still requires input validation. Do not put a template string in a boolean or object field or span control blocks across fields. Test with the installed controller.

## 17. Generator refresh and reconciliation

Generator outputs can change because of:

- Git commits adding/removing environment records.
- Repository polling or webhook refresh.
- Cluster Secret registration or label changes.
- ApplicationSet template updates.
- Controller restart or cache refresh.

The fixed List has no Git discovery poll. A change to the chart branch is handled by the Application controller. Git generators normally poll every 180 seconds unless configured otherwise through `requeueAfterSeconds` or controller defaults. Cache behavior can delay visibility. Configure the ApplicationSet webhook specifically for generator refresh. Reconciliation is eventually consistent. Do not promise an exact propagation time without measuring the deployed release and configuration. Monitor ApplicationSet controller errors, generated Application counts and reconciliation latency.

## 18. Security and policy boundaries

ApplicationSets introduce an additional trust boundary: the generator/template can create Applications, and Applications can deploy Kubernetes resources.

Protect:

1. GitLab protected branches and CODEOWNERS for ApplicationSet definitions.
2. Argo CD RBAC for ApplicationSet create/update/delete.
3. AppProject source, destination and resource restrictions.
4. Controller Kubernetes RBAC.
5. Cluster registration credentials and labels.
6. Repository credentials and external secrets.
7. Application naming and resource ownership.
8. Deletion, pruning and finalizer behavior.

Avoid granting developers arbitrary control over `spec.template.spec.project` or `destination.server`. Validate the selected Argo CD version's ApplicationSet security guidance before delegating generator changes.

## 19. Drift and ownership collisions

An ApplicationSet manages Application objects. The Application controller manages Kubernetes resources described by those Applications.

Collision scenarios:

- An explicit Application and an ApplicationSet both manage the same Application.
- Two generated Applications render the same Kubernetes resource.
- A generator rename changes an Application name, leaving the old Application subject to deletion/retention policy.
- Two chart releases use identical names in the same namespace.
- A Project restriction is loosened unintentionally.

Before adoption, inspect `ownerReferences`, generated names, target namespaces and rendered resource identities. Consider `FailOnSharedResource=true` as a defense-in-depth sync option where supported, but test it before production.

## 20. Failure injection lab

Perform in an approved disposable scope:

| Test | Fault | Expected observation | Recovery |
| --- | --- | --- | --- |
| 1 | Missing List generator parameter | Template/render error or invalid Application | Restore required key |
| 2 | Duplicate generated Application name | Collision/conflict | Enforce unique naming |
| 3 | Missing values file | Application manifest-generation error | Correct chart-relative file |
| 4 | Unauthorized destination | AppProject blocks Application sync | Restore allowed namespace |
| 5 | Invalid Git revision | Source comparison error | Restore reviewed revision |
| 6 | Unapproved extra environment | Unexpected generated Application | Reject MR and revert |
| 7 | Deleted generator entry | Potential Application removal/retention | Stop; review deletion policy |
| 8 | Controller unavailable (tabletop) | Generation delayed | Restore controller and validate backlog |

Do not simulate deletion by removing a production generator entry. Tabletop exercises count only as simulations, not live recovery validation.

## 21. Incident runbook — Unexpected Applications generated

**Scenario:** A merged generator change unexpectedly creates an Application targeting an unauthorized namespace.

1. Confirm cluster context, ApplicationSet name, Git commit and change owner.
2. Stop any unauthorized synchronization; assess whether generated Applications have auto-sync enabled.
3. Inspect generator inputs, template and expected Application count.
4. Check whether Project, admission and Kubernetes RBAC blocked changes. Inspect actual resources for impact.
5. Capture controller events and sanitized logs.
6. Revert the offending GitOps commit through an approved MR.
7. Review ApplicationSet deletion policy, owner references and finalizers **before** removing any Application.
8. Reconcile and compare the inventory by owner UID. Under effective create-update policy a reverted entry can leave an extra Application. Resolve it through an approved ownership and retention review.
9. Verify workloads and SLOs remain healthy.
10. Document root cause, blast radius, recovery and preventive CI policy.

Never blindly delete an ApplicationSet to fix unexpected generation.

## 22. SRE operational observability

| Signal | Purpose |
| --- | --- |
| ApplicationSet controller availability | Generation control plane health |
| Generator evaluation errors | Invalid Git/cluster metadata |
| Expected vs actual Application count | Missing or unexpected targets |
| Reconciliation duration | Controller backlog |
| Generated Application OutOfSync | Pending or failed deployment |
| Generated Application Degraded | Runtime problems |
| AppProject destination denial | Policy enforcement |
| Unexpected Application deletion | Destructive change detection |
| GitLab MR and audit events | Traceability |
| HTTP error rate/p95/p99 | User-facing SLO impact |

Define alerts based on measured baselines and distinguish intentional manual-sync waiting from incidents.

## 23. EKS, AKS and GKE considerations

ApplicationSet templates can target EKS, AKS and GKE clusters when those clusters are securely registered with Argo CD. The same generator pattern applies, but cloud workload identity, private API endpoints, DNS, registry authentication and RBAC differ.

This chapter **does not** provision multiple clusters. The lab deliberately targets one cluster and four namespaces; fleet patterns appear in later chapters.

## 24. Acceptance checklist

- [ ] ApplicationSet controller and CRD verified.
- [ ] Existing Application ownership reviewed.
- [ ] List generator creates exactly four expected Application definitions.
- [ ] All four targets belong to the same approved cluster.
- [ ] Source repository and chart-relative values paths validated.
- [ ] Generated Applications use manual sync, no prune/self-heal.
- [ ] AppProject limits sources/destinations.
- [ ] Dev diff reviewed and sync tested only with authorization.
- [ ] Git/Cluster/Matrix/Merge generator risks understood.
- [ ] Template style and missing-key handling documented.
- [ ] Deletion policy and finalizers reviewed.
- [ ] At least three failure scenarios tested or marked not tested.
- [ ] Incident recovery and monitoring evidence captured.

## 25. Evidence worksheet

```text
CHAPTER 042 — APPLICATIONSETS
Date:
Operator/reviewer:
Cluster/context:
Argo CD version:
ApplicationSet controller status:
GitLab repository:
Source commit:
Generator type:
Template mode (fasttemplate / Go):
Expected Application count:
Actual Application count:
Generated names:
Destination namespaces:
AppProject:
Helm chart version:
Verified image digest:
Manual sync policy:
Dev sync/health:
Controller reconciliation metrics:
Ownership/finalizer review:
Failure tests:
Recovery Git commit:
SLO evidence:
Open risks:
Decision: PASS / NOT READY / NOT TESTED
```

## 26. Knowledge checks

1. What does the ApplicationSet controller do that the Application controller does not?
2. Why is a List generator suitable for four fixed environments?
3. How can a Git directory generator create unexpected Applications?
4. Why might a Cluster generator omit the local cluster?
5. What is the risk of a Matrix generator?
6. What changes when `goTemplate: true` is enabled?
7. Why does `applicationsSync: create-update` not guarantee workload retention after ApplicationSet deletion?
8. How do AppProjects limit generator-created Applications?
9. What is the danger of duplicate Application names or resource ownership?
10. How should an SRE recover from a bad generator change?

## 27. Completion

**Pass:** You can safely generate four manual-sync Applications from a List generator, validate source/destination policy, inspect generated ownership, and recover from generator failures through reviewed GitOps changes.

## Official references

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Controller modification policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Deletion and retention](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)
- [Go templates](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/GoTemplate/)
- [Git generators](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Git/)
- [Matrix generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Matrix/)
- [Merge generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Merge/)
- [Cluster generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [List generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-List/)
- [ApplicationSet security](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Security/)
- [Preview command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_appset_generate/)

---

[← Previous · 041](041-argocd-application-architecture-sources-destinations-multi-environment-design.md) · [GitOps index](../README.md) · [Next · 043 →](043-argocd-applicationset-git-cluster-generators-multi-environment-operations.md)
