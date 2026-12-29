# Chapter 082 — Multi-Cluster Argo CD ApplicationSets, Fleet Placement and Progressive Deployment Governance

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 17:** Multi-Cloud and Multi-Cluster GitOps  
**Chapter:** 082 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Release Engineers and Incident Commanders

> **Safety:** Use only synthetic applications and isolated EKS, AKS and GKE staging clusters. ApplicationSet generator changes can create or remove many Applications. Inspect generated targets before applying; keep automated sync/prune disabled during initial testing. Deletion of an Application or ApplicationSet may cascade to managed resources depending on finalizers and controller settings. Protect production and stateful resources through independent approval.

## 1. Learning objectives

1. Explain ApplicationSet controller ownership and reconciliation.
2. Use cluster, list, Git directory/file and matrix generators safely.
3. Design authoritative cluster inventory and placement policy.
4. Separate environment, tenant, region and cloud provider dimensions.
5. Restrict destinations using AppProjects and Kubernetes RBAC.
6. Implement explicit rollout cohorts and promotion gates.
7. Use GitLab protected branches, CODEOWNERS and immutable digests.
8. Detect placement drift, partial rollout and stale clusters.
9. Recover from bad selectors, generated Application deletion and controller outages.
10. Measure fleet rollout SLO, change failure rate and cost.

## 2. Fleet topology

~~~text
                    GitLab protected GitOps repository
                                |
                       CI schema/policy validation
                                |
                      approved inventory metadata
                                |
                 Management cluster (argocd)
                 ApplicationSet controller
                                |
                generated Applications + AppProject
                                |
                     application controller
                       /        |        \
                     EKS       AKS       GKE
                       \        |        /
                        cohort evidence
                                |
                       health / SLO gates
                                |
                      next cohort or rollback
~~~

ApplicationSet produces Argo CD Application resources. Argo CD reconciles each Application's desired resources. A generated Application is not proof that a workload is healthy or reachable.

## 3. Generator selection

| Generator | Use | Primary risk |
| --- | --- | --- |
| Cluster | Discover registered cluster Secrets | Untrusted labels or broad selectors |
| List | Explicit, reviewed target records | Inventory drift |
| Git directory | Generate from directory structure | Accidental new directory |
| Git file | Generate from declarative metadata | Unvalidated metadata |
| Matrix | Combine dimensions | Combinatorial explosion |
| Merge | Layer parameters with override rules | Unexpected precedence |
| Pull request | Preview environments | Untrusted source and cleanup |
| SCM provider | Repository discovery | Uncontrolled repository scope |

Check exact ApplicationSet CRD/controller version before adopting newer generator features or template semantics.

## 4. Authoritative inventory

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

This is a governance input, not an ApplicationSet manifest. Validate it against actual registered cluster identity, server endpoint, approval state and ownership. Cluster labels are mutable metadata, not a security boundary.

Use a fresh, isolated management installation for this exercise, with the [Chapter 081](081-multicloud-multicluster-gitops-architecture-governance-platform-foundations.md) registration convention. Do not run both chapters' controllers against the same demo resources. Provision the three demo-staging namespaces and Section 12 project first. Replace reserved example endpoints, repository and synthetic 40-character commits consistently. Verify each registration name, cloud resource ID and TLS identity against a separate trusted record. Mirror cohort, tenant, lifecycle and environment as labels and serialize approved as the string "true". Keep inventory changes and label writes under independent review.

## 5. Cluster generator

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: fleet-demo-canary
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
      name: 'demo-{{ .nameNormalized }}'
      namespace: argocd
      labels:
        cohort: canary
    spec:
      project: fleet-staging
      source:
        repoURL: https://gitlab.example.com/platform/gitops-apps.git
        targetRevision: "1111111111111111111111111111111111111111"
        path: apps/demo/overlays/staging
      destination:
        server: '{{ .server }}'
        namespace: demo-staging
~~~

This example intentionally omits automated sync and pruning. Require reviewed cluster registration labels and an AppProject allowlist. If the local Argo CD cluster is registered and matches the selector, it may be included.

## 6. Explicit list generator

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: fleet-demo-explicit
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
      name: 'demo-{{ .clusterName }}'
      namespace: argocd
      labels:
        cohort: wave-2
    spec:
      project: fleet-staging
      source:
        repoURL: https://gitlab.example.com/platform/gitops-apps.git
        targetRevision: "2222222222222222222222222222222222222222"
        path: apps/demo/overlays/staging
      destination:
        server: '{{ .server }}'
        namespace: demo-staging
~~~

This list pins wave-2 to the previous release while EKS tests the candidate. It ignores registration labels, including revocation of approval. Compare both sets against active approved inventory before every change and sync. Require exactly one owner for each Application name and each destination workload. A different Application name can still claim the same Deployment. Block unexpected targets, including retained Applications. Verify that the actual list registrations exist.

## 7. Git directory generator

~~~yaml
generators:
  - git:
      repoURL: https://gitlab.example.com/platform/gitops-apps.git
      revision: "1111111111111111111111111111111111111111"
      directories:
        - path: clusters/staging/*
~~~

Use this fragment instead of the Section 5 generators in an offline copy. Change the template name to `demo-{{ .path.basename }}`, the source path to `{{ .path.path }}` and the destination to a fixed approved EKS server. Allow only the eks-staging directory for this single-server example. A new matching directory would target that same server. Validate the rendered resource identities and require owner approval on directory additions.

## 8. Git file generator

Use reviewed JSON/YAML inventory records with a defined schema. Validate required keys, unique IDs, environment restrictions and expected cluster count in CI before reconciliation.

For Lab E use one record per file, with top-level clusterName and server fields matching a Section 6 list element. Replace that list generator with this fragment in an offline copy. Verify each pair against the wave-2 inventory. The aggregate clusters array in Section 4 is a different input format.

~~~yaml
generators:
  - git:
      repoURL: https://gitlab.example.com/platform/gitops-apps.git
      revision: "2222222222222222222222222222222222222222"
      files:
        - path: fleet/wave-2/*.json
~~~

Never let untrusted PR content control an unrestricted cluster destination, repository URL or privileged namespace.

## 9. Matrix generator

Matrix combines generator parameter sets. The resulting count can be the product of both dimensions. For example, 5 clusters × 4 apps can generate 20 Applications.

Matrix takes two child generators. If one depends on parameters from the other, put the producer first and count actual matches. For Lab F replace the Section 6 generator in an offline copy. Set the name to `{{ .app }}-{{ .clusterName }}` and source path to `apps/{{ .app }}/overlays/staging`. Require both overlays to exist and use distinct workload names. Reject more than four outputs or any mismatch with the approved four pairs before deployment.

~~~yaml
generators:
  - matrix:
      generators:
        - list:
            elements:
              - app: demo
              - app: worker
        - list:
            elements:
              - clusterName: aks-staging
                server: https://aks-staging.example.invalid
              - clusterName: gke-staging
                server: https://gke-staging.example.invalid
~~~

## 10. Merge generator

The first child defines base rows. Later children override matching rows by merge key, with later overrides winning. Unmatched override rows do not add targets. Require unique keys within each input. Avoid nested merge keys with Go templating. Keep security-critical fields such as project, destination, namespace and auto-prune policy immutable or independently validated.

## 11. Go templates and missing keys

ApplicationSet supports Go template functionality in supported versions. Enable strict missing-key checks where appropriate and test against the installed controller.

~~~yaml
spec:
  goTemplate: true
  goTemplateOptions:
    - missingkey=error
~~~

Sections 5 and 6 already include these settings. Argo CD evaluates each templated string field independently. Do not interpolate a Boolean or object field. A missing direct lookup such as `{{ .server }}` fails in strict mode. Empty strings and missing keys accessed via index still require explicit validation.

## 12. AppProject destination restrictions

~~~yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: fleet-staging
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

Match exact registered server URLs. Restrict rendered objects to demo-staging, allowed Pod identities and internal Services. A Deployment can indirectly access Secrets through its Pod template. Keep project, registration and generator administration outside application team permissions. AppProjects do not replace Kubernetes RBAC, admission or cloud IAM.

## 13. Cluster registration governance

A cluster registration must include verified identity, approved endpoint, owner, provider, region, environment, tenant and lifecycle. Restrict mutation of Argo CD cluster Secrets.

Do not store live bearer tokens or client private keys in Git. Prefer supported short-lived/federated access or securely provisioned credentials with tested rotation and revocation.

## 14. Application naming

Use deterministic, collision-resistant names combining application, environment and cluster ID. Kubernetes object names have length and character constraints; test rendered names.

~~~text
app: demo
env: staging
cluster: eks-staging
generated: demo-eks-staging
~~~

Use the [Chapter 081](081-multicloud-multicluster-gitops-architecture-governance-platform-foundations.md) short DNS label convention for IDs. The environment is already in the ID. Reject duplicate names after normalization and check the cluster identity even when the name is unchanged.

## 15. Placement constraints

Consider cloud provider, region, data residency, tenant, node architecture, GPU availability, storage class, network policy, image registry and application dependencies.

Use an explicit approval contract. Placement must not rely solely on an arbitrary label added by an application team.

## 16. Cohort promotion model

~~~text
CI build + tests + SBOM + signed digest
                    |
          staging canary cohort
                    |
       health / error budget / security
              /                 \
           pass                 fail
             |                    |
          wave-2              halt + revert
             |
        production canary
             |
        production wave-2
~~~

For this lab use manual synchronization. Restrict sync rights to the named canary until an independent reviewer accepts its evidence. Advance wave-2 by changing only Section 6 to the tested commit in a protected MR. Review the newly generated diff before manually syncing the two approved Applications. Keep production out of the exercise.

An alternative on supported installations is Progressive Syncs with RollingSync. Verify feature enablement and controller version. Steps select labels on generated Applications, not cluster Secrets. RollingSync triggers syncs itself, disables generated autosync and uses Application health for progression. Unmatched Applications need manual handling. A step with maxUpdate set to 0 requires manual synchronization. Keep external SLO and approval gates. Resource sync waves within one Application cannot order separate clusters.

## 17. GitLab promotion governance

Use protected branches, CODEOWNERS and merge request approvals for fleet inventory, generator logic, AppProjects, image digests and wave selectors.

Require actual Code Owner approval and restrict direct pushes and bypass roles. Build once, promote the same signed image digest, and record actual Pod imageID on every cluster. Do not allow a pipeline with artifact-push rights to automatically mutate production cluster credentials.

## 18. Progressive rollout acceptance

A wave passes only when all expected Applications exist, Argo CD reports appropriate sync/health, synthetic checks succeed and application SLOs remain within approved thresholds.

For this staging example, require a complete ten-minute observation window after the candidate sync, at least 100 synthetic requests per target, less than 1% failures and evidence no older than one minute. These illustrative thresholds require workload-specific approval. Check ingress, identity and dependencies. Confirm the signed index and selected platform manifest when runtime image identifiers differ.

The following Python function checks one wave. Supply an independent map of Application names to server URLs, a reviewed source commit, a verified digest and fresh observations from trusted collectors. Start the shared window after the last target finishes syncing. Each row must refer to the same release and identical start and end seconds. Two individually fresh windows offset by even one second fail this exercise. Use UTC epoch seconds. Compute errors from the probe stream and treat monitoring gaps as incomplete. Validate the full fleet and resource ownership separately before and after each wave.

~~~python
import re

def wave_ready(expected, revision, digest, now, rows):
    if (not expected or len(set(expected.values())) != len(expected)
            or not re.fullmatch(r"[0-9a-f]{40}", revision)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            or type(now) is not int or now < 0):
        return False
    fields = {"name", "server", "revision", "digest", "sync", "health", "operation",
              "signature_ok", "complete", "dependencies_ok", "budget_ok",
              "synced_at", "start", "end", "total", "errors"}
    if not isinstance(rows, list):
        return False
    remaining = dict(expected)
    window = None
    for row in rows:
        if not isinstance(row, dict) or set(row) != fields or not isinstance(row["name"], str):
            return False
        name = row["name"]
        if name not in remaining or row["server"] != remaining.pop(name):
            return False
        if (row["revision"] != revision or row["digest"] != digest
                or row["sync"] != "Synced" or row["health"] != "Healthy"
                or row["operation"] != "Succeeded"):
            return False
        if any(row[k] is not True for k in
               ("signature_ok", "complete", "dependencies_ok", "budget_ok")):
            return False
        sync, start, end, total, errors = (
            row[k] for k in ("synced_at", "start", "end", "total", "errors")
        )
        if any(type(x) is not int for x in (sync, start, end, total, errors)):
            return False
        if window is None:
            window = (start, end)
        if (start, end) != window:
            return False
        if not (0 <= sync <= start and end - start == 600
                and 0 <= now - end <= 60 and total >= 100
                and 0 <= errors and 100 * errors < total):
            return False
    return not remaining
~~~

Pass a list of exact records. Reject duplicate fields when decoding the original report, before converting it to dictionaries. The independent target map must already have passed identity and endpoint validation. An extra field such as a conflicting status now fails the schema check.

Allow advancement only on an explicit True result plus independent approval. Exceptions, stale observations and unavailable evidence block promotion. A passing canary cannot establish the health of wave-2.

## 19. Failure budget and halt conditions

Halt promotion on unexpected target count, unauthorized destination, missing artifact signature, elevated 5xx, failed admission, unresolved OutOfSync, unknown cluster, backup failure for stateful changes or error-budget burn.

Rollback must preserve stateful data and avoid automatic deletion of PVs or databases.

## 20. Sync and pruning safety

Automated sync may be appropriate for approved low-risk workloads after tests. Automated prune and self-heal require stronger safeguards.

Check the controller-wide policy and per-set override settings before relying on create-update. When effective, removing a generator element leaves its Application behind. It can still be synced. Revoke sync privileges and plan retirement explicitly. Deleting the parent can still garbage-collect owned Applications. The preservation option prevents adding the Argo CD resource deletion finalizer to new Applications. Inspect actual finalizers, pruning options, PVC retention and PV reclaim policies before any change. Preservation cannot prevent an explicit prune during sync.

## 21. ApplicationSet controller observability

Monitor reconciliation errors, generated Application count, cluster discovery, controller health, API rate limits, Git repository failures and drift age.

For example, measure elapsed time from wave approval until every approved target passes. Include stalled and missing targets in the denominator when reporting the fraction meeting the deadline. Define change failure rate as releases requiring incident remediation divided by attempted releases over a declared period. Count a failed release once even when several clusters fail. Report no attempts as unavailable.

Capture before/after target inventory and correlate ApplicationSet revision with GitLab MR and Argo CD Application status.

## 22. Provider-specific concerns

EKS: AWS IAM, VPC networking, regional capacity, IRSA/EKS Pod Identity and ECR pull. AKS: Entra identity, VNet, node pools, Azure Key Vault and ACR. GKE: Workload Identity Federation, VPC-native networking, GKE Gateway and Artifact Registry.

Keep cloud-specific StorageClasses, ingress annotations and identity configuration in provider overlays; standardize app intent and policy.

## 23. Fleet capacity and cost

Estimate per-cluster rollout surge, Pod requests, registry egress, NAT, logging and telemetry ingestion. A simultaneous fleet rollout may exhaust quotas or generate significant cross-cloud transfer charges.

Use per-wave cost and capacity checks before advancing.

## 24. Drift and break-glass changes

Document who may apply emergency imperative changes, how those changes are recorded, and how Git desired state is reconciled afterward. Never hide critical drift with broad ignoreDifferences rules.

## 25. Recovery design

Back up ApplicationSet definitions, AppProjects, repository configuration and securely recoverable cluster registrations. A recovered controller must not blindly sync every cluster before inventory, credentials and policy are revalidated.

## 26. Lab A — ApplicationSet baseline

1. Record Argo CD and ApplicationSet controller versions.
2. Inventory registered EKS, AKS and GKE staging clusters.
3. Verify AppProject and repository access.
4. Inspect current ApplicationSets.
5. Capture generated Application count.
6. Archive redacted baseline.

**Pass:** controller and fleet state are known.

## 27. Lab B — Cluster generator canary

1. Label one disposable staging cluster as canary.
2. Apply cluster generator without automated sync.
3. Inspect generated Application.
4. Verify destination and project.
5. In an offline copy give AKS the canary label while it remains in Section 6.
6. Require CI to reject the overlapping targets. Restore the baseline and verify only EKS matches.

**Pass:** discovery is deterministic.

## 28. Lab C — Explicit list generator

1. Define two approved staging endpoints.
2. Validate names and server values.
3. Apply list generator.
4. Inspect generated Applications.
5. Remove one element in a proposed diff only. Inspect retained targets and finalizers before authorizing changes.
6. Under effective create-update expect one generator result and two retained or current Applications after rehearsal. Restore the element and verify ownership.

**Pass:** explicit placement is reviewed.

## 29. Lab D — Git directory generator

1. Create disposable staging directory.
2. Add reviewed app overlay.
3. Render the Section 7 variant offline with the approved single directory.
4. Inspect generated Application.
5. Introduce invalid directory fixture.
6. Confirm CI policy blocks it.

**Pass:** repository discovery is governed.

## 30. Lab E — Git file inventory

1. Define JSON/YAML schema.
2. Add approved staging cluster record.
3. Validate required fields and uniqueness.
4. Add malicious production target fixture.
5. Confirm schema/policy rejects it.
6. Restore approved inventory.

**Pass:** metadata is validated before use.

## 31. Lab F — Matrix expansion limit

1. Define two apps and two staging clusters.
2. Render matrix generator.
3. Verify four expected Applications.
4. Add a third app to the first list, producing six pairs.
5. Confirm CI max-target gate rejects change.
6. Restore bounded matrix.

**Pass:** combinatorial expansion is controlled.

## 32. Lab G — Template strictness

1. Enable supported Go template mode.
2. Add required parameter.
3. Render valid Application.
4. Remove server from a Section 6 fixture in an isolated renderer.
5. Confirm missing-key error.
6. Restore valid template.

**Pass:** malformed metadata fails safely.

## 33. Lab H — AppProject destination denial

1. Restrict project to approved staging namespaces.
2. Sync permitted synthetic Application.
3. Validate an unapproved staging destination without syncing.
4. Confirm denial.
5. Check a prohibited cluster-scoped kind in the project policy preview without applying it.
6. Confirm denial and record audit.

**Pass:** destination scope is enforced.

## 34. Lab I — Cluster label poisoning

1. Create disposable cluster registration.
2. In an offline copy label the unapproved test registration as an approved staging canary.
3. Compare against authoritative inventory.
4. Require the inventory comparison to reject placement before registration changes.
5. Correct labels.
6. Verify target list.

**Pass:** labels cannot bypass governance.

## 35. Lab J — Canary-to-wave-2 promotion

1. Deploy signed synthetic digest to canary.
2. Confirm health, SLO and imageID.
3. Propose protected MR for wave-2.
4. Approve and reconcile.
5. Verify second cohort health.
6. Record promotion timeline.

**Pass:** wave advancement requires explicit approval.

## 36. Lab K — Failed health gate

1. Introduce synthetic 5xx regression in canary.
2. Observe SLO alert.
3. Halt wave-2 promotion.
4. Restore the previous canary commit through a reviewed MR and manually sync only the canary.
5. Confirm canary recovery.
6. Document stop condition.

**Pass:** unhealthy release does not spread.

## 37. Lab L — Registry portability

1. Push signed digest to approved registry.
2. Replicate to test provider registries.
3. Verify digest equivalence and check signatures and attestations in every registry.
4. Deploy to EKS, AKS and GKE staging.
5. Compare Pod imageID.
6. Review pull latency and egress.

**Pass:** identical artifact runs across providers.

## 38. Lab M — Controller outage

1. Record controller state and Application count.
2. Suspend only the disposable ApplicationSet controller with a time limit and a named recovery owner. Existing Applications can still reconcile through the application controller.
3. Verify existing apps continue serving.
4. Check queued generator changes with sync blocked, then restore the controller from approved configuration.
5. Inspect targets before resuming sync.
6. Record recovery time.

**Pass:** outage does not trigger uncontrolled mutations.

## 39. Lab N — Application deletion safety

1. Use a separate disposable project and namespace with a reviewed stateful fixture, synthetic data and tested backup. Keep the demo project restricted.
2. Inspect owner references and finalizers.
3. Remove target from generator in a dry-run/test.
4. Distinguish the predicted retained Application from observed behavior on a disposable controller. A dry run cannot prove garbage collection.
5. Preserve data according to policy.
6. Restore fixture and record behavior.

**Pass:** lifecycle does not destroy protected data.

## 40. Lab O — Fleet deployment incident capstone

1. Deploy synthetic app to three staging clusters.
2. Test an invalid selector offline, then separately inject a bounded canary fault with a rollback owner.
3. Observe generated Application diff and health.
4. Halt promotion and restore approved inventory.
5. Reconcile affected Applications safely.
6. Produce RCA, cost and SLO evidence.

**Pass:** fleet failure is contained and recoverable.

## 41. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | No generated Applications | Cluster selector mismatch | Inspect labels |
| 2 | Too many Applications | Broad selector/matrix | Halt and constrain |
| 3 | Wrong destination | Untrusted metadata | Validate inventory |
| 4 | Duplicate Application names | Naming collision | Fix template |
| 5 | Template rendering fails | Missing key | Correct schema |
| 6 | Git generator empty | Path/revision mismatch | Verify repo |
| 7 | Controller reconcile fails | CRD/version incompatibility | Check controller |
| 8 | AppProject denies sync | Destination/source restriction | Review policy |
| 9 | Remote cluster Unknown | API network/auth | Restore access |
| 10 | EKS authentication fails | AWS IAM/access | Repair scoped auth |
| 11 | AKS authentication fails | Entra/RBAC | Repair scoped auth |
| 12 | GKE authentication fails | Google IAM/plugin | Repair scoped auth |
| 13 | ImagePullBackOff | Registry/identity | Fix pull |
| 14 | Canary unhealthy | App regression | Halt promotion |
| 15 | Wave-2 starts early | Missing gate | Restore cohort control |
| 16 | Unexpected resource loss | Sync prune or cascading deletion | Protect resources |
| 17 | Drift persists | Conflicting controller | Correct ownership |
| 18 | Fleet metrics incomplete | Missing cluster labels | Repair telemetry |

## 42. Runbook — wrong fleet placement

1. Block new syncs and promotions, inspect in-flight operations and isolate unauthorized access. Do not delete the parent.
2. Capture generator, inventory and generated targets.
3. Identify unauthorized destinations.
4. Review pending deletes, finalizers and data protection before editing selectors.
5. Correct placement through reviewed Git and retire retained targets explicitly.
6. Verify expected Application count and project scope.
7. Record blast radius and RCA.

## 43. Runbook — ApplicationSet reconciliation outage

1. Identify controller, CRD and version.
2. Inspect controller logs and Kubernetes events.
3. Verify Git repository access and cluster Secrets.
4. Restore supported controller configuration.
5. Inspect generated target diff before enabling sync.
6. Validate Application health and fleet SLO.
7. Record recovery.

## 44. Runbook — progressive rollout regression

1. Identify affected cohort, digest and GitLab MR.
2. Halt subsequent wave changes.
3. Compare synthetic checks and SLO against baseline.
4. Confirm data compatibility, revert the affected cohort pin through review and manually sync only the approved targets.
5. Verify imageID and service health.
6. Preserve database/PVC state.
7. Document failure and prevention.

## 45. Runbook — remote cluster authentication failure

1. Identify provider, cluster, owner and endpoint.
2. Verify DNS/TLS/private routing.
3. Inspect cloud identity federation or scoped credentials.
4. Validate Kubernetes RBAC.
5. Restore least-privilege access and rotate if needed.
6. Verify dry-run sync.
7. Archive audit evidence.

## 46. Runbook — accidental Application deletion

1. Stop further generator changes and pruning.
2. Recover the former Application specification from Git, backups or audit history. Inventory surviving resources and check for automatic regeneration.
3. Inspect finalizers and orphaned resources.
4. Restore approved generator configuration.
5. Recreate missing stateless resources safely.
6. Recover stateful data only from verified backups if required.
7. Record impact and add lifecycle guardrails.

## 47. Evidence template

~~~text
Change/incident ID:
GitLab MR and immutable artifact digest:
ApplicationSet controller and CRD version:
Generator type, selectors and template:
Authoritative cluster inventory revision:
Expected and actual names, servers, owners and retained targets:
AppProject source/destination restrictions:
Cohort/wave and health gates:
EKS/AKS/GKE registration and RBAC:
Application sync, health and imageID:
Observed SLO, errors and drift:
Deletion/finalizer/prune review:
Rollback, approval and cost evidence:
~~~

## 48. Scored operational readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| Inventory and generator design | 20 | Bounded expected targets |
| AppProject and identity isolation | 20 | Denied unauthorized destinations |
| Promotion and health gates | 20 | Canary and wave-2 evidence |
| Artifact provenance and portability | 10 | Signed digest and imageID |
| Deletion, drift and rollback safety | 20 | Recovery rehearsals |
| Observability and ownership | 10 | Metrics and runbooks |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: uncontrolled production targeting, unsafe pruning, unauthorized AppProject destination, unreviewed fleet-wide rollout or missing recovery path.

## 49. Final acceptance checklist

- [ ] ApplicationSet version and CRDs verified.
- [ ] Fleet inventory and cluster registration approved.
- [ ] Cluster/list/Git generator behavior tested.
- [ ] Matrix expansion and template validation bounded.
- [ ] AppProjects enforce destination restrictions.
- [ ] EKS/AKS/GKE remote identities least-privileged.
- [ ] Cluster labels verified against source of truth.
- [ ] GitLab protected MR promotion enabled.
- [ ] Immutable signed digest deployed.
- [ ] Canary and wave-2 health gates validated.
- [ ] SLO-based halt and rollback tested.
- [ ] Stateful pruning and finalizer behavior reviewed.
- [ ] Controller outage recovery rehearsed.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five production runbooks validated.
- [ ] 100-point readiness assessment signed off.

## 50. Knowledge check

1. How do cluster and list generators differ in governance risk?
2. Why can a matrix generator cause a deployment explosion?
3. What prevents cluster label spoofing from becoming a production deployment?
4. Why does ApplicationSet not guarantee ordered rollout waves?
5. How should AppProjects and Kubernetes RBAC complement one another?
6. Why should artifact digest remain unchanged between cohorts?
7. What are safe halt conditions for progressive fleet rollout?
8. How do finalizers and pruning affect Application deletion?
9. Why is Argo CD Healthy not sufficient to pass an SLO gate?
10. How would you restore a controller without immediately syncing unsafe targets?

## 51. References

- [Progressive Syncs and RollingSync](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Progressive-Syncs/)
- [Go template behavior](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/GoTemplate/)
- [Merge precedence](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Merge/)
- [ApplicationSet modification controls](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [Deletion and owner references](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)

- [Argo CD ApplicationSet](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/)
- [ApplicationSet generators](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators/)
- [ApplicationSet cluster generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [ApplicationSet Git generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Git/)
- [ApplicationSet matrix generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Matrix/)
- [Argo CD AppProjects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Argo CD sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [GitLab protected branches](https://docs.gitlab.com/user/project/repository/branches/protected/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)

---

[← Previous · 081](081-multicloud-multicluster-gitops-architecture-governance-platform-foundations.md) · [GitOps index](../README.md) · [Next · 083 →](083-multicloud-workload-identity-secrets-network-security-policy-enforcement.md)
