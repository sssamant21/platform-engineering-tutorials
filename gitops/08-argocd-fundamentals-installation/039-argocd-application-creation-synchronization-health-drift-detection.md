# Chapter 039 — Argo CD Application Creation, Synchronization, Health and Drift Detection

**Part 08 — Argo CD Fundamentals and Installation** | **Chapter 039 of 100**  
**Audience:** SREs, platform engineers and Kubernetes administrators  
**Prerequisites:** Chapters 036–038; a reviewed Helm chart from Part 07; authorized access to an existing Argo CD instance  
**Reference architecture:** One Kubernetes cluster, Argo CD control plane in `argocd`, and four application namespaces: `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`.

> **Safety:** Start with manual sync, pruning disabled and self-heal disabled. Do not create or modify production Applications as part of the lab. All write exercises require an approved disposable application and namespace. Git is the desired-state authority for Argo CD-managed workloads; do not use independent `helm upgrade` or `kubectl rollout undo` as routine recovery methods.

## 1. Learning outcomes

You will be able to:

1. Define an Argo CD Application with a Git source, Helm rendering and Kubernetes destination.
2. Explain Application, AppProject and namespace authorization boundaries.
3. Compare manual and automated synchronization.
4. Interpret `Synced`, `OutOfSync`, `Unknown`, `Healthy`, `Progressing`, `Degraded` and `Missing`.
5. Inspect resource trees, revision history, diff and sync operations.
6. Detect live drift and distinguish it from an intentional Git change.
7. Understand self-heal, prune, sync waves, hooks and ownership risks.
8. Diagnose render, authorization, admission and runtime failures.
9. Recover through an approved GitOps revert.
10. Capture operational evidence and SLO-based acceptance.

## 2. Architecture: desired state versus live state

```text
GitLab CI: build, test, scan, sign
              |
    Approved image@sha256:<digest>
              |
       GitLab GitOps MR
              |
       Reviewed Git commit
              |
      Argo CD repo-server
       Helm template render
              |
      Application controller
          compare/diff
              |
      Kubernetes live state
              |
       Sync if authorized
              |
       Pods / Services / SLIs
```

An Argo CD Application declares **what should run**. The application controller continuously compares rendered desired manifests with live Kubernetes resources and, depending on policy, can reconcile differences.

**Critical distinction:** `Synced` means desired/live state agrees under Argo CD comparison rules. `Healthy` means resource health assessments pass. Neither independently guarantees user-facing latency or error-rate objectives.

## 3. One cluster, four Applications

| Application | Namespace | Values overlay | Promotion gate |
| --- | --- | --- | --- |
| `demo-app-dev` | `demo-dev` | `../../environments/dev/values.yaml` | Reviewed change and smoke test |
| `demo-app-test` | `demo-test` | `../../environments/test/values.yaml` | Integration tests |
| `demo-app-staging` | `demo-staging` | `../../environments/staging/values.yaml` | SLO and operational checks |
| `demo-app-prod` | `demo-prod` | `../../environments/prod/values.yaml` | Protected approval and change record |

Each Application has its own source configuration and destination namespace. All four run in the **same training cluster**. For high-criticality production, namespace separation may be insufficient; use independent clusters if required by risk assessment.

The application image digest is immutable. A single promotion wave advances the same verified digest through the environments; different environments can temporarily remain at different approved revisions while gates are pending.

## 4. Repository layout

Use the same Git checkout as Chapters 036–038. The values paths in the table start at `charts/demo-app`. Each resolves inside the repository.

```text
demo-gitops/
├── charts/
│   ├── demo-app/          # Chart.yaml, Chart.lock, values, schema and templates
│   └── platform-common/   # reviewed library dependency
├── environments/          # dev, test, staging and prod each have values.yaml
├── projects/demo-platform.yaml
├── apps/demo-app-dev.yaml
└── tests/trace-apps.py
```

The [Chapter 036](036-argocd-architecture-gitops-reconciliation-core-components.md) trace derives the other three Applications in memory. This lab only creates a Dev Application if one does not already exist.

## 5. AppProject: policy boundary

Compare the existing Project with the Chapter 036 training baseline in `projects/demo-platform.yaml`. The example URL must match the approved repository registration exactly.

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

The Project allows four destinations. Review the exact pairing of Application, values file and namespace separately. NetworkPolicy is outside this baseline. AppProjects are an Argo CD authorization boundary, not a substitute for Kubernetes RBAC, admission policy or cluster isolation. Protect who can modify Projects and the controller's underlying Kubernetes permissions.

## 6. Define a Dev Application

`apps/demo-app-dev.yaml`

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

The namespace must exist. The default Helm release name is `demo-app-dev`, which produces Deployment and Service `demo-app-dev-demo-app`. This is a **manual-sync** Application. It does not set `automated`, `prune` or `selfHeal`. Confirm the repository, chart and values files exist before using it.

**Helm ownership:** Argo CD renders the Helm chart but does not normally create Helm CLI release history. Use Argo CD and Git revision history, not `helm rollback`, to manage this application.

## 7. Lab A — Preflight and offline validation

Use Bash, Helm 3.22 or 4, Python 3.10+ and PyYAML. Work in an isolated copy of the reviewed checkout. Run the [Chapter 036](036-argocd-architecture-gitops-reconciliation-core-components.md) trace with the training fixtures before adapting the URLs. Use the same shell for the offline drift exercise in section 15.

```bash
set -eu -o pipefail
umask 077
lab=$(mktemp -d)
app=demo-app-dev
ns=demo-dev
workload=demo-app-dev-demo-app
test -s charts/demo-app/Chart.lock
helm dependency build charts/demo-app --skip-refresh
helm lint charts/demo-app --strict -f environments/dev/values.yaml --namespace "$ns"
helm template "$app" charts/demo-app --namespace "$ns" --include-crds \
  -f environments/dev/values.yaml > "$lab/dev.yaml"
python tests/trace-apps.py
```

Inspect the exact candidate for unexpected resources, selectors, service ports, resource budgets, probes and the configuration checksum. Synthetic digests are for offline use only. Ready endpoints require running Pods.

## 8. Lab B — Create or inspect the Application

For live sections, use the verified Bash helpers `lab_kube` and `lab_argo` from Chapter 038 in the same shell, plus jq. Keep output in a private terminal. Verify that the Argo CD endpoint and Kubernetes context belong to the same approved training environment. The source repository must contain a real verified image reference. Match the approved repository URL in the registration, Project and Application. Confirm the Dev namespace and object ownership first.

```bash
lab_kube get namespace argocd "$ns"
lab_kube get appprojects.argoproj.io demo-platform -n argocd
lab_kube get applications.argoproj.io "$app" -n argocd --ignore-not-found -o name
lab_argo account can-i get applications "demo-platform/$app"
lab_argo account can-i sync applications "demo-platform/$app"
```

Kubernetes reads require their own permissions. Stop on any unexpected denial. If [Chapter 037](037-argocd-installation-namespaces-rbac-initial-configuration.md) already created this Application, skip creation and confirm its configuration and owner. If another controller generates it, work through the owner. Only the authorized bootstrap operator may run the next block for a new object. The Dev role in [Chapter 037](037-argocd-installation-namespaces-rbac-initial-configuration.md) grants no creation privilege.

```bash
lab_kube create --dry-run=server --validate=strict -n argocd -f apps/demo-app-dev.yaml
# After reviewing the dry run and confirming creation approval
read -r -p "Type apps/demo-app-dev.yaml after review to create it: " approved_file
[[ "$approved_file" == "apps/demo-app-dev.yaml" ]] || exit 1
lab_kube create -n argocd -f apps/demo-app-dev.yaml
```

Before the first sync, missing resources can explain an OutOfSync Application. Diagnose comparison errors before attempting a sync.

## 9. Lab C — Review the desired/live diff

These commands target Argo CD v3.6.7, a single Git source and a full 40-character Git SHA from the approved change record. Use the protected training branch and no parameter overrides. Set the repository URL from the reviewed record, independently of the live Application. Inspect rendered configuration privately. Avoid recording raw diffs or manifests in logs.

```bash
read -r -p "Approved repository URL: " repo
read -r -p "Reviewed Git commit: " revision
[[ "$revision" =~ ^[0-9a-f]{40}$ && "$repo" =~ ^https://[A-Za-z0-9.-]+/[A-Za-z0-9._/-]+\.git$ ]] || exit 1
verify_target() {
  lab_argo app get "$app" --app-namespace argocd --refresh -o json |
    jq -se --arg repo "$repo" --arg rev "$revision" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["destination","project","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == "demo-app-dev" and .metadata.namespace == "argocd" and
      .metadata.deletionTimestamp == null and
      ((.metadata.ownerReferences // []) | length) == 0 and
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
      ([.status.conditions[]? | select(.type | endswith("Error"))] | length) == 0
    ' >/dev/null
}
review_diff() {
  local rc=0
  verify_target || return 1
  lab_argo app diff "$app" --app-namespace argocd --revision "$revision" \
    --diff-exit-code 42 || rc=$?
  case "$rc" in
    0) echo "No reported differences" ;;
    42) echo "Review differences before deciding whether to sync" ;;
    *) echo "Comparison failed ($rc)" >&2; return "$rc" ;;
  esac
}
lab_argo app get "$app" --app-namespace argocd
lab_argo app resources "$app" --app-namespace argocd
review_diff
```

Require one Application response and reject unreviewed spec fields, including a custom revisionHistoryLimit or additional information fields. This deliberately strict check stops on extra source or sync settings. Investigate any failure, including defaults added by your installation. A successful return permits review only. If no change is needed, skip the sync. Check image provenance, chart version, selectors, hooks, resource ownership and deletion candidates. Reject any unexpected namespace, Secret, RBAC, cluster-scoped or destructive change. A refreshed comparison does not lock the Application against concurrent edits.

## 10. Lab D — Manual synchronization

Only after the diff and exact commit have been approved, run the following block. A site enforcing `application.sync.requireOverridePrivilegeForRevisionSync` can require an additional privilege for explicit revisions. The Chapter 037 Dev role lacks override permission. If denied, stop and use the authorized release workflow. Do not broaden the role or fall back to syncing a moving branch.

```bash
read -r -p "Retype approved commit to sync Dev: " confirm_sha
[[ "$confirm_sha" == "$revision" ]] || exit 1
review_diff || exit 1
read -r -p "Type sync after reviewing this exact diff: " decision
[[ "$decision" == sync ]] || exit 1
verify_target || exit 1
lab_argo app sync "$app" --app-namespace argocd --revision "$revision" --timeout 300 || exit 1
lab_argo app wait "$app" --app-namespace argocd --operation --sync --health --timeout 300 || exit 1
verify_target || exit 1
lab_argo app get "$app" --app-namespace argocd -o json |
  jq -se --arg rev "$revision" '
    select(length == 1) | .[0] |
    .status.operationState.phase == "Succeeded" and
    .status.operationState.operation.sync.revision == $rev and
    .status.operationState.syncResult.revision == $rev and
    .status.sync.revision == $rev and .status.sync.status == "Synced" and
    .status.health.status == "Healthy"
  '
```

If the operation fails, times out or the branch advances, inspect operation state and history before retrying. A client timeout can leave work running. Recheck the latest approved desired state.

```bash
lab_kube rollout status "deployment/$workload" -n "$ns" --timeout=300s
lab_kube get deployment,pods,svc -n "$ns" -l "app.kubernetes.io/instance=$app"
lab_kube get endpointslices.discovery.k8s.io -n "$ns" \
  -l "kubernetes.io/service-name=$workload" -o yaml
lab_kube get events -n "$ns" --sort-by=.metadata.creationTimestamp
```

Confirm two ready replicas, endpoint addresses and target Pod UIDs. Check HTTP health, errors and latency through an approved route.

## 11. Understanding sync status

| Status | Meaning | SRE action |
| --- | --- | --- |
| `Synced` | Desired/live resources agree | Still check health and SLOs |
| `OutOfSync` | Desired/live difference detected | Review diff and source revision |
| `Unknown` | Comparison unavailable or inconclusive | Investigate repo/controller/API errors |

Sync status is a **comparison result**, not an approval, deployment or business-health guarantee.

## 12. Understanding health status

| Health | Typical interpretation | Investigation |
| --- | --- | --- |
| `Healthy` | Supported resource health checks pass | Validate application SLIs |
| `Progressing` | Rollout or reconciliation in progress | Pods, rollout and timeout |
| `Degraded` | Resource health assessment failed | Logs, probes, events, dependencies |
| `Missing` | Desired resource absent | Initial sync, deletion or ownership |
| `Unknown` | Health cannot be determined | Controller/resource health checks |
| `Suspended` | Resource intentionally suspended where supported | Confirm expected maintenance state |

An Application can be **Synced + Degraded** when the desired Deployment exists but Pods cannot become ready. An Application can be **OutOfSync + Healthy** when a live manual change still serves traffic.

## 13. Lab E — Observe a reviewed Git change

Create a GitLab MR that changes only a safe, nonsecret Dev setting (for example, an application feature flag), with the chart's ConfigMap checksum triggering a new Pod template.

1. Capture current Git commit, Argo CD status and Deployment image digest.
2. Submit the GitLab MR for independent review and approval.
3. Merge it to the GitOps branch.
4. Observe Argo CD detecting the new desired revision.
5. Repeat sections 9–10 with the newly approved SHA. Check the ConfigMap and Pod-template checksum changes.
6. Confirm the new Deployment revision and updated application configuration.
7. Record SLOs and the change timeline.

Do **not** rebuild the application image merely to promote the configuration change.

## 14. Drift detection

Drift occurs when live Kubernetes resources differ from GitOps desired state. Causes include:

- Direct `kubectl edit` or `kubectl scale`.
- Admission controller mutation.
- HPA adjusting replicas.
- Another controller updating managed fields.
- Manual emergency hotfix.
- A resource deleted outside GitOps.
- A newly merged Git commit awaiting sync. This is pending delivery. Compare the last successfully applied revision with the current desired commit before attributing the difference to a live edit.

Some differences are expected and should be handled with narrowly scoped comparison rules, such as known HPA-managed fields. The chart already omits replicas when HPA is enabled. Investigate ownership before ignoring any field. An ignored difference is excluded from comparison. Sync can still apply it unless the applicable sync options also respect the ignore rule.

## 15. Lab F — Detect and reverse a metadata change

Start offline with the section 7 output. The Chapter 033 helper adds `app.kubernetes.io/part-of: platform-training` to Deployment metadata. It is outside the Pod template and workload selectors. This exercise requires kubectl and jq. It uses local files and makes no API calls.

```bash
python - "$lab/dev.yaml" > "$lab/baseline.json" <<'PY'
import json, sys, yaml
with open(sys.argv[1]) as stream:
    dep, = [o for o in yaml.safe_load_all(stream) if o and o["kind"] == "Deployment"]
if dep["metadata"]["name"] != "demo-app-dev-demo-app" or dep["metadata"]["namespace"] != "demo-dev":
    raise SystemExit("unexpected Deployment")
json.dump(dep, sys.stdout)
PY
key=app.kubernetes.io/part-of
kubectl label --local -f "$lab/baseline.json" "$key=drift-lab" --overwrite \
  -o json > "$lab/changed.json"
kubectl label --local -f "$lab/changed.json" "$key=platform-training" --overwrite \
  -o json > "$lab/restored.json"
jq -e -s --arg key "$key" '
  .[0].metadata.labels[$key] == "platform-training" and
  .[1].metadata.labels[$key] == "drift-lab" and
  .[0].spec == .[1].spec and
  (.[0] | .metadata.labels[$key] = "drift-lab") == .[1] and
  .[0] == .[2]
' "$lab/baseline.json" "$lab/changed.json" "$lab/restored.json"
```

A true result proves a reversible local difference. It cannot establish how a live controller compares that difference.

**Optional live observation.** Use only a disposable Dev workload with explicit permission for both mutation and recovery. Check the label is not used by policies, automation or billing, verify Argo CD ownership and confirm no other changes are in flight. Start Synced and Healthy at the approved SHA. Keep the branch stable. Retain the pre-change Deployment UID and a protected record of its Pod template before continuing. If any prerequisite is uncertain, stop after the offline exercise.

```bash
verify_target || exit 1
lab_argo app get "$app" --app-namespace argocd -o json |
  jq -e '.status.sync.status == "Synced" and .status.health.status == "Healthy"'
identity=$(lab_kube get deployment "$workload" -n "$ns" -o json |
  jq -er --arg key "$key" --arg app "$app" '
    select(.metadata.labels[$key] == "platform-training" and
           .metadata.labels["app.kubernetes.io/instance"] == $app) |
    [.metadata.uid, .metadata.resourceVersion] | @tsv')
IFS=$'\t' read -r deployment_uid rv <<< "$identity"
[[ -n "$deployment_uid" && -n "$rv" ]] || exit 1
printf 'Retain Deployment UID for recovery: %s\n' "$deployment_uid"
lab_kube label deployment "$workload" -n "$ns" "$key=drift-lab" \
  --overwrite --resource-version="$rv"
```

Run `review_diff` separately. Record sync status, health, label and revision. OutOfSync with Healthy is possible. If the comparison hides the change, inspect tracking and normalization rules. A version conflict requires a fresh review.

**Recovery is required even if comparison fails.** If the only difference is the label and the commit is unchanged, use the approved sync in section 10. If sync cannot restore it, have the authorized lab owner restore the original label on the same Deployment after verifying its UID, current label and fresh resource version. Recheck the actual label, unchanged Pod template, ready endpoints, sync status and SLIs. Escalate unresolved changes. Never inject faults into Test, Staging or Production.

## 16. Manual sync versus automated sync

Manual sync requires an authorized action to apply changes. Comparison continues without a sync.

Optional example under `spec` for v3.6.7. Keep this out of the manual lab.

```yaml
syncPolicy:
  automated:
    enabled: true
    allowEmpty: false
    prune: false
    selfHeal: false
```

With automated sync enabled, Argo CD can synchronize eligible OutOfSync Applications when source revisions change. `selfHeal: true` also allows automatic correction of certain live drift. `prune: true` permits deletion of resources removed from desired state.

**Do not enable auto-prune in this lab.** In production, review deletion blast radius, namespace ownership, PVC retention, finalizers, change windows and break-glass procedures.

## 17. Sync options, hooks and ordering

Argo CD supports sync options and resource ordering mechanisms such as sync phases, hooks and waves. Operational concerns:

- PreSync hooks can block deployments.
- Hook Jobs may require cleanup policies.
- Phase comes before wave. Within a phase, lower waves normally run first during creation. Health can block later waves. Pruning uses reverse wave order. Selective sync skips hooks.
- Namespace and CRD prerequisites must be established before dependent resources.
- A failing hook can leave the Application operation failed even when some workloads run.
- Repeated hooks can have non-idempotent side effects.

Avoid introducing complex hooks without tested retry, cleanup and rollback behavior. Detailed orchestration is covered in later chapters.

## 18. History, revisions and rollback

Inspect:

```bash
lab_argo app history "$app" --app-namespace argocd
lab_argo app get "$app" --app-namespace argocd
```

**Preferred GitOps recovery:** Revert the reviewed GitOps commit that introduced the regression, then synchronize to the restored desired state and verify application SLIs.

Argo CD blocks history rollback while automated sync is enabled. A history rollback does not update Git. Repeat sections 9–10 for the approved revert commit. Verify the previous image and configuration are available and assess data migration compatibility separately.

## 19. Troubleshooting matrix

| Symptom | Layer | First action |
| --- | --- | --- |
| `ComparisonError` | Desired-state generation or live-state comparison | Repo-server logs, path, values |
| `OutOfSync` after merge | Desired/live diff | Review Git revision and diff |
| Operation `Failed` or `Error` | API/admission/hook | Application operation, events |
| `Synced + Degraded` | Kubernetes/runtime | Pods, probes, image and Service |
| `Progressing` indefinitely | Rollout or controller | Deployment conditions, events |
| `Missing` resource | Initial deploy, prune or deletion | Desired manifest and resource tree |
| HPA replica drift | Controller-managed field | Review ignoreDifferences carefully |
| Manual hotfix reverted | Self-heal enabled | Restore Git desired state |
| Unexpected deletion candidate | Prune policy | Stop sync and inspect diff |
| Permission denied | Project/Kubernetes RBAC | Project and ServiceAccount permissions |

Do not resolve errors by granting cluster-admin or disabling admission controls.

## 20. SRE incident runbook — Synced but Degraded

**Scenario:** A reviewed Dev promotion reports `Synced` but `Degraded`, with increased HTTP 5xx.

1. Confirm the Application, cluster context, namespace and Git revision.
2. Stop promotion to Test, Staging and Production.
3. Inspect Application resource tree, health and operation history.
4. Inspect Pods, Deployment conditions, events, logs and EndpointSlices.
5. Check image digest, registry access, probes, resource pressure and dependencies.
6. Compare 5xx, p95/p99 latency and traffic to pre-change baselines.
7. Revert the faulty GitOps change if the release is responsible.
8. Reconcile and verify both `Synced` and `Healthy`.
9. Confirm user-facing SLIs recover and record recovery time.
10. Create a follow-up to strengthen CI/policy/health gates.

**Key rule:** A successful Argo CD sync does not prove a successful release.

## 21. Observability and alerting

Monitor:

| Signal | Why |
| --- | --- |
| Application OutOfSync duration | Unexpected drift or stalled promotion |
| Application Degraded duration | Runtime release failure |
| Reconciliation errors | Controller/repo problems |
| Manifest-generation failures | Helm/path/dependency issues |
| Sync failures and retries | API/admission/hooks |
| Unexpected prune candidates | Destructive change risk |
| Deployment available replicas | Workload availability |
| Pod restarts/OOMKills | Runtime instability |
| Service EndpointSlices | Backend readiness |
| HTTP error rate and p95/p99 | User-facing SLO |

Alert on persistent or meaningful conditions using real service baselines; brief OutOfSync during a manual approval gate can be expected.

## 22. Cloud considerations

| Concern | Amazon EKS | Azure AKS | Google GKE |
| --- | --- | --- | --- |
| Identity | EKS Pod Identity/IRSA | Entra Workload ID | Workload Identity Federation |
| Image registry | ECR | ACR | Artifact Registry |
| Network | VPC/CNI/ingress | VNet/CNI/ingress | VPC/CNI/ingress |
| Audit | CloudTrail/Kubernetes | Azure Monitor/Kubernetes | Cloud Audit/Kubernetes |

The Argo CD Application model remains consistent, but network, registry authentication, admission and workload identity are cloud-specific.

## 23. Acceptance checklist

- [ ] Application source and destination are approved.
- [ ] AppProject restricts source repositories and namespaces.
- [ ] Chart renders with correct environment values.
- [ ] Immutable verified image digest is present.
- [ ] Manual-sync Application created in approved Dev scope.
- [ ] Desired/live diff reviewed before synchronization.
- [ ] Sync status and health status recorded independently.
- [ ] Runtime Pods, Service and SLOs verified after sync.
- [ ] Reviewed Git change detected and synchronized.
- [ ] Drift scenario observed or documented safely.
- [ ] Auto-prune and self-heal risk assessed.
- [ ] Git revert rollback procedure documented.
- [ ] Incident runbook and evidence completed.

## 24. Evidence worksheet

```text
CHAPTER 039 — APPLICATION SYNC, HEALTH AND DRIFT
Date:
Reviewer:
Cluster/context:
Application/Project:
GitLab repository:
Source commit:
Helm chart/version:
Values file:
Verified image digest:
Destination namespace:
Initial sync/health:
Reviewed diff:
Manual sync result:
Deployment availability:
Service EndpointSlices:
HTTP health response:
SLO baseline/after:
Git change revision:
Drift test and diff:
Automated sync/prune/self-heal policy:
Rollback Git commit:
Recovery evidence:
Open risks:
Decision: PASS / NOT READY / NOT TESTED
```

## 25. Knowledge checks

1. What is the difference between `Synced` and `Healthy`?
2. Why can an Application be Synced but Degraded?
3. What is the role of the AppProject?
4. Why are Helm CLI release commands not authoritative for Argo CD-managed resources?
5. What causes live drift?
6. When might HPA create an expected difference?
7. What is the risk of enabling prune?
8. How does self-heal affect emergency live changes?
9. Why is Git revert the preferred release recovery path?
10. What runtime signals must pass after a successful sync?

## 26. Completion

**Pass:** You can create and inspect a manually synchronized Application, review desired/live differences, diagnose sync versus health failures, observe drift safely, and recover through GitOps with SLO evidence.

## Official references

- [Application sync](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_sync/)
- [Application wait](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_wait/)
- [Application diff](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_diff/)
- [Automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Diff customization](https://argo-cd.readthedocs.io/en/stable/user-guide/diffing/)
- [Sync phases and waves](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-waves/)
- [Resource health](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/)
- [Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Argo CD RBAC](https://argo-cd.readthedocs.io/en/stable/operator-manual/rbac/)
- [Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [kubectl label](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_label/)

---

[← Previous · 038](038-argocd-cli-ui-authentication-repository-connectivity.md) · [GitOps index](../README.md) · [Next · 040 →](040-argocd-installation-application-operations-recovery-capstone.md)
