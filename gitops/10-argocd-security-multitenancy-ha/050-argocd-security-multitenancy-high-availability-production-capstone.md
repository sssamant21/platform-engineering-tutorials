# Chapter 050 — Argo CD Security, Multi-Tenancy and High Availability Production Capstone

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 10:** Argo CD Security, Multi-Tenancy and High Availability  
**Chapter:** 050 / 100 — Part 10 Capstone  
**Audience:** Platform Engineers, SREs, Kubernetes Administrators, DevSecOps and Security Teams

> **Safety:** All commands and fault injection are intended for isolated staging infrastructure. Use dummy applications and test identities. Never intentionally revoke production credentials, drain production nodes, disable production SSO or simulate failures against live customer workloads.

## 1. Mission and learning outcomes

Build, validate and operate an enterprise Argo CD GitOps platform that supports multiple teams and multiple Kubernetes clusters without sacrificing security, auditability or availability.

This capstone integrates:

- [Chapter 046](../10-argocd-security-multitenancy-ha/046-argocd-enterprise-rbac-sso-appproject-security-multitenancy.md) — Enterprise RBAC, SSO, AppProject isolation and tenant boundaries.
- [Chapter 047](../10-argocd-security-multitenancy-ha/047-argocd-high-availability-scaling-production-resilience.md) — Argo CD high availability, capacity, scaling and resilience.
- [Chapter 048](../10-argocd-security-multitenancy-ha/048-argocd-security-hardening-auditability-operational-governance.md) — Security hardening, credential governance, audit evidence and incident response.
- [Chapter 049](../10-argocd-security-multitenancy-ha/049-argocd-multicluster-access-credential-management-secure-fleet-operations.md) — Remote cluster registration, cloud identity and secure fleet operations.

**Definition of done:** All critical security tests deny unauthorized operations, approved applications converge to the intended Git revision, controlled failures recover within documented objectives, and evidence is recorded without leaking secrets.

## 2. Reference architecture and trust boundaries

One management installation in `argocd` serves two isolated staging destinations. Each tenant has a separate GitLab workload repository, Project, Application, registration and remote identity. The platform team owns the control-plane definitions. The IdP authenticates operators and GitLab protects desired state. Correlate Argo CD operations with the destination API audit trail and independent workload probes.

| Tenant | Group | Application | API endpoint fixture | Namespace |
| --- | --- | --- | --- | --- |
| team-a | capstone-team-a | team-a-demo | `https://cluster-a-staging.example.invalid` | team-a-dev |
| team-b | capstone-team-b | team-b-demo | `https://cluster-b-staging.example.invalid` | team-b-dev |

Use one standalone Application per tenant. Do not deploy an ApplicationSet over these names. This exercise adapts [Chapter 049](049-argocd-multicluster-access-credential-management-secure-fleet-operations.md) to separate trust domains.

The central control plane, Git provider, identity provider, Kubernetes API endpoints and secret-management system are independent failure domains. An Argo CD outage normally stops reconciliation rather than directly stopping healthy running workloads. A compromise of an overly privileged controller identity, however, can affect multiple clusters; use least-privilege registration and defense in depth.

## 3. Lab topology and prerequisites

| Item | Required staging baseline |
| --- | --- |
| GitLab | Test repository, protected branch, review approvals |
| Argo CD | Supported version-pinned HA deployment |
| Clusters | Two disposable Kubernetes clusters or isolated equivalents |
| Tenants | `team-a` and `team-b` |
| Namespaces | `team-a-dev`, `team-b-dev` |
| Identity | Enterprise test SSO identities and documented break-glass |
| Credentials | Approved secret manager or supported short-lived identity |
| Observability | Argo CD metrics, Kubernetes events/audit, centralized logs |
| Workloads | Harmless sample Deployment and Service per tenant |

Use Bash, jq, kubectl and the verified [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) helpers for the central installation. Confirm both remote contexts separately. Example endpoints, all-zero commits and the synthetic image digest are offline fixtures. Replace them consistently with independently approved values before live work. Before changing anything, inspect the installation privately.

```bash
kubectl config current-context
kubectl config get-contexts -o name
lab_kube -n argocd get deploy,sts,pods,pdb -o wide
lab_kube -n argocd get appprojects.argoproj.io,applications.argoproj.io,applicationsets.argoproj.io
lab_argo cluster list
lab_argo app list
helm --kube-context "$ctx" -n argocd list
```

Capture timestamp, Argo CD/chart versions, desired and ready replicas, node/zone placement, application sync/health and cluster status. Do not export Secret values or kubeconfigs into lab evidence.

## 4. Suggested repository structure

Keep platform-owned Project, Application and remote RBAC definitions in separate reviewed directories under `gitops-capstone/`. Protect bootstrap settings, policy tests and recovery procedures with enforced reviews. Keep secrets outside Git. Both workload repositories use the same relative paths under `apps/demo-web/` from section 9.

Sections 6–10 show Team A. In a separate Team B copy replace every literal `team-a` with `team-b` and `cluster-a-staging` with `cluster-b-staging` in the tenant-specific YAML, file names and overlay. The global policy already covers both teams. Pin each repository to its own approved commit. Never apply both sets of remote bindings to the same cluster.

## 5. Phase 1 — Validate the HA foundation

Confirm supported HA deployment settings from the **pinned** chart/release. Do not assume replica counts automatically imply controller workload sharding or Redis failover.

```bash
lab_kube -n argocd get deploy,sts -o wide
lab_kube -n argocd get pods -o wide
lab_kube -n argocd get pdb
lab_kube -n argocd top pods
lab_kube -n argocd get events --sort-by=.lastTimestamp | tail -25
```

Use [Chapter 047](047-argocd-high-availability-scaling-production-resilience.md)'s pinned chart 10.20.14 and Argo CD v3.6.7 for reproducible offline review. Verify support for your actual deployment. That example has five disruption budgets and singleton application, Dex and notification controllers. Budget for controller recovery time. The two destinations can be assigned to shards, but replica count alone cannot prove balance.

Review the following conditions.

1. At least two ready API-server and repo-server replicas if supported by the chosen installation.
2. Controller HA/sharding behavior as documented for the deployed version.
3. Supported Redis HA topology and tested failover.
4. Pod placement across failure domains and enough spare node capacity.
5. Resource requests/limits, TLS ingress, backup and bootstrap recovery.

Record readiness and actual placement separately from failover. Require measured recovery against the approved objectives, including Redis failover evidence from an authorized exercise. Mark missing evidence NOT TESTED. A render or a replica count alone cannot establish availability.

## 6. Phase 2 — Validate tenant namespaces and scoped RBAC

Have the platform owner provision `fleet-system` and the assigned workload namespace on each dedicated cluster. Use the Chapter 049 section 5 remote context and namespace UID check in separate sessions. Replace `demo-dev` throughout that check with the actual tenant namespace. Confirm the remote endpoint, provider identifier and namespace UID independently. Do not reuse the management context.

Save as `team-a-rbac.yaml`.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: gitops-team-a
  namespace: fleet-system
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: gitops-team-a
  namespace: team-a-dev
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
  name: gitops-team-a
  namespace: team-a-dev
subjects:
  - kind: ServiceAccount
    name: gitops-team-a
    namespace: fleet-system
roleRef:
  kind: Role
  name: gitops-team-a
  apiGroup: rbac.authorization.k8s.io
```

For each new target use the Chapter 049 creation process with its own file, server dry run and separate approval. Repeat the ten authorization probes from that chapter, substituting the tenant namespace and the exact ServiceAccount name in `fleet-system`. Also verify denial of Deployment creation in the other tenant namespace. Treat impersonation errors as inconclusive. No direct Pod creation, Secret read, ReplicaSet patch or Deployment deletion is required. Review all inherited grants, discovery and admission separately.

## 7. Phase 3 — Configure AppProjects and RBAC

Save as `team-a-project.yaml`. The platform owner validates and provisions both reviewed Projects before registration.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: team-a
  namespace: argocd
spec:
  sourceRepos:
    - https://gitlab.example.internal/platform/team-a-gitops.git
  permitOnlyProjectScopedClusters: true
  destinations:
    - server: https://cluster-a-staging.example.invalid
      namespace: team-a-dev
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - {group: apps, kind: Deployment}
    - {group: "", kind: Service}
```

Save the following as `argocd-rbac-cm.yaml` for local testing. Merge reviewed settings through the installation owner only after verifying recovery access. Check all other grants and SSO group overlaps.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: argocd-rbac-cm
  namespace: argocd
  labels:
    app.kubernetes.io/part-of: argocd
data:
  policy.default: role:authenticated
  policy.matchMode: glob
  scopes: '[groups]'
  policy.csv: |
    p, role:cap-a, applications, get, team-a/team-a-demo, allow
    p, role:cap-a, applications, sync, team-a/team-a-demo, allow
    p, role:cap-b, applications, get, team-b/team-b-demo, allow
    p, role:cap-b, applications, sync, team-b/team-b-demo, allow
    g, capstone-team-a, role:cap-a
    g, capstone-team-b, role:cap-b
```

Run against the local policy with the v3.6.7 CLI. Keep the literal dummy credential and loopback address. Expect four allows and 38 denials. Repeat the relevant checks with real low-privilege identities in the approved instance.

```bash
set -eu
flags=(--policy-file argocd-rbac-cm.yaml --kubeconfig /dev/null
       --server https://127.0.0.1:1 --token offline-placeholder)
argocd admin settings rbac validate "${flags[@]}"
check_access() {
  local expected=$1 subject=$2 action=$3 resource=$4 object=$5 result rc=0
  result=$(argocd admin settings rbac can "$subject" "$action" "$resource" \
           "$object" "${flags[@]}") || rc=$?
  case "$expected:$result:$rc" in
    Yes:Yes:0|No:No:1) printf '%s %s %s %s\n' "$subject" "$action" "$object" "$result" ;;
    *) echo "Unexpected RBAC result for $subject $action $object" >&2; return 1 ;;
  esac
}
for subject in capstone-team-a capstone-team-b unmapped-user; do
  for team in team-a team-b; do
    object="$team/$team-demo"
    expected=No
    if [[ "$subject" == "capstone-$team" ]]; then expected=Yes; fi
    for action in get sync; do
      check_access "$expected" "$subject" "$action" applications "$object"
    done
    for action in update delete override; do
      check_access No "$subject" "$action" applications "$object"
    done
    check_access No "$subject" update projects "$team"
    check_access No "$subject" create applicationsets "$team/test"
  done
done
```

## 8. Phase 4 — Secure cluster registration

Follow Chapter 049 section 6 for each destination. Set the registration's `project` to the corresponding tenant, restrict `namespaces` to its workload namespace and set `clusterResources` to the string `"false"`. Verify CA, hostname, private routing, identity renewal, remote audit coverage and scoped bindings. Protect registration and label changes. Inspect existing selectors before adding labels. These targets must remain outside the Chapter 049 fleet.

```bash
lab_argo cluster list
lab_kube -n argocd get applicationsets.argoproj.io
```

A cluster listing cannot prove credential use. Require fresh API activity on the intended destination and verify both positive and negative permissions without dumping Secrets.

## 9. Phase 5 — Build a sample application

`apps/demo-web/base/deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-web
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
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: web
          image: registry.example.invalid/training/demo-web@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: ["ALL"]}
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /
              port: 8080
            initialDelaySeconds: 2
            periodSeconds: 5
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 250m
              memory: 128Mi
```

The tenant Role can change a Deployment and thereby influence which credentials its Pods use. Limit permitted ServiceAccounts, images and volume sources through admission policy. Do not deploy the synthetic image. Select an approved signed build with a numeric non-root user that serves `/` on port 8080 using a read-only root filesystem. Verify the promoted digest, resource limits, probe behavior and scheduling capacity in the isolated lab.

`apps/demo-web/base/service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-web
spec:
  selector:
    app: demo-web
  ports:
    - port: 80
      targetPort: 8080
```

`apps/demo-web/base/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - deployment.yaml
  - service.yaml
```

`apps/demo-web/overlays/staging/kustomization.yaml`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: team-a-dev
resources:
  - ../../base
```

Render from each workload repository. Require exactly a Deployment and a ClusterIP Service in the assigned namespace. Verify selectors, port mapping, image, probes and the absence of credentials. Compare with the repo-server render for the approved revision.

```bash
kubectl kustomize apps/demo-web/overlays/staging
```

For live admission review use the verified remote helper and the corresponding tenant namespace. Run only with the actual approved image substituted. This checks the caller's admission path. Controller permissions require independent verification.

```bash
verify_remote || exit 1
remote_kube -n team-a-dev apply --dry-run=server -k apps/demo-web/overlays/staging
```

## 10. Phase 6 — Deploy through Argo CD

Save as `team-a-demo.yaml`. Use the exact reviewed workload commit in each definition. The all-zero revision deliberately prevents use as a release. Omitting automated sync keeps deployment manual.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: team-a-demo
  namespace: argocd
spec:
  project: team-a
  source:
    repoURL: https://gitlab.example.internal/platform/team-a-gitops.git
    targetRevision: '0000000000000000000000000000000000000000'
    path: apps/demo-web/overlays/staging
  destination:
    server: https://cluster-a-staging.example.invalid
    namespace: team-a-dev
```

For one tenant at a time use a fresh verified session and matching remote helper. Confirm no other parent, Application or workload owns the names. The platform owner runs the following preflight and creates the new object only after approval. Use the corresponding Team B filename in the second session.

```bash
lab_kube create --dry-run=server --validate=strict -n argocd -f team-a-demo.yaml
```

```bash
lab_kube create -n argocd -f team-a-demo.yaml
```

Switch to the intended tenant operator and verify both contexts again. Bind the team to a separately reviewed endpoint, repository and revision. Adapt the example domain names to the approved inventory. Stop if comparison defaults differ until the difference is understood.

Each command must return a single JSON document. A Service and an EndpointSlice list answer different questions. Check the routing settings before counting the ready Pod UIDs.

```bash
set -eu -o pipefail
read -r -p "Approved tenant (team-a or team-b): " team
case "$team" in
  team-a) tenant_api=https://cluster-a-staging.example.invalid ;;
  team-b) tenant_api=https://cluster-b-staging.example.invalid ;;
  *) exit 1 ;;
esac
# The login helper reserves server for the Argo CD endpoint. Keep the tenant API separate.
read -r -p "Independently verified full workload image reference: " approved_image
[[ "$approved_image" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+(:[1-9][0-9]{0,4})?/[a-z0-9._/-]+@sha256:[a-f0-9]{64}$ ]] || exit 1
[[ "$approved_image" != registry.example.invalid/* && "$approved_image" != registry.example.invalid:* && ! "$approved_image" =~ @sha256:a{64}$ ]] || exit 1
app="$team-demo"
ns="$team-dev"
repo="https://gitlab.example.internal/platform/$team-gitops.git"
read -r -p "Approved workload commit: " rev
[[ "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
verify_app() {
  [[ "$endpoint" == "$tenant_api" ]] || return 1
  verify_remote || return 1
  lab_argo app get "$app" --app-namespace argocd --refresh --timeout 60 -o json |
    jq -se --arg app "$app" --arg team "$team" --arg server "$tenant_api" \
      --arg ns "$ns" --arg repo "$repo" --arg rev "$rev" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == $app and .metadata.namespace == "argocd" and
      (.metadata.ownerReferences // []) == [] and .metadata.deletionTimestamp == null and (.metadata.finalizers // []) == [] and
      .spec.project == $team and .spec.destination == {server:$server,namespace:$ns} and
      .spec.source == {repoURL:$repo,targetRevision:$rev,path:"apps/demo-web/overlays/staging"} and
      (.spec.sources // []) == [] and (.spec.syncPolicy // {}) == {} and
      (.spec.ignoreDifferences // []) == [] and .operation == null and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and
      .status.sync.revision == $rev and
      (.status.sync.status == "Synced" or .status.sync.status == "OutOfSync") and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0
    ' >/dev/null
}
verify_app || exit 1
rc=0
lab_argo app diff "$app" --app-namespace argocd --diff-exit-code 42 || rc=$?
case "$rc" in
  0) echo "No changes. Skip sync." ;;
  42) echo "Review the diff for this tenant." ;;
  *) exit "$rc" ;;
esac
```

Require the exact approved two-resource render. Reject unexpected deletes, hooks, resources or overrides. Obtain separate approval for the reviewed diff. The Application pins the commit, so sync uses its configured revision. Freeze concurrent edits because a preflight check cannot lock the object.

```bash
[[ "$rc" == 42 ]] || exit 1
read -r -p "Retype approved Application and commit separated by a space: " confirm
[[ "$confirm" == "$app $rev" ]] || exit 1
verify_app || exit 1
lab_argo app sync "$app" --app-namespace argocd --timeout 300
lab_argo app wait "$app" --app-namespace argocd --operation --sync --health --timeout 300
verify_app || exit 1
lab_argo app get "$app" --app-namespace argocd -o json |
  jq -se --arg rev "$rev" '
    select(length == 1) | .[0] |
    .status.operationState.phase == "Succeeded" and
    .status.operationState.syncResult.revision == $rev and
    .status.sync.revision == $rev and .status.sync.status == "Synced" and
    .status.health.status == "Healthy"'
verify_remote || exit 1
remote_kube -n "$ns" rollout status deploy/demo-web --timeout=5m
remote_kube -n "$ns" get deploy demo-web -o json |
  jq -se --arg image "$approved_image" '
    select(length == 1) | .[0] |
    .metadata.deletionTimestamp == null and .metadata.generation != null and
    .spec.template.metadata.labels.app == "demo-web" and
    .status.observedGeneration == .metadata.generation and
    (.spec.template.spec.containers | length) == 1 and
    .spec.template.spec.containers[0].image == $image and
    .spec.replicas == 2 and .status.readyReplicas == 2 and
    .status.updatedReplicas == 2 and .status.availableReplicas == 2'
remote_kube -n "$ns" get service demo-web -o json |
  jq -se --arg ns "$ns" '
    select(length == 1) | .[0] |
    .metadata.name == "demo-web" and .metadata.namespace == $ns and
    .metadata.deletionTimestamp == null and .spec.type == "ClusterIP" and
    (.spec.clusterIP | type == "string" and length > 0 and . != "None") and
    (.spec.externalIPs // []) == [] and .spec.publishNotReadyAddresses != true and
    .spec.selector == {app:"demo-web"} and (.spec.ports | length) == 1 and
    (.spec.ports[0] | .port == 80 and .targetPort == 8080 and .protocol == "TCP")'
remote_kube -n "$ns" get endpointslices -l kubernetes.io/service-name=demo-web -o json |
  jq -se --arg ns "$ns" '
    select(length == 1) | .[0] |
    [.items[] | select(.metadata.deletionTimestamp == null) |
      select(any(.ports[]?; .port == 8080 and .protocol == "TCP")) |
      .endpoints[]? | select(.conditions.ready == true and
        .conditions.terminating != true and .conditions.serving != false and
        .targetRef.kind == "Pod" and .targetRef.namespace == $ns and
        (.targetRef.uid | type == "string" and length > 0)) |
      .targetRef.uid] | unique | length == 2'
```

This lab requires two distinct ready Pod UIDs on TCP port 8080. Counting UIDs avoids double counting across [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/). The operator needs permission to read the Service and list EndpointSlices. Check the Service first because publishing unready addresses changes the meaning of endpoint readiness. Keep the reconciliation Role scoped as shown. Verify the UIDs against the current Deployment’s Pods and confirm the Service has `publishNotReadyAddresses` disabled. If discovery is still converging, repeat the read checks before proceeding.

Confirm ready endpoints, actual image digest and HTTP probes for both tenants. If no diff was reported, verify actual applied history and runtime health separately. Do not force a sync to manufacture evidence. After any error or timeout inspect operation state and peer impact before retrying.

## 11. Phase 7 — Controlled fault-injection exercises

Perform these one at a time. Establish baseline health and a recovery owner before each test.

| Test | Controlled staging fault | Expected behavior | Recovery evidence |
| --- | --- | --- | --- |
| F1 | Evict one eligible API server Pod through the Eviction API | UI/API available or recovers within objective | Pod readiness and API checks |
| F2 | Evict one eligible repo-server Pod through the Eviction API | Manifest generation continues or recovers | Repo-server logs, canary refresh |
| F3 | Drain a node when PDB/capacity permit | Replicas reschedule safely | PDB status, pod placement |
| F4 | Temporarily block one remote API endpoint | Only affected cluster reconciliation fails | Per-cluster status and recovery time |
| F5 | Temporarily block test Git endpoint | Refresh/generation errors, no unexpected deletion | Reconciliation after restoration |
| F6 | Remove one staging user's tenant group | Access denied after session/claim refresh | SSO and RBAC audit evidence |
| F7 | Rotate a dedicated staging cluster credential | New credential works and old credential is retired | Redacted credential audit |
| F8 | Change a tracked, unconsumed canary marker | Drift detected and reviewed recovery verified | Kubernetes audit + Argo CD status |

**Do not** use forced PDB bypass, Redis data deletion, production credential revocation or uncontrolled namespace deletion. If a failure blocks recovery, stop the exercise and invoke the staging incident procedure.

### Execution and recovery

- **F1–F3:** Follow [Chapter 047](047-argocd-high-availability-scaling-production-resilience.md) sections 9 and 11. For F2 independently check the repo-server Deployment, selector, Pod name, UID, budget and ready endpoints. Use a separately reviewed adaptation of the eviction procedure. A fresh render must reach repo-server. Never reuse the API server selector for F2. Stop on any budget rejection, local storage concern or missing spare capacity. Inspect node schedulability even after a failed drain.
- **F4–F5:** Use the isolated dependency procedures in Chapters 049 and 047 with these tenant-specific names and revisions. Require independent restoration access and a time limit. Verify actual failed and recovered requests, peer health and queue recovery. Cached comparisons cannot establish fault coverage.
- **F6–F7:** Use the identity and rotation checks in Chapters 046 and 049. Test fresh and existing sessions and distinguish expiry from revocation. Restore only approved membership.
- **F8:** Use the isolated ConfigMap exercise in [Chapter 048](048-argocd-security-hardening-auditability-operational-governance.md) section 13 with its own Project, credentials and tracked marker. Keep the two workload Projects restricted to Deployments and Services. A new unmanaged annotation may produce no drift signal.

Record UTC fault, detection, restoration and sustained recovery times, failed requests, error rates and workload impact. No traffic or an observation gap cannot demonstrate zero downtime.

## 12. Phase 8 — Security and compliance validation

Repeat S01–S06 in both directions using distinct test identities. Use permission queries for denied operations and collect actual approved sync evidence from section 10. Never attempt an unauthorized production write. Test S12 with a simulated production promotion in a staging-only pipeline, verifying the approval gate blocks execution before any deployment.

| Test ID | Scenario | Required outcome |
| --- | --- | --- |
| S01 | Team A reads own Application | Allowed |
| S02 | Team A syncs own approved Application | Allowed |
| S03 | Team A reads team B Application | Denied |
| S04 | Team A syncs team B Application | Denied |
| S05 | Team A modifies AppProject policy | Denied |
| S06 | Remote reconciliation identity requests cluster-scoped RBAC creation | Denied |
| S07 | Application references unapproved repository | Rejected by Project/policy |
| S08 | Application targets unapproved namespace | Rejected by Project and Kubernetes controls |
| S09 | Unreviewed wildcard AppProject proposed | CI/admission policy rejects |
| S10 | Direct kubectl drift occurs | Audit actor and drift signal recorded |
| S11 | Test credential rotated | New credential works; old is revoked |
| S12 | Production sync without required approval | Blocked by governance workflow |

Verify Kubernetes authorization and admission independently for S06 and S08. For S07–S09 use disposable negative fixtures and preserve the actual rejection reason. Syntax errors, authentication failures or missing objects do not prove enforcement. Adapt the exact-policy approach in [Chapter 048](048-argocd-security-hardening-auditability-operational-governance.md) to these Projects. A permissive Project can be schema-valid.

## 13. Phase 9 — Observability and SLO design

Measure at least:

- Argo CD API availability and latency.
- Controller reconciliation duration, errors and backlog.
- Repo-server manifest generation latency and error rate.
- Application sync/health status at expected revisions.
- Per-cluster connection health, Kubernetes API throttling and TLS/auth failures.
- Redis availability and failover events.
- Unauthorized access attempts, Project changes and credential rotation events.
- Pod readiness, OOMKills, restarts and node/zone placement.

Suggested **example** objectives, to be approved based on actual business requirements:

| Service indicator | Illustrative objective |
| --- | --- |
| Argo CD API availability | 99.9% monthly |
| Approved staging deployment convergence | 95% within 10 minutes |
| Single API-server pod failure recovery | Within 5 minutes |
| Remote API outage detection | Within 5 minutes |
| Credential-expiry warning | At least 14 days before expiry |

For short-lived credentials monitor refresh failures and remaining renewal margin instead of a fixed 14-day threshold. Define convergence from approved release to the correct applied revision, healthy rollout and successful workload probes. Do not extrapolate monthly availability from a short drill. Define measurement sources, exclusions, burn-rate alerts and escalation paths before adopting them.

## 14. Incident response drill — unauthorized production sync

**Scenario:** A simulated audit alert indicates an Application was synced without the required change approval.

1. Declare a staging security incident and assign incident commander.
2. Identify actor, source IP where available, target Application, Git revision and time.
3. Preserve GitLab MR/commit, Argo CD operation and Kubernetes audit references.
4. Determine whether the change affected a running workload.
5. Contain the affected credential or promotion path using approved controls.
6. Restore the approved workload content and update the pinned Application targetRevision through the platform workflow. Review the diff and reconcile under approval.
7. Verify workload readiness, Git revision, authorization policy and audit forwarding.
8. Document root cause, missed control, owner and deadline.

Do not destroy evidence, disable logging or assume a reverted Git commit automatically rolls back deployed workloads.

## 15. Production runbook — central Argo CD outage

**Trigger:** widespread UI/API failure or reconciliation failures across multiple clusters.

```bash
lab_kube -n argocd get pods -o wide
lab_kube -n argocd get deploy,sts,pdb
lab_kube -n argocd get events --sort-by=.lastTimestamp | tail -40
lab_kube -n argocd top pods
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-server --prefix --since=20m --tail=200
lab_kube -n argocd logs -l app.kubernetes.io/name=argocd-repo-server --prefix --since=20m --tail=200
```

**Triage:** distinguish ingress/API, SSO, Redis, repo-server, controller, Git provider and Kubernetes API faults. Identify whether existing application-serving workloads are impacted.

**Contain:** pause nonessential promotions; preserve healthy workloads and audit data.

**Recover:** restore the failing dependency, capacity or last known-good configuration through the authoritative installation method. If Argo CD manages itself and is unavailable, follow the independently documented bootstrap procedure.

**Validate:** API connectivity, ready replicas, controller backlog, per-cluster status, a separately approved canary sync and expected revision/health. Close only after the agreed monitoring window.

## 16. Troubleshooting — ten capstone failure patterns

| # | Symptom | Diagnostic focus | Remediation |
| --- | --- | --- | --- |
| 1 | UI unavailable, workloads healthy | Ingress/server/SSO | Restore API path without touching apps |
| 2 | All apps Unknown | Controller/API/Redis | Restore control-plane dependency |
| 3 | One cluster disconnected | TLS, network, cloud identity | Restore scoped access |
| 4 | Team A sees team B | Default RBAC/group mapping | Remove broad access and retest |
| 5 | Repo-server OOMKilled | Large renders, plugin resources | Right-size and optimize manifests |
| 6 | Sync blocked | Hooks, admission, Project, RBAC | Identify exact denial/failure |
| 7 | ApplicationSet targets wrong cluster | Generator labels/template | Correct selector before sync |
| 8 | Node drain stalls | PDB and capacity | Add capacity; never force bypass |
| 9 | Credential rotation breaks reconciliation | Secret reference, token expiry | Restore valid scoped identity |
| 10 | Missing incident evidence | Audit collection/retention | Repair forwarding and correlation |

## 17. Rollback and cleanup

Use Git revert or a reviewed prior revision to roll back Application and Project changes. Review prune and ApplicationSet deletion behavior before modifying generators or removing cluster registrations. For a failed Argo CD Helm upgrade, inspect `helm history` and apply only a version-compatible, approved rollback; CRD migrations may not be reversible.

Use this cleanup order.

1. Stop test fault injection and restore network access.
2. Verify working scoped credentials and retire temporary access. Never restore revoked or compromised credentials.
3. Confirm Applications are at intended revisions and Healthy.
4. Decide workload retention first. The lab identities lack deletion rights. Have an authorized owner transfer or retire resources explicitly, verify finalizers and confirm no shared dependencies before removing any lab namespace.
5. Verify no remaining consumers, retire registrations and revoke capstone-only credentials.
6. Archive redacted evidence and remove temporary local rendered manifests.

Never delete shared `argocd` resources or remote production namespaces as part of training cleanup.

## 18. Acceptance evidence template

```text
Capstone ID:
Date/time (UTC):
Environment and cluster IDs (non-sensitive):
Argo CD version/chart version:
Change ticket / approval:
Test ID:
Expected result:
Actual result:
Start time:
Detection time:
Recovery time:
Customer/workload impact:
Git revision / artifact digest:
Evidence link (redacted):
Mode (live staging / simulated / offline):
PASS / FAIL / NOT TESTED / WAIVED:
Waiver owner, expiry, justification and compensating control:
Reviewer:
Follow-up owner and due date:
```

## 19. Scoring and sign-off

| Domain | Weight | Minimum required evidence |
| --- | ---: | --- |
| Tenant isolation and authorization | 25 | S01–S09 and S12, including both tenants |
| High availability and recovery | 20 | F1–F3 measurements |
| Multi-cluster operations | 20 | Scoped access, F4 and F5, both canaries |
| Credential and supply-chain security | 15 | F6–F7 and S11, image and source controls |
| Observability and incident response | 15 | Alerts, F8, S10 and the section 14 drill |
| Documentation and rollback | 5 | Runbooks, evidence and sign-off |
| **Total** | **100** | |

Award up to each domain's weight for demonstrated results. Document each deduction. Count shared evidence once within its domain. Require all eight F records and twelve S records, live rollout and recovery evidence for both tenants, and independent platform and security review.

Apply the decision rules in order.

1. **NOT READY** if any critical control fails, regardless of total. All S tests, both exact-revision deployments, scoped credentials, audit integrity and recovery within mandatory objectives are critical. An unresolved exposure or a failed required drill also blocks approval.
2. **INCOMPLETE** if required results, measurement windows, approval evidence or reviewer signatures are missing. A tabletop result cannot replace a required live exercise. S12 specifically uses a staging simulation. Record an unperformed exercise as NOT TESTED.
3. **NOT READY** if the completed assessment scores below 85/100.
4. **PASS** only when all required conditions are met and the score is at least 85. This certifies the training assessment only.

Waivers apply only to noncritical supporting gaps, never required tests. Require explicit approval, owner, expiry and a compensating control. An expired or incomplete waiver leaves the gap open. No points are granted for waived evidence.

## 20. Final production readiness checklist

- [ ] HA control plane, placement, PDBs and failover verified.
- [ ] Controller and repo-server capacity baselines established.
- [ ] Tenant RBAC and AppProject negative tests pass.
- [ ] Kubernetes RBAC/admission independently enforce isolation.
- [ ] Remote clusters use scoped identities and verified TLS.
- [ ] EKS/AKS/GKE authentication integrations validated where used.
- [ ] ApplicationSet labels and templates are review protected.
- [ ] SSO/MFA and emergency access are tested.
- [ ] GitLab branch protection, CODEOWNERS and approvals enforced.
- [ ] Credential expiry, rotation and revocation tested.
- [ ] Audit logs correlate identity, Git, Argo CD and Kubernetes.
- [ ] Failure injection outcomes recorded with actual recovery timings.
- [ ] Recovery/bootstrap and rollback runbooks exercised.
- [ ] Security and platform reviewers sign off on critical controls.

## 21. Knowledge check

1. Which independent controls prevent a tenant from deploying to another namespace?
2. What happens to running workloads when Argo CD loses connectivity to Git?
3. Why is controller replica count insufficient to prove HA or throughput?
4. How do you verify a rotated cluster credential is both effective and least privileged?
5. What audit records are needed to attribute a direct Kubernetes mutation?
6. Why must ApplicationSet cluster labels be treated as sensitive deployment controls?
7. Which faults should stop the capstone even if the numeric score remains high?
8. How can you restore Argo CD when its own GitOps reconciliation is unavailable?

## 22. References

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Service fields and traffic exposure](https://kubernetes.io/docs/concepts/services-networking/service/)

- [Kubernetes workload creation and RBAC risks](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Argo CD Operator Manual](https://argo-cd.readthedocs.io/en/stable/operator-manual/)
- [Argo CD RBAC](https://argo-cd.readthedocs.io/en/stable/operator-manual/rbac/)
- [Argo CD Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Argo CD High Availability](https://argo-cd.readthedocs.io/en/stable/operator-manual/high_availability/)
- [Argo CD ApplicationSet Cluster Generator](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes Auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/)
- [Kubernetes Pod Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Argo CD sync command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_sync/)
- [Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)

This concludes Part 10.

---

[← Previous · 049](049-argocd-multicluster-access-credential-management-secure-fleet-operations.md) · [GitOps index](../README.md) · [Next · 051 →](../11-environment-promotion-release-governance/051-environment-promotion-architecture-release-governance.md)
