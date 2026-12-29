# Chapter 078 — GKE Networking, Ingress, Gateway API and Persistent Storage Integration for GitOps

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 16:** Google Kubernetes Engine (GKE)  
**Chapter:** 078 / 100  
**Audience:** Platform Engineers, SREs, DBREs, Network Engineers and Cloud Architects

> **Safety:** Use a dedicated GKE staging project, synthetic data and approved budgets. Networking, firewall, Gateway, StorageClass and PVC changes can interrupt workloads or delete data. Never delete production PVs or modify shared VPC routes during these exercises. Verify Google Cloud project, region, cluster and Kubernetes context before making changes.

## 1. Learning objectives

1. Explain GKE VPC-native Pod, Service and node networking.
2. Design nonoverlapping secondary IP ranges, private nodes and egress.
3. Troubleshoot Cloud DNS, cluster DNS, firewall and NetworkPolicy behavior.
4. Compare GKE Ingress, Service type LoadBalancer and Gateway API.
5. Implement internal TLS ingress and policy-controlled routing.
6. Provision Persistent Disk CSI block volumes and Filestore CSI shared volumes.
7. Plan storage topology, access modes, snapshots, backup and restore.
8. Establish Terraform and Argo CD resource ownership.
9. Build observability, alerting and incident response for network/storage SLOs.
10. Validate the platform with integrated failure injection.

## 2. Architecture

| Path | What to verify |
| --- | --- |
| Pod → cluster DNS → Service | Name, ClusterIP, selector and ready endpoints in EndpointSlices |
| VPC client → internal passthrough load balancer → node → Pod | Source ranges, forwarding rules and node health |
| HTTPS client → internal application load balancer → Pod network endpoint group (NEG) | Certificate, host, path, proxy subnet and backend health |
| Pod → mounted filesystem | CSI provisioning, topology, mount permissions and recovery point |

**Responsibility boundary:** Terraform owns VPC, subnets, secondary ranges, firewall, Cloud NAT, IAM and foundational cluster configuration. Argo CD owns delegated Services, Ingress/Gateway routes, NetworkPolicy and workload PVCs. The platform team governs permitted GatewayClasses, StorageClasses and CSI add-ons. Leave managed GatewayClasses under GKE control.

## 3. VPC-native addressing

This IPv4 example uses alias IPs. Dual-stack GKE clusters also use alias ranges for IPv4. Single-stack IPv6 clusters allocate addresses directly without alias ranges. Nodes consume primary subnet addresses, Pods consume the Pod secondary range, and ClusterIPs in the [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) example come from its custom Service range. Other clusters can use a GKE-managed Service range. A Service VIP does not allocate a VM interface.

~~~text
Primary node subnet:  10.50.0.0/20
Pod secondary range:  10.60.0.0/16
Service range:        10.70.0.0/20
~~~

These are illustrative; avoid overlap with peered VPCs, Cloud VPN, Interconnect, on-premises and disaster recovery regions. Node Pod CIDR allocation and maximum Pods per node affect real capacity.

## 4. Inventory and preflight

Use the [Chapter 076](./076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) staging script, Sections 5, 6 and 19. Append each Bash check at its lab stage before the temporary kubeconfig is removed. The gc and k arrays select the verified project, account, context and demo-staging namespace. Arrange read access to the listed objects. This lab assumes the standalone VPC and subnet from that chapter.

~~~bash
"${gc[@]}" container clusters describe "$cluster" --region="$region" \
  --format="yaml(network,subnetwork,ipAllocationPolicy,privateClusterConfig,networkPolicy,networkConfig,dnsConfig,addonsConfig)"
"${k[@]}" get nodes -o wide
"${k[@]}" get pods -o wide
"${k[@]}" get services,networkpolicies
~~~

Stop if the project or cluster does not match the approved change. Check whether the cluster is Standard or Autopilot before applying controller-specific guidance.

## 5. Pod IP exhaustion

Pod secondary range exhaustion can prevent node scale-up or Pod scheduling. Plan node count, maximum Pods per node, per-node alias IP allocation and spare growth. Do not treat the raw CIDR address count as directly equal to schedulable Pods.

~~~bash
"${k[@]}" get nodes -o 'custom-columns=NAME:.metadata.name,CIDR:.spec.podCIDR,PODS:.status.allocatable.pods'
"${k[@]}" get events --sort-by=.metadata.creationTimestamp
"${gc[@]}" compute networks subnets describe snet-gke-staging --region="$region" \
  --format="yaml(network,ipCidrRange,secondaryIpRanges,privateIpGoogleAccess)"
~~~

With the [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) assumptions, a /16 contains 256 distinct /24 allocations. Fifteen nodes plus one surge node consume 16 blocks, leaving 240 only if no other allocations exist. Verify reserved blocks and actual node CIDRs before forecasting. Independently check primary address space, quotas and zonal availability.

GKE discontiguous multi-Pod CIDR and expansion options depend on supported cluster configurations. Validate the exact migration path before modifying live IP ranges.

## 6. Private nodes and control-plane endpoints

Private nodes do not have external IP addresses. Control-plane endpoint access is configured separately. Use supported private endpoint or DNS-based access, authorized networks, Cloud DNS and approved operator connectivity.

Never expose a private control plane merely to bypass a VPN, firewall or DNS failure.

## 7. Private Google Access, Cloud NAT and egress

Private Google Access permits supported Google API access from eligible private VM interfaces; Cloud NAT may be required for other outbound destinations. Cloud NAT port exhaustion, firewall denies and DNS failures can all appear as image-pull or API timeouts.

Inspect actual routes, NAT configuration and firewall rules. Avoid broad allow-all egress changes during incidents.

## 8. Cloud DNS and cluster DNS

Inspect dnsConfig and the configured resolver. Standard clusters can use kube-dns or Cloud DNS for GKE. NodeLocal DNSCache may sit in front of either. VPC private zones and forwarding are separate dependencies. A normal ClusterIP Service can resolve even if it has no ready backends.

Use the [Chapter 077 Deployment](./077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md) with label app=demo-api and HTTP 200 on /ready at port 8080. Retain the api container’s named HTTP port 8080 for NEG health checks. Publish this internal discovery Service first.

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  selector: {app: demo-api}
  ports:
    - {name: http, port: 80, targetPort: 8080}
~~~

~~~bash
"${k[@]}" get service demo-api
"${k[@]}" get endpointslices -l kubernetes.io/service-name=demo-api -o json |
  jq -se 'if length != 1 then error("expected one JSON document") else .[0] end | [.items[].endpoints[]? | select(.conditions.ready == true) | .addresses[]] | length > 0'
~~~

From an approved test Pod, resolve demo-api.demo-staging.svc.cluster.local using the actual cluster domain and request /ready on port 80. Distinguish DNS failures from empty endpoints and application failures.

## 9. NetworkPolicy enforcement

NetworkPolicy enforcement is always enabled on GKE Dataplane V2. This does not create a default deny policy. Check which policies select the Pod and direction. On the legacy dataplane verify network policy enforcement before relying on the objects. Test an allowed client and a denied client against the same ready backend.

~~~yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: api-ingress
  namespace: demo-staging
spec:
  podSelector:
    matchLabels: {app: policy-api}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels: {app: frontend}
      ports:
        - protocol: TCP
          port: 8080
~~~

Use a separate disposable copy of the API with a unique name, selector and template label app=policy-api, plus a matching test Service. This policy permits same-namespace frontend Pods on TCP 8080. Other policies can add permissions. Check client egress independently and restrict who may assign trusted labels. Never apply this frontend-only rule to the load-balanced Pods. It omits proxy and health-check paths.

## 10. GKE Dataplane V2

GKE Dataplane V2 uses an eBPF-based networking implementation with its own policy and observability behavior. Confirm the cluster's actual dataplane before selecting diagnostic tools or policy manifests.

Review compatibility for network policy logging, IP masquerading, service routing and network troubleshooting features in the deployed GKE version.

## 11. Kubernetes Service types

ClusterIP provides internal virtual Service connectivity. NodePort exposes a port on eligible nodes. LoadBalancer integrates with Google Cloud load balancing using supported GKE controllers and annotations.

Internal and external load balancers have different frontend, firewall, routing and health-check requirements. Service creation alone does not establish an authenticated application boundary.

## 12. Internal LoadBalancer example

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-api-internal
  namespace: demo-staging
  annotations:
    networking.gke.io/load-balancer-type: "Internal"
spec:
  type: LoadBalancer
  loadBalancerSourceRanges: ["192.0.2.10/32"]
  selector:
    app: demo-api
  ports:
    - name: http
      port: 80
      targetPort: 8080
~~~

This optional L4 exercise serves plaintext HTTP only. Replace the documentation address with an approved narrow client CIDR as seen by the load balancer. Verify controller-created firewall rules and any broader existing allows. Remove the L4 entry point before testing HTTPS-only access. Internal access still depends on VPC routes, firewall rules, health checks and permitted clients.

## 13. GKE Ingress

GKE Ingress can provision Google Cloud HTTP(S) load balancer resources. Ingress controllers, ingress classes, static IPs, TLS certificate options and BackendConfig features vary by cluster mode and supported release.

Avoid mixing controller-specific annotations from NGINX, GKE Ingress and Gateway implementations. Choose one supported controller per route.

## 14. Ingress example

Use a VPC-native cluster with HTTP load balancing enabled. Confirm an active regional proxy-only subnet in the same VPC, firewall access from the proxies and health checkers to TCP 8080, compatible network policies and NEG permissions. Verify the GKE Ingress class annotation before sync. Omitting it can provision an external frontend. Pre-stage the TLS Secret in demo-staging using the approved secret delivery system.

~~~yaml
apiVersion: cloud.google.com/v1
kind: BackendConfig
metadata:
  name: ingress-ready
  namespace: demo-staging
spec:
  healthCheck:
    type: HTTP
    port: 8080
    requestPath: /ready
---
apiVersion: v1
kind: Service
metadata:
  name: ingress-api
  namespace: demo-staging
  annotations:
    cloud.google.com/neg: '{"ingress":true}'
    cloud.google.com/backend-config: '{"ports":{"80":"ingress-ready"}}'
spec:
  selector: {app: demo-api}
  ports:
    - {name: http, port: 80, targetPort: 8080}
~~~

~~~yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: demo-api
  namespace: demo-staging
  annotations:
    kubernetes.io/ingress.class: "gce-internal"
    kubernetes.io/ingress.allow-http: "false"
spec:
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
                name: ingress-api
                port:
                  number: 80
~~~

Verify a private forwarding address, HTTPS only, healthy NEG endpoints and an HTTP 200 from the backend probe without redirects or authentication. Expose no sensitive data on /ready. Run Ingress and Gateway as separate exercises. GKE does not support using the same backend Service for both.

## 15. Gateway API

Gateway API provides GatewayClass, Gateway, HTTPRoute and policy attachment boundaries. It separates platform-managed listeners from application routes, supporting more explicit delegation than many legacy Ingress designs.

Confirm that the chosen GKE GatewayClass supports the desired internal/external load balancer, TLS certificate mechanism, traffic policies and cross-namespace routing.

## 16. Gateway API sample

Verify the GKE Gateway controller, standard-channel CRDs, accepted gke-l7-rilb class, regional proxy-only subnet and scoped firewall paths. Use a dedicated platform-ingress namespace and provision its gateway-api-tls Secret there. Both TLS Secrets must cover api.staging.example.internal. The listener admits HTTPRoutes only from the namespace selected by its immutable name label. Restrict route authors there.

~~~yaml
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata:
  name: internal-apps
  namespace: platform-ingress
spec:
  gatewayClassName: gke-l7-rilb
  listeners:
    - name: https
      protocol: HTTPS
      port: 443
      hostname: api.staging.example.internal
      tls:
        mode: Terminate
        certificateRefs:
          - kind: Secret
            name: gateway-api-tls
      allowedRoutes:
        kinds:
          - kind: HTTPRoute
        namespaces:
          from: Selector
          selector:
            matchLabels:
              kubernetes.io/metadata.name: demo-staging
~~~

Gateway does not infer the [Chapter 077](077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md) readiness probe. Configure the following policy on its dedicated Service and let the Gateway controller manage the NEG.

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: gateway-api
  namespace: demo-staging
spec:
  selector: {app: demo-api}
  ports:
    - {name: http, port: 80, targetPort: 8080}
---
apiVersion: networking.gke.io/v1
kind: HealthCheckPolicy
metadata:
  name: gateway-ready
  namespace: demo-staging
spec:
  targetRef:
    group: ""
    kind: Service
    name: gateway-api
  default:
    config:
      type: HTTP
      httpHealthCheck:
        portSpecification: USE_FIXED_PORT
        port: 8080
        requestPath: /ready
~~~

## 17. HTTPRoute sample

~~~yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  parentRefs:
    - name: internal-apps
      namespace: platform-ingress
      sectionName: https
  hostnames:
    - api.staging.example.internal
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /
      backendRefs:
        - name: gateway-api
          port: 80
~~~

Set APPROVED_PRIVATE_VIP from the allocated internal Gateway address in the approved inventory before the status check. Verify the GatewayClass controller identity independently. This gate requires current condition generations. Missing conditions require investigation of controller support and reconciliation before proceeding. The listener authorizes cross-namespace attachment. The backend is local to the route, so this design needs no ReferenceGrant. A cross-namespace backend would need controller support and permission from its target namespace.

~~~bash
set -euo pipefail
controller=$("${k[@]}" get gatewayclass gke-l7-rilb -o json |
  jq -ser 'if length != 1 then error("expected one JSON document") else .[0] end | .spec.controllerName | strings | select(length > 0)')
current78='def ok($kind; $gen):
  [.conditions[]? | select(.type == $kind)] | length == 1 and
  all(.[]; .status == "True" and
    .observedGeneration == $gen and ($gen | type) == "number");'
kubectl --kubeconfig="$KUBECONFIG" --context="$ctx" -n platform-ingress \
  get gateway internal-apps -o json |
  jq -se --arg vip "${APPROVED_PRIVATE_VIP:?}" "$current78"'if length != 1 then error("expected one JSON document") else .[0] end |
    .metadata.generation as $g |
    .metadata.name == "internal-apps" and .metadata.namespace == "platform-ingress" and
    .spec.gatewayClassName == "gke-l7-rilb" and
    any(.spec.listeners[]?; .name == "https" and .port == 443 and .protocol == "HTTPS" and
      .hostname == "api.staging.example.internal" and .tls.mode == "Terminate") and
    (.status | ok("Accepted"; $g) and ok("Programmed"; $g) and
      any(.addresses[]?; .value == $vip) and
      any(.listeners[]?; .name == "https" and ok("Accepted"; $g) and
        ok("ResolvedRefs"; $g)))'
"${k[@]}" get httproute demo-api -o json |
  jq -se --arg owner "$controller" "$current78"'if length != 1 then error("expected one JSON document") else .[0] end |
    .metadata.generation as $g |
    .metadata.name == "demo-api" and .metadata.namespace == "demo-staging" and
    .spec.hostnames == ["api.staging.example.internal"] and
    (.spec.rules | length == 1) and (.spec.rules[0].backendRefs | length == 1) and
    (.spec.rules[0].backendRefs[0] | .name == "gateway-api" and .port == 80 and
      (.namespace // "demo-staging") == "demo-staging" and (.kind // "Service") == "Service" and
      (.group // "") == "" and (.weight // 1) > 0) and
    any(.status.parents[]?; (.parentRef.kind // "Gateway") == "Gateway" and
      (.parentRef.group // "gateway.networking.k8s.io") == "gateway.networking.k8s.io" and .controllerName == $owner and
      .parentRef.name == "internal-apps" and .parentRef.namespace == "platform-ingress" and
      .parentRef.sectionName == "https" and ok("Accepted"; $g) and ok("ResolvedRefs"; $g))'
"${k[@]}" get healthcheckpolicy gateway-ready -o json |
  jq -se 'if length != 1 then error("expected one JSON document") else .[0] end | .metadata.namespace == "demo-staging" and .spec.targetRef.kind == "Service" and
    .spec.targetRef.group == "" and .spec.targetRef.name == "gateway-api" and
    .spec.default.config.type == "HTTP" and
    (.spec.default.config.httpHealthCheck | .portSpecification == "USE_FIXED_PORT" and
      .port == 8080 and .requestPath == "/ready")'
~~~

Check current observed generations. Require Gateway Accepted and Programmed, listener readiness and the intended route parent with Accepted and ResolvedRefs true. The policy check compares configuration only. Inspect policy attachment, match paths, certificate references, backend health and permitted traffic separately.

## 18. TLS, certificates and DNS

Use approved certificate issuance and renewal, managed certificates where supported, or a compatible cert-manager workflow. Verify hostname, trust chain, expiration, frontend certificate attachment and backend encryption requirements.

Both L7 examples terminate TLS at the proxy and use HTTP to the backend. If backend encryption is required, stop until the application and controller support the reviewed encrypted path. From an authorized same-region VPC client, set APPROVED_PRIVATE_VIP to the verified internal address and STAGING_CA to the trusted CA bundle.

~~~bash
host=api.staging.example.internal
status=$(curl --silent --show-error --noproxy '*' --connect-timeout 5 --max-time 15 \
  --cacert "${STAGING_CA:?}" --resolve "$host:443:${APPROVED_PRIVATE_VIP:?}" \
  --output /dev/null --write-out '%{http_code}' "https://$host/ready")
[[ $status == 200 ]]
~~~

Repeat without --resolve after the private DNS change and verify that the hostname points to the intended frontend. DNS propagation and health checks can delay a successful load balancer rollout. Monitor certificate expiry and load balancer target health independently.

## 19. Persistent Disk CSI

Compute Engine Persistent Disk CSI provisions block volumes for supported GKE workloads. Zonal and regional disk capabilities differ, and access mode semantics depend on disk type and driver support.

~~~bash
"${k[@]}" get csidrivers
"${k[@]}" get storageclasses
"${k[@]}" get pvc
~~~

These examples mount filesystems. Persistent Disk is block-backed, while a raw block consumer would use volumeMode Block and volumeDevices. Replace every tools image with a reviewed nonroot image containing sleep and checksum utilities. Verify driver availability, quota, permissions and budgets before each stage. The sleep command ends after an hour and the Deployment restarts the container. Complete each checksum test within the window and explicitly retire test Deployments afterward. Use unique names and stop if any existing resources would be adopted.

For critical databases, prefer application replication and tested backups over assuming a single disk can move transparently across zones.

## 20. Persistent Disk StorageClass

~~~yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: pd-balanced-staging
provisioner: pd.csi.storage.gke.io
parameters:
  type: pd-balanced
reclaimPolicy: Retain
volumeBindingMode: WaitForFirstConsumer
allowVolumeExpansion: true
~~~

Validate encryption, topology, capacity, storage class parameter support and workload latency requirements. Retain does not replace backup.

## 21. PVC and single-writer example

~~~yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: demo-data-78
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: pd-balanced-staging
  resources:
    requests:
      storage: 20Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: disk-check-78
  namespace: demo-staging
spec:
  replicas: 1
  strategy: {type: Recreate}
  selector:
    matchLabels: {app: disk-check-78}
  template:
    metadata:
      labels: {app: disk-check-78}
    spec:
      nodeSelector: {workload_tier: applications}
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
            claimName: demo-data-78
~~~

ReadWriteOnce allows read-write mounting from one node and can allow multiple Pods there. Use one test writer and wait for it to terminate before replacement. Recreate is a rollout strategy, not a database fencing mechanism. With WaitForFirstConsumer, binding waits for a feasible consumer. Avoid setting nodeName directly. Inspect PVC events, Pod scheduling and PV node affinity. Coordinate GitOps health gates so a Pending PVC cannot block creation of its consumer.

## 22. Filestore CSI

Filestore provides shared NFS storage under supported GKE/Filestore configurations. Use it for appropriate RWX workloads, not as a universal replacement for block storage or database-native replication.

Plan Filestore instance tier, region/zone, VPC connectivity, NFS permissions, performance and cost. Verify support for dynamically provisioned Filestore CSI volumes and the required API/driver.

## 23. Filestore StorageClass illustration

~~~yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: filestore-staging
provisioner: filestore.csi.storage.gke.io
parameters:
  tier: BASIC_HDD
  network: vpc-gke-staging
reclaimPolicy: Retain
volumeBindingMode: Immediate
allowVolumeExpansion: false
~~~

This example uses [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md)'s custom VPC. Verify the Filestore API, driver, nonoverlapping service address space and node-to-NFS firewall path. Shared VPC requires separate host-project configuration. The Filestore CSI compatibility table lists GKE 1.33 as the minimum for the 100 GiB Basic HDD single-share option. Verify tier and location availability before creating this claim. Do not increase the request to 1 TiB automatically if provisioning fails. A sub-TiB instance still consumes 1 TiB of quota. Stop if unsupported or outside budget. Immediate binding can create billable storage before any Pod starts.

~~~yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: demo-shared-78
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  accessModes: [ReadWriteMany]
  storageClassName: filestore-staging
  resources:
    requests:
      storage: 100Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: files-check-78
  namespace: demo-staging
spec:
  replicas: 2
  strategy: {type: Recreate}
  selector:
    matchLabels: {app: files-check-78}
  template:
    metadata:
      labels: {app: files-check-78}
    spec:
      nodeSelector: {workload_tier: applications}
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            - topologyKey: kubernetes.io/hostname
              labelSelector:
                matchLabels: {app: files-check-78}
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
            claimName: demo-shared-78
~~~

Require two eligible nodes. Verify distinct node names and approved NFS ownership for UID/GID 10001. Check effective export permissions instead of relying solely on fsGroup. Write a unique test file from one Pod and compare its checksum from the other, then reverse roles. Avoid concurrent writes to the same file.

## 24. Backup, snapshots and restore

Use application-consistent backup for databases, CSI snapshots where supported, independently protected backup storage and a documented restore process. A crash-consistent snapshot does not necessarily satisfy application RPO/RTO.

For this Persistent Disk exercise, check snapshot CRDs, controller, CSI support and restore permissions. Stage the following objects separately. Quiesce the writer, flush data and save a checksum outside the volume. Create the class and snapshot first. Wait for readyToUse, check for errors, record the bound content and verify restoreSize before creating the new claim.

~~~yaml
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshotClass
metadata:
  name: disk-retain-78
driver: pd.csi.storage.gke.io
deletionPolicy: Retain
---
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshot
metadata:
  name: disk-checkpoint-78
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  volumeSnapshotClassName: disk-retain-78
  source:
    persistentVolumeClaimName: demo-data-78
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: demo-restored-78
  namespace: demo-staging
  annotations:
    argocd.argoproj.io/sync-options: Prune=confirm,Delete=confirm
spec:
  storageClassName: pd-balanced-staging
  accessModes: [ReadWriteOnce]
  dataSource:
    name: disk-checkpoint-78
    kind: VolumeSnapshot
    apiGroup: snapshot.storage.k8s.io
  resources:
    requests: {storage: 20Gi}
~~~

A local snapshot dataSource refers to a snapshot in the PVC namespace. Create a distinct validation Deployment from Section 21 with a new name, unique selector and matching labels, claimName demo-restored-78 and a read-only volume mount. This triggers delayed binding. Verify restored data against the external checksum without serving traffic. For isolation in a different namespace or cluster, use a tested backup import workflow. Measure recovery point against the last verified committed write and recovery time through application validation. Record encryption key dependencies and keep an independent backup.

## 25. GitOps ownership and prune safety

~~~text
Terraform:
  VPC, subnet, DNS, firewall, Cloud NAT, IAM, GKE
Platform Argo CD:
  shared Gateway, platform policy, StorageClass, VolumeSnapshotClass
Application Argo CD:
  Services, HTTPRoutes, Ingress, NetworkPolicy, PVC
GKE-managed controllers:
  managed GatewayClasses, load balancer reconciliation, CSI provisioning
~~~

Prune=confirm and Delete=confirm require explicit Argo CD confirmation for pruning and Application deletion respectively. They cannot stop direct Kubernetes deletion or namespace removal. Verify the live PV reclaim policy and snapshot content deletion policy. Retained disks, Filestore instances and snapshots continue to incur charges. Record resource IDs and an owner for separately approved cleanup after restore verification.

Do not allow app projects to alter shared cluster-wide networking/storage resources. Protect stateful resources against unsafe Argo CD pruning, and validate rollback behavior.

## 26. Observability and SLOs

Track DNS latency/error, Pod IP exhaustion, network drops, NAT port use, load balancer health, TLS expiry, Gateway route conditions, ingress 5xx, PVC provisioning time, CSI attach/mount failures, disk latency, Filestore NFS errors and backup success.

Correlate Cloud Logging, Cloud Monitoring, GKE events, load balancer logs, CSI controller logs and application traces. Alert on sustained user impact rather than transient controller reconciliation.

## 27. Lab A — Network baseline

1. Confirm GCP project, region and cluster context.
2. Inventory VPC, subnet and secondary ranges.
3. Verify private nodes and control-plane access.
4. Review firewall, Cloud NAT and Cloud DNS.
5. Record network dataplane and policy mode.
6. Archive redacted evidence.

**Pass:** network topology is documented and nonoverlapping.

## 28. Lab B — Pod IP capacity

1. Inspect Pod secondary range and maximum Pods per node.
2. Record current node and Pod counts.
3. Forecast pool scale-up requirements.
4. Simulate constrained pool capacity without exhausting production IPs.
5. Review relevant scheduler/GKE diagnostics.
6. Document expansion options.

**Pass:** address capacity is understood.

## 29. Lab C — Cluster DNS and Service discovery

1. Deploy synthetic API and Service.
2. Verify EndpointSlices and DNS records.
3. Resolve Service FQDN from test Pod.
4. Test namespace-specific resolution.
5. Simulate incorrect Service name.
6. Restore and record evidence.

**Pass:** DNS and Service errors can be distinguished.

## 30. Lab D — Private egress

1. Deploy synthetic network test Pod.
2. Test approved Google API access.
3. Test approved external endpoint if required.
4. Inspect Private Google Access, NAT and firewall.
5. Simulate restricted egress in isolated environment.
6. Restore authorized path.

**Pass:** private nodes can reach only required destinations.

## 31. Lab E — NetworkPolicy isolation

1. Confirm policy enforcement is active.
2. Deploy the isolated policy-api pair from Section 9 and two clients. Verify both can first reach /ready.
3. Apply allow-only policy to API.
4. Verify HTTP 200 from the labeled frontend and blocked TCP from the other client against the same resolved address.
5. Check DNS remains functional.
6. Revert test policy.

**Pass:** positive and negative enforcement tests pass.

## 32. Lab F — Internal LoadBalancer

1. Deploy synthetic HTTP workload.
2. Create internal LoadBalancer Service.
3. Inspect frontend IP and health checks.
4. Test from approved VPC client.
5. Confirm unapproved route is inaccessible.
6. Delete disposable Service and verify cleanup.

**Pass:** private service routing is functional.

## 33. Lab G — GKE Ingress

1. Review supported controller and internal ingress prerequisites.
2. Deploy synthetic backend Service.
3. Create reviewed Ingress.
4. Verify load balancer provisioning.
5. Check host, path, TLS, backend health and absence of an HTTP frontend.
6. Remove test resources safely.

**Pass:** controller-specific routing is understood.

## 34. Lab H — Gateway API

1. Confirm Gateway API CRDs and supported GatewayClass.
2. Create internal staging Gateway.
3. Attach HTTPRoute in authorized namespace.
4. Test hostname and path.
5. From a second disposable namespace outside the selector, test a route with a valid local backend. Require rejection by the listener and no traffic to that backend.
6. Restore policy and record conditions.

**Pass:** route delegation is enforced.

## 35. Lab I — TLS rotation

1. Deploy approved test certificate.
2. Verify chain, hostname and expiry.
3. Rotate certificate in staging.
4. Confirm load balancer/controller update.
5. Validate backend readiness.
6. Document monitoring and rollback.

**Pass:** TLS rotation does not expose plaintext secrets.

## 36. Lab J — Persistent Disk CSI

1. Verify driver and StorageClass.
2. Create disposable PVC and consuming Pod.
3. Record PV, disk type and zone.
4. Write synthetic data/checksum.
5. Restart Pod and verify persistence.
6. Record reclaim and backup behavior.

**Pass:** block storage is persistent.

## 37. Lab K — Zonal disk failure

1. Record disk and Pod zone.
2. Stop the test writer, verify detachment and use a replacement consumer restricted to a different zone.
3. Observe Pending scheduling/attach event.
4. Inspect CSI controller and scheduler.
5. Restore compatible placement.
6. Verify data integrity.

**Pass:** zonal storage failures are diagnosable.

## 38. Lab L — Filestore RWX

1. Confirm Filestore API and CSI driver support.
2. Provision approved staging Filestore volume.
3. Mount in two synthetic Pods.
4. Test shared read/write and NFS permissions.
5. Inspect network path and performance.
6. Clean up within approved data retention policy.

**Pass:** RWX behavior matches workload requirements.

## 39. Lab M — Filestore network incident

1. Record Filestore IP, tier and VPC path.
2. Simulate isolated NFS connectivity failure.
3. Observe mount errors.
4. Inspect firewall, routing and DNS.
5. Restore approved access.
6. Verify shared data consistency.

**Pass:** NFS dependency failures can be isolated.

## 40. Lab N — Backup and isolated restore

1. Generate synthetic stateful dataset.
2. Perform supported backup/snapshot.
3. Record restore point and checksum.
4. Restore into the distinct Section 24 PVC with an isolated verification consumer.
5. Verify data/application consistency.
6. Measure RPO/RTO.

**Pass:** storage is recoverable.

## 41. Lab O — Integrated incident capstone

1. Deploy one HTTPS path and a separate single-writer disk test workload.
2. Test an isolated policy failure, then restore and verify the network baseline.
3. Inject separate disk scheduling mismatch.
4. Correlate Cloud Monitoring, events and CSI logs.
5. Restore reviewed GitOps manifests.
6. Measure recovery and produce timeline.

**Pass:** network/storage recovery preserves data and security.

## 42. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Pods cannot schedule | Pod secondary IP shortage | Review alias IP capacity |
| 2 | Pod network unreachable | Dataplane/firewall | Inspect GKE network |
| 3 | Service NXDOMAIN | Wrong Service/namespace | Correct DNS target |
| 4 | Cluster DNS timeout | Upstream/network | Restore resolver path |
| 5 | Private API inaccessible | Endpoint/DNS/routing | Restore approved access |
| 6 | Private node egress fails | NAT/Private Google Access | Repair egress |
| 7 | NetworkPolicy ineffective | Selector mismatch, additive allow or legacy enforcement disabled | Inspect policies and dataplane |
| 8 | NetworkPolicy blocks traffic | Missing allowed path | Fix scoped policy |
| 9 | Internal LB Pending | Controller/IAM/quota | Inspect events |
| 10 | Internal LB unreachable | Firewall/route/health | Trace frontend |
| 11 | Ingress 404 | Host/path/class mismatch | Fix route |
| 12 | Ingress 502/503 | Backend readiness | Restore endpoints |
| 13 | Gateway route unattached | ParentRefs/allowedRoutes | Correct policy |
| 14 | TLS handshake failure | Cert/hostname | Restore certificate |
| 15 | PD PVC Pending | CSI/topology | Inspect provisioner |
| 16 | PD attachment fails | Zone/attachment limit | Restore compatible node |
| 17 | Filestore mount fails | NFS/VPC/permissions | Restore network/access |
| 18 | Backup restore inconsistent | App not quiesced | Use verified backup |

## 43. Runbook — GKE Pod networking outage

1. Confirm affected namespaces, nodes and zones.
2. Inspect GKE dataplane, Pod IP allocation and node health.
3. Review VPC firewall, routes, Cloud NAT and policy.
4. Test approved Pod-to-Pod and Pod-to-Service paths.
5. Restore networking through reviewed configuration.
6. Validate DNS, ingress and application SLO.
7. Document RCA.

## 44. Runbook — private API and DNS incident

1. Verify cluster status in Google Cloud.
2. Confirm operator identity and auth plugin.
3. Inspect endpoint mode, Cloud DNS and approved routes.
4. Test from management network.
5. Restore private connectivity without public exposure.
6. Verify kubectl and Argo CD.
7. Record preventive actions.

## 45. Runbook — ingress or Gateway failure

1. Identify host, Service, Gateway/Ingress and frontend.
2. Inspect route conditions, controller and backend health.
3. Check firewall, health checks, DNS and TLS.
4. Restore approved GitOps revision.
5. Validate authorized routes and HTTPS.
6. Measure recovery time.
7. Archive logs and evidence.

## 46. Runbook — Persistent Disk CSI failure

1. Identify PVC/PV, disk type and zone.
2. Inspect CSI logs, scheduler and attachment events.
3. Preserve data; do not delete PVC/PV blindly.
4. Restore compatible node/zone or recover from backup.
5. Verify checksum and application consistency.
6. Record RPO/RTO and affected SLO.
7. Update topology safeguards.

## 47. Runbook — Filestore CSI and NFS outage

1. Identify Filestore instance, tier, IP and VPC.
2. Check NFS path, firewall and mount options.
3. Inspect CSI events and storage quota.
4. Restore network and access.
5. Validate shared read/write and permissions.
6. Verify data integrity and application SLO.
7. Record incident and cost impact.

## 48. Evidence template

~~~text
Change/incident ID:
GCP project, region and GKE cluster:
VPC, node subnet, Pod/Service secondary ranges:
GKE dataplane and NetworkPolicy mode:
Private endpoint, DNS and Cloud NAT:
Internal/external LB frontend and health:
Ingress/GatewayClass/HTTPRoute:
TLS certificate and owner:
Persistent Disk CSI and PVC/PV topology:
Filestore CSI tier, VPC and access:
Backup restore point, checksum and RPO/RTO:
Terraform and Argo CD revision:
Cloud Monitoring and alert evidence:
Measured recovery, owner and approval:
~~~

## 49. Scored readiness assessment

| Domain | Points | Evidence |
| --- | ---: | --- |
| VPC-native networking and private access | 20 | IP, DNS, egress tests |
| Network isolation | 15 | Positive/negative policy tests |
| Ingress, Gateway and TLS | 20 | Internal routing and certificates |
| Persistent Disk CSI | 15 | Provisioning and zonal recovery |
| Filestore CSI | 10 | RWX and NFS recovery |
| Backup and restore | 10 | Data integrity and RPO/RTO |
| GitOps, monitoring and runbooks | 10 | Evidence and recovery |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: unintended public exposure, unenforced required isolation, lost data during testing, missing backup, or unsafe GitOps pruning of stateful resources.

## 50. Final acceptance checklist

- [ ] VPC-native Pod/Service secondary ranges validated.
- [ ] Private GKE control-plane access verified.
- [ ] Private node egress and Cloud DNS tested.
- [ ] Cluster DNS and Service discovery validated.
- [ ] NetworkPolicy enforcement tested positively and negatively.
- [ ] Internal LoadBalancer and Ingress verified.
- [ ] Gateway API routing and namespace delegation tested.
- [ ] TLS issuance, renewal and monitoring validated.
- [ ] Persistent Disk CSI topology and persistence verified.
- [ ] Filestore CSI RWX and NFS access tested.
- [ ] Application-consistent backup and isolated restore passed.
- [ ] Terraform and Argo CD ownership documented.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five SRE runbooks validated.
- [ ] Operational readiness signed off.

## 51. Knowledge check

1. How do GKE node, Pod and Service IP ranges differ?
2. Why does Pod secondary range size affect node autoscaling?
3. Which resolver provides Service discovery and how does it differ from VPC zone management?
4. Why does a NetworkPolicy need a supported enforcing dataplane?
5. How does Gateway API delegation differ from traditional Ingress?
6. Why must internal load balancers still be protected by firewall rules?
7. What makes Persistent Disk topology important for stateful workloads?
8. When is Filestore more appropriate than Persistent Disk?
9. Why is a snapshot not always an application-consistent backup?
10. How can GitOps pruning threaten persistent data?

**Answer guide**

1. Nodes use primary addresses, Pods use alias blocks and Services use virtual addresses.
2. Each new node needs an allocatable block even when existing nodes have unused Pod IPs.
3. Inspect the cluster DNS provider. Cloud DNS can serve both cluster discovery and separate VPC zones.
4. An API object alone cannot filter packets. Test the enforcing dataplane.
5. Gateway listeners delegate attachment to eligible routes. Ingress combines routing and frontend configuration.
6. Private reachability still needs source restrictions, health checks and application authorization.
7. A zonal disk constrains eligible nodes even when another zone has spare capacity.
8. Filestore suits clients needing shared NFS semantics across nodes.
9. A snapshot can capture incomplete transactions or inconsistent state across volumes.
10. Removing a managed claim can trigger backing storage deletion. Protect both the claim and underlying resource.

## 52. References

- [GKE VPC-native clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/alias-ips)
- [Kubernetes EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [GKE network isolation and private nodes](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/latest/network-isolation)
- [GKE Dataplane V2](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/dataplane-v2)
- [GKE NetworkPolicy](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/network-policy)
- [GKE internal load balancers](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/internal-load-balancing)
- [GKE Ingress](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/ingress)
- [GKE Gateway API](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/gateway-api)
- [GKE Persistent Disk CSI](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/gce-pd-csi-driver)
- [GKE Filestore CSI](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/filestore-csi-driver)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes Gateway API](https://gateway-api.sigs.k8s.io/docs/introduction/)
- [Kubernetes Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Argo CD sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [Internal Ingress](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/internal-load-balance-ingress)
- [Deploy GKE Gateways](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/deploying-gateways)
- [Gateway health policies](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/configure-gateway-resources)
- [Gateway TLS](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/secure-gateway)
- [GKE Service discovery](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-service-discovery)
- [Ingress BackendConfig](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/ingress-configuration)
- [GKE snapshots](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/persistent-volumes/volume-snapshots)
- [Volume access and reclaim](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [GatewayClass capabilities](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/gatewayclass-capabilities)
- [Filestore tier limits](https://docs.cloud.google.com/filestore/docs/service-tiers)

---

[Chapter 077](./077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md) · [Chapter 079](./079-gke-security-workload-identity-federation-observability-upgrade-operations.md)
- [jq input handling and slurp mode](https://jqlang.org/manual/)

---

[← Previous · 077](077-gke-node-pools-autoscaling-scheduling-production-capacity-management.md) · [GitOps index](../README.md) · [Next · 079 →](079-gke-security-workload-identity-federation-observability-upgrade-operations.md)
