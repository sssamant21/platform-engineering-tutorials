# Chapter 083 — IaC Security Scanning, Supply-Chain Integrity, Secrets Detection and Continuous Compliance

[← 082](082-iac-policy-as-code-opa-rego-sentinel-enterprise-guardrails.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 083](../labs/chapter-083/) · [084 →](084-iac-least-privilege-zero-trust-cloud-iam-kubernetes-security-hardening.md)

**Part 17 — Security and Policy · Chapter 083/120 · SRE/DevOps/DBRE**

## Learning objectives

A release reports zero critical findings, but its scan references a different artifact. Should it proceed? Trace the release from source to inventory, verify which bytes were scanned and decide whether a finding can be suppressed. The core lab runs offline. An optional Gitleaks exercise uses only synthetic text.

## 1. Reference architecture and trust boundaries

| Stage | Control | Stop condition |
|---|---|---|
| Pull request | Scan changed files and rendered configuration on isolated runners | Required paths skipped or policy modified without review |
| Build | Record the source revision, builder, artifact digest and software bill of materials (SBOM) | Missing inventory or untrusted builder |
| Release | Verify provenance, scan coverage, target and exception records | Wrong subject, stale evidence or unresolved blocker |
| Deployment | Require independent approval, admission and canary checks | Unhealthy service or missing restore evidence |
| Runtime | Compare deployed versions and effective access with the reviewed baseline | Unexplained drift or expired exception |

Separate untrusted pull-request code from privileged deployment workers, scanner rule bundles from candidate changes, artifact registries from execution targets, and state/secrets from CI logs. An attacker who controls a PR must not be able to modify the scanner's policy or access production secrets.

## 2. Scanner categories and complementary coverage

| Category | Representative tools | Detects | Limitation |
|---|---|---|---|
| Secret scanning | Gitleaks, TruffleHog, GitHub secret scanning | tokens, keys, credentials in code/history | pattern matches can be false positives. Some tools support provider verification |
| IaC misconfiguration | Checkov, Trivy config | insecure cloud/K8s resources | static analysis lacks runtime context |
| Dependency and SBOM | Syft for inventory, Grype or Trivy for vulnerability matching | package inventory and known CVEs | vulnerability databases can lag |
| Provenance/signing | Sigstore Cosign, in-toto/SLSA | artifact identity and build provenance | trust root and policy must be verified |
| Container/Kubernetes | Trivy, kube-linter, admission controls | image and manifest risk | admission alone does not scan live state |
| Runtime compliance | AWS Config/Security Hub, Defender for Cloud, Security Command Center | cloud drift and violations | detection is not preventive enforcement |
| Policy as code | OPA/Rego, Sentinel, CrossGuard, Gatekeeper/Kyverno | defined governance constraints | bundle trust and enforcement mode matter |

Do not substitute one tool for all controls. Check the exit-code contract. Trivy can report findings while exiting zero. Configure the release threshold explicitly. Checkov soft-fail settings can also leave a job green. Test a clean input, a prohibited finding and a scanner failure separately. Require complete coverage and a parseable report before trusting a zero count.

## 3. Software supply-chain integrity

A signature check answers who signed the artifact under the configured trust rules. Before promotion, compare the artifact digest with the provenance subject and verify the builder and source revision. A passing marker scan only shows that the detector distinguishes the two sample inputs. It says nothing about the origin of a build.

1. Pin source and dependencies. Terraform’s dependency lock file records provider selections and checksums. Pin remote modules separately.
2. Calculate the artifact digest over the bytes to deploy. Compare it with the subject in the scan, inventory and provenance. Reject a mismatch even if every individual document is well formed.
3. Verify signatures using trusted roots and expected identity. For keyless Cosign verification, constrain the issuer and certificate identity. Check the signed provenance for the expected builder, source revision and build parameters.
4. Inspect direct and transitive dependencies. Track SBOM generation time, scan time and vulnerability database freshness separately. A new advisory can require reassessment of an unchanged image using its existing inventory.

A digest can detect substitution against a trusted reference. An author who controls both the artifact and the expected digest can change both. Protect the verifier and release policy outside the candidate change.

## 4. Secret scanning and incident response

Scan staged changes, full repository history where appropriate, CI logs and published artifacts. Treat findings as potentially exposed credentials until verified safely. **Never paste a live token into a validator or public issue.** Revoke/rotate first, inspect access logs, isolate affected runners and repair the exposure path. Removing a secret from the latest commit does not remove it from Git history, caches or artifacts.

Use approved suppression rules with exact finding fingerprint, owner, reason, expiration and independent approval. Broad ignores or permanent baselines hide new leaks. Ensure scanner outputs are access-controlled and do not echo the secret value.

## 5. Continuous compliance and drift

Compare scheduled cloud inventory against the approved target and revision. For example, a database that becomes public after an approved private deployment needs immediate exposure assessment. Correlate provider events with the change record, contain access, reconcile through the owning controller and repeat the check.

Retain scanner and rule versions, inventory scope, redacted finding IDs, decision, owner, expiry and closure evidence. Track overdue exceptions and unscanned assets separately from clean assets. Map evidence to applicable organizational requirements with the control owner. A scan alone cannot certify compliance.

## 6. Production DBRE and platform risks

| Platform | Security scan focus | Operational safeguard |
|---|---|---|
| PostgreSQL/RDS/Aurora | encryption, public access, backup/PITR, secret exposure | tested restore, replica lag, DBRE approval |
| MongoDB | admin roles, keyfile, TLS, backup | quorum, oplog and recovery |
| Redis | ACLs, TLS, persistence | rotation and failover verification |
| Kafka/MSK | encryption, SCRAM/IAM, broker ACLs | ISR and lag monitoring |
| Elasticsearch/OpenSearch | API keys, snapshots, network exposure | IOPS/shard capacity and snapshot restore |
| Snowflake | service key, role privilege, network policies | query/pipeline health and audit |
| EKS/AKS/GKE | image provenance, RBAC, admission, secrets | PDB/CSI snapshot and SLO |

Prioritize changes by exploitability, reachability, blast radius, data classification and recovery readiness alongside severity. Coordinate credential rotation and encryption-key changes with application owners and DBRE to avoid cascading outages.

## 7. Hands-on executable labs

### Lab A — Release decision

Use Bash and Python 3.10+ from the repository root. Remain in the [lab directory](../labs/chapter-083/) for the later exercises.

~~~bash
cd infrastructure-as-code/labs/chapter-083
bash run-preflight.sh
~~~

Expect a pass, a deliberate denial and 95 passing tests. Exit 0 means accepted evidence, 1 means denied and 2 indicates invocation or primary JSON input failure. The negative test specifically requires 1. The gate checks 31 declarations alongside the local report, artifact, inventory and provenance. A missing report blocks release even if all scanner flags are true.

### Lab B — Finding triage and optional scanner

The sample permits a time-limited suppression for a specific synthetic vulnerability. Unresolved secrets block release at every severity. Suppressing a critical finding also fails. In production verify the actual approver identity, scope, compensating controls and closure evidence independently.

~~~bash
python3 - <<'LAB'
from test_findings import SUP, NOW
from findings import assess
from datetime import timedelta
assert not assess([SUP], NOW)
assert assess([dict(SUP, kind="secret")], NOW)
assert assess([SUP], NOW + timedelta(days=1))
LAB
~~~

With Gitleaks on PATH, run the optional exercise tested with version 8.24.3.

~~~bash
bash scan-marker.sh
~~~

A temporary custom rule scans clean text and a harmless marker through standard input. The expected exit codes are 0 and 23 respectively. The warning for one finding is intentional. This checks scanner execution and exit handling only. It does not measure default rule coverage or scan Git history.

### Lab C — Supply-chain evidence

The synthetic clock is 19 October 2026 at midnight UTC. The inventory was generated six hours earlier. The lab allows up to 24 hours of age, including the boundary. Test one second beyond it.

~~~bash
python3 - <<'LAB'
from security_gate import ROOT, read
from supply_chain import assess, NOW
from datetime import timedelta
record = read((ROOT / "attestation.json").read_bytes())
assert not assess(record, NOW + timedelta(hours=18))
assert assess(record, NOW + timedelta(hours=18, seconds=1)) == ["SBOM outside window"]
assert assess(dict(record, artifact_digest="sha256:" + "0"*64))
LAB
~~~

These small JSON files use a teaching schema and LF endings. The gate checks byte digests and record consistency. It does not verify signatures, establish scanner completeness or implement a standard SBOM format.

### Lab D — CI and continuous compliance

The example CI jobs run Python preflight only. Try substituting another scanned subject while retaining the positive control flags.

~~~bash
python3 - <<'LAB'
from security_gate import ROOT, read, validate
e = read((ROOT / "safe.json").read_bytes())
p = read((ROOT.parent / "policy.json").read_bytes())
assert validate(dict(e, scanned_digest="sha256:" + "0"*64), p) == ["subject mismatch"]
assert validate(dict(e, scan_complete=False), p)
LAB
~~~

For a real release, use an independently authenticated report bound to the exact build and scan scope. Recheck deployed inventory when a new advisory or policy change arrives.

### Lab E — Incident tabletop

A Terraform plan containing a database credential was downloadable by unrelated teams. Freeze distribution, restrict artifact access, preserve access records and contain the credential. Test fresh application connections after rotation and review existing sessions separately. Identify affected state versions and logs. Require a clean rescan, application health evidence and a documented exposure timeline before closure.

## 8. Production incident simulations

| # | Scenario | First action |
|---|---|---|
| 1 | Terraform plan exposes password | Restrict plan access and rotate the database login. |
| 2 | OpenTofu state accidentally uploaded | Revoke shared links and inventory downloaded state versions. |
| 3 | Pulumi stack secret decrypted in CI | Restrict job output and determine which decrypted values were logged. |
| 4 | CloudFormation template embeds access key | Disable the exposed key and inspect its use across stacks. |
| 5 | Bicep secure parameter logged | Restrict logs and check downstream deployment outputs. |
| 6 | Ansible Vault password in inventory | Rekey Vault and review historical ciphertext exposure. |
| 7 | Kubernetes Secret committed unencrypted | Rotate the live value and trace repository copies. |
| 8 | GitHub Action pinned to mutable tag | Identify executed revisions and pin a reviewed commit. |
| 9 | GitLab runner compromised | Isolate the runner and invalidate affected outputs and access. |
| 10 | Jenkins shared library tampered | Suspend consumers and compare library revisions with trusted history. |
| 11 | Terraform provider checksum mismatch | Quarantine the download and verify the expected publisher and checksum. |
| 12 | OpenTofu module source unpinned | Resolve the reviewed module revision and pin it before another plan. |
| 13 | Pulumi package dependency confusion | Restrict package sources and identify installed versions. |
| 14 | Ansible collection typosquatted | Quarantine execution images and review collection namespaces. |
| 15 | Helm chart provenance invalid | Block installation and verify the signing key and package digest. |
| 16 | Container image tag drift | Compare deployed digests and restore the approved image reference. |
| 17 | SBOM missing transitive dependency | Reconcile the inventory with the resolved dependency graph. |
| 18 | SLSA provenance unverifiable | Check the signed subject, source and builder before release. |
| 19 | Signing certificate expired | Review trusted signing time and applicable verification policy. |
| 20 | Cosign trust root misconfigured | Restore approved roots and replay known valid and invalid cases. |
| 21 | Trivy database stale | Update the database and rerun scans against affected digests. |
| 22 | Checkov finding suppressed globally | Remove the broad exclusion and rerun affected checks. |
| 23 | tfsec legacy config not migrated | Map legacy checks to replacement rules and test coverage. |
| 24 | Terrascan rules bypassed | Verify rule selection and replay a prohibited fixture. |
| 25 | Gitleaks baseline masks new leak | Review baseline scope and test a new synthetic finding. |
| 26 | TruffleHog finding ignored | Inspect the redacted finding and escalate possible exposure. |
| 27 | Secret leaked in PR history | Revoke the credential and inspect forks and caches. |
| 28 | CI job log contains token | Restrict logs and review token activity before closure. |
| 29 | Public S3 backend ACL | Block public access and review object access records. |
| 30 | Azure Blob state access too broad | Review shared access grants and container permissions. |
| 31 | GCS state missing required customer-managed key | Check the required key policy and object encryption metadata. |
| 32 | KMS key scheduled for deletion | Escalate to key custodians and verify recovery before deletion. |
| 33 | Unscanned CloudFormation StackSet | Pause rollout and evaluate the template across target accounts. |
| 34 | Azure Policy drift not detected | Check assignment scope and trigger reassessment. |
| 35 | GCP org policy drift | Inspect inherited constraints and effective exceptions. |
| 36 | Gatekeeper audit-only enforcement | Verify enforcement action with a known denial. |
| 37 | Kyverno admission webhook unavailable | Check webhook endpoints and inspect requests admitted during failure. |
| 38 | Argo CD self-heal overwrites emergency fix | Coordinate a scoped pause and reconcile the emergency fix into Git. |
| 39 | Flux image automation unreviewed | Restrict automation write access and review generated commits. |
| 40 | RDS backup retention reduced | Verify recovery history and escalate any retention gap. |
| 41 | PostgreSQL superuser password exposed | Contain privileged sessions and rotate the administrator credential. |
| 42 | MongoDB keyfile committed | Coordinate keyfile rotation while maintaining replica-set quorum. |
| 43 | Redis ACL password exposed | Replace affected ACL credentials and test fresh connections. |
| 44 | Kafka SCRAM credential leaked | Rotate affected principals and check producer and consumer continuity. |
| 45 | OpenSearch API key leaked | Invalidate the API key and inspect access to affected indexes. |
| 46 | Snowflake private key in repository | Replace the registered key pair and review login history. |
| 47 | EKS service account privilege escalation | Review bindings and identify workloads using the account. |
| 48 | AKS workload identity audience mismatch | Compare token audience with the federated credential configuration. |
| 49 | GKE service account key exposed | Disable the affected key and review service account activity. |
| 50 | Vulnerability exception expired | Reopen the finding and remove cached approvals. |
| 51 | Critical CVE ignored by scanner | Review feed currency, package identification and exclusion rules. |
| 52 | Scanner outage treated as pass | Block promotion and require a complete successful rescan. |
| 53 | Evidence retention policy violated | Preserve surviving evidence and document unrecoverable gaps. |
| 54 | Compliance report falsely marked complete | Withdraw the conclusion and reconcile missing control evidence. |
| 55 | Database restore drill missing | Schedule an isolated restore and record recovery objectives and results. |

## 9. SRE/DBRE runbooks

Use the [incident checklist](../labs/chapter-083/runbook.md). Assign an owner and retain redacted evidence of containment, independent verification and service recovery.

**R1 — Secret in source** — revoke token, isolate exposure, inspect history, rescan and rotate.

**R2 — State or plan leak** — restrict artifacts, rotate all exposed values and audit backend access.

**R3 — Runner compromise** — quarantine runner, block new exchanges and contain issued sessions, preserve forensic evidence.

**R4 — Provider tampering** — isolate caches and verify publisher checksums against reviewed locks.

**R5 — SBOM/provenance failure** — reject release and rebuild from trusted builder.

**R6 — Scanner outage** — stop promotion and restore scanner database and rule pack.

**R7 — False positives** — exact finding fingerprint, owner, compensating control, independent expiring approval.

**R8 — Cloud drift** — inspect AWS Config/Microsoft Defender for Cloud/GCP SCC and reconcile approved change.

**R9 — Kubernetes/GitOps** — validate admission, image provenance, RBAC and controller ownership.

**R10 — DBRE rotation** — use overlap only when supported and safe, monitor connections, PITR and restore.

**R11 — Critical CVE** — assess reachability, contain, patch, canary and SLO.

**R12 — Audit handover** — retain signed evidence, scan versions, findings, owner and closure.

## 10. Troubleshooting matrix

| Symptom | Likely cause | Safe response |
|---|---|---|
| Scanner passes insecure resource | missing rules, ignored path, advisory mode | halt, inspect config and negative tests |
| Excessive false positives | weak fingerprint, missing context | narrowly triage with expiring approval |
| Secret reappears | Git history, artifacts, logs, caches | revoke, scrub allowed copies, rescan |
| Cosign verification fails | wrong issuer/subject/trust root | reject artifact, verify source |
| SBOM missing packages | incomplete dependency resolution | rebuild SBOM with pinned tool |
| CVE database stale | network/update failure | fail closed for protected releases |
| Runtime drift despite green CI | direct console change or unmanaged resource | cloud-side inventory and incident ticket |
| Rotation breaks database app | pool reuse, credential overlap | restore service and complete staged rotation |

## 11. 100-point enterprise assessment

| Domain | Points |
|---|---:|
| Security architecture and threat model | 15 |
| Secrets scanning and incident handling | 20 |
| Supply-chain provenance, SBOM and signing | 20 |
| IaC scanners, policy and continuous compliance | 20 |
| Executable labs and negative tests | 15 |
| SRE/DBRE recovery, audit and handover | 10 |
| **Total** | **100** |

Pass >=85 with zero critical findings and signed security/SRE/DBRE acceptance. Critical failures include exposed production secrets, unsigned/untrusted deployment artifact, disabled scanning, wrong cloud target, unencrypted state or untested DB restore. **Published training content is not a production compliance certification.**

> **Operational check.** Set an explicit failing Trivy exit code for findings covered by a blocking rule. Check scanner execution errors separately. [Trivy exit codes](https://trivy.dev/docs/latest/configuration/others/).

## 12. Official references

- [Gitleaks](https://github.com/gitleaks/gitleaks)
- [TruffleHog](https://github.com/trufflesecurity/trufflehog)
- [Checkov failure modes](https://www.checkov.io/2.Basics/Hard%20and%20soft%20fail.html)
- [Trivy exit codes](https://trivy.dev/docs/latest/configuration/others/)
- [Cosign verification](https://docs.sigstore.dev/cosign/verifying/verify/)
- [SLSA artifact verification](https://slsa.dev/spec/v1.1/verifying-artifacts)
- [Terraform dependency locks](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
- [Google Cloud Storage encryption](https://docs.cloud.google.com/storage/docs/encryption)
- [GitHub secret remediation](https://docs.github.com/en/code-security/tutorials/remediate-leaked-secrets/remediating-a-leaked-secret)
- [Syft inventories](https://github.com/anchore/syft)
- [AWS Config evaluation](https://docs.aws.amazon.com/config/latest/developerguide/evaluate-config.html)

[← 082](082-iac-policy-as-code-opa-rego-sentinel-enterprise-guardrails.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 083](../labs/chapter-083/) · [084 →](084-iac-least-privilege-zero-trust-cloud-iam-kubernetes-security-hardening.md)
