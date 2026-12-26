# Kubernetes Administration — Master Plan

> **105 chapters · 21 parts · EKS, AKS, GKE · hands-on Kubernetes administration and SRE.**

## Learning outcomes

Install, secure, operate, observe, troubleshoot, scale, upgrade, back up and recover Kubernetes clusters across local environments and managed cloud platforms. The chapters combine explanations, lab procedures, troubleshooting and assessment. See the [chapter index](README.md) and [validation tracker](PROGRESS-TRACKER.md) for evidence and open checks.

## Curriculum

### Part 01 — Kubernetes Fundamentals (Chapters 001–005)

- [Chapter 001 — What Is Kubernetes? Architecture and Use Cases](chapters/001-what-is-kubernetes.md)
- [Chapter 002 — Containers, Images and Container Runtimes](chapters/002-containers-images-and-container-runtimes.md)
- [Chapter 003 — Kubernetes Architecture and Components](chapters/003-kubernetes-architecture-and-components.md)
- [Chapter 004 — Control Plane, Worker Nodes and etcd](chapters/004-control-plane-worker-nodes-and-etcd.md)
- [Chapter 005 — Kubernetes Objects, YAML and Declarative Management](chapters/005-kubernetes-objects-yaml-and-declarative-management.md)

### Part 02 — Cluster Installation and Setup (Chapters 006–010)

- [Chapter 006 — kubectl Installation and kubeconfig](chapters/006-kubectl-installation-and-kubeconfig.md)
- [Chapter 007 — Kubernetes Local Lab with kind and Minikube](chapters/007-kubernetes-local-lab-with-kind-and-minikube.md)
- [Chapter 008 — kubeadm Cluster Installation](chapters/008-kubeadm-cluster-installation.md)
- [Chapter 009 — Containerd, CNI and CoreDNS Configuration](chapters/009-containerd-cni-and-coredns-configuration.md)
- [Chapter 010 — Cluster Installation and Verification Project](chapters/010-cluster-installation-and-verification-project.md)

### Part 03 — Kubernetes API and Resource Administration (Chapters 011–015)

- [Chapter 011 — Kubernetes API and API Resources](chapters/011-kubernetes-api-and-api-resources.md)
- [Chapter 012 — Namespaces, Labels and Annotations](chapters/012-namespaces-labels-and-annotations.md)
- [Chapter 013 — kubectl Advanced Administration](chapters/013-kubectl-advanced-administration.md)
- [Chapter 014 — Resource Lifecycle, Finalizers and Garbage Collection](chapters/014-resource-lifecycle-finalizers-and-garbage-collection.md)
- [Chapter 015 — Resource Management and Administration Lab](chapters/015-resource-management-and-administration-lab.md)

### Part 04 — Pods and Workload Controllers (Chapters 016–020)

- [Chapter 016 — Pod Architecture and Lifecycle](chapters/016-pod-architecture-and-lifecycle.md)
- [Chapter 017 — Init Containers, Sidecars and Probes](chapters/017-init-containers-sidecars-and-probes.md)
- [Chapter 018 — Deployments, ReplicaSets and Rollouts](chapters/018-deployments-replicasets-and-rollouts.md)
- [Chapter 019 — StatefulSets, DaemonSets, Jobs and CronJobs](chapters/019-statefulsets-daemonsets-jobs-and-cronjobs.md)
- [Chapter 020 — Workload Administration and Recovery Lab](chapters/020-workload-administration-and-recovery-lab.md)

### Part 05 — Scheduling and Resource Management (Chapters 021–025)

- [Chapter 021 — Kubernetes Scheduler Internals](chapters/021-kubernetes-scheduler-internals.md)
- [Chapter 022 — Node Selectors and Affinity Rules](chapters/022-node-selectors-and-affinity-rules.md)
- [Chapter 023 — Taints, Tolerations and Topology Spread](chapters/023-taints-tolerations-and-topology-spread.md)
- [Chapter 024 — Resource Requests, Limits, QoS and Quotas](chapters/024-resource-requests-limits-qos-and-quotas.md)
- [Chapter 025 — Scheduling and Resource Pressure Troubleshooting Lab](chapters/025-scheduling-and-resource-pressure-troubleshooting-lab.md)

### Part 06 — Kubernetes Networking (Chapters 026–030)

- [Chapter 026 — Kubernetes Networking Architecture and CNI](chapters/026-kubernetes-networking-architecture-and-cni.md)
- [Chapter 027 — Services and Load Balancing](chapters/027-services-and-load-balancing.md)
- [Chapter 028 — CoreDNS and Service Discovery](chapters/028-coredns-and-service-discovery.md)
- [Chapter 029 — Ingress Controllers and Gateway API](chapters/029-ingress-controllers-and-gateway-api.md)
- [Chapter 030 — Kubernetes NetworkPolicies and Network Security](chapters/030-kubernetes-networkpolicies-and-network-security.md)

### Part 07 — Kubernetes Storage (Chapters 031–035)

- [Chapter 031 — Kubernetes Volumes, PersistentVolumes and PersistentVolumeClaims](chapters/031-kubernetes-volumes-pvs-and-pvcs.md)
- [Chapter 032 — StorageClasses and CSI Drivers](chapters/032-storageclasses-and-csi-drivers.md)
- [Chapter 033 — Dynamic Provisioning and Volume Access Modes](chapters/033-dynamic-provisioning-and-volume-access-modes.md)
- [Chapter 034 — Volume Expansion, Snapshots and Storage Lifecycle](chapters/034-volume-expansion-snapshots-and-storage-lifecycle.md)
- [Chapter 035 — Storage Failure and Recovery Lab](chapters/035-storage-failure-and-recovery-lab.md)

### Part 08 — Configuration Management (Chapters 036–040)

- [Chapter 036 — ConfigMaps and Secrets](chapters/036-configmaps-and-secrets.md)
- [Chapter 037 — Secret Management and Rotation](chapters/037-secret-management-and-rotation.md)
- [Chapter 038 — Helm Installation, Charts and Releases](chapters/038-helm-installation-charts-and-releases.md)
- [Chapter 039 — Kustomize and Environment Overlays](chapters/039-kustomize-and-environment-overlays.md)
- [Chapter 040 — Configuration Management and Rollback Lab](chapters/040-configuration-management-and-rollback-lab.md)

### Part 09 — Kubernetes Security (Chapters 041–045)

- [Chapter 041 — Kubernetes Authentication and RBAC](chapters/041-kubernetes-authentication-and-rbac.md)
- [Chapter 042 — ServiceAccounts and Workload Identity](chapters/042-serviceaccounts-and-workload-identity.md)
- [Chapter 043 — Pod Security Standards and Security Contexts](chapters/043-pod-security-standards-and-security-contexts.md)
- [Chapter 044 — Admission Policies and Image Security](chapters/044-admission-policies-and-image-security.md)
- [Chapter 045 — Kubernetes Security Hardening Project](chapters/045-kubernetes-security-hardening-project.md)

### Part 10 — Node Operations and Troubleshooting (Chapters 046–050)

- [Chapter 046 — Node Architecture, Kubelet and Node Conditions](chapters/046-node-architecture-kubelet-and-node-conditions.md)
- [Chapter 047 — Cordon, Drain and Node Maintenance](chapters/047-cordon-drain-and-node-maintenance.md)
- [Chapter 048 — Kubernetes Version Upgrades](chapters/048-kubernetes-version-upgrades.md)
- [Chapter 049 — Certificate Management and Rotation](chapters/049-certificate-management-and-rotation.md)
- [Chapter 050 — Cluster Upgrade and Maintenance Project](chapters/050-cluster-upgrade-and-maintenance-project.md)

### Part 11 — High Availability and Disaster Recovery (Chapters 051–055)

- [Chapter 051 — High Availability Control Plane Design](chapters/051-high-availability-control-plane-design.md)
- [Chapter 052 — etcd Operations, Quorum and Recovery](chapters/052-etcd-operations-quorum-and-recovery.md)
- [Chapter 053 — PodDisruptionBudgets and Graceful Shutdown](chapters/053-poddisruptionbudgets-and-graceful-shutdown.md)
- [Chapter 054 — Multi-Zone Availability and Failure Domains](chapters/054-multi-zone-availability-and-failure-domains.md)
- [Chapter 055 — High Availability Failure Simulation Project](chapters/055-high-availability-failure-simulation-project.md)

### Part 12 — Observability and Monitoring (Chapters 056–060)

- [Chapter 056 — Kubernetes Metrics, Logs and Events](chapters/056-kubernetes-metrics-logs-and-events.md)
- [Chapter 057 — Metrics Server and Prometheus](chapters/057-metrics-server-and-prometheus.md)
- [Chapter 058 — Grafana Dashboards and Alertmanager](chapters/058-grafana-dashboards-and-alertmanager.md)
- [Chapter 059 — OpenTelemetry and Distributed Tracing](chapters/059-opentelemetry-and-distributed-tracing.md)
- [Chapter 060 — Production Observability and Alerting Project](chapters/060-production-observability-and-alerting-project.md)

### Part 13 — Troubleshooting and Incident Response (Chapters 061–065)

- [Chapter 061 — Kubernetes Troubleshooting Methodology](chapters/061-kubernetes-troubleshooting-methodology.md)
- [Chapter 062 — Container Startup and Image Pull Failures](chapters/062-container-startup-and-image-pull-failures.md)
- [Chapter 063 — Pending, Evicted, OOMKilled and CrashLoopBackOff Pods](chapters/063-pending-evicted-oomkilled-and-crashloopbackoff-pods.md)
- [Chapter 064 — Node, Network, DNS and Control Plane Failures](chapters/064-node-network-dns-and-control-plane-failures.md)
- [Chapter 065 — Production Incident Investigation Project](chapters/065-production-incident-investigation-project.md)

### Part 14 — Autoscaling and Capacity Management (Chapters 066–070)

- [Chapter 066 — Horizontal Pod Autoscaler](chapters/066-horizontal-pod-autoscaler.md)
- [Chapter 067 — Vertical Pod Autoscaler](chapters/067-vertical-pod-autoscaler.md)
- [Chapter 068 — Cluster Autoscaler and Karpenter](chapters/068-cluster-autoscaler-and-karpenter.md)
- [Chapter 069 — CPU, Memory, Network and Storage Capacity Planning](chapters/069-cpu-memory-network-and-storage-capacity-planning.md)
- [Chapter 070 — Kubernetes Performance and Scaling Project](chapters/070-kubernetes-performance-and-scaling-project.md)

### Part 15 — Backup, Disaster Recovery and Business Continuity (Chapters 071–075)

- [Chapter 071 — Kubernetes Backup Strategy and RPO/RTO](chapters/071-kubernetes-backup-strategy-and-rpo-rto.md)
- [Chapter 072 — etcd Backup and Restore](chapters/072-etcd-backup-and-restore.md)
- [Chapter 073 — Velero and Persistent Volume Backups](chapters/073-velero-and-persistent-volume-backups.md)
- [Chapter 074 — Cross-Cluster Restore and Disaster Recovery](chapters/074-cross-cluster-restore-and-disaster-recovery.md)
- [Chapter 075 — Disaster Recovery Simulation Project](chapters/075-disaster-recovery-simulation-project.md)

### Part 16 — Amazon EKS Administration (Chapters 076–080)

- [Chapter 076 — Amazon EKS Architecture and Provisioning](chapters/076-amazon-eks-architecture-and-provisioning.md)
- [Chapter 077 — EKS Node Groups and Karpenter](chapters/077-eks-node-groups-and-karpenter.md)
- [Chapter 078 — EKS Networking, Load Balancers and Storage](chapters/078-eks-networking-load-balancers-and-storage.md)
- [Chapter 079 — EKS Security, Identity, Monitoring and Upgrades](chapters/079-eks-security-identity-monitoring-and-upgrades.md)
- [Chapter 080 — EKS Production Operations Project](chapters/080-eks-production-operations-project.md)

### Part 17 — Azure Kubernetes Service (Chapters 081–085)

- [Chapter 081 — Azure AKS Architecture and Provisioning](chapters/081-azure-aks-architecture-and-provisioning.md)
- [Chapter 082 — AKS Node Pools and Autoscaling](chapters/082-aks-node-pools-and-autoscaling.md)
- [Chapter 083 — AKS Networking, Load Balancing and Storage](chapters/083-aks-networking-load-balancing-and-storage.md)
- [Chapter 084 — AKS Identity, Security, Monitoring and Upgrades](chapters/084-aks-identity-security-monitoring-and-upgrades.md)
- [Chapter 085 — AKS Production Operations Project](chapters/085-aks-production-operations-project.md)

### Part 18 — Google Kubernetes Engine (Chapters 086–090)

- [Chapter 086 — Google GKE Architecture, Control Plane and Cluster Provisioning](chapters/086-google-gke-architecture-control-plane-and-cluster-provisioning.md)
- [Chapter 087 — GKE Standard vs Autopilot, Node Pools and Autoscaling](chapters/087-gke-standard-vs-autopilot-node-pools-and-autoscaling.md)
- [Chapter 088 — GKE Networking, VPC-Native Clusters, Load Balancing and Storage](chapters/088-gke-networking-vpc-native-clusters-load-balancing-and-storage.md)
- [Chapter 089 — GKE Security, Workload Identity Federation, IAM, Monitoring and Upgrades](chapters/089-gke-security-workload-identity-federation-iam-monitoring-and-upgrades.md)
- [Chapter 090 — GKE Production Administration, Troubleshooting and Recovery Project](chapters/090-gke-production-administration-troubleshooting-and-recovery-project.md)

### Part 19 — GitOps and Platform Automation (Chapters 091–095)

- [Chapter 091 — GitOps with Argo CD and Flux](chapters/091-gitops-with-argo-cd-and-flux.md)
- [Chapter 092 — Policy as Code with Kyverno and Gatekeeper](chapters/092-policy-as-code-with-kyverno-and-gatekeeper.md)
- [Chapter 093 — Multi-Tenancy and Namespace Governance](chapters/093-multi-tenancy-and-namespace-governance.md)
- [Chapter 094 — Kubernetes Cost Management and FinOps](chapters/094-kubernetes-cost-management-and-finops.md)
- [Chapter 095 — GitOps and Governance Project](chapters/095-gitops-and-governance-project.md)

### Part 20 — Advanced Platform Engineering and Production Operations (Chapters 096–100)

- [Chapter 096 — CRDs, Operators and Custom Controllers](chapters/096-crds-operators-and-custom-controllers.md)
- [Chapter 097 — GPU Scheduling and AI Workloads](chapters/097-gpu-scheduling-and-ai-workloads.md)
- [Chapter 098 — Multi-Cluster Administration and Fleet Management](chapters/098-multi-cluster-administration-and-fleet-management.md)
- [Chapter 099 — Production Change Management and SRE Runbooks](chapters/099-production-change-management-and-sre-runbooks.md)
- [Chapter 100 — Advanced Production Recovery Project](chapters/100-advanced-production-recovery-project.md)

### Part 21 — Final Enterprise Kubernetes Capstone (Chapters 101–105)

- [Chapter 101 — Build a Production-Ready Kubernetes Cluster](chapters/101-build-a-production-ready-kubernetes-cluster.md)
- [Chapter 102 — Deploy a Highly Available Stateful Application](chapters/102-deploy-a-highly-available-stateful-application.md)
- [Chapter 103 — Simulate Complex Kubernetes Failures](chapters/103-simulate-complex-kubernetes-failures.md)
- [Chapter 104 — Upgrade, Recover and Validate a Production Cluster](chapters/104-upgrade-recover-and-validate-a-production-cluster.md)
- [Chapter 105 — Kubernetes Administrator and SRE Final Assessment](chapters/105-kubernetes-administrator-and-sre-final-assessment.md)

## Chapter acceptance standard

1. Explain objectives, prerequisites and architecture.
2. Provide tested, copyable commands and version/platform assumptions.
3. Include hands-on lab, expected observations, validation and failure diagnosis.
4. Document safety boundaries, production practices, rollback and cleanup.
5. Mark complete only after content and lab review; do not claim production validation based only on a local simulation.

## Lab safety

Use disposable kind clusters for destructive exercises. Treat EKS, AKS and GKE examples as potentially billable. Never run disruptive commands against production without approved change control and tested backups.
