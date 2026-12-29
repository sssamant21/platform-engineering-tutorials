# Chapter 079 — GKE Security, Workload Identity Federation, Observability and Upgrade Operations

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 16:** Google Kubernetes Engine (GKE)  
**Chapter:** 079 / 100  
**Audience:** SREs, Platform Engineers, Security Engineers, DevSecOps and Kubernetes Administrators

> **Safety:** Use an approved, isolated GKE staging project with synthetic identities and data. Do not revoke production access, disable audit logging, enforce untested admission policies or upgrade live clusters without a change window, tested backups and a recovery plan. Google Cloud IAM changes may take time to propagate. GKE control-plane downgrade is not a routine recovery method.

## 1. Learning objectives

After completing this chapter, you can:

1. Design least-privilege Google Cloud IAM and Kubernetes RBAC.
2. Explain Google Cloud IAM versus Kubernetes API authorization.
3. Configure Workload Identity Federation for GKE without service account keys.
4. Integrate Secret Manager and approved CSI/secret delivery.
5. Secure Artifact Registry and verify software supply-chain controls.
6. Enforce Pod Security Admission and supported GKE policy controls.
7. Use Binary Authorization and signed artifact policy where supported.
8. Collect Cloud Audit Logs, GKE logs, metrics and traces.
9. Build Cloud Monitoring, Managed Service for Prometheus and SLO alerts.
10. Rehearse safe GKE release channel, node and control-plane upgrades.
11. Diagnose identity, security, telemetry and upgrade failures.
12. Execute documented production recovery runbooks.

## 2. Architecture

| Actor | Authorization boundary | Test |
| --- | --- | --- |
| Human observer | Endpoint, IAM and Kubernetes RBAC | List Pods and verify Secret access is denied |
| GitLab job | External OIDC provider and repository IAM | Publish from an approved ref only |
| Argo CD controller | AppProject and destination credentials | Reject out-of-scope resources |
| Admitted Pod | Pod Security and Binary Authorization | Check each denial independently |
| Kubelet | Node identity and image repository | Pull the approved digest |
| Application | Kubernetes ServiceAccount and workload pool | Read one synthetic resource |
| Monitoring operator | Audit log access and telemetry collection | Correlate a known event with an alert |

**Trust boundaries:** IAM project permissions, Kubernetes API authorization, admission, workload-to-Google-API identity, image pull permissions and GitOps repository privileges must be reviewed independently.

## 3. Security threat model

Review compromise or misconfiguration of human access, CI federation, cluster administration, Kubernetes ServiceAccounts, node service accounts, Artifact Registry, secret delivery, admission webhooks, audit pipelines and upgrades.

Controls should include prevention, detection, containment, recovery and independently reviewed evidence. Avoid shared wildcard permissions across production namespaces and projects.

## 4. IAM and Kubernetes RBAC

IAM governs Google Cloud resources and can also authorize Kubernetes API operations on GKE. Kubernetes RBAC grants additional in-cluster permissions. A missing RBAC grant cannot cancel a broader IAM allowance. Check inherited roles, other bindings, group membership and the authenticated subject. Endpoint access and admission are separate checks.

Append the Bash examples at the appropriate lab stage to [Chapter 076](./076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) Sections 5, 6 and 19 before the temporary kubeconfig is removed. Use its verified gc and k arrays, Bash strict mode and jq. Run observer tests as the actual test user. For inventory use a separately approved read-only session with required visibility and the same target checks. Stop on unexpected identity, target or command errors. Do not widen the observer role to perform inventory.

~~~bash
"${gc[@]}" container clusters describe "$cluster" --region="$region" \
  --format="yaml(workloadIdentityConfig,releaseChannel,loggingConfig,monitoringConfig,binaryAuthorization,networkConfig)"
"${gc[@]}" container node-pools describe apps --cluster="$cluster" --region="$region" \
  --format="yaml(config.workloadMetadataConfig,config.serviceAccount,config.labels)"
~~~

Use Google Groups for human access where configured, narrow roles and time-bound elevation. Never assume that a successful gcloud login grants Kubernetes cluster-admin.

## 5. Kubernetes Role example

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
    name: gke-staging-observers@example.com
    apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: Role
  name: app-observer
  apiGroup: rbac.authorization.k8s.io
~~~

For Google Groups for RBAC, enable the integration and replace the example address with the exact group email. Nest that group under gke-security-groups@YOUR_DOMAIN. Confirm propagation before testing and after revocation. Review Pod specs and Events for sensitive metadata even in read-only roles.

~~~bash
"${k[@]}" auth can-i list pods
require_denied() {
  local result rc=0
  result=$("${k[@]}" auth can-i "$@") || rc=$?
  if [[ $rc != 1 || $result != no ]]; then
    printf 'Expected explicit denial for %s\n' "$*" >&2
    return 1
  fi
}
for verb in get list watch; do
  require_denied "$verb" secrets
done
require_denied patch deployments.apps
require_denied create pods
require_denied get pods --subresource=log
~~~

These checks request authorization decisions without reading Secret data. Network errors and unexpected allows fail the test. A successful access review does not test admission. Keep diagnostics separate from application logs.

## 6. Control-plane access

Select approved GKE control-plane endpoint configuration and authorized management connectivity. Private nodes do not necessarily imply a private control-plane endpoint. Review Cloud DNS, firewall, authorized networks and any proxy or Connect Gateway design.

Use the gke-gcloud-auth-plugin with approved identities and avoid sharing static admin kubeconfigs.

## 7. Workload Identity Federation for GKE

Workload Identity Federation for GKE lets workloads use Kubernetes identity to obtain scoped Google Cloud credentials without distributing long-lived service account keys.

Two common patterns are:

- **Direct resource access:** Grant a supported Google Cloud resource role to the Kubernetes workload principal.
- **IAM service account impersonation:** Bind the workload principal to a dedicated IAM service account and annotate the KSA as required by that pattern.

The pool belongs to the cluster project. The same namespace and KSA name in another cluster sharing this pool can identify the same principal. Inventory matching identities before granting access. Separate trust domains and restrict who can create Pods or modify controllers using the KSA. The three exercises use distinct accounts to isolate their effects.

## 8. Direct workload principal IAM example

~~~bash
bucket=${APPROVED_SYNTHETIC_BUCKET:?}
[[ $bucket =~ ^[a-z0-9][a-z0-9.-]+[a-z0-9]$ ]]
number=${APPROVED_PROJECT_NUMBER:?}
pool="$project.svc.id.goog"
"${gc[@]}" storage buckets describe "gs://$bucket" --raw --format=json |
  jq -se --arg b "$bucket" --arg n "$number" 'if length != 1 then error("expected one JSON document") else .[0] end |
    .name == $b and (.projectNumber|tostring) == $n and
    .iamConfiguration.uniformBucketLevelAccess.enabled == true' >/dev/null
principal="principal://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/subject/ns/demo-staging/sa/reader-direct-79"
printf 'Bucket gs://%s  Role roles/storage.objectViewer  Member %s\n' "$bucket" "$principal"
~~~

This prints a proposal only. Supply the bare bucket name from the approved inventory. Use a new same-project bucket containing only synthetic objects with uniform bucket-level access enabled. Direct federated access requires this setting. Avoid changing ACL behavior on existing buckets. Verify the numeric project number and textual pool ID separately. Apply the single bucket-level binding through the IAM owner, preserving other bindings. Object Viewer permits listing and reading objects throughout this bucket.

Use a workload with Application Default Credentials and a known synthetic object. Compare its checksum without printing contents. Check storage.objects.create is absent using the bucket testIamPermissions API. Require an explicit permission denial for an unrelated KSA on the same known object. A timeout, missing object or invalid credential is inconclusive. Remove only the grant introduced for this test and verify loss of access after propagation.

## 9. Direct-access ServiceAccount and Deployment

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: reader-direct-79
  namespace: demo-staging
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: reader-direct-79
  namespace: demo-staging
spec:
  replicas: 2
  selector:
    matchLabels: {app: reader-direct-79}
  template:
    metadata:
      labels: {app: reader-direct-79}
    spec:
      serviceAccountName: reader-direct-79
      nodeSelector:
        workload_tier: applications
        iam.gke.io/gke-metadata-server-enabled: "true"
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: app
          image: REGION-docker.pkg.dev/PROJECT_ID/demo/app@sha256:REPLACE_WITH_REAL_DIGEST
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {memory: 256Mi}
          securityContext:
            allowPrivilegeEscalation: false
            runAsNonRoot: true
            capabilities:
              drop: ["ALL"]
~~~

This example targets the [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) Standard apps pool with GKE_METADATA. Use a verified digest, numeric nonroot user and a test client with bounded retries during metadata startup. Check the workload pool and both node labels. On Autopilot remove these Standard placement selectors and validate its managed constraints.

## 10. IAM service account impersonation

When direct access is unsupported or policy requires IAM service account identity, use a dedicated IAM service account with narrow resource roles, a precise workload identity binding and the KSA annotation:

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: reader-linked-79
  namespace: demo-staging
  annotations:
    iam.gke.io/gcp-service-account: demo-reader@PROJECT_ID.iam.gserviceaccount.com
~~~

Replace PROJECT_ID before sync. Enable the IAM Service Account Credentials API. Use these separate grants through the IAM owner for a same-project test.

| Target | Role | Member |
| --- | --- | --- |
| `demo-reader@PROJECT_ID.iam.gserviceaccount.com` | roles/iam.workloadIdentityUser | serviceAccount:PROJECT_ID.svc.id.goog[demo-staging/reader-linked-79] |
| Synthetic bucket | roles/storage.objectViewer | `serviceAccount:demo-reader@PROJECT_ID.iam.gserviceaccount.com` |

Use a separate copy of the Section 9 Deployment with a unique name and matching selector/template labels and serviceAccountName reader-linked-79. Leave this KSA without a direct bucket grant. Verify the expected principal in available audit evidence. Test the negative case with an unbound KSA. Remove temporary trust and resource grants after testing. Never export a service account key.

## 11. Secret Manager integration

Prefer Secret Manager API access using Workload Identity Federation or a supported Secret Manager CSI driver. Control access at the secret or project resource as appropriate, with least-privilege IAM, audit logging, rotation and reload tests.

Mounting secrets into Pods and synchronizing them into Kubernetes Secrets have different lifecycle and RBAC risks. Avoid committing secret values or exposing them in CI output.

## 12. Secret Manager CSI design

Enable the GKE Secret Manager add-on, Secret Manager API and workload identity. Grant roles/secretmanager.secretAccessor on just the synthetic secret to the Section 8 principal format ending in /sa/secret-reader-79. Replace PROJECT_ID and the image reference. Use a global synthetic secret with an enabled version 1 and an application that reports only whether it loaded the credential.

~~~yaml
apiVersion: v1
kind: ServiceAccount
metadata: {name: secret-reader-79, namespace: demo-staging}
---
apiVersion: secrets-store.csi.x-k8s.io/v1
kind: SecretProviderClass
metadata: {name: demo-79-gke, namespace: demo-staging}
spec:
  provider: gke
  parameters:
    secrets: |
      - resourceName: "projects/PROJECT_ID/secrets/demo-79/versions/1"
        path: "credential"
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: secret-reader-79, namespace: demo-staging}
spec:
  replicas: 1
  selector:
    matchLabels: {app: secret-reader-79}
  template:
    metadata:
      labels: {app: secret-reader-79}
    spec:
      serviceAccountName: secret-reader-79
      nodeSelector:
        workload_tier: applications
        iam.gke.io/gke-metadata-server-enabled: "true"
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: reader
          image: REGION-docker.pkg.dev/PROJECT_ID/demo/reader@sha256:REPLACE_WITH_REAL_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {memory: 256Mi}
          volumeMounts:
            - {name: material, mountPath: /var/run/demo, readOnly: true}
      volumes:
        - name: material
          csi:
            driver: secrets-store-gke.csi.k8s.io
            readOnly: true
            volumeAttributes:
              secretProviderClass: demo-79-gke
~~~

The file is /var/run/demo/credential. This version pin stays on version 1. Rotate by creating a new version, referencing it in a new class and updating the Pod template to trigger a rollout. Validate new authentication and rollback before retiring the old version. For automatic refresh, verify add-on version support, enable rotation, use a moving reference such as latest and test file reopening and application reload. Never cat the mount or log secret values. Keep the class and Pods in the same namespace.

## 13. Artifact Registry access

Artifact Registry pull authorization normally depends on the node's image-pull identity and repository permissions, while application Google API calls depend on workload identity.

Grant roles/artifactregistry.reader to the node identity on the required repository, including across project boundaries. Check node OAuth scopes and network reachability. Grant push only to protected CI identities, pull only to approved node identities, and use immutable digests. Review private network egress and regional repository availability.

## 14. Binary Authorization

Binary Authorization can enforce deployment policies using attestations or approved image constraints, subject to supported GKE modes and policy configuration. Pair it with provenance generation, signature verification and restricted CI permissions.

Compare two otherwise compliant digests, one attested by a trusted attestor and one without that attestation. Check project and cluster policy selection, exemptions and break-glass activity. DRYRUN_AUDIT_LOG_ONLY permits creation. Require an enforcement denial attributed to Binary Authorization. An image pull error or unrelated admission failure is inconclusive.

**Important:** Image signing alone does not enforce admission. Validate a negative test that an untrusted synthetic image is denied in the intended enforcement scope.

## 15. Pod Security Admission

Have the namespace owner merge the following labels into a dedicated test namespace after checking existing labels and exemptions. Use the tested Kubernetes minor for version labels. v1.33 is illustrative. Preserve existing enforcement and keep namespace writes outside application roles.

~~~yaml
apiVersion: v1
kind: Namespace
metadata:
  name: psa-lab-79
  labels:
    pod-security.kubernetes.io/warn: restricted
    pod-security.kubernetes.io/warn-version: v1.33
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/audit-version: v1.33
~~~

Warn and audit alone allow admission. Review warnings and audit annotations, then add enforce and enforce-version under the same prefix with the same level and minor through a reviewed change. Use server-side dry-run with a direct Pod fixture. A Deployment can be accepted while its Pods are denied. Existing Pods are not evicted by relabeling.

## 16. Workload securityContext

~~~yaml
securityContext:
  runAsNonRoot: true
  seccompProfile:
    type: RuntimeDefault
containers:
  - name: app
    image: REGION-docker.pkg.dev/PROJECT_ID/demo/app@sha256:REPLACE_WITH_REAL_DIGEST
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities:
        drop: ["ALL"]
~~~

This is a PodSpec fragment. Validate application write paths, user IDs and filesystem needs; use writable ephemeral volumes for required temporary data.

## 17. NetworkPolicy and admission governance

Enforce network isolation with a supported GKE dataplane and policy mode. Use approved admission policy tooling (such as Policy Controller/Gatekeeper or equivalent) for organization-specific constraints.

For workloads under default-deny egress, check the GKE metadata path. Current Dataplane V2 guidance lists 169.254.169.254/32 TCP 80 and 8080. For the documented non-V2 path on GKE 1.21.0-gke.1000 and later, check 169.254.169.252/32 TCP 988 and 987. Confirm the applicable version and allow only required paths, including DNS and approved API destinations. Test from the actual workload. Keep platform exceptions explicit and audited.

## 18. GitLab federation to Google Cloud

Use supported GitLab OIDC federation to Google Cloud Workload Identity Federation for CI workloads, with exact audience, issuer, attribute conditions and protected branch/environment restrictions.

Use a separate external provider for GitLab. For a GitLab.com push-only publisher, validate the issuer and exact ID-token audience in the provider, map google.subject to assertion.sub and restrict the provider condition. Replace the two sample IDs with approved stable identifiers. Check claim types against the deployed GitLab version without printing tokens.

~~~text
assertion.namespace_id == '12345' &&
assertion.project_id == '67890' &&
assertion.pipeline_source == 'push' &&
assertion.ref_type == 'branch' &&
assertion.ref == 'main' &&
assertion.ref_protected == 'true'
~~~

Limit the IAM binding to the intended mapped principal in the pool. Restrict which jobs can run on protected runners. Validate rejection of forks, merge requests, tags, unprotected refs and mismatched audiences. Use separate deployment trust with a protected environment and approvals. Keep Git repository authorization separate from Google Cloud credentials. A publisher needs no cluster-admin access.

## 19. Argo CD boundaries

Restrict Argo CD AppProjects by repository, namespace, destination cluster and cluster-scoped resource kinds. Protect Argo CD SSO, admin break-glass, repository credentials and signing configuration.

GitLab CODEOWNERS approval should be required for IAM-adjacent manifests, RBAC, policies and shared platform controllers. Record Git commit SHA and Argo CD sync revision for incident correlation.

## 20. Cloud Audit Logs

Google Cloud Audit Logs include Admin Activity, System Event, Policy Denied and Data Access categories with differing default availability, retention and cost behavior. Review which Data Access logs must be explicitly enabled.

GKE Kubernetes audit logs and Google Cloud IAM activity are related but not interchangeable. Confirm where required Kubernetes API audit events are delivered and how they are retained.

## 21. Cloud Logging queries

Select the staging project and a narrow test window in Logs Explorer. Replace REGION. Search Kubernetes API records without a severity threshold so successful activity remains visible.

~~~text
resource.type="k8s_cluster"
resource.labels.cluster_name="gke-staging"
resource.labels.location="REGION"
protoPayload.serviceName="k8s.io"
(log_id("cloudaudit.googleapis.com/activity") OR
 log_id("cloudaudit.googleapis.com/data_access"))
~~~

For Google Cloud operations use the relevant resource project and service. For example, investigate denied Secret Manager requests with the following separate query.

~~~text
protoPayload.serviceName="secretmanager.googleapis.com"
protoPayload.status.code=7
~~~

Admin Activity and System Event logs are generated by default. Most Data Access logs require explicit enablement. Confirm the service logs the tested method, audit exemptions, routing, retention and viewer permissions. Policy Denied is a distinct category. Do not expect every authorization error to appear there. An auth can-i review does not attempt the underlying read. Correlate timestamp, method, principal and resource with real synthetic activity.

Avoid exporting credentials, secret payloads or full authorization tokens to logging sinks.

## 22. Cloud Monitoring and Managed Prometheus

Use Cloud Monitoring for cluster, node, Pod, load balancer and Google Cloud service metrics. Managed Service for Prometheus supports Prometheus-style workload metrics with managed collection and querying.

Monitor:

- Control-plane/API access failures.
- Node Ready and available capacity by zone.
- Pod Pending, restarts, OOM and CPU throttling.
- Cluster DNS, ingress/Gateway and load balancer errors.
- Persistent Disk/Filestore latency and CSI failures.
- Workload identity/Secret Manager errors.
- Argo CD reconciliation drift.
- Upgrade progress and SLO regression.

For a synthetic app labeled app=demo-api in demo-staging, serve /metrics on the named metrics port (9090) in the Chapter 077 and 080 examples. Verify the instrumented image actually serves it. Restrict it to authorized scrapers. Ensure the endpoint exports demo_api_requests_total with a bounded code label. The [Chapter 077](077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md) readiness endpoint alone does not provide metrics.

~~~yaml
apiVersion: monitoring.googleapis.com/v1
kind: PodMonitoring
metadata: {name: demo-api-79, namespace: demo-staging}
spec:
  selector:
    matchLabels: {app: demo-api}
  endpoints:
    - port: metrics
      path: /metrics
      interval: 30s
~~~

Check managed collection, discovered targets, scrape health and fresh samples. Avoid user, session or request IDs as metric labels. For tracing, instrument request handling and propagate trace context through dependencies. Verify a synthetic trace across services with sampled, redacted attributes. Logging alone does not collect distributed traces.

## 23. SLO and alert design

| Service | Signal | Alert condition |
| --- | --- | --- |
| Application | Request success and latency | Error-budget burn |
| Node pool | Ready capacity | Below required headroom |
| DNS | Resolution errors | Sustained failures |
| Ingress | 5xx and unhealthy backends | User impact |
| Identity | Google API permission errors | Sustained auth failures |
| Secrets | Secret Manager access | Credential unavailable |
| GitOps | Degraded/OutOfSync | Prolonged drift |
| Storage | CSI attach/mount failures | Persistent workload impact |
| Upgrades | Node unavailable duration | Exceeds change threshold |

The example objective requires that 99.9% of eligible requests avoid HTTP 5xx over 30 days. At one million requests the error budget is 1,000. A 2% error ratio burns the budget at 20 times the sustainable rate. The example counter must include only eligible requests. The diagnostic alert uses a rolling five-minute window and requires over 1% errors and at least 100 estimated requests for two minutes. Tune thresholds and add long-window confirmation before paging.

~~~yaml
apiVersion: monitoring.googleapis.com/v1
kind: Rules
metadata: {name: demo-api-79, namespace: demo-staging}
spec:
  groups:
    - name: demo-api-79
      interval: 30s
      rules:
        - alert: DemoApiHighErrorRatio
          expr: |
            (
              sum(rate(demo_api_requests_total{code=~"5.."}[5m]))
              / sum(rate(demo_api_requests_total[5m])) > 0.01
            )
            and (sum(increase(demo_api_requests_total[5m])) >= 100)
          for: 2m
          labels:
            severity: warning
        - alert: DemoApiMetricsMissing
          expr: absent_over_time(demo_api_requests_total[10m])
          for: 2m
          labels:
            severity: warning
~~~

The ratio must exceed 1% with at least 100 estimated requests in the sliding window for two continuous minutes. At exactly 1% it stays clear. The missing series test uses a ten-minute lookback followed by a two-minute hold. A new evaluator with no history can start the hold immediately.

Managed Rules scope these expressions to the resource project, cluster and namespace. Reserve this metric name for the demo API. Ensure the application initializes its counters even during idle periods. Missing series differ from zero traffic. Check individual scrape failures separately. Configure the managed rule evaluator and alert delivery path and verify both firing and resolution.

## 24. GKE release channels and upgrades

Choose a supported release channel and maintenance policy based on compatibility and operational needs. Review target Kubernetes versions, version skew, deprecated APIs, admission webhooks, CNI/CSI, Argo CD and workload identity.

For Standard node pools, evaluate surge/blue-green upgrade support, PodDisruptionBudgets, quota, reservations, zone headroom and persistent volume topology. Autopilot upgrade operations follow its managed lifecycle and constraints.

## 25. Upgrade readiness commands

~~~bash
"${gc[@]}" container clusters describe "$cluster" --region="$region" \
  --format="yaml(currentMasterVersion,releaseChannel,maintenancePolicy,status)"
"${gc[@]}" container get-server-config --region="$region" \
  --format="yaml(channels,validMasterVersions,validNodeVersions)"
"${gc[@]}" container node-pools list --cluster="$cluster" --region="$region" \
  --format="yaml(name,version,locations,management,upgradeSettings,autoscaling)"
"${k[@]}" get nodes -o wide
"${k[@]}" get pdb -A
"${k[@]}" get validatingwebhookconfigurations,mutatingwebhookconfigurations
~~~

Use a separately authorized inventory reader for cluster-wide checks. Offered versions are candidates only. Confirm channel eligibility and supported control-plane and node skew. Test rendered manifests and webhooks against the target API in a disposable cluster, inspect historical deprecated API usage and verify a restore. Capture a baseline for identity, TLS, mounts, alert delivery and SLOs.

Manual upgrades begin immediately and ignore maintenance windows. During an approved window, verify a supported control-plane step before the canary node pool and then remaining pools. For a surge drain, GKE can force eviction after respecting PDB and graceful termination settings for up to one hour. Follow [Chapter 077](077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md) for zone-loss capacity and [Chapter 078](078-gke-networking-ingress-gateway-api-persistent-storage-gitops.md) for storage and route tests. Hold further rollout on failed probes, a blocked drain, missing telemetry or SLO regression. Escalate before the drain deadline and restore capacity. Do not assume an active operation can be cancelled.

Never assume a failed GKE control-plane upgrade can be rolled back by downgrading. Prepare supported forward repair, backup restoration or replacement-cluster migration.

## 26. Lab A — Security inventory

1. Verify project, region, cluster and GKE mode.
2. Review IAM bindings, Organization Policy and access paths.
3. Inventory Kubernetes ClusterRoleBindings.
4. Inspect node and workload service accounts.
5. Record Binary Authorization and admission posture.
6. Archive redacted evidence.

**Pass:** privilege boundaries are documented.

## 27. Lab B — Least-privilege Kubernetes RBAC

1. Create a synthetic staging observer group with a dedicated test user.
2. Grant namespace read-only permissions.
3. Verify allowed Pod list.
4. Verify denied Secret read and Deployment mutation.
5. Inspect Kubernetes audit evidence.
6. Revoke temporary test access.

**Pass:** least privilege is proven.

## 28. Lab C — Direct Workload Identity Federation

1. Create reader-direct-79 in the isolated demo-staging namespace.
2. Retrieve project number and workload pool.
3. Grant exact workload principal read access to synthetic bucket.
4. Deploy supported workload on WIF-enabled nodes.
5. Verify allowed read.
6. Verify missing write permission and unrelated KSA denial, then remove the disposable binding.

**Pass:** no JSON service account key is used.

## 29. Lab D — IAM service account impersonation

1. Create dedicated IAM service account.
2. Bind exact workload principal for impersonation.
3. Annotate reader-linked-79 and verify it has no direct grant.
4. Verify token exchange and allowed API call.
5. Test wrong KSA denial.
6. Remove the temporary trust and resource bindings.

**Pass:** trust is scoped to intended workload.

## 30. Lab E — Secret Manager access

1. Create synthetic Secret Manager secret.
2. Grant scoped access to workload principal.
3. Retrieve through supported API/CSI mechanism.
4. Verify unauthorized KSA denial.
5. Rotate secret and validate reload.
6. Confirm no secret value appears in logs.

**Pass:** secret lifecycle and access are controlled.

## 31. Lab F — Artifact Registry pull and CI push

1. Inspect repository permissions.
2. Configure scoped CI writer.
3. Configure approved node pull identity.
4. Push signed digest-pinned synthetic image.
5. Verify deployment.
6. Test an uncached digest in a separate disposable repository without a node grant. Confirm IAM denial before cleanup.

**Pass:** build and runtime permissions are separate.

## 32. Lab G — Binary Authorization enforcement

1. Review current policy in staging.
2. Sign/attest approved synthetic image.
3. Deploy approved digest.
4. Attempt untrusted synthetic digest.
5. Confirm denial in enforced scope.
6. Restore reviewed policy.

**Pass:** admission verifies trusted artifacts.

## 33. Lab H — Pod Security Admission

1. Stage the Section 15 labels on psa-lab-79 and verify exemptions.
2. Deploy a compliant nonroot Pod in psa-lab-79 with its own local ServiceAccount.
3. Dry-run privileged Pod.
4. Inspect warnings/audit.
5. Enable enforcement after compatibility review.
6. Repeat the direct Pod server-side dry-run and require a Pod Security denial.

**Pass:** restricted policy works without breaking platform add-ons.

## 34. Lab I — GitLab OIDC federation

1. Configure approved Google Cloud workload identity provider.
2. Restrict issuer/audience and protected branch claims.
3. Run short-lived CI authentication.
4. Verify permitted Artifact Registry action.
5. Verify provider denial for a test token from an unprotected branch. A skipped job alone proves no provider decision.
6. Remove test grants.

**Pass:** CI does not store static Google service account keys.

## 35. Lab J — Argo CD AppProject restrictions

1. Create restricted staging AppProject.
2. Register approved repository and namespace.
3. Sync permitted application.
4. Attempt unauthorized cluster-scoped resource.
5. Confirm denial.
6. Restore approved GitOps revision.

**Pass:** GitOps cannot bypass platform boundaries.

## 36. Lab K — Cloud Audit Logs

1. Review Admin Activity, Data Access and Policy Denied configuration.
2. Record an approved temporary IAM binding change and its API service.
3. Use an unbound test KSA to attempt access to the synthetic secret without logging any response body.
4. Locate both events in Logs Explorer.
5. Validate retention and alert routing.
6. Revert IAM change.

**Pass:** privileged and denied operations are auditable.

## 37. Lab L — Managed Prometheus

1. Configure approved managed collection.
2. Verify node/Pod/controller metrics.
3. Install the scoped scrape and rule examples, verify samples and create a workload SLO dashboard.
4. Generate sustained synthetic 5xx traffic above both thresholds. Separately interrupt only the test scrape.
5. Confirm each alert routes and resolves when the test stops.
6. Review metrics cardinality and cost.

**Pass:** monitoring detects service degradation.

## 38. Lab M — Deprecated API and add-on scan

1. Select supported target GKE version.
2. Inventory manifests, CRDs and admission webhooks.
3. Run approved deprecation scanner.
4. Add synthetic deprecated fixture.
5. Verify GitLab validation fails.
6. Migrate fixture to supported API.

**Pass:** compatibility blockers are caught before upgrade.

## 39. Lab N — Node upgrade rehearsal

1. Inspect node pool upgrade strategy and maintenance window.
2. Verify surge capacity, PDB and zone placement.
3. Confirm the control plane is compatible and rehearse the approved canary pool update.
4. Observe drain and replacement.
5. Verify CSI, ingress, identity and SLO.
6. Document recovery strategy.

**Pass:** node maintenance preserves required availability.

## 40. Lab O — Security and upgrade incident capstone

1. Use a disposable unbound KSA to reproduce the access failure.
2. Simulate separate admission denial.
3. Correlate Cloud Audit Logs, GKE events and Argo CD revision.
4. Restore reviewed IAM/GitOps state.
5. Verify positive/negative access and workload SLO.
6. Produce incident timeline and corrective actions.

**Pass:** recovery restores service without excessive permissions.

## 41. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | kubectl authentication fails | Auth plugin/identity | Repair client auth |
| 2 | kubectl Forbidden | IAM or RBAC | Verify subject and effective permissions |
| 3 | Google API AccessDenied | Principal, scope or deny policy | Verify resource and effective policy before changes |
| 4 | WIF token exchange fails | Wrong KSA/workload pool | Correct trust |
| 5 | IAM impersonation denied | Missing binding/annotation | Repair exact principal |
| 6 | Secret Manager access denied | IAM/resource path | Restore scoped access |
| 7 | Secret CSI mount fails | Driver/permissions/network | Inspect CSI |
| 8 | Secret rotation stale | Reload/refresh | Repair rotation |
| 9 | Artifact Registry pull fails | Node IAM/egress | Restore pull access |
| 10 | Binary Authorization rejects image | Missing attestation/policy | Verify artifact |
| 11 | Privileged Pod admitted | Admission not enforced | Correct policy scope |
| 12 | Argo CD sync denied | AppProject/admission | Fix reviewed manifest |
| 13 | Cloud Audit Logs missing | Category/sink configuration | Restore logging |
| 14 | Managed Prometheus no metrics | Collector/target | Repair scrape |
| 15 | Alert noise or high cost | Threshold/cardinality | Tune collection |
| 16 | Upgrade blocked | Deprecated APIs/webhooks | Migrate blockers |
| 17 | Node upgrade stalls | PDB/quota/surge | Restore capacity |
| 18 | Workload degrades post-upgrade | Add-on/runtime mismatch | Supported forward repair |

## 42. Runbook — GKE IAM/RBAC lockout

1. Identify affected principal, project and cluster.
2. Verify gcloud identity and auth plugin.
3. Inspect Google Cloud IAM and Kubernetes RBAC separately.
4. Use approved break-glass access if necessary.
5. Restore only required permissions.
6. Test allowed and denied actions.
7. Preserve audit evidence and revoke emergency elevation.

## 43. Runbook — Workload Identity Federation failure

1. Identify KSA, namespace, workload pool and target Google API.
2. Inspect node WIF support and workload placement.
3. Review exact IAM principal and optional impersonation binding.
4. Verify Secret Manager/resource permissions and network.
5. Restore scoped trust.
6. Validate authorized/denied calls.
7. Record RCA.

## 44. Runbook — supply-chain or admission incident

1. Identify image digest, signature/attestation and admission policy.
2. Stop unsafe promotions.
3. Verify trusted CI build provenance and Artifact Registry permissions.
4. Restore reviewed policy or approved signed image.
5. Validate denial of untrusted artifacts.
6. Confirm application SLO.
7. Record evidence and preventive controls.

## 45. Runbook — logging or monitoring outage

1. Determine whether Cloud Audit Logs, GKE logs or metrics are missing.
2. Inspect collection configuration, sinks and IAM.
3. Check Managed Prometheus target health and cardinality.
4. Restore collection without exposing secrets.
5. Generate synthetic audit event and application alert.
6. Verify routing, retention and budget.
7. Document coverage gap.

## 46. Runbook — GKE upgrade stalled

1. Freeze concurrent platform changes.
2. Inspect GKE operation, release channel and target version.
3. Record drain start and strategy. Check disruptionsAllowed, surge quota, spare nodes and storage topology. Escalate before forced eviction.
4. Check CRDs, admission webhooks and deprecated APIs.
5. Restore supported add-on compatibility and capacity.
6. Plan supported forward remediation or replacement cluster.
7. Validate identity, ingress, storage and SLO.
8. Record incident and approval.

## 47. Evidence template

~~~text
Change/incident ID:
GCP organization, project, region, cluster:
GKE mode, release channel and Kubernetes version:
Human IAM and Kubernetes RBAC:
Workload pool, KSA and IAM principal:
Secret Manager permission and rotation:
Artifact Registry digest and signature:
Binary Authorization policy and negative test:
Pod Security Admission / policy controller:
GitLab OIDC and Argo CD revision:
Cloud Audit Logs and GKE logs:
Managed Prometheus metrics and alerts:
Deprecated API scan and upgrade strategy:
Node upgrade result and measured SLO:
Approvers, owner and recovery evidence:
~~~

Do not archive access tokens, secret payloads, private keys or privileged kubeconfigs.

## 48. Scored operational readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| IAM and Kubernetes authorization | 20 | Positive/negative access |
| Workload Identity Federation and secrets | 20 | Scoped identity and rotation |
| Artifact trust and admission | 20 | Signed image and denial |
| Cloud Audit Logs and observability | 20 | Synthetic event and alert |
| Upgrade safety and recovery | 15 | Rehearsal and compatibility |
| Documentation and ownership | 5 | Evidence packet |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: static service account keys in workloads, unscoped cluster-admin, unauthorized secret access, unenforced required artifact admission, missing security audit evidence or unsupported upgrade without recovery plan.

## 49. Final acceptance checklist

- [ ] Google Cloud IAM and Kubernetes RBAC reviewed.
- [ ] Human authentication and break-glass access tested.
- [ ] Workload Identity Federation positive/negative tests passed.
- [ ] Secret Manager delivery and rotation verified.
- [ ] Artifact Registry access separated by identity.
- [ ] Binary Authorization or approved image trust enforced.
- [ ] Pod Security Admission and policy scope validated.
- [ ] GitLab OIDC federation and protected MRs reviewed.
- [ ] Argo CD AppProject restrictions verified.
- [ ] Cloud Audit Logs and GKE logging operational.
- [ ] Managed Prometheus and SLO alerts tested.
- [ ] Deprecated APIs and add-ons scanned.
- [ ] Node upgrade rehearsed with recovery plan.
- [ ] Fifteen labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five SRE runbooks validated.

## 50. Knowledge check

1. Why does Google Cloud IAM not replace Kubernetes RBAC?
2. What are the two common GKE Workload Identity Federation patterns?
3. Why is a KSA annotation alone insufficient for IAM impersonation?
4. How do Artifact Registry pull permissions differ from application API access?
5. Why does image signing not automatically enforce trusted deployments?
6. How do Pod Security Admission and Binary Authorization differ?
7. Which Cloud Audit Log categories may require additional configuration?
8. Why is Managed Prometheus cardinality a cost concern?
9. What must be validated before a GKE minor version upgrade?
10. Why is replacement-cluster recovery sometimes safer than attempting downgrade?

**Answer guide**

1. Review both authorization paths. A narrow namespace Role cannot override an IAM grant.
2. Grant a resource role directly to a workload principal or link a KSA to an IAM service account.
3. The link also requires an impersonation grant and the target account needs resource access.
4. The node pulls the image. The workload obtains credentials for its own API calls.
5. A verifier must enforce an applicable admission rule.
6. Pod Security evaluates Pod configuration. Binary Authorization evaluates image deployment policy.
7. Check Data Access settings, service coverage, routing and retention.
8. More distinct label sets increase time series and sample volume.
9. Check supported versions, deprecated APIs, add-ons, drains, capacity and restore evidence.
10. A tested replacement avoids depending on unsupported version reversal and still requires data and traffic recovery.

## 51. References

- [GKE security overview](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/security-overview)
- [GKE IAM access control](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Configure Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/workload-identity)
- [Secret Manager with GKE](https://docs.cloud.google.com/secret-manager/docs/secret-manager-managed-csi-component)
- [Binary Authorization](https://docs.cloud.google.com/binary-authorization/docs)
- [Artifact Registry](https://docs.cloud.google.com/artifact-registry/docs)
- [Cloud Audit Logs](https://docs.cloud.google.com/logging/docs/audit)
- [GKE observability](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/observability)
- [Managed Service for Prometheus](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus)
- [GKE release channels](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/release-channels)
- [GKE cluster upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes Pod Security Admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [Google Groups for RBAC](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/google-groups-rbac)
- [GKE audit logs](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/audit-logging)
- [Managed collection](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus/setup-managed)
- [Node upgrade strategies](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies)
- [Deployment pipeline federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
- [Uniform bucket-level access](https://docs.cloud.google.com/storage/docs/uniform-bucket-level-access)
- [Metadata server egress](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/network-policy)
- [Maintenance windows](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/maintenance-windows-and-exclusions)
- [Artifact Registry on GKE](https://docs.cloud.google.com/artifact-registry/docs/integrate-gke)
- [Binary Authorization enforcement modes](https://docs.cloud.google.com/binary-authorization/docs/reference/rest/Shared.Types/EnforcementMode)
- [GitLab ID token claims](https://docs.gitlab.com/ci/secrets/id_token_authentication/)
- [Cloud Storage bucket metadata](https://docs.cloud.google.com/storage/docs/bucket-metadata)
- [Bucket describe flags](https://docs.cloud.google.com/sdk/gcloud/reference/storage/buckets/describe)
- [Managed alert rules](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus/rules-managed)
- [Bucket API fields](https://docs.cloud.google.com/storage/docs/json_api/v1/buckets)

---

[Chapter 078](./078-gke-networking-ingress-gateway-api-persistent-storage-gitops.md) · [Chapter 080](./080-gke-enterprise-gitops-production-operations-disaster-recovery-capstone.md)
- [jq input handling and slurp mode](https://jqlang.org/manual/)
- [Prometheus absence and range functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)

---

[← Previous · 078](078-gke-networking-ingress-gateway-api-persistent-storage-gitops.md) · [GitOps index](../README.md) · [Next · 080 →](080-gke-enterprise-gitops-production-operations-disaster-recovery-capstone.md)
