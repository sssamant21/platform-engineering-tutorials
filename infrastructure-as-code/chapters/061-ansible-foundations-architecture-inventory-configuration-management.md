# Chapter 061 — Ansible Foundations, Architecture, Inventory and Configuration Management

[← 060](060-opentofu-terragrunt-enterprise-platform-engineering-reliability-migration-capstone.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 061](../labs/chapter-061/) · [062 →](062-ansible-playbooks-roles-variables-templates-reusable-automation.md)

**Part 13 — Ansible (061–065) · Chapter 061/120**  
**Audience:** SRE, DBRE, DevOps, infrastructure and platform engineers.  
**Prerequisites** — Python 3.12 with venv, Bash, a non-root Linux user and a private working directory. On Windows use WSL2 with a Linux filesystem. This exercise pins ansible-core 2.20.12. The 2.20 series supports Python 3.12–3.14 on the controller. For Python-based tasks on managed nodes, the 2.20 support range is Python 3.9–3.14. Check the matrix again before changing the pinned release.

> **Lab scope.** Only localhost is configured. The demo writes a text file with a fictional service name and port. No daemon listens on that port, no real database is contacted and no restart occurs. Work from reviewed files in an isolated environment without production credentials. The optional inventory exercise uses two local aliases for assertion and debug tasks only.

## 1. Learning objectives

Explain how Ansible selects hosts, resolves variables and runs modules. Predict a change, verify the result, prove convergence and repair drift. Explain why a successful simulation cannot authorize a rolling database change.

## 2. Architecture and operating model

Ansible typically runs on a control node without a persistent Ansible agent on the managed hosts. The controller loads configuration and inventory, resolves the play’s host pattern and limit, then runs tasks through a connection plugin. Most POSIX modules require Python on the managed node. Linux hosts commonly use SSH. Windows automation can use WinRM or PSRP with suitable dependencies.

| Component | Role in this lab |
|---|---|
| Control node | Runs the pinned CLI and renders Jinja templates |
| Inventory | Places the explicit host `localhost` in group `sandbox` |
| Connection | Executes locally as the user who started Ansible |
| Play | Selects the sandbox and disables fact gathering and privilege escalation |
| Modules | Inspect paths, create a directory, render and verify a file |
| Handler | Prints one marker after an actual template change |

Ansible checks the host’s current condition on each run. It does not require a central resource-binding file like Terraform state. Assign one owner for each managed file or service. For example, if GitOps controls a Kubernetes manifest, avoid having Ansible repeatedly overwrite it.

## 3. Core concepts

With the local connection, the controller user runs the module. Before the exercise, compare the inventory alias and the controller account. A successful local ping confirms this Python execution path only. Test remote transport and privilege escalation separately on approved hosts.

### Inventory, variables and facts

The inventory is the set of known hosts and groups. The play pattern selects hosts and `--limit` narrows that selection. An empty selection can produce a successful command without executing tasks. Check the actual host list and recap.

Ansible loads `group_vars/all.yml` relative to the inventory here. Variables supplied through `-e` have high precedence and can change connection settings. Use reviewed inputs only. The local inventory binds the Python interpreter to `ansible_playbook_python`, so modules run with the controller’s interpreter. The play does not gather system facts. Its registered `stat` results describe the paths observed during that run.

### Tasks, modules and handlers

A playbook contains plays. Each play associates a host pattern with tasks. A module performs an operation, a collection packages plugins and related content, and a role organizes reusable tasks, defaults, handlers and templates. This exercise uses only built-in modules, named with their full `ansible.builtin` prefix.

An idempotent task leaves a compliant target unchanged. A changed template queues its handler. Multiple notifications normally run the same handler once per flush for each host. A later failure can prevent normal handler execution. If a health check requires the new service configuration to be active first, explicitly design the handler flush point and a rollback path. The demo verifies the whole file before its debug handler.

### Execution safety

The default linear strategy processes a task across the current batch before moving to the next task. `forks` bounds workers and `serial` controls batch size. Neither is a health check or a human approval gate. Restrict `become` to approved tasks. Setting `become: false` does not reduce the privileges of a controller already running as root.

Check mode predicts changes for supporting modules. Skipped tasks, registered values and tasks configured to run outside check mode can change what the preview demonstrates. Diff output may expose secrets. Use `diff: false` and `no_log: true` where appropriate and avoid debugging sensitive variables. Vault protects stored data. Decrypted values still need runtime and log protection.

## 4. Repository layout

All paths below are relative to `infrastructure-as-code/labs/chapter-061/`.

| Files | Purpose |
|---|---|
| `requirements.txt`, `ansible.cfg`, `inventory.ini` | CLI pin, defaults and explicit local target |
| `group_vars/all.yml`, `templates/service.conf.j2` | Typed demo settings and deterministic template |
| `playbooks/site.yml` | Scope checks, file management, verification and handler |
| `policy.json`, `fixtures/`, `ansible_gate.py`, `test_ansible_gate.py` | Synthetic policy and negative cases |
| `run-preflight.sh`, `verify_local.py` | Repeatable verification in a fresh temporary directory |
| `examples/`, `runbook.md`, `acceptance.md` | Diagnostics, canary design and review evidence |

## 5. Lab A — Ansible control node and inventory

Start at the repository root. Inspect the code before executing it. Use a fresh checkout owned by your user. Do not use sudo or supply inventory, connection or privilege overrides.

~~~bash
cd infrastructure-as-code/labs/chapter-061
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
export ANSIBLE_CONFIG="$PWD/ansible.cfg"
bash examples/readonly-diagnostics.sh.example
~~~

Check the configuration path, inventory graph and selected hosts. Expect exactly one host, `localhost`, in the sandbox play. Stop if another host appears or nothing matches. Syntax checking does not execute the template with the target’s actual values.

~~~bash
ansible -i inventory.ini sandbox --limit localhost -m ansible.builtin.ping
bash run-preflight.sh
~~~

The ping module verifies module execution and a usable Python interpreter. Its `pong` response is not an ICMP or database connectivity test. The runner copies selected files into a private temporary directory, checks the resolved host variables and exercises Labs B–D. The temporary managed file is removed on normal exit. The manual exercise below keeps its own file for inspection.

## 6. Lab B — Idempotence, drift and rollback

Use only a fresh disposable lab directory with no existing `sandbox` path. The following Bash subshell stops before editing a pre-existing path. All diff output here contains synthetic values.

~~~bash
(
  set -euo pipefail
  [[ ! -e sandbox && ! -L sandbox ]] || { echo "Use a fresh lab directory"; exit 1; }
  play=(ansible-playbook -i inventory.ini playbooks/site.yml --limit localhost)
  "${play[@]}" --check --diff
  [[ ! -e sandbox ]]
  "${play[@]}"
  baseline=$(sha256sum sandbox/service.conf)
  "${play[@]}"
  printf 'drift\n' > sandbox/service.conf
  "${play[@]}" --check --diff
  grep -qx drift sandbox/service.conf
  "${play[@]}"
  printf '%s\n' "$baseline" | sha256sum --check -
  "${play[@]}" -e '{"service_port":18062}'
  grep -qx 'service_port=18062' sandbox/service.conf
  "${play[@]}"
  printf '%s\n' "$baseline" | sha256sum --check -
  "${play[@]}"
)
~~~

| Step | Expected changed count | Handler marker |
|---|---:|---|
| Fresh check | 2 predicted | Absent |
| First apply | 2 | Once |
| Unchanged repeat | 0 | Absent |
| Drift preview | 1 predicted | Absent |
| Repair | 1 | Once |
| Temporary port override | 1 | Once |
| Return to inventory defaults | 1 | Once |
| Final repeat | 0 | Absent |

The first apply creates a directory with mode 0750 and a file with mode 0640. The play verifies the exact file content. A change emits `LAB_CONFIGURATION_UPDATED` without restarting anything. The JSON extra variable preserves the integer type. The next run omits that override and returns to port 18061. The automated runner also changes and restores the copied group variable directly. A matching checksum verifies bytes. Verify permissions independently.

### What if only permissions change?

The automated lab changes directory mode 0750 to 0700 and file mode 0640 to 0600 without editing any text. The intended group loses access even though the checksum still matches. Check mode should predict two changes and leave the restricted modes in place. Applying should restore both modes, preserve the checksum and emit the handler marker once. The next run should report zero changes.

The template task manages both content and file permissions. A file mode correction can therefore notify its handler. Before replacing the debug handler with a service restart, decide which changes actually require that disruption.

## 7. Lab C — Automated policy tests

~~~bash
bash run-preflight.sh --policy-only
~~~

The fixture uses `inventory_file` for the approved filename and `inventory` for the control declarations. The expected fixture returns 0, an unsafe declaration returns 1, and invalid input or usage returns 2. The tests remove controls, weaken the policy and substitute incorrect types.

The Python fixture gate checks declarations only. The full runner separately verifies the exact lab inventory, rejects unsafe inputs and linked destinations, checks the Ansible recap and compares file contents and modes. These guards assume trusted playbooks, plugins, CLI binaries and a private working directory. Never use them to execute untrusted code.

## 8. Lab D — Design a two-phase database rollout

The example in `examples/production-rolling.yml.example` uses assertions and debug output. The runner tests it with local inventory aliases. A variable claiming approval cannot authenticate an approver. Require a separate protected decision in the real change system.

### Verify the selected host

The local aliases `canary` and `peer` both point to the controller. Choosing just one host is insufficient. The selected name must match the reviewed canary. The example checks `ansible_play_hosts_all` because `serial: 1` can make the current batch contain one host even when the play selects both.

Run this exercise from the lab directory. Both commands use the same simulated declarations. The first must reject `peer` for the expected reason. The second should report two successful tasks and zero changes for `canary`.

~~~bash
(
  set -euo pipefail
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  printf '[database]\ncanary ansible_connection=local\npeer ansible_connection=local\n' > "$work/review.ini"
  flags='{"change_approved":true,"dbre_approved":true,"backup_verified":true,"replica_health_verified":true}'
  review=(ansible-playbook -i "$work/review.ini" examples/production-rolling.yml.example -e "$flags")
  if "${review[@]}" --limit peer > "$work/peer.log" 2>&1; then
    echo "Unexpected peer acceptance" >&2
    exit 1
  fi
  grep -q 'Canary scope or declaration missing' "$work/peer.log"
  "${review[@]}" --limit canary | tee "$work/canary.log"
  grep -Eq '^canary +: ok=2 +changed=0 +unreachable=0 +failed=0' "$work/canary.log"
)
~~~

### Apply the lesson to a real change

1. Select one approved canary by identity and current role. Confirm inventory, backup restore evidence, quorum, replication, available capacity and rollback owner. Do not assume inventory order identifies a safe replica.
2. Validate the candidate configuration with the service’s supported validator. Apply only to the canary. Determine whether the setting needs a reload or restart. Wait for readiness and measure client errors, latency and replication against the agreed thresholds.
3. Stop if any check fails. Restore the reviewed configuration where compatible and verify service health. Obtain separate approval before another invocation targets the remaining hosts in bounded batches. Recheck actual roles and health between batches.

For PostgreSQL, confirm recovery and replication before changing a standby. Preserve a voting majority for MongoDB. Avoid taking a Redis primary and its replica down together. For Kafka, compare in-sync replicas with the configured minimum. For Elasticsearch, review shard allocation, disk pressure and recovery capacity before a rolling restart.

## 9. Production incidents and troubleshooting

| Failure | Detection | Investigation | Safe response |
|---|---|---|---|
| Wrong inventory | unexpected host targets | `--list-hosts` | abort and restrict limit |
| SSH authentication failure | UNREACHABLE | identity/sshd/network | restore scoped access |
| Privilege escalation denied | permission error | become rules | request least privilege |
| Variable precedence error | wrong config | hostvars and group_vars | fix override source |
| Template syntax error | Jinja failure | check-mode render with representative inputs | repair and test |
| Non-idempotent shell task | repeated changed | task design | replace with module |
| Handler restart storm | service disruption | notifications/serial | canary and rollback |
| Secrets leaked in diff | CI alert | logs/artifacts | revoke/rotate |
| Ansible collection mismatch | module missing | requirements/version | pin and reinstall |
| Python interpreter mismatch | module failure | remote interpreter | set approved interpreter |
| PostgreSQL outage | DB health alert | restart/replication | stop rollout, DBRE |
| MongoDB election storm | primary changes | rolling strategy | preserve majority |
| Redis cache unavailability | latency/errors | failover/restarts | stop parallel restarts |
| Kafka ISR reduction | under-replicated partitions | broker health | freeze rollout |
| Elasticsearch slow search | queue/IOPS | storage/shard pressure | pause disruptive changes |
| Kubernetes GitOps drift | reconciliation loop | ownership | choose single writer |

## 10. Operational runbooks

**R1 Preflight:** pin toolchain/collections, validate inventory, `--list-hosts`, syntax-check, check mode, change approval and backups.

**R2 Authentication:** stop rollout, diagnose SSH/WinRM identity and privilege, restore scoped access without broad credentials.

**R3 Idempotence:** reproduce twice in sandbox, inspect changed status and module semantics, repair convergence.

**R4 Drift:** compare Git desired state to host, isolate unauthorized changes, review diff, reconcile by approved playbook.

**R5 DBRE change:** check quorum, replication, backup/PITR, connection pool and service SLO; use canary and serial rollouts.

**R6 Secret incident:** restrict access to affected logs and artifacts, preserve evidence under incident policy, revoke and rotate the exposed secret, then audit access.

**R7 Rollback:** stop further hosts, restore last known-good config, validate health, document partial completion.

**R8 Post-change:** verify SLO, logs, config checksum, backup status, owner sign-off and incident notes.

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Architecture, inventory and scoping | 20 |
| Playbooks, modules, variables and templates | 20 |
| Idempotence, check mode and drift recovery | 20 |
| Security, secrets and privilege controls | 15 |
| Automated tests and failure cases | 10 |
| SRE/DBRE scenarios, runbooks and handover | 15 |
| **Total** | **100** |

Pass >=85/100 and zero critical findings. Critical failures: wrong production target, leaked secret, uncontrolled restart, unapproved DB change or untested recovery. Publication and authored tests do not equal operational acceptance.

## 12. Exit criteria

Submit local playbook output, second-run idempotence evidence, negative tests, inventory scope proof, incident simulation record and reviewed runbook. Live multi-host, cloud and DBRE acceptance remain pending.

### Official Ansible references

- [Play host lists and batch variables](https://docs.ansible.com/projects/ansible/latest/reference_appendices/special_variables.html)
- [Controller and target Python support](https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html)
- [Inventory and group variables](https://docs.ansible.com/projects/ansible/latest/inventory_guide/intro_inventory.html)
- [Check mode and diff](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Handler notification and execution](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_handlers.html)
- [Strategies and serial batches](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_strategies.html)
- [Variable precedence](https://docs.ansible.com/projects/ansible/latest/reference_appendices/general_precedence.html)
- [Local connection identity](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/local_connection.html)
- [Ping module](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/ping_module.html)
- [Template module](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/template_module.html)
- [Vault and data at rest](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html)
- [Privilege escalation](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_privilege_escalation.html)

> **Operational check.** Modules without check mode support do not simulate changes. Confirm idempotence with a second isolated run. [Check mode and diff](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html).

[← 060](060-opentofu-terragrunt-enterprise-platform-engineering-reliability-migration-capstone.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 061](../labs/chapter-061/) · [062 →](062-ansible-playbooks-roles-variables-templates-reusable-automation.md)
