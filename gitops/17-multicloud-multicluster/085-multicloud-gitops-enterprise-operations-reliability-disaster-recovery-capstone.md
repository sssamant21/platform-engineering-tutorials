# Chapter 085 — Multi-Cloud GitOps Enterprise Operations, Reliability and Disaster Recovery Capstone

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 17:** Multi-Cloud and Multi-Cluster GitOps — Final Capstone  
**Chapter:** 085 / 100  
**Audience:** SREs, Platform Engineers, DBREs, DevSecOps, Cloud Architects, Security Engineers and Incident Commanders

> **Safety:** Execute only in isolated non-production EKS, AKS and GKE environments with synthetic data, approved spending limits and a documented rollback. Never simulate a regional disaster by deleting a live cluster or database, changing public production DNS, disabling monitoring or compromising real credentials. All data recovery exercises must use disposable resources and independently verified backups.

## 1. Mission

Build and operate a governed GitOps fleet spanning Amazon EKS, Azure AKS and Google GKE. Demonstrate reproducible infrastructure, secure cluster onboarding, signed artifact promotion, progressive delivery, least-privilege identity, cross-cloud observability, controlled incident response and tested disaster recovery.

Integrate the previous chapters:

- 081 — Multi-cloud architecture, governance and platform foundations.
- 082 — ApplicationSets, fleet placement and progressive deployment governance.
- 083 — Workload identity, secrets, network security and policy enforcement.
- 084 — Observability, SLOs, incident response and cross-cloud disaster recovery.

**Definition of done:** A reviewer can trace an approved change from GitLab through each fleet deployment, reproduce the infrastructure, verify security boundaries, measure SLO and error-budget impact, and restore a synthetic stateful service in an independent recovery environment within explicitly accepted RPO/RTO.

## 2. End-to-end reference architecture

~~~text
              Protected GitLab source and GitOps MRs
                             |
                tests / SBOM / signature / policy
                             |
                 immutable approved image digest
                             |
                 authoritative fleet inventory
                             |
           Management cluster (Argo CD)
           AppProject + two ApplicationSets
                    Applications
               application controller
                     /       |       \
                 EKS        AKS       GKE
                  |          |         |
              identity    identity   identity
              + secrets   + secrets  + secrets
                  |          |         |
             NetworkPolicy + admission controls
                     \       |       /
                      telemetry + SLOs
                             |
                   incident command / DR
                             |
           isolated recovery cluster + restored data
                             |
                  verified traffic cutover
~~~

Use Terraform or an approved IaC tool for cloud infrastructure, GitLab for validation and artifact creation, Argo CD for delegated Kubernetes desired state, and cloud-native IAM for provider resources. Avoid controller ownership conflicts.

## 3. Capstone deliverables

| Deliverable | Evidence |
| --- | --- |
| Fleet inventory | Provider, region, cluster, tenant, environment, owner |
| Infrastructure | Reviewed IaC plan and reproducible staging clusters |
| GitLab pipeline | Protected OIDC, tests, SBOM, signed digest |
| GitOps | AppProjects, ApplicationSets, bounded target counts |
| Security | Workload identity, secrets, RBAC, NetworkPolicy, admission |
| Reliability | User-facing SLO, burn alerts, local and aggregate telemetry |
| Storage | Backup catalog, integrity check, independent restore |
| Disaster recovery | Recovery infrastructure, data fencing, measured RPO/RTO |
| Operations | Incident timeline, runbooks, approvals, cost report |
| Acceptance | Scored assessment and signed critical control gates |

## 4. Reference repository

~~~text
multi-cloud-capstone/
  infrastructure/
    aws/
    azure/
    gcp/
    shared/
  fleet/
    inventory/
    schemas/
    policies/
    applicationsets/
    appprojects/
  applications/
    demo-api/
      base/
      overlays/
        eks-staging/
        aks-staging/
        gke-staging/
  ci/
    terraform-validate.sh
    inventory-validate.sh
    manifest-validate.sh
    image-verify.sh
    fleet-target-check.sh
    slo-gate.sh
  observability/
    otel/
    prometheus/
    dashboards/
    alerts/
  disaster-recovery/
    backup/
    restore/
    cutover/
    failback/
  runbooks/
  evidence/
    acceptance-report.md
~~~

This is a project layout to implement. Supply the overlays, scripts, policy and application in a separate approved capstone repository. The following examples use the central topology and [Chapter 082](082-multicluster-argocd-applicationsets-fleet-placement-progressive-deployment-governance.md) IDs. Use fresh staging targets so earlier examples cannot own the same resources. The isolated recovery cluster uses its own approved registration and release path. Keep the single-writer database and recovery environment under separate platform control, outside both rollout selectors.

Do not commit kubeconfigs, tokens, private keys, Terraform state, decoded Secrets or database dumps.

## 5. Prerequisites

- Isolated AWS, Azure and Google Cloud staging subscriptions/projects/accounts.
- Approved regional EKS, AKS and GKE clusters, or approved IaC for provisioning.
- GitLab protected branches, CODEOWNERS and short-lived OIDC federation.
- Argo CD/ApplicationSet controller version and CRDs recorded.
- Restricted AppProjects, cluster registration and inventory validation.
- Supported workload identity on all three providers.
- Provider-specific secret managers, CSI/external-secret integration.
- Enforced Kubernetes RBAC, Pod security, image trust and NetworkPolicy.
- Approved synthetic stateful application and application-consistent backups.
- Metrics, logs, traces, audit and alert routing.
- Recovery target, private connectivity, DNS and capacity budget.
- Incident commander, recovery lead, approver and teardown owner.

## 6. Environment preflight

Use a trusted, single-file kubeconfig. Verify the active cloud principal, account, region, cluster resource ID, CA trust and billing owner independently. For an existing cluster, supply its approved context, HTTPS endpoint and kube-system namespace UID from an independent inventory. Set PLANE to management for the Argo CD host or workload for a staging target. A read-only operator runs this Bash script separately for each cluster after provisioning.

Use jq and supply EXPECTED_SERVER from independent inventory. Match the full HTTPS URL including any explicit port. This example rejects TLS name and proxy overrides. Verify the CA and credentials independently before use.

Use [jq slurp mode](https://jqlang.org/manual/) to reject empty or combined responses. The minified kubeconfig must contain one context linked to one named user and one cluster. This checks local references only. Verify the authenticated principal separately.

~~~bash
set -euo pipefail
: "${KUBECONFIG:?}" "${LAB_CONTEXT:?}" "${EXPECTED_SERVER:?}" "${SYSTEM_UID:?}" "${PLANE:?}"
[[ "$PLANE" == management || "$PLANE" == workload ]]
k=(kubectl --kubeconfig "$KUBECONFIG" --context "$LAB_CONTEXT")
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
uid=$("${k[@]}" get namespace kube-system -o jsonpath='{.metadata.uid}')
[[ "$uid" == "$SYSTEM_UID" ]]
if [[ "$PLANE" == management ]]; then
  "${k[@]}" -n argocd get applicationsets.argoproj.io,applications.argoproj.io,appprojects.argoproj.io
else
  "${k[@]}" get nodes
  "${k[@]}" get storageclasses,csidrivers
fi
~~~

Stop on any mismatch. For newly provisioned clusters verify identity and enroll the UID under independent review first. These read checks do not authorize deployment.

## 7. Fleet inventory and source of truth

~~~yaml
clusters:
  - id: eks-staging
    server: https://eks-staging.example.invalid
    lifecycle: active
    provider: aws
    environment: staging
    region: us-east-1
    tenant: shared
    cohort: canary
    owner: platform-sre
    approved: true
  - id: aks-staging
    server: https://aks-staging.example.invalid
    lifecycle: active
    provider: azure
    environment: staging
    region: eastus
    tenant: shared
    cohort: wave-2
    owner: platform-sre
    approved: true
  - id: gke-staging
    server: https://gke-staging.example.invalid
    lifecycle: active
    provider: gcp
    environment: staging
    region: us-central1
    tenant: shared
    cohort: wave-2
    owner: platform-sre
    approved: true
~~~

Replace reserved URLs consistently before use. The registration name equals its unique ID. Require a short DNS label that survives normalization unchanged. Reject duplicate IDs, servers and rendered resource ownership. Keep cluster resource IDs, management context and approval history in protected inventory. Resolve the YAML approval Boolean to the string "true" on registration labels. Compare every record with the real registered API endpoint, credential owner and approval status.

## 8. Terraform and cloud ownership

Treat aws, azure and gcp as separate Terraform root modules. This example assumes shared contains reusable child modules. Pin module sources and commit reviewed provider lock files for each root. In a clean checkout on an isolated runner, perform static checks without initializing remote state.

~~~bash
set -euo pipefail
terraform -chdir=infrastructure fmt -check -recursive
for provider in aws azure gcp; do
  root="infrastructure/$provider"
  terraform -chdir="$root" init -backend=false -lockfile=readonly -input=false
  terraform -chdir="$root" validate
done
~~~

Initialization can still download providers and modules. Validate shared modules through consuming roots. Run a separate plan job with an approved encrypted backend, locking and distinct state per provider and environment. Check the cloud identity, workspace, deletion impact, private networking, capacity and cost. Apply only the independently approved saved plan. Restrict access to plans and state. Validation alone cannot prove account access, quota or reproducibility.

## 9. Argo CD topology decision

Choose central, regional or per-cluster Argo CD based on trust, latency, network reachability, recovery time and blast radius. Central controllers are operationally simpler but may become a shared failure domain.

Document controller owner, backup, registration credential recovery, repository access and break-glass path. A remote cluster must remain able to serve existing workloads during a central controller outage.

## 10. ApplicationSet governance

Bootstrap demo-staging and the Section 11 project first. The EKS canary uses the candidate commit. The explicit list keeps AKS and GKE at the previous release. Replace both example SHAs with reviewed GitOps commits and the repository URL with the approved source. Each overlay must render a named Deployment and ClusterIP Service in demo-staging, using the approved immutable image for that release.

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: capstone-canary
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions: ["missingkey=error"]
  syncPolicy:
    applicationsSync: create-update
    preserveResourcesOnDeletion: true
  generators:
    - clusters:
        selector:
          matchLabels:
            argocd.argoproj.io/secret-type: cluster
            platform.example.com/tenant: shared
            platform.example.com/lifecycle: active
            platform.example.com/environment: staging
            platform.example.com/cohort: canary
            platform.example.com/approved: "true"
  template:
    metadata:
      name: 'capstone-{{ .nameNormalized }}'
      namespace: argocd
      labels:
        cohort: canary
    spec:
      project: capstone-staging
      source:
        repoURL: https://gitlab.example.com/platform/gitops.git
        targetRevision: "1111111111111111111111111111111111111111"
        path: applications/demo-api/overlays/{{ .nameNormalized }}
      destination:
        server: '{{ .server }}'
        namespace: demo-staging
~~~

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: capstone-wave-2
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions: ["missingkey=error"]
  syncPolicy:
    applicationsSync: create-update
    preserveResourcesOnDeletion: true
  generators:
    - list:
        elements:
          - clusterName: aks-staging
            server: https://aks-staging.example.invalid
          - clusterName: gke-staging
            server: https://gke-staging.example.invalid
  template:
    metadata:
      name: 'capstone-{{ .clusterName }}'
      namespace: argocd
      labels:
        cohort: wave-2
    spec:
      project: capstone-staging
      source:
        repoURL: https://gitlab.example.com/platform/gitops.git
        targetRevision: "2222222222222222222222222222222222222222"
        path: applications/demo-api/overlays/{{ .clusterName }}
      destination:
        server: '{{ .server }}'
        namespace: demo-staging
~~~

Verify effective create-update behavior including the controller policy and override settings. It can leave Applications behind after target removal. The preservation option prevents adding the Argo CD resource deletion finalizer to new Applications. Inspect existing finalizers. Parent deletion can still garbage-collect Applications. Restrict manual sync, pruning, override and registration edits.

Before applying and before each manual sync, compare the rendered and existing Applications with the protected inventory. Require EKS only for canary and AKS plus GKE only for wave-2. The list ignores registration labels. Check lifecycle and approval independently for both sets. Block overlap, stale targets and substitutions even when counts match. Verify each name, server, namespace, owner, overlay, commit, project and rendered resource identity.

## 11. AppProject restrictions

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: capstone-staging
  namespace: argocd
spec:
  sourceRepos:
    - https://gitlab.example.com/platform/gitops.git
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

Use the exact server URLs in Section 7. Platform owners manage namespaces, identity, policy, storage and monitoring resources separately. Enforce allowed Pod identities, volume sources, Service exposure and explicit namespaces through remote permissions and admission. Prevent bypass through other projects or direct edits.

## 12. Protected delivery pipeline

~~~text
Source MR -> unit/integration tests
          -> build immutable image
          -> generate SBOM and scan that digest
          -> sign approved digest
          -> GitOps staging MR
          -> inventory and policy checks
          -> canary reconcile
          -> SLO and security acceptance
          -> approved wave-2 MR
          -> verify actual imageID
~~~

Bind short-lived job tokens to the approved issuer, audience and project/ref subject using the provider's supported conditions. Require protected runners, restricted pushes and independent approval. Pass the verified digest through the pipeline and recheck provenance against the source commit before each GitOps MR. Avoid static AWS keys, Azure client secrets and Google service account JSON keys.

## 13. Artifact portability

Use a single verified image digest across EKS, AKS and GKE. If replicating into ECR, ACR and Artifact Registry, verify digest equivalence and signature/provenance trust after replication.

For multi-platform images, verify the signed index includes the intended child manifest for each node architecture. Trace the actual runtime identifier to that manifest. A Pod imageID string can differ from the index digest. Test pulls with the recovery node identity and a cold cache.

Measure registry egress, image pull time and failure behavior. A digest in Git is not enough if the recovery region cannot access the image.

## 14. Identity controls

| Provider | Workload identity | Secrets |
| --- | --- | --- |
| EKS | EKS Pod Identity or IRSA | AWS Secrets Manager |
| AKS | Microsoft Entra Workload ID | Azure Key Vault |
| GKE | Workload Identity Federation | Google Secret Manager |

Grant only required synthetic resource reads. Test unauthorized writes and cross-namespace access denial. Identify the actual caller from audit evidence. Separate failed credential exchange, denied resource access and private network errors. Check for node credential fallback, shared workload pools and same-name KSAs across clusters as in [Chapter 083](083-multicloud-workload-identity-secrets-network-security-policy-enforcement.md).

## 15. Kubernetes authorization

Use namespace-scoped Roles/RoleBindings and restricted Argo CD controller access. Protect AppProjects, cluster Secrets, admission policies and shared Gateway resources from application teams.

Record positive and negative authorization tests for each provider.

## 16. Network isolation

Verify each cluster's CNI/network policy implementation supports enforcement. Standard Kubernetes NetworkPolicies combine allowed traffic additively for each direction. A new default-deny policy cannot cancel an existing broad allow. Inspect all policies selecting the source for egress and destination for ingress, then test both allowed and blocked flows. Deploy deny-by-default rules only after allowing required DNS, ingress, metrics, identity and secret endpoints.

Cloud firewall controls and Kubernetes NetworkPolicy operate at different layers. Verify both with real traffic tests.

## 17. Admission and supply-chain security

Enforce Pod Security Admission and supported image signature/attestation policy. Start with audit/warn and stage denial tests before production enforcement.

Verify an approved signed digest is admitted and an untrusted synthetic digest is rejected. Document exception approval and expiry.

## 18. Secret rotation

Create synthetic provider secrets, grant scoped access, rotate versions and verify application reload. Check for secret leakage into logs, GitLab artifacts, Pod environment dumps and monitoring.

Use nonsecret version markers to measure refresh and application adoption. Recreate Pods using environment variables. Keep a valid uncompromised fallback only through the approved grace period. Verify retirement at the consuming service.

## 19. Multi-cloud telemetry

Use the bounded [Chapter 084](084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) labels including provider, cluster_id, region, environment, namespace and service_name. Keep commit IDs in deployment events. Review tenant cardinality and residency. Use provider-local alerts, independent external probes and aggregate dashboards.

Avoid a single central observability endpoint as the only outage detection path. Preserve audit records in approved jurisdictions.

## 20. SLOs and error budgets

~~~text
Availability = eligible successful requests / all eligible requests
Error budget fraction = 1 - approved SLO target
Burn rate = observed error fraction / error budget fraction
~~~

Define service-specific availability and latency objectives, exclusions, reporting windows, synthetic checks and owner approvals.

For Prometheus counters, apply rate to each original series before summing so resets remain visible. Keep the cluster label for per-cluster checks. For raw request counts, sum successful and eligible counts separately across the same interval before dividing. Inspect every cluster separately. For 100,000 eligible requests a 99.9% objective permits 100 failures. At 200 failures the observed burn is 2×. Missing series and zero traffic leave availability unknown. A short drill cannot establish a 30-day result.

## 21. Fleet promotion gates

Promotion must halt on unexpected target count, unauthorized destination, untrusted digest, failed synthetic check, elevated error-budget burn, missing data backup, degraded dependency or unreconciled drift.

Use [Chapter 082](082-multicluster-argocd-applicationsets-fleet-placement-progressive-deployment-governance.md)'s wave_ready check with capstone Application names and independently approved URLs. Require fresh successful evidence for the candidate digest and Git revision over the agreed window. For this lab retain the illustrative ten-minute canary gate, at least 100 probes per target, less than 1% failed probes and evidence at most 60 seconds old. This release check complements the rolling SLO and [Chapter 084](084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) burn alerts. Measure reconciliation time from approval to successful sync separately from the post-sync observation window.

After approval, change only the wave-2 pin to the verified candidate, review both overlays and manually sync those two Applications. Start a new common ten-minute window once both wave-2 syncs have succeeded. Recheck the same gates against both targets. Keep watching the EKS canary independently. If a target fails, stop remaining work. Confirm data compatibility before reverting the affected pins and manually synchronizing. Do not assume Git reversion reverses a migration.

## 22. Data protection and recovery

Select application-consistent backup methods appropriate for the database, filesystem and provider. A Kubernetes VolumeSnapshot alone may be only crash-consistent.

Keep a UTC ledger of sequenced durable synthetic commits outside the source failure domain. Compare a canonical logical checksum and invariants at the last contiguous recovered point. Investigate gaps, duplicates and any acknowledgements during the interruption. Test access to copies, credentials and encryption keys without the primary provider. A provider-specific snapshot may require an application-native export to restore across clouds.

For the stopped-write drill, measure the gap from the verified recovery point to service disruption. Measure downtime from disruption through validated client service after cutover. Include detection, approval and provisioning time. Report restore duration separately. Follow [Chapter 084](084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) for clock checks and evidence. Run its score_dr example for this stopped-write drill. Preserve raw timestamps and separate restore duration from client recovery. A timely restore with an unfenced writer fails.

## 23. Cross-cloud recovery dependencies

~~~text
Cloud account/project and quota
          |
VPC/VNet, routing and private DNS
          |
Kubernetes cluster and node capacity
          |
Cloud IAM / workload identity
          |
Artifact registry / secret manager
          |
Argo CD / policy / ingress
          |
Storage / database recovery
          |
Application and synthetic tests
          |
Traffic cutover and monitoring
~~~

A second cluster is not disaster recovery without data, identity, networking and traffic continuity.

## 24. Writer fencing and split-brain prevention

For stateful primary/standby systems, fence the old writer before promoting the recovery writer. Validate replication lag, committed transaction durability, recovery point and application consistency.

Require a storage or database fence that persists through reconnection. Verify the original writer, workers and scheduled jobs cannot commit. DNS changes cannot provide that guarantee. If fencing or data integrity is uncertain, remain read-only and escalate. After any recovery writes, reconcile from the current authoritative writer before reversing traffic.

## 25. Operational acceptance targets

Illustrative staging goals, subject to business approval:

| Measure | Example target |
| --- | --- |
| API availability | 99.9% rolling 30 days |
| API latency | 99% within 500 ms |
| Fleet reconciliation | 99% of approved changes within 10 minutes |
| RPO | 15 minutes or less |
| RTO | 60 minutes or less |
| Unauthorized secret access | Denied |
| Unsigned image admission | Denied |
| Unapproved production placement | Denied |

These are examples, not provider guarantees. Measure actual results and document any gap.

Give each drill an owner, healthy baseline, scope, time limit and rollback. Use one disposable fault at a time. Stop on unexpected impact, missing safety evidence or uncertain write ownership. Restore baseline between exercises. For greenfield environments complete Lab B provisioning before live Lab A checks. Prepare the synthetic artifact and monitoring before any promotion.

## 26. Lab A — Fleet baseline and ownership

1. Inventory EKS, AKS and GKE staging clusters.
2. Verify cloud account, region and Kubernetes context.
3. Record cluster owner, environment and tenant.
4. Check Argo CD cluster registrations.
5. Validate cost and quota limits.
6. Archive redacted evidence.

**Pass:** no unmanaged or unapproved cluster target.

## 27. Lab B — Reproducible infrastructure

1. Pin Terraform providers and modules.
2. Initialize secure remote state.
3. Run format, validate and reviewed plan.
4. Compare plan with cloud inventory.
5. Apply only approved staging changes.
6. Rebuild an isolated target from the same reviewed inputs and verify a follow-up plan has no unexplained drift.

**Pass:** infrastructure can be recreated from code.

## 28. Lab C — Private API and network reachability

1. Verify private Kubernetes API access for all clusters.
2. Resolve API DNS from approved controller network.
3. Inspect firewall, NAT and routes.
4. Test certificate trust.
5. Simulate one disposable connectivity failure.
6. Restore without exposing public APIs.

**Pass:** remote GitOps access is controlled.

## 29. Lab D — Cluster registration and revocation

1. Select supported cloud auth method.
2. Register disposable staging cluster with scoped RBAC.
3. Verify Argo CD connectivity.
4. Test unauthorized API operation denial.
5. Rotate test access. Verify denial of renewal under old trust and account for existing sessions through expiry.
6. Restore approved access.

**Pass:** cluster registration is reversible and least-privileged.

## 30. Lab E — ApplicationSet placement

1. Mirror the reviewed canary labels on EKS. Confirm the exact AKS and GKE registrations.
2. Render both Section 10 sets in isolation and compare every target with Section 7.
3. Substitute an unauthorized endpoint in an offline copy without changing the count. Require rejection.
4. Add a canary label to the AKS fixture. Require rejection of conflicting ownership.
5. Apply only the approved configuration with automatic sync disabled.
6. Verify three exact live targets and no stale owners before authorizing sync.

**Pass:** no unapproved placement.

## 31. Lab F — GitLab artifact pipeline

1. Build synthetic application.
2. Generate SBOM and scan.
3. Sign immutable image digest.
4. Verify signature in CI.
5. Create protected GitOps MR.
6. Record image digest and approver.

**Pass:** artifact provenance is traceable.

## 32. Lab G — Progressive multi-cloud deployment

1. Manually sync the candidate only to EKS while AKS and GKE retain the verified baseline.
2. Verify health, ingress and SLO.
3. Require independent approval of the AKS/GKE revision change after the Section 21 gate.
4. Reconcile second cohort.
5. Verify runtime provenance and repeat the health gate for both wave-2 targets.
6. Archive promotion evidence.

**Pass:** rollout order is governed.

## 33. Lab H — Rollback and release halt

1. Introduce synthetic canary regression.
2. Trigger SLO alert.
3. Halt wave-2.
4. Revert the canary pin through review and manually sync only EKS.
5. Validate service and data integrity.
6. Document change failure and recovery time.

**Pass:** failure does not propagate fleet-wide.

## 34. Lab I — EKS workload identity

1. Configure synthetic KSA with IRSA or Pod Identity.
2. Grant exact AWS resource read.
3. Verify allowed call.
4. Verify denied write.
5. Inspect audit logs.
6. Revoke test trust.

**Pass:** no static AWS credentials.

## 35. Lab J — AKS workload identity

1. Verify AKS OIDC issuer and Entra federation.
2. Bind the exact issuer, subject and audience to the annotated KSA and label the Pod template for Workload ID.
3. Grant scoped Key Vault access.
4. Verify allowed read.
5. Verify denied unrelated access.
6. Remove test federation.

**Pass:** short-lived Azure workload identity works.

## 36. Lab K — GKE workload identity

1. Verify Workload Identity Federation support.
2. Create synthetic KSA.
3. Grant scoped Secret Manager read.
4. Verify authorized call.
5. Verify unauthorized KSA denial.
6. Revoke IAM grant.

**Pass:** Google Cloud access is least-privileged.

## 37. Lab L — Secrets, NetworkPolicy and admission

1. Create synthetic secrets in all three providers.
2. Verify approved CSI/external-secret delivery.
3. Rotate secrets and verify reload.
4. Test allowed/denied Pod traffic.
5. Use separate server-side Pod dry runs for privilege and signature violations. Verify each denial source and an allowed control. Record unsupported tests as pending.
6. Verify audit events.

**Pass:** layered security controls are enforced.

## 38. Lab M — Observability and SLO burn

1. Deploy provider-local metrics/logging.
2. Configure aggregated dashboards.
3. Run synthetic API checks.
4. Trigger controlled 5xx errors.
5. Exercise both [Chapter 084](084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) alert windows and a missing-counter case. Confirm cluster attribution and routing.
6. Restore and record recovery.

**Pass:** user impact is detected.

## 39. Lab N — Application-consistent backup

1. Generate synthetic stateful dataset.
2. Quiesce or use database-native consistent backup.
3. Record recovery point and checksum.
4. Restore to independent namespace/PVC.
5. Validate data and application behavior.
6. Record the verified point and restore duration. Measure end-to-end downtime in Lab P.

**Pass:** backup is demonstrably recoverable.

## 40. Lab O — Recovery infrastructure bootstrap

1. Provision isolated recovery project/account/region.
2. Restore private networking and cluster capacity.
3. Reestablish workload identities and secret access.
4. Fence competing controllers. Bootstrap a separate restricted recovery project with sync and pruning held.
5. Verify signed image availability.
6. Verify the recovered application read-only with migrations and scheduled jobs held. Confirm independence from the source cloud.

**Pass:** recovery environment is independent.

## 41. Lab P — Cross-cloud failover

1. Select the approved target in a different cloud. Record the actual interruption time.
2. Verify backup/replication freshness.
3. Fence synthetic primary writer.
4. Follow Section 51. Prove fencing and validate restored data before promotion.
5. Shift synthetic traffic through approved DNS/route.
6. Validate user journey, data integrity and SLO.
7. Compare the verified gap and downtime with approved objectives. Preserve any breach in the report.

**Pass:** failover is data-safe and measured.

## 42. Lab Q — Controlled failback

1. Confirm original environment recovery.
2. Validate authoritative data source.
3. Replicate recovery writes back to the isolated original site.
4. Quiesce and fence the recovery writer, verify final catch-up and promote the original site only after integrity checks.
5. Shift traffic in controlled stages.
6. Verify no split-brain and record evidence.

**Pass:** failback preserves consistency.

## 43. Lab R — Integrated SRE game day

1. Inject the selector error in an offline proposal and verify the placement gate stops it.
2. Simulate a scoped cloud identity denial and an ingress 5xx fault in separate staging trials.
3. Declare incident and assign command roles.
4. Correlate GitLab, Argo CD, metrics, logs and audit.
5. Contain rollout and restore service safely.
6. Verify backups, recovery readiness and SLO.
7. Produce RCA, FinOps report and acceptance sign-off.

**Pass:** the team demonstrates controlled fleet operations and accounts for all temporary resources.

After the last drill, stop test traffic and scheduled work. Preserve redacted evidence and required recovery copies. Have the teardown owner verify each resource against the approved staging inventory. Inspect Application finalizers and retained workloads before retiring controllers. Revoke temporary trust and confirm expired sessions cannot renew. Review the IaC removal plan for shared dependencies and storage retention before approving cleanup. Check residual load balancers, disks, snapshots and ongoing charges in each cloud.

## 44. Troubleshooting — twenty scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Terraform plan changes unexpected resources | State/config drift | Stop and review |
| 2 | Cluster API unreachable | Private routing/DNS | Restore approved path |
| 3 | Argo CD cluster Unknown | Auth/TLS/API | Verify registration |
| 4 | ApplicationSet targets wrong cluster | Bad selector/labels | Freeze and correct |
| 5 | Generated Application count spikes | Matrix expansion | Bound generator |
| 6 | AppProject rejects sync | Destination restriction | Review allowlist |
| 7 | EKS workload AccessDenied | IRSA/Pod Identity trust | Repair exact role |
| 8 | AKS token exchange fails | Entra issuer/subject | Repair federation |
| 9 | GKE WIF fails | Principal/pool/IAM | Repair scoped binding |
| 10 | Secret CSI mount fails | Driver/IAM/network | Inspect dependencies |
| 11 | Secret rotation not observed | Reload/cache | Restart safely |
| 12 | NetworkPolicy ignored | CNI unsupported | Verify dataplane |
| 13 | DNS blocked by default-deny | Egress rule | Allow required DNS |
| 14 | Signed image rejected | Attestation/policy | Validate provenance |
| 15 | Registry pull fails in recovery | IAM/egress/missing digest | Restore artifact |
| 16 | Canary 5xx increases | App regression | Halt and rollback |
| 17 | Fleet telemetry missing | Collector/exporter | Restore local alerts |
| 18 | Backup restore inconsistent | Wrong backup semantics | Choose verified point |
| 19 | Two writers active | Missing fencing | Stop writes immediately |
| 20 | DNS cutover incomplete | TTL/cache/health | Validate routing |

## 45. Runbook — multi-cloud cluster access incident

1. Identify provider, cluster, environment and owner.
2. Confirm API endpoint, DNS, TLS and private network path.
3. Inspect cloud authentication and Kubernetes RBAC.
4. Restore scoped access without opening public endpoints.
5. Verify Argo CD dry-run sync and audit.
6. Record incident and credential rotation.

## 46. Runbook — ApplicationSet placement incident

1. Block new syncs and promotions. Review in-flight operations and isolate unauthorized destinations without deleting the parent.
2. Capture inventory, labels, generator and generated target list.
3. Identify unauthorized or duplicate destinations.
4. Inspect owner references, finalizers, pending deletes and storage retention before selector changes.
5. Correct placement through review. Explicitly retire stale Applications after protecting data.
6. Verify expected target count and project restrictions.
7. Document blast radius.

## 47. Runbook — identity or secret outage

1. Identify KSA, cloud identity and secret backend.
2. Inspect EKS/AKS/GKE trust mechanism.
3. Separate IAM denial from private network failure.
4. Restore exact least-privilege permissions.
5. Validate secret version, rotation and reload.
6. Verify unauthorized access remains denied.
7. Preserve audit logs.

## 48. Runbook — multi-cloud release regression

1. Identify signed digest, GitLab MR and affected wave.
2. Stop further promotions.
3. Correlate Argo CD health and user-facing SLO.
4. Verify migration compatibility, revert affected pins under review and manually sync the affected Applications.
5. Verify actual imageID and data integrity.
6. Record recovery time and error budget impact.
7. Update release gates.

## 49. Runbook — observability outage

1. Identify lost metrics, logs, traces or audit sources.
2. Confirm provider-local alerts remain active.
3. Inspect collectors, queues, TLS and egress.
4. Restore secure telemetry pipeline.
5. Generate synthetic event and verify ingestion.
6. Document evidence gaps.
7. Update capacity and retention.

## 50. Runbook — data restore failure

1. Identify source dataset, backup point and recovery target.
2. Protect original data and audit evidence.
3. Check IAM, encryption keys and backup format.
4. Restore into isolated storage.
5. Validate checksum and application consistency.
6. Record the verified point and restore duration. Assess full downtime after client recovery.
7. Update backup controls.

## 51. Runbook — cross-cloud failover

1. Declare DR and authorize traffic/data changes.
2. Validate recovery infrastructure, quotas, IAM and registry.
3. Stop competing automation and verify the source fence with a controlled reconnect test. Hold recovery writes.
4. Restore or catch up data and check the independent ledger, invariants and final gap. Obtain approval for the gap and record any breach.
5. Check recovery project, intended targets and signed revision. Reconcile only approved read-only resources.
6. Validate TLS, DNS, authorization, ingress, telemetry and read probes. Reconfirm fencing and promote exactly one writer.
7. Shift staging traffic gradually. Check stale DNS, persistent sessions and a client write/read. Halt on degradation. After any new writes use Section 52 before reversal.
8. Verify sustained SLO and data integrity. Record downtime through client validation, communicate status and preserve evidence.

## 52. Runbook — failback and post-incident recovery

1. Confirm original environment is stable.
2. Identify authoritative writer and reconcile state.
3. Replay recovery commits into the isolated original environment. Stop on conflicting histories.
4. Quiesce and fence the current writer. Verify final replay and checksum before promoting the original site.
5. Shift traffic gradually with SLO gates.
6. Verify no divergence, backlog or security regression.
7. Close incident with RCA, costs and corrective actions.

## 53. Evidence template

~~~text
Capstone / incident ID:
Incident commander and change approver:
GitLab protected MR and pipeline:
Artifact digest, signature and SBOM:
EKS / AKS / GKE cluster IDs and owners:
Terraform plan and state identifiers, provider versions:
ApplicationSet, AppProject, expected and observed targets, overlays and owners:
IAM/KSA, secrets and negative access tests:
NetworkPolicy, admission and image trust:
SLO numerator/denominator and burn alerts:
Cloud audit and GitOps revision correlation:
Backup timestamp, recovered checksum and data point:
Writer fencing, DNS/traffic cutover:
UTC disruption, declaration, cutover and verified client recovery:
Observed gap and downtime versus approved RPO/RTO:
Failback and data reconciliation:
Cloud cost, RCA and approval:
~~~

Do not include secret values, tokens, private keys or privileged kubeconfigs.

## 54. Enterprise readiness score — 100 points

| Domain | Points | Required evidence |
| --- | ---: | --- |
| Fleet architecture and IaC | 15 | Reproducible clusters |
| Inventory, ApplicationSets and governance | 15 | Safe bounded placement |
| GitLab CI and artifact provenance | 10 | Protected signed digest |
| Workload identity, secrets and RBAC | 15 | Positive/negative tests |
| Network and admission policy | 10 | Effective local enforcement |
| Observability and SLO operations | 10 | Alerting and incident correlation |
| Backup, DR and failback | 20 | Integrity and measured RPO/RTO |
| FinOps, runbooks and approvals | 5 | Evidence and ownership |
| **Total** | **100** | |

**Pass:** at least 85/100, all 18 labs complete, and all mandatory controls passed: no unapproved fleet placement, no persistent production cloud keys, no bypass of required artifact trust, no destructive stateful prune, verified application-consistent restore, safe writer fencing, approved traffic cutover and recovery within both agreed limits. Missing evidence leaves the result pending.

## 55. Final acceptance checklist

- [ ] EKS, AKS and GKE staging environments isolated.
- [ ] Cloud identities, inventory and cost owners verified.
- [ ] Infrastructure plans reviewed and reproducible.
- [ ] Private API connectivity and registration tested.
- [ ] AppProjects and ApplicationSets restricted.
- [ ] GitLab OIDC, SBOM, signing and digest promotion validated.
- [ ] Canary/wave-2 promotion and rollback exercised.
- [ ] EKS, AKS and GKE workload identity negative tests passed.
- [ ] Secret rotation and reload verified.
- [ ] NetworkPolicy and admission enforcement tested.
- [ ] Provider-local and aggregated observability operational.
- [ ] User-facing SLO and burn alert tested.
- [ ] Backup integrity and isolated restore verified.
- [ ] Recovery infrastructure built independently.
- [ ] Writer fencing, failover and failback rehearsed.
- [ ] RPO/RTO and cost measured.
- [ ] Eighteen integrated labs completed.
- [ ] Twenty troubleshooting scenarios reviewed.
- [ ] Eight production SRE runbooks validated.
- [ ] 100-point readiness assessment signed off.

## 56. Knowledge check

1. What shared dependencies can undermine multi-cloud resilience?
2. Why is an authoritative cluster inventory required before ApplicationSet generation?
3. How do GitLab OIDC and workload identity differ?
4. Why do AppProjects not replace Kubernetes RBAC?
5. What proves NetworkPolicy is enforced in each provider?
6. How can a signed image still be rejected by admission?
7. Why should user-facing SLO gates control progressive rollout?
8. What makes a backup application-consistent?
9. Why must a primary writer be fenced before failover?
10. What is required to safely fail back after a cross-cloud recovery?

## 57. Official references

- [Cluster generator parameters](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [ApplicationSet controller policy](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Application deletion behavior](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)
- [Terraform validation](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Terraform initialization](https://developer.hashicorp.com/terraform/cli/commands/init)
- [Kubernetes context inspection](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Recovery planning](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)

- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [Argo CD ApplicationSet](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/)
- [Argo CD AppProjects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [GitLab OIDC](https://docs.gitlab.com/ci/secrets/id_token_authentication/)
- [Amazon EKS](https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html)
- [Azure AKS](https://learn.microsoft.com/azure/aks/)
- [Google Kubernetes Engine](https://docs.cloud.google.com/kubernetes-engine/docs)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [OpenTelemetry](https://opentelemetry.io/docs/)
- [Prometheus](https://prometheus.io/docs/introduction/overview/)
- [PromQL rate and counter resets](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Google SRE workbook](https://sre.google/workbook/table-of-contents/)

---

**Chapter 085 complete — Part 17: Multi-Cloud and Multi-Cluster GitOps complete (081–085).**

---

[← Previous · 084](084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) · [GitOps index](../README.md) · [Next · 086 →](../18-observability-slo-troubleshooting/086-enterprise-gitops-observability-architecture-metrics-logs-distributed-tracing.md)
