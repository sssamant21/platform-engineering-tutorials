# Chapter 002 — Containers, Images and Container Runtimes

**Track:** Kubernetes Administration · **Part:** 01 — Kubernetes Fundamentals · **Level:** Beginner–Intermediate · **Status:** Draft (hands-on validation pending)

## 1. Objectives and outcomes

After this chapter, you should be able to:
1. Explain the relationship between an application process, container, image, registry, container runtime, and Kubernetes Pod.
2. Understand OCI image layers, tags, digests, namespaces, cgroups, and the container lifecycle.
3. Distinguish Docker Engine, containerd, CRI-O, OCI runtimes (such as runc), and the Kubernetes Container Runtime Interface (CRI).
4. Build and inspect a small container image and run it locally.
5. Load an image into a disposable kind cluster, deploy it using Kubernetes, and investigate runtime/image errors.
6. Apply safe image-pinning, supply-chain, resource, and cleanup practices.

## 2. Mental model: from source code to running workload

Follow one page from disk to a browser.

1. Docker builds an image from the Dockerfile and the files you copy into it. The image contains the page and NGINX, but no running server.
2. Docker starts a container from that image. NGINX listens on port 80 inside the container. Publishing a host port makes the page reachable from your browser.
3. In kind, the Kubernetes node runs inside a Docker container. Its own image store starts separately from the host store. You will copy your image into the node with `kind load docker-image`.
4. The scheduler assigns each Pod to a node. The kubelet uses CRI to ask the node runtime to prepare the Pod sandbox and start the containers. A common Linux implementation uses containerd and runc.

**Predict the outcome.** Would a successful Docker run guarantee that the same image can start in kind? Keep this question in mind until the missing-image exercise.

An **image** is a packaged, immutable-by-digest set of filesystem layers and metadata. A **container** is an isolated execution instance created from an image. A **Pod** is Kubernetes' smallest schedulable unit: one or more tightly coupled containers sharing a network namespace and selected storage resources.

**Important:** A container is not a virtual machine. Containers typically share the host kernel, while VMs have guest operating systems and a hypervisor boundary. Containers offer process isolation, not a universal security boundary.

## 3. Image internals

### 3.1 Image layers and copy-on-write

Image builds generally produce reusable read-only layers. A running container adds a writable layer for ephemeral changes. Recreating a container does not preserve that writable layer; persist required data through appropriate volumes or external services.

**Stop versus replace.** Stopping and starting the same Docker container retains its writable layer. Removing the container discards that layer. A Kubernetes container restart creates a fresh container even if the Pod UID stays the same. A mounted `emptyDir` survives that restart but ends with the Pod. Choose persistent storage when data must outlive the Pod.

### 3.2 Image reference anatomy

```text
registry.example.com/team/web:1.2.3
registry.example.com/team/web@sha256:<digest>
```

- **Registry** hosts images and manifests.
- **Repository** identifies the image.
- **Tag** is a mutable name; a registry operator may move it.
- **Digest** is a content-addressed reference to an image manifest or index; use a verified digest when reproducibility is required.
- **Multi-platform images** may use an image index that selects an architecture-specific manifest. The image index digest and selected platform manifest digest may differ.

Avoid assuming `latest` means newest, secure, or stable. A version tag can move too. Pin a verified digest when the exact artifact matters and update it intentionally.

### 3.3 OCI standards

The Open Container Initiative specifies formats and interfaces for images, runtimes, and distribution. OCI compliance improves interoperability but does not mean every runtime exposes identical features.

## 4. Runtime architecture: Docker vs containerd vs CRI-O

| Component | Responsibility | Kubernetes relationship |
|---|---|---|
| Docker CLI | Developer-facing commands to build/run/manage containers | Not the Kubernetes node runtime API |
| Docker Engine | Developer/host container management stack, commonly using containerd | Kubernetes no longer directly uses the legacy built-in dockershim |
| containerd | Container lifecycle, image management, snapshots and runtime integration | Common CRI implementation on Kubernetes nodes |
| CRI-O | Kubernetes-focused CRI implementation | Alternative to containerd |
| CRI | gRPC interface between kubelet and a runtime implementation | Enables kubelet/runtime interoperability |
| runc | Low-level OCI runtime that creates container processes | Often used beneath containerd or CRI-O |
| kubelet | Node agent that manages Pod lifecycle | Calls CRI to realize Pod containers |

**Version note:** Kubernetes removed the in-tree dockershim in v1.24. Docker Engine can still be used for local image builds and kind's node containers; that does **not** imply kubelet is speaking directly to Docker Engine. Special CRI adapters exist, but they are outside this introductory lab.

### 4.1 Linux isolation and resources

A Linux namespace controls what a process can see, such as network interfaces or process IDs. Containers in a normal Pod share networking, so they can use localhost and may collide if both bind the same address and port. A Kubernetes namespace such as `ch002` groups API objects. A containerd namespace such as `k8s.io` groups runtime metadata.

Linux control groups (cgroups) account for resource use and enforce limits. In the lab, each replica requests `25m` CPU (0.025 CPU) and `32Mi` memory. Together the two containers request 0.05 CPU and 64 MiB for scheduling. Each can be throttled at its `250m` CPU limit. Exceeding the `128Mi` memory limit can trigger an out-of-memory kill. These values illustrate the units and require measurement before reuse.

### 4.2 Node-level troubleshooting tools

- `kubectl`: API-level Pod status, events and logs.
- `crictl`: CRI-level images, containers, pods and logs; must be configured for the intended runtime endpoint.
- `ctr`: containerd debugging utility; low-level namespaces differ from Kubernetes concepts.
- `nerdctl`: Docker-like CLI for containerd.

Do **not** assume `docker ps` on a Kubernetes node lists all Kubernetes-managed containers. In kind, Docker shows the kind **node container**, while containerd runs the Pod containers *inside* that node.

## 5. Prerequisites and guardrails

This lab targets **PowerShell on Windows** with Docker Desktop, `kind`, and `kubectl`. Use an isolated local machine with available CPU, memory, and disk. Internet access is required for the base image unless it is cached. Commands are not intended for production clusters.

Use Docker Desktop with Buildx in Linux container mode with the Docker provider for kind. Keep one PowerShell session open, except for the second HTTP request. Run each step separately and stop on any error. Windows PowerShell can continue after a native executable fails, so check `$LASTEXITCODE` immediately if a result is unclear. Reserve ports 18080 and 18081. Use Docker Engine 28.0.0 or later for this lab. Docker documents that earlier versions could expose ports published to localhost to peers on the same network segment. The kind node image also needs network access unless cached.

Check the active Docker context and confirm it points to your disposable local engine before building anything.

```powershell
docker context show
docker version
docker info --format '{{.ServerVersion}}'
kind version
kubectl version --client
```

**Expected:** Versions display without daemon or authentication errors. If Docker is unavailable, start Docker Desktop. If a registry is blocked, follow your organization's approved mirror policy rather than bypassing it.

Start in a writable parent directory. Use a fresh folder so the Docker build context contains only lab files. If a name or tag exists, stop and inspect it. Never remove an existing resource to make room for this exercise.

```powershell
$priorPreference = $ErrorActionPreference
$ErrorActionPreference = 'Stop'
# Use a fresh PowerShell session. Close it after cleanup to drop the provider setting.
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Use a local Docker context without environment overrides' }
$env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
$labEndpoint = docker context inspect --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or !$labEndpoint -or $labEndpoint -notmatch '^(npipe:////[.]/pipe/|unix:///)') {
    throw 'Check the local Docker Desktop pipe or Unix socket before creating lab resources'
}
$labEndpoint
if ((Read-Host 'Verify the displayed endpoint belongs to your local Docker Desktop. Type LOCAL to continue') -cne 'LOCAL') {
    throw 'Local engine not confirmed'
}
$labEngine = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine) { throw 'Check Docker context' }
$names = @(docker ps -a --format '{{.Names}}')
if ($LASTEXITCODE -ne 0 -or $names -contains 'k8s-ch002-local') { throw 'Check containers' }
$images = @(docker image ls -q k8s-ch002-web:v1)
if ($LASTEXITCODE -ne 0 -or $images.Count) { throw 'Check image tag' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch002
Set-Location $folder.FullName
```

## 6. Hands-on Lab A — Build and inspect an image

### Step A1 — Write a tiny HTTP application

Create `index.html`:

```powershell
@'
<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Kubernetes Chapter 002</title></head>
<body><h1>Chapter 002: Containers and Images</h1></body>
</html>
'@ | Set-Content -Encoding utf8 .\index.html
```

Create a `Dockerfile`:

```powershell
@'
FROM nginx:stable-alpine
COPY index.html /usr/share/nginx/html/index.html
EXPOSE 80
'@ | Set-Content -Encoding ascii .\Dockerfile
```

`EXPOSE 80` documents the intended port. The `--publish` option in A3 sets up the host mapping. This lab uses a floating base-image tag for accessibility. In production, use an approved, scanned, digest-pinned base image and a documented update process.

### Step A2 — Build and inspect

Use the local builder for one platform matching the kind node. The `--load` option puts the result in the local Docker image store. Run by image ID with `--pull=never` so a missing local image stops the exercise. The base image may still require a download during the build.

```powershell
'kind.kubeconfig' | Set-Content -Encoding ascii .\.dockerignore
docker buildx build --load --tag k8s-ch002-web:v1 .
if ($LASTEXITCODE -ne 0) { throw 'Build failed. Inspect the build log before continuing.' }
$builtImage = docker image inspect k8s-ch002-web:v1 --format '{{.Id}}'
if ($LASTEXITCODE -ne 0 -or $builtImage -cnotmatch '^sha256:[0-9a-f]{64}$') { throw 'Check the local build result' }
$builtImage
docker image history k8s-ch002-web:v1
docker image ls k8s-ch002-web
```

**Expected:** A successful build, a `sha256:` image ID, image-history entries, and a local image listing. The image ID is not necessarily the same digest used to identify a pushed registry manifest.

### Step A3 — Run locally

Use a local Docker engine. Bind the host port to IPv4 loopback so the demo does not listen on every host interface. See [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) for the local-network caveat on engines older than 28.0.0.

```powershell
$localId = docker run --pull=never --detach --name k8s-ch002-local --publish 127.0.0.1:18080:80 $builtImage
if ($LASTEXITCODE -ne 0) { throw 'Check the container name and host port before testing HTTP' }
(Invoke-WebRequest http://127.0.0.1:18080 -UseBasicParsing).StatusCode
docker logs --tail 20 $localId
docker inspect $localId --format '{{.State.Status}}'
```

If NGINX is still starting, retry just the HTTP request. If it continues to fail, inspect the logs and port mapping.

**Expected:** HTTP `200` and status `running`. Open `http://127.0.0.1:18080` to view the page.

### Step A4 — Demonstrate container ephemerality

```powershell
docker exec $localId sh -c 'echo temporary > /tmp/lab-note'
if ($LASTEXITCODE -ne 0) { throw 'Cannot write the marker' }
docker restart $localId
if ($LASTEXITCODE -ne 0) { throw 'Restart failed' }
$marker = docker exec $localId cat /tmp/lab-note
$marker
if ($LASTEXITCODE -ne 0 -or $marker -cne 'temporary') { throw 'Check the lab file before replacement' }
$firstId = $localId
docker rm --force $firstId
if ($LASTEXITCODE -ne 0) { throw 'Check container removal' }
$localId = docker run --pull=never --detach --name k8s-ch002-local --publish 127.0.0.1:18080:80 $builtImage
if ($LASTEXITCODE -ne 0 -or !$localId -or $localId -ceq $firstId) { throw 'Replacement container identity not established' }
docker exec $localId sh -c 'test ! -e /tmp/lab-note && echo ephemeral-file-absent'
if ($LASTEXITCODE -ne 0) { throw 'Check the replacement container and its writable layer' }
```

**Expected:** The same container prints `temporary` after restart. The replacement prints `ephemeral-file-absent`. The newly created container has a new writable layer; data not persisted externally is gone. This example is deliberately about container-local data, not Kubernetes persistent volumes.

## 7. Hands-on Lab B — Use the image in Kubernetes

### Step B1 — Create and verify a disposable cluster

```powershell
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
$clusters = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $clusters -contains 'k8s-admin-ch002' -or (Test-Path $labConfig)) {
    throw 'Check kind and existing lab resources'
}
kind create cluster --name k8s-admin-ch002 --kubeconfig $labConfig --wait 120s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch002-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch002Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab config' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch002 @args
    if ($LASTEXITCODE -ne 0) { throw 'Check kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch002Kubectl get nodes
```

Confirm `kind-k8s-admin-ch002` and one Ready node named `k8s-admin-ch002-control-plane`. Keep the kubeconfig private. The helper passes that file and context to each cluster request. Docker and kind commands still depend on the local engine.

### Step B2 — Load the locally built image

```powershell
$tagId = docker image inspect --format '{{.Id}}' k8s-ch002-web:v1
if ($LASTEXITCODE -ne 0 -or !$builtImage -or $tagId -cne $builtImage) { throw 'The lab tag is missing or changed' }
kind load docker-image k8s-ch002-web:v1 --name k8s-admin-ch002
if ($LASTEXITCODE -ne 0) { throw 'Image import failed' }
Invoke-Ch002Kubectl create namespace ch002
```

kind imports the local image into the node runtime, so no registry push is required. In a multi-node cluster, kind normally loads to the cluster's nodes. This local-only technique is not a production image-distribution strategy.

### Step B3 — Create declarative Deployment and Service manifests

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ch002-web
  namespace: ch002
spec:
  replicas: 2
  selector:
    matchLabels:
      app: ch002-web
  template:
    metadata:
      labels:
        app: ch002-web
    spec:
      containers:
        - name: web
          image: k8s-ch002-web:v1
          imagePullPolicy: Never
          ports:
            - name: http
              containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: http
            periodSeconds: 5
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              cpu: 250m
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: ch002-web
  namespace: ch002
spec:
  selector:
    app: ch002-web
  ports:
    - name: http
      port: 80
      targetPort: http
  type: ClusterIP
'@ | Set-Content -Encoding ascii .\ch002-web.yaml

Invoke-Ch002Kubectl apply --dry-run=server -f .\ch002-web.yaml
Invoke-Ch002Kubectl apply -f .\ch002-web.yaml
Invoke-Ch002Kubectl -n ch002 rollout status deployment/ch002-web --timeout=180s
Invoke-Ch002Kubectl -n ch002 get pods -o wide
Invoke-Ch002Kubectl -n ch002 get 'deployment,service'
```

The dry run asks the API server to validate the objects without saving them. The Service selects Pods labeled `app: ch002-web`. Its `targetPort` and the HTTP readiness probe both resolve `http` to container port 80. A failing probe keeps a Pod out of normal Service traffic while NGINX starts.

**Expected:** Deployment reports **2/2** ready replicas and the Service exists. `imagePullPolicy: Never` is intentional for a preloaded, locally built image. **Do not copy that setting into a normal production Deployment** unless you explicitly manage node-local images.

### Step B4 — Verify traffic and image identity

In terminal 1, inspect both replicas before opening the tunnel. Wait for two ready endpoints in the EndpointSlice output.

```powershell
Invoke-Ch002Kubectl -n ch002 get pods -l app=ch002-web -o 'custom-columns=NAME:.metadata.name,IMAGE:.spec.containers[0].image,ID:.status.containerStatuses[0].imageID'
Invoke-Ch002Kubectl -n ch002 get endpointslices -l kubernetes.io/service-name=ch002-web -o yaml
Invoke-Ch002Kubectl -n ch002 port-forward --address 127.0.0.1 service/ch002-web 18081:80
```

In terminal 2:

```powershell
$response = Invoke-WebRequest http://127.0.0.1:18081 -UseBasicParsing
$response.StatusCode
$response.Content -match 'Chapter 002: Containers and Images'
```

Expect **200** and **True**. A 200 alone could come from the default NGINX page. Port-forward tests a single selected Pod and bypasses the Service IP. It does not exercise cluster DNS or balancing. Stop the tunnel with Ctrl+C and return to terminal 1.

Compare the requested image and runtime-reported ID for each Pod. Expect two nonempty IDs for the same loaded image on this node. A runtime can format identity differently from Docker. For a production audit, trace the approved registry digest and platform manifest through the build record.

### Step B5 — Inspect containerd inside the kind node

```powershell
docker exec k8s-admin-ch002-control-plane crictl images
docker exec k8s-admin-ch002-control-plane crictl ps
docker exec k8s-admin-ch002-control-plane ctr -n k8s.io images ls
```

**Expected:** Runtime-level image and container listings. Some kind node images may require an explicit `crictl --runtime-endpoint` or `--image-endpoint`; if so, inspect the node's runtime configuration before retrying. The `k8s.io` containerd namespace is a containerd concept, not a Kubernetes namespace.

Compare with:

```powershell
docker ps --filter name=k8s-admin-ch002
Invoke-Ch002Kubectl -n ch002 get pods
```

**Interpretation:** Docker lists the kind node container; Kubernetes lists Pods scheduled *within* that node.

## 8. Failure injection — ErrImageNeverPull and recovery

Use a **separate** failing Pod so the working Deployment stays healthy.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: missing-image
  namespace: ch002
spec:
  containers:
    - name: web
      image: example.invalid/does-not-exist:ch002
      imagePullPolicy: Never
'@ | Set-Content -Encoding ascii .\missing-image.yaml

Invoke-Ch002Kubectl apply -f .\missing-image.yaml
Invoke-Ch002Kubectl -n ch002 get pod missing-image
Invoke-Ch002Kubectl -n ch002 describe pod missing-image
Invoke-Ch002Kubectl -n ch002 get events --sort-by=.metadata.creationTimestamp
```

**Expected:** After scheduling, repeat the reads if necessary. The Pod can remain in phase `Pending` while its container reports the waiting reason `ErrImageNeverPull`. Find the event stating that the image is absent and the policy is Never. No registry download is attempted. `ImagePullBackOff` instead means a pull failed and retries are delayed. If you see it, inspect the admitted Pod spec, image and policy. An unscheduled Pod has not reached this check.

**Recovery exercise.** First remove the failed standalone Pod, then recreate it using the image already loaded in B2. Keep the policy unchanged so the image reference is the only variable. The new Pod has no Service label and will not receive web traffic.

```powershell
Invoke-Ch002Kubectl -n ch002 delete pod missing-image --timeout=90s
(Get-Content -Raw .\missing-image.yaml).Replace('example.invalid/does-not-exist:ch002','k8s-ch002-web:v1') |
    Set-Content -Encoding ascii .\restored.yaml
Invoke-Ch002Kubectl apply -f .\restored.yaml
Invoke-Ch002Kubectl -n ch002 wait --for=condition=Ready pod/missing-image --timeout=90s
Invoke-Ch002Kubectl -n ch002 delete pod missing-image --timeout=90s
Invoke-Ch002Kubectl -n ch002 rollout status deployment/ch002-web --timeout=180s
```

## 9. Troubleshooting decision table

| Symptom | First evidence | Next action |
|---|---|---|
| `ImagePullBackOff` | `kubectl describe pod` events | Verify registry DNS, network, image reference, credentials and rate limits |
| `ErrImageNeverPull` | Pull policy + node-local image inventory | Load image to node or use a reachable registry and appropriate policy |
| `CrashLoopBackOff` | `kubectl logs --previous` and events | Check application exit, config, permissions and probes |
| `OOMKilled` | Container `lastState`, memory limits | Investigate usage, limits and application memory behavior |
| Architecture mismatch | Runtime errors, image platform metadata | Build/pull image for the node architecture |
| `kubectl` healthy, node containers fail | Node conditions, kubelet logs, CRI endpoint | Investigate containerd/CRI-O, filesystem and resource pressure |
| Image build fails | Dockerfile/build output | Validate base image, syntax, registry access and disk capacity |

For a running lab replica, inspect current logs first. Previous logs are useful only if a prior container instance exists and the node still has its logs. A container that never started has no application logs.

```powershell
$pod = Invoke-Ch002Kubectl -n ch002 get pods -l app=ch002-web -o jsonpath='{.items[0].metadata.name}'
if (!$pod) { throw 'Check the Deployment and scheduling events' }
Invoke-Ch002Kubectl -n ch002 describe pod $pod
Invoke-Ch002Kubectl -n ch002 logs $pod -c web --tail=20
Invoke-Ch002Kubectl describe node k8s-admin-ch002-control-plane
```

## 10. Production practices and SRE runbook

### Image provenance and security

1. Build images in CI from reviewed Dockerfiles and controlled dependencies.
2. Use minimal, maintained base images and scan for known vulnerabilities.
3. Record provenance/SBOM where supported; sign and verify artifacts through your organization's policy.
4. Pin approved production images by digest when reproducibility is critical.
5. Run workloads as non-root where feasible; avoid privileged containers and unnecessary capabilities.
6. Keep secrets out of image layers, build arguments, logs and committed Dockerfiles.
7. Separate build permissions, registry-push permissions and runtime image-pull permissions.

### Runtime operational checks

On an incident, capture the exact cluster, namespace, Pod UID, node, image reference, image ID, timestamps and recent events. Determine whether the problem is image distribution, runtime creation, application startup or health checking **before** restarting components. Restarting containerd or kubelet on a production node may disrupt workloads and requires approved operational procedure.

### Resource and capacity considerations

Image pulls consume network bandwidth, disk and I/O; large images slow cold starts and autoscaling. Configure node image garbage collection, ephemeral storage alerts, registry availability monitoring and reasonable rollout surge parameters. Requests/limits must reflect measured workload behavior rather than arbitrary defaults.

## 11. Cleanup and rollback

Stop the tunnel. In terminal 1, verify the same Docker engine, node and local container. Only continue if these belong to this run. Deleting the cluster removes every workload on it.

```powershell
$currentEngine = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine -or $currentEngine -ne $labEngine) { throw 'Check Docker context' }
Invoke-Ch002Kubectl get nodes
$currentLocal = docker inspect --type container --format '{{.Id}}' k8s-ch002-local
if ($LASTEXITCODE -ne 0 -or !$localId -or $currentLocal -cne $localId) { throw 'Local container changed' }
docker inspect --type container --format '{{.Image}}' $localId
```

Expect `k8s-admin-ch002-control-plane` and the image ID saved in `$builtImage`. If setup failed partway through, inventory resources first and clean up only those you created.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch002-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch002 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Check kind cleanup' }
docker rm --force $localId
if ($LASTEXITCODE -ne 0) { throw 'Check local container' }
$tagId = docker image inspect --format '{{.Id}}' k8s-ch002-web:v1
if ($LASTEXITCODE -ne 0 -or !$builtImage -or $tagId -cne $builtImage) { throw 'The lab tag is missing or changed' }
docker image rm k8s-ch002-web:v1
if ($LASTEXITCODE -ne 0) { throw 'Check image dependencies' }
kind get clusters
docker ps -a --filter name=k8s-ch002-local
docker image ls k8s-ch002-web:v1
$ErrorActionPreference = $priorPreference
```

Confirm all three lab resources are absent. If kind left its private configuration file, verify the path and remove only that file with `Remove-Item -LiteralPath $labConfig`. Keep the source and manifests for review. Avoid broad Docker prune commands.

## 12. Acceptance checklist

- [ ] Docker, kind and kubectl versions checked.
- [ ] Local image built and inspected.
- [ ] Local container served HTTP 200.
- [ ] Container writable-layer ephemerality observed.
- [ ] Disposable kind cluster created and context verified.
- [ ] Image loaded into the node runtime.
- [ ] Two-replica Deployment reached 2/2 ready.
- [ ] Two ready backends observed and the forwarded Pod returned HTTP 200 with the custom page.
- [ ] CRI/containerd inspection performed.
- [ ] Missing image diagnosed from events and corrected Pod reached Ready.
- [ ] Local cluster and containers cleaned up.

## 13. Knowledge check

1. Why is an image not the same thing as a running container?
2. What is the difference between an image tag, image ID and registry digest?
3. How does kubelet communicate with a runtime on a Kubernetes node?
4. Why does `docker ps` on the host show a kind node rather than all Pods?
5. Why is `imagePullPolicy: Never` useful here but risky for general deployments?
6. How would you distinguish an image-pull problem from an application crash?

### Answer guide

1. An image packages files and configuration. A running container adds processes and writable state. Removing it leaves the image reusable.
2. A tag names a version and may move. A Docker image ID identifies local image content. A registry digest pins a specific manifest or index, which may cover multiple platforms.
3. The kubelet calls the runtime and image services over CRI. The runtime handles node-local container creation.
4. Docker manages the outer kind node. The node runtime manages the workload containers, which you saw through `crictl`.
5. Never makes this exercise independent of a registry once the image is loaded. A replacement node without the image cannot start the workload. A successful host run proves nothing about that node’s cache.
6. Check scheduling and waiting reasons first. Pull failures occur before application startup. A crashing process can leave a termination reason, exit code, restart count and previous logs.

### Official references

- [Image identity and pull policy](https://kubernetes.io/docs/concepts/containers/images/)
- [Loading images into kind](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Container Runtime Interface](https://kubernetes.io/docs/concepts/containers/cri/)
- [Docker writable layers](https://docs.docker.com/engine/storage/drivers/)
- [Resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [kubectl port-forward](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/)
- [Debugging with crictl](https://kubernetes.io/docs/tasks/debug/debug-cluster/crictl/)
- [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)
- [Runtime configuration and dockershim removal](https://kubernetes.io/docs/setup/production-environment/container-runtimes/)
- [Kubelet image policy implementation](https://github.com/kubernetes/kubernetes/blob/master/pkg/kubelet/images/image_manager.go)

## 14. Chapter status and next step

**Draft written; lab execution and acceptance are not independently verified.** Update tracker to **Lab Validated** only after running the lab, and **Complete** after content review.

---

[← Previous · 001](001-what-is-kubernetes.md) · [Chapter index](../README.md) · [Next · Chapter 003 — Kubernetes Architecture and Components →](003-kubernetes-architecture-and-components.md)
