# Chapter 074 — AKS Security, Microsoft Entra Workload Identity, Observability and Upgrade Operations

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 15:** Azure Kubernetes Service (AKS)  
**Chapter:** 074 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Kubernetes Administrators, Security Engineers

> **Safety:** Perform security failure injection, role changes, policy enforcement and upgrades only in an approved staging AKS cluster. Never remove production break-glass access, disable audit logging, force node drains or change shared Key Vault policies during exercises. Control-plane downgrade is not a routine AKS recovery option.

## 1. Learning objectives

After completing this chapter, you will:

1. Design least-privilege Microsoft Entra, Azure RBAC and Kubernetes authorization.
2. Implement AKS Microsoft Entra Workload ID with federated identity credentials.
3. Protect Azure Key Vault, ACR and managed identity access.
4. Enforce workload admission, Pod security and GitOps security boundaries.
5. Configure AKS diagnostic logs, Azure Activity Log and Azure Monitor.
6. Build Prometheus/Grafana operational dashboards and alerts.
7. Validate AKS Kubernetes, node-image and add-on upgrade compatibility.
8. Troubleshoot authorization, identity, monitoring and upgrade failures.
9. Execute incident recovery and document security acceptance evidence.

## 2. Security and operations architecture

| Operation | Identity and control | Evidence |
| --- | --- | --- |
| Retrieve user credentials | Operator with Azure management permission on AKS | Role assignments and approved sign-in |
| Call the API | Entra authentication, configured authorizer and admission on applicable writes | Kubernetes audit decision |
| Pull an image | Kubelet identity and ACR repository permissions | Pod events and registry diagnostics |
| Read a vault secret | ServiceAccount federation, managed identity and Key Vault authorization | Token exchange result and vault audit |
| Promote a release | Protected GitLab review, Argo CD project and admission policy | Source revision, verified digest and running workload |

**Security model:** Azure subscription permissions, AKS API authentication, Kubernetes authorization, Pod admission and Azure resource permissions are separate layers. A principal may authenticate successfully and still be correctly denied a Kubernetes or Azure operation.

## 3. Threat model

Review the following threats:

- Compromised developer or CI identity.
- Overbroad Azure Contributor or Owner assignments.
- Unauthorized Kubernetes cluster-admin privileges.
- Federated identity credential subject mismatch or overly broad trust.
- Pods using legacy static service principal secrets.
- Key Vault secret exposure through manifests, logs or permissive RBAC.
- Privileged containers and unsafe host access.
- Unauthorized Argo CD project destinations or repositories.
- Public AKS API exposure or insecure ingress.
- Missing audit evidence and monitoring gaps.
- Deprecated Kubernetes APIs or incompatible controllers during upgrades.
- Excessive node disruption and failed stateful recovery.

Apply preventive controls, detection, safe containment and documented recovery.

## 4. Microsoft Entra and Azure RBAC

Use Microsoft Entra groups for human access, privileged identity management where available, MFA and short-lived role elevation. Scope Azure role assignments to the resource group or resource instead of the entire subscription wherever possible.

Repeat the operator setup from [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) sections 5 and 17 in a private Bash session. Keep jq, the temporary kubeconfig, private71, k71 and the verified resource ID in scope. These examples assume the same private Azure RBAC cluster. Stop on identity, endpoint or TLS mismatches and keep tracing disabled.

~~~bash
set -eu -o pipefail
target74() {
  local live
  live=$(private71) || return 1
  [[ -n "$live" && "$live" == "$host71" ]]
}
target74 || exit 1
az aks show --subscription "$sub" -g "$rg" -n "$cluster" \
  --query '{aad:aadProfile,identity:identity,api:apiServerAccessProfile}' -o json
for scope in "$rid" "$rid/namespaces/demo-staging"; do
  az role assignment list --subscription "$sub" --scope "$scope" \
    --include-inherited --query '[].{role:roleDefinitionName,principal:principalId,scope:scope}' -o table
done
~~~

This inventories assignments at the two scopes and ancestors. Review nested groups, active elevations, custom roles and applicable conditions separately. Test effective access with the intended identity.

**Do not treat Azure RBAC and Kubernetes RBAC as interchangeable.** AKS can use Azure RBAC for Kubernetes authorization when enabled, but Kubernetes RBAC remains relevant for ServiceAccounts and controllers. Confirm the actual authorization mode.

## 5. AKS access via kubelogin

Use a **separate observer session** with the approved observer account. Repeat the [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) setup but omit the operator-only node listing. Use user credentials and a fresh private kubeconfig. The Azure Kubernetes Service Cluster User Role permits credential retrieval. Separately scope Azure Kubernetes Service RBAC Reader to the demo-staging namespace. Check for broader inherited permissions. This example requires an English kubectl client.

~~~bash
set -eu -o pipefail
[[ "$operator" == "${APPROVED_OBSERVER_UPN:?required}" ]] || exit 1
expect74() {
  local expected=$1 reply rc=0
  shift
  reply=$(k71 auth can-i "$@") || rc=$?
  case "$expected:$rc:$reply" in
    yes:0:yes|no:1:no) return 0 ;;
    *) echo "Unexpected permission or API error" >&2; return 1 ;;
  esac
}
expect74 yes list pods -n demo-staging
expect74 yes get deployments.apps -n demo-staging
expect74 no get secrets -n demo-staging
expect74 no create pods --subresource=exec -n demo-staging
expect74 no patch deployments.apps -n demo-staging
expect74 no list pods -n kube-system
~~~

Only an explicit expected decision counts. Investigate extra reason text, a timeout or authentication failure separately. These are access reviews. They do not retrieve Secret values or generate actual denied Secret requests. Remove the temporary file after testing and return to the operator session.

A private cluster requires approved network and DNS connectivity. Avoid distributing long-lived admin kubeconfigs; test and audit emergency access separately.

## 6. Kubernetes RBAC baseline

This alternative illustrates an Entra-integrated cluster using native Kubernetes RBAC for human authorization. Replace the group placeholder with the Entra group object ID. Use the Azure role path in section 5 for the [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) human observer. Do not grant both paths just to make a check pass.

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
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: app-observer
  namespace: demo-staging
subjects:
  - kind: Group
    name: REPLACE_WITH_ENTRA_GROUP_OBJECT_ID
    apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: Role
  name: app-observer
  apiGroup: rbac.authorization.k8s.io
~~~

The group must be mapped using the chosen authentication/authorization design. This example intentionally excludes Kubernetes Secrets.

## 7. Workload identity architecture

AKS Workload ID uses the cluster OIDC issuer and a federated identity credential to let a Kubernetes ServiceAccount exchange projected tokens for Microsoft Entra tokens. It avoids storing static service principal secrets in Pods.

Key controls:

- Enable OIDC issuer and workload identity on AKS.
- Create dedicated user-assigned managed identity per trust boundary.
- Use exact issuer, audience and subject for federation.
- Annotate the Kubernetes ServiceAccount with the managed identity client ID.
- Label Pods for Azure Workload Identity webhook injection.
- Scope Azure permissions to required resources and actions.
- Confirm token exchange and negative authorization tests.

## 8. Workload identity inventory

~~~bash
set -eu -o pipefail
target74 || exit 1
issuer74() {
  az aks show --subscription "$sub" -g "$rg" -n "$cluster" -o json |
    jq -ser --arg id "$rid" 'if length != 1 then error("expected one JSON document") else .[0] end |
      select((.id | ascii_downcase) == ($id | ascii_downcase) and
        .oidcIssuerProfile.enabled == true and
        .securityProfile.workloadIdentity.enabled == true) |
      .oidcIssuerProfile.issuerUrl | select(type == "string" and startswith("https://") and length > 8)'
}
issuer=$(issuer74)
az identity list --subscription "$sub" -g "$rg" --query '[].{name:name,client:clientId,principal:principalId}' -o table
k71 -n demo-staging get serviceaccounts
~~~

Use the actual OIDC issuer returned by the cluster. Do not guess issuer URL, tenant ID or identity client ID.

## 9. Federated credential creation

Create a dedicated uami-demo-reader identity through reviewed IaC in the staging resource group. Obtain the approved client ID and exact issuer independently from the reviewed deployment outputs. Keep the issuer’s trailing slash. This Bash example prints the proposed command without writing to Azure.

~~~bash
set -eu -o pipefail
target74 || exit 1
current=$(issuer74)
[[ "$current" == "$issuer" && "$issuer" == "${APPROVED_ISSUER:?required}" ]] || exit 1
identity=uami-demo-reader
identity_id="/subscriptions/$sub/resourceGroups/$rg/providers/Microsoft.ManagedIdentity/userAssignedIdentities/$identity"
az identity show --subscription "$sub" -g "$rg" -n "$identity" -o json |
  jq -se --arg id "$identity_id" --arg tenant "$tenant" --arg client "${APPROVED_CLIENT_ID:?required}" 'if length != 1 then error("expected one JSON document") else .[0] end |
    (.id | ascii_downcase) == ($id | ascii_downcase) and
    .tenantId == $tenant and .clientId == $client and
    (.principalId | type == "string" and length > 0)' >/dev/null
printf '%q ' az identity federated-credential create --subscription "$sub" \
  --name fic-demo-reader --identity-name "$identity" --resource-group "$rg" \
  --issuer "$issuer" --subject system:serviceaccount:demo-staging:demo-reader \
  --audiences api://AzureADTokenExchange
printf '\n'
~~~

Inspect existing credentials before approval. Apply the reviewed configuration through its owner and verify the stored subject, issuer and audience. Allow for propagation and use a fresh test Pod. Use the identity’s client ID for SDK selection and its principal object ID for Azure role assignments. Restrict who can create workloads using this ServiceAccount or change the association.

Federated credentials are trust configuration, not Azure resource authorization. Separately grant the minimum role needed for the target Key Vault, Storage account or other Azure resource.

## 10. ServiceAccount and Pod example

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: demo-reader
  namespace: demo-staging
  annotations:
    azure.workload.identity/client-id: REPLACE_WITH_UAMI_CLIENT_ID
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-reader
  namespace: demo-staging
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo-reader
  template:
    metadata:
      labels:
        app: demo-reader
        azure.workload.identity/use: "true"
    spec:
      serviceAccountName: demo-reader
      nodeSelector: {workload-tier: applications}
      securityContext:
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: reader
          image: registry.example.internal/demo/reader@sha256:REPLACE_WITH_REAL_DIGEST
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              memory: 256Mi
          securityContext:
            allowPrivilegeEscalation: false
            runAsNonRoot: true
            capabilities:
              drop: ["ALL"]
~~~

Replace placeholders before use and ensure the container image supports non-root execution. Use an image with a supported Azure Identity SDK and a bounded synthetic read. Verify the intended credential path without logging tokens. The label opts the Pod into webhook mutation. Existing Pods need recreation after template or identity changes. Test the SDK flow separately from the CSI mount.

## 11. Azure Key Vault and secret delivery

Preferred approaches include Secrets Store CSI Driver with Azure Key Vault provider, or an approved External Secrets Operator deployment using workload identity.

Security requirements:

- No Key Vault secret values in Git, Terraform outputs or CI logs.
- Scoped Key Vault RBAC permissions.
- Rotation and application reload behavior tested.
- Kubernetes Secret synchronization enabled only when needed.
- Private endpoint and DNS connectivity validated.
- Audit and alert on unusual secret access.

**Important:** CSI-mounted secrets and synchronized Kubernetes Secrets have different exposure and lifecycle risks. Kubernetes Secret RBAC remains necessary when synchronization is enabled.

## 12. Key Vault CSI SecretProviderClass example

~~~yaml
apiVersion: secrets-store.csi.x-k8s.io/v1
kind: SecretProviderClass
metadata:
  name: demo-kv
  namespace: demo-staging
spec:
  provider: azure
  parameters:
    usePodIdentity: "false"
    clientID: REPLACE_WITH_UAMI_CLIENT_ID
    keyvaultName: REPLACE_WITH_KEY_VAULT_NAME
    tenantId: REPLACE_WITH_TENANT_ID
    objects: |
      array:
        - |
          objectName: demo-synthetic-secret
          objectType: secret
~~~

Install the supported driver and Azure provider first. In a dedicated Azure RBAC vault, grant the test managed identity Key Vault Secrets User for the approved synthetic secret scope. Key Vault Reader alone cannot read the secret value. Verify vault DNS and network access from the provider. The example assumes the vault and managed identity share a tenant.

Save the section 10 objects as reader.yaml and the class as vault.yaml. The following Kustomize overlay adds a read-only mount. Use it only in the CSI lab. Save the first block as mount.yaml and the second as kustomization.yaml.

~~~yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-reader
  namespace: demo-staging
spec:
  template:
    spec:
      containers:
        - name: reader
          volumeMounts:
            - name: vault
              mountPath: /mnt/secrets-store
              readOnly: true
      volumes:
        - name: vault
          csi:
            driver: secrets-store.csi.k8s.io
            readOnly: true
            volumeAttributes:
              secretProviderClass: demo-kv
~~~

~~~yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources: [reader.yaml, vault.yaml]
patches:
  - path: mount.yaml
~~~

Render with kustomize build . and replace all placeholders through reviewed configuration before sync. Verify the same client ID in both objects. The Azure provider uses the class clientID for this CSI flow. The annotation and Pod label also support the SDK example. No secretObjects synchronization is configured. Verify the mounted file /mnt/secrets-store/demo-synthetic-secret is readable using a Boolean application check. Never print or archive its contents.

Enable supported autorotation before testing. Compare a nonsecret version identifier in SecretProviderClassPodStatus with the application reload event. Watch the mounted directory and reopen changed files. Avoid subPath for rotating content. Environment variables populated from a synchronized Secret require a Pod restart.

## 13. Azure Container Registry security

Grant the AKS kubelet identity approved pull permissions under the ACR registry's authorization mode. For registry RBAC use AcrPull. For RBAC Registry + ABAC Repository Permissions use Container Registry Repository Reader with the intended repository condition and avoid attach-acr. Restrict push permissions to protected CI identity. Scan, sign and deploy immutable image digests.

Never use the ACR admin account for ordinary workloads. Review ACR private networking, DNS and image-pull troubleshooting separately from application workload identity.

## 14. Pod security and admission

Use Pod Security Admission, Azure Policy for AKS where supported, and approved policy-as-code controllers such as Gatekeeper or Kyverno.

Use a new disposable namespace. The v1.33 labels are a reproducible example. Match the reviewed policy minor for the cluster under test and preserve existing enforcement elsewhere.

~~~yaml
apiVersion: v1
kind: Namespace
metadata:
  name: admission-lab-74
  labels:
    pod-security.kubernetes.io/warn: restricted
    pod-security.kubernetes.io/warn-version: v1.33
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/audit-version: v1.33
~~~

Start in warn/audit, then validate and selectively enforce. System controllers may require documented exceptions. Pod Security Admission is not an image signature verifier; configure an appropriate admission integration for image trust.

## 15. Network isolation and private API

Keep the AKS API private where required, validate private DNS and approved operator connectivity, enforce supported NetworkPolicy, and restrict Azure egress through approved routes.

NetworkPolicy manifests do not provide enforcement unless the installed AKS network dataplane supports and enables it. Test both allowed and denied traffic.

## 16. Argo CD security boundaries

Separate platform and application AppProjects. Restrict repository sources, destinations, cluster-scoped resource types and privileged namespace access. Protect Argo CD credentials and require GitLab CODEOWNERS approval for security-sensitive manifests.

Do not let application teams modify admission policy, cluster-admin RBAC or shared workload identity associations through an unrestricted AppProject.

## 17. Azure Activity Log versus AKS audit logs

Azure Activity Log records Azure control-plane events, such as role assignments and resource changes. Kubernetes audit logs record Kubernetes API activity when configured through AKS diagnostics. They are complementary.

Capture logs to an approved Log Analytics workspace or central archive with encryption, retention, access controls and alert routing.

## 18. Diagnostic settings and log categories

~~~bash
set -eu -o pipefail
target74 || exit 1
az monitor diagnostic-settings categories list --subscription "$sub" --resource "$rid" -o table
az monitor diagnostic-settings list --subscription "$sub" --resource "$rid" -o json
~~~

For a resource-specific Log Analytics destination, collect kube-audit for read and write evidence. AKSAuditAdmin excludes get and list. Use this query against AKSAudit with the exact cluster resource ID and drill window. Legacy AzureDiagnostics export needs a different query.

~~~kusto
let clusterId = "REPLACE_WITH_AKS_RESOURCE_ID";
AKSAudit
| where TimeGenerated > ago(30m) and _ResourceId =~ clusterId
| where Stage == "ResponseComplete" and Verb in ("get", "list")
| extend Code = toint(ResponseStatus.code)
| where Code in (200, 403)
| project TimeGenerated, AuditId, Verb, Code, Resource=tostring(ObjectRef.resource)
| order by TimeGenerated desc
~~~

Correlate the request time and audit ID with the known test identity using restricted evidence. A matching status alone is insufficient. Use Key Vault data-plane audit events for secret access and Entra sign-in evidence for token exchange. Azure Activity Log covers management changes such as role assignment creation.

AKS log categories and resource-specific table support vary. Inspect available categories and configure through approved Terraform or Azure Policy rather than assuming a fixed set. Avoid exposing tokens or sensitive request metadata in log exports.

## 19. Azure Monitor and managed Prometheus

~~~text
AKS diagnostics -> Log Analytics -> audit/security queries
Azure Activity Log -> central activity archive
Container Insights -> node/Pod/container telemetry
Managed Prometheus -> Kubernetes and controller metrics
Azure Managed Grafana -> SRE dashboards
Argo CD metrics -> GitOps reconciliation alerts
Application traces -> latency/error SLOs
~~~

Validate supported metrics and scrape configuration before deploying alerts. Configure collection cost budgets and cardinality controls.

## 20. Suggested SLOs and alerts

| Domain | Indicator | Alert condition |
| --- | --- | --- |
| AKS API | Reachability/auth failures | Sustained operational failure |
| Nodes | Ready capacity by pool/AZ | Critical pool below safe floor |
| Workload identity | Token exchange/authorization | Sustained AccessDenied |
| Key Vault | Secret fetch success/latency | Application credential unavailable |
| CoreDNS | DNS errors/latency | Sustained resolution failures |
| Ingress | Healthy endpoints/5xx | User-impacting failure |
| Storage | PVC mount/provisioning | Sustained attach or mount failure |
| Argo CD | Sync/health/reconciliation | Prolonged Degraded/OutOfSync |
| Upgrades | Version skew and node readiness | Failed node image rollout |

Set actual numeric objectives based on application service tier and measured baselines.

### Alert example

This Prometheus rule file assumes a single cluster, one-minute evaluation and a continuously deployed two-replica demo-reader. Confirm the metric and labels are actually collected. Scope by cluster in shared workspaces. Retire or adjust these rules with the workload.

~~~yaml
groups:
  - name: aks-reader
    interval: 1m
    rules:
      - alert: ReaderUnavailable
        expr: min(kube_deployment_status_replicas_available{namespace="demo-staging",deployment="demo-reader"}) < 2
        for: 5m
        labels: {severity: warning}
      - alert: ReaderMetricAbsent
        expr: absent(kube_deployment_status_replicas_available{namespace="demo-staging",deployment="demo-reader"})
        for: 5m
        labels: {severity: warning}
~~~

Use the minimum so a second exporter reporting two replicas cannot hide a sustained report of one. Compare exporter timestamps and inspect the Deployment before declaring an outage. The absence rule requires all matching series to disappear. Its five-minute timer starts when the expression first detects absence.

Run promtool check rules and promtool test rules before converting to the supported managed rule-group format. Missing data can indicate a collection gap or a deleted Deployment. For unavailable replicas inspect Pod events and mount failures. Neither alert establishes whether the application loaded a rotated secret. Track that separately with a nonsecret application status.

## 21. AKS upgrade strategy

1. Review supported Kubernetes target versions and maintenance policy.
2. Inventory deprecated APIs and installed CRDs/webhooks.
3. Validate Azure CNI, CoreDNS, CSI, ingress, Argo CD and policy controllers.
4. Verify backup and application restore.
5. Check node pool surge capacity and PodDisruptionBudgets.
6. Rehearse a staged upgrade in nonproduction.
7. Advance the control plane first, then rotate eligible pools in controlled batches. For supported non-LTS clusters advance one minor at a time. Only consider an LTS skip when offered by AKS and validated against version skew and all dependencies.
8. Validate workload identity, DNS, storage and ingress.
9. Soak and measure SLOs before production promotion.
10. Record forward recovery; do not assume control-plane downgrade.

## 22. Version inventory

~~~bash
set -eu -o pipefail
target74 || exit 1
az aks show --subscription "$sub" -g "$rg" -n "$cluster" \
  --query '{requested:kubernetesVersion,current:currentKubernetesVersion,state:provisioningState}' -o json
az aks get-upgrades --subscription "$sub" -g "$rg" -n "$cluster" -o json
az aks nodepool list --subscription "$sub" -g "$rg" --cluster-name "$cluster" \
  --query '[].{pool:name,requested:orchestratorVersion,current:currentOrchestratorVersion,image:nodeImageVersion,state:provisioningState,surge:upgradeSettings.maxSurge}' -o json
k71 version
k71 get nodes -o wide
k71 get pdb -A
k71 get apiservices
k71 get validatingwebhookconfigurations,mutatingwebhookconfigurations
~~~

Treat missing current versions, unhealthy pools or unresolved skew as review blockers. Compare live kubelet versions and approved target builds. The private71 helper expects Succeeded. Monitor active or failed operations through the separately verified Azure management path, then rerun preflight after recovery. Do not rely on a static version compatibility table. Use the selected AKS region, Kubernetes release, Azure CLI version and supported controller matrix.

## 23. Node image and add-on upgrades

Node image upgrades are distinct from control-plane minor upgrades. Verify OS image, kernel, CNI, CSI and runtime compatibility. Drain safely with surge capacity, readiness checks, topology spread and PDBs.

PDBs limit voluntary eviction, not all node failures. A restrictive PDB can block planned upgrades. Never force-drain production Pods solely to make a change appear successful.

## 24. GitLab upgrade policy gates

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
stages: [validate, compatibility, report]

validate:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/kubernetes-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/validate-kubernetes-manifests.sh
    - ./ci/check-deprecated-apis.sh
    - test -s validation.json
  artifacts:
    paths: [validation.json]
    expire_in: 1 day

compatibility:
  rules:
    - when: on_success
  stage: compatibility
  image: registry.example.internal/ci/azure-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/check-aks-version-and-addon-compatibility.sh
    - ./ci/check-workload-identity-policy.sh
    - test -s compatibility.json
  artifacts:
    paths: [compatibility.json]
    expire_in: 1 day

report:
  rules:
    - when: on_success
  stage: report
  needs: [validate, compatibility]
  image: registry.example.internal/ci/report-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/generate-upgrade-readiness-report.sh validation.json compatibility.json > readiness.md
    - test -s readiness.md
  artifacts:
    paths: [readiness.md]
    expire_in: 1 day
~~~

Run untrusted merge requests on isolated runners without Azure credentials. Use redacted, independently collected inventory. The two check stages must write the named JSON artifacts. Reject stale or mismatched cluster, revision or target evidence and require a passing verdict for every required check. File size checks alone only confirm output exists. Images and scripts are placeholders to be implemented and pinned. A passing pipeline does not authorize an unreviewed production control-plane upgrade.

Before each drill, record the target, baseline, stop thresholds, recovery owner, time and budget. Stop on unexpected privilege, shared impact or missing audit coverage. Restore the approved state, revoke temporary access, verify fresh sessions and account for previously issued tokens. Mark simulations and unexecuted tests separately.

## 25. Lab A — Identity and RBAC inventory

1. Verify tenant, subscription and AKS context.
2. Inventory Azure role assignments and AKS authorization mode.
3. Review Microsoft Entra groups and privileged role eligibility.
4. Inspect Kubernetes ClusterRoles and RoleBindings.
5. Identify access to Secrets and cluster-scoped resources.
6. Archive redacted baseline.

**Pass:** privileged access is scoped and documented.

## 26. Lab B — Read-only access and denial

1. Create approved staging observer identity.
2. Grant only required Azure/Kubernetes permissions.
3. Verify permitted Pod read.
4. Run the authorization reviews in section 5 without fetching a Secret or mutating a workload.
5. For an actual 403 request a known harmless synthetic ConfigMap outside the observer namespace, discard the response body and verify the matching read audit event.
6. Revoke test access.

**Pass:** least privilege is proven.

## 27. Lab C — Workload identity federation

1. Create user-assigned managed identity.
2. Retrieve AKS OIDC issuer.
3. Configure exact ServiceAccount federated subject.
4. Deploy labeled synthetic workload.
5. Verify authorized Azure API read.
6. Test unrelated ServiceAccount denial.

**Pass:** no static Azure client secret is used.

## 28. Lab D — Federation failure injection

1. Record working identity baseline.
2. In a dedicated test identity with no other workload dependencies, replace the subject with a reserved unused test subject under a timed rollback. Block other workloads from assuming it.
3. Start a fresh test Pod and confirm token exchange failure, distinguishing cached access and network failure.
4. Inspect issuer, audience, subject and client ID.
5. Restore exact trust.
6. Verify recovery.

**Pass:** trust errors are diagnosable without broadening permissions.

## 29. Lab E — Key Vault CSI access

1. Deploy approved CSI driver/provider.
2. Create synthetic Key Vault secret.
3. Grant scoped secret read to test identity.
4. Render the section 12 overlay and mount through the SecretProviderClass. Check both replicas without exposing the value.
5. Verify unauthorized Pod cannot retrieve secret.
6. Rotate synthetic value and test reload.

**Pass:** Key Vault access and rotation are controlled.

## 30. Lab F — ACR identity and signed image

1. Verify registry authorization mode.
2. Configure kubelet pull permission.
3. Push signed synthetic digest-pinned image.
4. Verify successful deployment.
5. Test a denied repository with a valid uncached signed image. Separately test unsigned Pod admission with server-side dry run. Record the specific reason in each case.
6. Restore approved artifact.

**Pass:** pull and admission controls operate independently.

## 31. Lab G — Pod Security Admission

1. Enable Pod Security Admission warn/audit.
2. Deploy compliant non-root synthetic Pod.
3. Compare compliant and privileged Pod fixtures using server-side dry run.
4. Inspect warnings and policy audit.
5. Add restricted enforce and matching enforce-version labels to the disposable namespace after review. Repeat both dry runs and require the expected policy rejection only for the unsafe fixture.
6. Record exception policy.

**Pass:** risky Pod settings are rejected in enforced scope.

## 32. Lab H — Argo CD security boundary

1. Create restricted staging AppProject.
2. Register approved GitOps repository.
3. Deploy permitted namespaced application.
4. Attempt unauthorized cluster-scoped resource.
5. Confirm Argo CD denial.
6. Restore reviewed policy.

**Pass:** application teams cannot bypass platform boundaries.

## 33. Lab I — AKS diagnostic logs

1. Enable approved AKS audit/diagnostic categories.
2. Generate authorized and denied Kubernetes API calls.
3. Locate events in Log Analytics.
4. Verify retention and access restrictions.
5. Measure ingestion delay.
6. Preserve redacted evidence.

**Pass:** Kubernetes API activity is auditable.

## 34. Lab J — Azure Activity Log anomaly

1. Perform approved staging Azure role assignment change.
2. Locate Activity Log record.
3. Trigger synthetic detection for unexpected role elevation.
4. Verify alert delivery.
5. Revert test assignment.
6. Document incident workflow.

**Pass:** privileged Azure changes are detectable.

## 35. Lab K — Managed Prometheus/Grafana

1. Configure approved collection.
2. Verify node, Pod, CoreDNS and Argo CD targets.
3. Create capacity and reconciliation dashboards.
4. Generate synthetic Pod failure.
5. Confirm alert routing.
6. Review retention and cost.

**Pass:** operational failures are visible.

## 36. Lab L — Deprecated API scan

1. Inventory Kubernetes manifests and CRDs.
2. Select a supported target AKS version.
3. Run deprecation scanner.
4. Introduce synthetic deprecated API fixture.
5. Confirm GitLab validation fails.
6. Migrate fixture to supported API.

**Pass:** compatibility blockers are caught before upgrade.

## 37. Lab M — Node image rotation

1. Check system/user node pool health.
2. Verify PDBs and surge capacity.
3. Initiate approved staging node image upgrade.
4. Observe cordon, drain and replacement.
5. Validate storage mounts and workload SLO.
6. Record rollback/forward repair.

**Pass:** node image rotation preserves required availability.

## 38. Lab N — AKS control-plane upgrade rehearsal

1. Review available target version and compatibility.
2. Validate backups, add-ons, webhooks and node pools.
3. Approve staging upgrade.
4. Observe Azure upgrade status.
5. Update compatible node pools/add-ons as planned.
6. Test identity, DNS, ingress, storage and GitOps.

**Pass:** staging upgrade is operationally verified.

## 39. Lab O — Security incident recovery capstone

1. Simulate wrong workload identity federation.
2. Simulate a separate Argo CD admission denial.
3. Correlate AKS audit, Azure Activity Log and app logs.
4. Restore reviewed IAM and GitOps configuration.
5. Verify authorized/denied access and application health.
6. Measure detection and recovery time.

**Pass:** security recovery is traceable and least-privileged.

## 40. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Response |
| --- | --- | --- | --- |
| 1 | kubectl authentication fails | Tenant/kubelogin/token | Verify Entra identity |
| 2 | kubectl Forbidden | Azure/Kubernetes RBAC | Correct scoped access |
| 3 | Azure role assignment ineffective | Wrong scope/propagation | Verify principal and scope |
| 4 | Workload token exchange fails | OIDC subject/audience | Repair federation |
| 5 | Workload Azure API AccessDenied | Missing resource role | Grant minimum permission |
| 6 | Key Vault CSI mount fails | Identity/DNS/provider | Inspect CSI and Key Vault |
| 7 | Key Vault rotation not reflected | Rotation/reload behavior | Repair refresh path |
| 8 | ACR ImagePullBackOff | Kubelet identity/ACR mode | Restore pull permission |
| 9 | Privileged Pod admitted | Policy enforcement gap | Fix admission scope |
| 10 | Argo CD sync denied | AppProject/admission | Correct reviewed manifest |
| 11 | AKS audit logs missing | Diagnostics/export | Restore logging |
| 12 | Azure role change not alerted | Activity Log rule | Repair detection |
| 13 | Prometheus targets missing | Scrape configuration | Restore metrics |
| 14 | Alert noise | Threshold/cardinality | Tune alerts |
| 15 | Upgrade blocked | Deprecated APIs/webhooks | Migrate compatibility |
| 16 | Node rotation stalls | PDB/surge capacity | Restore headroom |
| 17 | CSI/ingress fails post-upgrade | Add-on incompatibility | Restore supported version |
| 18 | Workload degraded post-upgrade | Runtime/API behavior | Forward repair or replacement |

## 41. Runbook — AKS authorization incident

1. Identify affected identity, tenant and cluster.
2. Check Microsoft Entra authentication and kubelogin.
3. Review Azure role scope and AKS authorization mode.
4. Inspect Kubernetes RBAC and audit logs.
5. Restore only required access through approved IaC.
6. Verify denied excessive permissions.
7. Record incident evidence and owner.

## 42. Runbook — workload identity and Key Vault failure

1. Identify ServiceAccount, managed identity and Key Vault.
2. Verify OIDC issuer, audience, subject and Pod label.
3. Inspect CSI provider and token exchange errors.
4. Check Azure resource role assignments and private DNS.
5. Restore scoped trust/permissions.
6. Verify secret retrieval and rotation.
7. Preserve audit trail.

## 43. Runbook — audit or monitoring outage

1. Identify missing AKS diagnostics, Activity Log or metrics.
2. Inspect diagnostic settings and collection health.
3. Verify workspace permissions, routing and ingestion.
4. Restore logging without exposing secret values.
5. Generate synthetic event.
6. Confirm alert delivery and retention.
7. Document coverage gap and corrective action.

## 44. Runbook — failed AKS upgrade

1. Freeze concurrent platform changes.
2. Inspect AKS operation status and version compatibility.
3. Check deprecated APIs, admission webhooks and node pools.
4. Restore compatible CSI/CNI/ingress/controller components.
5. Validate workloads, storage and GitOps.
6. Plan supported forward remediation or replacement cluster.
7. Do not assume control-plane downgrade.
8. Record RCA and preventive tests.

## 45. Runbook — compromised managed identity

1. Contain affected workload and federated trust.
2. Review Azure Activity Log, Key Vault audit and AKS audit.
3. Remove unauthorized assignments or credentials under incident authority. Block new exchanges and contain access at the resource boundary. Existing tokens and cached permissions may persist. Verify containment before reopening traffic.
4. Rotate affected secrets and restore approved identity.
5. Redeploy signed artifact through protected GitOps MR.
6. Validate authorization boundaries and application SLO.
7. Document blast radius and long-term remediation.

## 46. Evidence template

~~~text
Change/incident ID:
Azure tenant, subscription and AKS cluster:
Microsoft Entra access and PIM evidence:
Azure/Kubernetes RBAC authorization tests:
OIDC issuer and federated credential subject:
Managed identity client ID (nonsecret):
Key Vault access/rotation evidence:
ACR pull and image verification:
Admission and Argo CD AppProject revision:
AKS diagnostic/Activity Log evidence:
Prometheus/Grafana targets and alerts:
AKS, node image and add-on versions:
Deprecated API scan:
Upgrade duration and application SLO:
Recovery time and approver:
~~~

## 47. Scored operational assessment

| Domain | Points | Evidence |
| --- | ---: | --- |
| Entra authentication and least-privilege RBAC | 20 | Allowed/denied tests |
| Workload identity and Key Vault | 20 | Federation and rotation |
| Admission, ACR and GitOps security | 20 | Policy and artifact verification |
| Audit logs, monitoring and alerting | 20 | Synthetic event evidence |
| Upgrade compatibility and recovery | 15 | Rehearsal and node rotation |
| Documentation and ownership | 5 | Evidence packet |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: unscoped admin, exposed static credentials, unauthorized Key Vault read, missing security audit coverage, or unsupported upgrade without recovery planning.

## 48. Final acceptance checklist

- [ ] Microsoft Entra and Azure RBAC reviewed.
- [ ] Kubernetes RBAC and break-glass procedures tested.
- [ ] Workload identity federation scoped to exact ServiceAccount.
- [ ] Key Vault access and rotation validated.
- [ ] ACR pull and signed digest enforcement verified.
- [ ] Pod security and admission controls tested.
- [ ] Argo CD AppProject restrictions enforced.
- [ ] AKS diagnostic and Azure Activity logs functioning.
- [ ] Managed Prometheus/Grafana alerts validated.
- [ ] Deprecated API scan and add-on compatibility approved.
- [ ] Node image and control-plane upgrade rehearsed.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five production runbooks validated.
- [ ] Evidence, owners and recovery procedures approved.

## 49. Knowledge check

1. How do Microsoft Entra authentication, Azure RBAC and Kubernetes RBAC differ?
2. Why must federated credentials match the ServiceAccount subject?
3. Why is workload identity safer than static service principal secrets?
4. What is the difference between Key Vault CSI mounting and Kubernetes Secret synchronization?
5. Why does an ACR pull identity differ from application workload identity?
6. Why is Pod Security Admission not image signature verification?
7. How do Azure Activity Logs differ from Kubernetes audit logs?
8. Which components need compatibility review before AKS upgrades?
9. Why can PDBs stall node rotation?
10. What evidence demonstrates a safe AKS security and upgrade posture?

### Answer guide

1. Entra authenticates users. Azure roles govern Azure operations and configured AKS authorization. Kubernetes RBAC grants API permissions through bindings.
2. Exact subject matching limits which ServiceAccount can exchange a token.
3. Federation avoids distributing a static client secret. Protect the workload and its trust configuration.
4. CSI mounts files. Optional synchronization creates another copy under Kubernetes Secret access controls.
5. The kubelet pulls images before the workload runs and obtains application credentials.
6. Pod Security Admission validates Pod security settings. Image trust requires a separate verifier.
7. Activity Log covers Azure management operations. Kubernetes audit covers API requests.
8. Check control plane, pools, kubelets, CNI, CSI, DNS, webhooks, ingress, CRDs, policy engines and GitOps controllers.
9. An insufficient number of healthy replicas can leave no permitted evictions.
10. Require verified least privilege, negative tests, successful rotation, correlated audit records, alert delivery, compatibility evidence and timed recovery.

## 50. References

- [GitLab job rules and merge request defaults](https://docs.gitlab.com/ci/jobs/job_rules/)
- [AKS Microsoft Entra integration](https://learn.microsoft.com/azure/aks/entra-id-control-plane-authentication)
- [AKS Azure RBAC](https://learn.microsoft.com/azure/aks/entra-id-authorization)
- [AKS Workload Identity](https://learn.microsoft.com/azure/aks/workload-identity-overview)
- [Azure Key Vault CSI integration](https://learn.microsoft.com/azure/aks/csi-secrets-store-driver)
- [AKS security concepts](https://learn.microsoft.com/azure/aks/concepts-security)
- [AKS monitoring](https://learn.microsoft.com/azure/aks/monitor-aks)
- [AKS cluster upgrades](https://learn.microsoft.com/azure/aks/upgrade-aks-control-plane)
- [AKS node image upgrades](https://learn.microsoft.com/azure/aks/upgrade-node-image)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)

- [Key Vault CSI identity configuration](https://learn.microsoft.com/azure/aks/csi-secrets-store-identity-access)
- [CSI rotation and synchronization](https://learn.microsoft.com/azure/aks/csi-secrets-store-configuration-options)
- [Workload ID deployment](https://learn.microsoft.com/azure/aks/workload-identity-deploy-cluster)
- [ACR role selection](https://learn.microsoft.com/azure/aks/cluster-container-registry-integration)
- [AKS diagnostic categories](https://learn.microsoft.com/azure/aks/monitor-aks-reference)
- [Kubelogin authentication](https://learn.microsoft.com/azure/aks/kubelogin-authentication)
- [Prometheus rule testing](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Azure CLI federated credentials](https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential?view=azure-cli-latest)
- [AKSAudit fields](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/aksaudit)
- [AKSAuditAdmin coverage](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/aksauditadmin)
- [jq input handling and slurp mode](https://jqlang.org/manual/)
- [Prometheus absence and range functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)

---

[← Previous · 073](073-aks-networking-ingress-azure-disk-azure-files-csi-gitops.md) · [GitOps index](../README.md) · [Next · 075 →](075-aks-enterprise-gitops-production-operations-disaster-recovery-capstone.md)
