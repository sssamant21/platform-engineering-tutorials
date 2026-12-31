# Infrastructure as Code validation record

[Course index](README.md) · 24 parts · 120 chapters · December 30, 2026

## Publication decision

The course is ready for editorial review as a training release with the limits below. This record applies to the consolidated corrections based on revision `72c1c2ff0d22ab37e761db4d792c5f0801669a98`. It does not grant production access or certify a learner. The original authoring checklist remains in Git history.

## What passed locally

- Chapter 001 completed a disposable Terraform lifecycle with the built-in inventory resource. After apply, a second plan reported no changes. Cleanup left an empty state.
- Chapters 002–120 passed 7,799 Python unit tests in isolated working copies. Preflight reruns are excluded from this count. The final regression pass reran discovery for all 119 Python suites and compared the results with the chapter records.
- All 98 default preflight scripts passed. The 58 lab roots with top-level Terraform files passed initialization and validation, using OpenTofu for 058 and 059. The 16 plan scripts passed with both engines.
- Earlier and current local exercises collectively covered Ansible, Terragrunt, Pulumi file backends, CloudFormation linting, Bicep compilation, policy tests, alert rules, routing and simulated recovery. Synthetic denials are expected in negative cases.
- Navigation was checked against the Markdown files. A separate HTML preview was tested in Chromium at 390 and 1440 pixels. Documentation destinations were checked for retrieval and redirects. Sources and tool versions can change.

## What still requires evidence

- **Learner environment.** Follow the tool versions in each chapter. Windows, PowerShell, hosted CI runners and every alternative installation path were outside this run.
- **Service owners.** Collect authenticated results for cloud permissions, provider behavior, cluster rollouts, billing, production telemetry and controlled failover. Use disposable staging targets and approved change procedures.
- **DBRE and SRE.** Demonstrate recovery objectives, data correctness, fencing, rollback and cleanup with workload evidence. A successful local restore cannot establish these results for a managed service.
- **Reviewers.** Verify claim-level source support, security decisions and chapter-specific acceptance criteria independently. Apply the final rubric in Chapter 120 only to the assessed scope. Earlier practice scores do not confer final acceptance.
- **Publisher.** Review the consolidated diff, build the target site and retest published routes. A local preview does not verify live hosting.

## Sources and reuse

The chapters link to the documentation behind each exercise. The course provides no blanket license for redistribution. Check the applicable permissions before republishing text, diagrams or code. A tool’s license covers that tool and does not determine the terms for this tutorial. See [GitHub’s repository licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).

**Examples and methods.** The Terraform labs use the environment validation pattern documented by [HashiCorp](https://developer.hashicorp.com/terraform/language/values/variables). Chapters 091, 094, 095 and 109 use the burn-rate method in [The Site Reliability Workbook, Chapter 5](https://sre.google/workbook/alerting-on-slos/). Chapter 093 uses the [DORA change fail rate](https://dora.dev/guides/dora-metrics/). Exercise data, thresholds for minimum traffic and grading rules are specific to the course.

**Diagrams and fonts.** The dependency and recovery diagrams in Chapters 012, 116, 117 and 118 are rendered from Mermaid definitions in the chapter Markdown. The site embeds Inter Regular and Bold, copyright (c) 2016 The Inter Project Authors, under the [SIL Open Font License 1.1](https://raw.githubusercontent.com/rsms/inter/66647c0bb/LICENSE.txt). The full notice accompanies the embedded fonts.

## Chapter evidence

The unit column counts successful discovery tests. A dash means the check was outside that chapter's run. The final column lists additional successful exercises. Each chapter links to its scope and remaining learner tasks.

| Chapter | Units | Root validation | Preflight | Additional exercises |
|---|---:|---|---|---|
| [001](chapters/001-iac-fundamentals-architecture-enterprise-use-cases.md) | — | Terraform | — | Create, no-op, cleanup |
| [002](chapters/002-iac-tooling-landscape-selection-criteria.md) | 10 | Terraform | — | — |
| [003](chapters/003-declarative-imperative-desired-state-drift-idempotence.md) | 12 | Terraform | — | — |
| [004](chapters/004-iac-lifecycle-git-workflows-change-management.md) | 13 | Terraform | — | — |
| [005](chapters/005-enterprise-iac-architecture-operating-models-governance.md) | 15 | Terraform | — | — |
| [006](chapters/006-iac-workstation-setup-cli-installation-toolchain-validation.md) | 12 | Terraform | — | — |
| [007](chapters/007-iac-repository-structure-environment-isolation-workspace-standards.md) | 16 | — | — | — |
| [008](chapters/008-terraform-opentofu-version-management-provider-lockfiles-reproducible-toolchains.md) | 21 | Terraform | — | — |
| [009](chapters/009-provider-installation-plugin-caching-registries-network-troubleshooting.md) | 21 | — | — | — |
| [010](chapters/010-iac-development-tooling-ci-preflight-environment-readiness-capstone.md) | 18 | Terraform | Pass | — |
| [011](chapters/011-terraform-configuration-language-blocks-arguments-expressions-hcl-syntax.md) | 16 | Terraform | — | — |
| [012](chapters/012-terraform-resource-blocks-data-sources-meta-arguments-dependency-graph.md) | 15 | Terraform | — | — |
| [013](chapters/013-terraform-plan-apply-refresh-destroy-execution-lifecycle.md) | 18 | Terraform | — | Lifecycle preflight on both engines |
| [014](chapters/014-terraform-state-inspection-drift-detection-resource-address-management.md) | 20 | Terraform | Pass | — |
| [015](chapters/015-terraform-language-lifecycle-state-change-management-capstone.md) | 18 | Terraform | Pass | — |
| [016](chapters/016-terraform-input-variables-type-constraints-defaults-validation.md) | 19 | Terraform | Pass | — |
| [017](chapters/017-terraform-local-values-expressions-functions-dynamic-configuration.md) | 20 | Terraform | Pass | — |
| [018](chapters/018-terraform-collections-for-splat-expressions-advanced-data-transformations.md) | 29 | Terraform | Pass | — |
| [019](chapters/019-terraform-conditional-expressions-null-try-can-defensive-configuration.md) | 26 | Terraform | Pass | — |
| [020](chapters/020-terraform-variables-expressions-defensive-configuration-production-capstone.md) | 37 | Terraform | Pass | — |
| [021](chapters/021-terraform-provider-configuration-aliases-version-constraints-authentication.md) | 24 | Terraform | Pass | — |
| [022](chapters/022-terraform-provider-dependencies-implicit-explicit-resource-graphs-lifecycle-ordering.md) | 31 | Terraform | Pass | — |
| [023](chapters/023-terraform-data-sources-external-dependencies-cross-module-data-flow.md) | 27 | Terraform | Pass | — |
| [024](chapters/024-terraform-lifecycle-meta-arguments-preconditions-postconditions-safe-replacement-strategies.md) | 28 | Terraform | Pass | — |
| [025](chapters/025-terraform-providers-dependencies-lifecycle-production-capstone.md) | 35 | Terraform | Pass | — |
| [026](chapters/026-terraform-state-architecture-state-files-metadata-backend-fundamentals.md) | 32 | Terraform | Pass | — |
| [027](chapters/027-terraform-remote-backends-state-locking-encryption-access-control.md) | 34 | Terraform | Pass | — |
| [028](chapters/028-terraform-state-operations-import-move-remove-drift-reconciliation.md) | 44 | Terraform | Pass | — |
| [029](chapters/029-terraform-state-migration-backup-restore-disaster-recovery.md) | 43 | Terraform | Pass | — |
| [030](chapters/030-terraform-state-remote-backend-production-operations-capstone.md) | 60 | Terraform | Pass | — |
| [031](chapters/031-terraform-module-architecture-interfaces-reusable-design-patterns.md) | 47 | Terraform | Pass | — |
| [032](chapters/032-terraform-module-inputs-outputs-validation-contract-testing.md) | 53 | Terraform | Pass | — |
| [033](chapters/033-terraform-module-versioning-registries-dependency-management.md) | 62 | Terraform | Pass | — |
| [034](chapters/034-terraform-module-testing-mock-providers-ci-quality-gates.md) | 60 | Terraform | Pass | — |
| [035](chapters/035-terraform-reusable-modules-production-engineering-capstone.md) | 79 | Terraform | Pass | — |
| [036](chapters/036-aws-infrastructure-as-code-foundations-terraform-aws-provider.md) | 71 | Terraform | Pass | — |
| [037](chapters/037-aws-vpc-subnets-routing-network-security-terraform.md) | 71 | Terraform | Pass | — |
| [038](chapters/038-aws-iam-kms-secrets-secure-infrastructure-terraform.md) | 86 | Terraform | Pass | — |
| [039](chapters/039-aws-compute-eks-application-infrastructure-terraform.md) | 83 | Terraform | Pass | — |
| [040](chapters/040-aws-stateful-data-storage-resilience-production-operations-capstone.md) | 95 | Terraform | Pass | — |
| [041](chapters/041-azure-iac-foundations-terraform-azurerm-provider.md) | 75 | Terraform | Pass | — |
| [042](chapters/042-azure-virtual-networks-subnets-nsgs-routing-private-connectivity-terraform.md) | 77 | Terraform | Pass | — |
| [043](chapters/043-azure-identity-key-vault-managed-identities-secure-infrastructure-terraform.md) | 87 | Terraform | Pass | — |
| [044](chapters/044-azure-compute-aks-application-infrastructure-terraform.md) | 77 | Terraform | Pass | — |
| [045](chapters/045-azure-stateful-data-storage-resilience-production-operations-capstone.md) | 95 | Terraform | Pass | — |
| [046](chapters/046-google-cloud-infrastructure-as-code-foundations-terraform-google-provider.md) | 85 | Terraform | Pass | — |
| [047](chapters/047-gcp-vpc-subnets-routing-firewall-rules-private-connectivity-terraform.md) | 75 | Terraform | Pass | — |
| [048](chapters/048-gcp-iam-cloud-kms-secret-manager-secure-infrastructure-terraform.md) | 104 | Terraform | Pass | — |
| [049](chapters/049-gcp-compute-gke-application-infrastructure-terraform.md) | 85 | Terraform | Pass | — |
| [050](chapters/050-gcp-stateful-data-storage-resilience-production-operations-capstone.md) | 90 | Terraform | Pass | — |
| [051](chapters/051-kubernetes-terraform-provider-cluster-bootstrap-resource-management.md) | 83 | Terraform | Pass | — |
| [052](chapters/052-kubernetes-namespaces-rbac-network-policies-multitenancy-terraform.md) | 92 | Terraform | Pass | — |
| [053](chapters/053-kubernetes-workloads-statefulsets-storage-helm-releases-terraform.md) | 94 | Terraform | Pass | — |
| [054](chapters/054-kubernetes-helm-provider-chart-lifecycle-gitops-policy-automation-terraform.md) | 89 | Terraform | Pass | — |
| [055](chapters/055-kubernetes-helm-production-platform-reliability-gitops-capstone.md) | 107 | Terraform | Pass | — |
| [056](chapters/056-opentofu-fundamentals-terraform-compatibility-migration-enterprise-adoption.md) | 79 | Terraform | Pass | — |
| [057](chapters/057-opentofu-state-providers-modules-advanced-terraform-compatibility.md) | 129 | Terraform | Pass | — |
| [058](chapters/058-terragrunt-foundations-dry-configuration-includes-multi-environment-orchestration.md) | 129 | OpenTofu | Pass | — |
| [059](chapters/059-terragrunt-dependency-graphs-remote-state-cicd-enterprise-orchestration.md) | 158 | OpenTofu | Pass | — |
| [060](chapters/060-opentofu-terragrunt-enterprise-platform-engineering-reliability-migration-capstone.md) | 195 | Terraform | Pass | — |
| [061](chapters/061-ansible-foundations-architecture-inventory-configuration-management.md) | 88 | — | Pass | — |
| [062](chapters/062-ansible-playbooks-roles-variables-templates-reusable-automation.md) | 104 | — | Pass | — |
| [063](chapters/063-ansible-advanced-execution-error-handling-delegation-rolling-operations.md) | 61 | — | Pass | — |
| [064](chapters/064-ansible-security-vault-dynamic-inventory-enterprise-automation-governance.md) | 62 | — | Pass | — |
| [065](chapters/065-ansible-enterprise-automation-security-operations-disaster-recovery-capstone.md) | 66 | — | Pass | — |
| [066](chapters/066-aws-cloudformation-foundations-template-architecture-stacks-change-sets.md) | 71 | — | Pass | — |
| [067](chapters/067-aws-cloudformation-advanced-templates-nested-stacks-stacksets-enterprise-operations.md) | 87 | — | Pass | — |
| [068](chapters/068-azure-bicep-foundations-arm-templates-modules-deployment-operations.md) | 76 | — | Pass | — |
| [069](chapters/069-azure-bicep-advanced-modules-deployment-stacks-governance-multi-subscription-operations.md) | 88 | — | Pass | — |
| [070](chapters/070-cloudformation-bicep-enterprise-multi-cloud-automation-reliability-capstone.md) | 104 | — | Pass | — |
| [071](chapters/071-pulumi-foundations-architecture-stacks-programming-languages.md) | 55 | — | Pass | Pulumi local |
| [072](chapters/072-pulumi-resource-models-providers-components-dependency-management.md) | 61 | — | Pass | Pulumi local |
| [073](chapters/073-pulumi-stack-configuration-secrets-state-backends-enterprise-governance.md) | 54 | — | Pass | Pulumi local |
| [074](chapters/074-pulumi-automation-api-ci-cd-policy-as-code-enterprise-delivery.md) | 69 | — | Pass | Pulumi local |
| [075](chapters/075-pulumi-enterprise-platform-automation-multi-cloud-sre-dbre-reliability-capstone.md) | 86 | — | Pass | Pulumi local |
| [076](chapters/076-iac-ci-cd-foundations-pipeline-architecture-gitops-integration.md) | 61 | — | Pass | — |
| [077](chapters/077-terraform-opentofu-ci-cd-pipelines-plan-apply-controls-state-safe-delivery.md) | 85 | — | Pass | Saved plans and locking |
| [078](chapters/078-pulumi-cloudformation-bicep-ci-cd-policy-gates-safe-deployment-promotion.md) | 65 | — | Pass | Multi-tool previews |
| [079](chapters/079-ansible-kubernetes-gitops-ci-cd-automation-environment-promotion-production-change-controls.md) | 67 | — | Pass | Schema and Ansible |
| [080](chapters/080-enterprise-iac-ci-cd-reliability-security-disaster-recovery-gitops-production-capstone.md) | 107 | — | Pass | — |
| [081](chapters/081-infrastructure-as-code-security-foundations-threat-modeling-identity-secrets-management.md) | 90 | — | Pass | — |
| [082](chapters/082-iac-policy-as-code-opa-rego-sentinel-enterprise-guardrails.md) | 97 | — | Pass | — |
| [083](chapters/083-iac-security-scanning-supply-chain-integrity-secrets-detection-continuous-compliance.md) | 95 | — | Pass | — |
| [084](chapters/084-iac-least-privilege-zero-trust-cloud-iam-kubernetes-security-hardening.md) | 95 | — | Pass | — |
| [085](chapters/085-enterprise-iac-security-policy-zero-trust-production-readiness-capstone.md) | 133 | — | Pass | — |
| [086](chapters/086-iac-testing-strategy-static-validation-unit-tests-policy-test-automation.md) | 111 | — | Pass | Tests and OPA on both engines |
| [087](chapters/087-iac-integration-testing-ephemeral-environments-terratest-molecule-cloud-resource-validation.md) | 129 | — | Pass | — |
| [088](chapters/088-iac-compliance-testing-audit-evidence-control-mapping-continuous-assurance.md) | 116 | — | Pass | — |
| [089](chapters/089-iac-continuous-compliance-monitoring-drift-detection-remediation-audit-automation.md) | 111 | — | Pass | Local checks on both engines |
| [090](chapters/090-enterprise-iac-testing-compliance-drift-audit-reliability-capstone.md) | 146 | — | Pass | — |
| [091](chapters/091-iac-observability-architecture-telemetry-slos-operational-dashboards.md) | 120 | — | Pass | — |
| [092](chapters/092-iac-drift-observability-state-reconciliation-change-intelligence-automated-detection.md) | 134 | — | Pass | Local checks on both engines |
| [093](chapters/093-iac-incident-correlation-root-cause-analysis-change-failure-detection-reliability-engineering.md) | 131 | — | Pass | — |
| [094](chapters/094-iac-slo-engineering-error-budgets-alerting-incident-response-automated-reliability-controls.md) | 138 | — | Pass | Rules and routing |
| [095](chapters/095-enterprise-iac-observability-drift-slo-incident-response-reliability-acceptance-capstone.md) | 158 | — | Pass | Rules and routing |
| [096](chapters/096-iac-cost-observability-cloud-billing-data-tagging-finops-fundamentals.md) | 111 | — | Pass | Tags on both engines |
| [097](chapters/097-iac-cost-allocation-showback-chargeback-shared-platform-cost-models.md) | 118 | — | Pass | Both plan engines |
| [098](chapters/098-iac-cost-forecasting-budget-governance-anomaly-detection-finops-automation.md) | 115 | — | Pass | Both plan engines |
| [099](chapters/099-iac-cost-optimization-rightsizing-commitments-reliability-aware-finops-engineering.md) | 107 | — | Pass | Both plan engines |
| [100](chapters/100-enterprise-iac-finops-reliability-acceptance-capstone.md) | 48 | — | Pass | Both plan engines |
| [101](chapters/101-iac-disaster-recovery-foundations-rpo-rto-backup-architecture-recovery-design.md) | 34 | — | Pass | Both plan engines |
| [102](chapters/102-iac-backup-automation-cross-region-replication-immutable-recovery-points-recovery-validation.md) | 41 | — | Pass | Both plan engines |
| [103](chapters/103-iac-cross-region-disaster-recovery-orchestration-failover-fencing-split-brain-prevention.md) | 37 | — | Pass | Both plan engines |
| [104](chapters/104-iac-disaster-recovery-automation-chaos-engineering-recovery-drills-continuous-resilience-validation.md) | 44 | — | Pass | Both plan engines |
| [105](chapters/105-enterprise-iac-disaster-recovery-multi-region-resilience-operational-acceptance-capstone.md) | 40 | — | Pass | Both plan engines |
| [106](chapters/106-enterprise-iac-platform-architecture-multi-team-operating-models-golden-paths.md) | 40 | — | Pass | Both plan engines |
| [107](chapters/107-enterprise-iac-self-service-portals-service-catalogs-developer-experience.md) | 42 | — | Pass | Both plan engines |
| [108](chapters/108-enterprise-iac-multi-tenancy-governance-rbac-policy-enforcement-at-scale.md) | 39 | — | Pass | Both plan engines |
| [109](chapters/109-enterprise-iac-platform-reliability-slos-capacity-operational-excellence.md) | 18 | — | — | — |
| [110](chapters/110-enterprise-iac-platform-engineering-governance-reliability-acceptance-capstone.md) | 18 | — | Pass | — |
| [111](chapters/111-enterprise-iac-advanced-automation-intelligent-operations-autonomous-remediation.md) | 22 | — | — | Both plan engines |
| [112](chapters/112-enterprise-iac-event-driven-automation-workflow-orchestration-closed-loop-operations.md) | 26 | — | — | — |
| [113](chapters/113-enterprise-iac-predictive-operations-drift-intelligence-ai-assisted-change-risk-analysis.md) | 23 | — | — | Both plan engines |
| [114](chapters/114-enterprise-iac-automation-safety-guardrails-human-in-the-loop-governance.md) | 16 | — | — | Both plan engines |
| [115](chapters/115-enterprise-iac-advanced-automation-ai-safety-operational-acceptance-capstone.md) | 18 | — | Pass | — |
| [116](chapters/116-enterprise-iac-final-architecture-operational-readiness-reliability-capstone.md) | 18 | — | — | — |
| [117](chapters/117-enterprise-iac-production-deployment-multi-cloud-integration-platform-validation.md) | 19 | — | — | Both plan engines |
| [118](chapters/118-enterprise-iac-failure-injection-chaos-engineering-disaster-recovery-validation.md) | 20 | — | — | — |
| [119](chapters/119-enterprise-iac-security-compliance-cost-reliability-final-audit.md) | 18 | — | — | — |
| [120](chapters/120-enterprise-infrastructure-as-code-sre-dbre-final-certification-production-readiness-assessment.md) | 20 | — | — | — |
