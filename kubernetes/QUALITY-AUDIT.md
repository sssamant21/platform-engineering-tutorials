# Kubernetes curriculum quality audit

**27 December 2026 · 105 chapters · 21 parts · Educational draft**

**Recommendation — Review for educational draft publication only.** All chapters completed documentation review. None has final lab acceptance. Use disposable environments and obtain authorization before provisioning infrastructure, incurring cloud charges or testing failures. The [progress tracker](PROGRESS-TRACKER.md) keeps lab acceptance separate from editorial progress.

## Release review · 27 December 2026

The local Kubernetes candidate includes the Chapter 101–105 changes at cfd4d00. The comparison used main at 63464e2 and the openshift-pages snapshot at 667b5b8. No chapter has independent sign-off. Publication requires a separate decision and verification of the deployed revision.

| Regression | Result |
|---|---|
| Coverage | The checker now includes all 11 lab records. It verified 132 curriculum pages, 105 ordered evidence rows, 1,999 section targets and 2,907 internal links. The 585 source IDs map to 574 distinct chapter URLs. No new external availability scan was performed. |
| Examples | Parsed 202 YAML blocks. Checked 219 objects against strict Kubernetes 1.34 and 1.37 schemas. Another 29 objects outside those schemas and 35 other YAML documents received parsing only. All 40 Bash, 13 Python and 64 PromQL blocks passed syntax checks. |
| NetworkPolicy | Nine additional objects embedded in PowerShell passed both schema versions. Across Chapters 026, 030, 093 and 095, 51 model cases checked ingress, egress, DNS and tenant boundaries. The model assumes the documented labels and ports. It cannot verify actual traffic, Service translation or CNI enforcement. |
| Negative controls | A temporary copy with a duplicate lab row, broken lab link, altered Chapter 026 selector and changed Chapter 095 port failed all four checks as expected. |
| Capstones | Passed 15,379 version combinations and 2,424 scoring decisions, plus missing and invalid marks, oral inputs and domain sums. The PostgreSQL 16.2 rerun verified standby catch-up after a restart and recovery to a named restore point. See the capstone lab record below. |
| PowerShell | The native PowerShell 7.4.22 parser on Linux accepted all 1,560 blocks. This resolves the earlier third-party grammar warnings. Extracted functions passed 24 simulated worker checks, 16 namespace checks and 18 reader authorization cases. The Chapter 104 helper matched the independent pairwise rules for 15,379 combinations. These simulations used mock responses. Windows and live cluster execution remain open. |

### Local Pages rehearsal

The rehearsal resolved 5,708 local links and assets across the root and 132 Kubernetes pages. All 264 Chromium checks at 390 and 1,440 pixels passed with one main title, no broken images and no page-level horizontal overflow. All 86 OpenShift files matched the Pages snapshot byte for byte. The 14 existing diagram sources matched the chapter examples.

Use the existing Pages shell, stylesheet, diagram assets and keyboard-focusable scrolling wrappers around tables. Omitting the wrappers caused horizontal overflow in the first local rendering. Preserve the OpenShift tree and root navigation. Refresh source footers from the approved GitHub commit during the deployment build. The local preview uses a review footer and local checker files. Verify both source links and checker links again after deployment.

## Technical source checks — 27 December 2026

We compared one indexed teaching point in each of the 105 chapters with the linked section and its upstream documentation. The table identifies the exact passages to revisit when the curriculum changes. We also checked related behavior including rolling-update rounding, Helm 4 installation and rollback, API dry runs, HPA timing, EKS encryption and rollback, GKE networking and recovery targets.

The 1,351 citation occurrences form 1,342 distinct chapter and URL pairs. Each now appears in the section report for the chapter that cites it. Of 1,999 headings, 1,819 link to sources and 180 cover local material such as exercise instructions, acceptance decisions and cleanup. Some reports also draw on related sources from other chapters. The checker enforces the mapping and compares each indexed claim’s source ID and URL with its exact section. This mechanical check cannot determine whether the prose follows from a source.

### Corrections and limits

- **003–021.** Connected the runtime options to the node-components section. Added missing mappings for admission, reads, dry runs, patches and scale preconditions. The PreferNoSchedule explanation is in Chapter 021 section 3. Chapter 013 now identifies the replica field checked by the scale precondition.
- **047–070.** Qualified when drain requires the DaemonSet flag. Linked image pull references to the ServiceAccount admission procedure. Added the Pod API deadline reference to both load exercises. Chapter 070 separates iterations that never started from HTTP failures. The numerical load targets are course examples.
- **086–088.** Scoped the alias IP statement to the applicable address families. Distinguished single-stack IPv6 subnet allocation from the IPv4 worksheet. Linked Autopilot request limits to the dedicated resource admission guide.
- **102.** The quickstart directly illustrates the Cluster API version. The recovery guide still supports the named-target procedure in section 17.

The 105 source checks are a sample across the curriculum. They do not independently certify every statement, code block or exercise. Provider defaults, software support and allowed upgrades depend on the deployed version. The earlier [reference audit](REFERENCE-AUDIT.md) preserves historical retrieval results. No live cluster qualification or independent review was performed in this pass.

| Chapter section | Supported point | Source |
|---|---|---|
| [001](chapters/001-what-is-kubernetes.md#5-hands-on-lab--your-first-kubernetes-cluster) | The Deployment replica target is spec.replicas. | [R319](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) |
| [002](chapters/002-containers-images-and-container-runtimes.md#4-runtime-architecture-docker-vs-containerd-vs-cri-o) | CRI defines a gRPC interface between kubelet and runtime. | [R256](https://kubernetes.io/docs/concepts/containers/cri/) |
| [003](chapters/003-kubernetes-architecture-and-components.md#4-node-components) | containerd and CRI-O are runtime options. | [R238](https://kubernetes.io/docs/concepts/architecture/) |
| [004](chapters/004-control-plane-worker-nodes-and-etcd.md#5-etcd-fundamentals) | etcd consensus requires a voting majority. | [R167](https://etcd.io/docs/v3.6/faq/) |
| [005](chapters/005-kubernetes-objects-yaml-and-declarative-management.md#2-kubernetes-api-object-model) | Annotations hold non-identifying metadata. | [R269](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/) |
| [006](chapters/006-kubectl-installation-and-kubeconfig.md#5-kubeconfig-precedence-and-context-commands) | The default kubeconfig lives under the user's home directory. | [R253](https://kubernetes.io/docs/concepts/configuration/organize-cluster-access-kubeconfig/) |
| [007](chapters/007-kubernetes-local-lab-with-kind-and-minikube.md#5-hands-on-lab-a--create-a-two-node-kind-cluster) | kind uses the v1alpha4 Cluster configuration API. | [R232](https://kind.sigs.k8s.io/docs/user/configuration/) |
| [008](chapters/008-kubeadm-cluster-installation.md#5-lab-a--configure-linux-networking-and-containerd) | Flannel’s bridge delegate with iptables or IPVS needs bridge netfilter for IPv4 traffic. The requirement depends on the dataplane. | [R193](https://github.com/flannel-io/flannel) |
| [009](chapters/009-containerd-cni-and-coredns-configuration.md#5-coredns-and-service-discovery) | ClusterFirst is a valid Pod DNS policy. | [R296](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/) |
| [010](chapters/010-cluster-installation-and-verification-project.md#7-lab-c--verify-coredns-cni-and-service-connectivity) | Pod DNS troubleshooting can use the resolver configuration. | [R296](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/) |
| [011](chapters/011-kubernetes-api-and-api-resources.md#7-lab-a--explore-the-api-server) | OpenAPI discovery supplies server-relative schema paths. | [R264](https://kubernetes.io/docs/concepts/overview/kubernetes-api/) |
| [012](chapters/012-namespaces-labels-and-annotations.md#4-labels-and-selectors) | Label selectors support equality and set membership. | [R269](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/) |
| [013](chapters/013-kubectl-advanced-administration.md#10-lab-b--diff-patch-and-field-ownership) | kubectl diff returns 1 for differences. | [R355](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/) |
| [014](chapters/014-resource-lifecycle-finalizers-and-garbage-collection.md#3-controller-reconciliation-versus-garbage-collection) | Cluster-scoped dependents require cluster-scoped owners. | [R272](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/) |
| [015](chapters/015-resource-management-and-administration-lab.md#13-lab-h--synthetic-finalizer-and-blocked-deletion) | Outstanding finalizers delay deletion. | [R268](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/) |
| [016](chapters/016-pod-architecture-and-lifecycle.md#4-lifecycle-states-phases-conditions-and-container-states) | Terminated container status includes an exit code. | [R328](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) |
| [017](chapters/017-init-containers-sidecars-and-probes.md#2-architecture-and-lifecycle) | A native sidecar uses Always on an init container. | [R328](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) |
| [018](chapters/018-deployments-replicasets-and-rollouts.md#2-controller-architecture) | Deployments manage ReplicaSets. | [R319](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) |
| [019](chapters/019-statefulsets-daemonsets-jobs-and-cronjobs.md#3-statefulset-architecture) | StatefulSets default to ordered Pod creation. | [R322](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) |
| [020](chapters/020-workload-administration-and-recovery-lab.md#14-phase-9--cronjob-scheduling-and-controlled-execution) | CronJobs support suspension. | [R317](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/) |
| [021](chapters/021-kubernetes-scheduler-internals.md#3-scheduling-decisions-hard-constraints-versus-preferences) | PreferNoSchedule is a soft constraint. | [R286](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/) |
| [022](chapters/022-node-selectors-and-affinity-rules.md#3-node-labels-and-label-governance) | NodeRestriction protects designated label prefixes. | [R278](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/) |
| [023](chapters/023-taints-tolerations-and-topology-spread.md#1-scenario-and-learning-outcomes) | NoExecute is a taint effect alongside NoSchedule and PreferNoSchedule. | [R286](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/) |
| [024](chapters/024-resource-requests-limits-qos-and-quotas.md#6-qos-classes) | Pod QoS classes include Guaranteed, Burstable and BestEffort. | [R329](https://kubernetes.io/docs/concepts/workloads/pods/pod-qos/) |
| [025](chapters/025-scheduling-and-resource-pressure-troubleshooting-lab.md#10-phase-5--incident-d-topology-spread-versus-eligible-domains) | Below minDomains, a hard topology spread constraint uses zero as the global minimum. | [R287](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/) |
| [026](chapters/026-kubernetes-networking-architecture-and-cni.md#8-service-networking-versus-pod-networking) | Normal Service DNS resolves to its cluster IP. | [R296](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/) |
| [027](chapters/027-services-and-load-balancing.md#8-dns-ip-families-and-protocol) | A Service can request dual-stack addressing. | [R297](https://kubernetes.io/docs/concepts/services-networking/dual-stack/) |
| [028](chapters/028-coredns-and-service-discovery.md#6-coredns-corefile-and-plugins) | CoreDNS loop detects simple forwarding loops. | [R059](https://coredns.io/plugins/loop/) |
| [029](chapters/029-ingress-controllers-and-gateway-api.md#5-lab-2--install-the-controller) | Traefik supports GatewayClass binding. | [R066](https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-gateway/) |
| [030](chapters/030-kubernetes-networkpolicies-and-network-security.md#3-lab-prerequisites-and-safeguards) | Cilium documents the OCI install and chart version used here. | [R116](https://docs.cilium.io/en/stable/installation/kind/) |
| [031](chapters/031-kubernetes-volumes-pvs-and-pvcs.md#4-pvpvc-lifecycle-and-semantics) | ReadWriteOnce permits read/write mounting on one node. Several Pods on that node can share the volume. | [R304](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) |
| [032](chapters/032-storageclasses-and-csi-drivers.md#2-architecture) | The CSI external provisioner calls CreateVolume. | [R196](https://github.com/kubernetes-csi/external-provisioner) |
| [033](chapters/033-dynamic-provisioning-and-volume-access-modes.md#3-access-modes-and-guarantees) | ReadWriteOncePod requires CSI. | [R306](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#volume-mode) |
| [034](chapters/034-volume-expansion-snapshots-and-storage-lifecycle.md#3-core-concepts) | Snapshot APIs separate class, snapshot and content. | [R310](https://kubernetes.io/docs/concepts/storage/volume-snapshots/) |
| [035](chapters/035-storage-failure-and-recovery-lab.md#9-lab-6--capacity-expansion-and-recovery-options) | A failed expansion can be retried with a smaller target above current capacity. | [R304](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) |
| [036](chapters/036-configmaps-and-secrets.md#3-configmap-and-secret-fundamentals) | ConfigMap data contains UTF-8 strings. | [R250](https://kubernetes.io/docs/concepts/configuration/configmap/) |
| [037](chapters/037-secret-management-and-rotation.md#12-external-secret-managers-and-workload-identity) | Vault dynamic secrets have leases. | [R065](https://developer.hashicorp.com/vault/docs/concepts/lease) |
| [038](chapters/038-helm-installation-charts-and-releases.md#3-install-helm-and-isolate-the-lab) | Helm documents the Windows package identifier. | [R223](https://helm.sh/docs/intro/install/) |
| [039](chapters/039-kustomize-and-environment-overlays.md#4-lab-1--build-a-reusable-base) | Selector inclusion changes how labels are applied. | [R235](https://kubectl.docs.kubernetes.io/references/kustomize/kustomization/labels/) |
| [040](chapters/040-configuration-management-and-rollback-lab.md#7-lab-4--recover-a-failed-helm-upgrade) | Helm rollback restores an earlier release revision. | [R220](https://helm.sh/docs/helm/helm_rollback/) |
| [041](chapters/041-kubernetes-authentication-and-rbac.md#3-rbac-objects-and-scope) | A ClusterRoleBinding applies across the cluster. | [R338](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) |
| [042](chapters/042-serviceaccounts-and-workload-identity.md#3-token-lifecycle-and-security-model) | The kubelet uses TokenRequest for projected ServiceAccount tokens. | [R294](https://kubernetes.io/docs/concepts/security/service-accounts/) |
| [043](chapters/043-pod-security-standards-and-security-contexts.md#12-production-hardening-guidelines) | Pod Security Standards restrict host namespace access. | [R291](https://kubernetes.io/docs/concepts/security/pod-security-standards/) |
| [044](chapters/044-admission-policies-and-image-security.md#4-lab-1--establish-the-baseline-and-resolve-an-image) | Docker Buildx supports registry image inspection. | [R151](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/) |
| [045](chapters/045-kubernetes-security-hardening-project.md#3-safety-prerequisites) | The image inspection command is documented by Docker. | [R151](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/) |
| [046](chapters/046-node-architecture-kubelet-and-node-conditions.md#14-troubleshooting-matrix) | Low filesystem capacity or inodes can trigger DiskPressure. | [R281](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/) |
| [047](chapters/047-cordon-drain-and-node-maintenance.md#8-lab-4--cordon-and-demonstrate-a-blocked-drain) | When selected Pods are managed by a DaemonSet, drain requires --ignore-daemonsets and leaves those Pods in place. | [R356](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/) |
| [048](chapters/048-kubernetes-version-upgrades.md#2-plan-every-intermediate-version) | HA API servers may differ by at most one minor release. | [R441](https://kubernetes.io/releases/version-skew-policy/) |
| [049](chapters/049-certificate-management-and-rotation.md#12-troubleshooting-matrix) | cert-manager uses CertificateRequest during certificate issuance. | [R014](https://cert-manager.io/docs/usage/certificate/) |
| [050](chapters/050-cluster-upgrade-and-maintenance-project.md#4-lab-1--identify-the-canary-and-its-dependencies) | Node heartbeat Leases use kube-node-lease. | [R243](https://kubernetes.io/docs/concepts/architecture/nodes/) |
| [051](chapters/051-high-availability-control-plane-design.md#3-architecture-choices-and-failure-domains) | Quorum depends on configured voting membership. | [R167](https://etcd.io/docs/v3.6/faq/) |
| [052](chapters/052-etcd-operations-quorum-and-recovery.md#2-etcd-architecture-and-kubernetes-integration) | A minority partition cannot commit writes. | [R169](https://etcd.io/docs/v3.6/op-guide/failures/) |
| [053](chapters/053-poddisruptionbudgets-and-graceful-shutdown.md#12-graceful-shutdown-mechanics-and-failure-patterns) | Graceful termination normally involves TERM before forced termination. | [R330](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/) |
| [054](chapters/054-multi-zone-availability-and-failure-domains.md#3-scheduling-primitives-and-design-tradeoffs) | minDomains applies to DoNotSchedule constraints. | [R287](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/) |
| [055](chapters/055-high-availability-failure-simulation-project.md#5-lab-2--validate-api-and-leader-election-evidence) | Without an elected etcd leader, the cluster cannot commit changes. | [R398](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/) |
| [056](chapters/056-kubernetes-metrics-logs-and-events.md#5-lab-2--inspect-cpu-and-memory-metrics) | Filesystem inode pressure contributes to DiskPressure. | [R281](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/) |
| [057](chapters/057-metrics-server-and-prometheus.md#5-lab-1--verify-metrics-server-and-metrics-api) | Metrics Server obtains resource metrics from kubelets. | [R198](https://github.com/kubernetes-sigs/metrics-server) |
| [058](chapters/058-grafana-dashboards-and-alertmanager.md#6-lab-3--build-a-customer-impact-dashboard) | PromQL rate computes the average increase per second for a counter over a range. | [R546](https://prometheus.io/docs/prometheus/latest/querying/functions/) |
| [059](chapters/059-opentelemetry-and-distributed-tracing.md#3-opentelemetry-components) | Default OTLP ports are 4317 for gRPC and 4318 for HTTP. | [R531](https://opentelemetry.io/docs/specs/otlp/) |
| [060](chapters/060-production-observability-and-alerting-project.md#4-lab-1--inventory-the-telemetry-pipeline) | Container runtimes capture stdout and stderr. | [R249](https://kubernetes.io/docs/concepts/cluster-administration/observability/) |
| [061](chapters/061-kubernetes-troubleshooting-methodology.md#5-lab-2--classify-pod-and-workload-failure) | kubectl logs supports the previous container instance. | [R358](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/) |
| [062](chapters/062-container-startup-and-image-pull-failures.md#6-lab-3--inspect-imagepullsecrets-and-serviceaccounts-safely) | ServiceAccount admission copies imagePullSecrets when the incoming Pod has none. | [R339](https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/) |
| [063](chapters/063-pending-evicted-oomkilled-and-crashloopbackoff-pods.md#7-lab-4--diagnose-evicted-pods-and-node-pressure) | Memory eviction ranking considers requests, priority and relative usage. | [R281](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/) |
| [064](chapters/064-node-network-dns-and-control-plane-failures.md#11-lab-8--investigate-api-latency-and-admission-failures) | The API request counter exposes status code and resource labels. | [R345](https://kubernetes.io/docs/reference/instrumentation/metrics/) |
| [065](chapters/065-production-incident-investigation-project.md#11-lab-7--investigate-control-plane-and-admission-symptoms) | The incident query uses a documented API request counter. | [R345](https://kubernetes.io/docs/reference/instrumentation/metrics/) |
| [066](chapters/066-horizontal-pod-autoscaler.md#3-cpu-utilization-and-desired-replicas) | Missing metrics can dampen HPA scaling. | [R436](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) |
| [067](chapters/067-vertical-pod-autoscaler.md#9-lab-6--evaluate-vpa-update-modes-and-disruption) | VPA documents InPlaceOrRecreate as an update mode. | [R201](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/docs/api.md) |
| [068](chapters/068-cluster-autoscaler-and-karpenter.md#7-lab-4--karpenter-resources-and-provisioning-flow) | Karpenter uses NodeClaims with NodePools and NodeClasses. | [R229](https://karpenter.sh/docs/concepts/nodeclaims/) |
| [069](chapters/069-cpu-memory-network-and-storage-capacity-planning.md#4-lab-2--calculate-cpu-requests-and-utilization) | Effective requests account for concurrent containers at each initialization stage, steady state and Pod overhead. | [R275](https://kubernetes.io/docs/concepts/resource-management/effective-pod-requests-limits/) |
| [070](chapters/070-kubernetes-performance-and-scaling-project.md#6-lab-2--define-a-safe-load-test-profile) | k6 tracks dropped iterations separately. | [R216](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/) |
| [071](chapters/071-kubernetes-backup-strategy-and-rpo-rto.md#11-lab-8--eks-and-aks-responsibility-boundaries) | EKS backup can create a composite recovery point. | [R067](https://docs.aws.amazon.com/aws-backup/latest/devguide/eks-backups.html) |
| [072](chapters/072-etcd-backup-and-restore.md#4-lab-1--establish-authority-and-topology-read-only) | etcd has separate certificate authentication settings for clients and peers. | [R173](https://etcd.io/docs/v3.6/op-guide/security/) |
| [073](chapters/073-velero-and-persistent-volume-backups.md#5-lab-3--validate-backup-storage-and-csi-snapshot-support) | VolumeSnapshot requests a storage volume snapshot. | [R310](https://kubernetes.io/docs/concepts/storage/volume-snapshots/) |
| [074](chapters/074-cross-cluster-restore-and-disaster-recovery.md#15-production-incident-tabletop) | Recovery in another Region requires an accessible regional EBS snapshot copy for the snapshot-based path. | [R070](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-copy-snapshot.html) |
| [075](chapters/075-disaster-recovery-simulation-project.md#3-lab-1--establish-incident-roles-and-rporto-contract) | RPO expresses the acceptable data loss interval. | [R114](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html) |
| [076](chapters/076-amazon-eks-architecture-and-provisioning.md#10-lab-8--provisioning-with-eksctl-design-and-optional-staging-execution) | eksctl examples use the v1alpha5 API. | [R081](https://docs.aws.amazon.com/eks/latest/eksctl/vpc-configuration.html) |
| [077](chapters/077-eks-node-groups-and-karpenter.md#2-architecture-and-provisioning-models) | Karpenter creates NodeClaims to provision capacity. | [R229](https://karpenter.sh/docs/concepts/nodeclaims/) |
| [078](chapters/078-eks-networking-load-balancers-and-storage.md#10-lab-8--diagnose-albnlb-target-health) | AWS documents querying target group health with the CLI. | [R113](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/check-target-health.html) |
| [079](chapters/079-eks-security-identity-monitoring-and-upgrades.md#13-lab-11--prepare-a-staged-eks-upgrade-runbook) | Eligible EKS rollbacks must begin within seven days of upgrade completion. | [R107](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html) |
| [080](chapters/080-eks-production-operations-project.md#5-lab-2--inventory-managed-nodes-and-karpenter) | Node provisioning uses NodePool and NodeClass requirements. | [R229](https://karpenter.sh/docs/concepts/nodeclaims/) |
| [081](chapters/081-azure-aks-architecture-and-provisioning.md#8-lab-6--plan-system-and-user-node-pools) | AKS system node pool VM sizes require at least four vCPUs and 4 GB of memory. | [R488](https://learn.microsoft.com/en-us/azure/aks/use-system-pools) |
| [082](chapters/082-aks-node-pools-and-autoscaling.md#7-lab-5--understand-aks-cluster-autoscaler) | Unschedulable Pods can trigger node scale-up. | [R455](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler-overview) |
| [083](chapters/083-aks-networking-load-balancing-and-storage.md#9-lab-7--review-ingress-and-tls-architecture) | Microsoft's stated critical patch window for add-on NGINX ran through November 2026. | [R448](https://learn.microsoft.com/en-us/azure/aks/app-routing) |
| [084](chapters/084-aks-identity-security-monitoring-and-upgrades.md#5-lab-3--verify-kubelogin-and-kubernetes-authorization) | A RoleBinding can grant a namespaced pod-reader Role. | [R338](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) |
| [085](chapters/085-aks-production-operations-project.md#10-lab-7--audit-entra-azure-rbac-and-workload-identity) | AKS can integrate with Microsoft Entra ID. | [R452](https://learn.microsoft.com/en-us/azure/aks/best-practices) |
| [086](chapters/086-google-gke-architecture-control-plane-and-cluster-provisioning.md#7-lab-5--vpc-native-networking-and-ip-capacity) | VPC-native GKE uses alias ranges for IPv4 and dual-stack clusters. Single-stack IPv6 uses subnet allocations directly. | [R018](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips) |
| [087](chapters/087-gke-standard-vs-autopilot-node-pools-and-autoscaling.md#4-lab-2--compare-standard-and-autopilot) | Autopilot supports CPU, memory and ephemeral storage requests, subject to platform limits. | [R120](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-resource-requests) |
| [088](chapters/088-gke-networking-vpc-native-clusters-load-balancing-and-storage.md#12-lab-10--disposable-persistent-disk-pvc-test) | GKE documents the standard-rwo persistent disk class. | [R134](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/gce-pd-csi-driver) |
| [089](chapters/089-gke-security-workload-identity-federation-iam-monitoring-and-upgrades.md#9-lab-7--cloud-audit-logs-and-security-events) | The Secret Manager audit method name matches the filter. | [R147](https://docs.cloud.google.com/secret-manager/docs/audit-logging) |
| [090](chapters/090-gke-production-administration-troubleshooting-and-recovery-project.md#10-lab-7--persistent-disk-csi-and-integrity-smoke-test) | GKE documents standard-rwo for persistent storage. | [R029](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes) |
| [091](chapters/091-gitops-with-argo-cd-and-flux.md#12-lab-9--define-flux-gitrepository-and-kustomization) | Flux documents the v1 Kustomization API. | [R179](https://fluxcd.io/flux/components/kustomize/kustomizations/) |
| [092](chapters/092-policy-as-code-with-kyverno-and-gatekeeper.md#1-architecture-and-operational-boundaries) | Kyverno ValidatingPolicy uses CEL. | [R446](https://kyverno.io/docs/policy-types/validating-policy/) |
| [093](chapters/093-multi-tenancy-and-namespace-governance.md#1-multi-tenancy-architecture) | Stronger tenant isolation carries operational costs. | [R289](https://kubernetes.io/docs/concepts/security/multi-tenancy/) |
| [094](chapters/094-kubernetes-cost-management-and-finops.md#2-kubernetes-cost-anatomy) | Billed and effective costs have different treatment of commitments. | [R184](https://focus.finops.org/docs/specification/v1-5/columns/cost-and-usage/effective-cost/) |
| [095](chapters/095-gitops-and-governance-project.md#9-network-isolation-and-allowed-dependencies-lab-06) | A NetworkPolicy can specify both traffic directions. | [R302](https://kubernetes.io/docs/concepts/services-networking/network-policies/) |
| [096](chapters/096-crds-operators-and-custom-controllers.md#2-key-api-design-principles) | CRDs support structural OpenAPI v3 validation. | [R426](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/) |
| [097](chapters/097-gpu-scheduling-and-ai-workloads.md#12-lab-11--gpu-observability) | DCGM Exporter provides GPU metrics for Prometheus. | [R156](https://docs.nvidia.com/datacenter/dcgm/latest/installation/install-dcgm-exporter.html) |
| [098](chapters/098-multi-cluster-administration-and-fleet-management.md#13-lab-11--controlled-cross-cluster-failover-rehearsal) | A Kustomize base contains a kustomization file. | [R432](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/) |
| [099](chapters/099-production-change-management-and-sre-runbooks.md#10-lab-08--rollback-and-forward-fix-decision) | Rollout undo can target an earlier revision. | [R362](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/) |
| [100](chapters/100-advanced-production-recovery-project.md#12-lab-10--stateful-recovery-and-data-integrity) | Python provides a context manager for closing resources. | [R160](https://docs.python.org/3/library/sqlite3.html) |
| [101](chapters/101-build-a-production-ready-kubernetes-cluster.md#5-lab-03--infrastructure-as-code-repository) | Terraform plan supports an explicit state lock timeout. | [R063](https://developer.hashicorp.com/terraform/cli/commands/init) |
| [102](chapters/102-deploy-a-highly-available-stateful-application.md#7-lab-05--deploy-the-ha-database-custom-resource) | CloudNativePG Cluster manifests use postgresql.cnpg.io/v1. | [R051](https://cloudnative-pg.io/docs/1.31/quickstart/) |
| [103](chapters/103-simulate-complex-kubernetes-failures.md#14-lab-13--application-failure-with-suspended-gitops-reconciliation) | Suspended Flux reconciliation pauses application of new revisions. | [R179](https://fluxcd.io/flux/components/kustomize/kustomizations/) |
| [104](chapters/104-upgrade-recover-and-validate-a-production-cluster.md#10-lab-09--control-plane-upgrade) | kubeadm documents planning before upgrade. | [R402](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/) |
| [105](chapters/105-kubernetes-administrator-and-sre-final-assessment.md#7-exercise-04--scheduling-capacity-and-disruption-5-points) | PDBs limit voluntary disruptions through eviction. | [R325](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) |

### Additional provider checks

- [GKE network isolation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/network-isolation) distinguishes private nodes from control-plane endpoint access and permits overrides. Chapter 086 includes those checks.
- The [AKS control-plane procedure](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane) covers an independent control-plane change. Chapters 082, 084, 085 and 104 now identify its scope.
- Chapter 104 distinguishes [EKS control-plane rollback](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html) from [AKS pool rollback](https://learn.microsoft.com/en-us/azure/aks/roll-back-node-pool-version). Eligibility depends on the operation and its completion time.

## Section reports

The [reviewed chapter snapshot](https://github.com/sssamant21/platform-engineering-tutorials/tree/9c6a8d12f17ef96349747b55f09b8eab702cdce2/kubernetes) contains the following reports. Each lists corrections, checks, limitations and links to the chapter sections. Local denotes exercise design, assessment rules or other course material. Start with the [chapter index](README.md) or [master plan](MASTER-PLAN.md).

| Chapters | Topics | Section links |
|---|---|---:|
| [001–010](REVIEW-001-010.md) | Fundamentals and installation | 154 |
| [011–020](REVIEW-011-020.md) | API resources and workloads | 198 |
| [021–030](REVIEW-021-030.md) | Scheduling and networking | 215 |
| [031–040](REVIEW-031-040.md) | Storage and configuration | 161 |
| [041–050](REVIEW-041-050.md) | Security and node operations | 167 |
| [051–060](REVIEW-051-060.md) | Availability and monitoring | 168 |
| [061–070](REVIEW-061-070.md) | Troubleshooting and autoscaling | 194 |
| [071–080](REVIEW-071-080.md) | Recovery and Amazon EKS | 201 |
| [081–090](REVIEW-081-090.md) | Azure AKS and Google GKE | 205 |
| [091–100](REVIEW-091-100.md) | GitOps and platform operations | 210 |
| [101–105](REVIEW-101-105.md) | Capstones and assessment | 126 |

## Lab evidence and publication readiness

The [lab records](PROGRESS-TRACKER.md#lab-records) cover all 105 chapters in 11 batches. The course remains an educational draft. No chapter has full operational acceptance.

| Evidence | Decision |
|---|---|
| [Networking](LAB-021-030.md) and [tenant governance](LAB-091-100.md) | Chapters 026, 030, 093 and 095 observed successful requests where isolation was expected. The lab networks lacked policy enforcement. Repeat both allowed and denied traffic tests with an enforcing CNI before accepting isolation. |
| [Fundamentals](LAB-001-010.md), [workloads](LAB-011-020.md), [storage](LAB-031-040.md) and [security](LAB-041-050.md) | Retain the Linux lab substitutions and the outstanding Windows, storage, identity and upgrade checks in the published records. |
| [Monitoring](LAB-051-060.md) and [scaling](LAB-061-070.md) | Chapter 058 recorded both firing and resolution at a local receiver. External delivery and receiver outages remain open. Chapters 066 and 070 recovered to one Ready replica. |
| [Recovery and EKS](LAB-071-080.md) and [AKS and GKE](LAB-081-090.md) | Keep local volume checks separate from live CSI, Velero and managed cloud validation. |
| [Capstones](LAB-101-105.md) | The offline models and local PostgreSQL runs cover separate parts of the exercises. Live capstone execution and independent assessment remain open. |

The 26 December source audit rendered 132 Kubernetes Markdown pages locally, including the 11 lab records. All three chapter lists matched, all 1,999 section links followed the chapter order and all 585 distinct HTTPS destinations matched the review inventory. Local links and fragments resolved. The audit also parsed 202 YAML blocks, checked Bash and Python syntax and repeated the capstone checks. It did not refresh external HTTP results or rerun strict Kubernetes schemas.

## Regression results from 25 December

| Area | Evidence and limits |
|---|---|
| Navigation | Three ordered chapter lists and 21 parts. The roadmap and chapter headers now use consistent part names. Part 16 covers EKS. AKS begins in Part 17. All 1,999 second-level chapter headings are indexed once in order, excluding examples inside code fences. |
| Sources | All 585 distinct destinations across 1,347 chapter citations appear in the report series. This verifies the mapping. See below for retrieval dates and changes. |
| YAML | 202 standalone blocks. 219 objects passed strict checks against both 1.34 and 1.37 schemas, including two Chapter 039 patches merged with their base. Another 29 objects outside the schema sets and 35 other documents received parsing only in this regression. See the reports for separate vendor checks. |
| Commands | PowerShell 7.4.19 parsed 1,558 blocks on Linux. Bash syntax checks passed for 40 blocks and Python parsing passed for 13. These checks do not execute commands. |
| Monitoring and diagrams | Prometheus 3.5.0 promtool accepted 64 expressions wrapped as recording rules. Mermaid 11 rendered 14 diagrams to SVG in headless Chromium. Production metric availability and values depend on the installation. |
| Database | The final batch exercised 19 SQL blocks on PostgreSQL 18.7 with two streaming standbys and a separate point-in-time restore. CloudNativePG orchestration remains untested. |
| Assessment | 16 exercises across nine domains total 100 points. The scorer was checked across every total with both readiness states and with missing or invalid evidence. No candidate was assessed. |

## Local website rehearsal from 25 December

A local preview used the existing Pages stylesheet and navigation shell with a Markdown renderer and newly rendered SVGs. It contained 105 chapters, four navigation and audit pages, 11 review reports and the original reference inventory. All 121 pages loaded in Chromium at 390 and 1,440 pixels with one main title, no page-level horizontal overflow and no missing images. All 5,662 local link and asset references checked from the Kubernetes pages and the root landing page resolved. The OpenShift files matched the existing Pages snapshot byte for byte. These results apply to the preview. Public deployment and live verification remain pending.

The expanded source checker resolved 2,741 internal links including the report series. Four deliberate errors in a temporary copy triggered the expected failures for a broken section link, a duplicate heading, a mismatched part title and a conflicting reference ID. The review also disambiguated repeated headings in Chapters 035 and 088.

## Reference follow-up

The [26 December recheck](REFERENCE-AUDIT.md#26-december-2026-recheck) covered the 585 published reference destinations. It replaced 64 redirects with verified direct links. Eleven destinations already appeared in other citations. The updated chapters therefore use 574 distinct URLs and the section reports retain all 585 IDs. The earlier counts below describe the original checks.

### Earlier retrieval history

The [original destination inventory](REFERENCE-AUDIT.md#destination-inventory) preserves the earlier URLs, line numbers and HTTP results. On 25 December 2026 a web reader retrieved the two previously unresolved Chapter 043 manual pages for [mount information](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html) and [process status](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html). Direct access may vary by network.

Ten destinations changed since that inventory. R156 now links directly to the NVIDIA installation guide. R048–R055 and R190 now use CloudNativePG 1.31 documentation and its v1.31.0 schema. Use the section reports for the current links. The retrieval evidence spans the review series. A simultaneous fresh HTTP check of every destination was outside this final regression.

## Repeat the offline checks

Run from the repository root with Python 3.12 and Bash in a disposable environment.

```bash
python -m pip install markdown-it-py==4.4.0 PyYAML==6.0.3 kubernetes-validate==1.37.0 promql-parser==0.12.0
python kubernetes/check_curriculum.py
python kubernetes/check_capstones.py
```

The [checker](check_curriculum.py) checks navigation, report coverage, reference identifiers, syntax of Bash and Python examples, YAML schemas and assessment allocations. The [capstone checker](check_capstones.py) tests assessment behavior and offline models. Run it only after reviewing the embedded Python. PowerShell execution, live Prometheus queries, diagram rendering, database and website tests are separate. The schema versions are regression baselines. Always validate against the target cluster and installed APIs.

## Release checklist

- Keep draft notices, evidence limits and cost warnings visible. Obtain release approval before publishing.
- Include all 132 Markdown pages and both linked Python checkers, preserve the existing OpenShift routes and check the generated site again at the exact deployment revision. Verify public routes after deployment.
- For operational acceptance, run the remaining Windows, Kubernetes, network, storage, provider, controller, recovery and upgrade workflows in authorized disposable environments. Record versions and cleanup evidence. Resolve outstanding batch limitations, especially network isolation in Chapters 026, 030, 093 and 095.
- Obtain independent technical review before marking chapters complete.
