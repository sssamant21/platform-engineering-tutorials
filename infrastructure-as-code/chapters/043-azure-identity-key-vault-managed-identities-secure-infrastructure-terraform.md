# Chapter 043 — Azure Identity, Key Vault, Managed Identities and Secure Infrastructure with Terraform

[← 042](042-azure-virtual-networks-subnets-nsgs-routing-private-connectivity-terraform.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 043](../labs/chapter-043/) · [044 →](044-azure-compute-aks-application-infrastructure-terraform.md)

**Part 09 — Azure Infrastructure as Code · Chapter 043/120**  
**Audience:** SRE, DBRE, Cloud Security, Platform Engineering, DevSecOps  
**Prerequisites:** Chapters 041–042, Terraform 1.12.2 (tested plan JSON 1.2), Python >=3.9 and Bash. Azure CLI is optional.<br>
**Execution boundary:** The core lab is provider-free Terraform and Python. The AzureRM examples are review-only and require explicit authorization, budget, identity review, and approved state storage before any live deployment.

## 1. Outcomes and threat model

Build an enterprise Azure security foundation around Microsoft Entra ID, workload identity federation, managed identities, Azure RBAC, Key Vault, encryption, secret rotation, policy, audit and recovery. Demonstrate least-privilege enforcement, environment isolation, fail-closed checks, and SRE/DBRE incident response.

**Primary threats:** leaked service-principal credentials, OIDC subject confusion, wildcard role assignment, excessive Owner/User Access Administrator privileges, managed identity lateral movement, Key Vault public exposure, secret values leaked into Terraform state or logs, premature key purge, cross-tenant deployment, and outage caused by revoking database encryption keys.

## 2. Identity and authorization architecture

~~~text
Source control / CI job
     | OIDC token (issuer + audience + subject)
     v
Microsoft Entra application + federated credential
     | short-lived access token
     v
Azure Resource Manager -> Azure RBAC scope -> Azure Policy
     |
     +-- Resource Group / Storage / Key Vault / AKS / Database
     |
Azure-hosted workload -> managed identity -> Key Vault data-plane RBAC
                                           -> Storage / database auth
Audit: Entra sign-in logs + Azure Activity Log + Key Vault diagnostics
~~~

A Microsoft Entra tenant is an identity boundary. A service principal represents an application in a tenant. Choose [the identity type](https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/overview) by asking what should happen when you delete the workload. Azure removes its **system-assigned managed identity** with it. A **user-assigned managed identity** survives independently and can serve multiple supported resources. Managed identities avoid customer-managed application credentials but still need narrowly scoped permissions.

Azure RBAC controls management-plane operations at management-group, subscription, resource-group or resource scopes. Key Vault can use Azure RBAC for data-plane authorization; the legacy access-policy model has different behavior. Avoid mixing assumptions between these modes. The principal's Azure RBAC scope and the Key Vault data-plane permission are both important.

Use the application client ID to select a user-assigned identity in supported SDKs. Use the principal object ID for Azure role assignments. Recreating a system-assigned identity can change its principal ID. Check for stale grants and reauthorize the new principal explicitly. Review who can attach or run code under a shared identity.

## 3. Federated CI authentication

Test Key Vault from the workload network with the intended data-plane identity. A management-plane role assignment alone cannot establish secret access. When rotating a credential, verify a new client session with the replacement before revoking the previous credential.

Prefer OIDC workload identity federation over client secrets. Federated identity credentials must bind the **exact** token issuer, audience and subject expected from the CI provider. For GitHub Actions, a protected environment may produce a subject such as `repo:ORG/REPO:environment:prod`; for branch-scoped credentials the subject is different. GitLab issuer and subject syntax differs: do not copy a GitHub pattern to GitLab. Protect environments, deployment approvals and runner provenance independently.

Never store `ARM_CLIENT_SECRET` in the repository. Verify `ARM_TENANT_ID`, `ARM_SUBSCRIPTION_ID`, `ARM_CLIENT_ID`, `ARM_USE_OIDC` and provider/backend authentication independently. Explicitly check tenant/subscription before `terraform plan` or `apply`.

The sample deliberately models a name-based GitHub subject. GitHub.com repositories created after July 15, 2026 default to a subject containing immutable owner and repository IDs. Inspect the actual subject without logging bearer tokens. Match the exact format and case in the Entra credential, including any customizations. An environment subject alone does not constrain the workflow file. Protect the environment, restrict deployment branches and grant id-token write permission only to the trusted job.

## 4. Least-privilege Azure RBAC

A role assignment combines a principal ID, role definition and scope. Avoid subscription-level Contributor for narrow resource deployment; avoid Owner and User Access Administrator except approved privileged workflows. Watch `Microsoft.Authorization/roleAssignments/write`, identity assignment, policy exemptions, Key Vault administration, Storage account keys, and data-plane role grants. Use separate CI identities for planning and applying where feasible, with protected production approvals.

Custom role actions and dataActions must be reviewed together. Deny assignments and Azure Policy may restrict operations despite an apparent allow. Propagation of RBAC changes can be delayed; do not repeatedly escalate privileges while waiting.

| Task | Example role | Verification |
|---|---|---|
| Inspect vault object metadata | Key Vault Reader | Secret values remain inaccessible |
| Read application secrets | Key Vault Secrets User | Only the dedicated workload vault is in scope |
| Wrap and unwrap a data encryption key | Key Vault Crypto Service Encryption User | Verify the consuming service supports the role |
| Manage the vault resource | Key Vault Contributor | Review management permissions separately from data access |

Use an application-specific vault per environment when granting vault-wide read access. Secrets User can also expose secret material associated with certificates. Check inherited grants, group membership, active privileged roles and conditions. NotActions and NotDataActions subtract permissions from a role definition. Other assignments can still grant them. Before switching from access policies to RBAC, inventory access and pre-stage equivalent data roles to avoid an outage.

## 5. Key Vault design

Use Azure Key Vault for keys, secrets and certificates, with the appropriate tier and availability design. Enable soft delete (modern vaults have it enabled) and purge protection for production; understand retention and irreversibility implications. Prefer Azure RBAC permission model, restrict public network access, use private endpoints and private DNS, and enable diagnostic logging to an independently controlled destination. Use key rotation policies and monitor expiry, disabled key versions and service access.

**Retention and recovery.** Set the retention interval at creation, from 7 to 90 days. It cannot be changed later. This lab selects 90 for production. Once enabled, purge protection cannot be turned off. It prevents early permanent deletion while still allowing recovery within retention. Vault recovery does not recreate Azure RBAC assignments or Event Grid subscriptions. Reconcile both against approved inventory and test delivery.

**Network and audit.** Confirm private endpoint approval and resolve the ordinary vault hostname through privatelink.vaultcore.azure.net in Azure public cloud. Verify the expected private address from each runtime. Check the service-specific trusted-service requirements separately. Send AuditEvent diagnostics to a protected destination and correlate a permitted synthetic read and denied access with caller ID, result and time. Never record the secret.

**State exposure.** The ordinary value argument of azurerm_key_vault_secret can persist the secret in state. Treat imports, data sources, prior versions, JSON output and plan artifacts as sensitive. Redaction alone leaves stored values intact. AzureRM 4.50.0 documents value_wo and value_wo_version. Write-only arguments require Terraform 1.11 or later. Check the entire input path, including ephemeral variables where appropriate, before relying on them. This example leaves secret injection and rotation outside Terraform.

## 6. Key rotation and database encryption

Distinguish key rotation from rotating the underlying encrypted data or application credentials. Check whether the Azure service tracks a versionless Key Vault key URI or pins a specific key version. For customer-managed keys on Storage, Azure SQL or PostgreSQL where supported, grant only the key operations documented for that service. Key deletion, disablement, vault firewall changes or lost role assignments can cause production data unavailability. Plan emergency access and tested recovery before enabling CMK.

Use managed database identities and approved Microsoft Entra authentication when supported; use short-lived application credentials or controlled Key Vault retrieval otherwise. Rotation requires compatibility with application connection pools and rollback windows.

**CMK drill.** Inventory the consuming identity, key version, expiry and recovery dependencies. For PostgreSQL Flexible Server verify key metadata access, wrap and unwrap operations, trusted-service networking and the recovery region configuration. Confirm the server returns to Ready and run a synthetic read/write and isolated restore. For Azure Storage with automatic version tracking, allow at least 24 hours for discovery and verify adoption before retiring an old version. Retain versions needed for restore. Apply each service’s own timing rules.

**Secret drill.** A key rotation policy does not rotate a database password. When the target supports two credentials, rotate the inactive one, publish a new secret version, refresh a canary pool and open fresh connections. Check authentication errors and latency before draining old pools. Retire the previous credential only after adoption. With a single credential, coordinate target and client updates under a tested maintenance plan. Changing a vault version alone cannot reverse a password change in the database.

## 7. Terraform architecture and secure state

Separate `identity`, `rbac`, `key_vault`, `secret_metadata`, `diagnostics`, and `policy` modules. Limit module outputs: do not export secret values. Pin AzureRM versions and the dependency lockfile; test provider changes in a sandbox. Use Azure Blob remote state with Entra/OIDC authentication, encryption, network restrictions, versioning, and locking; protect saved plans and CI logs as sensitive artifacts.

Avoid circular dependencies between Terraform's state backend and the vault/identity it needs to initialize. Bootstrap the state and foundational identity in a separate, controlled stack.

## 8. Executable lab layout

~~~text
labs/chapter-043/
  versions.tf, variables.tf, main.tf, outputs.tf
  environments/dev.tfvars, environments/prod.tfvars
  examples/azurerm-identity-keyvault.tf.example
  examples/azure-security-preflight.sh.example
  security-policy.json
  fixtures/security-safe.json, security-unsafe.json
  fixtures/plan-safe.json, plan-destructive.json
  security_gate.py, test_security_gate.py, run-preflight.sh
  runbook.md, acceptance.md, .gitignore
~~~

## 9. Lab A — Offline Terraform security contracts

Start a fresh Bash session at the repository root with private local storage, a clean Terraform environment and no cloud credentials. All IDs are fictional. The offline root requires Terraform 1.8.0 or later within the configured version range. Use 1.12.2 to reproduce the reference run. Terraform 1.7.5 omits `complete` and `applyable` from this plan. The gate requires both flags and compares planned contract values with the reviewed inputs.

~~~bash
set -euo pipefail
umask 077
lab="$PWD/infrastructure-as-code/labs/chapter-043"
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
python3 "$lab/security_gate.py" --initial-dev dev-plan.json
terraform show dev.tfplan
~~~

Review all four local creations, their attributes and outputs. Stop if the provider, inputs or operations are unexpected.

~~~bash
printf '%s\n' terraform_data.{audit,identity,rbac,vault}_contract > expected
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

The wrapper independently rejects unsafe metadata and a replacement, runs Python tests and verifies a fresh local dev plan. Use --policy-only to skip Terraform explicitly. The synthetic positive fixture permits an RBAC contract update and three no-ops. Change just the repository in a private copy of the safe manifest and expect exit 1 when paired with the safe plan. Exit 2 indicates unreadable input or bad invocation.

The Python checks pin the teaching policy and exact input set. Protect the code and fixtures together. The dev gate checks inputs, addresses, provider and actions. Review actual attributes separately. Synthetic claims cannot demonstrate live Azure compliance, effective access or recovery.

The manifest represents one workload read role on one fictional application vault. It checks the principal, scope, retention, public access and exact subject. It rejects unexpected fields but cannot detect credentials hidden inside ordinary strings. The four local contracts model declarations only. Never supply real credentials or use this checker to authorize AzureRM changes.

## 11. Lab C — Azure plan-only integration

The isolated sample uses AzureRM 4.50.0 with OIDC and pre-registered providers. Supply a globally unique vault name of 3–24 characters. The provider settings disable automatic recovery and purge on vault destruction for this exercise. Investigate any soft-deleted name collision before proceeding. The example declares a resource group, user-assigned identity and vault. It omits identity attachment, role grants, private connectivity, diagnostics and rotation.

The optional interactive helper requires EXPECTED_AZURE_TENANT_ID, EXPECTED_AZURE_SUBSCRIPTION_ID and EXPECTED_AZURE_USER_OBJECT_ID from independent approval records. Run it in Bash in a public-cloud user session with access to the Microsoft Graph signed-in user lookup. It checks only that CLI context. For the CI plan verify the runner client ID, tenant and federated credential separately as in Chapter 041.

1. Obtain an approved sandbox tenant/subscription and budget.
2. Verify `az account show` identity, tenant and subscription; record the exact service principal or managed identity.
3. Inspect `examples/azurerm-identity-keyvault.tf.example` and its required permissions. Review Key Vault RBAC, purge protection, public access and diagnostics.
4. Copy the example into a separate approved root and configure a secure backend. Use the approved federated CI identity; never paste credentials into the example.
5. Run `terraform init`, `terraform validate` and `terraform plan` only. Have Security review role assignment scope, principal trust and potential state contents before approval.
6. Record live checks as pending. On a separately authorized, provisioned sandbox test private DNS, scoped synthetic secret access, audit delivery and rotation. A plan cannot perform these checks.
7. Do not `apply` without change authorization, operational owner, rollback and data-recovery evidence.

## 12. SRE/DBRE production scenarios

| System | Failure mode | Signal | Recovery strategy |
|---|---|---|---|
| Azure Database for PostgreSQL | identity loses CMK access | encryption/key errors, database unavailable | restore approved key access, verify queries |
| Azure SQL | key version disabled or vault inaccessible | service errors and failed failover | restore key and network access |
| AKS | workload identity subject mismatch | token exchange 401/403 | correct issuer/audience/subject and service account |
| Storage | identity loses data-plane role | 403, Terraform backend unavailable | restore scoped RBAC and blob connectivity |
| Key Vault | private DNS link missing | resolution failure, 403/timeouts | repair DNS and network policy |
| CI deployment | federated credential trust drift | `AADSTS` token errors | validate exact trust and environment |
| Application | secret rotation breaks connection pool | authentication failures | verify previous credential validity before rollback |
| DR | secondary region cannot unwrap CMK | restore/failover blocked | validate key access and replication design |

## 13. Troubleshooting

| Symptom | Diagnostic | Unsafe shortcut |
|---|---|---|
| `AuthorizationFailed` | RBAC role, principal and scope | subscription-wide Contributor |
| `AADSTS70021` or token exchange failure | federated credential issuer/subject/audience | static CI client secret |
| Key Vault 403 | data-plane RBAC and vault network settings | opening public access |
| Secret version not visible | permissions, enabled status, expiry and requested version | exporting secret to logs |
| CMK service outage | key state, key URI, grants/RBAC, vault connectivity | disabling encryption |
| Terraform backend 403 | blob data role, Entra auth and private DNS | storage account keys |
| Role change seems ignored | token caching and propagation | escalating to Owner |
| Terraform replacement | plan actions and immutable attributes | blind apply |

## 14. Production runbooks

**Pre-change:** verify tenant/subscription, exact CI subject, role scope, Key Vault network and purge protection, key rotation policy, state backend and audit → run tests and plan → obtain security/DBRE approvals → deploy with controlled lock → validate the intended operation without exposing key material.

**Credential exposure:** revoke/rotate affected credential, invalidate sessions where possible, inspect sign-in and Activity Logs, assess blast radius, rotate dependent secrets, document incident. Never publish compromised values in tickets.

**Key disabled / deleted:** declare high-severity incident, freeze key operations, inspect key versions, soft-delete state, purge protection and service dependencies; restore authorized access or recover soft-deleted key under dual control, then validate database read/write and backups.

**OIDC federation outage:** compare token claims to Entra federated credential, verify branch/environment protection, update narrowly scoped trust, retry; do not create long-lived credentials as a workaround.

**Rotation failure:** stop rollout, identify current/previous approved secret version, coordinate application credential refresh and DB connection pool restart, verify authentication, schedule root-cause fix.

**Terraform state leak:** isolate state storage and CI artifacts, audit access, rotate exposed secrets, restore least-privilege backend controls; state encryption alone does not negate an exposure.

## 15. 100-point acceptance

| Domain | Points |
|---|---:|
| Entra identity and OIDC trust architecture | 20 |
| RBAC least privilege and Azure Policy | 20 |
| Key Vault keys, secrets and network security | 20 |
| Terraform and Python positive/negative tests | 15 |
| Rotation, CMK recovery and DBRE incident drills | 15 |
| Monitoring, audit and operational approval | 10 |

Pass >=85/100 with **zero critical failures**. Critical failures include wildcard production federation, static CI credentials, unreviewed privileged role assignment, public vault, purge-protection gap, secret leakage, destructive plan or untested database key recovery. Attach sanitized CI run, Azure role assignment export, vault diagnostics, approved change, rotation evidence and recovery measurements.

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

Review: Why does `sensitive = true` not remove secrets from state? How do managed identities differ from service principals? How does Key Vault data-plane RBAC differ from ARM permissions? Why is purge protection operationally significant? What can break when a database CMK is disabled?

> **Operational check.** No administrator can override enabled purge protection. Check the retention deadline before planning a recovery that depends on reusing the vault name. [Key Vault recovery and purge protection](https://learn.microsoft.com/en-us/azure/key-vault/general/key-vault-recovery).

## Official references

- [Vault recovery](https://learn.microsoft.com/en-us/azure/key-vault/general/soft-delete-overview)
- [Vault RBAC](https://learn.microsoft.com/en-us/azure/key-vault/general/rbac-guide)
- [Private Link](https://learn.microsoft.com/en-us/azure/key-vault/general/private-link-service)
- [Vault logging](https://learn.microsoft.com/en-us/azure/key-vault/general/logging)
- [Key rotation](https://learn.microsoft.com/en-us/azure/key-vault/keys/how-to-configure-key-rotation)
- [Two-credential rotation](https://learn.microsoft.com/en-us/azure/key-vault/secrets/tutorial-rotation-dual)
- [PostgreSQL encryption](https://learn.microsoft.com/en-us/azure/postgresql/security/security-data-encryption)
- [Storage encryption](https://learn.microsoft.com/en-us/azure/storage/common/customer-managed-keys-overview)
- [Role definitions](https://learn.microsoft.com/en-us/azure/role-based-access-control/role-definitions)
- [Vault networking](https://learn.microsoft.com/en-us/azure/key-vault/general/network-security)
- [Managed identities](https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/overview)
- [Workload federation](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation)
- [GitHub OIDC](https://docs.github.com/en/actions/reference/security/oidc)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Azure backend](https://developer.hashicorp.com/terraform/language/backend/azurerm)
- [AzureRM 4.50.0 vault](https://registry.terraform.io/providers/hashicorp/azurerm/4.50.0/docs/resources/key_vault)
- [AzureRM 4.50.0 secret](https://registry.terraform.io/providers/hashicorp/azurerm/4.50.0/docs/resources/key_vault_secret)

[← 042](042-azure-virtual-networks-subnets-nsgs-routing-private-connectivity-terraform.md) · [Part 09](../README.md#part-09) · [Contents](../README.md) · [Lab 043](../labs/chapter-043/) · [044 →](044-azure-compute-aks-application-infrastructure-terraform.md)
