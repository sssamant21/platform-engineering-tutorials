# Kubernetes claim verification · 29 December 2026

**Partial review of 105 chapters.** Baseline [72a2bc0](https://github.com/sssamant21/platform-engineering-tutorials/tree/72a2bc0e11563a8db91859d90ff8e1788f8803a5/kubernetes). The earlier [audit](../QUALITY-AUDIT.md) sampled a claim per chapter. Its 1,999 indexed sections are the work queue. The [inventory](inventory.csv) records machine coverage only. The [detailed review of Chapters 001–010](001-010.md) covers 154 sections, including operational fixes, source links and offline tests. The [review of Chapters 011–020](011-020.md) adds 198 sections. The [review of Chapters 021–030](021-030.md) adds 215. The [review of Chapters 031–040](031-040.md) adds 161. The [review of Chapters 041–050](041-050.md) adds 167. The [review of Chapters 051–060](051-060.md) adds 168. The [review of Chapters 061–070](061-070.md) adds 194, bringing coverage to 1,257 of 1,999 sections across 70 chapters. Live and independent sign-off remain open.

## Source decisions

Each row scopes the conclusion to a specific assertion or test. “Changed” means the draft text or procedure changed. “Supported” does not imply the lab ran. Local sizing, timeouts and teaching choices are recommendations. Recheck version-dependent behavior against the deployed releases.

| Chapter and section | Claim or procedure | Decision and evidence |
|---|---|---|
| All 42 rows with kind=1, setup | Checking Docker selects the provider that kind uses | Changed. [kind provider selection](https://kind.sigs.k8s.io/docs/user/quick-start/) can auto-detect other providers. Pin Docker before listing clusters in a fresh session. |
| Same 42, engine | The active context name proves locality | Changed. [Docker overrides](https://docs.docker.com/engine/manage-resources/contexts/) can alter the target. Refuse overrides and show the [endpoint](https://docs.docker.com/reference/cli/docker/context/inspect/) for human inspection. A local socket can still be proxied. |
| Same 42, cleanup | A repeated cluster name identifies the original lab | Changed. Compare the control-plane container ID from [docker inspect](https://docs.docker.com/reference/cli/docker/inspect/) before named deletion. This detects a replaced container. It cannot lock the engine, prevent concurrent changes or verify every worker. |
| 001 §2–3 | Is reconciliation a fixed chain? | Changed. The [overview](https://kubernetes.io/docs/concepts/overview/) describes independent control processes. The sequence is illustrative. |
| 001 §3 | API, etcd, scheduler and kubelet roles | Supported for the [standard architecture](https://kubernetes.io/docs/concepts/architecture/). Assignment and container startup are separate. |
| 001 §3 | A Deployment manages ReplicaSets | Changed wording to avoid implying a stateless-only API restriction. See [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/). |
| 001 §3, §10 | Container restart and Pod replacement have different identity effects | Supported. [Pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) distinguishes restart from replacement. A different UID establishes a new Pod. |
| 001 §10, 003 B2 | Does a new UID establish ownership? | Changed 001. Check the controller UID against the [ReplicaSet](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/) using [owner references](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/). |
| 001 §5.2 | Creation requests two replicas | Supported by [create deployment](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_deployment/). Observe ready replicas separately in [Deployment status](https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/deployment-v1/). |
| 001 §3, §5.3 | Exposing the Deployment defaults to ClusterIP | Supported by [expose](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_expose/). Qualified the general [Service](https://kubernetes.io/docs/concepts/services-networking/service/) definition because selectorless and headless variants exist. |
| 001 §5.3 | Readiness can be read from EndpointSlices | Supported for this Service. [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/) have an exception for publishNotReadyAddresses. |
| 001 §5.3 | One forwarded request tests one selected backend | Supported by [port-forward](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/). It cannot establish Service IP routing or DNS. |
| 001 §5.4, 018 §7 | Scaling and rollout history | Changed 001. [Scale](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_scale/) changes desired count. Only a template change creates a [revision](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/). [Rollout status](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_status/) follows the latest by default. |
| 001 §5.4 | Waiting for readiness establishes the expected set | Changed. [Wait](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/) tests conditions on selected objects. Check count, terminating objects and the exact lost UID separately. |
| 001 §5.5 | Deployment log sampling may miss the HTTP request | Supported. [Logs](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/) provides a separate all-pods option. |
| 001 §6, 003 §11 | Does Pending imply no node assignment? | Changed 001. [Pending](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) includes setup after scheduling. Inspect PodScheduled before diagnosing placement. |
| 001 §6, 002 §8 | Is ImagePullBackOff a Pod phase? | Changed 001. It is a container waiting reason after failed [image pulls](https://kubernetes.io/docs/concepts/containers/images/). |
| 001 §7 | Budget protection during direct deletion or node loss | Changed. [Disruption budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) constrain eviction. [Topology spread](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/) requires available domains. |
| 002 §3 | A release tag fixes content | Changed. Tags can move. A [digest](https://kubernetes.io/docs/concepts/containers/images/) pins content. |
| 002 §3, §6 | Removing a container loses writes to its writable layer | Supported by [Docker storage](https://docs.docker.com/engine/storage/). Kubernetes [volume](https://kubernetes.io/docs/concepts/storage/volumes/) lifetime is separate. |
| 002 §4 | Kubelet talks to a runtime over CRI | Supported by [CRI](https://kubernetes.io/docs/concepts/containers/cri/). Docker hosting the kind node does not imply dockershim. |
| 002 §4.1 | Containers in a normal Pod share localhost | Supported by [Pod networking](https://kubernetes.io/docs/concepts/workloads/pods/). An [API namespace](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/) scopes names. |
| 002 §4.1, §7 | Two containers request 50m CPU and 64Mi combined | Recomputed 2 × 25m and 2 × 32Mi. [CPU and memory enforcement](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) differs. CPU can throttle and memory pressure can trigger OOM. |
| 002 A1–A3 | Does EXPOSE publish a port? | The chapter correctly separates [EXPOSE](https://docs.docker.com/reference/dockerfile/#expose) and the explicit loopback port mapping. |
| 002 A2 | A successful build always leaves a local image | Changed. Use [Buildx --load](https://docs.docker.com/reference/cli/docker/buildx/build/) for a single compatible platform and inspect the local ID. |
| 002 A3–A4, §11 | A missing local image will always stop docker run | Changed. [Run](https://docs.docker.com/reference/cli/docker/container/run/) can pull missing images. Require the saved image ID with --pull=never and target containers by ID. |
| 002 B2, §11 | A tag still identifies the original build | Changed. Recheck the tag before [kind import](https://kind.sigs.k8s.io/docs/user/quick-start/) and image removal. Avoid concurrent tag changes. |
| 002 B3, §8 | Behavior when a Never image is missing | The [Never policy](https://kubernetes.io/docs/concepts/containers/images/) requires an image available locally on the assigned node. Compare the missing and restored Pod specs with the policy unchanged. |
| 002 B3 | The Service targets the intended port | Compared namespace ch002, app label ch002-web, Service port 80, targetPort http and the container port named http on 80. [Named ports](https://kubernetes.io/docs/concepts/services-networking/service/) resolve on the selected Pods. |
| 003 §10, 033 §6 | nodeSelector filters eligible nodes | Supported by [placement rules](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/). Removing it from the 003 ordinary [Pod](https://kubernetes.io/docs/concepts/workloads/pods/) calls for replacement. |
| 005 invalid replicas, 011 D1–D2 | Invalid field type, nonexistent API version and unknown field fail for different reasons | Reproduced two schema rejections and no schema for apps/v99. See [Deployment API](https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/deployment-v1/) and [strict validation](https://kubernetes.io/docs/reference/using-api/api-concepts/). Discovery and admission still require cluster evidence. |
| 011 E | A diff with changes exits 1 | Supported by [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/). Values above 1 indicate failure. |
| 019, 031, 033 §3 | RWO restricts nodes, RWOP restricts Pods | Supported by [access modes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#access-modes). RWOP requires suitable CSI support. ROX alone cannot enforce write protection. |

## Reproduction and gaps

From kubernetes/ use the dependencies in [QUALITY-AUDIT.md](../QUALITY-AUDIT.md), kubectl 1.37.0 and PowerShell 7.4.19 on PATH. Run in a disposable Linux checkout. Review Chapter 105 before running the capstone script because it executes the example.

```bash
python check_curriculum.py
python check_capstones.py
python verification/check_embedded.py
python verification/check_examples.py > /tmp/kubernetes-inventory.csv
diff -u verification/inventory.csv /tmp/kubernetes-inventory.csv
```

- The curriculum checker passed 219 strict standalone object checks on the two schema baselines, 51 policy cases and internal link checks. It set aside 29 objects without a schema and 35 other YAML values. Capstone checks passed, including SQLite recovery and 15,379 version combinations in the teaching model.
- Embedded PowerShell YAML produced 193 valid objects on the 1.37 schema baseline, 35 matching controller label pairs and 12 resolved Pod mounts. Two intentional invalid examples failed as expected. Outside schema coverage were 27 kind configs, Gateway, HTTPRoute, VolumeSnapshot and the deliberate apps/v99 Deployment. Interpolated fields use sample inputs. Neither inventory is a count of unique resources.
- All 1,560 PowerShell fences parsed. Seven mock cases for each of 42 cleanup guards passed. Only unchanged identity and provider should pass. No real deletion ran.
- The inventory counts H2 sections and language fences. The kind column counts creation blocks. Commands counts 3,741 recognized invocation lines in 90 chapters. Long_flags counts 2,433 distinct-per-line long option names screened against 47 command help paths plus global options. Skipped counts 226 other candidate lines including wrappers. This regex screen can miss commands, multiline arguments and dynamic values. It does not check short options, positional arguments, combinations, permissions or results.
- Continue with Chapters 071–105 using each REVIEW section index. Topics still open include installation and version-specific guidance, provider behavior, security, storage, cloud recovery and capstone operations. The source table covers only the listed claims. No new Windows, cluster, CNI enforcement, GPU, cloud or independent acceptance evidence. Historical lab limitations remain in effect.
