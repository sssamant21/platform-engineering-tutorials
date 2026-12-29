# Chapter 090 — Enterprise GitOps Observability, Incident Response and Reliability Acceptance Capstone

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 18:** Observability, SLOs and Troubleshooting — Final Capstone  
**Chapter:** 090 / 100  
**Audience:** SREs, Platform Engineers, Incident Commanders, Observability Engineers, Release Engineers, Security Responders and DBREs

> **Safety:** Perform all fault injection in isolated staging clusters with synthetic workloads, approved cost limits, blast-radius restrictions, rollback ownership and tested recovery. Never disrupt production traffic, disable live monitoring, delete real PVCs, revoke active credentials or promote a stateful recovery writer without explicit authorization and fencing. Stop immediately if an experiment affects an unapproved service.

## 1. Capstone mission

Prove that an enterprise GitOps platform can detect, investigate, contain, mitigate, recover from and learn from incidents spanning GitLab CI/CD, Argo CD, ApplicationSets, Kubernetes, EKS, AKS and GKE.

The capstone integrates:

- **086:** Observability architecture, metrics, logs and traces.
- **087:** SLIs, SLOs, error budgets and reliability alerting.
- **088:** Investigation, RCA and advanced troubleshooting.
- **089:** Production incident command, on-call and game days.

**Definition of done:** A reviewer can reconstruct an approved deployment and synthetic incident from GitLab commit to running Pod, validate user-facing SLOs, trace the fault through multiple signals, observe correct paging and command, verify safe recovery and confirm corrective actions through repeatable tests.

## 2. Architecture

~~~text
GitLab MR / CI / runner / signed image digest
                   |
              GitOps repository
                   |
       Argo CD / ApplicationSet fleet
              /       |       \
             EKS     AKS      GKE
              |       |        |
         app / ingress / dependency
              |       |        |
        metrics / logs / traces
              \       |       /
          OpenTelemetry / Prometheus
                    |
           Grafana / SLO engine
                    |
        Alertmanager / on-call routing
                    |
      incident command / mitigation
                    |
         GitOps rollback / DR
                    |
        RCA / verified corrective action
~~~

Preserve independent provider-local detection so a centralized telemetry outage cannot blind the entire fleet.

## 3. Required deliverables

| Deliverable | Evidence |
| --- | --- |
| Architecture and inventory | Cluster/provider/service owners |
| GitLab release traceability | MR, pipeline, commit, digest |
| Argo CD reconciliation | App, ApplicationSet, revision, target count |
| Metrics | User-facing RED and infrastructure signals |
| Logs | Structured, redacted, searchable events |
| Traces | Dependency latency and trace correlation |
| SLO | Approved objective, numerator, denominator, budget |
| Alerting | Multi-window burn, no-data, escalation |
| Incident command | UTC timeline, roles, updates, decisions |
| Recovery | Safe rollback, synthetic checks, data validation |
| RCA | Causal mechanism and tested follow-up |
| Acceptance | Signed 100-point scorecard |

## 4. Reference repository

~~~text
gitops-reliability-capstone/
  infrastructure/
    eks/
    aks/
    gke/
  applications/
    demo-api/
      base/
      overlays/
        eks-staging/
        aks-staging/
        gke-staging/
  argocd/
    appprojects/
    applicationsets/
  gitlab/
    pipelines/
    scripts/
  observability/
    otel/
    prometheus/
    dashboards/
    alerts/
    synthetics/
  slos/
    service-catalog.yaml
    sli-definitions.yaml
    budget-policy.md
  experiments/
    runner-failure/
    gitops-drift/
    pod-failure/
    network-denial/
    dependency-latency/
  runbooks/
  evidence/
    incident-timeline.md
    rca.md
    acceptance-report.md
~~~

This layout is a proposed project structure. Supply the listed components in a separate staging repository. Mark each provider as exercised or simulated. A single-cluster exercise can validate the local workflow. It cannot establish live cross-cloud readiness.

Do not commit kubeconfigs, CI secrets, cloud tokens, decoded Kubernetes Secrets, Terraform state or sensitive logs.

## 5. Environment prerequisites

- Isolated EKS, AKS and GKE staging environments, or one approved cluster for local labs with other providers simulated.
- GitLab protected branches, runner, image registry and signed synthetic artifact.
- Argo CD, ApplicationSet controller, restricted AppProjects and known-good GitOps revision.
- Metrics backend, dashboards, log backend, trace backend and supported OpenTelemetry Collector.
- Alertmanager or approved alerting provider with test receiver.
- Synthetic API, ingress and disposable downstream dependency.
- User-facing SLI definitions, error-budget policy and no-data behavior.
- On-call contacts, incident commander, escalation owner and communications template.
- Approved rollback and isolated restore procedures.
- Documented fault-injection abort conditions.

## 6. Preflight and evidence capture

Use the incident-context.sh helper from [Chapter 088](088-gitops-incident-investigation-root-cause-analysis-advanced-troubleshooting.md) Section 5 in a trusted directory. Set LAB_CONFIG to a trusted kubeconfig and supply MGMT_CONTEXT, MGMT_SERVER, MGMT_UID, WORKLOAD_CONTEXT, WORKLOAD_SERVER and WORKLOAD_UID from independently approved inventory. Each UID identifies the corresponding kube-system namespace. Verify cloud identity and TLS separately. Run the Bash script once per workload cluster. The example assumes a central management cluster.

~~~bash
source ./incident-context.sh || exit 1
select_plane management
"${k[@]}" -n argocd get applications.argoproj.io,applicationsets.argoproj.io,appprojects.argoproj.io
select_plane workload
"${k[@]}" -n demo-staging get deployments,replicasets,pods,services
"${k[@]}" -n demo-staging get endpointslices.discovery.k8s.io -l kubernetes.io/service-name=demo-api
"${k[@]}" -n demo-staging get events --sort-by=.metadata.creationTimestamp \
  -o custom-columns='CREATED:.metadata.creationTimestamp,OBJECT:.involvedObject.name,REASON:.reason'
~~~

Stop on any failed check. Event creation order can hide repeats. Check last observed timestamps and retain audit evidence separately. Capture an independent baseline for client health, target inventory, release identity and telemetry freshness.

## 7. Service ownership

~~~yaml
service: demo-api
environment: staging
owner: platform-sre
escalation: sre-oncall
criticality: tier-2
clusters:
  - eks-staging
  - aks-staging
  - gke-staging
dependencies:
  - synthetic-database
  - identity-provider
  - ingress
slo:
  availability_fraction: 0.999
  window: 30d
~~~

This is an example service catalog entry, not a Kubernetes CRD. Validate owners and dependencies with the service team.

## 8. Telemetry label contract

~~~yaml
service.name: demo-api
deployment.environment.name: staging
k8s.cluster.name: eks-staging
cloud.provider: aws
cloud.region: us-east-1
team: platform-sre
service.version: demo-2026-12
k8s.namespace.name: demo-staging
~~~

These resource attributes describe logs and traces. Reuse [Chapter 086](086-enterprise-gitops-observability-architecture-metrics-logs-distributed-tracing.md)'s Service and ServiceMonitor for the bounded Prometheus labels service_name, environment, cluster_id, provider and region. Keep revision and trace IDs out of high-volume metric dimensions.

## 9. Prometheus metrics

Run these queries separately for eligible requests per second, failed requests per second and estimated p99 latency in seconds. Initialize both outcome series per target. Use matching classic histogram buckets across replicas, including +Inf.

~~~promql
sum by (cluster_id, environment, service_name) (
  rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[5m])
)
~~~

~~~promql
sum by (cluster_id, environment, service_name) (
  rate(demo_requests_total{environment="staging",service_name="demo-api",outcome="bad"}[5m])
)
~~~

~~~promql
histogram_quantile(
  0.99,
  sum by (le, cluster_id, environment, service_name) (
    rate(demo_request_duration_seconds_bucket{environment="staging",service_name="demo-api"}[5m])
  )
)
~~~

Check target coverage and duplicate scrapes. Compute fleet fractions from summed counts and inspect each cluster separately. Aggregate histogram buckets before estimating a percentile. Verify the actual bucket boundary when calculating the fraction within a latency target.

## 10. OpenTelemetry collector configuration

~~~yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 127.0.0.1:4317
processors:
  memory_limiter:
    check_interval: 1s
    limit_mib: 256
  batch:
    send_batch_size: 256
    send_batch_max_size: 512
    timeout: 5s
exporters:
  otlp_grpc:
    endpoint: telemetry-gateway.example.internal:4317
    tls:
      insecure: false
      ca_file: /etc/otel/tls/ca.crt
      cert_file: /etc/otel/tls/client.crt
      key_file: /etc/otel/tls/client.key
    sending_queue:
      enabled: true
      queue_size: 100
    retry_on_failure:
      enabled: true
      max_elapsed_time: 60s
service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [otlp_grpc]
~~~

This traces-only sidecar accepts OTLP/gRPC from the trusted local Pod. Prometheus scrapes metrics separately and a log agent handles application output. Mount the CA, client certificate and private key read-only, verify server hostname and require the gateway to validate the client. Pin a distribution supporting otlp_grpc and validate the configuration with its own binary. Leave memory headroom above the limiter and monitor queue occupancy, dropped spans and retries. The in-memory queue cannot guarantee delivery after restart.

## 11. Structured logs and trace correlation

~~~json
{
  "timestamp": "2026-10-15T10:00:00Z",
  "level": "ERROR",
  "service_name": "demo-api",
  "environment": "staging",
  "span_id": "0000000000000002",
  "cluster_id": "eks-staging",
  "release": "synthetic-revision",
  "trace_id": "00000000000000000000000000000001",
  "message": "synthetic dependency timeout"
}
~~~

Use real SDK-generated trace IDs in applications. Redact credentials, customer identifiers and protected data.

## 12. SLI specification

~~~text
Good events: eligible HTTP requests completed successfully
Total events: all eligible HTTP requests
Excluded events: approved health probes and documented client-caused errors
Source: demo_requests_total at one agreed request boundary
Dimensions: service_name, environment, cluster_id with region from inventory
Window: rolling 30 days
Missing data: unknown, never assumed healthy
~~~

Count each eligible attempt exactly once as good or bad. Record timeout and retry treatment. If the application never sees an upstream failure, use independent edge evidence and client probes to identify the gap. A 4xx can represent either user error or service fault; agree exclusions with product owners.

## 13. Error-budget math

~~~text
SLO target = 99.9%
Error budget fraction = 0.001
Eligible requests = 1,000,000
Allowed bad requests = 1,000
Observed bad requests = 250
Consumed budget = 25%
Remaining budget = 750 bad requests
~~~

Here availability is 99.975%. Remaining allowance changes as the rolling population changes. Divide the observed bad fraction by 0.001 for burn. Use [Chapter 087](087-gitops-slis-slos-error-budgets-reliability-alerting.md)'s matching 30-day increases and check complete coverage. Never present a short replay as 30 days of compliance. Missing counters or zero traffic leave the SLI unknown.

## 14. Burn-rate alert

Save as capstone.yml for an isolated Prometheus test instance. These rules reuse [Chapter 087](087-gitops-slis-slos-error-budgets-reliability-alerting.md) names. Do not load duplicate recording or alert rules alongside existing groups. Each ratio is scoped to a cluster. Both windows must exceed 14.4 times the 0.001 allowance. No denominator floor is applied.

~~~yaml
groups:
  - name: capstone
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
      - alert: DemoApiFastBurn
        expr: |
          (demo_api:bad_fraction:rate1h{environment="staging",service_name="demo-api"} > 0.0144)
          and on (cluster_id, environment, service_name)
          (demo_api:bad_fraction:rate5m{environment="staging",service_name="demo-api"} > 0.0144)
        labels: {severity: page, team: platform-sre}
        annotations:
          summary: 'Fast burn on {{ $labels.cluster_id }}'
      - alert: DemoApiMissingOutcomes
        expr: |
          (demo_slo_expected{environment="staging",service_name="demo-api"} == 1)
          unless on (cluster_id, environment, service_name)
          (
            count by (cluster_id, environment, service_name) (
              count by (cluster_id, environment, service_name, outcome) (
                rate(demo_requests_total{environment="staging",service_name="demo-api",outcome=~"good|bad"}[5m])
              )
            ) == 2
          )
        for: 5m
        labels: {severity: ticket, team: platform-sre}
        annotations:
          summary: 'Missing outcome data on {{ $labels.cluster_id }}'
~~~

A cluster can still report two outcome rates if only one of several replicas remains visible. Compare the scrape target inventory with ready endpoints and investigate missing replicas before accepting the SLO. Keep the expected inventory independent of application scrapes.

Provide demo_slo_expected independently from inventory. The warning checks for two distinct outcome rates. Partial replica loss, flat counters and loss of the inventory source need independent target, traffic and freshness checks. Missing data must block release even before a ticket fires. Pair sparse traffic with client probes and agree on volume policy before enabling paging.

Run `promtool check rules capstone.yml` and `promtool test rules tests.yml`. Save the following as tests.yml. In the first test EKS has 2% failures, AKS has 1% and GKE has no outcome counters. The second test models Section 21 with 50 requests per scrape, a five-minute fault starting after minute 60 and five healthy minutes after removal. The fixture first crosses both thresholds at 64m30s. Nine half-minute increments give 90 failures. Even using 6,000 eligible requests, that is 1.5%. Check the actual [range boundaries](https://prometheus.io/docs/prometheus/latest/querying/basics/) and scrape times when reproducing the calculation. At minute 70 the short window clears while the long window is still elevated. This verifies expected labels in a test engine. It cannot verify human acknowledgement.

~~~yaml
rule_files: [capstone.yml]
evaluation_interval: 30s
tests:
  - interval: 30s
    input_series:
      - series: 'demo_slo_expected{cluster_id="eks-staging",environment="staging",service_name="demo-api"}'
        values: '1+0x130'
      - series: 'demo_requests_total{cluster_id="eks-staging",environment="staging",service_name="demo-api",outcome="bad"}'
        values: '0+2x130'
      - series: 'demo_requests_total{cluster_id="eks-staging",environment="staging",service_name="demo-api",outcome="good"}'
        values: '0+98x130'
      - series: 'demo_slo_expected{cluster_id="aks-staging",environment="staging",service_name="demo-api"}'
        values: '1+0x130'
      - series: 'demo_requests_total{cluster_id="aks-staging",environment="staging",service_name="demo-api",outcome="bad"}'
        values: '0+1x130'
      - series: 'demo_requests_total{cluster_id="aks-staging",environment="staging",service_name="demo-api",outcome="good"}'
        values: '0+99x130'
      - series: 'demo_slo_expected{cluster_id="gke-staging",environment="staging",service_name="demo-api"}'
        values: '1+0x130'
    alert_rule_test:
      - eval_time: 65m
        alertname: DemoApiFastBurn
        exp_alerts:
          - exp_labels: {cluster_id: eks-staging, environment: staging, service_name: demo-api, severity: page, team: platform-sre}
            exp_annotations: {summary: 'Fast burn on eks-staging'}
      - eval_time: 65m
        alertname: DemoApiMissingOutcomes
        exp_alerts:
          - exp_labels: {cluster_id: gke-staging, environment: staging, service_name: demo-api, severity: ticket, team: platform-sre}
            exp_annotations: {summary: 'Missing outcome data on gke-staging'}
  - interval: 30s
    input_series:
      - series: 'demo_requests_total{cluster_id="eks-staging",environment="staging",service_name="demo-api",outcome="bad"}'
        values: '0+0x120 10+10x9 100+0x9'
      - series: 'demo_requests_total{cluster_id="eks-staging",environment="staging",service_name="demo-api",outcome="good"}'
        values: '0+50x120 6040+40x9 6450+50x9'
    alert_rule_test:
      - eval_time: 64m
        alertname: DemoApiFastBurn
        exp_alerts: []
      - eval_time: 64m30s
        alertname: DemoApiFastBurn
        exp_alerts:
          - exp_labels: {cluster_id: eks-staging, environment: staging, service_name: demo-api, severity: page, team: platform-sre}
            exp_annotations: {summary: 'Fast burn on eks-staging'}
      - eval_time: 65m
        alertname: DemoApiFastBurn
        exp_alerts:
          - exp_labels: {cluster_id: eks-staging, environment: staging, service_name: demo-api, severity: page, team: platform-sre}
            exp_annotations: {summary: 'Fast burn on eks-staging'}
      - eval_time: 70m
        alertname: DemoApiFastBurn
        exp_alerts: []
~~~

## 15. SLO release gate

~~~text
Approved GitLab MR
       |
CI tests / provenance / policy
       |
Staging Argo CD canary
       |
SLO + synthetic + data checks
     /   \
   pass  fail/no-data
    |       |
  promote  stop and investigate
~~~

Use [Chapter 087](087-gitops-slis-slos-error-budgets-reliability-alerting.md)'s protected collector and canary validator. Verify the candidate revision, runtime digest, pipeline, cluster and complete observation period. Require independent approval before advancing. If evidence is missing, stale or mismatched, stop. An emergency exception needs separate authorization, expiry, compensating controls and an audit trail. Keep the original failed result.

## 16. Argo CD drift and release evidence

Trace source commit → pipeline → signed digest → GitOps MR and commit → ApplicationSet inputs → Application revision and operation → runtime image. For a multi-platform image verify the child manifest against the signed index. Compare exact owners, servers, namespaces, overlays and revisions with approved inventory. Equal target counts can conceal substitutions. Check user-facing probes separately from sync and health.

## 17. Dashboard acceptance

Provide fleet, GitLab, Argo CD, Kubernetes, service RED, SLO budget, synthetic probes, dependency traces, cloud audit and telemetry pipeline health views.

Dashboards must show source freshness, owner, affected environment and runbook.

## 18. Alerting and escalation

Route severity=page and severity=ticket to designated test receivers. Inspect grouping and inhibition by service, environment and cluster. Verify human acknowledgement and escalation through the on-call integration using [Chapter 089](089-gitops-production-incident-response-oncall-operations-reliability-game-days.md). Record notification delivery and acknowledgement separately. Test resolved messages on a receiver configured to send them.

Do not silence broad alert groups to make a game day appear successful.

## 19. Incident command

Assign IC, operations lead, communications lead, scribe, service owner and data/security specialists as needed. Record severity, customer impact, decisions, UTC timestamps and recovery criteria. Keep drill updates on test channels and label every message as an exercise. If real impact appears, stop and invoke the actual incident process.

## 20. Safe mitigation hierarchy

1. Stop unsafe promotion.
2. Verify impact and latest known-good release.
3. Check data compatibility before a reviewed Git revert. Manually sync the affected cohort if required.
4. Restore scoped cloud/network/identity dependency.
5. Scale or restart only when evidence supports it.
6. Validate application and data integrity.
7. Require recovered client service, fresh evidence, budget-policy clearance and approval before resuming delivery. Prior failures remain in the rolling window.

## 21. Game-day experiment contract

~~~yaml
experiment:
  id: gitops-capstone-090
  environment: staging
  namespace: demo-staging
  cluster_id: eks-staging
  target: demo-api-drill
  hypothesis: sustained eligible failures trigger the two-window alert
  baseline_minutes: 60
  synthetic_requests_per_minute: 100
  failures_per_minute: 20
  max_duration_minutes: 10
  detection_deadline_minutes: 7
  stop_owner: safety-observer
  abort_if:
    - impact_outside_approved_scope
    - telemetry_unavailable
    - unexpected_data_integrity_risk
    - rollback_unavailable
  rollback: stop fault independently and restore approved GitOps revision
  owner: platform-sre
  approver: sre-lead
~~~

This plan needs a separate fault harness with a tested independent stop and automatic expiry. Keep the isolated fixture on its own metrics backend with the Section 14 labels. Use read-only synthetic requests and a test receiver. Do not mix in other demo-api traffic.

Use a separate Service selecting only app=demo-api-drill and verify its EndpointSlice Pod UIDs against the authorized drill inventory. Keep the logical service_name label demo-api inside the isolated test backend. The ordinary demo-api Service in Section 6 remains a control. Never inject through that Service.

Start with 60 healthy minutes. At 100 eligible requests per minute, each rolling hour contains 6,000 requests. Four minutes of evenly distributed faults yield 80/6,000 = 1.33% in the long window, below the 1.44% threshold. At five minutes the long window reaches 100/6,000 = 1.67% and the short window reaches 100/500 = 20%. Both exceed the threshold. These are ledger estimates. Scrape alignment, rate extrapolation and evaluation timing can shift the actual firing time. A 2% fault lasting only ten minutes would yield just 20/6,000 = 0.33% in the long window, unlike the sustained Section 14 fixture.

Stop injection immediately on any abort condition, once firing is confirmed, or if detection misses seven minutes. Ten minutes is a hard safety ceiling. Do not keep faults active while waiting for human acknowledgement. Verify removal through independent probes and inspect controls in both unaffected clusters. A missed deadline fails the exercise. Treat slow successful requests separately using [Chapter 089](089-gitops-production-incident-response-oncall-operations-reliability-game-days.md)'s latency drill.

## 22. Root cause analysis model

Separate trigger, technical failure mechanism, contributing conditions, detection gaps, mitigation and preventive controls. Tie each corrective action to owner, due date and verification test.

## 23. Data safety

Backups must be application-consistent where required. A snapshot success is not equivalent to a verified restore. Verify a restore to separate storage using a commit ledger, logical checksum and application invariants. If a single-writer recovery is required, follow [Chapter 085](../17-multicloud-multicluster/085-multicloud-gitops-enterprise-operations-reliability-disaster-recovery-capstone.md). Verify the former writer cannot commit after reconnecting before promotion. Remain read-only on uncertainty. Keep the Section 21 drill free of database failover.

## 24. FinOps and telemetry governance

Measure log ingestion, metric series, trace sampling, cross-cloud egress, storage retention, staging capacity and game-day cost. A reliability design is incomplete without cost and ownership.

## 25. Capstone acceptance

All mandatory controls must pass: customer-impacting regression detected, release traceable, paging reaches an on-call owner, incident command coordinates recovery, no sensitive telemetry leakage, no unauthorized fleet target, data integrity verified and RCA actions tested.

## 26. Lab A — Platform baseline

1. Inventory staging clusters, namespaces and owners.
2. Capture GitLab pipeline and artifact digest.
3. Record Application revision, operation state and the Git commit defining the ApplicationSet.
4. Verify synthetic API health.
5. Capture SLO and alert state.
6. Archive redacted baseline.

**Pass:** initial state reproducible.

## 27. Lab B — GitLab delivery trace

1. Run protected synthetic pipeline.
2. Record commit, MR, job and runner.
3. Build and sign test image.
4. Promote immutable digest through GitOps MR.
5. Confirm running Pod imageID.
6. Link evidence in dashboard.

**Pass:** complete release trace.

## 28. Lab C — Argo CD reconciliation

1. Record expected fleet targets.
2. Reconcile disposable Application.
3. Change a tracked top-level annotation on a disposable Deployment under a temporary approved self-heal pause.
4. Observe OutOfSync and logs.
5. Restore desired state and the previous self-heal policy.
6. Verify synthetic user request.

**Pass:** drift observable and recoverable.

## 29. Lab D — Prometheus target discovery

1. Expose synthetic /metrics.
2. Configure supported scrape discovery.
3. Verify target Up.
4. Deny only the disposable scrape path and verify the discovered target reports up=0.
5. With inventory intact, verify the missing-outcome warning after rates disappear and the pending timer elapses. Separately test absent discovery and flat counters.
6. Restore scrape.

**Pass:** telemetry loss not masked.

## 30. Lab E — Structured log correlation

1. Generate synthetic API errors.
2. Emit JSON logs with cluster/release.
3. Propagate trace ID.
4. Search log backend.
5. Verify sensitive field redaction.
6. Confirm retention.

**Pass:** searchable safe logs.

## 31. Lab F — Distributed tracing

1. Instrument frontend/API/dependency.
2. Generate slow synthetic dependency.
3. Inspect span tree.
4. Identify slow span.
5. Correlate with logs and metrics.
6. Verify sampling behavior.

**Pass:** dependency cause observable.

## 32. Lab G — SLI and error budget

1. Define eligible events.
2. Generate known good/bad counts.
3. Query Prometheus.
4. Calculate 99.9% example budget.
5. Compare manual and dashboard values.
6. Document missing-data behavior.

**Pass:** SLI math verified.

## 33. Lab H — Multi-window burn alert

1. Isolate and test the Section 14 rule and fixture.
2. Run the Section 21 experiment with 5xx responses classified as bad.
3. Confirm both windows breach.
4. Stop injection at the defined boundary. Verify test receiver delivery and named acknowledgement separately.
5. Verify restored client service and fresh metrics.
6. Confirm alert resolution.

**Pass:** fast burn detected.

## 34. Lab I — Regional SLO masking

1. Generate healthy traffic in two clusters.
2. Degrade one staging cluster.
3. Compare global and regional SLIs.
4. Confirm regional alert.
5. Restore service.
6. Document masking risk.

**Pass:** local outage visible.

## 35. Lab J — GitLab release gate

1. Run approved SLO gate client.
2. Test healthy pass.
3. Test unhealthy fail.
4. Test missing metrics fail.
5. Verify manual exception requires approval.
6. Archive gate evidence.

**Pass:** no false success.

## 36. Lab K — Alert escalation

1. Fire synthetic alert.
2. Confirm primary receiver.
3. Leave a separate test page unacknowledged to verify backup escalation.
4. Record acknowledgement.
5. Restore condition.
6. Verify resolved notification.

**Pass:** on-call route tested.

## 37. Lab L — Pod failure investigation

1. Deploy synthetic crash-loop workload.
2. Inspect Pod events and previous logs.
3. Correlate restarts with SLI.
4. Identify process failure.
5. Restore known-good config.
6. Verify stable service.

**Pass:** root cause evidenced.

## 38. Lab M — Network/identity failure

1. Use disposable synthetic cloud resource.
2. Run separate scoped IAM and NetworkPolicy tests, restoring baseline between them.
3. Observe app failure.
4. Require authenticated authorization denial for IAM and policy evidence plus working DNS and an allowed control for network isolation.
5. Restore least privilege.
6. Verify negative access remains denied.

**Pass:** security preserved during recovery.

## 39. Lab N — ApplicationSet fleet anomaly

1. Record expected targets.
2. Review owner references, finalizers and controller policy before proposing changes.
3. Use offline selector fixtures for a missing target and an equal-count substitution.
4. Confirm the inventory check blocks both changes without touching live registrations.
5. Correct the proposal and compare the full rendered inventory.
6. Check for stale retained Applications and verify no unauthorized target.

**Pass:** fleet blast radius contained.

## 40. Lab O — Telemetry pipeline failure

1. Simulate central collector export outage.
2. Confirm provider-local alerts remain active.
3. Inspect queue occupancy, refused and failed spans, retry limits and TLS. Use the independent metrics path as a control.
4. Restore secure export.
5. Generate synthetic event.
6. Compare unique delivered span IDs with the input ledger and document losses or duplicates.

**Pass:** telemetry resilient.

## 41. Lab P — Incident command exercise

1. Declare synthetic SEV2.
2. Assign IC, operations, communications and scribe.
3. Publish verified impact update.
4. Log hypotheses and decisions.
5. Validate mitigation and recovery.
6. Publish final update.

**Pass:** command and communications coherent.

## 42. Lab Q — RCA and regression verification

1. Build UTC incident timeline.
2. Identify trigger and technical mechanism.
3. Quantify SLO/error-budget impact.
4. Assign preventive and detection actions.
5. Re-run fault after fix.
6. Record reviewer approval.

**Pass:** action verified.

## 43. Lab R — Integrated reliability acceptance

1. Deploy signed synthetic release through GitLab.
2. Verify the placement guard offline with Lab N. Keep the real fleet unchanged.
3. Run the successful-but-slow latency exercise from [Chapter 089](089-gitops-production-incident-response-oncall-operations-reliability-game-days.md) and restore baseline.
4. Separately run the Section 21 failure drill. Verify both burn windows and the test page.
5. Declare the exercise incident, hold wave two and trace the affected requests.
6. Stop faults under the agreed limits and restore the approved canary through reviewed GitOps.
7. Verify client recovery, data integrity and unaffected controls. Repeat the corrective-action test and retain its result.

**Pass:** end-to-end operational reliability demonstrated.

## 44. Troubleshooting — twenty scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Pipeline not running | Runner tags/availability | Inspect scheduling |
| 2 | CI OIDC rejected | Trust/audience | Correct federation |
| 3 | Signed image unavailable | Registry/digest | Restore artifact |
| 4 | Argo CD manifest error | Repo/Helm | Inspect repo-server |
| 5 | ApplicationSet target spike | Generator expansion | Freeze destructive sync |
| 6 | AppProject denies target | Scope restriction | Correct destination |
| 7 | Pod Pending | Scheduling or startup | Check assignment and events |
| 8 | CrashLoopBackOff | Process/probe | Inspect previous logs |
| 9 | Discovered target Down | Scrape/network | Inspect last scrape error |
| 10 | Collector OOM | Unbounded queue | Bound resources |
| 11 | Trace gaps | Propagation/sampling | Fix instrumentation |
| 12 | Logs contain sensitive data | Redaction failure | Contain and rotate |
| 13 | SLO shows green during outage | Missing data | Alert no-data |
| 14 | Burn alert never fires | Query/window | Validate rule |
| 15 | Regional outage hidden | Aggregation | Segment SLI |
| 16 | Alert never pages | Routing failure | Test escalation |
| 17 | NetworkPolicy denies app | Egress rule | Restore narrow allow |
| 18 | Cloud IAM denied | Workload identity | Repair scoped trust |
| 19 | Rollback appears successful but API fails | Dependency/data | Validate user flow |
| 20 | RCA action not effective | Untested remediation | Re-run game day |

## 45. Runbook — GitLab and artifact incident

1. Identify pipeline, runner, commit and artifact digest.
2. Inspect job failure and registry dependency.
3. Check OIDC trust and signature validation.
4. Halt risky promotion.
5. Restore scoped CI/registry access.
6. Verify protected pipeline and running digest.
7. Record evidence.

## 46. Runbook — Argo CD and ApplicationSet incident

1. Block unsafe promotions. Capture exact Applications, revisions, owners and destinations.
2. Inspect repo-server/controller logs and cluster connectivity.
3. Compare desired/live state.
4. Inspect in-flight operations and prevent unsafe pruning. Do not delete the parent to pause rollout.
5. Restore reviewed inventory and GitOps revision.
6. Verify workload health and SLO.
7. Record blast radius.

## 47. Runbook — missing telemetry

1. Identify affected metrics/logs/traces and clusters.
2. Verify local critical alerting remains operational.
3. Inspect collectors, scrape targets, queues and TLS.
4. Restore secure collection.
5. Generate synthetic verification event.
6. Assess missing-data impact on release gates.
7. Document gap.

## 48. Runbook — fast SLO burn

1. Validate eligible event counts and data freshness.
2. Identify affected service, cluster and region.
3. Correlate GitLab and Argo CD release.
4. Halt unsafe promotion.
5. Roll back or mitigate through approved path.
6. Verify synthetic recovery and budget consumption.
7. Record incident.

## 49. Runbook — Kubernetes service outage

1. Confirm user impact.
2. Inspect Pods, nodes, events, ingress and endpoints.
3. Correlate logs, traces and metrics.
4. Check identity, network, secrets and storage.
5. Apply reversible mitigation.
6. Validate app and data integrity.
7. Preserve evidence.

## 50. Runbook — incident command

1. Declare severity and assign IC.
2. Identify operations, communications and scribe.
3. Establish UTC timeline and update cadence.
4. Record hypotheses, decisions and approvals.
5. Contain, mitigate and validate.
6. Publish recovery update.
7. Schedule review.

## 51. Runbook — RCA and corrective action

1. Collect redacted evidence and normalize time.
2. Quantify customer impact and SLO.
3. Document technical causal mechanism.
4. Identify prevention, detection and recovery gaps.
5. Assign owners and due dates.
6. Validate actions with repeatable tests.
7. Close only with evidence.

## 52. Runbook — reliability game-day execution

1. Verify approval, environment and abort conditions.
2. Capture baseline and confirm telemetry.
3. Inject one bounded synthetic fault.
4. Observe detection, paging and response.
5. Monitor abort conditions continuously from the start. Invoke the independent stop immediately on breach.
6. Restore service and verify data.
7. Record score, costs and improvements.

## 53. Incident evidence template

~~~text
Incident ID / severity:
Incident commander:
Impact start, detection, first notification, acknowledgement, mitigation and validated recovery UTC:
Live, replayed or simulated scope by provider:
Stop owner, stop time and verification:
Service, provider, cluster, region:
Customer impact and SLI:
SLO target, eligible events and error budget:
GitLab MR/pipeline/commit/digest:
Argo CD Application/ApplicationSet/revision:
Metrics, logs, trace and audit evidence:
Alert route, acknowledgement and escalation:
Mitigation, approver and rollback:
Data-integrity verification:
Root failure mechanism:
Corrective actions, owners and tests:
Final score and sign-off:
~~~

## 54. Acceptance score — 100 points

| Domain | Points | Required evidence |
| --- | ---: | --- |
| Telemetry architecture and security | 15 | Metrics/logs/traces |
| GitLab and Argo CD correlation | 15 | Release trace |
| SLI, SLO and error-budget accuracy | 20 | Calculations and dashboards |
| Alerting and on-call escalation | 15 | Synthetic page |
| Investigation and incident command | 15 | Timeline and RCA |
| Safe mitigation and data validation | 10 | Rollback and integrity |
| Game-day follow-up and FinOps | 10 | Verified actions and cost |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: unapproved destructive action, telemetry missing treated as healthy, alert fails to reach an owner, unauthorized fleet placement, sensitive telemetry leak, unsafe data promotion or recovery not verified by user-facing checks.

Record each mandatory control from Section 25 with its evidence link and reviewer. Mark missing mandatory evidence pending, even at 100 points. A passing local simulation does not establish live fleet readiness. After the drill verify fault removal, restore reconciliation settings, revoke test access and check residual costs.

## 55. Final acceptance checklist

- [ ] GitLab, Argo CD and Kubernetes telemetry inventoried.
- [ ] Metrics, logs and traces correlated with release.
- [ ] Service owner and escalation documented.
- [ ] SLI and SLO definitions independently validated.
- [ ] Error-budget and burn-rate alerts tested.
- [ ] Missing-data and regional masking detected.
- [ ] Protected release gate fails closed.
- [ ] ApplicationSet target safety validated.
- [ ] Incident command and communications rehearsed.
- [ ] Kubernetes and cloud dependency failures diagnosed.
- [ ] Safe GitOps rollback verified.
- [ ] Application and data integrity confirmed.
- [ ] RCA actions re-tested.
- [ ] Eighteen exercises completed with evidence type recorded.
- [ ] Twenty troubleshooting scenarios reviewed.
- [ ] Eight production runbooks validated.
- [ ] 100-point assessment signed off.

## 56. Knowledge check

1. Why is a healthy Argo CD sync insufficient to declare user availability?
2. What telemetry labels should be standardized across cloud providers?
3. How do you verify the SLI numerator and denominator?
4. Why should missing metrics block an automated release gate?
5. What does multi-window burn-rate alerting add over static thresholds?
6. How do you correlate a GitLab commit with a slow distributed request?
7. Why must an ApplicationSet incident be checked for unexpected target expansion?
8. What decisions should an incident commander own?
9. Why should RCA actions be tested through another fault injection?
10. What evidence is required before signing off operational readiness?

## 57. Official references

- [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [PromQL matching and set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Collector configuration](https://opentelemetry.io/docs/collector/configuration/)
- [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Rates and histogram quantiles](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [ApplicationSet controller policies](https://argo-cd.readthedocs.io/en/stable/operator-manual/applicationset/Controlling-Resource-Modification/)

- [OpenTelemetry](https://opentelemetry.io/docs/)
- [Prometheus](https://prometheus.io/docs/introduction/overview/)
- [Prometheus alerting](https://prometheus.io/docs/alerting/latest/overview/)
- [Grafana dashboard best practices](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/)
- [Google SRE workbook](https://sre.google/workbook/table-of-contents/)
- [Google SRE: Managing Incidents](https://sre.google/sre-book/managing-incidents/)
- [Argo CD monitoring](https://argo-cd.readthedocs.io/en/stable/operator-manual/metrics/)
- [Argo CD troubleshooting](https://argo-cd.readthedocs.io/en/stable/faq/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)
- [Kubernetes debugging](https://kubernetes.io/docs/tasks/debug/)

---

**Chapter 090 complete — Part 18: Observability, SLOs and Troubleshooting complete (086–090).**

---

[← Previous · 089](089-gitops-production-incident-response-oncall-operations-reliability-game-days.md) · [GitOps index](../README.md) · [Next · 091 →](../19-enterprise-reliability-disaster-recovery/091-enterprise-gitops-reliability-engineering-high-availability-resilience-architecture.md)
