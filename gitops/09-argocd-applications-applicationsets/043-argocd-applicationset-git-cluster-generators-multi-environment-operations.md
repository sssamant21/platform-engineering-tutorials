# Chapter 043 — Argo CD ApplicationSet Git and Cluster Generators for Multi-Environment Operations

**Part 09 — Argo CD Applications and ApplicationSets** | **Chapter 043 of 100**  
**Audience:** SRE, infrastructure and platform operations engineers  
**Prerequisites:** Chapters 036–042; approved Argo CD control plane, GitLab repository and Helm chart  
**Lab topology:** ONE Kubernetes cluster, four namespaces: `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`; Argo CD in `argocd`.

> **Operational safety:** Git and Cluster generators can change the Application inventory when files, directories, registered clusters or labels change. Keep this chapter's deployments in an authorized disposable environment. Use manual Application sync, disable prune and self-heal, protect generator configuration with GitLab approvals, and test deletion/ownership behavior before any production rollout. Never use real credentials in Git or examples.

## 1. Objectives

At completion you can:

1. Explain Git directory and Git file generator discovery.
2. Define schema-validated environment inventory in GitLab.
3. Use Go templates and fail on missing parameters.
4. Compare Git and Cluster generator trust boundaries.
5. Safely filter registered clusters using labels.
6. Design deterministic Application naming and destination policies.
7. Detect unintended Application multiplication, deletion and resource collisions.
8. Troubleshoot generator refresh, repository, RBAC and manifest generation.
9. Implement approval gates, audit evidence and recovery runbooks.
10. Demonstrate a secure four-environment GitOps lab.

## 2. Architecture

```text
                 GitLab GitOps repository
                protected branch + MR review
                           |
          +----------------+----------------+
          |                                 |
   inventory/*.json              environments/* dirs
       Git file generator            Git directory generator
          |                                 |
          +-------------+-------------------+
                        |
                ApplicationSet controller
                generator -> template
                        |
           Application objects in argocd
             dev / test / staging / prod
                        |
               Application controller
                        |
                  Kubernetes API
                        |
                ONE cluster only
       demo-dev demo-test demo-staging demo-prod

  Separate future fleet use case:
  Argo CD registered cluster Secrets -> Cluster generator
  -> filtered cluster inventory -> generated Applications
```

**Separation of responsibility:** The ApplicationSet controller generates Applications; the Application controller reconciles each Application's Kubernetes resources. A GitLab CI pipeline should update approved desired-state files, not require broad production Kubernetes credentials.

## 3. Generator comparison

| Generator | Input | Typical use | Key risk |
| --- | --- | --- | --- |
| Git directory | Directory matches in Git | One Application per app folder | New directory creates unexpected App |
| Git file | Structured JSON/YAML files in Git | Environment/application inventory | Untrusted metadata controls targets |
| Cluster | Argo CD registered cluster Secrets | Multi-cluster fleet | Label or registration changes affect targets |
| List | Explicit inline elements | Fixed four-namespace lab | Manual duplication |
| Matrix | Combinations of two inputs | App × environment | Unexpected scale-up |
| Merge | Keyed parameter overlays | Cluster-specific configuration | Incorrect precedence |

For the one-cluster/four-namespace tutorial, prefer the **Git file generator** when you want inventory changes reviewed in GitLab. The Cluster generator is introduced as a separate, read-only fleet exercise, not as a claim that four namespaces are four clusters.

## 4. Repository layout

Start with the reviewed [Chapter 041](../09-argocd-applications-applicationsets/041-argocd-application-architecture-sources-destinations-multi-environment-design.md) checkout. Retain its four standalone manifests as offline references only. Use a fresh disposable control plane for live work. The List and Git examples generate the same names and cannot manage them together.

```text
demo-gitops/
├── inventory/                 # exactly four JSON files
├── environments/              # dev, test, staging and prod each contain values.yaml
├── charts/                    # demo-app and platform-common
├── apps/                      # reference Application manifests
├── projects/demo-platform.yaml
├── applicationsets/demo-git-environments.yaml
└── tests/                     # earlier preflight scripts and check-git.py
```

Protect inventory, overlays, chart, parent definition, CI configuration and tests through enforced review. Run trusted validation in isolation without deployment credentials.

## 5. Environment inventory files

Save one object per file in UTF-8. Use ordinary files with no subdirectories or links.

| File | Entire JSON object |
| --- | --- |
| `inventory/dev.json` | `{"name":"dev"}` |
| `inventory/test.json` | `{"name":"test"}` |
| `inventory/staging.json` | `{"name":"staging"}` |
| `inventory/prod.json` | `{"name":"prod"}` |

The name determines the Application, namespace and overlay together. A missing-key error catches absent fields. Only the inventory checks enforce allowed values and reject extra fields. Git file globbing varies with controller configuration. A single star can match more deeply than expected under legacy behavior. Reject every unexpected entry in this dedicated directory and compare real preview output before use.

## 6. Lab A — Validate environment inventory before merge

Save section 7 first. Save the following as `tests/check-git.py` and run from the checkout root with Python 3.10+ and PyYAML. This fixture checker accepts only the literal name expression and compares each result with the independently reviewed Application. Its explicit checks remain active under Python optimization. Protect the reference files against unreviewed changes too.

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

doc = load("applicationsets/demo-git-environments.yaml")
check(set(doc) == {"apiVersion", "kind", "metadata", "spec"} and
      doc["apiVersion"] == "argoproj.io/v1alpha1" and doc["kind"] == "ApplicationSet" and
      doc["metadata"] == dict(name="demo-git-environments", namespace="argocd"), "Identity")
spec = doc["spec"]
check(set(spec) == {"goTemplate", "goTemplateOptions", "generators", "template", "syncPolicy"}
      and spec["goTemplate"] is True and spec["goTemplateOptions"] == ["missingkey=error"],
      "Unexpected template settings")
check(spec["syncPolicy"].get("preserveResourcesOnDeletion") is True and
      spec["syncPolicy"] == dict(applicationsSync="create-update", preserveResourcesOnDeletion=True),
      "Retention policy")
envs = ("dev", "test", "staging", "prod")
import json

def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "Duplicate JSON key")
    return result

repo = "https://gitlab.example.com/platform/demo-gitops.git"
git = dict(repoURL=repo, revision="main", files=[dict(path="inventory/*.json")])
check(spec["generators"] == [{"git": git}], "Generator changed")
folder = Path("inventory")
check(folder.is_dir() and not folder.is_symlink(), "Inventory directory")
check({p.name for p in folder.iterdir()} == {e + ".json" for e in envs},
      "Missing or extra entry, including subdirectories")
for env in envs:
    file = folder / (env + ".json")
    check(file.is_file() and not file.is_symlink(), "Inventory must be a regular file")
    obj = json.loads(file.read_text(encoding="utf-8"), object_pairs_hook=unique)
    check(obj == {"name": env}, f"{file}: expected only the matching name")
    overlay = Path("environments") / env / "values.yaml"
    check(overlay.is_file() and overlay.resolve() == Path.cwd() / overlay,
          f"Missing or redirected overlay for {env}")
    name = "demo-app-" + env
    generated = expand(spec["template"], obj["name"])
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

```bash
python tests/check-git.py
```

Windows PowerShell with the Python launcher can use `py -3 tests/check-git.py`. Expect four matching name and namespace pairs. This local comparison cannot establish what the controller actually discovers.

## 7. Git file generator ApplicationSet

Save as `applicationsets/demo-git-environments.yaml`. Replace the training URL consistently in the authorized lab, including checks and reference files. The generator revision selects inventory. The Application target revision selects chart and values. Both track a moving branch here and may resolve at different times. Record both commits and repeat review if either changes.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: demo-git-environments
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions: ["missingkey=error"]
  generators:
    - git:
        repoURL: https://gitlab.example.com/platform/demo-gitops.git
        revision: main
        files:
          - path: inventory/*.json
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

Use Go syntax such as `{{ .name }}` in individual string fields. Leave the release name at its Application default. Omitting automated sync keeps workload delivery manual, while inventory changes can still update Applications.

Verify the controller's effective `--policy` and `--enable-policy-override` settings. A controller policy can take precedence and per-set overrides are disabled by default. Stop unless effective behavior is confirmed. With effective `create-update`, removing an input can leave a stale Application. Deleting the parent can still garbage-collect children. For new children, `preserveResourcesOnDeletion: true` suppresses the Argo CD workload deletion finalizer. Inspect real finalizers and plan for retained, unmanaged workloads.

## 8. AppProject boundary

Reuse the platform-owned `projects/demo-platform.yaml` from Chapter 041 section 8, including its namespaced resource allowlist and empty cluster resource allowlist. Confirm all four destinations and the exact repository. The Project alone cannot enforce the pairing between a file and a namespace. Restrict parent changes and enforce Kubernetes RBAC and admission independently.

## 9. Lab B — Preflight and dry run

Use the reviewed scripts from Chapters 040–041 with Bash and Helm. Expect 20 distinct resources in total. Keep synthetic images offline.

```bash
set -eu -o pipefail
python tests/check-git.py
bash tests/preflight.sh
python tests/ownership.py
```

For live checks use the verified helpers in [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) with an authorized platform identity. Confirm context, namespaces, repository access, installed CRDs, controller readiness and policy. Check for overlapping parents, Applications and workload owners across the managed scope. Stop on any conflict or incomplete visibility.

```bash
lab_kube get crd applicationsets.argoproj.io
lab_kube get pods,deployments -n argocd
lab_kube get appprojects.argoproj.io demo-platform -n argocd
lab_kube get applications.argoproj.io,applicationsets.argoproj.io -n argocd
setfile=applicationsets/demo-git-environments.yaml
lab_kube create --dry-run=server --validate=strict -n argocd -f "$setfile"
lab_argo appset generate "$setfile" --appset-namespace argocd -o yaml
```

Admission dry run cannot evaluate Git. The preview needs an Argo CD server and reads the remote revision. Compare all four complete results with the reviewed reference files in a private session. Verify the approved merge is present and unchanged.

## 10. Lab C — Apply in a disposable cluster

Only after explicit approval and a fresh conflict check, create the new parent once. Never replace the [Chapter 042](042-argocd-applicationsets-generators-templates-automated-application-provisioning.md) parent in place as part of this exercise.

```bash
created_uid=$(lab_kube create -n argocd -f "$setfile" -o jsonpath='{.metadata.uid}')
printf 'Record parent UID: %s\n' "${created_uid:?missing parent UID}"
lab_kube get applicationsets.argoproj.io demo-git-environments -n argocd \
  -o jsonpath='{.metadata.uid}{"\n"}{.status.conditions[*].type}{"\n"}'
```

Wait for reconciliation. Use jq to check the child inventory against the parent's UID. Retry the read after investigating any mismatch. Do not retry creation.

Require one list response and verify the Git generator’s owner reference on each child. Matching a child name alone cannot establish ownership.

```bash
parent_uid=$(lab_kube get applicationsets.argoproj.io demo-git-environments -n argocd \
  -o jsonpath='{.metadata.uid}')
[[ "$parent_uid" == "${created_uid:?use the recorded parent UID}" ]] || exit 1
lab_kube get applications.argoproj.io -n argocd -o json |
  jq -se --arg uid "${parent_uid:?missing parent UID}" '
    select(length == 1) | .[0] |
    [.items[] | select(any(.metadata.ownerReferences[]?;
      .apiVersion == "argoproj.io/v1alpha1" and .kind == "ApplicationSet" and .name == "demo-git-environments" and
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

## 11. Lab D — Review and sync Dev only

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
       .name == "demo-git-environments" and .uid == $uid) and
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

The directory generator discovers paths such as `environments/*`:

```yaml
generators:
  - git:
      repoURL: https://gitlab.example.com/platform/demo-gitops.git
      revision: main
      directories:
        - path: environments/*
```

For this alternative, replace the Git files generator and replace all three `{{ .name }}` expressions with `{{ .path.basename }}`. With Go templates `.path.path` contains the matched directory path. Compare the four derived names against the approved set. Exclude rules win over includes. The `apps/` directory holds files in this checkout.

**Operational risk:** A new directory may generate a new Application. Require GitLab CODEOWNERS approval for the `environments/` tree, validate names and destination allowlists, and alert on unexpected Application count changes.

## 13. Git file generator versus directory generator

| Criterion | Git files | Git directories |
| --- | --- | --- |
| Environment metadata | Explicit JSON/YAML fields | Derived from paths |
| Validation | Schema and allowlist | Path/name rules |
| Change review | File diff with typed fields | Directory changes |
| Best use | Approved environments and policies | Homogeneous application discovery |
| Main risk | Arbitrary parameter values | Accidental new Application |

Prefer files when destination namespace, environment or release governance must be explicit and reviewable.

## 14. Cluster generator: architecture and constraints

Cluster generators discover Argo CD-registered cluster credentials, generally from labeled cluster Secrets in the Argo CD namespace.

Illustrative selector:

```yaml
generators:
  - clusters:
      selector:
        matchLabels:
          platform.example.com/gitops-enabled: "true"
```

For registered clusters, templates can use generator-provided cluster parameters (such as cluster name and API server address), but exact parameters and labels depend on Argo CD version and registration mode. Verify the live generator output and cluster Secret inventory before deploying.

**Important:** The local in-cluster destination may not appear in label-selected results unless explicitly registered with a corresponding Secret. The four-namespace lab does **not** need a Cluster generator.

## 15. Read-only Cluster generator discovery lab

```bash
lab_argo cluster list
lab_kube get applicationsets.argoproj.io -n argocd
```

Use only the verified lab session. Cluster listing does not establish selector membership. Ask the registration owner to verify the opt-in label against approved metadata. Avoid requesting Secret access for this exercise. Record only approved cluster names, API endpoints, labels and registration status. Protect cluster registration, labels and Secrets because they can alter fleet deployment targets.

## 16. Future fleet example: filtered clusters

A conceptual multi-cluster ApplicationSet template can select approved cluster registrations and render one Application per cluster:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: demo-fleet-preview
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions:
    - missingkey=error
  generators:
    - clusters:
        selector:
          matchLabels:
            platform.example.com/gitops-enabled: "true"
  template:
    metadata:
      name: 'demo-fleet-{{.nameNormalized}}'
    spec:
      project: approved-fleet-project
      source:
        repoURL: https://gitlab.example.com/platform/demo-gitops.git
        targetRevision: main
        path: charts/demo-app
        helm:
          valueFiles:
            - ../../environments/dev/values.yaml
      destination:
        server: '{{.server}}'
        namespace: demo-dev
  syncPolicy:
    applicationsSync: create-update
    preserveResourcesOnDeletion: true
```

**Do not apply this example.** Reject duplicate or overlong generated names after normalization and prefixing. Compare each server against the approved fleet inventory. It requires separately approved cluster registrations, a fleet AppProject, destination namespaces and credential controls. Its purpose is to illustrate cluster parameter substitution, not to turn the one-cluster tutorial into a fleet deployment.

## 17. Matrix and Merge considerations

When combining Git metadata with cluster inventory:

- **Matrix** forms combinations. Three independent app inputs and four clusters produce twelve pairs if parameters are compatible. Dependent selectors can reduce that count. Check unique names and resource ownership.
- **Merge** overlays parameter sets by keys; later matching overrides win and unmatched overrides are discarded. Use flat merge keys with Go templates and reject duplicate keys within each input.
- Use explicit environment/cluster allowlists.
- Reject empty or unexpected generator output.
- Prevent duplicate Application names.
- Review which generator parameters are trusted to influence destination and Project.

For production, require a dry-run inventory diff as part of the GitLab MR review process.

## 18. Refresh behavior and webhooks

Git generators poll every three minutes by default. Inspect `requeueAfterSeconds`, controller settings and repo-server cache lifetime. The ApplicationSet webhook endpoint is separate from the Argo CD API webhook. Authenticate GitLab events before enabling it. Do not assume instantaneous discovery. Measure:

- Time from GitLab merge to generator refresh.
- Time to Application object update.
- Time to Application comparison.
- Time to approved sync and health.
- ApplicationSet controller errors/backlog.

A Git webhook can improve responsiveness, but it does not replace source authorization or protected-branch governance.

## 19. Change control for generator inventory

Required GitLab MR checks:

1. Validate inventory JSON/YAML schema.
2. Compare expected Application names before/after.
3. Verify no new destination namespace or cluster.
4. Verify source repository and AppProject remain approved.
5. Validate repository-relative values files.
6. Render Helm manifests offline.
7. Require platform CODEOWNERS approval for generator changes.
8. Require production approval for production inventory changes.
9. Record the exact merged commit and generated Application count.
10. Alert on unexpected generated Application changes.

Never treat a new generator file as a harmless documentation change; it can be an infrastructure deployment instruction.

## 20. Troubleshooting matrix

| Symptom | Likely cause | First check |
| --- | --- | --- |
| No Applications generated | Git fetch, pattern, controller error | ApplicationSet conditions and repo-server |
| Unexpected extra Application | Inventory wildcard or new file | Git diff and expected count |
| Template failure | Missing field or wrong Go syntax | `missingkey=error`, parameters |
| Duplicate Application names | Nonunique template output | Naming logic |
| Destination denied | AppProject restriction | Project and target namespace |
| Missing values file | Wrong relative values path | Helm offline render |
| Cluster generator empty | Selector or local cluster registration | Cluster Secret labels |
| Applications generated but OutOfSync | Manual sync not performed | App diff and policy |
| Application Synced but Degraded | Runtime issue | Pods, probes, registry, endpoints |
| Unexpected deletion risk | Generator removal/owner references | ApplicationSet policy and finalizers |

Do not bypass TLS, grant cluster-admin or delete an ApplicationSet as a first response.

## 21. Failure injection lab (disposable only)

| Scenario | Injection | Expected result | Recovery |
| --- | --- | --- | --- |
| Missing key | Remove `name` from disposable JSON | Template/validation failure | Restore field |
| Invalid namespace | Add `"namespace":"kube-system"` to JSON | CI rejects extra field, template ignores it | Remove field |
| Extra environment | Add `qa.json` | CI rejects unexpected inventory | Remove unapproved file |
| Wrong chart path | Point to nonexistent values | Manifest generation error | Correct path |
| Invalid Git revision | Use nonexistent branch | Repository comparison error | Restore approved revision |
| Wrong cluster selector | Use unmatched label | No matching registered clusters | Fix approved selector |
| Duplicate names | Reuse environment `name` | Validator rejects duplicate | Correct unique name |

Prefer CI validation and tabletop simulation to destructive live tests. Do not remove production generator entries to test deletion.

## 22. Incident runbook — Unexpected Application inventory

**Scenario:** After a GitLab MR merges, the ApplicationSet produces an unauthorized fifth Application.

1. Confirm Argo CD context and affected ApplicationSet.
2. Capture Git commit, MR approver and generator inputs.
3. Compare actual versus approved Application count.
4. Check whether generated Applications are manual-sync and whether any unauthorized sync occurred.
5. Inspect AppProject restrictions and Kubernetes audit evidence.
6. Stop further generator changes; avoid deleting the ApplicationSet blindly.
7. Revert the offending GitLab commit through an approved MR.
8. Review Application owner references, finalizers and deletion behavior.
9. With effective `create-update`, a revert can leave the fifth Application behind. Restrict its sync access, identify any deployed resources and obtain separate approval for targeted retirement or ownership transfer. Verify the four expected children and reconcile any workload impact before closure.
10. Add preventive schema/allowlist and alerting controls.

**Recovery warning:** `applicationsSync: create-update` is not a universal deletion-protection guarantee. Treat ApplicationSet deletion as a potentially destructive operation.

## 23. Observability and SRE alerts

Track:

| Signal | Reason |
| --- | --- |
| ApplicationSet controller availability | Generator control-plane health |
| Generator evaluation failures | Git/schema/template problems |
| Expected vs actual generated count | Unauthorized or missing Apps |
| Git merge-to-generation latency | Reconciliation timeliness |
| Cluster registration/label changes | Fleet target drift |
| AppProject denials | Security boundary enforcement |
| Application OutOfSync duration | Pending approval or drift |
| Application Degraded duration | Runtime reliability |
| Unexpected deletion events | Destructive change risk |
| HTTP error rate/p95/p99 | End-user impact |

Choose thresholds from measured baselines and approved maintenance windows.

## 24. EKS, AKS and GKE alignment

The generator uses the same Git inputs across providers. Verify access to each API, network routing, identity integration and RBAC for the actual deployment. The following are examples of platform services.

| Area | EKS | AKS | GKE |
| --- | --- | --- | --- |
| Workload identity | EKS Pod Identity/IRSA | Entra Workload ID | Workload Identity Federation |
| Registry | ECR | ACR | Artifact Registry |
| Secrets | AWS Secrets Manager | Azure Key Vault | Secret Manager |
| Connectivity | VPC DNS/egress | VNet DNS/egress | VPC DNS/egress |

Do not use static cloud-admin credentials in ApplicationSet cluster Secrets.

## 25. Acceptance checklist

- [ ] Git file and directory generator behavior understood.
- [ ] Environment inventory validated against explicit allowlist.
- [ ] Four Applications generated for one cluster/four namespaces.
- [ ] Go template missing-key errors enabled.
- [ ] AppProject source/destination restrictions verified.
- [ ] Generated Applications remain manual-sync.
- [ ] Repository-relative values and immutable image digests validated.
- [ ] Cluster generator inspected read-only without registering new clusters.
- [ ] Generator cardinality and ownership reviewed.
- [ ] GitLab CODEOWNERS/MR policy documented.
- [ ] At least three failure scenarios tested or marked not tested.
- [ ] Incident recovery and monitoring evidence captured.

## 26. Evidence worksheet

```text
CHAPTER 043 — GIT AND CLUSTER GENERATORS
Date:
Operator/reviewer:
Cluster/context:
Argo CD version:
ApplicationSet:
GitLab repository and commit:
Inventory files:
Validator output:
Expected Application count:
Actual Application count:
Generated names:
Destination namespaces:
AppProject:
Manual sync policy:
Chart and values validation:
Verified image digest:
Cluster generator discovery (read-only):
Cluster Secret labels (no secret data):
Controller errors/reconciliation time:
Failure tests:
Recovery Git commit:
Audit evidence:
Open risks:
Decision: PASS / NOT READY / NOT TESTED
```

## 27. Knowledge checks

1. How do Git file and Git directory generators differ?
2. Why should environment inventory be schema validated?
3. Why must the template reject missing parameters?
4. Why does the one-cluster/four-namespace lab not need a Cluster generator?
5. What can cause a label-selected Cluster generator to return no clusters?
6. Why are ApplicationSet definitions and inventory files security-sensitive?
7. What happens when a Matrix generator multiplies parameter sets?
8. Why does ApplicationSet `create-update` not guarantee retention after deletion?
9. How do you diagnose a generated Application that is OutOfSync but Healthy?
10. What is the safest response to an unauthorized generated Application?

## 28. Completion

**Pass:** You can manage an approved four-environment inventory using a Git file generator, enforce template and destination policy, inspect registered clusters safely, and recover from unexpected generator changes with evidence.

## Official references

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Git file globbing](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Git-File-Globbing/)
- [Controller modification policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Deletion and retention](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)
- [Go templates](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/GoTemplate/)
- [Git generators](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Git/)
- [Matrix generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Matrix/)
- [Merge generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Merge/)
- [Cluster generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [ApplicationSet security](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Security/)
- [Preview command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_appset_generate/)

---

[← Previous · 042](042-argocd-applicationsets-generators-templates-automated-application-provisioning.md) · [GitOps index](../README.md) · [Next · 044 →](044-argocd-multi-source-applications-helm-values-repositories-applicationset-governance.md)
