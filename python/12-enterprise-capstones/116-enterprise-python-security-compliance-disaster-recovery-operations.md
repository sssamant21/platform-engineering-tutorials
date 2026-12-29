# Chapter 116 — Enterprise Python Security, Compliance and Disaster Recovery Operations

## Local exercise

Back up a fictional catalog in a temporary directory. Restore into a new location and compare every record before declaring recovery.

## Restore and compare every record

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

original = {"Atlas": 2, "Poems": 1}
with TemporaryDirectory() as directory:
    backup = Path(directory) / "backup.json"
    restored = Path(directory) / "restored.json"
    backup.write_text(json.dumps(original), encoding="utf-8")
    restored.write_bytes(backup.read_bytes())
    recovered = json.loads(restored.read_text(encoding="utf-8"))
    print(recovered == original)
```

Expected output

```text
True
```

Compare the dictionaries before the temporary directory closes. Change a recovered count and check again. A matching number of titles alone could miss the change.

TemporaryDirectory removes its contents on normal context exit. ([1][doc-1]) The read_text method opens a file, reads its text and closes it. ([2][doc-2])

json.loads decodes a JSON document into Python values. ([3][doc-3])

[Python reference · tempfile](https://docs.python.org/3.12/library/tempfile.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/116-enterprise-security-compliance-disaster-recovery-sre-dbre-lab.md) · [Next example](117-enterprise-python-capacity-planning-performance-finops-capstone.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 116/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/116-enterprise-security-compliance-disaster-recovery-sre-dbre-lab.md) · [Executable offline project](labs/116/README.md)

## Learning objectives

Build secure, auditable Python platform services with workload identity, IAM/RBAC, secrets management, encryption, software supply-chain assurance, compliance evidence, backup/restore and tested RPO/RTO disaster recovery. Integrate PostgreSQL, Elasticsearch/OpenSearch, MongoDB, Redis, Kafka, Snowflake and Kubernetes into an enterprise resilience model. Practice policy decisions offline before designing authorized staging drills.

## Enterprise reference architecture

```text
                 OIDC / Cloud IAM / Kubernetes workload identity
                                    |
          API gateway -> Python APIs / workers / schedulers
                            |                |
                    RBAC/ABAC/tenant       secrets manager
                            |                |
        PostgreSQL -- MongoDB -- Kafka -- Elasticsearch -- Redis
                            |                         |
                  CDC/outbox pipelines             Snowflake
                            |
            encrypted snapshots / PITR / WAL / oplog
                            |
       immutable offsite backup -> isolated recovery account/region
                            |
       policy-as-code + audit logs + OTel/Prometheus + SIEM
                            |
       incident command -> restore drill -> reconciliation -> sign-off
```

Limit access to secrets to the identities that need them. ([4][doc-4])

## 1. Threat modeling and infrastructure boundaries

Inventory identities, workloads, databases, network paths, secrets, artifacts, backups and sensitive data. Model spoofing, privilege escalation, credential theft, lateral movement, supply-chain tampering, ransomware, data exfiltration, region loss and accidental deletion. Define control-plane/data-plane boundaries, zero-trust verification, egress allowlists, Kubernetes NetworkPolicies and segmentation. Treat workload compromise and backup compromise as separate failure domains.

## 2. Workload identity, IAM, RBAC and tenancy

Prefer short-lived, audience-bound federated workload identities over long-lived static keys. On EKS use reviewed IRSA or EKS Pod Identity integration; on AKS use Microsoft Entra Workload ID; on GKE use Workload Identity Federation for GKE. Verify trust policy, service-account binding, audience, token expiration, least-privilege resource ARNs and cloud audit events. Distinguish Kubernetes RBAC (API access) from application RBAC and datastore permissions. Enforce tenant boundaries at every data adapter, not only the ingress.

A sample permissions matrix:

| Role | Read inventory | Plan backup | Review audit | Propose restore |
|---|---|---|---|---|
| reader | Yes | No | No | No |
| operator | Yes | Yes | No | No |
| security | Yes | No | Yes | No |
| dr_admin | Yes | Yes | No | Yes |

A restore proposal is not execution authorization. Require separation of duties and a reviewed change ticket for destructive or production restore actions. The offline simulator uses illustrative role flags, **not token validation or real authorization**.

Workload Identity Federation lets GKE workloads access Google Cloud services. ([5][doc-5]) AKS workload identity uses federation to access Azure resources. ([6][doc-6])

EKS Pod Identity associates a service account with an IAM role. ([7][doc-7]) Kubernetes recommends granting only the RBAC permissions needed. ([8][doc-8])

OWASP recommends checking authorization on every request. ([9][doc-9])

## 3. Secrets and cryptographic controls

Use a managed secrets service and KMS/HSM-backed keys, encrypted transport (TLS/mTLS where justified), envelope encryption at rest and automated rotation. Do not log tokens, database passwords, private keys or patient data. Establish key ownership, rotation interval, revocation, dual-key transition and break-glass audit. Prefer identity-based database authentication where supported; avoid embedding credentials in GitHub Actions, container images or Terraform state. Python application encryption should use a reviewed library and vetted modes, not custom cryptography. The lab checks **metadata only**, never generates/stores real key material.

Secrets Manager supports secret rotation. ([10][doc-10]) Secret management includes rotation and access control. ([4][doc-4])

## 4. Software supply chain and CI/CD security

Pin dependencies and container images to reviewed immutable versions/digests, generate SBOMs, scan SAST/dependencies/secrets/IaC, verify artifact signatures and provenance, enforce protected branches and least-privilege CI tokens. Use policy-as-code admission checks and signed release manifests. Document exceptions with expiration, owner and compensating controls. A 64-character SHA-256-looking string is not proof of artifact integrity: real verification must hash the actual artifact and validate trusted signatures/attestations. The offline supply-chain gate only evaluates supplied evidence flags.

## 5. Compliance and evidence

Map organizational requirements (SOC 2, HIPAA where applicable, ISO 27001, internal policies) to technical controls and accountable owners. Capture access reviews, encryption settings, vulnerability triage, change approvals, backup job evidence, restore drill results, incident timelines and data retention/deletion records. Preserve audit immutability and restrict access to evidence. A green control checklist is not a compliance certification or legal conclusion.

## 6. Backup and recovery design

Define recovery scope by workload, dependency, data classification and region. The recovery point objective (RPO) sets the maximum tolerable loss of recent data expressed in time. The recovery time objective (RTO) sets the maximum acceptable service interruption. Design retention, encryption, immutability, offsite/isolated copies, independent identity/key access and restoration sequencing. Validate **restorability**, not merely backup job success.

- **PostgreSQL:** physical base backups plus WAL/PITR, logical backups for selected use cases, replication slots, roles/extensions and transaction consistency.
- **MongoDB:** operator/Ops Manager snapshots or reviewed backup tools, replica consistency, oplog coverage, sharded-cluster considerations and point-in-time recovery.
- **Elasticsearch/OpenSearch:** repository snapshots, index templates, aliases, cluster metadata, version compatibility; do not copy live data directories as backups.
- **Redis:** persistence RDB/AOF and tested recovery where Redis is authoritative; if purely cache, rebuild safely without overloading origin.
- **Kafka:** replicated durable topics, configuration/ACL/schema backup, offsets, connector checkpoints and a disaster recovery replication strategy; broker replication alone is not a complete DR plan.
- **Snowflake:** Time Travel/Fail-safe within supported retention, replication/failover groups where configured, stages/integration definitions and region/account recovery; validate edition/features and retention.

Redis supports RDB snapshots and append-only persistence. ([11][doc-11]) Continuous archiving supports recovery by replaying WAL from a base backup. ([12][doc-12])

OpenSearch restores snapshots from a repository. ([13][doc-13]) Elasticsearch stores snapshots in a repository. ([14][doc-14])

Snowflake supports replicating selected account objects. ([15][doc-15]) AWS distinguishes recovery time from recovery point objectives. ([16][doc-16])

## 7. DR orchestration and fencing

Establish declared recovery dependencies: identity/KMS/network -> stateful stores -> Kafka/CDC -> API/workers -> derived search/cache -> analytics -> validation. Stop or fence old writers before promoting a new primary to prevent split-brain. Require isolated restoration, backup checksum and decryptability checks, restore rehearsal, source-to-target reconciliation, approved DNS/traffic cutover, rollback and an audit record. Cross-region failover needs explicit RPO/RTO measurements and data consistency sign-off.

Promoting a standby requires a plan to prevent the old primary from accepting writes. ([17][doc-17])

## 8. Observability and DR SLOs

Measure last verified recoverable point, backup age, failed jobs, immutable-copy coverage, restore duration, PITR verification, replication lag, WAL/oplog retention, Kafka lag, KMS availability, secrets expiry, unauthorized access attempts and recovery drill pass rate. Alert on breached backup age/RPO, stale evidence, failed restore drills and unexpected IAM grants. During a telemetry outage, status is unknown, not pass.

An SLO leaves an error budget for events that miss the target. ([18][doc-18])

## 9. Threat and incident response

**Compromised workload identity:** revoke/disable credentials, isolate pods, preserve evidence, rotate secrets, audit access and re-establish least privilege.

**Ransomware/backup tampering:** isolate accounts, protect immutable copies, validate clean recovery point and coordinate Security/Legal before restoration.

**PostgreSQL accidental deletion:** freeze writes where necessary, identify PITR timestamp, restore into isolated environment, reconcile and approve cutover.

**MongoDB replica/region loss:** validate backups, oplog window, cluster metadata and restore ordering.

**Elasticsearch snapshot corruption:** verify repository integrity and compatibility, restore to isolated cluster and validate aliases/mappings.

**Kafka split-brain/replay:** fence producers, reconcile offsets, deduplicate downstream effects and audit recovery.

**Snowflake account/region incident:** verify replication configuration, roles, external integrations, recovery points and application cutover.

**Kubernetes control-plane compromise:** rotate credentials, rebuild trusted workloads from signed artifacts, audit admission and verify data-plane integrity.

Incident response roles separate coordination, communication and operations. ([19][doc-19])

## 10. Production runbooks

**Identity emergency:** contain, audit, revoke, rotate, validate workload reauthentication and monitor for recurrence.

**Secrets rotation:** prepare dual credential/key transition, stage rollout, validate clients, revoke old version and record evidence.

**Supply-chain block:** quarantine unsigned/vulnerable artifact, verify provenance, fix and rerun gates; never bypass silently.

**Backup verification:** inspect backup freshness, checksums, encryption, immutable retention, offsite copy and isolated restore test.

**DR invocation:** declare severity/commander, select verified recovery point, fence old writers, approve plan, restore dependencies, reconcile, test SLOs, cut over and monitor.

**DR rollback:** stop conflicting writers, assess data divergence, restore safe traffic path and preserve forensic timeline.

## 11. Lab and assessment

The [complete lab](labs/116-enterprise-security-compliance-disaster-recovery-sre-dbre-lab.md) and [offline Python project](labs/116/README.md) provide role/tenant policy decisions, secret rotation metadata, backup freshness/integrity/encryption checks, RPO/RTO recovery gates, supply-chain evidence checks, compliance checklist, redacted sample logs and automated tests.

**Validation boundary:** No actual IAM tokens, cryptographic operations, secrets, cloud resources, backup/restore, network access or production mutations. The simulator is an advisory teaching aid, not a security enforcement engine. CI, live recovery drills, penetration testing and production acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [tempfile — Generate temporary files and directories][doc-1]
2. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-2]
3. Python 3.12 — [json — JSON encoder and decoder][doc-3]
4. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-4]
5. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-5]
6. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-6]
7. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-7]
8. Kubernetes — [Role Based Access Control Good Practices][doc-8]
9. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-9]
10. AWS — [What is AWS Secrets Manager? - AWS Secrets Manager][doc-10]
11. Redis — [Redis persistence][doc-11]
12. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-12]
13. OpenSearch — [Take and restore snapshots][doc-13]
14. Elastic — [Snapshot and restore in Elasticsearch][doc-14]
15. Snowflake — [Introduction to replication and failover across multiple accounts][doc-15]
16. AWS — [REL13-BP01 Define recovery objectives for downtime and data loss - AWS Well-Architected Framework (2023-04-10)][doc-16]
17. PostgreSQL current — [Failover][doc-17]
18. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-18]
19. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-19]

### Additional reading for the chapter and lab

20. NIST — [SP 800-218, Secure Software Development Framework (SSDF) Version 1.1: Recommendations for Mitigating the Risk of Software Vulnerabilities][doc-20]
21. IETF — [RFC 8725 · JSON Web Token Best Current Practices][doc-21]
22. Kubernetes — [Using RBAC Authorization][doc-22]
23. HashiCorp — [Manage sensitive data in your configuration][doc-23]
24. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-24]
25. OWASP — [Logging - OWASP Cheat Sheet Series][doc-25]
26. MongoDB — [Backup Methods for a Self-Managed Deployment - Database Manual - MongoDB Docs][doc-26]
27. MongoDB — [Write Concern - Database Manual - MongoDB Docs][doc-27]
28. etcd — [FAQ][doc-28]
29. Prometheus — [Metric types][doc-29]
30. OpenTelemetry — [Instrumentation][doc-30]
31. Python 3.12 — [unittest — Unit testing framework][doc-31]
32. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-32]
33. GitHub — [Building and testing Python - GitHub Docs][doc-33]

[doc-1]: https://docs.python.org/3.12/library/tempfile.html
[doc-2]: https://docs.python.org/3.12/library/pathlib.html
[doc-3]: https://docs.python.org/3.12/library/json.html
[doc-4]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-5]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-6]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-7]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-8]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-9]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-10]: https://docs.aws.amazon.com/secretsmanager/latest/userguide/intro.html
[doc-11]: https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/
[doc-12]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-13]: https://docs.opensearch.org/latest/tuning-your-cluster/availability-and-recovery/snapshots/snapshot-restore/
[doc-14]: https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore
[doc-15]: https://docs.snowflake.com/en/user-guide/account-replication-intro
[doc-16]: https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html
[doc-17]: https://www.postgresql.org/docs/current/warm-standby-failover.html
[doc-18]: https://sre.google/workbook/implementing-slos/
[doc-19]: https://sre.google/workbook/incident-response/
[doc-20]: https://csrc.nist.gov/pubs/sp/800/218/final
[doc-21]: https://datatracker.ietf.org/doc/html/rfc8725
[doc-22]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-23]: https://developer.hashicorp.com/terraform/language/state/sensitive-data
[doc-24]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-25]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-26]: https://www.mongodb.com/docs/manual/core/backups/
[doc-27]: https://www.mongodb.com/docs/manual/reference/write-concern/
[doc-28]: https://etcd.io/docs/v3.6/faq/
[doc-29]: https://prometheus.io/docs/concepts/metric_types/
[doc-30]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-31]: https://docs.python.org/3.12/library/unittest.html
[doc-32]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-33]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python

---

[Previous · 115](115-enterprise-python-observability-slos-incident-response-reliability-operations.md) · [Part 12 directory](../README.md#part-12) · [Next · 117](117-enterprise-python-capacity-planning-performance-finops-capstone.md)
