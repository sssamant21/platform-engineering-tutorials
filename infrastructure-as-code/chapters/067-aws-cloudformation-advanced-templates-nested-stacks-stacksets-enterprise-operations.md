# Chapter 067 — AWS CloudFormation Advanced Templates, Nested Stacks, StackSets and Enterprise Operations

[← 066](066-aws-cloudformation-foundations-template-architecture-stacks-change-sets.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 067](../labs/chapter-067/) · [068 →](068-azure-bicep-foundations-arm-templates-modules-deployment-operations.md)

**Part 14 — CloudFormation and Bicep · Chapter 067/120 · SRE/DBRE**

## Objectives and prerequisites

You own a shared configuration used by several teams. One team needs to update a component through its parent stack. Another must distribute a standard configuration to two AWS accounts in two Regions. Learn how to review each change, trace a failure to the affected stack and decide whether the rollout can continue.

Start with Chapter 066. The local lab uses Python 3.12, Bash, Botocore and cfn-lint. Package installation requires network access or a prepared cache. The exercises run without AWS credentials, resource creation or live AWS requests.

## 1. Architecture and ownership

| Mechanism | Choose it when | Operational boundary |
|---|---|---|
| Nested stack | Components share a release and lifecycle | The root stack coordinates child updates and rollback |
| Export and `Fn::ImportValue` | Independently deployed stacks share a named value in the same account and Region | Consumers constrain changes to the export |
| StackSet | Many target accounts or Regions need a common baseline | Each account and Region pair has its own stack instance and outcome |

**Keep the two lab exercises separate.** The parent template illustrates a nested deployment. The StackSet exercise distributes the flat child template directly. Service-managed StackSets do not support nested stacks or templates containing macros or transforms. Do not submit the parent to that permission model.

A stack instance represents a StackSet target. A failed creation can leave an instance record without a working stack. Keep the StackSet administration Region, target Region, StackSet ID, operation ID and physical stack ARN distinct in the incident record.

## 2. Advanced template design

### Trace an input across the nested boundary

Read [parent-template.json](../labs/chapter-067/parent-template.json) beside [child-template.json](../labs/chapter-067/child-template.json).

1. Both templates define a string parameter named `Environment`. Each accepts `lab` and `dev`. The default is `lab`.
2. The parent's `NestedDemo` resource has type `AWS::CloudFormation::Stack`. Its `Parameters` property explicitly forwards the parent value with `Ref`. Matching names alone do not pass a value.
3. The child uses that value in a public Systems Manager parameter. Its `Environment` output returns the input. Its `ProfileName` output returns the generated parameter name.
4. The parent reads `Outputs.Environment` and `Outputs.ProfileName` with `Fn::GetAtt`. These are child outputs scoped to the hierarchy. They require no cross-stack export.

**Prediction exercise.** With input `dev`, the parent reports `ChildEnvironment=dev`. The physical parameter name is unknown until provisioning. Renaming only the child's `ProfileName` breaks the parent's lookup. The automated contract checks both sides of that interface.

The example URL uses the reserved `example.invalid` domain deliberately. It cannot deploy. A live nested stack needs an accessible HTTPS S3 template URL. Publish a reviewed artifact under an immutable release key, verify the digest and permissions, and update the parent's URL when releasing a new child. Preserve the last known good artifact. Linting both files independently cannot establish that a remote object exists or matches the reviewed bytes.

### Review a hierarchy before an update

Create the review at the root with nested change sets included. In the AWS CLI this option is `--include-nested-stacks`. Follow each nested resource's child change-set ID and verify parent and root relationships. Inspect resource actions, potential replacements, permission changes and parameter propagation at every level. Start approved execution from the root.

For example, a parent can show `Modify` on a nested stack while the child proposes replacement of a database. Hold the release until the DBRE owner verifies backup retrieval, point-in-time recovery, data synchronization, cutover and rollback. A successful infrastructure rollback cannot establish that application writes were recovered.

### Choose stable interfaces

- Use mappings for static lookups and conditions for deliberate variants. `Fn::If` with `AWS::NoValue` can omit a property. Review the effect of removing a property or turning a resource condition false.
- Use `Ref`, `Fn::GetAtt` and `Fn::Sub` to express dependencies. Add `DependsOn` for ordering that references do not capture. Avoid cycles.
- Keep secret values out of outputs, metadata and identifiers. Parameter masking with `NoEcho` does not protect those surfaces. Review registered modules, extensions and macro code as trusted dependencies.
- For a shared export, introduce a second version, migrate consumers and confirm the old import list is empty before removing the original. CloudFormation blocks modification or deletion of an imported export.
- Review `DeletionPolicy` for removal or stack deletion and `UpdateReplacePolicy` for the old physical resource during replacement. Assign owners for retained assets and snapshot costs. The exercise deletes only disposable parameter resources if the template is ever used outside the lab.

## 3. StackSets enterprise controls

The offline checker expects a fixed subset of fields for four account and Region pairs. It holds unreviewed operation targets, extra result fields and unrecognized instance overrides. For real responses, collect all pages and investigate additional fields before mapping them to the review record. Never discard a failed account gate to make a record fit.

### Permissions and scope

With **self-managed permissions**, configure the administration role, target execution roles and trust relationships. With **service-managed permissions**, enable trusted access for AWS Organizations and review management or delegated administrator access. The management account is excluded from service-managed deployments even when the selected OU contains it.

Resolve organizational unit (OU) membership and account filters to explicit account IDs before approval. Check child OUs and newly enrolled accounts. A filter such as `INTERSECTION` narrows the target to specified accounts in the selected OUs. Automatic deployment is a separate ongoing decision. Review whether resources should be retained or deleted when an account leaves the targeted OU. Recheck scope before a retry.

### Concurrency and failure tolerance

The lab models a two-account, two-Region rollout. Its administration Region is `us-east-1`. Target Regions are processed sequentially in the order `us-east-1`, then `us-west-2`. The exercise allows one concurrent account and zero tolerated failures per Region. This limits concurrent work. It does not insert a human approval between targets. Use a separately scoped canary operation when sign-off is required.

| Setting | Effect |
|---|---|
| Strict failure tolerance | Initial concurrency is at most the smaller of the configured maximum and failure tolerance plus one. Failures reduce concurrency |
| Soft failure tolerance | Concurrency is decoupled from the failure threshold. In-flight operations can result in additional failures |
| Sequential Regions | A threshold breach can prevent later Regions from starting |
| Parallel Regions | Multiple Regions can already have work in progress when one fails |

For ten accounts in a Region, a 15% failure tolerance rounds down to one account. A 20% concurrency maximum gives two accounts. Strict mode can start with two. One failure consumes the allowance and reduces concurrency. A second exceeds the threshold. Percentage-based concurrency has a minimum of one when rounding would otherwise yield zero. Specify either a count or a percentage for each setting.

### Read three layers of evidence

1. **Operation.** Match the StackSet ID and operation ID, action, preferences, status and failure count. A successful overall operation can include failures within tolerance.
2. **Operation results.** Retrieve all pages. Compare each account and Region against the approved set. Investigate failed, cancelled, pending and missing targets separately.
3. **Stack instances.** Reconcile physical stack IDs, last operation IDs, OU, status and detailed status. `OUTDATED` indicates the instance is behind the StackSet. Investigate `INOPERABLE` separately because ordinary updates exclude it.

A current instance can still have resource drift. `NOT_CHECKED` means there is no drift verification. Review supported resource properties and inspect nested stacks individually because root stack drift detection does not recurse. Check application health and service objectives independently.

## 4. Executable offline labs

From the repository root, run the following commands in a fresh environment.

~~~bash
cd infrastructure-as-code/labs/chapter-067
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
bash run-preflight.sh
~~~

The preflight requires positive and negative examples to behave as expected. The two Python gates use exit code 0 for a passing exercise, 1 for a policy hold and 2 for invalid input or usage. An unexpected success or a parser error fails the suite. The final lint step checks both template files against local schemas for both target Regions.

### Lab A — Contract inspection

[stackset_gate.py](../labs/chapter-067/stackset_gate.py) checks both template structures, the reviewed policy and the [synthetic declarations](../labs/chapter-067/fixtures/safe.json). The `stackset_name` field identifies the set. The `stackset` object contains controls. The `deployment` object lists the accounts, target Regions, simulated OU, model, template and preferences. The offline account alias and approval flags cannot authenticate an operator or verify live membership.

Try changing the child output key in a temporary copy. Predict which parent lookup breaks. The strict gate rejects any unreviewed template change, including legitimate extensions. Update the baseline only after independent review.

### Lab B — Reconcile the rollout

[review_operation.py](../labs/chapter-067/review_operation.py) compares three synthetic AWS response objects inside a local bundle. Botocore checks their response shapes in the unit suite. The wrapper is an exercise format. It does not ingest arbitrary CLI responses or fetch additional pages. A continuation token blocks the decision.

| Synthetic account | Region | Complete example | Partial example |
|---|---|---|---|
| 111122223333 | us-east-1 | Succeeded | Succeeded |
| 444455556666 | us-east-1 | Succeeded | Succeeded |
| 111122223333 | us-west-2 | Succeeded | Succeeded |
| 444455556666 | us-west-2 | Succeeded | Failed, outdated |

Compare [complete.json](../labs/chapter-067/fixtures/complete.json) and [partial.json](../labs/chapter-067/fixtures/partial.json). The complete example passes the four-target check. Drift remains unchecked. The partial example must return a hold naming `444455556666/us-west-2`. Reordering rows does not change the decision. Duplicating a success cannot replace a missing target.

### Lab C — Recovery tabletop

Freeze promotion. Preserve the operation ID, per-target results and stack events before another operation replaces the last-operation reference. Confirm the three successes and diagnose the fourth target's first causal failure. Check quota, trust, permissions, parameter overrides and regional dependencies. Do not assume a fleet-wide rollback.

Obtain approval for a narrowly targeted retry after fixing the cause. Record its new operation ID. Reconcile the unaffected three against their previous successful operation and the repaired target against the retry. The supplied verifier deliberately expects one full synthetic operation. A multi-operation recovery needs a separate per-target evidence record. Check drift, health and recovery evidence before closing the incident.

### Optional read-only diagnostics

The [AWS CLI v2 example](../labs/chapter-067/examples/readonly-stackset-diagnostics.sh.example) runs separately from the lab. It requires an approved read-only profile, exact caller ARN, administration Region, full StackSet ID, operation ID and caller mode. Use `SELF` for the relevant administrator context or `DELEGATED_ADMIN` for an authorized Organizations delegated administrator. The example compares identity and StackSet ID before listing results. Keep pagination enabled and protect account identifiers and operational logs. The tests substitute a recording command for the AWS CLI.

## 5. SRE/DBRE production incident scenarios

| Incident | Signal | Containment |
|---|---|---|
| Wrong AWS account | unexpected caller | abort, revoke session |
| Wrong StackSet OU | unexpected instances | freeze promotion and reconcile targets |
| Wrong region | deployment in unapproved region | freeze and audit |
| Nested child unavailable | TemplateURL fetch failure | restore immutable artifact |
| Child parameter mismatch | validation failure | restore versioned contract |
| Cross-stack export in use | update blocked | coordinate consumers |
| StackSet partial failure | failed instance count | isolate region/account |
| Excessive concurrency | SLO degradation | reduce operation preference |
| Failure tolerance exceeded | halted operation | inspect per-instance events |
| IAM execution role denied | AccessDenied | review trust and scope |
| IAM privilege escalation | unexpected capabilities | block and security review |
| Drift in child stack | DRIFTED | reconcile ownership |
| Stack policy conflict | update denied | identify the protected update and review intent |
| RDS replacement | Replacement=True or Conditional | hold for DBRE review and recovery evidence |
| Aurora cluster change | failover risk | connection and replication gate |
| ElastiCache topology change | p99 spike | check replica health |
| OpenSearch data-node change | disk pressure | capacity and shard review |
| MSK broker replacement | ISR shrink | halt rollout |
| EKS node group update | PDB violations | stage and capacity gate |
| Retained orphaned resource | cost drift | tag, reconcile ownership |
| StackSet account removed | orphaned instance | assess retention/removal |
| Secret in output | audit alert | revoke/rotate and redact |
| Drift detection unsupported | unknown drift | document limitations |
| Template artifact compromised | digest mismatch | quarantine and rebuild |

## 6. Operational runbooks

**R1 Preflight** — verify account, region, Organizations scope, target matrix, template digest, IAM execution role, quotas, change ticket and DBRE approvals.

**R2 Nested stack failure** — inspect parent and child events. Restore reviewed child artifact and reconcile resources without force deletion.

**R3 StackSet partial deployment** — enumerate instances, record failures by account/region, stop further rollout, verify IAM and quotas, then re-plan.

**R4 Export dependency** — identify consumers, coordinate interface migration and avoid destructive export rename.

**R5 Stateful database change** — validate backup/PITR, replication/quorum, connection budget, SLO and restore drill before replacement.

**R6 Security incident** — revoke compromised role, inspect CloudTrail, quarantine template/transform and rotate exposed secrets.

**R7 Drift** — compare stack and resource drift, establish owner, create reviewed reconciliation change set.

**R8 Rollback** — inspect status and failed resources, preserve evidence, restore approved template and verify data health.

**R9 FinOps and cleanup** — inventory retained/orphaned resources, ownership tags and cost before disposal.

**R10 Post-change** — verify every account/region instance, CloudWatch SLO, backups, drift and handover.

## 7. 100-point acceptance

| Domain | Max |
|---|---:|
| Advanced template and nested-stack architecture | 20 |
| StackSet accounts, regions and permissions | 20 |
| Change sets, drift and recovery controls | 15 |
| Security, IAM, secrets and supply chain | 15 |
| Automated tests and negative fixtures | 15 |
| SRE/DBRE incidents and runbooks | 15 |
| **Total** | **100** |

Pass with at least 85 points and no critical findings. Wrong targets, unintended data replacement, unapproved privilege expansion, secret disclosure or missing recovery evidence block acceptance. Attach the offline results, signed target matrix, live operation evidence, recovery drill and reviewer decision to the [assessment](../labs/chapter-067/acceptance.md).

> **Operational check.** An exported value cannot be modified or deleted while another stack imports it. Migrate consumers first. [Cross-stack exports](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-exports.html).

## Official AWS references

- [Nested stack hierarchy](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-nested-stacks.html)
- [AWS::CloudFormation::Stack](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-cloudformation-stack.html)
- [Nested change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/change-sets-for-nested-stacks.html)
- [Cross-stack exports](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-exports.html)
- [StackSets concepts](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-concepts.html)
- [Permission prerequisites](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-prereqs.html)
- [Service-managed restrictions](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-orgs-associate-stackset-with-org.html)
- [Automatic deployments](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-orgs-manage-auto-deployment.html)
- [Deployment target filters](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_DeploymentTargets.html)
- [Operation preferences](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_StackSetOperationPreferences.html)
- [Operation status](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_StackSetOperation.html)
- [Per-target operation results](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_StackSetOperationResultSummary.html)
- [Stack instance status](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_StackInstanceSummary.html)
- [Result pagination](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_ListStackSetOperationResults.html)
- [StackSet drift](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-drift.html)
- [Troubleshooting StackSets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/stacksets-troubleshooting.html)
- [Stack drift coverage](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html)
- [Rollback continuation](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-continueupdaterollback.html)
- [Describe operation CLI](https://docs.aws.amazon.com/cli/latest/reference/cloudformation/describe-stack-set-operation.html)
- [List results CLI](https://docs.aws.amazon.com/cli/latest/reference/cloudformation/list-stack-set-operation-results.html)
- [List instances CLI](https://docs.aws.amazon.com/cli/latest/reference/cloudformation/list-stack-instances.html)

[← 066](066-aws-cloudformation-foundations-template-architecture-stacks-change-sets.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 067](../labs/chapter-067/) · [068 →](068-azure-bicep-foundations-arm-templates-modules-deployment-operations.md)
