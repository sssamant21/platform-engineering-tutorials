# Chapter 073 — AKS Networking, Ingress, Azure Disk and Azure Files CSI Integration for GitOps

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 15:** Azure Kubernetes Service (AKS)  
**Chapter:** 073 / 100  
**Audience:** Platform Engineers, SREs, Kubernetes Administrators, Network Engineers, DBREs

> **Safety:** Use an isolated AKS staging environment and synthetic data. Changes to private DNS, UDRs, NSGs, CNI, ingress, StorageClasses and reclaim policies can disrupt workloads or delete data. Never delete a production PVC/PV or modify shared routing during these labs. Confirm subscription and kubeconfig context before executing changes.

## 1. Objectives

After completing this chapter, you should be able to:

1. Explain AKS Pod, Service, node and Azure VNet networking paths.
2. Compare Azure CNI Overlay and Azure CNI Pod Subnet designs.
3. Validate CoreDNS, private DNS, egress and NetworkPolicy enforcement.
4. Configure private load balancing and explain how to prevent accidental public exposure.
5. Understand application routing through ingress controllers and Gateway API.
6. Provision encrypted Azure Disk CSI and Azure Files CSI storage.
7. Diagnose volume provisioning, AZ affinity, attachment and SMB/NFS failures.
8. Apply GitOps ownership, immutable storage decisions and safe cleanup.
9. Monitor networking/storage SLIs and execute production recovery runbooks.

## 2. Reference architecture

| Operation | Path |
| --- | --- |
| Administration | Approved client → private DNS and network → AKS API |
| Service discovery | Pod → cluster DNS → Service record or upstream resolver |
| ClusterIP request | Client Pod → Service virtual IP → eligible endpoint via the cluster dataplane |
| Private L4 | VNet client → internal Azure Load Balancer → eligible node backend → serving Pod |
| Private L7 | Client → controller-managed private frontend → host and path rules → Service backend or resolved endpoints |
| Storage | Scheduler and CSI controllers select or provision storage → node plugin mounts volume → Pod reads and writes |
| Delivery | GitLab review → GitOps revision → Argo CD reconciliation → observed health |

**Separation of concerns:** Azure networking and identities are owned by approved infrastructure code; Kubernetes Services, Ingress/Gateway routes, PVCs and app policies may be owned by Argo CD. StorageClass ownership and reclaim behavior must be explicit.

## 3. Networking request path

A request can traverse Azure DNS, a load balancer frontend, NSGs, an ingress controller, a Kubernetes Service and an application Pod. Internal Pod-to-Service traffic generally uses cluster networking and does not necessarily traverse the external load balancer.

DNS resolves names before the connection. Inspect the actual backend pool and forwarding mode. An Azure Load Balancer operates at layer 4. For HTTP 502, identify the gateway, proxy or application that emitted the response. The private API endpoint has no bearing on whether an application frontend is public.

## 4. AKS network modes

| Topic | Azure CNI Overlay | Azure CNI Pod Subnet |
| --- | --- | --- |
| Pod addressing | Overlay Pod CIDR | Pod addresses from Azure networking subnet model |
| Node addressing | VNet subnet | VNet subnet |
| Capacity concern | Node subnet plus overlay planning | Pod subnet allocation planning |
| Routing | Supported overlay dataplane | Supported Pod subnet dataplane |
| Operational risk | CIDR overlap, NAT/egress, policy | Subnet exhaustion, routes, policy |
| Migration | Evaluate supported cluster migration | Evaluate supported cluster migration |

Kubenet and legacy configurations have different limitations; do not assume an in-place conversion between network models. Validate Azure CNI mode and network dataplane support for the deployed AKS version.

## 5. Network inventory

Repeat the approved operator setup in sections 5 and 17 of [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md). Keep the private Bash session, variables, private71 and k71 functions for these reads. Stop on errors or mismatches. The VNet name and group below assume that chapter’s topology. Trace each actual pool subnet ID before inspecting another VNet. Redact sensitive output.

~~~bash
set -eu -o pipefail
target73() {
  local host
  host=$(private71) || return 1
  [[ -n "$host" && "$host" == "$host71" ]]
}
target73 || exit 1
az aks show --subscription "$sub" -g "$rg" -n "$cluster" \
  --query '{network:networkProfile,private:apiServerAccessProfile,nodeRG:nodeResourceGroup}' -o json
az network vnet subnet list --subscription "$sub" -g "$rg" --vnet-name vnet-aks-staging -o table
k71 get nodes -o wide
k71 get pods -A -o wide
k71 get services -A
k71 get networkpolicies -A
~~~

Inspect the actual node resource group and subnet resource group; AKS-managed resources may not reside in the user-facing resource group.

## 6. CIDR planning

Example staging design:

~~~text
VNet:                10.40.0.0/16
Node subnet:         10.40.0.0/20
Ingress reserve:     10.40.16.0/24
Private endpoints:   10.40.17.0/24
Overlay Pod CIDR:    10.244.0.0/16
Service CIDR:        10.96.0.0/16
DNS Service IP:      10.96.0.10
~~~

These two /24 infrastructure ranges are reservations, not deployed subnets in Chapter 071. The example internal Service uses the default eligible subnet. To use a dedicated subnet, provision it first, verify cluster identity permissions and configure the correct internal subnet annotation. Overlay assigns a /24 per node, so the Pod /16 has 256 blocks. The 14-node surge example in [Chapter 072](072-aks-node-pools-autoscaling-scheduling-production-capacity-management.md) needs 14 blocks. Inventory connected networks separately.

Avoid overlap with peered VNets, VPN, ExpressRoute, on-premises networks and future disaster recovery regions. Record the maximum nodes, Pod density, ingress frontends and private endpoints.

## 7. NSGs, UDRs and outbound connectivity

Network Security Groups filter supported Azure traffic; user-defined routes control next hops. NAT Gateway, Azure Firewall or another approved egress path may be required for image pulls, identity endpoints, package mirrors and platform services.

Check effective routes and security rules rather than editing broad allow-all rules. A private cluster still needs permitted control-plane, DNS and Azure service connectivity.

## 8. Private API DNS

Private AKS API connectivity depends on correct name resolution and routing from the operator, GitLab runner and approved management environment. Validate private DNS zone links and split-horizon DNS.

~~~bash
set -eu -o pipefail
target73 || exit 1
az aks show --subscription "$sub" -g "$rg" -n "$cluster" \
  --query '{privateFqdn:privateFqdn,fqdn:fqdn}' -o json
k71 cluster-info
~~~

Do not publish a private cluster endpoint to the internet to bypass a DNS incident.

## 9. CoreDNS and Service discovery

~~~bash
set -eu -o pipefail
k71 -n kube-system get deployment coredns
k71 -n kube-system get pods -l k8s-app=kube-dns
k71 -n kube-system get configmap coredns -o yaml
k71 -n demo-staging get services,endpointslices
~~~

CoreDNS availability depends on replicas, node placement, upstream DNS, resource requests and network reachability. An ordinary ClusterIP Service can resolve to its virtual IP even with no backing Pods. Compare the query name, namespace and cluster domain with the EndpointSlice addresses, readiness conditions and target ports. Headless Services normally return endpoint addresses. Check external forwarding separately.

## 10. NetworkPolicy enforcement

A NetworkPolicy manifest is only effective if the deployed network dataplane supports and enables policy enforcement. Azure CNI powered by Cilium and other supported AKS policy models differ in capability.

~~~yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-policy-api-from-frontend
  namespace: demo-staging
spec:
  podSelector:
    matchLabels:
      app: policy-api
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app: frontend
      ports:
        - protocol: TCP
          port: 8080
~~~

Use a separate copy of the section 11 Deployment named policy-api with selector and Pod labels app=policy-api. Test its Pod IP on TCP/8080. Only frontend Pods in the same namespace match this peer selector. Restrict who may set the label. Other applicable policies can add allowances. This example intentionally excludes the load balancer and ingress backend. Verify the effective source of proxy traffic before writing a policy for that backend.

This policy restricts ingress to selected Pods only when enforcement is active. It does not establish default-deny egress. Design DNS, metrics, health and identity egress explicitly before applying broader restrictions.

## 11. Azure Load Balancer Services

Use a verified, non-root synthetic HTTP image listening on port 8080 with a working /readyz endpoint. Replace the image digest and documentation-only client range before syncing. Use the Deployment and ClusterIP Service for the routing labs. Apply the last Service only for Lab F. Its separate HTTP listener bypasses ingress TLS and authentication, so remove it before the TLS lab. Never send sensitive traffic through it.

~~~yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-api-73
  namespace: demo-staging
spec:
  replicas: 2
  selector:
    matchLabels: {app: demo-api-73}
  template:
    metadata:
      labels: {app: demo-api-73}
    spec:
      nodeSelector: {workload-tier: applications}
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: api
          image: registry.example.internal/demo/api@sha256:REPLACE_WITH_APPROVED_DIGEST
          ports:
            - {name: http, containerPort: 8080}
          readinessProbe:
            httpGet: {path: /readyz, port: http}
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {memory: 256Mi}
---
apiVersion: v1
kind: Service
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  type: ClusterIP
  selector: {app: demo-api-73}
  ports:
    - {name: http, port: 80, targetPort: http}
---
apiVersion: v1
kind: Service
metadata:
  name: demo-api-internal
  namespace: demo-staging
  annotations:
    service.beta.kubernetes.io/azure-load-balancer-internal: "true"
spec:
  type: LoadBalancer
  loadBalancerSourceRanges: ["192.0.2.0/24"]
  selector:
    app: demo-api-73
  ports:
    - name: http
      port: 80
      targetPort: 8080
~~~

The internal annotation controls frontend placement. Omitting it can provision a public frontend. Enforce approved schemes through admission and verify the actual Azure resource. The EXTERNAL-IP column can contain a private IP. Verify supported annotation behavior, frontend subnet selection, health probes and allocated internal IP. Internal does not mean automatically authorized to all network segments; NSGs and routing still matter.

## 12. Ingress controller choices

Upstream Ingress NGINX maintenance ended in March 2026. Microsoft's documented critical security patch window for application routing add-on NGINX resources ran through November 2026. Choose a maintained implementation with verified private frontend support. For new deployments evaluate a supported Gateway API implementation. Confirm release status and limitations for the chosen AKS version before installation.

Ingress objects require an installed ingress controller. The Ingress resource alone does not create routing. Prefer a dedicated IngressClass and reviewed annotations; untrusted annotation injection can create security risk.

## 13. Ingress example

~~~yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  ingressClassName: approved-private
  tls:
    - hosts:
        - api.staging.example.internal
      secretName: demo-api-tls
  rules:
    - host: api.staging.example.internal
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: demo-api
                port:
                  number: 80
~~~

The class name is a placeholder. Inspect the actual class, controller and private frontend before publishing DNS. This requires an installed controller, matching IngressClass, approved internal DNS and a valid TLS Secret or supported certificate integration. Do not commit plaintext TLS private keys to Git.

## 14. Gateway API

Gateway API separates infrastructure-owned listeners from application-owned HTTPRoutes and other route resources. Before using it, install a supported controller and CRDs and confirm its AKS integration.

Use this as an alternative to section 13. The platform team must supply a verified private Gateway named internal-apps in gateway-system with a TLS-terminating HTTPS listener named https for the requested hostname. An approved listener namespace selector must allow demo-staging via allowedRoutes. Restrict namespace label changes and Gateway creation. A GatewayClass name alone does not guarantee private exposure.

~~~yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  parentRefs:
    - name: internal-apps
      namespace: gateway-system
      sectionName: https
  hostnames: [api.staging.example.internal]
  rules:
    - matches:
        - path: {type: PathPrefix, value: /}
      backendRefs:
        - name: demo-api
          port: 80
~~~

The parent Gateway is in another namespace. Listener policy controls attachment. The backend Service is local. A backend in another namespace additionally needs a ReferenceGrant in that backend namespace. Inspect the selected parent’s Accepted and ResolvedRefs conditions, observed generation and Gateway Programmed status. Test a permitted request and an unauthorized route separately. Never point the same test hostname at competing implementations.

## 15. Ingress TLS and certificate lifecycle

Use approved certificate issuance and rotation, e.g. Azure Key Vault-backed workflow or cert-manager where appropriate. Validate certificate chain, hostname, expiry, secret access and ingress reload behavior.

Certificate renewal should be monitored. TLS termination at ingress does not automatically encrypt all backend traffic; document end-to-end encryption requirements.

## 16. Azure Disk CSI fundamentals

Azure Disk CSI provisions block volumes suitable for a single-writer zonal workload under supported access modes. Azure managed disks have topology, attachment and SKU constraints.

~~~bash
set -eu -o pipefail
k71 get csidrivers
k71 get storageclasses
k71 -n kube-system get pods | grep -i csi
~~~

ReadWriteOnce allows read-write mounting by one node. Multiple Pods on that node may still access the volume. Use application fencing for exclusive writers. A zonal LRS disk needs compatible placement. Supported ZRS disks allow cross-zone attachment within the region. Review actual access mode, driver capabilities and workload semantics.

## 17. Azure Disk StorageClass

~~~yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: managed-csi-staging
provisioner: disk.csi.azure.com
parameters:
  skuName: Premium_LRS
reclaimPolicy: Retain
volumeBindingMode: WaitForFirstConsumer
allowVolumeExpansion: true
~~~

This example uses Premium_LRS to exercise zonal scheduling. Confirm the provisioned disk’s actual zone, encryption type, key permissions and PV affinity. A SKU string alone cannot prove a customer-managed key was used. Validate expansion behavior separately. Retain leaves the disk for manual reclamation after claim deletion. Maintain an independent backup.

## 18. Azure Disk PVC and workload

Use a fresh namespace or confirm the example names are unused. Supply an approved non-root image with sleep, a shell and checksum tools for both storage labs. The Deployment restarts exited containers. Remove consumers through the owning GitOps application at the end of testing.

~~~yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: demo-data
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: managed-csi-staging
  resources:
    requests:
      storage: 20Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: disk-check
  namespace: demo-staging
spec:
  replicas: 1
  strategy: {type: Recreate}
  selector:
    matchLabels: {app: disk-check}
  template:
    metadata:
      labels: {app: disk-check}
    spec:
      nodeSelector: {workload-tier: applications}
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        runAsGroup: 10001
        fsGroup: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: tools
          image: registry.example.internal/demo/tools@sha256:REPLACE_WITH_APPROVED_DIGEST
          command: ["sleep", "3600"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 50m, memory: 64Mi}
            limits: {memory: 128Mi}
          volumeMounts:
            - {name: data, mountPath: /data}
      volumes:
        - name: data
          persistentVolumeClaim:
            claimName: demo-data
~~~

With WaitForFirstConsumer, a claim can remain Pending until the scheduler selects a feasible node for a consumer. Binding can occur before the Pod starts. Avoid spec.nodeName because it bypasses the scheduler. Check the selected node, PVC events, PV affinity and disk zone together.

## 19. Azure Files CSI fundamentals

Azure Files supports shared file access scenarios, subject to SMB/NFS protocol, storage account SKU, identity and network requirements. It is not a universal substitute for Azure Disk for latency-sensitive databases.

Trace the mount from the worker node hosting the CSI plugin. Verify account DNS, routes, NSGs and the storage firewall, then TCP/445 for SMB or TCP/2049 for NFS. A test from an arbitrary Pod can use a different path. Check the selected protocol’s authentication and in-transit encryption requirements separately.

## 20. Azure Files StorageClass

~~~yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: azurefile-csi-staging
provisioner: file.csi.azure.com
parameters:
  skuName: Premium_LRS
  protocol: smb
  networkEndpointType: privateEndpoint
mountOptions:
  - uid=10001
  - gid=10001
  - dir_mode=0750
  - file_mode=0640
reclaimPolicy: Retain
volumeBindingMode: Immediate
allowVolumeExpansion: true
~~~

This SMB example assumes a driver-created account and permissions to provision a private endpoint and DNS zone. With an existing account, provision the endpoint and DNS links independently and follow the driver’s account and server settings. Check that the normal file service hostname resolves to the intended private IP from each worker and verify public network restrictions separately. Do not infer the endpoint subnet from section 6.

Premium_LRS uses a minimum 100 GiB request here. Approve that cost first. Check storage encryption, secure transfer and the negotiated SMB session. Identify whether the selected driver profile uses account keys or a supported identity configuration. For key-based mounts restrict Kubernetes Secret access, workload creation and key rotation. Mount ownership flags are client-side presentation settings, not a replacement for storage authorization.

## 21. Azure Files shared PVC

~~~yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: demo-shared
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  accessModes: [ReadWriteMany]
  storageClassName: azurefile-csi-staging
  resources:
    requests:
      storage: 100Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: files-check
  namespace: demo-staging
spec:
  replicas: 2
  strategy: {type: Recreate}
  selector:
    matchLabels: {app: files-check}
  template:
    metadata:
      labels: {app: files-check}
    spec:
      nodeSelector: {workload-tier: applications}
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            - topologyKey: kubernetes.io/hostname
              labelSelector:
                matchLabels: {app: files-check}
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        runAsGroup: 10001
        fsGroup: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: tools
          image: registry.example.internal/demo/tools@sha256:REPLACE_WITH_APPROVED_DIGEST
          command: ["sleep", "3600"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 50m, memory: 64Mi}
            limits: {memory: 128Mi}
          volumeMounts:
            - {name: data, mountPath: /data}
      volumes:
        - name: data
          persistentVolumeClaim:
            claimName: demo-shared
~~~

Hard anti-affinity requires two eligible application nodes with distinct hostnames. Verify actual placement. Close the file on the first Pod and compare its checksum from the second. Check both directions and record permission failures. Test actual multi-node mount behavior and performance. RWX access alone does not provide application-level concurrency control.

## 22. Storage backup and restore

For stateful workloads, combine supported CSI snapshots with application-consistent backups, tested restore, encryption/key recovery and a documented cutover plan. A filesystem snapshot taken during active writes may be crash-consistent rather than application-consistent.

Before accepting an AKS backup, reconcile every expected PVC and PV against the backup inventory. Unsupported volumes can be skipped. For the private Azure Files share in this lab, retain an independent export and restore it to an isolated share. Record the restored file count, checksum and application read test. See [Chapter 075](075-aks-enterprise-gitops-production-operations-disaster-recovery-capstone.md) for the support matrix and regional recovery limits.

### Azure Disk snapshot drill

Check the snapshot CRDs, snapshot controller, driver support and Azure identity first. Deploy the class through the platform project. Record the source volume ID and an independently stored application checksum. Quiesce writes, flush and stop the synthetic consumer before creating the snapshot. Sync the restored claim only after readyToUse is true, bound content exists, there is no error and restoreSize fits the request. Do not apply these three stages together.

~~~yaml
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshotClass
metadata:
  name: disk-retain-73
driver: disk.csi.azure.com
deletionPolicy: Retain
---
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshot
metadata:
  name: disk-checkpoint-73
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  volumeSnapshotClassName: disk-retain-73
  source:
    persistentVolumeClaimName: demo-data
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: demo-restored-73
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  storageClassName: managed-csi-staging
  accessModes: [ReadWriteOnce]
  dataSource:
    name: disk-checkpoint-73
    kind: VolumeSnapshot
    apiGroup: snapshot.storage.k8s.io
  resources:
    requests: {storage: 20Gi}
~~~

Before restoring, compare both sides of the binding. The check below assumes read access to the named cluster-scoped content and this lab’s exact 20Gi restore size. Have the storage owner inspect the source volume handle against the recorded ID. A different quantity representation requires manual review. Keep the snapshot and content identifiers private.

~~~bash
set -eu -o pipefail
target73 || exit 1
snap=$(k71 -n demo-staging get volumesnapshot disk-checkpoint-73 -o json)
content=$(jq -ser 'if length != 1 then error("expected one JSON document") else .[0] end |
  select(.metadata.name == "disk-checkpoint-73" and .metadata.namespace == "demo-staging" and
    .metadata.deletionTimestamp == null and .spec.source.persistentVolumeClaimName == "demo-data" and
    .spec.volumeSnapshotClassName == "disk-retain-73" and .status.readyToUse == true and
    .status.error == null and .status.restoreSize == "20Gi") |
  .status.boundVolumeSnapshotContentName | strings | select(length > 0)' <<< "$snap")
k71 get volumesnapshotcontent "$content" -o json |
  jq -se --argjson s "$snap" 'if length != 1 then error("expected one JSON document") else .[0] end |
    .metadata.name == $s.status.boundVolumeSnapshotContentName and .metadata.deletionTimestamp == null and
    .spec.driver == "disk.csi.azure.com" and .spec.deletionPolicy == "Retain" and
    .spec.volumeSnapshotClassName == $s.spec.volumeSnapshotClassName and
    .status.readyToUse == true and .status.error == null and
    (.spec.volumeSnapshotRef | .name == $s.metadata.name and .namespace == $s.metadata.namespace and
      .uid == $s.metadata.uid and (.uid | type == "string" and length > 0))' >/dev/null
~~~

For this dataSource path, keep snapshot and new PVC together in the disposable namespace. Copy the section 18 Deployment as disk-restore-73. Set both its selector and Pod template app label to disk-restore-73, claimName to demo-restored-73 and volumeMounts[0].readOnly to true. Confirm a different disk ID and compare the saved checksum. For a new namespace or cluster use a tested backup import or supported snapshot transfer with destination key access. Test Azure Files recovery separately with its own supported backup path.

Record interruption time, the last continuous verified transaction recovered and the time the restored service passes its agreed checks. Compare the recovered data age at interruption and outage duration to RPO and RTO. A successful snapshot alone establishes neither.

## 23. Storage GitOps ownership

Terraform or an approved platform Argo CD Application should own StorageClasses and CSI add-on configuration. Application GitOps repositories may own PVC templates, StatefulSets and backup policies, but not shared cluster-wide StorageClasses without review.

Require approval for Argo CD pruning and Application deletion. These annotations cannot block direct API deletion or namespace removal. Restrict both separately. Retain leaves storage for manual recovery and can incur charges. For incompatible class changes, create a new class, migrate and verify data, then retire the old claim only after approval. Keep retained volumes, snapshots, shares and private endpoints in a cleanup inventory.

## 24. Observability and SLOs

Monitor CoreDNS latency/errors, Pod IP allocation, network drops, Service endpoints, load balancer health, ingress 4xx/5xx and TLS expiry. For storage, monitor CSI errors, PVC Pending time, attach/mount failures, disk latency/throughput, Azure Files availability, quota, backup success and restore time.

Correlate Azure Monitor, Kubernetes events, ingress/controller logs and application traces. Use workload-specific latency thresholds rather than universal defaults.

Before each lab, confirm the target, change owner, time and cost ceiling, stop thresholds and recovery revision. Stop on unexpected exposure, lost data integrity or shared-resource impact. Restore the reviewed configuration and record residual charges. Keep untested scenarios pending.

## 25. Lab A — Networking baseline

1. Confirm Azure subscription and AKS context.
2. Inventory VNet, subnet, CNI mode and Pod/Service CIDRs.
3. Review NSGs, UDRs, outbound method and DNS.
4. Check node readiness and network controllers.
5. Capture Azure Monitor baseline.
6. Record network owner and cost impact.

**Pass:** networking topology is documented without CIDR overlap.

## 26. Lab B — CoreDNS and Service discovery

1. Deploy the section 11 API and ClusterIP Service and an approved DNS test client. Leave the LoadBalancer Service out.
2. Verify EndpointSlices match Ready Pods.
3. Resolve short and fully qualified Service DNS names.
4. Introduce a wrong namespace in disposable test.
5. Inspect DNS errors and correct name.
6. Validate resolution after recovery.

**Pass:** DNS failures can be isolated from backend failures.

## 27. Lab C — Azure CNI Pod networking

1. Verify deployed CNI mode and dataplane.
2. Record node and Pod addresses.
3. Test Pod-to-Pod connectivity in one namespace.
4. Test across namespaces.
5. Inspect route and policy effects.
6. Verify no accidental public exposure.

**Pass:** dataplane behavior matches the approved architecture.

## 28. Lab D — NetworkPolicy enforcement

1. Confirm policy enforcement is enabled.
2. Deploy frontend, API and unauthorized test client.
3. Confirm both clients reach the policy-api Pod before applying section 10. Keep source egress and other ingress policies controlled.
4. Verify frontend is allowed.
5. Verify unauthorized client is denied.
6. Restore baseline access for these disposable clients only and verify connectivity. Capture policy evidence and clean up.

**Pass:** policy changes are proven by positive and negative tests.

## 29. Lab E — Private API and DNS

1. Resolve private AKS API from approved operator network.
2. Record DNS zone and VNet links.
3. Simulate wrong DNS forwarding in isolated resolver.
4. Observe the failed API connection and compare it with independent Azure management-plane status.
5. Restore DNS configuration.
6. Verify access without changing API exposure.

**Pass:** private access recovery does not weaken security.

## 30. Lab F — Internal LoadBalancer Service

1. Deploy synthetic HTTP workload.
2. Create annotated internal LoadBalancer Service.
3. Inspect assigned private frontend IP.
4. Verify connectivity from approved VNet client.
5. Confirm unapproved network has no route/access.
6. Delete disposable Service and check Azure resource cleanup.

**Pass:** Service is private and healthy.

## 31. Lab G — Ingress controller and TLS

1. Install pinned approved ingress controller in staging.
2. Verify IngressClass and controller Service.
3. Verify a private frontend and provision the test TLS Secret in the Ingress namespace.
4. Deploy the section 13 Ingress with the actual private class and verify hostname and trust chain.
5. Test backend readiness and the configured HTTP policy. An Ingress TLS block alone does not guarantee redirection.
6. Record controller logs and rollback.

**Pass:** TLS and routing work without unintended public ingress.

## 32. Lab H — Gateway API discovery

1. Inspect installed Gateway API CRDs.
2. Verify supported controller and GatewayClass.
3. Verify a platform-owned disposable internal Gateway with restricted listener permissions before attaching the section 14 route.
4. Test hostname and path routing.
5. Verify cross-namespace policy boundaries.
6. Remove test resources.

**Pass:** controller ownership and route security are documented.

## 33. Lab I — Azure Disk CSI provisioning

1. Verify disk CSI driver and identity.
2. Create staging StorageClass with Retain.
3. Create PVC and consuming Pod.
4. Verify PV, managed disk and AZ placement.
5. Write synthetic data and restart Pod.
6. Confirm data integrity.

**Pass:** encrypted block storage survives Pod restart.

## 34. Lab J — Azure Disk topology failure

1. Record PV zone and consuming Pod node AZ.
2. Confirm a zonal disk, stop the test writer and verify detachment. Request another zone for a new disposable consumer. Never force-detach a live volume.
3. Observe Pending Pod or volume scheduling failure.
4. Inspect scheduler and CSI events.
5. Restore compatible placement.
6. Verify data integrity.

**Pass:** zonal volume placement is diagnosable.

## 35. Lab K — Azure Files RWX

1. Verify file CSI driver and approved storage account model.
2. Provision RWX PVC in staging.
3. Mount into two synthetic Pods on different nodes.
4. Write and read shared test file.
5. Test file permissions and concurrent access behavior.
6. Clean up without deleting retained test data unexpectedly.

**Pass:** shared filesystem semantics are validated.

## 36. Lab L — Azure Files mount failure

1. Confirm protocol and storage account networking.
2. Use only a disposable worker and separate test endpoint to simulate a blocked protocol path. A namespace policy may not affect the node mount. Do not modify shared NSGs or DNS.
3. Observe mount failure events.
4. Inspect DNS, private endpoint and NSG.
5. Restore required network path.
6. Verify successful remount.

**Pass:** mount failure is isolated to the correct dependency.

## 37. Lab M — Backup and restore

1. Generate synthetic dataset with checksum.
2. Create supported application-consistent backup and snapshot.
3. Record recovery point.
4. Restore to the new same-namespace claim per section 22. Exercise a separate namespace only through a validated import or transfer.
5. Verify checksum/application consistency.
6. Measure both recovery-point age and time to service readiness. Document any missing evidence.

**Pass:** backup is restorable within chosen RPO/RTO.

## 38. Lab N — GitOps storage safeguards

1. Create protected platform StorageClass Application.
2. Create application PVC/StatefulSet Application.
3. Review Argo CD prune behavior and ownership.
4. Preview manifest removal in a disposable Application. Verify prune confirmation is required before any deletion.
5. Confirm retained data is protected.
6. Reconcile and document restore path.

**Pass:** GitOps cleanup cannot silently destroy required data.

## 39. Lab O — Integrated network/storage incident

1. Deploy synthetic app with ingress and Azure Disk PVC.
2. Inject a namespace-local network policy error.
3. Inject a separate disposable storage scheduling mismatch.
4. Trace ingress, Service, Pod and CSI symptoms.
5. Restore reviewed GitOps configuration.
6. Measure recovery and produce incident timeline.

**Pass:** incident recovery preserves data and access controls.

## 40. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Pod network unreachable | Azure CNI/dataplane | Inspect CNI and node routes |
| 2 | Pod IP allocation failure | Subnet/Pod capacity | Review addressing and maxPods |
| 3 | Service DNS NXDOMAIN | Wrong name/namespace | Inspect CoreDNS and Service |
| 4 | DNS SERVFAIL/timeouts | CoreDNS/upstream | Repair DNS dependency |
| 5 | Private AKS API unreachable | DNS/VNet path | Restore private connectivity |
| 6 | NetworkPolicy ignored | Unsupported/disabled enforcement | Verify dataplane capability |
| 7 | NetworkPolicy blocks DNS | Missing egress allowance | Permit scoped DNS traffic |
| 8 | Internal LB Pending | Azure permissions/quota | Inspect controller events |
| 9 | Internal LB unreachable | NSG/route/frontend | Trace approved network path |
| 10 | Ingress 404 | Host/path/Class mismatch | Correct route |
| 11 | Ingress 502/503 | Backend endpoints/readiness | Restore healthy targets |
| 12 | TLS handshake fails | Certificate/hostname/secret | Restore approved cert |
| 13 | Azure Disk PVC Pending | CSI/topology/identity | Inspect provisioner |
| 14 | Disk mount/attach fails | Wrong AZ/limits | Restore compatible node |
| 15 | Azure Files mount fails | SMB/NFS/private endpoint | Repair protocol network |
| 16 | RWX permissions fail | SMB/NFS identity/ACL | Correct scoped access |
| 17 | Snapshot restore inconsistent | Missing app quiescence | Use verified backup |
| 18 | Argo CD deletes storage resource | Unsafe prune ownership | Restore and add safeguards |

## 41. Runbook — Pod networking outage

1. Identify affected namespace, nodes and AZs.
2. Inspect CNI Pod health, Pod addresses and node routes.
3. Check NSGs, UDRs, subnet capacity and NetworkPolicy.
4. Compare successful and failing network paths.
5. Restore approved dataplane configuration.
6. Validate DNS, Service connectivity and application SLO.
7. Record incident evidence and regression checks.

## 42. Runbook — private API or DNS outage

1. Confirm AKS control-plane state from Azure.
2. Test private FQDN resolution from approved management network.
3. Inspect private DNS zone links and forwarding.
4. Validate VPN/ExpressRoute/VNet routing and NSGs.
5. Restore connectivity without opening public API access.
6. Verify kubectl, GitLab runner and Argo CD.
7. Document DNS ownership and preventive monitoring.

## 43. Runbook — ingress/load balancer incident

1. Identify hostname, Service, ingress controller and frontend.
2. Inspect DNS, TLS, IngressClass/GatewayClass and routes.
3. Check backend EndpointSlices, readiness and ports.
4. Inspect Azure LB provisioning and NSGs.
5. Reconcile approved GitOps revision or restore healthy Pods.
6. Validate HTTPS and target health.
7. Preserve access logs and timeline.

## 44. Runbook — Azure Disk CSI incident

1. Identify affected PVC/PV, StorageClass, CSI driver and Azure disk.
2. Confirm node/AZ placement and volume attachment state.
3. Inspect CSI controller/node logs and Azure API errors.
4. Preserve data; do not delete PVC/PV to troubleshoot blindly.
5. Restore compatible capacity or driver/identity configuration.
6. Verify filesystem/application integrity.
7. Document backup and RPO/RTO impact.

## 45. Runbook — Azure Files mount incident

1. Identify storage account, share, protocol and affected Pods.
2. Check CSI events, identity/secret mode and DNS.
3. Validate private endpoint, NSG and SMB/NFS port path.
4. Check account firewall, quota and share permissions.
5. Restore approved connectivity and access.
6. Test read/write and multi-node semantics.
7. Record incident and security impact.

## 46. Evidence template

~~~text
Change / incident ID:
Subscription, AKS cluster and region:
CNI mode, network dataplane and Pod/Service CIDRs:
VNet, subnets, NSGs, UDRs and egress:
Private API DNS resolution:
CoreDNS and Service endpoint evidence:
NetworkPolicy positive/negative tests:
Load balancer and ingress frontend:
TLS certificate expiry and owner:
CSI driver and StorageClass:
PVC/PV, AZ, encryption and reclaim policy:
Azure Files protocol and endpoint:
Backup point, checksum, measured RPO/RTO:
GitLab and Argo CD revisions:
SLO, recovery time and approver:
~~~

## 47. Scored operational readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| CNI, VNet, DNS and routing | 20 | Connectivity and CIDR review |
| Service, ingress and TLS | 20 | Internal LB and routing tests |
| Network isolation and security | 15 | Enforced policy tests |
| Azure Disk CSI reliability | 15 | Zonal provisioning and recovery |
| Azure Files CSI reliability | 10 | RWX and mount tests |
| Backup, restore and data safety | 10 | Verified restore |
| GitOps and incident response | 10 | Reviewed changes and runbooks |
| **Total** | **100** | |

**Pass:** at least 85/100 with no critical failure: unintended public ingress, unenforced required isolation, loss of synthetic data during restore, unapproved deletion of a persistent volume, or missing private API recovery path.

## 48. Final acceptance checklist

- [ ] Azure subscription and AKS context verified.
- [ ] CNI mode, CIDRs, routes and DNS documented.
- [ ] Private API remains restricted.
- [ ] CoreDNS and Service discovery tested.
- [ ] NetworkPolicy enforcement confirmed with negative tests.
- [ ] Internal LB and ingress/TLS validated.
- [ ] Azure Disk CSI topology and encryption tested.
- [ ] Azure Files CSI RWX and protocol networking tested.
- [ ] Backup/restore integrity and RPO/RTO measured.
- [ ] GitOps prune and ownership safeguards reviewed.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five SRE runbooks validated.
- [ ] Monitoring, alerts and cost owners assigned.

## 49. Knowledge check

1. How does Azure CNI Overlay differ from Pod Subnet mode?
2. Why does a NetworkPolicy not always enforce traffic restrictions?
3. How can a private DNS issue look like an AKS API outage?
4. What is the difference between a LoadBalancer Service and an Ingress?
5. Why does an Ingress resource require a controller?
6. When is Azure Disk more appropriate than Azure Files?
7. Why does WaitForFirstConsumer help zonal disks?
8. Which Azure Files network ports matter for SMB and NFS?
9. Why is a CSI snapshot not always application-consistent?
10. How can Argo CD pruning endanger persistent data?

### Answer guide

1. Overlay uses separate Pod address blocks. Pod Subnet allocates Pod addresses from a VNet subnet.
2. Enforcement requires a capable policy engine. Applicable allow rules combine.
3. An unreachable resolver or missing private zone link can prevent API name resolution while the control plane is healthy.
4. A LoadBalancer Service provides transport forwarding. Ingress defines HTTP routing rules.
5. A controller translates the declared rules into a working proxy or gateway configuration.
6. Choose Azure Disk for supported block-backed workloads. Choose Azure Files for shared filesystem access after testing semantics.
7. The scheduler considers consumer topology before the driver provisions the disk.
8. Check TCP/445 for SMB and TCP/2049 for NFS from the worker mount path.
9. Active writes may span caches, volumes or transactions. Verify consistency with application-aware recovery.
10. Pruning can delete a PVC and trigger reclamation. Use confirmation, access controls, retention and verified backups.

## 50. References

- [AKS networking concepts](https://learn.microsoft.com/azure/aks/concepts-network)
- [Azure CNI Overlay](https://learn.microsoft.com/azure/aks/azure-cni-overlay)
- [AKS private clusters](https://learn.microsoft.com/azure/aks/private-clusters)
- [AKS network policies](https://learn.microsoft.com/azure/aks/use-network-policies)
- [AKS internal load balancer](https://learn.microsoft.com/azure/aks/internal-lb)
- [AKS ingress concepts](https://learn.microsoft.com/azure/aks/concepts-network-ingress)
- [Azure Disk CSI](https://learn.microsoft.com/azure/aks/create-volume-azure-disk)
- [Azure Files CSI](https://learn.microsoft.com/azure/aks/create-volume-azure-files)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/)
- [Kubernetes Gateway API](https://gateway-api.sigs.k8s.io/docs/introduction/)
- [Kubernetes CSI Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Argo CD](https://argo-cd.readthedocs.io/en/stable/)

- [Application routing lifecycle](https://learn.microsoft.com/azure/aks/app-routing)
- [AKS application routing with Gateway API](https://learn.microsoft.com/azure/aks/app-routing-gateway-api)
- [Gateway listener attachment](https://gateway-api.sigs.k8s.io/guides/user-guides/multiple-ns/)
- [Gateway API ReferenceGrant](https://gateway-api.sigs.k8s.io/reference/api-types/referencegrant/)
- [Argo CD sync confirmations](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Overlay address planning](https://learn.microsoft.com/azure/aks/concepts-network-azure-cni-overlay)
- [Kubernetes access modes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Azure Disk redundancy options](https://learn.microsoft.com/azure/aks/csi-storage-drivers)
- [jq input handling and slurp mode](https://jqlang.org/manual/)

---

[← Previous · 072](072-aks-node-pools-autoscaling-scheduling-production-capacity-management.md) · [GitOps index](../README.md) · [Next · 074 →](074-aks-security-microsoft-entra-workload-identity-observability-upgrade-operations.md)
