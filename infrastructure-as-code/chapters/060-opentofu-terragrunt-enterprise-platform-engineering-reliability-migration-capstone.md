# Chapter 060 — OpenTofu and Terragrunt Enterprise Platform Engineering, Reliability and Migration Capstone

[← 059](059-terragrunt-dependency-graphs-remote-state-cicd-enterprise-orchestration.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 060](../labs/chapter-060/) · [061 →](061-ansible-foundations-architecture-inventory-configuration-management.md)

**Part 12 capstone (056–060) · Chapter 060/120 · SRE/DBRE production engineering**  
**Prerequisites** — Chapters 056–059, Python 3.9+, Bash 4+, Terraform 1.12.2, OpenTofu 1.11.5 and Terragrunt 0.93.8 on Linux or WSL2 with a Linux filesystem. The exercise pins reproduce one version combination.

> **Safety.** Use trusted binaries, reviewed source and a disposable workspace without cloud credentials. The exercises use local built-in resources and synthetic records. Never point this runner at production. Remote execution, state repair and database recovery require separate procedures and approval.

## 1. Capstone mission and outcomes

A platform team wants to move an existing network and database deployment from Terraform to OpenTofu and coordinate future changes through Terragrunt. During rehearsal the network publishes a revised output after the database plan has been reviewed. Decide whether the database change may proceed, demonstrate the safe recovery sequence and explain which evidence is still needed before cutover.

Submit an architecture decision record (ADR), ownership and compatibility matrices, state inventory, dependency graph, policy results, incident timeline and scored assessment. Keep signed plan reviews and sensitive artifacts in restricted storage.

## 2. Reference architecture

| Owner | Scope | Decision evidence |
|---|---|---|
| Platform engineering | Network, identity, cluster and shared add-ons | Target account, unit, effective state key, dependency outputs |
| DBRE | Database resources, recovery, maintenance | Stable IDs, capacity, replication, restore and service checks |
| Application and GitOps teams | Application manifests and deployment revisions | One reconciler per managed field, rollout and client probes |
| Security | CI trust, provider provenance and access | Authorized revision, scoped identity, audit and artifact access |
| SRE and change owner | Writer handoff and service readiness | Error budget, stop conditions, recovery owner and decision log |

The exercise models two independently managed units. A network exports an ID, environment and contract version. The database verifies that the environment agrees with its own metadata and relative path before consuming the ID and version. In production, map every consumer, including applications and remote-state readers outside the selected graph. Keep infrastructure and GitOps ownership explicit so two controllers cannot repeatedly overwrite the same fields.

## 3. Terraform-to-OpenTofu migration

After partial failure, inventory completed units before retrying. If the network applied and the database failed, read the current network output, discard stale downstream plans and obtain fresh approval. Record the restored database’s actual recovery point and verify application writes under a single writer before declaring recovery.

### Establish the baseline

Record the root, workspace, effective backend key, account, region, lineage, serial, provider selections, resource identities, module revisions and downstream readers. Resolve existing drift first. A copied state file can still identify production resources. For mutation tests use resources created solely for the exercise.

The dependency lock file records provider selections and checksums. Pin remote modules separately using exact registry versions or immutable Git commits. Compare fully qualified provider sources, installation platforms, schemas and authentication. Keep provider upgrades, backend relocation and encryption changes separate from the executor switch.

### Rehearse the handoff

1. Stop schedules, drain queued work and disable other writer identities. Verify exclusion across CI and manual paths. Backend locks can be released between commands.
2. Preserve the frozen state version, protected checksum, code revision, lock file and recovery keys. Test an isolated restore. For production require encrypted storage, restricted access and audit logs.
3. Obtain a clean Terraform plan. Initialize the candidate in a separate clean directory and test against a protected disposable snapshot. Compare addresses, IDs, inputs, outputs, drift and unknowns using each executor’s own plan. Never exchange saved binary plans between tools.
4. Reject unexplained changes. For an address refactor, use a reviewed `moved` block for an existing binding. Reserve import for an existing object without a binding after checking ownership. Test the refactor independently.
5. At an approved handoff, verify the live backend identity and state generation again. Keep the old writer disabled. Monitor the first separately approved write and check the next plan and client health.

### Decide whether rollback is safe

Before the first candidate write, confirm that neither state nor real resources changed before returning control. After any write, preserve both snapshots and reconcile actual IDs and provider schemas. Test a compatible restore or forward repair in isolation. Replacing the CLI or reverting a lock file cannot undo external changes.

## 4. Terragrunt enterprise orchestration

- Use `dependency` for upstream output contracts and `dependencies` for ordering alone. Validate names, types, account, region and independent readiness. Keep mock outputs out of deployment.
- In the S3 example the root sits above `environment/account/region/unit`. Derive the key with `path_relative_to_include()`. For the default workspace, the dev keys end in `dev/acct-dev/us-east-1/network/terraform.tfstate` and `dev/acct-dev/us-east-1/database/terraform.tfstate` under the `iac/` prefix. Verify the effective bucket and any workspace prefix as well. A directory rename can change the target state.
- Confirm bucket owner, versioning, encryption, lock object permissions and recovery access. Test remote contention independently. A configured lock flag is insufficient evidence of exclusion.
- In the pinned CLI, `terragrunt run --all --parallelism 1 -- plan` limits the queue to one unit at a time. Engine parallelism and competing CI jobs require separate controls. Multi-unit applies may add automatic approval flags. Use separately reviewed per-unit artifacts for promotion.
- Planning a producer does not publish its proposed outputs. After the producer applies, re-read its contract and invalidate affected downstream plans. Even an unchanged network ID can accompany a changed output version.

## 5. Security, policy and CI/CD

Run untrusted pull requests on isolated runners without production credentials or privileged caches. Configuration evaluation can execute commands. For trusted revisions, restrict OIDC trust to the intended audience, repository and protected ref or environment. Use distinct least-privilege roles for planning and execution.

Inspect native plans for drift, unknowns, output changes, imports, moves, deletes and both replacement orders. For cloud providers also check encryption, public exposure, replacement paths and data-critical updates. A saved plan can contain secrets and can execute without another prompt. Protect it like state.

Bind approval to the trusted commit, module revisions, executor versions, inputs, state identity, upstream versions and exact artifact digest. Recheck these under writer exclusion before execution. Require independent SRE, DBRE and security decisions where applicable. A digest detects changed bytes but does not authenticate the reviewer.

The example CI policy is JSON-compatible YAML consumed by a local simulation. It models a 900-second review for a first database create in dev or staging only. It does not implement hosted CI, OIDC or human approval. The native readers in this lab recognize only the supplied local plan shapes.

The lab derives the expected database path from a separate state root and the selected environment. Even identical review and execution records fail if they name a production backend for dev, omit a required source digest or include an unexpected auto-loaded variable file. The comparison covers eight files in this fixed layout. Production CI needs its own protected mapping from revision and deployment target to the approved account, region, workspace and backend.

## 6. Reliability and DBRE requirements

| Workload | Change safety | Health / SLO | Recovery evidence |
|---|---|---|---|
| PostgreSQL/RDS/Aurora | block unapproved replace, preserve PITR | connections, replication lag, locks, query latency | snapshot/PITR restore drill |
| MongoDB | preserve replica majority and oplog window | replication lag, election stability, cache | restore and rejoin proof |
| Redis | cap client connection bursts, preserve persistence | p99, evictions, replication | failover/rebuild evidence |
| Kafka/MSK | preserve broker quorum and partitions | under-replicated partitions, lag | broker/AZ recovery |
| Elasticsearch/OpenSearch | avoid shard/volume disruption | rejection, IOPS, disk watermark | snapshot and shard recovery |
| Kubernetes | PDB, topology spread, probe and rollout gates | API errors, 5xx, latency | node/AZ outage simulation |

### Worked service and recovery decision

For this exercise, assume a monthly 99.9% request availability objective, a 15-minute recovery point objective (RPO) and a 60-minute recovery time objective (RTO). These are example targets. Establish actual service thresholds with the owner before a change.

| Measurement | Synthetic evidence | Result |
|---|---|---|
| Request availability | 750 failures in 1,000,000 eligible requests | 99.925% |
| Remaining budget at current volume | 1,000 allowed failures minus 750 | 250 requests |
| Recent burn rate | 30 failures in 10,000 divided by the allowed 0.1% error fraction | 3× |
| Recovery gap | Last verified commit at 09:50 UTC, interruption at 10:00 | 600 seconds |
| Outage | Interruption at 10:00 UTC, client service verified at 10:45 | 2,700 seconds |

The example meets the three targets. Recent failures are consuming budget at three times the sustainable rate. Compare short and long windows, check traffic volume and investigate before promotion. The recent sample is part of the monthly total. Do not add it twice or convert a request budget into minutes of downtime.

For PostgreSQL, verify a consistent base backup and continuous WAL through the selected point on the intended timeline. Fence the old writer. Restore in isolation and compare transaction markers, checksums and business invariants. Verify approved client cutover and monitor writes. Elapsed outage includes detection and cutover. A quick restore command alone cannot establish RTO.

For MongoDB, verify a voting majority and member health. For Redis, decide whether the data is rebuildable or requires tested persistence. For Kafka, compare in-sync replicas with the configured minimum and producer acknowledgments. For Elasticsearch, verify snapshot compatibility and a successful test restore. In Kubernetes, a disruption budget cannot prevent involuntary zone loss or constrain a controller’s rolling update. Test surviving capacity and rollout limits independently.

## 7. Executable Lab A — Local capstone

Use absolute PATH entries and a clean shell without TF_, TG_ or TOFU_ overrides. From the repository root run the following commands.

~~~bash
cd infrastructure-as-code/labs/chapter-060
bash run-preflight.sh
~~~

The runner includes Labs B and C. It checks formatting, exact versions, policy tests and the recovery example. Both CLIs must plan the simulated production inputs and reject a mutation of each of the 41 inputs. No production tfvars are applied. Backend fields in these contracts are declarations. Temporary directories contain the real local state and are removed on normal exit.

## 8. Executable Lab B — Policy and recovery evidence

From the same lab directory, run the Python tests alone or inspect the synthetic measurements.

~~~bash
bash run-preflight.sh --policy-only
python3 recovery.py
~~~

The safe fixture must contain exactly five distinct no-op contracts. A bad manifest paired with a safe plan and a replacement paired with a safe manifest must each return 1. Invalid JSON or invocation returns 2. Approval tests check target, expiry, source, plan and state changes independently.

Run the boundary exercise from the lab directory. The following commands create a separate file using synthetic timestamps.

~~~bash
trial=$(mktemp)
python3 - "$trial" <<'PYTHON'
import json
import sys
from pathlib import Path

data = json.loads(Path("fixtures/recovery.json").read_text())
data.update(recovered_through="2026-11-16T09:45:00Z",
            service_verified="2026-11-16T11:00:00Z")
Path(sys.argv[1]).write_text(json.dumps(data))
PYTHON
python3 recovery.py "$trial"
rm -- "$trial"
~~~

At exactly 900 seconds of recovery gap and 3,600 seconds of outage, the command exits 0. Repeat with one change at a time. A recovery point of 09:44:59 UTC or verification at 11:00:01 UTC must produce exit 1. Missing integrity, fencing, WAL, telemetry or client evidence produces exit 2. Exit 0 covers only the three synthetic targets. The recent 3× burn rate still warrants investigation. Run the individual Python command before cleanup to inspect its exit status.

## 9. Lab C — Controlled migration and orchestration rehearsal

1. Terraform creates five local contracts covering migration, state, graph, delivery and recovery. Compare the native baseline and the isolated OpenTofu candidate. Both must show no changes and identical IDs and outputs.
2. Each CLI plans a forced replacement of the local recovery contract. Reject and discard it without applying. Test corrupted copies of the plan data independently.
3. Apply only the expected marker output to the OpenTofu copy. Verify unchanged lineage, increased serial and a clean replan. Compare all five IDs, inputs and outputs again against the original baseline. The only extra output should be the marker. The runner also tests eleven altered copies of the post-write plan. Restore the original Terraform backup separately and compare the inventory. This tests original-snapshot recovery, not reverse compatibility with candidate-written state.
4. Under each CLI, verify lock contention and compare an unsafe module rename with a mapped move. Reject a mapped move that also changes the input, even with an unchanged ID. After the approved address-only move, the ID must survive and the old address must be absent.
5. Render the four S3 example keys using synthetic subnet outputs. Never initialize the review-only S3 examples. Build separate local network and database units for dev and staging using real built-in outputs.
6. Fail the database readiness check after the network succeeds. Verify the network snapshot is unchanged. Test missing outputs and confirm that an upstream failure blocks downstream planning.
7. Review a v1 database plan. Verify that adding an unexpected variable file invalidates approval. Remove that file. Change the producer definition and take a separate comparison record just before the network write. Publish v2 without changing the network ID. Confirm that the upstream snapshot alone changed relative to that record. Reject the stale approval, replan and verify v2. Issue a fresh simulated approval and apply only the database plan. Reject approval reuse.
8. Require two no-change follow-up plans in each environment. Restore a local database contract snapshot in isolation, compare values and reject a dependency cycle. Verify four distinct local state histories.
9. Point the staging database at dev’s network, then separately set staging metadata to dev. Reject both plans, repair the configuration and check for clean plans with all four state files unchanged.

**Handoff decision.** Stop the v1 database deployment. A stable network ID cannot establish that the consumer still has the approved contract. Review the fresh v2 plan and verify the producer environment before resuming the local exercise. Keep production cutover pending until the independent controls in Section 12 have evidence.

The local database unit is a `terraform_data` record. Its restore proves recovery of IaC metadata only. The separate live exercise requires a real database recovery test and verified client traffic.

## 10. Production incident game days

Use these 20 scenarios as tabletop exercises. Record a detection signal, affected scope, incident owner, stop decision, timeline and recovery proof for each. Do not inject failures into a live environment.

| Failure | Detection | Safe containment | Recovery |
|---|---|---|---|
| Concurrent Terraform/OpenTofu writers | state lock/serial conflict | freeze both executors | elect single writer, reconcile |
| Wrong backend key | unexpected creates | stop apply | isolate key and compare IDs |
| State corruption | unreadable state | preserve versions | isolated verified restore |
| Provider schema drift | replacement plan | deny apply | verify old reader before downgrade or repair forward |
| Module address refactor | destroy/create | freeze rollout | reviewed move and ID comparison |
| Terragrunt dependency cycle | graph failure | stop downstream | redesign DAG |
| Missing upstream output | dependency failure | reject mocks | repair contract |
| Partial graph apply | inconsistent services | pause pipeline | inventory, re-plan |
| OIDC expiry | token expiry or authorization error | stop job | restore scoped identity |
| Secret leak | log/state exposure | revoke credentials | rotate and audit |
| PostgreSQL replacement | delete/create RDS/PG | DBRE veto | non-destructive plan/PITR |
| MongoDB quorum loss | election/lag | pause orchestration | restore majority |
| Redis connection storm | p99/CPU spike | throttle clients | pool tuning |
| Kafka ISR degradation | URP/lag | freeze broker changes | recover replicas and verify ISR before further movement |
| Elasticsearch disk saturation | queue/latency | stop heavy rollout | storage/capacity remediation |
| Kubernetes AZ loss | pod unavailability | halt changes | verify surviving capacity, placement and storage access |
| GitOps double ownership | repeated drift | freeze controllers | assign single writer |
| Failed DR restore | RTO breach | no cutover | repair backup chain |
| Untrusted PR privilege | anomalous API calls | revoke runner access | audit and isolate |
| Cost spike | spend anomaly | pause scale-up | review capacity/FinOps |

## 11. Troubleshooting and runbooks

Run `bash examples/readonly-diagnostics.sh.example` for local versions and formatting. Use trusted disposable copies for initialization, provider execution and graph evaluation. Keep raw state, rendered secrets, plans and tokens out of tickets.

**R1 Change preflight:** pin toolchain, provider/module, backend identity, state backup/lock, owner and approvals.

**R2 Compatibility mismatch:** halt cutover, compare schemas/state formats, reproduce in isolated root, revise migration ADR.

**R3 Lock/serial incident:** freeze writers, preserve evidence, identify authoritative state, never force-unlock an active process.

**R4 Partial DAG apply:** inventory completed units and actual IDs, stop downstream, reconcile and re-plan.

**R5 DBRE high-risk change:** veto unapproved replace/delete; verify PITR, replication, connection budget, maintenance window.

**R6 GitOps conflict:** pause reconciliation, define owner per resource, resolve drift through reviewed source of truth.

**R7 State/region DR** — Restore encrypted state to an isolated backend. Verify IDs and reconcile resources. Separately prove database recovery, fencing and integrity before authorizing cutover. Record final service recovery time after client verification.

**R8 Security incident:** revoke OIDC/credentials, restrict artifacts, rotate secrets, audit state and pipeline.

**R9 Post-cutover:** verify SLO, drift, DB health, backup success, cost, alerting and handover.

## 12. 100-point Part 12 final assessment

| Domain | Max |
|---|---:|
| Migration architecture and compatibility evidence | 20 |
| State isolation, locking, backup and verified restore | 20 |
| Terragrunt DAG, outputs, concurrency and failure handling | 15 |
| Secure CI/CD, native plan policy and approvals | 15 |
| SRE/DBRE incidents, SLO and DR simulation | 20 |
| Governance, FinOps and operational handover | 10 |
| **Total** | **100** |

**Pass:** >=85/100 and **zero critical findings**. Critical findings include concurrent writers, unapproved stateful replacement, secrets exposure, untested restore, prod mocks, wrong backend key or missing DBRE approval. Scores remain pending until real execution evidence is reviewed.

## 13. Exit criteria and handoff

Record the tested revision, scope, account, state versions, approvals, stop criteria, service checks and decision owner in the ADR. Use the lab’s `acceptance.md` and restricted evidence links. Keep incomplete assessments pending. A local pass cannot authorize production cutover.

### Official references

- [OpenTofu migration guide](https://opentofu.org/docs/intro/migration/migration-guide/)
- [Provider dependency lock file](https://opentofu.org/docs/language/files/dependency-lock/)
- [OpenTofu S3 backend](https://opentofu.org/docs/v1.11/language/settings/backends/s3/)
- [Terragrunt run queue](https://docs.terragrunt.com/features/stacks/run-queue/)
- [Terragrunt output dependencies](https://docs.terragrunt.com/reference/hcl/blocks/dependency/)
- [Terragrunt run options](https://docs.terragrunt.com/reference/cli/commands/run/)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [Kubernetes disruption budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Google SRE burn-rate alerting](https://sre.google/workbook/alerting-on-slos/)
- [MongoDB elections](https://www.mongodb.com/docs/manual/core/replica-set-elections/)
- [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [Kafka topic settings](https://kafka.apache.org/41/configuration/topic-configs/)
- [Elasticsearch snapshots and restores](https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore)
- [OpenTofu saved plan application](https://opentofu.org/docs/v1.11/cli/commands/apply/)
- [GitHub Actions OIDC with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [OpenTofu module refactoring](https://opentofu.org/docs/language/modules/develop/refactoring/)

> **Operational check.** OpenTofu supports S3 lock files. Confirm the selected backend settings and permissions with the pinned CLI. [OpenTofu S3 backend](https://opentofu.org/docs/v1.11/language/settings/backends/s3/).

[← 059](059-terragrunt-dependency-graphs-remote-state-cicd-enterprise-orchestration.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 060](../labs/chapter-060/) · [061 →](061-ansible-foundations-architecture-inventory-configuration-management.md)
