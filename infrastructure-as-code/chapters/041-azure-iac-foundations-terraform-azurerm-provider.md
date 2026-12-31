# Chapter 041 — Azure Infrastructure as Code Foundations and Terraform AzureRM Provider

[← 040](040-aws-stateful-data-storage-resilience-production-operations-capstone.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 041](../labs/chapter-041/) · [042 →](042-azure-virtual-networks-subnets-nsgs-routing-private-connectivity-terraform.md)

**Part 09 — Azure Infrastructure as Code · Chapter 041/120**  
**Audience:** SRE, DBRE, Platform Engineers, DevSecOps, Cloud Security  
**Prerequisites:** Chapters 001–040 · **Tools:** Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9, Bash; Azure CLI only for optional integration<br>
**Lab boundary:** The runnable lab uses Terraform's built-in `terraform_data` resource and does not contact Azure. AzureRM examples are **review-only** and must not be applied without account, cost, security and change approval.

## 1. Mission and outcomes

Establish a safe, reproducible Azure Terraform foundation for subscriptions, tenants, management groups, resource groups, provider configuration, identity, state, tags, policy, networking and operational evidence. By completion, distinguish Azure control-plane hierarchy and RBAC scopes, configure the AzureRM provider correctly, choose managed identity or workload identity federation, protect state, test environment boundaries and implement fail-closed preflight gates.

The critical rule: **a successful Terraform plan is not proof of authorized identity, correct subscription, compliance or production readiness**.

## 2. Azure hierarchy and architecture

~~~text
Microsoft Entra tenant
   |
Management group hierarchy / Azure Policy / RBAC guardrails
   |
Azure subscription (billing, quotas, provider registrations)
   |
Resource groups (lifecycle, RBAC, policy scope)
   |
Azure resources (VNet, AKS, VMSS, Storage, Azure SQL, PostgreSQL)
   |
Monitoring: Azure Monitor, Activity Log, Log Analytics, Defender
   |
SRE/DBRE acceptance: identity, backups, restore, SLO, cost, audit
~~~

An Entra tenant is the identity boundary, while a subscription is an Azure resource and billing boundary. Resource groups organize resources but are **not** isolation equivalent to separate subscriptions. Management groups allow hierarchical policy/RBAC governance. Azure Resource Manager (ARM) evaluates requests through identities, RBAC and policy; AzureRM is Terraform's provider for ARM resource management.

## 3. Provider configuration and versioning

Record the tenant, subscription and principal for each AzureRM alias. Separately record the storage account, container, blob key and identity used by the backend during initialization. A successful interactive account check cannot establish either workload identity.

The review root pins AzureRM 4.50.0 for reproducibility. A constraint of `~> 4.0` permits any compatible 4.x release. Commit the dependency lock file and review upgrades separately. Supply the subscription ID for plan and apply even when the CLI has a default. Validation alone does not prove the selected subscription. Child modules using named aliases declare configuration_aliases and receive the matching provider mapping.

~~~hcl
terraform {
  required_version = ">= 1.7.0"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "= 4.50.0"
    }
  }
}
variable "tenant_id" { type = string }
variable "subscription_id" { type = string }
variable "location" { type = string }
variable "owner" { type = string }
provider "azurerm" {
  features {}
  resource_provider_registrations = "none"
  use_oidc                        = true
  use_cli                         = false
  tenant_id                       = var.tenant_id
  subscription_id                 = var.subscription_id
}
~~~

The example uses CI federation and assumes pre-registration. Provider initialization can attempt subscription changes even during planning. Setting resource_provider_registrations to none disables automatic registration here. Keep explicit registration lists empty and have the platform team verify required namespaces first.

## 4. Authentication: humans, CI and workloads

Prefer Microsoft Entra Workload ID federation/OIDC for CI and managed identities for Azure-hosted workloads. Use Azure CLI or a tightly scoped service principal for interactive/sandbox work. Avoid long-lived client secrets and certificates in Git, Terraform state or CI logs. A service principal must be assigned only necessary Azure RBAC roles at the narrowest feasible scope. For CI, constrain federated credential issuer, audience and subject to a specific repository, branch/environment and workflow context as appropriate.

For an interactive public-cloud sandbox, set EXPECTED_AZURE_TENANT_ID, EXPECTED_AZURE_SUBSCRIPTION_ID and EXPECTED_AZURE_USER_OBJECT_ID from independent approval records. Use a separate shell and a dedicated Azure CLI profile. Run from the repository root.

~~~bash
set -euo pipefail
: "${EXPECTED_AZURE_TENANT_ID:?}" "${EXPECTED_AZURE_SUBSCRIPTION_ID:?}" "${EXPECTED_AZURE_USER_OBJECT_ID:?}"
export EXPECTED_AZURE_TENANT_ID EXPECTED_AZURE_SUBSCRIPTION_ID EXPECTED_AZURE_USER_OBJECT_ID
az login --tenant "$EXPECTED_AZURE_TENANT_ID" --output none
az account set --subscription "$EXPECTED_AZURE_SUBSCRIPTION_ID"
bash infrastructure-as-code/labs/chapter-041/examples/azure-identity-preflight.sh.example
~~~

The helper checks an enabled subscription, tenant, public cloud and signed-in user via Microsoft Graph. A failed Graph lookup stops the check. A CLI session cannot attest a federated runner. For CI verify the Entra application client ID, enterprise application object ID, tenant, subscription and effective roles separately. Grant id-token write permission only to the trusted job. Protect the environment with branch restrictions and reviewer controls.

The synthetic subject uses the name-based GitHub environment format. GitHub.com repositories created after July 15, 2026 default to a format with immutable owner and repository IDs. Check the actual issuer, audience and exact subject in the approved workflow without logging the token. Match the Entra federated credential exactly. A subject scoped to an environment alone does not identify a specific workflow file.

## 5. Azure RBAC, Policy and resource providers

Azure RBAC role assignments have a principal, role definition and scope. Built-in Contributor is often too broad for individual module responsibilities. Design custom roles carefully, especially `Microsoft.Authorization/roleAssignments/write`, Key Vault permissions and managed identity assignment. Azure Policy can audit, deny, modify or deployIfNotExists according to definition and assignment; evaluate exemptions and remediation effects separately.

Resource provider registration is a subscription-level prerequisite for many services. Registration can require privileges not held by workload deployment roles. Coordinate pre-registration with platform governance instead of granting broad permissions to every CI identity. AzureRM's provider registration behavior varies by version and configuration; review the installed version's `resource_provider_registrations` options.

A Policy deny effect and an Azure RBAC deny assignment are separate mechanisms. Inspect the policy assignment and definition IDs on a policy rejection. For an authorization failure, check the principal object ID, inherited roles, active privileged access and deny assignments. Activity Log records control-plane operations. Enable resource diagnostics for data-plane evidence such as blob access.

## 6. Terraform state on Azure

Use an Azure Storage account/container backend with secure transport, encryption, restricted network access, blob versioning/soft delete as appropriate, and RBAC-based data-plane authentication. The `azurerm` backend and `azurerm` provider have separate authentication/configuration surfaces; validate both. Prefer OIDC/Entra auth over account keys or SAS in CI. Azure Blob leases support Terraform state locking. Avoid manually breaking a lease or force-unlocking without incident investigation.

~~~hcl
# Example only. Backend is provisioned separately with approved RBAC.
terraform {
  backend "azurerm" {
    resource_group_name  = "rg-terraform-state"
    storage_account_name = "replacewithapprovedacct"
    container_name       = "tfstate"
    key                  = "sandbox/ch041.tfstate"
    use_azuread_auth     = true
    use_oidc             = true
    use_cli              = false
  }
}
~~~

Replace the sample names with a pre-provisioned sandbox account and dedicated container. Grant Storage Blob Data Contributor at container scope for state access. If using management-plane endpoint lookup, check the additional Reader requirement on the storage account. Verify private DNS and runner connectivity. An ARM Contributor grant alone does not provide direct Entra blob data access.

Use a separate container or account and identity for production. A different blob key alone cannot isolate a principal with access to the whole container. Use a versioning-compatible account without hierarchical namespace for this design. Test recovery of a prior version in isolation and compare lineage, serial and inventory before any authorized restoration. Keep credentials out of backend arguments, saved plans and logs.

## 7. Naming, tags and environment isolation

Use a consistent resource naming strategy that respects per-service length and character constraints. Tags such as `Environment`, `Owner`, `ManagedBy`, `CostCenter`, `DataClassification` and `ChangeTicket` help operations but do not enforce security by themselves. Apply policy to required tags and allowed regions.

Isolate prod from non-prod by subscription and state when possible; separate managed identities, RBAC, Key Vault access and CI environments. Do not switch `terraform.tfvars` from dev to prod against the same state.

Resources do not automatically inherit resource group or subscription tags. Review supported tag scopes, policy remediation permissions and existing resource compliance. The lab requires three tags. The other names above are optional examples.

## 8. Executable lab layout

~~~text
labs/chapter-041/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/azurerm-resource-group.tf.example
  examples/azurerm-backend.tf.example
  examples/azure-identity-preflight.sh.example
  azure-policy.json
  fixtures/azure-safe.json, azure-unsafe.json
  fixtures/plan-safe.json, plan-destructive.json
  azure_gate.py, test_azure_gate.py, run-preflight.sh
  runbook.md, acceptance.md, .gitignore
~~~

## 9. Lab A — Offline Azure foundation contract

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-041"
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
python3 "$lab/azure_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{audit,governance,state,subscription}_contract > expected
terraform apply dev.tfplan
terraform state list | LC_ALL=C sort | diff - expected
terraform output
terraform plan -input=false -var-file=dev.tfvars -detailed-exitcode
~~~

Require exit 0. Stop on 1 (error) or 2 (changes). Keep the session for cleanup.

## 10. Lab B — Policy gate and negative tests

~~~bash
bash "$lab/run-preflight.sh"
~~~

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits a governance update and three no-ops. Change just the repository in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Azure compliance, effective access or recovery.

## 11. Lab C — Optional Azure plan-only exercise

Use the OIDC example only on a trusted runner. Copy both examples into a new sandbox root with .tf extensions. Supply ARM_CLIENT_ID and ARM_TENANT_ID and the approved runner OIDC token source. Supply tenant_id, subscription_id, location and owner separately as Terraform inputs. Check the tenant matches and verify the backend target independently. Remove competing authentication settings. The interactive CLI login above is independent of this flow.

1. Obtain an approved sandbox subscription and cost budget.
2. Verify `az account show`, tenant, subscription and deployment principal.
3. Inspect `examples/azurerm-resource-group.tf.example` and provider constraints.
4. In a **separate** root, configure reviewed OIDC and state backend.
5. Run `terraform init`, `terraform validate`, `terraform plan`; do not apply automatically.
6. Review policy compliance, RBAC, storage backend permissions, resource provider registration and region quotas.
7. Record plan digest, approval, audit and expected cost before any deployment.

## 12. SRE/DBRE production scenarios

| Platform | Azure dependency | Failure scenario | Validation |
|---|---|---|---|
| Azure Database for PostgreSQL | private DNS, delegated subnet, identity | endpoint/DNS failure | connect, query, restore |
| Azure SQL | firewall/private endpoint, Entra auth | RBAC or network deny | auth, failover, PITR |
| AKS | cluster identity, CNI, RBAC | workload federation fails | issuer, service account subject and pod health |
| VMSS | image, subnet, managed identity | wrong image or quota | instance health, scale |
| Storage / Blob | network rules, RBAC, leases | state inaccessible or locked | lease and version recovery |
| Key Vault | RBAC, private endpoint, soft delete | secret/key access outage | approved decrypt/retrieve |
| Event Hubs | namespace identity, network | producer 401/timeout | throughput, lag, retry |
| Azure Monitor | diagnostics settings | missing logs | alerts and audit evidence |

## 13. Troubleshooting

| Symptom | Root cause | Safe diagnostic |
|---|---|---|
| `AuthorizationFailed` | missing RBAC at scope | inspect principal, role and scope |
| `SubscriptionNotFound` | wrong tenant/subscription | check Azure CLI and provider IDs |
| `MissingSubscriptionRegistration` | provider not registered | governance-approved registration |
| AzureRM backend 403 | data-plane role, firewall, OIDC | verify blob permissions and network |
| State lease conflict | concurrent Terraform run | identify holder; do not blindly unlock |
| Policy `RequestDisallowedByPolicy` | policy deny effect | inspect assignment, definition and exemption |
| Key Vault 403 | RBAC/access model or network | inspect vault role and private endpoint |
| PostgreSQL cannot connect | private DNS/subnet/NSG | resolve FQDN and test approved path |

## 14. Production runbooks

**Preflight:** verify tenant/subscription/identity → check remote backend and lease → validate Azure Policy/RBAC → run Terraform tests and plan gate → approve change → apply under lock → validate logs, health and budget.

**Wrong subscription:** immediately stop pipeline, preserve plan/identity evidence, assess any created resources, revoke unintended access, obtain incident approval before remediation.

**State lock/backend outage:** stop concurrent writers, inspect Azure Storage logs, RBAC and network, recover from versioned state only under change control.

**Identity federation failure:** inspect issuer/audience/subject and federated credential, ensure correct role assignment, avoid granting Contributor broadly as a shortcut.

**DBRE recovery:** independently restore PostgreSQL/SQL data and validate Key Vault key access; Terraform state recovery alone cannot restore databases.

## 15. 100-point acceptance rubric

| Domain | Points |
|---|---:|
| Tenant/subscription/resource group architecture | 20 |
| AzureRM provider, versioning and identity | 20 |
| RBAC, Azure Policy and security | 20 |
| Remote state, locking and recovery | 15 |
| Automated policy and negative tests | 15 |
| SRE/DBRE monitoring and incident evidence | 10 |

Pass >=85 with no critical failures: wrong subscription, static CI credentials, public state, unrestricted role assignment, destructive plan without approval, missing audit or untested recovery. Evidence must be independently observed.

## 16. Cleanup and review

In the same shell, verify the disposable local inventory.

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

Review: Why is tenant different from subscription? How does Azure RBAC scope differ from Terraform state scope? Why does AzureRM 4.x require careful subscription configuration? How do provider and backend authentication differ? What protects blob state locking? Why are Azure Policy exemptions an audit concern?

> **Operational check.** Azure RBAC assignments inherit down the scope hierarchy. Inspect parent assignments as well as the target resource. [RBAC scopes](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview).

## Official references

- [AzureRM 4.50.0](https://registry.terraform.io/providers/hashicorp/azurerm/4.50.0/docs)
- [Azure backend](https://developer.hashicorp.com/terraform/language/backend/azurerm)
- [Provider aliases](https://developer.hashicorp.com/terraform/language/modules/develop/providers)
- [Terraform JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [GitHub OIDC subjects](https://docs.github.com/en/actions/reference/security/oidc)
- [RBAC scopes](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Policy deny](https://learn.microsoft.com/en-us/azure/governance/policy/concepts/effect-deny)
- [Blob versions](https://learn.microsoft.com/en-us/azure/storage/blobs/versioning-overview)
- [Service limits](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/azure-subscription-service-limits)
- [Azure tags](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/tag-resources)
- [Account commands](https://learn.microsoft.com/en-us/cli/azure/account)
- [Provider registration](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/resource-providers-and-types)
- [Activity Log](https://learn.microsoft.com/en-us/azure/azure-monitor/fundamentals/activity-log)

[← 040](040-aws-stateful-data-storage-resilience-production-operations-capstone.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 041](../labs/chapter-041/) · [042 →](042-azure-virtual-networks-subnets-nsgs-routing-private-connectivity-terraform.md)
