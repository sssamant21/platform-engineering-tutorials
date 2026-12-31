# Chapter 068 — Azure Bicep Foundations, ARM Templates, Modules and Deployment Operations

[← 067](067-aws-cloudformation-advanced-templates-nested-stacks-stacksets-enterprise-operations.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 068](../labs/chapter-068/) · [069 →](069-azure-bicep-advanced-modules-deployment-stacks-governance-multi-subscription-operations.md)

**Part 14 — CloudFormation and Bicep · Chapter 068/120 · Enterprise SRE/DBRE**

## Outcomes and prerequisites

Follow a storage deployment from Bicep source to the Azure Resource Manager (ARM) JSON that Azure would receive. Read the resource dependencies, explain why a valid template can fail security review and decide when to stop an Azure rollout.

Use Bash, Python 3.12 and standalone Bicep CLI 0.50.24 for the full lab. The Python checks use the standard library. No Azure subscription, Azure CLI or credentials are needed for compilation. Install the compiler in advance. The lab never deploys the example.

## 1. Architecture and deployment trust boundaries

Bicep is a declarative language. Its compiler translates source and local modules into an ARM template. A separate deployment request supplies a target scope, inputs and identity. ARM resolves expressions and coordinates resource providers. Azure holds the resource state and deployment history. There is no local Bicep state file.

| Stage | What you can establish | What still needs verification |
|---|---|---|
| Local lint and build | Syntax, known types and generated deployment graph | Cloud permissions, policy, names and quotas |
| Compiled template review | Intended settings, outputs, dependencies and literal scope overrides | Actual resolved resources and network routes |
| Azure what-if | Predicted changes at the selected scope | Unsupported or unresolved changes and service impact |
| Deployment operations | Which provider actions succeeded or failed | Data access, application health and restore readiness |

Bicep supports resource group, subscription, management group and tenant scopes. This exercise targets a resource group. The target subscription and group come from the deployment request. A module can deliberately select a different scope, so review every nested deployment. The example inherits its parent's scope.

Use Microsoft Entra workload identity federation or an appropriate managed identity to avoid long-lived deployment secrets. Azure role-based access control (RBAC) governs permitted operations. Control-plane rights to configure a storage account do not establish permission to read its blobs. Review data roles separately. Azure Policy can deny a request even when RBAC permits it. Resource locks affect control-plane operations and cannot protect against every data-plane deletion.

## 2. Bicep language and the storage module

### Trace an input

Open [main.bicep](../labs/chapter-068/main.bicep), [the parameter file](../labs/chapter-068/parameters/lab.bicepparam) and [the storage module](../labs/chapter-068/modules/storage.bicep) together.

1. `targetScope` declares the deployment level. The parameter file uses `using '../main.bicep'` to bind its values to the entry point.
2. `@allowed` permits lab and dev. The submitted exercise uses lab. The environment is passed into the module and recorded as a tag.
3. The storage location defaults to `resourceGroup().location`. Azure evaluates this expression at deployment. It can be overridden in a separately reviewed deployment.
4. The account name must be globally unique and contain 3–24 lowercase letters or digits. The length decorators check length. The local review checks the exercise value and character set. No offline check reserves the name or confirms availability.
5. The root module reads `storage.outputs.storageResourceId`. The module returns a resource ID. No key or signed URL is required.

A Bicep symbolic name such as `storage` is local to its file. The actual resource name is supplied separately. The module compiles to a nested `Microsoft.Resources/deployments` resource. Its deployment name incorporates `uniqueString(deployment().name)`. Use distinct root deployment names for concurrent releases in a shared scope. Reusing the same input yields the same derived name. Distinct deployment names still cannot make competing writes to one storage account safe.

### Trace the graph

| Symbol in the module | Azure resource | Ordering |
|---|---|---|
| `storage` | StorageV2 account using Standard_LRS | Receives the account name and location |
| `blobService` | Blob service named default | Its parent is the storage account |
| `privateContainer` | Container named private | Its parent is the blob service |

The `parent` references create implicit dependencies. Inspect the generated `dependsOn` entries before adding explicit ones. An `existing` declaration references a resource without provisioning it. Conditions and loops can change which resources are deployed. Review the effective scope and count for every branch. Pin external module versions and review their origin before restoring them.

Use `@secure()` for sensitive string or object parameters when necessary. Keep secrets out of names, tags, ordinary outputs and diagnostic logs. Use a reviewed Key Vault or managed identity integration for real workloads.

### Interpret the storage settings

| Setting | Meaning and limit |
|---|---|
| `supportsHttpsTrafficOnly: true` and `TLS1_2` | Require secure transport and set the minimum TLS version |
| `allowBlobPublicAccess: false` and container access `None` | Disable anonymous blob access at both levels |
| `publicNetworkAccess: 'Disabled'` | Disable access through the public network endpoint. The module creates no private endpoint or private DNS configuration |
| `allowSharedKeyAccess: false` | Disallow Shared Key authorization. Check client compatibility and grant the required identity-based data permissions |
| Blob delete retention of seven days | Illustrates blob soft delete. Container recovery and storage account recovery require separate planning |

**Connectivity exercise.** An application has a blob data role but cannot read through the public endpoint. First verify an approved private endpoint for the Blob service, DNS resolution from the application network and routing. Then check the identity and data role. The container's name does not provide connectivity. This example deliberately omits a working client network.

## 3. What-if, deployment modes and recovery

The comparison preserves parameter descriptions and resource metadata. It ignores only a recognized Bicep compiler stamp at the root and inside the single nested template. A compiler upgrade therefore requires a fresh baseline review. Verify the deployment identity and private endpoint DNS separately before testing storage access.

Incremental mode normally leaves resources omitted from a resource-group template in place. A resource included in the template is reapplied as a whole. Omitting a previously configured property can reset it to its default. The compiled module uses incremental mode. The outer deployment request must also be reviewed independently.

Complete mode can delete omitted resources at resource-group scope. Microsoft recommends deployment stacks for managed deletion scenarios. This exercise performs no deletion. A failed operation can leave partial state. Inspect both the root and module deployment histories before retrying. Redeploying a previous template cannot restore lost application data.

The Azure what-if operation contacts Azure. It requires appropriate access to the target scope. Validation level affects what is checked. A template-only result cannot demonstrate deployment authorization. Treat unresolved expressions and expansion limits as review items. The local compiler never executes what-if.

## 4. Lab A — Compile and inspect ARM

Install the [standalone Bicep CLI release](https://github.com/Azure/bicep/releases/tag/v0.50.24) using a trusted distribution for your platform. Verify the release checksum. A Bicep executable managed privately by Azure CLI may be unavailable on your shell path. Start at the repository root.

~~~bash
cd infrastructure-as-code/labs/chapter-068
python3 --version
bicep --version
bash run-preflight.sh
~~~

The full command requires the reviewed compiler version. It runs the governance tests, lints the entry point and module, builds the template and parameter JSON with `--no-restore`, and checks the results in a private temporary directory. It also builds a deliberately altered copy and requires its rejection. Temporary build files are removed on exit.

For a manual inspection of the public demo, stay in the lab directory and run the following block.

~~~bash
(
  set -euo pipefail
  umask 077
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  bicep build main.bicep --no-restore --outfile "$work/main.json"
  bicep build-params parameters/lab.bicepparam --no-restore --outfile "$work/params.json"
  python3 arm_review.py "$work/main.json" "$work/params.json"
  python3 - "$work/main.json" <<'PYTHON'
import json
import sys
from pathlib import Path
root = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
module = root["resources"][0]
print(module["type"], module["properties"]["mode"])
for resource in module["properties"]["template"]["resources"]:
    print(resource["type"], resource.get("dependsOn", []))
PYTHON
)
~~~

Expect a nested incremental deployment containing the account, service and container. Compare the expressions with the [reviewed ARM fixture](../labs/chapter-068/fixtures/reviewed-arm.json). This fixture combines a normalized template and parameter document for testing. It is not an Azure deployment payload.

## 5. Lab B — Negative governance testing

~~~bash
bash run-preflight.sh --policy-only
~~~

This shorter path runs Python tests, including static ARM fixture checks and mocked diagnostics. Native compiler validation remains pending for this path.

- [The source gate](../labs/chapter-068/bicep_gate.py) checks three reviewed source digests, the exact local policy and typed declarations. Lab aliases are synthetic. Approval flags cannot authenticate a reviewer, validate RBAC or prove a backup exists.
- [The ARM review](../labs/chapter-068/arm_review.py) compares the compiled structure and inputs with a reviewed baseline, excluding recognized compiler stamps. It also checks key storage properties and dependency edges. It is specific to this compiler and example.
- [The negative build](../labs/chapter-068/check_negative.py) enables public network access while keeping the expected setting in a comment. The source remains compilable. The compiled resource contains the enabled value, which must fail review.

A changed source digest or compiler output calls for a separate review of the diff. Do not regenerate the expected values automatically in the same approval step. Protect the test code and fixtures with independent review.

## 6. Lab C — Decide whether a deployment can proceed

This is a tabletop exercise. Assume an existing application writes to the storage account using account keys from a public network. A hypothetical preview reports these changes.

| Preview | Decision |
|---|---|
| Modify publicNetworkAccess from Enabled to Disabled | Hold until the application can use private connectivity |
| Modify allowSharedKeyAccess from true to false | Hold until every writer has migrated to a supported identity and passed a data-plane test |
| Create the private container | Check the exact resource ID, parent and expected permissions |
| Ignore an expected nested resource | Investigate whether the resource is outside scope or preview expansion was incomplete |
| Delete an unrelated database | Stop. Recheck scope, mode, inputs and the origin of the preview |

The security settings can be desirable and still interrupt writes. **Hold this rollout.** Verify the network and client migration first. Obtain a fresh preview for the revised release. Record the tenant, subscription, group, identity, artifact digests, change ticket, recovery point, owner and stop thresholds. Preserve deployment operation IDs and verify real reads and writes before declaring success.

The optional [Azure CLI diagnostics](../labs/chapter-068/examples/readonly-azure-diagnostics.sh.example) require an approved existing account. Supply independently reviewed `REVIEW_TENANT`, `REVIEW_SUBSCRIPTION`, `REVIEW_PRINCIPAL` and `REVIEW_GROUP` values. The principal check compares the CLI's displayed user name. It cannot establish effective permissions. The script checks the account and exact group ID before listing deployment names and states. Its tests use a local stub. No real account query or what-if is part of the lab.

## 7. Production SRE/DBRE incident scenarios

| Incident | Signal | Containment / recovery |
|---|---|---|
| Wrong subscription | account mismatch | stop, verify `az account show` |
| Wrong resource group | scope mismatch | block, reconcile target |
| Unapproved complete mode | delete preview | abort and re-plan |
| Storage public access | policy violation | deny and correct |
| TLS weakened | security finding | block deployment |
| Key Vault secret exposed | pipeline log | revoke and rotate |
| Entra identity expired | token failure | review federated credential |
| RBAC denied | AuthorizationFailed | least-privilege role review |
| Policy deny | RequestDisallowedByPolicy | remediate resource configuration |
| Resource lock conflict | ScopeLocked | review owner and approval |
| What-if unresolved | uncertain preview | isolate and test in sandbox |
| Module version drift | checksum mismatch | pin trusted artifact |
| Cross-scope module | unexpected subscription | reject and audit |
| Storage account name collision | conflict | check global availability and review the new name |
| Azure SQL replacement | database outage risk | DBRE backup/PITR gate |
| PostgreSQL Flexible Server change | failover risk | replica and connection checks |
| AKS upgrade conflict | node drain failure | PDB and capacity review |
| Cosmos DB throughput change | throttling | capacity/SLO gate |
| Azure Monitor missing | blind deployment | block acceptance |
| Resource provider throttling | 429 responses | bounded retry/backoff |
| Regional quota exhausted | allocation failure | request quota or resize |
| Deployment failed midway | partial resources | inspect operations and reconcile |
| Backup restore failed | RPO/RTO violation | block stateful changes |
| Orphaned resources | cost drift | tag, owner and cleanup review |

## 8. Runbooks

**R1 Preflight** — verify tenant, subscription, resource group, caller, module pins, policy, locks, quota and approval.

**R2 What-if review** — inspect resource additions, updates and deletes, unresolved expressions and secure parameter handling.

**R3 RBAC failure** — inspect role assignment, scope, identity and token. Avoid broad Owner grants.

**R4 Policy/lock** — identify policy assignment or lock owner and obtain reviewed exception if justified.

**R5 Partial deployment** — inspect deployment operations, resource status and dependency graph. Preserve evidence before retry.

**R6 DBRE stateful change** — validate backup/PITR, replica health, connection budgets, SLO and restore drill.

**R7 Secret incident** — revoke/rotate credentials, restrict artifacts, inspect managed identity and Key Vault access.

**R8 Drift** — compare deployed configuration with Git/Bicep and reconcile via reviewed what-if.

**R9 FinOps** — inspect unused disks, storage lifecycle, tags and SKU capacity before cleanup.

**R10 Post-change** — verify Activity Log, Azure Monitor, backup, security posture and handover.

## 9. 100-point acceptance

| Domain | Max |
|---|---:|
| ARM/Bicep architecture and language contracts | 20 |
| Modules, scopes and dependencies | 20 |
| What-if, deployment lifecycle and rollback | 15 |
| RBAC, secrets, Azure Policy and security | 15 |
| Automated tests and negative fixtures | 15 |
| SRE/DBRE incidents, runbooks and handover | 15 |
| **Total** | **100** |

Pass with at least 85 points and zero critical findings. Wrong scope, unauthorized deletion, exposed secrets, public data exposure, unapproved database changes and missing recovery evidence block acceptance. Attach local build results, Azure what-if evidence, RBAC review, restore evidence and reviewer signatures to the [assessment](../labs/chapter-068/acceptance.md).

> **Operational check.** Concurrent deployments using the same static module deployment name at the same scope can interfere with output retrieval. Use unique names. [Modules and concurrent deployments](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/modules).

## Official Microsoft references

- [Bicep overview](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/overview)
- [Modules and concurrent deployments](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/modules)
- [Child resources](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/child-resource-name-type)
- [Dependencies](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/resource-dependencies)
- [Parameter files](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/parameter-files)
- [Bicep CLI commands](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/bicep-cli)
- [Bicep installation](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/install)
- [What-if behavior and permissions](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Deployment modes](https://learn.microsoft.com/en-us/azure/azure-resource-manager/templates/deployment-modes)
- [Deployment history](https://learn.microsoft.com/en-us/azure/azure-resource-manager/templates/deployment-history)
- [Resource locks](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/lock-resources)
- [Naming rules](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/resource-name-rules)
- [Storage account schema](https://learn.microsoft.com/en-us/azure/templates/microsoft.storage/2023-05-01/storageaccounts)
- [Blob service schema](https://learn.microsoft.com/en-us/azure/templates/microsoft.storage/2023-05-01/storageaccounts/blobservices)
- [Container schema](https://learn.microsoft.com/en-us/azure/templates/microsoft.storage/2023-05-01/storageaccounts/blobservices/containers)
- [Storage private endpoints](https://learn.microsoft.com/en-us/azure/storage/common/storage-private-endpoints)
- [Anonymous blob access](https://learn.microsoft.com/en-us/azure/storage/blobs/anonymous-read-access-prevent)
- [Shared Key authorization](https://learn.microsoft.com/en-us/azure/storage/common/shared-key-authorization-prevent)
- [Blob soft delete](https://learn.microsoft.com/en-us/azure/storage/blobs/soft-delete-blob-overview)
- [Container soft delete](https://learn.microsoft.com/en-us/azure/storage/blobs/soft-delete-container-overview)
- [Azure role definitions](https://learn.microsoft.com/en-us/azure/role-based-access-control/role-definitions)
- [Secrets in Bicep](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/scenarios-secrets)
- [Rollback on error](https://learn.microsoft.com/en-us/azure/azure-resource-manager/templates/rollback-on-error)

[← 067](067-aws-cloudformation-advanced-templates-nested-stacks-stacksets-enterprise-operations.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 068](../labs/chapter-068/) · [069 →](069-azure-bicep-advanced-modules-deployment-stacks-governance-multi-subscription-operations.md)
