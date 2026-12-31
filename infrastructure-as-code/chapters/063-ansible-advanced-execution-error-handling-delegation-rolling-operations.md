# Chapter 063 — Ansible Advanced Execution, Error Handling, Delegation and Rolling Operations

[← 062](062-ansible-playbooks-roles-variables-templates-reusable-automation.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 063](../labs/chapter-063/) · [064 →](064-ansible-security-vault-dynamic-inventory-enterprise-automation-governance.md)

**Part 13 — Ansible · Chapter 063/120 · SRE/DBRE operations**

## Objectives and scope

Run a two-batch rollout, identify exactly where a delegated check executes and prove what happens when a canary fails after a file write. You will also track a background job to completion. Start with Chapters 061–062. Use Python 3.12, Bash and a private Linux or WSL2 checkout as a non-root user. The exercises use ansible-core 2.20.12, local files and synthetic approvals.

## 1. Enterprise architecture

| Decision | Ansible mechanism | What the operator must still verify |
|---|---|---|
| Which hosts are eligible? | Inventory group intersected with `--limit` | Host identity, reviewed scope and nonempty selection |
| Which host runs first? | `order: sorted` in this play | The first alias really is the approved canary |
| How many hosts enter a batch? | `serial: 1` | Remaining capacity, replication health and quorum |
| How many tasks can run concurrently? | Worker limit `forks`, task or block `throttle`, active batch size | Shared systems can also receive traffic from other jobs |
| When can the next host proceed? | Current batch completes under `strategy: linear` | Health evidence and any required human approval |

The [rolling play](../labs/chapter-063/playbooks/rolling.yml) selects two aliases on one machine. The controller writes one file per alias. A delegated task reads that file on localhost. The play checks the contents before it accepts the batch. On a normal task failure the rescue path records the alias and fails again. A successful run proceeds automatically to the next batch.

For a real approval pause, run a separate canary job with a narrow limit. Have a protected workflow verify the host, revision, health window and approval before authorizing another job. A batch size of one still permits the entire inventory to run sequentially.

## 2. Advanced execution controls

### Scheduling and delegation

With the linear strategy, hosts in the active batch normally finish each task before the next task begins. The free strategy lets each host progress independently. Avoid relying on batch-wide task barriers or `run_once` under free. With eight eligible hosts, batches of four and two forks, at most two ordinary synchronous host tasks run concurrently in a batch. A throttle of one further serializes the task. Background jobs can outlive the worker that launched them.

Under linear execution, `run_once` runs on the first available host in each batch and shares its result across that batch. The lab prints two batch events. For one controller action across the entire run, use a dedicated localhost play and ensure its limit includes localhost. Make external changes safe to repeat across job retries.

`delegate_to` selects the execution host. The originating alias remains `inventory_hostname`. Connection and interpreter settings can come from the delegate. Use `hostvars[inventory_hostname]` for the original host's settings. Delegated facts normally belong to the original host. Set `delegate_facts: true` to assign gathered facts to the delegate. Delegation alone allows concurrent writers. Serialize updates to a shared file or aggregate them in one task.

In this lab the controller sees both files because the aliases use local connections. With remote hosts, run the file check on the managed node or deliberately query a controller-visible service endpoint.

### Failure boundaries

- `any_errors_fatal: true` stops further execution after the fatal task finishes on the current batch. In-flight work can already have changed state.
- As a separate policy, `max_fail_percentage` trips only when the failed fraction **exceeds** the threshold in a batch. Two failures out of four equal 50%. A threshold of 49 trips at two failures, while 50 requires three. The lab uses the fatal policy.
- A successful `rescue` can let execution continue. This play calls `fail` inside rescue to preserve the stop decision. The `always` message records the attempt. Unreachable hosts and invalid task definitions can bypass both sections. Inspect controller results independently.
- `failed_when` defines failure. `changed_when` controls change reporting and notifications. A list of conditions combines them with AND. Use one explicit OR expression when either condition must fail. Avoid ignoring a failed health check.
- A changed template queues a handler. A later failure can suppress it. The lab handler only prints the alias. If health depends on an applied reload, arrange a reviewed handler flush before the health check and account for every pending handler. Forcing handlers cannot guarantee execution on unreachable hosts.

### Retries and asynchronous work

The delegated read uses `until`, two retries and a one-second delay. A persistent mismatch exhausts the initial attempt and two retries. Bound each individual request as well. Retrying a read is different from repeating a side effect whose outcome is unknown.

In [async.yml](../labs/chapter-063/playbooks/async.yml), `async: 30` limits the background command to 30 seconds. Positive polling waits for completion. Here `poll: 0` returns a job ID immediately. The play follows that ID with `async_status`, checks the exit code and output, then removes the finished record. Cleanup does not cancel a job. If polling expires, reconcile job state under the same user and directory before resubmitting. Check mode skips this exercise.

## 3. Executable lab — Local canary with deliberate failure

The review-only play accepts the local alias a. Selecting b alone also produces a one-host batch, so counting hosts cannot validate the intended canary. The exercise checks the selected alias, host override, local connection and escalation setting. Check the full selected list before execution because a play with no matching hosts can skip every assertion.

From the repository root, use a trusted checkout. Review inventory and configuration before executing playbooks. A local connection runs as your controller account.

~~~bash
cd infrastructure-as-code/labs/chapter-063
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
export ANSIBLE_CONFIG="$PWD/ansible.cfg"
ansible-inventory --graph
ansible-playbook playbooks/rolling.yml --limit sandbox --list-hosts
ansible-playbook playbooks/rolling.yml --limit sandbox --syntax-check
bash run-preflight.sh
~~~

Expect exactly `canary_a` and `canary_b`. The display order can vary. The runner checks actual execution order in a private temporary copy. For an interactive demonstration, use the same shell and an unused sandbox path. Inspect only the public demo files with diff enabled.

~~~bash
(
  set -euo pipefail
  [[ ! -e sandbox && ! -L sandbox ]] || exit 1
  play=(ansible-playbook playbooks/rolling.yml --limit sandbox)
  "${play[@]}" --check --diff
  "${play[@]}"
  "${play[@]}"
  if "${play[@]}" -e '{"inject_failure":true,"service_port":18064}'; then
    exit 1
  else
    [[ $? == 2 ]] || exit 1
  fi
  grep -Fx 'failure=canary_a' sandbox/canary_a.failed
  grep -Fx 'port=18064' sandbox/canary_a.conf
  grep -Fx 'port=18063' sandbox/canary_b.conf
)
~~~

| Phase | A changes | B changes | Interpretation |
|---|---:|---:|---|
| Fresh check | 2 | 2 | Both predict the absent shared directory and their own file |
| First apply | 2 | 1 | A creates the directory. B reuses it |
| Repeat | 0 | 0 | Neither handler fires |
| Injected failure | 2 | No batch | A writes a new port and a failure marker. B retains the previous port |

Use JSON to preserve Boolean and integer types. Expect `INJECTED_CANARY_FAILURE`, `ROLLOUT_HALTED=canary_a` and `ATTEMPT_FINISHED=canary_a`. The recap shows a rescued task and an outstanding failure. The persisted port proves why rescue alone cannot restore a configuration. The lab refuses another run with an unresolved marker. Preserve the sandbox for review. The automated runner archives its own marker after checking the failure evidence, restores the original value and verifies a clean repeat.

## 4. Policy and automated testing

~~~bash
bash run-preflight.sh --policy-only
~~~

This shorter command checks the synthetic declarations and unit tests. The gate separates `inventory_file` from the `inventory` control object. It rejects duplicate JSON keys, changed policy scope, unexpected fields and non-Boolean approvals. A denied fixture returns 1. Malformed input returns 2.

The full runner also tests invalid inputs, wrong selection, drift repair, linked paths, delegated reads, handler counts and job cleanup. It checks the second file's bytes, inode and modification time after failure. The database example uses two simulated aliases and requires exactly one selected alias. No flag authenticates an approver or measures database health.

## 5. SRE/DBRE operational scenarios

| Incident | Detection | Containment and recovery |
|---|---|---|
| Wrong inventory | unexpected `--list-hosts` | abort and restrict targets |
| Too many forks | API/SSH saturation | reduce forks and serial |
| Batch failure | failed hosts | halt subsequent batches. Inspect partial state |
| Rescue masks failure | recap says rescued | add explicit post-rescue failure/health gate |
| Delegation targets wrong host | unexpected local action | review delegation and variables |
| `run_once` repeats | repeated per batch | explicit controller play or guarded condition |
| Handler restart storm | p99 and restarts | notify on changes. Canary |
| Unreachable host | UNREACHABLE | treat separately from rescued task failures |
| Retry storm | repeated requests | bound attempts, jitter upstream, circuit break |
| Async orphan | lingering job | poll/cancel safely and audit |
| PostgreSQL connection exhaustion | active connections rise | stop rollout. Pool budget and DBRE |
| MongoDB election churn | primary changes | preserve replica majority |
| Redis replication failure | stale replicas | stop parallel restarts |
| Kafka ISR shrink | under-replicated partitions | freeze broker rollout |
| Elasticsearch disk pressure | IO queue, high watermark | defer node restart |
| Kubernetes drain stall | PDB prevents eviction | pause and review disruption budget |
| Secrets in delegated logs | leaked credentials | revoke/rotate and restrict logs |
| Stale approval | change scope mismatch | reapprove revised plan |

## 6. Production design exercises

**PostgreSQL** — design a rolling parameter change with connection-budget checks, backup/PITR evidence, replica-lag gates, `serial: 1`, safe reload and post-change query latency. **MongoDB** — sequence secondary-first maintenance, preserve majority, verify election stability and oplog headroom. **Redis** — guard primary/replica failover and client reconnect load. **Kafka** — preserve ISR, check controller/broker health between batches. **Elasticsearch/OpenSearch** — account for shard allocation, disk IO, write load and delayed rebalancing. These are review-only exercises. No production mutation commands are included.

## 7. Troubleshooting and operational runbooks

**R1 — Preflight** — verify pinned Ansible version, inventory, `--list-hosts`, `--limit`, syntax, check mode, backups, DBRE approvals and SLO.

**R2 — Canary failure** — stop future batches, record changed hosts, preserve logs, diagnose the first failure and obtain a reviewed recovery plan.

**R3 — Delegation** — confirm where delegated tasks run, variable context, credentials, authorization and any `delegate_facts` effects.

**R4 — Retry/async** — inspect retry budget, job IDs, timeouts and external side effects. Do not launch duplicate destructive work.

**R5 — Rescue** — ensure rescue never silently marks a broken service healthy. Assert readiness after recovery and fail the play if necessary.

**R6 — Database rollout** — verify quorum, replication lag, PITR, connection pools, latency SLO and a DBRE-approved stop condition.

**R7 — Security** — rotate leaked secrets, restrict CI artifacts, audit delegated credentials and prevent plaintext logs.

**R8 — Recovery** — restore last-known-good configuration, reconcile partially changed hosts, recheck SLO and document the incident.

**R9 — Post-change** — verify idempotence, host state, monitoring, backup success, drift and signed handover.

## 8. 100-point acceptance

| Domain | Points |
|---|---:|
| Execution architecture, serial/forks/strategy | 20 |
| Delegation, retries, async and handlers | 15 |
| Error handling, rescue and failure containment | 20 |
| Security, inventory and change controls | 15 |
| Automated tests and negative injection | 15 |
| SRE/DBRE game days, runbooks and recovery | 15 |
| **Total** | **100** |

Pass **>=85/100** with zero critical findings. Critical findings include unintended production targets, unapproved stateful restart, lost database quorum, secret leak, failure masked as success or missing restore plan. Acceptance requires actual local playbook logs, first/second-run idempotence, failure-injection evidence, policy test output and reviewed DBRE runbook. Publication alone does not satisfy live acceptance.

> **Operational check.** The failure percentage must be exceeded to abort. With serial execution, calculate the threshold for each batch. [Failure thresholds and handlers](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_error_handling.html).

## Official Ansible references

- [Strategies and batching](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_strategies.html)
- [Failure thresholds and handlers](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_error_handling.html)
- [Delegation and facts](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_delegation.html)
- [Blocks and rescue](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_blocks.html)
- [Async execution](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_async.html)
- [Retries and loops](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_loops.html)
- [Handler timing](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_handlers.html)
- [Check and diff modes](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)

[← 062](062-ansible-playbooks-roles-variables-templates-reusable-automation.md) · [Part 13](../README.md#part-13) · [Contents](../README.md) · [Lab 063](../labs/chapter-063/) · [064 →](064-ansible-security-vault-dynamic-inventory-enterprise-automation-governance.md)
