# Chapter 046 — Argo CD Enterprise RBAC, SSO, AppProject Security and Multi-Tenancy

**Part 10 — Argo CD Security, Multi-Tenancy and High Availability** | **Chapter 046 of 100**  
**Audience:** SREs, platform administrators, security engineers and Kubernetes operators  
**Prerequisites:** Chapters 036–045; working Argo CD installation, GitLab governance and approved Kubernetes access  
**Reference:** One Kubernetes cluster; `argocd` control plane; `demo-dev`, `demo-test`, `demo-staging`, `demo-prod` workload namespaces.

> **Safety:** Perform security configuration changes only in a disposable cluster or through an approved change window with a tested break-glass path. A malformed RBAC policy or SSO connector can lock out administrators; an overly broad role can expose production. Never paste passwords, client secrets, tokens or full Secret YAML into Git, logs or evidence.

## 1. Learning objectives

You will learn to:

1. Separate Argo CD RBAC, AppProject boundaries, Kubernetes RBAC and cloud IAM.
2. Integrate enterprise OIDC/SSO with group claims and least-privilege roles.
3. Separate observer, environment operator and privileged administrator duties.
4. Limit access to specific Applications, Projects and environments.
5. Design Project source/destination/resource restrictions.
6. Evaluate multi-tenancy threats in a shared Kubernetes cluster.
7. Test allowed and denied actions before production rollout.
8. Secure GitLab repository access and application secrets.
9. Troubleshoot SSO group mapping, token claims and permission denials.
10. Recover safely from lockout or authorization drift.

## 2. Enterprise identity and authorization architecture

```text
Enterprise Identity Provider (OIDC / SAML via supported broker)
             |
        SSO login + MFA
             |
       Argo CD API server
             |
      Argo CD RBAC (Casbin)
             |
         AppProject policy
             |
       Argo CD controllers
             |
       Kubernetes API RBAC
             |
         ONE cluster
  demo-dev | demo-test | demo-staging | demo-prod
             |
      Admission / NetworkPolicy / Quotas
```

**Critical distinction:** Argo CD RBAC controls what a user can do through Argo CD. AppProjects constrain application sources, destinations and resource kinds. Kubernetes RBAC governs the privileges of Argo CD's Kubernetes identities. Cloud IAM/workload identity and admission controls enforce additional boundaries. None is a substitute for the others.

## 3. Shared-cluster multi-tenancy threat model

Four namespaces provide organizational boundaries, **not hard isolation**. Shared cluster control plane, nodes, CNI, DNS, storage, admission and controllers remain common failure/security domains.

| Threat | Example | Control |
| --- | --- | --- |
| Unauthorized prod sync | Dev operator deploys to `demo-prod` | Argo CD RBAC, approval gates |
| Cross-namespace deployment | App destination changed | AppProject + Kubernetes RBAC |
| Malicious manifest | Privileged Pod/hostPath | Admission and Pod Security |
| Repo compromise | Unauthorized GitOps change | GitLab protected branches, CODEOWNERS |
| Credential theft | Repo/registry token exposed | Scoped secrets, rotation, auditing |
| Project escape | Application selects broad Project | Project creation/update restrictions |
| Shared resource collision | Two Applications own one object | Ownership checks, shared-resource detection |
| Noisy neighbor | Workload exhausts nodes/API | Quotas, PriorityClasses, capacity |
| Lateral movement | Pod reaches another namespace | NetworkPolicy, identity, egress control |
| Control-plane outage | Repo-server/controller unavailable | HA, backups, monitoring |

For high-assurance production isolation, consider separate clusters/accounts even if this tutorial intentionally uses one cluster.

## 4. Role and permission design

Use one test identity per row. These are the entire intended Application grants for this exercise.

| Group | Read | Sync |
| --- | --- | --- |
| `platform-demo-observers` | All four demo Applications | None |
| `platform-demo-dev-operators` | Dev | Dev |
| `platform-demo-test-operators` | Test | Test |
| `platform-demo-release-operators` | Staging | Staging |
| Unmapped user | None | None |

No listed identity can sync Production, edit Applications or manage the platform. Keep privileged administration and emergency recovery separate. The platform owner must preserve a tested recovery route. This policy replaces the earlier training example for offline testing. Combining it with [Chapter 037](../08-argocd-fundamentals-installation/037-argocd-installation-namespaces-rbac-initial-configuration.md)'s production grant would change the expected results.

Sync permission alone does not enforce a change approval, select a safe revision or constrain the destination namespace. Review who can alter Git, the parent template and child specs. Protect explicit revision syncs using the installed version's override controls and an authorized workflow. Never grant extra permissions simply to make a lab pass.

## 5. Understand Argo CD RBAC policy format

Argo CD uses policy rules resembling:

```text
p, role:observer, applications, get, demo-platform/demo-app-dev, allow
g, platform-observers, role:observer
```

- `p` defines a permission: subject, resource, action, object, effect.
- `g` maps a subject/group to a role.
- For Applications in `argocd`, use `<project>/<application>`. With Applications in any namespace, review the additional Application namespace segment. This is distinct from the destination namespace.
- In glob mode, `/` does not bound a wildcard. Prefer exact objects. A matching deny takes precedence during subject evaluation, but cannot remove access already granted by the default role.
- ApplicationSets, repositories, clusters and projects have their own resource/action categories.

Verify the installed Argo CD version's RBAC syntax, glob matching and available actions before applying policies. Never assume Kubernetes namespace names are the Argo CD RBAC object identifier.

## 6. Example least-privilege RBAC

Save as `argocd-rbac-cm.yaml` for offline testing. Never replace an installed ConfigMap with this stand-alone example. Inspect all policy fragments, local accounts, Project roles and actual IdP group values before merging a reviewed change.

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
    p, role:demo-observer, applications, get, demo-platform/demo-app-dev, allow
    p, role:demo-observer, applications, get, demo-platform/demo-app-test, allow
    p, role:demo-observer, applications, get, demo-platform/demo-app-staging, allow
    p, role:demo-observer, applications, get, demo-platform/demo-app-prod, allow
    p, role:demo-dev, applications, get, demo-platform/demo-app-dev, allow
    p, role:demo-dev, applications, sync, demo-platform/demo-app-dev, allow
    p, role:demo-test, applications, get, demo-platform/demo-app-test, allow
    p, role:demo-test, applications, sync, demo-platform/demo-app-test, allow
    p, role:demo-staging, applications, get, demo-platform/demo-app-staging, allow
    p, role:demo-staging, applications, sync, demo-platform/demo-app-staging, allow
    g, platform-demo-observers, role:demo-observer
    g, platform-demo-dev-operators, role:demo-dev
    g, platform-demo-test-operators, role:demo-test
    g, platform-demo-release-operators, role:demo-staging
```

The custom default role has no grants. The built-in `role:readonly` would expose resources outside this Project. Check anonymous access is disabled. A user in multiple groups can inherit grants from each. Check for collisions between usernames, group names and other subject claims. Avoid granting ApplicationSet creation to these groups because it can indirectly create Applications. Review access to logs, terminal sessions, overrides, repository credentials and Kubernetes API writes separately.

## 7. RBAC testing before rollout

Run in Bash with the trusted Argo CD v3.6.7 CLI. This version initializes a Kubernetes client even with a local file. Use an isolated shell, a loopback address, an empty kubeconfig and the literal dummy token below. The helper checks both output and return code so errors cannot masquerade as permission denials.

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
for subject in platform-demo-observers platform-demo-dev-operators \
               platform-demo-test-operators platform-demo-release-operators unmapped-user; do
  for env in dev test staging prod; do
    read_ok=No
    sync_ok=No
    case "$subject:$env" in
      platform-demo-observers:*) read_ok=Yes ;;
      platform-demo-dev-operators:dev|platform-demo-test-operators:test|platform-demo-release-operators:staging)
        read_ok=Yes
        sync_ok=Yes ;;
    esac
    check_access "$read_ok" "$subject" get applications "demo-platform/demo-app-$env"
    check_access "$sync_ok" "$subject" sync applications "demo-platform/demo-app-$env"
    for action in update delete override; do
      check_access No "$subject" "$action" applications "demo-platform/demo-app-$env"
    done
  done
  check_access No "$subject" get applications other/demo-app-dev
  check_access No "$subject" sync applications other/demo-app-dev
  check_access No "$subject" get applications demo-platform/demo-app-extra
  check_access No "$subject" create applicationsets demo-platform/demo-multisource
  check_access No "$subject" update projects demo-platform
  check_access No "$subject" create applications demo-platform/demo-app-prod
  check_access No "$subject" create repositories demo-platform/other
  check_access No "$subject" create exec demo-platform/demo-app-dev
  check_access No "$subject" get logs demo-platform/demo-app-prod
done
```

Expect 145 decisions, including 10 allows and 135 denials. Test update, delete and override for every environment, including the Applications each operator can sync. These are individual subject checks against a local file. They cannot establish SSO membership, session revocation or the deployed policy.

For live checks use [Chapter 038](../08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md) helpers in a verified session. Sign in separately as each approved non-admin test user. Repeat the matrix with `lab_argo account can-i` and capture redacted decisions. For the Dev group alone expect yes, yes, no and no in order.

```bash
lab_argo account can-i get applications demo-platform/demo-app-dev
lab_argo account can-i sync applications demo-platform/demo-app-dev
lab_argo account can-i sync applications demo-platform/demo-app-prod
lab_argo account can-i get applications other/demo-app-dev
```

Run each probe independently. Distinguish an explicit denial from an authentication, transport or command failure. Test overlapping groups and a user missing the group claim. Verify the production operator and emergency path separately. No deployment is necessary to query access.

## 8. SSO/OIDC integration design

Use the organization's approved OIDC identity provider (for example, Microsoft Entra ID, Okta or another enterprise IdP).

Required design decisions:

1. HTTPS Argo CD external URL and redirect URI.
2. OIDC issuer, client ID and approved scopes.
3. Client secret managed outside Git (if confidential client).
4. Group claim mapping and group overage behavior.
5. MFA/conditional access enforcement at IdP.
6. Token expiration, refresh and session lifetime.
7. Account disablement/revocation propagation.
8. Emergency access and recovery ownership.
9. Certificate rotation and IdP outage response.
10. Audit trail linking Argo CD actions to user identity.

**Do not copy a generic OIDC client secret into `argocd-cm`.** Use Argo CD-supported secret references and a tested external secret delivery mechanism.

## 9. SSO configuration illustration

An OIDC configuration shape in `argocd-cm`:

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
  url: https://argocd.example.com
  oidc.config: |
    name: EnterpriseSSO
    issuer: https://idp.example.com/oauth2/default
    clientID: demo-argocd-client
    clientSecret: $oidc.enterprise.clientSecret
    requestedScopes:
      - openid
      - profile
      - email
      - groups
```

For this direct OIDC browser flow, register `https://argocd.example.com/auth/callback`. A broker such as Dex has its own upstream callback. Review the CLI client and redirect separately. The `$oidc.enterprise.clientSecret` reference resolves to the key `oidc.enterprise.clientSecret` in `argocd-secret`. Provision it through the approved secret manager. Never replace the whole ConfigMap or Secret with a fragment.

Request `groups` only when supported. Confirm the actual claim name, values, case, issuer and audience in a private test session. Some providers return group IDs or omit groups on overage. Requesting a scope cannot guarantee a claim. Test a fresh login, a removed membership and an existing session after revocation. Retain only redacted results. Verify MFA at the IdP and test rollback with an independent administrator before changing login settings.

## 10. Lab A — Security inventory (read-only)

In the verified Kubernetes context, inspect resource names and configuration keys. Keep output private. Even a ConfigMap can contain sensitive configuration.

```bash
lab_kube get pods,deployments,statefulsets -n argocd
lab_kube get configmap argocd-rbac-cm argocd-cm -n argocd \
  -o go-template='{{range .items}}{{.metadata.name}}{{"\n"}}{{range $key, $value := .data}}  {{$key}}{{"\n"}}{{end}}{{end}}'
lab_kube get appprojects.argoproj.io,applications.argoproj.io -n argocd
lab_kube get serviceaccounts,roles,rolebindings -n argocd
lab_kube auth can-i get applications.argoproj.io -n argocd
```

The last query evaluates the current Kubernetes caller. Review the effective policy and OIDC settings through the restricted configuration process, including any additional `policy.*.csv` keys. Listing keys alone cannot establish permissions.

## 11. Lab B — AppProject isolation

Save the platform-owned [Chapter 045](../09-argocd-applications-applicationsets/045-argocd-applications-applicationsets-production-operations-capstone.md) baseline as `demo-platform.yaml`. Keep only the chart and values repositories for the multi-source lab. The older Git-hosted chart is a different exercise.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: demo-platform
  namespace: argocd
spec:
  sourceRepos:
    - https://charts.example.com
    - https://gitlab.example.com/platform/demo-gitops-values.git
  destinations:
    - server: https://kubernetes.default.svc
      namespace: demo-dev
    - server: https://kubernetes.default.svc
      namespace: demo-test
    - server: https://kubernetes.default.svc
      namespace: demo-staging
    - server: https://kubernetes.default.svc
      namespace: demo-prod
  clusterResourceWhitelist: []
  namespaceResourceWhitelist:
    - {group: "", kind: Service}
    - {group: "", kind: ServiceAccount}
    - {group: "", kind: ConfigMap}
    - {group: apps, kind: Deployment}
    - {group: autoscaling, kind: HorizontalPodAutoscaler}
    - {group: policy, kind: PodDisruptionBudget}
```

A shared Project accepts all four destinations. A Dev Application retargeted to `demo-prod` can still match both the Project and the Dev operator's Application name. Protect the source-to-namespace mapping, generated manifests and parent definition. A permitted Deployment can itself run powerful code. Restrict service accounts, Pod privileges, secret access and egress independently.

For stronger separation use one Project per trust domain with its own exact destinations. Change the parent, RBAC object names, ownership checks and release procedures together. Revalidate every affected operator before migration. Avoid granting access to the Argo CD control namespace.

## 12. Lab C — Validate the Project boundary

Run this Python 3 and PyYAML fixture offline. It checks the literal lab lists and illustrates an allowed namespace mismatch. It does not implement Argo CD matching, Project inheritance, admission or live authorization.

```python
from pathlib import Path
import yaml

def require(ok, why):
    if not ok:
        raise SystemExit(why)

class Unique(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError("duplicate mapping key")
        return result

doc = yaml.load(Path("demo-platform.yaml").read_text(encoding="utf-8"), Loader=Unique)
require(set(doc) == {"apiVersion", "kind", "metadata", "spec"}, "Unexpected Project field")
require(doc["kind"] == "AppProject" and doc["apiVersion"] == "argoproj.io/v1alpha1"
        and doc["metadata"] == dict(name="demo-platform", namespace="argocd"), "Identity")
spec = doc["spec"]
server = "https://kubernetes.default.svc"
envs = ["dev", "test", "staging", "prod"]
destinations = [dict(server=server, namespace="demo-" + e) for e in envs]
sources = ["https://charts.example.com",
           "https://gitlab.example.com/platform/demo-gitops-values.git"]
kinds = [("", "Service"), ("", "ServiceAccount"), ("", "ConfigMap"),
         ("apps", "Deployment"), ("autoscaling", "HorizontalPodAutoscaler"),
         ("policy", "PodDisruptionBudget")]
require(spec == dict(sourceRepos=sources, destinations=destinations,
                     clusterResourceWhitelist=[],
                     namespaceResourceWhitelist=[dict(group=g, kind=k) for g, k in kinds]),
        "Project differs from reviewed fixture")
require(dict(server=server, namespace="demo-outside") not in spec["destinations"],
        "Outside destination")
require(dict(server=server, namespace="demo-prod") in spec["destinations"],
        "This shared Project includes Prod")
print("PASS: exact Project fixture only")
```

A Kubernetes dry run can check the CRD and admission without running the Argo CD controller. For live verification use a separately approved disposable instance and a dedicated test Application with manual sync and no pending operation. Have the platform owner compare a known-good control with one change at a time, such as an unlisted `demo-outside` destination or an unapproved test source. Require an explicit Project denial in the API response or Application conditions. A missing namespace, transport error or missing permission to create the test object is inconclusive. Do not sync or modify the generated children. Record the sanitized reason and restore the test fixture.

## 13. Lab D — Validate Kubernetes RBAC independently

Identify the credential used for the actual destination. A controller Pod's ServiceAccount can differ from the identity in a registered cluster or an impersonated sync identity. Inspect the workload first.

```bash
lab_kube get deployments,statefulsets -n argocd \
  -o custom-columns='NAME:.metadata.name,SERVICEACCOUNT:.spec.template.spec.serviceAccountName'
```

Only for a confirmed local ServiceAccount in `argocd`, with authorized user and group impersonation, run the following in the destination context. Include the normal service account groups so group-based grants are considered.

```bash
read -r -p "Verified controller ServiceAccount name: " sa
[[ -n "$sa" ]] || exit 1
identity=(--as="system:serviceaccount:argocd:$sa"
          --as-group=system:serviceaccounts --as-group=system:serviceaccounts:argocd
          --as-group=system:authenticated)
lab_kube auth can-i create deployments.apps -n demo-dev "${identity[@]}"
```

Run the out-of-scope query separately. It requests an authorization decision without creating a workload.

```bash
lab_kube auth can-i create deployments.apps -n demo-outside "${identity[@]}"
```

Expect Dev access only if the controller provisions Deployments there. An explicit outside `yes` exposes broader Kubernetes permission than the Project permits. Review ClusterRoleBindings and scope with the platform owner. An explicit `no` covers only this verb, resource, identity and namespace. A forbidden impersonation request, missing group permission or network error leaves access unverified. Repeat for the required verbs and kinds. An allowed decision does not imply admission success.

## 14. GitLab and repository authorization

Use GitLab protected branches, CODEOWNERS, required MR approvals and CI validation for:

- Application/AppProject/ApplicationSet definitions.
- Production Helm values.
- Chart source changes and version updates.
- Container image digest promotion.
- RBAC policy and SSO configuration.
- Cluster registration and destination changes.

Argo CD repository credentials should be read-only and scoped to approved repositories. Avoid giving Argo CD a GitLab write token or the GitLab runner a broad production kubeconfig.

## 15. Secrets and workload identity

Secrets must not be committed to GitOps values or ApplicationSet generator files. Use approved external secret management, such as AWS Secrets Manager, Azure Key Vault or Google Secret Manager, with cloud workload identity and narrowly scoped policies.

Workload identity grants cloud API access to Pods; it does **not** replace Argo CD user RBAC, AppProject restrictions or Kubernetes admission controls.

## 16. Multi-tenancy architecture choices

| Model | Advantages | Limitations |
| --- | --- | --- |
| One Argo CD, one shared Project | Simple | Weak environment isolation |
| One Argo CD, Project per environment | Better source/destination separation | Shared controller blast radius |
| One Argo CD, Project per tenant/team | Delegated governance | Complex RBAC and cluster privileges |
| Separate Argo CD installations | Stronger management separation | More operational overhead |
| Separate Kubernetes clusters | Stronger runtime isolation | More infrastructure and cost |

For the tutorial's one-cluster topology, favor Project-per-environment and GitLab approval gates for production. Strongly regulated workloads may require independent clusters despite the training architecture.

## 17. Incident: Developer can sync Production

**Scenario:** A developer unexpectedly receives permission to synchronize `demo-app-prod`.

1. Pause unapproved releases, notify the security owner and confirm identity, SSO groups and current role mappings.
2. Capture sanitized `argocd-rbac-cm` and AppProject policy.
3. Check whether the permission comes from `policy.default`, group membership or wildcard grants.
4. Review Argo CD operations, applied revisions and Kubernetes audit records for actual changes. Check for direct API access and altered Application destinations.
5. Revoke excess grants through an approved change. Follow the session revocation procedure and verify existing and new sessions.
6. Test allowed Dev sync and denied Production sync with real test identities.
7. Check GitLab protected branch approvals and audit logs for unauthorized changes.
8. Record impact, detection, remediation and preventive RBAC tests.

Do not remove all administrator access before validating the break-glass path.

## 18. Incident: SSO login outage

**Scenario:** IdP certificate rotation or OIDC issuer changes prevent login.

1. Confirm Argo CD server and Kubernetes health separately.
2. Review SSO redirect URI, issuer, TLS chain, client configuration and group claims.
3. Inspect sanitized Argo CD server logs and IdP audit events.
4. Use only the documented, audited break-glass procedure if necessary.
5. Restore approved SSO configuration through change control.
6. Validate login, group mapping, MFA and permission tests.
7. Rotate any exposed credentials and close temporary access.
8. Record outage duration and add certificate/issuer expiry alerts.

Existing workloads may continue serving even if the Argo CD UI/SSO login is unavailable.

## 19. Troubleshooting matrix

| Symptom | Likely cause | First checks |
| --- | --- | --- |
| SSO login loop | Redirect URI or cookie/TLS mismatch | Argo CD URL, IdP redirect |
| User has no access | Missing group claim or role mapping | Token claims, `policy.csv` |
| User has too much access | Broad default role or wildcard | `policy.default`, inherited groups |
| Sync denied | Argo CD RBAC | Application object scope |
| Project destination denied | AppProject destination rules | `destinations` |
| Kubernetes forbidden | Controller ServiceAccount RBAC | RoleBindings/ClusterRoleBindings |
| Repo authentication fails | Scoped token expired | Repo credentials, GitLab logs |
| Privileged Pod blocked | Admission/Pod Security | Admission events |
| User can read another tenant’s Applications | Overbroad Project/default role | Project split and read permissions |
| Emergency access unavailable | Untested break-glass | Recovery owner and secret delivery |

## 20. Failure-injection and policy testing

Use an approved disposable environment and dedicated test identities:

| Test | Expected result | Recovery |
| --- | --- | --- |
| Observer checks Dev sync | Denied | Investigate unexpected grant |
| Dev operator checks Dev sync | RBAC allows, separate approval required | Validate audit event |
| Dev operator checks Prod sync | Denied | Correct role if not |
| Application targets `demo-outside` | AppProject denies | Restore approved namespace |
| Application uses unapproved repo | AppProject denies | Restore source |
| Unauthorized Role in chart | Project rejects resource during processing | Remove forbidden object |
| Missing IdP group claim (tabletop) | User lacks intended role | Fix IdP mapping |
| SSO outage (tabletop) | Break-glass recovery documented | Restore identity path |

Do not intentionally break the shared IdP or production SSO integration. Record whether each test was live or simulated.

## 21. Monitoring and audit

Track:

- SSO login failure rates and token/CA expiration.
- Argo CD RBAC denied actions and privileged role changes.
- AppProject source/destination denials.
- Application sync operations and initiator identity.
- GitLab MR approvals and protected branch modifications.
- Repository token rotation and authentication errors.
- Kubernetes RBAC denials and admission rejections.
- Cross-namespace network policy violations where telemetry exists.
- Argo CD API availability and controller reconciliation health.
- Production SLOs following authorized sync.

Retain audit evidence according to organizational policy and redact sensitive tokens.

## 22. EKS, AKS and GKE considerations

The Argo CD authorization model is the same across clouds, but identity and admission differ:

| Control | EKS | AKS | GKE |
| --- | --- | --- | --- |
| Workload identity | EKS Pod Identity / IRSA | Entra Workload ID | Workload Identity Federation |
| Enterprise SSO | Approved OIDC IdP | Often Entra ID | Approved OIDC IdP |
| Secrets | AWS Secrets Manager | Azure Key Vault | Secret Manager |
| Network | VPC/CNI/NetworkPolicy | VNet/CNI/NetworkPolicy | VPC/CNI/NetworkPolicy |
| Cluster access | IAM + Kubernetes RBAC | Entra + Kubernetes RBAC | IAM + Kubernetes RBAC |

Do not confuse cloud IAM privileges with Argo CD RBAC. This chapter retains the one-cluster/four-namespace reference model on each provider.

## 23. Operational readiness checklist

- [ ] Argo CD RBAC, AppProjects and Kubernetes RBAC distinguished.
- [ ] SSO/OIDC issuer, redirect URI and MFA reviewed.
- [ ] Group claims mapped to least-privilege roles.
- [ ] Default role exposure assessed.
- [ ] Dev/Test/Staging/Prod sync permissions explicitly tested.
- [ ] Project-per-environment option evaluated.
- [ ] Repository source and destination allowlists enforced.
- [ ] No plaintext secrets in Git or evidence.
- [ ] GitLab protected branch and CODEOWNERS governance verified.
- [ ] Break-glass access tested under change control.
- [ ] Unauthorized destination and repo tests denied.
- [ ] Monitoring, audit and escalation owners documented.
- [ ] Multi-tenant blast radius and shared-cluster limits acknowledged.

## 24. Evidence worksheet

```text
CHAPTER 046 — ENTERPRISE RBAC, SSO AND MULTI-TENANCY
Date:
Operator/reviewer:
Cluster/context:
Argo CD version:
SSO provider and issuer (sanitized):
MFA policy:
Redirect URI:
Group claim mapping:
Default RBAC role:
Role matrix and CLI version:
Offline checks versus authenticated results:
Session revocation and group overage evidence:
Dev sync allow test:
Prod sync deny test:
AppProject source/destination test:
Kubernetes controller RBAC review:
GitLab CODEOWNERS/approval policy:
Repository credential scope:
External secret mechanism:
Break-glass test reference:
SSO outage tabletop:
Audit log location:
Open risks:
Decision: PASS / NOT READY / NOT TESTED
```

## 25. Knowledge checks

1. How do Argo CD RBAC, AppProjects and Kubernetes RBAC differ?
2. Why is a shared Project across all four environments insufficient for strong separation?
3. Why can `policy.default: role:readonly` expose more than expected?
4. What happens when OIDC group claims are missing?
5. Why must Production sync permission be combined with GitLab approval gates?
6. What is the difference between cloud workload identity and Argo CD SSO?
7. Why is a tested break-glass path essential before SSO changes?
8. What threats remain when environments are separated only by namespaces?
9. How would you investigate a developer unexpectedly gaining Production sync access?
10. What evidence demonstrates least-privilege access in practice?

## 26. Completion

**Pass:** You can define least-privilege roles, validate SSO/group mapping, constrain sources and destinations, test allowed/denied operations and recover safely from authorization or login failures.

Mark live checks NOT TESTED until verified with real test identities. Offline policy results alone cannot establish tenant isolation.

## Official references

- [Argo CD RBAC](https://argo-cd.readthedocs.io/en/stable/operator-manual/rbac/)
- [OIDC and user management](https://argo-cd.readthedocs.io/en/stable/operator-manual/user-management/)
- [AppProjects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/)
- [ApplicationSet security](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Security/)
- [Argo CD configuration](https://argo-cd.readthedocs.io/en/stable/operator-manual/argocd-cm-yaml/)
- [Offline RBAC command](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_admin_settings_rbac_can/)
- [Kubernetes authorization](https://kubernetes.io/docs/reference/access-authn-authz/authorization/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Kubernetes service accounts](https://kubernetes.io/docs/concepts/security/service-accounts/)

---

[← Previous · 045](../09-argocd-applications-applicationsets/045-argocd-applications-applicationsets-production-operations-capstone.md) · [GitOps index](../README.md) · [Next · 047 →](047-argocd-high-availability-scaling-production-resilience.md)
