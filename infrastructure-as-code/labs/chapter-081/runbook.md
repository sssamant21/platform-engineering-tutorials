# Chapter 081 — Security SRE/DBRE runbooks

1. **Threat model:** enumerate assets, actors, trust boundaries, STRIDE threats and risk owner.
2. **Credential leak:** revoke, rotate, isolate runner and preserve logs.
3. **OIDC federation:** verify exact issuer/audience/subject and least-privilege permissions.
4. **State leak:** quarantine backend, audit reads, rotate exposed secrets and preserve checkpoint.
5. **Secret rotation:** prepare/distribute/verify/revoke/audit with application health checks.
6. **Supply chain:** quarantine untrusted dependencies, pin digest and rebuild provenance.
7. **Provider-specific:** review Pulumi secrets, CloudFormation dynamic refs and Bicep secure params.
8. **GitOps/Ansible/K8s:** audit Vault, controller credentials, namespace RBAC and external secrets.
9. **DBRE:** validate backup isolation, PITR, restore rehearsal, KMS access and RPO/RTO.
10. **Policy exception:** time-box, approve, record compensating controls and expiry.
11. **Detection:** correlate IAM, runner, backend access, secret manager and SLO alerts.
12. **Postmortem:** document blast radius, rotation, recovery, owner and prevention.

## Rotation decision record

Record the incident owner, affected workloads, credential version identifiers, fresh connection results, service error rates and audit receipt. Exclude actual secret values. During planned rotation, stop before revocation if verification fails. For confirmed compromise, contain access immediately and track any resulting outage. After revocation, verify rejection on new connections and separately address existing sessions. Resume only after independent review of service health and effective access.
