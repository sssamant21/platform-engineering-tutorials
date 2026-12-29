# Chapter 008 — kubeadm Cluster Installation

**Track:** Kubernetes Administration · **Part:** 02 — Cluster Installation and Setup · **Level:** Intermediate–Advanced · **Status:** Draft — lab execution pending

## 1. Learning objectives

By the end of this chapter, you should be able to:

1. Describe what `kubeadm` installs and what it deliberately does not manage.
2. Plan a Linux-based control-plane and worker-node installation, including version, networking, security, and host prerequisites.
3. Configure containerd, the kubelet, and Linux kernel networking requirements.
4. Bootstrap a single-control-plane cluster with `kubeadm init` and join a worker with `kubeadm join`.
5. Install and verify a compatible CNI plugin.
6. Diagnose common installation failures using `kubeadm`, `kubectl`, `journalctl`, and CRI tools.
7. Understand the limitations of a single-control-plane lab and the additional requirements for HA production design.

## 2. Architecture and installation flow

| Stage | Where it runs | Evidence before moving on |
|---|---|---|
| Prepare Linux and containerd | Both VMs | Distinct identities, routed addresses, working CRI and compatible packages |
| Initialize the cluster | Control plane | kubelet starts static Pods and the API becomes ready |
| Install the Pod network | Control plane through the API | Flannel runs and the control-plane node becomes Ready |
| Join the cluster | Worker | The worker trusts the API server CA and obtains a kubelet identity |
| Test traffic | Control plane through kubectl | A client Pod resolves a Service name and receives an HTTP response |

A useful diagnostic distinction is that the initial control-plane static Pods use host networking. The API can therefore respond before a Pod network exists. An application Pod needs a working network sandbox before its containers can start.

`kubeadm` bootstraps a Kubernetes cluster using upstream conventions. It does **not** provision virtual machines, operating systems, a production load balancer, storage classes, a CNI implementation, application ingress, or an observability stack.

A typical kubeadm control plane uses static Pods under `/etc/kubernetes/manifests`, with kubelet supervising them. The local etcd data directory is commonly `/var/lib/etcd`.

## 3. Lab design and prerequisites

### 3.1 Lab topology

This is a **disposable two-VM Linux lab**, not a kind cluster. Windows PowerShell can be your operator terminal, but the installation commands below run **inside Ubuntu Linux VMs** using Bash.

| Host | Role | Example IP | Minimum suggested lab resources |
|---|---|---|---|
| `k8s-cp01` | Control plane | `192.168.56.10` | 2 vCPU, 4 GiB RAM |
| `k8s-worker01` | Worker | `192.168.56.11` | 2 vCPU, 4 GiB RAM |

**Addresses are illustrative.** Replace them with reachable addresses on your actual isolated VM network. Allow additional resources for workloads and image pulls. Both nodes need stable IP connectivity and correct DNS/time configuration.

### 3.2 Supported environment

Use clean Ubuntu LTS VMs with systemd, cgroup v2, sudo access and no existing Kubernetes or custom containerd deployment. Take clean VM snapshots first. This walkthrough assumes IPv4, the standard containerd socket and Flannel with the bridge delegate. It uses example hostnames throughout. Assign those names or consistently substitute your own.

On **both VMs**, open an interactive Bash session as your regular user. Use the same session on each machine throughout. Run one block at a time and stop on unexpected errors. Select a supported minor from the release page and verify compatibility with containerd, cri-tools and a specific Flannel release before starting.

```bash
set -o pipefail
read -r -p 'Approved Kubernetes minor (format v1.NN): ' K8S_MINOR
[[ "$K8S_MINOR" =~ ^v1\.[0-9]+$ ]] || { echo 'Invalid minor format' >&2; unset K8S_MINOR; }
CP_IP=192.168.56.10
WORKER_IP=192.168.56.11
POD_CIDR=10.244.0.0/16
SERVICE_CIDR=10.96.0.0/12
```

Replace both IPs before use. These example networks are disjoint. Check them against every VM, VPN and host route. A valid format alone does not establish release support. Record the minor, exact package versions, architecture, node addresses, CNI release and manifest digest in your lab notes.

### 3.3 Required network connectivity

At minimum, confirm the required control-plane and node traffic for your deployment, including API server TCP 6443, kubelet TCP 10250, and CNI-specific inter-node traffic. etcd ports 2379–2380 are relevant for control-plane members but should **not** be exposed publicly. Other ports depend on NodePort, control-plane architecture, and your CNI.

See the official port reference: https://kubernetes.io/docs/reference/networking/ports-and-protocols/

**Security:** Restrict management and control-plane access to trusted networks. Do not disable firewalls globally as a troubleshooting shortcut.

## 4. Preflight checks on both Linux VMs

Run the following on **each VM**:

```bash
hostnamectl
ip -brief address
ip route
free -h
df -h /
uname -r
timedatectl status
getent hosts k8s-cp01
getent hosts k8s-worker01
ip -brief link
sudo cat /sys/class/dmi/id/product_uuid
stat -fc %T /sys/fs/cgroup
```

**Expected:** distinct hostnames, correct IP routing, sufficient CPU/RAM/disk, synchronized clocks, and resolvable peer hostnames. If internal DNS is unavailable, use approved host records on both VMs.

Check that MAC addresses and product UUIDs differ between clones. Keep identifiers private. Expect `cgroup2fs`. Check the default route as well as the route to the peer. The API advertise address does not set the kubelet node IP or the Flannel interface. Verify that the route to the peer selects the intended source IP, especially with separate NAT and host-only adapters. If the wrong interface is selected, correct routing or use a single suitable lab interface before proceeding.

```bash
ip route get "$CP_IP"
ip route get "$WORKER_IP"
ping -c 2 "$CP_IP"
ping -c 2 "$WORKER_IP"
```

ICMP may be blocked; use approved TCP checks if needed. Ensure each VM can access approved package repositories and image registries, or use an approved offline mirror.

## 5. Lab A — Configure Linux networking and containerd

### Step A1 — Disable swap for this lab

Kubelet's swap behavior depends on configuration and version. This lab uses the simpler, broadly compatible no-swap setup.

```bash
free -h
swapon --show
# Stop if RAM cannot accommodate the active swap contents.
sudo swapoff -a
swapon --show
```

**Expected:** no active swap. For persistence across reboot, review `/etc/fstab` and disable only the VM's swap entry using your image-management process. Do **not** blindly edit or delete unrelated fstab entries.

### Step A2 — Enable kernel modules and sysctl settings

This IPv4 lab assumes Flannel’s bridge delegate and kube-proxy in `iptables` mode. Flannel requires `br_netfilter` and `net.bridge.bridge-nf-call-iptables=1` for that combination and for the bridge with IPVS. Since Kubernetes 1.30, kubeadm skips this check. Verify the settings yourself before joining nodes. For an nftables proxy or another delegate, check the selected release’s prerequisites before applying these settings. Inspect existing files before writing. Stop if either file contains settings you need to preserve. A built-in kernel feature may be absent from `lsmod`, so verify the effective settings too.

```bash
cat <<'EOF' | sudo tee /etc/modules-load.d/k8s.conf
overlay
br_netfilter
EOF

sudo modprobe overlay
sudo modprobe br_netfilter

cat <<'EOF' | sudo tee /etc/sysctl.d/99-kubernetes-cri.conf
net.bridge.bridge-nf-call-iptables = 1
net.ipv4.ip_forward = 1
EOF

sudo sysctl -p /etc/sysctl.d/99-kubernetes-cri.conf
lsmod | grep -E 'overlay|br_netfilter'
sysctl net.ipv4.ip_forward net.bridge.bridge-nf-call-iptables
```

**Expected:** both sysctl values are 1 and the required kernel features are available. For an IPv6 bridge using the same proxy modes, also check `net.bridge.bridge-nf-call-ip6tables=1`. CNI implementations may have additional requirements; do not assume these settings are sufficient for every dataplane.

### Step A3 — Install containerd

On Ubuntu, install containerd from an approved compatible package source:

```bash
sudo apt-get update
sudo apt-get install -y containerd
containerd --version
```

If your distribution's `containerd` package is incompatible with the selected Kubernetes release, stop and use the vendor-approved repository/package rather than mixing arbitrary packages.

On a fresh VM, preserve the package configuration if present. Generate defaults only when the file is absent. Inspect the active file for disabled CRI plugins and custom registry settings before editing.

```bash
sudo mkdir -p /etc/containerd
if sudo test -f /etc/containerd/config.toml; then
  sudo cp --no-clobber /etc/containerd/config.toml /etc/containerd/config.toml.pre-ch008
else
  containerd config default | sudo tee /etc/containerd/config.toml >/dev/null
fi
sudoedit /etc/containerd/config.toml
```

For this systemd lab set `SystemdCgroup = true` in the default runc options table. Match the **configuration format** in the file. Edit the existing entry if present. Duplicate TOML tables or keys can prevent startup.

| Typical runtime and format | runc options table |
|---|---|
| containerd 1.x, config v2 | `[plugins."io.containerd.grpc.v1.cri".containerd.runtimes.runc.options]` |
| containerd 2.x, config v3 | `[plugins."io.containerd.cri.v1.runtime".containerd.runtimes.runc.options]` |

Use a runtime supported by your selected kubelet. Older runtimes can lack the CRI RuntimeConfig RPC. Ensure CRI is enabled. Check the effective configuration and service before continuing.

```bash
sudo containerd config dump | grep -E 'SystemdCgroup|disabled_plugins'
sudo systemctl enable --now containerd
sudo systemctl restart containerd
sudo systemctl is-active containerd
sudo test -S /run/containerd/containerd.sock
```

### Step A4 — Distinguish a running daemon from a working CRI

A socket only indicates a potential connection. A successful crictl request verifies that this client can reach the specified CRI endpoint. Inspect RuntimeReady separately and verify the kubelet uses that socket once the node starts. Run the check in Lab B after installing cri-tools. Before CNI installation, `NetworkReady` can be false even when `RuntimeReady` is true.

## 6. Lab B — Install kubeadm, kubelet, and kubectl

On **both VMs**, use the minor selected in section 3. Stop if an existing Kubernetes repository or package installation needs preserving. Inspect the downloaded signing key and verify its fingerprint against an independently trusted distribution record before installing it.

```bash
repo="https://pkgs.k8s.io/core:/stable:/${K8S_MINOR:?Set K8S_MINOR in section 3}/deb/"
sudo apt-get update
sudo apt-get install -y ca-certificates curl gpg openssl
keydir=$(mktemp -d) &&
  curl -fsSL "${repo}Release.key" -o "${keydir:?Missing private directory}/Release.key" &&
  gpg --show-keys --fingerprint "$keydir/Release.key"
```

After verification, scope the key to this repository. Review available package versions and choose a full Debian version present for all three Kubernetes tools on both hosts.

```bash
sudo install -d -m 0755 /etc/apt/keyrings &&
  test -s "${keydir:?Check the verified key directory}/Release.key" &&
  gpg --dearmor -o "$keydir/kubernetes.gpg" "$keydir/Release.key" &&
  sudo install -m 0644 "$keydir/kubernetes.gpg" /etc/apt/keyrings/kubernetes-apt-keyring.gpg &&
  printf 'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] %s /\n' "$repo" |
  sudo tee /etc/apt/sources.list.d/kubernetes.list &&
  sudo apt-get update &&
  apt-cache madison kubelet kubeadm kubectl &&
  apt-cache policy cri-tools kubernetes-cni
```

```bash
read -r -p 'Exact shared Debian package version including suffix: ' pkg
if [[ "$pkg" == "${K8S_MINOR#v}."* && "$pkg" =~ ^1\.[0-9]+\.[0-9]+-[0-9][0-9.]*$ ]]; then
  sudo apt-get install -y "kubelet=$pkg" "kubeadm=$pkg" "kubectl=$pkg" cri-tools kubernetes-cni &&
    sudo apt-mark hold kubelet kubeadm kubectl
else
  echo 'Version does not match the selected minor. Stop here.' >&2
fi
```

The example accepts stable Debian versions such as 1.35.1-1.1. Choose an actual listed build. Stop on any failed step or a different package naming scheme. Check the installed versions and CRI response before bootstrap. Holding packages prevents incidental upgrades. Plan explicit patch maintenance.

```bash
sudo systemctl enable --now kubelet
K8S_VERSION=$(kubeadm version -o short)
printf 'Control-plane target: %s\n' "$K8S_VERSION"
kubelet --version
kubectl version --client
sudo crictl --runtime-endpoint unix:///run/containerd/containerd.sock info
for plugin in bridge host-local loopback portmap; do
  test -x "/opt/cni/bin/$plugin" || echo "Missing CNI executable: $plugin"
done
```

Stop for a version mismatch, missing plugin or failed runtime check. The kubelet can restart before init or join because its node configuration does not exist yet. An unavailable containerd endpoint is a separate issue.

## 7. Lab C — Initialize the control plane

**Run only on `k8s-cp01`.**

### Step C1 — Choose Pod CIDR and advertise address

Use a Pod network CIDR that does not overlap with host, VPN, VPC, or Service CIDRs. This lab uses `10.244.0.0/16` as an example. The CNI you install **must** support the selected CIDR and configuration.

```bash
sudo kubeadm config images list --kubernetes-version="${K8S_VERSION:?Check Lab B}" &&
  test "$(hostname -s)" = k8s-cp01 &&
  sudo kubeadm init \
  --kubernetes-version="${K8S_VERSION:?Check Lab B}" \
  --apiserver-advertise-address="${CP_IP:?Check section 3}" \
  --service-cidr="${SERVICE_CIDR:?Check section 3}" \
  --pod-network-cidr="${POD_CIDR:?Check section 3}" \
  --token-ttl=30m \
  --cri-socket=unix:///run/containerd/containerd.sock
```

Expect a successful initialization and a worker join command. Keep the output private. Use the token and CA hash in Lab E within 30 minutes. Avoid session recording, shared scrollback, Git and tickets. If init fails, inspect the first failure before attempting any retry.

### Step C2 — Configure kubectl for the Linux admin account

Keep `admin.conf` separate from any existing kubeconfig. This wrapper exists only in the current control-plane Bash session. It always supplies the dedicated file. Keep both this copy and the original private.

```bash
lab_dir=$(mktemp -d "$HOME/ch008.XXXXXXXX") &&
  sudo install -m 0600 -o "$(id -u)" -g "$(id -g)" /etc/kubernetes/admin.conf "$lab_dir/admin.conf"
k8lab() {
  kubectl --kubeconfig="${lab_dir:?Missing lab directory}/admin.conf" "$@"
}
k8lab config current-context
k8lab config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
k8lab get --raw=/readyz
k8lab get nodes -o wide
k8lab -n kube-system get pods -o wide
```

Verify your intended API endpoint and node name. Expect `ok` from the API when it is ready. The node may still report NotReady and CoreDNS can remain Pending until networking is available.

### Step C3 — Inspect static Pod manifests

```bash
sudo ls -l /etc/kubernetes/manifests/
k8lab -n kube-system get pods -o wide
sudo journalctl -u kubelet -n 60 --no-pager
```

**Expected:** manifests for kube-apiserver, kube-controller-manager, kube-scheduler, and etcd in a typical single-control-plane kubeadm setup.

## 8. Lab D — Install a compatible CNI

**Do not install an arbitrary “latest” CNI manifest.** Choose a version explicitly compatible with your Kubernetes release, kernel, containerd, and selected Pod CIDR.

For this lab, use a **reviewed, version-pinned Flannel manifest** from the official project release, after confirming its expected Pod CIDR is `10.244.0.0/16` and required inter-node UDP/VXLAN traffic is allowed.

Official project: https://github.com/flannel-io/flannel

On the control plane, save the release asset as `flannel-reviewed.yaml` in the current directory. Record the exact release URL and compare its SHA-256 with a trusted digest if available. A locally computed checksum alone cannot establish provenance. Review the complete YAML, including privileged containers, RBAC, host mounts, image tags, backend and interfaces. The checks below assume the common `kube-flannel` namespace and `kube-flannel-ds` DaemonSet. Adapt both names if your release differs.

```bash
sha256sum flannel-reviewed.yaml
grep -nE 'Network|Backend|image:|namespace:|kind: DaemonSet' flannel-reviewed.yaml
k8lab get nodes -o wide
```

Check that the configured network equals `$POD_CIDR`. Ensure no other Pod network is installed. After review, apply the file once and wait for the control-plane agent.

```bash
k8lab apply -f flannel-reviewed.yaml
k8lab -n kube-flannel rollout status daemonset/kube-flannel-ds --timeout=240s
k8lab wait --for=condition=Ready node/k8s-cp01 --timeout=240s
k8lab -n kube-system get pods -o wide
```

If the control-plane node stays NotReady, inspect Flannel events, the interface selected on multihomed VMs and the kubelet logs. Investigate CoreDNS scheduling separately. If its only blocker is lack of an eligible worker, proceed with the join and verify DNS afterward.

## 9. Lab E — Join the worker

### Step E1 — Verify discovery information on the control plane

Check the SHA-256 digest of the cluster CA public key against the `sha256:` value printed by init. Use a trusted channel to convey the verified digest and endpoint to the worker. The hash pins the expected CA. The temporary bootstrap token allows the worker to request credentials. Keep the token private.

```bash
(
  set -o pipefail
  digest=$(sudo openssl x509 -in /etc/kubernetes/pki/ca.crt -pubkey -noout |
    openssl pkey -pubin -outform DER |
    openssl dgst -sha256 -r) || { echo 'CA extraction failed. Stop.' >&2; exit 1; }
  hash=${digest%% *}
  [[ "$hash" =~ ^[0-9a-f]{64}$ ]] || { echo 'Invalid digest. Stop.' >&2; exit 1; }
  printf 'sha256:%s\n' "$hash"
)
```

Stop if the pipeline fails, produces no pin or differs from the trusted init output. A downstream digest process can hash an empty stream after a failed certificate read. The subshell checks all pipeline stages before displaying a pin.

If the original token expired, generate a short-lived replacement on the **control plane only**. Skip this block while the original is valid.

```bash
sudo kubeadm token create --ttl 15m --print-join-command
```

### Step E2 — Join on k8s-worker01 only

Check that the API port accepts a TCP connection from the worker. This check alone does not authenticate the endpoint.

```bash
hostname -s
timeout 5 bash -c 'exec 3<>"/dev/tcp/$1/6443"' _ "${CP_IP:?Check section 3}"
```

Confirm the hostname is `k8s-worker01` and the TCP command exits with status zero. Use a private terminal on this disposable VM. Reading the token silently keeps its value out of command history, but the expanded command arguments may still be visible to local administrators. Do not enable shell tracing.

```bash
(
  set +x
  read -r -p 'Verified CA hash including sha256: ' ca_hash
  read -rs -p 'Short-lived join token: ' token
  printf '\n'
  [[ "$(hostname -s)" == k8s-worker01 && "$ca_hash" =~ ^sha256:[0-9a-f]{64}$ && -n "$token" ]] || exit 1
  sudo kubeadm join "${CP_IP:?Check section 3}:6443" \
    --token "$token" \
    --discovery-token-ca-cert-hash "$ca_hash" \
    --cri-socket=unix:///run/containerd/containerd.sock
)
```

### Step E3 — Verify from k8s-cp01

```bash
k8lab wait --for=create node/k8s-worker01 --timeout=120s
k8lab wait --for=condition=Ready node/k8s-worker01 --timeout=240s
k8lab -n kube-flannel rollout status daemonset/kube-flannel-ds --timeout=240s
k8lab -n kube-flannel get daemonset kube-flannel-ds
k8lab -n kube-system rollout status deployment/coredns --timeout=240s
k8lab get nodes -o wide
k8lab -n kube-system get pods -o wide
```

Expect both nodes Ready, one ready Flannel agent per node and a completed CoreDNS rollout. Check node addresses against the VM network. The first wait checks registration. Stop if it times out. If the worker has not registered, inspect its kubelet logs. If it registered but remains NotReady, inspect its CNI agent and CRI conditions.

## 10. Lab F — Validate application scheduling and networking

On the control-plane VM:

```bash
k8lab create namespace ch008 &&
  ns_uid=$(k8lab get namespace ch008 -o jsonpath='{.metadata.uid}') &&
  test -n "$ns_uid"
```

Stop on failure. Keep the namespace UID in the control-plane session for cleanup.

```bash
k8lab -n ch008 create deployment web --image=nginx:stable --replicas=2
k8lab -n ch008 rollout status deployment/web --timeout=180s
k8lab -n ch008 expose deployment web --port=80 --target-port=80 --type=ClusterIP
k8lab -n ch008 get pods -o wide
k8lab -n ch008 get svc,endpointslices
```

**Expected:** two Ready replicas, usually scheduled to the worker because the control-plane node commonly has a NoSchedule taint. A Service and EndpointSlice objects should be present.

### Separate DNS resolution from HTTP routing

Inspect ready addresses first. Run an approved diagnostic image containing both `nslookup` and `wget`. The example uses BusyBox. Read the search list in the client Pod. With the default kubeadm cluster domain, the Service name is `web.ch008.svc.cluster.local.`. If the cluster domain differs, substitute the configured suffix. The final dot makes the DNS query absolute.

```bash
k8lab -n ch008 get endpointslices -l kubernetes.io/service-name=web -o yaml
k8lab -n ch008 run client --image=busybox:1.36 --restart=Never --command -- sleep 3600
k8lab -n ch008 wait --for=condition=Ready pod/client --timeout=180s
k8lab -n ch008 exec client -- cat /etc/resolv.conf
k8lab -n ch008 exec client -- nslookup web.ch008.svc.cluster.local.
k8lab -n ch008 exec client -- wget -T 10 -S -O - http://web/
```

Compare the DNS answer with the Service ClusterIP. The resolver address at the top of the output belongs to the DNS server. The HTTP request to `web` separately exercises short-name resolution in the application. Expect HTTP 200 and the NGINX welcome page.

Some BusyBox builds try several search suffixes for `nslookup web`. They can print the correct address alongside NXDOMAIN responses and exit with status 1. Use the absolute query above for the DNS check. If it succeeds but short-name HTTP fails, check the search list and client resolver behavior. If DNS fails, try the numeric Service IP to separate name resolution from transport. If the name resolves but HTTP fails, compare the Service selector, EndpointSlice addresses, container port and application logs.

```bash
web_ip=$(k8lab -n ch008 get service web -o jsonpath='{.spec.clusterIP}') &&
  k8lab -n ch008 exec client -- wget -T 10 -S -O - "http://${web_ip:?Missing ClusterIP}/"
```

This tests an internal request. Both web replicas and the client may share the worker. A passing request does not prove cross-node overlay connectivity or that both backends received traffic.

## 11. Troubleshooting runbook

| Failure | First evidence | Next checks |
|---|---|---|
| `kubeadm init` preflight failure | Exact preflight output | Swap, CPU/memory, port conflicts, kernel modules, CRI |
| CRI endpoint unavailable | `crictl info`, containerd status | Socket path, CRI plugin, cgroup driver |
| Kubelet repeatedly restarts before init | `journalctl -u kubelet` | Expected until kubeadm config exists |
| Control plane never becomes healthy | Static Pod status, kubelet logs | Image pulls, certificates, API advertise address, etcd |
| Node stays NotReady | Node conditions, CNI Pods | CNI installation, Pod CIDR, host networking |
| Worker join fails | `kubeadm join` output | Token expiry, CA hash, API TCP 6443, hostname conflict |
| CoreDNS Pending | Pod events | CNI availability, scheduling and resource constraints |
| Pod image pull fails | Pod events | Registry access, DNS, image reference, credentials |
| Service traffic fails | EndpointSlices, CoreDNS, CNI logs | Pod readiness, selector, network policy, firewall |

### Read-only diagnostic commands

```bash
sudo systemctl status containerd --no-pager
sudo systemctl status kubelet --no-pager
sudo journalctl -u kubelet -n 100 --no-pager
sudo crictl --runtime-endpoint unix:///run/containerd/containerd.sock ps -a
# The following commands require the control-plane session from C2.
k8lab get nodes -o wide
k8lab get pods -A -o wide
k8lab get events -A --sort-by=.metadata.creationTimestamp
k8lab -n kube-system get pods
```

On a broken control plane, `kubectl` may be unavailable; rely on host logs, static manifests, and CRI tools. Capture evidence before restarting services.

## 12. Common installation mistakes

- Selecting a Pod CIDR overlapping the VM subnet or VPN.
- Using a CNI version incompatible with the Kubernetes version.
- Forgetting to enable IP forwarding or required kernel modules.
- Running containerd with a cgroup driver inconsistent with kubelet.
- Treating the kubelet's pre-init restart loop as a cluster failure.
- Running `kubeadm init` on both nodes instead of using `kubeadm join` on the worker.
- Copying `admin.conf` broadly rather than using least-privilege user credentials.
- Exposing API server or etcd ports to the public internet.
- Assuming a two-node, single-control-plane lab is production highly available.

## 13. Production design considerations

A production kubeadm design needs substantially more than a successful `kubeadm init`:

1. **HA control plane:** multiple control-plane nodes, a stable API endpoint/load balancer, and a supported etcd topology.
2. **Quorum:** etcd voting-member placement across independent failure domains, with tested backup and restore.
3. **Node lifecycle:** OS patching, Kubernetes upgrades, cordon/drain, certificate rotation, and capacity planning.
4. **Security:** RBAC, least privilege, network policies, image provenance, secrets encryption, and audit logging.
5. **Networking:** supported CNI, DNS, ingress/load balancing, egress controls, and validated firewall rules.
6. **Storage:** CSI driver, storage classes, snapshot and backup policy, and recovery testing.
7. **Observability:** API server and etcd metrics, kubelet/runtime health, events, alerts, and application SLIs.
8. **Disaster recovery:** documented RPO/RTO and rehearsed cluster/API-state plus application-data recovery.

Do not convert this single-control-plane exercise into production simply by adding workers. Chapter 051 and Chapter 052 cover HA and etcd recovery in detail.

## 14. Rollback and cleanup — disposable VMs only

Collect redacted evidence while the API is available. From the control-plane session verify the server, both node names and the contents of the lab namespace.

```bash
k8lab config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
k8lab get nodes -o wide
k8lab -n ch008 get deployment,replicaset,pods,service
```

Only if the target is your two-VM lab and the namespace contains only your exercise, remove it before retiring either VM.

```bash
current_uid=$(k8lab get namespace ch008 -o jsonpath='{.metadata.uid}') &&
  test -n "$ns_uid" && test "$current_uid" = "$ns_uid" &&
  k8lab delete namespace ch008 --timeout=180s &&
  k8lab get namespace ch008 --ignore-not-found -o name
```

Require a successful exit from the entire chain and no name from the final read. A changed or missing UID stops cleanup. This is a preflight check and does not guard against concurrent replacement after the read. If deletion stalls, inspect namespace conditions and finalizers while the controllers are still running. Do not force removal.

For a clean rerun, power down both disposable VMs and revert both to their pre-lab snapshots or remove them in the hypervisor. Check the VM identities first. Restore only disks covered by those snapshots. Account separately for external storage and any exported credentials. If the API is unavailable, record the incomplete namespace check before retiring the lab.

**Why not use reset as rollback?** `kubeadm reset` makes a best-effort cleanup of local kubeadm state. It can remove a local stacked etcd member but leaves CNI configuration, network rules and user kubeconfigs. It cannot reconstruct the previous operating system or recover application data.

## 15. Acceptance checklist

- [ ] Verified VM OS, hostnames, IPs, clocks, and required network ports.
- [ ] Selected compatible Kubernetes, containerd, and CNI versions.
- [ ] Configured swap, kernel modules, IP forwarding, and containerd.
- [ ] Installed kubeadm, kubelet, and kubectl on both nodes.
- [ ] Initialized control plane on `k8s-cp01`.
- [ ] Inspected API server, scheduler, controller manager, and etcd static Pods.
- [ ] Installed reviewed version-pinned CNI and verified readiness.
- [ ] Joined worker using a valid token and CA hash.
- [ ] Verified both nodes `Ready`.
- [ ] Deployed application with two Ready replicas.
- [ ] Validated Service access and DNS inside the cluster.
- [ ] Captured logs/evidence and reverted disposable VM state.

## 16. Knowledge check

1. What does kubeadm configure, and what must an operator provide separately?
2. Why is containerd cgroup-driver alignment important?
3. Why can a kubeadm control-plane node remain NotReady before CNI installation?
4. Why is a `kubeadm join` token security-sensitive?
5. What does the CA discovery hash protect during worker bootstrap?
6. Why should Pod CIDRs not overlap existing host or VPN networks?
7. Why is a single-control-plane cluster unsuitable for critical production availability?
8. Why is `kubeadm reset` not equivalent to restoring a clean VM snapshot?
9. How would you distinguish CNI failure from container-runtime failure?
10. Which additional components are needed for a production-ready cluster?

### Answer guide

1. kubeadm prepares certificates, kubeconfigs and static Pod manifests, and bootstraps cluster components. You provide the hosts, runtime, packages and Pod network.
2. The kubelet and runtime need a consistent way to manage resource hierarchies. Conflicting cgroup managers can destabilize nodes under pressure.
3. The API can start on host networking while the runtime still reports that it cannot configure Pod networking.
4. A bootstrap token can authorize a node to request credentials. Keep it private and limit its lifetime.
5. The discovery hash pins the trusted CA public key so a worker can reject an unexpected cluster.
6. Overlapping ranges can send traffic intended for a VM or VPN through a Pod route instead.
7. Losing the only control-plane VM also loses access to its single local etcd voter. Extra workers cannot restore that quorum.
8. Reset leaves host and user state behind. A clean VM snapshot restores the captured disks to their earlier state.
9. If CRI calls fail, investigate the socket and runtime first. If the runtime responds but networking is unready, examine sandbox events, CNI binaries and agent logs.
10. Plan independent control-plane replicas, stable API routing, quorum, production networking, persistent storage, access controls, monitoring and tested recovery.

### Official references

- [Installing kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/install-kubeadm/)
- [Creating a kubeadm cluster](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/create-cluster-kubeadm/)
- [Container runtimes and cgroups](https://kubernetes.io/docs/setup/production-environment/container-runtimes/)
- [kubeadm init](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-init/)
- [Worker discovery and join](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-join/)
- [Bootstrap token lifecycle](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-token/)
- [Reset limitations](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-reset/)
- [Required ports](https://kubernetes.io/docs/reference/networking/ports-and-protocols/)
- [Debugging with crictl](https://kubernetes.io/docs/tasks/debug/debug-cluster/crictl/)
- [Version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [DNS troubleshooting](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
- [Flannel installation and prerequisites](https://github.com/flannel-io/flannel)
- [Supported Kubernetes releases](https://kubernetes.io/releases/)
- [kubeadm image configuration](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-config/)

## 17. Chapter status and next chapter

**Draft written; lab execution has not been independently verified.** Promote to **Lab Validated** after running the acceptance checklist and to **Complete** after technical review.

---

[← Previous · 007](007-kubernetes-local-lab-with-kind-and-minikube.md) · [Chapter index](../README.md) · [Next · Chapter 009 — Containerd, CNI and CoreDNS Configuration →](009-containerd-cni-and-coredns-configuration.md)
