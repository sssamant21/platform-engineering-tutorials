# Chapter 085 — Enterprise IaC Security, Policy and Zero-Trust Production Readiness Capstone

[← 084](084-iac-least-privilege-zero-trust-cloud-iam-kubernetes-security-hardening.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 085](../labs/chapter-085/) · [086 →](086-iac-testing-strategy-static-validation-unit-tests-policy-test-automation.md)

**Part 17 — Security and Policy · Chapter 085/120 · Final capstone for Part 17**

## Purpose and learning outcomes

A release summary reports five minutes of data loss and a 30-minute outage. The backup team supplies a different timeline. Can you approve the release? Use the controls from Chapters 081–084 to reconcile the evidence, explain a stop decision and identify the reviewer responsible for reopening the change.

**Scope** — Terraform/OpenTofu, Pulumi, CloudFormation, Bicep, Ansible, Helm/Kustomize, Kubernetes EKS/AKS/GKE, Argo CD/Flux, PostgreSQL/Aurora/RDS, MongoDB, Redis, Kafka/MSK, OpenSearch/Elasticsearch and Snowflake.

**Lab safety** — The companion Python standard-library lab runs **offline only** with synthetic evidence. Its passing fixture does not verify OIDC tokens, signatures, real policy engines, production access, actual restores or compliance certification.

## 1. Reference enterprise architecture

| Stage | Decision | Evidence to preserve |
|---|---|---|
| Unprivileged review | Can the change be tested without production credentials? | Reviewed source, dependencies and scan coverage |
| Protected preview | Is the target correct and every operation understood? | Effective identity, state version and restricted preview |
| Policy and approval | Did enforced policies pass for this exact release? | Policy revision, artifact and plan digests, ticket and independent approvals |
| Recovery | Can the service recover within its objectives? | Isolated restore, key access, consistency and timeline |
| Canary | Is it safe to increase traffic? | Fresh control and canary samples, latency and error budget |
| Promotion and audit | Which resources changed? | Provider events, observed Git revision, application probes and durable receipts |

A new preview changes the approval subject. Repeat review if inputs, state, target or policy changed. Never use a later successful check to erase evidence of an earlier partial deployment.

### Security and reliability invariants

1. Untrusted pull requests cannot access protected deployment credentials.
2. A production release is bound to one immutable source commit, artifact digest, plan digest, target account/cluster and change ticket.
3. Cloud roles use exact OIDC issuer/audience/subject and minimum permissions. No wildcard administrative trust or persistent cloud keys.
4. State is encrypted, versioned, access-scoped, locked and auditable. KMS recovery is tested.
5. OPA/Sentinel and cloud-side guardrails fail closed. Advisory-only results never masquerade as enforced policy.
6. Kubernetes RBAC is namespace-scoped. Privileged admission and GitOps controllers have independent constraints.
7. Secret exposure triggers revoke/rotate and audit, not merely deletion of the latest Git commit.
8. Stateful production changes require DBRE approval, verified PITR, restore rehearsal, quorum/replication checks and RPO/RTO.
9. Canary SLO and error budget gates block promotion when unhealthy.
10. Exceptions are exact-scope, two-person approved, compensating, expiring and auditable.

## 2. Threat model and zero-trust boundaries

Use STRIDE across source repository, CI runner, artifact registry, OIDC issuer, cloud control plane, state backend, KMS, Kubernetes API, GitOps controllers, data stores and backup accounts. Rate likelihood and impact, assign an owner and control, and track residual risk. Focus on credential theft, privilege escalation, policy bypass, state exfiltration, malicious provider dependencies, admission failure and destructive database changes.

**Zero trust is continuous verification** — verify identity, source, target, authorization, runtime state and evidence at each boundary. A passing offline JSON flag is not proof. Real enforcement requires independent native APIs, signed attestations and logs.

## 3. Identity, IAM and policy controls

Recheck the target and the approval clock immediately before promotion. In this exercise the same approval is valid at second 1799 and expired at second 1800. A refreshed preview needs a fresh decision even if its human-readable summary looks unchanged. Record the new digest and link the superseded review.

| Control | Verification |
|---|---|
| AWS | Match the configured OIDC issuer, audience and workload subject. A GitHub environment can change the subject format. Check the effective role, resource policies, permissions boundaries and applicable organization policies. |
| Azure | Confirm tenant, subscription, federated identity and inherited role assignments at the deployment scope. |
| Google Cloud | Validate provider attribute conditions, selected principals and service account impersonation rights. |
| Kubernetes | Check the actual workload identity, namespace and all applicable bindings. Test admission and network access separately from authorization. |
| GitOps | Scope the controller and restrict sources and destinations. Identify one desired-state writer per managed field. |

Require an explicit allow decision from the reviewed policy. A successful OPA process exit can accompany a false result. Check Sentinel workspace attachment, execution mode and override permissions. Exercise a known denial before relying on either gate. For Terraform plans inspect individual action arrays, including both replacement orders. Hold changes with unknown safety-critical attributes.

In the lab, the OIDC fields illustrate an AWS branch-based trust rule. Azure and Google Cloud use separate trust configurations in a real deployment. The sample plan is a normalized teaching record.

## 4. Supply chain, secrets and compliance

Pin and verify dependencies, provider checksums, build runners, action commits and container digests. Generate SBOMs and validate signed provenance against trusted builder identity. Use secret scanners (Gitleaks/TruffleHog), IaC scanners (Checkov/Trivy), vulnerability scanners and runtime CSPM/cloud policy. Correlate their coverage and gaps. Protect plan/state artifacts as sensitive data.

Compare deployed resources with the approved baseline after each release and on a schedule. Retain rule versions, coverage, decision, remediation owner and closure evidence. For a leaked credential, contain access, inspect historical copies and verify rotation using fresh connections. A compliance reviewer must assess the applicable controls and any gaps.

## 5. Production SRE/DBRE safeguards

| Service | Guardrails | Recovery proof |
|---|---|---|
| PostgreSQL/RDS/Aurora | no unreviewed delete/replacement, encrypted disks, PITR, scoped DB roles | point-in-time restore, connection/replica health |
| MongoDB | no root automation, TLS, quorum and backup policy | replica-set recovery and restore |
| Redis | scoped ACL, TLS, persistence and failover controls | reconnect, failover and data integrity |
| Kafka/MSK | TLS/IAM/SASL, topic/group ACL and ISR limits | broker/consumer recovery and lag |
| OpenSearch/Elasticsearch | index permissions, snapshots, storage/IOPS budget | snapshot restore, shard health |
| Snowflake | restricted roles, key rotation and network controls | pipeline/query and access audit |
| EKS/AKS/GKE | admission, RBAC, CNI policy, PDB and CSI backup | restore, rollback and SLO |

A backup can exist while the recovery identity lacks decryption rights. Rehearse an isolated restore, reconcile business records and verify application traffic. The recovery point objective (RPO) limits tolerable data loss in time. The recovery time objective (RTO) limits service interruption.

## 6. Executable capstone labs

### Lab 1 — Integrated decision

Run with Bash and Python 3.10+ from the repository root. Stay in the [lab directory](../labs/chapter-085/) for the other examples.

~~~bash
cd infrastructure-as-code/labs/chapter-085
bash run-preflight.sh
~~~

Expect a pass for the baseline and a rejection for the wrong AWS account, conflicting recovery evidence and missing OPA enforcement. The script requires exit 1 for this denial. An invocation or primary JSON parsing failure exits 2 and fails preflight. The 133 tests follow.

The gate compares the plan and artifact bytes with pinned digests, checks 40 declarations and evaluates the threat and recovery files. The plan binds the target, ticket and artifact. The three synthetic reviewer records reference its digest. At second 1800 their approval expires even though the simulated session remains valid until second 1900.

~~~bash
python3 - <<'LAB'
from readiness_gate import ROOT, read, validate
e = read((ROOT / "safe.json").read_bytes())
p = read((ROOT.parent / "policy.json").read_bytes())
assert not validate(e, p, now=1799)
assert validate(e, p, now=1800) == ["approval invalid"]
LAB
~~~

Anyone able to edit the verifier can alter the baseline. Protect real policy, time sources, reviewer identities and evidence independently. The examples do not authenticate approvals or evaluate live cloud policy.

### Lab 2 — STRIDE risk register

The register covers all six STRIDE categories. This capstone uses a stricter threshold than Chapter 081. An open risk with likelihood × impact of 12 or more blocks the exercise. Lower scores still require ownership.

~~~bash
python3 - <<'LAB'
from readiness_gate import ROOT, read
from threat_model import assess
rows = read((ROOT / "threat-safe.json").read_bytes())
assert not assess(rows)
rows[0].update(likelihood=3, impact=4, status="open")
assert assess(rows) == ["threat 0 high risk open"]
LAB
~~~

Ask the owner for the test record supporting each mitigation. An entry marked mitigated remains a claim until reviewed.

### Lab 3 — Promotion and audit

The simulation requires a positive decision at every stage. The canary exercise requires at least 1,000 samples, errors strictly below 1%, p99 at most 250 ms and available error budget. These are example thresholds. Define a representative window and compare against a control for a real service.

~~~bash
python3 - <<'LAB'
from promotion import Promotion, STAGES
from readiness_gate import healthy
m = dict(samples=1000, errors=9, p99_ms=250, budget_available=True)
assert healthy(m) and not healthy(dict(m, errors=10))
for failure in ("slo", "audit"):
    run = Promotion()
    for stage in STAGES:
        try:
            run.advance(stage, stage != failure)
        except PermissionError:
            break
    assert run.halted and (("promote" in run.completed) == (failure == "audit"))
    print(failure, run.completed[-1])
LAB
~~~

A failed SLO leaves the canary as the last completed stage. A failed audit leaves promotion completed. Hold further changes and reconstruct the receipt from independent events before retrying. The stage model records supplied decisions in memory. It does not invoke the release gate automatically.

### Lab 4 — Reconcile the recovery timeline

The last consistent recovered commit is at minute 55, interruption at 60 and verified service return at 90. The gap is 5 minutes and interruption is 30 minutes. Both fit the capstone limits of 15 and 60 minutes. Move the recovery point back and delay service return.

~~~bash
python3 - <<'LAB'
from readiness_gate import ROOT, read
from dr_gate import assess
dr = read((ROOT / "dr-safe.json").read_bytes())
assert not assess(dr)
assert "timeline mismatch" in assess(dict(dr, last_verified=44))
dr.update(last_verified=44, service_return=121, rpo_minutes=16, rto_minutes=61)
assert assess(dr) == ["RPO exceeded", "RTO exceeded"]
LAB
~~~

**Decision for the opening scenario** — Hold the release. Resolve conflicting measurements with the DBRE owner. If the revised timeline is correct, both objectives were missed. Repair the recovery path and repeat the drill before seeking approval.

### Lab 5 — Staging acceptance plan

1. Test intended and rejected workload identities against an isolated target. Record effective permissions and failed requests without tokens.
2. Verify signed provenance and policy decisions on native plans. Test a prohibited replacement, a missing scanner report and a policy outage.
3. Check Kubernetes authorization, admission and connectivity independently. Confirm GitOps convergence after a controlled change.
4. Restore an isolated database with the intended recovery role. Verify key access, writer isolation, consistency and service probes.
5. Rehearse canary stop and post-promotion audit failure. Attach the results to the [acceptance record](../labs/chapter-085/acceptance.md). Leave unverified domains pending.

## 7. Production incident simulation catalog

| # | Incident | First action |
|---|---|---|
| 1 | Compromised CI runner assumes prod role | Quarantine the runner, stop issuance and contain active sessions. |
| 2 | OIDC subject wildcard permits fork | Restrict the subject and identify sessions issued under the old trust. |
| 3 | AWS PassRole escalation | Inspect allowed role ARNs and service calls that used them. |
| 4 | Azure subscription Owner overgrant | Review inherited assignments and narrow the deployment role. |
| 5 | GCP workload federation principal spoofing | Verify provider conditions and inspect impersonation logs. |
| 6 | Kubernetes cluster-admin bound to workload | Identify the binding and replace broad rights with tested grants. |
| 7 | Argo CD controller exceeds AppProject scope | Compare destination restrictions with actual controller permissions. |
| 8 | Flux controller crosses namespace | Review reconciliation identities and cross-namespace references. |
| 9 | Terraform state publicly accessible | Block public reads and inventory exposed versions and credentials. |
| 10 | OpenTofu lock bypass causes concurrent apply | Freeze writers and reconcile state lineage with provider resources. |
| 11 | Pulumi secret provider key unavailable | Preserve encrypted checkpoints and invoke approved key recovery. |
| 12 | CloudFormation execution role privilege escalation | Review affected stacks and restrict execution permissions. |
| 13 | Bicep deployment identity cross-subscription | Verify tenant and subscription before generating a new preview. |
| 14 | Ansible Vault credential leaked | Rotate the Vault credential and assess exposed historical files. |
| 15 | Provider dependency checksum mismatch | Quarantine cached packages and verify publisher checksums. |
| 16 | SBOM missing transitive library | Reconcile the inventory against resolved build dependencies. |
| 17 | Artifact provenance signed by untrusted builder | Reject the artifact and rebuild with an approved identity. |
| 18 | Scanner CVE database stale | Refresh the feed and rescan the identical artifact. |
| 19 | OPA policy bundle unexpectedly allows all | Restore a verified policy revision and replay known denials. |
| 20 | Sentinel advisory misread as blocking | Inspect workspace scope, enforcement mode and override settings. |
| 21 | Kyverno admission fail-open | Inspect requests admitted while enforcement was unavailable. |
| 22 | Gatekeeper webhook outage | Restore webhook health and repeat a known denial. |
| 23 | Cloud SCP missing in prod | Check inherited policies and effective permissions. |
| 24 | Azure Policy exemption never expires | Review the exemption owner, scope and end date. |
| 25 | GCP org policy drift | Inspect inherited constraints and reconcile approved changes. |
| 26 | Emergency exception self-approved | Suspend the exception and obtain independent review. |
| 27 | Policy exception scope wildcard | Limit the exception to the affected resource and time window. |
| 28 | Production approval bound to wrong commit | Invalidate the approval and review the exact revision. |
| 29 | Immutable digest changes between plan and apply | Quarantine both outputs and rebuild from reviewed inputs. |
| 30 | Database replacement proposed without restore | Block replacement and rehearse isolated recovery. |
| 31 | RDS PITR retention shortened | Verify the earliest recoverable point before changing retention. |
| 32 | Aurora KMS key revoked | Check key status, grants and recovery identity with key custodians. |
| 33 | PostgreSQL replication lag spikes during rollout | Hold traffic growth and compare replay progress with write volume. |
| 34 | MongoDB quorum lost during upgrade | Pause maintenance and preserve voting members. |
| 35 | Redis ACL rotation causes outage | Test fresh connections and inspect application pool refresh. |
| 36 | Kafka MSK ISR drops | Pause broker changes and inspect under-replicated partitions. |
| 37 | OpenSearch snapshot permission denied | Verify repository permissions using the restore identity. |
| 38 | Snowflake automation uses ACCOUNTADMIN | Replace elevated access and review executed queries. |
| 39 | Kubernetes default deny blocks DNS | Test DNS paths and allow only required resolver traffic. |
| 40 | Pod Security admission blocks rollback | Identify the violating fields and prepare a compliant revision. |
| 41 | GitOps reconciliation reverts emergency fix | Coordinate a scoped pause and update the owning Git source. |
| 42 | Secret leaked through Terraform plan logs | Restrict log access and rotate exposed values. |
| 43 | Kubernetes Secret committed to Git | Revoke exposed values and review forks and history. |
| 44 | Cross-account state read detected | Inspect principal, bucket policy and accessible object versions. |
| 45 | SRE break-glass session not recorded | Reconstruct the session from independent provider events. |
| 46 | RPO objective exceeded in drill | Identify the latest consistent commit and verify recovery continuity. |
| 47 | RTO objective exceeded in drill | Separate detection, restore, validation and traffic switch durations. |
| 48 | Canary SLO burns error budget | Stop expansion and compare error rates against the control. |
| 49 | Production deploy bypasses change ticket | Freeze releases and reconcile provider changes with approvals. |
| 50 | Backup exists but cannot decrypt | Test the key recovery path on a separate copy. |
| 51 | Approval signer identity expired | Revalidate authorization and obtain fresh approval as required. |
| 52 | Release evidence overwritten | Preserve independent receipts and restrict evidence writers. |
| 53 | Policy engine unavailable during emergency | Use the documented emergency path only with independent authorization. |
| 54 | DBRE owner missing on critical change | Assign an accountable DBRE reviewer before proceeding. |
| 55 | Disaster recovery region inaccessible | Validate regional dependencies and alternate recovery targets. |
| 56 | IAM rollback locks out responders | Escalate through a separately tested administrative path. |
| 57 | GitHub action mutable tag hijacked | Identify executed revisions and quarantine affected build outputs. |
| 58 | Service account token exfiltrated | Isolate affected workloads and review token audience and validity. |
| 59 | Kubernetes webhook cert expired | Renew trust material and validate admission before reopening. |
| 60 | CloudTrail/Azure/GCP audit logging disabled | Restore independent logging and investigate the evidence gap. |

## 8. Production runbooks

Use the [incident checklist](../labs/chapter-085/runbook.md). Record a named owner, containment evidence and conditions for resuming each affected service.

**R1 — Incident command** — classify, assign incident commander, freeze change and preserve logs.

**R2 — CI/OIDC compromise** — isolate runner, contain issued sessions, verify exact trust and blast radius.

**R3 — Cloud IAM rollback** — inspect SCP/permission boundaries, Azure RBAC, GCP WIF and break-glass.

**R4 — OPA/Sentinel failure** — fail closed, verify signed bundle and enforcement level.

**R5 — Secret leak** — revoke/rotate, audit Git history, state, logs and affected services.

**R6 — Supply-chain attack** — quarantine artifact, validate trusted builder and rebuild.

**R7 — Kubernetes RBAC/admission** — inspect ServiceAccount, webhook, Pod Security and CNI.

**R8 — GitOps drift** — restore one controller owner and protected source reconciliation.

**R9 — State backend** — inspect encryption, KMS, versioning, lock and state lineage before any repair.

**R10 — Database PITR** — test KMS decrypt, backup, restore, replica lag and RPO/RTO.

**R11 — Stateful recovery** — verify MongoDB quorum, Redis failover, Kafka ISR, OpenSearch snapshots.

**R12 — Audit/acceptance** — measure SLO, attach evidence, review exceptions and obtain signatures.

## 9. Troubleshooting and rollback

| Failure | Diagnostic | Safe response |
|---|---|---|
| OIDC AssumeRole denied | issuer/audience/subject and role trust | fix exact condition, not wildcard |
| OPA/Sentinel inconsistent | bundle version, enforcement level, input schema | halt, replay negative tests |
| Scanner unavailable | rules DB, runner and network | fail closed. Recover scanning |
| Artifact signature invalid | signer identity and digest | quarantine and trusted rebuild |
| K8s admission blocks rollback | webhook health, policy, API audit | incident-approved scoped rollback |
| GitOps keeps reverting fix | resource owner and sync policy | coordinate one writer |
| State lock conflict | backend, leases, concurrent runs | preserve state. Investigate, do not force-unlock casually |
| DB restore fails | KMS, backup metadata, IAM, storage | invoke DR, verify alternate restore |
| Canary burns error budget | SLO signals, dependencies, saturation | halt and roll back safely |
| Break-glass role expires mid-recovery | TTL, emergency session audit | renew via independent approval |

## 10. Final 100-point enterprise assessment

| Acceptance domain | Points |
|---|---:|
| Architecture, threat model and zero-trust boundaries | 15 |
| Cloud IAM, Kubernetes RBAC and GitOps security | 20 |
| OPA/Sentinel, scanning and supply-chain provenance | 20 |
| Offline labs, negative tests and evidence quality | 15 |
| Stateful DBRE restore, RPO/RTO and incident drills | 20 |
| Audit, exceptions, approvals and operational handover | 10 |
| **Total** | **100** |

**Pass >=85** and **zero critical failures**. Critical: wildcard production identity, unsigned artifact, policy bypass, exposed production secret, destructive DB change without tested restore, exceeded RPO/RTO, or failed canary SLO. Require actual native security evidence and signed security/SRE/DBRE approval. **Published training content is not a production-readiness certification.**

## 11. Part 17 closure and next chapter

Part 17 closes with a local rehearsal. Native controls, restore drills and independent operational acceptance remain pending. Continue to **Part 18 — Testing and Compliance**, starting with **Chapter 086 — IaC Testing Strategy, Static Validation, Unit Tests and Policy Test Automation**.

> **Operational check.** Azure roles assigned at a parent scope also affect children. Review inherited assignments before granting an exception. [Azure RBAC scope](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview).

## 12. Official references

- [GitHub OIDC with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [Azure RBAC scope](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Google Cloud workload federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
- [Kubernetes RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [OPA CLI](https://www.openpolicyagent.org/docs/cli)
- [Sentinel enforcement and overrides](https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement/manage-policy-sets)
- [SLSA artifact verification](https://slsa.dev/spec/v1.1/verifying-artifacts)
- [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [Google SRE canary releases](https://sre.google/workbook/canarying-releases/)
- [Terraform sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [AWS policy evaluation](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html)

[← 084](084-iac-least-privilege-zero-trust-cloud-iam-kubernetes-security-hardening.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 085](../labs/chapter-085/) · [086 →](086-iac-testing-strategy-static-validation-unit-tests-policy-test-automation.md)
