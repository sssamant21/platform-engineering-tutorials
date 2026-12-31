# Chapter 092 — IaC Drift Observability, State Reconciliation, Change Intelligence and Automated Detection

[← 091](091-iac-observability-architecture-telemetry-slos-operational-dashboards.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 092](../labs/chapter-092/) · [093 →](093-iac-incident-correlation-root-cause-analysis-change-failure-detection-reliability-engineering.md)

**Part 19 — Observability and Drift · Chapter 092/120 · SRE / DevOps / DBRE**

## 1. Learning outcomes and threat model

A DBRE resizes a database during an incident. Git and the last saved state still say small. A fresh inventory says large and also finds a bucket absent from both records. Should the platform shrink the database and remove the bucket?

**Hold both actions.** The resize may be protecting availability. The bucket may have another owner. In the [lab](../labs/chapter-092/README.md), identify each difference, verify observation quality, correlate the change and choose a response. A second exercise uses disposable local state to show why different planning modes can give different answers.

## 2. Enterprise architecture

| Evidence | Question | Example failure |
|---|---|---|
| Desired configuration | What revision and inputs were approved? | Emergency change never merged back |
| Managed bindings | What object does each address or stack entry own? | Wrong import, workspace or state version |
| Actual inventory | Which objects and properties did the provider return? | Missing page, expired identity or unsupported field |
| Effective policy | Which controls actually enforce a decision? | Audit-only admission |
| Runtime health | What would reverting the difference do to users? | Smaller instance cannot meet latency targets |

Pin the target, revision, state lineage and serial where available, observation interval and collector identity. Record requested and returned scopes, authorization errors, pagination completion and unsupported properties. Recheck after concurrent writes. Classify incomplete observations as **unknown** before interpreting an absent object as deleted.

Keep provider inventory access separate from remediation credentials. A planning job can execute plugins, access secrets or acquire backend locks. Run only reviewed code with trusted tools. Never give untrusted pull requests production credentials. Store restricted raw evidence separately from sanitized findings. Correlate findings by stable object identity, property and target across scans. Close a finding only after a fresh scan and a service check.

## 3. Drift taxonomy and reconciliation semantics

| Drift type | Example | Preferred response |
|---|---|---|
| Configuration | manual instance resize | inspect ticket, diff and performance |
| State | stale or incorrectly imported resource | backup state, refresh and review |
| Identity | IAM wildcard or changed OIDC trust | quarantine, revoke exposure |
| Policy | OPA/Sentinel/cloud deny becomes advisory | block deployment, verify enforcement |
| GitOps | Argo CD/Flux observed revision differs | validate source and controller ownership |
| Database | parameter/backup/replication divergence | DBRE review, backup and measured restore |
| Security | public ingress, encryption disabled | incident response and bounded rollback |
| Cost | orphan resource or unapproved capacity | validate owner and impact before cleanup |
| Evidence | stale audit or broken integrity chain | treat state as UNKNOWN, recollect |
| Unknown | incomplete inventory/provider failure | fail closed and never auto-remediate |

**Detection is not authorization.** A finding alone must not trigger `terraform apply`, `destroy`, state manipulation, cluster recreation or data deletion. Emergency change can be legitimate. Record owner, ticket, expiration, compensating controls and a planned merge-back to source of truth.

## 4. Native detection patterns

### Terraform and OpenTofu

Use an initialized, reviewed workspace and verify the backend, identity, variables and provider versions first. A refresh-only **plan** previews updates to tracked state and outputs. A normal plan also considers configuration changes. Neither enumerates every untracked resource in an account. Applying a refresh-only plan writes state and requires separate review.

Use `plan -detailed-exitcode` with either engine. Capture the exit status immediately. Zero means no proposed difference in that mode, one means error and two means a difference. Reject unexpected statuses. Treat saved plans, state and `show -json` output as sensitive. Avoid posting them to CI logs.

| Plan JSON | Interpretation |
|---|---|
| `resource_drift` | Changes detected during refresh for tracked resources, when available |
| `resource_changes[].change.actions` | Proposed operations, including create, update and delete |
| `["delete","create"]` or `["create","delete"]` | Replacement in the specified order. Both include deletion |
| `output_changes` | Outputs may change independently of any provider-side mutation |
| `change.after_unknown` | Values still unknown at plan time. Defer affected safety decisions |

A missing action list or unsupported format requires investigation. Inspect the entire plan and provider-specific effects before a decision. An update may still restart a database.

### Other deployment tools

| Tool | Observation | Limit or next step |
|---|---|---|
| Pulumi | `pulumi refresh --preview-only --diff` | Inspect differences without persisting the refresh. Review desired updates separately |
| CloudFormation | `aws cloudformation detect-stack-drift --stack-name example-stack` | Poll `describe-stack-drift-detection-status` with the returned detection ID. Check resource results and unsupported properties. Inspect nested stacks separately |
| Bicep | `az deployment group what-if --resource-group example-rg --template-file main.bicep` | What-if requires deployment permissions. Use a separate authorized job. Verify unresolved expressions with resource APIs |
| Ansible | `ansible-playbook --check --diff -i lab.ini site.yml` | Review module support and tasks forcing normal execution first. Diffs can expose secrets |
| Kubernetes | `kubectl diff -f ./manifests/` | Server-side dry-run may require create or patch permissions. Status 1 means differences and greater than 1 means error. Protect Secret output |
| Argo CD and Flux | Compare desired revision, observed revision, controller conditions and exclusions | Determine who owns each field. Check self-healing and suspension before an emergency patch |

These are staging patterns. Use AWS Config and CloudTrail, Azure Resource Graph and Activity Logs, or Google Cloud Asset Inventory and Cloud Audit Logs to corroborate native reads. Account for collection delay, exclusions and regional scope.

## 5. Change intelligence and risk model

Join findings to Git commits, pipeline runs, cloud audit actors, change tickets, service owner, time window, exception status, policy decisions, topology and business impact. Record **detection latency** (change time to first observation), **classification latency**, **time to safe resolution**, false-positive rate, coverage and evidence freshness. A change without a matching ticket is not automatically malicious, but it must not be silently approved.

Recommended risk dimensions: production scope, public exposure, regulated data, destructive plan, privileged identity, database/DR dependency, missing backup, missing telemetry, stale inventory and blast radius. Missing fields yield **UNKNOWN/quarantine**. Do not auto-reconcile critical, destructive, database, identity, policy or unknown findings.

## 6. Observability and SLOs

| Signal | Purpose |
|---|---|
| `iac_drift_scan_total{outcome}` | scanner health and errors |
| `iac_drift_findings{severity,environment}` | outstanding risk |
| `iac_drift_detection_latency_seconds` | time to discover change |
| `iac_drift_snapshot_age_seconds` | stale observation |
| `iac_drift_inventory_coverage_ratio` | completeness |
| `iac_drift_reconciliation_total{outcome}` | rollback/closure quality |
| `iac_drift_auto_remediation_block_total{reason}` | safety breaker |
| `iac_drift_audit_evidence_gaps` | missing provenance |
| `iac_dbre_recovery_readiness` | verified backup/restore status |

For an example 30-day detection objective, divide independently confirmed critical changes detected within 15 minutes by **all** confirmed critical changes due for assessment. Include missed events from audit reconciliation or controlled probes. Show unknown when the denominator is zero. A scanner cannot discover its own blind spots using only its successful findings.

Track returned expected IDs divided by independently expected IDs. Report unexpected objects separately. A fleet coverage target of 99% never authorizes remediation of an incompletely observed target. Alert on missing scheduled scans, incomplete pages and stale records even when the finding count is zero. Keep resource IDs in restricted records rather than metric labels.

## 7. Executable hands-on labs

### Lab A — Check the observation

Start at the repository root with Python 3.10+ and Bash. Keep the same shell for the remaining steps.

~~~bash
cd infrastructure-as-code/labs/chapter-092
bash run-preflight.sh
~~~

Expect a pass for the complete record, a deliberate rejection for the unsafe record and 134 passing tests. The CLI returns 0 on acceptance, 1 on rejection and 2 on invalid invocation or unreadable primary inputs. Only an explicit rejection satisfies the negative test.

The simulated clock reads minute 100. The event occurred at 94 and was observed at 98, giving four minutes of detection latency and two minutes of snapshot age. The gate expects two pages containing app and db. Both must be present. The 32 control flags, RPO and RTO remain claims. No backup is restored by this exercise.

### Lab B — Compare three snapshots

~~~bash
python3 - <<'LAB'
from drift_gate import ROOT, read
from snapshot_diff import assess
errors, rows = assess(**read(ROOT/'snapshots.json'))
assert not errors
pairs = [(r['resource'], r['kind']) for r in rows]
assert pairs == [('db','three_way_mismatch'), ('unmanaged','unmanaged')]
assert rows[0]['desired_matches_state'] and not rows[0]['state_matches_actual']
print(pairs)
LAB
~~~

This deliberately divergent example is separate from the clean scan. The comparator preserves presence and pairwise agreement without returning raw attribute values. A resource key may itself be sensitive. Strict comparison distinguishes booleans, integers and floats, preserves list order and ignores object key order. Normalize provider defaults, sets, units and computed attributes using the provider schema first.

| Desired / managed / actual | Finding | Investigation |
|---|---|---|
| Yes / yes / yes, unequal | three_way_mismatch | Determine which pair agrees. If none agree, recheck timing and object mapping |
| Yes / yes / no | missing_remote | Confirm the exact ID with an independent read |
| Yes / no / yes | unmanaged_desired | Check other owners before proposing import |
| No / yes / yes | unowned_state | Inspect removed configuration and address moves |
| Yes / no / no | desired_only | Check pending deployment |
| No / yes / no | state_only | Investigate stale bindings and deletion history |
| No / no / yes | unmanaged | Find the owner and applicable policy |

### Lab C — Break the evidence chain

~~~bash
python3 -m unittest test_integration.Integration.test_page_missing test_integration.Integration.test_binding test_integration.Integration.test_approval
~~~

The tests remove a page, swap identifiers and challenge the approval window. The fixture models an exception approved at minute 91 and expiring at 110. Its legacy time_skew_minutes field measures elapsed time from approval to event. It does not measure clock synchronization. Production review requires independently authenticated records, scoped approvals and verified timestamps. Matching strings cannot prove authorization or causality.

### Lab D — Choose a response

~~~bash
python3 - <<'LAB'
from remediation_gate import decide
case = dict(environment='staging',kind='configuration',severity='low',
            destructive=False,database=False,fresh=True,
            inventory_complete=True,approved=True,allowlisted=True)
assert decide(case) == 'proposal_only'
assert decide(dict(case,environment='production')) == 'review'
assert decide(dict(case,database=True)) == 'quarantine'
assert decide(dict(case,inventory_complete=False)) == 'quarantine'
LAB
~~~

Proposal means draft a change for review. Quarantine blocks automation and escalates to an owner. No outcome authorizes apply. Derive the risk inputs from fresh evidence for each finding. The classifier is a separate simulation.

### Lab E — Compare planning modes locally

Use trusted Terraform 1.11.4 and OpenTofu 1.9.1 binaries on PATH or retest with your selected versions. Each invocation creates a temporary working directory, applies one built-in terraform_data resource and destroys only that lab resource. It uses no external provider or remote backend.

~~~bash
bash run-local.sh terraform
bash run-local.sh tofu
~~~

| Experiment | Expected result |
|---|---|
| Unchanged baseline | Exit 0 |
| Explicit replacement request | Exit 2 with ordered delete and create actions |
| Remove only the resource declaration | Refresh-only exits 0. Normal planning exits 2 with a deletion |
| Restore configuration and change the marker file | Refresh-only detects an output change. Normal planning proposes an input update |
| Restore marker and tear down | Clean plan and empty final state |

The script checks that planning preserved the state file. It never applies the replacement or removal plans. The marker is a local input. This exercise cannot establish how a cloud provider detects remote drift.

### Lab F — Staging validation still required

In an authorized disposable environment, record a baseline, make one reversible property change outside IaC and create one tagged unmanaged object. Compare provider inventory, both plans and the audit event. Simulate a missing page and confirm promotion stops. Restore only owned resources under review, then verify inventory, application health and alert delivery. Rehearse database recovery separately and record actual recovered transaction age and time to service restoration.

## 8. Sixty production incident scenarios

| # | Scenario | Immediate containment |
|---|---|---|
| 1 | Terraform detects an unapproved RDS instance class change | Check the resize audit event and current load before reverting capacity. |
| 2 | OpenTofu state references a deleted VPC | Verify VPC identity, region and dependent routes before planning recreation. |
| 3 | AWS console security group opens database ingress | Confirm exposure and coordinate containment with security and DBRE. |
| 4 | Azure NSG rule bypasses approved Bicep template | Inspect effective rules at the NIC and subnet against the deployment scope. |
| 5 | GCP IAM grants project-wide owner access | Identify the grant source, affected principal and inherited permissions. |
| 6 | Pulumi stack output diverges from provider resource | Check provider attributes and compare with the recorded stack output. |
| 7 | CloudFormation drift scan skips unsupported resource | Mark unsupported coverage unknown and read the resource API directly. |
| 8 | Terraform refresh fails on expired provider credentials | Mark the scan incomplete and restore the intended read identity. |
| 9 | Remote state lock remains after crashed runner | Verify the lock ID and confirm no writer remains before considering unlock. |
| 10 | State backend object version is rolled back | Freeze writers and compare version history, lineage and serial. |
| 11 | Terraform import creates incorrect ownership mapping | Compare the bound provider ID with the approved address and other state owners. |
| 12 | Plan reports replacement of PostgreSQL storage | Block replacement and inspect the trigger, usable restore point and outage risk. |
| 13 | GitOps controller reverts approved emergency patch | Establish controller ownership and reconcile the emergency fix into protected Git. |
| 14 | Argo CD ApplicationSet targets wrong cluster | Stop rollout expansion and check generator output against the destination allowlist. |
| 15 | Flux source digest changes without code review | Preserve the observed artifact digest and inspect source revision and provenance. |
| 16 | Kubernetes ConfigMap modified by an operator | Inspect managed fields and the operator resource before editing the ConfigMap. |
| 17 | Admission policy changes from enforce to audit | Verify effective admission with an authorized negative test. |
| 18 | Kubernetes Secret rotated outside managed workflow | Compare secret version metadata and dependent reload status without printing values. |
| 19 | AWS Config recorder stops sending events | Check recorder scope, delivery status and the uncovered interval. |
| 20 | Azure Policy compliance data becomes stale | Verify assignment scope and evaluation timestamps before trusting compliance. |
| 21 | GCP Cloud Asset Inventory export delayed | Check export operation status and compare snapshot time with current asset reads. |
| 22 | CloudTrail logging disabled by IAM change | Preserve independent logs and escalate the trail change to security. |
| 23 | Azure Activity Log diagnostic sink removed | Restore approved routing and verify a new event at the destination. |
| 24 | GCP Audit Logs sink excluded for critical service | Inspect exclusions and determine which service events were lost. |
| 25 | OIDC federation trust expands to all branches | Restrict the trust condition under incident procedures and audit issued sessions. |
| 26 | IAM role permission boundary removed | Evaluate effective grants and review activity since boundary removal. |
| 27 | Policy exception expires but scanner accepts it | Block waiver use and compare expiry against an independent clock. |
| 28 | OPA policy bundle hash changes without approval | Reject the unapproved digest and verify the bundle source. |
| 29 | Sentinel enforcement level downgraded | Inspect policy-set scope and test that a forbidden plan is blocked. |
| 30 | Drift scan misses resources due to pagination | Check continuation tokens and reject any scan lacking its final page. |
| 31 | Cloud API throttling produces partial inventory | Record exhausted retries and repeat all incomplete scopes with bounded backoff. |
| 32 | Resource tags lose ownership and TTL metadata | Rebuild ownership from deployment records before any cleanup. |
| 33 | Terratest environment leaks a load balancer | Compare the load balancer ID with lease ownership and attached targets. |
| 34 | Molecule run modifies shared staging host | Pause the role and inspect inventory resolution and changed host files. |
| 35 | Unmanaged S3 bucket appears in production account | Identify bucket ownership, public exposure and retention constraints. |
| 36 | Unmanaged Azure Key Vault key is created | Check key creation records and dependent applications before disabling anything. |
| 37 | GCP KMS policy changes outside Git | Review effective key permissions and recent decrypt operations. |
| 38 | EKS node group scaled outside Terraform | Check autoscaler ownership and capacity headroom before resetting desired size. |
| 39 | AKS upgrade initiated outside change window | Check upgrade status and workload availability before any further rollout. |
| 40 | GKE workload identity binding changes | Trace the affected service account to workloads and effective cloud grants. |
| 41 | PostgreSQL parameter group drifts to unsafe setting | Compare applied and pending values and assess restart requirements. |
| 42 | Aurora latest restorable point falls behind RPO | Measure the latest recoverable point and rehearse a separate restore. |
| 43 | MongoDB replica set membership changed manually | Check voting majority, member health and the reconfiguration record. |
| 44 | MongoDB TLS disabled by emergency configuration | Contain plaintext exposure and coordinate a tested TLS recovery. |
| 45 | Redis maxmemory policy changes unexpectedly | Compare eviction behavior and memory pressure with the approved policy. |
| 46 | Redis ACL grants wildcard access | Identify affected principals and test narrowed access with representative clients. |
| 47 | Kafka broker min.insync.replicas reduced | Check topic overrides, ISR and producer acknowledgments before changing durability settings. |
| 48 | MSK client authentication changes | Check client compatibility and authorized authentication paths. |
| 49 | Elasticsearch index template replica count drops | Simulate the effective template and inspect existing index settings separately. |
| 50 | OpenSearch snapshot lifecycle policy disabled | Verify the last successful snapshot and whether a restore is usable. |
| 51 | Snowflake warehouse size changed without approval | Inspect resize history, queue times and credits before changing capacity. |
| 52 | Snowflake masking policy detached | Restrict exposed access and verify masking using an authorized low-privilege role. |
| 53 | Cross-region failover routing points to stale primary | Fence competing writers and confirm the authoritative primary before rerouting. |
| 54 | DR backup KMS key deleted outside IaC | Determine key recovery options and identify independently decryptable backups. |
| 55 | Cloud cost rises after autoscaling drift | Compare scaling limits and utilization with workload demand and spend. |
| 56 | Telemetry collector fails to emit drift evidence | Treat the gap as unknown and verify source events through an independent path. |
| 57 | Drift alert route silently points to wrong on-call | Send a test event and confirm receipt and escalation with the intended team. |
| 58 | Automatic reconciliation tries to destroy a PVC | Block deletion and inspect volume identity, reclaim policy and usable backups. |
| 59 | Evidence hash mismatch after collection | Preserve original and received records and compare against an independent checkpoint. |
| 60 | Change ticket references the wrong artifact digest | Invalidate approval and obtain review for the exact deployment digest. |

## 9. Twelve production runbooks

**R1 — Incomplete scan**

Stop downstream action. Verify account, region, permissions and terminal page. Recollect against the expected inventory.

**R2 — State mismatch**

Pause competing writers and preserve backend versions. Verify lineage, serial and provider IDs. Review a fresh plan before restarting jobs.

**R3 — Destructive plan**

Block promotion. Check both replacement orders and dependent storage. Require owner review and a tested recovery path.

**R4 — Change correlation**

Join the exact digest, actor, scope and UTC event to a protected approval. Escalate unresolved or expired matches.

**R5 — Identity exposure**

Contain affected access with security. Audit sessions and retest both permitted and denied operations.

**R6 — GitOps conflict**

Identify the field owner and controller revision. Correct the approved source and verify convergence without recurring reversions.

**R7 — Policy regression**

Check assignment and enforcement mode. Re-run a known deny case before lifting the hold.

**R8 — Database drift**

Compare live settings and replication with baseline. Restore separately and verify transaction boundaries and service probes.

**R9 — Unmanaged assets**

Establish ownership from audit and billing. Document whether to retain, import or retire. Verify dependencies before cleanup.

**R10 — Telemetry outage**

Reconcile missed events from a second source. Test alert delivery and verify fresh scan timestamps.

**R11 — Controlled correction**

Review a new plan against current state. Limit rollout, monitor errors and latency and halt on regression. Validate rollback compatibility.

**R12 — Closure**

Repeat the scan and service checks. Record evidence gaps, recovery measurements, responsible owners and independent acceptance.

## 10. Troubleshooting decision table

| Symptom | Diagnose | Response |
|---|---|---|
| Clean plan but unexpected resource | unmanaged inventory / import gap | compare native cloud inventory |
| Excessive false positives | computed fields / normalization / eventual consistency | bounded retries, explicit exclusions |
| Scanner silent | API 429, permissions, expired identity | UNKNOWN alert; repair read-only access |
| State conflict | lock, serial, backend version | preserve snapshot and coordinate state owner |
| GitOps flapping | two controllers, manual edits, bad desired state | freeze and establish one source of truth |
| Database drift | manual parameter, PITR, KMS, replication | DBRE-led recovery validation |
| Untrusted change ticket | actor/commit mismatch or stale exception | quarantine, independent review |
| Reconcile causes SLO regression | plan impact / missed dependency | halt, rollback and incident review |

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Architecture, ownership and trust boundaries | 15 |
| Three-way drift detection and native provider scope | 20 |
| Change intelligence, classification and evidence | 20 |
| Offline labs, negative tests and remediation safety | 20 |
| DBRE recovery, SLO and incident exercises | 15 |
| Audit retention, runbooks and handoff | 10 |
| **Total** | **100** |

**Pass >=85 with no critical failures.** Automatic fail: destructive auto-apply, false-green stale inventory, wrong account, unverifiable evidence, missed critical policy/identity drift, unapproved database change or failed RPO/RTO. Production acceptance requires native cloud/IaC/GitOps evidence and independent SRE/DBRE/security review.

> **Operational check.** Inspect unknown values separately from planned values when classifying a change from a Terraform JSON plan. [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format).

## Official references

- [Terraform planning](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [OpenTofu planning](https://opentofu.org/docs/cli/commands/plan/)
- [OpenTofu plan JSON](https://opentofu.org/docs/internals/json-format/)
- [Pulumi refresh](https://www.pulumi.com/docs/iac/cli/commands/pulumi_refresh/)
- [CloudFormation drift coverage](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-stack-drift.html)
- [Azure what-if permissions and limits](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/deploy-what-if)
- [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Flux reconciliation](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [Ansible check and diff modes](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Local file provider](https://registry.terraform.io/providers/hashicorp/local/latest/docs/resources/file)
- [Terraform show and sensitive data](https://developer.hashicorp.com/terraform/cli/commands/show)

[← 091](091-iac-observability-architecture-telemetry-slos-operational-dashboards.md) · [Part 19](../README.md#part-19) · [Contents](../README.md) · [Lab 092](../labs/chapter-092/) · [093 →](093-iac-incident-correlation-root-cause-analysis-change-failure-detection-reliability-engineering.md)
