# Chapter 064 — Ansible Security, Vault, Dynamic Inventory and Enterprise Automation Governance

[← 063](063-ansible-advanced-execution-error-handling-delegation-rolling-operations.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 064](../labs/chapter-064/) · [065 →](065-ansible-enterprise-automation-security-operations-disaster-recovery-capstone.md)

**Part 13 — Ansible · Chapter 064/120 · Enterprise SRE/DBRE**

## Outcomes and prerequisites

Learn how to verify automation targets, consume encrypted data without printing it and stop a rollout before a tenant boundary is crossed. Complete Chapters 061–063 first. Use Bash, Python 3.12 and a private Linux or WSL2 checkout with a regular account. The lab uses ansible-core 2.20.12 and two aliases on the same computer. It needs no cloud account, database or real credential.

## 1. Reference architecture

A deployment request should answer four questions before a runner receives credentials.

| Question | Evidence | Stop when |
|---|---|---|
| What code will run? | Reviewed commit, pinned dependencies and verified execution image digest | Artifact or configuration differs from the approval |
| Who can run it? | Short-lived runner identity, scoped role and protected workflow | Untrusted pull request or excessive permissions |
| Which resources can change? | Reviewed discovery source, account, region, tenant, stable IDs and snapshot digest | Missing, extra, stale or reassigned target |
| How will we recover? | Canary decision, health thresholds, tested restore and rollback owner | Missing telemetry, failed recovery drill or lost quorum margin |

Separate the author, reviewer and deployment identity. Have the DBRE approver confirm the maintenance window, failure budget and recovery evidence. Bind approval to the code, execution environment, inventory and change ticket. Reapprove any change in scope.

## 2. Ansible Vault and the secret lifecycle

Vault encrypts data at rest. Once decrypted, a value may reach a module, process, file, plugin or log. Protect the controller and restrict who can change inventory, playbooks and callbacks. Never pass a literal credential in command arguments.

| Mechanism | Use | Operational consequence |
|---|---|---|
| Encrypted file | Protect an entire variables file | Decrypt to load it. Use `ansible-vault rekey` to change its Vault password |
| Encrypted variable | Keep surrounding YAML readable | Names and adjacent content remain visible. Re-encrypt individual values when changing passwords |
| External secret manager | Retrieve a scoped secret at runtime | Control access, audit retrieval and test expiration and renewal |

A Vault ID such as `lab@prompt` pairs a label with a password source. By default a label guides password selection. The lab enables `vault_id_match = True` and tests labeled ciphertext with a mismatched label. Labels alone cannot authorize access. Use separate passwords and identities across trust boundaries.

Use `no_log: true` on tasks that handle sensitive values and `diff: false` where a diff could reveal them. Avoid printing registered results, storing secret facts in caches or enabling debug tracing. These controls cannot protect against a compromised runner. Review editor backups and temporary storage as well.

**Rekeying and rotation serve different purposes.** If someone copied an encrypted database password and its Vault password yesterday, rekeying today's file leaves yesterday's copy readable. Rotate the database credential, update consumers, verify the old credential is rejected and rekey the current file. Investigate access to historical artifacts.

## 3. Dynamic inventory security and tenancy

For the separate review-only inventory, verify local alias a before recording the approval result. The dynamic inventory exercise instead uses lab_a and lab_b. Keep the inventory code and variable sources under review. With vault_id_match enabled, test a wrong label as well as a wrong password, then confirm that the old password fails after rekeying.

An inventory plugin discovers targets from a source such as a cloud API or configuration management database. Prefer a reviewed plugin with a read-only discovery identity. Restrict its account and region. Validate tenant and ownership against an independent record because mutable tags can be wrong. Give the cache an expiry, restrict access and invalidate it after ownership changes.

The [lab inventory](../labs/chapter-064/inventory/dynamic_inventory.py) is an executable script. Review it before running even a listing command. It returns groups and `_meta.hostvars` for `--list`, individual variables for `--host NAME` and an empty object for unknown hosts. Supplying host variables in the listing avoids separate lookups. The script performs no network discovery.

**Why check both hosts before the first write?** With `serial: 1`, checking only the current host could let the first batch change state before the second host fails validation. The runner checks the complete resolved inventory against an independent expectation. It writes a minimal static YAML inventory, resolves it again and checks its digest before each normal run. The [playbook](../labs/chapter-064/playbooks/security.yml) checks both aliases before writing. A digest detects changes relative to a trusted reference. It cannot establish who approved that reference.

A production snapshot can become stale. Reconfirm identity and freshness immediately before deployment. Stop if a resource changed or disappeared. Avoid copying a raw inventory dump into CI logs because host variables can contain secrets.

## 4. Supply chain, execution and governance

- Pin the engine, roles, collections and Python dependencies. Verify published signatures against trusted keys where supported. Compare artifacts with independently approved digests. Scan and rebuild the execution image through a protected pipeline.
- Isolate untrusted pull requests from deployment credentials. Restrict configuration paths, inventory sources, plugins, callbacks, job parameters and extra variables. Extra variables can override connection settings. Playbook assertions assume trusted code and inputs.
- Keep SSH host key checks enabled for remote Linux hosts. Grant only required escalation rights. A local play with `become: false` still has all permissions of its launching account.
- Retain a redacted audit record with ticket, reviewer, runner identity, commit, image digest, target identifiers, snapshot digest, timestamps, results and recovery decision. Limit access and retention.

## 5. Lab A — Inspect and validate inventory

Run these commands from the repository root in a trusted checkout. Keep this shell for the next exercises.

~~~bash
cd infrastructure-as-code/labs/chapter-064
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
export ANSIBLE_CONFIG="$PWD/ansible.cfg"
ansible --version
test -x inventory/dynamic_inventory.py
inventory/dynamic_inventory.py --host lab_a
ansible-inventory -i inventory/dynamic_inventory.py --graph
ansible-playbook -i inventory/dynamic_inventory.py playbooks/security.yml --limit sandbox --list-hosts
ansible-playbook -i inventory/dynamic_inventory.py playbooks/security.yml --limit sandbox --syntax-check
~~~

Confirm the active configuration path and exactly two aliases, `lab_a` and `lab_b`, under `sandbox`. If execution permission was lost while copying, verify the script against the reviewed revision before restoring its executable bit. Use a Linux filesystem that supports executable files. Stop on an empty inventory even when the command reports success.

## 6. Lab B — Vault, policy and execution

Run the Vault rehearsal alone to inspect its outcome, then run the complete suite. The suite repeats the rehearsal with fresh values.

~~~bash
bash examples/vault-rehearsal.sh.example
bash run-preflight.sh
~~~

The [Vault rehearsal](../labs/chapter-064/vault_rehearsal.py) creates two random disposable passwords in a private temporary directory with file mode `0600`. It pipes synthetic YAML to the encryption command, checks the labeled header and compares decrypted bytes in memory. It rejects the wrong label and password, rekeys the file, verifies the new password and rejects the previous one. The [consuming play](../labs/chapter-064/playbooks/vault.yml) checks the value without displaying it. The harness scans captured output for the generated values and removes temporary files on normal exit. This exercise does not rotate any live credential.

For a quick policy check, run `bash run-preflight.sh --policy-only`. The policy treats `inventory_file` as the source path and `inventory` as the control declarations. It checks exact field sets, Boolean types, tenant, ownership, targets and approved lab scope. Exit 1 means a denied declaration and exit 2 indicates invalid input or usage. Passing declarations cannot verify cloud permissions, signatures or a restore.

The full suite writes public markers in a temporary copy. It verifies their exact bytes, directory mode `0750` and file mode `0640`.

| Stage | lab_a changes | lab_b changes | Explanation |
|---|---:|---:|---|
| Fresh check | 2 | 2 | Both predict the absent shared directory and their own file |
| First apply | 2 | 1 | A creates the directory and B reuses it |
| Repeat | 0 | 0 | Both markers match |
| Repair after drift on B | 0 | 1 | Only the altered file changes |

## 7. Lab C — Threat model and game day

The runner changes only the second alias in temporary inventories. It tests a different tenant, SSH transport, privilege escalation and an alternate address. Each must stop before the sandbox directory exists. It also rejects a partial selection and linked destinations. The approval example accepts a single selected alias with strict Boolean declarations. It never calls a database.

For a separate tabletop exercise, choose one incident below. Record who noticed it, which tenants and credentials were exposed, which job must stop, who can authorize recovery and what evidence permits resumption. Include a case where host count stays constant but the tenant changes. Require a fresh ownership check before release.

## 8. Production SRE/DBRE scenarios

| Scenario | Detection | Containment and recovery |
|---|---|---|
| Dynamic inventory expands into prod | target count mismatch | stop, freeze inventory snapshot |
| Inventory cache stale | absent/new hosts | invalidate cache and re-review |
| Tag spoofing | unexpected tenant group | verify account/owner against CMDB |
| Vault password leaked | audit alert | rotate underlying credentials and rekey |
| `no_log` omitted | token in CI output | restrict logs, rotate secret |
| Collection supply-chain compromise | digest mismatch | block execution, quarantine |
| CI runner compromised | anomalous identity use | revoke workload identity |
| Privilege escalation | unexpected sudo | remove privilege and audit |
| SSH host key mismatch | host key verification failed | investigate MITM or rebuild |
| Cross-tenant inventory | tenant or ownership mismatch | reject environment |
| Untrusted PR obtains credentials | access log | revoke, isolate runner |
| PostgreSQL config leak | credentials exposed | rotate DB credentials |
| MongoDB replica rollout | election storm | halt, preserve majority |
| Redis restart storm | p99 latency | freeze batch, check replicas |
| Kafka broker changes | ISR shrink | stop and restore broker health |
| Elasticsearch disk pressure | queue/IOPS | defer restart, capacity remediation |
| Failed backup/PITR | restore drill fails | block deployment, repair backup |
| Ansible callback exfiltration | outbound traffic | disable plugin, rotate identity |

## 9. Troubleshooting and runbooks

**R1 Inventory preflight** — protect a minimal inventory snapshot, validate account/tenant/region, host count, owner, --list-hosts, --limit and approval.

**R2 Vault incident** — stop execution, remove password access, rotate dependent secrets, audit logs and re-encrypt using approved process.

**R3 CI identity incident** — revoke OIDC/runner trust, isolate artifact access, inspect provenance and restore signed runner image.

**R4 Supply-chain** — pin and verify collection/role digests, quarantine untrusted dependencies and reproduce in sandbox.

**R5 Privilege escalation** — inspect become rules, host identity and task scope. Remove excess rights before retry.

**R6 DBRE rollout** — verify backups/PITR, replication/quorum, connection pool, SLO and canary approvals. Stop on health regression.

**R7 Secrets in logs** — restrict artifacts, revoke/rotate credentials, review callback/no_log settings and retention.

**R8 Cross-tenant targeting** — freeze playbook, inventory snapshot and access. Reconcile ownership and approval.

**R9 Post-change** — verify host state, SLO, backup, drift, credential audit, incident notes and owner handover.

## 10. 100-point assessment

| Domain | Max |
|---|---:|
| Identity, RBAC, privilege and secret design | 20 |
| Vault lifecycle and secret disclosure prevention | 15 |
| Dynamic inventory trust, scope and tenancy | 20 |
| Supply chain, CI/CD and governance | 15 |
| Automated tests and negative scenarios | 15 |
| SRE/DBRE incidents, runbooks and recovery | 15 |
| **Total** | **100** |

Pass >=85/100 and zero critical findings. Critical findings include a leaked production credential, cross-tenant execution, unreviewed privilege escalation, untrusted collection execution, unapproved DB restart or missing verified backup. Evidence requires real test logs, inventory proof, negative scenarios, credential rotation drill and reviewer sign-off.

> **Operational check.** Ansible Vault protects data at rest. Protect decrypted values separately in task output and logs. [Vault overview](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html).

## Official Ansible references

- [Vault overview](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html)
- [Encrypting files and variables](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault_encrypting_content.html)
- [Managing Vault passwords](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault_managing_passwords.html)
- [Using encrypted content](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault_using_encrypted_content.html)
- [Script inventory protocol](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/script_inventory.html)
- [Dynamic inventory](https://docs.ansible.com/projects/ansible/latest/inventory_guide/intro_dynamic_inventory.html)
- [Logging and sensitive output](https://docs.ansible.com/projects/ansible/latest/reference_appendices/logging.html)
- [Precedence rules](https://docs.ansible.com/projects/ansible/latest/reference_appendices/general_precedence.html)
- [Configuration settings](https://docs.ansible.com/projects/ansible/latest/reference_appendices/config.html)
- [Privilege escalation](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_privilege_escalation.html)

[← 063](063-ansible-advanced-execution-error-handling-delegation-rolling-operations.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 064](../labs/chapter-064/) · [065 →](065-ansible-enterprise-automation-security-operations-disaster-recovery-capstone.md)
