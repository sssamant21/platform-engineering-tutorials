# Chapter 073 — Pulumi Stack Configuration, Secrets, State Backends and Enterprise Governance

[← 072](072-pulumi-resource-models-providers-components-dependency-management.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 073](../labs/chapter-073/) · [074 →](074-pulumi-automation-api-ci-cd-policy-as-code-enterprise-delivery.md)

**Part 15 — Pulumi · Chapter 073/120 · SRE/DevOps/DBRE**

## Objectives and prerequisites

A recovery team has an exported checkpoint but no stack settings file. Can it resume deployments safely? This chapter separates the inputs needed to run the program from the deployment history needed to manage existing resources. You will reject a plaintext setting, verify redaction and restore an encrypted checkpoint into an empty local backend.

Complete Chapters 071–072 first. Use Bash and Python 3.12. The optional integration exercise also needs Linux x86-64, venv, curl, tar, sha256sum and internet access for installation. It uses synthetic values and requires no cloud credentials.

## 1. Enterprise stack architecture

A project describes the program. A stack is an independently configured instance of that project. Two backends may each have a stack called dev with the same resource URNs. Verify the backend separately before trusting an export or running an update.

| Evidence | Lab value | Production check |
|---|---|---|
| Project | iac-ch073-pulumi | Approved repository revision and runtime |
| Stack | dev | Organization where applicable, project and stack |
| Configuration | environment equals lab | Owner, region, retention and approved environment |
| Backend | One private file URL per phase | URL, effective identity, access scope and history |
| Secrets provider | Disposable passphrase | Key identity, authorized principals and recovery access |
| Infrastructure identity | No cloud provider | Effective account, subscription or project and region |

A stack name does not restrict cloud permissions. Use separate deployment identities and enforce the target through the actual provider credentials. Give reviewers access to redacted evidence and reserve checkpoint writes for approved workflows.

## 2. Stack configuration and secrets

In `Pulumi.dev.yaml`, the key `iac-ch073-pulumi:environment` belongs to the project namespace. In Python, `pulumi.Config().require("environment")` fails when the setting is absent. A fallback such as lab could hide a missing configuration during an incident.

The [lab program](../labs/chapter-073/__main__.py) checks two separate properties.

~~~python
if not pulumi.runtime.is_config_secret("iac-ch073-pulumi:probe"):
    raise RuntimeError("Expected secret configuration")
probe = config.require_secret("probe")
~~~

The first check reads the runtime's secret designation. The second requires a value and wraps it as a secret Output. Calling the second alone cannot establish how the value was stored. The lab also checks the encrypted entry in the YAML file.

The CLI accepts a value through standard input when setting secret configuration. Use an approved injection mechanism, disable shell tracing and keep values out of command arguments. Transforming a secret with `apply` propagates its secret status. Inside the callback the value is available in plaintext. Avoid printing it or passing it to an untrusted process. The lab exports a derived synthetic value solely to test masking.

## 3. State backends and encryption

Rehearse recovery with an empty destination backend. Preserve the stack settings and passphrase separately from the encrypted checkpoint. In the restored stack, verify the masked output and run a fresh preview. A masked output alone cannot prove that the secrets provider still works.

The backend persists checkpoints and history. The secrets provider protects designated values. Ordinary metadata and public outputs can remain readable in an export. Restrict the entire artifact, including access to historical versions.

| Backend | Operational responsibility |
|---|---|
| Pulumi Cloud | Scope organization and stack access, review audit events and rehearse recovery under the selected service configuration |
| Self-managed object storage | Manage storage IAM, encryption, version retention, availability, lock access and tested recovery |
| Local filesystem | Restrict directory permissions and isolate concurrent users. This exercise discards all state after the run |

Serialize deployments per backend, organization, project and stack. On a lock conflict, identify the owning job and verify whether it still runs. Preserve operation records before controlled recovery. A stale CI timeout alone is insufficient evidence that the engine stopped.

## 4. Drift, refresh and lifecycle

| Operation | What it answers | Operational consequence |
|---|---|---|
| Preview | What would the program change against the recorded state? | Runs program code. A normal preview can miss external drift |
| Refresh with `--preview-only` | What differences can providers observe? | Review the proposed state changes before accepting them |
| Applied refresh | What observed values should the checkpoint record? | Can change future plans without changing source |
| Update | How should the deployment converge on the program? | Can modify, replace or delete resources |
| Stack import | Which checkpoint should this stack use? | Can overwrite the target's recorded deployment |

After an emergency hotfix, assign an owner and decide whether to preserve the change in code or revert it. Review both the state delta and the subsequent deployment preview. Verify application health independently.

## 5. Lab A — Offline governance

From the repository root, run the standard-library suite.

~~~bash
cd infrastructure-as-code/labs/chapter-073
bash run-preflight.sh
~~~

Expect the safe fixture to pass, the unsafe fixture to return 1 and 54 tests to pass. Invalid input returns 2. The backend label is synthetic. The gate checks exact control names, types, source hashes and a fixed policy baseline. These checks cannot prove IAM access, key availability, backup quality or human approval. Review updates to both the source and its hashes independently.

## 6. Lab B — Local configuration and recovery

Review [the integration runner](../labs/chapter-073/verify_local.py) before executing it. Stay in the lab directory. This subshell installs the pinned CLI and direct dependencies into temporary storage. Production builds should also lock transitive dependencies and verify package provenance.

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
  bash run-preflight.sh --native
)
~~~

The runner creates independent project directories, CLI homes and local state directories. It generates a random passphrase and a separate synthetic probe. Neither is supplied as a command argument. Only the stack root is registered. There are no cloud resources or provider plugins to install.

| Test | Required result |
|---|---|
| Set the environment label to prod on the disposable local stack | Preview stops at the identity guard |
| Set probe to a public test string without secret metadata | Preview rejects plaintext configuration |
| Inject the generated probe through stdin with `--secret` | Stack YAML contains a secure entry and the update succeeds |
| Read default JSON outputs | Environment is lab and derived is masked as `[secret]` |
| Export the deployment | Only the expected root URN is present and the derived output contains ciphertext |
| Restore into a fresh backend | Import succeeds, outputs remain masked and preview proposes no changes |

The runner checks captured CLI output, errors, source settings and exports for the literal generated values. This bounded test cannot detect every encoding or certify external log systems. The temporary directories are removed when the runner exits normally.

## 7. Lab C — Secret exposure and key recovery

Assume a deployment credential appeared in a CI log. Restrict access to logs and artifacts, revoke the exposed credential, issue a replacement and review activity during the exposure window. Preserve restricted evidence. Re-encrypting a stack cannot invalidate a leaked database password.

Before changing a secrets provider, inventory affected stacks, historical backups and recovery identities. Rehearse with an isolated copy, validate access to the replacement provider and test restoring an older backup. Keep the old recovery path available under policy until dependent backups expire or are migrated and verified. Never paste decrypted exports into tickets.

## 8. Lab D — Checkpoint recovery and DBRE handoff

The runner keeps an encrypted export and the matching stack settings separately in memory. It initializes a second dev stack in an empty backend, checks the destination, restores the settings, validates the exported scope and imports the snapshot through stdin. Both phases use the same disposable passphrase. No existing stack is targeted.

**Answer to the opening question.** Recover the matching program revision, dependency versions, stack configuration and secrets-provider access as well as the checkpoint. A checkpoint alone cannot reproduce every program input. In this lab, omitting the settings would leave the required environment and probe unavailable to the next preview.

For a production recovery, freeze updates, identify the last successful operation, preserve the current checkpoint and verify backup integrity. Compare provider targets, URNs and physical IDs with live inventory before any authorized import. Rehearse in isolation with no write access to production resources. Stop on an unexplained delete, replacement or target mismatch.

A stack import cannot restore database records. Run a separate point-in-time restore and consistency check. If an incident starts at 10:00, the latest verified transaction is from 09:56 and service returns at 10:32, measured data loss is four minutes and recovery time is 32 minutes. Against a five-minute RPO and a 30-minute RTO, the recovery meets the data-loss target and misses the time target by two minutes.

## 9. Production SRE/DBRE incidents

| Incident | Detection | Containment |
|---|---|---|
| Wrong stack selected | identity mismatch | abort |
| Wrong backend | unexpected URL | freeze |
| Wrong AWS account | caller mismatch | stop |
| Wrong Azure subscription | target mismatch | stop |
| Wrong GCP project | project mismatch | stop |
| Secrets provider key lost | decrypt failure | preserve ciphertext |
| Secret in CI log | audit alert | rotate/revoke |
| Plaintext config committed | repository scan | revoke and remove |
| State checkpoint leaked | access alert | restrict access and assess exposed credentials |
| State backend unavailable | operation error | pause |
| Concurrent update | lock conflict | identify owner |
| Stale lock after crash | update status | investigate before unlock |
| Corrupt checkpoint | parse error | recover verified backup |
| Wrong-stack import | URN mismatch | block |
| Provider version drift | unexpected preview | pin |
| Drift after hotfix | refresh delta | reconcile |
| Protected resource deletion | protection error | review |
| Unexpected DB replacement | replace diff | DBRE approval |
| RDS snapshot missing | backup check | block |
| Aurora replica lag | lag alert | stop |
| PostgreSQL PITR gap | recovery test | block |
| MongoDB election instability | stepdown | preserve quorum |
| Redis failover | p99 spike | inspect clients |
| MSK ISR shrink | replica alert | freeze |
| OpenSearch disk pressure | latency | capacity remediation |
| EKS/AKS rollout disruption | PDB failures | halt |
| Backup retention expired | compliance finding | repair policy |
| KMS permission revoked | decrypt denied | scoped recovery |
| Canary SLO regression | error budget burn | stop |
| Audit evidence missing | compliance gap | block acceptance |

## 10. Runbooks

**R1 Identity** — verify project, stack, backend, provider account and environment before preview/update.

**R2 Secret incident** — revoke/rotate, restrict state and logs, review encryption and access.

**R3 Backend outage** — freeze updates, check backend health, preserve state evidence, avoid unsafe unlock.

**R4 Lock conflict** — identify active update owner and incident ticket. Confirm the job stopped before any approved unlock.

**R5 Checkpoint recovery** — verify encrypted backup, resource URNs, provider versions and restore isolation.

**R6 DBRE stateful change** — verify PITR, backup, replica quorum, RPO/RTO and restore drill.

**R7 Drift** — review refresh impact and reconcile manual changes via approved code.

**R8 Key rotation** — inventory stacks, secrets-provider dependencies and decrypt/re-encrypt plan.

**R9 FinOps** — review retained/orphaned resources, tags, budgets and state ownership.

**R10 Post-change** — validate outputs, state protection, monitoring, SLO and handover.

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Stack/project architecture and identity | 20 |
| Configuration, secrets and encryption | 20 |
| Backend, locking and checkpoint recovery | 20 |
| Governance and change control | 15 |
| Automated tests and negative fixtures | 15 |
| SRE/DBRE incidents and runbooks | 10 |
| **Total** | **100** |

Pass >=85 with zero critical findings. Critical failures include a wrong stack/account, leaked plaintext secret, unapproved state import, unrecoverable encryption keys, missing backup or unauthorized DB replacement. Require test logs, authorized Pulumi preview, verified restore and signed approval before production acceptance.

**Validation scope** — Local configuration, secret handling and checkpoint recovery passed. Managed and object-store backends, concurrent writers, external key recovery, database restoration and production approval remain open.

> **Operational check.** Pulumi tracks secret propagation through derived outputs. Code handling plaintext inside an apply callback must avoid logging it. [Secrets handling](https://www.pulumi.com/docs/iac/concepts/secrets/).

## 12. Official Pulumi references

- [Stacks](https://www.pulumi.com/docs/iac/concepts/stacks/)
- [Configuration](https://www.pulumi.com/docs/iac/concepts/config/)
- [Secrets handling](https://www.pulumi.com/docs/iac/concepts/secrets/)
- [State and backends](https://www.pulumi.com/docs/iac/concepts/state-and-backends/)
- [Setting configuration](https://www.pulumi.com/docs/iac/cli/commands/pulumi_config_set/)
- [Stack export](https://www.pulumi.com/docs/iac/cli/commands/pulumi_stack_export/)
- [Stack import](https://www.pulumi.com/docs/iac/cli/commands/pulumi_stack_import/)
- [Stack outputs](https://www.pulumi.com/docs/iac/cli/commands/pulumi_stack_output/)
- [Refresh](https://www.pulumi.com/docs/iac/cli/commands/pulumi_refresh/)
- [Preview](https://www.pulumi.com/docs/iac/cli/commands/pulumi_preview/)
- [Changing secrets providers](https://www.pulumi.com/docs/iac/cli/commands/pulumi_stack_change-secrets-provider/)
- [Backend login](https://www.pulumi.com/docs/iac/cli/commands/pulumi_login/)
- [Python SDK configuration](https://www.pulumi.com/docs/reference/pkg/python/pulumi/)

[← 072](072-pulumi-resource-models-providers-components-dependency-management.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 073](../labs/chapter-073/) · [074 →](074-pulumi-automation-api-ci-cd-policy-as-code-enterprise-delivery.md)
