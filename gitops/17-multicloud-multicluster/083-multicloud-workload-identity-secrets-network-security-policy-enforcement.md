# Chapter 083 — Multi-Cloud Workload Identity, Secrets, Network Security and Policy Enforcement

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 17:** Multi-Cloud and Multi-Cluster GitOps  
**Chapter:** 083 / 100  
**Audience:** SREs, Platform Engineers, Cloud Security Engineers, DevSecOps and Incident Commanders

> **Safety:** Use isolated EKS, AKS and GKE staging clusters, synthetic secrets, temporary identities and approved budgets. Do not revoke live identities, rotate production secrets, alter shared network routes or enable untested deny-all policies. Enforce controls only after positive and negative tests and a documented rollback path.

## 1. Learning objectives

1. Compare EKS Pod Identity/IRSA, Microsoft Entra Workload ID and Workload Identity Federation for GKE.
2. Configure scoped trust without long-lived cloud credentials.
3. Separate cloud IAM, Kubernetes RBAC, admission and network enforcement.
4. Integrate AWS Secrets Manager, Azure Key Vault and Google Secret Manager.
5. Design secret rotation, reload, audit and break-glass workflows.
6. Enforce Kubernetes NetworkPolicy with verified provider-specific dataplanes.
7. Apply Pod Security Admission, image trust and policy-as-code.
8. Secure GitLab OIDC federation and Argo CD AppProjects.
9. Audit identity and policy failures across providers.
10. Run safe multi-cloud security incident recovery.

## 2. Security architecture

~~~text
Protected GitLab MR / OIDC
            |
      signed artifact digest
            |
       Argo CD AppProjects
            |
   per-cluster RBAC + admission
       /        |        \
      EKS      AKS       GKE
       |        |         |
 Pod Identity  Entra    GKE WIF
    / IRSA   Workload ID
       |        |         |
 AWS Secrets Azure Key  Google Secret
  Manager     Vault       Manager
       \        |         /
         scoped workload APIs
                  |
      NetworkPolicy + ingress
                  |
        cloud audit + SRE alerts
~~~

The same security *intent* should apply to every provider, but IAM principals, network enforcement, CSI drivers, audit categories and controller annotations are provider-specific.

## 3. Trust boundaries

Define separate roles for human operators, GitLab CI, Argo CD controllers, node identities, Kubernetes ServiceAccounts and applications. A role that builds images should not automatically administer clusters or read production secrets.

Record who may create service accounts, bind cloud identities, edit admission policies, mutate cluster registrations, approve GitOps changes and invoke break-glass.

## 4. Provider identity comparison

| Provider | Recommended workload mechanism | Trust detail |
| --- | --- | --- |
| Amazon EKS | EKS Pod Identity or IRSA | IAM role association or OIDC trust for KSA |
| Azure AKS | Microsoft Entra Workload ID | Federated identity credential subject/audience |
| Google GKE | Workload Identity Federation for GKE | Workload principal or IAM service account impersonation |

Select the supported mechanism for each cluster version and operating model. Do not assume the same Kubernetes annotation or token audience works across providers.

Use one disposable namespace per cluster and one identity mechanism per fixture. KSA means Kubernetes ServiceAccount. Precreate demo-staging and verify the account or subscription, project, region, cluster API and namespace UID against the approved inventory. Use a dedicated kubeconfig and explicit context. Do not apply all provider examples to one cluster.

For each test record the actual caller, operation, resource ID, timestamp and outcome without exposing credentials or response bodies. Start with a successful synthetic read. Then repeat from an unrelated identity and test a forbidden action on an expendable resource. Distinguish an authenticated authorization denial from failed token exchange, missing credentials, DNS failure or timeout. If the unrelated KSA cannot acquire credentials, record that separately and repeat with a valid identity lacking resource access. Never treat an unexpected fallback to node credentials as success.

## 5. EKS IRSA

IRSA maps a Kubernetes ServiceAccount to an IAM role using an OIDC trust policy. The role trust must match the cluster's OIDC issuer and exact namespace/service account subject.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-reader
  namespace: demo-staging
  annotations:
    eks.amazonaws.com/role-arn: arn:aws:iam::ACCOUNT_ID:role/demo-staging-reader
~~~

Replace ACCOUNT_ID and register the cluster issuer as an IAM OIDC provider. For this standard AWS example, allow sts:AssumeRoleWithWebIdentity for that provider only. Use exact StringEquals conditions on the issuer host/path suffixed with :aud and :sub. Require sts.amazonaws.com and system:serviceaccount:demo-staging:demo-reader respectively. Grant secretsmanager:GetSecretValue only on the synthetic secret ARN. Check key permissions for a customer-managed KMS key. Use a web-identity-aware SDK and restrict access to node instance metadata.

## 6. EKS Pod Identity

EKS Pod Identity uses supported Pod Identity associations and agent components to deliver credentials for associated Pods. It has different prerequisites and trust configuration from IRSA.

Use [jq slurp mode](https://jqlang.org/manual/) to reject empty or combined responses. The minified kubeconfig must contain one context linked to one named user and one cluster. This checks local references only. Verify the authenticated principal separately.

~~~bash
set -euo pipefail
: "${AWS_REGION:?}" "${EXPECTED_ACCOUNT:?}" "${EXPECTED_CLUSTER_ARN:?}"
set +x
: "${EXPECTED_CALLER_ARN:?}" "${EXPECTED_ROLE_ARN:?}"
aws sts get-caller-identity --region "$AWS_REGION" --output json |
  jq -se --arg id "$EXPECTED_ACCOUNT" --arg caller "$EXPECTED_CALLER_ARN" 'if length != 1 then error("expected one response") else .[0] end |
    .Account == $id and .Arn == $caller' >/dev/null
cluster=$(aws eks describe-cluster --name eks-staging --region "$AWS_REGION" \
  --query cluster.arn --output text)
[[ "$cluster" == "$EXPECTED_CLUSTER_ARN" ]]
association=$(aws eks list-pod-identity-associations --cluster-name eks-staging \
  --region "$AWS_REGION" --namespace demo-staging --service-account demo-reader --output json |
  jq -ser 'if length != 1 then error("expected one response") else .[0] end | .associations |
    select(type == "array" and length == 1) | .[0] |
    select(.clusterName == "eks-staging" and .namespace == "demo-staging" and
      .serviceAccount == "demo-reader") | .associationId | strings | select(length > 0)')
aws eks describe-pod-identity-association --cluster-name eks-staging \
  --association-id "$association" --region "$AWS_REGION" --output json |
  jq -se --arg id "$association" --arg role "$EXPECTED_ROLE_ARN" 'if length != 1 then error("expected one response") else .[0] end |
    .association | .associationId == $id and .clusterName == "eks-staging" and
    .namespace == "demo-staging" and .serviceAccount == "demo-reader" and
    .roleArn == $role and .targetRoleArn == null' >/dev/null
~~~

Use Bash, jq and a trusted AWS CLI profile. Supply the approved operator session ARN and the separate workload role ARN from independent inventory. This single-account example rejects chained target roles. An association match still requires a workload-level access test. An empty list is not proof of registration. Use a fresh KSA without the IRSA annotation. The association links the cluster, namespace and KSA to a role in the cluster account. Its trust permits pods.eks.amazonaws.com to use sts:AssumeRole and sts:TagSession. Constrain trust to the approved workload using supported conditions. Confirm agent availability on eligible nodes, supported SDK container credentials, EKS Auth reachability and egress to the secret service. Remove higher-priority credential sources and allow for association propagation.

## 7. AKS Microsoft Entra Workload ID

AKS Workload ID uses OIDC federation and a Microsoft Entra federated identity credential. The subject typically identifies the namespace and Kubernetes ServiceAccount.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-reader
  namespace: demo-staging
  annotations:
    azure.workload.identity/client-id: "REPLACE_WITH_CLIENT_ID"
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-reader
  namespace: demo-staging
spec:
  replicas: 1
  selector:
    matchLabels: {app: demo-reader}
  template:
    metadata:
      labels:
        app: demo-reader
        azure.workload.identity/use: "true"
    spec:
      serviceAccountName: demo-reader
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: app
          image: REGISTRY/demo@sha256:REPLACE_WITH_REAL_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
~~~

Use a verified digest for a Linux image with a numeric non-root user and a supported Azure Identity SDK. Replace the client ID with that of the approved identity. Enable the AKS OIDC issuer and Workload ID. Match the exact issuer URL including its trailing slash, subject system:serviceaccount:demo-staging:demo-reader and audience api://AzureADTokenExchange for this Azure public cloud example. Verify the webhook mutates a newly created labeled Pod. Grant a data-plane secret read role such as Key Vault Secrets User on a dedicated synthetic vault using Azure RBAC. Check firewall and private DNS separately.

## 8. GKE Workload Identity Federation

GKE workload principals can access supported Google Cloud resources directly through IAM, or impersonate a dedicated IAM service account using a scoped binding and KSA annotation.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-reader
  namespace: demo-staging
  annotations:
    iam.gke.io/gcp-service-account: demo-reader@PROJECT_ID.iam.gserviceaccount.com
~~~

Choose one method for Lab E.

- For direct access omit the annotation. Grant roles/secretmanager.secretAccessor on the one test secret to the principal below. Use the cluster project's number and workload pool ID even when the secret resides elsewhere.
- For impersonation replace PROJECT_ID with the IAM service account project. On that account grant roles/iam.workloadIdentityUser to `serviceAccount:CLUSTER_PROJECT_ID.svc.id.goog[demo-staging/demo-reader]`. Annotate the KSA as shown and give the IAM service account the scoped secret grant.

~~~text
principal://iam.googleapis.com/projects/CLUSTER_PROJECT_NUMBER/locations/global/workloadIdentityPools/CLUSTER_PROJECT_ID.svc.id.goog/subject/ns/demo-staging/sa/demo-reader
~~~

On Standard verify the workload pool and schedule on a node pool with the GKE metadata server enabled. Identical namespace and KSA names in clusters sharing a pool can represent the same principal. Use separate trust domains or supported cluster conditions and verify cross-cluster denial.

## 9. Identity contract

Every workload identity must declare:

~~~yaml
workload:
  name: demo-reader
  namespace: demo-staging
  cluster: eks-staging
  provider: aws
  serviceAccount: demo-reader
  mechanism: irsa
  role: demo-staging-reader
  subject: system:serviceaccount:demo-staging:demo-reader
  cloudResource: synthetic-secret
  permissions: [read]
  rotationOwner: platform-security
  expiresReview: quarterly
~~~

This is governance metadata, not an API object. Validate cluster, namespace, service account, role, trust subject and approved cloud resources before provisioning.

## 10. Least-privilege Kubernetes RBAC

~~~yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: app-observer
  namespace: demo-staging
rules:
  - apiGroups: [""]
    resources: ["pods", "services", "events"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: app-observer
  namespace: demo-staging
subjects:
  - kind: ServiceAccount
    name: demo-operator
    namespace: demo-staging
roleRef:
  kind: Role
  name: app-observer
  apiGroup: rbac.authorization.k8s.io
~~~

Create the demo-operator KSA separately. This Role grants nine read combinations in the core API group. It omits pods/log, pods/exec, Secrets and events.k8s.io. Other bindings and provider authorizers can still grant access. Treat Pod specifications and events as potentially sensitive. Restrict who may create Pods or change their service accounts and volume sources, since workload creation can expose namespace credentials indirectly.

## 11. Secret backends

| Provider | Service | Key consideration |
| --- | --- | --- |
| AWS | Secrets Manager | IAM resource policy, KMS and rotation |
| Azure | Key Vault | Azure RBAC/access model, network ACL and private endpoint |
| Google Cloud | Secret Manager | IAM resource scope, audit and rotation |

Choose approved CSI or external-secret integration and confirm driver/API versions. Secrets synced into Kubernetes Secrets inherit etcd, RBAC and backup risks.

## 12. CSI and External Secrets

Secrets Store CSI Driver, cloud-specific CSI providers and External Secrets Operator can solve different use cases. A mounted secret is not automatically reloaded by the application; a synced Kubernetes Secret is not automatically updated in every container process.

Identify the actual cloud caller and network path for each integration. A CSI provider may fetch through node components, and an external secret controller may use its own identity. Application egress tests alone cannot establish either path. Restrict who can create secret references and which external stores and keys are accessible.

Verify the installed rotation feature and polling interval. Fixed version references require explicit changes. Avoid subPath for mounts that must refresh. Reopen or watch the mounted file and verify that the process reads the new version. Recreate Pods consuming Secret values through environment variables. Measure provider publication, mount refresh and application adoption separately with nonsecret markers.

## 13. Secret rotation contract

~~~text
Create new secret version
        |
Validate access for approved workload
        |
Stage workload reload
        |
Promote active version
        |
Verify positive/negative calls
        |
Revoke old version after grace period
        |
Audit and close change
~~~

This sequence assumes staged versions. A latest reference may expose a new version immediately. Test with a separate canary reference first. Confirm old credentials are rejected by the consuming service after cutover. Disabling a stored version cannot invalidate a credential already copied elsewhere. Never restore a compromised value.

## 14. GitLab OIDC federation

Configure provider-specific federation from protected GitLab jobs with exact issuer, audience, subject and branch/environment conditions.

~~~text
GitLab protected pipeline
   |
short-lived OIDC token
   |
AWS / Azure / Google identity federation
   |
scoped registry or IaC permissions
~~~

Request a job-specific GitLab ID token using id_tokens and an audience configured at the intended provider. For a default subject, match the exact project and ref, for example `project_path:platform/demo:ref_type:branch:ref:main`. Verify actual claims and use only condition keys the provider supports. Enforce protected refs, runner isolation and environment approvals in GitLab as well. Never print tokens. A skipped job tests scheduling only. Verify the federation decision separately in a disposable trust domain.

Avoid cloud access keys, Azure client secrets and Google service account JSON keys in CI. Prevent untrusted merge requests from obtaining production identities.

## 15. Argo CD AppProject restrictions

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: security-demo-apps
  namespace: argocd
spec:
  sourceRepos:
    - https://gitlab.example.com/platform/gitops-apps.git
  destinations:
    - namespace: demo-staging
      server: https://eks-staging.example.invalid
    - namespace: demo-staging
      server: https://aks-staging.example.invalid
    - namespace: demo-staging
      server: https://gke-staging.example.invalid
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - group: apps
      kind: Deployment
    - group: ""
      kind: Service
~~~

Use a separate approved application and substitute exact registered server URLs. The platform team provisions KSAs, Roles, bindings and network policies independently. Do not widen the application project to bootstrap these controls. Review effective project destinations and restrict cluster Secret edits. Enforce namespace, allowed service accounts, volume sources and Service exposure through admission and destination permissions.

## 16. NetworkPolicy semantics

NetworkPolicy requires a capable, enabled network implementation. Standard Kubernetes NetworkPolicy defines Pod ingress/egress behavior but does not itself provide universal DNS FQDN rules or cloud firewall enforcement.

~~~yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: api-ingress
  namespace: demo-staging
spec:
  podSelector:
    matchLabels: {app: api}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels: {app: frontend}
      ports:
        - protocol: TCP
          port: 8080
~~~

This policy selects demo-staging API Pods only. Its peer selector admits frontend Pods in that same namespace on TCP destination port 8080. A frontend label is not authenticated identity. Restrict who can assign it. For ordinary Pod traffic, policies combine additively within a direction. Any matching allow suffices for that direction, and both source egress and destination ingress must permit a connection. Existing allow rules can invalidate a negative test. Use fresh connections and account for node traffic and address translation.

For Lab K isolate just a disposable, non-hostNetwork client. Prepare the rollback and reviewed allow rules first. Confirm no other egress policy already permits the test traffic.

~~~yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: isolate-egress-probe
  namespace: demo-staging
spec:
  podSelector:
    matchLabels: {app: egress-probe}
  policyTypes: [Egress]
  egress: []
~~~

Inventory actual resolver paths including TCP and UDP DNS, identity endpoints, metadata proxies and secret APIs. Restore only required flows using supported controls. Standard NetworkPolicy cannot express a DNS hostname allowlist. Verify effective destination addresses and ports on each dataplane.

## 17. Provider dataplane considerations

EKS network policy depends on installed CNI/policy engine and supported configuration. AKS uses supported Azure/Cilium network policy modes depending on cluster setup. GKE Dataplane V2 has provider-specific behavior.

Never copy a provider-specific Cilium, Calico or cloud firewall policy blindly across clouds. Standardize security objectives and verify enforcement locally.

## 18. Cloud network boundaries

Design VPC/VNet subnets, private endpoints, NAT, firewall, ingress and DNS independently. Avoid broad public API exposure for GitOps convenience.

Secrets Manager, Key Vault and Secret Manager endpoints may need explicit private networking, DNS or egress allowance. Diagnose network failure separately from IAM denial.

## 19. Pod Security Admission

Preview label changes on an isolated namespace with a verified context. Use a supported policy version such as v1.32 on a matching lab cluster. Run the following as a Bash script. It sends a server-side dry run only.

Use jq and supply EXPECTED_SERVER from independent inventory. Match the full HTTPS URL including any explicit port. This example rejects TLS name and proxy overrides. Verify the CA and credentials independently before use.

~~~bash
set -euo pipefail
: "${KUBECONFIG:?}" "${LAB_CONTEXT:?}" "${EXPECTED_NS_UID:?}" "${PSA_VERSION:?}"
[[ "$PSA_VERSION" =~ ^v1\.[0-9]+$ ]]
k=(kubectl --kubeconfig "$KUBECONFIG" --context "$LAB_CONTEXT")
: "${EXPECTED_SERVER:?}"
[[ "$EXPECTED_SERVER" == https://* ]]
"${k[@]}" config view --minify -o json |
  jq -se --arg server "$EXPECTED_SERVER" --arg context "$LAB_CONTEXT" 'if length != 1 then error("expected one response") else .[0] end |
    ."current-context" == $context and (.clusters | length) == 1 and
    (.contexts | length) == 1 and .contexts[0].name == $context and
    (.users | length) == 1 and (.users[0].name | type == "string" and length > 0) and
    .contexts[0].context.user == .users[0].name and
    .contexts[0].context.cluster == .clusters[0].name and
    (.clusters[0].cluster | .server == $server and
      .["insecure-skip-tls-verify"] != true and
      .["tls-server-name"] == null and .["proxy-url"] == null)' >/dev/null
ns_uid=$("${k[@]}" get namespace demo-staging -o jsonpath='{.metadata.uid}')
[[ "$ns_uid" == "$EXPECTED_NS_UID" ]]
"${k[@]}" label namespace demo-staging \
  pod-security.kubernetes.io/warn=restricted \
  pod-security.kubernetes.io/warn-version="$PSA_VERSION" \
  pod-security.kubernetes.io/audit=restricted \
  pod-security.kubernetes.io/audit-version="$PSA_VERSION" \
  --dry-run=server --overwrite -o name
~~~

Record the original labels including absent keys. Apply reviewed labels through the platform owner for Lab L. Warn and audit alone do not block admission. Check exemptions and effective defaults. Test actual Pod requests with server-side dry run, since enforce applies to Pods and a Deployment may be accepted while its Pods are rejected. Existing Pods are not evicted by relabeling. Check all containers, including injected and init containers.

## 20. Image provenance and admission

Build once, generate SBOM, sign immutable digest and enforce policy with supported admission tooling. AWS, Azure and Google may offer different native enforcement capabilities; use tested controls and documented exceptions.

Verify the expected signer or issuer and subject, repository, digest and required attestations in enforcing mode. Test an otherwise compliant unsigned digest and a signed positive control. A registry pull failure cannot prove rejection at admission.

## 21. Policy-as-code contract

Common policy requirements should include restricted privilege, trusted registries, signed digests, scoped ServiceAccounts, namespace quotas, network isolation, secret delivery rules and protected storage.

Use Kyverno, Gatekeeper/Policy Controller or approved alternatives according to installed platform. Test deny, audit and exceptions before enforcing.

## 22. Cross-cloud audit strategy

Collect AWS CloudTrail and EKS audit logs, Azure Activity/diagnostic logs and AKS audit logs, and Google Cloud Audit Logs and GKE audit logs. Distinguish cloud control-plane actions from Kubernetes API actions.

Trace a synthetic read in Secrets Manager through CloudTrail, Key Vault through diagnostic AuditEvent logs and Google Secret Manager through Data Access logs for AccessSecretVersion. Verify collection and permissions before the drill. A direct cloud SDK call need not create a Kubernetes audit event. Generate a separate Kubernetes authorization test and correlate timestamps and identities. Confirm redaction at the source.

Normalize fields for cluster ID, provider, environment, principal, resource, action, result, timestamp and change ID. Respect residency and retention requirements.

## 23. Observability and alerts

Monitor identity token failures, 403/AccessDenied, secret CSI mount errors, secret rotation lag, policy denials, network drops, registry pull failures, Argo CD sync errors and unusual privilege grants.

Use synthetic authorized/unauthorized tests to validate alert coverage. Avoid logging credentials or secret values.

## 24. Incident response and break-glass

Emergency access must be time-limited, approved, audited and revoked after recovery. Separate IAM lockout, Kubernetes RBAC denial, network outage and admission rejection during triage.

Do not grant cluster-admin or broad cloud Owner roles as a default workaround.

## 25. Multi-cloud threat model

| Threat | Prevention | Detection | Recovery |
| --- | --- | --- | --- |
| Stolen static credential | Federation, no keys | IAM audit | Disable credential and rotate |
| Namespace privilege escalation | RBAC, admission | Kubernetes audit | Remove binding |
| Secret exfiltration | Scoped IAM, private egress | Secret access audit | Rotate/revoke |
| Lateral movement | NetworkPolicy | Flow logs/policy events | Isolate workload |
| Untrusted image | Signature admission | Admission logs | Revert digest |
| GitOps privilege escalation | Protected MRs, AppProjects | Audit and diff | Restore policy |
| Cross-cloud blast radius | Per-cluster identities | Fleet telemetry | Revoke scoped access |

## 26. Lab A — Security baseline

1. Inventory EKS, AKS and GKE staging clusters.
2. Record identity mechanism and Kubernetes RBAC.
3. Inspect secret drivers, admission and network policy.
4. Review cloud audit coverage.
5. Verify no production context is active.
6. Archive redacted baseline.

**Pass:** security posture is documented.

## 27. Lab B — EKS IRSA

1. Create synthetic KSA and scoped IAM role.
2. Configure exact OIDC trust.
3. Deploy synthetic reader.
4. Verify allowed Secrets Manager read.
5. Verify denied write and wrong KSA.
6. Remove the temporary IRSA annotation, role trust and grants. Verify renewal fails and check outstanding session expiry.

**Pass:** IRSA works without static AWS keys.

## 28. Lab C — EKS Pod Identity

1. Confirm supported cluster and agent.
2. Create scoped Pod Identity association.
3. Deploy a fresh supported SDK workload without IRSA or static credentials.
4. Verify allowed synthetic API read.
5. Verify unrelated KSA denial.
6. Remove association.

**Pass:** association trust is explicit.

## 29. Lab D — AKS Workload ID

1. Verify AKS OIDC issuer and workload identity support.
2. Create Entra federated identity credential.
3. Annotate KSA and label Pod.
4. Grant scoped Key Vault access.
5. Verify allowed read and denied write.
6. Revoke test federation.

**Pass:** AKS identity uses short-lived tokens.

## 30. Lab E — GKE WIF

1. Inspect GKE workload pool and node support.
2. Create synthetic KSA.
3. Use the unannotated direct principal from Section 8 for scoped read access.
4. Verify authorized Google Secret Manager access.
5. Verify denial for an unrelated KSA and check same-name access from a second cluster sharing the pool if applicable.
6. Remove IAM binding.

**Pass:** GKE workload trust is scoped.

## 31. Lab F — Secret CSI mounting

1. Verify supported driver and provider.
2. Create synthetic secret.
3. Mount in disposable Pod.
4. Verify filesystem permissions.
5. Deny unrelated workload access.
6. Remove disposable mount.

**Pass:** only intended workload sees secret.

## 32. Lab G — Secret rotation

1. Create synthetic secret version.
2. Read from approved workload.
3. Rotate to new version.
4. Measure process adoption using a nonsecret version marker. Exercise rollback with a still-valid test version.
5. Verify old version retirement safely.
6. Check audit logs for secret exposure.

**Pass:** rotation and rollback are documented.

## 33. Lab H — GitLab federation

1. Configure protected GitLab OIDC job.
2. Federate to scoped cloud role.
3. Perform permitted registry operation.
4. Attempt unprotected branch access.
5. Verify denial.
6. Remove test grants.

**Pass:** CI has no persistent cloud key.

## 34. Lab I — Kubernetes RBAC

1. Create namespace observer Role.
2. Bind synthetic operator KSA.
3. Verify Pod list allowed.
4. Check denial of get, list and watch on Secrets using authorization reviews as the test KSA. Never list actual Secrets.
5. Check denial of namespace creation and sibling namespace Pod reads with authorization reviews.
6. Revoke binding.

**Pass:** Kubernetes permissions are least-privileged.

## 35. Lab J — NetworkPolicy positive/negative

1. Verify provider network policy enforcement.
2. Verify successful TCP/8080 requests from frontend, unrelated client and a frontend in a different namespace before isolation.
3. Apply ingress policy.
4. Verify frontend success.
5. Repeat both negative paths with new connections and correlate drops with policy evidence. Retest the allowed control.
6. Restore baseline.

**Pass:** isolation is actually enforced.

## 36. Lab K — Egress and secret endpoint

1. Baseline successful direct SDK and unrelated endpoint calls from the dedicated probe, then apply the Section 16 egress policy.
2. Identify which flow fails using DNS, connection and policy evidence. A timeout alone is inconclusive.
3. Allow only reviewed resolver, credential and secret service paths. Verify with fresh credentials.
4. Verify authorized access.
5. Verify unrelated egress remains denied.
6. Revert test policy.

**Pass:** identity access and network egress are independently controlled.

## 37. Lab L — Pod Security Admission

1. Enable restricted warn/audit labels.
2. Check a compliant Linux Pod using Section 7 security settings and a trusted image.
3. Submit a server-side Pod dry run with one isolated violation such as allowPrivilegeEscalation set to true.
4. Review admission warnings.
5. Apply enforce=restricted and matching enforce-version under the pod-security.kubernetes.io prefix in the disposable namespace.
6. Repeat both Pod dry runs. Require the specific admission denial and positive control, then restore original labels.

**Pass:** Pod security is enforced without platform disruption.

## 38. Lab M — Image trust policy

1. Build synthetic image and sign digest.
2. Configure supported admission policy.
3. Deploy trusted digest.
4. Request server-side dry-run admission for an unsigned synthetic digest. If unsupported, mark the test pending.
5. Verify denial.
6. Record policy and attestation evidence.

**Pass:** trust policy prevents unauthorized deployment.

## 39. Lab N — Cross-cloud audit and alerts

1. Generate approved IAM access event in each provider.
2. Generate denied secret access event.
3. Generate a separate Kubernetes API event and locate both audit streams.
4. Normalize cluster/provider/principal metadata.
5. Trigger synthetic security alert.
6. Verify incident routing.

**Pass:** security events are attributable.

## 40. Lab O — Security incident capstone

1. Simulate wrong workload identity binding in one staging cluster.
2. Simulate separate network policy denial.
3. Correlate IAM, audit, Kubernetes events and Argo CD.
4. Restore scoped trust and reviewed policy.
5. Verify positive and negative tests.
6. Produce incident RCA and prevention actions.

**Pass:** recovery does not widen privileges.

## 41. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | EKS IRSA AccessDenied | Wrong OIDC subject/trust | Repair exact trust |
| 2 | EKS Pod Identity unavailable | Agent/association | Inspect prerequisites |
| 3 | AKS token exchange fails | Issuer/audience/subject | Correct federation |
| 4 | AKS Key Vault 403 | Azure RBAC/network | Restore scoped access |
| 5 | GKE WIF denied | Principal/pool/IAM | Repair binding |
| 6 | GKE impersonation denied | Missing KSA binding | Correct trust |
| 7 | CSI secret mount fails | Driver/permissions | Inspect CSI |
| 8 | Secret rotation stale | App reload/cache | Repair refresh |
| 9 | GitLab OIDC denied | Claim restriction | Verify protected job |
| 10 | Kubernetes API Forbidden | Authorization or admission | Identify the denying control before changing permissions |
| 11 | NetworkPolicy ignored | Enforcement unavailable | Verify dataplane |
| 12 | DNS fails after default-deny | Missing egress rule | Allow DNS narrowly |
| 13 | Secret API timeout | Private endpoint/egress | Repair network |
| 14 | Pod rejected | Pod Security Admission | Make workload compliant |
| 15 | Signed image rejected | Signature/policy mismatch | Verify attestation |
| 16 | Argo CD sync denied | AppProject/admission | Review scope |
| 17 | Missing audit events | Log configuration | Restore collection |
| 18 | Unauthorized access persists | Stale trust/credential | Revoke and verify |

## 42. Runbook — cloud workload identity failure

1. Identify cluster, namespace, KSA and cloud resource.
2. Determine IRSA/Pod Identity, Entra Workload ID or GKE WIF.
3. Check issuer, audience and subject for OIDC or the EKS association, agent and role trust for Pod Identity.
4. Verify scoped IAM permission and SDK support.
5. Restore correct binding without static keys.
6. Test allowed and denied calls.
7. Preserve audit evidence.

## 43. Runbook — secret delivery outage

1. Identify provider secret, version and consuming workload.
2. Inspect CSI/external-secret controller and events.
3. Separate IAM denial from private network failure.
4. Restore scoped access or a verified uncompromised version and check downstream credential validity.
5. Validate application reload and data safety.
6. Check audit logs for leakage.
7. Document rotation corrective actions.

## 44. Runbook — network isolation incident

1. Identify affected Pods and namespaces.
2. Confirm active dataplane and policy enforcement.
3. Inspect ingress/egress rules and DNS allowances.
4. Test allowed and denied paths.
5. Restore reviewed policy, not broad allow-all.
6. Validate application SLO.
7. Record RCA.

## 45. Runbook — admission or image trust failure

1. Identify image digest, policy and rejection reason.
2. Verify signature, issuer and artifact provenance.
3. Review Pod security and admission webhook status.
4. Restore approved compliant artifact or policy.
5. Confirm untrusted image remains denied.
6. Verify application health.
7. Archive evidence.

## 46. Runbook — cross-cloud credential compromise

1. Declare security incident and identify impacted principals.
2. Suspend affected GitLab jobs and Argo CD promotions.
3. Block new issuance, disable exposed keys and revoke sessions where supported. Contain remaining access at the resource or network boundary until outstanding credentials expire.
4. Rotate affected secrets/credentials using approved procedure.
5. Audit AWS, Azure and Google access independently.
6. Verify both old-session denial and failed renewal. Restore scoped access with fresh positive and negative tests.
7. Document blast radius and containment timeline.

## 47. Evidence template

~~~text
Incident/change ID:
Provider, cluster, namespace and KSA:
Cloud identity mechanism and exact trust:
Cloud resource and scoped permission:
Secret backend, version and rotation owner:
CSI/external-secret driver and status:
Kubernetes RBAC and AppProject:
NetworkPolicy engine and test results:
Pod security and image trust policy:
GitLab OIDC job and protected ref:
AWS/Azure/Google audit event IDs:
Positive/negative tests and SLO:
Approval, rollback and RCA:
~~~

Never record secret values, identity tokens, private keys or privileged kubeconfigs.

## 48. Scored security readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| Workload identity across providers | 25 | Allowed/denied API tests |
| Secret management and rotation | 20 | CSI, IAM and reload |
| Kubernetes RBAC and GitOps | 15 | Scoped destination and verbs |
| Network isolation | 15 | Positive/negative traffic |
| Admission and artifact trust | 15 | Signed/unsigned tests |
| Audit and incident recovery | 10 | Events and runbooks |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: persistent cloud keys in Pods/CI, wildcard production IAM, unauthorized secret read, unenforced required isolation, bypassable image trust or missing incident containment path.

## 49. Final acceptance checklist

- [ ] EKS IRSA/Pod Identity prerequisites validated.
- [ ] AKS Microsoft Entra Workload ID validated.
- [ ] GKE Workload Identity Federation validated.
- [ ] All identity trust scoped by workload and resource.
- [ ] No static cloud service account keys.
- [ ] Secret Manager/Key Vault/Secrets Manager permissions tested.
- [ ] Secret rotation and application reload verified.
- [ ] GitLab OIDC federation protected.
- [ ] Kubernetes RBAC and AppProject restrictions tested.
- [ ] NetworkPolicy enforcement verified on each dataplane.
- [ ] DNS and private endpoint egress tested.
- [ ] Pod Security Admission validated.
- [ ] Signed image admission enforced.
- [ ] Cloud and Kubernetes audit records collected.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five SRE runbooks validated.
- [ ] 100-point security readiness signed off.

## 50. Knowledge check

1. How does EKS Pod Identity differ from IRSA?
2. What issuer, subject and audience must AKS federation validate?
3. What are the direct principal and IAM service account impersonation patterns in GKE?
4. Why does cloud IAM not replace Kubernetes RBAC?
5. What are the tradeoffs between CSI-mounted and synced Kubernetes Secrets?
6. Why can secret rotation succeed at the provider but fail at the application?
7. Why must NetworkPolicy enforcement be tested on every provider?
8. What is the difference between Pod Security Admission and image signature enforcement?
9. How do GitLab OIDC conditions prevent untrusted branch privilege escalation?
10. What evidence proves a compromised identity was fully revoked?

## 51. References

- [Kubernetes context inspection](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Describe a Pod Identity association](https://docs.aws.amazon.com/cli/latest/reference/eks/describe-pod-identity-association.html)
- [List Pod Identity associations](https://docs.aws.amazon.com/cli/latest/reference/eks/list-pod-identity-associations.html)
- [Caller identity](https://docs.aws.amazon.com/cli/latest/reference/sts/get-caller-identity.html)
- [IRSA trust conditions](https://docs.aws.amazon.com/eks/latest/userguide/associate-service-account-role.html)
- [EKS Pod Identity role trust](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html)
- [AKS workload federation setup](https://learn.microsoft.com/en-us/azure/aks/workload-identity-deploy-cluster)
- [GKE principal and impersonation setup](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/workload-identity)
- [Restricted Pod Security Standard](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [RBAC risks](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Secret Manager audit methods](https://docs.cloud.google.com/secret-manager/docs/audit-logging)
- [CSI rotation and consumer refresh](https://secrets-store-csi-driver.sigs.k8s.io/topics/secret-auto-rotation.html)
- [Key Vault logging](https://learn.microsoft.com/en-us/azure/key-vault/general/logging)

- [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [EKS IRSA](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html)
- [AKS Workload ID](https://learn.microsoft.com/azure/aks/workload-identity-overview)
- [GKE Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [AWS Secrets Manager](https://docs.aws.amazon.com/secretsmanager/)
- [Azure Key Vault](https://learn.microsoft.com/azure/key-vault/general/)
- [Google Secret Manager](https://docs.cloud.google.com/secret-manager/docs)
- [Secrets Store CSI Driver](https://secrets-store-csi-driver.sigs.k8s.io/)
- [External Secrets Operator](https://external-secrets.io/latest/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Argo CD AppProjects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [GitLab CI/CD OIDC](https://docs.gitlab.com/ci/secrets/id_token_authentication/)

---

[← Previous · 082](082-multicluster-argocd-applicationsets-fleet-placement-progressive-deployment-governance.md) · [GitOps index](../README.md) · [Next · 084 →](084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md)
