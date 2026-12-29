# Chapter 013 — GitLab CI/CD Variables, Environments, Secrets and Configuration Precedence

**Part 03 — GitLab CI/CD Fundamentals** | **Chapter 013 / 100**  
**Audience:** SRE, infrastructure, DevSecOps and platform engineers  
**Lab:** Disposable private GitLab project, nonprivileged runner, synthetic configuration only  
**Architecture:** GitLab CI validates/builds → reviewed GitOps changes → Argo CD reconciles Dev, Test, Staging and Prod namespaces on a shared Kubernetes cluster.

> **Safety:** Never put real credentials in YAML, test files, job logs, artifacts or Git history. Use a disposable project and synthetic values throughout this lab. A masked variable is not safe from malicious code running in the same job.

## 1. Learning objectives

After completing this chapter, you will be able to:

1. Distinguish predefined, YAML-defined, project, group, instance, pipeline and policy variables.
2. Understand variable precedence, expansion and environment scope without relying on assumed defaults.
3. Configure protected, masked, hidden and file-type variables appropriately.
4. Explain the differences between GitLab environments, Kubernetes namespaces and GitOps desired state.
5. Design short-lived cloud authentication with OIDC and external secrets rather than long-lived static keys.
6. Validate variable behavior safely with synthetic values, without printing secrets.
7. Troubleshoot missing variables, unexpected overrides and unsafe MR exposure.

## 2. Enterprise configuration architecture

A merge request (MR) runs on an isolated runner using synthetic or non-sensitive configuration. A reviewed build on a protected ref can request a scoped identity only when the external issuer and trust policy allow it. Promotion updates the same image digest through separate GitOps reviews. Argo CD reconciles each approved change in its target namespace.

**Do not confuse:** GitLab's `environment:` keyword records deployment environments in GitLab; it does not create Kubernetes namespaces, enforce cluster RBAC or make an Argo CD deployment happen.

## 3. Variable sources and scope

| Source | Example | Guidance |
| --- | --- | --- |
| Predefined | `CI_COMMIT_SHA`, `CI_PIPELINE_ID` | GitLab-provided context. Avoid overrides |
| YAML global | `variables: {APP_NAME: "demo-app"}` | Nonsecret defaults |
| YAML job | Job-level `variables:` | Nonsecret job-specific settings |
| Project | GitLab project CI/CD settings | Scoped project configuration |
| Group / subgroup | Group CI/CD settings | Inherited; review scope and overrides |
| Instance | Administrator configuration | Centrally governed |
| Pipeline variables | Manual/API/trigger values | Restrict who can override |
| Policy variables | Security/execution policies | Higher-precedence governed values where applicable |
| Dotenv artifact | Produced during CI | Nonsecret cross-job metadata only |

### Precedence matters

First determine which values are eligible for the job. Then resolve duplicate keys. For the common sources below, read from higher to lower precedence.

1. Applicable execution policy variables for jobs added by the policy, then manual job variables and pipeline variables such as scheduled, API and forwarded values.
2. Project variables, then group variables (closest subgroup first), then instance variables.
3. Dotenv reports inherited from earlier jobs. Their values arrive too late to determine pipeline creation.
4. Job rule variables, job variables, workflow rule variables and top-level YAML defaults, in that order.
5. Deployment variables and predefined variables.

Confirm the order against your installed version. Restrict who can supply pipeline variables. Typed inputs are validated during configuration processing and remain fixed for the pipeline. They do not automatically become job environment variables. Never let caller-supplied values authorize a release.

### Expansion and precedence are separate

Precedence decides which value wins. Expansion decides whether a reference inside that value is substituted. Since GitLab 18.6, expansion for UI variables is disabled by default. Check **Expand variable reference** explicitly. For example, a UI value of `$LAB_REGION` with expansion disabled remains literal when the shell expands the containing variable once. YAML expansion has separate controls. Quote numeric-looking YAML values to preserve strings.

## 4. Protected, masked, hidden and file-type variables

### Protected

Protected variables normally require protected branches or tags. From GitLab 18.1, MR access to protected resources can be enabled when both branches are protected, belong to the same project and the triggering user has push or merge access to the target. Fork MRs cannot access these protected resources. Keep this setting off for the exercise.

### Masked

GitLab changed the default visibility for new variables in the project and group settings UI from Visible to Masked in 18.3. Check the saved visibility on each variable, especially after upgrades. Masking attempts to redact matching variable values in job logs. It does **not** prevent scripts from reading or transmitting those values, and transformations may evade redaction.

### Hidden

Choose **Masked and hidden** when creating an eligible variable. Existing variables cannot be switched to hidden in place. Hiding prevents later UI disclosure, but the receiving job still has access.

### File-type

File-type variables expose a temporary file path to a job rather than embedding a multi-line credential directly into the environment variable. YAML-defined variables cannot directly declare this type. Restrict file permissions and lifecycle because the job still has access to the file content.

### Environment scope

GitLab CI/CD variables can be limited to environments such as `staging` or `production` where supported. Environment scope is not an independent authentication boundary. Avoid using environment-scoped variables in `rules` or `include` because they may be unavailable during pipeline creation. A job must be authorized and correctly mapped to the environment; use separate trusted identities and GitOps approvals for production.

## 5. Recommended enterprise variable policy

- Put nonsecret application names, feature toggles and test parameters in versioned YAML where appropriate.
- Put actual secrets in a supported secret manager, not Git.
- Use OIDC federated workload identity for cloud access where supported, with short-lived credentials and narrowly constrained trust conditions.
- Scope GitLab variables to the smallest eligible project/ref/environment.
- Limit privileged runners and restrict token creation, trigger variables and pipeline override permissions.
- Never expose production credentials to untrusted MR or fork pipelines.
- Do not forward secrets in dotenv artifacts, caches, logs or job artifacts.
- Audit configuration changes and rotate compromised credentials promptly.

## 6. OIDC and external secret patterns

A trusted job may request an OIDC ID token from GitLab and exchange it for narrowly scoped, short-lived cloud credentials through an identity provider. This requires explicit trust configuration in AWS, Azure or Google Cloud; **declaring `id_tokens` alone grants no cloud access**.

Separate example for a trusted, isolated project. Keep this job out of the MR lab.

```yaml
stages: [validate]

trusted_identity_example:
  stage: validate
  id_tokens:
    CLOUD_ID_TOKEN:
      aud: https://identity.example.com
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
  script:
    - test -n "${CLOUD_ID_TOKEN:-}"
    - echo "Token variable is nonempty. Issuance and identity remain unverified."
```

Use this only with a trusted runner and approved identity configuration. Production implementations must verify the signature with trusted keys and validate issuer, audience, subject/ref/project claims, expiry and least-privilege roles; never print or persist the token. This example validates token presence but does not perform an exchange.

For Kubernetes applications, use supported external secret controllers and workload identities to fetch runtime secrets; GitOps should hold **references**, not plaintext production secret values.

## 7. Hands-on lab — safe precedence and environment scope

### Prerequisites

- Disposable GitLab project `https://gitlab.example.com/training/demo-app`.
- Authorized access to project CI/CD variable settings.
- Nonprivileged runner with Python 3.12 image support.
- No real secret values.
- GitLab version and edition recorded. Use Bash, Git and an isolated container runner accepting untagged jobs.
- Initialize a fresh project with a README on protected `main`. Use an unprotected same-project feature branch. Check for inherited keys with the same names and disable MR access to protected resources. Never use a project with real staging secrets.

### Step A — Configure synthetic project variables

In the GitLab project CI/CD variable settings, add:

| Key | Synthetic value | Type | Protected |
| --- | --- | --- | --- |
| `LAB_REGION` | `project-region` | Variable | No |
| `LAB_OVERRIDE` | `project-level` | Variable | No |
| `LAB_CONFIG_FILE` | `mode=training` | File | No |
| `LAB_PRIVATE_MARKER` | `synthetic-value-only-12345` | Variable | No |

Use environment scope `*` and disable expansion. Select Masked for the synthetic marker if supported. Never log it to test masking. For the other harmless keys use Visible. The baseline checks only the marker’s presence. It checks the exact region and override. The file must contain exactly one training line with no terminator, LF or CRLF. Extra blank lines fail.

### Step B — Create files

Replace the URL, verify the remote and work from a fresh clone. Stop on unexpected errors.

```bash
git clone https://gitlab.example.com/training/demo-app.git demo-app &&
cd demo-app &&
git remote -v &&
git switch main &&
git pull --ff-only origin main &&
git switch -c feature/ch013-variables &&
mkdir -p scripts
```

```text
demo-app/
├── .gitlab-ci.yml
├── README.md
└── scripts/
    └── inspect_config.py
```

`README.md`:

```markdown
# demo-app

Synthetic GitLab variable precedence and environment-scope lab.
```

`scripts/inspect_config.py`:

```python
import os
from pathlib import Path

report = Path("reports/summary.txt")
report.parent.mkdir(exist_ok=True)
report.write_text("Validation incomplete\n", encoding="utf-8")
required = ("CI_COMMIT_SHA", "CI_PIPELINE_ID", "LAB_PRIVATE_MARKER",
            "LAB_CONFIG_FILE", "LAB_REGION", "LAB_OVERRIDE")
if any(not os.environ.get(key) for key in required):
    raise SystemExit("FAIL: missing configuration")
if os.environ["LAB_REGION"] != "project-region":
    raise SystemExit("FAIL: region precedence")
if os.environ["LAB_OVERRIDE"] != "project-level":
    raise SystemExit("FAIL: override precedence")
try:
    content = Path(os.environ["LAB_CONFIG_FILE"]).read_bytes()
except (OSError, ValueError):
    raise SystemExit("FAIL: unreadable file variable") from None
if content not in (b"mode=training", b"mode=training\n", b"mode=training\r\n"):
    raise SystemExit("FAIL: file variable content")
report.write_text("Synthetic configuration checks passed\n", encoding="utf-8")
print("PASS: precedence, metadata, file and marker presence")
```

### Step C — Create pipeline

`.gitlab-ci.yml`:

```yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages:
  - validate
  - report

default:
  image: python:3.12-slim

variables:
  LAB_REGION: "yaml-region"
  LAB_OVERRIDE: "yaml-global"
  LAB_JOB_SCOPE: "global-default"

check_precedence:
  stage: validate
  variables:
    LAB_OVERRIDE: "yaml-job"
  script:
    - python scripts/inspect_config.py
  artifacts:
    when: always
    paths:
      - reports/summary.txt
    expire_in: 1 day

check_job_scope:
  stage: validate
  variables:
    LAB_JOB_SCOPE: "job-specific"
  script:
    - test "${LAB_JOB_SCOPE:-}" = "job-specific"

check_metadata:
  stage: report
  needs:
    - job: check_precedence
      artifacts: true
    - job: check_job_scope
      artifacts: false
  script:
    - test -n "${CI_PIPELINE_ID:-}"
    - test "${LAB_JOB_SCOPE:-}" = "global-default"
    - |
      python - <<'PY'
      from pathlib import Path

      summary = Path("reports/summary.txt").read_bytes()
      if summary != b"Synthetic configuration checks passed\n":
          raise SystemExit("Unexpected summary")
      PY
```

The eligible project override wins over both job and global YAML values. The region comes from the project. In contrast, `LAB_JOB_SCOPE` changes in just one job. The reporting job verifies the global default and requires exactly the single success line emitted by the producing Linux job. A report containing both failure and success lines must fail. The report says validation is incomplete on ordinary check failures. Artifact upload can still fail if the runner stops. Pin a reviewed image digest in production.

### Step D — Run the MR pipeline

Validate the complete configuration with CI Lint and review the staged diff. The workflow admits MR events and default-branch pushes. Use a new MR pipeline after each settings change, not the web **New pipeline** action, which this workflow excludes. You can push a harmless README edit to the open MR to trigger each fresh run.

```bash
git add .gitlab-ci.yml README.md scripts/inspect_config.py &&
git diff --cached --check &&
git diff --cached
```

```bash
git commit -m "ci: validate variable precedence safely" &&
git push -u origin feature/ch013-variables
```

Open an MR to main. Keep it open through the negative tests and disable auto-merge.

Expected:

```text
check_precedence   passed
check_job_scope    passed
check_metadata     passed
```

Inspect `reports/summary.txt`: it contains only a success summary, not the synthetic private value.

### Step E — Negative test: override conflict

In the disposable project settings, temporarily change `LAB_OVERRIDE` to `unexpected-value` and rerun the MR pipeline.

Expected: `check_precedence` fails. Restore `project-level`, rerun and verify success.

Do not use this procedure on shared or production project variables.

### Step F — Negative test: missing variable

Temporarily remove the disposable `LAB_PRIVATE_MARKER` variable and rerun.

Expected: the check fails without printing the value. Restore the synthetic marker and verify recovery.

### Step G — Protected-variable isolation test

Create `LAB_PROTECTED_ONLY` as a nonempty synthetic project variable with scope `*` and protection enabled. Append this job to the root YAML. The unprotected MR must have no key, even an empty one. A push to protected main must receive the dummy value.

```yaml
check_protected_scope:
  stage: validate
  script:
    - |
      python - <<'PY'
      import os
      env = os.environ
      key = "LAB_PROTECTED_ONLY"
      if env.get("CI_PIPELINE_SOURCE") == "merge_request_event":
          if key in env:
              raise SystemExit("FAIL: protected key exposed to MR")
      elif (env.get("CI_PIPELINE_SOURCE") == "push"
            and env.get("CI_COMMIT_BRANCH")
            and env.get("CI_COMMIT_BRANCH") == env.get("CI_DEFAULT_BRANCH")
            and env.get("CI_COMMIT_REF_PROTECTED") == "true"):
          if not env.get(key):
              raise SystemExit("FAIL: expected protected marker missing")
      else:
          raise SystemExit("FAIL: unexpected pipeline context")
      print("PASS: protected variable scope")
      PY
```

Stop and investigate unexpected exposure. The test observes synthetic values in this configuration. Untrusted contributors can modify CI code, so the job cannot enforce platform isolation.

### Step H — Verify environment scope in both directions

Create `LAB_ENV_LABEL` with exact environment scope `staging`, protection off and value `staging-only`. Use only synthetic data. Append both jobs below. If environment scoping is unavailable, omit this pair and mark the exercise unverified.

```yaml
check_staging_scope:
  stage: validate
  environment:
    name: staging
    action: prepare
  script:
    - test "${LAB_ENV_LABEL:-}" = "staging-only"

check_outside_staging:
  stage: validate
  script:
    - test -z "${LAB_ENV_LABEL+x}"
```

The second job declares no environment and fails even if the key is present with an empty value. The prepare action associates the job with staging without creating a deployment. From GitLab 17.7, prepare can reset a configured automatic stop time. Use a disposable environment and verify permissions separately. No Kubernetes resources are created.

Commit the additional jobs to the feature branch after CI Lint. Inspect each result individually. The report job only needs the two baseline checks, so it may succeed even when a scope check fails. Require the entire pipeline to pass. After independent review, merge through GitLab and check the new protected main **push** pipeline. Record the source, SHA, job results and pipeline ID for each run. A closed, unmerged MR leaves the main check unverified.

### Step I — Cleanup

Retire the lab pipeline in a reviewed change before deleting the variables it requires. For an unmerged lab, close the MR first. Remove only disposable variables, branches and environment records you created. Retain sanitized evidence.

## 8. Environment naming and GitOps separation

| GitLab concept | Example | Kubernetes/GitOps counterpart |
| --- | --- | --- |
| CI environment | `staging` | May correspond to GitOps `environments/staging/` |
| CI environment URL | App URL | Operational link, not deployment proof |
| Environment-scoped variable | `LAB_ENV_LABEL` | Not a Kubernetes Secret |
| Protected environment | Approved deployment access | Does not replace GitOps or Argo CD RBAC |
| GitOps directory | `environments/prod/` | Desired state for production |
| Kubernetes namespace | `demo-prod` | Workload isolation boundary inside shared cluster |

Do not assume creating a GitLab environment creates a namespace, cluster role or Argo CD Application.

## 9. Troubleshooting runbook

| Symptom | Likely cause | Safe action |
| --- | --- | --- |
| Variable unexpectedly overridden | Higher-precedence project/pipeline/policy variable | Inventory all scopes and pipeline inputs |
| Protected variable missing | Ref not eligible or pipeline-source restrictions | Check branch protection and settings |
| Protected variable visible in MR | Unexpected eligibility or misconfiguration | Stop privileged execution; audit settings |
| Masking not applied | Unsupported value format or transformed output | Remove logging; revoke if exposed |
| File variable missing | Wrong type, scope or job permissions | Verify variable configuration |
| Environment-scoped variable absent | Job environment mismatch or feature support | Validate exact environment name |
| OIDC exchange denied | Audience, subject, issuer or trust policy mismatch | Inspect identity claims securely |
| Duplicate/conflicting configuration | Group inheritance or manual overrides | Document effective source and restrict overrides |
| Secret found in artifact/log | Unsafe script or artifact paths | Revoke/rotate, investigate, restrict access |

## 10. Enterprise acceptance checklist

- [ ] Variable sources and precedence documented for the deployed GitLab version.
- [ ] Project variable overrides YAML default in the synthetic lab.
- [ ] Missing/incorrect synthetic values fail without disclosing their contents.
- [ ] Protected variable eligibility verified on untrusted and trusted refs.
- [ ] CI job logs and artifacts contain no secret values.
- [ ] Environment scope behavior verified without deploying anything.
- [ ] Privileged identity uses short-lived federation or managed secrets where supported.
- [ ] Production credentials are not available to MR jobs.
- [ ] Production release approval remains in protected GitOps and Argo CD controls.
- [ ] Actual pipeline IDs, settings and observed results recorded.

## 11. Knowledge checks

1. Why can a project variable override a job YAML variable?
2. Why is masking not a sufficient defense against a malicious script?
3. What makes a protected variable eligible for a particular pipeline?
4. How do GitLab environments differ from Kubernetes namespaces?
5. Why is OIDC preferable to long-lived static cloud credentials?
6. Why should dotenv artifacts never carry production secrets?
7. How can pipeline-variable overrides create release governance risks?

## 12. Completion criteria

**Pass:** You demonstrate synthetic variable precedence, safe failure on missing values, observed protected-variable isolation and environment-scoped behavior, and can explain how production identity is separated from untrusted MR execution.

## Official references

- [GitLab variable types and precedence](https://docs.gitlab.com/ci/variables/)
- [Variable expansion](https://docs.gitlab.com/ci/variables/where_variables_can_be_used/)
- [Typed inputs](https://docs.gitlab.com/ci/inputs/)
- [Environment scopes](https://docs.gitlab.com/ci/environments/)
- [Protected resources in MR pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [OIDC ID tokens](https://docs.gitlab.com/ci/secrets/id_token_authentication/)
- [CI/CD YAML reference](https://docs.gitlab.com/ci/yaml/)
- [Workflow rules](https://docs.gitlab.com/ci/yaml/workflow/)
- [CI Lint](https://docs.gitlab.com/ci/yaml/lint/)
- [Job artifacts](https://docs.gitlab.com/ci/jobs/job_artifacts/)
- [Predefined variables](https://docs.gitlab.com/ci/variables/predefined_variables/)
- [Pipeline security](https://docs.gitlab.com/ci/pipeline_security/)
- [Dotenv reports](https://docs.gitlab.com/ci/variables/dotenv_variables/)

---

[← Previous · 012](012-gitlab-ci-jobs-stages-dependencies-dag-optimization.md) · [GitOps index](../README.md) · [Next · 014 →](014-gitlab-cicd-artifacts-caching-reports-pipeline-data-flow.md)
