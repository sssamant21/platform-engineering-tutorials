# Chapter 081 — Multi-Cloud and Multi-Cluster GitOps Architecture, Governance and Platform Foundations

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 17:** Multi-Cloud and Multi-Cluster GitOps  
**Chapter:** 081 / 100  
**Audience:** SREs, Platform Engineers, DevSecOps, Cloud Architects, Security Engineers and Incident Commanders

> **Safety:** Use isolated non-production EKS, AKS and GKE clusters with synthetic applications and data. Multi-cluster controllers can propagate mistakes across environments. Do not register production clusters with broad cluster-admin credentials, enable unrestricted automated pruning, or use shared wildcard destinations. Every change must have a defined blast radius, rollback and independent approval.

## 1. Learning objectives

By the end of this chapter, you can:

1. Design a GitOps control plane across EKS, AKS and GKE.
2. Compare centralized, distributed and hub-and-spoke Argo CD topologies.
3. Define cluster identity, metadata and ownership contracts.
4. Register remote clusters with least-privilege access.
5. Deploy workloads using ApplicationSets and cluster generators.
6. Isolate environments through AppProjects, namespaces and policy.
7. Implement cloud-specific workload identity without static credentials.
8. Design cross-cloud networking, DNS, registry and secret boundaries.
9. Establish safe GitLab promotion and drift management.
10. Measure multi-cluster SLOs, capacity, cost and recovery readiness.

## 2. Architecture options

| Model | Advantages | Risks | Typical use |
| --- | --- | --- | --- |
| Central Argo CD managing remote clusters | Unified inventory and rollout | Control-plane concentration, remote credential/network dependency | Small-to-medium fleets |
| Per-cluster Argo CD | Strong blast-radius isolation, local recovery | More controllers and governance overhead | Regulated and high-criticality workloads |
| Regional/hub-and-spoke controllers | Balance of local autonomy and fleet governance | More complex routing and lifecycle | Large multi-region fleets |
| Pull-based agent design | Reduces inbound connectivity requirements | Product-specific agent trust and operations | Restricted/private networks |

Choose based on failure domains, sovereignty, security, network reachability and recovery objectives. A single central Argo CD installation is not automatically highly available across clouds.

## 3. Reference architecture

~~~text
                   GitLab protected repositories
                       /              \
            Infrastructure IaC     GitOps desired state
                    |                    |
             EKS / AKS / GKE       CI policy gates
                    |                    |
          cloud IAM federation      signed image digests
                    |                    |
         Cluster inventory / ownership registry
                    |
            Fleet governance contract
                    |
       Argo CD management namespace
       AppProject + ApplicationSet
              Applications
             /     |      \
          EKS     AKS     GKE
           |       |       |
       workloads workloads workloads
           \           |         /
         metrics / audit / SLO aggregation
                    |
            SRE incident command
~~~

In this central model, the AppProject, ApplicationSet and generated Applications live on the management cluster. The application controller connects to each destination API. Losing that controller interrupts reconciliation. Existing workloads may continue serving while their dependencies remain available.

## 4. Multi-cloud is not multi-region DR

A fleet of clusters across cloud providers provides potential placement diversity but not guaranteed service recovery. Applications may still depend on one database, one identity provider, one registry, one DNS zone or one Git server.

Map shared dependencies and failure domains before claiming resilience. Define data replication, write ownership, backup integrity, traffic steering and RPO/RTO independently of cluster count.

## 5. Cluster inventory contract

Every managed cluster must have a stable identifier, environment, provider, region, tenant, owner, security tier, lifecycle state and operational contact.

~~~yaml
apiVersion: v1
kind: Secret
metadata:
  name: cluster-eks-staging
  namespace: argocd
  labels:
    argocd.argoproj.io/secret-type: cluster
    platform.example.com/cluster-id: eks-staging
    platform.example.com/owner: platform
    platform.example.com/security-tier: internal
    platform.example.com/provider: aws
    platform.example.com/environment: staging
    platform.example.com/region: us-east-1
    platform.example.com/tenant: shared
    platform.example.com/lifecycle: active
  annotations:
    platform.example.com/contact: platform@example.invalid
type: Opaque
stringData:
  name: eks-staging
  server: https://eks-staging.example.invalid
  namespaces: demo-staging
  clusterResources: "false"
  config: |
    {}
~~~

**Illustration only:** This is not a functional secure cluster registration. Never commit a live Argo CD cluster Secret or token to Git. Use a supported registration mechanism with short-lived/federated credentials or securely provisioned cluster credentials, narrow permissions and a tested rotation process. Treat labels as untrusted until governance validates them.

For this exercise, require unique, immutable registration names equal to the inventory IDs. Bind each ID to the approved endpoint and provider resource identity. Reapprove replacements, even if they reuse a DNS name. Restrict the registration to the precreated demo-staging namespace. This narrows Argo CD discovery and management. Enforce the same scope at the remote API. Do not export raw Secret objects for inventory checks.

## 6. GitOps repository model

~~~text
gitops/
  fleet/
    inventory/
    policies/
    applicationsets/
    promotion/
  clusters/
    eks-staging/
      platform/
      applications/
    aks-staging/
      platform/
      applications/
    gke-staging/
      platform/
      applications/
  apps/
    demo/
      base/
      overlays/
        staging/
        production/
  security/
    projects/
    policies/
  runbooks/
    cluster-registration.md
    remote-sync.md
    credential-rotation.md
    rollback.md
    fleet-outage.md
~~~

Prefer immutable artifact references and explicit per-environment configuration. Avoid copying secrets, kubeconfigs or raw remote cluster tokens into repositories.

## 7. Fleet control-plane ownership

Terraform or the approved IaC system owns cloud infrastructure, networking, cluster IAM and foundational configuration. Argo CD owns delegated Kubernetes resources. GitLab CI validates, builds, signs and proposes promotion changes.

Fleet inventory should be reconciled through a governed source of truth. A cluster is not production-ready simply because it appears in the Argo CD UI.

## 8. Cluster onboarding lifecycle

~~~text
Request -> security review -> inventory metadata
        -> network reachability validation
        -> scoped identity / Kubernetes RBAC
        -> cluster registration
        -> platform add-ons
        -> policy and observability tests
        -> application onboarding
        -> acceptance sign-off
~~~

Onboarding should be idempotent and independently reversible. Record who approved access, which controller owns the cluster and how access is revoked.

## 9. Remote cluster authentication

For EKS, use supported AWS identity and Kubernetes access mechanisms; for AKS, use Microsoft Entra and Azure identities; for GKE, use Google Cloud IAM and supported Kubernetes authentication.

Argo CD remote cluster connectivity requires a Kubernetes API endpoint, usable authentication and authorization through the configured Kubernetes or provider authorizer. Human SSO to Argo CD does not automatically grant Argo CD controller access to remote clusters.

Where native cloud identity federation is available, prefer short-lived credentials and scoped permissions. Validate the exact Argo CD version and authentication plugin support before assuming a specific cloud auth configuration works.

## 10. Network reachability

Private clusters may require VPN, private connectivity, VPC/VNet peering, transit networks, private DNS or local Argo CD controllers. Never make Kubernetes APIs public solely to simplify GitOps.

Measure control-plane RTT, DNS resolution, egress firewall rules and TLS certificate trust. Distinguish Argo CD repository connectivity from remote Kubernetes API connectivity.

## 11. Argo CD AppProject governance

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: staging-apps
  namespace: argocd
spec:
  sourceRepos:
    - https://gitlab.example.com/platform/gitops-apps.git
  destinations:
    - namespace: demo-staging
      server: https://eks-staging.example.invalid
    - namespace: demo-staging
      server: https://aks-staging.example.invalid
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - group: apps
      kind: Deployment
    - group: ""
      kind: Service
~~~

The two exact URLs must match registered servers. Replace all example URLs consistently. Use the same reviewed repository as Section 12. The platform team provisions namespaces, quotas, service accounts and policy. The demo overlay contains only a Deployment and an internal ClusterIP Service. Restrict Service exposure and Pod templates through admission. A principal that creates workloads can indirectly use namespace Secrets and service accounts. Constrain volumes, identity selection, privilege and images even when direct Secret reads are denied.

Restrict project and ApplicationSet writes to platform administrators. Deny alternate deployment paths via permissive projects, arbitrary Application edits, parameter overrides or direct cluster access. Check all effective destinations, including any project-scoped registrations.

## 12. ApplicationSet cluster generator

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: demo-staging-fleet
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
            platform.example.com/environment: staging
            platform.example.com/lifecycle: active
  template:
    metadata:
      name: 'demo-{{ .nameNormalized }}'
      namespace: argocd
    spec:
      project: staging-apps
      source:
        repoURL: https://gitlab.example.com/platform/gitops-apps.git
        targetRevision: "0123456789abcdef0123456789abcdef01234567"
        path: apps/demo/overlays/staging
      destination:
        server: '{{ .server }}'
        namespace: demo-staging
~~~

Replace the illustrative SHA with a reviewed Git commit. The generated Applications require manual sync. Precreate demo-staging. Compare the actual rendered manifests, including explicit namespaces, with the approved scope before authorizing sync. The Secret label excludes the default local cluster without a Secret. A registered local cluster with matching labels can still be selected.

Three controls have different effects.

- The template omits automated sync. A user with sync permission can still request pruning. Restrict manual actions and review each diff.
- An effective create-update policy retains Applications when generator results shrink. Check controller policy and whether per-set overrides are enabled. A controller-wide policy can take precedence. Test with disposable resources before relying on this behavior. Retained Applications may still be synced and need explicit retirement.
- preserveResourcesOnDeletion prevents the generator from adding the Argo CD resource deletion finalizer to new Applications. Inspect existing finalizers individually. Deleting the parent can still garbage-collect owned Applications. Never use parent deletion to pause rollout. Track any surviving workloads and their new owner.

## 13. ApplicationSet templating risks

A malicious or mistaken cluster label can cause unintended placement. Limit who may edit Argo CD cluster Secrets and ApplicationSets. Use validated inventory metadata, separate staging/production controllers or projects, and explicit allowlists for critical destinations.

Compare exact identities before applying a selector change and again before sync. For example, replacing AKS with an unapproved endpoint still yields two targets. Block that change. Also compare existing Applications with the proposed set to detect retained targets.

This offline Python check takes a list of generated Application objects and an independently approved mapping from registration IDs to servers. Use a trusted render of the proposed revision. The example deliberately requires short DNS labels so normalization cannot merge distinct names.

~~~python
from ipaddress import IPv4Address
import re

def check_targets(apps, approved, revision):
    if not approved or len(set(approved.values())) != len(approved):
        raise ValueError("Empty approval or duplicate server")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a reviewed commit ID")
    endpoints = set()
    expected = {}
    for cluster, server in approved.items():
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,57}[a-z0-9])?", cluster):
            raise ValueError("Invalid registration ID")
        match = re.fullmatch(r"https://([a-z0-9.-]+)(?::([1-9][0-9]{0,4}))?", server)
        if not match:
            raise ValueError("Expected an approved HTTPS endpoint")
        host, port = match.groups()
        port = int(port or 443)
        if re.fullmatch(r"[0-9.]+", host):
            IPv4Address(host)
        elif len(host) > 253 or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in host.split(".")
        ):
            raise ValueError("Invalid DNS endpoint")
        if port > 65535 or (host, port) in endpoints:
            raise ValueError("Invalid port or repeated endpoint")
        endpoints.add((host, port))
        expected["demo-" + cluster] = server
    for app in apps:
        if (set(app) != {"apiVersion", "kind", "metadata", "spec"}
                or set(app["metadata"]) != {"name", "namespace"}
                or app.get("apiVersion") != "argoproj.io/v1alpha1"
                or app.get("kind") != "Application"
                or set(app["spec"]) != {"project", "source", "destination"}):
            raise ValueError("Unexpected resource or Application spec fields")
        meta, spec = app["metadata"], app["spec"]
        name = meta["name"]
        if meta["namespace"] != "argocd" or name not in expected:
            raise ValueError("Unexpected or duplicate Application")
        if spec["destination"] != {"server": expected.pop(name),
                                   "namespace": "demo-staging"}:
            raise ValueError("Wrong destination")
        source = {"repoURL": "https://gitlab.example.com/platform/gitops-apps.git",
                  "targetRevision": revision, "path": "apps/demo/overlays/staging"}
        if spec["project"] != "staging-apps" or spec["source"] != source:
            raise ValueError("Unexpected project, source or sync policy")
    if expected:
        raise ValueError("Missing target")
~~~

An Application can request a [sync through its top-level operation field](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-kubectl/). Reject that field even when automated sync is absent. This exact template allows only name and namespace in metadata. The check validates [IPv4 literals](https://docs.python.org/3/library/ipaddress.html) and treats implicit and explicit HTTPS port 443 as one endpoint. Compare actual cluster IDs independently to catch DNS aliases.

Treat any exception as a failed check. Use the demo repository URL above or update both the check and manifests together. Run on proposed Application objects before API defaulting, with type metadata and exactly the three spec keys shown in the template. This lab accepts lowercase DNS or IPv4 endpoints with an optional port. Validate actual addresses against the inventory separately. Check raw registration IDs before normalization. Rendered names cannot reveal every original spelling. This narrow check assumes a trusted inventory and renderer. It does not validate Kubernetes schemas, cloud identity, admission, permissions or live health.

## 14. Environment promotion

~~~text
Build once -> sign immutable digest
          -> staging GitOps MR
          -> staging SLO + security gates
          -> production GitOps MR
          -> environment owner approval
          -> progressive rollout by cohort
          -> verify and continue / rollback
~~~

Do not rebuild a different artifact for production. Promote the same verified digest. Recheck signatures, attestations and trust policy at each registry. Copying an image may omit associated evidence. For multi-platform artifacts map each runtime image identifier to its platform manifest and signed index.

## 15. Cohort-based rollout

Partition clusters by environment, region, tenant and risk. Start with a synthetic canary cohort and proceed only after explicit health gates.

Avoid fleet-wide automated sync of high-risk network, admission, RBAC or storage changes. Changing one template revision updates desired state for the entire selected set. For this manual staging drill, grant sync only for named canary Applications and withhold broader sync rights. For independently pinned cohorts use disjoint generators or sets with separate reviewed revisions. Stop on stale metrics, missing clusters or SLO breaches. Reverting Git still requires a manual sync here.

## 16. Cloud identity boundaries

| Provider | Human/cloud IAM | Workload identity |
| --- | --- | --- |
| EKS | AWS IAM and supported Kubernetes access | EKS Pod Identity or IRSA, depending on design |
| AKS | Microsoft Entra, Azure RBAC, Kubernetes RBAC | Microsoft Entra Workload ID |
| GKE | Google Cloud IAM, Kubernetes RBAC | Workload Identity Federation for GKE |

Workload identities must be scoped to the correct cluster, namespace, service account and cloud resource. Never use one static cloud key across providers.

- On EKS, verify the Pod Identity association for the cluster, namespace and service account, agent availability and SDK support. For IRSA verify OIDC issuer, audience and subject.
- On AKS, match the federated credential to the cluster issuer and service account subject. Set the Pod template label `azure.workload.identity/use: "true"` and verify the intended client identity.
- On GKE, identical namespace and service account names in a shared workload pool may represent the same principal. Separate trust domains or apply supported cluster conditions. Repeat negative tests from a second cluster.

## 17. Secret management

Use AWS Secrets Manager, Azure Key Vault and Google Secret Manager through supported CSI or external-secret integration. Centralized governance should specify rotation, audit, naming and access requirements without forcing all secret values into one provider.

Do not copy decrypted secrets between clouds through GitLab artifacts. Test secret access denial for unrelated clusters.

## 18. Registry and artifact strategy

Signed immutable images may be replicated into ECR, ACR and Artifact Registry, or retrieved from a trusted common registry with tested network access. Preserve artifact provenance and verify digest equivalence.

Plan registry outage, rate limits, regional availability, image pull identity and cross-cloud egress costs. A registry URL alone does not guarantee an image can be pulled in a disaster.

## 19. Multi-cloud network boundaries

Design per-cloud private API connectivity, DNS, ingress/Gateway, CIDR allocation, egress and interconnect separately. Avoid overlapping Pod/Service CIDRs when direct routing is required.

Do not assume AWS VPC, Azure VNet and Google Cloud VPC firewall or load-balancer semantics are interchangeable. Standardize intent, not unsupported controller annotations.

## 20. Policy-as-code

Validate namespace ownership, restricted Pod security, signed images, allowed registries, RBAC, network isolation, quota, backup labeling and safe resource pruning.

Use a common policy contract with provider-specific adapters. Test admission in audit/warn before enforcement and document exceptions with expiry and owners.

## 21. Multi-cluster observability

Use bounded cluster, region, provider, environment and service labels. Estimate series count before adding namespace and tenant dimensions. Keep arbitrary tenant IDs and commit SHAs in controlled logs or deployment events. Exclude secrets and patient data.

Aggregate service SLOs and incident context while preserving local audit ownership and data residency requirements. Monitor Argo CD sync duration, controller health, cluster API connectivity, image pulls, admission denial and workload health.

## 22. Reliability objectives

Track per-cluster reconciliation SLO, fleet deployment completion, application availability, drift age and credential rotation age. Set numeric targets using measured baselines.

A healthy Argo CD Application does not prove user-facing service health. Combine Kubernetes readiness with synthetic probes, application metrics and dependency checks.

For a ten-minute rollout gate, count approved targets at the reviewed revision with successful sync, healthy resources and fresh passing probes. Divide by the full approved target count. Two healthy clusters and a third with missing telemetry yield 2/3 and block advancement. For request availability, divide total successful requests by total eligible requests across the same window. Check each cluster separately so a busy healthy cluster cannot mask a smaller outage. Treat absent or zero traffic as unknown and run probes.

## 23. Cost governance

Measure per-cloud cluster fees, nodes, load balancers, NAT, private connectivity, logging, storage, egress, registry replication and idle standby resources.

A multi-cloud design may increase operational cost significantly. Document why the resilience, regulatory or placement benefit justifies the complexity.

## 24. Disaster recovery foundations

Decide whether GitOps controllers are centralized or per-cluster, where their configuration is backed up, how cluster credentials are recovered and how repository outage affects reconciliation.

Git desired state is not a backup of database content. A recovery cluster needs independent data restore, cloud IAM, secrets, registry and traffic routing.

## 25. Operational guardrails

- Require protected branches and CODEOWNERS.
- Separate staging and production AppProjects.
- Review generated ApplicationSet targets.
- Restrict cluster Secret mutation.
- Disable unreviewed automated pruning for stateful resources.
- Test least-privilege remote RBAC.
- Preserve immutable artifact provenance.
- Record cluster owner and break-glass path.
- Require measured recovery exercises before production onboarding.

## 26. Lab A — Fleet inventory

1. List staging EKS, AKS and GKE clusters.
2. Record provider, region, environment, owner and API endpoint.
3. Verify each cluster's current access method.
4. Confirm no production context is active.
5. Validate inventory metadata and lifecycle.
6. Archive redacted evidence.

**Pass:** all test clusters have authoritative ownership.

## 27. Lab B — Multi-cloud network preflight

1. Verify private Kubernetes API connectivity for each cluster.
2. Resolve API hostnames from the Argo CD controller network.
3. Check TLS trust and egress firewall paths.
4. Record connection latency.
5. Simulate one isolated unreachable test endpoint.
6. Restore connectivity without public exposure.

**Pass:** remote API reachability is understood.

## 28. Lab C — Remote RBAC scope

1. Create dedicated staging remote identity.
2. Grant namespace-scoped read/write as required.
3. Verify permitted Deployment read.
4. Check denied Secret get/list/watch, namespace creation and writes to a sibling namespace with authorization reviews under the actual identity. Never retrieve live Secret contents.
5. Record audit events.
6. Revoke test privileges.

**Pass:** required demo operations succeed and all tested forbidden actions are denied. Inspect additional bindings and admission before signing off.

## 29. Lab D — Argo CD cluster registration

1. Select supported authentication method.
2. Register one disposable staging cluster.
3. Validate Argo CD connectivity.
4. Confirm identity and RBAC.
5. Rotate the disposable credential. Revoke old trust and test both renewal and already-issued sessions through expiry.
6. Verify controlled recovery.

**Pass:** onboarding and revocation are repeatable.

## 30. Lab E — AppProject isolation

1. Create staging AppProject.
2. Restrict repository and destination namespace.
3. Sync permitted test application.
4. Validate a disposable Application against a reachable but unapproved staging destination without syncing.
5. Require a project destination error. Connectivity failures are inconclusive.
6. Restore reviewed configuration.

**Pass:** projects enforce intended scope.

## 31. Lab F — ApplicationSet discovery

1. Prepare the EKS and AKS registrations with the labels from Section 5 and distinct approved IDs and endpoints. Keep production inaccessible.
2. Verify Section 12 deletion settings and manual sync. Render the proposed two Applications in isolation. Run Section 13 against the signed inventory before applying.
3. Verify both generated names, endpoints, namespace, project and revision. Check for unexpected existing Applications.
4. Approve the third GKE endpoint and add its exact demo-staging destination to the AppProject before activating matching labels.
5. Repeat the comparison for three targets. Hold all sync during the removal test.
6. Mark GKE inactive. Expect two generator results and three existing Applications under effective create-update. Inspect finalizers, transfer or retire disposable resources under approval, retire the stale Application, remove its project destination, then revoke registration. Verify the two remaining targets.

**Pass:** selectors generate only approved targets.

## 32. Lab G — Selector poisoning test

1. Create disposable cluster inventory entry.
2. Change the environment in an offline copy and substitute an unauthorized endpoint while keeping the expected count.
3. Verify governance detects mismatch with source of truth.
4. Block production placement.
5. Correct metadata.
6. Record audit trail.

**Pass:** labels alone cannot bypass approval.

## 33. Lab H — Provider-specific workload identity

1. Deploy synthetic KSA in each cloud.
2. Configure EKS IRSA/Pod Identity, AKS Workload ID and GKE WIF as applicable.
3. Grant read-only synthetic cloud resource permission.
4. Verify authorized read.
5. Verify a harmless forbidden action against an expendable resource. Require an authorization error from the intended principal and repeat with an unrelated KSA.
6. Revoke test grants.

**Pass:** no cross-cloud static keys.

## 34. Lab I — Secret delivery

1. Create synthetic secret in each cloud provider.
2. Configure supported secret delivery.
3. Verify correct cluster access.
4. Verify unrelated cluster denial.
5. Rotate test secret.
6. Confirm application reload and audit.

**Pass:** secrets stay within approved trust boundaries.

## 35. Lab J — Immutable artifact promotion

1. Build synthetic image once.
2. Generate SBOM and sign digest.
3. Replicate approved artifact to test registries.
4. Verify digest equivalence.
5. Deploy same digest in two clusters.
6. Reconcile runtime identifiers and platform manifests with the signed artifact as in Section 14.

**Pass:** artifact provenance survives promotion.

## 36. Lab K — Progressive fleet rollout

1. Select staging canary cohort.
2. Propose protected GitOps MR.
3. Sync only canary Application.
4. Verify health and SLO.
5. Promote to second cohort.
6. Stop on synthetic regression and revert.

**Pass:** rollout blast radius is controlled.

## 37. Lab L — Cross-cloud policy validation

1. Define common Pod security and registry policy.
2. Deploy compliant synthetic workload on each cluster.
3. Submit separate server-side dry-run requests with one privilege or image violation each. Do not persist either workload.
4. Identify each enforcing policy by its denial response. Record warnings separately. If dry-run is unsupported, leave the result pending.
5. Review provider-specific exceptions.
6. Archive policy evidence.

**Pass:** common intent has effective local enforcement.

## 38. Lab M — Drift detection

1. Deploy approved GitOps revision.
2. Change a tracked, non-ignored annotation on a disposable Deployment’s top-level metadata with self-heal disabled.
3. Observe OutOfSync state.
4. Review expected diff.
5. Restore through approved reconciliation.
6. Record time to convergence.

**Pass:** drift is detected and recovered safely.

## 39. Lab N — Multi-cluster observability

1. Tag telemetry by provider, cluster and environment.
2. Generate synthetic application error in one cluster.
3. Confirm local and aggregated dashboards.
4. Validate incident routing to cluster owner.
5. Check telemetry cardinality and cost.
6. Restore healthy workload.

**Pass:** incidents retain cluster-level attribution.

## 40. Lab O — Fleet outage tabletop

1. Simulate central Argo CD unavailable.
2. Determine which clusters continue serving traffic.
3. Identify reconciliation and promotion impact.
4. Restore controller from reviewed configuration.
5. Validate cluster registrations and Application state.
6. Record the recovery target, estimated timeline, gaps and follow-up work. Measure actual downtime in a separate drill.

**Pass:** participants identify write controls and recovery owners. A tabletop cannot establish actual recovery time.

## 41. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Cluster Unknown | API unreachable | Verify private path |
| 2 | TLS handshake fails | CA or endpoint mismatch | Restore trust |
| 3 | Remote sync Forbidden | RBAC insufficient | Correct scoped role |
| 4 | Remote auth expires | Token/federation issue | Rotate identity |
| 5 | ApplicationSet generates no apps | Label selector mismatch | Inspect inventory |
| 6 | ApplicationSet targets wrong cluster | Misleading metadata | Enforce allowlist |
| 7 | Production sync unexpectedly proposed | Broad AppProject | Restrict destination |
| 8 | Git repository unreachable | DNS/credentials | Restore repo access |
| 9 | EKS API auth fails | AWS identity/access | Verify auth path |
| 10 | AKS auth fails | Entra federation/RBAC | Repair scoped access |
| 11 | GKE auth fails | Google IAM/plugin | Repair supported auth |
| 12 | Secret retrieval fails | Provider IAM/CSI | Restore least privilege |
| 13 | ImagePullBackOff | Registry IAM/egress | Fix pull path |
| 14 | Admission rejects app | Policy/signature | Fix compliant artifact |
| 15 | Application OutOfSync | Live differences or pending revision | Review diff |
| 16 | Rollout stalls | Quota, scheduling or readiness | Restore capacity |
| 17 | Fleet metrics missing | Label/export pipeline | Repair telemetry |
| 18 | Controller recovery fails | Missing credentials/config | Restore approved bootstrap |

## 42. Runbook — remote cluster registration outage

1. Identify cluster, provider, region and owner.
2. Verify remote API DNS, TLS and private routing.
3. Check Argo CD cluster registration and authentication.
4. Inspect Kubernetes RBAC and cloud IAM.
5. Restore scoped access through approved mechanism.
6. Validate safe dry-run sync and health.
7. Record incident and credential rotation evidence.

## 43. Runbook — ApplicationSet targeting incident

1. Block new syncs and automated writes, including manual overrides. Inspect in-flight operations and fence unauthorized access.
2. Inspect selector, generated Applications and cluster metadata.
3. Compare against authoritative inventory.
4. Inspect owner references, deletion policy, pending operations, finalizers and volume retention before changing selectors. Preserve evidence and secure backups.
5. Correct placement under review. Explicitly retire retained Applications and transfer or recover affected resources without destructive pruning.
6. Verify target count and AppProject restrictions.
7. Record blast radius and RCA.

## 44. Runbook — cross-cloud identity or secret outage

1. Identify provider, KSA, cloud identity and target resource.
2. Review federation subject/audience and scoped IAM.
3. Inspect secret CSI/external-secret controller.
4. Restore trust without static keys.
5. Verify allowed and denied access.
6. Rotate compromised credentials if necessary.
7. Archive audit events.

## 45. Runbook — fleet deployment regression

1. Identify artifact digest, GitLab MR and affected cohort.
2. Stop promotion to remaining clusters.
3. Compare local SLOs, policy and runtime state.
4. Revert affected cohort through reviewed GitOps.
5. Verify data integrity and service health.
6. Record provider-specific differences.
7. Update rollout gates.

## 46. Runbook — central Argo CD outage

1. Declare impact and freeze risky promotions.
2. Verify existing workloads continue operating.
3. Fence the former controller and restore from approved backup/IaC with outbound mutation blocked.
4. Recover repository access and cluster registrations.
5. Inspect generated Applications before enabling sync.
6. Compare intended and actual targets, revision and pending deletes. Restore one canary write path and verify reconciliation and client SLO before expanding.
7. Document RTO and resilience improvements.

## 47. Evidence template

~~~text
Change / incident ID:
GitLab repository and protected MR:
Argo CD version and controller topology:
Cluster IDs, provider, region and environment:
Inventory owner and approved labels:
Remote API endpoint, private routing and TLS:
Authentication method and Kubernetes RBAC:
AppProject and ApplicationSet selectors:
Generated Application destinations:
Image digest, signature and provenance:
Provider workload identity and secret access:
Admission, network and storage policy:
Per-cluster SLO and aggregated telemetry:
Rollback and recovery evidence:
Cost, approver and reviewer:
~~~

## 48. Scored operational readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| Architecture and cluster inventory | 20 | Approved topology and metadata |
| Authentication and RBAC | 20 | Least-privilege positive/negative tests |
| AppProjects and ApplicationSets | 20 | Safe targeting and denied destinations |
| Delivery and policy governance | 15 | Signed digest and staged rollout |
| Observability and incident response | 15 | Cluster attribution and runbooks |
| Recovery and cost governance | 10 | Tabletop, budget and evidence |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: uncontrolled production targeting, unrestricted cluster-admin remote credentials, unapproved secret propagation, unsigned image bypass, unsafe pruning or missing recovery ownership.

## 49. Final acceptance checklist

- [ ] Multi-cloud control-plane topology approved.
- [ ] EKS, AKS and GKE inventory authoritative.
- [ ] Private API reachability and TLS verified.
- [ ] Remote identity and RBAC least-privileged.
- [ ] Cluster registration rotation and revocation tested.
- [ ] AppProjects restrict repositories and destinations.
- [ ] ApplicationSet selectors validated against inventory.
- [ ] Staging/production promotion independently approved.
- [ ] Provider-specific workload identity tested.
- [ ] Secret isolation and rotation verified.
- [ ] Signed artifact digest consistent across clusters.
- [ ] Network and admission policies enforced locally.
- [ ] Drift detection and safe reconciliation tested.
- [ ] Fleet telemetry and incident routing validated.
- [ ] Fourteen practical labs and one outage tabletop completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five production runbooks validated.
- [ ] Recovery and FinOps review signed off.

## 50. Knowledge check

1. What is the tradeoff between central and per-cluster Argo CD?
2. Why is cluster inventory metadata a security boundary?
3. Why does Argo CD SSO not automatically authorize remote Kubernetes operations?
4. How can an ApplicationSet cluster generator cause unintended deployment?
5. Why should production fleet rollouts use cohorts?
6. How do EKS, AKS and GKE workload identities differ?
7. Why must registry digest equivalence be verified across clouds?
8. What is the distinction between Git desired state and data backup?
9. Why does multi-cloud not automatically guarantee disaster recovery?
10. How can fleet telemetry preserve attribution without excessive cardinality?

## 51. References

- [ApplicationSet modification policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Application deletion and finalizers](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)
- [AppProject specification](https://argo-cd.readthedocs.io/en/stable/operator-manual/project-specification/)
- [Kubernetes RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [AKS Workload ID](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [GKE identity sameness](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)

- [Argo CD cluster management](https://argo-cd.readthedocs.io/en/stable/operator-manual/declarative-setup/#clusters)
- [Argo CD ApplicationSet](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/)
- [ApplicationSet cluster generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [Argo CD AppProjects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [GitLab protected branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [Amazon EKS](https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html)
- [Azure AKS](https://learn.microsoft.com/azure/aks/)
- [Google Kubernetes Engine](https://docs.cloud.google.com/kubernetes-engine/docs)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)

---

**Chapter 081 complete — Part 17: Multi-Cloud and Multi-Cluster GitOps started.**

---

[← Previous · 080](../16-google-gke/080-gke-enterprise-gitops-production-operations-disaster-recovery-capstone.md) · [GitOps index](../README.md) · [Next · 082 →](082-multicluster-argocd-applicationsets-fleet-placement-progressive-deployment-governance.md)
