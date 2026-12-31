# Chapter 054 — Kubernetes Helm Provider, Chart Lifecycle, GitOps Integration and Policy Automation with Terraform

[← 053](053-kubernetes-workloads-statefulsets-storage-helm-releases-terraform.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 054](../labs/chapter-054/) · [055 →](055-kubernetes-helm-production-platform-reliability-gitops-capstone.md)

**Part 11 — Kubernetes and Helm | Chapter 054 of 120**  
**Audience:** SRE, DBRE, platform, DevSecOps and GitOps engineers.  
**Prerequisites:** Chapters 051–053, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash and an explicitly approved disposable cluster for optional integration.

> **Safety and evidence:** Required labs create only local `terraform_data` contracts. No cluster, Helm release or secret is created by the mandatory exercises. Provider examples are review-only and deliberately not runnable as production deployments. Python checks cover synthetic declarations, a fresh local Terraform contract plan and an optional exact chart rendering. Provider plans and live cluster enforcement require separate review. Never uninstall stateful Helm releases or delete CRDs/PVCs without explicit DBRE approval.

## 1. Learning objectives

Explain Helm architecture and release state, configure Terraform's Helm provider securely, pin chart and image versions, separate CRD/bootstrap from custom resources, review chart values and hooks, integrate Argo CD/Flux without dual ownership, automate fail-closed policies in CI, manage safe upgrades and rollbacks, and run production SRE/DBRE incident and disaster-recovery drills.

## 2. Production architecture

| Stage | Accountable owner | Evidence before promotion |
|---|---|---|
| Cluster bootstrap | Infrastructure team | Verified endpoint, identity, state and API readiness |
| Shared services | One platform delivery system per object | Reviewed package, permissions, CRDs and compatible rollback |
| Application delivery | Designated GitOps controller or Terraform root | Reviewed diff, field ownership and confirmed rollout |
| Data recovery | DBRE and application owner | Isolated restore, transaction checks and recovery measurements |

Argo CD normally uses Helm to render manifests and manages their lifecycle itself. A chart deployed this way may have no Helm release history. Flux helm-controller reconciles HelmRelease objects through Helm actions. Terraform manages a helm_release on runs. Different release names do not prevent collisions if the tools render the same object.

## 3. Helm fundamentals and provider lifecycle

For the pinned Helm provider, atomic enables waiting and cleanup_on_fail can remove new resources after a failed upgrade. Verify hook side effects and database compatibility separately. When handing ownership to GitOps, review a Terraform removed block with destroy set to false before relinquishing the binding. Confirm that the plan preserves the live object and that only one controller can write.

A chart contains templates, values, metadata and dependencies. Helm renders Kubernetes manifests and stores release history in the target cluster (commonly Secrets). A Terraform `helm_release` tracks the desired chart version, repository, namespace and values through Terraform state. Review Terraform Helm provider major-version differences before copying syntax; the example in this chapter is explicitly for provider v2 and is not a v3 compatibility claim.

Follow this release sequence.

1. Authenticate with explicit kubeconfig context or approved workload identity.
2. Pin chart repository, chart version, provider version and image digest.
3. Inspect dependencies, rendered manifests, RBAC, admission hooks and CRDs.
4. Create namespace and baseline RBAC/network policy in a separate stage.
5. Install CRDs before any custom resource plan requiring schema discovery.
6. Plan, review and apply the Helm release.
7. Verify rollout, endpoints, health probes, PDB, telemetry and SLO.
8. Upgrade through canary/staging, document rollback and database schema compatibility.

**Important semantics:** `atomic`, `wait`, `timeout`, `cleanup_on_fail` and `recreate_pods` behavior is provider/chart-version-specific. A Helm rollback does not roll back database migrations, external API contracts or data loss. Hooks may perform destructive operations and must be reviewed before deployment.

### Failure behavior in the pinned exercise

The example uses hashicorp/helm 2.17.0 and its nested kubernetes block. The Helm CLI version is an independent choice. Review upgrades to a new provider major version in a separate change.

| Setting | Operational consequence |
|---|---|
| atomic | Enables waiting. A failed install can be purged and a failed upgrade can trigger a rollback attempt. Inspect the actual revision afterward. |
| wait and wait_for_jobs | Wait for supported readiness conditions. Enable wait_for_jobs with waiting for ordinary Jobs when required. Check blocking hook Jobs separately. |
| timeout | Bounds individual Kubernetes operations. Track a separate end-to-end deployment deadline. |
| cleanup_on_fail | May remove resources newly created during a failed upgrade. Review data-bearing resources before enabling. |

Review hook ordering, retries, deletion policies and side effects. Hook resources may remain after uninstall. Check whether a migration already committed before rerunning a failed Job. Require backward-compatible schema changes or a tested forward recovery path.

## 4. Chart security and provenance

Pin exact chart versions, prefer trusted repositories/OCI registries, verify chart provenance/signatures when supported and pin container images by immutable digest. Review `helm template` output for wildcard Role or ClusterRole rules, subjects of ClusterRoleBindings, privileged pods, host networking, hostPath, unbounded resources, permissive network policies, external service exposure and unexpected admission webhooks.

Treat `values.yaml` as potentially sensitive. Terraform sensitive outputs do not guarantee secrets are absent from state. **Do not inject passwords or TLS private keys via Terraform Helm values**; use approved workload identity and secret delivery mechanisms with an auditable boundary. Protect release metadata, Terraform remote state and Kubernetes audit logs.

For charts with dependencies, review Chart.yaml and the committed Chart.lock, rebuild from the lock and check the downloaded artifacts. Without the lock, dependency build can resolve new versions. Inspect the packaged files, then promote the same approved archive. A checksum supplied by the package author alone cannot establish publisher identity. For signed packages verify the provenance against a trusted key. For OCI record the resolved artifact digest and verify the approved signature policy. Chart version, appVersion and actual image digest are separate identifiers.

## 5. CRDs, operators and safe dependencies

Kubernetes providers may discover CRD schemas during planning. Creating a CRD and a dependent `kubernetes_manifest` custom resource in the same initial plan may fail because the schema does not exist yet. Use separate CI stages with readiness checks and version compatibility tests. Helm CRDs can have special upgrade/deletion behavior; chart uninstall is not equivalent to safe CRD lifecycle management.

For database operators (PostgreSQL, MongoDB, Kafka, Elasticsearch), coordinate CRD changes with operator compatibility, quorum, persistent volume topology, backup/PITR, restore validation and DBRE-approved maintenance. Avoid Helm uninstall as a troubleshooting shortcut.

Helm installs definitions in crds/ before ordinary templates and skips existing CRDs. Manage their upgrades and removal explicitly. Templated CRDs require separate lifecycle analysis. Check Established, discovery and conversion webhook readiness before planning dependent resources. For a storage version migration, retain the old served API while clients transition, migrate existing objects, verify persistence and reconcile status.storedVersions before removing old versions. Never delete a CRD to resolve schema drift. Deletion can remove every instance across the cluster.

## 6. GitOps ownership and drift

| Object | Preferred owner | Drift control |
|---|---|---|
| Cluster and node pools | Cloud Terraform root | Terraform plan |
| Shared ingress/CSI/monitoring chart | Platform Terraform or GitOps (choose one) | owner registry |
| Namespace policy and quota | Platform Terraform | policy gate + audit |
| Application Helm chart | Argo CD/Flux | Git reconciliation |
| Database operator CRDs | Dedicated platform stage | compatibility/backup gate |
| Application replicas | HPA where enabled | exclude competing field ownership |

Terraform's desired state, Helm release history, admission mutation and GitOps reconciliation can produce perpetual drift. Document the source of truth at resource/field level; import existing resources only after ownership handoff. Never broadly ignore security-related changes to silence plans.

### Ownership handoff exercise

1. Inventory the cluster, namespace, API group, resource, object name, field manager, release name and storage namespace. Compare rendered objects and track shared resources such as CRDs separately.
2. Stop the current writer and pending jobs under approval. For Flux verify suspension. For Argo CD check the generating ApplicationSet as well as automated sync, pruning and self-healing. Block manual deploys during transfer.
3. Capture the prior release revision, approved package and protected state backup. Review the target diff for takeover, pruning or recreation. Stop if either controller could delete the workload.
4. When retiring Terraform ownership without uninstalling, review a removed block with lifecycle destroy set to false. Confirm the plan forgets only the intended address. This step alone does not transfer Helm metadata or adopt objects into another controller.
5. Enable the selected owner only after the old one is inactive. Check a second reconciliation, object UIDs, readiness and application traffic. For a failed handoff, pause the new owner before re-establishing the old one.

## 7. Policy-as-code and CI/CD

The minimum pipeline checks Terraform formatting/validation, chart metadata and render output, security policy, least-privilege RBAC, image provenance, secret exposure, state isolation, deletion/replacement, required approvals and rollout evidence. Use fail-closed behavior for missing policy configuration or malformed input. Native Terraform plan JSON requires a tested parser, including `resource_changes`, `change.actions`, unknown values and provider-specific paths; the offline gate in this lab intentionally accepts a **simplified fixture**.

| Stage | Decision |
|---|---|
| Pull request | Reject missing metadata, untrusted packages, unexpected resources or competing owners. Keep policy code and expected outputs under independent review. |
| Pre-apply | Verify the cluster, identity and release, compare the saved plan and package checksums against the approved artifacts and stop on unresolved critical values. |
| Staging | Rehearse a compatible upgrade and recovery, including admission, hooks and CRD compatibility. |
| Production | Proceed within approved health and error-budget limits. Check service probes, latency, errors and data integrity. |
| Post-change | Confirm the intended owner, compare a fresh plan, verify audit evidence and record recovery readiness. |

The native plan check in this chapter accepts only the initial four built-in development resources. Never use it as a production Helm plan parser.

## 8. Hands-on labs

Directory: `infrastructure-as-code/labs/chapter-054/`.

### Lab A — Offline Terraform contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The initial plan check requires the Terraform 1.12.2 status fields and exact exercise inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-054"
work=$(mktemp -d)
cd "$work"
cp "$lab"/{main,variables,versions,outputs}.tf .
cp "$lab/environments/dev.tfvars" dev.tfvars
terraform fmt -check
terraform init -input=false
terraform validate
[[ $(terraform workspace show) == default ]]
terraform plan -input=false -var-file=dev.tfvars -out=dev.tfplan
terraform show -json dev.tfplan > dev-plan.json
python3 "$lab/helm_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{gitops,operations,release,supply}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=dev.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Keep the session for cleanup.

### Lab B — Policy gate and negative tests

~~~bash
bash "$lab/run-preflight.sh"
~~~

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an GitOps contract update and three no-ops. Change just the namespace in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider, planned inputs and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Kubernetes compliance, effective access or recovery.

### Lab C — Offline chart lifecycle and optional integration

With Helm CLI 3.18.6 in the same shell, run the packaging exercise. It requires no cluster credentials.

~~~bash
bash "$lab/examples/check-packages.sh" "$work/packages"
~~~

The script lints the local chart, packages versions 1.0.0 and 1.1.0 from the same source, renders install and upgrade modes and verifies each complete output against the expected ConfigMap. The version marker is the only intended difference. The schema rejects a Flux owner. The expected DENY line demonstrates rejection of an extra Secret object without a payload. A fresh output path is required for each run.

The comparison is byte-exact for the pinned CLI. It can reject formatting differences. The chart has no hooks, images, RBAC, CRDs or application workloads. A render cannot establish server admission, successful hooks or actual upgrade behavior. The synthetic platform-prod profile requires one Terraform owner. Try a wildcard supply.chart_version or a second entry in gitops.reconcilers with the safe plan fixture. Both must fail.

**Optional sandbox procedure**

1. Use a disposable cluster with the platform-sandbox namespace already secured. Verify Helm and Terraform identities separately, including provider overrides, state access and namespace permissions.
2. Copy examples/helm-platform.tf.example as main.tf in a separate root. Copy the two reviewed archives beside it. Record independent approval of the archive hashes and keep the files immutable between plan and apply. Supply kubeconfig_path, kube_context, approved_chart_version and approved_sha256. Initialize, inspect the signed provider and lock file, validate and review a saved plan.
3. Start with 1.0.0, verify the release and platform-review-marker ConfigMap, then review and promote 1.1.0 using its corresponding checksum. Rehearse a return to 1.0.0 by changing desired inputs through the same owner. Check history and marker contents after each operation. Rendering alone does not create revisions.
4. Test actual workload readiness, PDBs, failure recovery and GitOps transfer separately using a reviewed non-stateful workload. Stage any CRD exercise in isolation. Record timings and availability.
5. Keep namespace ownership separate. The example guards the release with prevent_destroy. Require a reviewed cleanup change after inventory and storage checks. Removing the resource block can also remove that guard.

### Lab D — Stateful upgrade and DR tabletop

Review a database operator Helm upgrade, CSI snapshot/PITR, WAL consistency, RPO/RTO, CRD migration and PV reclaim policy. Inject a broken hook, stuck release and wrong chart values. Deny uninstall and CRD/PVC deletion; restore from isolated validated backup where required.

## 9. Production SRE/DBRE incident matrix

| Incident | Signal | Triage | Safe recovery |
|---|---|---|---|
| Helm pending-upgrade | blocked release | `helm status/history`, hooks, events | controlled release recovery |
| Hook Job timeout | failed upgrade | Job logs, RBAC, DNS | fix hook, rerun reviewed release |
| CRD schema mismatch | no matches for kind | CRD served versions | stage compatible CRD |
| Chart image pull failure | ImagePullBackOff | registry auth, digest, network | fix pull identity/digest |
| Privileged chart rejected | admission denied | PSA, webhook | correct chart security |
| Terraform/GitOps oscillation | repeated drift | owner/managed fields | pause and transfer ownership |
| Secrets leaked to state | security finding | values, state access | revoke/rotate, migrate delivery |
| Helm uninstall removes workload | unexpected deletion | release ownership, PVC policy | restore from backup and Git |
| DB schema incompatible with rollback | 5xx/SQL errors | migration compatibility | DBRE-controlled forward fix |
| Operator CRD upgrade breaks database | quorum/health loss | operator logs, backups | freeze writes, restore safely |
| HPA drives DB pool exhaustion | connection errors | replicas × pool | cap fan-out, backpressure |
| Cross-cluster kubeconfig | wrong target | context, audit | freeze changes and contain |

## 10. Troubleshooting commands

From the repository root in a separate clean shell, use an approved immutable kubeconfig with embedded CA, independently verified digest and reviewed authentication plugins. Check credential overrides and use a dedicated release reader. It needs API readiness and self-review access, marker read access and permissions for Helm history in the isolated namespace. The default Helm Secret driver can require sensitive Secret access. Keep these permissions away from application identities.

~~~bash
set -euo pipefail
: "${KUBE_FILE:?}" "${EXPECTED_FILE_SHA256:?}" "${EXPECTED_KUBE_CONTEXT:?}" "${EXPECTED_SERVER:?}" "${EXPECTED_USER:?}"
export KUBE_FILE EXPECTED_FILE_SHA256 EXPECTED_KUBE_CONTEXT EXPECTED_SERVER EXPECTED_USER
bash infrastructure-as-code/labs/chapter-054/examples/helm-readonly-diagnostics.sh.example
~~~

The diagnostic script checks the target, marker existence and selected history fields. It stops on an unexpected chart or a latest revision that is not deployed. Independently verify the desired revision and marker data. For an Argo CD application managed through rendered manifests, inspect the application sync revision, health and resource diff.

Do not print release values containing secrets, access tokens or sensitive Terraform state to incident tickets.

## 11. Production runbooks

**Pre-change:** verify target cluster, chart/provider pinning, OCI provenance, hook/CRD review, RBAC, network policy, PDB, backups, owner registry, plan, rollback compatibility, ticket and Security/DBRE approval.

**Failed upgrade:** freeze competing reconcilers, inspect release history and hook events, restore a compatible chart version, validate SLO and data migrations; avoid blind uninstall.

**GitOps drift:** identify Terraform vs Argo CD/Flux owner, pause one under change approval, reconcile release/state, document handoff and resume only the chosen owner.

**CRD incident:** stop dependent applies, inspect served/storage versions, coordinate operator and database owners, stage migration, validate custom resources and data integrity.

**Secret exposure:** revoke credentials, audit state and release metadata access, rotate secrets, migrate to workload identity/secret operator, validate consumers.

**Stateful DR:** preserve PV/PVC, freeze unsafe writes, restore isolated consistent database backup, validate transactions, cut over under DBRE approval and measure actual RPO/RTO.

## 12. 100-point acceptance

| Area | Points | Required evidence |
|---|---:|---|
| Helm provider, chart provenance and lifecycle | 20 | version pins, chart review |
| CRD/operator, workload and DBRE safety | 20 | staged schema and restore |
| GitOps ownership and drift control | 20 | owner registry and handoff |
| Terraform contracts and negative policy tests | 15 | executed CI logs |
| Production incidents, rollback and DR | 15 | incident timeline, RPO/RTO |
| Security, audit, SLOs and FinOps | 10 | sign-offs and monitoring |
| **Total** | **100** | |

**Pass >=85/100 and zero critical findings:** no leaked secrets, wildcard admin grants, unapproved Helm uninstall, CRD/PVC destruction, dual ownership or unverified database restore. Authored examples are not live acceptance evidence.

### Offline cleanup

Return to the Lab A shell and verify the disposable local inventory.

~~~bash
cd "$work"
[[ $(terraform workspace show) == default ]]
terraform state list | LC_ALL=C sort | diff - expected
terraform plan -destroy -input=false -var-file=dev.tfvars -out=cleanup.tfplan
terraform show cleanup.tfplan
~~~

Proceed only if the plan removes exactly the four local contracts.

~~~bash
terraform apply cleanup.tfplan
terraform state list > remaining
[[ ! -s remaining ]]
cd "$lab"
~~~

Dispose of the temporary directory and its state backups according to your storage policy.

## 13. Review and next

Why does Helm rollback not revert SQL migrations? Why should CRDs be staged? How can Terraform and GitOps fight over a release? Which Helm values can leak into state? What constitutes proof of a successful database recovery?

> **Operational check.** Argo CD uses Helm to render manifests and manages their lifecycle itself. Identify the reconciler before planning rollback. [Argo CD and Helm](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/).

## Official references

- [Argo CD and Helm](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)
- [Automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Flux HelmRelease](https://fluxcd.io/flux/components/helm/helmreleases/)
- [CRD handling](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/)
- [Hooks](https://helm.sh/docs/topics/charts_hooks/)
- [Provenance](https://helm.sh/docs/topics/provenance/)
- [OCI](https://helm.sh/docs/topics/registries/)
- [Helm storage](https://helm.sh/docs/topics/advanced/)
- [Chart structure](https://helm.sh/docs/topics/charts/)
- [CRD versions](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definition-versioning/)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Terraform ownership removal](https://developer.hashicorp.com/terraform/language/block/removed)
- [Helm templating](https://helm.sh/docs/helm/helm_template/)
- [Dependency builds](https://helm.sh/docs/helm/helm_dependency_build/)
- [Helm provider 2.17.0](https://github.com/hashicorp/terraform-provider-helm/blob/v2.17.0/docs/index.md)
- [Release resource 2.17.0](https://github.com/hashicorp/terraform-provider-helm/blob/v2.17.0/docs/resources/release.md)

[← 053](053-kubernetes-workloads-statefulsets-storage-helm-releases-terraform.md) · [Part 11](../README.md#part-11) · [Contents](../README.md) · [Lab 054](../labs/chapter-054/) · [055 →](055-kubernetes-helm-production-platform-reliability-gitops-capstone.md)
