# Chapter 097 — Enterprise GitOps Final Project: Infrastructure Provisioning, GitLab CI/CD and Argo CD Implementation

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 20:** Final Enterprise GitOps Capstone  
**Chapter:** 097 / 100  
**Audience:** SRE, Platform Engineering, Cloud Infrastructure, Security and Release Engineering

> **Safety:** This is a lab implementation reference. Never apply Terraform plans, change CI credentials, install controllers or synchronize Applications in production without an approved change and verified blast radius. Placeholder paths and domains require implementation in a disposable repository and cluster.

## 1. Learning objectives

Turn the [Chapter 096](096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md) architecture into a reproducible implementation: pinned Terraform and cloud identities, Kubernetes prerequisites, GitLab CI/CD with protected runners, tested Helm charts, signed OCI images, Argo CD AppProjects/Applications, secret delivery, environment promotion, rollback and acceptance evidence.

## 2. Implementation architecture

| Step | Identity and action | Required evidence |
|---|---|---|
| Infrastructure | Lab planner reads state and proposes changes | Account, region, state key and reviewed plan |
| Build | Isolated builder tests the API, publishes and signs the image | Source, SBOM, digest and signer |
| Release | Reviewer approves a chart commit containing the verified digest | Protected merge and immutable commit ID |
| Bootstrap | Platform owner pins the Application to that earlier commit in a separate change | Reviewed project, destination and revision |
| Reconciliation | Argo CD renders Helm and synchronizes approved resources | Live revision, workload image and client result |

**Separation of duties:** infrastructure provisioning, image building and desired-state reconciliation use separate identities. Production cluster write access must not be granted to generic build runners.

## 3. Prerequisites

A disposable Kubernetes cluster and cloud sandbox; protected GitLab project; isolated runner; OCI registry; Terraform, Helm, kubectl, Git and a suitable test runtime. Use pinned versions and least-privilege identities. This chapter does not provision a specific cloud account because provider IDs, regions, VPCs and billing must be supplied by the operator.

## 4. Repository layout

```text
enterprise-gitops/
  infrastructure/terraform/
    modules/{network,cluster,identity}/
    environments/lab/{main.tf,providers.tf,variables.tf,lab.tfvars}
  platform/
    namespaces/lab.yaml
    argocd/projects/project.yaml
    argocd/applications/application.yaml
    external-secrets/
  applications/synthetic-api/
    chart/{Chart.yaml,values.yaml,templates/}
    tests/
  scripts/{preflight.sh,verify.py}
  .gitlab-ci.yml
  CODEOWNERS
```

Keep the release commit separate from the later Application change so a commit never needs to contain its own hash. Store the Application and AppProject under platform ownership. Protect their paths and the CI scripts from unreviewed changes.

## 5. Terraform foundation

This AWS example configures a provider and checks account scope. It creates no cluster. Add reviewed network, identity and cluster modules to the lab root before assessing provisioning. Use a dedicated lab role and independently approved account ID. Enter the region and quoted twelve-digit lab_account_id in lab.tfvars without credentials.

```hcl
terraform {
  required_version = ">= 1.6.0, < 2.0.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "region" {
  type = string
}

variable "lab_account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.lab_account_id))
    error_message = "Supply the approved lab account ID."
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.lab_account_id]
  default_tags {
    tags = { Project = "enterprise-gitops-lab", Environment = "lab" }
  }
}

data "aws_caller_identity" "lab" {}
```

Version ranges are compatibility constraints. Pin the tested CLI via the toolchain image, review provider checksums and commit .terraform.lock.hcl. Pin remote modules separately by exact version or commit. Require a separately configured encrypted remote backend with locking, access controls and state recovery. Provider restrictions do not constrain backend credentials. Verify both identities, the state key and workspace independently.

## 6. GitLab CI pipeline template

Use a dedicated GitOps project. This pipeline validates the protected default branch after merge and prepares a manual review record. Require separate merge-request checks on isolated unprivileged runners before merge. Replace the placeholder with an independently verified toolchain digest. The image needs a shell, Git, Python, PyYAML, pytest and Helm. Supply actual API tests or run them in the application project and require evidence tied to the release. Use a protected runner, restrict variable overrides, disallow direct pushes and enforce independent approval on the lab-review environment. The jobs need no cluster credentials.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
    - when: never
stages: [validate, test, review]
default:
  image: registry.example.invalid/ci/toolchain@sha256:REPLACE_WITH_VERIFIED_DIGEST
  tags: [protected-capstone]
validate:
  stage: validate
  script:
    - |
      set -eu
      umask 077
      chart=applications/synthetic-api/chart
      mkdir lab-output
      helm lint "$chart" --strict --namespace enterprise-gitops-lab
      helm template capstone-lab "$chart" --namespace enterprise-gitops-lab > lab-output/rendered.yaml
      python scripts/verify.py lab-output/rendered.yaml "$APPROVED_DIGEST"
      printf 'revision=%s digest=%s\n' "$CI_COMMIT_SHA" "$APPROVED_DIGEST" > lab-output/release.txt
  artifacts:
    expire_in: 1 day
    paths: [lab-output/release.txt]
unit_tests:
  stage: test
  script:
    - python -m pytest -q applications/synthetic-api/tests
review_release:
  stage: review
  dependencies: [validate]
  environment:
    name: lab-review
  when: manual
  allow_failure: false
  script:
    - test -s lab-output/release.txt
    - cat lab-output/release.txt
```

Set APPROVED_DIGEST from a trusted release record after signature verification. Protect it from developer overrides. The comparison below does not authenticate a signer. Preserve the pipeline ID, reviewer and approval externally. The manual job displays the validated record. It neither edits Git nor deploys. Restrict access to job logs and use disposable clean workspaces.

## 7. Helm chart and deployment

The two lab replicas request 200 millicores and 256 MiB in total before surge. For the Chapter 096 capacity exercise, supply a separately reviewed overlay with measured requests, sufficient replicas and zone spreading. Retain placement and load-test evidence for the final assessment.

Use the following files under applications/synthetic-api/chart. The synthetic image must support non-root operation with a read-only filesystem, listen on port 8080 and serve /ready and /live. Pre-create a dedicated synthetic-api ServiceAccount in enterprise-gitops-lab with no unnecessary grants. Platform owners manage network policy, registry access, quotas, secret integration and disruption budgets separately.

```yaml
# applications/synthetic-api/chart/Chart.yaml
apiVersion: v2
name: synthetic-api
description: Synthetic GitOps capstone API
type: application
version: 0.1.0
appVersion: "1.0.0"
```

```yaml
# applications/synthetic-api/chart/values.yaml
image:
  repository: registry.example.invalid/lab/synthetic-api
  digest: sha256:REPLACE_WITH_VERIFIED_DIGEST
```

Replace the registry host in both values.yaml and the verifier. Supply the signed digest including its sha256 prefix. Save the following as templates/api.yaml. Both CI and Argo CD use the chart defaults, the same release name and the same namespace. Do not inject extra parameters or environment overrides.

```yaml
{{- if not (regexMatch "^sha256:[0-9a-f]{64}$" .Values.image.digest) }}
{{- fail "Set a verified sha256 image digest" }}
{{- end }}
apiVersion: apps/v1
kind: Deployment
metadata:
  name: synthetic-api
  namespace: {{ .Release.Namespace }}
spec:
  replicas: 2
  selector:
    matchLabels: {app: synthetic-api}
  template:
    metadata:
      labels: {app: synthetic-api}
    spec:
      serviceAccountName: synthetic-api
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: api
          image: "{{ .Values.image.repository }}@{{ .Values.image.digest }}"
          ports:
            - {name: http, containerPort: 8080}
          readinessProbe:
            httpGet: {path: /ready, port: http}
          livenessProbe:
            httpGet: {path: /live, port: http}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {memory: 256Mi}
---
apiVersion: v1
kind: Service
metadata:
  name: synthetic-api
  namespace: {{ .Release.Namespace }}
spec:
  type: ClusterIP
  selector: {app: synthetic-api}
  ports:
    - {name: http, port: 80, targetPort: http}
```

Save this focused render test as scripts/verify.py. It checks the two expected resources, replica count, resource budget, image, selector and port contract. Require actual Boolean security flags. Python equality alone accepts 1 for True and 0 for False. The raw chart output must have no extra annotations. For example, a hook annotation can change when Argo CD creates a resource. These two lab replicas do not establish the capacity calculated in Chapter 096. Use schema validation, admission and independent policy checks as additional gates.

```python
import re
import sys
from pathlib import Path
import yaml

class FixtureLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        seen = set()
        for key, _ in node.value:
            if key.tag != "tag:yaml.org,2002:str" or key.value in seen:
                raise ValueError("expected unique string keys without YAML merges")
            seen.add(key.value)
        return super().construct_mapping(node, deep=deep)



def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify(docs, digest):
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "invalid digest")
    require(len(docs) == 2, "expected exactly two objects")
    items = {(x["apiVersion"], x["kind"]): x for x in docs}
    deploy = items["apps/v1", "Deployment"]["spec"]
    svc = items["v1", "Service"]["spec"]
    require(set(deploy) == {"replicas", "selector", "template"}
            and type(deploy["replicas"]) is int and deploy["replicas"] == 2,
            "unexpected deployment settings")
    require(set(deploy["template"]) == {"metadata", "spec"}
            and set(deploy["template"]["metadata"]) == {"labels"}, "Pod metadata")
    for obj in docs:
        require(set(obj) == {"apiVersion", "kind", "metadata", "spec"}
                and set(obj["metadata"]) == {"name", "namespace"}, "object fields")
        meta = obj["metadata"]
        require(meta["namespace"] == "enterprise-gitops-lab"
                and meta["name"] == "synthetic-api", "wrong target")
    labels = {"app": "synthetic-api"}
    require(deploy["selector"] == {"matchLabels": labels}
            and deploy["template"]["metadata"]["labels"] == labels
            and svc["selector"] == labels, "selector mismatch")
    pod = deploy["template"]["spec"]
    require(pod["serviceAccountName"] == "synthetic-api"
            and pod["automountServiceAccountToken"] is False, "identity")
    require(set(pod) == {"serviceAccountName", "automountServiceAccountToken",
                         "securityContext", "containers"}, "unexpected Pod fields")
    require(pod["securityContext"]["runAsNonRoot"] is True
            and pod["securityContext"] == {"runAsNonRoot": True,
            "seccompProfile": {"type": "RuntimeDefault"}}, "Pod security")
    require(set(svc) == {"type", "selector", "ports"}, "unexpected Service fields")
    api, = pod["containers"]
    require(set(api) == {"name", "image", "ports", "readinessProbe", "livenessProbe",
                         "securityContext", "resources"} and api["name"] == "api", "container")
    require(api["securityContext"]["allowPrivilegeEscalation"] is False
            and api["securityContext"]["readOnlyRootFilesystem"] is True
            and api["securityContext"] == {"allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}}, "container security")
    for key, path in (("readinessProbe", "/ready"), ("livenessProbe", "/live")):
        require(api[key] == {"httpGet": {"path": path, "port": "http"}}, "probe mismatch")
    require(api["image"] == "registry.example.invalid/lab/synthetic-api@" + digest,
            "unapproved image")
    require(api["resources"] == {"requests": {"cpu": "100m", "memory": "128Mi"},
                                 "limits": {"memory": "256Mi"}}, "resource budget")
    require(api["ports"] == [{"name": "http", "containerPort": 8080}]
            and svc["type"] == "ClusterIP"
            and svc["ports"] == [{"name": "http", "port": 80, "targetPort": "http"}],
            "port or service exposure mismatch")


if __name__ == "__main__":
    raw = Path(sys.argv[1]).read_text(encoding="utf-8")
    verify([x for x in yaml.load_all(raw, Loader=FixtureLoader) if x is not None], sys.argv[2])
```

## 8. Argo CD project and application

Save the two documents separately at the paths in Section 4. Replace the Git URL consistently, including in [Chapter 096](096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md)’s checker. Replace the revision placeholder with the full 40-character SHA-1 of the approved chart commit from Section 6. Reject placeholders before bootstrap.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: capstone-lab
  namespace: argocd
spec:
  description: Isolated synthetic API lab
  sourceRepos:
    - https://git.example.invalid/platform/enterprise-gitops.git
  destinations:
    - namespace: enterprise-gitops-lab
      server: https://kubernetes.default.svc
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - group: apps
      kind: Deployment
    - group: ""
      kind: Service
---
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: capstone-lab
  namespace: argocd
spec:
  project: capstone-lab
  source:
    repoURL: https://git.example.invalid/platform/enterprise-gitops.git
    targetRevision: "REPLACE_WITH_APPROVED_CHART_COMMIT"
    path: applications/synthetic-api/chart
    helm:
      releaseName: capstone-lab
  destination:
    server: https://kubernetes.default.svc
    namespace: enterprise-gitops-lab
  syncPolicy:
    syncOptions: [CreateNamespace=false]
```

Run the render checker before defaulting or admission mutation. It enforces this minimal fixture, including its probe paths, security fields and internal Service shape. Independently validate API types and admission policy. The local server means the cluster hosting Argo CD. Never point this example at an unverified controller. Pre-create the namespace. Keep automatic sync off and leave pruning unselected during manual synchronization. Restrict Application changes, override rights and alternate project selection. The project limits resource kinds. Enforce fields, identities, image provenance and namespace access through admission and scoped Kubernetes RBAC.

## 9. Safe implementation preflight

Adapt [Chapter 094](../19-enterprise-reliability-disaster-recovery/094-enterprise-gitops-operational-readiness-resilience-testing-recovery-automation.md) Section 5 to the approved lab inventory. Replace its context, namespace and evidence label consistently. Mount a trusted immutable kubeconfig, verify cloud account, TLS endpoint, cluster and namespace UIDs, then perform the read-only checks. Do not reuse that identity for dry runs or sync. Stop on any discrepancy.

## 10. Hands-on labs — 18 implementation exercises

Run shell blocks separately from the repository root. Record change ID, approved target, actor, UTC time, evidence, expected outcome and rollback owner for each lab. Stop on any mismatch. Use only disposable infrastructure. Separate review, dry run and execution evidence.

### Lab 01 — Bootstrap local toolchain

Compare tool versions and the CI image digest with the approved tool manifest. Include the Helm version bundled in Argo CD.

**Acceptance.** Record matching versions or resolve differences before rendering.

### Lab 02 — Validate cloud identity

Inspect the effective cloud principal, account, role trust and backend access independently. Run Section 9 after cluster creation.

**Acceptance.** Require matching lab identifiers and explicit denial of production access for the lab identity.

### Lab 03 — Terraform initialize

Use a clean checkout with the reviewed provider lock file. Initialize without backend access for validation only.

```bash
set -euo pipefail
terraform -chdir=infrastructure/terraform/environments/lab init -backend=false -lockfile=readonly -input=false
```

**Acceptance.** Verify lock checksums and exact module sources. Initialization can download executable plugins.

### Lab 04 — Terraform validate

Check formatting and internal consistency in the same checkout.

```bash
set -euo pipefail
terraform -chdir=infrastructure/terraform/environments/lab fmt -check -recursive
terraform -chdir=infrastructure/terraform/environments/lab validate
```

**Acceptance.** Record successful validation separately from cloud API, quota and permission checks.

### Lab 05 — Review infrastructure plan

Use a separate fresh checkout with reviewed remote backend configuration and lab modules. This example requires an existing lab workspace selected via TF_WORKSPACE=lab in a backend supporting named workspaces. Confirm the expected workspace, backend account, locking and state lineage. Use short-lived credentials, disable recording and set PRIVATE_PLAN_DIR to an encrypted operator-only directory outside every checkout. Run with a clean Git and Terraform environment. Record the generated plan path privately and remove the plan after its retention period.

```bash
set -euo pipefail
umask 077
export TF_WORKSPACE=lab
: "${PRIVATE_PLAN_DIR:?Use a fresh private directory outside the repository}"
set +x
[[ "$PRIVATE_PLAN_DIR" == /* && -d "$PRIVATE_PLAN_DIR" ]]
root=$(cd -- "$PRIVATE_PLAN_DIR" && pwd -P)
repo=$(git rev-parse --show-toplevel)
repo=$(cd -- "$repo" && pwd -P)
[[ "$root" != "$repo" && "$root" != "$repo/"* ]]
if git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then exit 1; fi
plan_dir=$(mktemp -d "$root/lab.XXXXXXXX")
tf=(terraform -chdir=infrastructure/terraform/environments/lab)
"${tf[@]}" init -input=false -lockfile=readonly
[[ $("${tf[@]}" workspace show) == lab ]]
"${tf[@]}" plan -input=false -lock-timeout=60s -var-file=lab.tfvars -out="$plan_dir/lab.tfplan"
```

**Acceptance.** Review changes, replacements, cost and quota. Treat plan contents as sensitive. Reject drift and any unexpected destruction. No apply is included.

### Lab 06 — Kubernetes prerequisite check

Require ready nodes, allocatable headroom and working DNS, network isolation and storage probes. Check the ingress controller only if separately installed.

**Acceptance.** Record functional probe results and installed versions.

### Lab 07 — Namespace and quota manifests

Have the platform owner prepare the namespace, quota, service account and network controls. Validate namespace creation separately from namespaced objects. Dry run does not persist the namespace.

**Acceptance.** Verify actual prerequisites and quota for replicas plus rollout surge before proceeding.

### Lab 08 — GitLab runner isolation

Test that an unprotected ref cannot use the protected runner or read protected variables. Review runner isolation, cache boundaries and short-lived credentials.

**Acceptance.** Capture denial without printing credential values. Runner tags alone do not prove protection.

### Lab 09 — Pipeline syntax and tests

Run GitLab CI Lint against the complete file. Simulate the default branch, then exercise protected and unprotected refs in the lab. Run the real application tests.

```bash
set -euo pipefail
python -m pytest -q applications/synthetic-api/tests
```

**Acceptance.** Require passing tests and confirm unauthorized users cannot run the manual job.

### Lab 10 — Container provenance

Verify the exact published digest against the expected signing identity, issuer and build provenance using the approved verifier. Match SBOM subject and platform manifest.

**Acceptance.** Reject an unsigned image and a substituted digest before updating the release record.

### Lab 11 — Helm chart lint

Run Section 6 validation at the release commit. Keep rendered output local. Compare the chart, namespace, Helm inputs and release name against the candidate Application.

**Acceptance.** Require a successful render and verifier result. Test a mismatched digest.

### Lab 12 — Helm manifest dry-run

Inspect both objects before submitting the exact reviewed render to server dry run. Use a separate scoped identity with the real patch permissions and a preverified immutable kubeconfig.

Supply the approved HTTPS endpoint as EXPECTED_SERVER and the destination namespace UID as EXPECTED_NS_UID. Use jq and grant the dry-run identity read access to that specific namespace object for the identity check.

```bash
set -euo pipefail
k=(kubectl --kubeconfig=/run/lab/dry-config --context=capstone-lab --request-timeout=30s)
[[ "${EXPECTED_SERVER:?}" == https://?* ]] || exit 1
"${k[@]}" config view --minify -o json |
  jq -se --arg url "${EXPECTED_SERVER:?}" --arg ctx "capstone-lab" 'if length != 1 then error("expected one response") else .[0] end |
    ."current-context" == $ctx and (.clusters | length) == 1 and
    (.contexts | length) == 1 and .contexts[0].name == $ctx and
    (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
    .contexts[0].context.user == .users[0].name and
    .contexts[0].context.cluster == .clusters[0].name and
    (.clusters[0].cluster | .server == $url and
      .["insecure-skip-tls-verify"] != true and
      .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null || exit 1
uid=$("${k[@]}" get namespace enterprise-gitops-lab -o jsonpath='{.metadata.uid}')
[[ "$uid" == "${EXPECTED_NS_UID:?}" ]]
"${k[@]}" \
  -n enterprise-gitops-lab apply --server-side --dry-run=server --validate=strict \
  -f lab-output/rendered.yaml
```

**Acceptance.** Require schema and admission success and no persisted changes. This does not prove controller rights or runtime health.

### Lab 13 — Argo CD install verification

Compare installed CRDs with the pinned release. Check controller readiness, repository access and the registered local destination.

**Acceptance.** Confirm both custom resource APIs are served and the controller sees the intended cluster.

### Lab 14 — AppProject boundary

Run [Chapter 096](096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md) review.py with the two expanded documents, rendered.yaml and the independently approved commit. Have the platform owner install only the reviewed project first.

**Acceptance.** Test rejected alternate repositories, foreign namespaces and additional kinds. Compare the live project with the reviewed version.

### Lab 15 — Application deployment

Validate the Application against installed CRDs and inspect the diff. After separate approval register it through the lab bootstrap workflow. Confirm the pinned revision and manually sync only the reviewed objects without pruning.

**Acceptance.** Require a successful operation, Synced and Healthy status, exact revision, observed workload image and ready endpoints. A dry run alone leaves this lab pending.

### Lab 16 — Secrets and identity

If using External Secrets, have the platform owner manage the resource outside the application project. Use a synthetic marker and a dedicated consumer to verify refresh and adoption. The minimal API does not consume a secret.

**Acceptance.** Require denied cross-team access and positive marker adoption without logging values.

### Lab 17 — Promotion and rollback

Promote through a new reviewed commit. For rollback check schema compatibility and repin to the prior verified chart commit through review. This Deployment uses a rolling update. Canary routing needs separate controls.

**Acceptance.** Confirm the intended revision, rollout completion and client checks after rollback. Block reversal across incompatible migrations.

### Lab 18 — Integration acceptance

Through an approved private client run a synthetic API transaction and check its expected result and downstream effect. Correlate ticket, pipeline, digest, revision, workload status and independent telemetry.

**Acceptance.** Sign only demonstrated results. The chart supplies a ClusterIP Service. External ingress and transaction fixtures must be supplied separately.

## 11. Troubleshooting — 20 implementation failures

| # | Scenario | First check | Safe remediation |
|---|---|---|---|
| 1 | Terraform provider version mismatch | Lock file versus constraints | Review a deliberate provider update and verify checksums |
| 2 | Terraform state lock | Lock ID and active job owner | Wait for the owner or invoke RB-02 |
| 3 | Cloud IAM access denied | Caller ARN, account and denied action | Correct the narrow role or boundary and retest |
| 4 | Cloud quota exhausted | Regional quota and planned surge | Resize the plan or obtain approved capacity |
| 5 | Node group not ready | Bootstrap events and subnet addresses | Repair node identity or capacity and check Ready status |
| 6 | CNI initialization failure | Plugin logs and address pool | Restore compatible networking and verify Pod connectivity |
| 7 | CSI driver missing | StorageClass provisioner and registered drivers | Install approved driver and test disposable volume binding |
| 8 | Namespace quota exceeded | Requested resources versus available quota | Allow for surge and retest without removing safeguards |
| 9 | GitLab runner offline | Runner availability and protected tag match | Restore a trusted runner and verify isolation |
| 10 | Protected variable unavailable | Ref protection and environment scope | Fix approved scope without exposing the value |
| 11 | Pipeline unit test failure | First failing assertion and fixture version | Reproduce with pinned dependencies and keep promotion blocked |
| 12 | OCI image signing failure | Issuer, subject and artifact digest | Quarantine the release until verified provenance is available |
| 13 | ImagePullBackOff | Pod pull events and registry permissions | Verify exact digest, network and scoped pull identity |
| 14 | Helm render invalid | Chart inputs and template error | Reproduce the exact release render and rerun verification |
| 15 | Kubernetes admission denied | Admission reason and matched policy | Correct the workload and retry server dry run |
| 16 | Argo CD repo authentication failure | Repository URL, TLS trust and credential scope | Restore read-only access and verify pinned fetch |
| 17 | AppProject destination rejected | Registered server and namespace | Correct the Application instead of broadening permissions |
| 18 | ExternalSecret sync failure | Provider grant and refresh status | Repair binding and verify a synthetic marker |
| 19 | Argo CD drift loop | Competing field owners and generated values | Resolve ownership and verify convergence without forced sync |
| 20 | Rollback incompatible with DB migration | Old binary compatibility with migrated schema | Stop rollback and coordinate a forward repair with the data owner |

## 12. Eight implementation runbooks

Record the approved operator, time, source and live revisions, remediation, rollback decision, synthetic outcome and reviewer for each procedure. Retain sanitized evidence only.

### RB-01 Infrastructure plan and change

**Trigger and procedure:** Verify account, remote state, provider lock, change ID, peer review and blast radius. Execute only an approved plan; verify the resulting state securely and plan any reversal as a reviewed change.

### RB-02 Terraform recovery

**Trigger and procedure:** On partial apply or lock, inspect state ownership and provider errors; never force-unlock without verifying abandoned lock and approval.

### RB-03 GitLab CI failure

**Trigger and procedure:** Inspect runner, protected variables, test reports, artifacts and identity; rerun only idempotent jobs after fixing root cause.

### RB-04 Supply-chain rejection

**Trigger and procedure:** Quarantine unsigned or unexpected digest, verify build provenance and signing trust root; promote only approved immutable artifacts.

### RB-05 Helm deployment failure

**Trigger and procedure:** Inspect rendered manifests, values, hooks, CRDs and rollout status; revert only after compatibility and database migration checks.

### RB-06 Argo CD reconciliation failure

**Trigger and procedure:** Inspect repo credentials, AppProject, sync policies, manifest generation and controller logs; prevent uncontrolled prune or sync loops.

### RB-07 Identity and secrets outage

**Trigger and procedure:** Validate workload identity, KMS grants and External Secrets conditions; rotate via approved vault without printing plaintext.

### RB-08 Production readiness handoff

**Trigger and procedure:** Review source revision, signed artifacts, SLO probes, rollback, DR dependencies, runbooks and owner signoffs before promotion.


## 13. Acceptance scorecard (100 points)

| Domain | Points |
|---|---:|
| Terraform and cloud identity | 15 |
| Kubernetes prerequisites and isolation | 10 |
| GitLab pipeline and protected runner | 15 |
| OCI/Helm supply-chain verification | 15 |
| Argo CD project and reconciliation | 15 |
| Secrets and policy enforcement | 10 |
| Promotion, rollback and observability | 10 |
| Operational evidence and handoff | 10 |
| **Total** | **100** |

**Pass:** at least 90/100 and mandatory gates: correct lab context, reviewed Terraform plan, protected CI identity, signed immutable artifact, AppProject destination restrictions, no plaintext secrets, working synthetic transaction and documented rollback.

Award points only for demonstrated rows. Missing mandatory evidence blocks acceptance. Require a tested rollback, live reconciliation and protected approval records before signoff.

## 14. Evidence and handoff template

```text
Change ID / lab account / cluster context:
Provider lock and pinned module sources:
Terraform plan reviewer:
Runner identity and protected CI settings:
Unit test and Helm lint results:
Image digest / signature / SBOM reference:
Argo CD AppProject / Application revision:
Secrets and policy evidence:
Deployment health / synthetic transaction:
Rollback and DR prerequisites:
Final score / exceptions / owners:
Approver / next implementation milestone:
```

## 15. Definition of done

The team has a version-pinned and peer-reviewed IaC plan, an auditable CI pipeline, a tested Helm chart, restricted Argo CD reconciliation, verified identity/secrets integration and an evidence-backed synthetic deployment in a disposable cluster. No production readiness is claimed until later operational tests pass.

### Primary references

- [Argo CD resource hooks](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-waves/)
- [Inspect a kubeconfig locally](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Terraform validation](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Terraform plans](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Provider lock files](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [GitLab manual job controls](https://docs.gitlab.com/ci/jobs/job_control/)
- [Argo CD Helm integration](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [AppProject specification](https://argo-cd.readthedocs.io/en/stable/operator-manual/project-specification/)
- [Server dry run](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Helm template functions](https://helm.sh/docs/chart_template_guide/function_list/)
- [AWS provider configuration](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)

---

[← Previous · 096](096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md) · [GitOps index](../README.md) · [Next · 098 →](098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md)
