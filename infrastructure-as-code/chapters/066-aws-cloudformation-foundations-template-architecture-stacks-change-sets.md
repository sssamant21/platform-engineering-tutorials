# Chapter 066 — AWS CloudFormation Foundations, Template Architecture, Stacks and Change Sets

[← 065](065-ansible-enterprise-automation-security-operations-disaster-recovery-capstone.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 066](../labs/chapter-066/) · [067 →](067-aws-cloudformation-advanced-templates-nested-stacks-stacksets-enterprise-operations.md)

**Part 14 — CloudFormation and Bicep · Chapter 066/120 · SRE/DevOps/DBRE**

## Objectives

Trace one template from input to resource and output, distinguish stack status from change-set status, and decide whether a proposed database update should proceed. The core lab runs locally without AWS credentials. It requires Python 3.12, Bash and the two tools pinned in the lab. Installing dependencies requires package access or a prepared wheel cache.

## 1. Architecture and ownership

A CloudFormation **template** describes desired resources in JSON or YAML. A **stack** is a managed instance of that template in an AWS account and Region. A **change set** records proposed actions for a particular stack operation. CloudFormation maintains the stack record and emits events as operations progress.

Imagine two teams using the same template. Each stack has a resource named `DemoParameter` in its template. That logical ID identifies the resource within its stack. Each actual Systems Manager parameter has its own physical name. Renaming a logical ID can turn an intended edit into a removal and an addition. Check both actions before approval.

| Stage | Who owns the decision | Evidence to check |
|---|---|---|
| Author | Platform engineer | Template revision, inputs, resource ownership and lifecycle |
| Validate | CI runner | Syntax, resource schemas, policy and tests |
| Preview | Deployment identity | Account, Region, stack ARN, change-set ARN and complete resource actions |
| Approve | Service owner, security and DBRE as applicable | Replacement risk, effective permissions, backups and rollback criteria |
| Observe | Operator | Stack events, physical IDs, application health and cleanup obligations |

The caller requests CloudFormation operations. A service role, when configured, supplies permissions for CloudFormation to work with resources. A role associated with a stack can also be used by later stack operators who lack direct permission to pass that role. Restrict both stack operations and role permissions. IAM capability flags acknowledge certain template features. They do not grant permissions or establish approval.

A nested stack is a child stack managed as a resource of its parent. StackSets coordinate separate stack instances across accounts or Regions. Review child changes and partial rollout results independently.

## 2. Read the template from input to output

Open [template.json](../labs/chapter-066/template.json). The file is a real resource definition for offline study. Deploying it would create an AWS Systems Manager Parameter Store entry. No deployment is part of the exercise.

| Section | What to look for |
|---|---|
| `AWSTemplateFormatVersion` | Optional in CloudFormation. The exercise requires the literal string `2010-09-09` |
| `Description` | States the scope of the example |
| `Parameters` | The input `Environment` defaults to `lab` and permits `lab` or `dev` |
| `Mappings` | The static `Profiles` lookup supplies a tier for each input |
| `Conditions` | `IsDev` compares the selected environment with `dev` |
| `Resources` | The required section defines an `AWS::SSM::Parameter` of type `String` |
| `Outputs` | The parameter name is always requested. A second output appears only for development |

Predict the result before reading the table. `Ref` on the input returns the selected value. `Fn::FindInMap` uses it as a key. `Fn::Sub` inserts the environment into the description. `Ref` on the SSM resource returns the parameter **name**.

| Input | Parameter value | IsDev | Output keys |
|---|---|---|---|
| lab | sandbox | false | ParameterName |
| dev | integration | true | ParameterName, DevelopmentTier |

The template accepts both branches. The synthetic approval covers only the lab branch. A valid template can still be outside the approved change scope.

Other useful functions include `Fn::GetAtt` for supported resource attributes, `Fn::If` for conditional values, `Fn::Join` for combining strings and `Fn::ImportValue` for consuming an export in the same account and Region. References can impose implicit ordering. Use `DependsOn` for an additional dependency that a reference does not express. Check consumers before changing or removing an export.

**Keep outputs public-safe.** CloudFormation does not redact outputs. A wait-condition handle is a useful counterexample because its `Ref` returns a presigned URL. Never publish that URL as an output. A parameter's `NoEcho` setting cannot protect values copied into outputs or metadata. Keep secrets out of identifiers, logs and templates.

## 3. Stack lifecycle and change-set review

The optional diagnostic accepts a commercial-partition stack ARN with a UUID-shaped identifier. This is a local input constraint. Confirm the entire ARN, caller and Region against trusted inventory. The single-add fixture authorizes no live execution. Inspect the actual change set for additional pages, replacements and nested changes.

### Read three different statuses

Suppose an operator prepares a `CREATE` change set for a new stack. CloudFormation can create a stack record in `REVIEW_IN_PROGRESS` without provisioning its resources. The change set can then report `Status=CREATE_COMPLETE` and `ExecutionStatus=AVAILABLE`. At that point the **preview** is ready. The stack has yet to be provisioned.

For an existing stack, an `UPDATE` change set compares the proposal with the stack. After authorized execution, follow stack events through `UPDATE_IN_PROGRESS` to a terminal status. A failed update can enter `UPDATE_ROLLBACK_IN_PROGRESS`. If it reaches `UPDATE_ROLLBACK_FAILED`, preserve events, identify the blocking resource and correct the cause before an approved rollback continuation. Skipping resources can leave the stack inconsistent. Reconcile them before another update.

### Read each resource action

| Field or signal | Review decision |
|---|---|
| `Add` | Verify ownership, permissions, cost, quotas and dependencies |
| `Modify` with `Replacement=False` | Review interruption, availability, security and application effects |
| `Modify` with `Replacement=True` | Plan for a new physical resource, data movement and client cutover |
| `Replacement=Conditional` | Hold until the triggering conditions and worst-case impact are understood |
| `Remove` | Check data disposition, downstream dependencies and cleanup ownership |
| Unknown action, missing page or nested change | Obtain complete evidence before making a decision |

The API represents replacement indicators as strings. Dynamic evaluation can make the final outcome uncertain. Inspect `Details`, including evaluation and recreation requirements, when available. Review every page, parameter, capability and affected child stack. A preview cannot guarantee successful provisioning or healthy application behavior.

### Choose the right protection

| Control | What it covers | Important limit |
|---|---|---|
| Stack policy | Permitted updates to specified stack resources | Does not prevent direct changes outside CloudFormation or deletion of the stack |
| Stack termination protection | Requests to delete a protected stack | An update can still remove individual resources |
| `DeletionPolicy` | Stack deletion or removing a resource from the template | `Retain` can leave a billable resource outside stack management |
| `UpdateReplacePolicy` | Disposition of the old physical resource during replacement | Does not migrate data to its replacement |
| RDS deletion protection | Deletion of the database instance | Can block cleanup even when a snapshot policy is configured |

The demo explicitly deletes disposable parameters in both lifecycle cases. For supported stateful resources, evaluate snapshot or retention separately for each case. A snapshot needs a retrieval and restore plan.

Drift detection compares supported resources and explicitly configured properties with expected values. A successful detection job can still report drift. Review resource-level differences, unsupported resources and nested stacks separately. Resolve ownership before reconciling manual changes.

## 4. Offline lab — Verify the contract and review two changes

Run from the repository root. Use a fresh virtual environment.

~~~bash
cd infrastructure-as-code/labs/chapter-066
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
bash run-preflight.sh
~~~

The preflight expects both positive and negative cases. A denied example returns 1. Invalid input or usage returns 2. An unexpected success or a parsing failure stops the suite.

1. [template_gate.py](../labs/chapter-066/template_gate.py) compares the full exercise template and policy with reviewed baselines. It checks the separate declarations in `fixtures/change-safe.json` and `fixtures/change-unsafe.json`. These are synthetic attestations. The word `offline` is a lab label, never an AWS account number.
2. [review_change.py](../labs/chapter-066/review_change.py) reads a deliberately narrow subset of a `DescribeChangeSet` response. It expects one specific synthetic addition and rejects missing fields, extra pages, unexpected actions and different identities. Its fixed timestamp identifies the fixture. It cannot establish freshness or authenticate AWS.
3. The unit suite checks the response structures against the installed Botocore model, tests denials and substitutes a recording stub for the AWS CLI. Finally, `cfn-lint` checks the demo and RDS example against its bundled schemas for `us-east-1`. These checks require no AWS requests.

Inspect the two response examples side by side.

| Fixture | Proposed action | Decision |
|---|---|---|
| [create-demo.json](../labs/chapter-066/fixtures/create-demo.json) | Add DemoParameter with the expected stack and change-set IDs | Pass the narrow exercise only |
| [review-database.json](../labs/chapter-066/fixtures/review-database.json) | Modify Database with conditional replacement and `ReplaceAndSnapshot` | Hold for DBRE review |

**Worked DBRE decision.** The second fixture omits the property details needed to resolve replacement risk. Obtain the complete proposal and compare physical IDs, engine settings, network placement and application endpoints. Verify backup access, point-in-time recovery and an isolated restore. Establish how to reconcile writes during cutover, when to stop and who owns rollback. Recreate the preview after any material input or stack change. Bind approval to the new identifiers.

The [RDS lifecycle example](../labs/chapter-066/examples/production-rds-policy.json.example) is separate from the synthetic response. It uses RDS-managed master credentials, encrypted storage, private access and snapshot policies. Its subnet group, security group and instance class need independent review. The seven-day backup setting is illustrative. Deletion protection may prevent disposal of the old instance. Escalate that conflict before a replacement. Never interpret a snapshot action as evidence that the new database contains the old records.

## 5. Optional AWS diagnostics

The [read-only example](../labs/chapter-066/examples/readonly-diagnostics.sh.example) is outside the offline workflow. It requires AWS CLI v2, a trusted CLI configuration and three independently reviewed values.

- `REVIEW_PROFILE` selects the read-only profile.
- `REVIEW_CALLER_ARN` must match the actual caller, including the session name for an assumed role.
- `REVIEW_STACK_ARN` identifies an existing stack in the standard AWS partition and supplies its account and Region.

The example compares the STS account and caller before requesting CloudFormation diagnostics. It submits the public demo template to `ValidateTemplate`, reads the selected stack status and requests up to ten events. Validation is separate from the existing stack. It cannot prove the stack uses this template. Event history may contain sensitive operational information. Restrict access and retain only the necessary evidence.

For a real review, obtain the full change-set ARN from the protected workflow and inspect all pages of `DescribeChangeSet`. A drift status lookup requires an existing detection ID. The exercise never initiates drift detection, creates a change set, executes an update or deletes a stack.

## 6. SRE/DBRE production design scenarios

| Scenario | Signal | Investigation and safe response |
|---|---|---|
| RDS replacement proposed | change-set Replacement | block, DBRE review, backup/PITR |
| Stack update rollback | `UPDATE_ROLLBACK_*` | inspect events and dependencies |
| Drifted security group | DRIFTED | review manual change and owner |
| IAM privilege escalation | new IAM action | review effective permissions and required acknowledgments |
| Stack policy denies update | access failure | identify the protected logical ID and review intent |
| Retained resource orphan | cost/inventory discrepancy | tag, ownership and cleanup plan |
| OpenSearch disk bottleneck | latency and IOPS | avoid concurrent node replacement |
| MSK broker maintenance | ISR/availability risk | coordinate rollout |
| ElastiCache failover | elevated p99 | verify replicas and client reconnect |
| EKS node group replacement | unavailable pods | PDB and capacity review |
| Secret exposure | output/parameter leak | rotate and restrict logs |
| Nested stack failure | nested events | trace parent/child dependencies |
| Quota exceeded | deployment failure | service quota and capacity review |
| StackSet region mismatch | partial deployment | account/region reconciliation |
| Missing termination protection | deletion risk | protect critical stacks |
| Wrong account | unexpected caller ARN | stop and correct identity |
| Change-set stale | revision mismatch | recreate and reapprove |
| CloudFormation export in use | update blocked | consumer dependency review |
| Template limit/size | validation failure | package and modularize |
| Backup policy gap | failed restore drill | block stateful change |

## 7. Troubleshooting runbooks

**R1 Identity and preflight** — verify AWS account/region, caller and execution role, template validation, resource count, quotas and tags.

**R2 Change-set review** — examine actions, replacement, IAM and parameters. Require change ticket and DBRE/security approval.

**R3 Rollback failure** — inspect stack events and dependencies, preserve diagnostics, avoid forceful deletion, establish recovery owner.

**R4 Drift** — capture drift evidence, identify source-of-truth owner, reconcile via reviewed change set.

**R5 Stateful data** — validate RDS snapshots/PITR, encryption, retention, replication and restore before changes.

**R6 IAM incident** — revoke overbroad identity, audit CloudTrail and re-scope permissions.

**R7 StackSet failure** — compare accounts/regions, permissions and operation results. Isolate partial deployment.

**R8 Cost and cleanup** — inspect retained resources, orphaned volumes and tags before removal.

**R9 Post-change** — verify CloudWatch SLOs, backups, stack status, drift and application health.

## 8. 100-point acceptance

| Domain | Points |
|---|---:|
| CloudFormation architecture and template contracts | 20 |
| Parameters, conditions, resources and lifecycle | 15 |
| Change-set review and rollback safeguards | 20 |
| IAM, secrets and policy security | 15 |
| Automated tests and negative cases | 15 |
| SRE/DBRE scenarios and runbooks | 15 |
| **Total** | **100** |

Pass with at least 85 points and zero critical findings. Critical failures include unintended destructive replacement, exposed credentials, wrong-account targeting, unauthorized IAM expansion, missing recovery evidence or an unowned rollback.

## 9. Exit criteria

Attach the offline test results, lint output, change decisions and [runbook](../labs/chapter-066/runbook.md). Keep live account isolation, AWS-generated change sets, IAM review, stack events, database recovery and independent sign-off pending until verified.

> **Operational check.** CloudFormation can check property syntax, resource name collisions and some service quotas during change-set creation. A successful preview still leaves runtime failures possible. Verify execution permissions and recovery steps separately. [Change sets and their limits](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html).

## Official AWS references

- [Template sections](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/template-anatomy.html)
- [Wait-condition handle return value](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-cloudformation-waitconditionhandle.html)
- [Output visibility](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/outputs-section-structure.html)
- [Change sets and their limits](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets.html)
- [DeletionPolicy](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-attribute-deletionpolicy.html)
- [UpdateReplacePolicy](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-attribute-updatereplacepolicy.html)
- [Stack policies](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/protect-stack-resources.html)
- [Termination protection](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-protect-stacks.html)
- [Drift coverage](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html)
- [CloudFormation service roles](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-iam-servicerole.html)
- [RDS instance properties](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-rds-dbinstance.html)
- [SSM parameter properties](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-ssm-parameter.html)
- [Viewing changes](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets-view.html)
- [ResourceChange fields](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_ResourceChange.html)
- [DescribeChangeSet](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_DescribeChangeSet.html)
- [ValidateTemplate](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_ValidateTemplate.html)
- [Preparing change sets](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-changesets-create.html)
- [CreateChangeSet and stack review status](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_CreateChangeSet.html)
- [Stack events CLI](https://docs.aws.amazon.com/cli/latest/reference/cloudformation/describe-stack-events.html)
- [Change-set CLI](https://docs.aws.amazon.com/cli/latest/reference/cloudformation/describe-change-set.html)
- [Continuing rollback](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-continueupdaterollback.html)
- [Parameters and NoEcho](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/parameters-section-structure.html)
- [RDS deletion protection](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_DeleteInstance.html)

[← 065](065-ansible-enterprise-automation-security-operations-disaster-recovery-capstone.md) · [Part 14](../README.md#part-14) · [Contents](../README.md) · [Lab 066](../labs/chapter-066/) · [067 →](067-aws-cloudformation-advanced-templates-nested-stacks-stacksets-enterprise-operations.md)
