# Chapter 033 — Helm Dependencies, OCI Registries, Chart Packaging and Supply-Chain Security

**Part 07 — Enterprise Helm Chart Engineering** | **Chapter 033 / 100**  
**Audience:** SRE, infrastructure and platform engineers  
**Prerequisites:** Chapters 021–025 (software supply chain) and 031–032 (Helm chart engineering)  
**Architecture:** One Kubernetes cluster; `demo-dev`, `demo-test`, `demo-staging` and `demo-prod` are separate namespaces. GitLab CI produces trusted artifacts; Argo CD reconciles reviewed GitOps changes.

> **Safety:** Use a disposable GitLab project and registry, synthetic chart data and an approved test namespace. Never publish credentials or private registry tokens. Packaging and local verification are safe offline; pushing, installing and cloud-network changes require authorization. Examples that reference `registry.example.com` are placeholders.

## 1. Objectives

After this chapter, you can:

1. Explain Helm chart dependencies, subcharts, library charts and version constraints.
2. Use `Chart.lock` and `helm dependency build` to repeat dependency version selection.
3. Package a chart and inspect its archive.
4. Publish and retrieve a Helm chart using an OCI registry.
5. Distinguish chart package digest, application image digest, chart version and Git commit.
6. Validate chart content, schemas, rendered manifests and artifact integrity.
7. Describe chart signing, provenance and registry trust boundaries.
8. Design GitLab CI pipelines for trusted chart publication.
9. Integrate versioned charts with Argo CD without mixing deployment managers.
10. Troubleshoot dependency, registry, digest and supply-chain failures.

## 2. Enterprise artifact flow

```text
GitLab application source
  -> tests / security scans / SBOM / signing
  -> container image@sha256:<verified-image-digest>
  -> immutable registry artifact

GitLab Helm chart source
  -> check Chart.lock and build dependencies
  -> lint / schema / render / policy tests
  -> package demo-app-<chart-version>.tgz
  -> verify provenance / signature / digest
  -> OCI chart registry

Reviewed GitOps repository
  -> chart version / trusted OCI source
  -> verified application image digest
  -> environment values (nonsecret)
  -> Argo CD Application per namespace
  -> Kubernetes reconciliation
```

**Key separation:** Helm chart packages describe *how* to deploy; OCI application images contain *what* executes. They have different digests, signing policies and release lifecycles.

## 3. Helm dependency fundamentals

| Mechanism | Purpose | SRE risk |
| --- | --- | --- |
| `dependencies` in Chart.yaml | Declare subcharts | Unreviewed transitive functionality |
| Version constraint | Select acceptable chart versions | Unexpected updates if loosely bounded |
| `Chart.lock` | Record resolved dependency versions and digest | Stale lockfile |
| `helm dependency update` | Resolve versions and regenerate lock | May change dependency graph |
| `helm dependency build` | Reconstruct from lockfile | Fails if locked artifacts unavailable |
| `charts/` directory | Holds dependency archives or unpacked charts | Vendored artifacts and size |
| Library chart | Shared template functions, not workload objects | Template API coupling |
| `condition` / `tags` | Control subchart enablement | Surprise resource creation |

Without a lock, `helm dependency build` falls back to update behavior. Require a nonempty reviewed lock before CI builds. Its digest checks dependency declarations and resolution metadata. It does not pin the bytes of each dependency. Even a local helper can change under the same version. Pin the source commit, review changes and verify release artifacts independently. A dependency lock improves reproducibility but does not automatically establish that a dependency is trusted, free of vulnerabilities or available forever.

## 4. Dependency design choices

Use a dependency only when it materially simplifies chart ownership. Avoid embedding a database, message broker or privileged infrastructure component as an implicit application dependency without operational approval.

For this chapter, create a **local library chart** to practice dependency mechanics without reaching a public registry.

Directory:

```text
charts/
├── demo-app/
│   ├── Chart.yaml
│   ├── Chart.lock
│   ├── values.yaml
│   ├── values.schema.json
│   └── templates/
└── platform-common/
    ├── Chart.yaml
    └── templates/
        └── _labels.tpl
```

## 5. Lab A — Create a local library chart

`charts/platform-common/Chart.yaml`:

```yaml
apiVersion: v2
name: platform-common
description: Generic shared chart helpers for platform training
type: library
version: 0.1.0
```

`charts/platform-common/templates/_labels.tpl`:

```gotemplate
{{- define "platform-common.standardLabels" -}}
app.kubernetes.io/part-of: platform-training
{{- end -}}
```

Library charts contribute named templates but do not independently create Kubernetes resources. They can be versioned and reused across charts.

## 6. Declare and lock the dependency

In `charts/demo-app/Chart.yaml`, preserve existing metadata and add:

```yaml
dependencies:
  - name: platform-common
    version: 0.1.0
    repository: file://../platform-common
```

In the root `properties` object of `charts/demo-app/values.schema.json`, add this member alongside `image`, with commas between members. Helm supplies a dependency map and may populate its `global` map. This library takes no configuration. Preserve all existing schema checks.

```json
"platform-common": {
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "global": {"type": "object", "additionalProperties": false}
  }
}
```

Run in a fresh disposable copy of [Chapter 032](032-advanced-helm-templates-functions-helpers-values-schema-design.md) with Bash, Helm 4 or Helm 3.22 and GNU coreutils. Use an isolated Helm configuration without remote repositories. Run update only when intentionally resolving dependencies. Start at the repository root.

```bash
set -eu
helm dependency update charts/demo-app --skip-refresh
test -s charts/demo-app/Chart.lock
helm dependency list charts/demo-app
helm dependency build charts/demo-app --skip-refresh
helm lint charts/demo-app --strict
```

Expected: `charts/demo-app/Chart.lock` is generated and a packaged dependency is available in `charts/demo-app/charts/`.

The lock records dependency resolution. It does not authenticate the bytes of a local library. A change under the same local version can change the rebuilt package. Review and pin the entire source revision. Commit the library source, parent templates, schema, `Chart.yaml` and `Chart.lock`. Establish a repository policy for whether vendored `.tgz` dependencies are committed or reconstructed in CI; either way, make the policy explicit and test offline build requirements.

**Local path caveat:** `file://../platform-common` is convenient for a monorepo but requires that sibling directory in CI. A standalone checkout of `charts/demo-app` cannot resolve it.

## 7. Consume a library helper safely

In `charts/demo-app/templates/_helpers.tpl`, define a helper:

```gotemplate
{{- define "demo-app.platformLabels" -}}
{{- include "platform-common.standardLabels" . -}}
{{- end -}}
```

In the Deployment, replace only the top-level `metadata.labels` block as shown below. Preserve `name` and `namespace`. The parent owns `app.kubernetes.io/managed-by`. Keep the new part-of label out of the immutable selector.

```gotemplate
  labels:
    {{- include "demo-app.labels" . | nindent 4 }}
    {{- include "demo-app.platformLabels" . | nindent 4 }}
```

Validate that helper names are globally unique enough to avoid collisions with other chart dependencies.

## 8. Lab B — Package the chart

First verify the chart version and dependencies. Require an existing lock before building. Without one, dependency build can resolve dependencies like update. For this single-archive lab, compare the entire checksum line for the expected package. A successful check of a file listing some other archive would prove nothing about this package.

```bash
set -eu
test -s charts/demo-app/Chart.lock
helm dependency build charts/demo-app --skip-refresh
helm lint charts/demo-app --strict
mkdir dist
helm package charts/demo-app --destination dist
for env in dev test staging prod; do
  helm template "demo-$env" dist/demo-app-0.1.0.tgz --include-crds \
    --namespace "demo-$env" -f "environments/$env/values.yaml" > "dist/rendered-$env.yaml"
  test -s "dist/rendered-$env.yaml"
done
```

Expected package name:

```text
dist/demo-app-0.1.0.tgz
```

Inspect without installing:

```bash
helm show chart dist/demo-app-0.1.0.tgz
helm show values dist/demo-app-0.1.0.tgz
helm template demo-dev dist/demo-app-0.1.0.tgz \
  --namespace demo-dev -f environments/dev/values.yaml
```

On PowerShell, calculate a local file checksum:

```powershell
Get-FileHash .\dist\demo-app-0.1.0.tgz -Algorithm SHA256
```

On Linux with GNU coreutils (on macOS use `shasum -a 256` instead) replace the checksum file only for a fresh build.

```bash
sha256sum dist/demo-app-0.1.0.tgz > dist/SHA256SUMS
sha256sum dist/demo-app-0.1.0.tgz | cmp - dist/SHA256SUMS
```

A local `.tgz` SHA-256 checksum is **not interchangeable** with an OCI registry manifest digest. Record each identifier with its artifact type.

## 9. Chart version and application version policy

Metadata excerpt only. Preserve the dependencies from section 6. This assumes 0.1.0 has never been published. `appVersion` is informational.

```yaml
apiVersion: v2
name: demo-app
type: application
version: 0.1.0
appVersion: "1.0.0"
```

Use a deliberate chart version bump whenever packaged chart content changes. Avoid silently overwriting a published chart version. Application image updates may occur independently, using the same chart with a new reviewed image digest in GitOps values.

Suggested release record:

```text
Git commit:          <source-sha>
Chart name/version:  demo-app / 0.1.0
Chart OCI digest:    sha256:<registry-manifest-digest>
Image OCI digest:    sha256:<verified-image-digest>
Environment:         demo-dev
GitOps commit:       <approved-config-sha>
```

## 10. OCI registry fundamentals

Helm 4 and Helm 3.8+ support OCI chart storage in registries. A registry reference typically uses `oci://`:

```text
oci://registry.example.com/platform/charts/demo-app
```

For push, use the repository prefix. Helm infers `demo-app` and the `0.1.0` tag from chart metadata. Pull uses the full chart path. The registry path and chart name/version must satisfy Helm OCI naming/version rules. The registry must support OCI artifacts and the account must have appropriate permissions.

## 11. Lab C — Authenticate to an approved registry

**Do not embed a token in command history.** Prefer an ephemeral CI job token or approved workload identity.

Example interactive login:

```bash
helm registry login registry.example.com \
  --username "<approved-user>"
```

Enter the credential only when prompted by the Helm CLI. In automation, use `--password-stdin` with an approved masked secret injection mechanism; do not echo tokens in logs.

Stay signed in through section 12. Use a disposable user profile. Avoid reusing personal long-lived credentials in shared GitLab runners.

## 12. Lab D — Push and pull a chart

**Optional, requires approved registry and credentials.**

```bash
set -eu
trap 'helm registry logout registry.example.com' EXIT
mkdir pulled
sha256sum dist/demo-app-0.1.0.tgz | cmp - dist/SHA256SUMS
helm push dist/demo-app-0.1.0.tgz \
  oci://registry.example.com/platform/charts

helm pull oci://registry.example.com/platform/charts/demo-app \
  --version 0.1.0 --destination pulled

helm show chart \
  oci://registry.example.com/platform/charts/demo-app \
  --version 0.1.0
```

Run these commands in the same Bash script. Read the `Digest:` line for the OCI manifest. A signed pull can print `Chart Hash Verified:` first, which refers to the archive. Record and compare the push and pull manifest digests against trusted release evidence. Stop on any mismatch. Compare the package bytes before rendering. For the signed path in section 13, add `--verify --keyring "$PUBLIC_RING"` to pull and use checksums from the signed build.

```bash
cmp dist/demo-app-0.1.0.tgz pulled/demo-app-0.1.0.tgz
helm template demo-dev pulled/demo-app-0.1.0.tgz \
  --namespace demo-dev -f environments/dev/values.yaml
```

Verify registry-provided digest and provenance through the approved registry/security tooling. Do not assume a successful `helm pull` proves the publisher is trusted.

## 13. OCI digest verification and signatures

There are several distinct controls:

1. **Integrity:** Content matches a known digest.
2. **Authenticity:** A signature or attestation is tied to a trusted signer identity.
3. **Provenance:** Evidence links the artifact to a reviewed source and build workflow.
4. **Policy:** Admission or CI evaluates trust, allowed publishers and vulnerability thresholds.
5. **Deployment identity:** The deployed chart and image are the exact approved artifacts.

Helm's traditional `helm package --sign` and `helm verify` use PGP-based provenance for chart packages. OCI registries and organizations may instead use compatible artifact-signing workflows (for example, Sigstore/Cosign) where the tooling and artifact media types are supported. **Do not assume all registries, Helm clients or Argo CD versions automatically verify OCI chart signatures.**

For a signed build, replace the section 8 packaging command with the following commands. Keep the subsequent four renders and checksum step. Use an approved isolated signer with a compatible secret keyring, a protected passphrase file and a separately distributed public keyring containing only the approved signer. Check its fingerprint through an independent channel. Never put those files in the chart or artifacts.

```bash
helm package charts/demo-app --destination dist --sign \
  --key "$SIGNER" --keyring "$SECRET_RING" --passphrase-file "$PASSPHRASE_FILE"
helm verify dist/demo-app-0.1.0.tgz --keyring "$PUBLIC_RING"
```

Keep the adjacent `.tgz.prov` file for Helm to upload with the chart. A successful local checksum only detects change relative to that checksum file. If someone can replace both files, require a trusted signature and release record.

A verified image signature does not verify the chart, and a verified chart does not verify the image.

## 14. GitLab CI: trusted packaging pipeline

Illustrative `.gitlab-ci.yml`:

```yaml
stages: [validate, package, publish]
default:
  image:
    name: "registry.example.com/platform/helm@sha256:<APPROVED_TOOL_HEX>"
    entrypoint: [""]

helm_validate:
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

helm_package:
  stage: package
  tags: [trusted-build]
  needs: [helm_validate]
  environment: chart-signing
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
      when: manual
      allow_failure: false
  script:
    - |
      set -eu
      test -s charts/demo-app/Chart.lock
      helm dependency build charts/demo-app --skip-refresh
      mkdir dist
      helm package charts/demo-app --destination dist --sign \
        --key "$SIGNER" --keyring "$SECRET_RING" --passphrase-file "$PASSPHRASE_FILE"
      helm verify dist/demo-app-0.1.0.tgz --keyring "$PUBLIC_RING"
      for env in dev test staging prod; do
        helm template "demo-$env" dist/demo-app-0.1.0.tgz --include-crds \
          --namespace "demo-$env" -f "environments/$env/values.yaml" > /dev/null
      done
      sha256sum dist/demo-app-0.1.0.tgz > dist/SHA256SUMS
  artifacts:
    paths: [dist/demo-app-0.1.0.tgz, dist/demo-app-0.1.0.tgz.prov, dist/SHA256SUMS]
    expire_in: 7 days

helm_publish:
  stage: publish
  tags: [trusted-publish]
  environment: chart-publication
  needs:
    - job: helm_package
      artifacts: true
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
      when: manual
      allow_failure: false
  script:
    - |
      set -eu
      pkg=dist/demo-app-0.1.0.tgz
      test -s "$pkg" && test -s "$pkg.prov" || exit 1
      test ! -L "$pkg" && test ! -L "$pkg.prov" || exit 1
      sha256sum "$pkg" | cmp - dist/SHA256SUMS
      helm verify dist/demo-app-0.1.0.tgz --keyring "$PUBLIC_RING"
      test -n "$REGISTRY_USER"
      test -n "$REGISTRY_PASSWORD"
      trap 'helm registry logout registry.example.com' EXIT
      printf '%s' "$REGISTRY_PASSWORD" | helm registry login registry.example.com --username "$REGISTRY_USER" --password-stdin
      helm push "$pkg" oci://registry.example.com/platform/charts
      mkdir pulled
      helm pull oci://registry.example.com/platform/charts/demo-app \
        --version 0.1.0 --destination pulled --verify --keyring "$PUBLIC_RING"
      cmp "$pkg" pulled/demo-app-0.1.0.tgz
```

Include cmp and sha256sum in the publisher image. Compare the checksum line for the specific archive, then verify with the separately trusted signer keyring. A matching checksum alone cannot establish approval. The publisher must have pull access and registry support for Helm provenance. If readback fails, the push may already have succeeded. Stop promotion, preserve the OCI manifest digest and investigate before retrying. Never overwrite a release tag to repair a failed check.

Keep `tests/negative.sh` from Chapter 032. Use fresh isolated workspaces, protected runners and two separately protected environments with restricted approvers. Provision signing files only in chart-signing and registry credentials only in chart-publication. Provide the trusted public keyring independently to both. Use a pinned image with sh, Helm, grep and sha256sum. Disable debug tracing. Require external policy and source review before signing and verify the pushed digest and signed pull before promotion. Update the exact versioned filenames together on each bump.

**Template only:** Replace tool image digests, registry hostname and credentials with approved equivalents. The `publish` job must additionally be protected by runner isolation, protected branches, authorized credentials, package-version immutability, signature/provenance policy and appropriate approvals. A default-branch rule alone is not a complete security boundary. Prefer a dedicated publish identity with least-privilege access.

## 15. GitOps chart consumption

Two common patterns:

**A. Git-sourced chart:** Argo CD reads the chart and values from the GitOps repository. A reviewed Git commit identifies chart changes.

**B. OCI-sourced chart:** Argo CD references a published chart version in a trusted OCI registry and applies approved values. Verify that the installed Argo CD version and repository configuration support your chosen OCI chart source.

For a Helm OCI repository in Argo CD, enable OCI on the Helm repository and use `registry.example.com/platform/charts` without the Helm CLI scheme, `chart: demo-app` and `targetRevision: "0.1.0"`. Check the installed version and supply values from a separately configured Git source when they live outside the archive. With Git sourcing, ensure Argo CD can access the sibling chart or supply reviewed vendored dependencies.

For either approach:
- Use a distinct Argo CD Application per environment namespace.
- Keep environment configuration in Git.
- Promote the same immutable application image digest.
- Apply chart version changes deliberately, not as floating updates.
- Record the resolved chart artifact digest in release evidence when the platform supports it.
- Do not manage the same resources with an independent Helm release controller.

A chart version alone is not proof of immutability if the registry permits overwriting tags/versions.

## 16. Dependency governance

Before accepting a chart dependency:

1. Confirm maintainer, source repository and ownership.
2. Review dependency purpose and privileged resources.
3. Pin an approved version and commit `Chart.lock`.
4. Validate checksums and registry/source integrity.
5. Scan rendered manifests for permissions, host access, images and secret handling.
6. Review CRDs and hooks for cluster-wide effects.
7. Assess transitive dependencies and support lifecycle.
8. Document upgrade, rollback and vulnerability response procedures.

Helm dependencies may render cluster-scoped resources even when the parent chart is deployed to a namespace. Always inspect output.

## 17. CRDs, hooks and installation-order hazards

Charts may include CRDs in `crds/` or resources annotated with Helm hooks. These require special attention:

- CRDs are cluster-scoped and can affect multiple tenants.
- Helm installs missing definitions from `crds/` before templates by default. It skips existing definitions and leaves upgrades and deletion to the operator. Inspect them with `helm template --include-crds`.
- Hooks can create Jobs and side effects not obvious from standard Deployments.
- Argo CD and Helm handle hooks differently; verify compatibility before migration.
- Never let an unreviewed application chart implicitly install or upgrade shared platform CRDs.

Use dedicated, reviewed platform change procedures for cluster-scoped components.

## 18. Failure-injection matrix

Perform tests offline or in a disposable registry:

| Test | Fault | Expected symptom | Recovery |
| --- | --- | --- | --- |
| A | Delete `Chart.lock` | CI precheck fails. Bare Helm build can recreate the lock | Regenerate and review lock |
| B | Change dependency version without updating lock | Dependency mismatch or stale lock | Review `helm dependency update` diff |
| C | Remove local library chart path | Dependency build fails | Restore source or use trusted OCI repo |
| D | Corrupt chart archive | Package/render/verification fails | Rebuild from trusted source |
| E | Wrong registry credentials | OCI push/pull denied | Fix scoped identity |
| F | Pull nonexistent chart version | Not found | Restore approved version |
| G | Reuse chart version with changed content | Immutability/policy conflict | Bump version and republish |
| H | Mismatched chart/image digest records | Release provenance inconsistent | Reconcile artifact evidence |
| I | Untrusted subchart with cluster role | Security policy violation | Remove dependency and review |
| J | OCI signature absent/untrusted | Trust policy fails | Publish signed approved artifact |
| K | Change the local part-of label without bumping the library version in a disposable copy | Build can succeed with an unchanged lock and changed rendered output | Restore the reviewed source, rebuild and check the label |

A test is successful only when the failure is detected and the approved recovery is demonstrated.

## 19. SRE troubleshooting commands

```bash
set -eu
helm version
test -s charts/demo-app/Chart.lock
helm dependency build charts/demo-app --skip-refresh
helm dependency list charts/demo-app
helm lint charts/demo-app --strict
helm show chart dist/demo-app-0.1.0.tgz
helm show values dist/demo-app-0.1.0.tgz
helm template demo-dev dist/demo-app-0.1.0.tgz \
  --namespace demo-dev -f environments/dev/values.yaml
```

For authorized OCI access:

```bash
helm show chart oci://registry.example.com/platform/charts/demo-app --version 0.1.0
helm pull oci://registry.example.com/platform/charts/demo-app --version 0.1.0
```

Review registry audit logs, repository permissions and artifact metadata when troubleshooting authentication or integrity failures.

## 20. Incident runbook — Untrusted chart promotion

**Scenario:** A production GitOps change references a chart package whose content differs from the approved release evidence.

1. Stop further environment promotion and preserve audit records.
2. Identify GitOps commit, chart version, OCI digest, image digest and publisher.
3. Determine whether the registry artifact was overwritten or an incorrect version was selected.
4. Validate signatures, provenance and dependency lock against trusted records.
5. Assess rendered resources for privileged or unexpected changes.
6. Revert GitOps desired state to a retained, verified chart and image combination.
7. Verify Argo CD reconciliation and user-facing SLIs.
8. Rotate compromised registry credentials if indicated.
9. Record impact, root cause and registry immutability/policy improvements.

Do not “fix” the problem by disabling signature verification or admission policy.

## 21. Operational monitoring

Track:
- Helm dependency resolution failures.
- Chart lint/render/policy failure rate.
- OCI publish and pull failures.
- Chart version overwrite attempts.
- Signature/provenance validation failures.
- Registry credential and permission changes.
- Unexpected cluster-scoped resources.
- Argo CD OutOfSync/Degraded applications.
- Deployment availability and error/latency SLOs.

Establish alerts based on observed baselines and release criticality.

## 22. Cleanup

After preserving evidence, remove only the generated files you created in the disposable copy. Check registry logout and discard the isolated profile. Keep `Chart.lock` and reviewed source files. Do not delete published registry artifacts or tags unless the authorized retention process explicitly permits it.

## 23. Acceptance checklist

- [ ] Local library chart created and referenced.
- [ ] `Chart.lock` generated, reviewed and retained.
- [ ] Dependency build and lint succeed.
- [ ] Chart package created and inspected.
- [ ] All four environment overlays render.
- [ ] Local archive checksum recorded.
- [ ] OCI push/pull tested or registry limitation documented.
- [ ] Chart and image digests recorded separately.
- [ ] Signing/provenance trust requirements documented.
- [ ] GitLab CI publish boundary reviewed.
- [ ] Argo CD chart consumption model selected.
- [ ] CRD/hook/dependency security risks reviewed.
- [ ] Negative tests and incident recovery documented.

## 24. Evidence worksheet

```text
CHAPTER 033 — HELM DEPENDENCIES AND OCI SUPPLY CHAIN
Date:
Reviewer:
Source repository / commit:
Helm version:
Parent chart / version:
Dependency names / versions:
Chart.lock reviewed:
Dependency build:
Lint result:
Rendered Dev/Test/Staging/Prod:
Chart package filename:
Local package SHA-256:
OCI registry / chart version:
OCI manifest digest:
Signature/provenance verification:
Application image digest:
GitLab publish pipeline:
GitOps commit / Argo CD source:
Negative tests:
Rollback chart/image reference:
Open risks / owners:
```

## 25. Knowledge checks

1. What does `Chart.lock` guarantee, and what does it not guarantee?
2. How do `helm dependency update` and `helm dependency build` differ?
3. Why use a library chart instead of duplicating helpers?
4. Why are the chart archive SHA-256 and OCI manifest digest different identifiers?
5. Why is chart signing independent of image signing?
6. What can go wrong if an OCI registry allows version overwrites?
7. Why do CRDs and Helm hooks require extra governance?
8. Why must a GitOps deployment record both chart and image provenance?

## 26. Completion

**Pass:** The operator packages a chart from reviewed sources with a locked local library dependency, validates all environment overlays, documents trusted OCI publication and verifies artifact provenance and rollback boundaries.

## Official references

- [Helm dependency build](https://helm.sh/docs/helm/helm_dependency_build/)
- [Helm OCI registries](https://helm.sh/docs/topics/registries/)
- [Helm provenance](https://helm.sh/docs/topics/provenance/)
- [Helm CRDs](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/)
- [Argo CD private repositories](https://argo-cd.readthedocs.io/en/stable/user-guide/private-repositories/)
- [GitLab protected environments](https://docs.gitlab.com/ci/environments/protected_environments/)

---

[← Previous · 032](032-advanced-helm-templates-functions-helpers-values-schema-design.md) · [GitOps index](../README.md) · [Next · 034 →](034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md)
