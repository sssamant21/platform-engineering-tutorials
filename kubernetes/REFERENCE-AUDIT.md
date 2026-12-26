# Kubernetes external reference audit

## 26 December 2026 recheck

The [published chapter sources](https://github.com/sssamant21/platform-engineering-tutorials/tree/63464e2c28674011baeb186a0c82ebfac2301f62/kubernetes) and their published HTML contained the same 585 distinct reference destinations across 105 chapters. We excluded the site navigation and source footers. This check covers access and routing. It does not establish technical accuracy for every statement.

| Test | Outcome |
|---|---|
| Web reader | 517 destinations returned content without a reported redirect. The reader can serve cached documents. |
| Direct destinations | 64 redirects led to readable pages. We replaced 115 chapter links and 225 links in section reports. |
| PyTorch | R162 and R163 led to the generated 2.16 API pages. We retained the stable URLs so they continue to follow the stable release. |
| Terraform | R550 required JavaScript. Chrome displayed the HashiCorp AWS provider guide, version 6.75.0. |
| GitHub | The web reader could not open R190, R203 or R212. GitHub returned the CloudNativePG CRD at v1.31.0, the cluster-autoscaler directory README on master and the Traefik values file at v43.3.1. These checks verified the underlying resources. |
| Section targets | Chrome found all five fragment targets in the Kubernetes storage and SQLite documentation. These are part of the 585 destinations. |

Eleven redirect targets already had reference IDs. The updated set contains 574 distinct destinations and preserves all 585 IDs. The section reports use the current URLs. The older inventory below preserves the originally tested links, line numbers and observations.

### Direct link changes

| ID | Previous destination in the published chapters | Verified destination | Existing ID |
|---|---|---|---|
| R015 | `https://cloud.google.com/kubernetes-engine/docs/best-practices` | [`https://docs.cloud.google.com/kubernetes-engine/docs/best-practices`](https://docs.cloud.google.com/kubernetes-engine/docs/best-practices) | — |
| R016 | `https://cloud.google.com/kubernetes-engine/docs/concepts/about-logs` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-logs`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-logs) | — |
| R017 | `https://cloud.google.com/kubernetes-engine/docs/concepts/about-security-posture-dashboard` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-security-posture-dashboard`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-security-posture-dashboard) | — |
| R018 | `https://cloud.google.com/kubernetes-engine/docs/concepts/alias-ips` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips) | — |
| R019 | `https://cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview) | — |
| R020 | `https://cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode) | — |
| R021 | `https://cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler) | — |
| R022 | `https://cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades) | — |
| R023 | `https://cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2) | — |
| R024 | `https://cloud.google.com/kubernetes-engine/docs/concepts/gateway-api` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/gateway-api`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/gateway-api) | — |
| R025 | `https://cloud.google.com/kubernetes-engine/docs/concepts/ingress` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/ingress`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/ingress) | — |
| R026 | `https://cloud.google.com/kubernetes-engine/docs/concepts/kubernetes-engine-overview` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/kubernetes-engine-overview`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/kubernetes-engine-overview) | — |
| R027 | `https://cloud.google.com/kubernetes-engine/docs/concepts/node-auto-upgrades` | [`https://docs.cloud.google.com/kubernetes-engine/docs/how-to/node-auto-upgrades`](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/node-auto-upgrades) | — |
| R028 | `https://cloud.google.com/kubernetes-engine/docs/concepts/node-pools` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pools`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pools) | — |
| R029 | `https://cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes) | — |
| R030 | `https://cloud.google.com/kubernetes-engine/docs/concepts/private-cluster-concept` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/network-isolation`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/network-isolation) | — |
| R031 | `https://cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters) | — |
| R032 | `https://cloud.google.com/kubernetes-engine/docs/concepts/release-channels` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/release-channels`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/release-channels) | — |
| R033 | `https://cloud.google.com/kubernetes-engine/docs/concepts/security-overview` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/security-overview`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/security-overview) | — |
| R034 | `https://cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer) | — |
| R035 | `https://cloud.google.com/kubernetes-engine/docs/concepts/shared-responsibility` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/shared-responsibility`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/shared-responsibility) | — |
| R036 | `https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity` | [`https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity`](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) | — |
| R037 | `https://cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl` | [`https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl`](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl) | — |
| R038 | `https://cloud.google.com/kubernetes-engine/docs/how-to/credential-rotation` | [`https://docs.cloud.google.com/kubernetes-engine/docs/how-to/credential-rotation`](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/credential-rotation) | — |
| R039 | `https://cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/filestore-csi-driver` | [`https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/filestore-csi-driver`](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/filestore-csi-driver) | — |
| R040 | `https://cloud.google.com/kubernetes-engine/docs/how-to/spot-vms` | [`https://docs.cloud.google.com/kubernetes-engine/docs/how-to/spot-vms`](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/spot-vms) | — |
| R041 | `https://cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster` | [`https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster`](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster) | R137 |
| R042 | `https://cloud.google.com/logging/docs/audit` | [`https://docs.cloud.google.com/logging/docs/audit`](https://docs.cloud.google.com/logging/docs/audit) | — |
| R043 | `https://cloud.google.com/sdk/gcloud/reference/container/clusters` | [`https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters`](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters) | — |
| R044 | `https://cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials` | [`https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials`](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials) | R143 |
| R045 | `https://cloud.google.com/sdk/gcloud/reference/container/node-pools` | [`https://docs.cloud.google.com/sdk/gcloud/reference/container/node-pools`](https://docs.cloud.google.com/sdk/gcloud/reference/container/node-pools) | — |
| R046 | `https://cloud.google.com/secret-manager/docs/overview` | [`https://docs.cloud.google.com/secret-manager/docs/overview`](https://docs.cloud.google.com/secret-manager/docs/overview) | — |
| R047 | `https://cloud.google.com/stackdriver/docs/managed-prometheus` | [`https://docs.cloud.google.com/stackdriver/docs/managed-prometheus`](https://docs.cloud.google.com/stackdriver/docs/managed-prometheus) | — |
| R140 | `https://docs.cloud.google.com/kubernetes-engine/pricing` | [`https://cloud.google.com/kubernetes-engine/pricing`](https://cloud.google.com/kubernetes-engine/pricing) | — |
| R165 | `https://docs.tigera.io/calico/latest/` | [`https://docs.tigera.io/calico/latest/about`](https://docs.tigera.io/calico/latest/about) | — |
| R166 | `https://eksctl.io/` | [`https://docs.aws.amazon.com/eks/latest/eksctl/what-is-eksctl.html`](https://docs.aws.amazon.com/eks/latest/eksctl/what-is-eksctl.html) | — |
| R185 | `https://gateway-api.sigs.k8s.io/docs/` | [`https://gateway-api.sigs.k8s.io/docs/introduction/`](https://gateway-api.sigs.k8s.io/docs/introduction/) | — |
| R187 | `https://gateway-api.sigs.k8s.io/guides/http-routing/` | [`https://gateway-api.sigs.k8s.io/guides/user-guides/http-routing/`](https://gateway-api.sigs.k8s.io/guides/user-guides/http-routing/) | — |
| R188 | `https://gateway-api.sigs.k8s.io/reference/api-spec/` | [`https://gateway-api.sigs.k8s.io/reference/api-spec/main/spec/`](https://gateway-api.sigs.k8s.io/reference/api-spec/main/spec/) | — |
| R214 | `https://grafana.com/docs/grafana/latest/dashboards/variables/` | [`https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/`](https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/) | — |
| R245 | `https://kubernetes.io/docs/concepts/cluster-administration/cluster-autoscaling/` | [`https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/`](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/) | R248 |
| R251 | `https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/` | [`https://kubernetes.io/docs/concepts/workloads/pods/probes/`](https://kubernetes.io/docs/concepts/workloads/pods/probes/) | R331 |
| R279 | `https://kubernetes.io/docs/concepts/scheduling-eviction/dynamic-resource-allocation/` | [`https://kubernetes.io/docs/concepts/resource-management/dynamic-resource-allocation/`](https://kubernetes.io/docs/concepts/resource-management/dynamic-resource-allocation/) | — |
| R369 | `https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/event-v1/` | [`https://kubernetes.io/docs/reference/kubernetes-api/core/event-v1/`](https://kubernetes.io/docs/reference/kubernetes-api/core/event-v1/) | — |
| R370 | `https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/namespace-v1/` | [`https://kubernetes.io/docs/reference/kubernetes-api/core/namespace-v1/`](https://kubernetes.io/docs/reference/kubernetes-api/core/namespace-v1/) | — |
| R371 | `https://kubernetes.io/docs/reference/kubernetes-api/policy-resources/pod-disruption-budget-v1/` | [`https://kubernetes.io/docs/reference/kubernetes-api/policy/pod-disruption-budget-v1/`](https://kubernetes.io/docs/reference/kubernetes-api/policy/pod-disruption-budget-v1/) | — |
| R374 | `https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/horizontal-pod-autoscaler-v2/` | [`https://kubernetes.io/docs/reference/kubernetes-api/autoscaling/horizontal-pod-autoscaler-v2/`](https://kubernetes.io/docs/reference/kubernetes-api/autoscaling/horizontal-pod-autoscaler-v2/) | — |
| R375 | `https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/pod-v1/` | [`https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/`](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/) | — |
| R397 | `https://kubernetes.io/docs/setup/release/version-skew-policy/` | [`https://kubernetes.io/releases/version-skew-policy/`](https://kubernetes.io/releases/version-skew-policy/) | R441 |
| R436 | `https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/` | [`https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/`](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) | R315 |
| R442 | `https://kyverno.io/docs/` | [`https://kyverno.io/docs/introduction/`](https://kyverno.io/docs/introduction/) | — |
| R457 | `https://learn.microsoft.com/en-us/azure/aks/concepts-clusters-workloads` | [`https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts`](https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts) | R462 |
| R466 | `https://learn.microsoft.com/en-us/azure/aks/enable-authentication-microsoft-entra-id` | [`https://learn.microsoft.com/en-us/azure/aks/entra-id-control-plane-authentication`](https://learn.microsoft.com/en-us/azure/aks/entra-id-control-plane-authentication) | — |
| R470 | `https://learn.microsoft.com/en-us/azure/aks/manage-azure-rbac` | [`https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization`](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization) | — |
| R473 | `https://learn.microsoft.com/en-us/azure/aks/node-image-upgrade` | [`https://learn.microsoft.com/en-us/azure/aks/upgrade-node-image`](https://learn.microsoft.com/en-us/azure/aks/upgrade-node-image) | R481 |
| R474 | `https://learn.microsoft.com/en-us/azure/aks/operator-best-practices-multi-region` | [`https://learn.microsoft.com/en-us/azure/aks/reliability-multi-region-deployment-models`](https://learn.microsoft.com/en-us/azure/aks/reliability-multi-region-deployment-models) | — |
| R478 | `https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-cluster` | [`https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane`](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane) | R479 |
| R480 | `https://learn.microsoft.com/en-us/azure/aks/upgrade-cluster` | [`https://learn.microsoft.com/en-us/azure/aks/upgrade-options`](https://learn.microsoft.com/en-us/azure/aks/upgrade-options) | R482 |
| R484 | `https://learn.microsoft.com/en-us/azure/aks/use-managed-identity` | [`https://learn.microsoft.com/en-us/azure/aks/managed-identity-overview`](https://learn.microsoft.com/en-us/azure/aks/managed-identity-overview) | — |
| R485 | `https://learn.microsoft.com/en-us/azure/aks/use-multiple-node-pools` | [`https://learn.microsoft.com/en-us/azure/aks/create-node-pools`](https://learn.microsoft.com/en-us/azure/aks/create-node-pools) | — |
| R496 | `https://learn.microsoft.com/en-us/cli/azure/aks` | [`https://learn.microsoft.com/en-us/cli/azure/aks?view=azure-cli-latest`](https://learn.microsoft.com/en-us/cli/azure/aks?view=azure-cli-latest) | R498 |
| R497 | `https://learn.microsoft.com/en-us/cli/azure/aks/nodepool` | [`https://learn.microsoft.com/en-us/cli/azure/aks/nodepool?view=azure-cli-latest`](https://learn.microsoft.com/en-us/cli/azure/aks/nodepool?view=azure-cli-latest) | — |
| R499 | `https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential` | [`https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential?view=azure-cli-latest`](https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential?view=azure-cli-latest) | — |
| R583 | `https://www.rfc-editor.org/rfc/rfc6902` | [`https://www.rfc-editor.org/info/rfc6902/`](https://www.rfc-editor.org/info/rfc6902/) | — |

## Historical audit · 25 December 2026

[Reviewed revision](https://github.com/sssamant21/platform-engineering-tutorials/tree/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes)

## Historical results

The 105 chapters cite 585 distinct HTTPS destinations on 62 hosts in 1,347 places. The audit covers Markdown links, excluding bare URLs in executable examples. Five links include fragments. All five targets exist in the retrieved HTML.

- The first GET pass returned 468 HTTP 200 responses after redirects. A browser rendered the Terraform AWS provider guide (6.75.0) after the static reader showed a JavaScript prompt. Three HTML redirects led to NVIDIA and PyTorch documentation. The large CSI specification was read from the upstream raw file.
- Of 117 HTTP 403 responses, a second reader returned documentation for 115 URLs, including AWS and Google Cloud. A reader may use a cached copy. This leaves 583 URLs with successful retrieval by at least one method.
- Chapter 043 has two unresolved direct links. The Linux manual pages returned 403. Debian's copies document [mount point and per-mount options](https://manpages.debian.org/unstable/manpages/proc_pid_mountinfo.5.en.html) and [process status fields](https://manpages.debian.org/unstable/manpages/proc_pid_status.5.en.html). Consider adding these mirrors alongside the originals. Access denial alone does not establish removal.
- Chapter 097 can link directly to [Install DCGM Exporter](https://docs.nvidia.com/datacenter/dcgm/latest/installation/install-dcgm-exporter.html). The existing address still forwards. Keep PyTorch stable links so examples follow stable documentation.

## Technical evidence

One selected point per chapter was compared with a cited source using text matching and targeted review. No contradiction was identified within those narrow checks. The search terms locate evidence in the sources. Source line links point to the reviewed revision. The inventory below tracks retrieval separately. Full review of remaining statements, version requirements, commands and operational procedures is open. No labs were executed.

| Chapter and line | Point checked | Source and search term |
|---|---|---|
| [001 L117](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/001-what-is-kubernetes.md#L117) | The Deployment replica target is spec.replicas. | [R319](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) · `spec.replicas` |
| [002 L65](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/002-containers-images-and-container-runtimes.md#L65) | CRI defines a gRPC interface between kubelet and runtime. | [R256](https://kubernetes.io/docs/concepts/containers/cri/) · `gRPC` |
| [003 L73](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/003-kubernetes-architecture-and-components.md#L73) | containerd and CRI-O are runtime options. | [R238](https://kubernetes.io/docs/concepts/architecture/) · `containerd` |
| [004 L73](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/004-control-plane-worker-nodes-and-etcd.md#L73) | etcd consensus requires a voting majority. | [R167](https://etcd.io/docs/v3.6/faq/) · `majority` |
| [005 L52](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/005-kubernetes-objects-yaml-and-declarative-management.md#L52) | Annotations hold non-identifying metadata. | [R269](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/) · `non-identifying` |
| [006 L119](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/006-kubectl-installation-and-kubeconfig.md#L119) | The default kubeconfig lives under the user's home directory. | [R253](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/) · `.kube/config` |
| [007 L140](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/007-kubernetes-local-lab-with-kind-and-minikube.md#L140) | kind uses the v1alpha4 Cluster configuration API. | [R232](https://kind.sigs.k8s.io/docs/user/configuration/) · `v1alpha4` |
| [008 L131](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/008-kubeadm-cluster-installation.md#L131) | Flannel requires the bridge netfilter module. | [R193](https://github.com/flannel-io/flannel) · `br_netfilter` |
| [009 L375](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/009-containerd-cni-and-coredns-configuration.md#L375) | ClusterFirst is a valid Pod DNS policy. | [R296](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/) · `ClusterFirst` |
| [010 L295](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/010-cluster-installation-and-verification-project.md#L295) | Pod DNS troubleshooting can use the resolver configuration. | [R296](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/) · `resolv.conf` |
| [011 L198](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/011-kubernetes-api-and-api-resources.md#L198) | OpenAPI discovery supplies server-relative schema paths. | [R264](https://kubernetes.io/docs/concepts/overview/kubernetes-api/) · `serverRelativeURL` |
| [012 L11](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/012-namespaces-labels-and-annotations.md#L11) | Label selectors support equality and set membership. | [R269](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/) · `set-based` |
| [013 L234](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/013-kubectl-advanced-administration.md#L234) | kubectl diff returns 1 for differences. | [R355](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/) · `differences were found` |
| [014 L53](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/014-resource-lifecycle-finalizers-and-garbage-collection.md#L53) | Cluster-scoped dependents require cluster-scoped owners. | [R272](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/) · `cluster-scoped dependents` |
| [015 L53](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/015-resource-management-and-administration-lab.md#L53) | Outstanding finalizers delay deletion. | [R268](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/) · `deletionTimestamp` |
| [016 L107](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/016-pod-architecture-and-lifecycle.md#L107) | Terminated container status includes an exit code. | [R328](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) · `exit code` |
| [017 L32](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/017-init-containers-sidecars-and-probes.md#L32) | A native sidecar uses Always on an init container. | [R328](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) · `Pod-level restartPolicy` |
| [018 L30](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/018-deployments-replicasets-and-rollouts.md#L30) | Deployments manage ReplicaSets. | [R319](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) · `ReplicaSet` |
| [019 L72](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/019-statefulsets-daemonsets-jobs-and-cronjobs.md#L72) | StatefulSets default to ordered Pod creation. | [R322](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) · `OrderedReady` |
| [020 L1116](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/020-workload-administration-and-recovery-lab.md#L1116) | CronJobs support suspension. | [R317](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/) · `suspend` |
| [021 L68](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/021-kubernetes-scheduler-internals.md#L68) | PreferNoSchedule is a soft constraint. | [R286](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/) · `soft` |
| [022 L49](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/022-node-selectors-and-affinity-rules.md#L49) | NodeRestriction protects designated label prefixes. | [R278](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/) · `NodeRestriction` |
| [023 L11](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/023-taints-tolerations-and-topology-spread.md#L11) | NoExecute is a taint effect alongside NoSchedule and PreferNoSchedule. | [R286](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/) · `NoExecute` |
| [024 L796](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/024-resource-requests-limits-qos-and-quotas.md#L796) | Pod QoS classes include Guaranteed, Burstable and BestEffort. | [R329](https://kubernetes.io/docs/concepts/workloads/pods/pod-qos/) · `BestEffort` |
| [025 L996](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/025-scheduling-and-resource-pressure-troubleshooting-lab.md#L996) | Too few eligible domains give a zero global minimum with minDomains. | [R287](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/) · `global minimum` |
| [026 L156](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/026-kubernetes-networking-architecture-and-cni.md#L156) | Normal Service DNS resolves to its cluster IP. | [R296](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/) · `cluster IP` |
| [027 L205](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/027-services-and-load-balancing.md#L205) | A Service can request dual-stack addressing. | [R297](https://kubernetes.io/docs/concepts/services-networking/dual-stack/) · `ipFamilyPolicy` |
| [028 L160](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/028-coredns-and-service-discovery.md#L160) | CoreDNS loop detects simple forwarding loops. | [R059](https://coredns.io/plugins/loop/) · `forwarding loops` |
| [029 L243](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/029-ingress-controllers-and-gateway-api.md#L243) | Traefik supports GatewayClass binding. | [R066](https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-gateway/) · `GatewayClass` |
| [030 L113](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/030-kubernetes-networkpolicies-and-network-security.md#L113) | Cilium documents the OCI install and chart version used here. | [R116](https://docs.cilium.io/en/stable/installation/kind/) · `1.20.6` |
| [031 L68](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/031-kubernetes-volumes-pvs-and-pvcs.md#L68) | RWO limits writes to one node and can allow multiple Pods. | [R304](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) · `single node` |
| [032 L47](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/032-storageclasses-and-csi-drivers.md#L47) | The CSI external provisioner calls CreateVolume. | [R196](https://github.com/kubernetes-csi/external-provisioner) · `CreateVolume` |
| [033 L50](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/033-dynamic-provisioning-and-volume-access-modes.md#L50) | ReadWriteOncePod requires CSI. | [R306](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#volume-mode) · `ReadWriteOncePod` |
| [034 L19](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/034-volume-expansion-snapshots-and-storage-lifecycle.md#L19) | Snapshot APIs separate class, snapshot and content. | [R310](https://kubernetes.io/docs/concepts/storage/volume-snapshots/) · `VolumeSnapshotContent` |
| [035 L519](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/035-storage-failure-and-recovery-lab.md#L519) | A failed expansion can be retried with a smaller target above current capacity. | [R304](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) · `retry` |
| [036 L53](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/036-configmaps-and-secrets.md#L53) | ConfigMap data contains UTF-8 strings. | [R250](https://kubernetes.io/docs/concepts/configuration/configmap/) · `UTF-8` |
| [037 L446](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/037-secret-management-and-rotation.md#L446) | Vault dynamic secrets have leases. | [R065](https://developer.hashicorp.com/vault/docs/concepts/lease) · `lease` |
| [038 L44](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/038-helm-installation-charts-and-releases.md#L44) | Helm documents the Windows package identifier. | [R223](https://helm.sh/docs/intro/install/) · `Helm.Helm` |
| [039 L536](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/039-kustomize-and-environment-overlays.md#L536) | Selector inclusion changes how labels are applied. | [R235](https://kubectl.docs.kubernetes.io/references/kustomize/kustomization/labels/) · `includeSelectors` |
| [040 L552](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/040-configuration-management-and-rollback-lab.md#L552) | Helm rollback restores an earlier release revision. | [R220](https://helm.sh/docs/helm/helm_rollback/) · `previous revision` |
| [041 L44](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/041-kubernetes-authentication-and-rbac.md#L44) | A ClusterRoleBinding applies across the cluster. | [R338](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) · `ClusterRoleBinding` |
| [042 L15](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/042-serviceaccounts-and-workload-identity.md#L15) | TokenRequest issues bound ServiceAccount tokens. | [R294](https://kubernetes.io/docs/concepts/security/service-accounts/) · `TokenRequest` |
| [043 L363](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/043-pod-security-standards-and-security-contexts.md#L363) | Pod Security Standards restrict host namespace access. | [R291](https://kubernetes.io/docs/concepts/security/pod-security-standards/) · `hostPID` |
| [044 L121](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/044-admission-policies-and-image-security.md#L121) | Docker Buildx supports registry image inspection. | [R151](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/) · `imagetools inspect` |
| [045 L106](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/045-kubernetes-security-hardening-project.md#L106) | The image inspection command is documented by Docker. | [R151](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/) · `imagetools inspect` |
| [046 L49](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/046-node-architecture-kubelet-and-node-conditions.md#L49) | Low filesystem capacity or inodes can trigger DiskPressure. | [R281](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/) · `DiskPressure` |
| [047 L443](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/047-cordon-drain-and-node-maintenance.md#L443) | Drain requires the DaemonSet exception and leaves those Pods. | [R356](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/) · `--ignore-daemonsets` |
| [048 L34](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/048-kubernetes-version-upgrades.md#L34) | HA API servers may differ by at most one minor release. | [R441](https://kubernetes.io/releases/version-skew-policy/) · `one minor` |
| [049 L311](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/049-certificate-management-and-rotation.md#L311) | cert-manager uses CertificateRequest during certificate issuance. | [R014](https://cert-manager.io/docs/usage/certificate/) · `CertificateRequest` |
| [050 L75](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/050-cluster-upgrade-and-maintenance-project.md#L75) | Node heartbeat Leases use kube-node-lease. | [R243](https://kubernetes.io/docs/concepts/architecture/nodes/) · `kube-node-lease` |
| [051 L65](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/051-high-availability-control-plane-design.md#L65) | Quorum depends on configured voting membership. | [R167](https://etcd.io/docs/v3.6/faq/) · `majority` |
| [052 L34](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/052-etcd-operations-quorum-and-recovery.md#L34) | A minority partition cannot commit writes. | [R169](https://etcd.io/docs/v3.6/op-guide/failures/) · `majority` |
| [053 L479](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/053-poddisruptionbudgets-and-graceful-shutdown.md#L479) | Graceful termination normally involves TERM before forced termination. | [R330](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/) · `SIGTERM` |
| [054 L51](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/054-multi-zone-availability-and-failure-domains.md#L51) | minDomains applies to DoNotSchedule constraints. | [R287](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/) · `minDomains` |
| [055 L414](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/055-high-availability-failure-simulation-project.md#L414) | Loss of etcd leadership is relevant to control-plane availability. | [R398](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/) · `no leader` |
| [056 L117](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/056-kubernetes-metrics-logs-and-events.md#L117) | Filesystem inode pressure contributes to DiskPressure. | [R281](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/) · `inodes` |
| [057 L30](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/057-metrics-server-and-prometheus.md#L30) | Metrics Server obtains resource metrics from kubelets. | [R198](https://github.com/kubernetes-sigs/metrics-server) · `kubelets` |
| [058 L376](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/058-grafana-dashboards-and-alertmanager.md#L376) | PromQL rate can be applied to a request counter over a range. | [R215](https://grafana.com/docs/grafana/latest/datasources/prometheus/template-variables/) · `http_requests_total` |
| [059 L59](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/059-opentelemetry-and-distributed-tracing.md#L59) | Default OTLP ports are 4317 for gRPC and 4318 for HTTP. | [R531](https://opentelemetry.io/docs/specs/otlp/) · `4317` |
| [060 L84](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/060-production-observability-and-alerting-project.md#L84) | Container runtimes capture stdout and stderr. | [R249](https://kubernetes.io/docs/concepts/cluster-administration/observability/) · `stdout` |
| [061 L90](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/061-kubernetes-troubleshooting-methodology.md#L90) | kubectl logs supports the previous container instance. | [R358](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/) · `previous` |
| [062 L592](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/062-container-startup-and-image-pull-failures.md#L592) | A ServiceAccount can supply imagePullSecrets. | [R257](https://kubernetes.io/docs/concepts/containers/images/) · `imagePullSecrets` |
| [063 L240](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/063-pending-evicted-oomkilled-and-crashloopbackoff-pods.md#L240) | Memory eviction ranking considers requests, priority and relative usage. | [R281](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/) · `eviction order` |
| [064 L381](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/064-node-network-dns-and-control-plane-failures.md#L381) | The API request counter exposes status code and resource labels. | [R345](https://kubernetes.io/docs/reference/instrumentation/metrics/) · `apiserver_request_total` |
| [065 L333](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/065-production-incident-investigation-project.md#L333) | The incident query uses a documented API request counter. | [R345](https://kubernetes.io/docs/reference/instrumentation/metrics/) · `apiserver_request_total` |
| [066 L66](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/066-horizontal-pod-autoscaler.md#L66) | Missing metrics can dampen HPA scaling. | [R436](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/) · `missing metrics` |
| [067 L20](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/067-vertical-pod-autoscaler.md#L20) | VPA documents InPlaceOrRecreate as an update mode. | [R201](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/docs/api.md) · `InPlaceOrRecreate` |
| [068 L467](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/068-cluster-autoscaler-and-karpenter.md#L467) | Karpenter uses NodeClaims with NodePools and NodeClasses. | [R229](https://karpenter.sh/docs/concepts/nodeclaims/) · `NodeClaims` |
| [069 L88](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/069-cpu-memory-network-and-storage-capacity-planning.md#L88) | Resource requests are computed per resource for the Pod. | [R275](https://kubernetes.io/docs/concepts/resource-management/effective-pod-requests-limits/) · `effective` |
| [070 L135](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/070-kubernetes-performance-and-scaling-project.md#L135) | k6 tracks dropped iterations separately. | [R216](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/) · `dropped_iterations` |
| [071 L350](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/071-kubernetes-backup-strategy-and-rpo-rto.md#L350) | EKS backup can create a composite recovery point. | [R067](https://docs.aws.amazon.com/aws-backup/latest/devguide/eks-backups.html) · `composite` |
| [072 L89](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/072-etcd-backup-and-restore.md#L89) | etcd supports client certificate authentication flags. | [R173](https://etcd.io/docs/v3.6/op-guide/security/) · `client-cert-auth` |
| [073 L40](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/073-velero-and-persistent-volume-backups.md#L40) | VolumeSnapshot requests a storage volume snapshot. | [R310](https://kubernetes.io/docs/concepts/storage/volume-snapshots/) · `VolumeSnapshot` |
| [074 L469](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/074-cross-cluster-restore-and-disaster-recovery.md#L469) | EBS snapshot copy has Region and account considerations. | [R070](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-copy-snapshot.html) · `destination Region` |
| [075 L62](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/075-disaster-recovery-simulation-project.md#L62) | RPO expresses the acceptable data loss interval. | [R114](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html) · `acceptable loss of data` |
| [076 L249](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/076-amazon-eks-architecture-and-provisioning.md#L249) | eksctl examples use the v1alpha5 API. | [R081](https://docs.aws.amazon.com/eks/latest/eksctl/vpc-configuration.html) · `eksctl.io/v1alpha5` |
| [077 L34](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/077-eks-node-groups-and-karpenter.md#L34) | Karpenter creates NodeClaims to provision capacity. | [R229](https://karpenter.sh/docs/concepts/nodeclaims/) · `NodePools` |
| [078 L318](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/078-eks-networking-load-balancers-and-storage.md#L318) | AWS documents querying target group health with the CLI. | [R113](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/check-target-health.html) · `describe-target-health` |
| [079 L424](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/079-eks-security-identity-monitoring-and-upgrades.md#L424) | Eligible EKS rollbacks must begin within seven days of upgrade completion. | [R107](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html) · `7 days` |
| [080 L119](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/080-eks-production-operations-project.md#L119) | Node provisioning uses NodePool and NodeClass requirements. | [R229](https://karpenter.sh/docs/concepts/nodeclaims/) · `NodeClasses` |
| [081 L242](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/081-azure-aks-architecture-and-provisioning.md#L242) | AKS system pools require a SKU with at least four vCPUs and 4 GB. | [R488](https://learn.microsoft.com/en-us/azure/aks/use-system-pools) · `4 vCPUs` |
| [082 L35](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/082-aks-node-pools-and-autoscaling.md#L35) | Unschedulable Pods can trigger node scale-up. | [R455](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler-overview) · `pending pods` |
| [083 L320](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/083-aks-networking-load-balancing-and-storage.md#L320) | Microsoft's stated critical patch window for add-on NGINX ran through November 2026. | [R448](https://learn.microsoft.com/en-us/azure/aks/app-routing) · `November 2026` |
| [084 L560](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/084-aks-identity-security-monitoring-and-upgrades.md#L560) | A RoleBinding can grant a namespaced pod-reader Role. | [R338](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) · `pod-reader` |
| [085 L805](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/085-aks-production-operations-project.md#L805) | AKS can integrate with Microsoft Entra ID. | [R452](https://learn.microsoft.com/en-us/azure/aks/best-practices) · `Entra` |
| [086 L169](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/086-google-gke-architecture-control-plane-and-cluster-provisioning.md#L169) | IPv4 VPC-native GKE uses alias IP ranges for Pods. | [R018](https://cloud.google.com/kubernetes-engine/docs/concepts/alias-ips) · `secondary IP address range` |
| [087 L73](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/087-gke-standard-vs-autopilot-node-pools-and-autoscaling.md#L73) | Autopilot resource requests affect workload provisioning. | [R019](https://cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview) · `resource requests` |
| [088 L392](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/088-gke-networking-vpc-native-clusters-load-balancing-and-storage.md#L392) | GKE documents the standard-rwo persistent disk class. | [R134](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/gce-pd-csi-driver) · `standard-rwo` |
| [089 L276](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/089-gke-security-workload-identity-federation-iam-monitoring-and-upgrades.md#L276) | The Secret Manager audit method name matches the filter. | [R147](https://docs.cloud.google.com/secret-manager/docs/audit-logging) · `AccessSecretVersion` |
| [090 L387](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/090-gke-production-administration-troubleshooting-and-recovery-project.md#L387) | GKE documents standard-rwo for persistent storage. | [R029](https://cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes) · `standard-rwo` |
| [091 L379](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/091-gitops-with-argo-cd-and-flux.md#L379) | Flux documents the v1 Kustomization API. | [R179](https://fluxcd.io/flux/components/kustomize/kustomizations/) · `kustomize.toolkit.fluxcd.io/v1` |
| [092 L93](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/092-policy-as-code-with-kyverno-and-gatekeeper.md#L93) | Kyverno ValidatingPolicy uses CEL. | [R446](https://kyverno.io/docs/policy-types/validating-policy/) · `CEL` |
| [093 L22](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/093-multi-tenancy-and-namespace-governance.md#L22) | Stronger tenant isolation carries operational costs. | [R289](https://kubernetes.io/docs/concepts/security/multi-tenancy/) · `isolation` |
| [094 L26](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/094-kubernetes-cost-management-and-finops.md#L26) | Billed and effective costs have different treatment of commitments. | [R184](https://focus.finops.org/docs/specification/v1-5/columns/cost-and-usage/effective-cost/) · `Effective Cost` |
| [095 L282](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/095-gitops-and-governance-project.md#L282) | A NetworkPolicy can specify both traffic directions. | [R302](https://kubernetes.io/docs/concepts/services-networking/network-policies/) · `policyTypes` |
| [096 L30](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/096-crds-operators-and-custom-controllers.md#L30) | CRDs support structural OpenAPI v3 validation. | [R426](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/) · `OpenAPI v3` |
| [097 L373](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/097-gpu-scheduling-and-ai-workloads.md#L373) | DCGM Exporter provides GPU metrics for Prometheus. | [R156](https://docs.nvidia.com/datacenter/dcgm/latest/gpu-telemetry/dcgm-exporter.html) · `Prometheus` |
| [098 L323](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/098-multi-cluster-administration-and-fleet-management.md#L323) | A Kustomize base contains a kustomization file. | [R432](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/) · `kustomization.yaml` |
| [099 L248](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/099-production-change-management-and-sre-runbooks.md#L248) | Rollout undo can target an earlier revision. | [R362](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/) · `--to-revision` |
| [100 L199](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/100-advanced-production-recovery-project.md#L199) | Python provides a context manager for closing resources. | [R160](https://docs.python.org/3/library/sqlite3.html) · `contextlib.closing` |
| [101 L115](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/101-build-a-production-ready-kubernetes-cluster.md#L115) | Terraform plan supports an explicit state lock timeout. | [R063](https://developer.hashicorp.com/terraform/cli/commands/init) · `-lock-timeout` |
| [102 L104](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/102-deploy-a-highly-available-stateful-application.md#L104) | CloudNativePG uses the v1 Cluster API. | [R052](https://cloudnative-pg.io/docs/1.28/recovery/) · `postgresql.cnpg.io/v1` |
| [103 L351](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/103-simulate-complex-kubernetes-failures.md#L351) | Suspended Flux reconciliation pauses application of new revisions. | [R179](https://fluxcd.io/flux/components/kustomize/kustomizations/) · `suspended` |
| [104 L229](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/104-upgrade-recover-and-validate-a-production-cluster.md#L229) | kubeadm documents planning before upgrade. | [R402](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/) · `kubeadm upgrade plan` |
| [105 L110](https://github.com/sssamant21/platform-engineering-tutorials/blob/af84a0287dcbff4bca81536068d4d75459979f8e/kubernetes/chapters/105-kubernetes-administrator-and-sre-final-assessment.md#L110) | PDBs limit voluntary disruptions through eviction. | [R325](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) · `voluntary` |

## Destination inventory

The first column links to the exact cited URL. Locations give chapter and line in the reviewed revision. Reader indicates a second retrieval path. HTTP codes refer to the first pass.

| Reference | First citation label | Retrieval | Locations |
|---|---|---|---|
| [R001](https://argo-cd.readthedocs.io/en/stable/) | Argo CD Documentation | 200 | 091 L631 |
| [R002](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Generators-Cluster/) | Argo CD cluster generator | 200 | 098 L465 |
| [R003](https://argo-cd.readthedocs.io/en/stable/operator-manual/project-specification/) | Argo CD project specification | 200 | 091 L643 |
| [R004](https://argo-cd.readthedocs.io/en/stable/user-guide/app_deletion/) | Argo CD deletion and finalizers | 200 | 091 L642, 095 L684 |
| [R005](https://argo-cd.readthedocs.io/en/stable/user-guide/application-specification/) | Argo CD Applications | 200 | 091 L632 |
| [R006](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/) | Argo CD automated sync and self-healing | 200 | 091 L641, 095 L683 |
| [R007](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/) | Argo CD AppProjects | 200 | 091 L633 |
| [R008](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/) | Argo CD Sync Options | 200 | 091 L634 |
| [R009](https://aws.github.io/aws-eks-best-practices/) | Amazon EKS Best Practices | 200 | 074 L549, 075 L533 |
| [R010](https://azure.github.io/kubelogin/) | kubelogin | 200 | 081 L656 |
| [R011](https://azure.github.io/kubelogin/cli/convert-kubeconfig.html) | kubelogin conversion options | 200 | 081 L663 |
| [R012](https://book.kubebuilder.io/reference/envtest) | Kubebuilder envtest | 200 | 096 L533 |
| [R013](https://book.kubebuilder.io/reference/metrics-reference) | Controller metrics | 200 | 096 L534 |
| [R014](https://cert-manager.io/docs/usage/certificate/) | cert-manager Certificate lifecycle | 200 | 049 L362 |
| [R015](https://cloud.google.com/kubernetes-engine/docs/best-practices) | GKE Best Practices | 403 · reader OK | 090 L855 |
| [R016](https://cloud.google.com/kubernetes-engine/docs/concepts/about-logs) | GKE Logging and Monitoring | 403 · reader OK | 086 L656, 089 L584 |
| [R017](https://cloud.google.com/kubernetes-engine/docs/concepts/about-security-posture-dashboard) | GKE Security Posture | 403 · reader OK | 089 L581 |
| [R018](https://cloud.google.com/kubernetes-engine/docs/concepts/alias-ips) | GKE VPC-native addressing | 403 · reader OK | 026 L850, 086 L650, 088 L740, 090 L858 |
| [R019](https://cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview) | GKE Autopilot Overview | 403 · reader OK | 087 L609 |
| [R020](https://cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode) | GKE Standard and Autopilot | 403 · reader OK | 086 L648, 087 L606, 090 L856 |
| [R021](https://cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler) | GKE Cluster Autoscaler | 403 · reader OK | 087 L608, 090 L857 |
| [R022](https://cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades) | GKE upgrades | 403 · reader OK | 004 L466, 048 L308, 048 L393, 050 L742, 089 L588, 090 L864 |
| [R023](https://cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2) | GKE Dataplane V2 | 403 · reader OK | 026 L851, 088 L745 |
| [R024](https://cloud.google.com/kubernetes-engine/docs/concepts/gateway-api) | GKE Gateway API | 403 · reader OK | 088 L744 |
| [R025](https://cloud.google.com/kubernetes-engine/docs/concepts/ingress) | GKE Ingress | 403 · reader OK | 088 L743 |
| [R026](https://cloud.google.com/kubernetes-engine/docs/concepts/kubernetes-engine-overview) | GKE Overview | 403 · reader OK | 086 L647, 090 L854 |
| [R027](https://cloud.google.com/kubernetes-engine/docs/concepts/node-auto-upgrades) | GKE Node Auto-upgrades | 403 · reader OK | 087 L612 |
| [R028](https://cloud.google.com/kubernetes-engine/docs/concepts/node-pools) | GKE Standard Node Pools | 403 · reader OK | 087 L607 |
| [R029](https://cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes) | GKE Persistent Storage | 403 · reader OK | 086 L655, 088 L746, 090 L860 |
| [R030](https://cloud.google.com/kubernetes-engine/docs/concepts/private-cluster-concept) | GKE Private Clusters | 403 · reader OK | 086 L651 |
| [R031](https://cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters) | GKE Regional Clusters | 403 · reader OK | 086 L649 |
| [R032](https://cloud.google.com/kubernetes-engine/docs/concepts/release-channels) | GKE Release Channels | 403 · reader OK | 086 L654, 087 L611, 089 L587, 090 L863 |
| [R033](https://cloud.google.com/kubernetes-engine/docs/concepts/security-overview) | GKE Security Overview | 403 · reader OK | 089 L580 |
| [R034](https://cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer) | GKE LoadBalancer Services | 403 · reader OK | 088 L742, 090 L859 |
| [R035](https://cloud.google.com/kubernetes-engine/docs/concepts/shared-responsibility) | GKE shared responsibility | 403 · reader OK | 003 L425 |
| [R036](https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) | Workload Identity Federation for GKE | 403 · reader OK | 042 L528, 086 L652, 089 L579, 090 L861 |
| [R037](https://cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl) | GKE authentication plugin | 403 · reader OK | 006 L508, 086 L653, 089 L578 |
| [R038](https://cloud.google.com/kubernetes-engine/docs/how-to/credential-rotation) | GKE credential rotation workflow | 403 · reader OK | 049 L295 |
| [R039](https://cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/filestore-csi-driver) | GKE Filestore CSI | 403 · reader OK | 088 L747 |
| [R040](https://cloud.google.com/kubernetes-engine/docs/how-to/spot-vms) | GKE Spot VMs | 403 · reader OK | 087 L610 |
| [R041](https://cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster) | GKE upgrades | 403 · reader OK | 104 L520 |
| [R042](https://cloud.google.com/logging/docs/audit) | Cloud Audit Logs | 403 · reader OK | 089 L583 |
| [R043](https://cloud.google.com/sdk/gcloud/reference/container/clusters) | gcloud container clusters | 403 · reader OK | 086 L657 |
| [R044](https://cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials) | Google Cloud get-credentials | 403 · reader OK | 006 L507 |
| [R045](https://cloud.google.com/sdk/gcloud/reference/container/node-pools) | gcloud container node-pools | 403 · reader OK | 087 L615 |
| [R046](https://cloud.google.com/secret-manager/docs/overview) | Secret Manager | 403 · reader OK | 089 L582 |
| [R047](https://cloud.google.com/stackdriver/docs/managed-prometheus) | Managed Service for Prometheus | 403 · reader OK | 089 L586 |
| [R048](https://cloudnative-pg.io/docs/1.28/architecture/) | Architecture | 200 | 102 L398 |
| [R049](https://cloudnative-pg.io/docs/1.28/backup/) | Backup | 200 | 102 L402 |
| [R050](https://cloudnative-pg.io/docs/1.28/kubectl-plugin/) | CloudNativePG kubectl plugin | 200 | 102 L404 |
| [R051](https://cloudnative-pg.io/docs/1.28/quickstart/) | CloudNativePG quickstart | 200 | 102 L397 |
| [R052](https://cloudnative-pg.io/docs/1.28/recovery/) | Recovery | 200 | 102 L403 |
| [R053](https://cloudnative-pg.io/docs/1.28/replication/) | Replication | 200 | 102 L400, 103 L479, 104 L528 |
| [R054](https://cloudnative-pg.io/docs/1.28/scheduling/) | Scheduling | 200 | 102 L401 |
| [R055](https://cloudnative-pg.io/docs/1.28/service_management/) | Service management | 200 | 102 L399 |
| [R056](https://coredns.io/plugins/cache/) | Cache behavior | 200 | 028 L830 |
| [R057](https://coredns.io/plugins/forward/) | CoreDNS forwarding | 200 | 009 L527, 028 L829 |
| [R058](https://coredns.io/plugins/kubernetes/) | CoreDNS Kubernetes plugin | 200 | 009 L526, 028 L828 |
| [R059](https://coredns.io/plugins/loop/) | Loop detection | 200 | 028 L832 |
| [R060](https://coredns.io/plugins/metrics/) | Prometheus metrics | 200 | 028 L831 |
| [R061](https://csrc.nist.gov/glossary/term/recovery_point_objective) | NIST recovery point objective | 200 | 040 L657 |
| [R062](https://csrc.nist.gov/glossary/term/recovery_time_objective) | NIST recovery time objective | 200 | 040 L656 |
| [R063](https://developer.hashicorp.com/terraform/cli/commands/init) | Terraform initialization | 200 | 101 L538 |
| [R064](https://developer.hashicorp.com/terraform/cli/commands/plan) | Terraform plan handling | 200 | 081 L665, 086 L667, 101 L539 |
| [R065](https://developer.hashicorp.com/vault/docs/concepts/lease) | Vault leases and revocation | 200 | 037 L559 |
| [R066](https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-gateway/) | Traefik Gateway provider | 200 | 029 L605 |
| [R067](https://docs.aws.amazon.com/aws-backup/latest/devguide/eks-backups.html) | AWS Backup for EKS | 403 · reader OK | 071 L543 |
| [R068](https://docs.aws.amazon.com/cli/latest/reference/eks/update-kubeconfig.html) | AWS CLI update-kubeconfig | 403 · reader OK | 006 L505, 076 L704 |
| [R069](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-attaching-volume.html) | EBS attachment constraints | 403 · reader OK | 078 L641 |
| [R070](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-copy-snapshot.html) | Amazon EBS snapshot copies | 403 · reader OK | 074 L543 |
| [R071](https://docs.aws.amazon.com/efs/latest/ug/network-access.html) | EFS network access | 403 · reader OK | 078 L642 |
| [R072](https://docs.aws.amazon.com/eks/) | Amazon EKS Documentation | 403 · reader OK | 072 L465 |
| [R073](https://docs.aws.amazon.com/eks/latest/best-practices/introduction.html) | EKS Best Practices Guide | 403 · reader OK | 078 L636, 080 L731 |
| [R074](https://docs.aws.amazon.com/eks/latest/best-practices/karpenter.html) | EKS Best Practices — Autoscaling | 403 · reader OK | 077 L641 |
| [R075](https://docs.aws.amazon.com/eks/latest/best-practices/prefix-mode-linux.html) | AWS VPC CNI prefix mode | 403 · reader OK | 069 L579, 076 L699, 078 L639, 080 L747 |
| [R076](https://docs.aws.amazon.com/eks/latest/best-practices/rollback-cluster-upgrades.html) | EKS rollback responsibilities | 403 · reader OK | 048 L389 |
| [R077](https://docs.aws.amazon.com/eks/latest/best-practices/security.html) | EKS Best Practices — Security | 403 · reader OK | 079 L578 |
| [R078](https://docs.aws.amazon.com/eks/latest/eksctl/access-entries.html) | eksctl access entries | 403 · reader OK | 076 L707 |
| [R079](https://docs.aws.amazon.com/eks/latest/eksctl/dry-run.html) | eksctl dry-run and profile selection | 403 · reader OK | 076 L713 |
| [R080](https://docs.aws.amazon.com/eks/latest/eksctl/vpc-cluster-access.html) | eksctl endpoint access | 403 · reader OK | 076 L706 |
| [R081](https://docs.aws.amazon.com/eks/latest/eksctl/vpc-configuration.html) | eksctl VPC configuration | 403 · reader OK | 076 L705 |
| [R082](https://docs.aws.amazon.com/eks/latest/userguide/access-entries.html) | EKS Access Entries | 403 · reader OK | 076 L709, 079 L572, 080 L737 |
| [R083](https://docs.aws.amazon.com/eks/latest/userguide/access-policies.html) | EKS access policy evaluation | 403 · reader OK | 079 L584 |
| [R084](https://docs.aws.amazon.com/eks/latest/userguide/alb-ingress.html) | ALB subnet and target requirements | 403 · reader OK | 078 L637, 080 L745 |
| [R085](https://docs.aws.amazon.com/eks/latest/userguide/cluster-endpoint.html) | EKS Cluster Endpoint Access | 403 · reader OK | 076 L708 |
| [R086](https://docs.aws.amazon.com/eks/latest/userguide/cluster-insights.html) | EKS cluster insights | 403 · reader OK | 079 L583 |
| [R087](https://docs.aws.amazon.com/eks/latest/userguide/control-plane-logs.html) | EKS control-plane logs | 403 · reader OK | 064 L577, 079 L575, 080 L739 |
| [R088](https://docs.aws.amazon.com/eks/latest/userguide/create-node-class.html) | EKS Auto Mode NodeClass | 403 · reader OK | 068 L506, 077 L635 |
| [R089](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html) | EBS CSI and Auto Mode | 403 · reader OK | 076 L703, 078 L630, 080 L736 |
| [R090](https://docs.aws.amazon.com/eks/latest/userguide/efs-csi.html) | Amazon EKS EFS CSI | 403 · reader OK | 078 L631 |
| [R091](https://docs.aws.amazon.com/eks/latest/userguide/eks-add-ons.html) | EKS Add-ons | 403 · reader OK | 076 L712 |
| [R092](https://docs.aws.amazon.com/eks/latest/userguide/eks-architecture.html) | EKS architecture | 403 · reader OK | 076 L696 |
| [R093](https://docs.aws.amazon.com/eks/latest/userguide/eks-networking.html) | Amazon EKS Networking | 403 · reader OK | 078 L627 |
| [R094](https://docs.aws.amazon.com/eks/latest/userguide/envelope-encryption.html) | Default envelope encryption | 403 · reader OK | 079 L587 |
| [R095](https://docs.aws.amazon.com/eks/latest/userguide/fargate.html) | Fargate constraints | 403 · reader OK | 076 L702 |
| [R096](https://docs.aws.amazon.com/eks/latest/userguide/grant-k8s-access.html) | IAM authentication modes | 403 · reader OK | 076 L700 |
| [R097](https://docs.aws.amazon.com/eks/latest/userguide/iam-roles-for-service-accounts.html) | IAM Roles for Service Accounts | 403 · reader OK | 042 L526, 079 L574 |
| [R098](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html) | EKS Kubernetes Versions | 403 · reader OK | 079 L577 |
| [R099](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-groups.html) | EKS Managed Node Groups | 403 · reader OK | 076 L710, 077 L633, 080 L732 |
| [R100](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-update-behavior.html) | Managed node update behavior | 403 · reader OK | 077 L634 |
| [R101](https://docs.aws.amazon.com/eks/latest/userguide/managing-vpc-cni.html) | Amazon VPC CNI | 403 · reader OK | 026 L848, 064 L579, 076 L711, 078 L628, 080 L734 |
| [R102](https://docs.aws.amazon.com/eks/latest/userguide/migrating-access-entries.html) | Migrating legacy mappings | 403 · reader OK | 079 L585 |
| [R103](https://docs.aws.amazon.com/eks/latest/userguide/network-load-balancing.html) | NLB provisioning | 403 · reader OK | 078 L638 |
| [R104](https://docs.aws.amazon.com/eks/latest/userguide/network-reqs.html) | EKS network requirements | 403 · reader OK | 076 L697 |
| [R105](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html) | Amazon EKS Pod Identities | 403 · reader OK | 042 L525, 076 L701, 079 L573, 080 L738 |
| [R106](https://docs.aws.amazon.com/eks/latest/userguide/private-clusters.html) | Private cluster dependencies | 403 · reader OK | 076 L698 |
| [R107](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html) | conditional rollback | 403 · reader OK | 048 L306, 079 L582, 080 L742 |
| [R108](https://docs.aws.amazon.com/eks/latest/userguide/security.html) | Amazon EKS security responsibilities | 403 · reader OK | 003 L423, 079 L571 |
| [R109](https://docs.aws.amazon.com/eks/latest/userguide/setting-up-access-entries.html) | Authentication mode transitions | 403 · reader OK | 079 L586 |
| [R110](https://docs.aws.amazon.com/eks/latest/userguide/storage.html) | Amazon EKS Storage | 403 · reader OK | 073 L591 |
| [R111](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html) | EKS upgrades | 403 · reader OK | 004 L464, 048 L306, 048 L391, 050 L740, 079 L576, 080 L740, 104 L518 |
| [R112](https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html) | managed control-plane boundary | 403 · reader OK | 049 L293, 076 L695, 080 L730 |
| [R113](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/check-target-health.html) | Target health reasons | 403 · reader OK | 078 L640 |
| [R114](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html) | AWS Well-Architected recovery objectives | 403 · reader OK | 071 L538, 075 L529 |
| [R115](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html) | Defining recovery objectives | 403 · reader OK | 035 L659, 100 L402 |
| [R116](https://docs.cilium.io/en/stable/installation/kind/) | Cilium installation on kind | 200 | 030 L689 |
| [R117](https://docs.cloud.google.com/kubernetes-engine/docs/add-on/backup-for-gke/concepts/backup-for-gke) | Backup for GKE scope | 403 · reader OK | 090 L868 |
| [R118](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-service-discovery) | GKE service discovery | 403 · reader OK | 086 L666, 088 L753 |
| [R119](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/access-control) | IAM and Kubernetes RBAC | 403 · reader OK | 086 L660 |
| [R120](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-resource-requests) | Autopilot resource admission | 403 · reader OK | 087 L617 |
| [R121](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies) | Node upgrade strategies | 403 · reader OK | 087 L620, 089 L598, 090 L867 |
| [R122](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/service-load-balancer-parameters) | LoadBalancer Service parameters | 403 · reader OK | 088 L754 |
| [R123](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/verticalpodautoscaler) | Vertical Pod autoscaling | 403 · reader OK | 087 L618 |
| [R124](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/audit-logging) | GKE audit logging | 403 · reader OK | 089 L596 |
| [R125](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/autopilot-spot-pods) | Autopilot Spot Pods | 403 · reader OK | 087 L619 |
| [R126](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-autoscaler) | Per-zone and total scaling limits | 403 · reader OK | 087 L621 |
| [R127](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/configure-metrics) | GKE Monitoring | 403 · reader OK | 089 L585, 090 L862 |
| [R128](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/deploying-gateways) | Deploying GKE Gateways | 403 · reader OK | 088 L755 |
| [R129](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/flexible-pod-cidr) | Pod range allocation | 403 · reader OK | 086 L662, 088 L741 |
| [R130](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/iam) | GKE IAM policies | 403 · reader OK | 089 L594 |
| [R131](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/internal-load-balancing) | Internal passthrough load balancing | 403 · reader OK | 088 L751 |
| [R132](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/kube-state-metrics) | GKE kube-state metrics inventory | 403 · reader OK | 089 L592 |
| [R133](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/latest/network-isolation) | Network isolation settings | 403 · reader OK | 086 L661 |
| [R134](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/gce-pd-csi-driver) | Persistent Disk CSI driver | 403 · reader OK | 088 L752 |
| [R135](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/regional-pd) | Regional Persistent Disk | 403 · reader OK | 088 L757 |
| [R136](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/service-accounts) | Node service accounts | 403 · reader OK | 086 L663 |
| [R137](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster) | GKE upgrade and recovery options | 403 · reader OK | 087 L622, 089 L595 |
| [R138](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/workload-identity) | Configure workload identity | 403 · reader OK | 089 L590 |
| [R139](https://docs.cloud.google.com/kubernetes-engine/docs/reference/rest/v1/projects.locations.clusters) | Cluster API fields | 403 · reader OK | 086 L665 |
| [R140](https://docs.cloud.google.com/kubernetes-engine/pricing) | GKE billing models | 403 · reader OK | 087 L623 |
| [R141](https://docs.cloud.google.com/sdk/gcloud/reference/billing/projects/describe) | Project billing status | 403 · reader OK | 086 L664 |
| [R142](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/create) | Cluster creation flags | 403 · reader OK | 086 L658 |
| [R143](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials) | Credential retrieval and endpoints | 403 · reader OK | 086 L659 |
| [R144](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-upgrade-info) | Cluster upgrade information | 403 · reader OK | 089 L593 |
| [R145](https://docs.cloud.google.com/sdk/gcloud/reference/container/node-pools/update) | Node pool update CLI | 403 · reader OK | 087 L616 |
| [R146](https://docs.cloud.google.com/sdk/gcloud/reference/filestore/instances/list) | Filestore instance inventory | 403 · reader OK | 088 L756 |
| [R147](https://docs.cloud.google.com/secret-manager/docs/audit-logging) | Secret Manager audit methods | 403 · reader OK | 089 L597 |
| [R148](https://docs.cloud.google.com/secret-manager/docs/secret-manager-managed-csi-component) | Secret Manager managed CSI component | 403 · reader OK | 089 L591 |
| [R149](https://docs.docker.com/engine/network/port-publishing/) | Docker port publishing | 200 | 002 L161, 002 L477 |
| [R150](https://docs.docker.com/engine/storage/drivers/) | Docker writable layers | 200 | 002 L473 |
| [R151](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/) | Docker Buildx image inspection | 200 | 044 L513, 045 L728 |
| [R152](https://docs.docker.com/reference/cli/docker/container/stop/) | Docker stop behavior | 200 | 004 L463 |
| [R153](https://docs.kernel.org/admin-guide/cgroup-v2.html) | Linux cgroup v2 CPU controls | 200 | 024 L913 |
| [R154](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/gpu-operator-mig.html) | NVIDIA MIG configuration | 200 | 097 L516 |
| [R155](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/gpu-sharing.html) | NVIDIA GPU sharing | 200 | 097 L515 |
| [R156](https://docs.nvidia.com/datacenter/dcgm/latest/gpu-telemetry/dcgm-exporter.html) | DCGM Exporter | 200 · [HTML target](https://docs.nvidia.com/datacenter/dcgm/latest/installation/install-dcgm-exporter.html) OK | 097 L517 |
| [R157](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/user_guide/model_repository.html) | Triton model repository | 200 | 097 L521 |
| [R158](https://docs.nvidia.com/deploy/nvidia-smi/index.html) | NVIDIA System Management Interface | 200 | 097 L518 |
| [R159](https://docs.opensearch.org/latest/tuning-your-cluster/availability-and-recovery/snapshots/snapshot-restore/) | OpenSearch snapshots | 200 | 071 L547 |
| [R160](https://docs.python.org/3/library/sqlite3.html) | Python sqlite3 backup | 200 | 100 L397 |
| [R161](https://docs.python.org/3/library/ssl.html) | Python TLS verification | 200 | 049 L361 |
| [R162](https://docs.pytorch.org/docs/stable/generated/torch.cuda.is_available.html) | PyTorch CUDA availability | 200 · [HTML target](https://docs.pytorch.org/docs/2.16/generated/torch.cuda.is_available.html) OK | 097 L519 |
| [R163](https://docs.pytorch.org/docs/stable/generated/torch.cuda.synchronize.html) | PyTorch CUDA synchronization | 200 · [HTML target](https://docs.pytorch.org/docs/2.16/generated/torch.cuda.synchronize.html) OK | 097 L520 |
| [R164](https://docs.sigstore.dev/) | Sigstore | 200 | 044 L514, 045 L730 |
| [R165](https://docs.tigera.io/calico/latest/) | Calico documentation | [Redirect](https://docs.tigera.io/calico/latest/about) → 200 | 030 L691 |
| [R166](https://eksctl.io/) | eksctl Documentation | [Redirect](https://docs.aws.amazon.com/eks/latest/eksctl/what-is-eksctl.html) → 403 · reader OK | 076 L714 |
| [R167](https://etcd.io/docs/v3.6/faq/) | etcd quorum and membership | 200 | 004 L459, 051 L379 |
| [R168](https://etcd.io/docs/v3.6/metrics/) | etcd 3.6 — Metrics | 200 | 052 L352 |
| [R169](https://etcd.io/docs/v3.6/op-guide/failures/) | etcd failure modes | 200 | 051 L380, 052 L351, 055 L582 |
| [R170](https://etcd.io/docs/v3.6/op-guide/maintenance/) | etcd 3.6 — Maintenance and quotas | 200 | 052 L349 |
| [R171](https://etcd.io/docs/v3.6/op-guide/recovery/) | etcd disaster recovery | 200 | 004 L461, 051 L381, 052 L348, 055 L581, 072 L457, 075 L532 |
| [R172](https://etcd.io/docs/v3.6/op-guide/runtime-configuration/) | etcd 3.6 — Runtime reconfiguration | 200 | 052 L350, 072 L461 |
| [R173](https://etcd.io/docs/v3.6/op-guide/security/) | etcd transport security | 200 | 072 L460 |
| [R174](https://etcd.io/docs/v3.6/tasks/operator/how-to-check-cluster-status/) | etcd endpoint status | 200 | 004 L460, 072 L459 |
| [R175](https://etcd.io/docs/v3.6/tasks/operator/how-to-save-database/) | etcd Backup and Restore | 200 | 072 L458 |
| [R176](https://external-secrets.io/latest/) | External Secrets Operator | 200 | 037 L554 |
| [R177](https://external-secrets.io/latest/api/externalsecret/) | ExternalSecret refresh policies | 200 | 037 L558 |
| [R178](https://fluxcd.io/flux/) | Flux Documentation | 200 | 091 L635 |
| [R179](https://fluxcd.io/flux/components/kustomize/kustomizations/) | Flux Kustomization | 200 | 091 L637, 095 L685, 098 L466, 100 L396, 103 L475 |
| [R180](https://fluxcd.io/flux/components/source/gitrepositories/) | Flux GitRepository | 200 | 091 L636 |
| [R181](https://fluxcd.io/flux/security/) | Flux Security | 200 | 091 L638 |
| [R182](https://fluxcd.io/flux/security/best-practices/) | Flux security best practices | 200 | 091 L644 |
| [R183](https://focus.finops.org/docs/specification/v1-5/columns/cost-and-usage/billed-cost/) | FOCUS billed cost | 200 | 094 L442 |
| [R184](https://focus.finops.org/docs/specification/v1-5/columns/cost-and-usage/effective-cost/) | FOCUS effective cost | 200 | 094 L443 |
| [R185](https://gateway-api.sigs.k8s.io/docs/) | Gateway API documentation | [Redirect](https://gateway-api.sigs.k8s.io/docs/introduction/) → 200 | 029 L600 |
| [R186](https://gateway-api.sigs.k8s.io/geps/gep-1364/) | Gateway API status and conditions | 200 | 029 L606 |
| [R187](https://gateway-api.sigs.k8s.io/guides/http-routing/) | Gateway API HTTP routing | [Redirect](https://gateway-api.sigs.k8s.io/guides/user-guides/http-routing/) → 200 | 029 L601 |
| [R188](https://gateway-api.sigs.k8s.io/reference/api-spec/) | Gateway API specification | [Redirect](https://gateway-api.sigs.k8s.io/reference/api-spec/main/spec/) → 200 | 029 L607 |
| [R189](https://github.com/NVIDIA/k8s-device-plugin) | NVIDIA Kubernetes device plugin | 200 | 097 L514 |
| [R190](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.28.1/config/crd/bases/postgresql.cnpg.io_clusters.yaml) | CloudNativePG 1.28.1 Cluster CRD | 200 | 102 L413 |
| [R191](https://github.com/container-storage-interface/spec) | CSI specification | 200 | 034 L658 |
| [R192](https://github.com/container-storage-interface/spec/blob/master/spec.md) | CSI specification | 200 · [raw source](https://raw.githubusercontent.com/container-storage-interface/spec/master/spec.md) OK | 032 L508 |
| [R193](https://github.com/flannel-io/flannel) | Flannel installation and prerequisites | 200 | 008 L547 |
| [R194](https://github.com/google/cadvisor/blob/master/docs/storage/prometheus.md) | cAdvisor metric definitions | 200 | 057 L512 |
| [R195](https://github.com/kserve/open-inference-protocol/blob/main/specification/protocol/inference_rest.md) | Inference protocol and health endpoints | 200 | 097 L522 |
| [R196](https://github.com/kubernetes-csi/external-provisioner) | CSI external provisioner | 200 | 032 L507 |
| [R197](https://github.com/kubernetes-csi/external-snapshotter/blob/master/client/apis/volumesnapshot/v1/types.go) | Snapshot API types and restore size | 200 | 034 L657 |
| [R198](https://github.com/kubernetes-sigs/metrics-server) | Metrics Server | 200 | 057 L499 |
| [R199](https://github.com/kubernetes/autoscaler/blob/master/cluster-autoscaler/FAQ.md) | Cluster Autoscaler FAQ | 200 | 068 L505 |
| [R200](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/README.md) | VPA README and deployment guidance | 200 | 067 L480 |
| [R201](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/docs/api.md) | VPA API fields | 200 | 067 L476 |
| [R202](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/docs/quickstart.md) | Upstream update modes | 200 | 067 L477 |
| [R203](https://github.com/kubernetes/autoscaler/tree/master/cluster-autoscaler) | Cluster Autoscaler (Kubernetes Autoscaler repository) | 200 | 068 L496, 069 L574, 070 L796 |
| [R204](https://github.com/kubernetes/autoscaler/tree/master/vertical-pod-autoscaler) | Vertical Pod Autoscaler (Autoscaler repository) | 200 | 067 L479, 070 L795 |
| [R205](https://github.com/kubernetes/kube-state-metrics) | kube-state-metrics | 200 | 057 L504 |
| [R206](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/cluster/node-metrics.md) | kube-state-metrics node conditions | 200 | 057 L513, 063 L580, 068 L510 |
| [R207](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/pod-metrics.md) | kube-state-metrics Pod metrics | 200 | 063 L579, 068 L509, 094 L453 |
| [R208](https://github.com/kubernetes/kubernetes/blob/master/pkg/controller/podautoscaler/metrics/utilization.go) | Controller utilization calculation | 200 | 066 L599 |
| [R209](https://github.com/kubernetes/kubernetes/blob/master/pkg/kubelet/images/image_manager.go) | Kubelet image policy implementation | 200 | 002 L479 |
| [R210](https://github.com/open-telemetry/opentelemetry-collector-releases/releases/tag/v0.167.0) | Collector release v0.167.0 | 200 | 059 L534 |
| [R211](https://github.com/prometheus/alertmanager/blob/main/api/v2/openapi.yaml) | Alertmanager v2 schema | 200 | 058 L484 |
| [R212](https://github.com/traefik/traefik-helm-chart/blob/v43.3.1/traefik/values.yaml) | Traefik chart 43.3.1 defaults | 200 | 029 L604 |
| [R213](https://grafana.com/docs/grafana/latest/) | Grafana Documentation | 200 · reader OK | 058 L476, 060 L615 |
| [R214](https://grafana.com/docs/grafana/latest/dashboards/variables/) | Grafana Dashboard Variables | [Redirect](https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/) → 200 · reader OK | 058 L477 |
| [R215](https://grafana.com/docs/grafana/latest/datasources/prometheus/template-variables/) | Grafana Prometheus variables | 200 · reader OK | 058 L487 |
| [R216](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/) | k6 dropped iterations | 200 · reader OK | 070 L805 |
| [R217](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/) | Helm CRD lifecycle | 200 | 096 L532 |
| [R218](https://helm.sh/docs/chart_template_guide/) | Helm Template Guide | 200 | 038 L490 |
| [R219](https://helm.sh/docs/helm/helm_install/) | Helm install | 200 | 038 L485 |
| [R220](https://helm.sh/docs/helm/helm_rollback/) | Helm Rollback | 200 | 038 L492, 040 L658 |
| [R221](https://helm.sh/docs/helm/helm_uninstall/) | Helm uninstall | 200 | 038 L486 |
| [R222](https://helm.sh/docs/helm/helm_upgrade/) | Helm Upgrade | 200 | 038 L491, 040 L655 |
| [R223](https://helm.sh/docs/intro/install/) | Installing Helm | 200 | 038 L483 |
| [R224](https://helm.sh/docs/topics/charts/) | Helm Charts | 200 | 038 L489 |
| [R225](https://helm.sh/docs/topics/version_skew/) | Helm version support | 200 | 038 L484 |
| [R226](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/) | Kafka cross-cluster replication | 200 | 071 L549 |
| [R227](https://karpenter.sh/docs/) | Karpenter Documentation | 200 | 068 L497, 069 L575, 070 L797, 076 L715, 077 L636, 080 L733 |
| [R228](https://karpenter.sh/docs/concepts/disruption/) | Karpenter Disruption | 200 | 068 L500, 077 L640 |
| [R229](https://karpenter.sh/docs/concepts/nodeclaims/) | Karpenter NodeClaims | 200 | 068 L499, 077 L638, 080 L744 |
| [R230](https://karpenter.sh/docs/concepts/nodeclasses/) | Karpenter EC2NodeClasses | 200 | 077 L639 |
| [R231](https://karpenter.sh/docs/concepts/nodepools/) | Karpenter NodePools | 200 | 068 L498, 077 L637 |
| [R232](https://kind.sigs.k8s.io/docs/user/configuration/) | kind node configuration | 200 | 004 L467, 007 L488, 009 L525, 010 L592, 026 L852, 027 L866, 030 L690, 047 L556, 050 L729 |
| [R233](https://kind.sigs.k8s.io/docs/user/quick-start/) | kind quick start | 200 | 001 L248, 002 L471, 003 L422, 004 L462, 005 L606, 006 L504, 007 L487, 009 L524, 010 L593, 011 L583, 012 L636, 013 L593, 014 L550, 015 L756, 016 L684 |
| [R234](https://kubectl.docs.kubernetes.io/references/kustomize/) | Kustomize Documentation | 200 | 039 L596 |
| [R235](https://kubectl.docs.kubernetes.io/references/kustomize/kustomization/labels/) | Label transformer options | 200 | 039 L594 |
| [R236](https://kubernetes-sigs.github.io/aws-load-balancer-controller/latest/) | AWS Load Balancer Controller | 200 | 078 L629, 080 L735 |
| [R237](https://kubernetes.io/blog/2026/01/29/ingress-nginx-statement/) | Kubernetes statement on Ingress NGINX retirement | 200 | 029 L603 |
| [R238](https://kubernetes.io/docs/concepts/architecture/) | Cluster components | 200 | 001 L245, 003 L414, 004 L468 |
| [R239](https://kubernetes.io/docs/concepts/architecture/control-plane-node-communication/) | Control plane and node communication | 200 | 003 L415 |
| [R240](https://kubernetes.io/docs/concepts/architecture/controller/) | Controller pattern | 200 | 096 L525 |
| [R241](https://kubernetes.io/docs/concepts/architecture/garbage-collection/) | Garbage collection and blocking references | 200 | 014 L542 |
| [R242](https://kubernetes.io/docs/concepts/architecture/leases/) | Lease API | 200 | 046 L372, 051 L377, 055 L586, 064 L576, 096 L531 |
| [R243](https://kubernetes.io/docs/concepts/architecture/nodes/) | Node conditions and heartbeats | 200 | 004 L453, 046 L362, 047 L557, 050 L733 |
| [R244](https://kubernetes.io/docs/concepts/cluster-administration/) | Kubernetes Disaster Recovery Considerations | 200 | 074 L548 |
| [R245](https://kubernetes.io/docs/concepts/cluster-administration/cluster-autoscaling/) | Kubernetes Cluster Autoscaling | [Redirect](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/) → 200 | 082 L610 |
| [R246](https://kubernetes.io/docs/concepts/cluster-administration/kube-state-metrics/) | Kubernetes object state metrics | 200 | 056 L470 |
| [R247](https://kubernetes.io/docs/concepts/cluster-administration/logging/) | Container log retention | 200 | 056 L464 |
| [R248](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/) | Kubernetes Cluster Autoscaling | 200 | 054 L514, 066 L595, 068 L504, 094 L448 |
| [R249](https://kubernetes.io/docs/concepts/cluster-administration/observability/) | Kubernetes Observability | 200 | 056 L456, 059 L527, 060 L610, 061 L511, 065 L740, 070 L801 |
| [R250](https://kubernetes.io/docs/concepts/configuration/configmap/) | ConfigMap consumption | 200 | 005 L601, 036 L599, 037 L555, 039 L597, 040 L650, 062 L628 |
| [R251](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/) | Kubernetes probes | [Redirect](https://kubernetes.io/docs/concepts/workloads/pods/probes/) → 200 | 105 L367 |
| [R252](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) | Resource requests and limits | 200 | 002 L474, 016 L679, 021 L736, 024 L903, 025 L1020, 046 L367, 056 L467, 061 L521, 063 L571, 066 L592, 067 L481, 068 L502, 069 L568, 070 L798, 094 L446, 097 L512, 103 L466 |
| [R253](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/) | Kubeconfig merging and trust | 200 | 006 L497, 098 L455 |
| [R254](https://kubernetes.io/docs/concepts/configuration/secret/) | Kubernetes Secrets | 200 | 036 L600, 037 L550, 040 L651, 062 L629 |
| [R255](https://kubernetes.io/docs/concepts/containers/container-lifecycle-hooks/) | Container Lifecycle Hooks | 200 | 053 L499 |
| [R256](https://kubernetes.io/docs/concepts/containers/cri/) | Container Runtime Interface | 200 | 002 L472 |
| [R257](https://kubernetes.io/docs/concepts/containers/images/) | Image identity and pull policy | 200 | 002 L470, 038 L487, 040 L654, 044 L511, 045 L727, 062 L623, 065 L748 |
| [R258](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/apiserver-aggregation/) | Aggregation layer | 200 | 011 L578 |
| [R259](https://kubernetes.io/docs/concepts/extend-kubernetes/api-extension/custom-resources/) | Custom resources | 200 | 011 L577, 096 L522 |
| [R260](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/device-plugins/) | Device plugins | 200 | 097 L508 |
| [R261](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/network-plugins/) | Network plugin integration | 200 | 026 L846 |
| [R262](https://kubernetes.io/docs/concepts/extend-kubernetes/operator/) | Operator pattern | 200 | 096 L526 |
| [R263](https://kubernetes.io/docs/concepts/overview/components/) | Kubernetes Components | 200 | 051 L376 |
| [R264](https://kubernetes.io/docs/concepts/overview/kubernetes-api/) | Discovery and OpenAPI | 200 | 011 L571 |
| [R265](https://kubernetes.io/docs/concepts/overview/working-with-objects/annotations/) | Annotations | 200 | 012 L624 |
| [R266](https://kubernetes.io/docs/concepts/overview/working-with-objects/common-labels/) | Recommended labels | 200 | 012 L625 |
| [R267](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/) | Field selectors | 200 | 013 L590, 046 L370, 056 L463, 060 L622, 061 L515, 062 L632, 063 L575, 065 L742 |
| [R268](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/) | Finalizers | 200 | 005 L602, 014 L541, 015 L749, 096 L528 |
| [R269](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/) | Labels and selectors | 200 | 005 L604, 012 L623, 022 L777 |
| [R270](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/) | Object names and UIDs | 200 | 005 L595 |
| [R271](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/) | Namespaces | 200 | 006 L503, 012 L622, 044 L512 |
| [R272](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/) | Owner references | 200 | 003 L421, 014 L543, 015 L755, 096 L527 |
| [R273](https://kubernetes.io/docs/concepts/policy/limit-range/) | Limit ranges | 200 | 012 L627, 015 L746, 024 L906, 025 L1021, 093 L678 |
| [R274](https://kubernetes.io/docs/concepts/policy/resource-quotas/) | Resource quotas | 200 | 012 L626, 015 L745, 021 L738, 024 L907, 025 L1022, 056 L469, 061 L518, 063 L577, 066 L598, 093 L677, 094 L450, 095 L690, 097 L511 |
| [R275](https://kubernetes.io/docs/concepts/resource-management/effective-pod-requests-limits/) | Effective Pod requests and limits | 200 | 069 L576 |
| [R276](https://kubernetes.io/docs/concepts/scheduling-eviction/) | Scheduling, Preemption and Eviction | 200 | 069 L572 |
| [R277](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/) | API-initiated eviction | 200 | 047 L554, 050 L731, 053 L493, 055 L583, 104 L523 |
| [R278](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/) | Node selection | 200 | 003 L420, 010 L585, 021 L732, 022 L776, 023 L874, 025 L1017, 033 L607, 054 L509, 063 L572, 077 L643, 103 L467, 104 L524 |
| [R279](https://kubernetes.io/docs/concepts/scheduling-eviction/dynamic-resource-allocation/) | Dynamic Resource Allocation | [Redirect](https://kubernetes.io/docs/concepts/resource-management/dynamic-resource-allocation/) → 200 | 097 L509 |
| [R280](https://kubernetes.io/docs/concepts/scheduling-eviction/kube-scheduler/) | Kubernetes scheduler | 200 | 021 L731, 068 L501 |
| [R281](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/) | Node-pressure eviction | 200 | 024 L905, 025 L1024, 046 L365, 056 L465, 061 L514, 063 L569, 065 L738, 069 L570, 070 L799 |
| [R282](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-priority-preemption/) | Priority and preemption | 200 | 021 L735 |
| [R283](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-scheduling-readiness/) | Pod scheduling readiness | 200 | 021 L734, 092 L457 |
| [R284](https://kubernetes.io/docs/concepts/scheduling-eviction/scheduler-perf-tuning/) | Scheduler performance tuning | 200 | 021 L741 |
| [R285](https://kubernetes.io/docs/concepts/scheduling-eviction/scheduling-framework/) | Scheduling framework | 200 | 021 L730 |
| [R286](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/) | Taints and tolerations | 200 | 004 L454, 021 L733, 022 L781, 023 L871, 025 L1018, 046 L366, 047 L558, 097 L510 |
| [R287](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/) | Pod topology spread constraints | 200 | 022 L779, 023 L872, 025 L1019, 054 L508, 055 L578, 082 L619, 101 L547 |
| [R288](https://kubernetes.io/docs/concepts/security/controlling-access/) | API access controls | 200 | 006 L502 |
| [R289](https://kubernetes.io/docs/concepts/security/multi-tenancy/) | Multi-tenancy | 200 | 093 L674 |
| [R290](https://kubernetes.io/docs/concepts/security/pod-security-admission/) | Pod Security Admission | 200 | 043 L445, 044 L510, 045 L725, 093 L679, 095 L691, 101 L542, 105 L370 |
| [R291](https://kubernetes.io/docs/concepts/security/pod-security-standards/) | Pod Security Standards | 200 | 043 L444, 045 L724, 079 L580, 084 L602, 093 L680, 101 L543 |
| [R292](https://kubernetes.io/docs/concepts/security/rbac-good-practices/) | RBAC good practices | 200 | 041 L513, 049 L360, 093 L676, 095 L689 |
| [R293](https://kubernetes.io/docs/concepts/security/secrets-good-practices/) | Good Practices for Kubernetes Secrets | 200 | 036 L602, 037 L551 |
| [R294](https://kubernetes.io/docs/concepts/security/service-accounts/) | Kubernetes ServiceAccounts | 200 | 041 L517, 042 L519, 045 L723 |
| [R295](https://kubernetes.io/docs/concepts/services-networking/) | Kubernetes network model | 200 | 009 L516, 026 L841 |
| [R296](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/) | DNS for Services and Pods | 200 | 007 L492, 009 L517, 010 L589, 019 L876, 026 L844, 027 L862, 028 L824, 030 L687, 055 L587, 064 L566, 093 L682, 103 L469, 105 L373 |
| [R297](https://kubernetes.io/docs/concepts/services-networking/dual-stack/) | IPv4 and IPv6 dual-stack | 200 | 027 L863 |
| [R298](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/) | EndpointSlice conditions | 200 | 001 L249, 009 L519, 010 L588, 012 L628, 015 L747, 016 L678, 017 L749, 018 L714, 020 L1142, 025 L1025, 026 L843, 027 L860, 053 L501, 055 L584, 061 L517, 062 L634, 064 L571, 065 L744, 083 L737, 098 L461, 099 L440, 100 L391, 103 L470 |
| [R299](https://kubernetes.io/docs/concepts/services-networking/gateway/) | Gateway API | 200 | 101 L552 |
| [R300](https://kubernetes.io/docs/concepts/services-networking/ingress-controllers/) | Kubernetes Ingress Controllers | 200 | 029 L599 |
| [R301](https://kubernetes.io/docs/concepts/services-networking/ingress/) | Kubernetes Ingress | 200 | 029 L598, 078 L633 |
| [R302](https://kubernetes.io/docs/concepts/services-networking/network-policies/) | NetworkPolicy enforcement | 200 | 009 L522, 012 L630, 026 L845, 030 L686, 061 L523, 064 L568, 083 L738, 093 L681, 095 L688, 098 L460, 101 L544, 103 L471, 105 L369 |
| [R303](https://kubernetes.io/docs/concepts/services-networking/service/) | Services | 200 | 001 L244, 007 L490, 009 L520, 012 L629, 015 L748, 026 L842, 027 L859, 029 L602, 030 L688, 064 L567, 070 L803, 078 L632, 083 L732, 088 L748, 098 L459 |
| [R304](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) | Persistent volumes and reclaim policies | 200 | 019 L875, 020 L1150, 031 L547, 032 L504, 034 L653, 035 L654, 047 L560, 054 L511, 055 L580, 069 L573, 071 L539, 073 L589, 074 L547, 075 L524, 078 L634, 080 L741, 083 L733, 088 L749, 094 L451, 103 L472 |
| [R305](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#access-modes) | Kubernetes Persistent Volumes and access modes | 200 · fragment OK | 033 L604 |
| [R306](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#volume-mode) | Volume modes | 200 · fragment OK | 033 L608 |
| [R307](https://kubernetes.io/docs/concepts/storage/projected-volumes/) | Projected volumes | 200 | 036 L604, 042 L521 |
| [R308](https://kubernetes.io/docs/concepts/storage/storage-classes/) | Storage Classes | 200 | 031 L548, 032 L503, 033 L605, 034 L655, 035 L655, 054 L510, 061 L520, 063 L578, 069 L581, 071 L540, 073 L590, 074 L542, 078 L635, 080 L743, 083 L734, 085 L838, 088 L750, 090 L869, 101 L545, 102 L412, 103 L473 |
| [R309](https://kubernetes.io/docs/concepts/storage/volume-pvc-datasource/) | CSI volume cloning | 200 | 034 L656 |
| [R310](https://kubernetes.io/docs/concepts/storage/volume-snapshots/) | Kubernetes volume snapshots | 200 | 034 L654, 035 L656, 071 L539, 073 L588, 074 L546, 075 L523, 100 L401, 101 L546, 105 L374 |
| [R311](https://kubernetes.io/docs/concepts/storage/volumes/) | Pod volumes and emptyDir | 200 | 019 L879, 031 L546, 035 L657 |
| [R312](https://kubernetes.io/docs/concepts/storage/volumes/#csi) | CSI Volumes | 200 · fragment OK | 031 L551 |
| [R313](https://kubernetes.io/docs/concepts/storage/volumes/#read-only-mounts) | Read-only mounts | 200 · fragment OK | 033 L606 |
| [R314](https://kubernetes.io/docs/concepts/workloads/autoscaling/) | Kubernetes Autoscaling | 200 | 067 L478 |
| [R315](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) | Horizontal Pod Autoscaling | 200 | 090 L865, 094 L447 |
| [R316](https://kubernetes.io/docs/concepts/workloads/autoscaling/vertical-pod-autoscale/) | Kubernetes vertical autoscaling | 200 | 067 L475 |
| [R317](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/) | CronJobs and missed schedules | 200 | 019 L874, 020 L1149 |
| [R318](https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/) | DaemonSet scheduling | 200 | 019 L872, 020 L1147, 023 L876 |
| [R319](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) | Deployments | 200 | 001 L241, 003 L418, 005 L600, 010 L582, 011 L579, 012 L632, 013 L589, 015 L754, 017 L748, 018 L712, 020 L1141, 022 L780, 023 L877, 037 L556, 038 L488, 039 L595, 040 L659, 061 L519, 062 L637, 065 L747, 066 L597, 070 L802, 095 L694, 099 L435, 100 L392, 103 L465 |
| [R320](https://kubernetes.io/docs/concepts/workloads/controllers/job/) | Jobs and retry behavior | 200 | 019 L873, 020 L1148 |
| [R321](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/) | ReplicaSets | 200 | 001 L247, 007 L491, 014 L547, 016 L681, 018 L713 |
| [R322](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) | StatefulSet identity and rollback | 200 | 019 L871, 020 L1146, 028 L827, 047 L559, 053 L502, 054 L513 |
| [R323](https://kubernetes.io/docs/concepts/workloads/controllers/ttlafterfinished/) | Finished Job cleanup | 200 | 019 L877 |
| [R324](https://kubernetes.io/docs/concepts/workloads/pods/) | Pods and shared resources | 200 | 016 L675, 021 L740 |
| [R325](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) | Pod disruptions | 200 | 004 L455, 010 L586, 016 L682, 018 L718, 036 L606, 046 L368, 047 L552, 050 L735, 053 L497, 054 L512, 055 L577, 062 L635, 065 L749, 066 L594, 067 L483, 068 L503, 070 L800, 077 L642, 082 L612, 085 L839, 087 L614, 094 L454, 098 L463, 101 L548, 102 L411, 103 L468, 105 L368 |
| [R326](https://kubernetes.io/docs/concepts/workloads/pods/downward-api/) | Downward API and Pod identity | 200 | 031 L549 |
| [R327](https://kubernetes.io/docs/concepts/workloads/pods/init-containers/) | Init containers | 200 | 017 L744, 020 L1144 |
| [R328](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) | Pod lifecycles and identity | 200 | 001 L242, 003 L419, 004 L458, 009 L523, 016 L676, 017 L751, 035 L658, 053 L498, 055 L579, 056 L466, 060 L625, 061 L513, 062 L626, 063 L568, 065 L739, 066 L593, 080 L746 |
| [R329](https://kubernetes.io/docs/concepts/workloads/pods/pod-qos/) | Pod QoS | 200 | 024 L904, 063 L570 |
| [R330](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/) | Termination of Pods | 200 | 053 L491 |
| [R331](https://kubernetes.io/docs/concepts/workloads/pods/probes/) | Startup, readiness and liveness probes | 200 | 016 L677, 017 L746, 020 L1145, 097 L513 |
| [R332](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/) | Native sidecar lifecycle and resources | 200 | 017 L745 |
| [R333](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/) | Namespace lifecycle admission | 200 | 005 L607, 011 L574, 022 L778, 023 L878, 041 L512, 044 L509, 064 L572, 065 L745 |
| [R334](https://kubernetes.io/docs/reference/access-authn-authz/authentication/) | Kubernetes Authentication | 200 | 041 L514, 042 L523 |
| [R335](https://kubernetes.io/docs/reference/access-authn-authz/authorization/) | Authorization verbs | 200 | 011 L573, 041 L515, 101 L541, 105 L371 |
| [R336](https://kubernetes.io/docs/reference/access-authn-authz/certificate-signing-requests/) | Certificate Signing Requests | 200 | 049 L355 |
| [R337](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/) | Admission webhook behavior | 200 | 048 L388, 049 L357, 050 L732, 064 L573, 092 L454, 104 L517 |
| [R338](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) | Role bindings and additive permissions | 200 | 012 L631, 036 L603, 037 L552, 041 L516, 042 L524, 045 L722, 079 L579, 084 L601, 089 L589, 093 L675, 096 L530 |
| [R339](https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/) | ServiceAccount administration | 200 | 042 L522, 062 L631 |
| [R340](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/) | ValidatingAdmissionPolicy | 200 | 044 L508, 045 L726, 100 L394 |
| [R341](https://kubernetes.io/docs/reference/command-line-tools-reference/kube-scheduler/) | Scheduler leader election | 200 | 021 L739 |
| [R342](https://kubernetes.io/docs/reference/command-line-tools-reference/kubelet/) | Kubelet | 200 | 046 L364 |
| [R343](https://kubernetes.io/docs/reference/config-api/kubeconfig.v1/) | Kubeconfig TLS options | 200 | 049 L358 |
| [R344](https://kubernetes.io/docs/reference/deprecation-policy/) | Kubernetes deprecation signals | 200 | 048 L386 |
| [R345](https://kubernetes.io/docs/reference/instrumentation/metrics/) | Kubernetes metrics reference | 200 | 064 L574, 065 L746, 069 L577, 094 L455 |
| [R346](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_api-resources/) | Resource discovery options | 200 | 011 L581 |
| [R347](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_apply/) | kubectl apply options | 200 | 005 L605, 011 L576, 099 L430 |
| [R348](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/) | Check authorization | 200 | 006 L498, 011 L584, 013 L583, 041 L518, 053 L496, 056 L468, 057 L510, 061 L522, 062 L638, 079 L588, 084 L607, 089 L600, 093 L684, 096 L529, 098 L457, 099 L434 |
| [R349](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_whoami/) | Inspect authenticated identity | 200 | 006 L499, 098 L456 |
| [R350](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_set-context/) | Edit context entries | 200 | 006 L500 |
| [R351](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_config/kubectl_config_view/) | Configuration output and redaction | 200 | 006 L501 |
| [R352](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_job/) | Creating a Job from a CronJob | 200 | 019 L878 |
| [R353](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_debug/) | Debug containers | 200 | 013 L586 |
| [R354](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_delete/) | Delete options and waiting | 200 | 014 L544 |
| [R355](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/) | kubectl diff and exit codes | 200 | 005 L598, 011 L575, 013 L579, 015 L750, 039 L598, 099 L429 |
| [R356](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/) | kubectl drain flags | 200 | 010 L584, 019 L880, 047 L553, 050 L730, 053 L495, 099 L433 |
| [R357](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_get/) | kubectl get output options | 200 | 005 L603, 013 L577, 015 L751 |
| [R358](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/) | Logs and prefixes | 200 | 013 L578, 056 L459, 060 L623, 061 L516, 063 L576, 065 L743 |
| [R359](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/) | Patch files | 200 | 010 L590, 012 L634, 013 L580, 014 L545, 015 L752, 027 L865, 062 L633 |
| [R360](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/) | Port forwarding | 200 | 001 L243, 002 L475, 007 L489, 013 L581 |
| [R361](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_status/) | Rollout status | 200 | 018 L716, 099 L431, 100 L400 |
| [R362](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/) | Rollout undo | 200 | 010 L591, 013 L587, 018 L715, 020 L1143, 099 L432 |
| [R363](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_run/) | kubectl run | 200 | 007 L494 |
| [R364](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_scale/) | Scaling preconditions | 200 | 011 L582, 013 L584 |
| [R365](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_taint/) | kubectl taint | 200 | 023 L875 |
| [R366](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/) | Resource metrics | 200 | 013 L585, 056 L458, 094 L449, 098 L464, 101 L550, 104 L525 |
| [R367](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/) | kubectl wait conditions | 200 | 003 L426, 007 L495, 013 L582, 016 L683, 031 L550 |
| [R368](https://kubernetes.io/docs/reference/kubectl/jsonpath/) | JSONPath on Windows | 200 | 013 L592 |
| [R369](https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/event-v1/) | Kubernetes Events | [Redirect](https://kubernetes.io/docs/reference/kubernetes-api/core/event-v1/) → 200 | 056 L461 |
| [R370](https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/namespace-v1/) | Namespace API | [Redirect](https://kubernetes.io/docs/reference/kubernetes-api/core/namespace-v1/) → 200 | 014 L548 |
| [R371](https://kubernetes.io/docs/reference/kubernetes-api/policy-resources/pod-disruption-budget-v1/) | PDB API fields | [Redirect](https://kubernetes.io/docs/reference/kubernetes-api/policy/pod-disruption-budget-v1/) → 200 | 053 L494 |
| [R372](https://kubernetes.io/docs/reference/kubernetes-api/storage/csi-driver-v1/) | CSIDriver API | 200 | 032 L505 |
| [R373](https://kubernetes.io/docs/reference/kubernetes-api/storage/csi-node-v1/) | CSINode API | 200 | 032 L506 |
| [R374](https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/horizontal-pod-autoscaler-v2/) | HPA v2 API fields | [Redirect](https://kubernetes.io/docs/reference/kubernetes-api/autoscaling/horizontal-pod-autoscaler-v2/) → 200 | 066 L596 |
| [R375](https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/pod-v1/) | Pod API and namespace selection | [Redirect](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/) → 200 | 022 L782, 023 L873 |
| [R376](https://kubernetes.io/docs/reference/networking/ports-and-protocols/) | Required ports | 200 | 008 L543 |
| [R377](https://kubernetes.io/docs/reference/networking/virtual-ips/) | Virtual IPs and Service proxies | 200 | 027 L861 |
| [R378](https://kubernetes.io/docs/reference/node/node-status/) | Node Status | 200 | 046 L363, 064 L569 |
| [R379](https://kubernetes.io/docs/reference/scheduling/config/) | Scheduler profiles | 200 | 021 L737 |
| [R380](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-config/) | kubeadm image configuration | 200 | 008 L549 |
| [R381](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-init/) | kubeadm init | 200 | 008 L539 |
| [R382](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-join/) | Worker discovery and join | 200 | 008 L540 |
| [R383](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-reset/) | Reset limitations | 200 | 008 L542 |
| [R384](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-token/) | Bootstrap token lifecycle | 200 | 008 L541 |
| [R385](https://kubernetes.io/docs/reference/using-api/api-concepts/) | API dry runs and authorization | 200 | 005 L596, 010 L587, 011 L572, 012 L633, 013 L591, 014 L546, 015 L753, 016 L680, 017 L750, 018 L717, 020 L1151, 024 L911, 025 L1026, 099 L437 |
| [R386](https://kubernetes.io/docs/reference/using-api/deprecation-guide/) | API deprecation guide | 200 | 011 L580, 048 L133, 048 L384, 050 L737, 104 L515 |
| [R387](https://kubernetes.io/docs/reference/using-api/health-checks/) | API health endpoints | 200 | 003 L416, 004 L456, 051 L378, 055 L585, 064 L570 |
| [R388](https://kubernetes.io/docs/reference/using-api/server-side-apply/) | Server-side apply and conflicts | 200 | 005 L597, 013 L588, 018 L719 |
| [R389](https://kubernetes.io/docs/setup/best-practices/certificates/) | Kubernetes certificate paths | 200 | 004 L469, 049 L354, 050 L738 |
| [R390](https://kubernetes.io/docs/setup/best-practices/multiple-zones/) | Running in multiple zones | 200 | 054 L506 |
| [R391](https://kubernetes.io/docs/setup/production-environment/) | Production environments | 200 | 101 L540 |
| [R392](https://kubernetes.io/docs/setup/production-environment/container-runtimes/) | Runtime configuration and dockershim removal | 200 | 002 L478, 008 L538, 009 L514 |
| [R393](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/create-cluster-kubeadm/) | Creating a kubeadm cluster | 200 | 008 L537 |
| [R394](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/) | Kubernetes HA Topology Options | 200 | 051 L373, 052 L347, 055 L575, 072 L464 |
| [R395](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/high-availability/) | Creating Highly Available Clusters with kubeadm | 200 | 051 L374 |
| [R396](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/install-kubeadm/) | Installing kubeadm | 200 | 008 L536 |
| [R397](https://kubernetes.io/docs/setup/release/version-skew-policy/) | Version skew policy | [Redirect](https://kubernetes.io/releases/version-skew-policy/) → 200 | 006 L496, 008 L545, 098 L458, 101 L549, 104 L514, 105 L372 |
| [R398](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/) | Operating etcd for Kubernetes | 200 | 004 L457, 051 L375, 052 L346, 055 L576, 071 L541, 072 L462, 104 L529 |
| [R399](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/) | DNS troubleshooting | 200 | 008 L546, 009 L518, 028 L825, 064 L565, 065 L741 |
| [R400](https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/) | Kubernetes Encryption at Rest | 200 | 072 L463 |
| [R401](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-certs/) | Kubeadm Certificate Management | 200 | 049 L356, 050 L739 |
| [R402](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/) | kubeadm | 200 | 048 L309, 048 L385, 104 L521 |
| [R403](https://kubernetes.io/docs/tasks/administer-cluster/manage-resources/cpu-constraint-namespace/) | CPU constraints | 200 | 101 L553 |
| [R404](https://kubernetes.io/docs/tasks/administer-cluster/manage-resources/cpu-default-namespace/) | CPU defaults at admission | 200 | 012 L635 |
| [R405](https://kubernetes.io/docs/tasks/administer-cluster/nodelocaldns/) | NodeLocal DNSCache | 200 | 009 L521, 028 L826, 064 L575, 093 L685 |
| [R406](https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/) | Node allocatable | 200 | 024 L908, 054 L507, 069 L569 |
| [R407](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/) | Safe node drains | 200 | 010 L583, 047 L551, 048 L390, 050 L734, 053 L500, 099 L436, 100 L393, 103 L474, 104 L522 |
| [R408](https://kubernetes.io/docs/tasks/administer-cluster/use-cascading-deletion/) | Cascading deletion | 200 | 014 L549 |
| [R409](https://kubernetes.io/docs/tasks/configure-pod-container/assign-cpu-resource/) | CPU requests and limits | 200 | 024 L912 |
| [R410](https://kubernetes.io/docs/tasks/configure-pod-container/assign-memory-resource/) | Memory limit exercises | 200 | 024 L909, 025 L1023 |
| [R411](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/) | Configuring and timing probes | 200 | 017 L747, 027 L864, 062 L627, 063 L574 |
| [R412](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/) | ServiceAccount Token Projection | 200 | 042 L520, 093 L683, 101 L551 |
| [R413](https://kubernetes.io/docs/tasks/configure-pod-container/enforce-standards-namespace-labels/) | Pod Security Admission Namespace Labels | 200 | 043 L447 |
| [R414](https://kubernetes.io/docs/tasks/configure-pod-container/pull-image-private-registry/) | Pull an Image from a Private Registry | 200 | 062 L624 |
| [R415](https://kubernetes.io/docs/tasks/configure-pod-container/resize-container-resources/) | In-place container resize | 200 | 024 L910, 067 L484 |
| [R416](https://kubernetes.io/docs/tasks/configure-pod-container/security-context/) | Configure a Security Context | 200 | 043 L446, 045 L729 |
| [R417](https://kubernetes.io/docs/tasks/configure-pod-container/static-pod/) | Static and mirror Pods | 200 | 003 L417 |
| [R418](https://kubernetes.io/docs/tasks/debug/) | Kubernetes Troubleshooting | 200 | 061 L507, 062 L630, 065 L734 |
| [R419](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/) | Debug Pods | 200 | 061 L508, 063 L573, 065 L735 |
| [R420](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/) | Debug Running Pods | 200 | 056 L460, 062 L625 |
| [R421](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/) | Debug Services | 200 | 061 L509, 064 L564, 065 L736 |
| [R422](https://kubernetes.io/docs/tasks/debug/debug-cluster/) | Debug Cluster | 200 | 061 L510, 064 L563, 065 L737 |
| [R423](https://kubernetes.io/docs/tasks/debug/debug-cluster/crictl/) | Debugging with crictl | 200 | 002 L476, 008 L544, 009 L515 |
| [R424](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/) | Resource Metrics Pipeline | 200 | 056 L457, 057 L498, 060 L611, 061 L512, 066 L591 |
| [R425](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definition-versioning/) | CRD versions and stored data | 200 | 048 L387, 096 L524, 104 L516 |
| [R426](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/) | CRD schemas and subresources | 200 | 096 L523 |
| [R427](https://kubernetes.io/docs/tasks/inject-data-application/define-command-argument-container/) | Container command and arguments | 200 | 062 L636 |
| [R428](https://kubernetes.io/docs/tasks/inject-data-application/define-environment-variable-container/) | Environment variable definitions | 200 | 036 L605 |
| [R429](https://kubernetes.io/docs/tasks/inject-data-application/distribute-credentials-secure/) | Distribute Credentials Securely Using Secrets | 200 | 036 L601, 040 L653 |
| [R430](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/) | Kubernetes GPU scheduling | 200 | 097 L507, 100 L395 |
| [R431](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/declarative-config/) | Declarative configuration | 200 | 005 L599 |
| [R432](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/) | Kubernetes Declarative Management with Kustomize | 200 | 039 L593, 040 L652, 091 L639, 095 L692, 098 L462 |
| [R433](https://kubernetes.io/docs/tasks/run-application/configure-pdb/) | Configuring a disruption budget | 200 | 047 L555, 053 L492, 082 L618, 087 L624, 090 L866 |
| [R434](https://kubernetes.io/docs/tasks/run-application/force-delete-stateful-set-pod/) | StatefulSet force deletion risks | 200 | 046 L369 |
| [R435](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale-walkthrough/) | HPA Walkthrough | 200 | 066 L590 |
| [R436](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/) | Horizontal Pod autoscaling | [Redirect](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) → 200 | 018 L720, 066 L589, 067 L482, 069 L571, 070 L794, 082 L611, 087 L613 |
| [R437](https://kubernetes.io/docs/tasks/tls/certificate-rotation/) | Kubelet client certificate rotation | 200 | 049 L359 |
| [R438](https://kubernetes.io/docs/tasks/tools/) | Kubernetes tools | 200 | 007 L493 |
| [R439](https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/) | Install kubectl on Windows | 200 | 001 L246, 006 L495 |
| [R440](https://kubernetes.io/releases/) | Supported Kubernetes releases | 200 | 008 L548 |
| [R441](https://kubernetes.io/releases/version-skew-policy/) | Version skew policy | 200 | 046 L371, 048 L30, 048 L383, 050 L736, 079 L581, 084 L603 |
| [R442](https://kyverno.io/docs/) | Kyverno | [Redirect](https://kyverno.io/docs/introduction/) → 200 | 044 L515 |
| [R443](https://kyverno.io/docs/guides/reports/) | Kyverno policy reports | 200 | 092 L448 |
| [R444](https://kyverno.io/docs/installation/installation/) | official installation guide | 200 | 092 L83, 092 L449 |
| [R445](https://kyverno.io/docs/kyverno-cli/reference/kyverno_apply/) | Kyverno CLI apply | 200 | 092 L456 |
| [R446](https://kyverno.io/docs/policy-types/validating-policy/) | Kyverno ValidatingPolicy | 200 | 092 L447, 095 L686 |
| [R447](https://learn.microsoft.com/en-us/azure/aks/) | Azure AKS Documentation | 200 | 072 L466, 081 L645, 085 L819 |
| [R448](https://learn.microsoft.com/en-us/azure/aks/app-routing) | AKS application routing lifecycle | 200 | 083 L736 |
| [R449](https://learn.microsoft.com/en-us/azure/aks/auto-upgrade-cluster) | AKS automatic upgrades | 200 | 004 L465 |
| [R450](https://learn.microsoft.com/en-us/azure/aks/azure-cni-overlay) | Azure CNI Overlay | 200 | 064 L580, 069 L580, 081 L648, 083 L725 |
| [R451](https://learn.microsoft.com/en-us/azure/aks/azure-files-aks) | AKS Azure Files CSI | 200 | 083 L731 |
| [R452](https://learn.microsoft.com/en-us/azure/aks/best-practices) | AKS Best Practices | 200 | 085 L820 |
| [R453](https://learn.microsoft.com/en-us/azure/aks/certificate-rotation) | AKS certificate rotation | 200 | 049 L294 |
| [R454](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler) | AKS Cluster Autoscaler | 200 | 082 L605, 085 L822 |
| [R455](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler-overview) | AKS autoscaler behavior and zones | 200 | 082 L615, 085 L836 |
| [R456](https://learn.microsoft.com/en-us/azure/aks/concepts-cluster-authorization) | AKS cluster authorization | 200 | 084 L611, 085 L835 |
| [R457](https://learn.microsoft.com/en-us/azure/aks/concepts-clusters-workloads) | AKS Concepts | [Redirect](https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts) → 200 | 081 L646 |
| [R458](https://learn.microsoft.com/en-us/azure/aks/concepts-network) | AKS networking | 200 | 026 L849, 081 L647, 082 L609, 083 L724, 085 L823 |
| [R459](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ip-address-planning) | AKS address planning | 200 | 081 L657, 082 L616, 083 L735, 085 L831 |
| [R460](https://learn.microsoft.com/en-us/azure/aks/concepts-storage) | Azure AKS Storage | 200 | 073 L592, 081 L654, 083 L729, 085 L825 |
| [R461](https://learn.microsoft.com/en-us/azure/aks/control-kubeconfig-access) | Kubeconfig access | 200 | 081 L661, 084 L606 |
| [R462](https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts) | AKS core concepts | 200 | 003 L424 |
| [R463](https://learn.microsoft.com/en-us/azure/aks/create-volume-azure-disk) | AKS Azure Disks CSI | 200 | 083 L730, 085 L833 |
| [R464](https://learn.microsoft.com/en-us/azure/aks/csi-secrets-store-configuration-options) | CSI rotation and application reload | 200 | 084 L604, 085 L834 |
| [R465](https://learn.microsoft.com/en-us/azure/aks/csi-secrets-store-driver) | AKS Key Vault Secrets Store CSI | 200 | 084 L597, 085 L830 |
| [R466](https://learn.microsoft.com/en-us/azure/aks/enable-authentication-microsoft-entra-id) | AKS Microsoft Entra Integration | [Redirect](https://learn.microsoft.com/en-us/azure/aks/entra-id-control-plane-authentication) → 200 | 081 L651, 084 L593, 085 L826 |
| [R467](https://learn.microsoft.com/en-us/azure/aks/internal-lb) | AKS Internal Load Balancer | 200 | 083 L727, 085 L824 |
| [R468](https://learn.microsoft.com/en-us/azure/aks/kubelogin-authentication) | AKS kubelogin | 200 | 006 L509 |
| [R469](https://learn.microsoft.com/en-us/azure/aks/load-balancer-standard) | AKS Configure Load Balancer | 200 | 083 L726 |
| [R470](https://learn.microsoft.com/en-us/azure/aks/manage-azure-rbac) | Azure RBAC for Kubernetes | [Redirect](https://learn.microsoft.com/en-us/azure/aks/entra-id-authorization) → 200 | 081 L662, 084 L594 |
| [R471](https://learn.microsoft.com/en-us/azure/aks/monitor-aks) | AKS monitoring | 200 | 064 L578, 081 L664, 084 L598, 085 L828 |
| [R472](https://learn.microsoft.com/en-us/azure/aks/node-auto-provisioning) | AKS node auto-provisioning | 200 | 068 L507 |
| [R473](https://learn.microsoft.com/en-us/azure/aks/node-image-upgrade) | AKS Node Image Upgrades | [Redirect](https://learn.microsoft.com/en-us/azure/aks/upgrade-node-image) → 200 | 082 L607 |
| [R474](https://learn.microsoft.com/en-us/azure/aks/operator-best-practices-multi-region) | Azure AKS Business Continuity and DR | [Redirect](https://learn.microsoft.com/en-us/azure/aks/reliability-multi-region-deployment-models) → 200 | 074 L550, 075 L534 |
| [R475](https://learn.microsoft.com/en-us/azure/aks/private-clusters) | AKS Private Clusters | 200 | 081 L649 |
| [R476](https://learn.microsoft.com/en-us/azure/aks/roll-back-node-pool-version) | AKS node pool rollback | 200 | 084 L612, 085 L832 |
| [R477](https://learn.microsoft.com/en-us/azure/aks/spot-node-pool) | AKS Spot Node Pools | 200 | 082 L606 |
| [R478](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-cluster) | AKS Upgrade Cluster | [Redirect](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane) → 200 | 082 L608, 104 L519 |
| [R479](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane) | AKS Upgrade Cluster | 200 | 084 L599, 085 L829 |
| [R480](https://learn.microsoft.com/en-us/azure/aks/upgrade-cluster) | Azure AKS | [Redirect](https://learn.microsoft.com/en-us/azure/aks/upgrade-options) → 200 | 048 L307, 048 L392, 050 L741 |
| [R481](https://learn.microsoft.com/en-us/azure/aks/upgrade-node-image) | AKS Node Image Upgrade | 200 | 084 L600 |
| [R482](https://learn.microsoft.com/en-us/azure/aks/upgrade-options) | AKS upgrade options | 200 | 082 L617 |
| [R483](https://learn.microsoft.com/en-us/azure/aks/use-labels) | AKS node labels | 200 | 082 L620 |
| [R484](https://learn.microsoft.com/en-us/azure/aks/use-managed-identity) | AKS Managed Identities | [Redirect](https://learn.microsoft.com/en-us/azure/aks/managed-identity-overview) → 200 | 081 L650, 084 L596 |
| [R485](https://learn.microsoft.com/en-us/azure/aks/use-multiple-node-pools) | AKS Node Pools | [Redirect](https://learn.microsoft.com/en-us/azure/aks/create-node-pools) → 200 | 081 L653, 082 L604, 085 L821 |
| [R486](https://learn.microsoft.com/en-us/azure/aks/use-network-policies) | AKS Network Policy | 200 | 083 L728 |
| [R487](https://learn.microsoft.com/en-us/azure/aks/use-node-auto-provisioning) | AKS NAP operations | 200 | 068 L508 |
| [R488](https://learn.microsoft.com/en-us/azure/aks/use-system-pools) | System pool requirements | 200 | 081 L659, 082 L614 |
| [R489](https://learn.microsoft.com/en-us/azure/aks/workload-identity-deploy-cluster) | Workload federation configuration | 200 | 084 L605 |
| [R490](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview) | Azure Workload Identity | 200 | 042 L527, 081 L652, 084 L595, 085 L827 |
| [R491](https://learn.microsoft.com/en-us/azure/azure-monitor/containers/prometheus-metrics-scrape-default) | Managed Prometheus default metrics | 200 | 084 L609 |
| [R492](https://learn.microsoft.com/en-us/azure/backup/azure-kubernetes-service-cluster-backup-support-matrix) | Azure Backup for AKS support matrix | 200 | 071 L544 |
| [R493](https://learn.microsoft.com/en-us/azure/storage/files/storage-files-networking-overview) | Azure Files networking | 200 | 083 L740 |
| [R494](https://learn.microsoft.com/en-us/azure/virtual-machines/disks-redundancy) | Azure Disk redundancy | 200 | 083 L739, 085 L837 |
| [R495](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-networks-faq) | Azure subnet reservations | 200 | 081 L658 |
| [R496](https://learn.microsoft.com/en-us/cli/azure/aks) | Azure CLI AKS Reference | [Redirect](https://learn.microsoft.com/en-us/cli/azure/aks?view=azure-cli-latest) → 200 | 081 L655 |
| [R497](https://learn.microsoft.com/en-us/cli/azure/aks/nodepool) | AKS node pool CLI | [Redirect](https://learn.microsoft.com/en-us/cli/azure/aks/nodepool?view=azure-cli-latest) → 200 | 081 L660, 082 L613 |
| [R498](https://learn.microsoft.com/en-us/cli/azure/aks?view=azure-cli-latest) | Azure CLI AKS commands | 200 | 006 L506 |
| [R499](https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential) | Federated credential CLI | [Redirect](https://learn.microsoft.com/en-us/cli/azure/identity/federated-credential?view=azure-cli-latest) → 200 | 084 L610 |
| [R500](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertto-json?view=powershell-5.1) | Windows PowerShell JSON serialization | 200 | 058 L488 |
| [R501](https://learn.microsoft.com/en-us/troubleshoot/azure/azure-storage/files/security/files-troubleshoot-linux-nfs) | NFS mount troubleshooting | 200 | 083 L741 |
| [R502](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html) | Linux mount information | 403 · unresolved | 043 L449 |
| [R503](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html) | Linux process status fields | 403 · unresolved | 043 L448 |
| [R504](https://minikube.sigs.k8s.io/docs/commands/addons/) | Minikube add-ons | 200 | 007 L485 |
| [R505](https://minikube.sigs.k8s.io/docs/commands/delete/) | Delete a Minikube profile | 200 | 007 L481 |
| [R506](https://minikube.sigs.k8s.io/docs/commands/profile/) | Minikube profiles | 200 | 007 L484 |
| [R507](https://minikube.sigs.k8s.io/docs/commands/start/) | Minikube start options | 200 | 007 L480 |
| [R508](https://minikube.sigs.k8s.io/docs/drivers/docker/) | Docker driver on Windows | 200 | 007 L482 |
| [R509](https://minikube.sigs.k8s.io/docs/handbook/accessing/) | Accessing Minikube applications | 200 | 007 L483 |
| [R510](https://minikube.sigs.k8s.io/docs/start/) | Minikube installation | 200 | 007 L486 |
| [R511](https://multicluster.sigs.k8s.io/concepts/multicluster-services-api/) | Multi-Cluster Services API | 200 | 098 L467 |
| [R512](https://open-policy-agent.github.io/gatekeeper/website/docs/) | OPA Gatekeeper | 200 | 044 L516 |
| [R513](https://open-policy-agent.github.io/gatekeeper/website/docs/audit/) | Gatekeeper audit | 200 | 092 L452 |
| [R514](https://open-policy-agent.github.io/gatekeeper/website/docs/constrainttemplates/) | Gatekeeper ConstraintTemplates | 200 | 092 L450 |
| [R515](https://open-policy-agent.github.io/gatekeeper/website/docs/gator/) | Gator CLI | 200 | 092 L453 |
| [R516](https://open-policy-agent.github.io/gatekeeper/website/docs/howto/) | Gatekeeper constraints | 200 | 092 L451, 095 L687 |
| [R517](https://open-policy-agent.github.io/gatekeeper/website/docs/install/) | Gatekeeper installation guide | 200 | 092 L222, 092 L455 |
| [R518](https://opencost.io/docs/integrations/api/) | OpenCost allocation API | 200 | 094 L445 |
| [R519](https://opencost.io/docs/specification/) | OpenCost specification | 200 | 094 L444, 095 L693 |
| [R520](https://opengitops.dev/) | OpenGitOps Principles | 200 | 091 L640 |
| [R521](https://opentelemetry.io/docs/) | OpenTelemetry Documentation | 200 | 059 L521 |
| [R522](https://opentelemetry.io/docs/collector/) | OpenTelemetry Collector | 200 | 059 L523, 060 L616 |
| [R523](https://opentelemetry.io/docs/collector/configuration/) | Collector configuration | 200 | 059 L529 |
| [R524](https://opentelemetry.io/docs/collector/resiliency/) | Collector resiliency | 200 | 059 L530 |
| [R525](https://opentelemetry.io/docs/collector/scaling/) | Scaling the Collector | 200 | 059 L533 |
| [R526](https://opentelemetry.io/docs/concepts/sampling/) | OpenTelemetry Sampling | 200 | 059 L524 |
| [R527](https://opentelemetry.io/docs/concepts/signals/traces/) | OpenTelemetry Traces | 200 | 059 L522, 060 L617 |
| [R528](https://opentelemetry.io/docs/languages/python/exporters/) | Python exporters | 200 | 059 L532 |
| [R529](https://opentelemetry.io/docs/languages/python/propagation/) | Python context propagation | 200 | 059 L528 |
| [R530](https://opentelemetry.io/docs/security/handling-sensitive-data/) | Handling sensitive data | 200 | 059 L531 |
| [R531](https://opentelemetry.io/docs/specs/otlp/) | OTLP Specification | 200 | 059 L525 |
| [R532](https://prometheus-operator.dev/) | Prometheus Operator | 200 | 057 L505 |
| [R533](https://prometheus.io/docs/alerting/latest/alertmanager/) | Alertmanager concepts | 200 | 058 L489 |
| [R534](https://prometheus.io/docs/alerting/latest/alerts_api/) | Alertmanager Alerts API | 200 | 058 L483, 060 L618 |
| [R535](https://prometheus.io/docs/alerting/latest/configuration/) | Alertmanager Configuration | 200 | 058 L480, 060 L614 |
| [R536](https://prometheus.io/docs/alerting/latest/management_api/) | Alertmanager management API | 200 | 058 L481 |
| [R537](https://prometheus.io/docs/concepts/jobs_instances/) | Prometheus jobs and instances | 200 | 057 L511 |
| [R538](https://prometheus.io/docs/introduction/overview/) | Prometheus Documentation | 200 | 056 L462, 057 L500, 060 L612 |
| [R539](https://prometheus.io/docs/practices/alerting/) | Prometheus Best Practices for Alerting | 200 | 058 L482 |
| [R540](https://prometheus.io/docs/practices/histograms/) | Histogram thresholds and quantiles | 200 | 060 L624 |
| [R541](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/) | Prometheus Alerting Rules | 200 | 057 L503, 058 L478, 060 L613 |
| [R542](https://prometheus.io/docs/prometheus/latest/configuration/recording_rules/) | Recording rules | 200 | 057 L509, 058 L479 |
| [R543](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/) | Rule unit tests | 200 | 057 L508, 060 L621 |
| [R544](https://prometheus.io/docs/prometheus/latest/querying/api/) | Prometheus HTTP API | 200 | 057 L507 |
| [R545](https://prometheus.io/docs/prometheus/latest/querying/basics/) | PromQL Basics | 200 | 057 L501 |
| [R546](https://prometheus.io/docs/prometheus/latest/querying/functions/) | Prometheus Functions | 200 | 057 L502, 058 L485, 060 L619, 063 L581, 070 L804, 094 L452 |
| [R547](https://prometheus.io/docs/prometheus/latest/querying/operators/) | PromQL comparison and matching operators | 200 | 057 L506, 060 L620, 079 L589, 084 L608, 089 L599 |
| [R548](https://raw.githubusercontent.com/google/cadvisor/master/docs/storage/prometheus.md) | cAdvisor Prometheus metrics | 200 | 069 L578 |
| [R549](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) | Redis persistence | 200 | 071 L548 |
| [R550](https://registry.terraform.io/providers/hashicorp/aws/latest/docs) | Terraform AWS Provider | 200 · browser OK | 076 L716 |
| [R551](https://secrets-store-csi-driver.sigs.k8s.io/) | Secrets Store CSI Driver | 200 | 037 L553 |
| [R552](https://secrets-store-csi-driver.sigs.k8s.io/topics/secret-auto-rotation) | CSI driver rotation | 200 | 037 L557 |
| [R553](https://sre.google/sre-book/managing-incidents/) | Google SRE incident management | 200 | 065 L750 |
| [R554](https://sre.google/sre-book/postmortem-culture/) | Google SRE postmortem culture | 200 | 065 L751 |
| [R555](https://sre.google/workbook/alerting-on-slos/) | Google SRE Workbook on SLO alerts | 200 | 058 L486 |
| [R556](https://sre.google/workbook/canarying-releases/) | Google SRE Workbook — Canarying Releases | 200 | 099 L438 |
| [R557](https://sre.google/workbook/implementing-slos/) | Google SRE Workbook — Implementing SLOs | 200 | 105 L378 |
| [R558](https://sre.google/workbook/incident-response/) | Google SRE Workbook — Incident Response | 200 | 099 L439, 100 L399, 103 L480, 105 L377 |
| [R559](https://velero.io/docs/main/csi-snapshot-data-movement/) | snapshot data movement | 200 | 071 L542 |
| [R560](https://velero.io/docs/main/csi/) | Velero CSI snapshot support | 200 | 071 L542 |
| [R561](https://velero.io/docs/v1.18/api-types/backup/) | Velero 1.18 Backup API | 200 | 073 L581 |
| [R562](https://velero.io/docs/v1.18/api-types/restore/) | Velero 1.18 Restore API | 200 | 073 L582, 074 L539 |
| [R563](https://velero.io/docs/v1.18/backup-reference/) | Velero Backup Reference | 200 | 073 L585 |
| [R564](https://velero.io/docs/v1.18/csi-snapshot-data-movement/) | Velero CSI Snapshot Data Movement | 200 | 073 L587, 074 L545, 075 L531 |
| [R565](https://velero.io/docs/v1.18/csi/) | CSI snapshot support and lifecycle | 200 | 073 L584 |
| [R566](https://velero.io/docs/v1.18/file-system-backup/) | Velero File System Backup | 200 | 073 L586, 074 L540, 075 L526 |
| [R567](https://velero.io/docs/v1.18/migration-case/) | Velero cluster migration | 200 | 074 L538, 075 L525 |
| [R568](https://velero.io/docs/v1.18/restore-reference/) | Restore behavior and conflict handling | 200 | 073 L583, 074 L544, 075 L530 |
| [R569](https://www.cni.dev/docs/spec/) | CNI specification | 200 | 026 L847 |
| [R570](https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore) | Elasticsearch snapshot consistency | 200 | 071 L547 |
| [R571](https://www.finops.org/framework/capabilities/allocation/) | Cost allocation | 200 | 094 L441 |
| [R572](https://www.finops.org/framework/phases/) | FinOps phases | 200 | 094 L440 |
| [R573](https://www.mongodb.com/docs/manual/core/backups/) | MongoDB backup methods | 200 | 071 L546 |
| [R574](https://www.postgresql.org/docs/18/continuous-archiving.html) | Continuous archiving and PITR | 200 | 102 L408, 103 L478, 105 L376 |
| [R575](https://www.postgresql.org/docs/18/functions-admin.html) | WAL and recovery functions | 200 | 102 L406, 103 L477, 104 L527 |
| [R576](https://www.postgresql.org/docs/18/libpq-ssl.html) | libpq TLS verification | 200 | 102 L409 |
| [R577](https://www.postgresql.org/docs/18/monitoring-stats.html) | PostgreSQL statistics | 200 | 102 L405, 103 L476, 104 L526, 105 L375 |
| [R578](https://www.postgresql.org/docs/18/runtime-config-wal.html) | WAL durability settings | 200 | 102 L410 |
| [R579](https://www.postgresql.org/docs/18/warm-standby.html) | Standby servers | 200 | 102 L407 |
| [R580](https://www.postgresql.org/docs/current/continuous-archiving.html) | PostgreSQL continuous archiving and PITR | 200 | 071 L545, 075 L527 |
| [R581](https://www.postgresql.org/docs/current/runtime-config-wal.html) | WAL configuration | 200 | 071 L545 |
| [R582](https://www.postgresql.org/docs/current/warm-standby-failover.html) | PostgreSQL failover and fencing | 200 | 074 L541, 075 L528 |
| [R583](https://www.rfc-editor.org/rfc/rfc6902) | RFC 6902 JSON Patch tests | [Redirect](https://www.rfc-editor.org/info/rfc6902/) → 200 | 014 L551, 015 L757 |
| [R584](https://www.sqlite.org/pragma.html#pragma_integrity_check) | SQLite integrity checks | 200 · fragment OK | 100 L398 |
| [R585](https://www.w3.org/TR/trace-context/) | W3C Trace Context | 200 | 059 L526 |
