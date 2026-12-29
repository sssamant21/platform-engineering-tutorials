# Chapter 049 — Certificate Management and Rotation

**Track:** Kubernetes Administration · **Part 10 — Node Operations and Troubleshooting**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapter 048, kubectl, PowerShell 7.3+, Python 3.11+ and authorized read access to a staging cluster.

## 1. Production scenario

A webhook operator reports a successful renewal. Existing Pods are still serving, yet a ReplicaSet cannot create replacements because the API server reports an unknown certificate authority. Separately, a worker's kubelet client certificate is approaching expiry. Which incident can block new Pods, and which can interrupt node heartbeats?

By the end of this chapter you should be able to identify the TLS client and server, verify the name and certificate chain the client expects, distinguish renewal from a trust change, assess certificate signing requests (CSRs) and plan a staged recovery. The seven labs collect evidence and rehearse decisions. They make no changes to certificates, approval state or cluster policy.

## 2. PKI and trust boundaries

Start with the direction of the connection. A certificate presented by the API server to kubectl is different from the client credential a kubelet presents to the API server. Even when the same certificate authority (CA) issues both, they serve different purposes.

| Connection | Certificate checked | Trust and ownership to confirm |
|---|---|---|
| kubectl to API server | API serving certificate | Client CA bundle and expected DNS name or IP. Platform or provider owns the endpoint. |
| Kubelet to API server | Kubelet client certificate | API server client CA, node identity and authorized signer. |
| API server to kubelet | Kubelet serving certificate | API server's kubelet trust configuration and selected node address. |
| API server to webhook | Webhook serving certificate | Webhook configuration, issuer and serving process. |
| API server to etcd and etcd peer connections | Server, client and peer certificates as applicable | Control-plane and etcd operators must preserve mutual trust and quorum. |
| Client to ingress or gateway | Certificate served at the TLS termination point | Listener owner, DNS names, intermediates and client trust roots. |
| Mesh workloads | Peer identities for mutual TLS | Mesh issuer, workload identity and trust distribution. |

A **leaf** certificate identifies an endpoint or client. A new leaf under an already trusted chain often needs only issuance, installation and reload. A **CA rotation** can require every relying party to receive new trust before the issuer switches. A changed intermediate does not necessarily require replacing the root. ServiceAccount bearer tokens and cloud federation have separate lifecycles.

## 3. Lab safety and setup

Use an approved kubeconfig and keep it unchanged during the session. Do not display raw kubeconfigs, private keys, Secret bodies or authorization headers. Public certificate metadata can reveal internal names. Keep evidence in an approved location.

```powershell
kubectl config get-contexts
$ctx = (Read-Host 'Exact approved staging context').Trim()
if (!$ctx) { throw 'Context required' }
function Invoke-Ch049Kubectl {
    & kubectl --context $ctx --request-timeout=30s @args
    if ($LASTEXITCODE -ne 0) { throw 'Record the API error. The check remains unverified.' }
}
python --version
```

Run the local configuration checks first. Run API queries only after confirming the endpoint. If access is denied, record the missing evidence and continue with independent checks. Do not grant yourself additional permissions to finish the lab.

## 4. Lab 1 — Determine the expected API identity

```powershell
function Get-Ch049Setting($field) {
    Invoke-Ch049Kubectl config view --minify -o "jsonpath={.clusters[0].cluster.$field}"
}
$server = Get-Ch049Setting 'server'
$uri = [uri]$server
if (!$uri.IsAbsoluteUri -or $uri.Scheme -ne 'https' -or $uri.UserInfo -or
    !$uri.Host -or $uri.Port -lt 1 -or $uri.Query -or $uri.Fragment) { throw 'Review endpoint' }
$connectHost = $uri.DnsSafeHost
$tlsName = Get-Ch049Setting 'tls-server-name'
if (!$tlsName) { $tlsName = $connectHost }
$embedded = [bool](Get-Ch049Setting 'certificate-authority-data')
$caFile = Get-Ch049Setting 'certificate-authority'
$useProxy = [bool](Get-Ch049Setting 'proxy-url')
if ((Get-Ch049Setting 'insecure-skip-tls-verify') -eq 'true') { throw 'Repair insecure client configuration' }
[pscustomobject]@{
    Address = $connectHost
    Port = $uri.Port
    ExpectedName = $tlsName
    EmbeddedCA = $embedded
    FileCA = [bool]$caFile
    ExplicitProxy = $useProxy
}
```

Compare the address and expected name with the approved cluster record. A TLS name override can differ from the connection address. Embedded CA data takes precedence over a configured file. Redacted output can indicate presence but does not validate contents. If neither is configured, investigate the client's system trust store.

```powershell
Invoke-Ch049Kubectl version
Invoke-Ch049Kubectl auth can-i list certificatesigningrequests.certificates.k8s.io
```

A working API operation is useful evidence for this client and route. An authorization refusal after a successful handshake is a separate failure. If the API is down, use the approved endpoint verification path in Lab 2 and the platform's recovery channel.

## 5. Lab 2 — Verify the serving certificate

Save `check_tls.py` locally. This direct TLS probe sends no Kubernetes credentials or application request. It verifies the certificate against a trusted CA source, checks validity and requires a matching subject alternative name (SAN). It uses the configured TLS name for verification even if the connection goes to a different address.

```python
import argparse
import hashlib
import socket
import ssl
from datetime import datetime, timezone


def verify(address, port, name, ca_file=None):
    for field in (address, name):
        if not field or any(ch.isspace() or ch in "/?#@[]" or ord(ch) < 32 for ch in field):
            raise ValueError("Use a bare host or unbracketed IP, without a URL or credentials")
        if ":" in field:
            from ipaddress import IPv6Address
            IPv6Address(field)
    if not 1 <= port <= 65535:
        raise ValueError("Expected an address, a TLS identity and a port from 1 to 65535")
    if ca_file is not None and not ca_file.strip():
        raise ValueError("An explicit CA path cannot be blank")
    context = ssl.create_default_context(cafile=ca_file)
    context.hostname_checks_common_name = False
    with socket.create_connection((address, port), timeout=8) as sock:
        with context.wrap_socket(sock, server_hostname=name) as tls:
            cert = tls.getpeercert()
            der = tls.getpeercert(binary_form=True)
            expiry = datetime.fromtimestamp(
                ssl.cert_time_to_seconds(cert["notAfter"]), timezone.utc
            )
            print("Verified name", name)
            print("Subject", cert["subject"])
            print("Issuer", cert["issuer"])
            print("SANs", cert.get("subjectAltName", ()))
            print("Valid from", cert["notBefore"])
            print("Expires UTC", expiry.isoformat())
            print("Hours remaining", int((expiry - datetime.now(timezone.utc)).total_seconds() // 3600))
            print("Leaf SHA-256", hashlib.sha256(der).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("address")
    parser.add_argument("port", type=int)
    parser.add_argument("name")
    parser.add_argument("--ca-file", help="Approved public CA bundle in PEM format")
    args = parser.parse_args()
    try:
        verify(args.address, args.port, args.name, args.ca_file)
    except ssl.SSLCertVerificationError as error:
        raise SystemExit(f"Certificate verification failed: {error.verify_message}")
    except (OSError, ValueError) as error:
        raise SystemExit(f"TLS probe failed: {error}")
```

Use this only from an authorized network path. This socket client does not use kubectl proxy settings, environment proxies or client certificates. If the endpoint requires a proxy or mutual TLS, follow the approved client-specific diagnostic procedure. Never change the expected name just to obtain a passing result.

```powershell
if ($useProxy) { throw 'Use the approved proxy-aware diagnostic path' }
$trustArgs = @()
if ($embedded -or $caFile) {
    $pem = (Read-Host 'Path to the approved public CA bundle in PEM format').Trim()
    if (!$pem -or !(Test-Path -LiteralPath $pem -PathType Leaf)) { throw 'Public CA bundle required' }
    $trustArgs = @('--ca-file', $pem)
}
python .\check_tls.py $connectHost $uri.Port $tlsName @trustArgs
if ($LASTEXITCODE -ne 0) { throw 'Do not proceed as if TLS was verified' }
```

Obtain the public bundle independently from the platform owner or approved trust distribution channel. Do not trust a certificate merely because the endpoint presented it. Without a CA file Python uses its default trust sources, which may differ from kubectl. A successful result covers the observed endpoint and trust path at this time. It does not establish client authorization, revocation status, every backend's certificate or the expiry of each intermediate.

## 6. Lab 3 — Follow a kubelet CSR from request to use

```powershell
$requests = Invoke-Ch049Kubectl get csr -o json | ConvertFrom-Json
foreach ($csr in $requests.items) {
    [pscustomobject]@{
        Name = $csr.metadata.name
        Created = $csr.metadata.creationTimestamp
        Signer = $csr.spec.signerName
        Requester = $csr.spec.username
        Usages = $csr.spec.usages -join ','
        Conditions = $csr.status.conditions.type -join ','
        Issued = [bool]$csr.status.certificate
    }
}
Invoke-Ch049Kubectl get nodes -o wide
```

The requester is the authenticated submitter. It may be a bootstrap identity and need not equal the subject requested inside the CSR. Before any approval, the authorized reviewer must independently verify node ownership, requested subject, SANs, usages and signer policy. This lab contains no approval commands.

| Evidence | Next action |
|---|---|
| No retained CSR | Inspect rotation configuration, node logs, retained audit records and actual certificate lifetime. Old requests may have been garbage-collected. |
| Pending | Check the approver, requesting principal and signer requirements. |
| Approved without an issued certificate | Investigate the signer, its CA availability and any Failed condition. |
| Denied or Failed | Read the reason. Resolve the identity or issuance issue through the owner. |
| Issued | Verify installation and use by the kubelet, authentication errors, node Lease progress and Ready state. |

The built-in kubelet client signer `kubernetes.io/kube-apiserver-client-kubelet` can participate in automatic approval for eligible requests. The built-in controller manager does not automatically approve `kubernetes.io/kubelet-serving` requests. A separate approver may exist. Check the actual cluster configuration.

## 7. Lab 4 — Audit admission webhook trust

```powershell
foreach ($kind in @('validatingwebhookconfigurations','mutatingwebhookconfigurations')) {
    $configs = Invoke-Ch049Kubectl get $kind -o json | ConvertFrom-Json
    foreach ($config in $configs.items) {
        foreach ($hook in $config.webhooks) {
            $client = $hook.clientConfig
            $svc = $client.service
            $expected = if ($svc) { "$($svc.name).$($svc.namespace).svc" } else { ([uri]$client.url).DnsSafeHost }
            [pscustomobject]@{
                Kind = $kind
                Configuration = $config.metadata.name
                Webhook = $hook.name
                ExpectedTLSName = $expected
                ServiceNamespace = $svc.namespace
                ServiceName = $svc.name
                CustomCA = [bool]$client.caBundle
                FailurePolicy = $hook.failurePolicy
                TimeoutSeconds = $hook.timeoutSeconds
            }
        }
    }
}
```

For a Service reference, verify the exact service.namespace.svc name, even when testing a backend address. For a URL reference use its host. A missing caBundle means the API server uses its system trust roots. A present bundle can still be stale. Check who reconciles it before proposing a repair.

For a Service-backed webhook, choose the matching row above.

```powershell
$ns = (Read-Host 'Webhook Service namespace').Trim()
$service = (Read-Host 'Webhook Service name').Trim()
if ($ns -cnotmatch '^[a-z0-9][a-z0-9-]*$' -or $service -cnotmatch '^[a-z0-9][a-z0-9-]*$') {
    throw 'Review Service reference'
}
Invoke-Ch049Kubectl -n $ns get service $service -o wide
Invoke-Ch049Kubectl -n $ns get endpointslices -l "kubernetes.io/service-name=$service" -o wide
```

Map the Service port to the actual backend port and inspect endpoint readiness. Have the operator compare each replica's served chain with the effective trust bundle using the expected Service name. The Lab 2 probe is suitable only where the network path and client requirements allow it. A successful workstation handshake cannot establish the API server's network reachability or trust configuration.

## 8. Lab 5 — Inventory application TLS without reading Secrets

Start from a known workload namespace. Query references rather than listing Secret objects. Kubernetes Secret list access can return credentials even when the default table hides them.

```powershell
$appNs = (Read-Host 'Approved application namespace').Trim()
if ($appNs -cnotmatch '^[a-z0-9][a-z0-9-]*$') { throw 'Review namespace' }
$ingresses = Invoke-Ch049Kubectl -n $appNs get ingresses.networking.k8s.io -o json | ConvertFrom-Json
foreach ($ingress in $ingresses.items) {
    foreach ($entry in $ingress.spec.tls) {
        [pscustomobject]@{
            Ingress = $ingress.metadata.name
            Hosts = $entry.hosts -join ','
            SecretReference = $entry.secretName
        }
    }
}
Invoke-Ch049Kubectl api-resources --api-group=cert-manager.io
Invoke-Ch049Kubectl api-resources --api-group=gateway.networking.k8s.io
```

Run each optional query only if the API is installed and accessible.

```powershell
Invoke-Ch049Kubectl -n $appNs get certificates.cert-manager.io -o 'custom-columns=NAME:.metadata.name,ISSUER:.spec.issuerRef.name,SECRET:.spec.secretName,EXPIRY:.status.notAfter,RENEWAL:.status.renewalTime'
Invoke-Ch049Kubectl -n $appNs get gateways.gateway.networking.k8s.io -o 'custom-columns=GATEWAY:.metadata.name,LISTENERS:.spec.listeners[*].name,REFS:.spec.listeners[*].tls.certificateRefs[*].name'
```

Treat flattened Gateway columns as discovery hints. Inspect each listener's TLS mode and full reference, including namespace, group and kind. A passthrough listener may terminate TLS at the backend. Include external load balancers, managed certificates, default controller certificates and mesh identities that these queries miss.

For each endpoint, record the serving component, expected names, issuer, renewal owner, source reference, reload mechanism, last verified handshake and recovery procedure. An issuer reporting Ready does not prove all serving replicas have reloaded.

## 9. Lab 6 — Design actionable expiry alerts

| Severity | Illustrative threshold | Response |
|---|---|---|
| Warning | 30 days before expiry | Confirm owner and renewal automation |
| Elevated | 14 days | Investigate failed renewal and schedule change |
| Critical | 7 days | Escalate and validate recovery plan |
| Incident | Expired / active TLS errors | Restore service and trust safely |

Choose lead times from actual certificate lifetime, renewal schedule, retry window and response time. A 30-day threshold would continuously warn for a 24-hour credential. For short-lived credentials, alert on missed refresh and the remaining recovery margin. Track issuer errors, failed handshakes, pending CSRs, admission failures and missing probe results separately.

**Worked example.** A 90-day certificate expires on June 30 at 12:00 UTC. Its planned renewal was May 31 at 12:00 UTC. On June 16 at 12:00 UTC the old leaf is still served. Fourteen days remain and the planned renewal is 16 days overdue. Escalate now. Check whether issuance failed, distribution stalled or one backend retained the old leaf. A probe that cannot verify TLS must report a failure even if no expiry value can be collected.

## 10. Lab 7 — Webhook rotation incident

A validating webhook switched to a new CA. The API server still trusts only the previous CA. Existing Pods serve traffic, but the ReplicaSet reports FailedCreate. Assume the webhook is configured to fail closed on call errors.

Use the actual affected application namespace from Lab 5. Admission rejection can leave no Pending Pod to inspect.

```powershell
Invoke-Ch049Kubectl -n $appNs get 'deployments,replicasets,pods' -o wide
$rs = (Read-Host 'Affected ReplicaSet name').Trim()
if ($rs -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Check ReplicaSet name' }
$uid = Invoke-Ch049Kubectl -n $appNs get replicaset $rs -o jsonpath='{.metadata.uid}'
if (!$uid) { throw 'Missing ReplicaSet UID' }
Invoke-Ch049Kubectl -n $appNs get events --field-selector "involvedObject.uid=$uid" --sort-by=.metadata.creationTimestamp
```

### Worked response

1. Pause additional rollouts and protect serving capacity. Record the admission error, webhook name, UTC timeline and affected request types.
2. Map that webhook entry to its configuration, service and issuer. Compare the trust bundle, served chain, expected DNS name and clocks across replicas. Unknown authority can also indicate a missing intermediate.
3. Identify the controller that owns certificate and bundle distribution. Verify whether the CA change was authorized. Do not trust an unexpected issuer simply to clear the error.
4. For an authorized migration, use the supported reconciliation process to distribute the approved trust anchors. If the old CA is still trusted and uncompromised, use overlap where supported. If the webhook blocks its own repair, escalate through the documented emergency change path.
5. Verify a correctly configured request succeeds and a prohibited request still fails for the intended policy reason. A webhook call error differs from an explicit policy denial. Changing failurePolicy cannot override a successful denial response.
6. In authorized staging, confirm a new workload reaches Ready and a representative transaction succeeds. Record remaining gaps, error rates and time to recovery. This tabletop does not demonstrate a real rotation.

**Separate kubelet case.** A worker's client certificate is close to expiry. Check node-specific rotation settings, CSR history, signer health and Lease renewals. Replacing a webhook serving certificate will not renew that client credential.

## 11. Platform-specific responsibilities

| Environment | Ownership and verification |
|---|---|
| kubeadm | Authorized control-plane operators can inventory locally managed expiry with `kubeadm certs check-expiration` on each control-plane node. Check kubelet rotation separately. Identify external CA dependencies. After manual renewal, follow the release-specific restart procedure because some components do not dynamically reload certificates. |
| Amazon EKS | Use the [managed control-plane boundary](https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html) and provider diagnostics. Inventory customer-operated ingress, webhook and add-on certificates separately. |
| Azure AKS | Review [AKS certificate rotation](https://learn.microsoft.com/en-us/azure/aks/certificate-rotation) for the cluster configuration. Distinguish automatic renewal from manual CA and client credential changes. Plan node and client impact. |
| Google GKE | Follow the [GKE credential rotation workflow](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/credential-rotation). Inventory clients and endpoints that must move before completing rotation. |

Do not use kubeadm renewal commands on a provider-managed control plane. On self-managed HA systems, protect etcd and PKI backups and coordinate one failure domain at a time. A blanket renewal is inappropriate for a single webhook trust error. kubeadm does not provide general CA rotation through its leaf renewal workflow. Manual kubeadm renewal takes attributes including SANs from the existing certificate. Editing kubeadm-config alone cannot repair a missing SAN through renewal. Inspect the regenerated certificate and refresh authorized copies of admin.conf after renewal. Treat every copy as a privileged credential.

## 12. Troubleshooting matrix

| Symptom | Likely cause | Check |
|---|---|---|
| Expired certificate | Renewal failed | notAfter, issuer/controller logs |
| Not yet valid | Clock skew / issuance issue | notBefore, time sync |
| Unknown authority | Wrong trust anchor or incomplete chain | Effective trust bundle and served intermediates |
| Hostname mismatch | Incorrect SAN | Endpoint versus SAN |
| Kubelet auth errors | Client cert/CSR issue | Kubelet logs, CSR signer |
| Webhook outage after Secret update | Trust or reload issue | caBundle, Service endpoints |
| API outage after CA rotation | Incomplete propagation | Component trust stores |
| Only some clients fail | Different trust stores | Client CA settings |
| cert-manager not renewing | Issuer or challenge failure | Certificate and CertificateRequest conditions, plus Order and Challenge for ACME |

## 13. Production rotation runbook

### Prepare

1. Identify the TLS direction, owner, issuer, SANs, extended key usage, serial, leaf fingerprint, validity and dependent clients. Include intermediate and root expiry.
2. Determine whether this is routine renewal, a planned CA migration or suspected compromise. A compromised CA needs incident containment and an explicit distrust plan.
3. Test the supported procedure and recovery in staging. Confirm backups, quorum safeguards, approval, abort criteria and baseline TLS errors, admission latency and application health.

### Execute the appropriate path

| Stage | Leaf under existing trust | Planned CA migration |
|---|---|---|
| Before cutover | Verify the replacement chain, intended names and usages against existing trust. | Distribute old and new trusted CAs where supported. Verify every client group can validate the new chain before switching. |
| Canary | Install the replacement on a controlled instance and confirm reload. | Switch a controlled serving instance only after trust propagation is confirmed. For mutual TLS, plan both verification directions. |
| Expand | Validate each instance and monitor clients before moving on. | Migrate the remaining serving and client identities, tracking old and new fingerprints. |
| Retire | Retire the old credential under the issuer's procedures. | Remove the old anchor only after all dependencies have migrated. Verify new trust still works and the retired chain is rejected where required. |

### Abort and validate

Pause if a critical peer loses connectivity, webhook calls fail, certificate names are wrong, client trust is incomplete or application health degrades. Revert only to an approved, valid and uncompromised credential still accepted by relying parties. Otherwise repair the trust path or issue a corrected replacement. Never bypass TLS verification.

Close with observed evidence from fresh connections, both positive and negative admission tests where applicable, node or application health, actual recovery times and the next renewal date. Record missing evidence explicitly. Keep private keys and Secret payloads out of incident records.

## 14. Acceptance checklist

- [ ] Certificate classes and owners inventoried.
- [ ] API endpoint and CA configuration inspected without credential exposure.
- [ ] Endpoint chain and expected identity verified, with issuer, SAN, fingerprint and expiry recorded.
- [ ] CSR workflow reviewed without indiscriminate approval.
- [ ] Webhook serving certificate and caBundle trust reviewed.
- [ ] Application TLS inventory created without private keys.
- [ ] Expiry alerts and escalation ownership defined.
- [ ] Expiry, CA trust and SAN mismatch failures distinguished.
- [ ] Provider-managed and kubeadm responsibilities distinguished.
- [ ] Incident response and rotation runbooks documented.
- [ ] Actual runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 15. References

- [Kubernetes PKI Certificates](https://kubernetes.io/docs/setup/best-practices/certificates/)
- [Certificate Signing Requests](https://kubernetes.io/docs/reference/access-authn-authz/certificate-signing-requests/)
- [Kubeadm Certificate Management](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-certs/)
- [Dynamic Admission Control](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [Kubeconfig TLS options](https://kubernetes.io/docs/reference/config-api/kubeconfig.v1/)
- [Kubelet client certificate rotation](https://kubernetes.io/docs/tasks/tls/certificate-rotation/)
- [RBAC and Secret access](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
- [Python TLS verification](https://docs.python.org/3/library/ssl.html)
- [cert-manager Certificate lifecycle](https://cert-manager.io/docs/usage/certificate/)

---

[← Previous · 048](048-kubernetes-version-upgrades.md) · [Chapter index](../README.md) · [Next · Chapter 050 — Cluster Upgrade and Maintenance Project →](050-cluster-upgrade-and-maintenance-project.md)
