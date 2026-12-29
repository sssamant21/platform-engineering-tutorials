# Chapter 016 — GitLab Runner Architecture, Executors, Registration and Lifecycle

**Part 04 — Pipeline Design, Testing and Artifacts** | **Chapter 016 / 100**  
**Audience:** Platform engineers, SREs, DevOps engineers and GitLab administrators  
**Lab:** Disposable GitLab project and isolated Docker-based GitLab Runner  
**Cloud context:** AWS EKS, Azure AKS and Google GKE; Dev/Test/Staging/Prod are namespaces in a shared cluster, not separate clusters.

> **Safety:** Register only a runner you are authorized to manage. Use a disposable training machine or VM. Do not install a privileged runner on a production Kubernetes node, attach a host Docker socket to untrusted jobs, or place production credentials in runner configuration.

## 1. Learning objectives

After this chapter, you should be able to:

1. Explain how GitLab schedules CI jobs onto runners.
2. Compare shell, Docker, Kubernetes and other runner executors.
3. Register a runner using a modern runner authentication token workflow.
4. Configure runner tags, concurrency, protection and project/group scope.
5. Run and troubleshoot a nonprivileged Docker executor job.
6. Distinguish runner registration, token rotation, pause, retirement and cleanup.
7. Plan secure runner pools for untrusted MR validation and trusted release automation.
8. Collect operational evidence and define runner reliability indicators.

## 2. GitLab Runner architecture

1. GitLab evaluates the pipeline and determines which jobs are ready. A runner manager requests work from GitLab.
2. GitLab matches an eligible job to a runner using project availability, protection and tags. The runner must have every tag the job requests. Extra runner tags are permitted.
3. The manager uses its configured executor to prepare the workspace and run the job. A tag such as `training-docker` is a label. GitLab does not infer Docker compatibility from the label.
4. The runner reports status and sends logs and configured artifacts back to GitLab. A successful assignment can still fail during executor setup or image pull.

**Runner and manager.** The runner is the configuration in GitLab. A manager is the process on a host that requests jobs using the runner authentication token. Several managers can share a runner ID. Record the manager system ID when distinguishing hosts.

**Trust boundary:** A runner executes repository-controlled code. Treat jobs from unreviewed branches and external contributors as untrusted.

## 3. Runner types and scopes

| Scope | Typical ownership | Considerations |
| --- | --- | --- |
| Instance runner | Central platform team | Broad blast radius; enforce trust boundaries |
| Group runner | Team/platform group | Inherited availability; review project access |
| Project runner | Project owner | Smaller scope; easier isolation |

**Protection** is a setting on a runner. It restricts job eligibility to protected refs, with conditional MR access depending on project settings. A **release pool** is an operational grouping of runners assigned to trusted projects. Neither adds a fourth runner scope.

Runner *scope* is not equivalent to isolation. A shared executor host can leak information through unsafe mounts, caches, privileged mode or poor tenant boundaries. Prefer separate runner infrastructure for materially different trust levels.

## 4. Executor comparison

| Executor | Isolation and operations | Recommended use |
| --- | --- | --- |
| Shell | Jobs run directly on runner host | Only highly trusted, isolated workflows |
| Docker | Jobs run in containers | General CI with unprivileged configuration |
| Kubernetes | Jobs execute in cluster pods | Scalable platform CI with hardened namespace and RBAC |
| SSH | Remote execution | Specialized legacy workflows; tightly restrict |
| Docker Autoscaler | Provisions instances for Docker jobs | Elastic fleets with an approved autoscaler plugin |
| Instance | Provisions instances for direct job execution | Workloads requiring host access on dedicated capacity |
| Custom | Organization-defined executor | Advanced use with operational ownership |

### Docker executor

Advantages: reproducible container environment, easy lab setup, straightforward resource controls.

Risks: privileged mode, Docker socket mounting, shared host kernel, uncontrolled images and cache leakage. Container execution alone is not a strong hostile-tenant boundary.

### Kubernetes executor

Advantages: ephemeral job pods, scheduling, resource limits and namespace controls.

Risks: runner service account privilege, pod admission, network access, node placement, secrets and cluster API permissions. **Do not run untrusted CI on production workload nodes without deliberate hardening and isolation.** For critical environments, dedicated CI clusters are preferable.

### Shell executor

Shell jobs run on the host with the runner service identity. Avoid for untrusted merge requests and privileged shared hosts.

## 5. Modern runner creation and authentication

Modern GitLab versions use a runner-creation workflow in the GitLab UI/API, which provides a runner authentication token, commonly beginning with `glrt-`. Legacy registration tokens and some old `gitlab-runner register` flags have been deprecated or restricted.

**Use the workflow supported by your GitLab version.** Create the runner in the authorized GitLab UI, set its description, tags, project/group scope and protection policy, and copy the authentication token securely. Never commit it or paste it into chat, screenshots or job logs.

Use the interactive command in Section 6 once, after creating the project runner. Configure tags, untagged-job handling, scope and protection in GitLab. Supply the executor and fallback image during registration. The modern workflow stores an authentication token in the manager’s local configuration. Restrict access to that file and any backups. A CI job token has a separate purpose and lifetime.

### Rotation and incident response

When an administrator configures authentication token expiry, supported managers request a replacement before expiration. Check that the manager stays online and processes a known test job after rotation. If several managers share a token, verify each one independently. For suspected compromise isolate the host, revoke the affected credential through the approved reset or replacement process and rebuild from a trusted host. Pausing alone leaves the credential valid.

### Inspect configuration

Typical location on a Linux service install: `/etc/gitlab-runner/config.toml`.

```toml
concurrent = 2
check_interval = 3

[[runners]]
  name = "training-docker-runner"
  url = "https://gitlab.example.com"
  executor = "docker"
  limit = 2
  request_concurrency = 1
  [runners.docker]
    image = "python:3.12-slim"
    privileged = false
    disable_cache = true
```

This is an **illustrative sanitized excerpt**. A real configuration includes runner identity and token fields; never copy them into documentation. Preserve generated fields when editing the real file. Some runner settings may be managed centrally in GitLab rather than via `config.toml`.

Here `concurrent` caps running jobs across the manager’s runner entries. The entry’s `limit` caps jobs for that entry. With one entry and two available slots, at most two jobs can run on this manager. `request_concurrency` limits concurrent requests for new jobs, not running jobs. The polling interval is in seconds and zero selects the default. Long polling also affects pickup latency. Docker’s `disable_cache` disables automatically created local cache volumes. Check distributed cache and explicit volumes independently.

## 6. Hands-on lab — isolated Docker runner

### Prerequisites

- An authorized disposable GitLab project: `https://gitlab.example.com/training/demo-app`.
- Dedicated disposable Linux VM with Docker Engine and a system-mode GitLab Runner service. Use Bash and Git for the repository commands.
- Outbound HTTPS access to GitLab and a container registry.
- Maintainer or Owner access to create a project runner. Use a separate Developer account for the MR.
- A nonprivileged runner with no host Docker socket passed to jobs.

**Install GitLab Runner using the vendor's supported package/repository procedure for your Linux distribution and version.** Verify the installed binary before proceeding:

```bash
gitlab-runner --version
docker version
```

Use the official Linux package instructions linked below. Confirm the runner service identity can reach the Docker daemon. A successful operator check alone does not establish service access. Docker daemon access is powerful. Keep it on the dedicated manager host and outside the job containers.

### Step 1 — Create runner in GitLab

In the project, navigate to **Settings → CI/CD → Runners** (UI labels vary). Create a project runner with:

- Description: `training-docker-runner`
- Tag: `training-docker`
- Run untagged jobs: **disabled**
- Protected: **disabled** for this disposable MR lab
- Lock to current project / restrict scope as supported
- No privileged credentials

Record the numeric runner ID and settings. Keep authentication material out of evidence. Verify that no other eligible project, group or instance runner has the lab tag. If another does, choose a unique lab tag and substitute it consistently in the settings and YAML. Do not disable shared runners.

### Step 2 — Register on the isolated host

On the isolated host, use a private terminal with recording and tracing disabled. Use the system-mode command once. Do not repeat registration to troubleshoot an existing entry.

```bash
sudo gitlab-runner register
```

Respond to the prompts for the GitLab instance URL (for example `https://gitlab.example.com`), runner authentication token, unique local name `training-docker-runner`, executor `docker` and default image `python:3.12-slim`. Follow your installed version’s prompt order. Keep the token out of shell arguments and history. Inspect the generated entry privately. Confirm privileged mode is off and no Docker socket or sensitive host directory is mounted into builds. Use the training tag only for lab work. Pin a reviewed image digest in production.

### Step 3 — Check runner health

```bash
sudo gitlab-runner verify
sudo gitlab-runner status
sudo systemctl status gitlab-runner --no-pager
```

Commands depend on installation type; `systemctl` applies to service-managed Linux installations. `verify` checks whether registered managers can connect to GitLab. Confirm the service is using the intended configuration and the manager appears online in the project. Treat status output as potentially sensitive. Only a real job tests image pulls and execution.

### Step 4 — Create sample repository

Initialize a fresh disposable project with a README on protected main. Replace the placeholder URL and check the remote before editing. Stop on unexpected errors.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch016-runner-lab &&
mkdir -p tests &&
touch tests/__init__.py
```

```text
demo-app/
├── .gitlab-ci.yml
├── README.md
└── tests/
    ├── __init__.py
    └── test_smoke.py
```

`tests/test_smoke.py`:

```python
import unittest


class SmokeTests(unittest.TestCase):
    def test_runner(self):
        self.assertEqual(2 + 2, 4)


if __name__ == "__main__":
    unittest.main()
```

`README.md`:

```markdown
# demo-app

Disposable GitLab Runner architecture and lifecycle lab.
```

In `.gitlab-ci.yml`, replace `12345` with the runner ID recorded in Step 1. Both jobs check the assignment and require a nonempty job ID. These job-only variables cannot select a runner during workflow evaluation. This is a diagnostic check. Match the job to the expected manager system ID in GitLab because several managers can share one runner ID. Job-controlled variables and scripts cannot enforce runner authorization.

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate
  - test

default:
  image: python:3.12-slim
  tags:
    - training-docker
  before_script:
    - test "${CI_RUNNER_ID:-}" = "12345"
    - test -n "${CI_JOB_ID:-}"

runner_environment:
  stage: validate
  script:
    - python --version
    - python -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)'

smoke_tests:
  stage: test
  needs:
    - runner_environment
  script:
    - |
      python -B - <<'PY'
      import unittest
      names = [
          "tests.test_smoke.SmokeTests.test_runner",
      ]
      suite = unittest.defaultTestLoader.loadTestsFromNames(names)
      result = unittest.TextTestRunner(verbosity=2).run(suite)
      if (result.testsRun != len(names) or not result.wasSuccessful()
              or result.skipped or result.expectedFailures):
          raise SystemExit("Required tests did not all pass")
      PY
```

The lab requires each named test to run successfully. The result check also rejects skipped cases and expected failures, which can otherwise leave a successful test command.

Expected: both jobs run on the eligible training runner.

### Step 5 — Push and open an MR

Validate the full configuration with CI Lint and review the staged changes.

```bash
git add .gitlab-ci.yml README.md tests/__init__.py tests/test_smoke.py &&
git diff --cached --check &&
git diff --cached
```

```bash
git commit -m "ci: validate isolated training runner" &&
git push -u origin feature/ch016-runner-lab
```

Open a merge request (MR) targeting main. The workflow admits MR events and default-branch pushes. Keep the MR open during the exercises. Compare both job records with the registered runner ID and manager system ID. Inspect the executor and image in the job trace. Expect one passing smoke test.

### Step 6 — Negative test: unmatched tag

After confirming the test tag is unused, temporarily add the following inside `smoke_tests`, at the same indentation as `stage`. Job tags replace the default list. Do not add a top-level job named `tags`.

```yaml
  tags:
    - training-runner-tag-not-configured
```

Commit and push. Expect the environment job to succeed and the smoke job to wait if no runner is eligible. Record the diagnostic message and elapsed time. Cancel the pending pipeline promptly. Remove the override and push a new commit to restore the default tag. Verify both jobs pass.

### Step 7 — Pause and resume

Wait for active jobs to finish. Pause only the disposable runner in GitLab. Push a harmless README edit to the open MR. With no other eligible runner, expect the first job to wait and the dependent job to remain blocked. Resume promptly, even if the observation fails. Check both job results. Pausing prevents new assignments and does not cancel active jobs.

### Step 8 — Observe concurrency

The original two jobs have a dependency and cannot demonstrate overlap. If the VM can safely support two concurrent jobs, append this temporary job and push a new commit. All three instances inherit the default tag and runner ID check.

```yaml
observe_slots:
  stage: test
  needs: [runner_environment]
  parallel: 3
  script:
    - echo "Probe $CI_NODE_INDEX of $CI_NODE_TOTAL"
    - sleep 10
```

Record each job’s runner and manager, start and finish timestamps and Jobs API `queued_duration`. Count all overlapping jobs including the smoke job. For the single manager in Section 5, two running jobs is the configured ceiling. Image pulls, other workloads and scheduling overhead may prevent reaching it. Multiple managers can raise the aggregate above that ceiling. Remove the probes and confirm the two-job baseline passes.

### Step 9 — Retirement and cleanup

1. Close the training MR without merging if the project will outlive the runner. If testing the protected-main push, merge through review, confirm the main pipeline and retire or migrate its runner-specific configuration before removing capacity.
2. Pause the dedicated project runner, drain active jobs and confirm no other project or manager relies on it. If compromise is suspected, follow the incident procedure immediately.
3. Verify the local name is unique and matches the intended registration in the system configuration. Do not run the next command on a shared host or if the identity is uncertain. It changes the local configuration.

```bash
sudo gitlab-runner unregister --name training-docker-runner
```

4. For a runner created through the UI or Runners API, unregistering removes the manager. Delete the remaining disposable runner object in GitLab after checking its numeric ID. Legacy registration can behave differently.
5. Confirm both the local entry and server-side object are absent. Record sanitized evidence and retire the dedicated VM, credentials and lab caches using the approved process.

## 7. Production runner-pool design

| Pool | Trust | Executor | Credential policy |
| --- | --- | --- | --- |
| `mr-validation` | Untrusted | Unprivileged Docker/Kubernetes | No cloud release credentials |
| `main-build` | Trusted protected refs | Isolated Docker/Kubernetes | Short-lived build/registry identity |
| `release-automation` | Restricted | Dedicated runner | Approved OIDC identity and minimal scope |

Use separate projects/groups and infrastructure when appropriate. Protected runners are useful but do not replace correct ref rules, project access controls, token scope and workload isolation.

### EKS / AKS / GKE considerations

- **EKS:** Kubernetes runner pods may use IRSA or EKS Pod Identity for narrowly scoped AWS access, with dedicated service accounts and node pools.
- **AKS:** Prefer Microsoft Entra Workload ID with scoped service accounts and appropriate node isolation.
- **GKE:** Prefer Workload Identity Federation for GKE with scoped Kubernetes service accounts and IAM permissions.

These are architecture patterns, not turnkey instructions. Each requires cloud-side trust and permission configuration. Avoid giving untrusted MR runners identities capable of modifying production workloads.

### Shared cluster risk

Because Dev, Test, Staging and Prod namespaces coexist in one cluster, CI job pods must not have broad cluster RBAC or unrestricted network access to production services. Consider a dedicated CI namespace and node pool, resource quotas, network policies, admission controls and, for high-assurance workloads, a separate CI cluster.

## 8. Runner observability and capacity

Track:

| Metric | Why it matters |
| --- | --- |
| Age of jobs still pending (p95/p99) | Detect insufficient runner capacity |
| Completed queue waits | Track `queued_duration` separately from pipeline creation-to-start delays |
| Runner online/offline state | Detect service outages |
| Job failure by cause | Separate application failures from infrastructure failures |
| Concurrent job utilization | Right-size fleet |
| Executor startup failures | Diagnose Docker/Kubernetes/image problems |
| CPU/memory/disk/cache usage | Prevent resource exhaustion |
| Authentication failures | Detect token rotation or connectivity issues |

Runner metrics availability and endpoint configuration depend on deployment mode and version. Use supported Prometheus/Grafana integration and protect metrics endpoints from public exposure.

## 9. Troubleshooting runbook

| Symptom | Likely cause | Investigation |
| --- | --- | --- |
| Runner offline | Service stopped, TLS/network issue, invalid token | Check service, logs, connectivity and registration |
| Job stuck pending | Tag mismatch, protection, scope, concurrency | Inspect job tags and runner eligibility |
| Docker job fails before script | Image pull, Docker daemon, storage | Inspect executor logs and registry access |
| Kubernetes job pending | Quota, scheduling, RBAC, admission, image pull | Inspect pod events and runner SA permissions |
| Authentication errors | Expired/rotated/revoked runner token | Recreate/rotate using supported workflow |
| Runner overloaded | Excess concurrency or undersized host | Tune limits, scale capacity and monitor |
| Untrusted job sees secret | Incorrect runner/variable trust boundary | Revoke credentials, quarantine runner, investigate |
| Runner deletion incomplete | Local config and GitLab server object differ | Verify both sides separately |
| Runner picks unintended project | Group/instance scope too broad | Restrict availability and project permissions |

### Incident response

1. Identify runner ID, host, executor, affected projects and job window.
2. If compromise suspected, pause/quarantine the runner and revoke affected credentials.
3. Preserve authorized nonsecret evidence and relevant audit records.
4. Restore capacity using a clean runner and supported authentication workflow.
5. Validate with a disposable pipeline before re-enabling trusted jobs.
6. Document root cause, blast radius and preventive controls.

## 10. Acceptance checklist

- [ ] Runner scope, tags, protection and executor documented.
- [ ] Modern registration workflow used for deployed GitLab version.
- [ ] Runner authentication token handled securely and never committed.
- [ ] Docker executor runs with `privileged = false`.
- [ ] MR lab pipeline succeeds on intended runner.
- [ ] Unmatched-tag negative test causes pending job and recovers.
- [ ] Disposable-runner pause/resume verified.
- [ ] Runner capacity and pending-time observations recorded.
- [ ] Runner lifecycle retirement steps validated.
- [ ] Production identities unavailable to untrusted MR jobs.
- [ ] EKS/AKS/GKE workload identity and isolation patterns understood.
- [ ] No production Kubernetes cluster changes performed.

## 11. Evidence template

```text
CHAPTER 016 — RUNNER LIFECYCLE LAB
GitLab version/tier:
Training project:
Runner ID:
Runner scope:
Executor:
Runner tags:
Protected setting:
Privileged mode:
MR URL:
Pipeline ID:
Successful jobs:
Unmatched-tag negative test:
Pause/resume test:
Observed pending time:
Observed concurrency:
Manager system ID and overlap evidence:
Token rotation policy and last observed result:
Local unregister and server deletion evidence:
Reviewer:
Risks and follow-up:
```

## 12. Knowledge checks

1. What is the difference between runner scope and executor isolation?
2. Why are shell runners risky for untrusted MRs?
3. Why does `gitlab-runner verify` not prove a job will execute successfully?
4. Why should protected release runners be separate from MR runners?
5. What are the risks of mounting the Docker socket into CI jobs?
6. How do cloud workload identities differ across EKS, AKS and GKE?
7. Why must local runner cleanup and GitLab-side deletion both be verified?

## 13. Completion criteria

**Pass:** You register an authorized disposable runner, execute a real MR pipeline, diagnose and recover from tag mismatch and runner pause, document security boundaries and retire the runner cleanly.

## Official references

- [Python unittest results and skips](https://docs.python.org/3.12/library/unittest.html)
- [Register a runner](https://docs.gitlab.com/runner/register/)
- [Runner commands and unregister behavior](https://docs.gitlab.com/runner/commands/)
- [Advanced configuration](https://docs.gitlab.com/runner/configuration/advanced-configuration/)
- [Executor comparison](https://docs.gitlab.com/runner/executors/)
- [Docker executor](https://docs.gitlab.com/runner/executors/docker/)
- [Kubernetes executor](https://docs.gitlab.com/runner/executors/kubernetes/)
- [Self-managed runner security](https://docs.gitlab.com/runner/security/)
- [Runner monitoring](https://docs.gitlab.com/runner/monitoring/)
- [Tags, protection and token rotation](https://docs.gitlab.com/ci/runners/configure_runners/)
- [Runner management](https://docs.gitlab.com/ci/runners/runners_scope/)
- [Predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [MR pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Linux packages](https://docs.gitlab.com/runner/install/linux-repository/)
- [Jobs API](https://docs.gitlab.com/api/jobs/)
- [Runner creation workflow](https://docs.gitlab.com/ci/runners/new_creation_workflow/)
- [EKS workload identity](https://docs.aws.amazon.com/eks/latest/userguide/service-accounts.html)
- [AKS workload identity](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [GKE Workload Identity Federation](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity)

---

[← Previous · 015](../03-gitlab-cicd-fundamentals/015-gitlab-cicd-fundamentals-pipeline-reliability-capstone.md) · [GitOps index](../README.md) · [Next · 017 →](017-gitlab-runner-security-isolation-autoscaling-kubernetes-executors.md)
