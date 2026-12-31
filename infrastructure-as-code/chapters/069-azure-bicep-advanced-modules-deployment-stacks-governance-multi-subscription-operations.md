# Chapter 069 — Azure Bicep Advanced Modules, Deployment Stacks, Governance and Multi-Subscription Operations

[← 068](068-azure-bicep-foundations-arm-templates-modules-deployment-operations.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 069](../labs/chapter-069/) · [070 →](070-cloudformation-bicep-enterprise-multi-cloud-automation-reliability-capstone.md)

**Part 14 — CloudFormation and Bicep · Chapter 069/120 · SRE/DevOps/DBRE**

## Objectives and prerequisites

A platform team plans to release one storage module to two subscriptions. The first deployment succeeds, but its application cannot read a blob. Should the team continue? By the end of this chapter you will be able to trace the compiled scope, evaluate a deployment stack's removal policy and use health evidence to decide whether to promote a release.

Start with Chapter 068. Use Bash, Python 3.12 and the standalone [Bicep CLI 0.50.24](https://github.com/Azure/bicep/releases/tag/v0.50.24). Install and verify the compiler before starting. The local lab requires no Azure account or credentials. It uses synthetic records and never submits a deployment.

## 1. Enterprise architecture

| Boundary | Decision | Evidence |
|---|---|---|
| Build | Which module is authorized? | Reviewed revision, provenance, compiler and artifact digests |
| Identity | Who can act and where? | Tenant, workload identity, subscription, effective Azure RBAC and inherited policy |
| Deployment | Which resources will change? | Root scope, module target, parameters and preview |
| Stack lifecycle | Which resources leave management? | Current inventory, detach or delete settings, deny assignments and exclusions |
| Promotion | Can the next subscription proceed? | Deployment operations, client health, recovery evidence and approval |

Use Microsoft Entra workload identity federation or an appropriately scoped managed identity. Check management-group policy, locks, quotas and any time-limited privileged access before each wave. Restrict who can alter the workflow and module sources. Avoid broad Owner assignments.

A subscription deployment and a subscription deployment stack are different operations. The Bicep file defines the desired resources. A stack additionally tracks managed resources and applies lifecycle settings supplied through the stack interface. Compiling this file alone creates neither a deployment nor a stack.

## 2. Advanced module architecture

### Follow the scope through the build

1. [main.bicep](../labs/chapter-069/main.bicep) declares subscription scope. The calling workflow selects a subscription. No subscription alias in the fixture can select a live Azure account.
2. `targetRg` references an existing resource group by name in that subscription. The declaration does not create the group, verify its existence locally or grant permissions.
3. The storage module sets `scope: targetRg`. In compiled ARM JSON, look for a nested `Microsoft.Resources/deployments` resource whose `resourceGroup` expression uses the approved group parameter. Any explicit subscription override is outside this exercise.
4. [private-storage.bicep](../labs/chapter-069/modules/private-storage.bicep) declares resource-group scope. Its typed inputs select the environment, region and storage name. It returns a resource ID without exposing account keys.
5. The parent reads the module output through its symbolic name. Bicep infers dependencies from references. Use explicit dependencies only when the ordering cannot be expressed through a reference.

The subscription deployment record needs a location. A deployment name reused at that scope must keep its original deployment location. The storage region is a separate input in this exercise. Do not infer the storage region from the deployment record or resource group location.

The nested deployment name incorporates `uniqueString(deployment().name)`. Assign distinct root names to concurrent runs in a shared scope. Reusing the same root name gives the same derived name. Even distinct deployment records can race if they write the same resource.

### Reuse and security

This release uses a local module. For a registry module or template spec, review the publisher, version and artifact provenance. Keep the approved reference and content digest with the release. Refresh cached dependencies under controlled conditions before an offline build. Review secure parameters end to end and keep secrets out of tags, logs and ordinary outputs.

The module requires HTTPS and TLS 1.2 or later, disables anonymous blob access, disables Shared Key authorization and disables public network access. It creates no private endpoint, DNS zone, role assignment or backup. A client needs an approved network path and suitable data permissions. Verify that clients support the intended authentication method before removing key-based access. Control-plane deployment success alone cannot establish any of these conditions.

## 3. Deployment stacks and resource removal

Compare the compiled resource group expression and the canary and wave parameter files separately. The subscription comes from the deployment context. A valid template can still run in the wrong subscription. Bind each approved operation to its tenant, subscription, resource group and parameter set before promotion.

Compare the current managed resource IDs against the proposed template. A managed resource removed from the template can become unmanaged during a stack update. The action selected for stack deletion also matters. Review the effective settings for the specific operation.

| Action on unmanage | Managed resources leaving the stack | Managed resource groups leaving the stack |
|---|---|---|
| `detachAll` | Retain and stop managing | Retain and stop managing |
| `deleteResources` | Request deletion | Detach |
| `deleteAll` | Request deletion | Request deletion |

**Worked decision.** Last week the stack managed a storage account. This week the module is omitted. With `detachAll`, the account remains and needs an owner for cost, security, monitoring and backups. With `deleteResources`, the account itself is a deletion candidate even if the group remains. A check that only forbids `deleteAll` misses that risk. The local policy allows only `detachAll`.

In this example the group is referenced as existing. It is not created as a managed group by this template. In a design that manages the group itself, deleting it can also remove resources inside it. Inventory the contents and check ownership before planning any deletion. For stateful assets, require an independent backup, an isolated restore test, an acceptable recovery point and a cutover owner.

### Deny assignments, locks and access

The synthetic plan declares `denyDelete`. Stack deny settings can leave access unchanged, deny deletion, or deny writes and deletion. Review excluded principals, excluded actions and application to child scopes. Broad child restrictions can prevent necessary child resource creation. Verify the permissions needed to manage deny settings separately. Azure resource locks are another control-plane mechanism. Neither a lock nor a stack deny assignment establishes recoverability of deleted data.

### Choose the appropriate preview

| Preview | What to inspect |
|---|---|
| Ordinary subscription deployment what-if | Predicted resource changes, target IDs and unresolved expressions |
| Deployment stack what-if | Stack changes plus predicted detachments and deletions under the selected lifecycle settings |

Stack what-if creates a named `Microsoft.Resources/deploymentStacksWhatIfResults` resource. The result has its own lifetime. Verify its `properties.deploymentStackResourceId` against the intended stack. A similar name does not prove a match. Record the result ID, review time, target inventory and release inputs. Regenerate the preview after material changes. Creating that result is outside the read-only diagnostics and the offline lab.

## 4. Multi-subscription governance

The workflow runs the same compiled template once per approved subscription. Each invocation targets one existing resource group. The two subscription values below are offline aliases, and both targets use the lab environment.

| Stage | Subscription alias | Resource group | Storage region | Candidate account |
|---|---|---|---|---|
| Canary | offline-sandbox | rg-ch069-lab | eastus | ch069labstorage001 |
| Wave | offline-wave | rg-ch069-wave | westus2 | ch069wavestorage002 |

The [reviewed plan](../labs/chapter-069/fixtures/safe.json) permits one target at a time. Compare the [canary parameters](../labs/chapter-069/parameters/lab.bicepparam) with the [wave parameters](../labs/chapter-069/parameters/wave.bicepparam). They specify group, region, environment and candidate account name. They do not switch subscriptions. Global storage name availability needs a separate Azure check.

For each real target, bind the release to exact tenant and subscription IDs, group ID, identity, stack ID, module digest, parameters and preview. Require health measurements for an agreed observation window and a separate approval before promotion. Missing telemetry stops the release. Preserve the first operation's evidence even if a later repair succeeds.

## 5. Executable labs

### Lab A — Native build and policy checks

From the repository root, run the following commands.

~~~bash
cd infrastructure-as-code/labs/chapter-069
python3 --version
bicep --version
bash run-preflight.sh
~~~

The full preflight checks the declarations and two-target plan, runs the failure exercises and unit tests, lints both source files, builds the subscription template and compiles both parameter files. It uses `--no-restore` and private temporary files. A missing or unexpected compiler stops the full run.

[The ARM checker](../labs/chapter-069/arm_review.py) compares the normalized template with a reviewed fixture and checks the actual parameter values for each stage. [The negative build](../labs/chapter-069/check_negative.py) compiles a temporary module call redirected to a synthetic foreign subscription. The old scope appears only in a comment. Compilation succeeds, but the scope review must fail.

### Lab B — Inspect the generated deployment

Run this block from the lab directory. Verify the subscription schema, group expression and absence of a subscription override.

~~~bash
(
  set -euo pipefail
  umask 077
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  bicep build main.bicep --no-restore --outfile "$work/main.json"
  python3 - "$work/main.json" <<'PYTHON'
import json
import sys
from pathlib import Path
template = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
module, = template["resources"]
print(template["$schema"])
print(module["resourceGroup"])
print(module.get("subscriptionId", "inherited subscription"))
print(module["properties"]["mode"])
PYTHON
)
~~~

The nested deployment's incremental mode describes the module deployment. It does not set the stack's action on unmanage. The [source gate](../labs/chapter-069/deployment_gate.py) independently checks source digests, reviewed policy, explicit lifecycle choice and synthetic evidence. It cannot verify Azure permissions, the actual stack inventory or a human signature. Review legitimate source changes before updating baselines.

### Lab C — Failure injection and promotion

~~~bash
bash run-preflight.sh --policy-only
python3 review_rollout.py fixtures/complete.json
~~~

The shorter preflight runs the Python tests and simulated decisions without native compilation. The [rollout reviewer](../labs/chapter-069/review_rollout.py) checks an ordered list of synthetic records. It does not submit deployments or control the timing of a live pipeline.

| Record | Expected result | Operator action |
|---|---|---|
| [Complete](../labs/chapter-069/fixtures/complete.json) | Both targets pass in order | Retain evidence |
| [Failed health](../labs/chapter-069/fixtures/canary-failed.json) | Canary provisioned, health failed | Freeze promotion. Check connectivity, DNS and data access |
| [Partial release](../labs/chapter-069/fixtures/partial.json) | Canary healthy, wave provisioning failed | Isolate the failed target and inspect partial changes |

A policy hold returns 1. Malformed JSON, unreadable input or incorrect usage returns 2. The wrapper requires the expected holds. A later deployment after a failed canary is a separate governance incident. Preserve its operations and examine the promotion control.

### Lab D — Production design tabletop

For the failed wave, identify the first failed provider operation in root and nested deployment histories. Compare actual state with the last approved revision. Check for writes made after cutover, changes in network access and any resources detached from management. Decide between a forward repair and a reviewed rollback. Reapplying old Bicep cannot recover lost application data. Record recovery time and data loss against business objectives.

The optional [Azure CLI diagnostics](../labs/chapter-069/examples/readonly-azure-diagnostics.sh.example) require independently approved tenant, subscription, displayed principal and group values. The script checks the selected context and group before listing subscription deployment names and states. Its principal-name comparison is a preliminary check. Validate the effective identity and permissions independently. Local tests use a recording stub.

## 6. SRE/DBRE incident simulations

| Incident | Signal | Containment and recovery |
|---|---|---|
| Wrong tenant | identity mismatch | abort and revoke session |
| Wrong subscription | target matrix mismatch | stop and audit |
| Wrong management group | inherited policy surprise | block rollout |
| Cross-subscription scope | unapproved deployment | fail closed |
| Module artifact tampering | digest mismatch | quarantine |
| Module version drift | inconsistent environments | pin and rebuild |
| Secret output | sensitive CI log | revoke and rotate |
| Overprivileged identity | broad RBAC | revoke and scope |
| PIM elevation expired | authorization failure | review activation |
| Azure Policy deny | policy violation | remediate |
| Resource lock conflict | ScopeLocked | owner approval |
| Deployment-stack deletion | removal preview | stop, DBRE review |
| Detach vs delete confusion | orphan or loss risk | verify lifecycle |
| Managed resource group deletion | cascading resource risk | block |
| PostgreSQL Flexible Server change | replica lag | freeze rollout |
| Azure SQL data risk | PITR missing | stop, restore test |
| Cosmos DB throughput change | 429 increase | capacity review |
| AKS upgrade | PDB blocked | stage capacity |
| Redis cache change | connection spikes | replica/failover review |
| Storage account exposure | public access | policy deny |
| Key Vault deletion | soft-delete/purge risk | backup and recovery |
| Regional quota | provisioning failure | capacity plan |
| Partial deployment | failed target | stop later subscriptions |
| What-if unresolved | unknown changes | sandbox test |
| Drift after manual hotfix | unexpected diff | owner reconciliation |
| Missing Activity Log | audit gap | block acceptance |
| FinOps spike | retained/orphaned resource | ownership cleanup |

## 7. Enterprise runbooks

**R1 Target identity** — verify tenant, subscription, resource group, workload identity and RBAC.

**R2 Module supply chain** — verify registry source, version, digest, approvals and CI provenance.

**R3 Deployment-stack review** — inspect managed resource list, deny settings, deletion/detach policy and stateful ownership.

**R4 What-if** — inspect resource additions, changes, removals, unresolved expressions and cross-scope effects.

**R5 Partial multi-subscription rollout** — freeze new targets, record successes/failures, reconcile deployments and approve recovery.

**R6 DBRE stateful recovery** — verify PITR/backup, replication, SLO, RPO/RTO and restore before replacement.

**R7 Security incident** — revoke identity, rotate secrets, audit Activity Log and quarantine artifacts.

**R8 Drift** — compare source of truth with deployed state, review manual changes, reconcile safely.

**R9 FinOps** — inspect retained resources, tags, budgets, quotas and ownership.

**R10 Post-change** — verify Azure Monitor, deployments, backup, policy compliance and handover.

## 8. 100-point acceptance

| Domain | Points |
|---|---:|
| Advanced Bicep modules, scope and architecture | 20 |
| Deployment stacks and deletion safety | 20 |
| Multi-subscription governance and RBAC | 15 |
| What-if, drift, recovery and operations | 15 |
| Automated tests and negative cases | 15 |
| SRE/DBRE incidents, runbooks and handover | 15 |
| **Total** | **100** |

Pass with at least 85 points and no critical findings. Wrong targets, unauthorized deletion, exposed credentials, excessive privileges, unapproved stateful changes and missing recovery evidence block acceptance. Record the local results and independent Azure evidence in the [assessment](../labs/chapter-069/acceptance.md).

> **Operational check.** Referencing a resource with existing avoids redeploying it. Verify its identity and scope before reading properties. [Existing resources](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/existing-resource).

## Official Microsoft references

- [Deployment stacks and deny settings](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deployment-stacks)
- [Deployment stack what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deployment-stacks-what-if)
- [Subscription deployments](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-to-subscription)
- [Bicep modules](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/modules)
- [Existing resources](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/existing-resource)
- [Standard what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Bicep CLI commands](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/bicep-cli)
- [Private module registries](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/private-module-registry)
- [Resource locks](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/lock-resources)
- [Managing secrets](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/scenarios-secrets)
- [Stack CLI at subscription scope](https://learn.microsoft.com/en-us/cli/azure/stack/sub)
- [Storage private endpoints](https://learn.microsoft.com/en-us/azure/storage/common/storage-private-endpoints)
- [Shared Key authorization](https://learn.microsoft.com/en-us/azure/storage/common/shared-key-authorization-prevent)
- [Storage account schema](https://learn.microsoft.com/en-us/azure/templates/microsoft.storage/2023-05-01/storageaccounts)
- [Subscription deployment CLI](https://learn.microsoft.com/en-us/cli/azure/deployment/sub)
- [Bicep installation](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/install)

[← 068](068-azure-bicep-foundations-arm-templates-modules-deployment-operations.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 069](../labs/chapter-069/) · [070 →](070-cloudformation-bicep-enterprise-multi-cloud-automation-reliability-capstone.md)
