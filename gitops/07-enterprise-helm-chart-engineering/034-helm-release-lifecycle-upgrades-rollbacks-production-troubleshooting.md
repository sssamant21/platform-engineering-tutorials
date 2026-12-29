# Chapter 034 — Helm Release Lifecycle, Upgrades, Rollbacks and Production Troubleshooting

**Part 07 — Enterprise Helm Chart Engineering** | **Chapter 034 of 100**  
**Audience:** SREs, Kubernetes administrators, platform engineers and release operators  
**Prerequisites:** Chapters 031–033, Helm 4 or Helm 3.22, Bash, Python 3.12 with PyYAML, kubectl, an approved disposable namespace  
**Architecture:** One Kubernetes cluster with `demo-dev`, `demo-test`, `demo-staging` and `demo-prod` namespaces. GitLab CI validates and packages artifacts; Argo CD owns GitOps deployments.

> **Critical ownership rule:** Helm CLI release management and Argo CD Helm rendering are different operational modes. Never run `helm upgrade` or `helm rollback` against resources owned by an Argo CD Application unless an explicitly approved emergency procedure accounts for reconciliation. All live Helm labs below use an **independent disposable release** in `demo-dev`, not an Argo CD-managed Application.

## 1. Learning outcomes

By completing this chapter, you will:

1. Explain Helm release storage, revisions, statuses and deployment history.
2. Operate `helm install`, `upgrade`, `history`, `status`, `get`, `diff` alternatives, `rollback` and `uninstall`.
3. Distinguish `--wait`, `--wait-for-jobs`, `--timeout`, `--atomic` (3), `--rollback-on-failure` (4), `--cleanup-on-fail` and `--history-max` behavior.
4. Plan safe rolling releases with immutable image digests and verified chart versions.
5. Diagnose pending, failed, stuck and partially healthy upgrades.
6. Recover from bad probes, unavailable images, immutable-field changes and resource exhaustion.
7. Explain CRD, hook, database migration and secret rotation rollback limitations.
8. Create GitLab CI validation and production release governance.
9. Perform evidence-based release acceptance using Kubernetes and application SLIs.
10. Write a repeatable Helm incident response runbook.

## 2. Helm release lifecycle architecture

```text
Chart source + Chart.lock + values
                 |
           helm template
                 |
        lint / policy / review
                 |
           helm install
                 |
          Release revision 1
                 |
       helm upgrade (new values/chart)
                 |
          Release revision 2
                 |
       success / failure / rollback
                 |
       Helm release history metadata
                 |
          Kubernetes resources
                 |
       Pods / Service / user SLIs
```

Helm stores release information in the target namespace, normally using Kubernetes Secrets. Release metadata can include rendered manifests and values, so **do not embed credentials** in charts or values. Protect access to release storage using RBAC and secret-management controls.

Argo CD typically uses Helm only to render manifests and stores reconciliation state in Argo CD resources rather than Helm CLI release history.

## 3. Command reference

| Command | Use | SRE caution |
| --- | --- | --- |
| `helm install` | Create release | Confirm target namespace and ownership |
| `helm upgrade` | Apply new chart/values | Confirm immutable image and migration compatibility |
| `helm upgrade --install` | Install if absent, otherwise upgrade | Avoid accidental installation in wrong namespace |
| `helm status` | Inspect current release | Not proof of application SLO health |
| `helm list -a` (3), `helm list` (4) | List releases including nondeployed statuses | RBAC limits visibility |
| `helm history` | Inspect revisions | History can be pruned |
| `helm get values` | View release values | Output may be sensitive |
| `helm get manifest` | View stored manifest for a revision | Output may be sensitive |
| `helm rollback` | Restore earlier Helm revision | Does not reverse external data changes |
| `helm uninstall` | Remove release resources | Persistent data and CRDs may remain |
| `helm template` | Render locally | Does not execute admission/runtime checks |
| `helm lint` | Static chart checks | Not comprehensive policy validation |

Use `helm get` output only in authorized channels. Avoid storing secrets or sensitive manifests in CI artifacts.

## 4. Lab topology and safeguards

Use the signed Chapter 033 package and its adjacent provenance file. Run sections in order in one dedicated Bash session at the repository root. The sample app must serve HTTP on 8080 and expose `/healthz`. Use synthetic data. Keep local evidence private. For offline practice run only this setup, section 5, the first block of section 6 and the render checks in sections 9 and 11.

```bash
set -eu -o pipefail
umask 077
rel=demo-app-helm-lab
ns=demo-dev
pkg=dist/demo-app-0.1.0.tgz
base=environments/dev/helm-lab-values.yaml
change=environments/dev/helm-lab-upgrade.yaml
lab=$(mktemp -d)
case "$(helm version --short)" in
  v3.*) all_status=(-a); recovery=(--atomic) ;;
  v4.*) all_status=(); recovery=(--rollback-on-failure) ;;
  *) echo "Check Helm compatibility" >&2; exit 1 ;;
esac
```

For live work, verify the context and API endpoint against the approved lab inventory. Use a stable kubeconfig and keep this session open. Stop on any mismatch, authorization error or ownership uncertainty. Use one CLI version throughout.

```bash
kubectl version --client
read -r -p "Approved context: " ctx
kubectl --context="${ctx:?}" config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
read -r -p "Retype verified context: " confirm
[[ "$ctx" == "$confirm" ]] || exit 1
readonly ctx ns rel
release_helm() { helm "$@" --kube-context "$ctx" --namespace "$ns"; }
lab_kube() { kubectl --context="$ctx" --namespace="$ns" "$@"; }
lab_kube get namespace "$ns"
lab_kube auth can-i create deployments.apps
lab_kube auth can-i create secrets
existing=$(release_helm list "${all_status[@]}" --filter "^$rel$" -q)
[[ -z "$existing" ]] || exit 1
lab_kube get deployments,services,configmaps,serviceaccounts -o name
lab_kube get pods -l "app.kubernetes.io/instance=$rel"
```

These are preliminary checks. Confirm permissions for reads, watches, writes, rollback and cleanup of all chart objects and release Secrets. Stop if any matching names, selectors or other owners exist. Confirm no GitOps controller targets the lab resources.

## 5. Prepare release artifacts

Record the approved inputs:

```text
Source commit:         <approved-git-sha>
Chart version:         0.1.0
Chart source/package:  <approved-chart-reference>
Image digest:          sha256:<real-verified-digest>
Target namespace:      demo-dev
Release name:          demo-app-helm-lab
```

For this lab, create `environments/dev/helm-lab-values.yaml`:

```yaml
fullnameOverride: demo-app-helm-lab
replicaCount: 2
config:
  appEnv: dev
  featureEnabled: false
  logLevel: info
autoscaling:
  enabled: false
podDisruptionBudget:
  enabled: false
networkPolicy:
  enabled: false
```

For live use add a top-level `image` map to this file with the approved `repository` and `digest`. Set `APPROVED_IMAGE` independently from reviewed release evidence to the full repository@sha256 reference. Set `PUBLIC_RING` to the independently trusted signer keyring from Chapter 033. Never store registry credentials in values.

## 6. Lab A — Preflight and dry-run validation

Run the offline preflight. The packaged dependency is already included. Save this function for the later exercises.

```bash
helm verify "$pkg" --keyring "${PUBLIC_RING:?trusted signer keyring required}"
helm lint "$pkg" --strict --namespace "$ns" -f "$base"
render_lab() {
  local chart=$1
  shift
  helm template "$rel" "$chart" --namespace "$ns" --include-crds -f "$base" "$@"
}
render_lab "$pkg" > "$lab/base.yaml"
```

Review the rendered YAML:

- Deployment and Service selectors match.
- Image uses the approved `repository@sha256:<digest>` reference.
- The Pod-template checksum covers the entire rendered ConfigMap. Check that it changes in section 9.
- Resource requests, limits, probes and security context are present.
- No cluster-scoped resources, privileged containers or plaintext secrets appear unexpectedly.
- No conflicting object name exists in `demo-dev`.

For the authorized live path, run this required preflight before installation. The image comparison checks equality with the independently approved reference. It does not verify the publisher. Server-side create checks admission and detects existing objects.

```bash
check_lab_image() {
  python - "$1" "${APPROVED_IMAGE:?approved reference required}" <<'PY'
import re, sys, yaml
with open(sys.argv[1]) as stream:
    docs = [x for x in yaml.safe_load_all(stream) if x]
deployment, = [x for x in docs if x["kind"] == "Deployment"]
container, = deployment["spec"]["template"]["spec"]["containers"]
image = container["image"]
if (image != sys.argv[2] or not re.fullmatch(r"[^@\s]+@sha256:[0-9a-f]{64}", image)
        or image.split("/", 1)[0].split(":")[0] == "registry.example.com"
        or image.endswith("@sha256:" + "a"*64)):
    raise SystemExit("Unexpected or synthetic image")
PY
}
check_lab_image "$lab/base.yaml"
lab_kube create --dry-run=server --validate=strict -f "$lab/base.yaml"
```

This can still be limited by RBAC or admission configuration and is **not** equivalent to a successful installation.

## 7. Lab B — Install and inspect a release

Only in the approved disposable namespace:

```bash
render_lab "$pkg" | cmp - "$lab/base.yaml"
check_lab_image "$lab/base.yaml"
release_helm install "$rel" "$pkg" --verify --keyring "$PUBLIC_RING" \
  -f "$base" --wait --timeout 5m
inspect_lab() {
  release_helm status "$rel"
  release_helm history "$rel"
  lab_kube rollout status "deployment/$rel" --timeout=240s
  lab_kube get deployment,pods,svc -l "app.kubernetes.io/instance=$rel"
  lab_kube get endpointslices -l "kubernetes.io/service-name=$rel" -o yaml
}
inspect_lab
```

Expected: revision 1 is deployed, Pods become ready and the Service has ready endpoint addresses in EndpointSlices. Confirm two ready Pods and match endpoint target UIDs with those Pods. Check HTTP health using section 9 before upgrading. Stop if the baseline is unhealthy.

`--wait` waits for supported Kubernetes readiness conditions; it does not prove that application latency, error rate or all business functions meet SLOs.

## 8. Lab C — Release metadata and history

Inspect:

```bash
release_helm history "$rel"
release_helm status "$rel"
release_helm get values "$rel"
release_helm get manifest "$rel"
lab_kube get secrets -l "owner=helm,name=$rel" -o name
```

**Security:** Helm release Secrets are sensitive metadata. Do not dump raw release Secret contents into tickets or public CI logs.

Document revision, status, chart version, image digest and configuration checksum. Compare with the approved Git source.

## 9. Lab D — Safe configuration upgrade

Create `environments/dev/helm-lab-upgrade.yaml`:

```yaml
config:
  featureEnabled: true
  logLevel: debug
```

Render the upgrade with the same base file. Review the diff. Only the two ConfigMap entries and checksum should change. Keep these files and the package unchanged throughout the exercise.

```bash
render_lab "$pkg" --is-upgrade -f "$change" > "$lab/upgrade.yaml"
diff -u "$lab/base.yaml" "$lab/upgrade.yaml" || test "$?" -eq 1
```

After review, apply both files to the independent release.

```bash
render_lab "$pkg" --is-upgrade -f "$change" | cmp - "$lab/upgrade.yaml"
check_lab_image "$lab/upgrade.yaml"
release_helm upgrade "$rel" "$pkg" --verify --keyring "$PUBLIC_RING" \
  --reset-values -f "$base" -f "$change" --wait --timeout 5m
inspect_lab
```

The chart's ConfigMap checksum annotation should trigger a new Pod-template revision. Check the actual application configuration through a controlled port-forward:

```bash
lab_kube port-forward --address 127.0.0.1 "service/$rel" 8080:80
```

In a second terminal, run the second request only if the app exposes a nonsecret `/config` endpoint. Require HTTP 200 and the expected JSON for each request. A redirect can produce a successful curl exit. For the Chapter 030 app, expect status ok and the Dev feature flag set to true after the upgrade. This samples one selected Pod. Check each replica and the actual traffic path separately.

```bash
curl --noproxy '*' --fail --silent --show-error --max-time 5 --write-out '\nHTTP %{http_code}\n' http://127.0.0.1:8080/healthz
curl --noproxy '*' --fail --silent --show-error --max-time 5 --write-out '\nHTTP %{http_code}\n' http://127.0.0.1:8080/config
```

Stop port-forward with Ctrl+C. Record revision 2, rollout duration, ready replicas and configuration result.

## 10. Understand Helm upgrade flags

| Flag | Meaning | Caution |
| --- | --- | --- |
| `--wait` | Wait for supported resources to become ready | Does not enforce application SLOs |
| `--timeout 5m` | Bound wait time for individual operations | Must reflect real startup time |
| `--atomic` (3), `--rollback-on-failure` (4) | Attempt rollback on upgrade failure and enable waiting | Does not undo database or external side effects |
| `--cleanup-on-fail` | Delete certain newly created resources on upgrade failure | Not a general transactional rollback |
| `--wait-for-jobs` | Include Jobs in wait checks when wait is enabled | Hook/job semantics need review |
| `--history-max` | Bound retained revisions | Pruned revisions cannot be selected later |
| `--reuse-values` | Reuse existing release values | Can preserve stale/unexpected settings |
| `--reset-values` | Start from chart defaults before overrides | Can drop required prior customizations |
| `--force` (3), `--force-replace` (4) | Request resource replacement | Disruptive. Helm 4 `--force-conflicts` concerns field ownership instead |

Helm 4 uses the watcher strategy for bare `--wait` and defaults to `hookOnly` when waiting is omitted without automatic rollback. Helm 3 uses a boolean `--wait`. Allow time for recovery in addition to the failed operation. Review the installed Helm version's help for exact supported flags and semantics:

```bash
helm upgrade --help
helm rollback --help
```

Prefer explicit, reviewed values files over `--reuse-values` in production workflows.

## 11. Lab E — Failure injection: broken readiness

Confirm that the app returns HTTP 404 on `/not-ready` without redirects. Use only an authorized, isolated lab that permits locally modified charts. Otherwise stop after the offline comparison. Keep the signed package intact. This exercise changes only readiness, leaving startup and liveness on `/healthz`.

```bash
helm verify "$pkg" --keyring "$PUBLIC_RING"
python - "$pkg" "$lab" <<'PY'
from pathlib import Path
import sys, tarfile
dest = Path(sys.argv[2]) / "fault"
dest.mkdir()
with tarfile.open(sys.argv[1]) as archive:
    archive.extractall(dest, filter="data")
p = dest / "demo-app/templates/deployment.yaml"
text = p.read_text()
probe = "readinessProbe:\n            httpGet:\n              path: /healthz"
if text.count(probe) != 1:
    raise SystemExit("Unexpected readiness template")
p.write_text(text.replace(probe, probe.replace("/healthz", "/not-ready")))
PY
fault="$lab/fault/demo-app"
render_lab "$fault" --is-upgrade -f "$change" > "$lab/fault.yaml"
python - "$lab/upgrade.yaml" "$lab/fault.yaml" <<'PY'
import sys, yaml
def load(path):
    with open(path) as stream:
        return [x for x in yaml.safe_load_all(stream) if x]
expected, actual = map(load, sys.argv[1:])
deployment, = [x for x in expected if x["kind"] == "Deployment"]
container, = deployment["spec"]["template"]["spec"]["containers"]
probe = container["readinessProbe"]["httpGet"]
if probe["path"] != "/healthz":
    raise SystemExit("Unexpected baseline")
probe["path"] = "/not-ready"
if actual != expected:
    raise SystemExit("Expected only the readiness path to change")
PY
```

Keep a second terminal open for observation. For live work, confirm revision 2 is healthy and capacity allows a surge Pod. Run without automatic rollback first. Capture the exit status explicitly because the shell stops on unhandled errors.

```bash
fault_upgrade() {
  render_lab "$fault" --is-upgrade -f "$change" | cmp - "$lab/fault.yaml" || return 1
  check_lab_image "$lab/fault.yaml" || return 1
  if release_helm upgrade "$rel" "$fault" --reset-values \
    -f "$base" -f "$change" --wait --timeout 90s "$@"; then
    echo "Upgrade returned success. Inspect the rollout before proceeding."
  else
    echo "Upgrade exited with status $?. Check history and events."
  fi
  release_helm history "$rel"
  lab_kube describe deployment "$rel"
  lab_kube get pods -l "app.kubernetes.io/instance=$rel"
  lab_kube get events --sort-by=.metadata.creationTimestamp
}
fault_upgrade
```

Expect the new Pod to fail readiness. With `maxUnavailable: 0`, healthy old replicas may continue serving. A timeout alone does not prove the cause. Confirm failed readiness events on the new Pod, compare updated and available replica counts, and verify endpoints. If Helm reports success despite a stalled rollout, record that discrepancy. If validation, RBAC or scheduling blocked the test, resolve that issue before retrying. Never retry while another operation is pending.

## 12. Lab F — Manual Helm rollback

For this standalone release, select the positive revision number of the verified healthy configuration upgrade from section 9. Confirm its chart, values, image and compatibility before proceeding. Helm uses stored release data for rollback.

```bash
release_helm history "$rel"
read -r -p "Verified healthy upgrade revision: " good
[[ "$good" =~ ^[1-9][0-9]*$ ]] || exit 1
release_helm get values "$rel" --revision "$good"
release_helm get manifest "$rel" --revision "$good" > "$lab/rollback.yaml"
check_lab_image "$lab/rollback.yaml"
python - "$lab/upgrade.yaml" "$lab/rollback.yaml" <<'PYROLL'
import sys, yaml
def resources(path):
    with open(path) as stream:
        return [doc for doc in yaml.safe_load_all(stream) if doc]
if resources(sys.argv[1]) != resources(sys.argv[2]):
    raise SystemExit("Revision differs from the reviewed healthy upgrade")
PYROLL
read -r -p "Confirm revision after review: " confirm_revision
[[ "$confirm_revision" == "$good" ]] || exit 1
release_helm rollback "$rel" "$good" --wait --timeout 5m
inspect_lab
```

A successful rollback creates another revision. Repeat the HTTP checks. Confirm the original readiness path, post-upgrade configuration, ready endpoints and baseline SLIs before retrying the fault.

## 13. Lab G — Automatic rollback

From the recovered healthy state rerun the same isolated fault with the version-specific flag selected in section 4. Check the installed CLI help first.

```bash
fault_upgrade "${recovery[@]}"
```

A failed upgrade can exit nonzero even when recovery succeeds. Look for the failed attempt and a subsequent deployed revision. After confirming that the operation has finished, run `inspect_lab` and repeat the HTTP checks. If the automatic rollback failed or never started, use the approved recovery procedure in section 12 once no operation is pending. Record failure and recovery independently. External data, migrations and dependent systems need their own recovery plans.

## 14. Release state and failure modes

Helm release statuses can include `deployed`, `failed`, `pending-install`, `pending-upgrade`, `pending-rollback`, `uninstalled` and others depending on lifecycle and retained history.

A pending state can result from interrupted operations, long-running hooks or timeouts. **Do not manually delete Helm release Secrets** to clear a stuck status without an approved recovery plan; this can destroy history and complicate ownership.

Investigate the cause and preserve metadata before taking action.

## 15. Production rollback limitations

| Change | Helm rollback restores? | Additional recovery |
| --- | --- | --- |
| Deployment image and spec | Usually attempts to restore prior manifest | Verify old image retained |
| ConfigMap template | Usually | Restart/reconcile dependent workloads |
| External database schema | No | Backward-compatible migrations / recovery plan |
| Data written after release | No | Application/data reconciliation |
| CRD definition changes | Not reliably as normal resources | Dedicated CRD lifecycle plan |
| PVC contents | No | Backup/restore or application-level recovery |
| External DNS/CDN | Not necessarily | Separate traffic rollback |
| Rotated secret in external vault | No | Approved secret version recovery |
| Irreversible hook side effects | No | Explicit compensating actions |

A safe release requires backward-compatible schema changes, retained artifacts and tested recovery procedures.

## 16. Kubernetes rollout vs Helm release rollback

`kubectl rollout undo deployment/...` restores a Deployment revision but does not necessarily restore the matching ConfigMap, Service, PDB or other chart resources. Helm rollback targets a Helm release revision. Argo CD GitOps rollback restores reviewed desired state from Git.

Choose recovery at the **correct ownership boundary**. Mixing these mechanisms can create drift and partial recovery.

## 17. GitOps-specific release lifecycle

For Argo CD-managed Helm charts:

1. GitLab CI builds, scans and verifies the application image.
2. Chart and image references are pinned and reviewed.
3. An approved GitOps MR updates environment-specific values or chart version.
4. Argo CD renders and reconciles resources.
5. SRE monitors Deployment health, sync status and user-facing SLIs.
6. On regression, revert the GitOps change to the last known-good chart/image configuration.
7. Verify Argo CD convergence and restored SLIs.

Do not use `helm history` as the source of truth for an Argo CD Helm-rendered Application.

## 18. GitLab CI release checks

Illustrative validation stage:

```yaml
stages: [validate]
default:
  image:
    name: "registry.example.com/platform/helm@sha256:<APPROVED_TOOL_HEX>"
    entrypoint: [""]

helm_release_preflight:
  stage: validate
  tags: [mr-validation]
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
  script:
    - |
      set -eu
      test -s charts/demo-app/Chart.lock
      helm dependency build charts/demo-app --skip-refresh
      helm lint charts/demo-app --strict
      for env in dev test staging prod; do
        helm template "demo-$env" charts/demo-app --include-crds \
          --namespace "demo-$env" -f "environments/$env/values.yaml" > /dev/null
      done
      sh tests/negative.sh

```

This source check requires the [Chapter 033](033-helm-dependencies-oci-registries-chart-packaging-supply-chain-security.md) sibling library and [Chapter 032](032-advanced-helm-templates-functions-helpers-values-schema-design.md) negative test files. Run on an isolated runner without deployment credentials. Replace the tool image placeholder with a real approved digest. Add schema checks, policy-as-code, secret scanning, signature/provenance verification and controlled approvals. A passing lint/render stage is **not** sufficient for production promotion.

## 19. Release readiness checklist

Before any production release:

- Approved source, chart version and immutable image digest are recorded.
- Security and policy checks pass.
- Chart dependencies and provenance are trusted.
- Resource quota, surge capacity and PDB compatibility are reviewed.
- Probes, Service selectors and configuration checksums are validated.
- Database and API backward compatibility are documented.
- Previous chart and image artifacts remain retrievable.
- Release window, owner, rollback authority and communications are assigned.
- Application SLIs and alert baselines are available.
- A rollback rehearsal or documented recovery procedure exists.

## 20. Troubleshooting matrix

| Symptom | Likely cause | Diagnostic action |
| --- | --- | --- |
| Helm upgrade times out | Unready Pods, hook or scheduling issue | `helm status`, events, rollout |
| `ImagePullBackOff` | Digest, registry auth or network | Pod events and registry evidence |
| `CrashLoopBackOff` | Application crash or liveness failures | Previous logs and probe config |
| No Service endpoints | Selector mismatch or unready Pods | EndpointSlices, Pod labels |
| HPA not scaling | Metrics missing or resource requests absent | `kubectl describe hpa` |
| Release pending-upgrade | Interrupted/stuck operation | History, hooks and events |
| Immutable field error | Changed Deployment selector or other immutable field | Compare manifests |
| Automatic rollback fails | Previous revision unavailable or cluster problem | History, events and artifacts |
| Release deployed but users fail | SLO regression or external dependency | Application telemetry |
| Argo CD reverts manual fix | Git desired state differs | Revert/approve GitOps state |

## 21. SRE incident runbook — Failed release

**Scenario:** A chart upgrade is marked failed, new Pods are unready and user-facing error rates increase.

1. Confirm cluster context, namespace, release ownership and current revision.
2. Stop further promotion and identify the incident commander/change owner.
3. Capture `helm status`, `helm history`, Kubernetes events and application SLIs.
4. Check image digest, probe paths, Service endpoints, quotas and dependencies.
5. Determine whether an old healthy ReplicaSet is still serving traffic.
6. Choose rollback according to ownership: Helm revision for standalone release; Git revert for Argo CD.
7. Execute the approved rollback; watch Pods and Service endpoints.
8. Verify 5xx/error-rate and latency recovery against baselines.
9. Preserve release evidence and record root cause, timeline and follow-ups.

Do not clear failures by deleting Helm release Secrets or bypassing admission policy.

## 22. Observability and SLO validation

Monitor:

- Helm release status and revision changes.
- Upgrade duration and failed upgrade count.
- Deployment desired/available replicas.
- Pod readiness, restarts, OOMKills and scheduling failures.
- Service EndpointSlices and ingress/backend health.
- HPA metrics and resource pressure.
- HTTP error rate, p95/p99 latency and throughput.
- Argo CD sync/health and drift for GitOps workloads.

Set thresholds using measured application SLOs; a successful Helm command is not sufficient evidence of a successful user-facing release.

## 23. Optional cleanup

Preserve sanitized evidence before uninstall because default uninstall removes release history. Confirm the context and ownership again. Only run this for the disposable, independently Helm-managed release.

```bash
release_helm history "$rel"
release_helm status "$rel"
read -r -p "Type the disposable release name to remove it: " remove_name
[[ "$remove_name" == "$rel" ]] || exit 1
release_helm uninstall "$rel" --wait --timeout 5m
release_helm list "${all_status[@]}" --filter "^$rel$"
lab_kube get deployment,service,configmap,serviceaccount,pods -l "app.kubernetes.io/instance=$rel"
```

Remove the temporary files in `$lab` after review. Verify cleanup does not affect shared resources. PersistentVolumes, CRDs and external resources may remain and require separate authorized lifecycle procedures. For GitOps-managed workloads, remove or update the Git source of truth instead.

## 24. Acceptance checklist

- [ ] Ownership verified: standalone Helm vs Argo CD.
- [ ] Chart lint/render and image digest verification completed.
- [ ] Disposable Helm release installed and inspected.
- [ ] Release history and values reviewed securely.
- [ ] Configuration upgrade created a new revision.
- [ ] Application endpoints and SLOs validated after upgrade.
- [ ] Failed readiness upgrade reproduced and diagnosed.
- [ ] Manual rollback restored a known-good revision.
- [ ] Automatic rollback behavior tested or limitation recorded.
- [ ] External data/CRD/hook rollback limitations documented.
- [ ] GitLab CI and GitOps promotion boundaries reviewed.
- [ ] Incident runbook and cleanup completed.

## 25. Evidence worksheet

```text
CHAPTER 034 — HELM RELEASE LIFECYCLE
Date:
Reviewer:
Cluster / context / namespace:
Helm version:
Release name:
Chart version:
Source Git commit:
Verified image digest:
Initial Helm revision/status:
Upgrade Helm revision/status:
Upgrade start/end and duration:
Pod ready/desired:
Service EndpointSlices:
HTTP health/config response:
Failure injection:
Failed revision/status:
Manual rollback revision/result:
Automatic rollback test/result:
Error-rate / p99 before and after:
GitOps ownership decision:
Rollback limitations:
Final score / pass:
Open risks and owners:
```

## 26. Knowledge checks

1. How is a Helm release revision different from a GitOps commit?
2. Why does automatic rollback not guarantee database recovery?
3. Why is `helm status deployed` insufficient to prove release success?
4. What are the operational risks of `--reuse-values`?
5. Why should Helm release Secrets be access-controlled?
6. How do `helm rollback`, `kubectl rollout undo` and Git revert differ?
7. Why are retained chart and image artifacts essential for recovery?
8. What would you investigate first for a `pending-upgrade` release?

## 27. Completion

**Pass:** You demonstrate an authorized standalone Helm release installation, upgrade, failure investigation, manual rollback, and documented automatic rollback behavior while maintaining clear Argo CD ownership boundaries.

## Official references

- [Kubernetes image references](https://kubernetes.io/docs/concepts/containers/images/)

- [curl response status](https://curl.se/docs/manpage.html)

- [Inspect a historical release manifest](https://helm.sh/docs/helm/helm_get_manifest/)
- [Helm 4 upgrade](https://helm.sh/docs/helm/helm_upgrade/)
- [Helm 3 upgrade](https://helm.sh/docs/v3/helm/helm_upgrade/)
- [Helm rollback](https://helm.sh/docs/helm/helm_rollback/)
- [Helm list](https://helm.sh/docs/helm/helm_list/)
- [Kubernetes Deployment rollout](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Argo CD Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Helm storage backends](https://helm.sh/docs/topics/advanced/)

---

[← Previous · 033](033-helm-dependencies-oci-registries-chart-packaging-supply-chain-security.md) · [GitOps index](../README.md) · [Next · 035 →](035-enterprise-helm-chart-engineering-security-release-operations-capstone.md)
