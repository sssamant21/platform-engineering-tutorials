# Chapter 025 — Enterprise Container Supply-Chain Security and Artifact Promotion Capstone

**Part 05 — Final Capstone** | **Chapter 025 / 100**  
**Audience:** SRE, platform engineering, DevSecOps, CI/CD and release operations  
**Scope:** GitLab CI → secure OCI build → registry digest → SBOM and vulnerability scan → signing and provenance → policy gates → reviewed GitOps promotion  
**Reference environment:** Dev, Test, Staging and Production are separate namespaces in the **same** Kubernetes cluster, rendered from Helm charts and reconciled by separate Argo CD Applications. Labs do not deploy to production.

> **Safety:** All names are synthetic. Use disposable repositories and a test registry. Never use production signing keys, expose secrets in CI logs, give MR runners write access to release repositories, or bypass admission controls to make the lab pass. The self-contained offline policy exercise deliberately uses simulated evidence; it is **not** production-grade cryptographic verification.

## 1. Capstone mission

As the release-platform SRE, establish a traceable and enforceable supply-chain workflow that answers:

- Which source commit produced this artifact?
- Which isolated builder created it?
- Which registry manifest/index digest identifies the exact image?
- What components and vulnerabilities were present at scan time?
- Who signed the image and attested to its origin?
- Who approved each promotion?
- Is the **same** image digest deployed across environments?
- Can the team safely reject, quarantine and roll back a compromised release?

This capstone combines Chapters 021–024. It has an **offline runnable acceptance track** and an **optional authorized registry integration track**. Do not confuse a simulated pass with completion of the integration track.

## 2. Learning outcomes

1. Build a non-root multi-stage container image and validate its runtime.
2. Generate CycloneDX/SPDX SBOMs and vulnerability reports.
3. Sign an immutable image digest and verify signatures and attestations.
4. Apply explicit release gates with environment-specific approvals.
5. Produce a consistent digest promotion plan for four namespaces.
6. Run negative tests for tampering, missing evidence, stale scans and approval failures.
7. Investigate registry, builder, scanner, signer and GitOps failures.
8. Complete a documented operational readiness assessment with evidence.

## 3. End-to-end architecture

```mermaid
flowchart TD
    A["MR checks and approved merge"] --> B["Isolated build publishes one digest"]
    B --> C["Platform SBOMs and scan"]
    B --> D["Signature and builder provenance"]
    C --> E["Verify evidence for that digest"]
    D --> E
    E --> F["Dev review and validation"]
    F --> G["Test acceptance"]
    G --> H["Staging readiness"]
    H --> I["Production approval"]
    I --> J["Reconcile and verify SLOs"]
```

The promotion arrows are logical approval progression, not separate clusters. All four namespaces share cluster-level failure domains; use stronger isolation for production-critical workloads.

## 4. Deliverables

| Deliverable | Acceptance evidence |
| --- | --- |
| Secure OCI image | Dockerfile, image digest, runtime UID and health test |
| Registry record | Actual immutable digest and platform metadata |
| SBOM | CycloneDX and SPDX files bound to artifact |
| Vulnerability scan | Tool/database versions, findings and policy decision |
| Signature | Verified trusted signing identity |
| Provenance | Verified subject, source and trusted builder |
| Release manifest | Digest, source commit, evidence references |
| Promotion policy | Enforced gates, approvals and freshness |
| GitOps change | Reviewed digest-only environment change |
| Operations runbook | Failure triage, quarantine, rollback |
| Acceptance report | Negative tests, evidence and reviewer decision |

## 5. Capstone repository structure

```text
demo-supply-chain/
├── .gitlab-ci.yml
├── Dockerfile
├── .dockerignore
├── README.md
├── src/
│   ├── __init__.py
│   └── server.py
├── tests/
│   ├── test_server.py
│   └── test_release.py
├── policy/
│   ├── __init__.py
│   ├── evaluate.py
│   └── environments.json
├── evidence/
│   ├── approved.json
│   └── rejected.json
├── scripts/
│   ├── __init__.py
│   └── promotion_plan.py
└── docs/
    └── OPERATIONS-RUNBOOK.md
```

Use Python 3.12 and Bash in a fresh disposable directory. Create the folders shown above and empty `src/__init__.py`, `policy/__init__.py` and `scripts/__init__.py`. Save each example at the indicated path. The offline track uses sections 6–12 without Docker. The HTTP server is for local training only.

## 6. Application and secure image

`src/server.py`:

```python
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


def response(path):
    if path == "/healthz":
        return 200, {"status": "ok"}
    return 404, {"error": "not found"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, body = response(self.path)
        data = json.dumps(body).encode()
        self.send_response(status)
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


class AppTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(response("/healthz"), (200, {"status": "ok"}))

    def test_missing(self):
        self.assertEqual(response("/missing")[0], 404)


if __name__ == "__main__":
    unittest.main()
```

`Dockerfile`:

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

`.dockerignore`:

```dockerignore
**
!Dockerfile
!src/
src/**
!src/__init__.py
!src/server.py
```

`README.md`:

```markdown
# demo-supply-chain

Disposable Chapter 025 container supply-chain capstone.
Offline tests use synthetic evidence; real artifact verification is separate.
```

### Local application verification

```bash
python -B -m unittest discover -s tests -p test_server.py -v
```

Expect two passing tests. Section 13 builds and runs the image once for the optional integration track. The builder stage checks syntax. Only the source modules enter the runtime stage.

## 7. Offline promotion policy: environment rules

A completed Trivy scan can return zero with critical findings. Use the remote image source and approved digest as in Chapter 022. Check scanner completion, database freshness, platform coverage and report identity before deriving the policy inputs. Test a completed scan containing a critical finding separately from a scanner error. Both must block this exercise. The JSON records below simulate the results of those checks.

`policy/environments.json`:

```json
{
  "demo-dev": {
    "max_scan_age_hours": 72,
    "required_roles": [
      "engineering-owner"
    ]
  },
  "demo-test": {
    "max_scan_age_hours": 48,
    "required_roles": [
      "test-owner"
    ]
  },
  "demo-staging": {
    "max_scan_age_hours": 24,
    "required_roles": [
      "release-owner",
      "test-owner"
    ]
  },
  "demo-prod": {
    "max_scan_age_hours": 12,
    "required_roles": [
      "release-owner",
      "operations-owner"
    ]
  }
}
```

These training rules use Chapter 024’s role names and maximum scan ages. The capstone combines the four stage records in one synthetic release snapshot. Each decision checks the selected stage and all its predecessors. A stage’s `checks_passed` represents its recorded validation result. A full plan replays completed decisions for review. It cannot grant future approvals.

## 8. Offline release evidence

`evidence/approved.json`:

```json
{
  "release_id": "demo-025",
  "source_commit": "0123456789abcdef0123456789abcdef01234567",
  "image": "registry.example.com/training/demo-app@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "image_digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "trusted_builder": true,
  "tests_passed": true,
  "scan_completed": true,
  "scan_age_hours": 2,
  "critical_findings": 0,
  "high_findings": 0,
  "sbom_verified": true,
  "signature_verified": true,
  "provenance_verified": true,
  "source_verified": true,
  "provenance_commit": "0123456789abcdef0123456789abcdef01234567",
  "approved_exceptions": [],
  "stages": {
    "demo-dev": {
      "digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "approvals": [
        "engineering-owner"
      ],
      "checks_passed": true
    },
    "demo-test": {
      "digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "approvals": [
        "test-owner"
      ],
      "checks_passed": true
    },
    "demo-staging": {
      "digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "approvals": [
        "release-owner",
        "test-owner"
      ],
      "checks_passed": true
    },
    "demo-prod": {
      "digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "approvals": [
        "release-owner",
        "operations-owner"
      ],
      "checks_passed": true
    }
  }
}
```

`evidence/rejected.json`:

```json
{
  "release_id": "demo-025-bad",
  "source_commit": "not-a-commit",
  "image": "registry.example.com/training/demo-app:latest",
  "image_digest": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "trusted_builder": false,
  "tests_passed": false,
  "scan_completed": false,
  "scan_age_hours": 999,
  "critical_findings": 1,
  "high_findings": 4,
  "sbom_verified": false,
  "signature_verified": false,
  "provenance_verified": false,
  "source_verified": false,
  "provenance_commit": "0123456789abcdef0123456789abcdef01234567",
  "approved_exceptions": [],
  "stages": {}
}
```

**Critical trust limitation:** These JSON records are untrusted fixtures. A production release gate must fetch evidence from trusted registry, scanner, signing, GitLab approval and build APIs, verify its cryptographic/identity binding and calculate freshness from authoritative timestamps. No self-reported boolean is proof of a signature or trusted build.

## 9. Offline policy evaluator

`policy/evaluate.py`:

```python
import json
import re
import sys
from pathlib import Path

DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
REPOSITORY = "registry.example.com/training/demo-app"
ORDER = ("demo-dev", "demo-test", "demo-staging", "demo-prod")
ROLES = {"engineering-owner", "test-owner", "release-owner", "operations-owner"}

REQUIRED_FLAGS = (
    "trusted_builder",
    "tests_passed",
    "scan_completed",
    "sbom_verified",
    "signature_verified",
    "provenance_verified",
    "source_verified",
)


def evaluate(record, environment, policy):
    if environment not in ORDER:
        return ["unknown environment"]
    failures = []
    for stage in ORDER[:ORDER.index(environment) + 1]:
        failures.extend(f"{stage}: {reason}" for reason in check_stage(record, stage, policy))
    return failures


def check_stage(record, environment, policy):
    errors = []
    if environment not in ORDER or not isinstance(policy, dict):
        return ["unknown environment or invalid policy"]
    config = policy.get(environment)
    if not isinstance(config, dict):
        return ["missing environment configuration"]
    if set(config) != {"max_scan_age_hours", "required_roles"}:
        return ["unexpected or missing policy field"]
    limit = config.get("max_scan_age_hours")
    roles = config.get("required_roles")
    if (type(limit) is not int or limit <= 0 or
            not isinstance(roles, list) or not roles or
            any(not isinstance(role, str) or role not in ROLES for role in roles) or
            len(set(roles)) != len(roles)):
        return ["invalid policy configuration"]
    if not isinstance(record, dict):
        return ["release evidence must be an object"]
    fields = {
        "release_id", "image", "source_commit", "scan_age_hours",
        "critical_findings", "high_findings", "approved_exceptions",
        "provenance_commit", "image_digest", "stages", *REQUIRED_FLAGS,
    }
    if set(record) != fields:
        return ["unexpected or missing release field"]
    release = record.get("release_id")
    if not isinstance(release, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", release):
        errors.append("invalid release ID")
    commit = record.get("source_commit")
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        errors.append("expected a 40-character Git SHA-1 ID")
    if record.get("provenance_commit") != commit:
        errors.append("provenance commit mismatch")
    digest = record.get("image_digest")
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        errors.append("invalid promoted digest")
    elif record.get("image") != f"{REPOSITORY}@{digest}":
        errors.append("unexpected repository or digest")
    for flag in REQUIRED_FLAGS:
        if record.get(flag) is not True:
            errors.append(f"required gate failed: {flag}")

    age = record.get("scan_age_hours")
    if type(age) not in (int, float) or not (0 <= age <= limit):
        errors.append("scan missing, invalid or too old")

    for severity in ("critical_findings", "high_findings"):
        count = record.get(severity)
        if type(count) is not int or count != 0:
            errors.append(f"disallowed or invalid {severity}")

    exceptions = record.get("approved_exceptions")
    if exceptions != []:
        errors.append("training policy does not support exceptions")

    stages = record.get("stages")
    if not isinstance(stages, dict) or set(stages) - set(ORDER):
        return errors + ["invalid stage map"]
    stage = stages.get(environment)
    if not isinstance(stage, dict):
        return errors + ["missing stage"]
    if set(stage) != {"digest", "checks_passed", "approvals"}:
        return errors + ["unexpected or missing stage field"]
    if stage.get("digest") != digest or stage.get("checks_passed") is not True:
        errors.append("stage digest mismatch or failed checks")
    approvals = stage.get("approvals")
    if (not isinstance(approvals, list) or
            any(not isinstance(role, str) for role in approvals) or
            len(approvals) != len(roles) or set(approvals) != set(roles)):
        errors.append("expected each required role exactly once")

    return errors


def unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON field")
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError("invalid JSON number")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=unique_fields, parse_constant=reject_constant)


def load_policy():
    return load(Path(__file__).with_name("environments.json"))


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: evaluate.py <evidence.json> <environment>")

    try:
        evidence = load(sys.argv[1])
        policy = load_policy()
    except (ValueError, OSError, RecursionError) as exc:
        print("DENY: cannot read policy or evidence:", exc, file=sys.stderr)
        raise SystemExit(2)
    errors = evaluate(evidence, sys.argv[2], policy)
    if errors:
        for error in errors:
            print("DENY:", error)
        raise SystemExit(1)
    print("ALLOW: synthetic release record satisfies training policy")


if __name__ == "__main__":
    main()
```

This exercise uses a closed evidence format. Reject missing and unexpected release fields, including contradictory approval flags. Validate the policy fields for every stage evaluated. Review schema changes together with the consumer before adding fields. These checks do not authenticate the people or systems supplying the evidence.

## 10. Policy unit and failure-injection tests

`tests/test_release.py`:

```python
import copy
import json
import unittest
from pathlib import Path
from policy.evaluate import evaluate, load_policy

ROOT = Path(__file__).resolve().parents[1]
GOOD = json.loads((ROOT / "evidence/approved.json").read_text(encoding="utf-8"))
BAD = json.loads((ROOT / "evidence/rejected.json").read_text(encoding="utf-8"))


class ReleasePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = load_policy()

    def deny(self, **updates):
        record = copy.deepcopy(GOOD)
        record.update(updates)
        self.assertTrue(evaluate(record, "demo-prod", self.policy))

    def test_valid_release(self):
        self.assertEqual(evaluate(GOOD, "demo-prod", self.policy), [])

    def test_rejected_fixture(self):
        self.assertTrue(evaluate(BAD, "demo-prod", self.policy))

    def test_mutable_tag(self):
        self.deny(image="registry.example.com/training/demo-app:latest")

    def test_digest_mismatch(self):
        self.deny(image_digest="sha256:" + "b" * 64)

    def test_untrusted_builder(self):
        self.deny(trusted_builder=False)

    def test_missing_tests(self):
        self.deny(tests_passed=False)

    def test_scanner_error(self):
        self.deny(scan_completed=False)

    def test_stale_scan(self):
        self.deny(scan_age_hours=13)

    def test_critical_finding(self):
        self.deny(critical_findings=1)

    def test_missing_sbom(self):
        self.deny(sbom_verified=False)

    def test_invalid_signature(self):
        self.deny(signature_verified=False)

    def test_invalid_provenance(self):
        self.deny(provenance_verified=False)

    def test_unverified_source(self):
        self.deny(source_verified=False)

    def test_missing_approver(self):
        stages = copy.deepcopy(GOOD["stages"])
        stages["demo-prod"]["approvals"] = ["release-owner"]
        self.deny(stages=stages)

    def test_wrong_repository(self):
        self.deny(image="other.invalid/demo@" + GOOD["image_digest"])

    def test_wrong_commit(self):
        self.deny(source_commit="b" * 40)

    def test_missing_release(self):
        self.deny(release_id="")

    def test_wrong_roles(self):
        for roles in [["x", "y"], ["release-owner", "release-owner "],
                      ["release-owner", "release-owner"]]:
            stages = copy.deepcopy(GOOD["stages"])
            stages["demo-prod"]["approvals"] = roles
            self.deny(stages=stages)

    def test_each_stage(self):
        for env in self.policy:
            with self.subTest(env=env):
                stages = copy.deepcopy(GOOD["stages"])
                stages[env]["digest"] = "sha256:" + "b" * 64
                self.deny(stages=stages)
                stages[env].update(digest=GOOD["image_digest"], checks_passed=False)
                self.deny(stages=stages)
                del stages[env]
                self.deny(stages=stages)

    def test_age_boundaries(self):
        for env, rules in self.policy.items():
            limit = rules["max_scan_age_hours"]
            self.assertEqual(evaluate(dict(GOOD, scan_age_hours=limit), env, self.policy), [])
            self.assertTrue(evaluate(dict(GOOD, scan_age_hours=limit+1), env, self.policy))

    def test_invalid_types(self):
        self.deny(scan_age_hours=True)
        self.deny(high_findings=False)
        self.deny(source_commit=int("1" * 40))
        self.deny(stages=None)

    def test_risk_policy(self):
        self.deny(high_findings=1)
        self.deny(approved_exceptions=["unreviewed"])

    def test_unknown_environment(self):
        self.assertTrue(evaluate(GOOD, "demo-unknown", self.policy))

    def test_malformed_scan_age(self):
        self.deny(scan_age_hours="today")


if __name__ == "__main__":
    unittest.main()
```

Execute:

```bash
(
  set -e
  python -m unittest discover -s tests -v
  python policy/evaluate.py evidence/approved.json demo-prod
  status=0
  python policy/evaluate.py evidence/rejected.json demo-prod || status=$?
  test "$status" -eq 1
)
```

Expected: **26 tests** pass (2 application and 24 policy tests). Approval returns 0, denial returns 1 and unreadable or malformed JSON returns 2.

For a clean CI pipeline, assert rejection within tests; do not run the rejected fixture as an unguarded success-path job.

## 11. Generate a digest-only promotion plan

`scripts/promotion_plan.py`:

```python
import json
import sys
from policy.evaluate import ORDER, evaluate, load, load_policy


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.promotion_plan <evidence.json>")

    try:
        evidence = load(sys.argv[1])
        policy = load_policy()
    except (ValueError, OSError, RecursionError) as exc:
        print("DENY:", exc, file=sys.stderr)
        raise SystemExit(2)
    for env in ORDER:
        failures = evaluate(evidence, env, policy)
        if failures:
            raise SystemExit(f"DENY {env}: {', '.join(failures)}")

    plan = {
        "synthetic": True,
        "release_id": evidence["release_id"],
        "image": evidence["image"],
        "source_commit": evidence["source_commit"],
        "environments": [
            {
                "namespace": env,
                "image": evidence["image"],
                "action": "open-reviewed-gitops-merge-request",
            }
            for env in ORDER
        ],
    }
    print(json.dumps(plan, indent=2))


if __name__ == "__main__":
    main()
```

Run from the repository root:

```bash
python -m scripts.promotion_plan evidence/approved.json
```

Expected: a JSON plan for four namespaces, each referencing **exactly the same digest**. This is a planning artifact only; it does not create GitLab MRs, change Helm values, trigger Argo CD or approve production.

## 12. GitLab CI — offline acceptance pipeline

`.gitlab-ci.yml`:

```yaml
workflow:
  rules: &lab_rules
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
    - when: never

stages: [syntax, test, policy, evidence]

default:
  image: python:3.12-slim
  tags: [mr-validation]

syntax:
  rules: *lab_rules
  stage: syntax
  script:
    - python -m compileall -q src tests policy scripts

unit_and_policy_tests:
  rules: *lab_rules
  stage: test
  needs:
    - job: syntax
      artifacts: false
  script:
    # Expect exactly 26 tests in this fixture. Review the count when adding tests.
    - |
      python -B - <<'PYTEST'
      import unittest
      suite = unittest.defaultTestLoader.discover("tests")
      result = unittest.TextTestRunner(verbosity=2).run(suite)
      if (result.testsRun != 26 or not result.wasSuccessful()
              or result.skipped or result.expectedFailures):
          raise SystemExit("Incomplete or failing training suite")
      PYTEST

synthetic_policy_gate:
  rules: *lab_rules
  stage: policy
  needs:
    - job: unit_and_policy_tests
      artifacts: false
  script:
    - python policy/evaluate.py evidence/approved.json demo-prod
    - |
      status=0
      python policy/evaluate.py evidence/rejected.json demo-prod || status=$?
      test "$status" -eq 1

promotion_plan:
  rules: *lab_rules
  stage: evidence
  needs:
    - job: synthetic_policy_gate
      artifacts: false
  script:
    - python -m scripts.promotion_plan evidence/approved.json > promotion-plan.json
  artifacts:
    paths:
      - promotion-plan.json
    expire_in: 7 days
```

Use a nonprivileged `mr-validation` runner eligible for both sources. A job can receive write credentials for its own GitLab registry. Keep the release repository separate and verify the effective permissions. This pipeline validates synthetic evidence only. It does not build, scan, sign, publish or promote a real artifact. Its green result proves only that synthetic acceptance tests pass. A production pipeline requires independently governed trusted build/sign/scan integrations and enforcement outside contributor-controlled CI YAML.

## 13. Authorized integration track: build, scan, SBOM and sign

Complete this section only with an approved disposable registry and verified tool versions.

### Step A — Build, run and publish once

Use a clean committed capstone checkout. Run the single Bash script assembled from [Chapter 021](./021-secure-container-image-builds-registries-immutable-tags.md), section 5, steps 5–10, against this checkout. Its local tag is temporary. Record the source commit, non-root UID/GID, read-only settings, health response and verified registry reference. Stop on any mismatch between the push receipt and registry digest. Preserve the reference in the release record outside the checkout. Never rebuild for a later environment.

### Step B — Scan and generate SBOMs

Follow [Chapter 022](./022-container-image-vulnerability-scanning-sbom-dependency-security.md), section 6, step 5, with the exact reference from step A. Use a fresh private reports directory and a read-only identity. Generate both SBOM formats and a vulnerability report per required platform. Check inventory, scan freshness, report hashes, coverage and policy outcome. A scanner failure or missing evidence blocks signing. The Chapter 022 evaluator tests report structure and thresholds only. Production needs an authoritative decision tied to the digest.

### Step C — Sign and verify the exact digest

Use [Chapter 023](./023-container-image-signing-provenance-attestations-slsa-supply-chain-controls.md), sections 5–9, with the reference from step A. Confirm transparency-log disclosure is authorized. Keep disposable signing keys outside the checkout and verify using separate read-only access. Record signer identity, predicate type, verified subject and negative test results. The manual training predicate cannot satisfy the production builder requirement in step D.

### Step D — Real promotion authorization

Before a release decision, authoritative automation must:

1. Read the image digest from the registry.
2. Confirm scan target and SBOM subject match that digest.
3. Confirm scanner success, coverage and freshness.
4. Verify image signature with an approved signer.
5. Verify trusted-builder provenance and source commit.
6. Query actual GitLab MR approvals and protected-branch state.
7. Apply centrally enforced environment policy. Verify distinct approvers, stage history, scan age, retention and approval scope again before each promotion.
8. Open a reviewed GitOps MR changing only the intended digest.

Do **not** reuse `evidence/approved.json` as authoritative production evidence.

## 14. GitOps deployment model

Suggested GitOps tree:

```text
gitops-repo/
├── charts/demo-app/
├── environments/
│   ├── dev/values.yaml
│   ├── test/values.yaml
│   ├── staging/values.yaml
│   └── prod/values.yaml
└── argocd/
    ├── demo-dev.yaml
    ├── demo-test.yaml
    ├── demo-staging.yaml
    └── demo-prod.yaml
```

Example environment values:

```yaml
image:
  repository: registry.example.com/training/demo-app
  digest: sha256:<ACTUAL_VERIFIED_DIGEST>
```

Helm template:

```yaml
image: "{{ .Values.image.repository }}@{{ .Values.image.digest }}"
```

Replace the entire `sha256:<ACTUAL_VERIFIED_DIGEST>` value with the verified digest, including one `sha256:` prefix. Compare the rendered repository and digest with the approved reference. Argo CD uses Helm for rendering and manages the application lifecycle. Each Argo CD Application targets its own namespace in the shared cluster. Production synchronization should follow explicit approvals and change governance.

## 15. Enterprise failure-injection matrix

| Test | Fault | Expected enforcement | Evidence |
| --- | --- | --- | --- |
| 1 | Mutable image tag | DENY | Policy test |
| 2 | Mismatched digest | DENY | Policy test |
| 3 | Untrusted builder | DENY | Policy test |
| 4 | Unit test failure | DENY | Policy test |
| 5 | Scanner execution failure | DENY | Policy test |
| 6 | Stale vulnerability scan | DENY | Policy test |
| 7 | Critical finding | DENY | Policy test |
| 8 | Missing SBOM | DENY | Policy test |
| 9 | Invalid signature | DENY | Policy test |
| 10 | Invalid provenance | DENY | Policy test |
| 11 | Wrong source commit | DENY | Policy test |
| 12 | Missing production approver | DENY | Policy test |
| 13 | Unknown environment | DENY | Policy test |
| 14 | Wrong Cosign public key | Verification failure | Optional registry lab |
| 15 | Unsigned digest | Verification failure | Optional registry lab |
| 16 | Registry digest deleted | Promotion/rollback blocked | Optional isolated registry test |
| 17 | Admission rejects image | Workload blocked | Optional disposable namespace |
| 18 | Argo CD desired/live drift | Detect and reconcile per policy | Optional GitOps lab |

Tests 1–13 are covered by the supplied offline policy unit tests. Tests 14–18 require authorized integration environments and must not be marked complete based on synthetic fixtures.

## 16. SRE incident simulation

**Scenario:** A previously approved image has a newly disclosed critical vulnerability. Simultaneously, the registry has garbage-collected an older rollback digest, and a signer identity is suspected compromised.

### Incident commander workflow

1. Record the active digest, environments and affected workloads.
2. Stop new promotions; preserve approved audit evidence.
3. Determine whether exploitation is active and whether containment is required.
4. Identify affected components using trusted SBOM and scanner evidence.
5. Distrust compromised signing identity in verification policy.
6. Check which known-good digests are still retained and signed by trusted identities.
7. Rebuild from reviewed source using patched dependencies and a trusted builder.
8. Scan, sign, attest and verify the new digest.
9. Promote through an approved emergency GitOps change.
10. Verify Argo CD health, readiness, error rates and latency.
11. Document restoration time, gaps in retention and corrective actions.

**Never** roll back to an unavailable or untrusted digest, or disable signature policy as a shortcut.

## 17. Operations runbook

Create `docs/OPERATIONS-RUNBOOK.md`:

```markdown
# Container Supply-Chain Operations Runbook

## Triage
1. Identify commit, builder, image repository and immutable digest.
2. Verify trusted scan/SBOM/signature/provenance records for that digest.
3. Check registry reachability, permissions, retention and platform support.
4. Determine whether failure is a security rejection or CI infrastructure outage.
5. Inspect GitOps MR approval, Argo CD sync and application health.

## Containment
- Freeze promotion of suspicious artifacts.
- Quarantine compromised runners/signers and revoke affected credentials.
- Preserve nonsecret audit evidence.
- Do not bypass mandatory admission or signature policies.

## Recovery
1. Select a retained, approved and trusted digest or rebuild securely.
2. Reverify all release evidence.
3. Propose a reviewed GitOps digest change.
4. Confirm Argo CD reconciliation and workload SLOs.
5. Compare actual recovery time with the recovery time objective (RTO). Record the timeline, root cause and follow-up actions.

## Escalation
Security: signer compromise, suspected malicious image, secret exposure.
Platform: registry outage, build runner compromise, admission policy failure.
Release owner: failed promotion, approval dispute, rollback decision.
```

## 18. Operational reliability metrics

| Signal | What to measure |
| --- | --- |
| Build-to-publish duration | p50/p95 by runner pool |
| Registry digest availability | Successful pull/inspect for approved artifacts |
| Scan and SBOM coverage | Verified artifacts / published artifacts |
| Scan freshness | Time since trusted advisory database update |
| Signed artifact coverage | Valid signatures / release candidates |
| Trusted provenance coverage | Verified builder attestations / candidates |
| Promotion lead time | Approval to healthy deployment |
| Failed promotion rate | Security vs infrastructure vs application failures |
| Rollback readiness | Retained known-good digests with valid evidence |
| Recovery time | Detection to restored SLOs |

Use measured baselines before setting numeric SLOs. Shared-cluster namespace isolation does not remove cluster-wide reliability risks.

## 19. Acceptance scoring

| Category | Points |
| --- | ---: |
| Secure image build and runtime | 15 |
| SBOM and vulnerability scanning | 15 |
| Signature and provenance verification | 15 |
| Release policy and negative tests | 20 |
| Digest-consistent GitOps promotion design | 10 |
| Registry retention and rollback | 10 |
| Operational runbook and incident response | 10 |
| Evidence and reviewer sign-off | 5 |
| **Total** | **100** |

**Offline lab completion:** All 26 local unit tests pass, the approved synthetic fixture is accepted, the rejected fixture is denied, and a four-environment same-digest promotion plan is generated. This qualifies as **Offline Policy Lab Complete**, not production release readiness.

**Full capstone completion:** At least 85/100 **and** all critical controls are demonstrated against real authorized artifacts: non-root runtime, verified image digest, real SBOM/scan coverage, trusted signature/provenance verification, protected publishing identities, enforceable release authorization and rollback availability. Failure of any critical control means **Not Ready**, regardless of score.

## 20. Evidence worksheet

```text
CHAPTER 025 — ENTERPRISE SUPPLY-CHAIN CAPSTONE
Date:
GitLab project and MR:
Protected source commit:
Trusted build runner and identity:
Base image reference:
Published image repository:
Actual OCI manifest/index digest:
Supported platforms:
Runtime UID and health check:
Trivy version / DB timestamp / report:
Syft version / CycloneDX / SPDX:
Signature signer / verification result:
Provenance subject / trusted builder:
Production policy version:
Offline unit tests:
Negative integration tests:
Dev GitOps MR and digest:
Test GitOps MR and digest:
Staging GitOps MR and digest:
Production GitOps MR and digest:
Argo CD application health:
Registry retention and rollback digest:
Incident drill / recovery time:
Reviewer:
Decision: Offline Lab Complete / Full Capstone Ready / Not Ready
Risks / owners / due dates:
```

## 21. Knowledge checks

1. Why must promotion use a single immutable image digest?
2. Why is a self-reported `signature_verified` boolean not sufficient for production?
3. What is the difference between a signature, an SBOM and provenance?
4. How should a pipeline behave when the scanner database cannot be updated?
5. Why must production approvers be verified against GitLab's authoritative approval state?
6. What happens if a rollback digest is garbage-collected?
7. Why can a valid signature become untrusted after signer compromise?
8. What additional isolation may be needed beyond namespaces for critical production workloads?

## 22. Part 05 completion

Track the offline and integration decisions separately. Do not award live control points for synthetic evidence. Chapters 021–025 establish the enterprise container supply-chain foundation: secure builds, registries and digests, scanning and SBOMs, signatures and provenance, release policies, and an end-to-end operational acceptance exercise.

## Official references

- [Python JSON decoding and repeated names](https://docs.python.org/3.12/library/json.html)

- [Python test outcomes and skips](https://docs.python.org/3.12/library/unittest.html)
- [GitLab registry authentication](https://docs.gitlab.com/user/packages/container_registry/authenticate_with_container_registry/)
- [Registry retention](https://docs.gitlab.com/user/packages/container_registry/reduce_container_registry_storage/)
- [GitLab job rules](https://docs.gitlab.com/ci/jobs/job_rules/)
- [Kubernetes images](https://kubernetes.io/docs/concepts/containers/images/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [SLSA artifact verification](https://slsa.dev/spec/v1.2/verifying-artifacts)
- [Trivy exit status and findings](https://trivy.dev/docs/latest/configuration/others/)
- [Trivy image options](https://trivy.dev/docs/latest/references/configuration/cli/trivy_image/)
- [Syft SBOM generation](https://oss.anchore.com/docs/guides/sbom/getting-started/)
- [Sigstore verification](https://docs.sigstore.dev/cosign/verifying/verify/)
- [Docker multi-stage builds](https://docs.docker.com/build/building/multi-stage/)
- [Docker build context](https://docs.docker.com/build/concepts/context/)
- [Argo CD and Helm](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/)

---

[← Previous · 024](024-secure-cicd-supply-chain-policies-artifact-promotion-registry-governance.md) · [GitOps index](../README.md) · [Next · 026 →](../06-kubernetes-deployment-fundamentals/026-kubernetes-deployment-fundamentals-gitlab-cicd-gitops.md)
