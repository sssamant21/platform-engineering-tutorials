# Chapter 088 — IaC Compliance Testing, Audit Evidence, Control Mapping and Continuous Assurance

[← 087](087-iac-integration-testing-ephemeral-environments-terratest-molecule-cloud-resource-validation.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 088](../labs/chapter-088/) · [089 →](089-iac-continuous-compliance-monitoring-drift-detection-remediation-audit-automation.md)

**Part 18 — Testing and Compliance · Chapter 088/120 · Enterprise SRE/DevOps/DBRE**

## Outcomes

A quarterly report shows eight controls and a successful pipeline. One control has a temporary exception, and the evidence collector sampled just one hour. What can a reviewer conclude? Trace the controls to source records, verify the submitted package and separate a valid exception from a passing control.

The Python lab uses synthetic records. It never queries cloud services, authenticates reviewers or issues an audit opinion.

## 1. Compliance architecture and shared responsibility

| Responsibility | Question | Work product |
|---|---|---|
| Engineering and operations | Did the required control run on the intended resources? | Native decisions, provider events and remediation records |
| Security and risk oversight | Are scope, test criteria and deviations justified? | Reviewed mappings, exception register and challenges |
| Internal audit | Does independent testing support the assurance conclusion? | Sampling rationale, reperformance and findings |

In the Three Lines Model, internal audit provides independent assurance. External assessors have a separate role. The governing body oversees accountability. Restrict who can modify tests, approve exceptions and administer evidence storage.

Begin with the in-scope population. Reconcile accounts, clusters, repositories and changes against collector coverage. A missing account is an evidence gap even when every collected result is green.

## 2. Control catalog and mapping methodology

The [exercise catalog](../labs/chapter-088/fixtures/catalog-safe.json) uses NIST SP 800-53 Rev. 5 control identifiers checked against the NIST OSCAL catalog version 5.2.0. These are proposed partial alignments. The internal tests cover selected aspects of the referenced controls.

| ID | Objective | NIST reference | Evidence to examine |
|---|---|---|---|
| IAC-001 | Approve changes | CM-3 Configuration Change Control | ticket and revision |
| IAC-002 | Limit privileges | AC-6 Least Privilege | access decision log |
| IAC-003 | Encrypt stored data | SC-28 Protection of Information at Rest | key and encryption inventory |
| IAC-004 | Enforce configuration | CM-6 Configuration Settings | denied test and active policy version |
| IAC-005 | Protect audit records | AU-9 Protection of Audit Information | access and retention test |
| IAC-006 | Recover service | CP-10 System Recovery and Reconstitution | restore timeline and reconciliation |
| IAC-007 | Monitor drift | CA-7 Continuous Monitoring | coverage and drift report |
| IAC-008 | Review risk response | RA-7 Risk Response | approval and expiration review |

Each identifier is unique. One team can own several controls. For each row document the population, implementation, owner, assessment method, frequency, retention class and response to failure. In production resolve retention classes to approved schedules and legal holds.

For IAC-004, examine the deployed rule and its attachment, interview the owner about overrides and replay a prohibited change. A passing rule test answers whether the rule behaved correctly on that input. To evaluate operation throughout the period, compare the release population with actual enforcement records, including overrides and outages.

## 3. Evidence model, provenance and chain of custody

Reperform one control check from the archived evidence. Compare the account, resource, collection time and policy revision with the approved scope. Recompute the chain against a separately trusted head and count. A matching chain can still contain an expired exception or a false observation, so evaluate the control outcome separately.

Record the source system, control ID, assessed resource, policy revision, immutable source revision, collector identity, collection time, result, ticket and retention class. Preserve restricted originals and provide redacted copies with traceable identifiers. Record access, transfer, verification and disposal.

The lab computes SHA-256 over an object containing the payload and the previous digest, starting with `GENESIS`. It uses sorted keys, compact separators and UTF-8 in Python for a restricted data model. Do not assume this serializer implements RFC 8785. Reject duplicate keys at ingestion.

Verify both the expected entry count and the final digest against a separately protected checkpoint. Otherwise a shortened chain can look internally consistent. The lab pins its checkpoint in code, so a person who can rewrite the verifier can also replace the checkpoint. In production authenticate the checkpoint independently and verify collector identity, original source records and completeness. A coherent chain can contain inaccurate observations.

Versioning alone does not enforce immutable retention. For an S3 archive, examine the relevant object version, Object Lock mode, retention date, legal holds and bypass permissions. For CloudTrail, distinguish enabling log integrity validation from actually checking delivered files.

## 4. Continuous compliance and policy tests

At review time, run known allow and deny cases. At deployment, verify the active policy version, enforcement mode and any authorized overrides. At runtime, reconcile inventory with cloud configuration findings, Kubernetes audit events and GitOps revisions. Investigate collector failures, stale data, skipped resources and unsupported types separately from failed controls.

Track two clocks. Collection freshness describes when the report was assembled. The control schedule describes when the underlying activity must occur. A fresh report can reference an overdue quarterly restore. Confirm both dates against independent records.

## 5. Exception management and risk acceptance

Bind an exception to a specific control, resource, owner, approver, ticket, reason, compensating measure, issue time and expiry. Require independent approval, retest before renewal and record the final disposition. Limit the full authorized lifetime from issuance. Checking remaining time alone can let an old approval appear valid.

In this exercise IAC-004 has an exception for a parallel evaluation during migration. Reviewers must verify manual review evidence for every affected plan. The exception does not disable the normal gate or convert the result to PASS. The 30-day lifetime and 24-hour collection window are teaching thresholds.

## 6. DBRE-specific continuous assurance

| Platform | Control | Independent operating evidence |
|---|---|---|
| PostgreSQL/RDS/Aurora | encryption, PITR, restricted roles, approved schema changes | restore logs, KMS decrypt, RPO/RTO and replication |
| MongoDB | TLS, RBAC, backup encryption, quorum | audit, replica-set failover, consistent restore |
| Redis | TLS, ACL, persistence | ACL review, reconnect and failover drill |
| Kafka/MSK | IAM/SASL/TLS, ACL, durability | consumer/producer tests, ISR and lag |
| OpenSearch/Elasticsearch | index permissions, snapshot, capacity | restore, shard health and query SLO |
| Snowflake | least privilege, lineage, retention, masking | grants, query history, reconciliation |
| EKS/AKS/GKE | RBAC, admission, network and storage | native admission, CNI, CSI restore and audit |

A backup status flag is insufficient. Execute isolated restore, validate decryption, data integrity and measured RPO/RTO. Protect clinical or regulated data: use synthetic fixtures and approved de-identified datasets for labs.

## 7. Hands-on labs — offline and executable

### Lab A — Evaluate the package

Use Python 3.10+ and Bash. Start at the repository root and remain in the [lab directory](../labs/chapter-088/) for the next exercises.

~~~bash
cd infrastructure-as-code/labs/chapter-088
bash run-preflight.sh
~~~

Expect a successful package check with IAC-004 still marked EXCEPTION. The unsafe fixture fails for the wrong account, inconsistent exception age and missing audit logging. The script requires a specific denial (exit 1). A malformed primary document or invocation (exit 2) fails the exercise. The suite runs 116 tests.

### Lab B — Challenge a mapping

~~~bash
python3 - <<'LAB'
from compliance_gate import ROOT, read
from mapping_gate import assess
rows = read((ROOT / "catalog-safe.json").read_bytes())
assert not assess(rows)
rows[0]["framework"] = "unreviewed reference"
assert assess(rows) == ["unreviewed control mapping"]
LAB
~~~

The fixed baseline catches a populated but incorrect reference. A new legitimate mapping also requires review and a baseline update. The gate does not infer applicability from text.

### Lab C — Check completeness and integrity

~~~bash
python3 - <<'LAB'
from compliance_gate import ROOT, HEAD, read
from evidence_chain import assess
records = read((ROOT / "chain.json").read_bytes())
def verify(items):
    return assess(items, expected_head=HEAD, expected_count=8)
assert not verify(records)
assert verify(records[:-1]) == ["chain length invalid"]
records[3]["payload"]["status"] = "PASS"
assert verify(records) == ["entry or link mismatch"]
LAB
~~~

The first negative case removes a valid final record. The second changes an exception to a pass. The regression suite also recomputes every link after a change and checks that the final digest differs from the pinned checkpoint.

### Lab D — Test the exception and freshness boundaries

~~~bash
python3 - <<'LAB'
from compliance_gate import ROOT, POLICY, read, validate
from exception_gate import assess
x = read((ROOT / "exception-safe.json").read_bytes())
assert not assess(x, now_day=109)
assert assess(x, now_day=110)
e = read((ROOT / "safe.json").read_bytes())
assert not validate(dict(e, evidence_age_hours=24), POLICY, now=2423)
assert validate(dict(e, evidence_age_hours=25, exception_age_days=6), POLICY, now=2424)
LAB
~~~

The simulated clock uses whole hours from a fictional origin. Day 100 starts at hour 2400. The exception begins on day 95 and is invalid from day 110. Collection occurred at hour 2399. The period label 2026-Q4 is metadata. It cannot establish coverage across the quarter.

### Lab E — Independent staging review

1. Export the authorized population and reconcile it with source records. Document omissions and sampling criteria.
2. Reperform selected policy decisions against the exact revision and target. Trace at least one denial, one approval and one exception.
3. Verify archive retention and authenticated checkpoints with a separate reviewer. Reconcile access history and investigate missing intervals.
4. Restore synthetic records in isolation. Verify decryption and consistency, then compare the latest recovered commit and verified service return with the agreed recovery objectives.
5. Attach findings, accountable owners and retest dates to the [acceptance record](../labs/chapter-088/acceptance.md).

**Conclusion for the opening example** — Seven records claim PASS and one reports EXCEPTION. The package is internally consistent. Quarterly operating effectiveness remains unverified.

## 8. Production SRE/DBRE incident simulations

| # | Scenario | First response |
|---|---|---|
| 1 | IaC change lacks approved ticket | Hold the release and reconcile the ticket with the tested revision. |
| 2 | Evidence archive bucket accidentally public | Restrict archive access and determine which objects were read. |
| 3 | CloudTrail logging disabled during rollout | Restore logging and reconstruct the missing interval from independent events. |
| 4 | Azure Activity Log retention shortened | Preserve remaining exports and compare retention with the approved schedule. |
| 5 | GCP audit log sink permission revoked | Restore sink permissions and verify event delivery with a known event. |
| 6 | OPA rule changed without policy approval | Quarantine the bundle and compare the deployed revision with approvals. |
| 7 | Sentinel policy set moved to advisory | Review workspace enforcement and identify affected runs. |
| 8 | CIS benchmark mapping references obsolete rule | Check benchmark version and retest the replacement rule. |
| 9 | NIST control mapped without technical proof | Obtain native evidence for the claimed implementation. |
| 10 | SOC 2 evidence collected from wrong period | Recollect the sample within the approved assessment window. |
| 11 | HIPAA safeguard claimed without risk assessment | Refer the claim to the risk owner for documented assessment. |
| 12 | PCI scope includes undocumented subnet | Reconcile network inventory with the approved assessment boundary. |
| 13 | Exception approval expires without remediation | Reopen the finding and verify enforcement after expiry. |
| 14 | Exception owner leaves organization | Assign a new accountable owner and review continued need. |
| 15 | Exception compensating control absent | Suspend reliance on the exception until the measure is tested. |
| 16 | Control test reports PASS from stale fixture | Repeat collection and verify the underlying test date. |
| 17 | Scanner signature database outdated | Refresh the database and rerun the affected scans. |
| 18 | Checkov scan skips critical module | Reconcile discovered modules against the expected repository inventory. |
| 19 | Trivy policy gate bypassed | Check failure settings and replay a prohibited fixture. |
| 20 | Terraform plan artifact overwritten | Preserve prior versions and invalidate approvals tied to the changed plan. |
| 21 | State backend KMS key inaccessible | Protect encrypted copies and verify recovery access with key custodians. |
| 22 | Terraform state versioning disabled | Restore version protection and investigate the exposure window. |
| 23 | OpenTofu plan has unreviewed delete | Hold execution and identify every deletion and replacement. |
| 24 | Pulumi stack audit misses secret rotation | Reconcile rotation logs with stack update and consumer records. |
| 25 | CloudFormation change set lacks required approval | Bind the exact change set to the required approval record. |
| 26 | Bicep deployment depends on missing exemption | Check effective policy and hold only if a required exception is absent. |
| 27 | Ansible playbook runs with privileged identity | Review effective privileges and affected hosts before another run. |
| 28 | GitHub Actions runner exposes OIDC token | Isolate the runner, stop issuance and contain active sessions. |
| 29 | GitLab artifact retained without access controls | Restrict downloads and audit artifact access. |
| 30 | SBOM missing provider dependency | Compare provider locks and installed packages with the inventory. |
| 31 | Provenance attestation signed by unknown identity | Quarantine the build and validate issuer and subject against policy. |
| 32 | Supply chain build uses mutable action tag | Resolve the executed commit and rebuild from reviewed dependencies. |
| 33 | Kubernetes admission webhook fail-open | Review requests admitted during the outage and restore enforcement. |
| 34 | Gatekeeper constraint not deployed to production | Verify cluster selection and replay a known denial. |
| 35 | Kyverno policy set to Audit | Check effective enforcement and inspect matching requests. |
| 36 | Kubernetes RBAC grants cluster-admin | Review binding subjects and replace excessive grants. |
| 37 | Argo CD AppProject allows all destinations | Restrict destinations and inventory affected applications. |
| 38 | Flux reconciliation ignores protected branch | Verify source revision and suspend unreviewed reconciliation. |
| 39 | EKS cluster audit logs absent | Enable required logging and identify gaps by event type. |
| 40 | AKS Key Vault access policy overbroad | Scope the secret reader and audit previous retrievals. |
| 41 | GKE WIF subject wildcard | Review principal selectors and trace service account impersonation. |
| 42 | PostgreSQL recovery point exceeds RPO | Compare the latest recoverable transaction with the outage time. |
| 43 | Aurora PITR restore untested | Perform a separate restore and reconcile application records. |
| 44 | MongoDB audit logs missing | Investigate filters, rotation and collection delivery. |
| 45 | MongoDB backup encryption key revoked | Test approved recovery grants against a separate backup copy. |
| 46 | Redis ACL audit shows admin role | Replace broad permissions and test representative client commands. |
| 47 | Kafka/MSK topic ACL drift | Compare broker ACLs with reviewed topic and group permissions. |
| 48 | OpenSearch snapshot repository unavailable | Check repository connectivity and perform an isolated restore. |
| 49 | Elasticsearch data retention exception overdue | Escalate to the data owner before changing retention or disposing of records. |
| 50 | Snowflake ACCOUNTADMIN used by automation | Replace elevated automation privileges and inspect query history. |
| 51 | Snowflake query history evidence incomplete | Reconcile account, role, time window and export gaps. |
| 52 | Database schema change has no DBRE approval | Pause migration until the responsible DBRE reviews recovery implications. |
| 53 | DR test exceeds RTO | Separate detection, restore, validation and cutover delays. |
| 54 | Recovery evidence omits KMS decrypt | Obtain proof of actual decryption under the recovery identity. |
| 55 | Canary SLO regression ignored | Stop rollout and compare canary and control measurements. |
| 56 | Change freeze bypassed for emergency | Reconcile emergency authority, scope and retrospective review. |
| 57 | Compliance evidence includes plaintext secrets | Restrict originals, rotate exposed values and issue traceable redactions. |
| 58 | Evidence hash mismatches original artifact | Quarantine the copy and verify an independently preserved original. |
| 59 | Auditor cannot reproduce control result | Reconstruct tool versions, inputs and decision criteria. |
| 60 | Continuous monitoring stops after deployment | Restore scheduled collection and identify unobserved resources. |

## 9. Production runbooks

Use the [incident checklist](../labs/chapter-088/runbook.md). Record the affected population, time window, evidence source, owner, corrective action and independent retest.

**R1 — Compliance incident** — classify, freeze unsafe change and assign accountable owner.

**R2 — Evidence tampering** — preserve source, quarantine report, recollect independently.

**R3 — OPA/Sentinel drift** — inspect deployed policy bundle, test deny paths, restore enforcement.

**R4 — IAM/OIDC** — verify exact trust, least privilege, access audit and revocation.

**R5 — Secrets exposure** — revoke/rotate, restrict originals and redact copies and preserve investigation logs.

**R6 — Kubernetes/GitOps** — verify admission, RBAC, AppProject/Flux scope and reconciliation.

**R7 — IaC state** — inspect encryption, KMS, versioning, lock, change ticket and backups.

**R8 — Cloud audit** — restore AWS/Azure/GCP logging, document gaps and retention.

**R9 — DBRE restore** — execute isolated PITR, validate KMS, RPO/RTO, SLO and data integrity.

**R10 — Exception** — scope, owner, independent approver, compensating control, expiry.

**R11 — Supply chain** — validate signer, SBOM, dependency pins, scan age and provenance.

**R12 — Auditor handoff** — evidence period, chain of custody, exceptions and signed closure.

## 10. Troubleshooting and false assurance

| Symptom | Investigation | Corrective action |
|---|---|---|
| Policy scan PASS but resource insecure | deployed policy assignment and runtime inventory | fail closed, reconcile native controls |
| Evidence hash mismatch | canonicalization, source, chain links | quarantine and recollect independently |
| Exception expired | expiry, scope, owner and approver | revoke or independently reapprove |
| Audit logs missing | cloud audit sink, IAM, retention | restore logging and document evidence gap |
| Terraform plan differs from approved commit | artifact and state digest | stop deployment and regenerate approval |
| K8s admission differs by cluster | webhook mode, namespace labels | validate each environment natively |
| DB backup exists but restore fails | KMS, permissions, backup chain | invoke DR, retest RPO/RTO |
| Scanner reports stale | signature DB, version, scope | rerun fresh and block critical changes |

## 11. 100-point enterprise assessment

| Domain | Points |
|---|---:|
| Architecture, governance and framework mapping | 20 |
| Evidence integrity, provenance and chain of custody | 20 |
| Multi-cloud/Kubernetes policy and compliance testing | 20 |
| Offline labs, negative tests and exception governance | 15 |
| DBRE restore, SLO and continuous assurance | 15 |
| Audit handover, runbooks and independent sign-off | 10 |
| **Total** | **100** |

**Pass >=85** with no critical failure. Critical: fabricated or tampered evidence, disabled audit, unapproved wildcard exception, fail-open production policy, exposed secrets, destructive database action without verified restore, or exceeded RPO/RTO. Require independent native cloud/Kubernetes evidence and signed security/SRE/DBRE acceptance. **Publication and synthetic fixtures are not compliance certification.**

> **Operational check.** S3 Object Lock compliance mode prevents early deletion of the protected object version, including by the root user. [Amazon S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html).

## 12. Official references

- [NIST SP 800-53 Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final)
- [NIST SP 800-53A Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final)
- [NIST continuous monitoring guidance](https://csrc.nist.gov/pubs/sp/800/137/final)
- [IIA Three Lines Model](https://www.theiia.org/en/content/position-papers/2020/the-iias-three-lines-model-an-update-of-the-three-lines-of-defense/)
- [Amazon S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html)
- [AWS CloudTrail log integrity](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-log-file-validation-intro.html)
- [RFC 8785 JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785)
- [Python JSON encoding](https://docs.python.org/3/library/json.html)
- [Kubernetes auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/)
- [Azure Policy exemptions](https://learn.microsoft.com/en-us/azure/governance/policy/concepts/exemption-structure)
- [AWS Config evaluation](https://docs.aws.amazon.com/config/latest/developerguide/evaluate-config.html)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [NIST OSCAL control catalog, machine-readable source](https://raw.githubusercontent.com/usnistgov/oscal-content/main/nist.gov/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json)

[← 087](087-iac-integration-testing-ephemeral-environments-terratest-molecule-cloud-resource-validation.md) · [Part 18](../README.md#part-18) · [Contents](../README.md) · [Lab 088](../labs/chapter-088/) · [089 →](089-iac-continuous-compliance-monitoring-drift-detection-remediation-audit-automation.md)
