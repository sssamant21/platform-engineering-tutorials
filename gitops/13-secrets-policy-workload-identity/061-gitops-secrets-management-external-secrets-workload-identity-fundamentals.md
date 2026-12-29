# Chapter 061 — GitOps Secrets Management, External Secrets and Workload Identity Fundamentals

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 13:** Secrets, Policy and Workload Identity  
**Chapter:** 061 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Security Engineers and Kubernetes Administrators

> **Safety:** All examples use staging namespaces and placeholder names. Never commit plaintext production secrets, cloud access keys, kubeconfigs or unencrypted credential files to Git. Validate cloud IAM, Kubernetes RBAC and External Secrets Operator versions before using these manifests.

## 1. Learning objectives

By completing this chapter, you will:

1. Explain why GitOps desired state must not contain plaintext credentials.
2. Compare Kubernetes Secrets, External Secrets Operator, SOPS and Sealed Secrets.
3. Design secret delivery with external stores and least-privilege workload identity.
4. Configure SecretStore and ExternalSecret resources and assess ClusterSecretStore risk.
5. Separate application identity from the operator's provider identity.
6. Validate secret synchronization, refresh, rotation and failure modes.
7. Integrate secret management with GitLab, Argo CD and Kubernetes RBAC.
8. Troubleshoot provider permissions, missing secrets, stale values and accidental exposure.
9. Run incident-response and recovery exercises with auditable evidence.

## 2. Enterprise secret-delivery architecture

Continue from [Chapter 060](../12-progressive-delivery-advanced-deployment-strategies/060-enterprise-progressive-delivery-automated-recovery-capstone.md).

~~~text
GitLab source + GitOps repository
        |
        | Git stores only references/policies
        v
Argo CD reconciles ExternalSecret + SecretStore
        |
        v
External Secrets Operator controller
        |
        | workload identity / scoped provider credential
        v
Cloud secret store (AWS Secrets Manager / Azure Key Vault / GCP Secret Manager)
        |
        | fetch approved secret version
        v
Kubernetes Secret in target namespace
        |
        | Pod env or mounted volume
        v
Application workload
~~~

**Core principle:** Git describes *which secret* should exist and *how it is synchronized*, but the secret value remains in a controlled secret manager. Kubernetes Secret objects still hold the resulting values; base64 encoding is not encryption. Use Kubernetes encryption at rest, RBAC, admission policy, audit logging and etcd backup controls.

## 3. Secret management choices

| Pattern | Git contents | Advantages | Risks |
| --- | --- | --- | --- |
| Plain Kubernetes Secret manifest | Base64-encoded secret | Simple | Exposes credential in Git; avoid |
| SOPS-encrypted manifest | Encrypted values | Git-based change history | Key access/decryption integration |
| Sealed Secrets | Ciphertext bound to a sealing key and selected scope | Git-friendly encrypted resource | Controller/key lifecycle complexity |
| External Secrets Operator (ESO) | External secret references | Centralized rotation and IAM | Provider/operator availability |
| Secrets Store CSI Driver | Mount-time provider integration | Volume-based consumption | Driver/provider and rotation behavior |

ESO and CSI Driver are different projects with different synchronization semantics. A Secret mounted through CSI is not necessarily a Kubernetes Secret unless configured for sync. Choose based on application consumption and security requirements.

## 4. Threat model

Protect against:

- Plaintext secrets in Git commits, CI logs, artifacts or merge requests.
- Overly broad cloud IAM access to secret prefixes.
- Cluster-wide SecretStore use without tenant isolation.
- Pods reading other namespaces' Secrets.
- ServiceAccount token theft and over-permissive Kubernetes RBAC.
- Secret exposure through debug endpoints, environment dumps or crash reports.
- Stale secret values after rotation.
- Compromised etcd backups or unencrypted cluster storage.
- Operator compromise with broad secret-manager permissions.

Secret management is a full lifecycle: creation, distribution, access, rotation, revocation, audit and recovery.

## 5. External Secrets Operator resources

| Resource | Purpose | Scope |
| --- | --- | --- |
| SecretStore | Provider connection configuration | Namespace |
| ClusterSecretStore | Shared provider configuration | Cluster |
| ExternalSecret | Maps provider secret into target Kubernetes Secret | Namespace |
| ClusterExternalSecret | Replicates ExternalSecret definitions to selected namespaces | Cluster |
| Kubernetes Secret | Materialized credential consumed by Pods | Namespace |

Prefer a namespace-scoped SecretStore. Its scope limits Kubernetes references. Provider permissions and controller credentials still determine which remote values can be fetched. Restrict ExternalSecret authors as well as store editors. Anyone able to select arbitrary remote keys, targets or workload mounts could gain indirect access. Protect Pod creation, workload updates, exec, debug access, ServiceAccount selection and token requests. ClusterSecretStore and ClusterExternalSecret can amplify blast radius; restrict who may create or reference them.

## 6. Installation and preflight

Install ESO from an approved, pinned Helm chart/release using your organization’s GitOps bootstrap process. Confirm CRDs, webhook, controller, certificate management and leader election are healthy.

Use an empty disposable namespace named `eso61` and synthetic credentials. Match the context, API endpoint and cluster identity against the lab inventory before proceeding. These Bash examples use jq. Run the following preflight under an authorized platform identity. Run the status checks later under the observer identity in a separately verified session.

~~~bash
set -eu -o pipefail
read -r -p "Verified disposable context: " ctx
[[ -n "$ctx" && "$ctx" == "$(kubectl config current-context)" ]] || exit 1
k61() { kubectl --context "$ctx" "$@"; }
k61 get namespace eso61
k61 -n external-secrets get deploy,pods,svc
for crd in externalsecrets.external-secrets.io secretstores.external-secrets.io; do
  k61 get crd "$crd" -o json | jq -e '
    any(.spec.versions[]; .name == "v1" and .served == true) and
    any(.status.conditions[]; .type == "Established" and .status == "True")'
done
~~~

The offline schema reference is ESO v2.4.0. Confirm installed controller and webhook compatibility and the served API versions before reconciling. A stored version in a CRD may no longer be served. Keep controller installation and cloud role creation with the platform team.

## 7. AWS Secrets Manager example using EKS Pod Identity or IRSA

There are two distinct AWS identity models:

- **IRSA:** Kubernetes ServiceAccount annotation links to an IAM role with an OIDC trust relationship.
- **EKS Pod Identity:** EKS Pod Identity association binds a ServiceAccount to an IAM role using the Pod Identity agent and service principal.

Do not assume an IRSA annotation is required for EKS Pod Identity. Choose one supported model and validate the role trust, cluster setup and permissions.

Example scoped AWS IAM policy (replace account/region/name):

~~~json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue",
        "secretsmanager:DescribeSecret"
      ],
      "Resource": [
        "arn:aws:secretsmanager:us-east-1:111122223333:secret:staging/demo-web/db-password-AbCdEf"
      ]
    }
  ]
}
~~~

Replace the entire example ARN, including its generated suffix, with the exact ARN of the synthetic secret. This is a permissions policy. The role also needs a separate trust policy. GetSecretValue reads the value. Retain DescribeSecret only if required by the chosen ESO operations. For a customer-managed KMS key, authorize kms:Decrypt on the specific key and confirm its key policy permits use. Do not expand access to a whole prefix to resolve a denial.

## 8. ESO ServiceAccount and SecretStore

Use **one** of these identity paths.

- **IRSA with a referenced account** — the manifest below uses the cluster OIDC issuer. Restrict the role trust to the exact provider, audience `sts.amazonaws.com` and subject `system:serviceaccount:eso61:eso-demo-reader` for AssumeRoleWithWebIdentity. Authorize ESO to request the scoped ServiceAccount token and read the account. Restrict who may use or modify that account. The app runs as demo-web.
- **EKS Pod Identity** — use an isolated ESO controller with its own ServiceAccount, the Pod Identity agent and an association for that controller account. Trust the EKS Pod Identity service principal `pods.eks.amazonaws.com` for AssumeRole and TagSession. Omit the reader account and the entire AWS auth block below. ESO uses the controller credential chain. Do not combine Pod Identity with auth.jwt.serviceAccountRef. Restrict other stores and tenants from borrowing this controller’s privileges. Verify the actual role in cloud audit records.

The following manifests implement the IRSA path.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: eso-demo-reader
  namespace: eso61
  annotations:
    eks.amazonaws.com/role-arn: arn:aws:iam::111122223333:role/staging-demo-eso-reader
---
apiVersion: external-secrets.io/v1
kind: SecretStore
metadata:
  name: demo-aws-secrets
  namespace: eso61
spec:
  provider:
    aws:
      service: SecretsManager
      region: us-east-1
      auth:
        jwt:
          serviceAccountRef:
            name: eso-demo-reader
            audiences:
              - sts.amazonaws.com
~~~

For this namespaced store keep the reader in eso61. A ClusterSecretStore needs an explicit namespace for namespaced identity references. Limit eligible namespaces, protect namespace labels and review the cloud role shared across consumers.

## 9. ExternalSecret manifest

~~~yaml
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: demo-db-credentials
  namespace: eso61
spec:
  refreshPolicy: Periodic
  refreshInterval: 5m
  secretStoreRef:
    name: demo-aws-secrets
    kind: SecretStore
  target:
    name: demo-db-credentials
    creationPolicy: Owner
    deletionPolicy: Retain
  data:
    - secretKey: password
      remoteRef:
        key: staging/demo-web/db-password
~~~

Store a synthetic single string in Secrets Manager. A JSON document would be copied as a whole unless you select the intended property. The non-optional application reference below requires the password key.

- Periodic refresh requests synchronization every five minutes in this lab. Outages, retries, projection and reload can extend the time to adoption.
- Retain keeps an existing target when the upstream value disappears. Expect a synchronization error. An initial failure leaves no usable target.
- Owner adds an owner reference. Deleting or pruning the ExternalSecret can garbage-collect the Kubernetes Secret despite Retain. Review pruning and application dependencies first.

An environment variable retains the startup value. Normal mounted Secret volumes update eventually and require the process to reopen or reload the content. A subPath mount does not receive automatic updates.

## 10. Application consumption and separation of identity

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-web
  namespace: eso61
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-web
  namespace: eso61
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo-web
  template:
    metadata:
      labels:
        app: demo-web
    spec:
      serviceAccountName: demo-web
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: web
          image: registry.example.internal/demo/web@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          readinessProbe:
            httpGet:
              path: /readyz
              port: 8080
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {cpu: 500m, memory: 512Mi}
          env:
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: demo-db-credentials
                  key: password
          ports:
            - containerPort: 8080
~~~

The digest is synthetic. Supply a verified image with a numeric non-root user, read-only storage support and a non-sensitive /readyz endpoint. Configure the synthetic database connection separately. Verify a fresh authenticated test transaction independently of readiness. This example assumes the application does not need Kubernetes API credentials, so automountServiceAccountToken is disabled. If it needs cloud workload identity, the identity setup may require a projected token or provider-specific injection; review that architecture separately.

**Caution:** environment variables can leak through debug dumps and process inspection. Prefer mounted files and runtime reload when supported, and avoid logging secret values.

## 11. Verify synchronization without printing secrets

Use the observer binding from section 16. Verify the observer context independently. The helper below emits only a boolean. It checks the named objects, Ready conditions, reader, source mapping and refresh age (at most ten minutes) without querying any Kubernetes Secret. Keep shell tracing disabled.

This fixture expects the whole current provider value, a literal five-minute refresh interval and a mutable target without a template. Reject a pinned version, property extraction, alternate credentials or another role in the chain. An equivalent duration written differently also requires review. The check reads ESO objects only and cannot establish which identity the provider actually accepted.

~~~bash
set -eu -o pipefail
read -r -p "Verified observer context: " observer
[[ -n "$observer" && "$observer" == "$(kubectl config current-context)" ]] || exit 1
observe61() {
  kubectl --context "$observer" -n eso61 get "$1" "$2" -o json |
    jq -se --arg name "$2" --arg kind "$3" '
      select(length == 1) | .[0] |
      .apiVersion == "external-secrets.io/v1" and
      .kind == $kind and .metadata.namespace == "eso61" and .metadata.name == $name and
      .metadata.deletionTimestamp == null and
      ([.status.conditions[]? | select(.type == "Ready") | .status] == ["True"]) and
      (if $kind == "ExternalSecret" then
        .spec.secretStoreRef.name == "demo-aws-secrets" and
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
        .spec.data[0].remoteRef.key == "staging/demo-web/db-password" and
        .spec.data[0].sourceRef == null and
        ((now - (.status.refreshTime | fromdateiso8601)) as $age |
          $age >= 0 and $age <= 600)
       else
        .spec.provider.aws.service == "SecretsManager" and
        .spec.provider.aws.region == "us-east-1" and
        .spec.provider.aws.role == null and (.spec.provider.aws.additionalRoles // []) == [] and
        .spec.provider.aws.auth.secretRef == null and
        (.spec.provider.aws.auth.jwt.serviceAccountRef.namespace // .metadata.namespace) == .metadata.namespace and
        .spec.provider.aws.auth.jwt.serviceAccountRef.name == "eso-demo-reader" and
        .spec.provider.aws.auth.jwt.serviceAccountRef.audiences == ["sts.amazonaws.com"]
       end)'
}
observe61 secretstores.external-secrets.io demo-aws-secrets SecretStore
observe61 externalsecrets.external-secrets.io demo-db-credentials ExternalSecret
~~~

This check assumes the IRSA example. Review the full approved configuration, including any provider defaults, independently. It cannot establish the role actually used or prove adoption by a consumer. A previously successful Ready condition can persist during an outage. Compare the refresh timestamp with the last change and verify workload behavior. ESO object reads still return full specifications to the client. Keep inline credentials out of those objects and never archive raw responses, condition messages, events or debug logs. Kubernetes Secret get, list and watch can expose values regardless of output formatting.

## 12. Cloud workload identity comparison

| Platform | Typical identity integration | Key checks |
| --- | --- | --- |
| Amazon EKS | IRSA or EKS Pod Identity | Role trust, association/annotation, IAM scope |
| Azure AKS | Microsoft Entra Workload ID | Federated identity credential, issuer, audience, ServiceAccount annotation |
| Google GKE | Workload Identity Federation for GKE | KSA-to-IAM authorization and principal bindings |

Do not copy an AWS ServiceAccount annotation into AKS or GKE. Each cloud has different trust configuration, token audience and permission syntax.

## 13. Azure Key Vault example (conceptual)

An AKS implementation generally requires:

1. AKS OIDC issuer and workload identity enabled.
2. A Kubernetes ServiceAccount associated with an authorized Azure identity.
3. A federated identity credential matching issuer, subject and audience.
4. Scoped Key Vault secret read permission. For webhook-injected Pod identity, label the consuming Pod template with `azure.workload.identity/use: "true"`. Distinguish this from ESO fetching a token for a referenced ServiceAccount.
5. An ESO SecretStore using a supported Azure Key Vault authentication mode.
6. A test ExternalSecret and non-sensitive status verification.

Verify the exact ESO version and Azure provider fields before applying. Avoid service-principal client secrets where workload identity is available and approved.

## 14. GKE Secret Manager example (conceptual)

A GKE implementation generally requires:

1. Workload Identity Federation for GKE enabled.
2. Namespace/ServiceAccount identity selected.
3. Secret Manager IAM grant scoped to required secrets. Verify whether you grant the workload principal direct access or configure IAM service account impersonation.
4. ESO SecretStore configured for the supported GCP provider auth mode.
5. ExternalSecret reconciliation tested.
6. Audit logs reviewed for access and denied requests.

Use cloud-native short-lived identity instead of static JSON service-account keys whenever possible.

## 15. GitOps and Argo CD security

Recommended order:

~~~text
1. Bootstrap ESO controller and CRDs.
2. Create the namespace and scoped identity bindings.
3. Create the SecretStore and verify readiness.
4. Create ExternalSecret.
5. Wait for Ready condition and target Secret.
6. Deploy application that consumes the Secret.
7. Monitor refresh and rotation.
~~~

An Argo CD sync ordering mechanism can coordinate resources, but it does not by itself guarantee an external provider has populated the target Secret. Use health checks, application startup behavior and explicit readiness gates.

Prevent Argo CD from showing Secret values in logs, diffs or troubleshooting artifacts. Restrict Argo CD repository credentials and project destinations.

## 16. Kubernetes RBAC and namespace isolation

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: release-observer
  namespace: eso61
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: external-secret-observer
  namespace: eso61
rules:
  - apiGroups: ["external-secrets.io"]
    resources: ["externalsecrets"]
    resourceNames: ["demo-db-credentials"]
    verbs: ["get"]
  - apiGroups: ["external-secrets.io"]
    resources: ["secretstores"]
    resourceNames: ["demo-aws-secrets"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: external-secret-observer
  namespace: eso61
subjects:
  - kind: ServiceAccount
    name: release-observer
    namespace: eso61
roleRef:
  kind: Role
  name: external-secret-observer
  apiGroup: rbac.authorization.k8s.io
~~~

Use approved short-lived authentication for release-observer. Check all effective bindings because Kubernetes RBAC grants are additive. Keep application-rollout observations with an authorized operator. Do not grant get/list/watch on Kubernetes Secrets merely to inspect ESO status. Restrict SecretStore creation because a malicious store may redirect credentials or provider access.

## 17. Rotation design

Rotation has multiple clocks:

~~~text
Cloud secret rotation
       |
ESO reconciliation interval
       |
Kubernetes Secret update
       |
Pod volume projection or restart
       |
Application credential reload
       |
Old credential revocation
~~~

A safe dual-credential rotation may require overlap while clients reconnect. Coordinate database users, connection pools, TLS certificates and application restarts. A changed Kubernetes Secret does not guarantee running processes have adopted the new value.

For incident-driven revocation, shorten exposure with emergency controls and measure actual propagation rather than assuming refreshInterval is sufficient.

## 18. Lab A — Controller and CRD readiness

1. Select a disposable staging context.
2. Verify ESO controller, webhook, CRDs and leader health.
3. Confirm namespace isolation.
4. Record controller and CRD versions.
5. Inspect logs for permission errors without exposing values.

**Pass:** ESO is healthy and the target namespace is correctly scoped.

## 19. Lab B — Least-privilege AWS secret access

1. Create a synthetic secret in staging AWS Secrets Manager.
2. Configure an IAM role scoped to that secret only.
3. Bind ESO provider identity through approved IRSA or Pod Identity.
4. Create the SecretStore.
5. Verify SecretStore Ready condition.
6. Verify the allowed mapping in Lab C. In a separate isolated test use a second synthetic object outside the exact grant. Confirm denial using the control-plane audit decision. Do not retrieve credential values interactively.

**Pass:** allowed secret succeeds; unrelated secret access is denied.

## 20. Lab C — ExternalSecret reconciliation

1. Apply the ExternalSecret referencing the synthetic remote key.
2. Wait for Ready status.
3. Confirm Ready using section 11. A fresh Pod starting with the required secretKeyRef supplies indirect evidence that the target and key were present.
4. Deploy a staging workload consuming the Secret.
5. Validate application connectivity without printing the credential.
6. Record only the approved timing and outcome fields.

Run this read in the verified observer session after confirming Ready. Compare UTC timestamps across the trial. This example expects UTC whole seconds and a synchronized clock. It rejects absent, future or older-than-ten-minute timestamps. Adapt the freshness budget to the service objective. A recent sync may still predate a rotation.

~~~bash
kubectl --context "$observer" -n eso61 get externalsecrets.external-secrets.io demo-db-credentials \
  -o json | jq -er '
    .status.refreshTime as $ts |
    (now - ($ts | fromdateiso8601)) as $age |
    select($age >= 0 and $age <= 600) | $ts'
~~~

**Pass:** the application consumes the materialized secret and no secret value appears in logs.

## 21. Lab D — Rotation and application reload

1. Arrange an authorized overlap with the synthetic backend. Updating a provider value alone does not change database credentials. Stop if the backend cannot support the planned overlap.
2. Record provider revision and UTC change time. Wait for a later successful refresh and verify ESO health.
3. For this environment-variable example, change a non-sensitive Pod template annotation in a reviewed GitOps MR to trigger replacement. Use a unique release ID. Never use the credential or its hash as an annotation.
4. Confirm the approved sync and updated Deployment generation before running this check as the platform operator.

~~~bash
k61 -n eso61 rollout status deployment/demo-web --timeout=5m
~~~

5. Verify every replacement Pod can establish a new connection. Use a non-sensitive backend audit identifier to distinguish old and new credentials. Existing pooled connections can mask failed rotation.
6. Revoke the old credential at the backend after successful verification. Confirm rejection through the approved test harness and account for existing sessions. Measure end-to-end elapsed time.

**Pass:** new credentials are adopted within the measured objective, and old credentials are revoked safely.

## 22. Lab E — Missing provider secret

1. In a separate fixture reference a nonexistent synthetic remote key. Distinguish provider NotFound from an IAM denial. Test both initial creation and loss after a successful sync.
2. Observe ExternalSecret status and events.
3. Expect a fresh Pod with an absent required Secret to remain unable to start. With Retain an existing value can persist. Verify alerts and application staleness policy.
4. Repair the remote key reference.
5. Verify reconciliation and recovery.

**Pass:** missing secret is visible, actionable and does not expose credentials.

## 23. Lab F — Cloud IAM denial

1. Use a dedicated disposable role and a denied synthetic mapping. Leave shared policies unchanged.
2. Trigger reconciliation or wait for the normal refresh.
3. Inspect SecretStore/ExternalSecret conditions and operator logs.
4. Restore the approved synthetic mapping without widening permissions.
5. Verify recovery without broadening IAM scope.

**Pass:** IAM denial is detected and recovery is scoped and auditable.

## 24. Lab G — Namespace isolation

1. Create two disposable namespaces with different synthetic secrets.
2. Scope each SecretStore to its intended namespace.
3. Verify applications cannot read the other namespace's Secret.
4. Test Kubernetes RBAC with impersonation where permitted.
5. Verify cloud IAM denies cross-environment secret paths.

Use an authorized impersonation session only. Include the normal ServiceAccount groups. Require an explicit no and exit code 1. Treat authorization review errors as unverified. Confirm the other namespace exists before testing.

~~~bash
k61 get namespace other-staging
for sa in demo-web release-observer; do
  for ns in eso61 other-staging; do
    for operation in get list watch; do
      rc=0
      answer=$(k61 auth can-i "$operation" secrets -n "$ns" \
        --as="system:serviceaccount:eso61:$sa" \
        --as-group=system:serviceaccounts \
        --as-group=system:serviceaccounts:eso61 \
        --as-group=system:authenticated) || rc=$?
      [[ "$rc" == 1 && "$answer" == no ]] || exit 1
    done
  done
done
~~~

Repeat get with each specific `secrets/NAME` in scope because resourceNames grants can escape an unqualified check. Review indirect access through Pod creation, workload edits and token requests separately. An authorization review neither reads a Secret nor proves provider IAM enforcement.

**Pass:** both Kubernetes and cloud-provider boundaries prevent cross-tenant access.

## 25. Lab H — ESO controller outage

1. Confirm application health and last successful synchronization.
2. Simulate reconciliation loss only on a dedicated lab controller with no shared consumers. Record its recovery configuration and account for GitOps self-healing. Use a tabletop if isolation is uncertain.
3. Rotate the synthetic remote secret.
4. Observe that existing Kubernetes Secrets remain but may become stale.
5. Restore the controller.
6. Verify eventual reconciliation and application reload.

**Pass:** operators understand that existing Secrets can remain usable while refresh is unavailable, and can measure stale-credential exposure.

## 26. Lab I — Accidental secret exposure tabletop

Scenario: a developer accidentally commits a plaintext credential to a Git branch.

1. Treat the value as compromised even if the commit is later deleted.
2. Revoke or rotate the exposed credential immediately.
3. Audit provider and application access during the exposure window.
4. Restrict logs, artifacts and repository history access.
5. Follow approved history-rewrite and notification procedures.
6. Add prevention controls and verify the replacement secret works.

**Pass:** the response prioritizes revocation and containment over merely deleting a commit.

## 27. Lab J — GitOps recovery and evidence

1. Break an ExternalSecret reference in a staging GitOps MR.
2. Observe Argo CD desired state and ESO Ready status.
3. Revert the GitOps reference through an approved change.
4. Verify target Secret reconciliation and application health.
5. Archive non-sensitive audit evidence.

**Pass:** recovery restores approved desired state without exposing values.

## 28. Troubleshooting — fourteen scenarios

| # | Symptom | Likely cause | Safe action |
| --- | --- | --- | --- |
| 1 | SecretStore not Ready | Provider auth/network | Check conditions and identity |
| 2 | ExternalSecret not Ready | Missing key or denied access | Verify remote key and scoped IAM |
| 3 | ESO CRD unknown | Controller/CRD not installed | Install approved pinned release |
| 4 | Kubernetes Secret absent | Reconciliation failure | Inspect events and target policy |
| 5 | Secret exists, app still fails | Wrong key/env reference | Validate key names and restart need |
| 6 | Rotated secret not used | Env var loaded at startup | Restart safely or implement reload |
| 7 | AWS AccessDenied | Role trust/IAM/KMS | Correct least-privilege permissions |
| 8 | IRSA works, Pod Identity fails | Missing association/agent | Check selected identity model |
| 9 | AKS federated auth fails | Issuer/subject/audience mismatch | Correct federation and annotations |
| 10 | GKE auth denied | KSA/IAM binding mismatch | Verify Workload Identity grants |
| 11 | Cross-namespace secret exposure | Broad ClusterSecretStore/RBAC | Restrict namespace and provider scope |
| 12 | Argo CD reports Healthy, app fails | Secret readiness not gated | Add workload startup/readiness checks |
| 13 | Secret printed in CI logs | Unsafe debug output | Revoke, redact, audit and prevent |
| 14 | ESO outage causes stale values | Controller unavailable | Restore controller and verify refresh |

## 29. Production runbook — new secret onboarding

**Preflight:** confirm owner, classification, cloud store path, IAM scope, namespace, application consumption method, rotation policy and expiry.

**Configure:** create provider secret through approved workflow, establish workload identity, create SecretStore and ExternalSecret in GitOps.

**Verify:** confirm ESO Ready conditions, target Secret presence and application functionality without revealing secret values.

**Close:** record version, identity binding, audit trail, rotation owner and rollback plan.

## 30. Production runbook — failed secret synchronization

1. Declare impact and identify affected namespace/application.
2. Inspect ExternalSecret and SecretStore status, events and ESO controller health.
3. Check cloud provider auth, secret existence, version and network reachability.
4. Determine whether a previously materialized Secret is still valid.
5. Restore least-privilege access or correct GitOps references.
6. Restart applications only if required for updated credential consumption.
7. Validate application health and audit the recovery.
8. Preserve redacted evidence; do not print secret values.

## 31. Production runbook — credential compromise

1. Contain exposure and notify security incident owner.
2. Revoke or rotate affected provider credential immediately.
3. Audit secret-manager access, CI logs, repository and workload activity.
4. Identify dependent applications and execute controlled reloads.
5. Remove exposed copies from accessible artifacts using approved procedures.
6. Verify old credential rejection and new credential functionality.
7. Document timeline, blast radius, root cause and preventive controls.

**Never assume deleting a Git commit eliminates an exposed credential.**

## 32. Production runbook — ESO controller outage

1. Assess application availability and freshness of materialized Secrets.
2. Inspect ESO controller, webhook, leader election, events and permissions.
3. Prepare for immediate reconciliation across all watched namespaces and verify provider access before restoring the pinned controller.
4. Verify a non-production mapping first when controller scope permits isolation.
5. Confirm reconciliation resumes and rotation lag is acceptable.
6. Monitor downstream application credential reload.
7. Document RTO, stale-secret exposure and remediation.

## 33. Evidence template

~~~text
Change / incident ID:
Cluster and namespace:
SecretStore / ExternalSecret names:
External provider and non-sensitive secret path:
Workload identity model and role:
IAM permission review:
GitOps MR, commit and approvers:
ESO controller/CRD version:
Last successful sync:
Rotation start and completion:
Application reload/restart:
Observed application health:
Unauthorized access test:
Credential revocation evidence:
Incident and recovery duration:
Evidence archive location:
Owner and next rotation date:
~~~

Do not archive plaintext credentials, Secret YAML with data, tokens, or unredacted provider responses.

## 34. Acceptance criteria

- [ ] No plaintext credentials committed to Git.
- [ ] Kubernetes Secret base64 encoding is not treated as encryption.
- [ ] ESO controller and CRDs are version-validated.
- [ ] Namespace-scoped SecretStore and ExternalSecret work.
- [ ] Cloud workload identity uses least privilege.
- [ ] Cross-namespace/provider secret access is denied.
- [ ] Application identity and ESO provider identity are separated.
- [ ] Secret synchronization and refresh are observable.
- [ ] Rotation and application reload are measured.
- [ ] Missing secret and IAM denial fail safely.
- [ ] Controller outage and stale-secret behavior are tested.
- [ ] Compromised credential response includes immediate revocation.
- [ ] Ten labs have documented pass/fail evidence.
- [ ] Production runbooks and owners are approved.

## 35. Knowledge check

1. Why is base64-encoded Kubernetes Secret data not secure for Git?
2. How does ESO differ from Secrets Store CSI Driver?
3. When should a SecretStore be preferred over a ClusterSecretStore?
4. What distinguishes IRSA from EKS Pod Identity?
5. Why might an application continue using an old secret after ESO refresh?
6. What happens to materialized Secrets when ESO is unavailable?
7. Why must provider IAM and Kubernetes RBAC both be reviewed?
8. What is the first action after accidental credential disclosure?
9. Why is a healthy Argo CD Application insufficient proof of secret readiness?
10. How should secret rotation be audited without exposing values?

### Answer key

1. Base64 is reversible encoding. Anyone with the file can recover the value.
2. ESO materializes Kubernetes Secrets. CSI can mount provider data without synchronizing a Kubernetes Secret.
3. Prefer a namespace store for a single tenant. Verify provider permissions independently.
4. IRSA uses an OIDC trust and a ServiceAccount token. Pod Identity uses an EKS association and agent for the controller Pod.
5. Environment variables remain unchanged until replacement. Mounted files require projection and application reload.
6. Existing Secrets can persist while new values stop arriving.
7. IAM governs provider access. Kubernetes permissions govern who can configure delivery or use the result.
8. Contain the incident and revoke or rotate the exposed credential promptly.
9. Git convergence alone cannot prove a current provider read or a successful application login.
10. Record approved version IDs, timestamps, fresh connection results and revocation evidence without credential values.

## 36. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [ESO AWS access and Pod Identity](https://external-secrets.io/latest/provider/aws-access/)
- [ESO ownership and deletion policies](https://external-secrets.io/latest/guides/ownership-deletion-policy/)
- [AWS GetSecretValue permissions](https://docs.aws.amazon.com/secretsmanager/latest/apireference/API_GetSecretValue.html)
- [IRSA trust conditions](https://docs.aws.amazon.com/eks/latest/userguide/associate-service-account-role.html)
- [Kubernetes Secret handling](https://kubernetes.io/docs/concepts/security/secrets-good-practices/)

- [External Secrets Operator Documentation](https://external-secrets.io/latest/)
- [External Secrets Operator API](https://external-secrets.io/latest/api/externalsecret/)
- [AWS EKS IAM Roles for Service Accounts](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)
- [AWS EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [Microsoft Entra Workload ID for AKS](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Argo CD Sync Phases and Waves](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-waves/)

---

[← Previous · 060](../12-progressive-delivery-advanced-deployment-strategies/060-enterprise-progressive-delivery-automated-recovery-capstone.md) · [GitOps index](../README.md) · [Next · 062 →](062-sops-sealed-secrets-encryption-key-lifecycle-gitops.md)
