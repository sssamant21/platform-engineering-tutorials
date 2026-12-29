# Chapter 080 — GKE Enterprise GitOps Production Operations and Disaster Recovery Capstone

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 16:** Google Kubernetes Engine (GKE) — Final Capstone  
**Chapter:** 080 / 100  
**Audience:** SREs, Platform Engineers, DBREs, DevSecOps, Cloud Architects and Incident Commanders

> **Safety:** Run all exercises in an isolated Google Cloud staging project using synthetic data, dedicated service identities, approved quotas and budgets. Never destroy production clusters, volumes, backup archives or shared VPC resources. Disaster recovery must be demonstrated using independent recovery resources and verified backups, not assumed from Kubernetes replica counts.

## 1. Capstone mission

Build, operate, secure, upgrade and recover a production-oriented Google Kubernetes Engine platform managed through Terraform, GitLab CI/CD and Argo CD. Demonstrate end-to-end traceability from approved infrastructure changes and signed application artifacts to observable runtime behavior and independently verified data recovery.

This capstone integrates:

- [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) — GKE architecture, provisioning and platform foundations.
- [Chapter 077](077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md) — Node pools, autoscaling, scheduling and capacity.
- [Chapter 078](078-gke-networking-ingress-gateway-api-persistent-storage-gitops.md) — VPC-native networking, Ingress, Gateway API and persistent storage.
- [Chapter 079](079-gke-security-workload-identity-federation-observability-upgrade-operations.md) — Workload Identity Federation, security, observability and upgrades.

**Required result:** A reviewer can reproduce the staging environment, deploy an approved signed image digest, test identity and admission controls, survive planned disruption, restore application-consistent data to a separate environment and verify measured SLO, RPO and RTO.

## 2. End-to-end architecture

~~~text
Google Cloud Organization / Org Policy / IAM
                      |
         Protected GitLab Terraform MR
                      |
        GCP project / VPC / Cloud DNS
                      |
    Subnet + Pod/Service secondary ranges
                      |
       Private regional GKE Standard
                /             \
         system pool         app pools
             |               /      \
          Argo CD       on-demand    Spot batch
             |               |
        GitOps sync      signed images
             |               |
         AppProjects     Artifact Registry
             |               |
        NetworkPolicy + Gateway API
                      |
          Workload Identity Federation
                      |
          Secret Manager / Google APIs
                      |
          Persistent Disk / Filestore
                      |
      application-consistent backups
                      |
      independent recovery GKE cluster
                      |
Cloud Audit Logs / Logging / Monitoring
                      |
        Managed Prometheus / SRE
~~~

Terraform owns GCP resources and GKE configuration. Argo CD owns approved Kubernetes objects. GKE-managed controllers own supported cloud load balancer, CSI and managed control-plane reconciliation. Avoid competing ownership.

## 3. Success criteria

| Domain | Required evidence |
| --- | --- |
| Landing zone | Approved project, IAM, Org Policy, budgets |
| Terraform | Reproducible reviewed plan and state |
| GKE | Regional cluster, stable system pool, resilient app pools |
| Networking | Private access, DNS, NetworkPolicy, internal Gateway |
| Identity | Least privilege and positive/negative WIF tests |
| Supply chain | Signed digest and admission denial of untrusted image |
| GitOps | Protected MR, AppProject restrictions, rollback |
| Storage | Persistent Disk and Filestore behavior, verified restore |
| Observability | Audit logs, metrics, synthetic alert |
| DR | Recovery cluster, measured RPO/RTO, data integrity |
| FinOps | Resource tagging, quota, budget, cleanup |

## 4. Recovery objectives

Set actual application-specific SLOs and RPO/RTO with the business owner. Illustrative staging exercise targets:

| Metric | Example target |
| --- | --- |
| Application ready replicas | All required replicas Ready after recovery |
| Identity | Unauthorized API calls denied |
| Ingress | Internal HTTPS endpoint healthy |
| Backup restore | Integrity and consistency verified |
| RPO | At most 15 minutes |
| RTO | At most 60 minutes |
| Audit coverage | Required control-plane and application events visible |

These are proposed targets, not guarantees. Cold cluster provisioning, DNS cutover, database restore size, image replication and region availability may exceed them. If measurements fail, redesign or revise the approved target.

## 5. Prerequisites

- Isolated Google Cloud project with billing and cost alert.
- Approved GKE region, Kubernetes version and quotas.
- gcloud, gke-gcloud-auth-plugin, Terraform, kubectl and Helm.
- Private management connectivity and Cloud DNS.
- Regional Standard GKE system/user node pools.
- Workload Identity Federation for GKE and least-privilege IAM.
- Artifact Registry with signed synthetic images.
- GitLab protected branches, OIDC federation and CODEOWNERS.
- Argo CD with restricted AppProjects.
- Gateway API or approved ingress controller.
- Persistent Disk CSI, Filestore CSI where supported.
- Cloud Logging, Cloud Monitoring and Managed Prometheus.
- Application-consistent backup, isolated restore and recovery region plan.
- Incident commander, change approver and teardown owner.

## 6. Safety preflight

For this Standard cluster with an internal IP endpoint, use a trusted operator session. Compare the active account with the approved change record. Use jq and a clean gcloud configuration without credential overrides. Supply APPROVED_PROJECT_NUMBER and the exact staging project ID, region and cluster from that record. Run the block in a fresh Bash process. Use a separate approved inventory for recovery.

~~~bash
set -euo pipefail
account=${OPERATOR:?}
project=${PROJECT:?}
region=${REGION:?}
cluster=${CLUSTER:?}
[[ $(gcloud auth list --filter=status:ACTIVE --format='value(account)') == "$account" ]]
impersonation=$(gcloud config get-value auth/impersonate_service_account 2>/dev/null)
[[ -z "$impersonation" || "$impersonation" == "(unset)" ]]
gc=(gcloud --account="$account" --project="$project")
"${gc[@]}" projects describe "$project" --format=json |
  jq -se --arg id "$project" --arg number "${APPROVED_PROJECT_NUMBER:?}" 'if length != 1 then error("expected one JSON document") else .[0] end |
    .projectId == $id and (.projectNumber|tostring) == $number and
    .lifecycleState == "ACTIVE"' >/dev/null
umask 077
work=$(mktemp -d)
readonly work
trap 'rm -f -- "$work/config" "$work/config.lock" "$work/info" && rmdir -- "$work"' EXIT
export KUBECONFIG="$work/config"
"${gc[@]}" container clusters describe "$cluster" --region="$region" --format=json > "$work/info"
jq -se --arg p "$project" --arg r "$region" --arg c "$cluster" 'if length != 1 then error("expected one JSON document") else .[0] end |
  .name == $c and .location == $r and .status == "RUNNING" and
  .workloadIdentityConfig.workloadPool == ($p + ".svc.id.goog") and
  .privateClusterConfig.enablePrivateNodes == true and
  .privateClusterConfig.enablePrivateEndpoint == true and
  (.privateClusterConfig.privateEndpoint | strings | length > 0) and
  (.masterAuth.clusterCaCertificate | strings | length > 0)' "$work/info" >/dev/null
"${gc[@]}" container clusters get-credentials "$cluster" --region="$region" --internal-ip
ctx="gke_${project}_${region}_${cluster}"
# Trust only this freshly generated configuration. Inspect plugin arguments and environment separately.
[[ $(kubectl config current-context) == "$ctx" ]]
k=(kubectl --kubeconfig="$KUBECONFIG" --context="$ctx")
"${k[@]}" config view --minify --raw -o json |
  jq -se --arg ctx "$ctx" --slurpfile info "$work/info" 'if length != 1 then error("expected one JSON document") else .[0] end |
    .clusters[0].cluster as $c |
    ."current-context" == $ctx and (.contexts|length) == 1 and
    .contexts[0].name == $ctx and (.clusters|length) == 1 and (.users|length) == 1 and
    .contexts[0].context.cluster == .clusters[0].name and
    .contexts[0].context.user == .users[0].name and
    ($info | length) == 1 and $c["certificate-authority"] == null and
    $c["tls-server-name"] == null and $c["proxy-url"] == null and
    $c.server == ("https://" + $info[0].privateClusterConfig.privateEndpoint) and
    $c["certificate-authority-data"] == $info[0].masterAuth.clusterCaCertificate and
    ($c["insecure-skip-tls-verify"] != true) and
    .users[0].user.exec.command == "gke-gcloud-auth-plugin"' >/dev/null
"${k[@]}" get nodes -o wide
"${k[@]}" get storageclasses,csidrivers
"${k[@]}" -n argocd get applications.argoproj.io
~~~

This isolates local context changes. Check effective credentials, endpoint restrictions and cluster identity against the inventory before any mutation. A successful internal connection alone cannot rule out public access.

**Stop conditions:** wrong project or cluster, unresolved production dependencies, absent backup, unknown Terraform state owner, missing private endpoint access, insufficient recovery quota, or unapproved budget.

## 7. Reference repository

~~~text
gke-enterprise-capstone/
  terraform/
    versions.tf
    providers.tf
    backend.tf
    project-services.tf
    network.tf
    iam.tf
    gke.tf
    nodepools.tf
    observability.tf
    outputs.tf
    environments/staging.backend.hcl
    environments/staging.tfvars
  gitops/
    bootstrap/argocd/
    clusters/gke-staging/
      platform/
        security/
        networking/
        gateway/
        storage/
        observability/
      applications/
        stateless-demo/
        stateful-demo/
  ci/
    validate-terraform.sh
    validate-manifests.sh
    verify-signatures.sh
    check-policy.sh
    generate-evidence.sh
  runbooks/
    private-access.md
    nodepool-capacity.md
    workload-identity.md
    ingress-dns.md
    persistent-storage.md
    gitops-recovery.md
    region-dr.md
  evidence/
    acceptance-report.md
~~~

Scripts and paths are examples; implement and validate them. Never commit state, credential JSON, access tokens, secret values or privileged kubeconfigs.

## 8. Terraform state and approvals

Use a secure, versioned remote backend with least-privilege access and tested state recovery. Pin Terraform/provider versions and validate GKE resource schema before apply.

Run from a fresh trusted repository root with a clean Terraform environment. Set PRIVATE_PLAN_ROOT to an existing absolute, encrypted, operator-only directory outside all checkouts. Disable terminal capture before starting. Verify the backend, identity and workspace separately. Treat plan output as sensitive and expire saved plans under the approved retention policy.

~~~bash
set -eu -o pipefail
umask 077
set +x
# Supply the physical directory path with no symlinks or trailing slash.
[[ ${PRIVATE_PLAN_ROOT:?required} == /* ]] || exit 1
root=$(cd -- "$PRIVATE_PLAN_ROOT" && pwd -P)
[[ "$root" == "$PRIVATE_PLAN_ROOT" && "$root" != / ]] || exit 1
repo=$(git rev-parse --show-toplevel)
repo=$(cd -- "$repo" && pwd -P)
[[ "$root" != "$repo" && "$root" != "$repo/"* ]] || exit 1
if git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then exit 1; fi
plans=$(mktemp -d "$root/gke.XXXXXXXX")
plans=$(cd "$plans" && pwd -P)
terraform -chdir=terraform fmt -check
terraform -chdir=terraform init -lockfile=readonly -backend-config=environments/staging.backend.hcl
terraform -chdir=terraform validate
terraform -chdir=terraform plan -var-file=environments/staging.tfvars -out="$plans/staging.tfplan"
terraform -chdir=terraform show "$plans/staging.tfplan"
~~~

For the partial GCS backend in Chapter 076, supply bucket and a unique staging prefix in terraform/environments/staging.backend.hcl. Use separate state, inputs and a fresh working directory for recovery. Commit the reviewed dependency lock file first. Use a restricted workspace and inspect the rendered plan privately. Apply the same approved plan to the verified backend and workspace. Plan files may contain sensitive values. Protect them in CI and require independent approval for deletions, IAM changes and cluster upgrades.

## 9. VPC-native networking baseline

Verify primary node subnet and Pod/Service secondary ranges. Calculate expected IP allocation using max Pods per node and regional node scale, not merely total CIDR addresses.

Review VPC firewall, Cloud DNS, Private Google Access, Cloud NAT and private control-plane endpoint. Private nodes alone do not prove that the API endpoint is private.

## 10. Regional cluster and node pool design

Use reliable system capacity for critical controllers, resilient application pools across supported zones, autoscaling bounds, PodDisruptionBudgets and topology spread.

Regional pool node counts and autoscaling bounds may be per-zone or total depending on configuration. Validate actual VM inventory, regional quota and cost.

## 11. Workload placement and scaling

~~~yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  replicas: 3
  selector:
    matchLabels: {app: demo-api}
  template:
    metadata:
      labels: {app: demo-api}
    spec:
      serviceAccountName: demo-api
      nodeSelector:
        workload_tier: applications
        iam.gke.io/gke-metadata-server-enabled: "true"
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels: {app: demo-api}
      containers:
        - name: api
          image: REGION-docker.pkg.dev/PROJECT_ID/demo/api@sha256:REPLACE_WITH_REAL_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          ports:
            - {name: http, containerPort: 8080}
            - {name: metrics, containerPort: 9090}
          readinessProbe:
            httpGet: {path: /ready, port: 8080}
          resources:
            requests: {cpu: 250m, memory: 256Mi}
            limits: {memory: 512Mi}
~~~

For Chapter 079 use an instrumented build serving /metrics on 9090 and restrict access to authorized collectors. Declaring a container port cannot make an application listen.

Create the namespace and demo-api service account first. Use a signed image with a numeric non-root user and the indicated readiness endpoint. Replace the registry and digest placeholders. Use this as the same demo-api Deployment from Chapter 077 under one Git owner. The application pool selector excludes the platform pool. ScheduleAnyway expresses a preference. GKE Cluster Autoscaler does not support strict DoNotSchedule spread constraints. Preposition capacity and stop the drill if measured placement fails the zone-loss objective. Verify actual placements across three zones before the drill and recheck during capacity loss. Configure the load balancer health check separately.

## 12. HPA and Cluster Autoscaler

HPA adjusts replicas based on supported metrics. Cluster Autoscaler adjusts node capacity for unschedulable Pods, subject to pool bounds, quota and constraints. Do not let Terraform or Argo CD continually overwrite autoscaler-managed values.

For Lab D, install and verify the resource metrics API. Transfer replica ownership to HPA through a reviewed migration, excluding spec.replicas from subsequent GitOps writes. Watch for a temporary replica drop during handoff. Use measured resource requests, stable scaling behavior and capacity headroom for rollouts and AZ failures.

## 13. Gateway API and internal TLS

Use a supported GKE GatewayClass and an approved internal load balancer. Platform teams own shared Gateway listeners and certificates; application teams own restricted HTTPRoutes where allowed.

Validate hostnames, route attachment conditions, TLS certificate chain, backend health, firewall rules and DNS. Never assume a Service or Gateway is private without verifying its actual frontend.

## 14. NetworkPolicy enforcement

Apply policies only after confirming the installed GKE dataplane supports and enforces them. Test allowed frontend-to-API traffic and denied unauthorized Pod traffic. Verify required DNS, metrics and health-check paths remain functional.

## 15. Workload Identity Federation for GKE

Grant a synthetic KSA direct Google Cloud resource IAM access where supported, or use a dedicated IAM service account impersonation pattern with exact binding and annotation.

Clusters sharing a workload pool can share the same namespace and KSA principal. Check for unintended cross-cluster access. In a separate recovery project derive the principal from its own pool and project number and retest resource bindings. Test positive and negative API calls. Never store service account keys in Git, CI variables or Pod images.

## 16. Secret Manager and Artifact Registry

Use Workload Identity Federation to access synthetic Secret Manager data. Verify rotation, reload and audit events. Grant Artifact Registry pull permissions to the correct node identity and push permissions to protected CI identity.

Deploy immutable signed digests. Verify enforcement using an intentionally untrusted synthetic image in staging.

## 17. GitLab and Argo CD delivery chain

~~~text
Source MR -> tests -> SBOM -> scan -> sign digest
          -> protected GitOps MR -> CODEOWNERS
          -> Argo CD sync -> admission verification
          -> Pod imageID -> readiness -> SLO
~~~

GitLab should use short-lived Google Cloud federation. Argo CD AppProjects should restrict repositories, destinations and privileged resource kinds. Rollback through reviewed Git history rather than untracked imperative edits.

## 18. GitLab pipeline illustration

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
stages: [validate, test, build, verify, promote]

validate:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/gke-tools@sha256:REPLACE_WITH_64_HEX
  script:
    - ./ci/validate-terraform.sh
    - ./ci/validate-manifests.sh

test:
  rules:
    - when: on_success
  stage: test
  image: registry.example.internal/ci/test-tools@sha256:REPLACE_WITH_64_HEX
  script:
    - ./ci/run-tests.sh

build:
  stage: build
  rules: &release
    - if: '$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true" && $CI_PIPELINE_SOURCE == "push"'
  artifacts:
    paths: [image.ref]
  image: registry.example.internal/ci/oci-builder@sha256:REPLACE_WITH_64_HEX
  script:
    - ./ci/build-and-push.sh
    - test -s image.ref

verify:
  stage: verify
  rules: *release
  needs: [{job: build, artifacts: true}]
  artifacts:
    paths: [verified.ref]
  image: registry.example.internal/ci/security-tools@sha256:REPLACE_WITH_64_HEX
  script:
    - test -s image.ref
    - |
      ref=$(cat image.ref)
      digest=${ref##*@sha256:}
      printf '%s\n' "$digest" | LC_ALL=C grep -Ex '[0-9a-f]{64}' >/dev/null || exit 1
      test "${#digest}" -eq 64 || exit 1
      printf '%s@sha256:%s\n' "${APPROVED_REPOSITORY:?}" "$digest" | cmp - image.ref || exit 1
    - ./ci/verify-signatures.sh image.ref > verified.ref
    - test -s verified.ref
    - ./ci/check-policy.sh verified.ref
    - cmp image.ref verified.ref

promote:
  stage: promote
  rules: *release
  needs: [{job: verify, artifacts: true}]
  image: registry.example.internal/ci/gitlab-tools@sha256:REPLACE_WITH_64_HEX
  script:
    - test -s verified.ref
    - |
      ref=$(cat verified.ref)
      digest=${ref##*@sha256:}
      printf '%s\n' "$digest" | LC_ALL=C grep -Ex '[0-9a-f]{64}' >/dev/null || exit 1
      test "${#digest}" -eq 64 || exit 1
      printf '%s@sha256:%s\n' "${APPROVED_REPOSITORY:?}" "$digest" | cmp - verified.ref || exit 1
    - ./ci/propose-protected-gitops-mr.sh verified.ref
~~~

Set APPROVED_REPOSITORY from a protected allowlist outside the build artifacts. Use the exact registry and repository path without a tag or digest. The verify and promote jobs require one lowercase SHA-256 digest followed by one newline.

Images and scripts are placeholders, not supplied runnable components. Pin real tool digests. The builder must write one canonical allowlisted repository@sha256 digest to image.ref and generate the SBOM, scan, sign and produce any required attestation. Verify provenance against the expected source commit and signer before forwarding that unchanged file. The verifier writes only that exact reference to standard output on success. Promotion must recheck it against the source commit and trusted provenance and propose that exact reference. Reject missing, mutable or malformed references. Keep credentials out of artifacts. Restrict OIDC audience, project, ref and protected runner access independently of pipeline rules. Validate in GitLab CI Lint before use.

## 19. Stateful storage and recovery

Persistent Disk CSI supplies supported block storage; Filestore CSI supplies appropriate shared NFS storage. A zonal disk cannot be assumed to move seamlessly across zones.

Application-consistent backups are required for database recovery. Snapshot support and Filestore backup behavior depend on service tier and configuration. Backup for GKE does not automatically protect arbitrary NFS contents or recreate the cluster. For Filestore, verify supported custom backup handling or arrange a separate Filestore backup and restore. Backup for GKE retains image references in manifests and excludes the image layers. Verify that the recovery cluster can pull each retained digest from a reachable registry with its own identity. Inventory external stores and test access to the recovery copy and decryption key with the source region unavailable. Test restore to independent PVCs and namespaces before a disaster.

## 20. Backup integrity and encryption

Document backup frequency, retention, encryption key availability, IAM permissions, immutable storage policy, restore region and application consistency.

For a controlled drill, write a sequenced synthetic transaction every second. Keep an independent UTC ledger of durable acknowledgements. Check clock offsets and record the last contiguous, verified commit recovered before opening writes. Compare a canonical logical checksum at that same recovery point and check application invariants. Investigate gaps, duplicates and any writes after the assumed failure boundary.

- Compare the gap from that commit to service disruption against the recovery point objective (RPO). Backup completion time can overstate freshness.
- Compare elapsed time from disruption through validated client service after cutover against the recovery time objective (RTO). Record detection and declaration separately.
- At 10:00 UTC disruption, a 09:48 recovery point and 10:52 validated service give a 12-minute gap and 52 minutes of downtime. Both meet the sample limits. Unknown timestamps leave the result unverified.

Use integer UTC epoch seconds from the drill. This Python example checks Section 4 limits for the single-writer exercise. The Boolean evidence must come from independent checks.

~~~python
def assess(point, disruption, restored, *, integrity, fenced, client_slo):
    if any(type(t) is not int or t < 0 for t in (point, disruption, restored)):
        raise ValueError("Require UTC epoch seconds")
    if not point <= disruption <= restored:
        raise ValueError("Reconcile timeline before scoring")
    gap, downtime = disruption - point, restored - disruption
    verified = all(v is True for v in (integrity, fenced, client_slo))
    return gap, downtime, verified and gap <= 900 and downtime <= 3600
~~~

## 21. Recovery architecture

A second GKE cluster alone is not a DR solution. Include recovery project, VPC, IAM, DNS, Artifact Registry, Secret Manager, quotas, encryption keys, GitOps state and backup access.

Select cold rebuild, warm standby or active-active based on measured recovery requirements and budget. Test loss of primary region dependencies.

## 22. Observability

Collect Cloud Audit Logs, GKE operational logs, Cloud Monitoring metrics, Managed Prometheus, Gateway/load balancer telemetry, CSI events and Argo CD metrics.

Alert on user-impacting error budget burn, node Ready loss, Pending Pods, DNS failures, Gateway 5xx, secret access failures, volume mount failures, backup failures and GitOps drift.

## 23. Upgrade strategy

Inventory GKE release channel, target versions, CRDs, admission webhooks, node image, CSI, Gateway controller, Argo CD and Workload Identity Federation behavior. Rehearse node upgrades with PDB and surge headroom.

Surge upgrades can force eviction after up to an hour of respecting disruption budgets during drain. Watch availability throughout and escalate before headroom is exhausted. GKE control-plane downgrade is not a routine rollback. Prepare supported forward remediation or replacement-cluster recovery.

## 24. Incident governance

Assign incident commander, platform lead, application owner, security lead and communications owner. Maintain timestamps, approved changes, evidence, blast radius, data-integrity decisions, RPO/RTO and corrective actions.

Avoid forcing node eviction or deleting PVCs to clear symptoms. Security boundaries and data integrity take precedence over cosmetic health indicators.

Before each fault, record a healthy baseline, isolate one disposable target, set a time limit and assign an operator to undo the fault. Stop on unexpected impact, missing telemetry or integrity uncertainty. Recheck baseline after rollback. Keep shared routes and firewalls unchanged.

## 25. Lab A — Project and organization audit

1. Verify organization, project, region and billing.
2. Review IAM and Organization Policy.
3. Confirm approved budget, labels and quota.
4. Inventory GKE APIs and Terraform state.
5. Validate private operator connectivity.
6. Archive redacted evidence.

**Pass:** staging isolation and ownership are documented.

## 26. Lab B — Terraform reproducibility

1. Pin provider and module versions.
2. Run fmt, validate and plan.
3. Review IAM, networking and deletion impact.
4. Apply approved staging plan.
5. Verify GCP resource inventory.
6. Document state recovery and drift detection.

**Pass:** infrastructure is reproducible from reviewed code.

## 27. Lab C — Regional GKE resilience

1. Inventory system and application pools.
2. Verify zone distribution and actual VM counts.
3. Check quotas and spare capacity.
4. Simulate one-zone app capacity reduction.
5. Observe scheduler and autoscaler.
6. Restore capacity and measure SLO.

**Pass:** the measured capacity reduction stays within the agreed SLO. A partial reduction cannot establish full zone-loss tolerance.

## 28. Lab D — HPA and autoscaler interaction

1. Deploy synthetic workload with resource requests.
2. Configure CPU-based HPA.
3. Generate controlled demand.
4. Observe Pod replica scale-up.
5. Confirm a Pending Pod could fit a new node and observe scale-up. If all Pods fit, record node scaling as untested.
6. Remove load and measure stabilization.

**Pass:** controllers scale without conflicting ownership.

## 29. Lab E — Private endpoint and egress

1. Verify private GKE control-plane access path.
2. Inspect Cloud DNS, firewall and Cloud NAT.
3. Test approved Google API access from private nodes.
4. Simulate restricted egress in isolated scope.
5. Restore approved routes.
6. Confirm no unintended public exposure.

**Pass:** management and workload connectivity are controlled.

## 30. Lab F — NetworkPolicy and DNS

1. Deploy frontend, API and unauthorized client.
2. Verify the configured resolver (kube-dns or Cloud DNS), any NodeLocal DNSCache and Service discovery.
3. Apply reviewed ingress isolation policy.
4. Test permitted frontend traffic.
5. Retest the previously successful unauthorized client against the same resolved endpoint and port. Correlate denial with policy evidence and repeat the allowed control.
6. Restore baseline policy and record evidence.

**Pass:** isolation is enforced by the dataplane.

## 31. Lab G — Gateway API and TLS

1. Inspect supported GatewayClass.
2. Create internal staging Gateway.
3. Attach approved HTTPRoute.
4. Configure supported TLS certificate.
5. Test hostname, backend health and HTTPS.
6. Confirm frontend is internal and clean up.

**Pass:** private routing and TLS are functional.

## 32. Lab H — Workload Identity Federation

1. Create synthetic KSA.
2. Grant exact workload principal minimum resource IAM role.
3. Deploy workload to WIF-supported nodes.
4. Verify allowed Google API read.
5. Test a harmless forbidden operation on a disposable resource and a read from an unrelated KSA. Require authorization denials from the service and verify caller identities.
6. Remove temporary permissions.

**Pass:** no service account key is required.

## 33. Lab I — Secret Manager rotation

1. Create synthetic secret.
2. Grant scoped workload access.
3. Mount/read through supported mechanism.
4. Add a new version. For automatic refresh use a supported add-on with rotation enabled and a latest reference. For pinned versions update the reference and remount.
5. Verify the mounted file updates, then confirm the process reloads using a nonsecret version marker. Check Data Access logging.
6. Confirm no secret value leaked into logs.

**Pass:** rotation and least privilege are tested.

## 34. Lab J — Artifact trust and GitOps promotion

1. Build synthetic image.
2. Generate SBOM, scan and sign digest.
3. Propose protected GitOps MR.
4. Obtain independent approval.
5. Match Argo CD revision, Pod spec digest and runtime evidence. For multi-platform images trace the selected child manifest through the signed index.
6. Submit an otherwise valid disposable Pod lacking the required attestation under enforcing policy. Require the specific admission denial and a successful attested control. Pull failures do not qualify.

**Pass:** supply-chain policy is enforced.

## 35. Lab K — GitOps rollback

1. Deploy approved healthy revision.
2. Introduce synthetic app regression.
3. Confirm the SLO alert. Record sync and health independently. A functional regression can remain Synced and Healthy.
4. Revert through reviewed MR.
5. Validate readiness and SLO.
6. Confirm persistent resources were not pruned.

**Pass:** rollback is traceable and data-safe.

## 36. Lab L — Persistent Disk CSI recovery

1. Create disposable zonal Persistent Disk PVC.
2. Write synthetic data and checksum.
3. Restart Pod and verify persistence.
4. Simulate incompatible node affinity.
5. Restore compatible placement.
6. Verify checksum and record topology.

**Pass:** storage placement is understood.

## 37. Lab M — Filestore CSI shared storage

1. Verify supported Filestore tier and CSI driver.
2. Provision disposable RWX volume.
3. Mount in two synthetic Pods.
4. Test NFS permissions and shared writes.
5. Use an isolated test node and disposable share to deny a fresh mount on a dedicated path. Pod NetworkPolicy may miss node-originated CSI traffic.
6. Restore and verify data integrity.

**Pass:** shared storage failure is recoverable.

## 38. Lab N — Application-consistent backup restore

1. Generate synthetic stateful dataset.
2. Quiesce/backup using application-approved method.
3. Record the consistent commit marker, checksum and backup ID. Confirm writes resume even on backup failure.
4. Restore to new namespace and PVC.
5. Verify application semantics and checksum.
6. Measure recovered data age and restore time.

**Pass:** restored data agrees with the recorded point. Use Lab Q for end-to-end downtime.

## 39. Lab O — Cloud Audit and SLO alerting

1. Confirm Cloud Audit Logs and GKE logging.
2. Verify Managed Prometheus collection.
3. Generate denied IAM/Kubernetes API operation.
4. Trigger synthetic workload availability failure.
5. Confirm alert and runbook delivery.
6. Record detection latency.

**Pass:** security and reliability failures are observable.

## 40. Lab P — Node upgrade rehearsal

1. Review GKE target version and release channel.
2. Scan deprecated APIs and webhooks.
3. Validate surge, quota and PDB.
4. Perform approved staging node upgrade.
5. Verify Gateway, CSI, WIF and SLO.
6. Record forward-repair plan.

**Pass:** maintenance meets disruption budget.

## 41. Lab Q — Independent recovery cluster

Follow Section 51 throughout, including fencing and client cutover.

1. Select approved recovery project and region.
2. Provision isolated VPC and GKE from Terraform.
3. Recreate IAM, WIF and Secret Manager trust.
4. Bootstrap Argo CD and approved platform resources.
5. Restore synthetic application data from protected backup.
6. Validate signed images, Gateway, identity and SLO.
7. Measure RPO/RTO and document cutover.

**Pass:** service is recoverable without primary cluster.

## 42. Lab R — Integrated incident command and FinOps

1. Simulate Pod Pending, Gateway 5xx and CSI mount failure.
2. Assign incident roles and establish timeline.
3. Correlate scheduler, GKE events, Cloud Monitoring and GitOps revisions.
4. Restore capacity, routing and storage safely.
5. Verify data integrity and user SLO.
6. Review incident cost, resource cleanup and preventive controls.

**Pass:** recovery is coordinated, measured and auditable.

## 43. Troubleshooting — twenty scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | GKE provisioning fails | API/IAM/quota | Inspect GCP operation |
| 2 | Private API inaccessible | Endpoint/DNS/routing | Restore approved access |
| 3 | kubectl Forbidden | IAM/RBAC or admission | Verify identity, verb, scope and denial source before changing grants |
| 4 | Node pool scale-up fails | Quota/bounds | Restore headroom |
| 5 | Pods Pending | Affinity/topology | Correct placement |
| 6 | HPA not scaling | Missing metrics/requests | Repair metrics |
| 7 | Spot Job interrupted | No retry/checkpoint | Restore batch |
| 8 | Pod IP allocation fails | Secondary range shortage | Plan supported expansion |
| 9 | Cluster DNS timeout | DNS/upstream/network | Restore resolver |
| 10 | NetworkPolicy blocks app | Missing allowed path | Fix scoped policy |
| 11 | Gateway route unattached | ParentRefs/policy | Correct delegation |
| 12 | Internal HTTPS unavailable | LB/TLS/backend | Trace frontend |
| 13 | WIF token fails | Principal/pool/placement | Repair trust |
| 14 | Secret Manager denied | IAM/CSI | Restore least privilege |
| 15 | Artifact Registry pull fails | Node identity/egress | Repair pull path |
| 16 | Binary Authorization rejects | Missing attestation | Verify artifact |
| 17 | Argo CD sync fails | Project/admission | Repair reviewed manifest |
| 18 | Persistent Disk mount fails | Zone/CSI | Restore compatible node |
| 19 | Filestore NFS unavailable | VPC/firewall | Restore path |
| 20 | DR restore inconsistent | Backup semantics | Use verified recovery point |

## 44. Runbook — private cluster connectivity

1. Confirm project, region and GKE operation state.
2. Verify gcloud identity and auth plugin.
3. Inspect endpoint access, DNS, firewall and routing.
4. Test from approved management network.
5. Restore private access without broad public exposure.
6. Validate kubectl, Argo CD and critical services.
7. Record RCA.

## 45. Runbook — node pool and autoscaling incident

1. Identify Pending Pods, requests and scheduler events.
2. Inspect node pool Ready count, zones and autoscaler logs.
3. Check quota, pool bounds, affinity, taints and PDBs.
4. Restore approved compatible capacity.
5. Verify workload SLO and critical platform controllers.
6. Measure recovery and cost.
7. Update forecast.

## 46. Runbook — Workload Identity or Secret Manager outage

1. Identify KSA, workload pool, principal and target resource.
2. Review direct IAM binding or impersonation configuration.
3. Check node WIF support and Pod placement.
4. Restore exact trust and least-privilege role.
5. Validate secret retrieval, rotation and negative tests.
6. Preserve audit logs.
7. Document preventive controls.

## 47. Runbook — Gateway, DNS and network incident

1. Identify hostnames, routes, Services and backends.
2. Inspect Gateway conditions, TLS, LB health and DNS.
3. Check NetworkPolicy, VPC firewall and Cloud NAT.
4. Restore approved GitOps/network configuration.
5. Validate internal exposure and application SLO.
6. Record recovery timeline.
7. Update monitoring.

## 48. Runbook — persistent storage incident

1. Identify PVC/PV, CSI driver, disk/Filestore and zone.
2. Inspect CSI events, topology and NFS/network dependencies.
3. Protect data; do not delete live PVCs.
4. Restore supported mount or recover from verified backup.
5. Validate application consistency and checksum.
6. Measure RPO/RTO.
7. Record RCA.

## 49. Runbook — GitOps release failure

1. Identify GitLab pipeline, image digest and Argo CD revision.
2. Distinguish image trust, RBAC, admission, network and runtime failures.
3. Freeze unsafe promotions.
4. Revert through reviewed GitOps MR or deploy approved fix.
5. Prevent destructive pruning of stateful resources.
6. Verify SLO and data integrity.
7. Archive evidence.

## 50. Runbook — GKE upgrade stalled

1. Freeze concurrent platform changes.
2. Inspect GKE operation, version and release channel.
3. Review PDB, quota, surge and unhealthy Pods.
4. Inspect deprecated APIs, admission and CSI/Gateway compatibility.
5. Restore supported capacity/add-ons.
6. Plan forward repair or replacement-cluster recovery.
7. Validate WIF, networking, storage and SLO.
8. Record incident.

## 51. Runbook — full regional disaster recovery

Use a single-writer recovery model for Lab Q. Rehearse with isolated staging traffic.

1. Record disruption, declaration, approved limits and decision owners. Freeze promotions and competing reconcilers.
2. Fence primary writes using a verified storage or database control that survives reconnection. Stop workers and scheduled writes. Prove the old writer cannot commit. If uncertain, keep recovery read-only and escalate. DNS alone cannot fence writers.
3. Verify independent project, private access, quota, keys and backups. Build the recovery network and GKE from separate reviewed Terraform state.
4. Restore scoped IAM, WIF, registry, secrets, policy and telemetry. Bootstrap platform resources only. Hold application sync, pruning, migrations and background jobs.
5. Restore to fresh storage. Assign one owner per restored object. Validate PVC bindings, logical checksum, commit sequence and business invariants before attaching clients.
6. Check the signed release, identity denials, internal TLS and read-only probes. Obtain approval for the measured data gap. Record any objective breach even if an exception is granted.
7. Reconfirm fencing, enable only the recovery writer and shift staging traffic gradually. Check stale DNS and persistent connections. Verify a synthetic write and read through the client path and measure the agreed SLO window. Record validated restoration time.
8. On failure stop shifting traffic and protect new writes. After recovery writes begin, resynchronize and verify the former primary before any approved reverse cutover. Fence the recovery writer before enabling the original writer. Restore jobs once, reconcile Git and preserve evidence.

## 52. Evidence template

~~~text
Capstone/change ID:
GCP organization, project, region and cluster:
Terraform backend and plan identifiers and provider version:
GKE Standard/Autopilot mode, release channel:
VPC, subnet, Pod/Service ranges and private access:
System/user node pools, AZs and quota:
Autoscaler, HPA, PDB and placement:
Gateway/Ingress, DNS, TLS and firewall:
Google IAM, Kubernetes RBAC and WIF principal:
Secret Manager and Artifact Registry:
Binary Authorization / image signature:
GitLab pipeline, GitOps MR, Argo CD revision:
Persistent Disk / Filestore and backup location:
UTC commit, disruption, declaration and validated recovery times:
Writer fencing proof, client probes and failback decision:
Restore checksum, observed gap and downtime versus RPO/RTO:
Cloud Audit Logs, Monitoring and Prometheus:
Incident timeline, SLO and corrective actions:
Cost report, cleanup and independent approval:
~~~

Do not archive credentials, decoded Secrets, tokens, Terraform state or privileged kubeconfigs.

## 53. Scored enterprise readiness assessment

| Domain | Points | Evidence |
| --- | ---: | --- |
| Landing zone and Terraform | 15 | Approved infrastructure |
| Regional cluster and capacity | 15 | AZ and autoscaling tests |
| Networking, Gateway and TLS | 15 | Private connectivity and policy |
| IAM, WIF and supply-chain security | 15 | Positive/negative tests |
| GitLab/Argo CD governance | 10 | Signed digest and rollback |
| Storage, backup and disaster recovery | 20 | Integrity and measured RPO/RTO |
| Observability and incident response | 5 | Synthetic alerts and runbooks |
| FinOps and evidence | 5 | Budget and approval |
| **Total** | **100** | |

Require all mandatory labs and critical controls, including proven writer fencing and post-cutover client SLO. Mark missing live evidence pending.

**Pass:** at least 85/100 and all critical controls: correct project, private management boundary, least-privilege IAM, enforced required artifact trust, approved GitOps promotion, no unsafe storage deletion and verified backup restoration meeting accepted objectives.

## 54. Final acceptance checklist

- [ ] GCP project, IAM, quota and budget verified.
- [ ] Terraform provisioning reproducible and reviewed.
- [ ] Regional GKE capacity and AZ resilience tested.
- [ ] HPA and Cluster Autoscaler interaction validated.
- [ ] Private API, DNS, egress and NetworkPolicy tested.
- [ ] Internal Gateway, TLS and backend health verified.
- [ ] Workload Identity Federation allowed/denied tests passed.
- [ ] Secret Manager rotation and Artifact Registry access tested.
- [ ] Binary Authorization or approved image trust enforced.
- [ ] GitLab/Argo CD promotion and rollback verified.
- [ ] Persistent Disk and Filestore behavior tested.
- [ ] Application-consistent backup and isolated restore passed.
- [ ] Cloud Audit Logs and SLO alerts operational.
- [ ] GKE upgrade rehearsal completed.
- [ ] Eighteen integrated labs completed.
- [ ] Twenty troubleshooting scenarios reviewed.
- [ ] Eight production runbooks validated.
- [ ] Independent RPO/RTO, SLO and cost sign-off obtained.

## 55. Knowledge check

1. Why does regional GKE not automatically provide multi-region DR?
2. How do Terraform and Argo CD resource ownership differ?
3. Why must Cluster Autoscaler capacity account for regional node multiplicity?
4. How can a strict topology spread rule block recovery?
5. What proves a GKE control-plane endpoint is private?
6. Why are WIF principal permissions separate from Kubernetes RBAC?
7. How does Binary Authorization differ from image signing?
8. Why can a zonal Persistent Disk block Pod rescheduling?
9. What evidence proves a backup is application-consistent?
10. How should RPO and RTO be measured during recovery?

## 56. References

- [Terraform saved plans and sensitive values](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [GitLab job rules and merge request defaults](https://docs.gitlab.com/ci/jobs/job_rules/)
- [DR planning and objectives](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [Backup for GKE scope and exclusions](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/concepts/backup-for-gke)
- [Node upgrade strategies](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies)
- [GKE service discovery](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/service-discovery)
- [GitLab pipeline syntax and artifact dependencies](https://docs.gitlab.com/ci/yaml/)

- [GKE documentation](https://docs.cloud.google.com/kubernetes-engine/docs)
- [GKE baseline security](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/security-overview)
- [GKE regional clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters)
- [GKE Cluster Autoscaler](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler)
- [GKE network isolation and private nodes](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/latest/network-isolation)
- [GKE Gateway API](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/gateway-api)
- [GKE Persistent Disk CSI](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/gce-pd-csi-driver)
- [GKE Filestore CSI](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/filestore-csi-driver)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Binary Authorization](https://docs.cloud.google.com/binary-authorization/docs)
- [Cloud Audit Logs](https://docs.cloud.google.com/logging/docs/audit)
- [GKE Observability](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/observability)
- [GKE Upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster)
- [Terraform Google Provider](https://registry.terraform.io/providers/hashicorp/google/latest/docs)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)

---

**Chapter 080 complete — Part 16: Google Kubernetes Engine complete (Chapters 076–080).**
- [jq input handling and slurp mode](https://jqlang.org/manual/)

---

[← Previous · 079](079-gke-security-workload-identity-federation-observability-upgrade-operations.md) · [GitOps index](../README.md) · [Next · 081 →](../17-multicloud-multicluster/081-multicloud-multicluster-gitops-architecture-governance-platform-foundations.md)
