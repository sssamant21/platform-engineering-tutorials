# Chapter 059 — Terragrunt Dependency Graphs, Remote State, CI/CD and Enterprise Orchestration

[← 058](058-terragrunt-foundations-dry-configuration-includes-multi-environment-orchestration.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 059](../labs/chapter-059/) · [060 →](060-opentofu-terragrunt-enterprise-platform-engineering-reliability-migration-capstone.md)

**Part 12 — OpenTofu and Terragrunt | Chapter 059 of 120**  
**Audience:** Platform SRE, DBRE, DevOps, cloud security and change owners.  
**Prerequisites** — Chapters 056–058, Terragrunt 0.93.8, OpenTofu 1.11.5, Python 3.9+ and Bash 4+ on Linux or WSL2 with a Linux filesystem. The pins reproduce this lab.

> **Scope.** The exercises use built-in resources in disposable local directories. The S3 examples are rendered offline. Approval records are simulated. Do not supply cloud credentials or point this runner at existing infrastructure.

## 1. Outcomes and architecture

By the end of this exercise, you should be able to explain why a downstream plan can become stale without any change to its own state. You will detect that condition, block the plan and recover from a partial deployment.

A Terragrunt **unit** has its own configuration and state. A directed acyclic graph (DAG) expresses which units need other units. Terragrunt orders execution while OpenTofu plans and applies changes within each unit. A failure in one unit does not undo previous writes.

| Unit | Inputs and dependencies | Independent readiness evidence |
|---|---|---|
| Network | Account, region, address allocation | Subnet identity and route checks |
| Identity | Approved workload permissions | Expected caller and permitted operations |
| Cluster | Network and identity outputs | Healthy nodes and API access |
| Database | Network outputs and service identity | Connectivity, encryption and tested restore |
| Application | Cluster and database contracts | Successful client transaction and SLOs |

This is a design example. Only network and database are exercised locally. A managed database need not depend on a cluster just because it appears later in a deployment checklist.

## 2. Dependency graph design

Use `dependency` when a consumer reads upstream outputs. Use `dependencies` for ordering alone. Review the full set of affected units, including readers of shared configuration and dependencies outside the selected directory. The DOT graph points from the consumer to its prerequisite. For creation, plan the prerequisite first.

In this example the database reads a network identifier, the producer’s environment and a versioned output.

~~~hcl
dependency "network" {
  config_path = "../network"
}
inputs = {
  network_id          = dependency.network.outputs.network_id
  network_environment = dependency.network.outputs.network_environment
  contract_version    = dependency.network.outputs.contract_version
}
~~~

**Why downstream plans expire.** Suppose the network state contains v1. A network plan proposes v2. Planning the database in the same queue can still read v1 because the network plan has not yet written v2. After the approved network apply, re-read its outputs, verify their types and target identity, and regenerate affected consumer plans. A database state lock cannot establish the freshness of a separate network state. Never substitute mock IDs during promotion.

For the pinned release, `terragrunt run --all --parallelism 1 -- plan` limits the queue to one unit at a time. The engine has separate parallelism within each unit. Neither setting serializes other CI pipelines. Keep dependency ordering enabled. Multi-unit applies can add automatic approval flags, so this exercise applies only explicitly inspected single-unit plans.

## 3. Remote state and security

Terragrunt 0.93.8 can append -auto-approve to apply and destroy under run --all. Its --no-auto-approve flag disables that behavior. Put approval before execution and verify each unit’s plan and upstream state again. A queue parallelism limit of one cannot exclude a second pipeline.

The examples derive each key from `path_relative_to_include()` under a shared root. For the default workspace, compare the effective backend endpoint, bucket and object key. For nondefault workspaces also resolve the workspace prefix. Check the bucket owner and runner identity against approved inventory.

| Unit directory below root | Expected S3 object key |
|---|---|
| dev/acct-dev/us-east-1/network | iac/dev/acct-dev/us-east-1/network/terraform.tfstate |
| dev/acct-dev/us-east-1/database | iac/dev/acct-dev/us-east-1/database/terraform.tfstate |
| prod/acct-prod/us-east-1/network | iac/prod/acct-prod/us-east-1/network/terraform.tfstate |
| prod/acct-prod/us-east-1/database | iac/prod/acct-prod/us-east-1/database/terraform.tfstate |

A directory rename can change the key and make a managed system look empty. Stop on unexpected creates. Freeze writers and reconcile backend versions, lineage, serial, audit history and real resource IDs before approving any migration. Never force-unlock an active writer.

Check encryption, key recovery, versioning, access logging and lock object permissions. Test contention using an approved disposable backend. A command lock can end between plan and apply. Keep cross-job writer exclusion through review, execution and verification. Protect plans, JSON, caches and state like secrets. Test recovery in isolation and verify database recovery separately.

## 4. Enterprise CI/CD

### Separate validation from deployment

1. Run untrusted pull requests on isolated, disposable runners with no production role, secrets, write token or privileged caches. Terragrunt evaluation can run commands. Do not execute untrusted checkout contents in a privileged workflow.
2. For a protected revision, verify pinned tools, actions, module commits and provider lock files. Resolve the affected graph, reject duplicate backend targets and validate identities before planning.
3. Grant short-lived, least-privilege roles only to authorized jobs. For GitHub Actions on AWS, restrict the OIDC audience and subject to the intended repository and environment or ref. Protect allowed deployment branches. Separate plan and apply roles.
4. Produce a distinct saved plan for each target. Inspect native JSON for instance addresses, provider identity, moves, replacements in either order, deletes, imports, drift, unknowns, output changes and failing checks. Block unresolved data-critical changes. Never infer database safety from the action name alone.
5. Bind approval to the protected commit, toolchain, inputs, target, upstream versions, state identity and exact plan digest. Store the approval independently of the artifact. A digest alone does not identify the approver. In GitHub environments one listed reviewer can release a job. Enforce independent DBRE and security decisions separately when both are required.
6. Before applying, recheck the approved evidence under writer exclusion. Invalidate the plan if anything changed or the review expired. Use the same pinned engine and the exact reviewed artifact. Passing a saved plan to apply bypasses the interactive review prompt.
7. Verify resource IDs, service health, database connections, backup status and the follow-up plan. On failure, halt affected consumers and inspect the failed unit for partial writes. Reconcile before resuming.

### What the local policy demonstrates

`examples/ci-policy.yaml.example` is a JSON-form YAML policy read by `approval.py`. It is not a hosted CI workflow. The exercise permits a first database create in dev or staging only. It models a 900-second approval window and compares plan bytes, selected source files, executor versions, backend path, absence of existing database state and the upstream snapshot. The in-process review simulates a decision. Real CI must authenticate reviewers, protect the record and prevent races between verification and execution.

### Why matching records are insufficient

Suppose the review and the current job both label the request as dev but point to a production state file. A comparison returns equality. The target is still wrong. The local runner supplies a separate state root and derives the expected path from that root, the environment and the database unit. In real CI, obtain the account, workspace and backend mapping from protected deployment inventory.

The simulation requires eight source files, including both generated backend files. It checks the format of each SHA-256 digest and rejects unexpected configuration files such as an added `database/unexpected.auto.tfvars`. A malformed or incomplete inventory fails even if both records match. These checks cover a fixed two-unit directory layout. They cannot authenticate a commit or reviewer.

## 5. Executable Lab A — OpenTofu contracts

Use a clean shell with trusted binaries on an absolute PATH and no TF_, TG_ or TOFU_ overrides. Review the supplied files before running from the repository root.

~~~bash
cd infrastructure-as-code/labs/chapter-059
bash run-preflight.sh
~~~

The full runner includes Labs B and C. It checks formatting, versions, a simulated production plan and 33 individual input failures. It applies four local dev contracts for graph, state, CI/CD and operations, then requires a clean plan. Contract keys are metadata. The production tfvars file is never applied. Temporary files are removed on normal exit.

## 6. Executable Lab B — Policy and automated tests

From the lab directory, run the Python checks without the CLIs.

~~~bash
bash run-preflight.sh --policy-only
~~~

The fixture gate requires four unique no-op contracts, the exact policy and the correct environment identity. A bad manifest with a good plan and a replacement plan with a good manifest must each exit 1. Malformed JSON or invalid invocation returns 2. The tests also change the approval age, event, source, backend and plan independently. The fixture gate is limited to synthetic evidence. Native checks in the drill cover only the known local resources.

## 7. Lab C — Terragrunt sandbox graph and partial failure

The runner renders four S3 keys with synthetic subnet outputs in temporary copies. It never initializes those S3 examples. The two executable environments use local state and real outputs from built-in resources.

1. Create the network unit, verify its output and test local lock contention. Release the test lock. Check the database dependency edge and rendered inputs.
2. Reject a database plan with readiness disabled. Confirm the completed network state is unchanged. Request a missing output and verify that planning fails.
3. Enable database readiness but fail the upstream network precondition. Require the queue to stop without creating a database plan. Repair the prerequisite.
4. Plan and simulate approval of the database create with v1. Add an unexpected variable file and verify that both old and freshly matched records fail. Remove the file. Change the network output definition to v2 and verify that the source change invalidates the old review.
5. Capture a comparison record immediately before applying the network plan. The record is for testing only. After the network write, require the same network ID and lineage, a higher serial and the v2 output. Compare every evidence field. Only the upstream snapshot digest should differ. Reject the comparison record even though the saved database plan has identical bytes.
6. Discard the stale plan. Inspect the regenerated v2 plan, issue a fresh simulated approval and apply the database unit. Reject approval reuse after the state appears. Require no changes in both follow-up plans.
7. Restore the local database contract snapshot in a separate directory. Compare checksums, values and the follow-up plan. Add a reverse dependency in the temporary tree and verify cycle rejection. Repeat in staging and verify four distinct state histories.
8. Point staging at the dev network, then test incorrect staging metadata separately. Require each plan to fail for the expected environment mismatch. Restore the configuration, require clean plans and compare all four state files byte for byte.

A successful contract restore says nothing about recovering database transactions. Production acceptance still requires an encrypted backend recovery drill, verified PITR, measured data loss and elapsed service recovery time.

## 8. SRE/DBRE incident scenarios

| Failure | Signal | Triage | Safe response |
|---|---|---|---|
| Graph cycle | dependency evaluation error | graph edges | redesign boundary |
| Missing output | downstream evaluation fails | upstream state/output | repair contract |
| Backend key collision | unexpected creates | root/key/account | freeze writers |
| Concurrent applies | lock timeout | CI jobs, lock owner | serialize |
| Backend outage | init/state errors | object store/KMS | fail closed |
| Partial apply | only some units changed | per-unit state/real IDs | reconcile and resume |
| Provider throttling | 429, retries | concurrency/quotas | reduce parallelism |
| PostgreSQL/RDS replacement | delete/create plan | provider schema, DB lifecycle | deny, DBRE approval |
| MongoDB replication lag | stale secondaries | oplog, disk, network | pause rollout |
| DB connection storm | pool exhaustion | peak pods × processes × pool size, including surge and draining pods | throttle/backpressure |
| Kubernetes rollout stall | pods not ready | events, probes, PDB | halt downstream |
| KMS denied | state access failure | OIDC/key policy | restore least privilege |
| Secret exposure | CI artifact alert | logs, state ACL | revoke/rotate |
| Stale approved plan | apply mismatch | commit, drift, serial | replan |
| State divergence | wrong lineage | backup and real IDs | isolated restore/forward repair |

## 9. Troubleshooting

From the lab directory, isolate version, formatting and policy issues.

~~~bash
bash examples/readonly-diagnostics.sh.example
python3 -m unittest -v test_orchestration_gate.py test_approval.py
~~~

In a trusted disposable environment directory, inspect `terragrunt dag graph`. In a unit, examine `terragrunt render --disable-dependent-modules --json` privately and verify the required outputs with a plan. Rendering alone may miss a planning failure. Initialization can write files and download dependencies even if backend initialization is disabled. Keep sensitive logs and artifacts out of tickets.

## 10. Operational runbooks

**R1 Preflight:** record pinned versions, unit/account/region, unique key, exclusive lock, encrypted backup, restore proof, ticket and DBRE/security approval.

**R2 DAG failure:** freeze downstream, identify missing output/cycle, repair upstream, replan.

**R3 Backend collision:** stop writers, preserve lineage/serial and audit, identify authoritative state before migration.

**R4 Partial graph apply:** inventory successful units, compare actual resources, isolate failed unit, approve safe continuation.

**R5 Database incident:** block unapproved replacement; validate PITR, backup, connections, replication and maintenance approval.

**R6 CI security:** revoke compromised identity, restrict artifacts, rotate secrets, audit OIDC trust.

**R7 Disaster recovery:** restore encrypted state in isolated backend, validate checksum/lineage/IDs and RPO/RTO, approve cutover.

**R8 Post-apply:** validate SLO, DB connectivity, drift, backups, FinOps and signed handover.

## 11. 100-point acceptance

| Domain | Points |
|---|---:|
| Dependency DAG and output contracts | 20 |
| State isolation, encryption and locking | 20 |
| Secure CI/CD, reviewed plans and approvals | 20 |
| Policy automation and negative testing | 15 |
| SRE/DBRE incidents, partial failure and DR | 15 |
| Governance, FinOps and handover | 10 |
| **Total** | **100** |

Pass **>=85/100** with zero critical findings. Critical: state collision, concurrent writers, unapproved database deletion, leaked production secrets, missing tested restore or untrusted PR cloud access.

## 12. Exit criteria

Submit graph/effective-config evidence, state-key inventory, isolated restore results, reviewed native plans, CI policy logs, incident timeline, DB health/SLO proof and sign-offs. Publication is not live acceptance.

### Official references

- [Terragrunt run queue](https://docs.terragrunt.com/features/stacks/run-queue/) and [run options](https://docs.terragrunt.com/reference/cli/commands/run/)
- [Output dependencies](https://docs.terragrunt.com/reference/hcl/blocks/dependency/) and [ordering-only dependencies](https://docs.terragrunt.com/reference/hcl/blocks/dependencies/)
- [Remote state](https://docs.terragrunt.com/reference/hcl/blocks/remote_state/), [OpenTofu S3 settings](https://opentofu.org/docs/v1.11/language/settings/backends/s3/) and [state locking](https://opentofu.org/docs/v1.11/language/state/locking/)
- [Saved plans](https://opentofu.org/docs/v1.11/cli/commands/plan/) and [apply behavior](https://opentofu.org/docs/v1.11/cli/commands/apply/)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use), [AWS OIDC trust](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) and [environment approvals](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)

> **Operational check.** Terragrunt reverses dependency order for destruction. Verify the entire selected queue before approving a destructive operation. [Terragrunt run queue](https://docs.terragrunt.com/features/stacks/run-queue/).

[← 058](058-terragrunt-foundations-dry-configuration-includes-multi-environment-orchestration.md) · [Part 12](../README.md#part-12) · [Contents](../README.md) · [Lab 059](../labs/chapter-059/) · [060 →](060-opentofu-terragrunt-enterprise-platform-engineering-reliability-migration-capstone.md)
