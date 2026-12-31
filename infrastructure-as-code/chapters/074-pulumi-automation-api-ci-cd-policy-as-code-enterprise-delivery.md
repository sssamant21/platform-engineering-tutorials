# Chapter 074 — Pulumi Automation API, CI/CD Pipelines, Policy as Code and Enterprise Delivery

[← 073](073-pulumi-stack-configuration-secrets-state-backends-enterprise-governance.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 074](../labs/chapter-074/) · [075 →](075-pulumi-enterprise-platform-automation-multi-cloud-sre-dbre-reliability-capstone.md)

**Part 15 — Pulumi · Chapter 074/120 · Enterprise SRE/DevOps/DBRE**

## Outcomes and prerequisites

A reviewer approves revision A. Before the canary starts, a retry selects revision B. Should the pipeline continue? In this chapter you will reject a changed review, exercise a mandatory Pulumi policy and verify exactly which resources a preview proposes.

Complete Chapters 071–073 first. Use Python 3.12 and Bash for the offline suite. The optional integration lab uses Linux x86-64, venv, curl, tar, sha256sum and internet access for installation. No cloud credentials are required.

## 1. Reference architecture

The Python Automation API drives the Pulumi CLI. A local workspace runs a project from a directory. An inline program instead supplies code to the Automation API. Both approaches need a compatible CLI, a backend and the runtimes and plugins required by the program. The caller must verify its own target and permissions.

| Stage | Evidence to collect | Stop condition |
|---|---|---|
| Validate | Source revision, dependency pins, tests and trusted runner | Changed or unverified input |
| Preview | Stack, backend, provider identity, policy results and proposed operations | Unknown target, unexpected deletion or failed policy |
| Approve | Reviewer, expiry, change ticket and the exact reviewed artifacts | Missing, expired or superseded approval |
| Canary | Deployment ID, bounded scope and recovery owner | Partial failure or a conflicting operation |
| Health | Observation window, request count, error rate, latency and DB health | Missing measurements or breached threshold |
| Promote | Fresh target-specific preview and matching approval | Any material difference from the reviewed change |

A production review should bind the source, configuration version, policy version, target and preview evidence to one immutable record. The simulator uses a string to represent that record. It cannot verify a signature or detect a changed artifact mislabeled with an old ID.

## 2. CI/CD design and security

Run untrusted change requests on isolated workers without deployment credentials. Preview executes code, including policy code. Keep credentials, runner caches and writable state separated from untrusted jobs. On a protected revision, acquire short-lived credentials with the intended audience and a restricted subject. Verify the effective account, region and role before each operation.

This GitLab example assumes Bash and Python 3.12 on a clean runner. The manual job requires a protected default branch and a runner tagged `isolated-linux-x64` with the lab prerequisites. Configure runner protection in GitLab. The example has no deployment job.

~~~yaml
stages: [test, preview]
policy_test:
  stage: test
  script:
    - cd infrastructure-as-code/labs/chapter-074
    - bash run-preflight.sh
local_preview:
  stage: preview
  tags: [isolated-linux-x64]
  needs: [policy_test]
  rules:
    - if: '$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
      when: manual
      allow_failure: false
  script:
    - cd infrastructure-as-code/labs/chapter-074
    - bash run-native.sh
~~~

The manual job blocks completion when included. It does not establish independent deployment approval. For real deployments, configure protected environments and required reviewers. Use a GitLab resource group or GitHub Actions concurrency group keyed to the target. Serialize other writers to that stack too. A stale queued release must recheck its revision after acquiring the slot. On GitHub, grant `id-token: write` only to jobs requiring federation and restrict cloud trust to the intended repository and environment.

## 3. Policy as code and delivery contracts

Review both the mandatory policy decision and the actual preview URNs. For GitHub.com repositories created after July 15, 2026, the default OIDC subject includes immutable owner and repository IDs. Check the issued claim format before configuring trust. Keep raw tokens out of evidence.

Three checks answer different questions.

| Check | What it establishes | Remaining risk |
|---|---|---|
| [Offline gate](../labs/chapter-074/delivery_gate.py) | Exact synthetic fields, Boolean controls, reviewed policy and file hashes | A contributor could alter the validator and evidence together |
| [Mandatory stack policy](../labs/chapter-074/policy/__main__.py) | Exactly one component of type `iac:lab:Release` has the required name and no second release of that type exists | A resource name cannot authenticate an approver |
| [Automation runner](../labs/chapter-074/automation_preview.py) | Expected backend, operation counts, exact preview URNs and empty checkpoint | Local preview cannot demonstrate cloud permissions or successful deployment |

A local policy pack can be left off an invocation. Require the approved pack on every relevant preview and update or enforce equivalent centrally managed controls. Treat missing enforcement as a failed check. Collect approval, workload identity, backup and telemetry evidence from trusted systems instead of accepting a manifest supplied by the change author.

## 4. Automation API fundamentals

Use `create_stack` when an existing stack would be an error. Use `select_stack` when a missing production stack would be an error. Reserve `create_or_select_stack` for workflows where both outcomes are expected. Verify the backend before selecting a stack and recheck the effective identity afterward.

~~~python
events = []
result = stack.preview(
    policy_packs=pack, color="never", on_event=events.append
)
~~~

The summary counts proposed operations. The event stream identifies affected URNs. The runner checks both because an unexpected resource could leave the total unchanged. Retain redacted evidence and avoid logging raw events or checkpoints.

### Lab A — Test the delivery contract

From the repository root, run the standard-library checks.

~~~bash
cd infrastructure-as-code/labs/chapter-074
bash run-preflight.sh
~~~

Expect the safe fixture to pass, the unsafe fixture to return 1 and 69 tests to pass. Invalid JSON returns 2. The gate rejects duplicate fields, weakened control groups and unreviewed source changes. Update the reviewed hashes only after an independent source review.

### Lab B — Run a mandatory policy with Automation API

Stay in the lab directory. Review the scripts first. The [setup script](../labs/chapter-074/run-native.sh) installs the pinned direct dependencies and verifies the CLI archive in temporary storage. For production, also lock transitive packages and verify runner image provenance.

~~~bash
bash run-native.sh
~~~

1. The runner starts an isolated process with a fresh CLI home, private file backend and random passphrase. It creates dev and writes configuration in a copied project. These steps modify local files.
2. A preview of `lab-denied` must fail with the specific policy violation. A missing pack or unrelated CLI failure fails the exercise.
3. A preview of `lab-approved` must propose exactly two creates, the stack root and a synthetic component. No provider-managed infrastructure is involved.
4. The runner exports the checkpoint and verifies that no resources were deployed. It calls neither update nor destroy. Temporary files are removed on normal exit.

### Lab C — Reject a stale approval and a failed canary

The [simulator](../labs/chapter-074/pipeline_sim.py) requires explicit Boolean decisions and the same review ID at each stage. Run this example in the lab directory.

~~~bash
python3 - <<'PY'
from pipeline_sim import Pipeline, ORDER, healthy

for review, samples, errors, latency in [
    ("B", 1500, 0.002, 180),
    ("A", 1500, 0.012, 180),
    ("A", 1500, 0.002, 180),
]:
    pipeline = Pipeline()
    for stage in ORDER:
        decision = healthy(samples, errors, latency) if stage == "health" else True
        current = "A" if stage in ORDER[:3] else review
        try:
            pipeline.advance(stage, allowed=decision, review=current)
        except PermissionError:
            print("Stopped at", stage)
            break
    else:
        print("Promoted")
PY
~~~

Expect a stop at canary for the changed review, a stop at health for 1.2% errors, then a simulated promotion. The example assumes one five-minute window with at least 1,000 requests, an error fraction strictly below 1% and p99 latency at most 250 ms. Production checks must also verify observation freshness, baseline comparisons, error budget, replication lag and quorum. An earlier green result cannot substitute for fresh telemetry.

### Lab D — Partial failure tabletop

An AWS canary succeeded but the Azure job timed out. Freeze promotion, preserve both operation IDs and check whether the Azure operation still owns a lock. A timeout does not establish that an update stopped or rolled back. Compare provider inventory with each checkpoint, inspect a refresh preview and decide whether to preserve or revert any manual changes.

Keep separate target-specific approvals, credentials and recovery objectives. For a proposed database replacement, require point-in-time recovery coverage and a tested restore before proceeding. Obtain a new preview and approval for any changed recovery plan. A stack checkpoint cannot restore database records.

## 5. Production SRE/DBRE incidents

| Incident | Detection | Containment |
|---|---|---|
| Wrong stack selected | identity mismatch | abort |
| Wrong AWS account | caller mismatch | stop |
| Wrong Azure subscription | tenant/sub mismatch | stop |
| OIDC subject spoofing | claims mismatch | revoke |
| CI token leakage | audit alert | rotate |
| Privileged runner compromised | anomalous job | isolate |
| Pulumi CLI/SDK mismatch | version error | pin |
| Provider plugin tampering | digest mismatch | quarantine |
| Automation API lock | concurrent operation | identify owner |
| Stale preview | resource drift | re-preview |
| Approval bypass | missing signature | reject |
| CrossGuard policy failure | policy diagnostic | remediate |
| Policy pack unavailable | missing enforcement | fail closed |
| Destructive replace | preview replace | DBRE review |
| Failed update | partial state | freeze |
| RDS/Aurora replacement | data risk | PITR gate |
| PostgreSQL replica lag | replication alarm | stop |
| MongoDB primary election | topology alert | protect quorum |
| Redis failover | p99 regression | halt |
| MSK ISR shrink | under-replicated | halt |
| OpenSearch shard pressure | disk/latency | capacity plan |
| EKS rollout disruption | PDB error | stop |
| AKS node drain blocked | eviction failure | pause |
| Backup integrity failure | checksum error | block |
| State checkpoint loss | backend error | restore plan |
| Canary health regression | SLO burn | stop promotion |
| Cloud API throttling | 429 errors | bounded backoff |
| Secret output leaked | log scan | revoke |
| Audit evidence missing | compliance gap | reject |
| FinOps cost spike | budget alert | owner review |

## 6. Production runbooks

**R1 Pipeline preflight** — validate signed source, runner, project, stack, backend, account/subscription and provider pins.

**R2 Identity** — verify OIDC audience/subject, scoped role, token expiry and protected environment.

**R3 Preview review** — inspect creates, deletes, replacements, drift, policy findings and change approval.

**R4 Lock conflict** — identify active operation, preserve logs, never blindly clear locks.

**R5 Partial update** — freeze later stages, capture checkpoint and events, obtain SRE/DBRE recovery approval.

**R6 Stateful recovery** — verify PITR, backups, replicas, RPO/RTO and restore drill before database changes.

**R7 Canary SLO failure** — stop promotion, inspect telemetry, choose safe rollback/forward-fix with owners.

**R8 Supply chain** — quarantine tampered artifacts, revoke credentials and rebuild from pinned inputs.

**R9 FinOps** — review unexpected resource additions, retention, cost tags and budgets.

**R10 Post-deployment** — verify SLO, backup, state encryption, audit trail, drift and handover.

## 7. 100-point acceptance

| Domain | Points |
|---|---:|
| Automation API and architecture | 20 |
| CI/CD, identity and supply-chain controls | 20 |
| Policy as code and approval gates | 20 |
| Executable offline pipeline and tests | 15 |
| SRE/DBRE incidents, recovery and runbooks | 15 |
| Audit, observability and handover | 10 |
| **Total** | **100** |

Pass >=85 with zero critical findings. Critical failures include a wrong target, unauthorized destroy/replacement, exposed credentials, missing restore evidence, bypassed policy, or unapproved production change. Require actual CI evidence, native preview, DBRE restore drill and signatures for production acceptance.

**Validation scope** — Offline tests and local Automation API policy previews passed. Hosted CI execution, federated cloud identity, deployment, canary telemetry and database recovery require separate evidence.

> **Operational check.** Local Automation API programs rely on the Pulumi CLI even when the caller never types a CLI command. Verify the SDK and CLI versions together. [Automation API](https://www.pulumi.com/docs/iac/concepts/automation-api/).

## 8. Official references

- [Automation API](https://www.pulumi.com/docs/iac/concepts/automation-api/)
- [Python SDK and Automation API](https://www.pulumi.com/docs/reference/pkg/python/pulumi/)
- [Preview](https://www.pulumi.com/docs/iac/cli/commands/pulumi_preview/)
- [State and backends](https://www.pulumi.com/docs/iac/concepts/state-and-backends/)
- [Pulumi policies](https://www.pulumi.com/docs/discovery-governance/concepts/policy-as-code/)
- [Continuous delivery](https://www.pulumi.com/docs/iac/operations/continuous-delivery/)
- [GitLab CI syntax](https://docs.gitlab.com/ci/yaml/)
- [GitLab resource groups](https://docs.gitlab.com/ci/resource_groups/)
- [GitLab cloud federation](https://docs.gitlab.com/ci/cloud_services/)
- [GitLab deployment approvals](https://docs.gitlab.com/ci/environments/deployment_approvals/)
- [GitHub Actions OIDC](https://docs.github.com/en/actions/concepts/security/openid-connect)
- [GitHub environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)
- [Pulumi Policy Python SDK](https://www.pulumi.com/docs/reference/pkg/python/pulumi_policy/)

[← 073](073-pulumi-stack-configuration-secrets-state-backends-enterprise-governance.md) · [Part 15](../README.md#part-15) · [Contents](../README.md) · [Lab 074](../labs/chapter-074/) · [075 →](075-pulumi-enterprise-platform-automation-multi-cloud-sre-dbre-reliability-capstone.md)
