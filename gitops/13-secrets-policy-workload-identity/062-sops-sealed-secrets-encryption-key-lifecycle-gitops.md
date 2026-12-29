# Chapter 062 — SOPS, Sealed Secrets and Encryption Key Lifecycle for GitOps

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 13:** Secrets, Policy and Workload Identity  
**Chapter:** 062 / 100  
**Audience:** Platform Engineers, SREs, Security Engineers, DevSecOps and Kubernetes Administrators

> **Safety:** All executable examples use disposable staging namespaces and synthetic credentials. Never use production key material in labs, commit unencrypted secret values, publish age private keys, or print decrypted Kubernetes Secret values into CI logs.

## 1. Learning objectives

After this chapter you will be able to:

1. Explain encrypted secrets in GitOps and their remaining risks.
2. Compare SOPS with age, SOPS with cloud KMS, Sealed Secrets and External Secrets Operator.
3. Configure SOPS encryption rules and safely edit encrypted manifests.
4. Implement Sealed Secrets with the correct namespace/name scope.
5. Design secure Argo CD secret decryption with a controlled plugin or rendering process.
6. Rotate encryption keys without losing the ability to decrypt historical revisions.
7. Back up and restore controller keys for disaster recovery.
8. Prevent plaintext exposure through GitLab, shell history, logs, artifacts and debugging.
9. Execute hands-on encryption, rotation, recovery and incident-response labs.

## 2. Threat model and encryption boundaries

Continue from [Chapter 061](061-gitops-secrets-management-external-secrets-workload-identity-fundamentals.md).

~~~text
Developer workstation / approved CI
         |
      plaintext
         | encrypt before commit
         v
Git repository -> encrypted SOPS or SealedSecret YAML
         |
      Argo CD / GitOps renderer
         |
  decryption identity / Sealed Secrets controller
         |
         v
Kubernetes Secret -> application Pod
~~~

**Encryption in Git does not mean end-to-end secret protection.** Plaintext exists at creation/edit time, at the decryption boundary, inside Kubernetes Secrets and in application memory. Secure workstation handling, short-lived identities, RBAC, etcd encryption, log redaction and backup encryption remain necessary.

## 3. Comparison of approaches

| Approach | Stored in Git | Decryption boundary | Main dependency |
| --- | --- | --- | --- |
| SOPS + age | Encrypted YAML/JSON | Authorized renderer/editor | Protected age private identity |
| SOPS + cloud KMS | Encrypted YAML/JSON | Workload or CI identity using KMS | KMS IAM, key availability |
| Bitnami Sealed Secrets | SealedSecret custom resource | In-cluster controller | Controller private key |
| External Secrets Operator | References, not values | External provider -> Kubernetes Secret | Secret manager and workload identity |

SOPS is an encryption tool, not a Kubernetes controller. Argo CD does not automatically decrypt SOPS manifests without a supported rendering integration. Sealed Secrets controller decrypts SealedSecret resources in the cluster. ESO fetches secret values from an external provider; it does not require encrypted values in Git.

## 4. Enterprise selection criteria

Choose using blast radius, key custody, cloud dependencies, audit requirements, GitOps renderer hardening, rotation frequency, multi-cluster portability, backup requirements and operator expertise.

- Prefer ESO when a managed external secret store and workload identity are already available.
- Consider SOPS with cloud KMS when encrypted values must be versioned in Git with auditable cloud key usage.
- Consider SOPS with age for portable encryption where private-key custody can be rigorously controlled.
- Consider Sealed Secrets for cluster-bound encrypted Kubernetes Secret delivery, with tested controller-key backup/restore.

No method eliminates the need to protect the materialized Kubernetes Secret.

## 5. Prerequisites

Sections 6–12 run offline in one clean Bash session with Git, Python 3, PyYAML, jq, SOPS and age. Reference versions are SOPS 3.10.2 and age 1.2.1. Use approved, verified binaries and a private ephemeral filesystem outside all worktrees. Never enable shell tracing or session capture. The live Sealed Secrets exercises additionally need a verified disposable context, namespace sealed62, matching controller and CRD, kubeseal and OpenSSL. The offline sealing checks use kubeseal 0.29.0. Check support for your installed versions.

## 6. SOPS and age key generation

Run in a disposable shell with no other decryption credentials, default age identities, plugins or agents. This creates a new local repository with no remote. Keep the lab directory until all exercises are finished and dispose of the encrypted scratch volume afterward.

~~~bash
set +x
set -eu -o pipefail
umask 077
lab=$(mktemp -d)
lab=$(cd "$lab" && pwd -P)
if git -C "$lab" rev-parse --is-inside-work-tree >/dev/null 2>&1; then exit 1; fi
mkdir "$lab/repo"
cd "$lab/repo"
git init -q
unset SOPS_AGE_KEY SOPS_AGE_KEY_CMD
export SOPS_AGE_KEY_FILE="$lab/first.key"
age-keygen -o "$SOPS_AGE_KEY_FILE"
first=$(age-keygen -y "$SOPS_AGE_KEY_FILE")
dest=gitops/apps/demo-web/overlays/staging/demo-secret.yaml
mkdir -p "$(dirname "$dest")"
~~~

The demonstration uses two synthetic age recipients. Confirm the expected public recipient list after each policy change and before staging the file. A failure message alone cannot distinguish a removed recipient from a damaged file or an unavailable key. Pair each denial with the successful reads in section 12.

Only the public recipient belongs in the policy. Keep private identities outside Git. On Windows use an isolated environment and restrictive NTFS ACLs. The shell examples require Bash.

## 7. SOPS configuration

Create the policy at the repository root. SOPS matches the path relative to the configuration file directory. The filename override in section 8 supplies the intended path for standard input. Protect changes to recipients and path rules with independent review.

~~~bash
policy62() {
  printf '%s\n' 'creation_rules:' \
    '  - path_regex: ^gitops/apps/demo-web/overlays/staging/demo-secret\.yaml$' \
    '    encrypted_regex: ^(data|stringData)$' \
    "    age: $1" > .sops.yaml
}
policy62 "$first"
~~~

Metadata remains visible. Keep sensitive values out of names, labels, annotations and filenames. An encryption marker alone cannot prove all sensitive fields are covered.

## 8. Create and encrypt a synthetic Kubernetes Secret

Generate a random lab value in memory. Store the synthetic source only in the private scratch directory. The Secret uses base64 data for compatibility with both tools. Base64 itself offers no confidentiality.

~~~bash
python3 - "$lab/input.yaml" <<'PY'
import base64, secrets, sys, yaml
from pathlib import Path
obj = {"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
       "metadata": {"name": "demo-db-credentials", "namespace": "sops62"},
       "data": {"password": base64.b64encode(secrets.token_bytes(24)).decode()}}
with Path(sys.argv[1]).open("x") as stream:
    yaml.safe_dump(obj, stream)
PY
sops encrypt --filename-override "$dest" < "$lab/input.yaml" > "$lab/candidate.yaml"
sops filestatus "$lab/candidate.yaml" | jq -se 'length == 1 and .[0].encrypted == true' >/dev/null
python3 - "$lab/input.yaml" "$lab/candidate.yaml" "$first" <<'PY'
import sys, yaml
from pathlib import Path
plain, encrypted = (Path(p).read_text() for p in sys.argv[1:3])
original, result = map(yaml.safe_load, (plain, encrypted))
recipients = [entry["recipient"] for entry in result["sops"]["age"]]
if (recipients != [sys.argv[3]] or
        original["data"]["password"] in encrypted or
        not result["data"]["password"].startswith("ENC[") or
        result["metadata"] != original["metadata"]):
    raise SystemExit("unexpected encryption coverage")
PY
verify62() {
  SOPS_AGE_KEY_FILE="$1" sops decrypt "$2" |
    python3 -c 'import sys,yaml
with open(sys.argv[1]) as f:
    expected = yaml.safe_load(f)
raise SystemExit(0 if yaml.safe_load(sys.stdin) == expected else 1)' "$lab/input.yaml"
}
verify62 "$lab/first.key" "$lab/candidate.yaml"
mv "$lab/candidate.yaml" "$dest"
cp "$dest" "$lab/historical.yaml"
git add -- .sops.yaml "$dest"
git diff --cached --name-only
~~~

Only the policy and encrypted file should be staged. Run the approved local scanner before a synthetic commit. Never stage the private directory. The initial check requires the expected age recipient. Review every configured key provider and recipient after changes. The helper compares complete objects silently and expects the original synthetic value.

## 9. Editing and inspecting encrypted manifests

For a separate editing exercise use `sops edit "$dest"` on a disposable copy in an isolated editor with swap, recovery files, cloud sync and telemetry disabled. The editor receives plaintext. Keep the original unchanged for section 12. Repeat coverage checks against the new expected fixture after edits. Use path-only Git output until validation passes. Avoid decrypted output in terminals, diffs and artifacts.

## 10. SOPS with cloud KMS

SOPS supports cloud KMS backends such as AWS KMS, Azure Key Vault and Google Cloud KMS. Use workload identity or short-lived federated credentials instead of static cloud keys.

AWS example for a decrypt-only renderer. Replace the key ARN and confirm the key policy and effective grants.

~~~json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["kms:Decrypt"],
      "Resource": "arn:aws:kms:us-east-1:111122223333:key/REPLACE-WITH-KEY-ID"
    }
  ]
}
~~~

Separate encryption/editor privileges from runtime decryption where feasible. The runtime decryption role may only need kms:Decrypt; exact permissions depend on SOPS operations and KMS key policy. Apply encryption context and resource restrictions where supported.

Cloud KMS key rotation of backing key material is different from changing the SOPS recipient/key ARN. Plan both separately.

## 11. Key lifecycle states

~~~text
Proposed -> Active -> Rotating -> Retired -> Disabled -> Destroyed
                  |          |
                  +---- backup/restore verification
~~~

For each key maintain an owner, environment, allowed decryptors, activation date, retirement date, backup/escrow policy, audit trail and destruction approval.

**Critical rule:** do not destroy an old decryption key until all required historical Git revisions, backups and disaster-recovery artifacts have been re-encrypted or have a tested recovery path.

## 12. Re-encrypt SOPS files after recipient changes

This planned rotation first adds an approved second recipient, then removes the first and rotates the file data key. Use the noninteractive confirmation flag only inside this isolated fixture with the exact reviewed recipients. In a real migration, pause after adding the recipient to verify the new renderer before removing the previous one.

~~~bash
age-keygen -o "$lab/second.key"
second=$(age-keygen -y "$lab/second.key")
expect_denial62() {
  if SOPS_AGE_KEY_FILE="$1" sops decrypt "$2" >/dev/null 2>"$lab/denial.log"; then
    echo "Unexpected decryption success" >&2
    return 1
  fi
  grep -q 'Failed to get the data key' "$lab/denial.log"
}
expect_denial62 "$lab/second.key" "$dest"
policy62 "$first,$second"
sops updatekeys --yes "$dest"
verify62 "$lab/first.key" "$dest"
verify62 "$lab/second.key" "$dest"
export SOPS_AGE_KEY_FILE="$lab/second.key"
policy62 "$second"
sops updatekeys --yes "$dest"
sops rotate --in-place "$dest"
verify62 "$lab/second.key" "$dest"
expect_denial62 "$lab/first.key" "$dest"
verify62 "$lab/first.key" "$lab/historical.yaml"
git add -- .sops.yaml "$dest"
~~~

The denial helper checks the pinned CLI’s error category. Investigate unexpected failures privately. Pair each denial with an authorized positive control. updatekeys changes the recipient envelopes. rotate generates a new data key and re-encrypts the current file. Neither changes prior Git objects. If a private key was exposed, revoke affected application credentials and follow incident procedures. Never distribute replacement values under a compromised key.

## 13. Sealed Secrets architecture

~~~text
kubeseal client -> controller public certificate
          |
          v
SealedSecret YAML in Git
          |
          v
Sealed Secrets controller with private key
          |
          v
Kubernetes Secret in target namespace
          |
          v
Application
~~~

The controller private key is a high-value asset. A new controller installed in a replacement cluster cannot automatically decrypt existing SealedSecrets unless the original private key is restored or resources are resealed for the new key.

## 14. Install and verify Sealed Secrets

For live staging install a pinned controller through approved bootstrap. Confirm its Service name and namespace from trusted inventory. Compare the certificate fingerprint with a current value received independently from the platform team. Stop on mismatch or expiry. Continue in the section 6 lab session.

~~~bash
read -r -p "Verified disposable context: " ctx
[[ -n "$ctx" && "$ctx" == "$(kubectl config current-context)" ]] || exit 1
kubectl --context "$ctx" get namespace sealed62
kubectl --context "$ctx" get crd sealedsecrets.bitnami.com
kubectl --context "$ctx" -n kube-system get service sealed-secrets
kubeseal --context "$ctx" --fetch-cert --controller-name sealed-secrets \
  --controller-namespace kube-system > "$lab/public.pem"
openssl x509 -in "$lab/public.pem" -noout -checkend 0
openssl x509 -in "$lab/public.pem" -noout -fingerprint -sha256
~~~

For an **offline-only** alternative skip the live block and create a disposable test certificate in a fresh lab. Never send these fixtures to a cluster. This private key is unencrypted and must stay inside the protected ephemeral lab.

~~~bash
openssl req -x509 -newkey rsa:4096 -nodes -days 1 -subj /CN=offline-lab \
  -keyout "$lab/offline.key" -out "$lab/public.pem"
~~~

## 15. Seal a synthetic Secret safely

Use a different target namespace from the SOPS exercise. Do not let two reconcilers manage one Secret. This block works with either certificate above.

~~~bash
python3 - "$lab/input.yaml" "$lab/seal-input.yaml" <<'PY'
import sys, yaml
from pathlib import Path
obj = yaml.safe_load(Path(sys.argv[1]).read_text())
obj["metadata"]["namespace"] = "sealed62"
with Path(sys.argv[2]).open("x") as stream:
    yaml.safe_dump(obj, stream)
PY
kubeseal --format yaml --cert "$lab/public.pem" --scope strict \
  < "$lab/seal-input.yaml" > "$lab/sealed.yaml"
~~~

Strict scope binds the encrypted values to the target name and namespace. Wider scopes reduce that protection. Only promote independently reviewed live-controller output into the correct GitOps directory after checking its scope, metadata and encrypted fields. Never copy the input or private key.

For the offline exercise only, test authorized recovery without displaying values. This does not verify controller reconciliation.

~~~bash
kubeseal --recovery-unseal --recovery-private-key "$lab/offline.key" \
  --format yaml < "$lab/sealed.yaml" |
  python3 -c 'import sys,yaml
with open(sys.argv[1]) as f:
    expected = yaml.safe_load(f)
actual = yaml.safe_load(sys.stdin)
ok = all(actual["metadata"][k] == expected["metadata"][k] for k in ("name","namespace"))
raise SystemExit(0 if ok and actual["data"] == expected["data"] else 1)' "$lab/seal-input.yaml"
~~~

Keep plaintext and private material only for the isolated exercise. Dispose of the entire lab using approved procedures afterward. Ordinary file deletion cannot guarantee forensic erasure.

## 16. SealedSecret manifest shape

~~~yaml
apiVersion: bitnami.com/v1alpha1
kind: SealedSecret
metadata:
  name: demo-db-credentials
  namespace: sealed62
spec:
  encryptedData:
    password: REPLACE_WITH_REAL_KUBESEAL_CIPHERTEXT
  template:
    metadata:
      name: demo-db-credentials
      namespace: sealed62
    type: Opaque
~~~

This is a **schema illustration** and will not decrypt with placeholder ciphertext. Generate the real resource with kubeseal and verify it using the installed CRD.

## 17. Sealed Secrets controller key rotation

Sealed Secrets may renew sealing certificates while retaining old private keys to decrypt historical ciphertext. Rotation of the sealing certificate is **not the same** as eliminating compromised historical private keys.

A safe rotation plan:

1. Back up controller private keys using approved encrypted, access-controlled procedures.
2. Validate restoration in an isolated recovery cluster.
3. Obtain the new authenticated public certificate.
4. Reseal current manifests using the new certificate and commit changes.
5. Confirm all target namespaces reconcile successfully.
6. Preserve historical-key recovery for required Git revisions.
7. Retire superseded keys under an approved retention and recovery plan. Refresh the encrypted backup whenever a new sealing key becomes active.

On compromise, contain access and revoke exposed credentials immediately. Establish a trusted replacement sealing key before sealing any replacement credentials. Treat historical ciphertext protected by the stolen key as potentially exposed.

## 18. Argo CD integration patterns

### Sealed Secrets

Argo CD can reconcile SealedSecret custom resources after the controller and CRD exist. The Sealed Secrets controller materializes the Kubernetes Secret.

### SOPS

Argo CD does **not** natively decrypt arbitrary SOPS manifests by default. Use an approved, pinned integration such as a carefully hardened Config Management Plugin or a supported rendering/decryption workflow. Do not embed age private keys in Git or broad-access Argo CD configuration.

### External Secrets

Argo CD reconciles SecretStore/ExternalSecret references. ESO obtains the secret from its provider and creates the Kubernetes Secret.

**Important:** sync order is not the same as readiness. Applications may start before a Secret is available; use health checks, dependency readiness and safe startup behavior.

## 19. Decryption boundary and Argo CD hardening

If using a Config Management Plugin:

- Restrict which repositories and Applications can invoke the plugin.
- Mount decryption identity only into the dedicated, isolated renderer.
- Use least-privilege KMS identity or tightly protected age key material.
- Avoid printing decrypted manifests in logs or errors.
- Keep temporary plaintext in an appropriate protected ephemeral filesystem.
- Pin plugin versions and validate supply-chain provenance.
- Treat generated Secret manifests in Argo CD Redis and the repo-server API as plaintext exposure paths. Restrict network and administrative access and isolate trust domains. Prefer destination-cluster delivery where feasible.
- Rotate renderer credentials and audit every decrypt path.

An untrusted repository that can trigger privileged decryption or execute arbitrary plugin commands can become a serious cross-tenant secret exposure path.

## 20. GitLab CI/CD secret-scanning and policy checks

Example CI skeleton:

Run these checks in merge request pipelines as well as branch, tag and scheduled pipelines. Skip the duplicate branch push pipeline when an MR is already open. Use isolated runners without deployment credentials and verify the job list in GitLab CI Lint.

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH && $CI_OPEN_MERGE_REQUESTS'
      when: never
    - when: always
stages: [validate, scan]

validate_encrypted_manifests:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/sops-tools:PINNED_VERSION
  script:
    - ./ci/check-encrypted-files.sh
    - ./ci/validate-gitops-manifests.sh

secret_scan:
  rules:
    - when: always
  stage: scan
  image: registry.example.internal/ci/secret-scanner:PINNED_VERSION
  script:
    - ./ci/scan-secrets.sh
~~~

These scripts/images are organization-provided interfaces, not built-in commands. A scanner can miss secrets and produce false positives. Combine scanning with code review, branch protection and a policy prohibiting plaintext Secret data. Never pass decrypted values into CI artifacts, dotenv reports or verbose logs.

## 21. Backup and disaster-recovery design

| Asset | Backup requirement | Recovery test |
| --- | --- | --- |
| SOPS age private identity | Encrypted, access-controlled escrow | Decrypt synthetic historical file |
| KMS key and policy | Provider lifecycle and DR design | Authorized decrypt in recovery region/account |
| Sealed Secrets private keys | Encrypted controller-key backup | Restore and unseal historical resource |
| GitOps repository | Protected version history | Reconcile approved revision |
| Kubernetes etcd | Encrypted backup and restore | Restore target Secret/RBAC |
| Application credentials | Provider backup/version policy | Rotate/revoke safely after restore |

A Git backup containing encrypted files alone is insufficient if all corresponding decryption keys are lost.

## 22. Lab A — SOPS age encryption

1. Generate a staging-only age identity.
2. Configure .sops.yaml with a real public recipient.
3. Create a synthetic Secret outside Git.
4. Encrypt into the target GitOps path.
5. Verify encryption metadata and absence of visible plaintext.
6. Commit only the encrypted manifest.

**Pass:** authorized editor can decrypt; Git history contains no plaintext.

## 23. Lab B — Wrong key and denied decryption

1. Encrypt with a known staging recipient.
2. Attempt decryption with a different lab identity.
3. Confirm decryption fails.
4. Restore the approved identity and verify authorized access.
5. Record only status, not secret values.

**Pass:** access controls deny unauthorized decryptors.

## 24. Lab C — SOPS recipient rotation

1. Add a second approved staging recipient.
2. Run sops updatekeys on a synthetic file.
3. Verify new recipient can decrypt.
4. Assess whether old recipient remains authorized.
5. Perform full rotation where required by policy.
6. Preserve historical recovery before retiring old identity.

**Pass:** new identity works, and retirement is supported by tested recovery evidence.

## 25. Lab D — Sealed Secrets strict scope

1. Verify controller certificate authenticity.
2. Seal a synthetic Secret using strict scope.
3. Apply it to the intended namespace.
4. Confirm the materialized Secret exists without printing data.
5. Try changing name/namespace in a disposable copy.
6. Confirm decryption does not succeed with the altered strict-scope identity.

**Pass:** strict scope prevents unintended relocation.

## 26. Lab E — Controller key backup and restore

1. Back up staging controller key material through an approved encrypted process.
2. Build an isolated recovery cluster with a compatible controller.
3. Restore the original controller key using the documented supported method.
4. Reconcile a previously sealed synthetic resource.
5. Verify the target Secret materializes.
6. Destroy recovery environment and record evidence.

**Pass:** disaster recovery succeeds without exporting private keys into logs or Git.

## 27. Lab F — Compromised Sealed Secrets key tabletop

1. Simulate disclosure of the staging controller private key.
2. Identify SealedSecrets encrypted under that key.
3. Contain access, revoke exposed credentials and establish a trusted replacement controller key.
4. Issue replacement application credentials and seal them only to the new authenticated certificate.
5. Validate recovery and historical-data retention obligations.
6. Revoke old access and document the incident.

**Pass:** underlying credentials are rotated; certificate rotation alone is not accepted as remediation.

## 28. Lab G — Argo CD integration and sync ordering

1. Deploy the approved decryption integration or Sealed Secrets controller.
2. Reconcile a staging Application containing encrypted secret resources.
3. Verify the materialized Secret is ready before application readiness.
4. Simulate a missing decryption identity or controller outage.
5. Confirm deployment fails safely and does not leak plaintext.
6. Restore the dependency and verify convergence.

**Pass:** GitOps delivery works without broad plaintext exposure.

## 29. Lab H — GitLab leakage prevention

1. Use a documented synthetic scanner fixture in a disposable local repository with no remote.
2. Explicitly scan that file or a disposable staged snapshot. Verify the scanner considers it in scope. A remote CI job cannot see local untracked files.
3. Confirm plaintext Secret manifests are rejected.
4. Separately test the CI wrapper with an approved in-job fixture and confirm logs and artifacts exclude the value.
5. Remove the test file and ensure it was never committed.

**Pass:** prevention and detection controls both operate.

## 30. Lab I — KMS permission denial and recovery

1. Encrypt a synthetic file with a staging cloud KMS key.
2. Confirm an authorized short-lived identity can decrypt.
3. Use a separate staging test identity with no decrypt permission. Exclude alternative recipients and cached credentials.
4. Confirm access fails and audit events are recorded.
5. Return to the authorized least-privilege test identity.
6. Verify recovery without granting broad wildcard permissions.

**Pass:** KMS IAM enforcement and audit are demonstrated.

## 31. Lab J — Full recovery acceptance

1. Select a historical encrypted staging revision.
2. Restore GitOps files and required keys in an isolated environment.
3. Decrypt/reconcile the resource using authorized identities.
4. Verify the application consumes the recovered synthetic secret.
5. Rotate the synthetic credential after recovery.
6. Record recovery time and key provenance.

**Pass:** the historical revision is recoverable within the defined RTO, and no private keys are exposed.

## 32. Troubleshooting — fourteen scenarios

| # | Symptom | Likely cause | Response |
| --- | --- | --- | --- |
| 1 | SOPS cannot decrypt | Wrong/missing age identity | Verify recipient and key custody |
| 2 | KMS AccessDenied | IAM/key policy mismatch | Restore scoped decrypt grant |
| 3 | SOPS file partially plaintext | Incorrect encrypted_regex | Repair policy and rotate exposed values |
| 4 | SOPS updatekeys ineffective | Wrong config path/recipient | Verify policy and SOPS version |
| 5 | Argo CD shows encrypted YAML as Secret | No SOPS rendering integration | Configure supported decryption boundary |
| 6 | SealedSecret not unsealed | Wrong controller certificate/key | Verify controller identity and logs |
| 7 | Strict-scope ciphertext fails | Namespace/name changed | Reseal for intended scope |
| 8 | New cluster cannot decrypt | Controller private key missing | Restore tested encrypted backup |
| 9 | Rotation breaks old revisions | Old keys retired too soon | Restore escrow or re-encrypt history |
| 10 | Secret leaks in CI logs | Verbose decrypt/debug | Revoke, redact and fix pipeline |
| 11 | Repo-server cross-tenant exposure | Overly privileged plugin | Isolate renderer and identities |
| 12 | App starts without Secret | Readiness/sync ordering | Gate startup and retry safely |
| 13 | Sealed Secrets cert rotated, exposure persists | Old private key compromised | Rotate application credentials |
| 14 | Backup exists but recovery fails | Untested key restore | Execute recovery drill and repair |

## 33. Production runbook — SOPS key rotation

1. Identify affected files, environments, decryptors and historical retention requirements.
2. Create approved replacement identity or KMS key.
3. Update recipient policy through a protected GitOps MR.
4. Rewrap or rotate encrypted files with the supported SOPS workflow.
5. Validate authorized decrypt in staging and production rendering environments.
6. Confirm no plaintext enters logs, diffs or artifacts.
7. Test historical revision recovery.
8. Retire old access only after independent security approval.

## 34. Production runbook — Sealed Secrets controller recovery

1. Declare incident and stop unsafe reconciliation changes.
2. Inspect controller health and determine whether key material is missing.
3. Retrieve the approved encrypted controller-key backup.
4. Restore keys using the supported controller procedure.
5. Reconcile a non-production synthetic SealedSecret first.
6. Verify affected applications recover without exposing values.
7. Review blast radius, key rotation and historical recovery.
8. Preserve redacted evidence.

## 35. Production runbook — secret exposure

1. Treat plaintext disclosure or private-key compromise as a security incident.
2. Revoke exposed credentials immediately. Replace compromised sealing or recipient keys before encrypting new credential values.
3. Contain access to Git history, CI logs, artifacts and decryption identities.
4. Audit access to provider secrets, workloads and decrypted values.
5. Re-encrypt/reseal current resources with approved keys.
6. Validate recovery and safe credential consumption.
7. Complete security review and preventive controls.

Deleting a Git commit or rotating a public sealing certificate alone does not undo exposure.

## 36. Evidence template

~~~text
Change / incident ID:
Environment and namespace:
Encryption approach and tool version:
GitOps repository revision:
SOPS recipients or KMS key reference:
Sealed Secrets controller identity:
Key owner and rotation approval:
Affected encrypted file paths:
Historical recovery requirements:
Decryption authorization test:
Unauthorized access denial test:
Controller key backup location (reference only):
Restore test result and duration:
Credential revocation/rotation evidence:
Argo CD sync and application health:
Security reviewer and archive reference:
~~~

Never include private keys, plaintext secret values or decrypted manifests in evidence.

## 37. Acceptance checklist

- [ ] Encryption pattern selected with a documented threat model.
- [ ] SOPS age or KMS encryption validated.
- [ ] Plaintext never committed to Git or CI artifacts.
- [ ] Decryption identities have least privilege.
- [ ] Sealed Secrets scope and controller identity verified.
- [ ] Argo CD rendering/decryption boundary is hardened.
- [ ] Key rotation preserves required historical recovery.
- [ ] Controller private-key backup and restore are tested.
- [ ] Compromised keys trigger underlying credential rotation.
- [ ] Kubernetes Secret RBAC and etcd encryption are reviewed.
- [ ] Missing keys and provider outages fail safely.
- [ ] Ten labs have evidence and owners.
- [ ] Production runbooks and security approvals are complete.

## 38. Knowledge check

1. Why does encryption in Git not protect Kubernetes Secret values after decryption?
2. How does SOPS differ from Sealed Secrets and ESO?
3. Why is a public age recipient safe to store in Git but the private identity is not?
4. What does SOPS updatekeys change, and when is full rotation needed?
5. Why must historical Git revisions be considered before key retirement?
6. Why does a replacement Sealed Secrets controller need the old private key?
7. What does strict Sealed Secrets scope protect?
8. Why is Argo CD repo-server decryption a security boundary?
9. Why does rotating a Sealed Secrets certificate not remediate a stolen private key?
10. What must be verified before declaring key-disaster recovery complete?

### Answer key

1. Authorized consumers and renderers still handle plaintext.
2. SOPS encrypts files, Sealed Secrets uses a cluster controller and ESO synchronizes from a provider.
3. The public recipient enables encryption. Its integrity matters because it determines who can decrypt.
4. updatekeys changes recipients. Rotate the data key when retiring access or responding to possible data-key exposure.
5. Historical ciphertext still requires a matching recovery identity.
6. A fresh controller lacks the private keys for earlier ciphertext unless they are restored.
7. Strict scope binds the target name and namespace.
8. Generated manifests can reach caches and privileged APIs.
9. A stolen key can still open historical ciphertext. Revoke exposed application credentials.
10. Verify historical recovery, application function, safe credential replacement and measured recovery time.

## 39. References

- [jq input streams and exit status](https://jqlang.org/manual/)

- [GitLab job rules](https://docs.gitlab.com/ci/jobs/job_rules/)

- [SOPS configuration directory handling](https://github.com/getsops/sops/blob/v3.10.2/config/config.go)
- [Argo CD secret management](https://argo-cd.readthedocs.io/en/stable/operator-manual/secret-management/)

- [SOPS Project](https://github.com/getsops/sops)
- [age Encryption](https://age-encryption.org/)
- [Sealed Secrets Project](https://github.com/bitnami/sealed-secrets)
- [External Secrets Operator](https://external-secrets.io/latest/)
- [Argo CD Config Management Plugins](https://argo-cd.readthedocs.io/en/stable/operator-manual/config-management-plugins/)
- [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
- [Kubernetes Encryption at Rest](https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/)
- [AWS KMS Key Rotation](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html)

---

[← Previous · 061](061-gitops-secrets-management-external-secrets-workload-identity-fundamentals.md) · [GitOps index](../README.md) · [Next · 063 →](063-kubernetes-admission-policies-opa-gatekeeper-kyverno-gitops-security.md)
