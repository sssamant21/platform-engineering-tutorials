# GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series

**Author and Maintainer — Surendra Samant**

[Copyright and licensing](../COPYRIGHT.md)

**100 chapters · 20 modules · EKS / AKS / GKE**

This track teaches production-oriented platform engineering using GitLab CI/CD for continuous integration and artifact publishing, Helm for Kubernetes packaging, and Argo CD for GitOps reconciliation.

[Validation tracker](VALIDATION.md) · [Readiness report](READINESS.md)

## Reference architecture

- Shared Kubernetes cluster with separate `demo-dev`, `demo-test`, `demo-staging` and `demo-prod` namespaces (training baseline).
- Production-grade RBAC, identity, network policy, resource quotas, approval gates, observability and recovery.
- Explicit evaluation of dedicated production clusters for stronger isolation.
- Immutable artifacts and reviewed GitOps promotions; Argo CD manages Kubernetes desired state.
- All examples use generic, organization-neutral application names.

## Using the labs

- Start each module with its own prerequisites. The shared demo namespaces, provider-specific staging clusters and final capstone are separate environments. Never transfer a context or identity between exercises by assumption.
- A protected branch such as `main` is a moving target. For branch-tracking exercises, protect the merge before automatic reconciliation and record the resolved commit. For the final project, pin the reviewed chart commit and promote the verified image digest.
- Use the platform-owned project and workload settings from Chapters 096–098 together. The release name is `capstone-lab`, the application namespace is `enterprise-gitops-lab` and the Service targets port `http`. The earlier recovery marker exercise has separate namespaces.
- Record observed recovery time and the verified data gap against approved RTO and RPO targets. An offline score, health probe or dry run does not certify live recovery.

## Master module plan (5 chapters per module)

| Module | Chapters | Focus |
| --- | --- | --- |
| [01](#module-01) | 001–005 | DevOps, Git, GitLab and GitOps foundations |
| [02](#module-02) | 006–010 | GitLab repository governance and branching |
| [03](#module-03) | 011–015 | GitLab CI/CD fundamentals and runners |
| [04](#module-04) | 016–020 | Pipeline design, testing and artifacts |
| [05](#module-05) | 021–025 | Container builds and software supply-chain security |
| [06](#module-06) | 026–030 | Kubernetes deployment fundamentals |
| [07](#module-07) | 031–035 | Enterprise Helm chart engineering |
| [08](#module-08) | 036–040 | Argo CD fundamentals and installation |
| [09](#module-09) | 041–045 | Argo CD Applications and ApplicationSets |
| [10](#module-10) | 046–050 | Argo CD security, multi-tenancy and HA |
| [11](#module-11) | 051–055 | Environment promotion and release governance |
| [12](#module-12) | 056–060 | Progressive delivery, rollback and Argo Rollouts |
| [13](#module-13) | 061–065 | Secrets, policy and workload identity |
| [14](#module-14) | 066–070 | GitOps on Amazon EKS |
| [15](#module-15) | 071–075 | GitOps on Azure AKS |
| [16](#module-16) | 076–080 | GitOps on Google GKE |
| [17](#module-17) | 081–085 | Multi-cloud, multi-cluster and fleet operations |
| [18](#module-18) | 086–090 | Observability, SLOs and troubleshooting |
| [19](#module-19) | 091–095 | Reliability, disaster recovery and resilience |
| [20](#module-20) | 096–100 | Enterprise end-to-end capstone and SRE assessment |

## Chapters

### Module 01

**DevOps, Git, GitLab and GitOps foundations**

- [001 — Enterprise DevOps, GitLab CI/CD, GitOps, Helm and Argo CD Fundamentals](01-foundations/001-enterprise-devops-gitlab-cicd-gitops-helm-argocd-fundamentals.md)

- [002 — Git, GitLab Repositories, Branching and Enterprise Merge Request Governance](01-foundations/002-git-gitlab-repositories-branching-merge-request-governance.md)

- [003 — GitLab CI/CD Architecture, Pipelines, Jobs, Stages and Runners](01-foundations/003-gitlab-cicd-architecture-pipelines-jobs-stages-runners.md)

- [004 — GitLab CI/CD Variables, Secrets, Artifacts, Caching and Secure Pipeline Configuration](01-foundations/004-gitlab-cicd-variables-secrets-artifacts-caching-secure-configuration.md)

- [005 — Enterprise GitLab CI/CD Foundations Capstone: Secure Pipeline and Release Governance](01-foundations/005-enterprise-gitlab-cicd-foundations-capstone.md)

### Module 02

**GitLab repository governance and branching**

- [006 — Enterprise GitLab Repository Administration, Groups, Projects and Access Control](02-gitlab-repository-administration/006-enterprise-gitlab-groups-projects-access-control.md)

- [007 — GitLab Protected Branches, Tags, CODEOWNERS and Approval Policies](02-gitlab-repository-administration/007-gitlab-protected-branches-tags-codeowners-approval-policies.md)

- [008 — GitLab Merge Request Workflows, Branching Strategies and Release Governance](02-gitlab-repository-administration/008-gitlab-merge-request-workflows-branching-strategies-release-governance.md)

- [009 — GitLab Repository Security, Audit Events, Compliance and Secret Protection](02-gitlab-repository-administration/009-gitlab-repository-security-audit-compliance-secret-protection.md)

- [010 — GitLab Repository Administration, Security and Governance Capstone](02-gitlab-repository-administration/010-gitlab-repository-administration-security-governance-capstone.md)

### Module 03

**GitLab CI/CD fundamentals and runners**

- [011 — GitLab CI/CD YAML Fundamentals, Pipeline Structure and Execution Rules](03-gitlab-cicd-fundamentals/011-gitlab-ci-yaml-fundamentals-pipeline-structure-execution-rules.md)

- [012 — GitLab CI/CD Jobs, Stages, Dependencies and DAG Optimization](03-gitlab-cicd-fundamentals/012-gitlab-ci-jobs-stages-dependencies-dag-optimization.md)

- [013 — GitLab CI/CD Variables, Environments, Secrets and Configuration Precedence](03-gitlab-cicd-fundamentals/013-gitlab-cicd-variables-environments-secrets-configuration-precedence.md)

- [014 — GitLab CI/CD Artifacts, Caching, Reports and Pipeline Data Flow](03-gitlab-cicd-fundamentals/014-gitlab-cicd-artifacts-caching-reports-pipeline-data-flow.md)

- [015 — GitLab CI/CD Fundamentals and Pipeline Reliability Capstone](03-gitlab-cicd-fundamentals/015-gitlab-cicd-fundamentals-pipeline-reliability-capstone.md)

### Module 04

**Pipeline design, testing and artifacts**

- [016 — GitLab Runner Architecture, Executors, Registration and Lifecycle](04-pipeline-design-testing-artifacts/016-gitlab-runner-architecture-executors-registration-lifecycle.md)

- [017 — GitLab Runner Security, Isolation, Autoscaling and Kubernetes Executors](04-pipeline-design-testing-artifacts/017-gitlab-runner-security-isolation-autoscaling-kubernetes-executors.md)

- [018 — GitLab CI/CD Reusable Pipelines, Includes, Templates and Child Pipelines](04-pipeline-design-testing-artifacts/018-gitlab-cicd-reusable-pipelines-includes-templates-child-pipelines.md)

- [019 — GitLab CI/CD Pipeline Testing, Quality Gates, Security Scanning and Failure Recovery](04-pipeline-design-testing-artifacts/019-gitlab-cicd-pipeline-testing-quality-gates-security-scanning-failure-recovery.md)

- [020 — Enterprise GitLab Pipeline Design, Testing and Runner Operations Capstone](04-pipeline-design-testing-artifacts/020-enterprise-gitlab-pipeline-design-testing-runner-operations-capstone.md)

### Module 05

**Container builds and software supply-chain security**

- [021 — Secure Container Image Builds, Registries and Immutable Tags](05-container-builds-supply-chain-security/021-secure-container-image-builds-registries-immutable-tags.md)

- [022 — Container Image Vulnerability Scanning, SBOM Generation and Dependency Security](05-container-builds-supply-chain-security/022-container-image-vulnerability-scanning-sbom-dependency-security.md)

- [023 — Container Image Signing, Provenance Attestations and SLSA Supply-Chain Controls](05-container-builds-supply-chain-security/023-container-image-signing-provenance-attestations-slsa-supply-chain-controls.md)

- [024 — Secure CI/CD Supply-Chain Policies, Artifact Promotion and Registry Governance](05-container-builds-supply-chain-security/024-secure-cicd-supply-chain-policies-artifact-promotion-registry-governance.md)

- [025 — Enterprise Container Supply-Chain Security and Artifact Promotion Capstone](05-container-builds-supply-chain-security/025-enterprise-container-supply-chain-security-artifact-promotion-capstone.md)

### Module 06

**Kubernetes deployment fundamentals**

- [026 — Kubernetes Deployment Fundamentals for GitLab CI/CD and GitOps](06-kubernetes-deployment-fundamentals/026-kubernetes-deployment-fundamentals-gitlab-cicd-gitops.md)

- [027 — Kubernetes Configuration Management, Secrets and Environment Isolation for GitOps](06-kubernetes-deployment-fundamentals/027-kubernetes-configuration-management-secrets-environment-isolation-gitops.md)

- [028 — Kubernetes Services, Ingress, DNS and Application Connectivity for GitOps](06-kubernetes-deployment-fundamentals/028-kubernetes-services-ingress-dns-application-connectivity-gitops.md)

- [029 — Kubernetes Deployment Strategies, Health Checks, Autoscaling and Release Reliability](06-kubernetes-deployment-fundamentals/029-kubernetes-deployment-strategies-health-checks-autoscaling-release-reliability.md)

- [030 — Kubernetes Deployment, Connectivity and Release Reliability Capstone](06-kubernetes-deployment-fundamentals/030-kubernetes-deployment-connectivity-release-reliability-capstone.md)

### Module 07

**Enterprise Helm chart engineering**

- [031 — Helm Architecture, Charts, Templates and Values Fundamentals](07-enterprise-helm-chart-engineering/031-helm-architecture-charts-templates-values-fundamentals.md)

- [032 — Advanced Helm Templates, Functions, Helpers and Values Schema Design](07-enterprise-helm-chart-engineering/032-advanced-helm-templates-functions-helpers-values-schema-design.md)

- [033 — Helm Dependencies, OCI Registries, Chart Packaging and Supply-Chain Security](07-enterprise-helm-chart-engineering/033-helm-dependencies-oci-registries-chart-packaging-supply-chain-security.md)

- [034 — Helm Release Lifecycle, Upgrades, Rollbacks and Production Troubleshooting](07-enterprise-helm-chart-engineering/034-helm-release-lifecycle-upgrades-rollbacks-production-troubleshooting.md)

- [035 — Enterprise Helm Chart Engineering, Security and Release Operations Capstone](07-enterprise-helm-chart-engineering/035-enterprise-helm-chart-engineering-security-release-operations-capstone.md)

### Module 08

**Argo CD fundamentals and installation**

- [036 — Argo CD Architecture, GitOps Reconciliation and Core Components](08-argocd-fundamentals-installation/036-argocd-architecture-gitops-reconciliation-core-components.md)

- [037 — Argo CD Installation, Namespaces, RBAC and Initial Configuration](08-argocd-fundamentals-installation/037-argocd-installation-namespaces-rbac-initial-configuration.md)

- [038 — Argo CD CLI, UI, Authentication and Repository Connectivity](08-argocd-fundamentals-installation/038-argocd-cli-ui-authentication-repository-connectivity.md)

- [039 — Argo CD Application Creation, Synchronization, Health and Drift Detection](08-argocd-fundamentals-installation/039-argocd-application-creation-synchronization-health-drift-detection.md)

- [040 — Argo CD Installation, Application Operations and Recovery Capstone](08-argocd-fundamentals-installation/040-argocd-installation-application-operations-recovery-capstone.md)

### Module 09

**Argo CD Applications and ApplicationSets**

- [041 — Argo CD Application Architecture, Sources, Destinations and Multi-Environment Design](09-argocd-applications-applicationsets/041-argocd-application-architecture-sources-destinations-multi-environment-design.md)

- [042 — Argo CD ApplicationSets, Generators, Templates and Automated Application Provisioning](09-argocd-applications-applicationsets/042-argocd-applicationsets-generators-templates-automated-application-provisioning.md)

- [043 — Argo CD ApplicationSet Git and Cluster Generators for Multi-Environment Operations](09-argocd-applications-applicationsets/043-argocd-applicationset-git-cluster-generators-multi-environment-operations.md)

- [044 — Argo CD Multi-Source Applications, Helm Values Repositories and ApplicationSet Governance](09-argocd-applications-applicationsets/044-argocd-multi-source-applications-helm-values-repositories-applicationset-governance.md)

- [045 — Argo CD Applications and ApplicationSets Production Operations Capstone](09-argocd-applications-applicationsets/045-argocd-applications-applicationsets-production-operations-capstone.md)

### Module 10

**Argo CD security, multi-tenancy and HA**

- [046 — Argo CD Enterprise RBAC, SSO, AppProject Security and Multi-Tenancy](10-argocd-security-multitenancy-ha/046-argocd-enterprise-rbac-sso-appproject-security-multitenancy.md)

- [047 — Argo CD High Availability, Scaling and Production Resilience](10-argocd-security-multitenancy-ha/047-argocd-high-availability-scaling-production-resilience.md)

- [048 — Argo CD Security Hardening, Auditability and Operational Governance](10-argocd-security-multitenancy-ha/048-argocd-security-hardening-auditability-operational-governance.md)

- [049 — Argo CD Multi-Cluster Access, Credential Management and Secure Fleet Operations](10-argocd-security-multitenancy-ha/049-argocd-multicluster-access-credential-management-secure-fleet-operations.md)

- [050 — Argo CD Security, Multi-Tenancy and High Availability Production Capstone](10-argocd-security-multitenancy-ha/050-argocd-security-multitenancy-high-availability-production-capstone.md)

### Module 11

**Environment promotion and release governance**

- [051 — Environment Promotion Architecture and Release Governance](11-environment-promotion-release-governance/051-environment-promotion-architecture-release-governance.md)

- [052 — GitLab Promotion Pipelines, Approval Gates and Release Automation](11-environment-promotion-release-governance/052-gitlab-promotion-pipelines-approval-gates-release-automation.md)

- [053 — Production Change Windows, Release Evidence and Compliance Automation](11-environment-promotion-release-governance/053-production-change-windows-release-evidence-compliance-automation.md)

- [054 — GitOps Release Rollback, Disaster Recovery and Deployment Safety Controls](11-environment-promotion-release-governance/054-gitops-release-rollback-disaster-recovery-deployment-safety-controls.md)

- [055 — Enterprise Environment Promotion and Release Governance Capstone](11-environment-promotion-release-governance/055-enterprise-environment-promotion-release-governance-capstone.md)

### Module 12

**Progressive delivery, rollback and Argo Rollouts**

- [056 — Progressive Delivery Fundamentals: Canary, Blue-Green and Release Risk](12-progressive-delivery-advanced-deployment-strategies/056-progressive-delivery-fundamentals-canary-blue-green-release-risk.md)

- [057 — Argo Rollouts Canary Analysis, Traffic Routing and Automated Promotion](12-progressive-delivery-advanced-deployment-strategies/057-argo-rollouts-canary-analysis-traffic-routing-automated-promotion.md)

- [058 — Blue-Green Deployment, Preview Validation and Zero-Downtime Cutover Operations](12-progressive-delivery-advanced-deployment-strategies/058-blue-green-deployment-preview-validation-zero-downtime-cutover-operations.md)

- [059 — Feature Flags, Experimentation and Progressive Release Observability](12-progressive-delivery-advanced-deployment-strategies/059-feature-flags-experimentation-progressive-release-observability.md)

- [060 — Enterprise Progressive Delivery and Automated Recovery Capstone](12-progressive-delivery-advanced-deployment-strategies/060-enterprise-progressive-delivery-automated-recovery-capstone.md)

### Module 13

**Secrets, policy and workload identity**

- [061 — GitOps Secrets Management, External Secrets and Workload Identity Fundamentals](13-secrets-policy-workload-identity/061-gitops-secrets-management-external-secrets-workload-identity-fundamentals.md)

- [062 — SOPS, Sealed Secrets and Encryption Key Lifecycle for GitOps](13-secrets-policy-workload-identity/062-sops-sealed-secrets-encryption-key-lifecycle-gitops.md)

- [063 — Kubernetes Admission Policies, OPA Gatekeeper and Kyverno for GitOps Security](13-secrets-policy-workload-identity/063-kubernetes-admission-policies-opa-gatekeeper-kyverno-gitops-security.md)

- [064 — Policy-as-Code Supply Chain Security, Image Signing and Provenance Enforcement](13-secrets-policy-workload-identity/064-policy-as-code-supply-chain-security-image-signing-provenance-enforcement.md)

- [065 — Enterprise GitOps Security, Secrets and Policy Compliance Capstone](13-secrets-policy-workload-identity/065-enterprise-gitops-security-secrets-policy-compliance-capstone.md)

### Module 14

**GitOps on Amazon EKS**

- [066 — Amazon EKS GitOps Architecture, Cluster Bootstrap and Platform Foundations](14-amazon-eks/066-amazon-eks-gitops-architecture-cluster-bootstrap-platform-foundations.md)

- [067 — EKS Managed Node Groups, Karpenter and Production Capacity Automation](14-amazon-eks/067-eks-managed-node-groups-karpenter-production-capacity-automation.md)

- [068 — EKS Networking, AWS Load Balancer Controller and Storage Integration for GitOps](14-amazon-eks/068-eks-networking-aws-load-balancer-controller-storage-integration-gitops.md)

- [069 — EKS Security, Workload Identity, Observability and Upgrade Operations](14-amazon-eks/069-eks-security-workload-identity-observability-upgrade-operations.md)

- [070 — EKS Enterprise GitOps Production Operations and Disaster Recovery Capstone](14-amazon-eks/070-eks-enterprise-gitops-production-operations-disaster-recovery-capstone.md)

### Module 15

**GitOps on Azure AKS**

- [071 — Azure AKS GitOps Architecture, Cluster Provisioning and Platform Foundations](15-azure-aks/071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md)

- [072 — AKS Node Pools, Autoscaling, Scheduling and Production Capacity Management](15-azure-aks/072-aks-node-pools-autoscaling-scheduling-production-capacity-management.md)

- [073 — AKS Networking, Ingress, Azure Disk and Azure Files CSI Integration for GitOps](15-azure-aks/073-aks-networking-ingress-azure-disk-azure-files-csi-gitops.md)

- [074 — AKS Security, Microsoft Entra Workload Identity, Observability and Upgrade Operations](15-azure-aks/074-aks-security-microsoft-entra-workload-identity-observability-upgrade-operations.md)

- [075 — AKS Enterprise GitOps Production Operations and Disaster Recovery Capstone](15-azure-aks/075-aks-enterprise-gitops-production-operations-disaster-recovery-capstone.md)

### Module 16

**GitOps on Google GKE**

- [076 — Google Kubernetes Engine GitOps Architecture, Cluster Provisioning and Platform Foundations](16-google-gke/076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md)

- [077 — GKE Node Pools, Autoscaling, Scheduling and Production Capacity Management](16-google-gke/077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md)

- [078 — GKE Networking, Ingress, Gateway API and Persistent Storage Integration for GitOps](16-google-gke/078-gke-networking-ingress-gateway-api-persistent-storage-gitops.md)

- [079 — GKE Security, Workload Identity Federation, Observability and Upgrade Operations](16-google-gke/079-gke-security-workload-identity-federation-observability-upgrade-operations.md)

- [080 — GKE Enterprise GitOps Production Operations and Disaster Recovery Capstone](16-google-gke/080-gke-enterprise-gitops-production-operations-disaster-recovery-capstone.md)

### Module 17

**Multi-cloud, multi-cluster and fleet operations**

- [081 — Multi-Cloud and Multi-Cluster GitOps Architecture, Governance and Platform Foundations](17-multicloud-multicluster/081-multicloud-multicluster-gitops-architecture-governance-platform-foundations.md)

- [082 — Multi-Cluster Argo CD ApplicationSets, Fleet Placement and Progressive Deployment Governance](17-multicloud-multicluster/082-multicluster-argocd-applicationsets-fleet-placement-progressive-deployment-governance.md)

- [083 — Multi-Cloud Workload Identity, Secrets, Network Security and Policy Enforcement](17-multicloud-multicluster/083-multicloud-workload-identity-secrets-network-security-policy-enforcement.md)

- [084 — Multi-Cluster Observability, SLOs, Incident Response and Cross-Cloud Disaster Recovery](17-multicloud-multicluster/084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md)

- [085 — Multi-Cloud GitOps Enterprise Operations, Reliability and Disaster Recovery Capstone](17-multicloud-multicluster/085-multicloud-gitops-enterprise-operations-reliability-disaster-recovery-capstone.md)

### Module 18

**Observability, SLOs and troubleshooting**

- [086 — Enterprise GitOps Observability Architecture, Metrics, Logs and Distributed Tracing](18-observability-slo-troubleshooting/086-enterprise-gitops-observability-architecture-metrics-logs-distributed-tracing.md)

- [087 — GitOps Service-Level Indicators, SLOs, Error Budgets and Reliability Alerting](18-observability-slo-troubleshooting/087-gitops-slis-slos-error-budgets-reliability-alerting.md)

- [088 — GitOps Incident Investigation, Root Cause Analysis and Advanced Troubleshooting](18-observability-slo-troubleshooting/088-gitops-incident-investigation-root-cause-analysis-advanced-troubleshooting.md)

- [089 — GitOps Production Incident Response, On-Call Operations and Reliability Game Days](18-observability-slo-troubleshooting/089-gitops-production-incident-response-oncall-operations-reliability-game-days.md)

- [090 — Enterprise GitOps Observability, Incident Response and Reliability Acceptance Capstone](18-observability-slo-troubleshooting/090-enterprise-gitops-observability-incident-response-reliability-acceptance-capstone.md)

### Module 19

**Reliability, disaster recovery and resilience**

- [091 — Enterprise GitOps Reliability Engineering, High Availability and Resilience Architecture](19-enterprise-reliability-disaster-recovery/091-enterprise-gitops-reliability-engineering-high-availability-resilience-architecture.md)

- [092 — Enterprise GitOps Disaster Recovery, Backup, Restore and Cross-Region Failover](19-enterprise-reliability-disaster-recovery/092-enterprise-gitops-disaster-recovery-backup-restore-cross-region-failover.md)

- [093 — Enterprise GitOps Business Continuity, Chaos Engineering and Disaster Recovery Game Days](19-enterprise-reliability-disaster-recovery/093-enterprise-gitops-business-continuity-chaos-engineering-disaster-recovery-game-days.md)

- [094 — Enterprise GitOps Operational Readiness, Resilience Testing and Recovery Automation](19-enterprise-reliability-disaster-recovery/094-enterprise-gitops-operational-readiness-resilience-testing-recovery-automation.md)

- [095 — Enterprise GitOps Reliability, Disaster Recovery and Operational Resilience Capstone](19-enterprise-reliability-disaster-recovery/095-enterprise-gitops-reliability-disaster-recovery-operational-resilience-capstone.md)

### Module 20

**Enterprise end-to-end capstone and SRE assessment**

- [096 — Enterprise GitOps Final Project: Platform Architecture, Requirements and Production Design](20-final-enterprise-gitops-capstone/096-enterprise-gitops-final-project-platform-architecture-requirements-production-design.md)

- [097 — Enterprise GitOps Final Project: Infrastructure Provisioning, GitLab CI/CD and Argo CD Implementation](20-final-enterprise-gitops-capstone/097-enterprise-gitops-final-project-infrastructure-provisioning-gitlab-cicd-argocd-implementation.md)

- [098 — Enterprise GitOps Final Project: Production Deployment, Security, Observability and Release Operations](20-final-enterprise-gitops-capstone/098-enterprise-gitops-final-project-production-deployment-security-observability-release-operations.md)

- [099 — Enterprise GitOps Final Project: Failure Simulation, Disaster Recovery and Production Reliability Validation](20-final-enterprise-gitops-capstone/099-enterprise-gitops-final-project-failure-simulation-disaster-recovery-production-reliability-validation.md)

- [100 — Enterprise GitOps Final Assessment, Production Readiness Review and End-to-End Graduation Capstone](20-final-enterprise-gitops-capstone/100-enterprise-gitops-final-assessment-production-readiness-review-end-to-end-graduation-capstone.md)

## Tutorial format

Use the chapter footers to move between lessons. Each module ends with a capstone. Review prerequisites and safety limits before using examples. Cloud accounts, trusted identities, verified artifacts and disposable clusters are required for live exercises.

This is an educational reference architecture, not an assertion that any specific organization has implemented these controls.
