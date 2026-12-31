# Chapter 071 — Pulumi Foundations, Architecture, Stacks and Infrastructure as Code with Programming Languages

[← 070](070-cloudformation-bicep-enterprise-multi-cloud-automation-reliability-capstone.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 071](../labs/chapter-071/) · [072 →](072-pulumi-resource-models-providers-components-dependency-management.md)

**Part 15 — Pulumi · Chapter 071/120 · Enterprise SRE/DevOps/DBRE**

## Learning objectives and prerequisites

By the end of this lab you can trace a Python resource declaration to its checkpoint, explain a no-op update and show why a successful preview can miss a missing file. Use a trusted Linux x86-64 sandbox with Python 3.12, venv, Bash, curl, tar and sha256sum. No cloud account or Docker daemon is needed.

## 1. Architecture and operational model

Suppose a Python loop declares one queue per tenant. The language host runs the loop and the SDK registers each queue with the engine. The engine compares the resulting graph with the stack checkpoint and asks providers to calculate differences. During an update, providers perform the required operations and Pulumi records the results. A loop that calls a cloud API directly bypasses that resource lifecycle and can run even during preview.

Use stable tenant keys in logical names. Index-based names can silently change which tenant a resource represents when the list is reordered. TypeScript, JavaScript, Go, .NET and Java can express the same model. Pulumi YAML offers a declarative alternative.

| Layer | Example in this project | What to inspect |
|---|---|---|
| Project and runtime | `Pulumi.yaml` selects Python and .venv | Working directory and interpreter |
| SDK | `pulumi_command.local.Command` | Logical name, inputs and options |
| Engine | Preview, update and destroy | Operations and dependency order |
| Provider | Command plugin 1.3.0 | Executes a process on the runner |
| Backend | Private file URL | Stack checkpoint, history and access |

## 2. Stacks, configuration and backends

A project defines the program. A stack is one instance with separate configuration and state. Here the project is `iac-ch071-pulumi`, the stack is `dev`, and the configuration value for `environment` is `lab`. The program requires that exact combination. Two stacks can still target the same cloud account or external system. Verify the backend, organization where applicable, project, stack, provider identity and region independently.

Pulumi Cloud and self-managed backends store state. A secrets provider protects values marked secret. A passphrase does **not** encrypt every field of a local checkpoint. Protect storage, backups and exports separately. Use secret configuration and `Config.require_secret` for sensitive inputs. Derived outputs propagate secret status, but application logging and shell commands can still disclose plaintext. Never print values inside a transformation.

## 3. Inputs, outputs and dependencies

Compare the checkpoint with the file the command created. In this exercise the marker can disappear while the refresh preview shows no changes. Verify the filesystem separately before declaring convergence. Choose an explicit repair only after checking ownership and the affected path.

An input can be a plain value or an output whose value will become available later. Passing one resource's output to another resource records a dependency. In [the program](../labs/chapter-071/__main__.py), the provider returns stdout as an output. This expression removes whitespace before exporting the relative path.

~~~python
pulumi.export("marker", marker.stdout.apply(lambda path: path.strip()))
~~~

The callback may be skipped during preview when the value is unknown. Keep resource registration outside callbacks and use `depends_on` for dependencies that have no data flow. A Pulumi URN identifies a logical resource in a stack. A provider ID identifies the managed object. When renaming a resource, evaluate aliases and inspect the preview for replacement.

Use `protect=True` in Python resource options to block Pulumi deletion, including a replacement that requires deletion. This cannot stop an external administrator. With `ignore_changes`, updates may reuse old state values for ignored inputs. Refresh and review external changes before updating to avoid overwriting them.

**Design exercise.** Sketch a database that consumes subnet IDs and a key ID. Connect monitoring to its endpoint. Identify which references establish ordering, which credentials must remain secret and how you would prove the replica is ready before redirecting clients. Dependency order alone cannot establish replication health.

## 4. Lab A — Run an isolated stack

From the repository root, run the offline suite first. It uses only the standard library.

~~~bash
cd infrastructure-as-code/labs/chapter-071
bash run-preflight.sh
~~~

Expect a simulated approval, an intentional denial of the unsafe fixture and 55 passing tests. For the optional native run, stay in the lab directory. Review the scripts before executing them. Use a fresh Bash subshell with internet access for installation.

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
  export CH071_PLUGIN_ARCHIVE="$tools/command.tgz"
  curl -fsSL https://github.com/pulumi/pulumi-command/releases/download/v1.3.0/pulumi-resource-command-v1.3.0-linux-amd64.tar.gz -o "$CH071_PLUGIN_ARCHIVE"
  bash run-preflight.sh --native
)
~~~

[The runner](../labs/chapter-071/verify_local.py) verifies the plugin archive, creates a temporary project, CLI home, local backend and random passphrase, and omits inherited cloud credentials. The CLI and direct Python dependencies are pinned. For production, lock transitive dependencies and verify package provenance too. The temporary directory isolates state but provides no security boundary for untrusted code.

| Operation | Expected observation |
|---|---|
| Login and initialize dev | Backend URL matches the fresh state directory |
| Preview | No marker exists |
| Update and export | Stack, command provider and command appear in state. Outputs identify lab and sandbox/marker.txt |
| Repeat preview and update | No planned changes. File contents and modification time remain unchanged |
| Remove the file and preview refresh | The provider reports no changes even though a filesystem check proves the file is absent |
| Recreate the expected file and destroy | The delete command removes the file and the command disappears from state |

**Why did refresh miss the deletion?** This command runs a script. It has no read operation that validates the file's continued existence. The stored output is a path, not a health check. The runner explicitly restores the marker before testing deletion. A production system should use a provider with suitable read semantics and independent service probes.

## 5. Lab B — Test the governance boundary

Inspect [the policy](../labs/chapter-071/policy.json). Change a copy of the safe fixture in memory and verify that a numerical truth value is rejected.

~~~bash
python3 - <<'PY'
from test_pulumi_gate import SAFE, POLICY, validate
SAFE["dbre"]["dbre_approved"] = 1
issues = validate(SAFE, POLICY)
if "invalid dbre.dbre_approved" not in issues:
    raise SystemExit("expected DBRE denial")
print(issues)
PY
~~~

The gate compares the policy with a fixed baseline, checks source hashes and requires exact fields and Boolean values. The backend label and approvals are synthetic. A passing fixture cannot prove IAM access, encryption, backup quality or human approval. Anyone able to change both the gate and the hashes can bypass this check. Protect review and execution independently.

## 6. Lab C — Recovery tabletop

A primary database appears as a replacement after a failed update. Freeze writers to the stack, identify the last operation owner and preserve the checkpoint, event history and provider IDs. Compare live inventory with the expected URNs and review a refresh preview. An applied refresh changes state and can change the next update. It does not rewrite source code.

Rehearse checkpoint recovery in isolation with restricted exports, compatible secrets access and verified target mappings. Stack import loads a deployment checkpoint. Resource import adopts an existing object. Neither restores database rows. Require a separate restore test, recovery point and elapsed recovery time before approving database work. If a secret leaked, revoke it and inspect logs and historical artifacts before resuming.

## 7. Enterprise delivery workflow

1. Verify repository revision, dependency lock and provider plugin provenance.
2. Select backend, organization/project/stack and cloud identity, then fail on mismatches.
3. Resolve encrypted secrets through approved provider, then enforce least privilege.
4. Run unit tests, policy gate, lint and `pulumi preview --diff`.
5. Review creates, updates, replacements and deletes, then require SRE/DBRE approvals.
6. Verify backups/PITR, restore tests, replica quorum, capacity and error budgets.
7. Deploy canary with concurrency and blast-radius controls.
8. Validate SLO, audit trail, stack outputs and drift, then hand over operational evidence.

## 8. Production SRE/DBRE incident scenarios

| Incident | Detection | Containment |
|---|---|---|
| Wrong Pulumi stack | stack identity mismatch | abort |
| Wrong backend | state URL mismatch | stop |
| Leaked config secret | CI audit | rotate/revoke |
| State backend outage | failed preview | freeze |
| State lock conflict | concurrent operation | identify owner |
| Provider plugin mismatch | version diff | pin and rebuild |
| SDK supply-chain issue | checksum finding | quarantine |
| Preview differs from update | resource drift | halt and re-preview |
| Protected resource deletion | protection failure | investigate |
| Unapproved destroy | change-policy alert | block |
| Unexpected replacement | diff contains replace | DBRE review |
| RDS failover | connection errors | assess replicas/PITR |
| Aurora replica lag | replication alarm | stop rollout |
| PostgreSQL connection saturation | pool alert | capacity gate |
| MongoDB primary stepdown | election alert | preserve quorum |
| Redis failover | p99 regression | client health gate |
| MSK broker replacement | ISR shrink | halt |
| OpenSearch shard pressure | disk/latency | capacity plan |
| EKS workload disruption | PDB errors | adjust rollout |
| AKS node drain blocked | pod eviction failure | halt |
| Backup validation failed | restore checksum | block stateful change |
| State corruption | checkpoint inconsistencies | freeze and verify inventory |
| Drift after hotfix | refresh delta | reconcile owner |
| Policy pack bypass | missing approval | reject |
| Provider rate limiting | 429 errors | bounded retry |
| Orphaned cloud resource | cost drift | owner cleanup |
| Output contains secret | sensitive log | rotate/redact |
| Canary SLO regression | error budget burn | stop rollout |

## 9. Production runbooks

**R1 Stack identity** — inspect `pulumi stack`, backend URL, project, organization, environment and cloud account.

**R2 Secrets** — revoke leaked credentials, review config encryption, restrict outputs and audit access.

**R3 Preview/change approval** — review replacement/deletion, resource protection, provider upgrades and approvals.

**R4 State lock/outage** — preserve logs, identify active operation and avoid manual lock/state surgery.

**R5 Drift** — review `pulumi refresh --preview-only` where supported by installed CLI, then reconcile manual changes safely.

**R6 DBRE change** — verify PITR, backup, replica/quorum, RPO/RTO and restore evidence before updates.

**R7 Failed update** — inspect stack events, provider error, last-known-good checkpoint and recovery options.

**R8 Identity/permissions** — validate least-privilege provider credentials and target account before retry.

**R9 FinOps** — inventory orphaned resources, provider SKUs, tags, budgets and ownership.

**R10 Post-change** — validate SLO, backup, stack outputs, state encryption, monitoring and handover.

## 10. 100-point acceptance

| Domain | Points |
|---|---:|
| Pulumi architecture, engine and providers | 20 |
| Stacks, state, configuration and secrets | 20 |
| Executable local program and resource graph | 15 |
| Governance, preview and CI/CD controls | 15 |
| Automated tests and negative fixtures | 15 |
| SRE/DBRE incidents, runbooks and DR | 15 |
| **Total** | **100** |

Pass >=85 with zero critical findings. Critical failures include wrong stack/account, unauthorized destroy/replacement, plaintext secret, corrupt/unrecoverable state, missing backup or unapproved database operation. Require signed reviewer evidence and actual native CLI logs for production acceptance.

**Validation scope** — Offline tests and the disposable local lifecycle passed. Cloud integration, secret recovery, database restoration and production approval remain open.

> **Operational check.** Passing an output as another resource’s input lets Pulumi track the dependency. Keep that relationship intact. [Inputs and outputs](https://www.pulumi.com/docs/iac/concepts/inputs-outputs/).

## 11. Official Pulumi references

- [Pulumi architecture](https://www.pulumi.com/docs/iac/concepts/)
- [Projects](https://www.pulumi.com/docs/iac/concepts/projects/)
- [Stacks](https://www.pulumi.com/docs/iac/concepts/stacks/)
- [Configuration](https://www.pulumi.com/docs/iac/concepts/config/)
- [State and backends](https://www.pulumi.com/docs/iac/concepts/state-and-backends/)
- [Secrets](https://www.pulumi.com/docs/iac/concepts/secrets/)
- [Inputs and outputs](https://www.pulumi.com/docs/iac/concepts/inputs-outputs/)
- [Resource protection](https://www.pulumi.com/docs/iac/concepts/resources/options/protect/)
- [Ignoring changes](https://www.pulumi.com/docs/iac/concepts/resources/options/ignorechanges/)
- [Aliases](https://www.pulumi.com/docs/iac/concepts/resources/options/aliases/)
- [Preview](https://www.pulumi.com/docs/iac/cli/commands/pulumi_preview/)
- [Update](https://www.pulumi.com/docs/iac/cli/commands/pulumi_up/)
- [Refresh](https://www.pulumi.com/docs/iac/cli/commands/pulumi_refresh/)
- [Destroy](https://www.pulumi.com/docs/iac/cli/commands/pulumi_destroy/)
- [Stack export](https://www.pulumi.com/docs/iac/cli/commands/pulumi_stack_export/)
- [Stack import](https://www.pulumi.com/docs/iac/cli/commands/pulumi_stack_import/)
- [Stack initialization](https://www.pulumi.com/docs/iac/cli/commands/pulumi_stack_new/)
- [Plugin installation](https://www.pulumi.com/docs/iac/cli/commands/pulumi_plugin_install/)
- [Local command provider](https://www.pulumi.com/registry/packages/command/api-docs/local/command/)
- [Python runtime](https://www.pulumi.com/docs/iac/languages-sdks/python/)
- [CLI installation](https://www.pulumi.com/docs/install/)

[← 070](070-cloudformation-bicep-enterprise-multi-cloud-automation-reliability-capstone.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 071](../labs/chapter-071/) · [072 →](072-pulumi-resource-models-providers-components-dependency-management.md)
