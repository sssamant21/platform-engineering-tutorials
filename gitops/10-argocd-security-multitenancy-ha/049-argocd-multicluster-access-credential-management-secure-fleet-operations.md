# Chapter 049 — Argo CD Multi-Cluster Access, Credential Management and Secure Fleet Operations

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 10:** Argo CD Security, Multi-Tenancy and High Availability  
**Chapter:** 049 / 100  
**Audience:** Platform Engineers, Kubernetes Administrators, SREs, DevSecOps Engineers

> **Lab safety:** Use dedicated, non-production Kubernetes clusters and test identities. Cluster registration can grant powerful access to remote clusters. Do not execute `argocd cluster add` against production without an approved access design and change review. Never paste kubeconfigs, service-account tokens or cloud credentials into Git.

## 1. Learning objectives

After this chapter, you should be able to:

1. Design a central Argo CD control plane managing multiple Kubernetes clusters.
2. Distinguish Argo CD cluster credentials from Git repository credentials and end-user SSO.
3. Apply least privilege, namespace scoping and AppProject destination restrictions.
4. Evaluate EKS, AKS and GKE authentication patterns without assuming identical identity mechanisms.
5. Register and label staging clusters and use ApplicationSet cluster generators safely.
6. Monitor remote-cluster connectivity, API throttling, credential expiry and reconciliation failures.
7. Execute failure simulations, credential rotation and controlled decommissioning.
8. Document recovery, audit evidence and acceptance criteria for fleet operations.

## 2. Reference architecture

This exercise extends the earlier single-cluster tutorial. One management installation controls two independent, disposable destinations named `eks-staging` and `aks-staging`. GKE is an alternative provider in section 7. The registrations, Project and ApplicationSet must agree on both targets. Each remote cluster has a pre-existing workload namespace `demo-dev` and a platform-only namespace `fleet-system`. Here “staging” describes the cluster tier. The workload namespace retains its lab name.

GitLab supplies the reviewed workload manifests. The central ApplicationSet controller generates one Application per selected registration. The application controller reaches each remote API using the destination identity. Correlate central operations with remote Kubernetes audit records as described in [Chapter 048](048-argocd-security-hardening-auditability-operational-governance.md).

Argo CD reconciles desired state to each registered Kubernetes API endpoint. Its central availability, network connectivity, credentials, AppProjects and ApplicationSet templates are security-critical. A central Argo CD outage typically pauses new reconciliation across the fleet; already-running workloads generally continue operating, subject to their own dependencies.

### Security boundaries

| Boundary | What it protects | Common mistake |
| --- | --- | --- |
| GitLab permissions | Who can change desired state | Unreviewed changes to ApplicationSets |
| Argo CD RBAC | Who can view, create, update and sync apps | Broad default role |
| AppProject | Allowed sources, destinations and resource kinds | Wildcard cluster/namespace destinations |
| Cluster credential | What Argo CD can do on a remote cluster | Unrestricted cluster-admin credentials |
| Kubernetes admission/RBAC | Actual API writes to resources | Assuming AppProject is a security sandbox |
| Cloud IAM | Cloud API authentication and authorization | Long-lived credentials without rotation |
| Network/TLS | Transport to Kubernetes API | Unvalidated CA or publicly exposed endpoints |

## 3. Prerequisites and discovery

Use Bash, jq, kubectl and the Argo CD CLI. The examples assume Argo CD v3.6.7. Establish the verified central `lab_kube` and `lab_argo` helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md). Use separate, independently verified remote contexts. Keep endpoint and identity details private.

```bash
set -eu -o pipefail
kubectl config get-contexts -o name
lab_argo version
lab_argo cluster list
lab_kube -n argocd get appprojects.argoproj.io,applications.argoproj.io,applicationsets.argoproj.io
lab_kube -n argocd get pods -o wide
```

For each target record the approved context, exact API URL, immutable provider cluster identifier, region, Kubernetes version, CA trust source, network route, credential owner and recovery owner. Use an independently maintained inventory. Verify that neither destination is the management cluster. Do not export kubeconfigs or registration Secrets.

## 4. Cluster registration models

### Model A — Dedicated service account and scoped RBAC

Use a dedicated identity in each managed cluster, granting only the namespaces and resource kinds needed for the workload. This model is easy to reason about but requires secure token handling, expiry management and explicit registration.

### Model B — Cloud workload identity or federation

Prefer short-lived cloud-native authentication where the deployed Argo CD version, client library and cloud provider support it. Validate the exact EKS/AKS/GKE authentication plugin and Argo CD cluster-secret configuration against the version in use. Do not assume the local `kubectl` login mechanism works unattended inside Argo CD pods.

For GKE, separate the caller’s identity from its permissions on the destination. Workload Identity Federation for GKE can supply Google credentials to an eligible Pod running on GKE. It does not configure the remote Kubernetes client or grant deployment rights. For an Argo CD controller outside GKE, document the actual credential source and supported client integration. Verify endpoint reachability, authenticated identity and effective IAM and RBAC permissions on the target. Test both an allowed read and a denied out-of-scope action.

### Model C — Argo CD-managed cluster bootstrap

A platform bootstrap process creates approved cluster identities, AppProjects and labels declaratively. Bootstrap must have a recovery path that does not depend solely on the Argo CD instance it is restoring.

**Avoid:** uncontrolled `argocd cluster add` from an administrator kubeconfig. Depending on the selected options and version, that workflow can create broad service-account privileges. The default workflow can create an `argocd-manager` ServiceAccount and a broad binding. Do not run it to inspect the outcome. Pre-provision the reviewed identity and use the governed registration process in section 6. Bootstrap is a provisioning method that can use either identity model.

## 5. Lab A — Build namespace-scoped remote-cluster access

This baseline is for an approved Deployment and Service only. It grants read access to dependent Pods and ReplicaSets. Keep the reconciliation identity outside the workload namespace to prevent direct use as a workload ServiceAccount. Deployment writes still permit powerful Pod changes. Enforce restricted Pod security, approved images, workload identities, volume and secret access, and Service exposure through admission. Keep untrusted workloads out of the platform namespace.

Run separately for each remote cluster. Obtain the URL and namespace UID from an independent approved inventory. The UID is a supplementary check for context mistakes. Stop on any discrepancy or existing object ownership conflict.

```bash
set -eu -o pipefail
read -r -p "Approved remote context: " remote
read -r -p "Approved staging API URL: " endpoint
read -r -p "Inventory UID of remote demo-dev namespace: " ns_uid
[[ -n "$remote" && "$remote" != "$ctx" && "$endpoint" == https://* && -n "$ns_uid" ]] || exit 1
central_endpoint=$(lab_kube config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ -n "$central_endpoint" && "$central_endpoint" != "$endpoint" ]] || exit 1
remote_kube() { kubectl --context="$remote" "$@"; }
verify_remote() {
  local actual observed
  actual=$(remote_kube config view --minify -o jsonpath='{.clusters[0].cluster.server}') || return 1
  [[ "$actual" == "$endpoint" ]] || return 1
  observed=$(remote_kube get namespace demo-dev -o jsonpath='{.metadata.uid}') || return 1
  [[ -n "$observed" && "$observed" == "$ns_uid" ]]
}
verify_remote || exit 1
remote_kube get namespace fleet-system demo-dev
```

Save as `remote-rbac.yaml` for the dedicated ServiceAccount model. A federated principal may require a different binding and different authorization checks.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: argocd-demo-reconciler
  namespace: fleet-system
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: argocd-demo-reconciler
  namespace: demo-dev
rules:
  - apiGroups: [""]
    resources: ["services"]
    verbs: ["get", "list", "watch", "create", "update", "patch"]
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch", "create", "update", "patch"]
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["apps"]
    resources: ["replicasets"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: argocd-demo-reconciler
  namespace: demo-dev
subjects:
  - kind: ServiceAccount
    name: argocd-demo-reconciler
    namespace: fleet-system
roleRef:
  kind: Role
  name: argocd-demo-reconciler
  apiGroup: rbac.authorization.k8s.io
```

```bash
verify_remote || exit 1
remote_kube create --dry-run=server --validate=strict -f remote-rbac.yaml
```

After explicit platform approval for a new installation only, create the three resources. A multi-object create can succeed partially. Inspect actual state on error.

```bash
verify_remote || exit 1
remote_kube create -f remote-rbac.yaml
```

Where authorized to impersonate the identity and its groups, run these probes. The helper accepts only explicit yes or no responses with matching exit codes. Errors are inconclusive and stop the lab.

```bash
verify_remote || exit 1
identity=(--as=system:serviceaccount:fleet-system:argocd-demo-reconciler
          --as-group=system:serviceaccounts --as-group=system:serviceaccounts:fleet-system
          --as-group=system:authenticated)
probe() {
  local expected=$1 result rc=0
  shift
  result=$(remote_kube auth can-i "$@" "${identity[@]}") || rc=$?
  case "$expected:$result:$rc" in
    yes:yes:0|no:no:1) printf '%s %s\n' "$result" "$*" ;;
    *) echo "Unexpected or inconclusive result for $*" >&2; return 1 ;;
  esac
}
probe yes create deployments.apps -n demo-dev
probe yes patch services -n demo-dev
probe yes watch replicasets.apps -n demo-dev
probe yes list pods -n demo-dev
probe no create deployments.apps -n kube-system
probe no create pods -n demo-dev
probe no patch replicasets.apps -n demo-dev
probe no delete deployments.apps -n demo-dev
probe no get secrets -n demo-dev
probe no list secrets -n demo-dev
probe no watch secrets -n demo-dev
probe no create rolebindings.rbac.authorization.k8s.io -n demo-dev
probe no create clusterroles.rbac.authorization.k8s.io
```

A Deployment writer can influence Pod creation, mount namespace Secrets or select a more privileged ServiceAccount even when direct reads and Pod creation are denied. Isolate the destination, enforce admission restrictions on workloads and identities, and keep unrelated secrets out of it. Review Service types and external exposure separately.

These checks sample effective authorization, including inherited grants. They cannot prove admission success or remote controller connectivity. This Role omits pruning and namespace creation. Discovery, cache and health checks may require additional access. Investigate actual denials and review each exception. The earlier Helm chart creates additional kinds and is outside this Role's scope.

## 6. Cluster credential lifecycle and TLS validation

Use one approved registration per destination. Have the platform owner create the section 8 Project before registering. The following describes Argo CD cluster Secret fields for the approved provisioning system. It contains no credential material.

| Field | Lab requirement |
| --- | --- |
| Control namespace and Secret type label | `argocd` and `argocd.argoproj.io/secret-type: cluster` |
| `name` and `server` | Unique reviewed name and exact HTTPS API endpoint from section 8 |
| `project` | `team-a-staging` |
| `namespaces` | String `demo-dev` |
| `clusterResources` | String `"false"` with the namespace restriction in place |
| `config` | JSON with approved authentication, trusted CA and verified server identity |
| Generator labels | Keep opt-in absent until readiness and targeting review |

The namespace list limits Argo CD's management scope. It does not revoke Kubernetes permissions. Validate the TLS chain, hostname and private routing from the control plane. Never disable TLS verification. For the ServiceAccount model, disabling automatic token mounts does not deliver credentials to Argo CD. Arrange supported issuance and renewal before expiry. A copied short-lived token in a static field will expire. For exec-based authentication ensure the trusted helper exists in every component image that needs it.

Use `lab_argo cluster list` in a private session and ask the registration owner to verify fields against the approved inventory. Avoid listing Secrets just to format their metadata. Restrict Secret and label writes and review other generators that could already match the new registration.

### Rotation sequence

1. Record the identity, expiry, consumers, audit IDs and recovery owner. Determine whether overlap is supported.
2. Provision the replacement through the approved identity and secret-management system. Preserve the reviewed registration name, endpoint, scope and labels.
3. Verify propagation and a fresh remote API operation attributed to the intended identity. A successful Git fetch or cached comparison cannot establish credential use. If the two credentials share a principal, obtain issuer evidence distinguishing the key or session.
4. Confirm a separately approved canary operation where write access must be proven. Check other destinations for regressions.
5. Retire the old credential after validation and authorized overlap. Verify revocation through provider evidence, account for outstanding sessions and confirm continued access. Record the next review date.

Where overlap is impossible, use an approved cutover and tested recovery plan. For compromise, prioritize containment and never restore the compromised credential. Keep key material out of Git, logs and rollback notes.

## 7. EKS, AKS and GKE considerations

| Provider | Authentication design | Common operational risks |
| --- | --- | --- |
| Amazon EKS | EKS access entries / Kubernetes RBAC with supported IAM identity integration | STS reachability, IAM role trust, access-entry policy drift, API endpoint routing |
| Azure AKS | Microsoft Entra identity and supported workload/service identity integration | Token acquisition, Entra group changes, private API DNS, cloud authorization |
| Google GKE | Workload Identity Federation / supported Google identity integration and Kubernetes RBAC | Token audience, IAM bindings, private endpoint routing, API authorization |

These are **design options**, not interchangeable drop-in settings. Check the Argo CD version's supported cloud authentication mechanisms and the cloud provider's current documentation before creating cluster credentials. An interactive Azure CLI, AWS SSO or `gcloud` login on an engineer's laptop is not a reliable unattended controller authentication design.

Use only the matching subsection. Set the quoted variables from the approved inventory and initialize section 5 for the corresponding remote context. Compare the cloud endpoint to the registered server, accounting for the approved private access path. A denied `/readyz` request can reflect the caller’s authorization. Do not broaden access for this probe.

### EKS checks

```bash
aws eks describe-cluster --name "$EKS_CLUSTER" --region "$AWS_REGION" \
  --query 'cluster.{endpoint:endpoint,status:status,access:accessConfig.authenticationMode}'
aws sts get-caller-identity
verify_remote || exit 1
remote_kube get --raw=/readyz
```

### AKS checks

```bash
az aks show --subscription "$AZ_SUBSCRIPTION" --resource-group "$AKS_RG" --name "$AKS_CLUSTER" \
  --query '{powerState:powerState,privateFqdn:privateFqdn,oidcIssuerProfile:oidcIssuerProfile}'
verify_remote || exit 1
remote_kube get --raw=/readyz
```

### GKE checks

```bash
gcloud container clusters describe "$GKE_CLUSTER" --project "$GCP_PROJECT" --location "$GKE_LOCATION" \
  --format='value(status,endpoint)'
verify_remote || exit 1
remote_kube get --raw=/readyz
```

All examples require an authorized local cloud session and should be adapted to actual regional/private-endpoint settings. Successful local access does not prove Argo CD pod access.

## 8. AppProject restrictions for a multi-cluster fleet

Save as `team-a-staging.yaml`. Replace both reserved example URLs and the repository URL consistently in the manifests and checks. Preserve the provider's exact approved API URL, including port if present. Do not map two aliases to the same physical cluster.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: team-a-staging
  namespace: argocd
spec:
  sourceRepos:
    - https://gitlab.example.internal/platform/team-a-gitops.git
  permitOnlyProjectScopedClusters: true
  destinations:
    - server: https://eks-staging.example.invalid
      namespace: demo-dev
    - server: https://aks-staging.example.invalid
      namespace: demo-dev
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - {group: apps, kind: Deployment}
    - {group: "", kind: Service}
```

The Project requires project-scoped registrations and limits sources, destinations and managed resource kinds. Kubernetes enforces the destination credential's effective privileges independently. For a fresh disposable instance the platform owner can validate this file with `lab_kube create --dry-run=server --validate=strict -n argocd -f team-a-staging.yaml` and provision it through the approved platform process. Never overwrite an existing Project for this exercise.

## 9. ApplicationSet cluster generator and fleet targeting

Save as `applicationset-staging.yaml`. Replace the all-zero offline fixture with the independently approved full Git commit before preview. The reviewed overlay must render only the intended Deployment and Service in `demo-dev`, with no hooks, extra namespaces or shared objects.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: team-a-staging-fleet
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions: ["missingkey=error"]
  generators:
    - clusters:
        selector:
          matchLabels:
            argocd.argoproj.io/secret-type: cluster
            platform.example/environment: staging
            platform.example/team: team-a
            platform.example/fleet-enabled: "true"
  template:
    metadata:
      name: 'team-a-{{ .nameNormalized }}'
      namespace: argocd
    spec:
      project: team-a-staging
      source:
        repoURL: https://gitlab.example.internal/platform/team-a-gitops.git
        targetRevision: '0000000000000000000000000000000000000000'
        path: apps/demo/overlays/staging
      destination:
        server: '{{ .server }}'
        namespace: demo-dev
  syncPolicy:
    applicationsSync: create-update
    preserveResourcesOnDeletion: true
```

The selector requires all four labels. A default local cluster without a registration Secret lacks these labels. A registered local cluster could match, so check exact endpoints. Reject duplicate names after normalization. The template omits automated sync. Under effective `create-update`, a removed registration or label can leave a stale child. Check the controller policy and per-set overrides before creation. Parent deletion can still garbage-collect children. For new children the preservation setting suppresses the Argo CD workload deletion finalizer. Inspect actual owners and finalizers.

## 10. Lab B — Validate fleet selection without production deployment

Provision the Project, then complete both registrations and checks in sections 5–6. Verify which other ApplicationSets would match before adding the reviewed labels. Opt in only the two disposable registrations. Check for conflicting owners and pre-existing resources in both destinations. Stop if the central context, credential scope or inventory is uncertain.

```bash
set -eu -o pipefail
parent=applicationset-staging.yaml
lab_argo cluster list
lab_kube -n argocd get applicationsets.argoproj.io,applications.argoproj.io
lab_kube create --dry-run=server --validate=strict -n argocd -f "$parent"
lab_argo appset generate "$parent" --appset-namespace argocd -o yaml
```

Server dry run checks admission. The separate preview requires the verified Argo CD endpoint. Inspect the entire preview privately. Require exactly the following mapping and compare all fields with the template and release record.

| Application | Registration | API endpoint fixture |
| --- | --- | --- |
| `team-a-eks-staging` | `eks-staging` | `https://eks-staging.example.invalid` |
| `team-a-aks-staging` | `aks-staging` | `https://aks-staging.example.invalid` |

Only after explicit approval and a fresh conflict check, create the parent once.

```bash
lab_kube create -n argocd -f "$parent" -o jsonpath='{.metadata.uid}{"\n"}'
```

Record the UID. After reconciliation, check parent conditions and compare children against the independent approved inventory. Supply the recorded UID and exact commit. Keep the literal URLs in this check synchronized with the approved inventory, independently of the generated output.

Require one inventory response. Verify the controller API version and UID before comparing the two destination servers.

```bash
read -r -p "Recorded ApplicationSet UID: " uid
read -r -p "Approved commit: " rev
[[ -n "$uid" && "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
check_fleet() {
  local actual
  actual=$(lab_kube -n argocd get applicationsets.argoproj.io team-a-staging-fleet \
    -o jsonpath='{.metadata.uid}') || return 1
  [[ "$actual" == "$uid" ]] || return 1
  lab_kube -n argocd get applications.argoproj.io -o json |
    jq -se --arg uid "$uid" --arg rev "$rev" '
      select(length == 1) | .[0] |
      {"team-a-eks-staging":"https://eks-staging.example.invalid",
       "team-a-aks-staging":"https://aks-staging.example.invalid"} as $targets |
      [.items[] | select(any(.metadata.ownerReferences[]?;
        .apiVersion == "argoproj.io/v1alpha1" and .kind == "ApplicationSet" and .controller == true and .uid == $uid))] as $apps |
      ([$apps[].metadata.name] | sort) == ($targets | keys) and
      all($apps[];
        .metadata.name as $name |
        ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
        .metadata.namespace == "argocd" and (.metadata.ownerReferences | length) == 1 and
        .metadata.ownerReferences[0].name == "team-a-staging-fleet" and
        .metadata.deletionTimestamp == null and (.metadata.finalizers // []) == [] and
        .operation == null and
        (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and .spec.project == "team-a-staging" and
        .spec.destination == {server:$targets[$name],namespace:"demo-dev"} and
        .spec.source == {repoURL:"https://gitlab.example.internal/platform/team-a-gitops.git",
                         targetRevision:$rev,path:"apps/demo/overlays/staging"} and
        (.spec.sources // []) == [] and (.spec.syncPolicy // {}) == {} and
        (.spec.ignoreDifferences // []) == [] and .status.sync.revision == $rev and
        (.status.sync.status == "Synced" or .status.sync.status == "OutOfSync") and
        ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0)'
}
check_fleet || exit 1
```

This checks compared revisions and selected fields. A manual child may be OutOfSync before deployment. Investigate any mismatch, including injected defaults. Freeze sync access on unexpected children. Inspect other ownership paths and remote audit evidence. Do not assume removing a label removes a child. No sync is required for selection testing.

## 11. Lab C — Remote-cluster network failure

Use only an isolated test endpoint, independent recovery access, a defined abort threshold and a prearranged automatic restoration deadline. Require separately approved, deployed, healthy canaries on both targets before measuring workload resilience. Verify the reviewed commit, successful applied revision and workload image independently. Keep releases frozen. Without an isolated fault mechanism use a tabletop exercise.

```bash
observe_fleet() {
  for app in team-a-eks-staging team-a-aks-staging; do
    lab_argo app get "$app" --app-namespace argocd --refresh --timeout 60 -o json |
      jq '{name:.metadata.name,observed:.status.reconciledAt,
           compared:.status.sync.revision,applied:.status.operationState.syncResult.revision,
           phase:.status.operationState.phase,sync:.status.sync.status,
           health:.status.health.status,conditions:[.status.conditions[]?.type]}'
  done
}
check_fleet || exit 1
observe_fleet
```

1. Start independent HTTP probes for both workloads. Record UTC times, request counts, errors and latency. Capture per-cluster API activity and comparison timestamps.
2. Have the network owner interrupt only the lab controller path to one target. Do not modify shared DNS, provider credentials or production firewall rules.
3. Confirm an actual target API failure, alert and comparison delay. Monitor the second destination independently even if the first query fails. Cached status alone cannot prove availability.
4. Restore the path at the deadline or sooner on unexpected impact, regardless of shell or observation failures. Confirm a fresh successful API request to each destination, repeat the two checks above and verify new comparison timestamps, the approved applied revisions, Synced and Healthy status and sustained HTTP recovery.
5. Record detection and recovery times separately. If the fault never reached the target or peer coverage was lost, mark isolation unverified.

## 12. Lab D — Negative authorization and credential rotation

Repeat all ten section 5 authorization decisions separately for each dedicated ServiceAccount. For federated identities use equivalent authorized tests with the actual principal. Compare results before and after the section 6 rotation. Verify that only the intended credential changed. Require evidence of new access, old credential retirement and unaffected peer access. Record identity metadata, UTC time, explicit decisions, exit status and redacted audit references. Never record a token.

## 13. Monitoring, capacity and reliability

Monitor per-cluster rather than only global Argo CD health:

| Signal | Why it matters | Suggested action |
| --- | --- | --- |
| Cluster connection status | Detect inaccessible API endpoints | Check network, TLS and credentials |
| Per-cluster reconciliation duration | Identify overloaded or distant APIs | Investigate latency, throttling, resource count |
| Kubernetes API 429/5xx | Detect API saturation | Reduce concurrency and fix API bottleneck |
| Application OutOfSync/Unknown | Detect stalled deployment convergence | Confirm intended revision and root cause |
| Cluster credential expiry | Prevent unexpected fleet-wide auth failure | Rotate before expiration |
| ApplicationSet generator errors | Detect invalid selectors or missing clusters | Validate registration and label governance |
| Controller CPU/memory and backlog | Detect central control-plane bottleneck | Capacity-plan/shard based on metrics |
| Remote cluster audit events | Attribute writes and detect unexpected changes | Correlate GitLab/Argo CD/Kubernetes records |

Do not page on every transient OutOfSync condition; distinguish approved manual sync, expected deployment windows and sustained unexpected divergence.

## 14. Ten production troubleshooting scenarios

| # | Symptom | Likely causes | Checks | Recovery |
| --- | --- | --- | --- | --- |
| 1 | Cluster shows Unknown/Failed | API unreachable, TLS or auth | Connection status, controller logs | Restore endpoint trust/access |
| 2 | EKS access suddenly denied | IAM role/access-entry change | IAM trust, EKS access policy, audit | Restore least-privilege role binding |
| 3 | AKS token acquisition fails | Entra identity/config or network | Identity logs, private DNS | Repair supported credential flow |
| 4 | GKE access fails after migration | IAM or workload federation binding | Audit logs, identity mapping | Correct audience/bindings |
| 5 | One cluster reconciles slowly | API throttling or latency | API 429, reconcile metrics | Tune workload/concurrency |
| 6 | ApplicationSet targets wrong cluster | Incorrect labels or selector | Cluster registration labels | Freeze sync, inspect owners and retention before relabeling |
| 7 | Production namespace modified | Overbroad credentials/project | Kubernetes audit, Project destinations | Contain access and restore reviewed state |
| 8 | Credential expires unexpectedly | Missing expiry tracking | Secret manager, auth failures | Rotate and add alert |
| 9 | Fleet outage after controller change | Sharding/config regression | Controller logs and revision | Roll back approved change |
| 10 | Decommissioned cluster still targeted | Stale registration or ApplicationSet | Cluster list, generated apps | Retire apps/registration safely |

## 15. Production runbook — remote cluster disconnected

**Trigger:** one or more registered clusters become unreachable or application reconciliation is consistently failing.

**Triage:**

```bash
lab_argo cluster list
lab_argo app list
lab_kube -n argocd get pods -o wide
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-application-controller \
  --prefix --since=20m --tail=100
```

1. Confirm whether failure affects one cluster, one cloud provider, or the entire Argo CD control plane.
2. Check Kubernetes API endpoint reachability, DNS, TLS certificate chain and private routing.
3. Inspect the credential method, expiry and recent IAM/RBAC changes without exposing secrets.
4. Review API throttling and controller backlog.
5. Freeze nonessential promotions to affected clusters, but avoid global changes unless necessary.
6. Restore the failed dependency or rotate credentials through the approved process.
7. Validate a canary Application, expected Git revision and sync/health state.
8. Confirm normal reconciliation and close after the agreed observation window.

Escalate to the cloud/network team for endpoint failures and to IAM/security for authorization failures. Preserve change IDs and audit evidence.

## 16. Production runbook — cluster onboarding

**Preflight:** owner, environment classification, Kubernetes version, API connectivity, CA trust, identity design, scope of Kubernetes RBAC, namespace quotas and network policy.

**Execution:**

1. Create dedicated namespace and scoped identity.
2. Validate allowed and denied Kubernetes actions.
3. Provision the restrictive Project and project-scoped registration with opt-in withheld.
4. Review all affected selectors and credential scope before adding the governed opt-in label.
5. Generate a staging-only canary Application.
6. Verify deployment, metrics, audit logging and rollback.
7. Record credential owner, expiration and recovery procedure.

**Do not onboard** when credentials require cluster-admin without an explicit approved exception, TLS trust is disabled, or audit visibility is missing.

## 17. Production runbook — cluster decommissioning

Cluster removal is **not** the same as deleting workloads. Understand the intended fate of each deployed resource before removing registrations.

1. Inventory Applications and ApplicationSets targeting the cluster.
2. Obtain application owner and platform approval.
3. Freeze new syncs and record the intended fate of every workload. Inspect effective modification policy, owner references, finalizers and other matching generators before touching any label.
4. Migrate or transfer ownership first where required. Plan separately authorized cleanup for retired resources. The section 5 Role cannot delete them.
5. Remove targeting through reviewed changes and verify the new preview. Effective `create-update` may leave a stale Application that can still be synced. Retire or transfer it under explicit approval while the registration and recovery access are still available.
6. Verify no critical Application is unexpectedly orphaned or pruned.
7. Confirm no remaining consumers, remove the registration through its authoritative workflow and narrow the Project destination list.
8. Revoke cloud/Kubernetes credentials and retire monitoring/alerts.
9. Archive redacted evidence and update inventory.

Never remove an Argo CD cluster Secret as a shortcut before understanding ApplicationSet and pruning behavior.

## 18. Recovery, rollback and break-glass

Maintain versioned, sanitized inventory of registered clusters, labels, Project destinations, credential ownership and bootstrap instructions. Back up the GitOps desired state and supported Argo CD configuration. Store actual secrets only in approved secret-management systems.

For a mistaken ApplicationSet change, revert the reviewed Git commit, inspect generated Application diffs, and verify that destructive prune or deletion is not triggered. For a credential failure, restore a valid scoped identity using the documented emergency-access procedure. A central Argo CD disaster recovery plan must include how to re-register remote clusters when the original control plane is unavailable.

## 19. Acceptance checklist

- [ ] All cluster registrations have named owners, environments and regions.
- [ ] TLS verification is enabled for remote Kubernetes APIs.
- [ ] Cluster identities are scoped to approved resources/namespaces.
- [ ] AppProjects restrict destination clusters and namespaces.
- [ ] Cluster labels and ApplicationSet definitions require review.
- [ ] EKS, AKS and GKE authentication designs are version-validated.
- [ ] Credential rotation and expiry alerting are documented and tested.
- [ ] Negative Kubernetes authorization tests pass.
- [ ] Fleet generator targets only expected staging clusters.
- [ ] A remote-cluster outage is detected and recovery measured.
- [ ] Central controller scaling and API throttling are monitored.
- [ ] Cluster onboarding and decommissioning runbooks are approved.
- [ ] Audit logs correlate Git revisions, actors and remote API writes.
- [ ] No plaintext tokens, kubeconfigs or secret values are stored in Git.

Record PASS, FAIL or NOT TESTED per destination with the reviewer, UTC evidence window, credential model, authorization results and unresolved risks. Offline tests cannot certify a live fleet.

## 20. Knowledge check

1. What permissions are implicitly risky when using a default `argocd cluster add` workflow?
2. Why must AppProject restrictions be combined with Kubernetes RBAC?
3. What could cause an ApplicationSet cluster generator to deploy to an unexpected destination?
4. Why does successful `kubectl` access from a laptop not guarantee controller access?
5. How do you rotate a remote cluster credential without losing auditability?
6. What are the distinct failure modes for TLS, IAM and network routing?
7. What must be checked before unregistering a cluster?
8. How would you demonstrate that a cluster outage was isolated from the rest of the fleet?

## 21. References

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Kubernetes workload creation and RBAC risks](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Argo CD Declarative Setup](https://argo-cd.readthedocs.io/en/stable/operator-manual/declarative-setup/)
- [Argo CD Cluster Management](https://argo-cd.readthedocs.io/en/stable/operator-manual/cluster-management/)
- [Argo CD ApplicationSet Cluster Generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [Argo CD Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Amazon EKS Access Entries](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html)
- [Azure AKS Identity and Access](https://learn.microsoft.com/en-us/azure/aks/concepts-identity)
- [GKE API server authentication](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/api-server-authentication)
- [GKE IAM and RBAC interaction](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control)
- [Google Kubernetes Engine Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [ApplicationSet modification policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)
- [ApplicationSet deletion](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Application-Deletion/)
- [Cluster add command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_cluster_add/)

---

[← Previous · 048](048-argocd-security-hardening-auditability-operational-governance.md) · [GitOps index](../README.md) · [Next · 050 →](050-argocd-security-multitenancy-high-availability-production-capstone.md)
