# Chapter 035 — Enterprise Helm Chart Engineering, Security and Release Operations Capstone

**Part 07 — Enterprise Helm Chart Engineering (Final Capstone)**  
**Chapter:** 035 of 100  
**Audience:** SRE, infrastructure, Kubernetes and platform operations teams  
**Prerequisites:** Chapters 031–034 and the software supply-chain foundations in Chapters 021–025  
**Deployment model:** One shared training Kubernetes cluster with four namespaces: `demo-dev`, `demo-test`, `demo-staging`, `demo-prod`.

> **Safety and scope:** This capstone uses generic names and a disposable application. The four namespaces are not four separate clusters and do not provide hard security or control-plane isolation. Never test faults against production workloads. The default path is offline chart validation. Optional live exercises require an approved isolated namespace, verified image digest, authorized registry and clear resource ownership. In the reference production workflow **Argo CD owns deployments**, and GitLab CI builds, tests, packages and publishes; do not use independent Helm upgrades against Argo CD-managed objects.

## 1. Mission and exit criteria

You are the on-call platform engineer responsible for certifying a reusable Helm chart and its release process before the platform team adopts it.

Deliver a complete evidence-backed package that:

1. Renders a single chart correctly for Dev, Test, Staging and Production.
2. Enforces stable naming, selectors, typed values and configuration-driven rollouts.
3. Uses immutable OCI image digests and reviewed chart dependencies.
4. Applies non-root security, least privilege, probes, resource requests/limits and optional HPA/PDB/NetworkPolicy.
5. Detects invalid inputs and policy violations before deployment.
6. Supports approved packaging, publishing, provenance verification and environment promotion.
7. Demonstrates a failed rollout, diagnosis, rollback and restored application health.
8. Produces operational runbooks, a change record, evidence and a scored acceptance decision.

**Passing standard:** At least 85/100 points, with no failed critical controls and all required evidence present. An untested integration must be marked **Not Tested**, not assumed successful.

## 2. Reference architecture

```text
                      GitLab source repository
                                |
                    tests / chart lint / policy
                                |
                  dependency lock + build checks
                                |
                 chart package + SBOM/provenance
                                |
                      trusted OCI chart registry
                                |
       verified application image@sha256:<immutable-digest>
                                |
                        reviewed GitOps MRs
                                |
                     Argo CD renders Helm chart
                                |
                  ONE Kubernetes cluster
                                |
        +-----------------------+----------------------+
        |                       |                      |
     demo-dev                demo-test            demo-staging
        |                       |                      |
        +-----------------------+----------------------+
                                |
                             demo-prod
                                |
                Deployment / Service / ConfigMap
                 optional HPA / PDB / NetworkPolicy
                                |
                  readiness / EndpointSlices / SLIs
```

Each environment has a separate Argo CD Application, namespace and values overlay. Promotion changes approved GitOps desired state; it does not rebuild the image. Production-critical systems may warrant separate clusters, accounts and stronger boundaries.

## 3. Required repository deliverables

```text
enterprise-helm-capstone/
├── .gitlab-ci.yml
├── charts/
│   ├── demo-app/
│   │   ├── Chart.yaml
│   │   ├── Chart.lock
│   │   ├── values.yaml
│   │   ├── values.schema.json
│   │   └── templates/
│   │       ├── _helpers.tpl
│   │       ├── configmap.yaml
│   │       ├── deployment.yaml
│   │       ├── service.yaml
│   │       ├── serviceaccount.yaml
│   │       ├── hpa.yaml
│   │       ├── pdb.yaml
│   │       └── networkpolicy.yaml
│   └── platform-common/
│       ├── Chart.yaml
│       └── templates/_labels.tpl
├── environments/
│   ├── dev/values.yaml
│   ├── test/values.yaml
│   ├── staging/values.yaml
│   └── prod/values.yaml
├── tests/
│   ├── negative-values/
│   ├── negative.sh
│   ├── render.sh
│   └── verify-render.py
└── docs/
    ├── CHANGE-RECORD.md
    ├── RUNBOOK.md
    ├── ACCEPTANCE.md
    └── EVIDENCE.md
```

Reuse the **complete, tested chart from Chapters 031–033** rather than creating a new, incompatible chart. [Chapter 032](032-advanced-helm-templates-functions-helpers-values-schema-design.md) adds conditional HPA/PDB/NetworkPolicy and validation guards; [Chapter 033](033-helm-dependencies-oci-registries-chart-packaging-supply-chain-security.md) adds the local library dependency. [Chapter 034](034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md) provides the standalone Helm release exercises.

## 4. Preflight and operational safety

Use a clean disposable checkout with Chapters 031–033 assembled, including `tests/negative.sh` and its fixtures. Run from the repository root with Helm 3.22 or Helm 4, a POSIX shell, Python 3 and a reviewed PyYAML installation. Keep generated files private and outside version control.

```bash
helm version
git status --short
```

Record:

```text
Training cluster/context:
Namespace(s):
Chart source commit:
Chart version:
Dependency lock digest/revision:
Approved OCI chart digest:
Approved OCI image digest:
Release owner:
Rollback owner:
Authorized change window:
Application SLO baseline:
```

For offline validation, no Kubernetes write permissions are required.

For optional live tests, use an **independent disposable namespace** such as `demo-helm-capstone-lab`, created by an authorized administrator. Check that no Argo CD Application or other controller already owns the chosen objects. Do not create or delete namespaces without approval.

## 5. Phase 1 — Chart architecture audit

Audit `Chart.yaml`, `values.yaml`, `values.schema.json`, helpers and templates.

| Control | Required outcome |
| --- | --- |
| Chart metadata | Correct `apiVersion: v2`, chart name and SemVer version |
| Dependencies | Explicit approved versions and reviewed `Chart.lock` |
| Labels | Stable Deployment selectors and matching Service selectors |
| Values | Typed defaults and environment-specific overlays |
| Configuration | ConfigMap nonsecret; checksum triggers new Pod template |
| Image | `repository@sha256:<verified-digest>` |
| Workload | Non-root, seccomp, no privilege escalation, capabilities dropped |
| Availability | Startup/readiness/liveness probes, rolling-update constraints |
| Resources | CPU/memory requests and limits |
| Identity | ServiceAccount and no unneeded API token mounting |
| Scaling | HPA conditional, no competing replica ownership |
| Disruption | PDB conditional and compatible with replica capacity |
| Network | NetworkPolicy off until real traffic flows reviewed |

**Security caveat:** A valid 64-character digest string proves format, not authenticity. Use approved registry and signing/provenance verification to establish trust.

## 6. Phase 2 — Four-environment values audit

Example environment matrix:

| Setting | Dev | Test | Staging | Production |
| --- | --- | --- | --- | --- |
| Namespace | `demo-dev` | `demo-test` | `demo-staging` | `demo-prod` |
| Replica baseline | 2 | 2 | 3 | 3 |
| HPA | Off | Off | On | On |
| PDB | Off | Off | On | On |
| Logging | debug | info | info | warn |
| Feature flag | On | Off | Off | Off |
| Image | Same verified digest | Same digest | Same digest | Same digest |
| Chart | Approved version | Approved version | Approved version | Approved version |

The image digest is **identical across a single promotion wave**. Each environment may be at a different approved version while promotion is in progress, but a promotion must never silently rebuild an environment-specific artifact.

Ensure the chart's `values.schema.json` accepts each overlay and that the values do not include real credentials.

## 7. Phase 3 — Dependency and packaging checks

From the repository root:

```bash
set -eu
test -s charts/demo-app/Chart.lock
helm dependency build charts/demo-app --skip-refresh
helm dependency list charts/demo-app
helm lint charts/demo-app --strict
mkdir dist
helm package charts/demo-app --destination dist
helm show chart dist/demo-app-0.1.0.tgz
```

Replace `0.1.0` in the final command with the actual reviewed chart version if it differs. This exercise pins 0.1.0. Change every matching CI path and pull version together for a new release. Use a fresh checkout to avoid stale archives. Without the precheck, Helm can regenerate a missing lock. Review the sibling source at the pinned commit because the lock does not authenticate its contents.

Verify `Chart.lock` matches the reviewed dependency declaration and that the local `platform-common` library chart is present. A local `file://` dependency requires the sibling directory in the CI checkout.

**PowerShell:**

```powershell
New-Item -ItemType Directory -Force dist | Out-Null
Get-FileHash .\dist\demo-app-0.1.0.tgz -Algorithm SHA256
```

**Linux with GNU coreutils** (use `shasum -a 256` on macOS)

```bash
sha256sum dist/demo-app-0.1.0.tgz
```

The archive SHA-256 and registry OCI manifest digest are different identifiers. Capture both when available.

## 8. Phase 4 — Render all environments

Save as `tests/render.sh`. Validate the packaged candidate with the Chapter 032 release names. Align Argo CD Application and release names when the instance label tracks Applications.

```bash
set -eu
pkg=${1:?supply a packaged chart}
for env in dev test staging prod; do
  values="environments/$env/values.yaml"
  helm lint "$pkg" --strict --namespace "demo-$env" -f "$values"
  helm template "demo-$env" "$pkg" --namespace "demo-$env" \
    --include-crds -f "$values" > "rendered-$env.yaml"
  test -s "rendered-$env.yaml"
done
```

Run in the same checkout.

```bash
sh tests/render.sh dist/demo-app-0.1.0.tgz
```

Expected results

- Dev/Test: Deployment, Service, ConfigMap and ServiceAccount.
- Staging/Production: those resources plus HPA and PDB.
- NetworkPolicy: only where explicitly enabled and reviewed.
- Every Deployment image uses an immutable digest.
- Deployment selectors and Service selectors agree.
- HPA-enabled Deployment omits independent `spec.replicas`.

This chart emits explicit namespaces. Check each against the Argo CD destination. The baseline keeps NetworkPolicy disabled. A reviewed change to the resource inventory or budgets requires updating these expected values and testing that change.

## 9. Phase 5 — Automated rendered-manifest verification

Create `tests/verify-render.py`:

```python
#!/usr/bin/env python3
"""Check the specific Chapter 035 candidate matrix. Requires PyYAML."""
import argparse
import os
import re
from pathlib import Path
import yaml

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=["offline", "release"])
mode = parser.parse_args().mode
approved = os.getenv("APPROVED_IMAGE", "")

def require(condition, message):
    if not condition:
        raise ValueError(message)

class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        require(len(result) == len(node.value), "duplicate YAML key")
        return result

def check(env):
    ns = "demo-" + env
    name = ns + "-demo-app"
    scaled = env in ("staging", "prod")
    versions = dict(Deployment="apps/v1", Service="v1", ConfigMap="v1", ServiceAccount="v1")
    if scaled:
        versions.update(HorizontalPodAutoscaler="autoscaling/v2", PodDisruptionBudget="policy/v1")
    objects = {}
    with Path(f"rendered-{env}.yaml").open(encoding="utf-8") as stream:
        for obj in yaml.load_all(stream, Loader=UniqueLoader):
            if obj is None:
                continue
            kind = obj["kind"]
            require(kind in versions and kind not in objects, "unexpected or duplicate resource")
            require(obj["apiVersion"] == versions[kind], "API version")
            meta = obj["metadata"]
            require(meta["namespace"] == ns, "namespace")
            require(meta["name"] == (name + "-config" if kind == "ConfigMap" else name), "name")
            objects[kind] = obj
    require(objects.keys() == versions.keys(), "missing resource")
    dep = objects["Deployment"]["spec"]
    svc = objects["Service"]["spec"]
    pod = dep["template"]
    labels = {"app.kubernetes.io/name": "demo-app", "app.kubernetes.io/instance": ns}
    require(dep["selector"] == {"matchLabels": labels} and svc["selector"] == labels, "selectors")
    require(pod["metadata"]["labels"] == labels, "Pod labels")
    require(set(svc) == {"selector", "type", "ports"}, "unexpected Service settings")
    require(svc["type"] == "ClusterIP" and svc["ports"] == [
        dict(name="http", port=80, targetPort="http", protocol="TCP")], "Service port")
    require(dep["strategy"] == dict(type="RollingUpdate", rollingUpdate=dict(
        maxSurge=1, maxUnavailable=0)), "rolling update")
    if scaled:
        hpa = objects["HorizontalPodAutoscaler"]["spec"]
        pdb = objects["PodDisruptionBudget"]["spec"]
        require("replicas" not in dep, "competing replica ownership")
        require(hpa["scaleTargetRef"] == dict(apiVersion="apps/v1", kind="Deployment", name=name),
                "HPA target")
        require(hpa["minReplicas"] == 3 and hpa["maxReplicas"] == (6 if env == "staging" else 8),
                "HPA bounds")
        require(hpa["metrics"] == [dict(type="Resource", resource=dict(name="cpu",
                target=dict(type="Utilization", averageUtilization=70)))], "HPA CPU target")
        require(hpa["behavior"] == dict(scaleDown=dict(stabilizationWindowSeconds=300)),
                "HPA stabilization")
        require(pdb == dict(minAvailable=2, selector=dep["selector"]), "PDB")
    else:
        require(dep["replicas"] == 2, "fixed replicas")
    expected = dict(APP_ENV=env, FEATURE_ENABLED=str(env == "dev").lower(),
                    LOG_LEVEL={"dev": "debug", "prod": "warn"}.get(env, "info"))
    require(objects["ConfigMap"]["data"] == expected, "configuration")
    checksum = pod["metadata"]["annotations"]["checksum/config"]
    require(re.fullmatch("[a-f0-9]{64}", checksum), "checksum format")
    spec = pod["spec"]
    require(spec["serviceAccountName"] == name and spec["automountServiceAccountToken"] is False
            and objects["ServiceAccount"]["automountServiceAccountToken"] is False, "identity")
    require(not any(spec.get(k) for k in ("hostNetwork", "hostIPC", "hostPID", "volumes",
                                         "initContainers", "ephemeralContainers")), "Pod isolation")
    security = spec["securityContext"]
    require(security["runAsNonRoot"] is True and security["runAsUser"] == 65532
            and security["runAsGroup"] == 65532 and security["seccompProfile"] == {"type": "RuntimeDefault"},
            "Pod security")
    container, = spec["containers"]
    require(container["name"] == "demo-app" and container["imagePullPolicy"] == "IfNotPresent"
            and not set(container).intersection({"command", "args", "lifecycle", "volumeMounts"}),
            "unexpected execution settings")
    require(container["securityContext"] == dict(allowPrivilegeEscalation=False,
            readOnlyRootFilesystem=True, capabilities={"drop": ["ALL"]}), "container security")
    require(container["envFrom"] == [{"configMapRef": {"name": name + "-config"}}]
            and not container.get("env"), "configuration source")
    require(container["ports"] == [dict(name="http", containerPort=8080)], "container port")
    require(container["resources"] == dict(requests=dict(cpu="100m", memory="64Mi"),
            limits=dict(cpu="500m", memory="256Mi")), "resource budget")
    for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
        require(container[probe]["httpGet"] == dict(path="/healthz", port="http"), probe)
    image = container["image"]
    require(re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+(:[1-9][0-9]{0,4})?/[a-z0-9._/-]+@sha256:[0-9a-f]{64}", image),
            "image format")
    if mode == "release":
        require(image == approved and image.split("/", 1)[0].split(":")[0] != "registry.example.com"
                and not image.endswith("@sha256:" + "a"*64), "unapproved or placeholder image")
    return image

images = set()
for env in ("dev", "test", "staging", "prod"):
    try:
        images.add(check(env))
    except (OSError, yaml.YAMLError, KeyError, TypeError, AttributeError, ValueError) as exc:
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        raise SystemExit(f"FAIL {env}: {reason}") from None
if len(images) != 1:
    raise SystemExit("FAIL: candidate images differ")
print(f"PASS: {mode} manifest checks only")
```

Run in the prepared Python environment.

```bash
python tests/verify-render.py offline
```

For this pre-admission fixture, reject extra Service fields such as externalIPs. Even a ClusterIP Service can accept traffic sent to external addresses routed to the nodes when the cluster supports it. Do not apply this exact field comparison to a live object with server defaults.

Offline mode accepts the Chapter 031 synthetic digest. For the release candidate, supply the approved real image through the reviewed values files, render again and run `python tests/verify-render.py release` with `APPROVED_IMAGE` set independently from verified release evidence. This matrix represents a single candidate across all environments, even when live promotion is staggered.

The script checks this chart's baseline. It checks checksum format only. Repeat the [Chapter 034](034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md) comparison to verify checksum changes. Run Kubernetes API schema validation, secret scanning and admission policy checks separately. Neither mode authenticates a signer or tests traffic.

## 10. Phase 6 — Negative tests and guardrails

Create malformed values files or use approved overrides to prove rejection:

| Negative test | Injection | Required result |
| --- | --- | --- |
| Invalid digest | `image.digest: latest` | Schema failure |
| Replica count zero | `replicaCount: 0` | Schema failure |
| Wrong boolean type | `networkPolicy.enabled: "yes"` | Schema failure |
| HPA min > max | Enable HPA with `minReplicas: 8`, `maxReplicas: 2` | Template guard failure |
| PDB too strict | Enable PDB with `minAvailable: 5`, `replicaCount: 2`, HPA off | Guard failure |
| Selector override | Reserved label in `extraLabels` | Schema or guard failure |
| Invalid Service type | `service.type: LoadBalancer` | Schema failure |
| Unavailable dependency | Remove local library chart in disposable copy | Dependency build failure |
| Missing config | Set `config.appEnv` to null to remove the inherited value | Schema or template failure |
| Secret in values | Synthetic sentinel string matching secret-scan rule | Policy failure |

Run the nine [Chapter 032](032-advanced-helm-templates-functions-helpers-values-schema-design.md) tests. Exercise the additional matrix cases separately. Also test the verifier by changing one namespace and adding an unexpected resource in separate disposable renders. Regenerate clean output after each failure.

```bash
sh tests/negative.sh
```

A negative test passes only if the command **exits nonzero** and the expected guard is responsible. Do not inject real credentials.

## 11. Phase 7 — GitLab CI pipeline

The following example assumes an approved internal Helm tool image that includes Helm, Python and PyYAML. Replace the tool digest and runner tags with your organization's approved values.

```yaml
stages: [validate, package, publish]
default:
  image:
    name: "registry.example.com/platform/helm-python@sha256:<APPROVED_TOOL_HEX>"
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
      sh tests/negative.sh
      mkdir dist
      helm package charts/demo-app --destination dist
      sh tests/render.sh dist/demo-app-0.1.0.tgz
      python tests/verify-render.py offline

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
      sh tests/render.sh dist/demo-app-0.1.0.tgz
      python tests/verify-render.py release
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

Configure separate protected signing and publication environments as in Chapter 033. Provide signing keys only to the reviewed signing job and registry credentials only to publication. Provide the public keyring independently to both. Set `APPROVED_IMAGE` from trusted evidence in the signing job. Review all job and test code before signing. Use fresh runners with sh, grep, sha256sum, Helm, Python and PyYAML. Retain only the signed package, provenance and checksum as build artifacts.

**Additional controls** include trusted runners, protected credentials, protected branches/tags, MR approvals, secret scanning, policy validation, artifact immutability, signature/provenance checks and verified OCI digests. A successful pipeline alone does not certify production readiness.

## 12. Phase 8 — OCI publication and artifact evidence

Use the protected [Chapter 033](033-helm-dependencies-oci-registries-chart-packaging-supply-chain-security.md) publication procedure once. Do not push the unsigned offline archive. After authorized publication, retrieve the exact signed package in a fresh job with read-only registry access. Supply the original signed package, independently trusted public keyring and verified image reference. Use an isolated authenticated profile and log out on exit.

```bash
set -eu
trap 'helm registry logout registry.example.com' EXIT
mkdir pulled
helm pull oci://registry.example.com/platform/charts/demo-app \
  --version 0.1.0 --destination pulled --verify --keyring "$PUBLIC_RING"
cmp dist/demo-app-0.1.0.tgz pulled/demo-app-0.1.0.tgz
sh tests/render.sh pulled/demo-app-0.1.0.tgz
python tests/verify-render.py release
```

Compare the registry manifest digest printed during pull with the approved push record. Stop promotion on a mismatch. Record the following evidence.

- Chart source commit and package version.
- Local package checksum.
- Registry artifact manifest digest.
- Approved signer identity/provenance evidence.
- Application image digest and its independent verification.
- GitLab pipeline/job identity.
- GitOps commit that references the release.

Do not treat `helm pull` or a syntactically valid digest as proof of trusted provenance. Signature verification must be explicitly implemented with supported tooling.

## 13. Phase 9 — GitOps promotion plan

A production-oriented workflow is:

1. GitLab CI validates chart and application artifacts.
2. The chart package and image are published to approved immutable registries.
3. A reviewed GitOps change pins chart version and verified image digest for `demo-dev`.
4. Argo CD reconciles the Dev Application; SRE validates readiness, connectivity and SLIs.
5. The **same image digest** is promoted through `demo-test` and `demo-staging`.
6. Production promotion requires explicit approval, change record and rollback readiness.
7. The `demo-prod` Application reconciles only after policy gates pass.
8. Any failed gate halts further promotion and initiates the recovery plan.

A separate Argo CD Application targets each namespace in the same cluster. Argo CD integration is implemented in Parts 08–10; this capstone verifies the interface contract and operating model rather than pretending a complete Argo CD deployment exists.

## 14. Phase 10 — Optional standalone Helm failure lab

**Do not perform this on Argo CD-managed resources.** Use a disposable independent Helm release, e.g. `demo-app-helm-capstone`, and a real verified application image.

Follow [Chapter 034, sections 4–13](034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md) in a fresh shell. Make these substitutions before the first live command.

- Set `ns=demo-helm-capstone-lab` and `rel=demo-app-helm-capstone` in the setup block. Set `fullnameOverride: demo-app-helm-capstone` in the dedicated lab values. Keep the approved repository and digest in those values.
- Verify the endpoint, permissions and absence of existing owners. Install the signed package with a fresh release name. Confirm baseline health and a successful configuration upgrade before injecting the fault.
- Render the isolated fault copy and confirm only the readiness path changes. Use the [Chapter 034](034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md) fault command against that copy. Record the failed revision and readiness events. Restore the reviewed healthy revision, verify ready replicas, EndpointSlices, HTTP health and SLO recovery, then exercise the appropriate automatic rollback flag.

If live testing is unavailable, record **Not Tested** and keep acceptance incomplete. Do not assume rollback reverses database changes, CRD changes, PersistentVolume contents, hooks or external side effects.

## 15. Failure-injection and recovery matrix

| Failure | Detection | Recovery | Evidence |
| --- | --- | --- | --- |
| Invalid chart values | Lint/schema guard | Correct reviewed values | Failed test log |
| Missing dependency | Dependency build | Restore locked trusted dependency | Lockfile and build |
| Invalid image digest | CI/policy/Pod event | Restore approved digest | Registry verification |
| Broken readiness probe | Unready Pods/timeout | Git revert or Helm rollback by owner | Rollout timeline |
| Selector mismatch | Empty EndpointSlices | Restore stable helper selectors | Service/Pod comparison |
| ConfigMap not applied | Stale app config | Reviewed checksum-triggered rollout | Config endpoint |
| HPA metric failure | Unknown metrics | Repair metrics API; hold promotion | HPA events |
| PDB blocks eviction | Eviction denied | Review minAvailable/capacity | PDB status |
| NetworkPolicy blocks traffic | Connectivity failure | Revert reviewed policy | Traffic test |
| OCI artifact tampering | Signature/digest policy failure | Restore trusted artifact | Provenance record |
| Helm/Argo CD ownership conflict | Drift and unexpected changes | Restore single owner | Controller history |
| Upgrade with incompatible schema | Application/database errors | Compatible migration/recovery | DB rollback plan |

At least four failure cases must be executed or simulated with explicit evidence, including one rollback exercise in an authorized disposable environment.

## 16. Release reliability and SLO gate

A release is not successful solely because Kubernetes reports a healthy Deployment. Evaluate:

| Signal | Question |
| --- | --- |
| Deployment availability | Are desired Pods available? |
| Service endpoints | Are backends ready and routable? |
| Startup/readiness/liveness | Are probes correctly configured? |
| Application HTTP 5xx | Did errors increase after release? |
| p95/p99 latency | Did user experience regress? |
| CPU/memory | Is the workload throttled or OOM-killed? |
| HPA | Can scaling respond to load? |
| PDB | Is maintenance capacity sufficient? |
| Argo CD sync/health | Is desired state reconciled? |
| Security controls | Did admission or policy detect unsafe changes? |

Use service-specific measured baselines, error budgets and approved release gates. Do not invent universal thresholds.

## 17. Incident response runbook

Create `docs/RUNBOOK.md`:

```markdown
# Helm and GitOps Release Incident Runbook

## Triage
1. Confirm cluster context, namespace, resource owner and change ID.
2. Stop further promotion.
3. Identify chart version, chart digest, image digest and GitOps commit.
4. Inspect Deployment, Pods, Service EndpointSlices and Kubernetes events.
5. Compare application error rate and latency to pre-release baselines.

## Containment
- Preserve nonsecret evidence and audit logs.
- Do not bypass admission, image verification or registry policy.
- Avoid ad hoc changes to Argo CD-managed live objects.

## Recovery
- Argo CD-managed: revert approved GitOps desired state.
- Standalone Helm-managed: rollback to a verified Helm revision.
- Verify Pods, Service routing and application SLO recovery.
- Confirm no external data or schema changes require separate recovery.

## Follow-up
Record root cause, impact, timeline, rollback duration, owners,
preventive checks, and next release acceptance conditions.
```

## 18. Change record

Create `docs/CHANGE-RECORD.md`:

```markdown
# Helm Chart Release Change Record

Change ID:
Change owner:
Approver:
Window:
Target namespaces:
Chart version and OCI digest:
Application image digest:
Source commit and GitOps commit:
Dependency lock reviewed:
Security and policy results:
Pre-release SLO baseline:
Deployment/rollback steps:
Stop conditions:
Backout artifact availability:
Communications and escalation:
Final result:
```

## 19. Acceptance scoring rubric

| Category | Points |
| --- | ---: |
| Chart architecture, labels and templates | 15 |
| Values, schema and negative tests | 15 |
| Security context and least privilege | 10 |
| Dependency locking and packaging | 10 |
| OCI digest, provenance and supply-chain controls | 10 |
| Four-environment render and promotion design | 10 |
| HPA/PDB/NetworkPolicy and reliability | 10 |
| GitLab CI and GitOps ownership boundaries | 10 |
| Failure injection, rollback and SRE runbook | 5 |
| Evidence, change record and sign-off | 5 |
| **Total** | **100** |

**Critical controls (all mandatory):**
- Correct cluster and namespace context.
- No real secrets in values, manifests or logs.
- Real verified immutable image digest before deployment.
- Stable Deployment and Service selectors.
- Non-root workload and appropriate resource budgets.
- No unapproved privileged/cluster-scoped resources.
- A single authoritative deployment controller.
- Documented, tested rollback path.
- No bypass of registry/admission/security policy.

Create `docs/ACCEPTANCE.md` with category scores, evidence links, critical control results, reviewer and decision. A failed critical control or a completed score below 85 means **NOT READY**. Missing required evidence or an untested critical control, including live rollback, means **INCOMPLETE** unless a failure already requires rejection. Award **PASS** only with 85 or more, all critical controls passed and all required evidence present.

## 20. Acceptance checklist

- [ ] Chart renders and lints for all four namespaces.
- [ ] JSON schema rejects malformed values.
- [ ] Cross-field guards reject HPA/PDB incompatibilities.
- [ ] ConfigMap checksum changes when nonsecret configuration changes.
- [ ] HPA-enabled Deployment does not independently manage replicas.
- [ ] NetworkPolicy traffic review completed.
- [ ] Dependency lock and package integrity reviewed.
- [ ] Chart and image digests recorded separately.
- [ ] OCI signature/provenance policy documented and verified where available.
- [ ] GitLab CI validation and publication workflow reviewed.
- [ ] Argo CD ownership and GitOps promotion design documented.
- [ ] At least four negative tests captured.
- [ ] Approved rollback exercise completed or explicitly marked untested.
- [ ] Incident runbook and change record completed.
- [ ] SRE reviewer assigned acceptance decision.

## 21. Evidence worksheet

Create `docs/EVIDENCE.md`:

```markdown
# Chapter 035 — Enterprise Helm Capstone Evidence

Date:
Reviewer:
Repository / source commit:
Cluster / context:
Chart name/version:
Dependency lock:
Chart archive checksum:
OCI chart digest:
Verified image digest:
Image signature/provenance:
Dev render:
Test render:
Staging render:
Production render:
Schema and guard negative tests:
Selector consistency:
ConfigMap checksum test:
Security policy checks:
HPA/PDB/NetworkPolicy review:
GitLab CI pipeline:
GitOps approval reference:
Failure injection cases:
Rollback exercise result:
SLO baseline / after:
Open risks / owners:
Score / 100:
Critical controls: PASS / FAIL / NOT TESTED
Final decision: PASS / NOT READY / INCOMPLETE
```

## 22. Cleanup

For a standalone disposable Helm release, preserve evidence and follow [Chapter 034](034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md) section 23 using the same pinned context, namespace and release from section 14. Stop if ownership changed.

Delete only lab-owned local render artifacts after evidence capture. Keep reviewed chart source, `Chart.lock`, change records and accepted evidence. Do not delete shared namespaces, CRDs, registries, cluster metrics or Argo CD-managed resources.

## 23. Knowledge assessment

1. What is the operational distinction between a Helm chart and a Helm release?
2. Why must the chart OCI digest and application image digest be recorded separately?
3. What does `Chart.lock` provide, and what does it not establish?
4. Why must a ConfigMap update change the Pod template for environment variables?
5. Why is `spec.replicas` omitted when HPA manages scaling?
6. Which kinds of failures are outside the protection of a PDB?
7. Why can a valid chart render still fail admission or runtime readiness?
8. Why should Argo CD rollback use Git desired state rather than an independent Helm rollback?
9. What makes a production release gate different from a Deployment readiness check?
10. Which artifacts and evidence must be retained to support incident recovery?

## 24. Part 07 completion and next chapter

Part 07 now covers:

- **031:** Helm architecture, charts, templates and values fundamentals.
- **032:** Advanced templates, helpers, optional resources and schema design.
- **033:** Dependencies, OCI chart registries, packaging and supply-chain trust.
- **034:** Release lifecycle, upgrades, rollback and production troubleshooting.
- **035:** Integrated enterprise Helm engineering and operations capstone.

## Official references

- [Kubernetes Service types and external IPs](https://kubernetes.io/docs/concepts/services-networking/service/)

- [Helm dependency build](https://helm.sh/docs/helm/helm_dependency_build/)
- [Helm provenance](https://helm.sh/docs/topics/provenance/)
- [Helm OCI registries](https://helm.sh/docs/topics/registries/)
- [Argo CD Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Kubernetes Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [GitLab protected environments](https://docs.gitlab.com/ci/environments/protected_environments/)

---

[← Previous · 034](034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md) · [GitOps index](../README.md) · [Next · 036 →](../08-argocd-fundamentals-installation/036-argocd-architecture-gitops-reconciliation-core-components.md)
