# Chapter 081 — Infrastructure as Code Security Foundations, Threat Modeling, Identity and Secrets Management

[← 080](080-enterprise-iac-ci-cd-reliability-security-disaster-recovery-gitops-production-capstone.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 081](../labs/chapter-081/) · [082 →](082-iac-policy-as-code-opa-rego-sentinel-enterprise-guardrails.md)

**Part 17 — Security and Policy · Chapter 081/120 · SRE/DevOps/DBRE**

## Outcomes and prerequisites

Build a production-focused threat model for Terraform/OpenTofu, Pulumi, CloudFormation, Bicep, Ansible, Kubernetes and GitOps. Design identity federation, state protection, secret lifecycle, software supply-chain controls, risk scoring, incident response and DBRE recovery safeguards. Prerequisites: Chapters 001–080 and Python 3.10+ and Bash for the offline lab. **The companion lab makes no cloud, Kubernetes or database changes.**

## 1. Security architecture and trust boundaries

A pull request proposes a change to a production database. Its tests pass. Which identity could read the database password, and which system could stop a deletion even if CI were compromised?

| Boundary | Authority allowed | Evidence to check |
|---|---|---|
| Pull request to isolated runner | Run offline tests with read-only repository access | Workflow permissions and absence of deployment credentials |
| Reviewed source to trusted build | Produce a versioned artifact | Approved commit, digest and verified build provenance |
| Trusted preview to approval | Inspect the intended target and operations | Scoped preview identity, protected plan and independent review |
| Approval to deployment | Apply the reviewed change within the window | Current target, plan freshness and scoped workload session |
| Deployment to operations | Observe results and recover independently | Audit receipts, application health and isolated restore evidence |

Treat the CI runner, source repository, package registry, state backend, secret manager, identity provider, cloud control plane, Kubernetes API and database as **distinct security domains**. No PR-controlled script should receive a production credential. Do not trust an unverified preview or self-reported compliance JSON as a cryptographic attestation.

## 2. Threat modeling: STRIDE and attack trees

| STRIDE | IaC example | Defensive control |
|---|---|---|
| Spoofing | forged OIDC workload subject | exact audience/subject and protected environment |
| Tampering | modified plan/provider binary | immutable digest, verified provenance |
| Repudiation | unaudited emergency apply | signed approval and immutable logs |
| Information disclosure | secrets in state/plan/CI logs | encryption, least privilege, redaction, retention |
| Denial of service | unauthorized delete or lock abuse | change gates, backups, rate limits |
| Elevation of privilege | IAM PassRole or cluster-admin | permission boundaries, RBAC, separation of duties |

**Threat-model exercise** — enumerate sensitive assets (production credentials, state, database backups, encryption keys), attackers (malicious PR author, compromised runner, stolen workload identity), entry points, trust boundaries and security objectives. Score threats with likelihood and impact (1–5 each), assign owner and mitigation, then retest after architectural changes. A numerical risk score is prioritization, not proof of safety.

### Attack tree — irreversible loss of a production database

The top event requires **both** unauthorized deletion and failure to restore within the business objective.

- **Deletion branch.** A principal already has excessive delete privileges, or an approved deployment path accepts a substituted plan. In each case, deletion must also pass resource-side protections.
- **Recovery branch.** The recovery chain is incomplete, the restore identity cannot access the key, or the restored service misses its deadline. Any one can prevent timely recovery.

Loss of audit evidence delays detection and investigation. Track that risk separately. Ask the DBRE team to demonstrate recovery using an identity independent of the deployment role.

Defense-in-depth must independently prevent deletion and protect recoverability. Use cloud-side deny guardrails and deletion protection where appropriate. A CI-only check can be bypassed by a direct cloud API call.

## 3. Workload identity and authorization

Before moving a deployment job from a branch to a protected environment, compare the expected OIDC subject with the claim issued for that environment. Verify the audience separately. Test that the approved job can assume the preview role and that an unrelated repository cannot. Record the outcome without storing the bearer token.

A trusted issuer authenticates a workload. The destination decides what the resulting identity can do. Keep preview and deployment permissions separate. Even a preview job may read sensitive state.

- **AWS** — Restrict the role trust policy to the expected provider, audience and subject. Limit role permissions separately. A permissions boundary or an applicable service control policy can further constrain access.
- **Azure** — Match issuer, audience and subject on the intended federated credential. Check the tenant, application or managed identity and Azure RBAC scope independently.
- **Google Cloud** — Constrain the workload identity provider with attribute conditions for the trusted organization and repository. Review principal bindings and any service account impersonation separately.

The synthetic GitHub fixture uses a name-based branch subject ending in `ref:refs/heads/main` and an AWS audience of `sts.amazonaws.com`. Its lab environment field is a target label. Under GitHub’s default environment-based format, a job referencing a deployment environment uses a subject ending in `environment:prod` for prod. Enforce branch restrictions through environment protection rules. Immutable subject formats include owner and repository IDs. Check the configured claim format before writing trust rules. Never log a bearer token to debug a mismatch.

Restrict privileged jobs to trusted runners and reviewed code. Do not run untrusted pull request code in a privileged workflow. Stopping new token exchanges may leave issued sessions usable. Contain active access using provider-supported controls and verify when access actually ends.

For **Kubernetes**, use dedicated ServiceAccounts, namespace-scoped Roles/RoleBindings, admission and workload identity. Avoid cluster-admin. For **Ansible**, scope SSH/sudo `become`, inventory access and Vault keys. For **GitOps**, limit Argo CD AppProjects and Flux controller permissions to assigned namespaces/resources.

## 4. Secrets and state security

| Tool | Where disclosure can occur | Review action |
|---|---|---|
| Terraform and OpenTofu | Sensitive values can remain in plans and state despite CLI redaction | Limit reads of current and historical copies. Encrypt storage, audit downloads and test key recovery. OpenTofu also supports explicit state and plan encryption. |
| Pulumi | Unmarked values and decrypted stack exports | Use secret inputs, verify the secrets provider and restrict access to decryption keys and exports. |
| CloudFormation | Resolved values in identifiers or downstream services | Avoid secrets in primary identifiers. Check where dynamic references are supported. |
| Bicep | A secure input copied into a nonsecret property or log | Use `@secure()` and Key Vault references. Trace each consumer of the value. |
| Ansible | Decrypted variables in debug output or callbacks | Use Vault for storage and `no_log` on sensitive tasks. Review debug paths separately. |
| Kubernetes | Secret reads, list/watch access and workloads that can mount Secrets | Base64 is reversible. Verify encryption at rest, restrict RBAC and review who can create Pods. |
| GitOps | Plaintext in Git history or broad controller privileges | Use encrypted manifests or external references and scope the controller’s decryption identity. |

### Secret lifecycle

For planned rotation, create a replacement in the secrets manager, deliver it to authorized consumers and open fresh connections from each workload. Existing pooled sessions can hide a broken replacement. Test representative operations and authentication error rates before retiring the old credential. Verify that old credentials fail on new connections and review existing sessions separately.

Overlap requires a supported mechanism such as alternating users. Changing a single password can invalidate the old one immediately for new connections. For confirmed exposure, prioritize containment and avoid extending the lifetime of a compromised credential merely to finish a routine rollout. Keep real secrets out of this lab.

## 5. Supply-chain security and policy enforcement

Pin CLI versions, provider/plugin versions, modules, Ansible collections, Helm charts, CI actions and container images to immutable, verified sources. Use lockfiles, SBOMs, vulnerability scanning, provenance verification and controlled registries. Run static IaC scanning and policy-as-code at PR and deploy boundaries. Independently enforce destructive-action protections through cloud IAM/SCP/Policy/organization policies. Require time-bound, reviewed exceptions with audit and expiry.

## 6. Production SRE/DBRE threat considerations

| Service | High-value asset | Key protection |
|---|---|---|
| PostgreSQL/RDS/Aurora | credentials, PITR and backups | IAM/DB roles, backup isolation, restore test |
| MongoDB | admin user, keyfile, replica-set data | role separation, TLS, quorum, oplog/backup |
| Redis | AUTH/ACL credentials, persistence | TLS/ACL, rotation, recovery |
| Kafka/MSK | broker credentials, topic ACLs | IAM/SASL, encrypted traffic, ISR monitoring |
| Elasticsearch/OpenSearch | API keys, index snapshots | scoped roles, snapshots, audit, storage safeguards |
| Snowflake | service users/keys, stages | key-pair/OAuth, role least privilege, audit |
| EKS/AKS/GKE | cluster admin, etcd, CSI secrets | workload identity, RBAC, KMS and admission |

Credential rotation can break connection pools. A key policy change can block a restore even when backups are intact. Always test both security and operational readiness.

## 7. Executable labs

### Lab A — Offline identity and release checks

Run from the repository root with Python 3.10+ and Bash. Stay in the [lab directory](../labs/chapter-081/) for the remaining exercises.

~~~bash
cd infrastructure-as-code/labs/chapter-081
bash run-preflight.sh
~~~

Expect a PASS, deliberate rejections for wildcard subject and two false controls, then 90 passing tests. Exit 0 means accepted evidence, 1 means policy denial and 2 means invocation or input parsing failed. Preflight requires exactly 1 for the unsafe case.

The gate checks 31 declarations and binds the ticket, synthetic commit and SHA-256 digest to the local preview file. The lab clock reads second 1300. A session starting at 1000 and expiring at 1900 is valid for at most 900 seconds under this exercise policy. The expiry instant is excluded.

~~~bash
python3 - <<'PYLAB'
from pathlib import Path
from security_gate import read, validate
e = read(Path("fixtures/safe.json").read_bytes())
p = read(Path("policy.json").read_bytes())
assert validate(e, p, now=1899) == []
assert validate(e, p, now=1900) == ["invalid session window"]
assert validate(dict(e, artifact_digest="sha256:" + "0"*64), p) == ["artifact digest mismatch"]
PYLAB
~~~

An author who can change the verifier and fixtures can change the expected result. Production requires independently protected policy, trusted time, verified identity and authenticated build evidence. This script never exchanges a token or reads a live backend.

### Lab B — STRIDE risk register

The sample contains two threats. Add the four missing STRIDE categories for your own service. Every item needs an owner and mitigation. In this exercise a score of 15 or higher requires mitigated status. A lower open risk still needs follow-up.

~~~bash
python3 - <<'PYLAB'
from pathlib import Path
from security_gate import read
from threat_model import assess
rows = read(Path("fixtures/threats-safe.json").read_bytes())
assert not assess(rows)
for row in rows:
    print(row["category"], row["likelihood"] * row["impact"], row["status"])
rows[1]["impact"] = 5
assert assess(rows) == ["threat 1: high risk unmitigated"]
PYLAB
~~~

The open disclosure risk moves from 12 to 15. Obtain a test record showing that unauthorized reads fail and affected credentials have been rotated before marking it mitigated.

### Lab C — Planned rotation

Simulate a new connection failing while old pooled sessions remain healthy. Each stage requires an explicit positive decision.

~~~bash
python3 - <<'PYLAB'
from rotation import Rotation
r = Rotation()
r.advance("prepare", True)
r.advance("distribute", True)
try:
    r.advance("verify", False)
except PermissionError:
    print("Stopped before revocation", r.completed)
assert r.halted and r.completed == ("prepare", "distribute")
PYLAB
~~~

The simulator records stage decisions only. If a real audit fails after revocation, verify the active version and reconstruct the receipt before retrying. Never assume the old credential is still valid.

### Lab D — Incident tabletop

A runner could read state containing PostgreSQL credentials. Quarantine the runner, stop issuance and preserve independent access records. Identify exposed state versions, artifacts and downstream identities. Contain outstanding sessions, rotate affected credentials from a trusted system and verify both new connections and application health. Confirm recovery key access and rehearse point-in-time recovery in isolation. Record the incident timeline, remaining uncertainty and who authorizes reopening the pipeline.

### Lab E — Production integration design (not executed)

Design a protected pipeline using exact-subject OIDC federation, backend KMS, secret-manager references, provider pinning, policy-as-code and independent DBRE approval. Do not enable real apply until security, SRE and DBRE reviewers approve target, blast radius and recovery.

## 8. Production incident scenarios

| # | Scenario | Initial containment |
|---|---|---|
| 1 | CI runner credential exfiltration | Isolate the runner and inventory its active sessions and artifact reads. |
| 2 | OIDC audience mismatch | Compare the requested audience with the relying party configuration. |
| 3 | OIDC subject wildcard trust | Restrict the trust rule and trace sessions issued under it. |
| 4 | GitHub Actions pull_request_target abuse | Stop privileged jobs executing pull request code and review token use. |
| 5 | GitLab unprotected variable leak | Restrict variable access and rotate values exposed to untrusted jobs. |
| 6 | Jenkins shared-library injection | Disable affected builds and identify consumers of the library revision. |
| 7 | Terraform state exposes database password | Restrict all state versions and rotate the affected database login. |
| 8 | OpenTofu plan artifact exposes secrets | Remove public access to plans and audit artifact downloads. |
| 9 | Pulumi secret provider key loss | Preserve the checkpoint and invoke the tested key recovery procedure. |
| 10 | CloudFormation dynamic reference misuse | Inspect resource identifiers and downstream logs for resolved values. |
| 11 | Bicep secure parameter logged | Restrict log access and replace the exposed value. |
| 12 | Ansible Vault password in shell history | Rotate the Vault password and assess exposure of previously encrypted files. |
| 13 | Kubernetes Secret committed to Git | Revoke the live value and review Git history, forks and mirrors. |
| 14 | External Secrets operator overprivileged | Scope store access and inventory synchronized namespaces. |
| 15 | Argo CD repo credential compromise | Replace the credential and verify source revisions against trusted history. |
| 16 | Flux deploy key leaked | Remove the deploy key and review repository writes and sync history. |
| 17 | IAM privilege escalation via PassRole | Restrict roles that can be passed and inspect affected service configurations. |
| 18 | Overbroad Azure federation rule | Disable overbroad subject matching and inspect sign-in records. |
| 19 | GCP Workload Identity principal mismatch | Check attribute mapping and impersonation bindings before retry. |
| 20 | Long-lived access key in repository | Disable the key and inventory its use since first exposure. |
| 21 | Provider binary substitution | Isolate plugin caches and compare checksums to a trusted release. |
| 22 | Unsigned module release | Hold consumers and verify publisher provenance and release digest. |
| 23 | Dependency confusion | Restrict dependency sources and inventory unexpected package origins. |
| 24 | Typosquatted Ansible collection | Quarantine affected execution environments and verify collection namespace. |
| 25 | Unpinned GitHub Action | Suspend affected workflows and inspect resolved action revisions. |
| 26 | Malicious container base image | Quarantine derived images and rebuild from a verified base. |
| 27 | S3 backend public access | Block public access and review object and version access records. |
| 28 | Azure Blob state container public access | Disable anonymous access and review shared access grants. |
| 29 | GCS state object unauthorized read | Restrict object reads and investigate accessible generations. |
| 30 | State encryption key disabled | Preserve ciphertext and escalate approved recovery to the key custodian. |
| 31 | Backend state version deleted | Suspend writers and compare remaining versions with live resource IDs. |
| 32 | Break-glass role abused | Contain sessions and reconcile emergency actions with incident records. |
| 33 | Secret rotation causes outage | Check fresh connections and pool refresh before further revocation. |
| 34 | KMS key grant overly broad | Limit grants and inspect affected decrypt operations. |
| 35 | Kubernetes service account token over-scoped | Review RoleBindings and token audiences and restrict access. |
| 36 | Cluster-admin kubeconfig in CI | Remove the kubeconfig and contain its underlying credentials. |
| 37 | Sensitive output printed in CI | Restrict log access and rotate exposed values. |
| 38 | Plan JSON uploaded publicly | Remove public access and inventory downloads and embedded values. |
| 39 | Supply-chain provenance missing | Hold deployment until build identity and artifact origin are verified. |
| 40 | CloudFormation stack policy disabled | Review update protections and check deletion safeguards separately. |
| 41 | AWS SCP bypass attempt | Preserve denied events and inspect effective organization policies. |
| 42 | Azure Policy exemption misuse | Review exemption scope, expiry and resources changed under it. |
| 43 | GCP org-policy exception | Review inherited constraints and exception scope before removing access. |
| 44 | Production DB deletion without DBRE approval | Stop further writes and preserve backups for isolated recovery. |
| 45 | Incident evidence tampered | Preserve independent copies and restrict evidence-store writers. |

## 9. Operational runbooks

**R1 — Threat-model intake** — Enumerate assets, actors, trust boundaries, STRIDE threats, blast radius and controls.

**R2 — CI credential exposure** — Revoke leaked tokens, rotate impacted secrets, isolate runner and preserve forensic logs.

**R3 — OIDC federation** — Inspect issuer, audience, subject, environment binding, expiration and least-privilege role.

**R4 — State exposure** — Quarantine backend, revoke access, identify exposed outputs and rotate all compromised secrets.

**R5 — Planned rotation** — Where supported, stage dual credentials, verify workloads, revoke old credential and monitor failures.

**R6 — Supply-chain compromise** — Pin known-good digest, quarantine artifact, verify provenance and rebuild from trusted source.

**R7 — Pulumi/CloudFormation/Bicep** — Inspect secret providers, dynamic references, secure parameters and access to deployment history.

**R8 — Ansible/Kubernetes/GitOps** — Audit Vault, ServiceAccount RBAC, External Secrets, Git repository keys and controller access.

**R9 — DBRE recovery** — Validate PITR, backups, encryption keys, replica quorum, restore rehearsal and RPO/RTO.

**R10 — Policy exception** — Require time-bound approval, compensating control, ticket, audit and expiry.

**R11 — Detection and escalation** — Correlate IAM audit events, runner logs, state access and SLO impact. Page the incident commander.

**R12 — Post-incident review** — Document timeline, affected identities/data, rotation, recovery, preventive controls and owner.

## 10. Troubleshooting

| Symptom | Investigate | Safe response |
|---|---|---|
| OIDC denied | issuer, audience, subject, branch protection | correct trust narrowly and do not wildcard |
| CI secrets exposed | logs, artifact retention, runner permissions | revoke and rotate, audit downstream |
| State access unexpectedly broad | backend ACL, encryption, logs | restrict, preserve evidence, rotate exposed secrets |
| Pulumi decryption fails | provider key, stack metadata | recover approved key and do not discard state |
| Ansible Vault task leaks | `no_log`, callbacks, debug | restrict logs, rotate credentials and retest |
| GitOps controller privilege drift | AppProject, RBAC, Flux service account | scope ownership and privileges |
| Credential rotation breaks DB app | connection pool, overlap, retries | restore service safely and complete rotation |
| KMS outage blocks restore | key policy, grants, region | invoke tested key-recovery runbook |

## 11. 100-point assessment

| Domain | Points |
|---|---:|
| Threat model, STRIDE, trust boundaries and risk register | 20 |
| Workload identity, OIDC and authorization | 20 |
| Secrets, state and encryption-key lifecycle | 20 |
| Executable offline tests and negative scenarios | 15 |
| SRE/DBRE incident response and recovery | 15 |
| Supply chain, audit and policy governance | 10 |
| **Total** | **100** |

Require at least 85 points and zero critical findings. Blocking findings include wildcard production identity trust, leaked secret, unencrypted exposed state, unapproved privileged change, untested database restore or broken audit trail. **Curriculum publication is not security certification or production acceptance.**

> **Operational check.** Restrict the OIDC subject to the intended repository and deployment context. Check the actual subject when using environments. [GitHub OIDC claims](https://docs.github.com/en/actions/reference/security/oidc).

## 12. Official references

- [GitHub OIDC claims](https://docs.github.com/en/actions/reference/security/oidc)
- [GitHub federation with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [Microsoft Entra federation](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation)
- [Google Cloud deployment pipelines](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
- [Terraform sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [OpenTofu state and plan encryption](https://opentofu.org/docs/language/state/encryption/)
- [Kubernetes Secret practices](https://kubernetes.io/docs/concepts/security/secrets-good-practices/)
- [AWS rotation strategies](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotation-strategy.html)
- [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)
- [Pulumi secrets](https://www.pulumi.com/docs/iac/concepts/secrets/)
- [CloudFormation dynamic references](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/dynamic-references.html)
- [Bicep secrets](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/scenarios-secrets)
- [Ansible Vault](https://docs.ansible.com/projects/ansible/latest/vault_guide/vault.html)
- [Microsoft STRIDE categories](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)

[← 080](080-enterprise-iac-ci-cd-reliability-security-disaster-recovery-gitops-production-capstone.md) · [Part 17](../README.md#part-17) · [Contents](../README.md) · [Lab 081](../labs/chapter-081/) · [082 →](082-iac-policy-as-code-opa-rego-sentinel-enterprise-guardrails.md)
