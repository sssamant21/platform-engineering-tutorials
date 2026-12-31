# Chapter 062 — Ansible Playbooks, Roles, Variables, Templates and Reusable Automation

[← 061](061-ansible-foundations-architecture-inventory-configuration-management.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 062](../labs/chapter-062/) · [063 →](063-ansible-advanced-execution-error-handling-delegation-rolling-operations.md)

**Part 13 — Ansible · Chapter 062/120 · Enterprise SRE/DBRE track**

## Outcomes and prerequisites

Use two playbooks to manage one local configuration file. Predict which value reaches the template, prove that a second run leaves the file alone, then repair drift and test a failed update. The lab never starts a service or connects to a database.

Use Bash and Python 3.12 on Linux or WSL2 in a private, disposable Linux directory. Use a regular account and a trusted checkout. The lab pins `ansible-core` 2.20.12 and uses built-in modules. The pin covers the engine only. Production builds should also lock dependencies and any additional collections.

## Architecture and ownership

| Component | Responsibility |
|---|---|
| Terraform or OpenTofu | Provision hosts and supply reviewed inventory data |
| Control node | Load configuration, resolve variables and render Jinja templates |
| Play | Select the inventory group and sequence work |
| Role | Define reusable settings, tasks, checks and change notifications |
| Managed host | Store the resulting file. Here the controller also acts as the host |
| GitOps controller | Reconcile the Kubernetes objects assigned to it |

Assign one writer to each resource. For example, if GitOps owns a ConfigMap, keep it outside this role.

## Playbooks, roles and precedence

Compare the two role invocations. The reuse play supplies service_port 18064. The JSON extra variable sets it to 18065 for that invocation. Run the site play again and compare the rendered file with the original checksum. Check a second run for zero changes before treating the repair as complete.

A playbook contains a list of plays. In [site.yml](../labs/chapter-062/playbooks/site.yml), the play targets the group `sandbox` and loads `service_config` statically under `roles`. The [second play](../labs/chapter-062/playbooks/reuse.yml) loads it at execution time with `ansible.builtin.include_role`. A syntax check alone cannot exercise the dynamic path.

Follow one setting through the role. Each row below adds a source to the rows above it. These are the four sources exercised here, in increasing precedence.

| Source | Effective port | How to observe it |
|---|---:|---|
| Role defaults in `defaults/main.yml` | 18060 | Runner omits inventory service settings |
| Inventory in `group_vars/all.yml` | 18062 | Run the static play |
| Play variable in `reuse.yml` | 18064 | Run the dynamic play |
| JSON extra variable | 18065 | Pass the override to the dynamic play |

Keep settings intended for callers in defaults. Role variables in `vars/main.yml` have higher precedence than inventory and play variables. Avoid putting tunable defaults there. Extra variables have the highest variable precedence. Restrict who can supply them. The JSON form preserves the integer type while `-e service_port=18065` supplies a string.

### From a variable to a verified file

1. `ansible.cfg` adds the project roles directory to the search path. The role metadata declares dependencies. The lab role needs no other role.
2. `tasks/main.yml` checks local scope, a lowercase service identifier, the expected owner label and an integer port from 1024 through 65535. A loop checks the two text inputs with a named loop variable to avoid collisions with a caller's `item`.
3. The role rejects linked destinations, then uses `ansible.builtin.file` to maintain directory mode `0750`. These checks assume exclusive use of the workspace. They cannot prevent concurrent path replacement.
4. `ansible.builtin.template` finds `service.conf.j2` under the role's templates directory. For a content update, `validate` passes a temporary candidate at `%s` to the Python validator in `files/`. The validator checks the demo format and compares the service name and port with the effective role inputs before replacing the file. The owner must match the fixed lab value. This local example uses the controller’s Python and role paths. On remote hosts, provide a trusted validator and interpreter available on the target. The destination mode is `0640`. The owner label inside the file has no effect on Unix ownership.
5. On apply, the role reads back the nonsecret file and compares every line. The template task notifies a handler when it reports a change. Repeated notifications to the same handler coalesce before a flush. The handler prints `LAB_CONFIGURATION_UPDATED` on apply and performs no restart. Repairing only the directory does not notify it.

The dynamic play wraps the role in a block. An ordinary failed task enters `rescue`, which explicitly fails again so automation sees the error. The `always` section reports the attempt. Invalid task definitions and unreachable hosts can bypass both sections. The validator protects the previous file when a new candidate fails validation. A later readback failure requires a separate recovery decision. Earlier successful tasks can still persist.

## Lab A — Inspect the controller and targets

Start at the repository root. Keep this shell open for Lab B.

~~~bash
cd infrastructure-as-code/labs/chapter-062
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
export ANSIBLE_CONFIG="$PWD/ansible.cfg"
bash examples/readonly-diagnostics.sh.example
bash run-preflight.sh
~~~

Check the configuration path, inventory graph and host list. Stop unless the only target is `localhost` in `sandbox` with a local connection. The runner uses its own temporary copy. The manual steps below use the current checkout. A local connection executes as the controller user. Setting `become: false` cannot remove privileges the account already has.

Use diff only for these public sample values. Ansible Vault protects encrypted data at rest. Protect decrypted values in memory, files and logs separately. Use restricted secret sources, `no_log: true` and `diff: false` for sensitive tasks and avoid debugging registered secrets.

## Lab B — Predict, apply and repair

Use a fresh checkout without a sandbox directory. The subshell stops if the path is already present. It leaves the final demo file for inspection.

~~~bash
(
  set -euo pipefail
  [[ ! -e sandbox && ! -L sandbox ]] || exit 1
  site=(ansible-playbook -i inventory.ini playbooks/site.yml --limit localhost)
  reuse=(ansible-playbook -i inventory.ini playbooks/reuse.yml --limit localhost)
  "${site[@]}" --check --diff
  [[ ! -e sandbox ]]
  "${site[@]}"
  cat sandbox/service.conf
  baseline=$(sha256sum sandbox/service.conf)
  "${site[@]}"
  printf '%s\n' '# simulated drift' >> sandbox/service.conf
  "${site[@]}" --check --diff
  grep -Fx '# simulated drift' sandbox/service.conf
  "${site[@]}"
  printf '%s\n' "$baseline" | sha256sum --check -
  "${reuse[@]}"
  grep -Fx 'service_port=18064' sandbox/service.conf
  "${reuse[@]}" -e '{"service_port":18065}'
  grep -Fx 'service_port=18065' sandbox/service.conf
  "${site[@]}"
  printf '%s\n' "$baseline" | sha256sum --check -
  "${site[@]}"
)
~~~

| Stage | Expected changes | Evidence |
|---|---:|---|
| First check | 2 predicted | No directory created |
| First apply | 2 | Directory and file created, one handler message |
| Immediate repeat | 0 | No handler message |
| Drift check | 1 predicted | Added comment still exists |
| Repair | 1 | Original checksum restored |
| Dynamic play, override, then static play | 1 per run | Port moves through 18064, 18065 and 18062 |
| Final repeat | 0 | Stable configuration |

Check mode depends on module support. It skips the applied-file readback here. An actual sandbox apply tests candidate validation and the resulting bytes. If the repeat changes, inspect the task name, effective variables, permissions and any changing template fields such as timestamps.

## Lab C — Distinguish declarations from execution

~~~bash
bash run-preflight.sh --policy-only
~~~

This runs the JSON gate and unit tests without launching a playbook. Expect the safe fixture to pass and the unsafe fixture to be denied. The gate uses `inventory_file` for the filename and `inventory` for the control declarations. It cannot inspect actual host health or authenticate approval.

### A valid port can still be wrong

The dynamic play requests port 18064. Suppose someone accidentally hardcodes 18066 in the template. Both are valid ports. A range check alone would let the incorrect file replace the previous configuration. A readback assertion could then detect the mismatch only after installation.

The preflight starts with the static play’s known-good file on port 18062. In a temporary copy, it runs the dynamic play against each of these template changes.

| Candidate change | Reason to reject |
|---|---|
| Append `unknown_key=bad` | The file contains an unexpected setting |
| Hardcode port 18066 | The port differs from the effective play variable |
| Hardcode `other-service` | The service name differs from the inventory value |

For each case, look for `INVALID_DEMO_CONFIGURATION`, the rescue marker `ROLE_FAILED_REVIEW_DESTINATION` and the final marker `ROLE_ATTEMPT_FINISHED`. The command must fail with zero changes, no update handler and the original checksum and permissions intact. The runner restores the template and requires another zero-change run. The unchanged file demonstrates prevention of an invalid write. No automatic rollback took place.

The full runner also rejects invalid input types, linked paths and incorrect inventories. Use reviewed automation in an isolated environment. Protect production approvals independently of these local checks.

## Lab D — Design a database canary

Review `examples/rolling-db.yml.example`. The runner simulates two inventory aliases locally. The play requires the complete selected host list to equal `[canary]`. A limit selecting only `peer` must fail even if all four declarations are true. The runner also rejects both aliases together, a redirected host and a privilege override. The setting `serial: 1` controls batch size and cannot establish host identity. Boolean flags simulate declarations only.

For a PostgreSQL exercise, identify a replica, confirm the setting supports reload, record a recovery point and verify restore evidence. Record baseline replication lag, connection headroom, error rate and latency against agreed thresholds. Require independent DBRE approval for one canary. After the hypothetical reload, verify the effective setting, pending restart status and health over the agreed observation window. Stop on a failed check or missing telemetry. Restore the reviewed previous value, reload if appropriate and recheck. Record a separate decision before expanding scope.

## Failure injection and troubleshooting

| Incident | Signal | Diagnosis | Containment |
|---|---|---|---|
| Wrong inventory | unexpected targets | list-hosts | stop and limit |
| Role not found | missing role | roles_path | pin location |
| Undefined variable | templating failure | defaults/inventory | fix contract |
| Variable precedence surprise | wrong rendered config | inventory/extra vars | remove unsafe override |
| Jinja escaping bug | invalid config | rendered output | template test |
| Handler restart storm | availability drop | notifications | change-only handler |
| Non-idempotent task | changed every run | task semantics | use module |
| Check mode misleading | differs from apply | module support | sandbox apply |
| Secrets in diff | CI leakage | artifact/log ACL | rotate/revoke |
| Privilege escalation | become denied | RBAC/sudo | least privilege |
| PostgreSQL reload outage | connection errors | PG logs/replication | stop and DBRE |
| MongoDB election storm | primary churn | replica health | one member at time |
| Redis failover | p99 spike | replication/pool | pause |
| Kafka ISR shrink | URP rises | broker status | freeze rollout |
| Elasticsearch IO pressure | search latency | shard/disk | defer restart |
| GitOps double ownership | repeated drift | controller audit | assign owner |

## Runbooks

**R1 Preflight** — pin Ansible/collections, review inventory/targets, syntax, check mode, backups, ticket and owner.

**R2 Variable incident** — inspect precedence and rendered config without revealing secrets. restore reviewed values.

**R3 Role failure** — verify role path, FQCN, handlers and dependencies. test in sandbox.

**R4 Idempotence/drift** — compare first/second runs, inject drift, reconcile and verify checksum.

**R5 DBRE change** — ensure quorum, PITR, replica lag, SLO and serial canary approval.

**R6 Secret incident** — revoke credentials, restrict logs, rotate and audit.

**R7 Partial rollout** — stop further batches, restore last-good config, check service and record changed hosts.

**R8 Post-change** — validate service SLO, drift, checksums, backups and handover.

## 100-point acceptance

| Domain | Points |
|---|---:|
| Playbook/role architecture and contracts | 20 |
| Inventory, variables and precedence | 15 |
| Templates, handlers and idempotence | 20 |
| Security, secrets and scope | 15 |
| Automated tests and negative cases | 15 |
| SRE/DBRE incidents and runbooks | 15 |
| **Total** | **100** |

Pass with at least 85 points with no critical findings (wrong production target, leaked secret, unapproved DB restart, missing backup or uncontrolled privileged action). Retain inventory proof, syntax output, first and second playbook runs, drift correction, policy tests, DBRE game-day record. **Authored files are not evidence of live execution.**

> **Operational check.** Multiple notifications normally cause a handler to run once per flush. Explicit flushing can cause it to run again later. [Handlers](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_handlers.html).

## Official Ansible references

- [Role layout and defaults](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_reuse_roles.html)
- [Variable precedence](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_variables.html)
- [Handlers](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_handlers.html)
- [Blocks and failure handling](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_blocks.html)
- [Loops](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_loops.html)
- [Check mode and diff](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Template validation](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/template_module.html)
- [Play host lists and batch variables](https://docs.ansible.com/projects/ansible/latest/reference_appendices/special_variables.html)
- [Execution strategies](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_strategies.html)
- [Ansible Vault](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html)
- [Python version support](https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html)
- [Dynamic role inclusion](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/include_role_module.html)
- [Precedence rules](https://docs.ansible.com/projects/ansible/latest/reference_appendices/general_precedence.html)

[← 061](061-ansible-foundations-architecture-inventory-configuration-management.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 062](../labs/chapter-062/) · [063 →](063-ansible-advanced-execution-error-handling-delegation-rolling-operations.md)
