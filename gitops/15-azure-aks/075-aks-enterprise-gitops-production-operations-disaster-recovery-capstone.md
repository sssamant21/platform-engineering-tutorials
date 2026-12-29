# Chapter 075 — AKS Enterprise GitOps Production Operations and Disaster Recovery Capstone

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 15:** Azure Kubernetes Service (AKS) — Final Capstone  
**Chapter:** 075 / 100  
**Audience:** Platform Engineers, SREs, DBREs, DevSecOps, Incident Commanders and Azure Architects

> **Safety:** Execute destructive tests only in a disposable AKS staging cluster using synthetic data, dedicated Azure identities and approved budgets. Never remove production node pools, alter shared private DNS, delete live persistent volumes, force-drain production workloads or expose a private API endpoint to solve a connectivity issue. Backups and restores must be tested before any disaster exercise.

## 1. Capstone mission

Build, secure, operate, troubleshoot and recover a production-oriented Azure Kubernetes Service platform managed with Terraform, GitLab CI/CD and Argo CD.

This capstone integrates:

- [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) — AKS architecture, Terraform provisioning and platform foundations.
- [Chapter 072](072-aks-node-pools-autoscaling-scheduling-production-capacity-management.md) — Node pools, autoscaling, scheduling and capacity.
- [Chapter 073](073-aks-networking-ingress-azure-disk-azure-files-csi-gitops.md) — Networking, ingress, Azure Disk and Azure Files CSI.
- [Chapter 074](074-aks-security-microsoft-entra-workload-identity-observability-upgrade-operations.md) — Microsoft Entra security, workload identity, observability and upgrades.

**Required result:** An independent reviewer can reproduce the AKS platform, deploy a signed immutable image through an approved GitOps workflow, verify least-privilege cloud access, restore a stateful workload from tested backups and confirm SLOs after simulated failures.

## 2. End-to-end reference architecture

| Path | Decision and dependencies |
| --- | --- |
| Infrastructure | Protected Terraform revision → separate environment state → network, managed identities, private AKS and node pools |
| Workload scaling | HPA requests replicas → scheduler places Pods → unschedulable demand may cause node scaling |
| Release | GitLab verifies the built digest → independent GitOps review → Argo CD reconciliation and admission → kubelet pulls from ACR |
| Application access | ServiceAccount federation → managed identity → permitted Key Vault or Storage operations |
| Service traffic | Private DNS → internal frontend → TLS listener → healthy backend → application transaction |
| Recovery | Independently accessible data and release artifacts → isolated recovery environment → single-writer cutover → validation |

**Ownership:** Terraform manages Azure infrastructure, identities and foundational AKS configuration; Argo CD manages delegated Kubernetes workloads and controllers; AKS-managed control loops own node scaling and managed control-plane operations. Avoid overlapping ownership.

## 3. Capstone acceptance contract

| Domain | Minimum demonstration | Evidence |
| --- | --- | --- |
| Azure landing zone | Correct tenant, subscription, region and policies | Azure inventory |
| Infrastructure | Repeatable private AKS Terraform provisioning | Plan and outputs |
| Identity | Scoped Entra, RBAC and Workload ID | Positive/negative tests |
| Compute | Resilient system/user pools and autoscaling | Node and HPA events |
| Networking | DNS, CNI, internal ingress and TLS | Connectivity tests |
| Storage | Encrypted PVCs and verified restore | Backup/checksum |
| Delivery | Signed digest via reviewed GitLab GitOps MR | Pipeline and Argo CD |
| Security | Admission, Key Vault and audit logs | Denial/audit evidence |
| Observability | Alerts, dashboards and SLOs | Synthetic incident |
| Disaster recovery | Rebuild and data restoration | RPO/RTO transcript |
| FinOps | Tagged resources, budgets and cleanup | Cost report |

## 4. Recovery objectives

Set workload-specific RPO/RTO and availability objectives before testing. Illustrative staging acceptance targets:

| Indicator | Exercise target |
| --- | --- |
| Required workload replicas | All Ready after recovery |
| Private API connectivity | Available to approved operators |
| Internal ingress | Healthy TLS and backend targets |
| Backup integrity | Checksum/application consistency pass |
| RPO | No more than 15 minutes in the selected design |
| RTO | No more than 60 minutes in the selected design |
| Unauthorized cloud access | Denied |
| Untrusted image admission | Denied in enforced scope |

Targets are examples, not claims of production suitability. If data replication, backup frequency or Azure resource provisioning cannot meet these values, revise the architecture or targets before approval.

### Can the backup design meet 15 minutes?

The [Azure Backup for AKS support matrix](https://learn.microsoft.com/azure/backup/azure-kubernetes-service-cluster-backup-support-matrix) documents a four-hour minimum scheduled interval for the Operational Tier. For eligible Azure Disk volumes, the Vault Tier transfers one scheduled recovery point per day and secondary-region data can be up to 36 hours behind. Neither schedule alone supports the 15-minute target.

Use a tested application-level recovery path for that target. For example, ship ordered transaction logs to independent regional storage, monitor the last durable contiguous transaction and verify that a separate restore can replay through it. Include replication lag, backup availability and replay duration in the decision. If the design cannot meet the target, record a failed objective and review the design or obtain approval for a different target before another exercise.

### Measure the complete outage

Record UTC timestamps from synchronized clocks and keep an independent ledger of acknowledged synthetic writes. Use the latest contiguous transaction recovered at or before the interruption. A missing intermediate write fails integrity even if the latest timestamp looks recent. Record the count and IDs of lost writes. Use the oldest consistent recovery point across dependent stores.

Start the downtime clock at interruption, including detection, declaration, bootstrap and DNS convergence. Stop when isolated test traffic reaches the recovered service and the agreed read/write, security and availability checks have held for the observation period. Confirm the original writer cannot commit before enabling the recovered writer. Record Lab O restore timing separately from the full Lab P outage.

This Python 3 example evaluates the two time limits in seconds and three required verdicts. Invalid timelines raise an error. A reviewer must substantiate the verdicts independently.

~~~python
from datetime import datetime, timedelta, timezone
import re

def recovery_check(point, interruption, restored, *, integrity, service, fenced):
    def utc(value):
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
        ):
            raise ValueError("Expected UTC timestamp with seconds")
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

    last, start, end = map(utc, (point, interruption, restored))
    if not last <= start <= end:
        raise ValueError("Inconsistent recovery timeline")
    age, outage = start - last, end - start
    passed = (
        age <= timedelta(minutes=15)
        and outage <= timedelta(minutes=60)
        and all(x is True for x in (integrity, service, fenced))
    )
    return int(age.total_seconds()), int(outage.total_seconds()), passed

print(recovery_check("2026-12-28T11:48:00Z", "2026-12-28T12:00:00Z",
                     "2026-12-28T12:52:00Z", integrity=True, service=True, fenced=True))
# (720, 3120, True)
~~~

With the example timestamps the data age is 12 minutes and the outage lasts 52 minutes. This result covers one trial. It does not establish worst-case coverage or replace the section 47 acceptance review.

## 5. Prerequisites

- Dedicated staging Azure subscription/resource group and cost budget.
- Azure CLI, kubelogin, Terraform, kubectl and Helm.
- Approved AKS region, Kubernetes version, VM SKUs and quotas.
- Private API access through approved network and DNS.
- Entra groups, Azure RBAC and workload identity federation.
- System and user node pools with availability and autoscaling plan.
- Azure CNI, CoreDNS, Azure Disk/Files CSI and ingress controller.
- Azure Container Registry with signed synthetic images.
- GitLab protected branches, CI identity and GitOps repository.
- Argo CD with restricted AppProjects and approved bootstrap method.
- Azure Monitor, Log Analytics, managed Prometheus/Grafana.
- Synthetic stateful data, backup target and recovery region plan.
- Security review, change approval, incident commander and teardown owner.

## 6. Environment preflight

Use the [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) private operator session from sections 5 and 17, including jq, private71, k71 and the temporary kubeconfig. Start a separate session for each cluster. For the recovery environment replace the staging defaults before creating any context and verify the full resource ID against its own change record. The following read-only inventory assumes a healthy, already bootstrapped target.

~~~bash
set -eu -o pipefail
[[ "$rid" == "${APPROVED_AKS_RESOURCE_ID:?required}" ]] || exit 1
live=$(private71)
[[ -n "$live" && "$live" == "$host71" ]] || exit 1
az aks show --subscription "$sub" -g "$rg" -n "$cluster" \
  --query '{id:id,region:location,version:currentKubernetesVersion,state:provisioningState,private:apiServerAccessProfile.enablePrivateCluster}' -o json
az aks nodepool list --subscription "$sub" -g "$rg" --cluster-name "$cluster" -o table
k71 get nodes -o wide
k71 get pods -A
k71 get storageclasses,csidrivers
k71 -n argocd get applications.argoproj.io
~~~

For a new environment first validate the deployment identity, tenant, subscription, region, state and network design. Repeat the cluster checks after provisioning and the application inventory after bootstrap. During an outage use the independently verified Azure management path for operation status.

**Stop conditions:** wrong subscription, unexpected cluster context, missing backup, unknown Terraform state owner, inadequate budget, missing private connectivity or unresolved production impact.

## 7. Reference repository

~~~text
aks-enterprise-capstone/
  terraform/
    backend.tf
    versions.tf
    providers.tf
    networking.tf
    identities.tf
    aks.tf
    nodepools.tf
    diagnostics.tf
    outputs.tf
    environments/
      staging.tfvars
      staging.backend.hcl
      recovery.tfvars
      recovery.backend.hcl
  gitops/
    bootstrap/
      argocd/
    clusters/
      aks-staging/
        platform/
          security/
          networking/
          ingress/
          storage/
          observability/
        applications/
          stateless-demo/
          stateful-demo/
    policies/
  ci/
    validate-terraform.sh
    validate-manifests.sh
    run-application-tests.sh
    build-and-push.sh
    scan-and-sign.sh
    verify-image-signature.sh
    propose-protected-gitops-mr.sh
    check-aks-policy.sh
    generate-evidence.sh
  runbooks/
    private-api-recovery.md
    nodepool-capacity.md
    workload-identity.md
    ingress-dns.md
    storage-restore.md
    gitops-rollback.md
    cluster-rebuild.md
  evidence/
    acceptance-report.md
~~~

Script names are illustrative and must be implemented and tested. Never commit Terraform state, plan artifacts containing sensitive data, kubeconfigs, credentials or Key Vault secret values.

## 8. Terraform state and infrastructure governance

Use approved Azure remote backend with encryption, access control, versioning and state locking. Pin Terraform and AzureRM provider versions. Review every plan, including resource deletions and role assignment changes.

Use a clean working directory for each environment. Pre-create the backend outside the deployment stack. Confirm the approved backend account, container, state key, provider tenant, subscription and identity separately from the operator session. The recovery key must differ from the source key. Never copy source state to instantiate a second cluster.

Run from a fresh trusted repository root with a clean Terraform environment. Set PRIVATE_PLAN_ROOT to an existing absolute, encrypted, operator-only directory outside all checkouts. Disable terminal capture before starting. Verify the backend, identity and workspace separately. Treat plan output as sensitive and expire saved plans under the approved retention policy.

~~~bash
set -eu -o pipefail
umask 077
env75=${APPROVED_ENVIRONMENT:?required}
case "$env75" in
  staging|recovery) ;;
  *) exit 1 ;;
esac
set +x
# Supply the physical directory path with no symlinks or trailing slash.
[[ ${PRIVATE_PLAN_ROOT:?required} == /* ]] || exit 1
root=$(cd -- "$PRIVATE_PLAN_ROOT" && pwd -P)
[[ "$root" == "$PRIVATE_PLAN_ROOT" && "$root" != / ]] || exit 1
repo=$(git rev-parse --show-toplevel)
repo=$(cd -- "$repo" && pwd -P)
[[ "$root" != "$repo" && "$root" != "$repo/"* ]] || exit 1
if git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then exit 1; fi
plans=$(mktemp -d "$root/aks-plan.XXXXXXXX")
plans=$(cd "$plans" && pwd -P)
terraform -chdir=terraform fmt -check
terraform -chdir=terraform init -lockfile=readonly \
  -backend-config="environments/$env75.backend.hcl"
terraform -chdir=terraform validate
terraform -chdir=terraform plan -var-file="environments/$env75.tfvars" -out="$plans/aks.tfplan"
terraform -chdir=terraform show "$plans/aks.tfplan"
~~~

For recovery, adapt the staging names, tags, CIDRs, regional dependencies and identity bindings from Chapter 071. Use a distinct state key and validate the rendered target. Selecting a different input file alone cannot change hardcoded values. Review the saved plan privately, bind approval to its source revision and state key, and discard stale plans. Use a reviewed provider lock file. Remove sensitive artifacts under the approved retention procedure.

Apply only through protected change control. Plan files can contain sensitive information and should not be published as unrestricted CI artifacts.

## 9. AKS private networking

Validate Azure CNI mode, nonoverlapping VNet/Pod/Service CIDRs, NSGs, UDRs, egress, CoreDNS and private DNS. The private AKS API must remain reachable from approved operators and only those runners that need direct API access without broadening public exposure.

Check actual network mode and policy dataplane before relying on NetworkPolicy manifests. Private endpoints for Key Vault, ACR or Storage introduce additional DNS and routing dependencies.

## 10. Node pools and capacity

Keep a stable On-Demand system pool for critical add-ons and Argo CD. Use user pools for applications, with documented autoscaling bounds, VM-family quota, AZ spread, workload requests and Spot restrictions.

Use HPA for Pod replicas and supported AKS Cluster Autoscaler or node auto-provisioning for node capacity. Keep the HPA-managed replica count out of the fixed GitOps desired state and ignore live autoscaled node count changes in Terraform while managing min/max bounds. Do not configure conflicting autoscaler ownership or assume NAP is compatible with every existing cluster configuration.

## 11. Azure Disk and Azure Files recovery

Azure Disk CSI is suited to supported block-storage workloads with topology constraints; Azure Files CSI supports appropriate shared filesystem patterns. Neither replaces application-consistent backup.

For disaster recovery, verify:

1. StorageClass and reclaim policy.
2. Encryption/key availability in recovery environment.
3. Backup retention and independent access.
4. Snapshot and backup restore semantics.
5. PVC topology and node placement.
6. Database or application integrity.
7. Traffic cutover and rollback criteria.

### Restore paths and scope

| Path | Check before relying on it |
| --- | --- |
| CSI snapshot in the staging cluster | Follow [Chapter 073](073-aks-networking-ingress-azure-disk-azure-files-csi-gitops.md). Wait for readyToUse, request sufficient capacity in a new claim in the snapshot namespace, attach a separate consumer and verify a distinct volume ID. |
| Azure Disk regional recovery | Verify supported size, encryption and networking for every disk. Azure Backup cross-region restore requires eligible vaulted data, geo-redundant vault storage, Cross Region Restore and an Azure paired region. Test with the intended identity and target cluster. |
| Azure Files | Azure Backup for AKS supports eligible SMB shares in the Operational Tier only. Check the current support matrix before each drill. Require Azure Files CSI 1.32 or later and at most 25,000 files per eligible share under the reviewed limits. Reconcile the actual protected volumes with the expected inventory. The service excludes NFS and private endpoint shares and cannot restore those share snapshots across regions or subscriptions. Preserve [Chapter 073](073-aks-networking-ingress-azure-disk-azure-files-csi-gitops.md) private networking and test an independent application export and import to a fresh share. |
| Application backup | Restore a verified base copy, replay ordered changes, validate application invariants and compare the independent transaction ledger before traffic moves. |

Reconcile the full PVC inventory with protected volume IDs and restore results. Unsupported resources can be skipped. Never weaken disk or file network restrictions to qualify for backup. Rebuild excluded platform components from approved sources. For a different namespace use a supported import or remapping operation. A namespace-local snapshot reference alone cannot transfer data to another cluster.

## 12. Microsoft Entra and Workload ID

Use Microsoft Entra groups, Azure RBAC and Kubernetes authorization appropriately. Federated Workload ID trust must match the exact AKS OIDC issuer and ServiceAccount subject; the managed identity requires separately scoped Azure resource permissions.

For the recovery cluster read its own issuer, preserve the exact URL and use audience api://AzureADTokenExchange. Configure the recovery credential for the intended namespace and ServiceAccount. Verify the client ID in the workload and grant resource access to the correct principal object ID. Test kubelet ACR access independently. Do not overwrite working source trust to perform a rehearsal.

Never use long-lived client secrets when workload federation is supported. Test both permitted and denied operations, and confirm Key Vault access does not leak into Git or CI logs.

## 13. GitLab and Argo CD release chain

~~~text
Source MR -> unit/integration tests
          -> build and push immutable OCI image digest
          -> SBOM and vulnerability scan bound to digest
          -> signing/provenance verification
          -> protected GitOps MR
          -> CODEOWNERS/security approval
          -> Argo CD sync
          -> admission verification
          -> Pod imageID + readiness + SLO
~~~

CI should not hold persistent cluster-admin kubeconfig. Argo CD AppProjects should restrict repositories, destinations and privileged resource kinds. Rollback through reviewed Git history rather than untracked imperative mutation.

## 14. Illustrative GitLab pipeline

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'

stages: [validate, test, build, verify, promote]

.release:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'

validate:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/platform-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/validate-terraform.sh
    - ./ci/validate-manifests.sh

test:
  rules:
    - when: on_success
  stage: test
  image: registry.example.internal/ci/test-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/run-application-tests.sh

build:
  extends: .release
  stage: build
  image: registry.example.internal/ci/oci-builder@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/build-and-push.sh
    - test -s image.ref
  artifacts:
    paths: [image.ref]
    expire_in: 1 day

verify:
  extends: .release
  needs: [build]
  stage: verify
  image: registry.example.internal/ci/security-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - |
      ref=$(cat image.ref)
      digest=${ref##*@sha256:}
      printf '%s\n' "$digest" | LC_ALL=C grep -Ex '[0-9a-f]{64}' >/dev/null || exit 1
      test "${#digest}" -eq 64 || exit 1
      printf '%s@sha256:%s\n' "${APPROVED_REPOSITORY:?}" "$digest" | cmp - image.ref || exit 1
    - ./ci/scan-and-sign.sh image.ref
    - ./ci/verify-image-signature.sh image.ref > verified.ref
    - test -s verified.ref
    - cmp image.ref verified.ref
    - ./ci/check-aks-policy.sh verified.ref
  artifacts:
    paths: [verified.ref]
    expire_in: 1 day

promote:
  extends: .release
  needs: [verify]
  stage: promote
  image: registry.example.internal/ci/gitlab-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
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

The images and scripts are interfaces to implement. Use shell-capable runners with cmp. Run merge request validation and tests in isolation without Azure, signing or promotion credentials. Enforce protected refs and trusted runner access outside the pipeline too. Scope short-lived federated credentials to each job.

Set APPROVED_REPOSITORY from a protected allowlist outside the build artifacts. Use the exact registry and repository path without a tag or digest. The verify and promote jobs require one lowercase SHA-256 digest followed by one newline.

Require a single approved ACR repository@sha256 reference in image.ref. Bind the SBOM, scan, signature and provenance to this digest. Verification must check the trusted signer, issuer, expected source revision and attestations and emit only the verified reference on success. Fail closed on missing evidence. The byte comparison detects handoff errors. It cannot verify a signature. Independently enforce verification in the receiving project and at admission. The final job proposes an MR and cannot approve it.

For a multi-platform image, retain the signed index and platform manifest mapping. Runtime imageID formats vary. Resolve the running artifact through registry metadata and prove that its platform manifest belongs to the approved index.

## 15. Operational observability

Capture Azure Activity Log, AKS Kubernetes audit logs, Azure Monitor Container Insights, managed Prometheus metrics, Grafana dashboards, Argo CD reconciliation and application traces.

Critical signals include node Ready capacity, Pod Pending duration, Azure CNI/DNS failures, ingress target health, TLS expiry, CSI attach/mount failures, Workload ID token exchange, Key Vault errors, GitOps drift and application error/latency SLOs.

Correlate role changes through Azure Activity Log, token exchange through Entra sign-in evidence, secret access through vault diagnostics and API requests through Kubernetes audit. Use kube-audit for read evidence because AKSAuditAdmin excludes get and list. Alert separately on missing telemetry and workload failure.

## 16. Change and upgrade readiness

Before an AKS upgrade, inventory Kubernetes APIs, node images, CNI/CSI drivers, ingress, admission, Argo CD and autoscaling. Confirm surge capacity, PDBs, topology, backup and forward-repair procedures.

Rehearse the node image change in Lab N and the control-plane upgrade in [Chapter 074](074-aks-security-microsoft-entra-workload-identity-observability-upgrade-operations.md) Lab N as separate operations. Use an offered upgrade path, advance the control plane before target-version pools and hold the next batch on SLO breach. Do not rely on control-plane downgrade. Test compatible forward repair or replacement-cluster recovery in staging.

## 17. Disaster recovery design

A second AKS cluster is not automatically a disaster recovery solution. Define whether the recovery region has preprovisioned network/identity dependencies, data replication, container registry availability, private DNS, Key Vault access and sufficient quota.

Design warm standby, cold rebuild or active-active based on actual RPO/RTO and cost. Store infrastructure, GitOps and backup evidence in locations accessible during primary-region failure. Test dependencies explicitly.

### Cutover and failback

Labs O and P assume a single-writer service. Assign a cutover authority. Isolate rehearsal DNS, queues, payment or notification integrations and external side effects. Keep Argo CD workload sync and prune on hold while restoring storage. Check that a recovery deployment cannot accidentally point to source databases or shares.

1. Stop source writers and enforce exclusion at the data or lease layer. Prove the old writer cannot commit even if clients retain stale DNS. If this cannot be shown, keep the recovery service read-only and escalate.
2. Restore into new storage. Verify the recovery point, release compatibility, identity denials, backups and integrity before enabling the recovered writer.
3. Shift isolated test traffic progressively. Record DNS convergence, successful reads and writes, error rate and latency. Stop the trial if duplicate processing or inconsistent data appears.
4. Before failback, reconcile every write accepted at the recovery site. Fence that writer before reopening the original site. A DNS reversal alone can lose data.

## 18. Incident response governance

Use a declared incident commander, platform lead, security lead, application owner and communications owner. Record event timestamps, change IDs, affected services, containment decisions, recovery steps, measured RTO and corrective actions.

Do not perform unreviewed destructive commands merely to clear alerts. Prioritize data integrity and security boundaries.

For each lab capture a baseline, test owner, spend and time limits, stop criteria, recovery revision and observed result. Stop on unexpected access, loss of isolation, data risk or service degradation beyond the agreed threshold. Keep tabletop, mocked and live results distinct.

## 19. Lab A — Azure landing zone audit

1. Verify tenant, subscription, region and AKS context.
2. Review Terraform state, role assignments and Azure Policy.
3. Inspect VNet, NSGs, UDRs and private DNS.
4. Confirm Azure budget and required tags.
5. Validate break-glass access procedure.
6. Archive redacted evidence.

**Pass:** no unapproved subscription, network or identity ownership.

## 20. Lab B — Terraform reproducibility

1. Pin approved provider/module versions.
2. Run fmt, validate and plan.
3. Review plan for destructive changes.
4. Apply to disposable staging environment.
5. Verify Azure resources match desired state.
6. Document rollback and state recovery.

**Pass:** infrastructure is reproducible through reviewed IaC.

## 21. Lab C — Entra and Kubernetes RBAC

1. Create staging observer role assignment.
2. Authenticate using kubelogin.
3. Verify permitted namespace read.
4. Use the [Chapter 074](074-aks-security-microsoft-entra-workload-identity-observability-upgrade-operations.md) authorization reviews for Secret and mutation denials without reading Secret values.
5. Capture the role assignment in Activity Log. Request a harmless test ConfigMap outside the allowed namespace and verify an actual 403 in Kubernetes audit. Distinguish transport errors from denial.
6. Revoke test access.

**Pass:** least privilege is demonstrated.

## 22. Lab D — Workload ID and Key Vault

1. Create user-assigned managed identity.
2. Configure exact AKS OIDC federated credential.
3. Annotate the ServiceAccount with the client ID, label the Pod template for workload identity and deploy a fresh test Pod.
4. Read synthetic Key Vault secret with scoped access.
5. Attempt unauthorized resource access.
6. Rotate synthetic secret and verify reload.

**Pass:** no static Azure credentials and negative authorization test passes.

## 23. Lab E — System/user pool resilience

1. Inspect system pool and user pool AZ placement.
2. Verify critical add-ons on stable system capacity.
3. Increase synthetic workload requests.
4. Observe user pool autoscaling.
5. Verify spare capacity, PDB allowances and local data safety before an approved single-node drain. Stop on blocked evictions and restore schedulability afterward.
6. Verify recovery and SLO impact.

**Pass:** platform controllers remain healthy during user capacity changes.

## 24. Lab F — Spot and batch interruption

1. Give the retryable synthetic batch Job a toleration for `kubernetes.azure.com/scalesetpriority=spot:NoSchedule` and required node affinity for `kubernetes.azure.com/scalesetpriority=spot`. A toleration alone permits scheduling without selecting the Spot pool. Verify the assigned node and pool before testing interruption.
2. Confirm taints, tolerations and node affinity.
3. Simulate interruption using approved test mechanism.
4. Verify retries/checkpoint handling.
5. For a Spot-only selector, verify a separate approved regular-pool template can resume the checkpoint without duplicate commits. A retry alone cannot change the selector.
6. Record cost and recovery evidence.

**Pass:** batch workload tolerates interruption.

## 25. Lab G — Azure CNI and CoreDNS

1. Record CNI mode and Pod/Service CIDRs.
2. Deploy synthetic DNS client and API Service.
3. Verify Service discovery and EndpointSlices.
4. Simulate isolated DNS misconfiguration.
5. Restore DNS without changing private API exposure.
6. Validate connectivity.

**Pass:** DNS and Pod networking are diagnosable.

## 26. Lab H — Internal ingress and TLS

1. Deploy synthetic application.
2. Configure approved internal ingress controller.
3. Provision private DNS and test certificate.
4. Verify HTTPS and backend health.
5. Simulate backend readiness failure.
6. Restore service and validate no public exposure.

**Pass:** ingress meets security and availability objectives.

## 27. Lab I — Azure Disk CSI persistence

1. Create encrypted disposable Azure Disk PVC.
2. Mount into synthetic StatefulSet.
3. Write data with checksum.
4. Restart Pod and verify persistence.
5. Verify a zonal disk, stop the synthetic writer and confirm detachment before testing an incompatible zone. A supported ZRS disk may attach across zones.
6. Restore scheduling and verify integrity.

**Pass:** storage topology and persistence are understood.

## 28. Lab J — Azure Files CSI shared storage

1. Provision approved Azure Files RWX PVC.
2. Mount on two synthetic Pods on distinct nodes and verify placement.
3. Test shared read/write behavior.
4. Inspect SMB/NFS network dependencies.
5. Simulate a blocked path only on an isolated worker and test endpoint. A Pod policy may not affect the CSI node mount.
6. Restore access and verify consistency.

**Pass:** shared filesystem works without broad storage account access.

## 29. Lab K — Signed image GitOps promotion

1. Build synthetic application and produce SBOM.
2. Scan and sign image digest.
3. Propose protected GitOps MR.
4. Obtain independent approval.
5. Merge and verify Argo CD reconciliation.
6. Trace the running Pod artifact to the signed digest, including the selected platform manifest for an index.

**Pass:** release chain is traceable end-to-end.

## 30. Lab L — GitOps rollback and admission

1. Deploy a reviewed healthy revision.
2. Introduce synthetic application regression.
3. Confirm alert and Argo CD health.
4. Confirm the previous image supports the current schema and data before reverting through a reviewed GitOps MR. Otherwise use a verified forward fix.
5. Validate admission policy remains enforced.
6. Confirm service recovery.

**Pass:** rollback does not bypass security or erase stateful data.

## 31. Lab M — Audit and observability

1. Enable approved AKS diagnostics and Azure Activity Log export.
2. Verify managed Prometheus targets and Grafana dashboards.
3. Generate synthetic denied API request.
4. Confirm log correlation and alert routing.
5. Generate a synthetic workload availability alert.
6. Measure detection latency.

**Pass:** security and reliability incidents are observable.

## 32. Lab N — Node image upgrade rehearsal

1. Review node pool versions and supported images.
2. Validate PDBs, surge capacity and AZ spread.
3. Perform approved staging node image update.
4. Observe cordon, drain and replacement.
5. Verify storage mounts, DNS, ingress and workloads.
6. Record disruption and forward-recovery plan.

**Pass:** node maintenance stays within SLO.

## 33. Lab O — Backup and isolated restore

1. Generate synthetic stateful dataset and checksum.
2. Perform application-consistent backup and supported snapshot.
3. Record backup ID, source volume IDs, UTC interruption time and the transaction ledger.
4. Restore to a fresh PVC following section 11. Exercise a separate namespace only via a supported transfer path.
5. Verify new storage IDs, recovered writes, application semantics and checksums before reopening a writer.
6. Measure data age and component restoration time. Preserve the approved recovery point for Lab P.

**Pass:** every required store is independently restored and the data meets the agreed integrity and recovery-point criteria. End-to-end service recovery requires Lab P.

## 34. Lab P — Recovery cluster rebuild

1. Declare the simulated interruption, begin timing and fence source writes. Record which standby dependencies already exist.
2. Use reviewed recovery state and IaC to provision an isolated recovery VNet, private DNS, AKS and pools in the approved region. Verify that the source environment is unchanged.
3. Recreate Entra roles, recovery-specific federation, Key Vault access and ACR pulls. Verify allowed and denied operations.
4. Bootstrap admission, monitoring, CSI and Argo CD from pinned sources. Hold workload sync until storage is validated.
5. Restore every required store from a recovery point available without the source region. Confirm the ledger and application consistency.
6. Resume approved workloads, shift isolated traffic per section 17 and verify TLS, authorization, read/write health and alerts.
7. Run the section 4 calculation and document cost, evidence and the failback decision.

**Pass:** the recovered service meets both approved objectives with single-writer safety and independent regional access. A same-region test alone leaves regional recovery pending.

## 35. Lab Q — Incident command simulation

1. Simulate combined Pod Pending, ingress 5xx and CSI mount failure.
2. Assign incident commander and technical leads.
3. Correlate Azure Monitor, Kubernetes events and GitOps revisions.
4. Identify independent failures versus shared dependency.
5. Recover without destructive PVC operations.
6. Produce incident timeline and corrective actions.

**Pass:** incident response is coordinated and auditable.

## 36. Lab R — FinOps and teardown

1. Inventory AKS control-plane tier, VMs, disks, Files, ingress, NAT and monitoring costs.
2. Review node pool utilization and autoscaling bounds.
3. Verify cost tags and budget alerts.
4. Identify orphaned load balancers and volumes.
5. Preserve required recovery evidence.
6. Remove test ingress and LoadBalancer Services while controllers still run. Check retained disks, file shares, snapshots, restore staging resources and DNS. Review a fresh plan for the disposable environment before retiring clusters and networking. Preserve required keys, backups and remote state.

**Pass:** no unintended chargeable test resources remain.

## 37. Troubleshooting — twenty integrated scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | AKS API unreachable | Private DNS/routing | Restore approved access path |
| 2 | kubectl Unauthorized | Entra/kubelogin/tenant | Verify caller identity |
| 3 | kubectl Forbidden | Azure/Kubernetes RBAC | Repair scoped authorization |
| 4 | Terraform AKS create fails | Quota/region/permissions | Inspect Azure operations |
| 5 | System Pods Pending | System pool capacity | Restore stable nodes |
| 6 | Autoscaler fails | Max count/VM quota | Repair capacity bounds |
| 7 | Spot workload interrupted | Azure capacity reclaim | Retry/fallback |
| 8 | Pod networking fails | Azure CNI/subnet | Inspect dataplane and IPs |
| 9 | DNS SERVFAIL | CoreDNS/upstream/private DNS | Restore DNS dependency |
| 10 | Internal ingress unavailable | LB/NSG/route | Trace frontend/backend |
| 11 | TLS failure | Certificate/hostname | Restore approved certificate |
| 12 | Azure Disk PVC Pending | CSI/topology | Inspect provisioner |
| 13 | Azure Disk attach fails | AZ mismatch/attachment | Restore compatible node |
| 14 | Azure Files mount fails | SMB/NFS/private endpoint | Repair network/access |
| 15 | Workload ID token exchange fails | Federation subject/issuer | Repair exact trust |
| 16 | Key Vault AccessDenied | Resource RBAC | Restore minimum permission |
| 17 | ACR ImagePullBackOff | Kubelet pull access | Restore registry authorization |
| 18 | Argo CD sync denied | AppProject/admission | Correct GitOps policy |
| 19 | Node upgrade stalls | PDB/surge capacity | Restore headroom |
| 20 | DR restore invalid | Backup consistency/keys | Use verified recovery point |

## 38. Runbook — AKS private API outage

1. Confirm Azure subscription and AKS provisioning state.
2. Verify operator identity and kubelogin.
3. Resolve private API FQDN from approved network.
4. Check private DNS zone links, VPN/ExpressRoute and NSGs.
5. Restore private connectivity without public exposure.
6. Validate kubectl, Argo CD and critical workloads.
7. Record incident evidence and preventive controls.

## 39. Runbook — system/user pool capacity incident

1. Identify Pending Pods, requests and scheduler events.
2. Inspect system/user pool Ready nodes and AZ distribution.
3. Check autoscaler bounds, Azure quota and VM SKU capacity.
4. Restore approved system or user pool headroom.
5. Verify Pod readiness and PDB/topology behavior.
6. Measure application SLO and cost impact.
7. Update capacity forecast.

## 40. Runbook — workload identity or Key Vault outage

1. Identify ServiceAccount, managed identity and target Key Vault.
2. Validate OIDC issuer, audience, federated subject and Pod label.
3. Check Azure role scope and Key Vault network path.
4. Restore least-privilege trust and authorization.
5. Verify synthetic allowed and denied operations.
6. Rotate exposed secrets if compromise is suspected.
7. Preserve audit evidence.

## 41. Runbook — ingress, CNI and DNS outage

1. Identify affected hostnames, Services, namespaces and AZs.
2. Inspect CoreDNS, EndpointSlices, Azure CNI and NetworkPolicy.
3. Check ingress controller, LB frontend, NSGs, TLS and routes.
4. Restore approved GitOps configuration or platform dependency.
5. Verify internal/private exposure.
6. Validate application SLO.
7. Archive logs and timeline.

## 42. Runbook — persistent volume incident

1. Identify PVC/PV, CSI driver, disk/share and encryption dependency.
2. Inspect CSI logs, Azure operations and storage topology.
3. Stop destructive changes and preserve backup evidence.
4. Restore supported attachment/mount or recover to new PVC.
5. Verify application-consistent data integrity.
6. Confirm source fencing, conduct a controlled cutover and compare observed data age and downtime with objectives.
7. Record corrective actions.

## 43. Runbook — failed GitOps release

1. Identify GitLab pipeline, source SHA, image digest and Argo CD revision.
2. Distinguish admission, image pull, identity, storage and runtime failures.
3. Pause unsafe promotions.
4. Revert via reviewed GitOps MR or deploy verified forward fix.
5. Protect persistent resources from unsafe pruning.
6. Validate readiness, ingress and application SLO.
7. Record RCA and regression checks.

## 44. Runbook — AKS upgrade failure

1. Freeze concurrent changes and inspect AKS operation status.
2. Review version compatibility, deprecated APIs and webhooks.
3. Check node pool surge, PDBs and Azure quota.
4. Restore compatible CNI/CSI/ingress controllers and nodes.
5. Validate identity, DNS, storage and GitOps.
6. Plan supported forward repair or replacement-cluster migration.
7. Do not assume control-plane downgrade.
8. Document incident and approval.

## 45. Runbook — full regional disaster recovery

1. Declare disaster, record the interruption time and objectives, freeze conflicting reconciliation and confirm single-writer fencing.
2. Establish recovery subscription/region/network and private DNS.
3. Provision AKS and stable capacity using separate recovery state and reviewed Terraform. Verify tenant, region and endpoint.
4. Restore Entra/Workload ID federation, Key Vault and ACR access.
5. Bootstrap platform controllers and policy from pinned GitOps state. Hold workload reconciliation and prune until data checks pass.
6. Restore application-consistent data to new storage.
7. Verify signed digest, admission, TLS, ingress and application SLO.
8. Follow section 17 for approved cutover and failback. Validate active traffic and preserve evidence before declaring recovery.

## 46. Evidence template

~~~text
Capstone / change ID:
Azure tenant, subscription, region and AKS cluster:
State key, version and restricted plan references:
AKS version, private endpoint and DNS:
System/user pools, VM SKUs, AZs and autoscaler bounds:
Azure CNI, subnet, NSG and routing:
Entra access, Kubernetes RBAC and Workload ID:
Key Vault, ACR and admission evidence:
Ingress controller, private DNS and TLS:
Azure Disk/Files CSI, PVC/PV and encryption:
GitLab pipeline, image digest and signature:
GitOps MR, Argo CD revision and approval:
Azure Monitor, Activity Log and AKS audit:
Per-store backup ID, restored volume, checksum and ledger verification:
Last contiguous commit, interruption and verified restoration UTC:
Observed data age and downtime versus RPO/RTO:
Source fencing, writer transfer and failback evidence:
Failure simulations and incident timeline:
Cost inventory and teardown:
Independent reviewers and archive:
~~~

Do not store credentials, decoded Kubernetes Secrets, private keys or Terraform state secrets in evidence archives.

## 47. Scored enterprise readiness assessment

| Domain | Points | Evidence |
| --- | ---: | --- |
| Azure landing zone and Terraform | 15 | Approved infrastructure and private access |
| Identity, Workload ID and security | 15 | Allowed/denied access, admission |
| Node pools and autoscaling resilience | 15 | Capacity and disruption labs |
| Networking, ingress and TLS | 10 | DNS, policy and endpoint tests |
| Persistent storage and disaster recovery | 20 | Verified backup and restore |
| GitLab/Argo CD release governance | 10 | Signed digest, MR and rollback |
| Monitoring and incident response | 10 | Alerts and runbooks |
| FinOps and evidence | 5 | Cost, ownership and audit |
| **Total** | **100** | |

**Pass:** at least 85/100 **and** all critical controls: no wrong-subscription changes, no unreviewed public API/ingress exposure, no unauthorized cloud or Kubernetes admin, no plaintext credentials, signed-image enforcement in required scope, and verified recovery meeting approved RPO/RTO.

Missing live evidence or required independent approval leaves readiness pending. Do not average away a failed critical control or report the section 4 calculator as a readiness score.

## 48. Final acceptance checklist

- [ ] Azure tenant, subscription, region and budget verified.
- [ ] Terraform state, plan and change governance approved.
- [ ] Private AKS API and DNS connectivity validated.
- [ ] System/user pool resilience and autoscaling tested.
- [ ] Azure CNI, CoreDNS and NetworkPolicy validated.
- [ ] Internal ingress, TLS and endpoint health verified.
- [ ] Azure Disk/Files CSI and reclaim policy reviewed.
- [ ] Application-consistent backup and isolated restore verified.
- [ ] Entra, Azure RBAC and Kubernetes authorization tested.
- [ ] Workload ID and Key Vault access least-privileged.
- [ ] ACR signed digest and admission policy validated.
- [ ] GitLab/Argo CD promotion and rollback demonstrated.
- [ ] Azure Monitor, Activity Log and AKS audit operational.
- [ ] Node image and control-plane upgrade rehearsed.
- [ ] Eighteen labs completed with evidence.
- [ ] Eight production runbooks reviewed.
- [ ] RPO/RTO, SLO and cost objectives accepted.
- [ ] Independent platform, security and SRE sign-off completed.

## 49. Knowledge check

1. Why is a private AKS API endpoint insufficient without private DNS and approved routing?
2. How do Azure RBAC and Kubernetes RBAC interact?
3. Why is Workload ID federation preferable to static client secrets?
4. How do HPA and AKS Cluster Autoscaler coordinate?
5. Why can strict topology constraints leave Pods Pending?
6. When should Azure Disk or Azure Files be used?
7. Why must CSI snapshots be paired with application-consistent backup?
8. How can GitLab and Argo CD preserve separation of duties?
9. Why is control-plane downgrade not a standard AKS upgrade rollback?
10. What evidence proves an AKS platform can be recovered securely in another region?

### Answer guide

1. A private client needs working name resolution, routing and permitted network access.
2. Azure roles cover management operations and configured AKS authorization. Kubernetes bindings remain relevant for controllers and ServiceAccounts.
3. Federation uses short-lived tokens without embedding a reusable client secret in the Pod.
4. HPA changes replica demand. The node autoscaler evaluates Pods that cannot fit on current nodes.
5. New capacity may still fail to supply an eligible zone, disk attachment or matching node.
6. Use Disk for compatible block workloads and Files for tested shared filesystem semantics.
7. Snapshot timing can miss transaction boundaries or related volumes. Recover to a verified consistent point.
8. CI proposes a verified immutable artifact. Independent review authorizes the change and Argo CD reconciles it.
9. Plan supported forward repair or a tested replacement. Reverting Git does not revert a managed control plane.
10. Require independent recovery access, evidence for every store, signed release verification, source fencing, negative authorization tests, healthy traffic and measured recovery.

## 50. References

- [Terraform saved plans and sensitive values](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Azure Kubernetes Service](https://learn.microsoft.com/azure/aks/)
- [AKS baseline architecture](https://learn.microsoft.com/azure/architecture/reference-architectures/containers/aks/baseline-aks)
- [AKS private clusters](https://learn.microsoft.com/azure/aks/private-clusters)
- [AKS node pools](https://learn.microsoft.com/azure/aks/create-node-pools)
- [AKS Cluster Autoscaler](https://learn.microsoft.com/azure/aks/cluster-autoscaler)
- [AKS networking](https://learn.microsoft.com/azure/aks/concepts-network)
- [AKS Azure Disk CSI](https://learn.microsoft.com/azure/aks/create-volume-azure-disk)
- [AKS Azure Files CSI](https://learn.microsoft.com/azure/aks/create-volume-azure-files)
- [AKS Workload Identity](https://learn.microsoft.com/azure/aks/workload-identity-overview)
- [AKS Key Vault CSI](https://learn.microsoft.com/azure/aks/csi-secrets-store-driver)
- [AKS monitoring](https://learn.microsoft.com/azure/aks/monitor-aks)
- [AKS upgrades](https://learn.microsoft.com/azure/aks/upgrade-aks-control-plane)
- [AKS Spot pool scheduling and eviction](https://learn.microsoft.com/azure/aks/spot-node-pool)
- [Terraform AzureRM](https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)

- [AKS backup support matrix](https://learn.microsoft.com/azure/backup/azure-kubernetes-service-cluster-backup-support-matrix)
- [AKS restore options](https://learn.microsoft.com/en-us/azure/backup/azure-kubernetes-service-cluster-restore)
- [GitLab job artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [GitLab rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Kubernetes CSI snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Terraform Azure backend](https://developer.hashicorp.com/terraform/language/backend/azurerm)
- [Cosign verification](https://docs.sigstore.dev/cosign/verifying/verify/)
- [AKSAuditAdmin coverage](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/aksauditadmin)

---

[← Previous · 074](074-aks-security-microsoft-entra-workload-identity-observability-upgrade-operations.md) · [GitOps index](../README.md) · [Next · 076 →](../16-google-gke/076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md)
