# Chapter 065 — Enterprise GitOps Security, Secrets and Policy Compliance Capstone

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 13:** Secrets, Policy and Workload Identity  
**Chapter:** 065 / 100 — Part 13 Capstone  
**Audience:** Platform Engineers, SREs, DevSecOps, Security Engineers, DBREs and Release Managers

> **Safety:** Run every exercise in an isolated staging cluster with synthetic credentials and disposable applications. Do not print Secret data, export real signing keys, disable admission protections in production, or inject faults into shared system components. Security and availability controls must be tested together.

## 1. Mission

Design, implement, validate and recover a secure enterprise GitOps release pipeline integrating the capabilities from Chapters 061–064:

- [Chapter 061](061-gitops-secrets-management-external-secrets-workload-identity-fundamentals.md) — External Secrets Operator (ESO), secret-manager integration and workload identity.
- [Chapter 062](062-sops-sealed-secrets-encryption-key-lifecycle-gitops.md) — SOPS, Sealed Secrets, encryption-key custody and disaster recovery.
- [Chapter 063](063-kubernetes-admission-policies-opa-gatekeeper-kyverno-gitops-security.md) — Kubernetes admission, OPA Gatekeeper, Kyverno and policy exceptions.
- [Chapter 064](064-policy-as-code-supply-chain-security-image-signing-provenance-enforcement.md) — Immutable image digests, SBOMs, signing and build provenance.

**Outcome:** demonstrate that only reviewed, verified workloads can be deployed; secrets remain protected; policy violations fail safely; and approved recovery restores the platform without weakening the security baseline.

## 2. Reference architecture

~~~text
Developer -> protected GitLab merge request
                |
           trusted CI runner
                |
         test -> build -> SBOM -> scan
                |
        sign digest + attest provenance
                |
         protected GitOps promotion MR
                |
              Argo CD
                |
       Kubernetes API admission
          /       |        \
     Native VAP Gatekeeper  Kyverno/signature verifier
          \       |        /
             allow or deny
                |
        Deployment by signed digest
                |
      application ServiceAccount
                |
       Kubernetes Secret (materialized)
                ^
                |
      External Secrets Operator
                |
        scoped workload identity
                |
        external secret manager

Parallel encrypted-Git path:
SOPS encrypted manifest -> hardened decrypt boundary -> Secret
or
SealedSecret -> Sealed Secrets controller -> Secret
~~~

**Design rule:** choose one authoritative owner per target Kubernetes Secret. Do not simultaneously manage the same Secret with ESO, SOPS-rendered manifests and Sealed Secrets.

## 3. Capstone objectives and boundaries

| Control | Expected result | Owner |
| --- | --- | --- |
| Git governance | Protected MR, required reviewers, immutable revision | Release engineering |
| Artifact security | Trusted digest, SBOM, signature, provenance | DevSecOps |
| Admission | Unauthorized image/config rejected | Platform security |
| Secret delivery | Least-privilege access, no plaintext in Git | Platform/DBRE |
| Encryption | Recoverable SOPS/Sealed Secrets key lifecycle | Security |
| Identity | Scoped cloud IAM and Kubernetes RBAC | IAM/platform |
| GitOps | Approved desired state reconciled | SRE |
| Recovery | Restore trusted service and preserve audit trail | Incident commander |

The capstone deliberately separates **CI verification**, **GitOps approval**, **Kubernetes admission**, and **runtime health**. Passing one boundary never implies the others passed.

## 4. Staging prerequisites

- Disposable cluster and namespace, such as demo-security-staging.
- Argo CD Application restricted by AppProject destination and source rules.
- GitLab project with protected main branch and protected GitOps overlays.
- Approved pinned build runner, OCI registry and artifact retention.
- Cosign and an approved trusted signing identity or KMS key.
- SBOM generator and vulnerability scanner.
- ESO controller and a scoped staging external secret-manager identity.
- Native ValidatingAdmissionPolicy (VAP), Gatekeeper and Kyverno for their separate trials, plus a signature-aware verifier.
- SOPS age or cloud KMS and Sealed Secrets in a separate lab namespace.
- Synthetic test application with readiness and non-sensitive health metrics.
- Security-approved exception and emergency rollback process.

Use a disposable cluster and the exact namespace demo-security-staging. Confirm the API endpoint, cluster identity and credentials against the lab inventory. The native policy is cluster-scoped. Check for naming conflicts before installing it. Run these read-only Bash checks in a platform operator session after bootstrap.

~~~bash
set -eu -o pipefail
read -r -p "Verified disposable context: " ctx
[[ -n "$ctx" && "$ctx" == "$(kubectl config current-context)" ]] || exit 1
k65() { kubectl --context "$ctx" "$@"; }
k65 get namespace demo-security-staging --show-labels
k65 get crd externalsecrets.external-secrets.io secretstores.external-secrets.io
k65 get validatingadmissionpolicies,validatingadmissionpolicybindings
k65 -n argocd get applications.argoproj.io
cosign version
sops --version
~~~

Stop if scope, ownership or compatibility is uncertain. The examples use Kubernetes 1.32 and ESO 2.4.0 schemas. Verify both ESO v1 APIs are served and Established as in Chapter 061. Have the namespace administrator set `platform.example/security-profile=capstone` through review. Keep application permissions separate from platform bootstrap and policy administration.

## 5. Repository layout

~~~text
gitops-security-capstone/
  app/
    src/
    tests/
    Dockerfile
  requirements.txt
  ci/
    build-and-push.sh
    generate-and-scan-sbom.sh
    sign-and-attest.sh
    verify-release-evidence.sh
    propose-gitops-mr.sh
  .gitlab-ci.yml
  gitops/
    bootstrap/
      namespaces/
      controllers/
      identity/
    applications/
      demo-security/
        base/
          deployment.yaml
          serviceaccount.yaml
        overlays/staging/
          kustomization.yaml
          externalsecret.yaml
    secrets/
      sops/
      sealed/
    policies/
      native/
      gatekeeper/
      kyverno/
      tests/
    argocd/
      application.yaml
    exceptions/
      exception-register.yaml
  runbooks/
    secret-sync-failure.md
    admission-denial.md
    signer-compromise.md
    key-disaster-recovery.md
  evidence/
    acceptance-template.md
~~~

Use separate protected source and GitOps projects. The scripts are interfaces for your approved tools. Isolate platform-owned identity and policy resources from application writers. Do not include test fixtures, exception records or raw SOPS files in an Application’s ordinary Kubernetes resource path.

## 6. Security acceptance contract

Each release must record:

~~~text
Release ID:
Source repository, SHA, MR and reviewers:
GitLab pipeline and trusted runner identity:
OCI image digest:
SBOM reference and scan findings:
Signature identity and issuer/KMS reference:
Provenance subject, builder and source:
GitOps MR, approvers and revision:
Argo CD Application, project and destination:
Admission policy version and decision:
SecretStore / ExternalSecret name and status:
Cloud workload identity and IAM review:
Observed Pod imageID and readiness:
Approved rollback digest and data compatibility:
Incident owner, evidence location and retention:
~~~

Never place plaintext secret values, decryption private keys, OIDC tokens or provider credentials in this record.

## 7. Secret ownership and identity model

For the primary application, choose **ESO** to materialize a synthetic database credential from a managed secret store. Use SOPS and Sealed Secrets only in separate comparison/recovery exercises.

~~~text
ExternalSecret demo-db-credentials
        |
SecretStore demo-cloud-store
        |
ESO-scoped cloud identity
        |
Cloud secret staging/demo-security/db-password
        |
Kubernetes Secret demo-db-credentials
        |
Application Pod reads key password
~~~

The application's Kubernetes ServiceAccount and ESO's provider-access identity must be independently reviewed. The application does not automatically need cloud secret-manager permissions simply because it consumes the materialized Kubernetes Secret.

## 8. Example ESO configuration

This is an AWS IRSA-oriented example. EKS Pod Identity, AKS Workload Identity and GKE Workload Identity Federation require different trust and provider configuration.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: eso-capstone-reader
  namespace: demo-security-staging
  annotations:
    eks.amazonaws.com/role-arn: arn:aws:iam::111122223333:role/staging-eso-capstone-reader
---
apiVersion: external-secrets.io/v1
kind: SecretStore
metadata:
  name: demo-cloud-store
  namespace: demo-security-staging
spec:
  provider:
    aws:
      service: SecretsManager
      region: us-east-1
      auth:
        jwt:
          serviceAccountRef:
            name: eso-capstone-reader
            audiences: ["sts.amazonaws.com"]
---
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: demo-db-credentials
  namespace: demo-security-staging
spec:
  refreshPolicy: Periodic
  refreshInterval: 5m
  secretStoreRef:
    name: demo-cloud-store
    kind: SecretStore
  target:
    name: demo-db-credentials
    creationPolicy: Owner
    deletionPolicy: Retain
  data:
    - secretKey: password
      remoteRef:
        key: staging/demo-security/db-password
~~~

Use a synthetic single-string provider value. Scope GetSecretValue to its exact ARN and grant kms:Decrypt on the specific customer-managed key when applicable. Bind IRSA trust to the cluster OIDC provider, audience sts.amazonaws.com and subject `system:serviceaccount:demo-security-staging:eso-capstone-reader`. Restrict token requests and use of this account. For EKS Pod Identity associate a dedicated ESO controller account and omit the referenced reader and AWS auth block as described in Chapter 061.

Put the reader and store under platform control. Require separate approval for ExternalSecret edits, remote keys, target names and workload Secret references. Retain can leave stale data after provider deletion. With Owner, pruning the ExternalSecret can garbage-collect its target. A five-minute refresh interval does not bound application adoption time.

## 9. Application ServiceAccount and workload

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-security-web
  namespace: demo-security-staging
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-security-web
  namespace: demo-security-staging
  labels:
    platform.example/owner: security-capstone
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo-security-web
  template:
    metadata:
      labels:
        app: demo-security-web
    spec:
      serviceAccountName: demo-security-web
      automountServiceAccountToken: false
      securityContext:
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: web
          image: registry.example.internal/demo/security-web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
          ports:
            - containerPort: 8080
          env:
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: demo-db-credentials
                  key: password
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            runAsNonRoot: true
            capabilities:
              drop: ["ALL"]
          readinessProbe:
            httpGet:
              path: /readyz
              port: 8080
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
~~~

The digest is synthetic for local schema checks. Supply a reviewed signed image with a numeric non-root user, read-only root filesystem support and a non-sensitive readiness endpoint. Configure the synthetic backend separately. This environment-variable consumer needs replacement Pods after rotation. It needs no Kubernetes Secret read permission. Limit indirect access through Pod creation, edits, exec and debug privileges.

## 10. Native admission baseline

A native ValidatingAdmissionPolicy can require owner labels on Deployments, reducing dependency on an external webhook for this basic validation.

~~~yaml
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: capstone-require-owner
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: ["apps"]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["deployments"]
  validations:
    - expression: "has(object.metadata.labels) && 'platform.example/owner' in object.metadata.labels && object.metadata.labels['platform.example/owner'] != ''"
      message: "Deployment must include platform.example/owner"
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: capstone-require-owner-staging
spec:
  policyName: capstone-require-owner
  validationActions: ["Audit", "Warn"]
  matchResources:
    namespaceSelector:
      matchLabels:
        kubernetes.io/metadata.name: demo-security-staging
        platform.example/security-profile: capstone
~~~

Begin with Audit/Warn, test all fixtures, then replace Warn with Deny and retain Audit through approved GitOps review. Restrict who can edit namespace labels or policy bindings. This rule does not verify image signatures; use a cryptographic verifier for that.

## 11. Artifact verification and admission

Required controls:

1. Pin the image by digest.
2. Generate SBOM for the exact digest.
3. Scan the SBOM/image using the approved policy.
4. Sign the image using a trusted CI identity or KMS key.
5. Produce signed build provenance whose subject matches the digest.
6. Verify trusted signer identity, issuer and builder/source.
7. Reject unsigned/untrusted images in a scoped admission policy.
8. Trace ready Pods to the Deployment and approved commit. Resolve runtime image IDs to the approved platform manifest and verify its membership in any signed multi-platform index.

Use a fresh private working directory with independently reviewed signer and builder identities. These commands assume a single-platform release and the Cosign 2.6.1 syntax from [Chapter 064](064-policy-as-code-supply-chain-security-image-signing-provenance-enforcement.md). Supply trusted policy inputs to a protected verifier. Keep the verifier configuration outside the candidate’s control.

~~~bash
set +x
set -eu -o pipefail
umask 077
: "${DIGEST:?approved digest}" "${SIGNER:?release identity}" "${ISSUER:?release issuer}"
: "${BUILDER_SAN:?builder identity}" "${BUILDER_ISSUER:?builder issuer}"
[[ "$DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]] || exit 1
image="registry.example.internal/demo/security-web@$DIGEST"
cosign verify --certificate-identity "$SIGNER" --certificate-oidc-issuer "$ISSUER" \
  "$image" > signature.json
cosign verify-attestation --type slsaprovenance1 \
  --certificate-identity "$BUILDER_SAN" --certificate-oidc-issuer "$BUILDER_ISSUER" \
  "$image" > verified-envelopes.json
syft "registry:$image" -o cyclonedx-json=sbom.cdx.json
jq -se 'select(length == 1) | .[0] | .bomFormat == "CycloneDX" and (.components | type == "array" and length > 0)' sbom.cdx.json >/dev/null
grype sbom:sbom.cdx.json --fail-on high -o json > scan.json
~~~

These are preliminary checks. Require exactly one approved authenticated statement for this contract. Apply [Chapter 064](064-policy-as-code-supply-chain-security-image-signing-provenance-enforcement.md)’s semantic checks using the actual security-web repository, reviewed commit, builder, build type and allowed parameters. Reject unknown parameters or a mismatch. Verify the signed SBOM association, expected packages and current scanner database independently. A local regeneration alone cannot establish which SBOM was signed. Record each decision and stop on missing evidence.

## 12. GitLab CI/CD security pipeline

~~~yaml
stages: [test, build, scan, attest, promote]

.protected_release:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'

unit_tests:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
  stage: test
  image: registry.example.internal/ci/python@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - python -m pip install -r requirements.txt
    - python -m pytest -q

build_image:
  extends: .protected_release
  stage: build
  image: registry.example.internal/ci/secure-builder@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/build-and-push.sh
  artifacts:
    paths: [release.json]
    expire_in: 1 day

scan_image:
  extends: .protected_release
  stage: scan
  image: registry.example.internal/ci/security-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  needs:
    - job: build_image
      artifacts: true
  script:
    - ./ci/generate-and-scan-sbom.sh release.json
  artifacts:
    paths: [sbom.cdx.json, scan.json]
    expire_in: 1 day

sign_and_attest:
  extends: .protected_release
  stage: attest
  image: registry.example.internal/ci/cosign-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  needs:
    - job: build_image
      artifacts: true
    - job: scan_image
      artifacts: true
  script:
    - ./ci/sign-and-attest.sh
    - ./ci/verify-release-evidence.sh
  artifacts:
    paths: [verified-release.json]
    expire_in: 1 day

propose_gitops:
  extends: .protected_release
  stage: promote
  image: registry.example.internal/ci/gitlab-client@sha256:REPLACE_WITH_APPROVED_DIGEST
  needs:
    - job: build_image
      artifacts: true
    - job: sign_and_attest
      artifacts: true
  resource_group: staging-gitops-promotion
  script:
    - ./ci/propose-gitops-mr.sh release.json verified-release.json
~~~

Replace tool-image placeholders with verified digests and implement the scripts before GitLab CI Lint. Keep MR tests credential-free. Require protected runners, independently managed signing authorization and short-lived credentials. The builder must record the pushed digest, source SHA, pipeline and trusted provenance reference. Require a successful scan and authenticated provenance before issuing release approval. The proposal job must verify the evidence binding, open only a review MR and revalidate against the current head at merge. Limit artifact readers and preserve redacted evidence beyond temporary job retention.

## 13. Argo CD delivery sequence

~~~text
Bootstrap cluster security controllers and CRDs
        |
Configure namespace, IAM and SecretStore
        |
Create ExternalSecret and verify Ready
        |
Rehearse admission in audit mode, then approve and verify enforcement
        |
Validate signed image and provenance
        |
Approve GitOps MR with digest
        |
Argo CD sync
        |
Admission verifies workload
        |
Pod starts after required Secret exists
        |
Monitor app readiness, digest and secret freshness
~~~

Argo CD sync waves can help order resources but do not guarantee external secret availability. Include startup retry behavior, readiness gates and clear failure handling.

## 14. Key custody and disaster recovery

| Key material | Normal storage | Recovery requirement |
| --- | --- | --- |
| SOPS age identity | Protected vault/escrow | Historical encrypted Git revision decrypts |
| SOPS KMS key | Cloud KMS | Authorized decrypt under DR conditions |
| Sealed Secrets controller private key | Encrypted controlled backup | Restore old sealed resource in recovery cluster |
| Signing KMS key or CI identity | KMS/identity provider | Verify trusted replacement signer and revocation |
| ESO provider identity | Workload identity | Recreate trust and scoped permissions |

A repository backup alone does not restore encrypted secrets without corresponding key access. Rotating a Sealed Secrets certificate alone does not remediate a compromised controller private key; underlying application credentials must also be rotated.

## 15. Exception and emergency change governance

~~~yaml
exceptionId: SEC-CAPSTONE-001
environment: staging
policy: signed-image-required
namespace: demo-security-staging
resource: demo-security-web
reason: temporary compatibility investigation
owner: platform-security
approver: independent-security-reviewer
expiresAt: "2026-11-01T00:00:00Z"
ticket: CHANGE-EXAMPLE-001
compensatingControls:
  - synthetic data only
  - no external ingress
~~~

This historical fixture is expired and grants no exception. Require automated removal or enforcement of expiry and prove denial after expiry. This is a **documentation record**, not a Kubernetes policy resource. Actual exceptions must be implemented through supported, scoped engine-specific mechanisms. Deny wildcard exceptions and require independent approval and automatic expiry review.

## 16. Observability and alerting

Monitor:

- ESO SecretStore/ExternalSecret Ready conditions and last successful refresh.
- Cloud secret-manager access denials and abnormal reads.
- Admission allow/deny counts, webhook health and latency.
- Signature verification failures and policy changes.
- GitLab pipeline and protected-branch approval outcomes.
- Argo CD OutOfSync, Degraded and sync failures.
- Running image digests versus approved GitOps revisions.
- Secret rotation propagation and application restarts.
- Key age, backup freshness, exception age and audit completeness.

Metrics names vary by controller and version. Discover the actual exported series before creating alerts. Never label telemetry with secret values or personal identifiers.

## 17. Lab A — Secure platform bootstrap

1. Confirm disposable cluster context and namespace.
2. Install approved pinned ESO and policy controllers.
3. Verify CRDs, webhook health and controller readiness.
4. Validate namespace labels and Argo CD AppProject restrictions.
5. Record versions and security owners.

**Pass:** bootstrap components are healthy and scope is explicitly limited.

## 18. Lab B — Least-privilege external secret delivery

1. Create a synthetic secret in the approved cloud store.
2. Grant ESO only the required read permission.
3. Configure workload identity and SecretStore.
4. Apply ExternalSecret and wait for Ready.
5. Use a named-resource observer with get only on the two ESO objects below. Verify a fresh application Pod starts with the required key and authenticates to the synthetic backend in Lab H.
6. Confirm a separate synthetic provider mapping outside the IAM grant is denied using a redacted audit decision. Check effective application and observer RBAC as in [Chapter 061](061-gitops-secrets-management-external-secrets-workload-identity-fundamentals.md).

Use a separate, independently verified observer session. The helper reads ESO objects and emits only boolean outcomes. The ten-minute freshness limit is illustrative. It requires synchronized clocks and UTC timestamps in whole seconds.

This fixture expects the whole current provider value, a literal five-minute refresh interval and a mutable target without a template. Reject a pinned version, property extraction, alternate credentials or another role in the chain. An equivalent duration written differently also requires review. The check reads ESO objects only and cannot establish which identity the provider actually accepted.

~~~bash
set +x
set -eu -o pipefail
read -r -p "Verified observer context: " obs
[[ -n "$obs" && "$obs" == "$(kubectl config current-context)" ]] || exit 1
check65() {
  kubectl --context "$obs" -n demo-security-staging get "$1" "$2" -o json |
    jq -se --arg name "$2" --arg kind "$3" '
      select(length == 1) | .[0] |
      .apiVersion == "external-secrets.io/v1" and
      .metadata.namespace == "demo-security-staging" and .metadata.name == $name and
      .kind == $kind and .metadata.deletionTimestamp == null and
      ([.status.conditions[]? | select(.type == "Ready") | .status] == ["True"]) and
      (if $kind == "ExternalSecret" then
        .spec.secretStoreRef.name == "demo-cloud-store" and
        .spec.secretStoreRef.kind == "SecretStore" and
        .spec.target.name == "demo-db-credentials" and
        .spec.target.creationPolicy == "Owner" and .spec.target.deletionPolicy == "Retain" and
        .spec.refreshPolicy == "Periodic" and .spec.refreshInterval == "5m" and
        .spec.target.template == null and .spec.target.immutable != true and
        .spec.data[0].remoteRef.version == null and .spec.data[0].remoteRef.property == null and
        (.spec.data[0].remoteRef.decodingStrategy // "None") == "None" and
        (.spec.data[0].remoteRef.conversionStrategy // "Default") == "Default" and
        (.spec.data[0].remoteRef.metadataPolicy // "None") == "None" and
        (.spec.data | length) == 1 and (.spec.dataFrom // []) == [] and
        .spec.data[0].secretKey == "password" and
        .spec.data[0].remoteRef.key == "staging/demo-security/db-password" and
        .spec.data[0].sourceRef == null and
        ((now - (.status.refreshTime | fromdateiso8601)) as $age |
          $age >= 0 and $age <= 600)
       else
        .spec.provider.aws.service == "SecretsManager" and
        .spec.provider.aws.region == "us-east-1" and
        .spec.provider.aws.role == null and (.spec.provider.aws.additionalRoles // []) == [] and
        .spec.provider.aws.auth.secretRef == null and
        (.spec.provider.aws.auth.jwt.serviceAccountRef.namespace // .metadata.namespace) == .metadata.namespace and
        .spec.provider.aws.auth.jwt.serviceAccountRef.name == "eso-capstone-reader" and
        .spec.provider.aws.auth.jwt.serviceAccountRef.audiences == ["sts.amazonaws.com"]
       end)'
}
check65 secretstores.external-secrets.io demo-cloud-store SecretStore
check65 externalsecrets.external-secrets.io demo-db-credentials ExternalSecret
~~~

The checks assume the IRSA example and its exact reader, audience and key. Verify the effective cloud principal separately. A recent successful refresh can predate a rotation. Compare its time to the actual provider change. Review the approved object specifications independently.

**Pass:** authorized reconciliation succeeds and unrelated secret paths remain denied.

## 19. Lab C — SOPS encryption and recipient rotation

1. Generate a staging-only age identity.
2. Encrypt a synthetic Secret before committing.
3. Verify Git contains no plaintext.
4. Add a second approved recipient and update encryption metadata.
5. Test decryption using the new identity.
6. Remove the prior recipient and rotate the data key as in [Chapter 062](062-sops-sealed-secrets-encryption-key-lifecycle-gitops.md). Confirm old-key denial on the updated file and authorized recovery of historical ciphertext before retirement.

**Pass:** encryption, authorized decryption and recipient transition are demonstrated without leaking keys.

## 20. Lab D — Sealed Secrets disaster recovery

1. Seal a synthetic Secret using authenticated controller public certificate and strict scope.
2. Reconcile it in the intended namespace.
3. Back up controller private key through approved encrypted custody.
4. Restore in an isolated recovery cluster.
5. Reconcile a historical sealed resource.
6. Record recovery time and cleanup.

**Pass:** recovery succeeds without private keys appearing in Git, logs or evidence.

## 21. Lab E — Policy-as-code audit to enforcement

1. Deploy owner-label and security-context policies in audit/warn mode.
2. Test compliant and noncompliant synthetic Deployments.
3. Review false positives and scope.
4. Switch the scoped policy to Deny/Enforce through GitOps.
5. Verify compliant workload passes and noncompliant workload fails.
6. Confirm system namespaces remain unaffected.

Save section 9’s Deployment document alone as compliant-deployment.yaml. Use a verified lab digest. Make a second copy named missing-owner-deployment.yaml with a distinct Deployment name and no top-level owner label. Preserve the Pod labels and selectors. Run before installing the workload, with fresh names for both dry-runs.

~~~bash
k65 -n demo-security-staging create --dry-run=server -f compliant-deployment.yaml
k65 -n demo-security-staging create --dry-run=server -f missing-owner-deployment.yaml
~~~

Repeat after enforcement. Require the second request to fail specifically on capstone-require-owner. An unrelated admission error is inconclusive. Test [Chapter 063](063-kubernetes-admission-policies-opa-gatekeeper-kyverno-gitops-security.md)’s Gatekeeper and Kyverno alternatives independently with the capstone namespace. The owner rule alone does not enforce a security context. Test Pod Security Admission against direct Pod fixtures and separately verify the resulting Pods of an admitted Deployment.

**Pass:** enforcement matches policy intent and produces actionable denial messages.

## 22. Lab F — Signed artifact and provenance

1. Build a synthetic application in a trusted staging runner.
2. Capture the real OCI digest.
3. Generate SBOM and scan findings for that digest.
4. Sign image and generate trusted provenance.
5. Verify signature identity, issuer, builder and subject.
6. Confirm a mismatched digest or signer fails verification.

**Pass:** artifact evidence is cryptographically tied to the approved digest and trusted identity.

## 23. Lab G — Admission rejects unsigned workload

1. Configure a signature-aware admission policy in audit mode.
2. Test signed approved image and unsigned synthetic image.
3. Validate actual cryptographic verification, not merely registry string matching.
4. Switch the disposable namespace to enforce mode.
5. Confirm unsigned workload is denied.
6. Restore approved signed image and verify healthy deployment.

**Pass:** unsigned image cannot be admitted in enforced scope.

## 24. Lab H — GitLab-to-Argo CD secure promotion

1. Run source tests, build, SBOM, scan, signing and attestation.
2. Open protected GitOps MR with exact digest.
3. Verify independent review and policy checks.
4. Merge and reconcile Argo CD.
5. Confirm admission success, Secret readiness and running Pod imageID.
6. Archive redacted evidence.

**Pass:** every boundary is independently verifiable.

## 25. Lab I — Secret rotation and stale consumer

1. Arrange backend credential overlap and update the synthetic provider value.
2. Verify successful refresh after the provider change.
3. Confirm the workload reads DB_PASSWORD at startup.
4. Use an approved non-sensitive Pod template annotation change in Git to replace Pods. Confirm fresh connections on every replica using redacted backend audit identifiers.
5. Revoke the previous backend credential after verified adoption. Test rejection and account for pooled sessions.
6. Measure total propagation time.

**Pass:** application uses the new credential within the documented objective.

## 26. Lab J — Provider IAM denial

1. Use an isolated test mapping outside the dedicated role’s allowed secret ARN. Keep the application mapping unchanged.
2. Observe SecretStore/ExternalSecret conditions and events.
3. Confirm no secret values appear in logs.
4. Restore the approved test reference without broadening permissions.
5. Verify synchronization and application health.
6. Record recovery duration.

**Pass:** access denial is visible and recovery does not broaden IAM scope.

## 27. Lab K — Admission controller outage

1. Record webhook failurePolicy and current health.
2. Simulate outage in a disposable policy-controller installation.
3. Attempt safe server-side dry-run requests.
4. Observe fail-open/fail-closed behavior.
5. Restore webhook, certificates and endpoints.
6. Verify normal admission and Argo CD reconciliation.

**Pass:** outage behavior and approved recovery path are documented.

## 28. Lab L — Compromised signer incident

1. Simulate compromise of a staging signing identity.
2. Freeze promotions from the affected signer.
3. Remove signer trust or revoke the credential.
4. Inventory impacted images and running digests.
5. Rebuild/resign approved artifact under replacement identity.
6. Reconcile GitOps and verify admission.
7. Archive incident evidence.

**Pass:** compromised trust is revoked and workloads are restored with a verified signer.

## 29. Lab M — GitOps policy regression and rollback

1. Introduce an overly strict policy in staging.
2. Confirm the expected workload is denied.
3. Capture policy revision and admission message.
4. Revert policy via approved GitOps emergency change.
5. Reconcile Argo CD and verify workload recovery.
6. Confirm unrelated security policies remain active.

**Pass:** recovery restores service without a broad permanent bypass.

## 30. Lab N — Integrated disaster recovery

1. Restore a protected GitOps revision in an isolated recovery cluster.
2. Recreate scoped cloud workload identity and ESO configuration.
3. Restore approved SOPS/Sealed Secrets decryption capability.
4. Restore signature verification trust and admission policy.
5. Reverify the recovery digest against current trust, scan results, provenance and data compatibility before approving deployment.
6. Verify Secret readiness, admission acceptance and application health.
7. Measure RTO and confirm no credential leakage.

**Pass:** the entire secure delivery chain can be reconstructed from protected sources and tested key custody.

## 31. Lab O — Audit and compliance assessment

1. Collect GitLab MR and pipeline evidence.
2. Correlate image digest, signature, provenance and SBOM.
3. Collect admission decisions and policy versions.
4. Record ESO status, workload identity and IAM denial tests.
5. Record key rotation and disaster recovery results.
6. Confirm exceptions have independent approval and expiry.
7. Produce a redacted final audit packet.

**Pass:** an independent reviewer can reconstruct release authorization and security outcomes without accessing plaintext secrets.

## 32. Troubleshooting — sixteen scenarios

| # | Symptom | Investigation | Safe recovery |
| --- | --- | --- | --- |
| 1 | ExternalSecret not Ready | Provider IAM, remote key, ESO logs | Repair scoped identity/reference |
| 2 | Secret exists but app fails | Wrong key, stale env var | Fix reference and reload |
| 3 | AWS AccessDenied | IRSA/Pod Identity, IAM, KMS | Restore least privilege |
| 4 | SOPS cannot decrypt | Wrong age/KMS recipient | Recover approved identity |
| 5 | Historical SOPS revision fails | Key retired too early | Restore escrow/re-encrypt |
| 6 | SealedSecret cannot unseal | Wrong namespace/cert/private key | Reseal or restore key |
| 7 | New cluster cannot restore Secret | Missing controller-key backup | Use tested DR key custody |
| 8 | VAP denies compliant resource | CEL expression or selector | Test and correct policy |
| 9 | Gatekeeper template not ready | CRD generation delay | Wait for established CRD |
| 10 | Kyverno report missing | Engine version/background scope | Check policy and reports |
| 11 | Admission webhook timeout | Controller, TLS, endpoints | Restore healthy webhook |
| 12 | Unsigned image denied | Missing signature | Sign trusted digest or revert |
| 13 | Signature verifies wrong identity | Trust policy too broad | Constrain issuer/subject |
| 14 | Provenance subject mismatch | Attestation wrong digest | Rebuild trusted attestation |
| 15 | Argo CD reintroduces bad config | Git desired state unchanged | Revert GitOps commit |
| 16 | Secret printed in CI logs | Unsafe debug output | Revoke credential and contain |

## 33. Production runbook — secure release authorization

1. Confirm protected source revision and trusted CI runner.
2. Validate test results, SBOM, vulnerability findings and exceptions.
3. Verify exact OCI digest, signature identity and build provenance.
4. Confirm SecretStore/ExternalSecret Ready and least-privilege IAM.
5. Confirm admission policies and webhook health.
6. Merge approved GitOps MR and reconcile Argo CD.
7. Verify actual Pod imageID, application readiness and SLOs.
8. Archive redacted evidence and release-owner sign-off.

## 34. Production runbook — secret synchronization incident

1. Declare impact and affected applications.
2. Inspect ESO Ready conditions, provider errors and controller health.
3. Verify secret-manager availability, IAM trust and remote key existence.
4. Determine whether the existing Kubernetes Secret is valid or stale.
5. Restore scoped access or correct GitOps references.
6. Restart affected applications only when required for new credential adoption.
7. Validate health and revoke old credentials where applicable.
8. Document incident and rotation lag without exposing values.

## 35. Production runbook — admission enforcement outage

1. Identify affected policy, webhook and failurePolicy.
2. Inspect controller Pods, Service endpoints, certificates and events.
3. Capture GitOps revision and denied API operations.
4. Restore the approved pinned policy-controller deployment.
5. Test admission on synthetic compliant and noncompliant resources.
6. Use a narrowly scoped emergency exception only with security approval.
7. Reconcile affected Argo CD Applications.
8. Record availability impact and enforcement gap.

## 36. Production runbook — compromised encryption or signing key

1. Declare security incident and freeze affected promotions/decryptions.
2. Determine whether signing, SOPS, Sealed Secrets or cloud IAM identity is compromised.
3. Revoke affected access and exposed credentials immediately. Establish trusted replacement encryption keys before distributing any replacement values.
4. Inventory affected Git revisions, OCI artifacts and running workloads.
5. Re-encrypt/reseal or rebuild/resign under approved replacement identities.
6. Validate historical recovery obligations before retiring old keys.
7. Update admission and decryption trust configuration.
8. Audit access, confirm recovery and document root cause.

## 37. Production runbook — secure GitOps disaster recovery

1. Establish clean recovery cluster and validated access boundaries.
2. Restore GitOps revision and approved controller versions.
3. Recreate workload identity and scoped secret-manager permissions.
4. Restore decryption keys from encrypted, tested escrow where required.
5. Restore admission verification policy and trusted signer identity.
6. Verify the signed recovery artifact against current policy and confirm compatible data and Secret readiness before deployment.
7. Confirm Secret reconciliation, policy enforcement and runtime health.
8. Measure recovery time, validate evidence and rotate temporary credentials.

**Do not disable policy enforcement permanently to make a recovery cluster appear healthy.**

## 38. Audit evidence template

~~~text
Capstone / change ID:
Staging cluster and namespace:
Source commit and GitLab MR:
Pipeline ID and trusted runner:
OCI digest and imageID:
SBOM, scan and exception references:
Signature identity and provenance:
GitOps MR and Argo CD revision:
Policy engine, policy revision and admission result:
ESO SecretStore and ExternalSecret status:
Workload identity and IAM scope:
SOPS/Sealed Secrets key custody and restore test:
Rotation and revocation evidence:
Negative security tests and outcomes:
Recovery exercise RTO and service health:
Security reviewer, owner and archive:
~~~

No plaintext credentials, private keys, tokens or decoded Secret objects belong in evidence.

## 39. Scored enterprise readiness assessment

| Domain | Points | Evidence |
| --- | ---: | --- |
| GitLab source, CI and GitOps governance | 15 | Protected reviews and release revision |
| Secrets, workload identity and rotation | 20 | ESO Ready, scoped IAM, rotation drill |
| Encryption key custody and DR | 15 | SOPS/Sealed Secrets recovery |
| Admission and policy exceptions | 20 | Allow/deny tests, narrow exceptions |
| Signing, SBOM and provenance | 20 | Digest-linked verified evidence |
| Observability, incident runbooks and audit | 10 | Recovery timing and audit packet |
| **Total** | **100** | |

**Pass:** at least **85/100**, with every critical control passing: no plaintext credential exposure, no unauthorized secret access, no unsigned workload admission in enforced scope, no unauthorized policy exception, and a demonstrated secure recovery. A high score cannot compensate for failure of a critical control.

### Offline assessment exercise

Use Python 3 with independently reviewed domain scores in table order. Record a separate decision for each lab A–O and each critical control. Missing or inconsistent evidence blocks assessment. A reported failure stops acceptance. This helper checks inputs only. It cannot authenticate evidence or replace independent sign-off.

~~~python
def assess(points, controls, labs):
    limits = (15, 20, 15, 20, 20, 10)
    required = {"plaintext_protected", "secret_access_scoped",
                "unsigned_denied", "exceptions_authorized", "recovery_verified"}
    if type(points) not in (list, tuple) or len(points) != len(limits):
        return "BLOCKED"
    if any(type(n) is not int or not 0 <= n <= cap
           for n, cap in zip(points, limits)):
        return "BLOCKED"
    if type(controls) is not dict or set(controls) != required:
        return "BLOCKED"
    if type(labs) is not dict or set(labs) != set("ABCDEFGHIJKLMNO"):
        return "BLOCKED"
    results = [*controls.values(), *labs.values()]
    if any(type(value) is not bool for value in results):
        return "BLOCKED"
    return "PASS" if all(results) and sum(points) >= 85 else "FAIL"
~~~

With all lab and control results confirmed, compare 85 points to 84. At 100 points remove Lab N and expect BLOCKED. Restore its record with a failed recovery and set recovery_verified to false. Expect FAIL. Never populate missing live outcomes from simulation results.

## 40. Final acceptance checklist

- [ ] Source and GitOps branches require independent review.
- [ ] Immutable OCI digests are used and verified.
- [ ] SBOM, scan, signature and provenance match the deployed digest.
- [ ] Untrusted or unsigned images are rejected by admission.
- [ ] ESO uses scoped workload identity and least-privilege provider access.
- [ ] Applications consume secrets without printing values.
- [ ] Secret rotation and application reload are measured.
- [ ] SOPS recipient and Sealed Secrets key recovery are tested.
- [ ] Historical encrypted revisions remain recoverable as required.
- [ ] Native VAP/Gatekeeper/Kyverno policies are tested before enforcement.
- [ ] Admission controller failure behavior is documented.
- [ ] Policy exceptions are approved, narrow and time-bound.
- [ ] GitOps rollback restores approved desired state.
- [ ] Signing and decryption compromise runbooks are tested.
- [ ] Fifteen integrated labs have pass/fail evidence.
- [ ] Independent security and SRE reviewers approve the audit packet.

## 41. Knowledge check

1. Why should one controller own each Kubernetes Secret?
2. What is the difference between ESO provider identity and application identity?
3. Why does SOPS key retirement require historical revision testing?
4. Why does a replacement Sealed Secrets controller need old key material?
5. Why is a signature insufficient without signer identity and provenance verification?
6. How do CI policy checks differ from admission enforcement?
7. Why can an Argo CD sync fail after CI and GitOps approval succeed?
8. Why might a rotated Kubernetes Secret not update a running process?
9. How should a compromised signing identity affect existing workloads?
10. What evidence proves the recovered cluster is both available and secure?

### Answer key

1. Competing reconcilers can overwrite values or remove a required target.
2. The provider identity reads the external store. The application consumes a specific delivered key.
3. Earlier ciphertext may still need an escrowed identity.
4. A new sealing key cannot recover objects encrypted to a previous one.
5. A valid signature requires separate checks of authorized identity, subject and build claims.
6. CI checks proposed changes. Admission evaluates actual API writes.
7. Runtime policy, dependencies or available evidence may differ from CI.
8. Environment variables persist for the lifetime of the process.
9. Inventory existing consumers and replace affected workloads after verification. Admission alone does not evict them.
10. Combine successful service transactions with denied negative controls, current trust, scoped access and measured recovery.

## 42. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [ESO ownership and deletion](https://external-secrets.io/latest/guides/ownership-deletion-policy/)
- [AWS authentication for ESO](https://external-secrets.io/latest/provider/aws-access/)
- [Kubernetes Secret handling](https://kubernetes.io/docs/concepts/security/secrets-good-practices/)
- [SLSA artifact verification](https://slsa.dev/spec/v1.1/verifying-artifacts)

- [External Secrets Operator](https://external-secrets.io/latest/)
- [SOPS](https://github.com/getsops/sops)
- [Sealed Secrets](https://github.com/bitnami/sealed-secrets)
- [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Kubernetes ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)
- [OPA Gatekeeper](https://open-policy-agent.github.io/gatekeeper/website/docs/)
- [Kyverno](https://kyverno.io/docs/introduction/)
- [Cosign signature and attestation verification](https://docs.sigstore.dev/cosign/verifying/verify/)
- [SLSA](https://slsa.dev/spec/)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)

---

**Chapter 065 complete — Part 13 complete (Chapters 061–065).**

---

[← Previous · 064](064-policy-as-code-supply-chain-security-image-signing-provenance-enforcement.md) · [GitOps index](../README.md) · [Next · 066 →](../14-amazon-eks/066-amazon-eks-gitops-architecture-cluster-bootstrap-platform-foundations.md)
