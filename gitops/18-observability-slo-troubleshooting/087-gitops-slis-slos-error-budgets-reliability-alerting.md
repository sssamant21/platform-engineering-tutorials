# Chapter 087 — GitOps Service-Level Indicators, SLOs, Error Budgets and Reliability Alerting

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 18:** Observability, SLOs and Troubleshooting  
**Chapter:** 087 / 100  
**Audience:** SREs, Platform Engineers, Reliability Engineers, Release Engineers and Incident Commanders

> **Safety:** Use synthetic traffic and staging environments for alert testing and error injection. Do not intentionally degrade production traffic, silence critical pages or halt live deployments without approved change control. SLO targets and release policies are examples; adopt them only after business-owner agreement and baseline measurement.

## 1. Learning outcomes

By the end, you can define user-centric SLIs, construct rolling SLOs, calculate error budgets, write correct PromQL for rates and latency, configure multi-window multi-burn-rate alerts, correlate GitLab and Argo CD changes, implement safe release gates, avoid low-traffic and missing-data pitfalls, and operate incident response from SLO evidence.

## 2. Reliability operating model

~~~text
User journey and business criticality
                 |
          SLI specification
                 |
         approved SLO target
                 |
       error budget + burn rate
                 |
      Prometheus recording rules
                 |
        alerting + SRE routing
                 |
    GitLab/Argo CD release policy
                 |
       rollback / incident RCA
                 |
       monthly SLO review
~~~

Do not equate Kubernetes Pod Ready, Argo CD Healthy or a successful GitLab pipeline with end-user availability.

## 3. SLI versus SLO versus SLA

- **SLI:** a measured indicator such as fraction of eligible requests that succeed.
- **SLO:** a target for an SLI over a specified period, e.g., 99.9% availability over rolling 30 days.
- **SLA:** an externally committed service agreement, potentially with remedies; do not assume internal SLOs are contractual SLAs.
- **Error budget:** allowed amount of bad events/time within the SLO window.

## 4. Define eligible events

A reliable SLI specifies the population, success criteria, excluded traffic, source of truth, label filters, aggregation and missing-data behavior.

For HTTP APIs, classify requests by actual user experience. A 4xx may be a legitimate user error or a service defect; do not universally treat all 4xx as healthy without product agreement.

## 5. Availability math

~~~text
Availability = good eligible events / all eligible events
Error fraction = bad eligible events / all eligible events
Allowed bad events = eligible events * (1 - SLO)
Budget consumed = observed bad events / allowed bad events
Burn rate = observed error fraction / (1 - SLO)
~~~

For 99.9% SLO, error-budget fraction is 0.001. For 1,000,000 eligible requests in the window, 1,000 bad requests exhaust the request-based error budget.

These equations require complete measurements, a positive eligible count and an objective below 100% for burn calculations. With a fractional event allowance, round down only when answering how many whole failures still meet the target. Keep full precision for consumption. A 100% restore target allows no misses. Alert on any missed drill directly, since division by a zero budget is undefined.

## 6. Time-based versus request-based availability

Time-based availability measures successful intervals; request-based availability measures eligible event success. They answer different questions, especially during zero traffic.

Choose one method deliberately. A service with no requests should not automatically be reported as 100% available if the SLI definition requires active probes.

## 7. Latency SLI

Measure the fraction of eligible requests completing in at most 500 ms. For this example the classic histogram records every eligible elapsed time once, including completed errors. Availability is evaluated separately. Define timeout handling at the caller boundary and count requests that exceed the deadline. If the objective requires both success and speed, restrict only the numerator to successes.

~~~promql
sum by (cluster_id, environment, service_name) (
  rate(demo_request_duration_seconds_bucket{environment="staging",service_name="demo-api",le="0.5"}[5m])
)
/
sum by (cluster_id, environment, service_name) (
  rate(demo_request_duration_seconds_count{environment="staging",service_name="demo-api"}[5m])
)
~~~

The cumulative bucket includes exactly 0.5 seconds. Verify that every replica exposes this boundary in seconds. Compare +Inf with count and check for missing replicas. This five-minute estimate is diagnostic. For the 30-day objective use matching 30-day increases in both terms.

## 8. SLO portfolio

| Layer | SLI | Illustrative objective |
| --- | --- | --- |
| User-facing API | Eligible request success | 99.9% / 30 days |
| User-facing API | Requests within 500 ms | 99% / 30 days |
| GitLab CI | Successful eligible pipelines | 99% / 30 days |
| Argo CD reconciliation | Approved changes reconciled within 10 min | 99% / 30 days |
| Fleet deployment | Healthy cohort by deadline | 99% / 30 days |
| Critical backup | Successful verified restores | 100% of scheduled drills |

Keep product SLOs separate from internal platform SLIs. An application may serve traffic while GitOps reconciliation is unavailable.

## 9. Prometheus metrics contract

Reuse the bounded labels and counters from Chapters 084 and 086. These are example metric families. Braces list dimensions, not runnable selectors.

~~~text
demo_requests_total{service_name,environment,cluster_id,outcome}
demo_request_duration_seconds_bucket{service_name,environment,cluster_id,le}
demo_request_duration_seconds_count{service_name,environment,cluster_id}
demo_slo_expected{service_name,environment,cluster_id}
gitops_change_reconciled_total{service_name,environment,cluster_id,result}
synthetic_probe_success{service_name,environment,region}
~~~

Initialize both good and bad counter series to zero per target. Record one outcome per eligible attempt at a single boundary. Document retries, exclusions, service-caused 4xx and timeout behavior. Keep an independent inventory gauge of 1 for each expected service and cluster. The GitOps counter is custom. Count each approved change once by its deadline, including overdue changes that never reconciled. Synthetic checks form a separate population.

## 10. PromQL availability recording rules

Save this native Prometheus rules document as ratios.yml. Use the seven distinct windows required by Section 14. The six-hour series serves two tiers. Apply rate to individual counters before summing so resets are handled per target. The five-minute availability estimate is one minus the five-minute bad fraction.

~~~yaml
groups:
  - name: demo-api-sli
    interval: 30s
    rules:
      - record: demo_api:bad_fraction:rate1h
        expr: |
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[1h])
          )
          /
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[1h])
          )
      - record: demo_api:bad_fraction:rate5m
        expr: |
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[5m])
          )
          /
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[5m])
          )
      - record: demo_api:bad_fraction:rate6h
        expr: |
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[6h])
          )
          /
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[6h])
          )
      - record: demo_api:bad_fraction:rate30m
        expr: |
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[30m])
          )
          /
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[30m])
          )
      - record: demo_api:bad_fraction:rate1d
        expr: |
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[1d])
          )
          /
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[1d])
          )
      - record: demo_api:bad_fraction:rate2h
        expr: |
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[2h])
          )
          /
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[2h])
          )
      - record: demo_api:bad_fraction:rate3d
        expr: |
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[3d])
          )
          /
          sum by (cluster_id, environment, service_name) (
            rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[3d])
          )
~~~

No denominator floor is used. At 0.0005 eligible requests per second and 0.00005 failures per second, the observed failure ratio is 10%. A floor of 0.001 would report 5%. Zero divided by zero yields NaN. A missing series can produce no result or a biased ratio. Check coverage separately.

## 11. Rolling-window SLO

The query below returns the observed bad fraction per cluster. Subtract it from one for availability. Divide it by 0.001 for the fraction of the 99.9% request budget consumed over the full window.

~~~promql
sum by (cluster_id, environment, service_name) (
  increase(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[30d])
)
/
sum by (cluster_id, environment, service_name) (
  increase(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[30d])
)
~~~

Check retention, continuous coverage, inventory and duplicate scrapes. An increase can extrapolate to range boundaries, so compare estimates with an independent event ledger. A partial history can still return a number. Keep the 30-day result unverified until coverage is proven. Avoid averaging five-minute ratios. For expensive queries precompute aligned non-overlapping counts and reconcile them against the source before relying on them.

## 12. Error budget worked example

For 99.9% request availability and 2,000,000 eligible events, budget = 2,000 bad events. If 750 eligible bad events occurred, 37.5% of budget is consumed and 1,250 events remain.

For that same population availability is 99.9625%. At 2,100 bad events the service has consumed 105% and exceeded the allowance by 100. A rolling remainder changes as both good and bad events expire.

Do not compare request-based error budgets to time-based outage minutes without an explicit conversion model.

## 13. Burn rate math

For 99.9% target, 2% bad requests corresponds to burn rate 0.02 / 0.001 = 20. A 14.4x burn over one hour consumes approximately 2% of a 30-day error budget, assuming steady traffic/time-based proportionality in the standard multi-window model.

For variable traffic, the exact contribution of a subwindow to a fixed request budget is its burn rate multiplied by its share of eligible requests in the full period. At 14.4× and 1% of total requests the contribution is 14.4%, even if the subwindow lasted only an hour.

Burn-rate alerts detect rapid budget consumption; they do not replace immediate outage alerts or dependency-specific paging.

## 14. Multi-window multi-burn-rate design

An illustrative 30-day SLO policy:

| Severity | Burn rate | Long window | Short window |
| --- | ---: | --- | --- |
| Page: fast burn | 14.4x | 1h | 5m |
| Page: sustained burn | 6x | 6h | 30m |
| Ticket: slow burn | 3x | 1d | 2h |
| Ticket: very slow burn | 1x | 3d | 6h |

Choose thresholds based on SLO guidance and service traffic; require both long- and short-window conditions for each tier to reduce false alerts.

## 15. Four burn-rate alerts

Use [rule unit tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/) for each tier. Include an exact threshold, a missing window and two elevated windows from different clusters. A range can yield a rate before a full window of data has accumulated. Confirm coverage independently before using it as release evidence.

Save as burn.yml and load alongside ratios.yml. Each comparison uses the burn multiplier times 0.001. Equality does not trigger a strict greater-than test. Both windows must match for the same cluster, service and environment. Use a separate lab instance or retire overlapping [Chapter 084](../17-multicloud-multicluster/084-multicluster-observability-slos-incident-response-crosscloud-disaster-recovery.md) rules through review to prevent duplicate pages.

~~~yaml
groups:
  - name: demo-api-slo-burn
    interval: 30s
    rules:
      - alert: DemoApiFastBurn
        expr: |
          (demo_api:bad_fraction:rate1h{environment="staging",service_name="demo-api"} > 0.0144)
          and on (cluster_id, environment, service_name)
          (demo_api:bad_fraction:rate5m{environment="staging",service_name="demo-api"} > 0.0144)
        labels: {severity: page, team: platform-sre}
        annotations:
          summary: 'Fast burn on {{ $labels.cluster_id }}'
      - alert: DemoApiSustainedBurn
        expr: |
          (demo_api:bad_fraction:rate6h{environment="staging",service_name="demo-api"} > 0.006)
          and on (cluster_id, environment, service_name)
          (demo_api:bad_fraction:rate30m{environment="staging",service_name="demo-api"} > 0.006)
        labels: {severity: page, team: platform-sre}
        annotations:
          summary: 'Sustained burn on {{ $labels.cluster_id }}'
      - alert: DemoApiSlowBurn
        expr: |
          (demo_api:bad_fraction:rate1d{environment="staging",service_name="demo-api"} > 0.003)
          and on (cluster_id, environment, service_name)
          (demo_api:bad_fraction:rate2h{environment="staging",service_name="demo-api"} > 0.003)
        labels: {severity: ticket, team: platform-sre}
        annotations:
          summary: 'Slow burn on {{ $labels.cluster_id }}'
      - alert: DemoApiVerySlowBurn
        expr: |
          (demo_api:bad_fraction:rate3d{environment="staging",service_name="demo-api"} > 0.001)
          and on (cluster_id, environment, service_name)
          (demo_api:bad_fraction:rate6h{environment="staging",service_name="demo-api"} > 0.001)
        labels: {severity: ticket, team: platform-sre}
        annotations:
          summary: 'VerySlow burn on {{ $labels.cluster_id }}'
~~~

Check both files with `promtool check rules ratios.yml burn.yml`. Separate groups may see a previous evaluation's recording. Allow for evaluation and notification delays. A rate may be present with much less than a full window of data. Confirm warm-up, freshness and reset behavior before treating a result as representative. These alerts do not enforce a minimum sample count. Use the independent safeguards in Sections 17–18.

## 16. Alertmanager routing

Group by service_name, environment and cluster_id. Route severity=page and severity=ticket to designated receivers. Configure a tested fallback route. Multiple named tiers can fire together. Grouping alone does not suppress redundant alerts. Scope inhibition to matching service, environment and cluster labels, and verify they exist. Deduplicate related events while preserving incident severity.

Test notification receiver, escalation, inhibition, maintenance windows and resolved messages. Do not silently drop alerts when a route is misconfigured.

## 17. Missing data is not success

Use this expression as a warning condition for a missing outcome in an expected cluster. For example, require five minutes of continuous failure after the range no longer provides both rates.

~~~promql
(demo_slo_expected{environment="staging",service_name="demo-api"} == 1)
unless on (cluster_id, environment, service_name)
(
  count by (cluster_id, environment, service_name) (
    count by (cluster_id, environment, service_name, outcome) (
      rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[5m])
    )
  ) == 2
)
~~~

Two flat counters are present during zero traffic. This check will not catch that condition, a vanished inventory source or a missing replica when others still report both outcomes. Monitor inventory freshness, expected targets, scrape health, rule evaluation errors and independent probes separately. Block promotion on incomplete evidence.

## 18. Low-traffic services

Use synthetic checks, longer windows and minimum sample counts for sparse traffic. Five bad requests out of ten is statistically different from 5,000 bad requests out of 10,000 in terms of alert stability.

Both examples have 50% failures. A single request can shift the smaller sample substantially. Record any volume threshold and keep user-path probes active even below it.

## 19. Regional and tenant SLOs

Report both global and segmented SLIs. A high-volume healthy region can mask complete failure of a low-volume region.

Compute the fleet ratio by summing counts first. For example, 99,900 successful requests in one cluster and 100 failures out of 100 in another yield 99.9% overall while the smaller cluster is unavailable. Map cluster IDs to approved region metadata before reporting regional totals.

Use controlled labels to avoid unbounded per-customer cardinality. Tenant-level reporting may require a separate aggregated system.

## 20. SLO-driven release governance

~~~text
GitLab protected MR
        |
policy / signature / test gates
        |
staging canary deployment
        |
SLO and synthetic evaluation
       / \
    pass  fail
      |     |
  wave-2  stop and rollback
      |
production approval
~~~

A release gate must have sufficient observation time and reliable telemetry. An absent SLO measurement must fail closed or require explicit documented human exception.

## 21. GitLab CI gate example

This staging job consumes a required artifact from an existing trusted collect_canary job in an earlier stage. Run the collector only after the canary sync. Have it authenticate to an approved telemetry endpoint, verify TLS and query the exact pipeline, EKS canary, release and observation window. Produce one JSON object in canary.json. Do not accept a report supplied by the application repository or pipeline variables. The validator below checks content. It relies on the protected producer and GitLab artifact provenance for authenticity.

~~~yaml
slo_gate:
  stage: verify
  image: registry.example.internal/ci/python@sha256:REPLACE_WITH_APPROVED_DIGEST
  needs:
    - job: collect_canary
      artifacts: true
  script:
    - python3 -I ci/check_canary.py canary.json
  allow_failure: false
  rules:
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_COMMIT_REF_PROTECTED == "true"'
~~~

Define verify in stages, replace the image placeholder and protect both jobs and the validator from unreviewed edits. Require the promotion job to depend on slo_gate with a nonoptional needs entry and the same inclusion rules. Do not allow skipped pipelines to authorize deployment. Restrict pipeline variable overrides. Use an independent release approval and recheck freshness before sync.

Commit the single expected lowercase sha256 digest with exactly one LF terminator in release/demo-api.digest alongside the reviewed deployment change. Check it against the rendered image in review. Limit the producer artifact to canary.json so extraction cannot overwrite the checked-out validator or digest. Use the same digest type throughout, comparing the signed index to its verified platform manifest separately. Save the following as ci/check_canary.py. This example runs in the GitOps repository where CI_COMMIT_SHA identifies the candidate GitOps commit. The producer must verify the running digest against the reviewed manifest and compute the Boolean checks for the same release. This ten-minute synthetic gate follows [Chapter 082](../17-multicloud-multicluster/082-multicluster-argocd-applicationsets-fleet-placement-progressive-deployment-governance.md). Its 1% threshold is separate from the 30-day request objective.

~~~python
import json
import os
import re
import sys
import time
from pathlib import Path


def unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate key")
        data[key] = value
    return data


def ready(row, now, pipeline, revision, digest):
    if (type(now) is not int or now < 0
            or not re.fullmatch(r"[1-9][0-9]*", pipeline)
            or not re.fullmatch(r"[0-9a-f]{40}", revision)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
        return False
    identity = dict(pipeline=pipeline, revision=revision, digest=digest, cluster="eks-staging",
                    service="demo-api", environment="staging", status="pass")
    flags = ("complete", "digest_ok", "budget_ok", "dependencies_ok")
    numbers = ("synced_at", "start", "end", "total", "failed")
    if not isinstance(row, dict) or set(row) != set(identity) | set(flags) | set(numbers):
        return False
    if not pipeline or not revision or any(row[k] != v for k, v in identity.items()):
        return False
    if any(row[k] is not True for k in flags):
        return False
    if any(type(row[k]) is not int for k in numbers):
        return False
    return (0 <= row["synced_at"] <= row["start"]
            and row["end"] - row["start"] == 600
            and 0 <= now - row["end"] <= 60
            and row["total"] >= 100
            and 0 <= 100 * row["failed"] < row["total"])


if __name__ == "__main__":
    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"),
                        object_pairs_hook=unique)
    raw = Path("release/demo-api.digest").read_bytes()
    if not re.fullmatch(rb"sha256:[0-9a-f]{64}\n", raw):
        raise SystemExit("Invalid reviewed digest file")
    if not ready(report, int(time.time()), os.environ["CI_PIPELINE_ID"],
                 os.environ["CI_COMMIT_SHA"],
                 raw[:-1].decode("ascii")):
        raise SystemExit("Canary evidence rejected")
~~~

Use synchronized UTC epoch seconds, integer probe counts, JSON booleans and string IDs. Example for a fixed test clock of 1700000660 seconds follows. This historical fixture must fail against a current clock.

~~~json
{
  "pipeline": "42", "revision": "1111111111111111111111111111111111111111",
  "digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "cluster": "eks-staging", "environment": "staging", "service": "demo-api",
  "status": "pass", "complete": true, "digest_ok": true,
  "budget_ok": true, "dependencies_ok": true, "synced_at": 1700000000,
  "start": 1700000000, "end": 1700000600, "total": 101, "failed": 1
}
~~~

Missing files, invalid JSON, duplicate keys, mismatched IDs, unavailable measurements and failed checks must stop the job. Test the full pipeline with GitLab CI Lint and a disposable protected branch before adoption.

## 22. Error-budget policy

Define objective owners, burn thresholds, freeze triggers, exceptions and recovery conditions. A depleted error budget should trigger reliability review and risk reduction, not an unthinking freeze of urgent security or incident fixes.

Use documented exception approvals with expiry and compensating controls.

## 23. SLO dashboard

Show rolling objective, current good/bad eligible events, budget consumed, remaining budget, burn-rate windows, release annotations, regional comparison and runbook links.

Display numerator/denominator and data freshness. A single green percentage without sample count can mislead.

## 24. Incident response

During an SLO alert, identify impacted user journeys, cluster/region, recent GitLab changes, Argo CD state, ingress, application and data dependencies.

Mitigate first, measure recovery, preserve evidence, and follow with RCA and error-budget review.

## 25. Governance and review cadence

Review weekly burn, release impact and false alerts; monthly review objectives, business relevance and recurring reliability investments.

Version SLI definitions and keep an audit trail when exclusions, windows or objectives change.

Set an approved fault duration, cost ceiling, rollback owner and independent observation path for each exercise. Use disposable targets and a test receiver. Stop on unexpected impact or loss of visibility.

## 26. Lab A — SLI specification

1. Select synthetic API.
2. Define eligible traffic and success.
3. Identify metric source and labels.
4. Document exclusions.
5. Specify missing-data behavior.
6. Obtain reviewer approval.

**Pass:** SLI definition reproducible.

## 27. Lab B — Request availability

1. Generate 1,000 synthetic requests.
2. Record 999 good outcomes and one bad outcome in an independent ledger.
3. Calculate availability manually.
4. Query Prometheus counters.
5. Expect 99.9% from the ledger. Explain any scrape-boundary differences before accepting the estimate.
6. Record differences.

**Pass:** measured ratio matches known events.

## 28. Lab C — Error-budget calculation

1. Select 99.9% illustrative target.
2. Calculate budget for synthetic event volume.
3. Inject known bad-event count.
4. Calculate consumption and remainder.
5. Validate dashboard math.
6. Archive evidence.

**Pass:** budget calculation correct.

## 29. Lab D — Latency SLI

1. Instrument classic histogram.
2. Include durations just below, exactly at and just above 500 ms. Expect two of these three in the threshold bucket.
3. Query bucket/count ratio.
4. Validate selected 500 ms bucket.
5. Compare with synthetic ground truth.
6. Document limitations.

**Pass:** latency SLI correct.

## 30. Lab E — Rolling window

1. Define approved rolling period.
2. Verify metrics retention.
3. Query increase over sample window.
4. Compare with recorded counters.
5. Inspect reset behavior.
6. Document cost.

**Pass:** window semantics understood.

## 31. Lab F — Fast-burn alert

1. Load the ratio rules and 14.4× alert in isolation. Use a warmed-up synthetic series.
2. Replay 2% bad in both windows. Also test 1.44% equality and a high long window with a healthy short window.
3. Verify both windows exceed threshold.
4. Confirm alert routing.
5. Restore healthy traffic.
6. Confirm resolution.

**Pass:** fast burn pages appropriately.

## 32. Lab G — Slow-burn alert

1. Select the 3× ticket rule with 1-day and 2-hour windows. The 6× sustained rule pages.
2. Replay synthetic long-window data.
3. Verify alert threshold.
4. Confirm ticket route.
5. Test short-window recovery.
6. Record noise rate.

**Pass:** sustained degradation detected.

## 33. Lab H — Low-traffic handling

1. Simulate sparse requests.
2. Introduce one synthetic error.
3. Inspect ratio instability.
4. Add minimum sample policy.
5. Verify synthetic probe.
6. Document behavior.

**Pass:** low traffic not falsely declared healthy.

## 34. Lab I — Missing telemetry

1. Remove the only disposable exporter for a test cluster while preserving its inventory signal.
2. Wait for range samples to age out and compare against a zero-traffic fixture with flat counters.
3. Trigger no-data alert.
4. Confirm release gate blocks/needs exception.
5. Restore target.
6. Verify data freshness.

**Pass:** missing data cannot pass as success.

## 35. Lab J — Regional segmentation

1. Tag EKS, AKS and GKE staging traffic.
2. Generate errors in one cluster only.
3. Compare global and per-cluster ratios.
4. Verify localized alert.
5. Restore cluster.
6. Document masking risk.

**Pass:** regional outage visible.

## 36. Lab K — GitLab release gate

1. Create protected staging release MR.
2. Test the validator offline, then exercise the complete protected default-branch staging pipeline after review.
3. Test healthy pass response.
4. Test unhealthy fail response.
5. Test a missing artifact, replayed pipeline, stale window, duplicate field, wrong revision and empty report.
6. Verify gate fails closed.

**Pass:** no bypass on missing telemetry.

## 37. Lab L — Argo CD deployment correlation

1. Record GitLab commit and digest.
2. Reconcile staging Application.
3. Annotate dashboard with revision.
4. Trigger synthetic regression.
5. Correlate SLO burn with change.
6. Revert the reviewed GitOps revision after checking compatibility and manually sync if required.

**Pass:** deployment impact traceable.

## 38. Lab M — Alertmanager escalation

1. Configure test receiver.
2. Fire staging SLO alert.
3. Verify grouping and route.
4. Simulate unresolved page.
5. Verify escalation through the configured on-call integration.
6. Confirm the resolved notification on a receiver configured to send it.

**Pass:** incident reaches owner.

## 39. Lab N — Error-budget policy tabletop

1. Present synthetic exhausted budget.
2. Identify freeze/exception rules.
3. Review urgent security fix scenario.
4. Record approvers and compensating controls.
5. Select reliability work.
6. Publish decision.

**Pass:** policy supports informed decisions.

## 40. Lab O — SLO incident capstone

1. Deploy synthetic API on three staging clusters.
2. Generate localized elevated 5xx.
3. Detect multi-window burn.
4. Correlate GitLab and Argo CD changes.
5. Halt promotion and rollback.
6. Verify recovery, budget impact and RCA.

**Pass:** SLO governs incident and release lifecycle.

## 41. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Availability shows 100% during outage | Missing-data default | Add no-data alert |
| 2 | SLI denominator zero | No traffic | Use synthetic checks |
| 3 | Wrong error fraction | Incorrect status filter | Review eligibility |
| 4 | Counter rate negative/confusing | Reset/misused metric | Use rate/increase |
| 5 | Latency SLI wrong | Bucket mismatch | Inspect histogram |
| 6 | Burn-rate alert too noisy | Single short window | Add long window |
| 7 | Burn-rate alert never fires | Threshold math | Recalculate budget |
| 8 | Regional outage hidden | Global aggregation | Segment by cluster |
| 9 | Alertmanager not paging | Routing mismatch | Test receiver |
| 10 | Duplicate alerts | Grouping/inhibition | Tune routing |
| 11 | Recording rule missing | Config/load error | Validate rules |
| 12 | SLO query slow | Long raw range | Use recordings |
| 13 | CI gate passes on null | Weak client validation | Fail closed |
| 14 | CI gate times out | Telemetry/API outage | Block or exception |
| 15 | Argo CD Healthy but API down | App-only health | Probe user path |
| 16 | Budget calculation disputed | Mixed windows | Align definitions |
| 17 | Pipeline SLO hides failures | Wrong eligible jobs | Define population |
| 18 | Release freeze blocks urgent fix | Rigid policy | Use reviewed exception |

## 42. Runbook — fast error-budget burn

1. Confirm SLI query, numerator, denominator and freshness.
2. Identify affected service, region and user journey.
3. Inspect recent GitLab/Argo CD releases.
4. Halt further risky promotion.
5. Mitigate or rollback approved change.
6. Verify synthetic checks and burn reduction.
7. Record incident and budget consumption.

## 43. Runbook — missing SLO telemetry

1. Verify scrape target, collector and datasource.
2. Check metrics retention and label changes.
3. Confirm no-data alert and release gate behavior.
4. Restore secure telemetry collection.
5. Validate synthetic request counts.
6. Recompute impacted window carefully.
7. Document evidence gap.

## 44. Runbook — false positive or alert storm

1. Confirm real user impact with independent probes.
2. Inspect rule thresholds and sample counts.
3. Check low-traffic and reset behavior.
4. Review Alertmanager grouping and inhibition.
5. Tune rule through protected change.
6. Replay synthetic alert.
7. Record improvement.

## 45. Runbook — SLO-gated release failure

1. Identify GitLab pipeline, environment and artifact digest.
2. Inspect gate response and telemetry freshness.
3. Confirm SLO status and observation window.
4. If unhealthy, halt and mitigate.
5. If telemetry unavailable, fail closed or invoke approved exception.
6. Verify audit trail and release owner approval.
7. Retry only after criteria satisfied.

## 46. Runbook — exhausted error budget

1. Validate rolling-window budget consumption.
2. Identify major contributing incidents.
3. Review release risk and planned changes.
4. Prioritize reliability remediation.
5. Evaluate urgent fixes via documented exception.
6. Set recovery and review milestones.
7. Communicate decisions and owners.

## 47. Runbook — regional SLO regression

1. Compare global and provider/cluster SLOs.
2. Identify impacted region and traffic cohort.
3. Inspect ingress, network, app and dependencies.
4. Confirm release annotations.
5. Restore regional service safely.
6. Verify local and global SLO.
7. Document masking prevention.

## 48. Evidence template

~~~text
Service and SLO owner:
SLI definition and eligible population:
SLO target and rolling window:
Numerator, denominator and data source:
Missing-data and low-traffic handling:
Error budget allowed, consumed, remaining:
Burn rates and alert windows:
GitLab MR, digest and Argo CD revision:
Affected provider/cluster/region:
Synthetic user check:
Alert route and incident timeline:
Release gate outcome and approval:
Mitigation, recovery and RCA:
~~~

## 49. Scored SLO readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| SLI specification and instrumentation | 20 | Correct eligible events |
| SLO and error-budget math | 20 | Reproducible calculations |
| Burn-rate alerting | 20 | Multi-window tests |
| Missing data and regional segmentation | 15 | Negative tests |
| Release governance | 15 | Fail-closed gate |
| Incident runbooks and review | 10 | RCA and ownership |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: missing data treated as healthy, unauthorized production promotion, untested paging, unmeasured user impact or undefined SLO owner.

## 50. Final acceptance checklist

- [ ] SLI eligible events and exclusions documented.
- [ ] Availability and latency ratios verified.
- [ ] Rolling SLO window approved.
- [ ] Error budget calculation independently checked.
- [ ] Burn-rate multi-window rules tested.
- [ ] Alertmanager routing and escalation tested.
- [ ] No-data and low-traffic handling validated.
- [ ] Regional and fleet SLO dashboards available.
- [ ] GitLab and Argo CD revisions correlated.
- [ ] Release gate fails closed.
- [ ] Error-budget policy and exception process approved.
- [ ] Synthetic incident and rollback completed.
- [ ] Fourteen practical exercises and one policy tabletop completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Six production runbooks validated.
- [ ] Readiness assessment signed off.

## 51. Knowledge check

1. What makes an SLI different from an SLO?
2. How does request-based availability differ from time-based availability?
3. Why must numerator and denominator use the same eligible traffic?
4. How do you compute error budget for 99.9% over 2 million requests?
5. What does a 14.4x burn rate mean?
6. Why do multi-window alerts reduce false positives?
7. How can no traffic make an SLO misleading?
8. Why should regional SLOs complement a global SLO?
9. What should a release gate do when metrics are missing?
10. When is an error-budget policy exception appropriate?

## 52. References

- [Histogram boundaries](https://prometheus.io/docs/practices/histograms/)
- [PromQL set operations](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [GitLab job dependencies and artifacts](https://docs.gitlab.com/ci/yaml/#needsartifacts)

- [Google SRE workbook: Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Google SRE workbook: Implementing SLOs](https://sre.google/workbook/implementing-slos/)
- [Prometheus query functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus recording rules](https://prometheus.io/docs/prometheus/latest/configuration/recording_rules/)
- [Prometheus alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Alertmanager](https://prometheus.io/docs/alerting/latest/alertmanager/)
- [Argo CD metrics](https://argo-cd.readthedocs.io/en/stable/operator-manual/metrics/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [OpenTelemetry](https://opentelemetry.io/docs/)

---

**Chapter 087 complete.**

---

[← Previous · 086](086-enterprise-gitops-observability-architecture-metrics-logs-distributed-tracing.md) · [GitOps index](../README.md) · [Next · 088 →](088-gitops-incident-investigation-root-cause-analysis-advanced-troubleshooting.md)
