# Chapter 059 — Feature Flags, Experimentation and Progressive Release Observability

**Track:** GitLab CI/CD, Helm, GitOps & Argo CD — Enterprise Tutorial Series  
**Part 12:** Progressive Delivery and Advanced Deployment Strategies  
**Chapter:** 059 / 100  
**Audience:** Platform Engineers, SREs, DevSecOps, Application Engineers and Release Managers

> **Lab safety:** Use disposable staging systems and synthetic identities. Never run uncontrolled experiments on real users, place secrets in flags, or assume disabling a feature reverses database writes or other side effects.

## 1. Learning objectives

By completing this chapter you will:

1. Distinguish deployment, release, feature exposure and experiment assignment.
2. Design safe feature flags, kill switches, prerequisites and expiry policies.
3. Implement deterministic cohort assignment and audit targeting decisions.
4. Connect GitLab, GitOps and Argo Rollouts to application feature exposure.
5. Define experiment guardrails, telemetry, SLOs and decision criteria.
6. Detect sample-ratio mismatch, metric contamination and sticky-assignment failures.
7. Practice progressive activation, emergency disable and rollback.
8. Create release evidence and production-ready runbooks.

## 2. Progressive delivery control planes

Continue from [Chapter 058](058-blue-green-deployment-preview-validation-zero-downtime-cutover-operations.md).

~~~text
Source MR -> GitLab build/test/scan -> immutable digest
                      |
               protected GitOps MR
                      |
                   Argo CD
                      |
                 Argo Rollouts
                 /          \
          stable version  candidate version
                      |
            application feature SDK
                      |
        flag service / local fallback
                      |
       deterministic cohort assignment
                      |
       telemetry + experiment analysis
                      |
        continue / hold / kill switch
~~~

**Important distinction:** Argo Rollouts controls deployment revision and traffic exposure; a feature flag controls behavior *inside* an application version. A 10% canary plus a 10% feature flag does not necessarily yield exactly 1% of users, because targeting and routing populations may be correlated or sticky.

## 3. Deployment versus feature release

| Control | Typical owner | Changes | Rollback behavior |
| --- | --- | --- | --- |
| GitLab build | CI platform | Artifact | Select a previously verified digest |
| GitOps promotion | Release/platform | Desired revision | Reviewed Git revert |
| Argo Rollouts | Progressive delivery controller | Replica/traffic exposure | Abort candidate, restore stable |
| Feature flag | Application/product with governance | Runtime feature behavior | Disable flag or restore targeting |
| Experiment | Product/data/SRE | Cohort assignment and analysis | Stop experiment, preserve results |

A feature flag kill switch is often faster than a deployment rollback, but cannot undo already committed writes, emails, charges or other external effects.

## 4. Feature flag taxonomy and ownership

| Flag type | Example | Expected lifecycle |
| --- | --- | --- |
| Release flag | New search UI | Temporary, remove after rollout |
| Operational kill switch | Disable expensive enrichment | Retained with periodic tests |
| Experiment flag | Variant A/B | Time-boxed with analysis plan |
| Permission flag | Enable capability for approved tenant | Separate server-side authorization required |
| Migration flag | Switch read path to new store | Explicit dual-read/write compatibility plan |

**Security:** flags must never be the only authorization mechanism for protected actions. Server-side authorization, IAM, RBAC and data-access checks remain mandatory.

Document each flag with owner, purpose, environment, creation/expiry date, default, failure mode, allowed cohorts, audit sensitivity, cleanup issue and rollback instructions.

## 5. Flag evaluation contract

OpenFeature defines an optional string targeting key in the evaluation context. Some providers require it for fractional targeting or overrides. Check the provider contract and test missing keys. The stable identity requirement and the HMAC algorithm below are choices for this lab. OpenFeature does not guarantee identical cohorts across providers.

The lab requires these controls for feature evaluation.

- **Stable identity:** pseudonymous user or tenant identifier appropriate for the use case.
- **Deterministic assignment:** the same identity stays in the same cohort during an experiment.
- **Versioned configuration:** auditable flag revision and rule changes.
- **Fail-safe fallback:** deliberate behavior when the flag service is unavailable.
- **Exposure event:** emitted only when the assigned experience is actually delivered.
- **Telemetry:** errors, latency, saturation and business outcomes by variant.
- **Privacy controls:** avoid raw personal identifiers in logs or metrics labels.

Do not use Python's built-in hash() for cross-process assignment: its hash randomization can change bucket placement between processes.

## 6. Runnable deterministic cohort assignment

Save as `ci/cohort.py`. Use a stable, versioned HMAC key from approved secret delivery. The lab uses synthetic data. An integer basis point is 0.01 percentage points. Keep experiment ID, identity format, key version and bucketing algorithm fixed.

~~~python
import hashlib
import hmac
import json

def bucket(identifier: str, experiment: str, key: bytes) -> int:
    for value in (identifier, experiment):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("nonempty identity and experiment required")
    if not isinstance(key, bytes) or not key:
        raise ValueError("nonempty key bytes required")
    payload = json.dumps([experiment, identifier], ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    digest = hmac.new(key, payload, hashlib.sha256).digest()
    return int.from_bytes(digest[:8], "big") % 10000

def enabled(identifier: str, experiment: str, key: bytes, bps: int) -> bool:
    if type(bps) is not int or not 0 <= bps <= 10000:
        raise ValueError("expected integer basis points from 0 through 10000")
    return bucket(identifier, experiment, key) < bps

if __name__ == "__main__":
    for index in range(10000):
        print(bucket(f"synthetic-{index}", "new-search-v1", b"lab-only"))
~~~

Use canonical IDs supplied by the identity system. A JSON array keeps the fields separate even when IDs contain delimiters. For multiple SDKs compare exact serialized bytes and bucket fixtures across languages. This function only calculates targeting. It cannot authorize actions or enforce expiry.

A rising release threshold preserves earlier members while adding new ones. A fixed A/B experiment instead freezes each eligible unit’s original arm. To ramp enrollment during an experiment, use a separate assignment namespace for eligibility and preserve the original arm in the assignment record.

## 7. Example feature configuration

Save as `flags/staging.json`. This illustrative provider contract uses 1,000 basis points for a 10% release. Its historical expiry deliberately exercises rejection. Never apply it with kubectl.

~~~json
{
  "name": "new-search",
  "environment": "staging",
  "owner": "search-platform",
  "assignmentId": "new-search-v1",
  "keyReference": "secret-manager://staging/assignment-v1",
  "defaultEnabled": false,
  "enabledBps": 1000,
  "prerequisite": "search-v2-api-healthy",
  "expiresAt": "2026-11-30T00:00:00Z",
  "killSwitchEnabled": false
}
~~~

Save this narrow staging validator as `ci/validate_flags.py`. It checks a single flag and fixes the targeting contract. An approved, future UTC expiry is required for a positive trial. Never move the system clock to obtain approval.

~~~python
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj

def validate(obj, now):
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("expected a timezone-aware clock")
    fixed = dict(name="new-search", environment="staging", owner="search-platform",
                 assignmentId="new-search-v1",
                 keyReference="secret-manager://staging/assignment-v1",
                 prerequisite="search-v2-api-healthy")
    if type(obj) is not dict or set(obj) != set(fixed) | {
            "defaultEnabled", "enabledBps", "expiresAt", "killSwitchEnabled"}:
        raise ValueError("unexpected configuration shape")
    if any(obj[k] != v for k, v in fixed.items()):
        raise ValueError("unexpected flag scope")
    if obj["defaultEnabled"] is not False or type(obj["killSwitchEnabled"]) is not bool:
        raise ValueError("unsafe default or invalid switch")
    bps = obj["enabledBps"]
    if type(bps) is not int or not 0 <= bps <= 10000:
        raise ValueError("invalid allocation")
    if type(obj["expiresAt"]) is not str or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", obj["expiresAt"]):
        raise ValueError("expected whole-second UTC expiry")
    end = datetime.strptime(obj["expiresAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if end <= now:
        raise ValueError("flag expired")

if __name__ == "__main__":
    raw = Path(sys.argv[1]).read_text(encoding="utf-8")
    validate(json.loads(raw, object_pairs_hook=unique), datetime.now(timezone.utc))
~~~

Run `python3 ci/validate_flags.py flags/staging.json`. A zero exit means this limited policy passed. Validate again against a trusted clock at mutation and evaluation time. Use an offset-aware clock and disable at the exact expiry instant. The historical example should fail once expired. Emergency disable must remain available even if normal edits are blocked by expiry.

## 8. Feature service availability and fail-safe defaults

Choose behavior explicitly:

| Failure | Possible fallback | Decision |
| --- | --- | --- |
| Flag provider unreachable | Cached last-known-good value | Only when cache age and safety are acceptable |
| Flag config malformed | Disable risky feature | Alert and investigate |
| Unknown user/tenant | Conservative default | Avoid unauthorized exposure |
| Missing prerequisite | Disable dependent flag | Preserve application compatibility |
| Emergency kill switch | Force feature off | Verify propagation and active sessions |
| Provider stale | Bounded cache TTL and audit | Avoid indefinite outdated targeting |

For this staging flag, deny unauthorized requests first. Force the legacy path on kill, unknown identity, expiry, provider failure, invalid configuration or unhealthy prerequisites. Only then evaluate the threshold. Preserve authorization on the legacy path. A disconnected SDK might miss a kill signal, so expire cached enablement and test an independent shutdown path.

For critical operations, a fail-closed default may be appropriate. For availability-sensitive but low-risk features, a bounded last-known-good cache may be better. Document the tradeoff.

## 9. Instrumentation and experiment telemetry

Use low-cardinality dimensions:

~~~text
feature_evaluations_total{flag="new-search",variant="treatment",result="enabled"}
http_requests_total{environment="staging",service="search-api",experiment="new-search-v1",variant="treatment",status="200"}
http_request_duration_seconds_bucket{environment="staging",service="search-api",experiment="new-search-v1",variant="control",le="0.5"}
feature_exposure_total{environment="staging",experiment="new-search-v1",variant="treatment"}
~~~

Avoid raw user IDs, email addresses or high-cardinality tenant IDs as Prometheus labels. Detailed exposure events belong in a privacy-reviewed analytics store with appropriate access and retention controls.

**Assignment is not exposure.** A user assigned treatment but never seeing the feature should not be counted as exposed when interpreting feature-exposure metrics.

## 10. Core PromQL guardrails

Use the instrumentation above with a dedicated staging source. Compare control and treatment separately. These diagnostic queries assume a 15-second scrape cadence. A release decision requires independent evidence that all expected targets and status classes are present, healthy and fresh.

### Treatment 5xx fraction

For this lab, hold below 100 estimated requests per five minutes. Match numeric status codes 500–599 only. A missing status label or a label such as 5xx invalidates the telemetry contract. Stop if the fraction exceeds 0.01. Initialize the expected error counter at zero so a measured zero can be distinguished from an absent series. Never substitute zero for an unknown result.

~~~promql
sum(increase(http_requests_total{environment="staging",service="search-api",experiment="new-search-v1",variant="treatment",status=~"5[0-9][0-9]"}[5m]))
/
(sum(increase(http_requests_total{environment="staging",service="search-api",experiment="new-search-v1",variant="treatment"}[5m])) >= 100)
~~~

### Treatment P95 latency

Use classic histogram buckets in seconds. Hold if the histogram has fewer than 100 estimated observations. The illustrative upper bound of 500 ms equals 0.5 seconds.

~~~promql
histogram_quantile(0.95, sum by (le) (
  rate(http_request_duration_seconds_bucket{environment="staging",service="search-api",experiment="new-search-v1",variant="treatment"}[5m])
))
and
(sum(increase(http_request_duration_seconds_bucket{environment="staging",service="search-api",experiment="new-search-v1",variant="treatment",le="+Inf"}[5m])) >= 100)
~~~

### Exposure event distribution

~~~promql
sum by (variant) (increase(feature_exposure_total{environment="staging",experiment="new-search-v1"}[30m]))
~~~

These are estimated event counts. Repeated visits can generate multiple events for one unit. Hold on missing, nonfinite, stale or incomplete telemetry. Check scrape health and gaps independently because historical samples can still produce a value after collection stops. Track timeouts and application failures that never produce a 5xx separately.

## 11. Experiment design

Before an experiment starts, document:

1. Hypothesis and primary success metric.
2. Guardrail metrics and stop conditions.
3. Randomization unit (user, tenant, session or cluster).
4. Assignment persistence and mutually exclusive cohorts.
5. Eligibility, exclusions and privacy/consent requirements.
6. Minimum detectable effect, sample-size estimate and analysis duration.
7. Sample-ratio mismatch detection.
8. Sequential testing or peeking policy.
9. Decision owner and retrospective documentation.

Do not declare statistical significance based on repeatedly checking a conventional p-value without a valid sequential-testing plan. Small cohorts, highly correlated tenant populations and uneven traffic can invalidate simple comparisons.

## 12. Feature flags and Argo Rollouts

A release may follow:

~~~text
1. Deploy candidate code with feature disabled.
2. Verify canary/blue-green health.
3. Promote application revision to stable.
4. Enable feature for internal synthetic identities.
5. Increase feature cohort: 1% -> 5% -> 10% -> 25% -> 50% -> 100%.
6. At each step evaluate error, latency, business and data-integrity guardrails.
7. Disable flag immediately on regression; decide whether code rollback is also needed.
8. Remove temporary flag after stabilization.
~~~

Do not assume the percentages translate directly into request shares. Feature targeting may be per user or tenant, while Rollouts routes per request or connection. If the new feature changes database schema or writes, evaluate compatibility before both flag rollback and deployment rollback.

## 13. GitLab CI/CD policy checks

Use the section 7 validator in this integration skeleton. Provide the two application test modules, a hash-locked test dependency file including pytest and a reviewed proposal script. Replace all runner images with approved digest pins before enabling CI. The expired fixture must stop this pipeline.

~~~yaml
stages: [validate, test, promote]

.flag_checks:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'

validate_flags:
  extends: .flag_checks
  stage: validate
  image: python:3.12-slim
  script:
    - python3 ci/validate_flags.py flags/staging.json

test_feature_off:
  extends: .flag_checks
  stage: test
  image: python:3.12-slim
  script:
    - python3 -m pip install --require-hashes -r requirements-test.txt
    - python3 -m pytest tests/test_feature_disabled.py -q

test_feature_on:
  extends: .flag_checks
  stage: test
  image: python:3.12-slim
  script:
    - python3 -m pip install --require-hashes -r requirements-test.txt
    - python3 -m pytest tests/test_feature_enabled.py -q

propose_promotion:
  stage: promote
  image: registry.example.internal/ci/gitlab-client:PINNED_VERSION
  script:
    - ./ci/propose_flag_change.sh
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
~~~

The validation and both test jobs explicitly include merge request pipelines. Require them on the reviewed head. The proposal job may open an MR only. Keep flag-provider write credentials out of test and proposal jobs. Run CI Lint against the target GitLab instance. A pipeline passing does not itself enforce production approvals, and changing a flag in a remote SaaS provider may bypass GitOps if permissions are too broad. Apply provider RBAC, change logs and approval policy at the actual flag mutation boundary.

## 14. Flag lifecycle governance

Each release flag must have an expiry and owner. Review stale flags monthly or on the team's approved cadence. Remove unused code branches, tests, configuration and targeting rules after a successful rollout.

Operational kill switches may be long-lived but require periodic exercises. A disabled flag can still incur technical debt or unintended side effects if code paths diverge over time.

## 15. Lab A — Deterministic cohort assignment

Run from the repository root with Python 3.10 or newer. Each invocation prints only synthetic bucket numbers.

~~~bash
set -eu -o pipefail
tmp=$(mktemp -d)
trap 'rm -f "$tmp/first" "$tmp/second"; rmdir "$tmp"' EXIT
PYTHONHASHSEED=1 python3 ci/cohort.py > "$tmp/first"
PYTHONHASHSEED=2 python3 ci/cohort.py > "$tmp/second"
cmp "$tmp/first" "$tmp/second"
python3 - "$tmp/first" <<'PY'
import sys
from pathlib import Path
values = [int(x) for x in Path(sys.argv[1]).read_text().splitlines()]
if len(values) != 10000 or any(not 0 <= x < 10000 for x in values):
    raise SystemExit("invalid buckets")
prior = set()
for limit in (0, 100, 500, 1000, 2500, 5000, 10000):
    members = {i for i, x in enumerate(values) if x < limit}
    if not prior <= members:
        raise SystemExit("earlier member lost")
    print(limit, len(members))
    prior = members
PY
~~~

**Pass** when both processes agree, all buckets are valid and each cohort includes the previous one. Check observed counts against the planned distribution separately. Exact counts can differ from expected percentages.

## 16. Lab B — Feature-off and feature-on tests

1. Deploy a test application with the new feature disabled by default.
2. Verify legacy functionality, error rates and authorization.
3. Enable the feature for a synthetic allowlist.
4. Exercise both variants with integration tests.
5. Confirm an evaluation without delivery emits no exposure. Instrument equivalent delivery points in both arms.
6. Confirm no sensitive user identifiers appear in Prometheus labels.

**Pass:** both paths work, and unauthorized access is denied regardless of flag state.

## 17. Lab C — Progressive cohort activation

1. Start with internal synthetic users.
2. Raise treatment eligibility to 1%, then 5%, then 10%.
3. Generate representative test traffic.
4. Verify monotonic eligibility and reconcile unique assignments with actual deliveries separately.
5. Compare control/treatment latency, 5xx and business success.
6. Record approval and metric evidence at each step.

**Pass:** each step has an auditable decision; no automatic progression on missing telemetry.

## 18. Lab D — Kill switch and failure recovery

1. Introduce a deliberately faulty staging-only feature variant.
2. Observe elevated treatment error rate.
3. Activate the emergency kill switch using an authorized identity.
4. Verify propagation delay and that new evaluations return disabled.
5. Check in-flight sessions and external side effects.
6. Decide whether a code rollback is additionally required.
7. Preserve evidence and restore a safe baseline.

**Pass:** feature exposure stops within the agreed objective and customer-like test behavior recovers. Existing writes are evaluated separately.

## 19. Lab E — Provider outage and stale cache

1. Confirm the application's documented default.
2. Simulate temporary provider unavailability in a disposable staging environment.
3. Observe bounded last-known-good cache behavior or fail-closed behavior.
4. Verify alerts on stale config and failed evaluations.
5. Restore provider access.
6. Confirm eventual convergence to the approved flag revision.

**Pass:** the failure mode is predictable, observable and does not bypass authorization.

## 20. Lab F — Sample-ratio mismatch

Start with a fixed 50/50 experiment using independent synthetic users. Count each eligible unit once at assignment. For this example, evaluate at one planned checkpoint using a two-sided exact binomial test with a predeclared investigation threshold of 0.001. Install SciPy in the isolated analysis environment. Save as `ci/check_ratio.py`.

~~~python
from scipy.stats import binomtest

def ratio_check(control, treatment):
    if any(type(n) is not int or n < 0 for n in (control, treatment)):
        raise ValueError("invalid count")
    if control + treatment == 0:
        raise ValueError("no assignments")
    p = binomtest(treatment, control + treatment, p=0.5,
                  alternative="two-sided").pvalue
    return ("HOLD" if p < 0.001 else "NO ALERT"), p

if __name__ == "__main__":
    for counts in [(5000, 5000), (5500, 4500)]:
        print(counts, ratio_check(*counts))
~~~

Run `python3 ci/check_ratio.py`. The balanced fixture should produce NO ALERT and the second should produce HOLD. A low p-value warrants investigation of allocation, eligibility, logging and joins. A passing check does not establish experimental validity. Adapt the test for clustered assignment, different probabilities or repeated monitoring.

Now keep 5,000 assignments per arm and generate one confirmed delivery per assigned user in the fixture. Suppress 500 treatment delivery records. Assignment counts remain balanced, but treatment capture falls to 90% against the independent delivery ledger. In a real experiment users may never reach the feature, so a difference in exposure alone cannot diagnose event loss. Reconcile event IDs and delivery receipts before drawing conclusions.

**Pass** when the first drill detects allocation imbalance and the second identifies logging loss independently. Exclude contaminated data from decisions. Preserve the original randomized denominator for intention-to-treat analysis.

## 21. Lab G — Deploy rollback versus flag disable

1. Deploy candidate code with the feature disabled.
2. Enable the feature for a synthetic cohort.
3. Simulate a feature-only defect.
4. Disable the flag and measure convergence across instances and sessions.
5. Simulate a code-level defect unrelated to the flag.
6. Verify state compatibility. Abort only an in-progress staging rollout when safe. For a completed promotion use an approved recovery release. Reconcile Git with the chosen recovery.
7. Compare recovery time and data compatibility.

**Pass:** operators select the correct recovery control for each failure type.

## 22. Lab H — Experiment evidence and cleanup

Collect release ID, experiment hypothesis, assigned population, actual exposure, primary/guardrail metrics, assignment method, configuration revision, approval, decisions, stop reason and follow-up owner.

Then remove temporary release flags and test-only code paths after reviewing client compatibility. Retain evidence separately under the applicable policy.

**Pass:** the experiment can be audited and repeated without leaking identifiers.

## 23. Production runbook — controlled feature activation

**Preflight:** confirm immutable application digest, flag owner, change window, baseline SLOs, cohort eligibility, assignment stability, minimum sample, privacy review and kill-switch owner.

**Activate:** enable only approved synthetic/internal cohorts first. Verify flag revision and actual exposure.

**Ramp:** increase eligibility in approved increments. At every step compare control/treatment errors, latency, saturation and business metrics.

**Hold/stop:** halt on missing telemetry, sample-ratio mismatch, significant guardrail regression, unauthorized targeting or stale configuration.

**Close:** record final rollout decision, metrics, approvals, config revision, cleanup issue and evidence archive.

## 24. Production runbook — emergency kill switch

1. Declare the incident and record affected feature, version and cohorts.
2. Stop additional activation.
3. Activate the authorized kill switch or approved fallback.
4. Verify propagation to application instances and new evaluations.
5. Check sessions, in-flight work, queues and persistent side effects.
6. Decide whether GitOps application rollback or data recovery is also required.
7. Preserve redacted flag-provider audit logs, application metrics and release evidence.
8. Restore only after a tested fix and independent approval.

Do not assume disabling the flag reverses already executed database writes, charges, messages or external API calls.

## 25. Twelve troubleshooting scenarios

| # | Symptom | Likely cause | Response |
| --- | --- | --- | --- |
| 1 | Same user changes variant | Unstable identity/key version | Restore deterministic assignment |
| 2 | Treatment traffic differs from target | Sticky sessions or targeting rules | Verify actual eligible cohort |
| 3 | Experiment counts mismatch | Exposure instrumentation loss | Stop analysis and repair |
| 4 | Feature enabled for wrong tenant | Broad targeting policy | Kill switch, audit and restrict |
| 5 | Flag service unavailable | Provider outage | Apply tested fallback and alert |
| 6 | Stale flag after disable | SDK cache/stream delay | Check propagation and TTL |
| 7 | Prometheus query returns no series | Missing variant labels | Repair instrumentation |
| 8 | Stable traffic masks failures | Metrics aggregated across variants | Use treatment-specific metrics |
| 9 | Good p-value, bad business outcome | Invalid metric or repeated peeking | Review experiment design |
| 10 | Flag off but errors continue | Code defect or persistent side effect | Roll back code/repair data |
| 11 | Flag changes bypass GitLab approval | Direct provider write access | Enforce provider RBAC/audit |
| 12 | Too many stale flags | Missing ownership/expiry | Remove with tested cleanup |

## 26. Observability dashboard requirements

A production dashboard should display:

- Application digest and Argo CD GitOps revision.
- Argo Rollouts stable/candidate status.
- Feature configuration revision and active cohort percentage.
- Assignment count versus actual exposure count.
- Variant-specific request volume, 5xx and P95/P99 latency.
- Business outcome metrics by control/treatment.
- Flag provider availability and stale-cache age.
- Kill-switch state and last mutation actor.
- Release change ID, approvals and experiment decision.

Avoid high-cardinality personal identifiers and raw customer data in dashboard labels.

## 27. Evidence template

~~~text
Release / change ID:
Application source commit:
Immutable image digest:
GitOps MR and Argo CD revision:
Argo Rollouts revision:
Feature flag and owner:
Flag configuration revision:
Experiment hypothesis:
Randomization unit and assignment key version:
Eligibility and exclusions:
Expected versus actual sample ratio:
Actual exposure count:
Primary metric and guardrail results:
Flag activation history:
Kill switch tested and propagation time:
Decision and approver:
Database/external side-effect assessment:
Audit archive reference:
Cleanup owner and due date:
~~~

## 28. Acceptance criteria

- [ ] Deployment, feature exposure and experiment assignment are independently governed.
- [ ] Stable deterministic assignment and sticky cohorts validated.
- [ ] Feature flags are not used as sole authorization controls.
- [ ] Safe provider-outage behavior and bounded cache staleness tested.
- [ ] Control/treatment telemetry is available without sensitive labels.
- [ ] Experiment sample ratio and minimum exposure are checked.
- [ ] Progressive activation pauses on missing or invalid metrics.
- [ ] Emergency kill switch stops new exposure within measured objective.
- [ ] Rollback decisions consider persistent side effects.
- [ ] GitLab, GitOps, Argo CD and Rollouts release revisions are traceable.
- [ ] Eight labs have results and owners.
- [ ] Temporary flags have expiry and cleanup tasks.
- [ ] Runbooks and audit evidence are reviewed.

## 29. Knowledge check

1. How does feature release differ from code deployment?
2. Why is a stable cohort identifier important?
3. What is the difference between assignment and exposure?
4. Why should Prometheus labels exclude raw user IDs?
5. What is sample-ratio mismatch and why does it matter?
6. Why might a feature kill switch not fully recover a service?
7. How do flag-provider failures influence fail-open versus fail-closed choices?
8. Why can a canary traffic percentage differ from feature eligibility percentage?
9. When should an experiment stop without a winner?
10. How are temporary flags retired safely?

### Answer key

1. Deployment installs code. A release exposes behavior to an eligible population.
2. Stable IDs prevent accidental changes of arm across sessions.
3. Assignment selects an arm. Exposure records delivery of the experience.
4. Personal identifiers create privacy risks and unbounded series counts.
5. A sample-ratio mismatch is an unexpected allocation imbalance that can signal biased selection or missing records.
6. A kill switch cannot undo committed writes or fix defects outside the flagged path.
7. Choose fallback according to the risk of stale access and feature failure. Keep authorization independent.
8. Routing can distribute requests while eligibility selects users or tenants.
9. Stop without a winner on compromised data, safety breaches or inconclusive results at the planned endpoint.
10. Confirm old clients tolerate removal, retire obsolete branches and provider rules, and retain approved evidence.

## 30. References

- [OpenFeature evaluation context](https://openfeature.dev/specification/sections/evaluation-context/)
- [Microsoft Research on sample-ratio mismatch](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/)
- [SciPy exact binomial test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html)
- [Prometheus counter and histogram functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)

- [OpenFeature Specification](https://openfeature.dev/specification/)
- [OpenFeature introduction](https://openfeature.dev/docs/reference/intro/)
- [Argo Rollouts Canary](https://argo-rollouts.readthedocs.io/en/stable/features/canary/)
- [Argo Rollouts Analysis](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)
- [Argo CD Automated Sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Prometheus Querying](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [GitLab merge request pipelines](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/)
- [GitLab Protected Branches](https://docs.gitlab.com/user/project/repository/branches/protected/)

---

[← Previous · 058](058-blue-green-deployment-preview-validation-zero-downtime-cutover-operations.md) · [GitOps index](../README.md) · [Next · 060 →](060-enterprise-progressive-delivery-automated-recovery-capstone.md)
