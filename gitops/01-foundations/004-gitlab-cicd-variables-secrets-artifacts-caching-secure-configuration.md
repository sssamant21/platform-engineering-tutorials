# Chapter 004 — GitLab CI/CD Variables, Secrets, Artifacts, Caching and Secure Pipeline Configuration

**Part 01 — Enterprise Foundations**  
**Reference architecture:** GitLab CI/CD → immutable artifacts → reviewed GitOps promotion → Argo CD → shared Kubernetes cluster with `demo-dev`, `demo-test`, `demo-staging`, `demo-prod` namespaces  
**Lab scope:** Disposable GitLab project; no production credentials required.

## 1. Learning objectives

By completing this chapter you will:
1. Distinguish predefined, project, group, instance, pipeline and job-level CI/CD variables.
2. Explain masking, protection, environment scoping and why they are not complete security boundaries.
3. Use nonsecret variables safely and understand file-type variables.
4. Explain how a trusted broker exchanges a GitLab OpenID Connect (OIDC) ID token for short-lived access.
5. Publish job artifacts, use dependency-aware downloads, and distinguish caches from artifacts.
6. Implement safe pipeline rules, retention, permissions and incident-response controls.
7. Validate the pipeline with a practical lab and troubleshoot common failures.

## 2. Enterprise architecture

1. The MR pipeline compiles and tests the proposed change, packages source and checks the downloaded archive. These jobs need no release credentials.
2. A trusted pipeline on a protected branch builds the release from reviewed source. An identity broker checks the release job’s signed identity before granting narrowly scoped, temporary access.
3. The trusted pipeline scans the release, publishes the image, records its software bill of materials (SBOM) and signs its digest. A separate GitOps MR proposes that digest.
4. After review and merge, Argo CD syncs the approved revision according to the target environment’s policy. The lab covers only the first step.

**Security boundary:** Untrusted merge request code must not receive production credentials. Never assume a masked variable is safe from malicious job scripts. Keep deployment authority in the GitOps approval and Argo CD reconciliation workflow.

## 3. CI/CD variable types and precedence

| Type | Typical purpose | Caution |
| --- | --- | --- |
| Predefined | Commit SHA, pipeline ID, branch, MR metadata | Availability varies by pipeline type |
| YAML global | Nonsecret defaults shared by jobs | Committed to source; public to readers |
| YAML job | Job-specific configuration | Can override global defaults |
| Project/group/instance | Centralized settings and secrets | Scope and access need auditing |
| Pipeline-supplied | Manual/API/trigger values | Restrict overrides; untrusted input |
| File-type variable | Certificates or config represented as temporary files | Protect contents and cleanup |
| External secret | Short-lived credential from Vault/cloud secret store | Preferred for high-value credentials |

**Which value wins?** For common sources, the order from highest to lowest is pipeline variable, project, nearest group, instance, inherited dotenv report, job YAML variable, top-level YAML default and predefined variable. This is a subset. Consult the linked precedence table for policy, manual job, rule and deployment variables. A typed pipeline input is a separate mechanism.

For example, if a project variable sets `LAB_RELEASE_CHANNEL` to `development` and a job variable sets it to `preview`, the eligible project value wins unless a higher-priority source overrides it. Restrict who can supply pipeline variables. Avoid overriding predefined keys or using user-supplied values as authorization.

### Variable controls

- **Masked:** GitLab attempts to redact matching values from job logs; transformations, shell tracing and deliberate exfiltration can bypass this.
- **Protected:** Normally restricted to protected branches and tags. GitLab 18.1 and later can allow MR access when enabled, both branches are protected and in the same project, and the triggering user has push or merge access to the target. Keep this disabled in the lab.
- **Environment-scoped:** Restricts variables to matching environment names; review wildcard matches. Avoid these variables in `rules` or `include` because they may be unavailable during pipeline creation.
- **Hidden:** Where supported, limits display in the UI; it does not make a secret inaccessible to jobs that receive it.
- **File-type:** The variable holds a temporary file path. Pass the quoted path to the tool. A job that can read the file can disclose it. YAML variables cannot directly declare this type.

Do not place secrets in `.gitlab-ci.yml`, `values.yaml`, command arguments, artifacts, caches, test reports or container image layers.

## 4. Secure identity and secret retrieval

For cloud access, prefer GitLab **OIDC ID tokens** exchanged for short-lived credentials with audience and subject restrictions.

Separate example for a trusted project. Keep it out of the MR lab. This manual job checks token presence only. It blocks the eligible pipeline until completed successfully.

```yaml
stages: [release]

release_metadata:
  stage: release
  allow_failure: false
  id_tokens:
    CLOUD_ID_TOKEN:
      aud: https://secrets.example.com
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
      when: manual
    - when: never
  script:
    - test -n "${CLOUD_ID_TOKEN:-}"
    - echo "Token variable is nonempty. Issuer and claims remain unverified."
    # Exchange the token with a configured trusted broker.
    # No broker call is made in this educational example.
```

**Do not deploy this skeleton as an authorization system.** The presence check accepts any nonempty string. Do not infer that token issuance or authentication succeeded from this job alone. The broker must verify the signature with the trusted issuer’s keys, validate issuer, exact audience, subject and validity period, and restrict the project, pipeline source and protected ref independently of YAML. On GitLab 18.4 and later, brokers that support custom claims can match `job_project_id` as well as `ref_protected` and the expected ref. Map restrictions to the claims your provider actually checks. Test that an unexpected project or ref is denied before granting access. Configure cloud-specific identity federation for EKS/AWS, AKS/Azure and GKE/Google Cloud; use distinct trust policies and least-privilege roles. A manual job alone is not an approval boundary.

For Kubernetes workloads, use External Secrets Operator or a comparable approved secret integration with cloud workload identity, rather than embedding application secrets in Git.

## 5. Artifacts versus caches

| Property | Artifact | Cache |
| --- | --- | --- |
| Primary purpose | Pass or retain build outputs | Accelerate repeated work |
| Trust expectation | Controlled job output, still validate | Treat as potentially stale/untrusted |
| Consumption | `needs` with `artifacts: true` or `dependencies` | `cache` keys and policy |
| Retention | `expire_in` and GitLab retention settings | Runner/backend eviction and lifecycle |
| Security | Never store credentials | Never store credentials |
| Example | Test report, packaged source, SBOM | Package download directory |

Without explicit job dependencies, later stages normally fetch artifacts from previous stages. With `needs`, only listed producers are eligible and artifact download defaults to true for each. Set it to false to wait for a job without transferring its files. Avoid mixing `needs` and `dependencies` in one job. Restrict artifact access and review retention. GitLab may keep the latest successful artifacts per ref beyond `expire_in`.

GitLab enables separate caches for protected branches by default. That setting does not partition every key solely by branch. Since GitLab 18.4.5, a pipeline started by a Maintainer or Owner can also receive the `-protected` suffix on an unprotected branch. The global fallback key is exempt from automatic suffixing. Test the effective key with the actual initiating role before sharing runners or storage. Inspect project settings, runner storage and access controls before relying on isolation. Cache keys select content and cannot authenticate it. A cold cache must be safe.

## 6. Hands-on lab — safe variables, artifacts and caching

### Prerequisites

Use a fresh disposable project initialized with a README on `main`, a clean clone, Bash and an isolated Docker or Kubernetes runner that accepts untagged jobs. Keep existing tutorial projects intact. Use no production credentials or Kubernetes privileges. Check the remote and clean status before continuing. Stop on any error.

Confirm the intended project before running this block. Stop on any nonzero result. A clean status alone cannot detect local commits ahead of main. The comparison with the fetched commit catches that case.

```bash
git remote -v &&
lab_state=$(git status --porcelain=v1 --untracked-files=all) &&
{ test -z "$lab_state" || { echo "Stop. Use a clean training checkout." >&2; false; }; } &&
git switch main &&
git pull --ff-only origin main &&
lab_head=$(git rev-parse HEAD) &&
lab_remote=$(git rev-parse FETCH_HEAD) &&
test "$lab_head" = "$lab_remote" &&
git switch -c feature/ch004-secure-ci &&
mkdir -p src tests &&
touch src/__init__.py tests/__init__.py
```

### Step A — Create files

Keep both empty `__init__.py` files in Git. Running from the project root then resolves the local packages even if a later import path contains another regular package named `src` or `tests`. Without these files, that package can take precedence over a local namespace package.

`src/calculator.py`:

```python
def add(a: int, b: int) -> int:
    return a + b
```

`tests/test_calculator.py`:

```python
import unittest
from src.calculator import add

class TestCalculator(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromName("test_add", TestCalculator)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = (result.testsRun == 1 and result.wasSuccessful()
              and not result.skipped and not result.expectedFailures)
    raise SystemExit(0 if passed else 1)
```

Run the test module from the project root as shown below. Its entry point requires one successful execution of the named test. A skip or an expected failure also blocks the lab. Generic discovery bypasses this entry point.

### Step B — Configure the complete `.gitlab-ci.yml`

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate
  - test
  - package
  - verify

default:
  image: python:3.12-slim
  interruptible: true

compile_python:
  stage: validate
  script:
    - test "${LAB_RELEASE_CHANNEL:-}" = "development"
    - test -f "${LAB_CONFIG:-}"
    - |
      python - <<'PYTHON'
      import os
      from pathlib import Path

      data = Path(os.environ["LAB_CONFIG"]).read_bytes()
      if data not in (b"mode=training", b"mode=training\n", b"mode=training\r\n"):
          raise SystemExit("Unexpected lab configuration")
      PYTHON
    - python -m compileall -q src tests

unit_tests:
  stage: test
  needs:
    - compile_python
  cache:
    key:
      prefix: "chapter004-v1"
      files:
        - src/calculator.py
    paths:
      - .cache/lab/
    policy: pull-push
  script:
    - |
      if test -f .cache/lab/marker; then
        echo "Marker present"
      else
        echo "Marker absent"
      fi
      mkdir -p .cache/lab reports
      printf '%s\n' training > .cache/lab/marker
      status=0
      python -B -m tests.test_calculator > reports/tests.txt 2>&1 || status=$?
      cat reports/tests.txt
      exit "$status"
  artifacts:
    when: always
    paths:
      - reports/tests.txt
    expire_in: 3 days

package_source:
  stage: package
  needs:
    - job: unit_tests
      artifacts: false
  script:
    - mkdir -p dist
    - python -m tarfile -c dist/demo-app-source.tar.gz src/calculator.py
    - cd dist
    - sha256sum demo-app-source.tar.gz > SHA256SUMS
  artifacts:
    paths:
      - dist/demo-app-source.tar.gz
      - dist/SHA256SUMS
    expire_in: 7 days

verify_package:
  stage: verify
  needs:
    - job: package_source
      artifacts: true
  script:
    - cd dist
    - sha256sum -c SHA256SUMS
    - python -m tarfile -l demo-app-source.tar.gz
```

The file must contain exactly one mode=training line, optionally ending in LF or CRLF. Extra lines are rejected without logging the contents. The training image tag can change. Pin a reviewed digest for reproducibility. The workflow admits MR events and default-branch pushes. The test job checks whether a marker exists without executing cached content. This simulates a reusable cache without installing packages. Run only in the isolated project. A marker is not proof of a runner cache hit. Compare the runner logs.

The test runs once. Redirection creates the report before the test starts. The shell captures a failure, prints only this synthetic test output and returns the original status. Packaging waits for successful tests without fetching the report. Verification downloads the package and checksum. Generate and check the manifest from inside `dist` so the recorded filename resolves in both jobs. A checksum mismatch flags possible corruption. A party able to replace both files can also replace the checksum, so verify signed provenance separately for releases.

### Step C — Create two harmless project variables

In **Settings → CI/CD → Variables**, add both entries with environment scope `*`, protection off and visibility set to Visible. This choice applies only to the dummy data below. Keep expansion disabled and make sure no higher-priority source overrides the keys.

| Key | Type | Value |
| --- | --- | --- |
| `LAB_RELEASE_CHANNEL` | Variable | `development` |
| `LAB_CONFIG` | File | `mode=training` |

The validation job checks the channel and reads a line from the file path. Missing or incorrect settings should fail the first job. Never substitute a real secret.

### Step D — Commit and run

Check the complete configuration in GitLab CI Lint. A default-branch simulation cannot prove MR behavior. Review the staged changes before committing.

```bash
git add .gitlab-ci.yml src/__init__.py src/calculator.py tests/__init__.py tests/test_calculator.py &&
git diff --cached --check &&
git diff --cached
```

```bash
git commit -m "ci: demonstrate variables artifacts and cache controls" &&
git push -u origin feature/ch004-secure-ci
```

Create an MR targeting `main`, confirm the pipeline is created, and inspect all four stages.

Expected results:

```text
compile_python   passed
unit_tests       passed
package_source   passed
verify_package   passed
demo-app-source.tar.gz: OK
```

### Step E — Validate artifacts and cache behavior

1. Open `unit_tests` and inspect its `reports/tests.txt` artifact.
2. Open `package_source` and inspect `dist/demo-app-source.tar.gz` and `dist/SHA256SUMS`.
3. Open `verify_package`; confirm checksum verification and archive listing.
4. Push a documentation-only commit to the open MR and compare cache restore/save messages. Cache hits are **not guaranteed** because runner cache backends and retention vary.
5. Inspect the artifact expiration configuration.

### Step F — Failure simulation

Temporarily change the unit test expectation from `5` to `6`, commit and push.

Expected:
- Variable checks and compilation pass.
- Tests fail.
- Confirm the report records the failed assertion and is downloadable. `when: always` requests an upload on ordinary failure. It cannot recover a missing report, a timeout or an interrupted runner.
- Packaging and verification are not run.

Restore the expected value `5`, push and verify green.

### Step G — Cleanup and rollback

- Keep both lab variables while the pipeline depends on them. After closing the lab MR without merging, or retiring the checks through a reviewed change, remove both disposable variables.
- Remove the lab branch once its work is complete.
- Do not delete project-wide caches or artifacts used by other teams.
- For merged mistakes, use a reviewed revert MR; never force-push protected `main`.

## 7. Production patterns

### Runner trust tiers

1. **Untrusted MR:** no privileged credentials, no signing keys, no production variables; isolated ephemeral runner.
2. **Trusted build:** protected refs, scoped registry publishing, SBOM and image scanning, provenance.
3. **Release automation:** protected identity allowed to create GitOps MRs, not silently merge production changes.
4. **Platform administration:** separate restricted runner pool and approval controls.

When CI runners share the same Kubernetes cluster as production, isolate runners using dedicated node pools, namespace quotas, network controls, Pod Security standards and capacity protections. For critical workloads, use separate CI clusters.

### Multi-environment release promotion

The release artifact is built once and identified by a digest. Promote the **same digest** through `demo-dev`, `demo-test`, `demo-staging`, and `demo-prod` by approved GitOps changes. Keep environment secrets in a managed secret store and use workload identity. Argo CD sync policy and production approvals remain separate from CI job execution.

### Production artifact controls

- Pin build images and dependencies.
- Generate SBOM and provenance attestation.
- Scan vulnerabilities and apply risk-based blocking policies.
- Sign container images and verify signatures at admission/deployment.
- Set retention policies that preserve incident/audit evidence.
- Prevent untrusted pipeline code from publishing to trusted registries.

## 8. Troubleshooting runbook

| Symptom | Checks | Corrective action |
| --- | --- | --- |
| Variable empty | Scope, protection, MR/ref type, precedence | Align variable scope and protected ref policy |
| Secret visible in logs | Debug tracing, script echo, masking limitations | Revoke/rotate secret; incident response |
| File variable fails | Path vs raw value, permissions | Pass the temporary file path correctly |
| Job can't authenticate | OIDC audience/subject/issuer, clock, trust policy | Fix federation policy; never hardcode credentials |
| Artifact missing | `needs`, paths, expiry, job result | Correct dependencies and retention |
| Cache miss | Key, runner backend, protected-ref isolation | Verify cache configuration; don't depend on hits |
| Cache contamination | Shared keys, untrusted pipelines | Partition or disable cross-trust caching |
| Pipeline skipped | `workflow: rules`, job `rules` | Use CI Lint and inspect event context |
| Runner stuck | Runner scope, tags, executor, capacity | Restore runner health or scale capacity |

## 9. Production acceptance checklist

- [ ] All secret sources and owners are inventoried.
- [ ] Untrusted MR pipelines cannot access protected production secrets.
- [ ] OIDC federation uses scoped trust claims and short-lived credentials.
- [ ] CI/CD variable precedence and environment scoping have been tested.
- [ ] Sensitive values are excluded from artifacts, logs and caches.
- [ ] Artifact retention, access and integrity controls are defined.
- [ ] Cache trust boundaries are isolated.
- [ ] Build images and dependencies are pinned and scanned.
- [ ] Release artifacts are immutable, signed and traceable.
- [ ] Production GitOps updates require review and explicit approval.
- [ ] Argo CD and Kubernetes identities follow least privilege.
- [ ] Secret leakage response and credential rotation are rehearsed.

## 10. Knowledge checks

1. Why does masking not guarantee a secret cannot be exfiltrated?
2. How do protected variables differ from environment-scoped variables?
3. Why are caches not suitable for passing release artifacts?
4. What happens when a `needs` entry sets `artifacts: true`?
5. How does OIDC reduce long-lived cloud credential exposure?
6. Why should production promotion use the same image digest?

## 11. Completion criteria

**Pass:** The MR pipeline completes, test reports and package artifacts are available, checksum verification succeeds, a deliberate test failure blocks packaging, and you can explain the production secret/runner trust boundaries.

## Official references

- [Git status and porcelain output](https://git-scm.com/docs/git-status)
- [Python import resolution for namespace packages](https://peps.python.org/pep-0420/)
- [Variable types, protection and precedence](https://docs.gitlab.com/ci/variables/)
- [OIDC ID tokens and claims](https://docs.gitlab.com/ci/secrets/id_token_authentication/)
- [CI/CD YAML reference](https://docs.gitlab.com/ci/yaml/)
- [Job artifacts and retention](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [Cache keys and separation](https://docs.gitlab.com/ci/caching/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [MR access to protected resources](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [Environment scopes](https://docs.gitlab.com/ci/environments/)
- [Manual job behavior](https://docs.gitlab.com/ci/jobs/job_control/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Job dependencies](https://docs.gitlab.com/ci/yaml/needs/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [Python unittest](https://docs.python.org/3.12/library/unittest.html)
- [Python tarfile](https://docs.python.org/3.12/library/tarfile.html)
- [Python compileall](https://docs.python.org/3.12/library/compileall.html)

---

[← Previous · 003](003-gitlab-cicd-architecture-pipelines-jobs-stages-runners.md) · [GitOps index](../README.md) · [Next · 005 →](005-enterprise-gitlab-cicd-foundations-capstone.md)
