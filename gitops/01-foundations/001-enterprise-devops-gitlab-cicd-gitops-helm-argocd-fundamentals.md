# Chapter 001 — Enterprise DevOps, GitLab CI/CD, GitOps, Helm and Argo CD Fundamentals

**Part 01 — Foundations and Enterprise Architecture**  
**Level:** Foundation → Production Operations  
**Reference platforms:** Amazon EKS, Azure AKS, Google GKE  
**Reference environments:** Dev, Test, Staging, Production

## Learning objectives

After completing this chapter, you will be able to:
1. Distinguish DevOps, CI, CD, GitOps, Helm and Argo CD.
2. Trace a release from a GitLab merge request to Kubernetes reconciliation.
3. Explain why CI builds artifacts but Argo CD manages declared deployment state.
4. Describe a shared-cluster, multi-namespace reference topology and its limitations.
5. Validate a Kubernetes namespace baseline safely.
6. Identify approval, security, monitoring and recovery controls required for production.

## 1. Key concepts

| Concept | Responsibility | Example |
| --- | --- | --- |
| DevOps | Engineering culture and delivery practices | Collaboration, automation, operational ownership |
| GitLab | Git repository and development workflow | Merge requests, protected branches, CODEOWNERS |
| GitLab CI/CD | Build, test, scan and publish release artifacts | Container build and signed image digest |
| Helm | Package and template Kubernetes resources | Versioned chart with environment-specific values |
| GitOps | Git-controlled desired state and reconciliation | Approved change to production image digest |
| Argo CD | GitOps reconciliation controller | Detect drift, compare and synchronize applications |
| Kubernetes | Runtime orchestration | Deployments, Services, namespaces, scheduling |

**Continuous integration (CI)** tests changes as developers integrate them. **Continuous delivery** keeps a tested release ready for deployment, which may require manual approval. **Continuous deployment** automatically releases passing changes to production.

**GitOps** describes how the system is managed. Desired state is declarative, versioned with immutable history, pulled automatically by an agent and continuously reconciled. Here GitLab hosts the history and runs CI. Argo CD uses Helm to render manifests and compares them with live resources. Sync compares desired and live state. Health assesses the managed resources. A difference can appear as `OutOfSync` while the application remains healthy.

For example, Git declares three replicas and someone manually changes the live count to two. With manual sync, an operator can review and apply the change back to three. Automated sync handles eligible revision changes. Enable `selfHeal` with automated sync for automatic correction of live-only drift. Automatic sync normally attempts a given commit and parameter set once. After a failed sync, investigate the operation and configured retry policy before expecting another attempt with unchanged inputs. Automatic deletion of resources removed from Git requires separate pruning configuration. Review diffs and ownership before enabling either option.

## 2. Production reference architecture

```text
Developer -> GitLab Merge Request
                 |
                 v
          GitLab CI pipeline
      lint -> unit test -> SAST -> build
        -> scan -> SBOM -> sign
                 |
                 v
       Immutable OCI image digest
          + versioned Helm chart
                 |
                 v
       GitOps configuration change
         (reviewed and approved)
                 |
                 v
           Argo CD Application
          (per cluster/environment)
                 |
                 v
         EKS / AKS / GKE cluster
           |     |       |      |
          dev   test   staging  prod
        namespaces with separate RBAC,
        policies, quotas and identities
```

In this design, GitLab CI must not deploy production workloads directly with privileged `kubectl apply` or `helm upgrade`. It should publish immutable artifacts and propose an audited GitOps change. Enforce merge approvals in GitLab before updating the tracked revision. Argo CD can compare state continuously. Restrict who can sync production or change the Application and its sources.

### Cloud-specific considerations

- **EKS:** IAM Roles for Service Accounts or EKS Pod Identity, ECR, VPC CNI, AWS load balancing and CSI drivers.
- **AKS:** Microsoft Entra Workload ID, ACR, Azure CNI, Azure load balancing and CSI drivers.
- **GKE:** Workload Identity Federation for GKE, Artifact Registry, GKE networking, load balancing and CSI drivers.

The architecture is portable, but cloud identity, networking, registry and storage integrations are not interchangeable.

## 3. Environment model

Our learning baseline uses **one Kubernetes cluster with four namespaces**, not four clusters:

| Environment | Namespace | Sync policy | Control |
| --- | --- | --- | --- |
| Dev | `demo-dev` | Automated after CI gates | Developer access scoped to namespace |
| Test | `demo-test` | Automated after integration gates | Restricted service accounts |
| Staging | `demo-staging` | Controlled promotion | Production-like testing and observability |
| Production | `demo-prod` | Approved, controlled sync | Least privilege, policy enforcement, monitoring and rollback |

Separate Argo CD Applications target each namespace. Use the **same immutable image digest** as the release is promoted, with reviewed Helm values for each environment.

**Isolation warning:** Namespaces do not provide complete fault or security isolation. Shared cluster control plane, add-ons, cluster-scoped resources and nodes can affect production. Evaluate dedicated production node pools and ultimately separate production clusters for critical or regulated workloads.

## 4. Repository responsibilities

A production platform usually has three logical repositories, even when the tutorials themselves are stored together:

```text
application-source/
  .gitlab-ci.yml
  src/
  tests/
  Dockerfile

helm-charts/
  demo-app/
    Chart.yaml
    values.yaml
    templates/

platform-gitops/
  clusters/
    eks/
    aks/
    gke/
  environments/
    dev/
    test/
    staging/
    prod/
  argocd/
    projects/
    applications/
    applicationsets/
  policies/
```

Argo CD 2.6 and later can use a multi-source Application to combine a Helm chart and values from a separate Git repository. Pin chart versions and image digests. Pin the values revision too. For external Helm values, set `ref: values` on the Git source and start the value file path with `$values/` relative to that repository’s root. Omit `path` on a values-only source. If you set it, Argo CD also tries to generate resources from that path. Protect the target branch, block direct pushes and require Code Owner approval where your GitLab tier supports it. A CODEOWNERS file alone does not enforce review.

## 5. Release lifecycle

1. Developer submits a GitLab merge request.
2. CI runs lint, unit tests, SAST and dependency checks.
3. CI builds a container image, scans it, and generates a software bill of materials (SBOM).
4. CI pushes the image, signs its registry digest and publishes the versioned chart. Verify the signature and expected signer before deployment.
5. Automation proposes an environment-specific GitOps merge request.
6. Required reviewers approve the change; the merge proceeds only after promotion checks pass.
7. Argo CD detects the desired-state update and syncs according to the environment policy.
8. Smoke tests, health checks and SLO signals validate the rollout.
9. On failure, halt promotion. Review a revert to the last known good configuration, merge it, sync and verify recovery. Check database compatibility first. A Git revert cannot restore lost data. Argo CD’s rollback operation requires automated sync to be disabled.

Production releases should support progressive delivery, explicit abort criteria, incident escalation and traceability from deployed digest to source commit.

## 6. Hands-on lab — inspect and establish namespace baseline

### Prerequisites

Use Bash and kubectl with a dedicated, disposable training cluster. You need permission to list namespaces, get individual namespaces and list the namespaced resources inspected below. Creation is optional. If you only have read access, use a prepared lab with the four namespaces. Stop if you cannot independently verify the lab API endpoint.

### Step A — Verify the target before connecting

```bash
kubectl config current-context
kubectl config get-contexts
```

Compare the selected context and server with your lab inventory. Replace the placeholder below with the verified lab context. Keep the same shell open. Every cluster request uses this explicit context even if your default changes.

```bash
LAB_CONTEXT='REPLACE_WITH_LAB_CONTEXT'
kubectl --context="$LAB_CONTEXT" config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
```

Continue only after matching the displayed HTTPS server to an independently recorded lab URL. Enter that inventory value below. The helper rechecks the selected context before each request. Use a dedicated trusted kubeconfig and keep it unchanged throughout the session. A URL match alone cannot validate the certificate authority or prevent concurrent edits.

```bash
LAB_SERVER='https://REPLACE_WITH_LAB_SERVER'
labctl() {
  local actual
  actual=$(kubectl --context="${LAB_CONTEXT:?Set the verified lab context}" \
    config view --minify -o jsonpath='{.clusters[0].cluster.server}') || return 1
  if [[ $actual != https://?* || $actual != "${LAB_SERVER:?Set the verified lab server}" ]]; then
    echo "Stop. Check the lab context and API server." >&2
    return 1
  fi
  kubectl --context="$LAB_CONTEXT" "$@"
}
labctl get namespaces
```

### Step B — Create namespaces only on a fresh lab cluster

Skip this step for a prepared lab. If any demo name already exists on a fresh cluster, stop and investigate. The following subshell stops on denial or the first failed creation. It checks all four names before creating anything. Only an absent namespace may produce an empty result from a successful lookup. The checks and creates are separate API requests. A concurrent creation or a later denial can still leave partial results. Stop on a nonzero exit and inspect ownership before retrying.

```bash
(
  set -e
  names=(demo-dev demo-test demo-staging demo-prod)
  labctl auth can-i create namespaces || exit 1
  for ns in "${names[@]}"; do
    existing=$(labctl get namespace "$ns" --ignore-not-found -o name) || exit 1
    if [[ -n $existing ]]; then
      printf 'Stop. Namespace already exists: %s\n' "$ns" >&2
      exit 1
    fi
  done
  for ns in "${names[@]}"; do
    labctl create namespace "$ns" || exit 1
  done
)
```

### Step C — Inspect workloads

```bash
(
  set -e
  for ns in demo-dev demo-test demo-staging demo-prod; do
    phase=$(labctl get namespace "$ns" -o jsonpath='{.status.phase}')
    [[ $phase == Active ]] || { printf 'Stop. Check %s (phase=%s)\n' "$ns" "$phase" >&2; exit 1; }
    labctl get deployments,statefulsets,daemonsets,pods,services -n "$ns"
  done
)
```

Expect four Active namespaces. An empty workload list is normal on a new lab. A Forbidden response on a read calls for a review of the identity and grants. Permission to create namespaces does not guarantee a successful write. Admission controls can still reject an authorized creation. Neither this selection nor `kubectl get all` inventories every resource.

### Step D — Check policy and access

```bash
labctl get resourcequota,limitrange,networkpolicy -n demo-prod &&
labctl get role,rolebinding -n demo-prod &&
labctl auth can-i create deployments.apps -n demo-prod
```

Stop on any listing error. The authorization check applies to your current identity. A denied check returns a nonzero status. Distinguish an explicit denial from a client or API error. A **no** can be correct for a read-only learner. ClusterRoleBindings can grant access even when local bindings are absent. Investigate missing policies and test allowed and denied traffic with a network plugin that enforces NetworkPolicy. Listing objects cannot establish isolation.

### Step E — Finish safely

Read-only learners have nothing to remove. For a disposable cluster, use the lab provider’s teardown procedure after confirming the cluster identity and ownership. Never bulk-delete namespaces by example name. Deleting a namespace can remove workloads and storage claims, including resources created by others.

## 7. Production acceptance checklist

- [ ] CI runner permissions are isolated and ephemeral where feasible.
- [ ] Merge requests and protected branches enforce review and auditability.
- [ ] Artifacts are immutable, scanned, signed and traceable to source.
- [ ] Helm charts are versioned, linted and tested.
- [ ] Argo CD Projects restrict source repositories and deployment destinations.
- [ ] Each environment has distinct Kubernetes identities and permissions.
- [ ] Namespace quotas, pod security and network policies are enforced and tested.
- [ ] Production sync is controlled by an explicit release policy.
- [ ] Metrics, logs, traces, alerts and deployment health gates exist.
- [ ] Rollback, backup, restore and disaster recovery have been tested.

## 8. Troubleshooting primer

| Symptom | First checks |
| --- | --- |
| CI build fails | GitLab job logs, runner health, credentials, build context |
| Helm render fails | `helm lint`, `helm template`, chart dependencies |
| Argo CD OutOfSync | Desired vs live diff, revision, sync policy |
| Argo CD Degraded | Kubernetes events, probes, pod status |
| Workload Pending | Quotas, requests, node capacity, scheduling constraints |
| ImagePullBackOff | Pod events, image reference, node registry credentials or imagePullSecrets |
| Promotion blocked | Required approvals, security gates, environment protection |

## 9. Knowledge checks

1. Why is GitLab CI/CD not equivalent to GitOps?
2. Which component builds the image, and which reconciles Kubernetes resources?
3. Why must production promotion reuse the same immutable image digest?
4. Why do namespaces not fully isolate production workloads?
5. Which steps are necessary before enabling automated production synchronization?

## 10. Completion criteria

You can explain the complete delivery chain, verify a Kubernetes context, inspect the four environment namespaces, describe the required security boundaries, and identify the GitOps promotion and rollback process.

## Official references

- [Kubernetes admission after authorization](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
- [kubectl get and missing resources](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_get/)
- [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)
- [Microsoft Entra Workload ID](https://learn.microsoft.com/azure/aks/workload-identity-overview)
- [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [NetworkPolicy enforcement](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes RBAC scope](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [kubectl context filtering](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/)
- [Argo CD resource health](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/)
- [OpenGitOps principles](https://opengitops.dev/)
- [Argo CD automated sync, pruning and self-healing](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Argo CD multiple sources](https://argo-cd.readthedocs.io/en/stable/user-guide/multiple_sources/)
- [GitLab Code Owners](https://docs.gitlab.com/user/project/codeowners/)
- [kubectl delete](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_delete/)
- [Kubernetes images and registry authentication](https://kubernetes.io/docs/concepts/containers/images/)
- [Kubernetes multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [kubectl auth can-i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Argo CD and Helm](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Kubernetes namespace walkthrough](https://kubernetes.io/docs/tasks/administer-cluster/namespaces/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [kubectl create namespace](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_namespace/)

---

[GitOps index](../README.md) · [Next · 002 →](002-git-gitlab-repositories-branching-merge-request-governance.md)
