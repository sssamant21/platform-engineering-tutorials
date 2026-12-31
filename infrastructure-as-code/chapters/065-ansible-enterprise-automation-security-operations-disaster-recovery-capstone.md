# Chapter 065 — Ansible Enterprise Automation, Security, Operations and Disaster Recovery Capstone

[← 064](064-ansible-security-vault-dynamic-inventory-enterprise-automation-governance.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 065](../labs/chapter-065/) · [066 →](066-aws-cloudformation-foundations-template-architecture-stacks-change-sets.md)

**Part 13 — Ansible · Chapter 065/120 · Enterprise SRE/DBRE capstone**

## Learning objectives

You are the on-call engineer for a configuration rollout. The first canary accepts a new file but fails its health check. Can you prove whether the second host changed? Can you recover the first host and demonstrate that a backup is usable?

Apply Chapters 061–064 to answer those questions. Run this exercise as a regular user in a private Linux or WSL2 checkout with Python 3.12 and Bash. The lab pins ansible-core 2.20.12. Both aliases use the same local computer. No service is started, no database is contacted and no real credential is required.

## 1. Enterprise reference architecture

| Decision | Responsible party | Evidence needed before proceeding |
|---|---|---|
| Authorize change | Reviewer and service owner | Ticket, revision, approved inventory and rollback owner |
| Trust the runner | Platform and security teams | Verified image digest, pinned dependencies and restricted identity |
| Start canary | SRE and DBRE | Backup retrieval and restore evidence, replication health and spare capacity |
| Expand rollout | Release owner | Canary meets agreed latency, error and availability thresholds for the observation window |
| Recover or halt | Incident commander and DBRE | Affected hosts, trusted recovery point, data validation and cutover decision |

Assign one writer per resource. Terraform or OpenTofu provisions infrastructure, Ansible manages designated host files and GitOps reconciles the Kubernetes objects assigned to it. Freeze competing automation while investigating drift.

Protect deployment credentials from untrusted pull requests. Verify collection provenance and restrict inventory sources, plugins, extra variables and privilege escalation. Use short-lived identities where possible. Vault protects data at rest. Suppress sensitive task output and diffs, restrict artifacts and avoid logging raw inventory variables. The lab uses public values only.

## 2. How the lab works

| Component | What to inspect |
|---|---|
| [Inventory](../labs/chapter-065/inventory/hosts.ini) | Exactly two local aliases in the sandbox group |
| [Inventory variables](../labs/chapter-065/inventory/group_vars/all.yml) | The active profile selects chapter065-demo on port 18065 |
| [Playbook](../labs/chapter-065/playbooks/capstone.yml) | Sorted order, linear strategy, one host per batch and fatal error propagation |
| [Role](../labs/chapter-065/roles/capstone_config/tasks/main.yml) | Input checks, file placement, readback, failure marker and explicit stop |
| [Verifier](../labs/chapter-065/verify_local.py) | Independent file expectations, event order, negative cases and recovery checks |

The inventory variables override the role defaults of chapter065-default and 18060. This makes a missing variables file observable. The role verifies both connection identities before the first write. It assumes exclusive control of a trusted workspace. Assertions cannot secure a compromised controller.

The delegated read works because the aliases share the controller filesystem. On remote systems, read the file on the managed host or check a real endpoint. The handler reports a changed file. It never restarts a process. File correctness and service readiness require separate checks.

## 3. Lab A — Preflight and convergence

The approval example uses local alias a. The failure drill uses canary_a and canary_b. Preserve the failure marker until the first file and service state have been reconciled. The restore test compares two configuration files in an isolated destination. Establish database recovery separately with a consistent backup and application checks.

From the repository root, prepare the controller. Stop if the active configuration is unexpected or if the selected hosts differ from `canary_a` and `canary_b`.

~~~bash
cd infrastructure-as-code/labs/chapter-065
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
export ANSIBLE_CONFIG="$PWD/ansible.cfg"
ansible --version
ansible-inventory -i inventory/hosts.ini --graph
ansible-playbook playbooks/capstone.yml --limit sandbox --list-hosts
ansible-playbook playbooks/capstone.yml --limit sandbox --syntax-check
~~~

Run the full exercise in a temporary copy. Keep the exit status and redacted output. The deliberate failure is expected inside the verifier. The wrapper succeeds only when the expected behavior is observed.

~~~bash
bash run-preflight.sh
~~~

| Phase | A changes | B changes | Expected observation |
|---|---:|---:|---|
| Fresh check | 2 | 2 | Each alias predicts a missing directory and file. Neither writes |
| First apply | 2 | 1 | B reuses the directory A created |
| Repeat | 0 | 0 | No change handlers |
| Drift preview | 0 | 1 | The altered B file remains unchanged |
| Drift repair | 0 | 1 | Only B reports an applied change |
| Canary recovery | 1 | 0 | Only A returns to the approved port |
| Final repeat | 0 | 0 | Both configurations are stable |

Check mode predicts supported actions. The real apply verifies the complete rendered bytes and file modes. The local directory uses `0750` and each configuration uses `0640`.

## 4. Lab B — Diagnose a partial rollout

The verifier supplies a JSON Boolean for failure injection and changes the port to 18066. Using a different port exposes the partial update. Trace these events in the role and verifier.

1. A writes its new file. A bounded delegated read checks the rendered bytes.
2. The simulated health assertion reports `INJECTED_CANARY_FAILURE`. Rescue records `canary_a.failed` and explicitly fails with `ROLLOUT_HALTED=canary_a`. The always section reports the attempt.
3. The verifier requires the failure signals and rejects a second batch start. It checks that A retained 18066 while B retained 18065 with unchanged bytes, inode and modification time.
4. A retry with the unresolved marker must fail. In the temporary copy, the verifier archives the marker after checking the evidence. It reapplies the approved source and verifies convergence.

A successful rescue can allow a play to continue. Invalid task definitions and unreachable hosts can bypass rescue and always. Treat missing evidence as an unresolved incident. A queued handler can be suppressed after failure. Check what a running process actually loaded before planning recovery.

The full lab expects both aliases. For production, use a separate approved canary job and a second decision before expansion. A batch size of one still advances automatically after success. The review-only example checks a single selected alias and strict Boolean declarations. It does not authenticate an approver.

## 5. Lab C — Challenge the governance policy

~~~bash
bash run-preflight.sh --policy-only
~~~

This runs the positive and negative declarations plus the governance and restore unit tests. The safe fixture must pass and the unsafe one must be denied. A rejected declaration returns 1 from the gate. Invalid input or usage returns 2.

One regression test removes the recovery section from both the policy and the evidence. The gate compares the policy with a separate reviewed baseline so deleting both sections still fails. Protect the gate and baseline with independent code review. A Boolean cannot establish that a backup exists, a credential is scoped correctly or an SLO was met.

## 6. Lab D — Restore configuration and evaluate recovery objectives

The full suite runs the drill automatically. To inspect the source files yourself, run this optional block from the lab directory in the same shell. It requires an unused sandbox path and leaves the two baseline files available for inspection.

~~~bash
(
  set -euo pipefail
  [[ ! -e sandbox && ! -L sandbox ]] || exit 1
  play=(ansible-playbook playbooks/capstone.yml --limit sandbox)
  "${play[@]}" --check --diff
  "${play[@]}"
  "${play[@]}"
  before=$(sha256sum sandbox/canary_{a,b}.conf)
  bash backup-restore-drill.sh
  printf '%s\n' "$before" | sha256sum --check -
)
~~~

The [restore drill](../labs/chapter-065/restore.py) checks both original files against known content, records SHA-256 digests and verifies a temporary backup. It damages one working copy and removes the other. It validates the complete backup before creating a fresh recovery directory, restores both files and checks their digests. The original files stay in place. The test suite also exercises corruption of the backup itself.

A local digest detects a mismatch against the in-memory baseline. It cannot authenticate a backup controlled by an untrusted writer. This temporary copy shares the computer's failure domain. Production recovery needs a protected independent copy, access to keys during an outage, an isolated restore environment and validation through the application.

### Worked recovery decision

Assume a recovery point objective (RPO) of five minutes of acceptable data loss and a recovery time objective (RTO) of 30 minutes of acceptable outage. These are illustrative business limits. Use the same clock and time zone throughout.

| Event | Time in UTC |
|---|---|
| Latest consistent transaction recovered | 13:56 |
| Service interruption and last acknowledged write | 14:00 |
| Database starts | 14:18 |
| Application checks pass and service is ready | 14:34 |

The recovered point trails the last acknowledged write by four minutes, within the five-minute limit. The outage lasted 34 minutes, exceeding the target by four minutes. **The exercise misses its recovery-time objective.** Record the delay between database startup and service readiness, assign a remediation owner and retest. Reconcile transaction IDs and business totals to establish which writes were lost. A file checksum alone cannot supply either service metric.

## 7. Production SRE/DBRE incident simulations

| Scenario | Trigger / signal | Containment and recovery |
|---|---|---|
| Wrong inventory | unexpected target count | abort, preserve inventory snapshot |
| Cross-tenant host | ownership mismatch | quarantine and review CMDB |
| Secret leak | token in CI output | revoke, rotate and restrict artifacts |
| Malicious collection | untrusted provenance | block runner, pin and audit |
| Stale inventory cache | missing/extra host | invalidate, re-review |
| Canary fails | health assertion | stop rollout, restore config |
| Handler storm | simultaneous restarts | serialize and verify SLO |
| Partial rollout | mixed host versions | reconcile inventory and plan |
| Retry storm | elevated API calls | bound attempts, circuit-break |
| Backup failure | missing restore artifact | block change, repair backup |
| PostgreSQL connection exhaustion | saturation | freeze rollout, DBRE |
| PostgreSQL replica lag | rising lag | halt reload/restart |
| MongoDB election storm | primary churn | preserve majority |
| Redis replication break | stale replica | stop and repair |
| Kafka ISR shrink | under-replicated partitions | freeze broker changes |
| Elasticsearch high disk watermark | IO pressure | defer restart |
| Kubernetes PDB blocks drain | eviction pending | review disruption budget |
| Vault credential compromise | audit alert | rotate exposed credentials and rekey |
| CI identity compromise | anomalous runner | revoke OIDC trust |
| DR restore checksum mismatch | integrity failure | isolate backup and investigate |

## 8. Enterprise troubleshooting and runbooks

**R1 Preflight** — verify toolchain pins, inventory, owner, --list-hosts, change ticket, backup and SLO.

**R2 Security incident** — revoke compromised identities, rotate vault keys/secrets, quarantine CI artifacts, audit runner and collection provenance.

**R3 Canary failure** — stop later batches, record changed hosts, inspect failed assertion and obtain DBRE-approved recovery.

**R4 Partial rollout** — reconcile desired/current config, preserve audit evidence, re-plan with bounded serial batches.

**R5 Database recovery** — validate quorum, replication, backup/PITR, connection pools, RPO/RTO and service health before restart.

**R6 Drift** — detect unauthorized config change, review diff, apply reviewed source of truth, verify idempotence.

**R7 Backup/restore** — isolate recovery target, validate checksum, restore, compare actual loss and outage with RPO and RTO, and record approval.

**R8 Secrets** — use approved vault identities, restrict logs and artifacts, rotate and verify no residual disclosure.

**R9 Post-change** — verify service SLO, backups, cost, drift, monitoring and ownership handover.

**R10 Game-day escalation** — declare incident, establish incident commander, freeze automation, communicate blast radius and record corrective actions and root cause.

## 9. Final 100-point assessment

| Domain | Points |
|---|---:|
| Architecture, roles, inventory and ownership | 15 |
| Security, Vault, supply chain and least privilege | 20 |
| Rolling orchestration, error handling and idempotence | 20 |
| Policy automation, tests and negative fixtures | 15 |
| Backup/restore, DR and RPO/RTO evidence | 15 |
| SRE/DBRE incidents, runbooks and handover | 15 |
| **Total** | **100** |

Pass with at least 85 points, zero critical findings and signed SRE, DBRE and security review. Wrong targets, credential exposure, uncontrolled restart, lost quorum, masked failure, unverified restore or missing approval block acceptance.

## 10. Part 13 completion

Chapters 061–065 cover inventory, roles, rolling operations, security and recovery. Keep local verification separate from remote deployment, database recovery and operational sign-off. Use the [assessment](../labs/chapter-065/acceptance.md) to record independent evidence.

> **Operational check.** Rescue handles a failed task. Invalid task definitions and unreachable hosts require separate recovery handling. [Blocks and rescue](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_blocks.html).

## Official references

- [Execution strategies](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_strategies.html)
- [Blocks and rescue](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_blocks.html)
- [Error handling](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_error_handling.html)
- [Handlers](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_handlers.html)
- [Check and diff modes](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Inventory variable discovery](https://docs.ansible.com/projects/ansible/latest/inventory_guide/intro_inventory.html)
- [Reusable roles](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_reuse_roles.html)
- [Ansible Vault](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html)
- [Template module](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/template_module.html)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html)

[← 064](064-ansible-security-vault-dynamic-inventory-enterprise-automation-governance.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 065](../labs/chapter-065/) · [066 →](066-aws-cloudformation-foundations-template-architecture-stacks-change-sets.md)
