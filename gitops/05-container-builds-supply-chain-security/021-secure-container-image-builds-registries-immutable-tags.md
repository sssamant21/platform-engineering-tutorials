# Chapter 021 — Secure Container Image Builds, Registries and Immutable Tags

**Part 05 — Container Builds and Software Supply-Chain Security** | **Chapter 021 / 100**  
**Audience:** SRE, platform, infrastructure, DevSecOps and release engineers  
**Lab:** Disposable GitLab project, rootless-compatible Docker/BuildKit workstation or isolated build runner, disposable container registry  
**Architecture:** GitLab CI validates and builds once; GitOps promotes the same immutable image digest across Dev → Test → Staging → Production namespaces. All four namespaces share one Kubernetes cluster in the reference architecture.

> **Safety:** Use generic training names only. Do not expose registry passwords, mount a host Docker socket into untrusted MR jobs, enable privileged Docker-in-Docker on a shared runner, or push to production repositories during this lab. No Kubernetes production changes are required.

## 1. Learning objectives

After this chapter, you can:

1. Explain OCI image layers, manifests, indexes, tags and digests.
2. Build a minimal, non-root application image using a multi-stage Dockerfile.
3. Separate MR validation from trusted publishing on protected refs.
4. Authenticate to a registry using scoped, short-lived credentials.
5. Publish and inspect a container image and record its registry digest.
6. Demonstrate why tags are mutable and why GitOps should pin digests.
7. Validate container runtime security, image metadata and provenance boundaries.
8. Diagnose build, authentication, push, architecture and pull failures.
9. Define operational acceptance criteria and a rollback procedure.

## 2. Reference architecture

```mermaid
flowchart TD
    A["Merge request"] --> B["Tests and scans"]
    B --> C["Approved merge to protected main"]
    C --> D["Isolated trusted build"]
    D --> E["Publish to release registry"]
    E --> F["Verify digest and provenance"]
    F --> G["Reviewed GitOps change"]
    G --> H["Argo CD syncs Dev"]
    H --> I["Promote same digest through Test, Staging and Production"]
```

**Core principle:** Build once and promote the exact same digest. Do not rebuild separately for each environment, because different builds can produce different artifacts even from the same source commit.

## 3. OCI image fundamentals

An OCI-compatible image is a content-addressed collection of configuration and filesystem layers referenced by a manifest. A multi-platform image index can point to architecture-specific manifests.

| Concept | Example | Operational meaning |
| --- | --- | --- |
| Repository | `registry.example.com/training/demo-app` | Image namespace |
| Tag | `:main-abc1234` | Human-readable reference, usually mutable |
| Manifest digest | `@sha256:...` | Content-addressed image reference |
| Layer | Compressed filesystem change | Shared/cached build content |
| Image config | Entrypoint, user, env, labels | Runtime defaults |
| Multi-platform index | linux/amd64 + linux/arm64 | Platform selection |
| Registry retention | Keep/delete artifacts | Affects rollback availability |

**Nuance:** A digest identifies the referenced manifest or index bytes. A multi-platform index digest is not interchangeable with an architecture-specific manifest digest. Record the exact digest intended for deployment and confirm the target cluster architecture is supported.

### Why tags are not enough

A commit-based tag can still move unless a registry rule prevents updates. Protected tags restrict who can change them. GitLab immutable tag rules prevent overwriting or deleting matching tags while enforced. Check availability on your instance (generally available in GitLab 18.10, Ultimate). Record the effective rule and rollback retention separately. The abbreviated digests below are illustrative.

```text
demo-app:main  -> sha256:AAAA  (Monday)
demo-app:main  -> sha256:BBBB  (Tuesday)
```

A Kubernetes manifest referencing only `demo-app:main` may resolve differently over time. A GitOps manifest referencing `demo-app@sha256:AAAA` selects the same immutable content as long as the registry retains it and the platform supports it.

Do not confuse a source commit SHA, an image tag containing a commit SHA, and an OCI registry digest. They are different identifiers.

## 4. Build security controls

- Use a trusted, reviewed base image pinned by digest for production.
- Use a multi-stage build to exclude compilers and build tools from runtime.
- Use a non-root UID and a minimal runtime filesystem.
- Do not put secrets in `ARG`, `ENV`, image layers, build logs or committed files.
- Use BuildKit secret mounts for authorized build-time secrets when necessary.
- Pin dependency versions and verify dependency integrity.
- Limit build context with `.dockerignore`.
- Scan dependencies, source and built image with supported scanners.
- Keep the trusted publish runner isolated from untrusted MR code.
- Produce SBOM and provenance attestations in later chapters.
- Retain approved digests for rollback; registry garbage collection can make a digest unavailable.

**Build isolation:** Rootless BuildKit or a hardened dedicated build service is preferred where compatible. Docker-in-Docker in privileged mode and Docker socket mounting are high-risk patterns and are **not** required for this lab.

## 5. Hands-on lab — minimal container image

### Prerequisites

- Fresh disposable Git checkout `demo-app` with an initialized default branch. Work on a training branch from the repository root.
- Bash, Git, curl, Docker Engine with BuildKit and the Buildx plugin. Use an isolated training account and Docker context with no existing credentials for the target registry. A standalone BuildKit daemon does not supply Docker run or login commands.
- Python 3.12 for local tests.
- An authorized disposable registry repository, such as a GitLab Container Registry project.
- Permission to inspect the registry and create scoped tokens.
- Network access to fetch an approved Python base image.

### Step 1 — Create files

```text
demo-app/
├── .gitlab-ci.yml
├── .dockerignore
├── Dockerfile
├── README.md
├── src/
│   ├── __init__.py
│   └── server.py
└── tests/
    └── test_server.py
```

Create `src/` and `tests/`, then an empty `src/__init__.py`. This single-threaded Python HTTP server is for local training only. It matches the exact request target, so `/healthz?probe=1` returns 404.

`src/server.py`:

```python
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


def response(path: str) -> tuple[int, dict[str, str]]:
    if path == "/healthz":
        return 200, {"status": "ok"}
    return 404, {"error": "not found"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, payload = response(self.path)
        data = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
```

`tests/test_server.py`:

```python
import unittest
from src.server import response


class ServerTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(response("/healthz"), (200, {"status": "ok"}))

    def test_unknown(self):
        self.assertEqual(response("/missing")[0], 404)


if __name__ == "__main__":
    unittest.main()
```

`README.md`:

```markdown
# demo-app

Disposable image build and registry digest lab.
```

### Step 2 — Create `.dockerignore`

```dockerignore
**
!Dockerfile
!src/
src/**
!src/__init__.py
!src/server.py
```

This reduces accidental inclusion of sensitive or irrelevant files. It does not replace secret scanning.

### Step 3 — Multi-stage Dockerfile

```dockerfile
# syntax=docker/dockerfile:1
# Training base tag; production should pin a reviewed digest.
FROM python:3.12-slim AS build
WORKDIR /build
COPY src/__init__.py src/server.py ./src/
RUN python -m compileall -q src

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=build /build/src/__init__.py /build/src/server.py /app/src/
USER 65532:65532
EXPOSE 8080
CMD ["python", "-m", "src.server"]
```

The build stage checks syntax. The final stage copies only the two source files and excludes generated bytecode. Both stages use the same Python base, so this example does not demonstrate a smaller base image. A production build should replace the training base tag with an approved digest, verify that the base includes a compatible interpreter, and document rebuild cadence for security updates.

### Step 4 — Local unit tests

```bash
python -B -m unittest discover -s tests -v
```

Expect two passing tests. Create the validation file in section 6 before committing. Review the staged files and commit only the training sources.

```bash
git add .dockerignore Dockerfile README.md src/__init__.py src/server.py tests/test_server.py .gitlab-ci.yml &&
git diff --cached --stat &&
git diff --cached &&
read -r -p "Type commit after reviewing every staged change: " decision &&
[[ "$decision" == commit ]] &&
git commit -m "Add Chapter 021 disposable image lab"
```

Save the Bash blocks in steps 5–10 in order as **one script outside the checkout**. Review the script first, then run it from the project root with Bash in an interactive terminal. It stops on failure. Use a dedicated training registry account. The script checks the checkout before building. Keep generated files outside the checkout. This intentionally rejects ignored files too, including a local Dockerfile.dockerignore that could override the reviewed context rules. Use a fresh clone if necessary. Do not source the script into your login shell.

### Step 5 — Build the image

```bash
set +x
set -euo pipefail
work=$(mktemp -d)
cid=""
logged_in=0
cleanup() {
  if [[ -n "$cid" ]]; then docker stop "$cid" >/dev/null || true; fi
  if [[ "$logged_in" == 1 ]]; then docker logout "$registry" || true; fi
  rm -f "$work/health.json" "$work/push.log" "$work/inspect.txt"
  rmdir "$work" || true
}
trap cleanup EXIT
state=$(git status --porcelain --untracked-files=all --ignored)
[[ -z "$state" ]] || { echo "Use a clean training checkout"; exit 1; }
commit=$(git rev-parse --verify HEAD)
python -B -c 'import unittest as u
suite = u.defaultTestLoader.discover("tests")
r = u.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if r.testsRun >= 2 and r.wasSuccessful() and not r.skipped and not r.expectedFailures else 1)'
docker build --pull -t demo-app:ch021 .
image_id=$(docker image inspect demo-app:ch021 --format '{{.Id}}')
[[ -n "$image_id" ]]
user=$(docker image inspect "$image_id" --format '{{.Config.User}}')
[[ "$user" == "65532:65532" ]] || exit 1
```

The shared build step requires at least two passing tests. Run the exact suite for the chapter first. Use the local image ID for the run and tag steps. This ID identifies the local image configuration, not the registry manifest. A user check alone does not detect embedded secrets.

### Step 6 — Run the container without extra privileges

```bash
cid=$(docker run --rm --read-only --cap-drop ALL \
  --security-opt no-new-privileges=true \
  -p 127.0.0.1:8080:8080 -d "$image_id")
docker inspect "$cid" --format '{{json .HostConfig}}' |
  python -c 'import json,sys
cfg = json.load(sys.stdin)
opts = cfg.get("SecurityOpt") or []
ok = (cfg.get("ReadonlyRootfs") is True and "ALL" in (cfg.get("CapDrop") or [])
      and any(x in ("no-new-privileges", "no-new-privileges=true") for x in opts))
sys.exit(0 if ok else 1)'
docker exec "$cid" python -c 'import os, sys; sys.exit((os.getuid(), os.getgid()) != (65532, 65532))'
status=$(curl --noproxy '*' --retry 8 --retry-connrefused --retry-delay 1 \
  --max-time 3 --fail --silent --show-error --max-filesize 4096 \
  --output "$work/health.json" --write-out '%{http_code}' http://127.0.0.1:8080/healthz)
[[ "$status" == 200 ]] || exit 1
python - "$work/health.json" <<'PYTHON'
import json
import sys
from pathlib import Path

raw = Path(sys.argv[1]).read_bytes()
if len(raw) > 4096 or json.loads(raw, object_pairs_hook=list) != [("status", "ok")]:
    raise SystemExit("Unexpected health response")
print(json.dumps({"status": "ok"}))
PYTHON
docker logs "$cid"
docker stop "$cid"
cid=""
```

Expected response:

```json
{"status": "ok"}
```

Require HTTP 200. The curl fail option alone can accept redirects. The body must contain exactly one status field. The read-only filesystem works for this simple app; more complex applications may require an explicitly mounted writable temporary directory. If the port is already occupied, choose another local host port.

### Step 7 — Tag for a disposable registry

Use a dotted, lowercase registry hostname and simple lowercase path components. A short name such as `group/project` can default to Docker Hub. This lab deliberately accepts a subset of valid names. Independently verify the host, port and project against the registry owner’s record before entering credentials. Enter the exact disposable repository path from the project, including any registry port, without a URL scheme or tag. Never use a release repository. The unique suffix reduces collisions on rebuilds.

```bash
read -r -p "Training registry host[:port]/group/project: " repo
registry=${repo%%/*}
[[ "$repo" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:[1-9][0-9]{0,4})?(/[a-z0-9]+([._-][a-z0-9]+)*)+$ ]] || exit 1
if [[ "$registry" == *:* ]]; then
  (( 10#${registry##*:} <= 65535 )) || exit 1
fi
tag="lab-${commit:0:12}-$(date -u +%Y%m%d%H%M%S)"
ref="$repo:$tag"
printf 'Commit %s, push target %s\n' "$commit" "$ref"
read -r -p "Retype the approved training repository to confirm: " approved
[[ "$approved" == "$repo" ]] || exit 1
docker tag "$image_id" "$ref"
```

### Step 8 — Authenticate securely

Use an expiring training deploy token with GitLab `read_registry` and `write_registry` for a push. Use only `read_registry` for independent pull jobs. Step 10 reuses the publisher session for a round trip, so it cannot prove reader access. Repeat the pull separately with the intended reader identity. Docker can persist credentials in a helper or local configuration. The exit trap logs out after a successful login. Check logout and revoke the token after the lab.

```bash
read -r -p "Registry username: " username
read -r -s -p "Registry token: " token
printf '\n'
[[ -n "$username" && -n "$token" ]] || exit 1
printf '%s' "$token" | docker login "$registry" --username "$username" --password-stdin
unset token
logged_in=1
```

### Step 9 — Push and inspect the digest

```bash
docker push "$ref" | tee "$work/push.log"
digest=$(awk '{for(i=1;i<NF;i++) if($i=="digest:") print $(i+1)}' "$work/push.log")
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "No unique push digest"; exit 1; }
docker buildx imagetools inspect "$ref" | tee "$work/inspect.txt"
observed=$(awk '$1=="Digest:" {print $2; exit}' "$work/inspect.txt")
[[ "$observed" == "$digest" ]] || { echo "Tag digest mismatch"; exit 1; }
```

The script expects standard Docker CLI text output. If the format differs, stop and compare the push receipt with the registry’s top-level manifest or index using approved tooling. Never silently substitute a new tag resolution. A matching digest does not authenticate the builder.

### Step 10 — Pull by digest

```bash
pinned="$repo@$digest"
docker pull "$pinned"
pulled_id=$(docker image inspect "$pinned" --format '{{.Id}}')
[[ "$pulled_id" == "$image_id" ]] || { echo "Unexpected platform image"; exit 1; }
printf 'Verified training reference: %s\n' "$pinned"
```

This comparison assumes the same local platform for build and pull. For a multi-platform release, retain the index digest and verify each required platform separately. Save the verified reference and commit in the worksheet before cleanup.

## 6. GitLab CI architecture: validation vs publishing

Separate these three roles. GitLab can provide a per-job registry user and password with read-write access to the job’s own project registry. Omitting a login command or choosing a runner tag does not revoke that access. Keep the release registry in a separate controlled project or registry. Confirm validation identities cannot write there, review job token access and isolate trusted credentials from MR code.

| Runner pool | Pipeline source | Permissions |
| --- | --- | --- |
| `mr-validation` | Merge requests | Tests/scans only, no release registry write |
| `trusted-build` | Protected default branch | Registry push with scoped credentials |
| `release-automation` | Approved promotion workflow | GitOps change proposal, no direct cluster-admin |

Save this **validation-only** pipeline as `.gitlab-ci.yml`. Use an eligible `mr-validation` runner for both permitted sources. It does not require Docker-in-Docker, privileged runners or registry credentials:

```yaml
workflow:
  rules: &validation_rules
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages: [validate, test]

default:
  image: python:3.12-slim
  tags: [mr-validation]

syntax:
  rules: *validation_rules
  stage: validate
  script:
    - python -m compileall -q src tests

unit_tests:
  rules: *validation_rules
  stage: test
  needs:
    - job: syntax
      artifacts: false
  script:
    # Expect exactly 2 tests in this fixture. Review the count when adding tests.
    - |
      python -B - <<'PYTEST'
      import unittest
      suite = unittest.defaultTestLoader.discover("tests")
      result = unittest.TextTestRunner(verbosity=2).run(suite)
      if (result.testsRun != 2 or not result.wasSuccessful()
              or result.skipped or result.expectedFailures):
          raise SystemExit("Incomplete or failing training suite")
      PYTEST
```

A **separate, centrally governed trusted publish pipeline** should run only on protected refs and a dedicated build runner. Choose a supported nonprivileged BuildKit/build service and implement registry authentication via a secret manager or approved GitLab CI registry variables. Do not copy MR-supplied arbitrary Dockerfiles into a highly privileged build environment without threat-modeling the build process.

### Trusted publish pseudo-workflow

```text
1. Verify protected ref and approvals.
2. Fetch reviewed commit.
3. Build with approved, pinned base images.
4. Run real security scanners and policy enforcement.
5. Publish once to scoped registry repository.
6. Query registry for immutable manifest/index digest.
7. Record commit, digest, builder identity, scan results and provenance.
8. Open reviewed GitOps MR updating image digest for demo-dev.
9. Promote same digest through demo-test, demo-staging, demo-prod.
```

This sequence is a production architecture checklist, not a claim that the validation-only YAML publishes images.

## 7. Kubernetes deployment by digest

Illustrative GitOps Deployment excerpt:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-app
  namespace: demo-dev
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo-app
  template:
    metadata:
      labels:
        app: demo-app
    spec:
      automountServiceAccountToken: false
      securityContext:
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: demo-app
          image: registry.example.com/training/demo-app@sha256:<ACTUAL_DIGEST>
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 8080
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            runAsNonRoot: true
            runAsUser: 65532
            runAsGroup: 65532
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 100m
              memory: 64Mi
            limits:
              cpu: 500m
              memory: 256Mi
```

Replace the entire image value with the verified `repository@sha256:…` reference. Verify the training namespace, context, admission policies and pull credentials before a server-side dry run. This example includes a pod-level seccomp profile. It does not deploy anything. With `IfNotPresent`, a cached image can mask a missing registry object. Check rollback availability against the registry directly.

For Helm, inspect the rendered reference. Kubernetes accepts `name:tag@digest` and uses the digest for pulling. Prefer `name@digest` to keep the intended identity clear.

## 8. Operational failure injections

Perform these only in the disposable environment.

### Test A — Mutable tag demonstration

Push a different harmless training image to the **same disposable tag** (only if registry policy allows). Observe that the tag's digest changes. Restore the original image if required.

**Expected:** Tag can move; previously recorded digest remains a reference to original content if retained.

### Test B — Wrong digest

Compare a malformed digest with a correctly formatted but confirmed absent digest in the disposable repository.

**Expected:** Malformed syntax can fail locally. An authenticated request for an absent manifest can return `MANIFEST_UNKNOWN` or a not-found response. Distinguish these from access denial. Restore the verified reference.

### Test C — Authentication denied

Attempt a push using a credential with read-only scope, or inspect permissions without issuing a push.

**Expected:** A read-only credential cannot publish. Mark a permissions-only review separately from a tested denial.

### Test D — Runtime privilege review

Inspect image user and container security settings. Attempt no privileged host operations.

**Expected:** Container runs as non-root with dropped capabilities and no-new-privileges.

### Test E — Missing architecture

Inspect image platforms and compare with your target Kubernetes node architecture.

**Expected:** Document any mismatch; do not promote unsupported platform images.

### Test F — Registry retention

Review whether an old approved digest remains available after tag changes. Do not delete shared registry content.

**Expected:** Retention policy preserves required rollback digests.

## 9. Observability and SRE indicators

| Signal | Why it matters | Response |
| --- | --- | --- |
| Build duration p95 | CI latency and cost | Inspect cache, network and builder capacity |
| Registry push failure rate | Publishing reliability | Check auth, storage, throttling |
| Digest resolution failures | Deployment and rollback risk | Inspect retention and replication |
| Image size | Pull latency and storage | Reduce layers/dependencies |
| Scanner coverage | Supply-chain risk | Fix gaps and policy enforcement |
| Base-image age | Exposure to known vulnerabilities | Rebuild with approved updates |
| Architecture mismatch | Pod startup failures | Publish supported platforms |
| Provenance completeness | Auditability | Record source, builder and digest |

## 10. Troubleshooting runbook

| Symptom | Likely cause | Investigation |
| --- | --- | --- |
| Build fails during COPY | Wrong context or .dockerignore | Inspect build context |
| Container exits | Entrypoint, missing files, permission | Check logs and user |
| Read-only filesystem failure | App writes at runtime | Add approved writable volume |
| Push unauthorized | Token scope or registry URL | Verify credential and repository |
| Digest differs from expectation | Different manifest/platform or rebuild | Inspect OCI index and platform |
| ImagePullBackOff | Registry auth, DNS, architecture or missing digest | Inspect pod events |
| Registry tag overwritten | Mutable tag policy | Deploy by digest, protect tags |
| Vulnerability scan fails | Known vulnerable dependency/base | Triage, remediate and rebuild |
| Rollback digest missing | Retention or garbage collection | Restore retained artifact/backup |
| Builder saturation | Concurrency/resource limits | Scale isolated builders |

## 11. Incident response and rollback

1. Identify affected commit, image repository, tag, registry digest and environment.
2. Determine whether failure is build, registry, security or runtime related.
3. Quarantine suspicious images and revoke exposed registry credentials.
4. Preserve nonsecret logs, scan reports and manifest evidence.
5. Stop promotion of the affected digest.
6. Select a previously approved and **still available** digest.
7. Update GitOps configuration through a reviewed revert/promotion MR.
8. Verify Argo CD sync, pod readiness and application SLOs.
9. Record timeline, root cause and preventive action.

A Git rollback changes desired configuration; it does not resurrect an image that registry retention has deleted.

## 12. Acceptance checklist

- [ ] OCI tag, digest, manifest and index distinctions explained.
- [ ] Multi-stage image builds successfully.
- [ ] Application unit tests pass.
- [ ] Non-root container responds to `/healthz`.
- [ ] Read-only filesystem and dropped capabilities validated.
- [ ] Registry authentication uses scoped credentials.
- [ ] Image pushed only to authorized disposable repository.
- [ ] Registry digest recorded and pull-by-digest validated.
- [ ] MR validation and trusted publish identities separated.
- [ ] Mutable tag and rollback retention risks documented.
- [ ] Production image base pinning and scanner policy identified.
- [ ] No production cluster changes or secrets exposed.

## 13. Evidence worksheet

```text
CHAPTER 021 — SECURE IMAGE BUILD AND REGISTRY LAB
Date:
GitLab project:
Builder / Docker / BuildKit version:
Runner trust tier:
Source commit:
Base image and approved digest:
Image repository:
Published tag:
Published registry digest:
Platform(s):
Runtime UID:
Read-only filesystem test:
Health endpoint test:
Image size:
Registry auth scope:
Scanner/policy results:
Tag mutability test:
Pull-by-digest test:
Retention review:
Reviewer:
Open risks and owners:
```

## 14. Knowledge checks

1. Why does a source commit SHA not uniquely identify a container image?
2. What is the difference between a tag and a registry digest?
3. Why can a multi-platform image have both an index digest and platform-specific digests?
4. Why should MR runners not receive registry write credentials?
5. What does a multi-stage build remove from the runtime image?
6. Why is a SHA-256 checksum not a signature or provenance attestation?
7. How does registry retention affect disaster recovery and GitOps rollback?

## 15. Completion

**Pass:** You build and run a non-root image, publish it to an authorized disposable registry, retrieve and pull by its real digest, demonstrate the operational risks of mutable tags, and document trusted publishing and GitOps promotion boundaries.

## Official references

- [curl response codes and output options](https://curl.se/docs/manpage.html)

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)

- [Docker image references and default registry](https://docs.docker.com/reference/cli/docker/image/tag/)
- [Python test outcomes and skips](https://docs.python.org/3.12/library/unittest.html)
- [Multi-stage builds](https://docs.docker.com/build/building/multi-stage/)
- [Build context and ignore rules](https://docs.docker.com/build/concepts/context/)
- [Docker push](https://docs.docker.com/reference/cli/docker/image/push/)
- [Docker login](https://docs.docker.com/reference/cli/docker/login/)
- [Buildx registry inspection](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/)
- [Container runtime options](https://docs.docker.com/engine/containers/run/)
- [GitLab registry authentication](https://docs.gitlab.com/user/packages/container_registry/authenticate_with_container_registry/)
- [Immutable container tags](https://docs.gitlab.com/user/packages/container_registry/immutable_container_tags/)
- [Job token access](https://docs.gitlab.com/ci/jobs/ci_job_token/)
- [Kubernetes images](https://kubernetes.io/docs/concepts/containers/images/)
- [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/)
- [Python HTTP server](https://docs.python.org/3.12/library/http.server.html)
- [OCI image index](https://github.com/opencontainers/image-spec/blob/main/image-index.md)
- [Merge request pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Build secrets](https://docs.docker.com/build/building/secrets/)
- [Pulling by digest](https://docs.docker.com/reference/cli/docker/image/pull/)

---

[← Previous · 020](../04-pipeline-design-testing-artifacts/020-enterprise-gitlab-pipeline-design-testing-runner-operations-capstone.md) · [GitOps index](../README.md) · [Next · 022 →](022-container-image-vulnerability-scanning-sbom-dependency-security.md)
