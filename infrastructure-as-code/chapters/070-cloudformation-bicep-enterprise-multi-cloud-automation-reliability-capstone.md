# Chapter 070 — CloudFormation and Bicep Enterprise Multi-Cloud Automation and Reliability Capstone

[← 069](069-azure-bicep-advanced-modules-deployment-stacks-governance-multi-subscription-operations.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 070](../labs/chapter-070/) · [071 →](071-pulumi-foundations-architecture-stacks-programming-languages.md)

**Part 14 — CloudFormation and Bicep · Chapter 070/120 · Final SRE/DBRE capstone**

## Learning outcomes

The AWS canary and second AWS target are healthy. Azure reports a failed nested deployment. Should you roll everything back? This capstone asks you to reconstruct the release, decide where to stop and show what evidence would justify recovery.

Apply Chapters 066–069 using Bash, Python 3.12, cfn-lint 1.64.0 and standalone Bicep CLI 0.50.24. The core workflow runs locally after tool installation. It never requests cloud credentials or deploys resources. All operation records, targets and service measurements are simulated.

## 1. Reference architecture

| Release decision | AWS | Azure |
|---|---|---|
| Confirm the target | Account, Region, stack and role | Tenant, subscription, group and identity |
| Verify the build | Parent and child schemas, parameter and output bindings | Compiled ARM scope, module, settings and parameter values |
| Review a live proposal | Root and child change sets, replacements and IAM | What-if, scope changes and stack removal policy |
| Investigate a failure | Stack events, logical and physical IDs, CloudTrail | Deployment operations, resource IDs and Activity Log |
| Accept service health | Application probes and CloudWatch | Application probes and Azure Monitor |

A single change ticket coordinates independent control planes. Neither provider rolls back the other provider's work. Assign one writer per resource and keep Terraform, OpenTofu, GitOps and provider-native automation from racing over the same configuration.

The lab uses a public SSM configuration value on AWS and a storage module on Azure. They illustrate different change mechanisms. They do not replicate data, establish a failover pair or implement a database service.

## 2. Governance and change contract

Start with the [reviewed lab declaration](../labs/chapter-070/fixtures/safe.json). It identifies the owner, ticket, initial targets, per-cloud controls, approvals and recovery requirements. The ordered plan expands this into three operations.

| Order | Stage | Synthetic target | Promotion requirement |
|---|---|---|---|
| 1 | AWS canary | offline-sandbox, us-east-1, chapter070-canary | Provisioning and first health window pass |
| 2 | AWS wave | offline-wave, us-east-1, chapter070-wave | Second target and health window pass |
| 3 | Azure | offline-sandbox tenant and subscription, rg-ch070-lab, eastus | Module deployment and service checks pass |

The plan allows one operation at a time. These aliases cannot select live accounts. In production use immutable identifiers, narrowly scoped identities and a protected workflow that withholds downstream credentials and jobs until each decision is recorded. Bind approvals to the release revision, artifact digests, target IDs and previews. Recheck the approved scope after any change.

### AWS review

Use the root stack to coordinate child updates. Trace nested change-set IDs and examine replacements, deletions, permissions and unresolved changes in every affected child. A preview cannot establish application readiness. Inspect resource drift in the relevant children separately.

The two AWS rows model independent stack releases. For a StackSet rollout, reconcile each intended account and Region with its operation result and stack instance. An overall success can include failures within tolerance. Service-managed StackSets do not support nested stacks. Use a reviewed flat template for that path. The supplied parent is for the nested exercise only.

### Azure review

Verify the tenant, subscription and existing resource group independently. The subscription-level Bicep entry point invokes a group-level module. An explicit subscription override would change the target. The local check denies that override.

For ordinary deployments, inspect what-if at the selected scope. For deployment stacks, also review the managed resource inventory, deny assignments and action on unmanage. Stack what-if creates a separate result resource. Verify its link to the intended stack. Creating a result is outside this offline workflow.

The lab allows only `detachAll` with a declared `denyDelete` setting. A detached resource stays in Azure and needs an owner. Both `deleteResources` and `deleteAll` can delete managed resources. The latter can also remove managed groups and their contents. A false `delete_all` flag alone cannot establish safety. The plan checks the explicit action as well.

## 3. Lab topology

Evaluate each five-minute health window independently. At 10,000 requests, ten errors meet the exercise limit of 0.1% and eleven exceed it. A p99 of 251 ms fails even with zero errors. Record the first failed stage and any later activity before deciding whether to resume.

| Component | What to inspect |
|---|---|
| [Parent](../labs/chapter-070/aws/parent-template.json) and [child](../labs/chapter-070/aws/child-template.json) | Environment forwarding, return values and lifecycle settings |
| [Bicep entry point](../labs/chapter-070/azure/main.bicep) and [module](../labs/chapter-070/azure/modules/private-storage.bicep) | Existing group scope, inherited subscription and storage controls |
| [Parameters](../labs/chapter-070/azure/parameters/lab.bicepparam) | Lab profile, resource group, storage region and candidate name |
| [Declaration gate](../labs/chapter-070/multicloud_gate.py) | Reviewed source digests, policy baseline and typed controls |
| [Rollout reviewer](../labs/chapter-070/review_rollout.py) | Stage sequence, identity, preview, provisioning and health |
| [Recovery calculator](../labs/chapter-070/recovery.py) | Data gap and service outage against independent targets |

## 4. Lab A — Reproduce the offline checks

Install the [reviewed Bicep CLI](https://github.com/Azure/bicep/releases/tag/v0.50.24) on your shell path. From the repository root, create a virtual environment and install the pinned linter. Package installation needs network access or a local wheel cache.

~~~bash
cd infrastructure-as-code/labs/chapter-070
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
bicep --version
bash run-preflight.sh
~~~

Expect one passing declaration and one denial, one passing rollout and three holds, a simulated recovery-time miss, passing unit tests, clean lint results, an approved ARM build and rejection of the modified build. The wrapper checks for the expected negative outcomes. A hold returns 1 from the individual reviewer. Invalid JSON, an unreadable input or incorrect usage returns 2. Unexpected results stop the wrapper.

For a faster Python-only check, run the following command from the same directory.

~~~bash
bash run-preflight.sh --policy-only
~~~

This shorter path leaves native template checks pending. The source digests normalize line endings. A legitimate edit still requires independent review of the baseline. Protect the validator and fixtures from unauthorized changes. Neither a hash nor a Boolean approval field authenticates a reviewer.

## 5. Lab B — Inspect both builds

### CloudFormation

The parent passes `Environment` to `NestedDemo`. The child creates an SSM string parameter in a real deployment. It exposes the environment and the parameter name. The parent reads both through `Fn::GetAtt`. Trace the logical IDs before changing an output name.

The parent uses a deliberately unusable `example.invalid` URL. The offline suite lints both local files separately and tests their interface. It cannot fetch the child from S3, inspect AWS permissions or call AWS ValidateTemplate. A live release needs an accessible immutable artifact. Both lifecycle policies explicitly select deletion for this disposable parameter. Review removal and replacement separately for stateful resources.

### Bicep and ARM

Use the same shell to inspect a fresh local build. The temporary files are removed when the subshell exits.

~~~bash
(
  set -euo pipefail
  umask 077
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  bicep build azure/main.bicep --no-restore --outfile "$work/main.json"
  bicep build-params azure/parameters/lab.bicepparam --no-restore --outfile "$work/params.json"
  python3 arm_review.py "$work/main.json" "$work/params.json" azure
)
~~~

The module sets HTTPS, TLS 1.2 minimum, disabled anonymous blob access, disabled Shared Key authorization and disabled public network access. It creates no private endpoint, private DNS or data role. Verify the actual client path and identity before accepting a real storage deployment. The candidate account name also needs a global availability check.

The [negative build](../labs/chapter-070/check_negative.py) redirects the module to an explicit foreign subscription in a temporary copy. It leaves the original scope text in a comment. The Bicep compiler accepts the syntax. The [ARM review](../labs/chapter-070/arm_review.py) rejects the changed target.

## 6. Lab C — Decide when to stop

Each simulated stage needs the expected target, operation ID, reviewed preview and successful provisioning. This exercise then requires exactly 300 seconds of telemetry, at least 1,000 requests, an error rate at or below 0.1% and p99 latency at or below 250 ms. These illustrative thresholds require service-owner review before real use.

For 10,000 requests the error limit is ten. Eleven errors produce 0.11%, so the canary fails even with a successful stack status. The reviewer uses integer comparison to avoid rounding a failure into a pass. Missing telemetry also blocks promotion.

| Fixture | Observation | Decision |
|---|---|---|
| [Complete](../labs/chapter-070/fixtures/complete.json) | Three matching operations, each with five errors in 10,000 requests and p99 of 180 ms | Pass the simulated release |
| [Unhealthy](../labs/chapter-070/fixtures/unhealthy.json) | Canary has eleven errors | Stop before the AWS wave |
| [Partial](../labs/chapter-070/fixtures/partial.json) | Both AWS targets pass, Azure fails | Preserve AWS state and isolate the Azure failure |
| [Continued](../labs/chapter-070/fixtures/continued.json) | AWS wave fails and Azure activity follows | Investigate the bypass of the stop decision as well as both failures |

The reviewer evaluates recorded evidence. Live orchestration must enforce ordering and prevent downstream work independently. The records are synthetic summaries, not native cloud API responses.

## 7. Lab D — Recover a partial release

1. Freeze promotion. Preserve the release ID, stack events, Azure root and module operations, preview identifiers and the first causal error.
2. Identify which resources changed in each cloud. Check which version clients are using and whether writes occurred after the attempted cutover.
3. Keep healthy AWS targets under observation. If versions are incompatible, restrict traffic under the incident plan and obtain approval for a targeted repair or rollback. Never automatically restore a database because the other cloud failed.
4. Validate the recovery point, reconcile acknowledged writes and test dependency health. Require DBRE approval before resuming writes. Record the recovery operation separately from the failed attempt.

### Worked recovery decision

The [recovery record](../labs/chapter-070/fixtures/recovery.json) assumes writes stop exactly at the outage start. All clocks are UTC. The last acknowledged write is at 14:00 and the consistent restored point is 13:56. The four-minute gap meets a five-minute recovery point objective (RPO). Service readiness at 14:34 means a 34-minute outage, missing the 30-minute recovery time objective (RTO) by four minutes.

**Keep the recovery finding open.** A successful restore alone cannot close it. Identify the delay, assign an owner and repeat the drill. The calculator assumes prior data reconciliation. A live assessment needs verified transaction watermarks, an isolated restore, service probes and reviewed business thresholds.

### Optional diagnostics

The [read-only example](../labs/chapter-070/examples/readonly-cloud-diagnostics.sh.example) requires independently approved AWS and Azure contexts. It checks the AWS caller and account against an expected caller ARN and a standard-partition stack ARN in us-east-1. It checks the Azure tenant, subscription, displayed principal and exact group ID before listing deployment states. The principal name cannot prove effective permissions. Local tests use recording stubs. Protect real account identifiers and logs.

## 8. Production incident simulations

| Scenario | Detection | Containment |
|---|---|---|
| Wrong AWS account | caller mismatch | abort and revoke session |
| Wrong Azure tenant | identity mismatch | stop deployment |
| Wrong region/subscription | target matrix mismatch | freeze and audit |
| AWS StackSet wrong OU | unexpected instance | quarantine target |
| CloudFormation child artifact missing | nested failure | restore pinned artifact |
| Cross-stack export conflict | update blocked | coordinate consumers |
| Azure module tampered | provenance failure | quarantine build |
| Azure deployment-stack resource or group deletion | destructive preview | block change |
| IAM escalation | permission diff | security review |
| Azure RBAC broad Owner | scope audit | revoke and re-scope |
| Secret in CI logs | audit alert | rotate and restrict |
| CloudFormation rollback failure | stack status | inspect events and recover |
| Azure partial deployment | failed operations | isolate affected resources |
| AWS drift | unexpected resource state | owner reconciliation |
| Azure drift | unexpected ARM diff | reviewed what-if |
| RDS replacement | change-set replacement | PITR and DBRE gate |
| Aurora failover | connection errors | replication/connection checks |
| Azure PostgreSQL failover | replica lag | halt changes |
| Cosmos DB RU throttling | 429 increase | capacity gate |
| Redis failover | elevated p99 | client/replica validation |
| MSK ISR shrink | under-replicated partitions | stop broker change |
| OpenSearch disk pressure | high latency | capacity remediation |
| EKS/AKS PDB block | failed drain | disruption budget review |
| Backup corruption | checksum failure | isolate recovery artifact |
| RPO/RTO exceeded | recovery drill | incident escalation |
| Canary SLO regression | error budget burn | stop rollout |
| Retained resources | FinOps drift | ownership cleanup |
| CI identity compromised | anomalous deployment | revoke OIDC |
| Missing audit evidence | compliance gap | block acceptance |
| Cross-cloud partial rollout | inconsistent version | freeze, assess and re-plan |

## 9. Production runbooks

**R1 Preflight** — validate caller identity, account/tenant, region/subscription, exact targets, policy, approvals and backup.

**R2 Supply chain** — verify CloudFormation artifact digests, Bicep module provenance, runner identity and pinned versions.

**R3 Change previews** — review AWS change set and Azure what-if, deletion/replacement and unknown impacts.

**R4 Canary failure** — stop remaining targets, preserve telemetry, inspect changed resources, escalate to SRE/DBRE.

**R5 Stateful recovery** — verify PITR/backup, replication, RPO/RTO and service SLO before approved recovery.

**R6 Cloud control-plane failure** — inspect CloudFormation events and ARM deployment operations. Avoid force deletion.

**R7 Identity/secret incident** — revoke roles/tokens, rotate credentials, audit CloudTrail and Activity Log.

**R8 Drift** — reconcile ownership and apply approved source of truth, never silently overwrite hotfixes.

**R9 FinOps** — inventory retained resources, tags, budgets, orphaned storage and cleanup owners.

**R10 Post-change** — verify application SLOs, cloud resource health, backup, drift, monitoring and handover.

## 10. Final 100-point assessment

| Domain | Points |
|---|---:|
| Multi-cloud architecture, ownership and template contracts | 15 |
| AWS CloudFormation nested stacks / StackSets | 15 |
| Azure Bicep modules / deployment stacks | 15 |
| IAM/RBAC, secrets, policy and supply chain | 15 |
| Safe previews, canaries, SLOs and recovery | 15 |
| Automated tests and negative scenarios | 15 |
| Incident runbooks, evidence and handover | 10 |
| **Total** | **100** |

Pass with at least 85 points, no critical findings and independent SRE, DBRE and security sign-off. Wrong targets, unauthorized deletion, exposed credentials, lost quorum, an unverified restore, masked canary failure or missing approval block acceptance.

## 11. Part 14 completion

Chapters 066–070 cover CloudFormation, nested stacks, StackSets, Bicep modules, deployment stacks and multi-cloud operations. Use the [assessment](../labs/chapter-070/acceptance.md) to distinguish a successful local exercise from live readiness. Attach separate provider previews, operational evidence, recovery measurements and reviewer decisions.

> **Operational check.** CloudFormation drift detection checks explicitly configured properties. An in-sync result leaves unspecified defaults unverified. [Drift detection](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html).

## Official references

- [AWS nested stacks](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-nested-stacks.html)
- [Nested change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/change-sets-for-nested-stacks.html)
- [Change-set limitations](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html)
- [Service-managed StackSet restrictions](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-orgs-associate-stackset-with-org.html)
- [Drift detection](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html)
- [DeletionPolicy](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-attribute-deletionpolicy.html)
- [UpdateReplacePolicy](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-attribute-updatereplacepolicy.html)
- [Continuing rollback](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-continueupdaterollback.html)
- [SSM parameter return values](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-ssm-parameter.html)
- [StackSet operation status](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_StackSetOperation.html)
- [Recovery objectives](https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html)
- [Azure deployment stacks](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deployment-stacks)
- [Deployment stack what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deployment-stacks-what-if)
- [Subscription deployments](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-to-subscription)
- [Bicep modules](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/modules)
- [Bicep what-if](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [Bicep CLI](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/bicep-cli)
- [Storage private endpoints](https://learn.microsoft.com/en-us/azure/storage/common/storage-private-endpoints)
- [Shared Key authorization](https://learn.microsoft.com/en-us/azure/storage/common/shared-key-authorization-prevent)
- [Storage account schema](https://learn.microsoft.com/en-us/azure/templates/microsoft.storage/2023-05-01/storageaccounts)

[← 069](069-azure-bicep-advanced-modules-deployment-stacks-governance-multi-subscription-operations.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 070](../labs/chapter-070/) · [071 →](071-pulumi-foundations-architecture-stacks-programming-languages.md)
