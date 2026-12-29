# Chapter 048 — Argo CD Security Hardening, Auditability and Operational Governance

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 10:** Argo CD Security, Multi-Tenancy and High Availability  
**Chapter:** 048 / 100  
**Audience:** Platform Engineers, SREs, Kubernetes Administrators, Security and Compliance Teams

> **Safety and scope:** Commands are educational and should first be run in a disposable or staging environment. Never export raw Secret values, authentication tokens, kubeconfigs or repository credentials into tickets, terminal transcripts or evidence archives. Review configuration against the exact installed Argo CD and Helm chart versions before applying.

## 1. Learning objectives

After completing this chapter, you will be able to:

1. Map Argo CD's trust boundaries and attack surfaces.
2. Harden authentication, API exposure, AppProjects, repositories, Kubernetes permissions and workloads.
3. Design layered audit trails across GitLab, Argo CD, Kubernetes and identity providers.
4. Rotate repository and cluster credentials without uncontrolled deployment interruption.
5. Detect privilege escalation, unauthorized application changes and risky project configuration.
6. Execute safe security validation labs and incident-response runbooks.
7. Define measurable governance acceptance criteria.

## 2. Enterprise reference architecture

GitLab controls changes to desired state. The identity provider authenticates operators to Argo CD. Argo CD authorizes requests, evaluates Project constraints and renders the approved sources through repo-server. Controllers access the Kubernetes API using destination credentials. Send audit evidence from each system to a separately protected store.

**Trust boundary:** Git approval, Argo CD authorization and Kubernetes authorization are separate controls. A permitted Git change can still be dangerous if a Project accepts untrusted sources, an Application can target sensitive namespaces, or the Argo CD controller has overly broad Kubernetes privileges.

### Threat model

| Threat | Example | Defense |
| --- | --- | --- |
| Credential theft | Leaked repository deploy key or Argo CD token | Short-lived identity, vault-backed secrets, rotation and alerting |
| Privilege escalation | Tenant creates Application targeting another team's namespace | AppProject destinations plus Kubernetes RBAC and admission policy |
| Malicious Git change | Unreviewed privileged manifest | Protected branches, CODEOWNERS, scanning, admission enforcement |
| Untrusted manifest rendering | Malicious config-management plugin | Restricted plugin execution, trusted sources, isolated repo-server |
| Control-plane exposure | Public Argo CD API with weak authentication | Private access, TLS, SSO/MFA, rate limits and network controls |
| Audit gaps | Direct kubectl mutation bypasses Git | Kubernetes audit logs, drift alerts and correlated identity evidence |
| Supply-chain compromise | Mutable image tag or untrusted chart | Digest pinning, provenance, policy and reviewed artifact promotion |

## 3. Baseline inventory and version validation

Use the verified Bash helpers from [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) with jq and confirm both contexts point to the authorized disposable instance. The CLI examples use Argo CD v3.6.7. Review [Chapter 047](047-argocd-high-availability-scaling-production-resilience.md) for the chart version and replica layout. For a Helm-managed instance inspect the rendered `configs.cm` and `configs.rbac` settings in the authoritative release process. Do not apply parallel copies of Helm-owned ConfigMaps.

Sections 5–6 and 10–13 use a separate tenant exercise. The two test Applications are `tenant-dev/tenant-dev-demo` and `tenant-prod/tenant-prod-demo` in the Argo CD namespace. Both are disposable. Keep the existing `demo-platform` Applications and their ownership unchanged. Section 8 is a separate read-only review of that earlier release.

```bash
lab_kube -n argocd get deploy,sts,svc,ingress,pdb
lab_kube -n argocd get sa,role,rolebinding
lab_kube -n argocd get appprojects.argoproj.io,applications.argoproj.io,applicationsets.argoproj.io
lab_kube -n argocd get cm argocd-cm argocd-rbac-cm \
  -o go-template='{{range .items}}{{.metadata.name}}{{"\n"}}{{range $k,$v := .data}}  {{$k}}{{"\n"}}{{end}}{{end}}'
helm --kube-context "$ctx" -n argocd list
lab_argo version
```

Record version, ingress exposure, authentication mode, Project owners, repository credential owners, cluster access scope and audit retention. The command lists configuration keys only. Review actual values in a restricted session. Keep raw logs, manifests, Secret data, tokens and private endpoints out of evidence bundles.

## 4. Authentication and session hardening

Use enterprise OIDC or a supported SSO integration, enforced MFA at the identity provider, controlled group mapping, documented emergency access and regular access reviews.

Target state after testing SSO, a second administrator and independent break-glass access. Keep local recovery available until those tests pass. Review this example offline.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: argocd-cm
  namespace: argocd
  labels:
    app.kubernetes.io/part-of: argocd
data:
  users.anonymous.enabled: "false"
  exec.enabled: "false"
  url: https://argocd.example.internal
  admin.enabled: "false"
  oidc.config: |
    name: EnterpriseOIDC
    issuer: https://idp.example.internal
    clientID: argocd
    clientSecret: $oidc.enterprise.clientSecret
    requestedScopes: ["openid", "profile", "email", "groups"]
```

For direct OIDC register the browser callback `https://argocd.example.internal/auth/callback` and verify the CLI flow separately. The reference resolves to key `oidc.enterprise.clientSecret` in `argocd-secret`. Provision it through approved secret delivery. Verify issuer, audience, MFA and actual group claims, including missing or truncated groups. Test a fresh session and revocation of an existing session. Keep user info private.

```bash
lab_kube -n argocd get cm argocd-cm -o json |
  jq -e '.data["admin.enabled"] == "false" and
         .data["users.anonymous.enabled"] == "false" and
         .data["exec.enabled"] == "false"'
lab_argo account get-user-info
```

The jq test checks explicit post-transition settings only. A missing key requires review of the installed defaults. Confirm effective behavior separately. A local account inventory cannot enumerate all SSO users.

Do not place long-lived API tokens in pipeline variables when a supported short-lived identity or workload federation flow is available. Protect any unavoidable token using a secret manager, minimal permissions, rotation and expiration.

## 5. RBAC least privilege and deny-by-default design

Save `argocd-rbac-cm.yaml` locally. This is an isolated policy fixture for Applications in `argocd`. Do not replace the deployed policy or merge this blindly with earlier grants.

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
  policy.csv: |
    p, role:team-dev, applications, get, tenant-dev/tenant-dev-demo, allow
    p, role:team-dev, applications, sync, tenant-dev/tenant-dev-demo, allow
    g, platform-team-dev, role:team-dev
  scopes: '[groups]'
```

The custom default role has no grants. Default grants cannot be removed by a later subject deny. Within subject evaluation a matching deny wins. The mapped group receives only read and sync on one object. Update, override and ApplicationSet creation remain ungranted. Control revision overrides, Git approvals and the sync workflow separately. A sync grant is powerful even without Application editing rights.

Run these local checks with the trusted v3.6.7 CLI. It initializes a Kubernetes client even for local files. Use the literal dummy credential and loopback server in an isolated shell. Never supply a real token. Require both the expected output and exit status.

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
dev=tenant-dev/tenant-dev-demo
prod=tenant-prod/tenant-prod-demo
for subject in platform-team-dev unmapped-user; do
  expected=No
  if [[ "$subject" == platform-team-dev ]]; then expected=Yes; fi
  for action in get sync; do
    check_access "$expected" "$subject" "$action" applications "$dev"
    check_access No "$subject" "$action" applications "$prod"
    check_access No "$subject" "$action" applications tenant-dev/other
  done
  for action in update delete override; do
    check_access No "$subject" "$action" applications "$dev"
  done
  check_access No "$subject" create applicationsets tenant-dev/test
  check_access No "$subject" update projects tenant-dev
done
```

Expect two allows and 20 denials. Test the mapped group string, not a shortened role name. Check deployed policy fragments, Project roles, overlapping groups and local account collisions independently using [Chapter 046](046-argocd-enterprise-rbac-sso-appproject-security-multitenancy.md).

## 6. AppProject source, destination and resource controls

AppProjects limit allowed sources, destinations and Kubernetes resource kinds. Exclude the Argo CD control-plane namespace from tenant destinations. A project that can deploy there grants administrative access through its Applications. Verify that wildcard destinations cannot reopen that path. Save this dedicated canary Project as `tenant-dev.yaml`. The exercise needs only a non-sensitive ConfigMap in a pre-existing namespace.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: tenant-dev
  namespace: argocd
spec:
  description: Restricted development team project
  sourceRepos:
    - https://gitlab.example.internal/platform/team-dev-gitops.git
  destinations:
    - server: https://kubernetes.default.svc
      namespace: demo-dev
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - group: ""
      kind: ConfigMap
```

No cluster-scoped kinds are allowed. A namespaced allowlist avoids implicitly allowing unrelated objects such as Roles or Jobs. The global group mapping already supplies the operator permissions. Adding a parallel Project role could expand access. Restrict the allowed repository's writers and inspect rendered names and namespaces. A ConfigMap can affect workloads that consume it. Keep the canary unreferenced and its namespace isolated.

Production guardrails include the following measures.

- No wildcard source repositories or destination namespaces for untrusted tenants.
- Separate production Projects, approval workflows and credentials from development.
- Protect `AppProject`, `Application`, `ApplicationSet`, and Argo CD configuration changes with CODEOWNERS and admission controls.
- Audit ApplicationSet generators and template values to prevent unexpected Application creation.
- Restrict cluster-scoped and privileged Kubernetes resources independently using admission policy.
- Prefer dedicated production clusters for high-risk isolation requirements.

## 7. Kubernetes authorization, network and pod security

Review actual binding subjects. Names of bindings need not contain the release name. Inspect cluster-wide bindings only with an authorized reviewer. The following filter covers direct ServiceAccounts and common implicit groups. It cannot identify every external or delegated identity.

```bash
set -eu -o pipefail
lab_kube -n argocd get sa
lab_kube get clusterrolebindings -o json |
  jq -r '.items[] | select(any(.subjects[]?;
    (.kind == "ServiceAccount" and .namespace == "argocd") or
    (.kind == "Group" and (.name == "system:serviceaccounts:argocd" or
      .name == "system:serviceaccounts" or .name == "system:authenticated")))) |
    [.metadata.name,.roleRef.name] | @tsv'
```

Inspect namespace RoleBindings and follow role references to the actual verbs and resources. Use [Chapter 046](046-argocd-enterprise-rbac-sso-appproject-security-multitenancy.md) section 13 to verify destination identity and group impersonation. Test the ability to manage ConfigMaps in the dedicated namespace and absence of unauthorized rights elsewhere. A failed impersonation request is inconclusive. An allowed authorization decision does not guarantee admission.

Map ingress and egress for Git, charts, DNS, Kubernetes API, Redis, identity, telemetry and inter-component traffic before enforcing NetworkPolicy. Verify CNI enforcement and test both permitted and blocked paths. Review non-root execution, capability drops, seccomp, volume permissions and read-only root filesystems against each image and its required writable paths.

## 8. Repository, Helm and plugin supply-chain security

For the existing [Chapter 045](../09-argocd-applications-applicationsets/045-argocd-applications-applicationsets-production-operations-capstone.md) release, use an authorized platform review session, separate from the tenant user. Privately verify both ordered sources, the immutable package digest, values commit, signed image and rendered target resources. Inspect repository credential template prefixes and overlapping matches. Verify trust roots and host keys. Protect plugin definitions and isolate plugin processes, filesystem access, egress and credentials.

```bash
lab_argo app get demo-app-staging --app-namespace argocd -o json |
  jq '{name:.metadata.name,project:.spec.project,
       compared:.status.sync.revisions,applied:.status.operationState.syncResult.revisions,
       operation:.status.operationState.phase,health:.status.health.status}'
```

A comparison can advance without a deployment. Confirm the last successful operation, actual running image and endpoints. Review manifests in an access-controlled environment. Avoid predictable temporary files and raw output in CI logs. Retain only approved redacted evidence.

## 9. Audit architecture and evidence correlation

Argo CD events alone are not a complete audit trail. Combine:

1. **GitLab:** merge requests, approvals, protected-branch events, commit identity, pipeline outcomes.
2. **Argo CD:** application sync history, operations, API/server logs and relevant Kubernetes events.
3. **Kubernetes API:** audit records for writes to Application/AppProject resources and target workloads.
4. **Identity provider:** authentication, MFA, group membership and access changes.
5. **Cloud/platform:** cluster access, secret-manager reads, IAM changes and network access.
6. **SIEM:** correlation, retention, access restrictions and incident evidence.

Minimum audit record:

| Field | Example |
| --- | --- |
| Event time | UTC ISO-8601 |
| Actor | Human/service identity |
| Source | GitLab, Argo CD, Kubernetes, IdP |
| Change reference | MR, commit SHA, release ID |
| Target | Project, Application, namespace, cluster |
| Action/outcome | Sync succeeded, denied access, policy changed |
| Correlation | Request ID, revision, incident/change ticket |
| Evidence | Redacted log location and retention policy |

Follow a release from the approved GitLab MR to the exact source revisions, Argo CD operation initiator and completion time, then the Kubernetes write, object UID and workload outcome. The Kubernetes actor may be the controller. Do not attribute that identity directly to a human. For a direct API write, inspect the API caller and any impersonated identity. Keep system-specific request IDs separate. Correlate UTC timestamps, resource identity, revisions and change references across systems. Flag missing links instead of inferring an actor.

Verify the audit policy or provider configuration actually records the relevant verbs and stages. Kubernetes Metadata level omits request and response bodies. Avoid collecting sensitive bodies to prove a change. Check redaction, forwarding delay, restricted deletion rights and retrieval of a known event. Events and local Application history alone cannot prove complete retention.

**Retention:** define periods with security/compliance stakeholders; do not assume one universal retention period. Ensure logs are shipped off-cluster and access controlled.

## 10. Hands-on lab A — Audit a tenant boundary

Use an isolated instance with the section 6 Project, a separate restricted `tenant-prod` Project and two harmless test Applications. Have a platform reviewer confirm both objects exist and belong to the intended Projects. Use a real test session mapped only to `platform-team-dev`. Check effective groups privately.

```bash
lab_argo account can-i get applications tenant-dev/tenant-dev-demo
lab_argo account can-i sync applications tenant-dev/tenant-dev-demo
lab_argo account can-i get applications tenant-prod/tenant-prod-demo
lab_argo account can-i sync applications tenant-prod/tenant-prod-demo
```

Run each probe independently. Expect yes, yes, no, no. Authentication failures, timeouts and missing objects are inconclusive. A permission query does not attempt a sync or guarantee a denied-sync audit event. Never submit a Production sync for this test.

For a separately authorized read-denial exercise, request the harmless test object through the same low-privilege session. Suppress normal output and review any error privately.

```bash
lab_argo app get tenant-prod-demo --app-namespace argocd >/dev/null
```

Confirm the denial with server-side evidence. A concealed object or a client error alone cannot prove RBAC enforcement. Record the actor, target, outcome, UTC time and audit location. A request refused by Argo CD may never produce a Kubernetes write. If enforcement or telemetry is unverified, mark the corresponding check incomplete.

## 11. Hands-on lab B — Detect unsafe AppProject configuration

Create a deliberately insecure Project **as a local file only**. Do not apply it.

```yaml
# insecure-project.yaml — NEVER APPLY
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: insecure-example
  namespace: argocd
spec:
  sourceRepos: ["*"]
  destinations:
    - server: "*"
      namespace: "*"
  clusterResourceWhitelist:
    - group: "*"
      kind: "*"
```

Save the following as `check-project.py`. This Python 3 and PyYAML check accepts only the exact canary fixture. Protect the validator through independent review. It is intentionally narrower than a general Project policy engine.

```python
from pathlib import Path
import sys
import yaml

class Unique(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError("duplicate key")
        return result

expected = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "AppProject",
    "metadata": {"name": "tenant-dev", "namespace": "argocd"},
    "spec": {
        "description": "Restricted development team project",
        "sourceRepos": ["https://gitlab.example.internal/platform/team-dev-gitops.git"],
        "destinations": [{"server": "https://kubernetes.default.svc", "namespace": "demo-dev"}],
        "clusterResourceWhitelist": [],
        "namespaceResourceWhitelist": [{"group": "", "kind": "ConfigMap"}],
    },
}
if len(sys.argv) != 2:
    raise SystemExit("Supply one Project file")
actual = yaml.load(Path(sys.argv[1]).read_text(encoding="utf-8"), Loader=Unique)
if actual != expected:
    print("Project differs from approved canary", file=sys.stderr)
    raise SystemExit(42)
print("Approved canary fixture")
```

```bash
set -eu
python check-project.py tenant-dev.yaml
rc=0
python check-project.py insecure-project.yaml || rc=$?
[[ "$rc" == 42 ]] || exit 1
```

The positive control must pass. Exit 42 indicates a parsed policy mismatch. A missing file or parser error is a failed test setup. In CI run the validator directly on the proposed Project and block on any nonzero exit. Keep the deliberately unsafe file outside all reconciled paths. Local execution cannot establish CI enforcement.

## 12. Hands-on lab C — Credential rotation tabletop

Use only a dedicated canary credential. Inventory its owner, scope, expiry, consumers and recovery path. Confirm whether the provider supports overlapping credentials. If overlap is unsupported, plan an approved cutover with a tested recovery route. For suspected compromise follow incident containment procedures immediately.

1. Have the owner issue a scoped replacement and deliver it through the approved secret mechanism. Verify the intended Secret reference, propagation and reload without printing values.
2. For a repository credential, trigger one fresh manifest comparison against the dedicated source. Confirm a real fetch using provider audit evidence linked to the replacement identity or key ID. A cache hit or successful repository listing alone is insufficient.
3. For a cluster credential, verify the registered destination and a fresh target API request under the intended identity. Use a separately approved canary reconciliation if write access must be demonstrated. A Git fetch cannot test cluster credentials.
4. After the approved overlap and successful verification, retire the old credential. Verify revocation through provider records and confirm continued canary operation. If the new credential fails, involve the recovery owner. Never restore a compromised credential.
5. Record timestamps, credential identifiers permitted by policy, scope, evidence locations and the next review. Keep secrets out of transcripts.

```bash
lab_argo app get tenant-dev-demo --app-namespace argocd --hard-refresh --timeout 60 -o json |
  jq '{compared:.status.sync.revision,status:.status.sync.status,
       observed:.status.reconciledAt,conditions:[.status.conditions[]?.type]}'
```

This probe assumes the single Git source in section 13. Review the new comparison time and explicit errors. Distinguish a tabletop walkthrough from a live rotation.

## 13. Hands-on lab D — Unauthorized drift and evidence collection

Simulate an out-of-band change in the disposable tenant using an approved Kubernetes test identity. Keep Kubernetes patch permission separate from the Dev Argo CD role. The platform owner must first provision the manual-sync `tenant-dev-demo` Application with one pinned Git source, path `canary`, Project `tenant-dev`, in-cluster destination `demo-dev` and exactly this unconsumed object in Git.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: audit-canary
  namespace: demo-dev
data:
  marker: baseline
```

Confirm the object is not consumed by any workload, the marker is tracked in Git and no comparison customization ignores it. Freeze concurrent changes. Require an independent recovery operator, a time limit and working audit collection. Use the same verified Bash session throughout.

The Application and ConfigMap reads must each return one document. A combined response cannot safely identify the object and resource version to patch.

```bash
set -eu -o pipefail
app=tenant-dev-demo
read -r -p "Approved canary commit: " rev
[[ "$rev" =~ ^[0-9a-f]{40}$ && ! "$rev" =~ ^0{40}$ ]] || exit 1
check_app() {
  lab_argo app get "$app" --app-namespace argocd --refresh --timeout 60 -o json |
    jq -se --arg rev "$rev" --arg state "$1" '
      select(length == 1) | .[0] |
      ((.spec | keys) - ["project","destination","source","sources","syncPolicy","ignoreDifferences"] == []) and
      .metadata.name == "tenant-dev-demo" and .metadata.namespace == "argocd" and
      .metadata.deletionTimestamp == null and (.metadata.finalizers // []) == [] and (.metadata.ownerReferences // []) == [] and
      .operation == null and
      (.status.operationState.phase != "Running" and .status.operationState.phase != "Terminating") and
      .spec.project == "tenant-dev" and (.spec.syncPolicy // {}) == {} and
      (.spec.ignoreDifferences // []) == [] and (.spec.sources // []) == [] and
      .spec.source == {repoURL:"https://gitlab.example.internal/platform/team-dev-gitops.git",
                       path:"canary",targetRevision:$rev} and
      .spec.destination == {server:"https://kubernetes.default.svc",namespace:"demo-dev"} and
      .status.sync.revision == $rev and .status.sync.status == $state and
      ([.status.conditions[]? | select(.type | test("Error$|Warning$"))] | length) == 0 and
      (.status.resources | length) == 1 and
      (.status.resources[0] | (.group // "") == "" and .kind == "ConfigMap" and .name == "audit-canary" and
       .namespace == "demo-dev" and .status == $state)' >/dev/null
}
snapshot() {
  lab_kube -n demo-dev get configmap audit-canary -o json |
    jq -ser --arg val "$1" '
      select(length == 1) | .[0] | select(.data == {marker:$val} and .metadata.deletionTimestamp == null and
       (.binaryData // {}) == {} and .immutable != true and
       (.metadata.uid | type == "string" and length > 0) and
       (.metadata.resourceVersion | type == "string" and length > 0)) |
      [.metadata.uid,.metadata.resourceVersion] | @tsv'
}
check_app Synced
before=$(snapshot baseline)
IFS=$'\t' read -r uid rv <<< "$before"
[[ -n "$uid" && -n "$rv" ]] || exit 1
printf 'Record the original UID %s and resource version %s for recovery.\n' "$uid" "$rv"
```

Only after approval, patch the tracked value. UID and resource version tests stop the write if the object was replaced or changed. A newly added unmanaged annotation might never produce a useful diff.

```bash
read -r -p "Retype audit-canary to run the approved drill: " confirm
[[ "$confirm" == audit-canary ]] || exit 1
check_app Synced
patch=$(jq -cn --arg uid "$uid" --arg rv "$rv" '[
  {op:"test",path:"/metadata/uid",value:$uid},
  {op:"test",path:"/metadata/resourceVersion",value:$rv},
  {op:"test",path:"/data/marker",value:"baseline"},
  {op:"replace",path:"/data/marker",value:"drill"}]')
lab_kube -n demo-dev patch configmap audit-canary --type=json -p "$patch" -o name
```

On a timeout or failed observation, inspect the object and contact the recovery owner immediately. Do not repeat the write. After a fresh comparison, verify the single expected change privately.

```bash
check_app OutOfSync
rc=0
lab_argo app diff "$app" --app-namespace argocd --diff-exit-code 42 || rc=$?
[[ "$rc" == 42 ]] || exit 1
```

The diff must show only the marker change. Exit 42 indicates a difference, not its cause. If the drill misses its deadline or the diff is unexpected, stop the drill and proceed to recovery review even if the shell exited. Have the designated operator verify the exact UID, approved commit and diff, then restore the tracked marker through an approved canary-only manual sync. Never sync unrelated differences. If the session ended, re-establish context and restore the recorded original UID and resource version.

```bash
check_app Synced
after=$(snapshot baseline)
[[ "${after#*$'\t'}" != "$rv" ]] || exit 1
[[ -n "$uid" && "${after%%$'\t'*}" == "$uid" ]] || exit 1
```

Require the direct patch audit record, the Argo CD recovery operation and the resulting controller write. Verify the restored marker and clean comparison. A missing audit event is a separate finding even when recovery succeeds.

## 14. Security monitoring and alerting

| Detection | Signal | Response |
| --- | --- | --- |
| Repeated login failures | IdP and API logs | Check account abuse, SSO outage, clock skew |
| Unexpected RBAC change | GitLab diff plus Kubernetes audit | Freeze promotion, validate approval, revert if unauthorized |
| Wildcard AppProject introduced | CI policy and cluster admission | Block change, inspect other Projects |
| Unapproved production sync | Argo CD operation + MR linkage | Preserve evidence, evaluate workload impact |
| Repository credentials rejected | Repo-server errors and secret-manager audit | Validate rotation and access scope |
| Application source changes | Git review and Application resource audit | Confirm authorized repository/revision |
| Drift after direct kubectl write | Kubernetes audit + Argo CD OutOfSync | Identify actor and restore desired state |

Tune alert thresholds using baseline activity; distinguish failed access attempts from confirmed compromise. Route high-confidence production policy changes to security on-call.

## 15. Troubleshooting matrix — ten security scenarios

| # | Symptom | Investigation | Safe response |
| --- | --- | --- | --- |
| 1 | SSO login denied | IdP claims, redirect URI, time skew | Repair group mapping/IdP configuration |
| 2 | User sees other tenant apps | Default RBAC, group claims, Project roles | Remove broad access, retest negative cases |
| 3 | User can sync but not view app | Action-specific RBAC rules | Align approved get/sync policy |
| 4 | Production Application created from dev repo | AppProject source/destination and ApplicationSet | Restrict sources and review generators |
| 5 | Unauthorized cluster-scoped object | Controller RBAC, Project whitelist, admission | Block kind, investigate actor |
| 6 | Repository authentication fails after rotation | Credential reference, scope, expiry | Restore valid credential using secret manager |
| 7 | Missing sync audit evidence | Argo CD logs, retention, cluster audit | Repair forwarding and correlation |
| 8 | Direct kubectl change not attributed | API audit policy and identity propagation | Enable suitable audit records, investigate access |
| 9 | Repo-server plugin accesses sensitive resources | Plugin permissions and mounted secrets | Isolate plugin and rotate exposed credentials |
| 10 | Emergency admin access unavailable | SSO outage, break-glass custody | Follow approved emergency-access procedure |

## 16. Production runbook — suspected unauthorized GitOps deployment

**Trigger:** unapproved production sync, unknown actor, suspicious Application/AppProject mutation, or a policy bypass alert.

**First 15 minutes**

```bash
lab_kube -n argocd get applications.argoproj.io,appprojects.argoproj.io,applicationsets.argoproj.io
read -r -p "Affected Application in argocd: " affected
[[ "$affected" =~ ^[a-z0-9][a-z0-9.-]*$ ]] || exit 1
lab_argo app get "$affected" --app-namespace argocd -o json |
  jq '{name:.metadata.name,project:.spec.project,compared:.status.sync,
       phase:.status.operationState.phase}' |
  jq '{name,project,phase,revisions:(.compared.revisions // [.compared.revision])}'
lab_argo app history "$affected" --app-namespace argocd
```

1. Declare the incident and notify the security/platform incident commander.
2. Preserve GitLab MR, commit, pipeline, Argo CD and Kubernetes audit references.
3. Determine whether customer-serving workloads changed and assess immediate impact.
4. Suspend **only the affected promotion path** using the approved workflow; avoid globally disabling reconciliation without an impact assessment.
5. Revoke confirmed compromised credentials through the identity/secret-management owners.
6. Restore a reviewed known-good Git revision and reconcile using the approved deployment mechanism.
7. Validate the deployed image digest, manifest state, access controls and workload health.
8. Document root cause, detection gap, remediation owner and follow-up deadline.

**Do not:** delete audit logs, rotate all secrets indiscriminately, expose token values, or assume that Git history alone proves the deployed state.

## 17. Rollback, cleanup and recovery

For a failed RBAC or SSO change, prefer reverting the reviewed Git commit or Helm values change. Maintain a tested, narrowly scoped break-glass method outside the normal SSO dependency and audit every use. If an AppProject policy change breaks legitimate reconciliation, restore the previous approved policy rather than temporarily enabling `*` sources or destinations.

For lab cleanup verify section 13 recovery first, remove temporary grants through the owning process and confirm that monitoring and credential references are back at their approved settings. Retain redacted evidence under the incident policy. Do not automatically delete the shared namespace, Argo CD installation or production Application resources as part of lab cleanup.

## 18. Production acceptance criteria

- [ ] SSO/MFA, group mapping and break-glass access tested.
- [ ] Default Argo CD RBAC does not disclose cross-tenant applications.
- [ ] Tenant allow/deny authorization tests are automated.
- [ ] AppProjects restrict Git sources, destinations and cluster resources.
- [ ] Kubernetes RBAC and admission policies enforce independent boundaries.
- [ ] GitLab protected branches, CODEOWNERS and approvals protect configuration.
- [ ] Repository and cluster credentials have documented owners and rotation paths.
- [ ] Secret values are excluded from audit evidence and logs.
- [ ] Argo CD, Kubernetes, GitLab and IdP audit records are correlated.
- [ ] Audit retention, integrity and SIEM forwarding are tested.
- [ ] Unauthorized drift and policy changes trigger actionable alerts.
- [ ] Incident response, rollback and credential recovery are rehearsed.
- [ ] Security sign-off and change ticket evidence are recorded.

Record each control as PASS, FAIL or NOT TESTED with an owner, UTC time and redacted evidence reference. A simulated check cannot certify a deployed control.

## 19. Knowledge check

1. Why does an AppProject restriction not replace Kubernetes RBAC?
2. Why can `policy.default: role:readonly` be risky for tenant isolation?
3. Which audit sources are needed to attribute a direct Kubernetes write?
4. What is the correct order for rotating a repository credential?
5. How would you distinguish an IdP outage from an RBAC denial?
6. Why must a break-glass procedure work independently of the usual SSO path?
7. Which CI and admission controls help block a wildcard AppProject?
8. Why is a Git commit SHA insufficient as the sole evidence of production deployment?

## 20. References

- [jq input streams, slurp and exit status](https://jqlang.org/manual/)

- [Argo CD RBAC](https://argo-cd.readthedocs.io/en/stable/operator-manual/rbac/)
- [Argo CD declarative setup and project privileges](https://argo-cd.readthedocs.io/en/stable/operator-manual/declarative-setup/)
- [Argo CD Projects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [Argo CD Security Considerations](https://argo-cd.readthedocs.io/en/stable/operator-manual/security/)
- [Argo CD User Management](https://argo-cd.readthedocs.io/en/stable/operator-manual/user-management/)
- [Kubernetes Auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/)
- [Kubernetes RBAC](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Argo CD diff command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_app_diff/)
- [Diff customization](https://argo-cd.readthedocs.io/en/stable/user-guide/diffing/)
- [Private repository credentials](https://argo-cd.readthedocs.io/en/stable/user-guide/private-repositories/)

---

[← Previous · 047](047-argocd-high-availability-scaling-production-resilience.md) · [GitOps index](../README.md) · [Next · 049 →](049-argocd-multicluster-access-credential-management-secure-fleet-operations.md)
