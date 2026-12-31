# Chapter 072 — Pulumi Resource Models, Providers, Components and Dependency Management

[← 071](071-pulumi-foundations-architecture-stacks-programming-languages.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 072](../labs/chapter-072/) · [073 →](073-pulumi-stack-configuration-secrets-state-backends-enterprise-governance.md)

**Part 15 — Pulumi · Chapter 072/120 · SRE/DevOps/DBRE**

## Goals and prerequisites

After Chapter 071, build one component and answer three questions from its checkpoint. Who owns each resource? Which provider runs it? Which operations must finish before the monitor starts?

Use Python 3.12 and Bash. The native exercise targets Linux x86-64 and needs venv, curl, tar, sha256sum and internet access for setup. No cloud account is needed. The commands print synthetic values and never create a database.

## 1. Resource model and identity

| Pulumi type | Example | What Pulumi tracks |
|---|---|---|
| ComponentResource | LabService named demo | Logical grouping, children and registered outputs |
| ProviderResource | Command provider named local-lab | A configured provider instance with its own URN and ID |
| CustomResource | Three local commands | Provider-managed inputs, outputs and IDs |

A URN is the logical identity within a stack. For a child, read the following example from left to right as stack, project, qualified type and logical name.

~~~text
urn:pulumi:dev::iac-ch072-pulumi::iac:lab:Service$command:local:Command::demo-primary
~~~

The qualified type includes ancestor types below the stack root. It omits ancestor names. Two services of the same type that both call a child `primary` risk a duplicate URN. Prefixing child names with the service name avoids that collision. Renaming the service now changes the generated child names too. The provider ID is separate from this logical identity.

## 2. Inputs, outputs and dependency graph

In [components.py](../labs/chapter-072/components.py), the monitor must receive the primary's output and wait for an independent audit step.

~~~python
self.monitor = local.Command(
    name + "-monitor",
    create='test "$TARGET" = primary-ready && printf healthy',
    environment={"TARGET": self.primary.stdout},
    opts=pulumi.ResourceOptions(parent=self, depends_on=[self.audit]),
)
~~~

| Relationship | Implementation | Evidence in exported state |
|---|---|---|
| Ownership | All three children specify parent | Each parent URN matches demo |
| Data flow | Primary stdout becomes TARGET | The environment property depends on the primary |
| Ordering only | Monitor depends on audit | Audit appears in dependencies without supplying TARGET |
| Provider routing | Component receives a command provider map | Each child references the same provider URN and ID |

Primary and audit can run concurrently. The monitor waits for both. Removing the audit edge could still produce a healthy result by chance, so the test inspects the graph. In a database rollout, model the endpoint as data and an independent prerequisite as an explicit dependency. Check replica lag and application connectivity separately.

An Output can carry an unknown value, dependencies and secret status. Pass it directly to an input where possible. Use `apply` for pure transformations. A callback may be skipped during preview. Avoid resource registration inside callbacks and keep secrets out of commands, logs and ordinary outputs.

## 3. Providers and multi-account boundaries

In the command example, the monitor consumes the primary command’s stdout. This establishes a dependency on the primary. The separate depends_on entry orders the monitor after the audit command. Check both edges and confirm the inherited provider before evaluating protection or teardown.

The SDK package supplies Python types. The provider plugin executes operations. The provider resource selects an instance. A component can pass a package-to-provider map to its children through `providers`. A compatible child can override its inherited choice with `provider`. For two regions of the same package, pass distinct instances to separate components or directly to the relevant children.

An explicit provider can still use ambient credentials. Verify the effective AWS account and region, Azure tenant and subscription, or GCP principal and project using the actual deployment identity. Block unexpected defaults and confirm child bindings before promotion. The local test establishes provider routing only.

## 4. Components and lifecycle decisions

LabService validates the name and provider, merges resource options, registers the children and calls `register_outputs` with health. The program separately exports health at stack scope. The primary is protected by default.

| Option | Effect | Review question |
|---|---|---|
| protect | Blocks Pulumi deletion, including a replacement requiring deletion | Who can approve a protection change? |
| retain_on_delete | Removes management while leaving the underlying object in place on deletion | Who takes over billing, security and cleanup? |
| delete_before_replace | Deletes first and can propagate to dependents | Can the service survive the gap? |
| aliases | Associates a previous logical identity with a refactored declaration | Does the preview still request replacement for a provider-specific reason? |

## 5. Lab A — Compare mocks with a native checkpoint

From the repository root, start with standard-library policy checks.

~~~bash
cd infrastructure-as-code/labs/chapter-072
bash run-preflight.sh --offline
~~~

Stay in that directory. Review the code before execution. The following subshell installs dependencies into a temporary environment. The runner verifies the command plugin checksum and uses a private CLI home, fresh file backend and disposable passphrase. Run only trusted code. Local commands have the runner's operating system privileges.

~~~bash
(
  set -euo pipefail
  tools=$(mktemp -d)
  trap 'rm -rf -- "$tools"' EXIT
  python3.12 -m venv "$tools/venv"
  source "$tools/venv/bin/activate"
  python -m pip install -r requirements.txt
  python -m pip check
  curl -fsSL https://github.com/pulumi/pulumi/releases/download/v3.283.0/pulumi-v3.283.0-linux-x64.tar.gz -o "$tools/cli.tgz"
  echo "4b7eb35ecf9491ef3bb8f61a2c84f28ebdef07b8a04c53140f4550e364039125  $tools/cli.tgz" | sha256sum -c -
  tar -xzf "$tools/cli.tgz" -C "$tools"
  export PATH="$tools/pulumi:$PATH"
  export CH072_PLUGIN_ARCHIVE="$tools/command.tgz"
  curl -fsSL https://github.com/pulumi/pulumi-command/releases/download/v1.3.0/pulumi-resource-command-v1.3.0-linux-amd64.tar.gz -o "$CH072_PLUGIN_ARCHIVE"
  bash run-preflight.sh --native
)
~~~

The default `bash run-preflight.sh` runs policy and mock tests with the pinned packages installed. Native mode adds [the integration runner](../labs/chapter-072/verify_local.py). Direct Python versions are pinned. Production builds also need reviewed transitive locks and package provenance.

1. Seven SDK tests check types, bad inputs, IDs, data flow and separate component instances using synthetic responses.
2. The native runner previews and updates dev. It checks six resources including the stack root, provider, component and three children. The stack output must be `healthy`.
3. A second preview must propose no changes. A destroy preview must fail specifically on the protected primary. An unrelated error fails the test.
4. Only for this disposable graph, the runner updates protection through the program and confirms unchanged URNs and IDs. It then destroys the resources and checks that the checkpoint is empty. Never automate protection removal this way for production data.

## 6. Lab B — Challenge the policy

The preflight runs 54 policy tests followed by seven SDK mock tests, for 61 in total. A safe synthetic manifest passes and the unsafe fixture must return exit code 1. Invalid JSON returns 2. Try weakening one control group in memory.

~~~bash
python3 - <<'PY'
from test_resource_gate import POLICY, SAFE, validate
del POLICY["required_controls"]["dbre"]
issues = validate(SAFE, POLICY)
if issues != ["policy differs from reviewed lab scope"]:
    raise SystemExit("Unexpected policy result")
print(issues)
PY
~~~

The gate compares the policy to a fixed baseline, rejects duplicate keys, verifies exact Boolean controls and checks hashes of reviewed program files. Review hash changes independently. The declarations simulate approvals. They cannot verify cloud access, backups or human review.

## 7. Lab C — Refactor and recovery tabletop

Rename demo to payments on paper. List the old and new component URNs and each generated child name. For a component rename, consider `pulumi.Alias(name="demo")` in the new component's options. Pulumi can inherit aliases for children, including prefix-based names. Verify each mapping in preview and add explicit child aliases where necessary. Changing the parent type can alter qualified child types even when leaf names stay fixed.

Repeat with only a provider region change. The URN can remain stable while a replacement is proposed. Freeze the rollout, preserve the restricted checkpoint, compare provider IDs and live inventory, and require a reviewed migration plan. Restoring a checkpoint cannot recover lost database rows. Rehearse data restoration and measure recovery time and data loss separately.

## 8. Operational delivery

1. Validate backend, stack, project and cloud target identities.
2. Pin SDK and provider versions and scan dependencies and provenance.
3. Run component tests, static policy gate and `pulumi preview --diff` with an authorized account.
4. Review resource URNs, parent/provider changes, replacements, deletions and secret outputs.
5. Confirm DBRE backup/PITR, restore drill, replica quorum, connection budgets and RPO/RTO.
6. Approve canary and bounded rollout and monitor SLO and error budget.
7. Preserve audit, state checkpoints, provider versions, stack outputs and post-change health evidence.

## 9. Production incident simulations

| Incident | Signal | Containment |
|---|---|---|
| Wrong Pulumi stack | stack mismatch | abort |
| Wrong AWS account | caller mismatch | revoke session |
| Wrong Azure subscription | subscription mismatch | freeze |
| Wrong GCP project | project mismatch | block |
| Wrong provider region | preview target mismatch | halt |
| Ambient credential override | unexpected identity | stop and verify effective principal |
| Provider plugin drift | version mismatch | pin and rebuild |
| SDK API mismatch | type/runtime error | align versions |
| Component parent rename | changed URN or proposed create/delete | add reviewed aliases |
| Missing alias | unexpected replace | stop |
| Implicit dependency missing | ordering race | add reviewed edge |
| Dependency cycle | engine error | redesign graph |
| Secret Output logged | CI exposure | rotate/revoke |
| Protected resource delete | protection error | assess, never bypass casually |
| Retained resource orphan | FinOps alert | reconcile ownership |
| Database replacement | preview replace | DBRE PITR gate |
| Aurora failover | connection errors | quorum/replica review |
| PostgreSQL replication lag | replica alarm | freeze |
| MongoDB stepdown | election event | protect quorum |
| Redis failover | p99 increase | connection recovery |
| MSK ISR shrink | under-replicated partitions | stop |
| OpenSearch disk pressure | latency/disk | capacity review |
| EKS PDB conflict | blocked rollout | revise strategy |
| AKS node drain | eviction failure | pause |
| State lock conflict | concurrent update | identify owner |
| Provider rate limit | API 429 | backoff |
| Stale preview | diff changed | re-preview |
| Missing backups | restore evidence absent | block |
| Canary SLO regression | error budget burn | stop |
| State checkpoint loss | missing checkpoint | freeze and reconcile inventory |

## 10. Runbooks

**R1 Provider identity** — verify stack, account, region, subscription, project, provider version and workload identity.

**R2 Component refactor** — compare old/new URNs, aliases, parentage, providers and resource options before preview.

**R3 Dependency failure** — inspect inferred/explicit edges, cyclic relationships and eventual-consistency assumptions.

**R4 Preview replacement** — stop stateful replacement, inspect protection/retain/aliases and DBRE sign-off.

**R5 Secret incident** — revoke and rotate, audit logs, review secret outputs and provider configuration.

**R6 DBRE stateful recovery** — validate backup, PITR, replicas, RPO/RTO and restore drills.

**R7 State recovery** — preserve stack checkpoint, investigate active operations, use approved backup/restore.

**R8 Provider upgrade** — pin versions, test compatibility and canary before rollout.

**R9 FinOps** — inventory retained resources, orphaned identities, tags and owner.

**R10 Post-change** — verify SLO, backups, state encryption, outputs, drift and handover.

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Custom, component and provider resource architecture | 20 |
| Inputs, Outputs, dependency graph and options | 20 |
| Mocked executable component tests | 15 |
| Provider isolation, secrets and governance | 15 |
| Automated policy tests and negative fixtures | 15 |
| SRE/DBRE incidents, runbooks and recovery | 15 |
| **Total** | **100** |

Pass >=85 with zero critical findings. Critical findings include a wrong provider target, unauthorized database replacement, leaked secret, unprotected stateful resource, invalid recovery evidence or missing approval. Attach actual unit test logs, real preview, DBRE restore evidence and signed acceptance for production.

**Validation scope** — Local graph and policy checks passed. Cloud identity, migration, data recovery and operational approval remain open.

> **Operational check.** Children can inherit provider settings from a parent component. Check the effective provider before deploying across accounts. [Parent](https://www.pulumi.com/docs/iac/concepts/resources/options/parent/).

## 12. Official Pulumi references

- [Resources](https://www.pulumi.com/docs/iac/concepts/resources/)
- [Resource names and identity](https://www.pulumi.com/docs/iac/concepts/resources/names/)
- [Providers](https://www.pulumi.com/docs/iac/concepts/providers/)
- [Components](https://www.pulumi.com/docs/iac/concepts/components/)
- [Inputs and outputs](https://www.pulumi.com/docs/iac/concepts/inputs-outputs/)
- [Parent](https://www.pulumi.com/docs/iac/concepts/resources/options/parent/)
- [Provider maps](https://www.pulumi.com/docs/iac/concepts/resources/options/providers/)
- [Single provider](https://www.pulumi.com/docs/iac/concepts/resources/options/provider/)
- [Explicit dependencies](https://www.pulumi.com/docs/iac/concepts/resources/options/dependson/)
- [Protection](https://www.pulumi.com/docs/iac/concepts/resources/options/protect/)
- [Aliases](https://www.pulumi.com/docs/iac/concepts/resources/options/aliases/)
- [Retention](https://www.pulumi.com/docs/iac/concepts/resources/options/retainondelete/)
- [Delete before replacement](https://www.pulumi.com/docs/iac/concepts/resources/options/deletebeforereplace/)
- [Unit testing](https://www.pulumi.com/docs/iac/guides/testing/unit/)
- [Local commands](https://www.pulumi.com/registry/packages/command/api-docs/local/command/)
- [Destroy preview](https://www.pulumi.com/docs/iac/cli/commands/pulumi_destroy/)

[← 071](071-pulumi-foundations-architecture-stacks-programming-languages.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 072](../labs/chapter-072/) · [073 →](073-pulumi-stack-configuration-secrets-state-backends-enterprise-governance.md)
