# Infrastructure as Code — Enterprise SRE/DevOps Tutorial

**Author and Maintainer — Surendra Samant**

[Copyright and licensing](../COPYRIGHT.md)

**Repository:** platform-engineering-tutorials | **Course:** 120 chapters / 24 parts

Production-oriented learning track for Terraform, OpenTofu, Terragrunt, Ansible, CloudFormation, Bicep, Pulumi, AWS, Azure, GCP, Kubernetes, GitOps, CI/CD, security, testing, drift, FinOps, and DR.

Start with [Chapter 001](chapters/001-iac-fundamentals-architecture-enterprise-use-cases.md). Review the [validation results and limitations](STATUS.md) before running labs. Use a disposable working copy and synthetic inputs. Treat cloud procedures as design exercises until explicitly authorized.

[Sources and reuse](STATUS.md#sources-and-reuse)

## Curriculum

| Part | Chapters | Theme |
|---|---|---|
| 01 | 001–005 | [Fundamentals and Architecture](#part-01) |
| 02 | 006–010 | [Development Environment and Tooling](#part-02) |
| 03 | 011–015 | [Terraform Language and Workflow](#part-03) |
| 04 | 016–020 | [Variables and Expressions](#part-04) |
| 05 | 021–025 | [Providers and Dependencies](#part-05) |
| 06 | 026–030 | [State and Remote Backends](#part-06) |
| 07 | 031–035 | [Reusable Modules](#part-07) |
| 08 | 036–040 | [AWS](#part-08) |
| 09 | 041–045 | [Azure](#part-09) |
| 10 | 046–050 | [GCP](#part-10) |
| 11 | 051–055 | [Kubernetes and Helm](#part-11) |
| 12 | 056–060 | [OpenTofu and Terragrunt](#part-12) |
| 13 | 061–065 | [Ansible](#part-13) |
| 14 | 066–070 | [CloudFormation and Bicep](#part-14) |
| 15 | 071–075 | [Pulumi](#part-15) |
| 16 | 076–080 | [CI/CD](#part-16) |
| 17 | 081–085 | [Security and Policy](#part-17) |
| 18 | 086–090 | [Testing and Compliance](#part-18) |
| 19 | 091–095 | [Observability and Drift](#part-19) |
| 20 | 096–100 | [FinOps](#part-20) |
| 21 | 101–105 | [Disaster Recovery](#part-21) |
| 22 | 106–110 | [Enterprise Platforms](#part-22) |
| 23 | 111–115 | [Advanced Automation](#part-23) |
| 24 | 116–120 | [Final Enterprise Capstone](#part-24) |

## Part 01

**Fundamentals and Architecture**

| Chapter | Lab files |
|---|---|
| [001 — Infrastructure as Code Fundamentals, Architecture and Enterprise Use Cases](chapters/001-iac-fundamentals-architecture-enterprise-use-cases.md) | [Lab 001](labs/chapter-001/) |
| [002 — IaC Tooling Landscape and Enterprise Selection Criteria](chapters/002-iac-tooling-landscape-selection-criteria.md) | [Lab 002](labs/chapter-002/) |
| [003 — Declarative vs Imperative IaC, Desired State, Drift and Idempotence](chapters/003-declarative-imperative-desired-state-drift-idempotence.md) | [Lab 003](labs/chapter-003/) |
| [004 — IaC Lifecycle, Version Control, Git Workflows and Change Management](chapters/004-iac-lifecycle-git-workflows-change-management.md) | [Lab 004](labs/chapter-004/) |
| [005 — Enterprise IaC Architecture, Operating Models and Governance](chapters/005-enterprise-iac-architecture-operating-models-governance.md) | [Lab 005](labs/chapter-005/) |

## Part 02

**Development Environment and Tooling**

| Chapter | Lab files |
|---|---|
| [006 — IaC Workstation Setup, CLI Installation and Toolchain Validation](chapters/006-iac-workstation-setup-cli-installation-toolchain-validation.md) | [Lab 006](labs/chapter-006/) |
| [007 — IaC Repository Structure, Environment Isolation and Workspace Standards](chapters/007-iac-repository-structure-environment-isolation-workspace-standards.md) | [Lab 007](labs/chapter-007/) |
| [008 — Terraform and OpenTofu Version Management, Provider Lockfiles and Reproducible Toolchains](chapters/008-terraform-opentofu-version-management-provider-lockfiles-reproducible-toolchains.md) | [Lab 008](labs/chapter-008/) |
| [009 — Provider Installation, Plugin Caching, Registries and Network Troubleshooting](chapters/009-provider-installation-plugin-caching-registries-network-troubleshooting.md) | [Lab 009](labs/chapter-009/) |
| [010 — IaC Development Tooling Integration, CI Preflight and Environment Readiness Capstone](chapters/010-iac-development-tooling-ci-preflight-environment-readiness-capstone.md) | [Lab 010](labs/chapter-010/) |

## Part 03

**Terraform Language and Workflow**

| Chapter | Lab files |
|---|---|
| [011 — Terraform Configuration Language Fundamentals: Blocks, Arguments, Expressions and HCL Syntax](chapters/011-terraform-configuration-language-blocks-arguments-expressions-hcl-syntax.md) | [Lab 011](labs/chapter-011/) |
| [012 — Terraform Resource Blocks, Data Sources, Meta-Arguments and Dependency Graph](chapters/012-terraform-resource-blocks-data-sources-meta-arguments-dependency-graph.md) | [Lab 012](labs/chapter-012/) |
| [013 — Terraform Plan, Apply, Refresh, Destroy and Execution Lifecycle](chapters/013-terraform-plan-apply-refresh-destroy-execution-lifecycle.md) | [Lab 013](labs/chapter-013/) |
| [014 — Terraform State Inspection, Drift Detection and Resource Address Management](chapters/014-terraform-state-inspection-drift-detection-resource-address-management.md) | [Lab 014](labs/chapter-014/) |
| [015 — Terraform Language, Lifecycle, State and Change Management Capstone](chapters/015-terraform-language-lifecycle-state-change-management-capstone.md) | [Lab 015](labs/chapter-015/) |

## Part 04

**Variables and Expressions**

| Chapter | Lab files |
|---|---|
| [016 — Terraform Input Variables, Type Constraints, Defaults and Validation](chapters/016-terraform-input-variables-type-constraints-defaults-validation.md) | [Lab 016](labs/chapter-016/) |
| [017 — Terraform Local Values, Expressions, Functions and Dynamic Configuration](chapters/017-terraform-local-values-expressions-functions-dynamic-configuration.md) | [Lab 017](labs/chapter-017/) |
| [018 — Terraform Collections, for Expressions, Splat Expressions and Advanced Data Transformations](chapters/018-terraform-collections-for-splat-expressions-advanced-data-transformations.md) | [Lab 018](labs/chapter-018/) |
| [019 — Terraform Conditional Expressions, Null Handling, try/can and Defensive Configuration Patterns](chapters/019-terraform-conditional-expressions-null-try-can-defensive-configuration.md) | [Lab 019](labs/chapter-019/) |
| [020 — Terraform Variables, Expressions and Defensive Configuration Production Capstone](chapters/020-terraform-variables-expressions-defensive-configuration-production-capstone.md) | [Lab 020](labs/chapter-020/) |

## Part 05

**Providers and Dependencies**

| Chapter | Lab files |
|---|---|
| [021 — Terraform Provider Configuration, Aliases, Version Constraints and Authentication](chapters/021-terraform-provider-configuration-aliases-version-constraints-authentication.md) | [Lab 021](labs/chapter-021/) |
| [022 — Terraform Provider Dependencies, Implicit and Explicit Resource Graphs and Lifecycle Ordering](chapters/022-terraform-provider-dependencies-implicit-explicit-resource-graphs-lifecycle-ordering.md) | [Lab 022](labs/chapter-022/) |
| [023 — Terraform Data Sources, External Dependencies and Cross-Module Data Flow](chapters/023-terraform-data-sources-external-dependencies-cross-module-data-flow.md) | [Lab 023](labs/chapter-023/) |
| [024 — Terraform Lifecycle Meta-Arguments, Preconditions, Postconditions and Safe Replacement Strategies](chapters/024-terraform-lifecycle-meta-arguments-preconditions-postconditions-safe-replacement-strategies.md) | [Lab 024](labs/chapter-024/) |
| [025 — Terraform Providers, Dependencies and Lifecycle Production Capstone](chapters/025-terraform-providers-dependencies-lifecycle-production-capstone.md) | [Lab 025](labs/chapter-025/) |

## Part 06

**State and Remote Backends**

| Chapter | Lab files |
|---|---|
| [026 — Terraform State Architecture, State Files, Metadata and Backend Fundamentals](chapters/026-terraform-state-architecture-state-files-metadata-backend-fundamentals.md) | [Lab 026](labs/chapter-026/) |
| [027 — Terraform Remote Backends, State Locking, Encryption and Access Control](chapters/027-terraform-remote-backends-state-locking-encryption-access-control.md) | [Lab 027](labs/chapter-027/) |
| [028 — Terraform State Operations, Import, Move, Remove and Drift Reconciliation](chapters/028-terraform-state-operations-import-move-remove-drift-reconciliation.md) | [Lab 028](labs/chapter-028/) |
| [029 — Terraform State Migration, Backup, Restore and Disaster Recovery](chapters/029-terraform-state-migration-backup-restore-disaster-recovery.md) | [Lab 029](labs/chapter-029/) |
| [030 — Terraform State and Remote Backend Production Operations Capstone](chapters/030-terraform-state-remote-backend-production-operations-capstone.md) | [Lab 030](labs/chapter-030/) |

## Part 07

**Reusable Modules**

| Chapter | Lab files |
|---|---|
| [031 — Terraform Module Architecture, Interfaces and Reusable Design Patterns](chapters/031-terraform-module-architecture-interfaces-reusable-design-patterns.md) | [Lab 031](labs/chapter-031/) |
| [032 — Terraform Module Inputs, Outputs, Validation and Contract Testing](chapters/032-terraform-module-inputs-outputs-validation-contract-testing.md) | [Lab 032](labs/chapter-032/) |
| [033 — Terraform Module Versioning, Registries and Dependency Management](chapters/033-terraform-module-versioning-registries-dependency-management.md) | [Lab 033](labs/chapter-033/) |
| [034 — Terraform Module Testing, Mock Providers and CI Quality Gates](chapters/034-terraform-module-testing-mock-providers-ci-quality-gates.md) | [Lab 034](labs/chapter-034/) |
| [035 — Terraform Reusable Modules Production Engineering Capstone](chapters/035-terraform-reusable-modules-production-engineering-capstone.md) | [Lab 035](labs/chapter-035/) |

## Part 08

**AWS**

| Chapter | Lab files |
|---|---|
| [036 — AWS Infrastructure as Code Foundations and Terraform AWS Provider](chapters/036-aws-infrastructure-as-code-foundations-terraform-aws-provider.md) | [Lab 036](labs/chapter-036/) |
| [037 — AWS VPC, Subnets, Routing and Network Security with Terraform](chapters/037-aws-vpc-subnets-routing-network-security-terraform.md) | [Lab 037](labs/chapter-037/) |
| [038 — AWS IAM, KMS, Secrets and Secure Infrastructure with Terraform](chapters/038-aws-iam-kms-secrets-secure-infrastructure-terraform.md) | [Lab 038](labs/chapter-038/) |
| [039 — AWS Compute, EKS and Application Infrastructure with Terraform](chapters/039-aws-compute-eks-application-infrastructure-terraform.md) | [Lab 039](labs/chapter-039/) |
| [040 — AWS Stateful Data, Storage, Resilience and Production Operations Capstone](chapters/040-aws-stateful-data-storage-resilience-production-operations-capstone.md) | [Lab 040](labs/chapter-040/) |

## Part 09

**Azure**

| Chapter | Lab files |
|---|---|
| [041 — Azure Infrastructure as Code Foundations and Terraform AzureRM Provider](chapters/041-azure-iac-foundations-terraform-azurerm-provider.md) | [Lab 041](labs/chapter-041/) |
| [042 — Azure Virtual Networks, Subnets, NSGs, Routing and Private Connectivity with Terraform](chapters/042-azure-virtual-networks-subnets-nsgs-routing-private-connectivity-terraform.md) | [Lab 042](labs/chapter-042/) |
| [043 — Azure Identity, Key Vault, Managed Identities and Secure Infrastructure with Terraform](chapters/043-azure-identity-key-vault-managed-identities-secure-infrastructure-terraform.md) | [Lab 043](labs/chapter-043/) |
| [044 — Azure Compute, AKS and Application Infrastructure with Terraform](chapters/044-azure-compute-aks-application-infrastructure-terraform.md) | [Lab 044](labs/chapter-044/) |
| [045 — Azure Stateful Data, Storage, Resilience and Production Operations Capstone](chapters/045-azure-stateful-data-storage-resilience-production-operations-capstone.md) | [Lab 045](labs/chapter-045/) |

## Part 10

**GCP**

| Chapter | Lab files |
|---|---|
| [046 — Google Cloud Infrastructure as Code Foundations and Terraform Google Provider](chapters/046-google-cloud-infrastructure-as-code-foundations-terraform-google-provider.md) | [Lab 046](labs/chapter-046/) |
| [047 — GCP VPC, Subnets, Routing, Firewall Rules and Private Connectivity with Terraform](chapters/047-gcp-vpc-subnets-routing-firewall-rules-private-connectivity-terraform.md) | [Lab 047](labs/chapter-047/) |
| [048 — GCP IAM, Cloud KMS, Secret Manager and Secure Infrastructure with Terraform](chapters/048-gcp-iam-cloud-kms-secret-manager-secure-infrastructure-terraform.md) | [Lab 048](labs/chapter-048/) |
| [049 — GCP Compute, GKE and Application Infrastructure with Terraform](chapters/049-gcp-compute-gke-application-infrastructure-terraform.md) | [Lab 049](labs/chapter-049/) |
| [050 — GCP Stateful Data, Storage, Resilience and Production Operations Capstone](chapters/050-gcp-stateful-data-storage-resilience-production-operations-capstone.md) | [Lab 050](labs/chapter-050/) |

## Part 11

**Kubernetes and Helm**

| Chapter | Lab files |
|---|---|
| [051 — Kubernetes Infrastructure as Code Foundations, Terraform Provider and Cluster Resource Management](chapters/051-kubernetes-terraform-provider-cluster-bootstrap-resource-management.md) | [Lab 051](labs/chapter-051/) |
| [052 — Kubernetes Namespaces, RBAC, Network Policies and Multitenancy with Terraform](chapters/052-kubernetes-namespaces-rbac-network-policies-multitenancy-terraform.md) | [Lab 052](labs/chapter-052/) |
| [053 — Kubernetes Workloads, StatefulSets, Storage and Helm Releases with Terraform](chapters/053-kubernetes-workloads-statefulsets-storage-helm-releases-terraform.md) | [Lab 053](labs/chapter-053/) |
| [054 — Kubernetes Helm Provider, Chart Lifecycle, GitOps Integration and Policy Automation with Terraform](chapters/054-kubernetes-helm-provider-chart-lifecycle-gitops-policy-automation-terraform.md) | [Lab 054](labs/chapter-054/) |
| [055 — Kubernetes and Helm Production Platform Engineering, Reliability and GitOps Capstone](chapters/055-kubernetes-helm-production-platform-reliability-gitops-capstone.md) | [Lab 055](labs/chapter-055/) |

## Part 12

**OpenTofu and Terragrunt**

| Chapter | Lab files |
|---|---|
| [056 — OpenTofu Fundamentals, Terraform Compatibility, Migration and Enterprise Adoption](chapters/056-opentofu-fundamentals-terraform-compatibility-migration-enterprise-adoption.md) | [Lab 056](labs/chapter-056/) |
| [057 — OpenTofu State, Providers, Modules and Advanced Terraform Compatibility](chapters/057-opentofu-state-providers-modules-advanced-terraform-compatibility.md) | [Lab 057](labs/chapter-057/) |
| [058 — Terragrunt Foundations, DRY Configuration, Includes and Multi-Environment Orchestration](chapters/058-terragrunt-foundations-dry-configuration-includes-multi-environment-orchestration.md) | [Lab 058](labs/chapter-058/) |
| [059 — Terragrunt Dependency Graphs, Remote State, CI/CD and Enterprise Orchestration](chapters/059-terragrunt-dependency-graphs-remote-state-cicd-enterprise-orchestration.md) | [Lab 059](labs/chapter-059/) |
| [060 — OpenTofu and Terragrunt Enterprise Platform Engineering, Reliability and Migration Capstone](chapters/060-opentofu-terragrunt-enterprise-platform-engineering-reliability-migration-capstone.md) | [Lab 060](labs/chapter-060/) |

## Part 13

**Ansible**

| Chapter | Lab files |
|---|---|
| [061 — Ansible Foundations, Architecture, Inventory and Configuration Management](chapters/061-ansible-foundations-architecture-inventory-configuration-management.md) | [Lab 061](labs/chapter-061/) |
| [062 — Ansible Playbooks, Roles, Variables, Templates and Reusable Automation](chapters/062-ansible-playbooks-roles-variables-templates-reusable-automation.md) | [Lab 062](labs/chapter-062/) |
| [063 — Ansible Advanced Execution, Error Handling, Delegation and Rolling Operations](chapters/063-ansible-advanced-execution-error-handling-delegation-rolling-operations.md) | [Lab 063](labs/chapter-063/) |
| [064 — Ansible Security, Vault, Dynamic Inventory and Enterprise Automation Governance](chapters/064-ansible-security-vault-dynamic-inventory-enterprise-automation-governance.md) | [Lab 064](labs/chapter-064/) |
| [065 — Ansible Enterprise Automation, Security, Operations and Disaster Recovery Capstone](chapters/065-ansible-enterprise-automation-security-operations-disaster-recovery-capstone.md) | [Lab 065](labs/chapter-065/) |

## Part 14

**CloudFormation and Bicep**

| Chapter | Lab files |
|---|---|
| [066 — AWS CloudFormation Foundations, Template Architecture, Stacks and Change Sets](chapters/066-aws-cloudformation-foundations-template-architecture-stacks-change-sets.md) | [Lab 066](labs/chapter-066/) |
| [067 — AWS CloudFormation Advanced Templates, Nested Stacks, StackSets and Enterprise Operations](chapters/067-aws-cloudformation-advanced-templates-nested-stacks-stacksets-enterprise-operations.md) | [Lab 067](labs/chapter-067/) |
| [068 — Azure Bicep Foundations, ARM Templates, Modules and Deployment Operations](chapters/068-azure-bicep-foundations-arm-templates-modules-deployment-operations.md) | [Lab 068](labs/chapter-068/) |
| [069 — Azure Bicep Advanced Modules, Deployment Stacks, Governance and Multi-Subscription Operations](chapters/069-azure-bicep-advanced-modules-deployment-stacks-governance-multi-subscription-operations.md) | [Lab 069](labs/chapter-069/) |
| [070 — CloudFormation and Bicep Enterprise Multi-Cloud Automation and Reliability Capstone](chapters/070-cloudformation-bicep-enterprise-multi-cloud-automation-reliability-capstone.md) | [Lab 070](labs/chapter-070/) |

## Part 15

**Pulumi**

| Chapter | Lab files |
|---|---|
| [071 — Pulumi Foundations, Architecture, Stacks and Infrastructure as Code with Programming Languages](chapters/071-pulumi-foundations-architecture-stacks-programming-languages.md) | [Lab 071](labs/chapter-071/) |
| [072 — Pulumi Resource Models, Providers, Components and Dependency Management](chapters/072-pulumi-resource-models-providers-components-dependency-management.md) | [Lab 072](labs/chapter-072/) |
| [073 — Pulumi Stack Configuration, Secrets, State Backends and Enterprise Governance](chapters/073-pulumi-stack-configuration-secrets-state-backends-enterprise-governance.md) | [Lab 073](labs/chapter-073/) |
| [074 — Pulumi Automation API, CI/CD Pipelines, Policy as Code and Enterprise Delivery](chapters/074-pulumi-automation-api-ci-cd-policy-as-code-enterprise-delivery.md) | [Lab 074](labs/chapter-074/) |
| [075 — Pulumi Enterprise Platform Automation, Multi-Cloud SRE/DBRE Reliability Capstone](chapters/075-pulumi-enterprise-platform-automation-multi-cloud-sre-dbre-reliability-capstone.md) | [Lab 075](labs/chapter-075/) |

## Part 16

**CI/CD**

| Chapter | Lab files |
|---|---|
| [076 — Infrastructure as Code CI/CD Foundations, Pipeline Architecture and GitOps Integration](chapters/076-iac-ci-cd-foundations-pipeline-architecture-gitops-integration.md) | [Lab 076](labs/chapter-076/) |
| [077 — Terraform and OpenTofu CI/CD Pipelines, Plan/Apply Controls and State-Safe Delivery](chapters/077-terraform-opentofu-ci-cd-pipelines-plan-apply-controls-state-safe-delivery.md) | [Lab 077](labs/chapter-077/) |
| [078 — Pulumi, CloudFormation and Bicep CI/CD Pipelines, Policy Gates and Safe Deployment Promotion](chapters/078-pulumi-cloudformation-bicep-ci-cd-policy-gates-safe-deployment-promotion.md) | [Lab 078](labs/chapter-078/) |
| [079 — Ansible, Kubernetes and GitOps CI/CD Automation, Environment Promotion and Production Change Controls](chapters/079-ansible-kubernetes-gitops-ci-cd-automation-environment-promotion-production-change-controls.md) | [Lab 079](labs/chapter-079/) |
| [080 — Enterprise IaC CI/CD Reliability, Security, Disaster Recovery and GitOps Production Capstone](chapters/080-enterprise-iac-ci-cd-reliability-security-disaster-recovery-gitops-production-capstone.md) | [Lab 080](labs/chapter-080/) |

## Part 17

**Security and Policy**

| Chapter | Lab files |
|---|---|
| [081 — Infrastructure as Code Security Foundations, Threat Modeling, Identity and Secrets Management](chapters/081-infrastructure-as-code-security-foundations-threat-modeling-identity-secrets-management.md) | [Lab 081](labs/chapter-081/) |
| [082 — IaC Policy as Code, OPA/Rego, Sentinel and Enterprise Guardrails](chapters/082-iac-policy-as-code-opa-rego-sentinel-enterprise-guardrails.md) | [Lab 082](labs/chapter-082/) |
| [083 — IaC Security Scanning, Supply-Chain Integrity, Secrets Detection and Continuous Compliance](chapters/083-iac-security-scanning-supply-chain-integrity-secrets-detection-continuous-compliance.md) | [Lab 083](labs/chapter-083/) |
| [084 — IaC Least Privilege, Zero Trust, Cloud IAM and Kubernetes Security Hardening](chapters/084-iac-least-privilege-zero-trust-cloud-iam-kubernetes-security-hardening.md) | [Lab 084](labs/chapter-084/) |
| [085 — Enterprise IaC Security, Policy and Zero-Trust Production Readiness Capstone](chapters/085-enterprise-iac-security-policy-zero-trust-production-readiness-capstone.md) | [Lab 085](labs/chapter-085/) |

## Part 18

**Testing and Compliance**

| Chapter | Lab files |
|---|---|
| [086 — IaC Testing Strategy, Static Validation, Unit Tests and Policy Test Automation](chapters/086-iac-testing-strategy-static-validation-unit-tests-policy-test-automation.md) | [Lab 086](labs/chapter-086/) |
| [087 — IaC Integration Testing, Ephemeral Environments, Terratest, Molecule and Cloud Resource Validation](chapters/087-iac-integration-testing-ephemeral-environments-terratest-molecule-cloud-resource-validation.md) | [Lab 087](labs/chapter-087/) |
| [088 — IaC Compliance Testing, Audit Evidence, Control Mapping and Continuous Assurance](chapters/088-iac-compliance-testing-audit-evidence-control-mapping-continuous-assurance.md) | [Lab 088](labs/chapter-088/) |
| [089 — IaC Continuous Compliance Monitoring, Drift Detection, Remediation and Audit Automation](chapters/089-iac-continuous-compliance-monitoring-drift-detection-remediation-audit-automation.md) | [Lab 089](labs/chapter-089/) |
| [090 — Enterprise IaC Testing, Compliance, Drift and Audit Reliability Capstone](chapters/090-enterprise-iac-testing-compliance-drift-audit-reliability-capstone.md) | [Lab 090](labs/chapter-090/) |

## Part 19

**Observability and Drift**

| Chapter | Lab files |
|---|---|
| [091 — IaC Observability Architecture, Telemetry, SLOs and Operational Dashboards](chapters/091-iac-observability-architecture-telemetry-slos-operational-dashboards.md) | [Lab 091](labs/chapter-091/) |
| [092 — IaC Drift Observability, State Reconciliation, Change Intelligence and Automated Detection](chapters/092-iac-drift-observability-state-reconciliation-change-intelligence-automated-detection.md) | [Lab 092](labs/chapter-092/) |
| [093 — IaC Incident Correlation, Root Cause Analysis, Change Failure Detection and Reliability Engineering](chapters/093-iac-incident-correlation-root-cause-analysis-change-failure-detection-reliability-engineering.md) | [Lab 093](labs/chapter-093/) |
| [094 — IaC SLO Engineering, Error Budgets, Alerting, Incident Response and Automated Reliability Controls](chapters/094-iac-slo-engineering-error-budgets-alerting-incident-response-automated-reliability-controls.md) | [Lab 094](labs/chapter-094/) |
| [095 — Enterprise IaC Observability, Drift, SLO and Incident Response Reliability Acceptance Capstone](chapters/095-enterprise-iac-observability-drift-slo-incident-response-reliability-acceptance-capstone.md) | [Lab 095](labs/chapter-095/) |

## Part 20

**FinOps**

| Chapter | Lab files |
|---|---|
| [096 — IaC Cost Observability, Cloud Billing Data, Tagging and FinOps Fundamentals](chapters/096-iac-cost-observability-cloud-billing-data-tagging-finops-fundamentals.md) | [Lab 096](labs/chapter-096/) |
| [097 — IaC Cost Allocation, Showback, Chargeback and Shared Platform Cost Models](chapters/097-iac-cost-allocation-showback-chargeback-shared-platform-cost-models.md) | [Lab 097](labs/chapter-097/) |
| [098 — IaC Cost Forecasting, Budget Governance, Anomaly Detection and FinOps Automation](chapters/098-iac-cost-forecasting-budget-governance-anomaly-detection-finops-automation.md) | [Lab 098](labs/chapter-098/) |
| [099 — IaC Cost Optimization, Rightsizing, Commitments and Reliability-Aware FinOps Engineering](chapters/099-iac-cost-optimization-rightsizing-commitments-reliability-aware-finops-engineering.md) | [Lab 099](labs/chapter-099/) |
| [100 — Enterprise IaC FinOps Governance, Cost Optimization and Reliability Acceptance Capstone](chapters/100-enterprise-iac-finops-reliability-acceptance-capstone.md) | [Lab 100](labs/chapter-100/) |

## Part 21

**Disaster Recovery**

| Chapter | Lab files |
|---|---|
| [101 — IaC Disaster Recovery Foundations, RPO/RTO, Backup Architecture and Recovery Design](chapters/101-iac-disaster-recovery-foundations-rpo-rto-backup-architecture-recovery-design.md) | [Lab 101](labs/chapter-101/) |
| [102 — IaC Backup Automation, Cross-Region Replication, Immutable Recovery Points and Recovery Validation](chapters/102-iac-backup-automation-cross-region-replication-immutable-recovery-points-recovery-validation.md) | [Lab 102](labs/chapter-102/) |
| [103 — IaC Cross-Region Disaster Recovery Orchestration, Failover, Fencing and Split-Brain Prevention](chapters/103-iac-cross-region-disaster-recovery-orchestration-failover-fencing-split-brain-prevention.md) | [Lab 103](labs/chapter-103/) |
| [104 — IaC Disaster Recovery Automation, Chaos Engineering, Recovery Drills and Continuous Resilience Validation](chapters/104-iac-disaster-recovery-automation-chaos-engineering-recovery-drills-continuous-resilience-validation.md) | [Lab 104](labs/chapter-104/) |
| [105 — Enterprise IaC Disaster Recovery, Multi-Region Resilience and Operational Acceptance Capstone](chapters/105-enterprise-iac-disaster-recovery-multi-region-resilience-operational-acceptance-capstone.md) | [Lab 105](labs/chapter-105/) |

## Part 22

**Enterprise Platforms**

| Chapter | Lab files |
|---|---|
| [106 — Enterprise IaC Platform Architecture, Multi-Team Operating Models and Golden Paths](chapters/106-enterprise-iac-platform-architecture-multi-team-operating-models-golden-paths.md) | [Lab 106](labs/chapter-106/) |
| [107 — Enterprise IaC Self-Service Portals, Service Catalogs and Developer Experience](chapters/107-enterprise-iac-self-service-portals-service-catalogs-developer-experience.md) | [Lab 107](labs/chapter-107/) |
| [108 — Enterprise IaC Multi-Tenancy, Governance, RBAC and Policy Enforcement at Scale](chapters/108-enterprise-iac-multi-tenancy-governance-rbac-policy-enforcement-at-scale.md) | [Lab 108](labs/chapter-108/) |
| [109 — Enterprise IaC Platform Reliability, SLOs, Capacity and Operational Excellence](chapters/109-enterprise-iac-platform-reliability-slos-capacity-operational-excellence.md) | [Lab 109](labs/chapter-109/) |
| [110 — Enterprise IaC Platform Engineering, Governance and Reliability Acceptance Capstone](chapters/110-enterprise-iac-platform-engineering-governance-reliability-acceptance-capstone.md) | [Lab 110](labs/chapter-110/) |

## Part 23

**Advanced Automation**

| Chapter | Lab files |
|---|---|
| [111 — Enterprise IaC Advanced Automation, Intelligent Operations and Autonomous Remediation](chapters/111-enterprise-iac-advanced-automation-intelligent-operations-autonomous-remediation.md) | [Lab 111](labs/chapter-111/) |
| [112 — Enterprise IaC Event-Driven Automation, Workflow Orchestration and Closed-Loop Operations](chapters/112-enterprise-iac-event-driven-automation-workflow-orchestration-closed-loop-operations.md) | [Lab 112](labs/chapter-112/) |
| [113 — Enterprise IaC Predictive Operations, Drift Intelligence and AI-Assisted Change Risk Analysis](chapters/113-enterprise-iac-predictive-operations-drift-intelligence-ai-assisted-change-risk-analysis.md) | [Lab 113](labs/chapter-113/) |
| [114 — Enterprise IaC Automation Safety, Guardrails, Human-in-the-Loop and Governance](chapters/114-enterprise-iac-automation-safety-guardrails-human-in-the-loop-governance.md) | [Lab 114](labs/chapter-114/) |
| [115 — Enterprise IaC Advanced Automation, AI Safety and Operational Acceptance Capstone](chapters/115-enterprise-iac-advanced-automation-ai-safety-operational-acceptance-capstone.md) | [Lab 115](labs/chapter-115/) |

## Part 24

**Final Enterprise Capstone**

| Chapter | Lab files |
|---|---|
| [116 — Enterprise IaC Final Architecture, Operational Readiness and Reliability Capstone](chapters/116-enterprise-iac-final-architecture-operational-readiness-reliability-capstone.md) | [Lab 116](labs/chapter-116/) |
| [117 — Enterprise IaC Production Deployment, Multi-Cloud Integration and Platform Validation](chapters/117-enterprise-iac-production-deployment-multi-cloud-integration-platform-validation.md) | [Lab 117](labs/chapter-117/) |
| [118 — Enterprise IaC Failure Injection, Chaos Engineering and Disaster Recovery Validation](chapters/118-enterprise-iac-failure-injection-chaos-engineering-disaster-recovery-validation.md) | [Lab 118](labs/chapter-118/) |
| [119 — Enterprise IaC Security, Compliance, Cost and Reliability Final Audit](chapters/119-enterprise-iac-security-compliance-cost-reliability-final-audit.md) | [Lab 119](labs/chapter-119/) |
| [120 — Enterprise Infrastructure as Code SRE/DBRE Final Certification and Production Readiness Assessment](chapters/120-enterprise-infrastructure-as-code-sre-dbre-final-certification-production-readiness-assessment.md) | [Lab 120](labs/chapter-120/) |
