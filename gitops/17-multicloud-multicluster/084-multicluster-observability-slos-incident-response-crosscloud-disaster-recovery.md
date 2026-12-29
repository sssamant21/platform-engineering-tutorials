# Chapter 084 — Multi-Cluster Observability, SLOs, Incident Response and Cross-Cloud Disaster Recovery

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 17:** Multi-Cloud and Multi-Cluster GitOps  
**Chapter:** 084 / 100  
**Audience:** SREs, Platform Engineers, DBREs, Observability Engineers, Incident Commanders and Disaster Recovery Leads

> **Safety:** Run all experiments in isolated EKS, AKS and GKE staging clusters with synthetic data and preapproved cost limits. Do not disrupt production routing, fail over live databases, delete volumes, disable audit collection or execute destructive chaos tests without a change plan. Recovery is complete only after application and data integrity checks.

## 1. Learning objectives

1. Design an observability architecture spanning EKS, AKS and GKE.
2. Normalize cluster, cloud, region, tenant, environment and service identities.
3. Implement metrics, logs, traces, audit and synthetic probes.
4. Define SLIs, SLOs, error budgets and multi-window burn alerts.
5. Detect GitOps reconciliation, fleet rollout and dependency failures.
6. Correlate cloud events, Kubernetes events, Argo CD and GitLab releases.
7. Design cross-cloud failure domains and recovery dependency graphs.
8. Establish application-specific RPO and RTO.
9. Execute backup validation, failover, failback and incident communications.
10. Demonstrate operational acceptance with measured evidence.

## 2. Reference architecture

~~~text
GitLab protected MR -> Argo CD fleet controllers
                               |
                    EKS / AKS / GKE
                     /     |     \
               Metrics   Logs   Traces
                  |       |       |
             OTel collectors / approved agents
                       |
             Per-cloud telemetry storage
                       |
           Federated query / SLO dashboards
                       |
          Alert routing / incident commander
                       |
              Runbooks / DR automation
                       |
       Recovery cluster + verified data restore
                       |
          DNS/traffic shift + validation
~~~

Use provider-native integrations where they fit: CloudWatch/CloudTrail for AWS, Azure Monitor/Activity Logs for Azure, and Cloud Monitoring/Cloud Audit Logs for Google Cloud. A common observability interface does not require sending all raw data to one region.

## 3. Signals and ownership

| Signal | Primary question | Typical source |
| --- | --- | --- |
| Metrics | Is user experience degrading? | Prometheus, cloud monitoring |
| Logs | What event or error occurred? | App, ingress, control plane |
| Traces | Which dependency caused latency? | OpenTelemetry |
| Audit | Who changed access or configuration? | Cloud and Kubernetes audit |
| Events | Why did a workload fail to schedule? | Kubernetes events |
| GitOps | Is desired state reconciled? | Argo CD metrics/status |
| Synthetic | Can a user complete the critical flow? | Probes from approved regions |
| Backup | Is a recent recoverable copy available? | Backup jobs and restore tests |

Define retention, access, encryption, data residency, incident ownership and cost limits for each signal.

## 4. Canonical telemetry labels

~~~yaml
service_name: demo-api
environment: staging
cluster_id: eks-staging
provider: aws
region: us-east-1
namespace: demo-staging
team: platform-sre
~~~

Use [Chapter 082](082-multicluster-argocd-applicationsets-fleet-placement-progressive-deployment-governance.md) inventory IDs. This is a bounded metric label example. Map OpenTelemetry service.name to service_name at the metrics boundary when needed. Keep commit SHAs in release events, traces or controlled logs. Exclude secrets and personal data from all signals. Estimate series growth across label combinations and histogram buckets.

## 5. OpenTelemetry collection strategy

Deploy an approved OpenTelemetry Collector topology (DaemonSet, gateway or sidecar as appropriate) with bounded memory, retry/backoff, batching, authentication and TLS.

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
  batch: {}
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

This traces-only sidecar assumes a trusted Pod. Its local client uses plaintext OTLP/gRPC over loopback. The remote gateway must verify the client certificate and present a trusted certificate for its hostname. Mount keys read-only outside Git. Use a distribution that includes the named components and validate the configuration with that exact binary. Older distributions may name the gRPC exporter otlp. A shared gateway needs a reachable listener with authentication, encryption and ingress controls.

Size the Pod memory limit above the limiter threshold with tested headroom. An in-memory queue can lose data on restart, overflow or retry exhaustion. Monitor refused spans, export failures and queue utilization. Test a bounded gateway outage and measure loss and recovery.

## 6. Metrics federation and availability

Keep critical monitoring operational within each cloud failure domain. Central dashboards may federate selected metrics, but avoid a single global metrics backend becoming the only incident detection path.

Use local alerting for cluster isolation and storage failures. Place independent probes and a dead-man alert receiver outside each monitored failure domain. A regional outage can take local alert delivery down with the workload. Deduplicate redundant collector and Prometheus replicas before aggregation. Never add local and federated copies of the same requests.

## 7. Prometheus service discovery

Use supported Prometheus Operator ServiceMonitor/PodMonitor CRDs or native managed collectors as installed. Verify actual CRD versions before applying manifests.

~~~yaml
apiVersion: v1
kind: Service
metadata:
  name: demo-api-metrics
  namespace: demo-staging
  labels:
    observability: demo-api
    service_name: demo-api
    environment: staging
    cluster_id: eks-staging
    provider: aws
    region: us-east-1
spec:
  selector:
    app: demo-api
  ports:
    - name: metrics
      port: 9090
      targetPort: 9090
---
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: demo-api
  namespace: monitoring
spec:
  targetLabels: [service_name, environment, cluster_id, provider, region]
  namespaceSelector:
    matchNames: [demo-staging]
  selector:
    matchLabels:
      observability: demo-api
  endpoints:
    - port: metrics
      interval: 30s
~~~

Use one approved overlay per cluster. Replace the EKS labels with the actual AKS or GKE inventory values. Only select a demo-api Pod exposing /metrics on TCP 9090. Verify ready endpoints, read access for discovery and NetworkPolicy allowances from the scraper. Confirm Prometheus selects the ServiceMonitor and PrometheusRule in monitoring through its object and namespace selectors. Check the ingested series for exactly one copy of each target and the expected labels. External labels alone may be absent in local rule evaluation.

## 8. Logs and audit

Collect app, ingress/Gateway, node, control plane and GitOps logs. Maintain immutable or appropriately protected audit evidence for identity, cluster access, CI and release actions.

CloudTrail, Azure Activity Logs and Google Cloud Audit Logs cover different APIs and have different enablement/retention behavior. Verify Kubernetes audit collection separately.

## 9. Distributed tracing

Instrument request entrypoints, database calls, queues and external dependencies. Propagate W3C trace context through services; sample according to traffic and error requirements.

A trace crossing cloud boundaries may incur network egress and residency implications. Do not export sensitive request bodies or credentials.

## 10. Service-level indicators

Use user-facing measures rather than controller status alone.

~~~text
Availability SLI =
  successful eligible requests / all eligible requests

Latency SLI =
  eligible requests at or below threshold / all eligible requests

Error budget fraction =
  1 - SLO target
~~~

Count one outcome per eligible request at a single agreed boundary. Document exclusions, retry handling, timeouts and partial responses. A process that never sees a failed request cannot count it. Use independent probes or edge telemetry to detect upstream failures.

For a 99.9% request SLO, 100,000 eligible requests allow 100 failures. The 43.2 minutes in a 30-day period apply to 99.9% time-based availability. Request loss depends on traffic during the outage. Aggregate fleet availability by dividing summed good counts by summed eligible counts. For example, 99,900/99,900 and 0/100 together meet 99.9% while the smaller cluster is completely down.

Use counter increases over the full window and account for resets before aggregation. Require complete coverage and sufficient retention. Avoid averaging per-instance summary quantiles across clusters. Those values discard the distribution needed for a fleet percentile. For a classic latency histogram use the cumulative le="0.5" bucket in seconds over the matching count. Confirm that every eligible outcome is represented. Zero traffic or missing evidence leaves the SLI unknown.

## 11. Example SLO contract

| Service | SLI | Illustrative objective |
| --- | --- | --- |
| Public API | Successful requests | 99.9% over rolling 30 days |
| API latency | Requests within 500 ms | 99% over rolling 30 days |
| Fleet promotion | Healthy deployments by deadline | 99% over rolling 30 days |
| GitOps convergence | Approved changes reconciled | 99% within 10 minutes |
| Backup recoverability | Verified restore drills | 100% of scheduled tests |

Targets require owner approval and measured baselines. A global SLO should not mask a severe outage for a smaller tenant or region.

## 12. Multi-window burn-rate alerts

For a 99.9% SLO, the permitted error fraction is 0.001. Burn rate is observed error fraction divided by 0.001.

Instrument demo_requests_total with exactly two outcomes, good and bad. Initialize both counters to zero per target and classify each eligible request once. Export no other outcomes in this metric. For the 30-day example, 14.4 times the allowed fraction sustained for an hour corresponds to 2% of the budget at uniform traffic (14.4 × 1/720). Require both the hour and the most recent five minutes to exceed 1.44%. The short window avoids paging for a burst that already ended.

~~~yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: demo-api-slo
  namespace: monitoring
spec:
  groups:
    - name: demo-api.availability
      interval: 30s
      rules:
        - record: demo:bad_fraction:rate5m
          expr: |
            sum by (cluster_id, service_name, environment) (
              rate(demo_requests_total{service_name="demo-api",environment="staging",outcome="bad"}[5m])
            )
            /
            sum by (cluster_id, service_name, environment) (
              rate(demo_requests_total{service_name="demo-api",environment="staging",outcome=~"good|bad"}[5m])
            )
        - record: demo:bad_fraction:rate1h
          expr: |
            sum by (cluster_id, service_name, environment) (
              rate(demo_requests_total{service_name="demo-api",environment="staging",outcome="bad"}[1h])
            )
            /
            sum by (cluster_id, service_name, environment) (
              rate(demo_requests_total{service_name="demo-api",environment="staging",outcome=~"good|bad"}[1h])
            )
        - alert: DemoApiFastBurn
          expr: |
            (demo:bad_fraction:rate1h{service_name="demo-api",environment="staging"} > 0.0144)
            and on (cluster_id, service_name, environment)
            (demo:bad_fraction:rate5m{service_name="demo-api",environment="staging"} > 0.0144)
          labels:
            severity: page
          annotations:
            summary: 'Fast availability budget burn on {{ $labels.cluster_id }}'
        - alert: DemoApiMissingOutcomes
          expr: |
            (demo_slo_expected{service_name="demo-api",environment="staging"} == 1)
            unless on (cluster_id, service_name, environment)
            (
              count by (cluster_id, service_name, environment) (
                count by (cluster_id, service_name, environment, outcome) (
                  rate(demo_requests_total{service_name="demo-api",environment="staging",outcome=~"good|bad"}[5m])
                )
              ) == 2
            )
          for: 5m
          labels:
            severity: warning
          annotations:
            summary: 'Missing availability counters on {{ $labels.cluster_id }}'
~~~

Supply demo_slo_expected independently from approved inventory, with one value of 1 per expected cluster, service and environment. Monitor the inventory source itself. The warning detects missing outcome series at cluster scope once the range has too few samples and the condition persists for five minutes. It cannot detect a single missing replica when others report both outcomes. Check scrape up, expected target counts, freshness and rule evaluation failures separately.

Apply rate before summing to handle per-target resets. Do not floor the denominator at one request per second. At 0.1 requests/s and 0.002 failures/s the true error fraction is 2%, a 20× burn. A floor would report only 0.2%. Zero traffic yields an undefined ratio and neither alert necessarily fires. Use independent probes for silent or sparse services. Add slower burn policies appropriate to the service. A short sample history can produce a rate before a full hour has elapsed. Verify coverage before interpreting it as a complete hour.

For offline validation extract the PrometheusRule spec as a native rules file with groups at the root. Run `promtool check rules rules.yml` and exercise both alerts using `promtool test rules tests.yml` with the following starting fixture. Save it as tests.yml beside rules.yml. The canary has 2 bad and 98 good requests every 30 seconds. AKS has an expected inventory series and no outcomes. These inputs exercise the sustained burn and missing-data paths. Extend them with the boundary and recovery cases in Lab G. Test alert delivery separately.

~~~yaml
rule_files: [rules.yml]
evaluation_interval: 30s
tests:
  - interval: 30s
    input_series:
      - series: 'demo_requests_total{cluster_id="eks-staging",service_name="demo-api",environment="staging",outcome="bad"}'
        values: '0+2x130'
      - series: 'demo_requests_total{cluster_id="eks-staging",service_name="demo-api",environment="staging",outcome="good"}'
        values: '0+98x130'
      - series: 'demo_slo_expected{cluster_id="aks-staging",service_name="demo-api",environment="staging"}'
        values: '1+0x130'
    alert_rule_test:
      - eval_time: 65m
        alertname: DemoApiFastBurn
        exp_alerts:
          - exp_labels: {cluster_id: eks-staging, service_name: demo-api, environment: staging, severity: page}
            exp_annotations:
              summary: Fast availability budget burn on eks-staging
      - eval_time: 65m
        alertname: DemoApiMissingOutcomes
        exp_alerts:
          - exp_labels: {cluster_id: aks-staging, service_name: demo-api, environment: staging, severity: warning}
            exp_annotations:
              summary: Missing availability counters on aks-staging
~~~

## 13. Fleet and GitOps SLIs

Measure Argo CD reconciliation errors, Application OutOfSync age, sync duration, cluster API connectivity, generated Application count, promotion wave duration and rollback time.

Count every approved target, including stale or unreachable clusters. A successful promotion requires the intended revision and artifact, completed sync, fresh health and passing client probes by the deadline. Keep missing observations visible. Use application health checks and synthetic probes to prevent false confidence from a successful Argo CD sync.

## 14. Dashboard design

Create views for executive SLO, provider comparison, cluster health, namespace workload health, ingress and DNS, data dependencies, GitOps deployment timeline and backup recovery readiness.

Every dashboard should identify owner, source, update interval, known blind spots and links to runbooks.

## 15. Alert routing

Route alerts by service owner and severity. Deduplicate related provider, cluster, ingress and workload alerts to avoid alert storms. Page on user-impacting error budget burn and high-confidence recovery blockers.

Provide alert context: cluster ID, provider, region, service, SLO, last deployment, runbook, incident channel and dashboard.

## 16. Dependency mapping

~~~text
User DNS / traffic manager
        |
   regional ingress
        |
  app Pods / identity
        |
  database / cache / queue
        |
  storage / backup / KMS
        |
  CI/GitOps / artifact registry
~~~

A recovery cluster without database, keys, secrets, DNS and registry is not a usable disaster recovery environment.

## 17. Cross-cloud DR patterns

| Pattern | Advantages | Limitations |
| --- | --- | --- |
| Backup and restore | Lower standby cost | Longer RTO, backup age |
| Warm standby | Faster recovery | Ongoing capacity cost |
| Active-passive replication | Reduced RPO | Failover fencing complexity |
| Active-active | Potential continuity | Conflict resolution, consistency, cost |

Do not equate multi-cloud application replicas with multi-cloud database replication. Stateful replication semantics must be designed and tested separately.

## 18. RPO, RTO and recovery validation

RPO is the maximum acceptable data loss expressed in time. RTO is the maximum acceptable service interruption. Compare observations with agreed objectives. Record UTC disruption, detection, declaration, restore completion, promotion, traffic shift and verified client recovery separately. Never reset the clock at declaration.

For a single-writer drill use an independent ledger of sequenced synthetic commits at a known cadence. Verify the last contiguous durable transaction present in the recovered data, including duplicates and gaps. Compare logical checksums at the same point and verify business invariants. If writes continued after the initial disruption, reconcile the full acknowledged history before scoring.

- Observed recovery gap equals disruption time minus the verified recovery point for this stopped-write drill. Backup completion time can overstate freshness.
- Observed downtime equals validated client recovery time minus disruption time. Include approval, provisioning, restore and cutover delays.
- With a 09:48 point, 10:00 interruption and 10:52 validated recovery on the same UTC day, the gap is 12 minutes and downtime is 52 minutes. These meet [Chapter 080](../16-google-gke/080-gke-enterprise-gitops-production-operations-disaster-recovery-capstone.md)'s illustrative 15- and 60-minute limits. Missing timestamps, clock ambiguity or failed integrity checks prevent acceptance.

Score the same stopped-write case with the Chapter 085 limits. Supply trusted UTC epoch seconds for the last contiguous recovered commit, disruption, confirmed fencing, first promotion and verified client recovery. A late fence cannot establish safe promotion. The Boolean checks represent independently reviewed evidence. Set history_complete only after reconciling every acknowledgement, including the known loss interval.

~~~python
def score_dr(point, disruption, fenced, promoted, recovered, *,
             history_complete, checksum_ok, old_writer_blocked, clients_ok,
             clock_error):
    times = (point, disruption, fenced, promoted, recovered)
    if any(type(t) is not int or t < 0 for t in times) or tuple(sorted(times)) != times:
        raise ValueError("Invalid stopped-write timeline")
    if type(clock_error) is not int or clock_error < 0:
        raise ValueError("Supply a nonnegative timestamp error bound in seconds")
    margin = 2 * clock_error
    if promoted - fenced <= margin:
        raise ValueError("Need finer timestamps to establish fence order")
    gap, outage = disruption - point, recovered - disruption
    evidence = (history_complete, checksum_ok, old_writer_blocked, clients_ok)
    return gap, outage, (gap + margin <= 900 and outage + margin <= 3600
                         and all(x is True for x in evidence))
~~~

Supply clock_error as the maximum absolute error of each timestamp in whole seconds, rounding up and including timestamp resolution. Two independent clocks can disagree by twice that bound. The returned durations are observed values. The decision uses worst-case upper bounds for both objectives and requires nonoverlapping fencing and promotion times. Treat unknown clock error as unscored. Confirm causal order separately from the ledger.

For the example above use clock_error=0 for exact synthetic timestamps and seconds since midnight added to the same UTC date, with fencing at 10:20 and promotion at 10:40. Expect (720, 3120, True) only when all four checks pass. An exception leaves the drill unscored. Apply separate objectives for other services.

A snapshot may be crash-consistent rather than application-consistent. Use database-native backups, WAL/binlog/oplog or approved replication as appropriate.

## 19. Data integrity and split-brain

For active-passive stateful systems, fence the old writer before promoting a new writer. Validate replication lag, transaction durability, backup consistency and idempotent replay.

Never promote two writable primaries simply to restore availability. Prefer controlled failover and documented reconciliation over silent data divergence.

## 20. Traffic failover

DNS, global load balancing and traffic management require independent health checks and TTL/propagation planning. Some clients cache DNS longer than expected.

Verify certificates, firewall, routes, identity, session state, regional allowlists and synthetic user journeys before declaring cutover complete.

## 21. GitOps and recovery bootstrap

Document how to provision replacement clusters from Terraform, restore Argo CD controllers/AppProjects, recover repository credentials and re-register clusters with least-privilege access.

Fence competing controllers, pause application sync, scheduled jobs and migrations, and protect restored resources from pruning. Bootstrap platform prerequisites first. Check generated destinations, ownership, finalizers and pending deletes against approved inventory. Start application validation read-only. Resume one reconciler and one writer under separate explicit controls.

## 22. Backup strategy

Specify data classification, frequency, retention, immutable/offsite copy, encryption keys, IAM, regional availability, restore order and regular rehearsal.

Protect backup credentials from primary-cluster compromise. Measure backup age and restore success rather than treating a successful scheduled job as proof of recoverability.

## 23. Incident command

Assign incident commander, communications lead, operations lead, data recovery lead and security lead. Track severity, scope, start time, mitigation, decisions, change approvals, customer impact and next update.

Use a shared timeline across cloud providers. Separate infrastructure recovery from service validation and data consistency.

## 24. Recovery decision matrix

| Failure | Immediate priority | Recovery path |
| --- | --- | --- |
| One Pod/node | Local workload recovery | Scheduler/autoscaler |
| One zone | Preserve regional SLO | Multi-zone capacity |
| One cluster | Shift approved workload | Alternate cluster |
| One cloud region | Restore service dependencies | DR region/cloud |
| Central GitOps outage | Freeze changes | Restore controller |
| Data corruption | Stop writes, preserve evidence | Verified backup |
| Identity outage | Scoped trust restoration | Approved break-glass |
| Telemetry outage | Maintain local alerts | Restore collection |

## 25. Cost and resilience tradeoffs

Track duplicated standby capacity, cross-cloud egress, logging ingestion, tracing sampling, backup storage, registry replication, DNS traffic management and DR drill cost.

A lower RTO usually requires more pre-provisioned resources and operational complexity. Quantify the business benefit rather than assuming active-active is always superior.

For each lab record a healthy baseline, affected resources, a time limit, the person responsible for rollback and a stop condition. Inject one fault at a time on disposable targets. Stop on unexpected scope, loss of safety evidence or uncertain writer ownership. Verify the baseline after each exercise.

## 26. Lab A — Telemetry baseline

1. Inventory staging EKS, AKS and GKE.
2. Record metrics, logs, traces and audit sources.
3. Identify collection gaps.
4. Verify telemetry labels and owners.
5. Confirm retention and access.
6. Archive redacted baseline.

**Pass:** signal coverage is documented.

## 27. Lab B — OpenTelemetry collector

1. Deploy supported collector in staging.
2. Configure synthetic OTLP receiver.
3. Set memory limiter and batch processor.
4. Export to approved endpoint with TLS.
5. Generate synthetic traces.
6. Verify backpressure and retry behavior.

**Pass:** traces arrive without leaking secrets.

## 28. Lab C — Prometheus metrics

1. Expose synthetic app metrics.
2. Create supported ServiceMonitor or collector config.
3. Verify target discovery.
4. Inspect rate and error metrics.
5. Simulate scrape denial.
6. Restore NetworkPolicy and confirm collection.

**Pass:** metrics collection is reliable.

## 29. Lab D — Cloud audit correlation

1. Use a disposable, approved IAM change with a recorded baseline and restore the original binding immediately after capture.
2. Generate denied Kubernetes API action.
3. Locate cloud and cluster audit events.
4. Normalize principal and cluster labels.
5. Correlate with change ID.
6. Verify retention and access.

**Pass:** security changes are attributable.

## 30. Lab E — Distributed tracing

1. Instrument synthetic frontend and API.
2. Propagate W3C trace context.
3. Generate slow downstream dependency.
4. Locate span latency.
5. Confirm redaction.
6. Review sampling and egress cost.

**Pass:** dependency latency is traceable.

## 31. Lab F — Availability SLO

1. Define eligible requests and exclusions.
2. Verify good and bad counters. Compute total as their sum and compare with an independent request ledger.
3. Calculate rolling availability. Label short staging windows as simulations until the full period is available.
4. Compare to 99.9% illustrative target.
5. Verify dashboard query.
6. Document owner approval.

**Pass:** SLI matches user experience.

## 32. Lab G — Burn-rate alert

1. Create staging SLO alert.
2. Configure short and long windows.
3. Generate classified bad requests. Test both windows above threshold, exactly at threshold, only one elevated, sparse traffic, counter resets and one cluster missing.
4. Verify the correct cluster pages only when both windows exceed the threshold. Confirm missing-counter warning timing and routing separately.
5. Recover workload.
6. Verify resolution and deduplication.

**Pass:** user impact triggers actionable paging.

## 33. Lab H — GitOps observability

1. Record Argo CD Application state.
2. Change a tracked top-level annotation on a disposable Deployment with self-heal paused under review.
3. Measure OutOfSync age.
4. Trigger reviewed reconciliation.
5. Verify service synthetic check.
6. Correlate GitLab MR and revision.

**Pass:** GitOps and application health are correlated.

## 34. Lab I — Multi-cluster synthetic checks

1. Deploy synthetic API in three staging clusters.
2. Probe each approved endpoint independently.
3. Tag results by provider/region.
4. Simulate one endpoint failure.
5. Confirm localized alert.
6. Verify unaffected endpoints remain healthy.

**Pass:** regional failure is not hidden by global aggregate.

## 35. Lab J — Backup recoverability

1. Create synthetic stateful dataset.
2. Take application-consistent backup.
3. Record checksum and recovery point.
4. Restore into independent storage in an isolated environment with no production endpoints or active consumers.
5. Validate application semantics.
6. Record the verified point and restore duration. Use Lab L for end-to-end downtime.

**Pass:** the restored dataset matches the ledger and application invariants at the chosen point.

## 36. Lab K — Recovery cluster bootstrap

1. Provision disposable alternate-cluster infrastructure.
2. Restore approved cloud IAM and private networking.
3. Bootstrap Argo CD and restricted AppProjects.
4. Restore signed image and secret dependencies.
5. Deploy a read-only synthetic application with background writers disabled.
6. Verify audit and telemetry.

**Pass:** replacement cluster is reproducible.

## 37. Lab L — Controlled failover

1. Identify primary and recovery endpoints.
2. Record disruption and verify the candidate point against the ledger.
3. Fence the synthetic primary and prove writes fail even after reconnection. Recheck final data freshness.
4. Follow Section 46 and obtain explicit approval before promotion.
5. Shift synthetic traffic in stages. Stop on stale reads, failed probes or unsafe write ownership.
6. Verify TLS, client writes and reads, integrity and the agreed SLO window. Record the final recovery time.

**Pass:** one writer, correct data and observed gap and downtime within agreed limits.

## 38. Lab M — Failback rehearsal

1. Confirm original environment recovered.
2. Validate data reconciliation and ownership.
3. Replicate from the current authoritative recovery writer to the isolated original site.
4. Quiesce and fence the recovery writer. Verify final catch-up and integrity before promoting the original site.
5. Return synthetic traffic in approved window.
6. Verify data and SLO.

**Pass:** failback avoids divergent writes.

## 39. Lab N — Telemetry outage

1. Simulate loss of a disposable central dashboard. Separately interrupt the test export path to exercise queueing and missing-data detection.
2. Verify provider-local alerts remain operational.
3. Inspect collector queues and failures.
4. Restore aggregation path.
5. Verify missing-data detection.
6. Record observability RTO.

**Pass:** one monitoring backend failure does not blind all clusters.

## 40. Lab O — Multi-cloud incident capstone

1. Inject synthetic regional ingress failure.
2. Simulate stale GitOps reconciliation and delayed backup.
3. Declare incident and assign roles.
4. Correlate metrics, logs, traces, audit and Git revision.
5. Restore service through approved DR path.
6. Measure SLO, RPO/RTO, cost and RCA.

**Pass:** recovery is observable, data-safe and documented.

## 41. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Metrics absent | Scrape/discovery | Inspect target |
| 2 | Metrics cardinality spikes | Unbounded labels | Remove high-cardinality labels |
| 3 | Collector OOM | Batch/queue limits | Tune memory |
| 4 | Trace gaps | Sampling/propagation | Repair context |
| 5 | Logs delayed | Export/ingestion | Check pipeline |
| 6 | Audit events missing | Disabled category/sink | Restore logging |
| 7 | SLO reports false healthy | Wrong denominator | Correct SLI |
| 8 | Alert storm | Missing grouping | Tune routing |
| 9 | Burn alert never fires | Wrong windows/thresholds | Test rule |
| 10 | Cluster health unknown | API/network | Restore access |
| 11 | Argo CD drift hidden | Ignore rule/ownership | Review diff |
| 12 | Recovery image unavailable | Registry dependency | Restore artifact |
| 13 | Backup restore fails | IAM/KMS/format | Repair dependencies |
| 14 | Recovery data stale | Backup/replication lag | Choose valid point |
| 15 | Two writers active | Missing fencing | Stop writes immediately |
| 16 | DNS cutover incomplete | TTL/client cache | Validate routing |
| 17 | Secret missing in DR | Provider identity | Restore scoped trust |
| 18 | Failback data divergence | Unsafe replication direction | Reconcile before cutover |

## 42. Runbook — multi-cluster SLO degradation

1. Confirm user-facing impact and affected cohorts.
2. Segment by provider, region and service.
3. Correlate last GitLab/Argo CD change.
4. Inspect ingress, Pods, nodes and dependencies.
5. Halt risky promotions and mitigate safely.
6. Verify synthetic checks and reduced burn. Historical failures remain in the rolling budget until they age out.
7. Record RCA and action items.

## 43. Runbook — observability pipeline outage

1. Determine which metrics, logs, traces or audits are missing.
2. Check collectors, queues, authentication and endpoints.
3. Confirm provider-local alerts remain functional.
4. Restore secure collection and bounded resource use.
5. Generate synthetic event and verify ingestion.
6. Assess evidence gap and retention impact.
7. Document prevention.

## 44. Runbook — GitOps fleet incident

1. Freeze affected promotions.
2. Capture ApplicationSet targets and Application revisions.
3. Verify remote cluster API and credentials.
4. Review drift, controller ownership and prune risks.
5. Restore approved GitOps revision.
6. Validate application SLO and data integrity.
7. Archive timeline.

## 45. Runbook — backup/restore failure

1. Identify dataset, backup timestamp and encryption dependencies.
2. Stop destructive remediation and preserve source evidence.
3. Verify backup catalog, IAM, KMS and storage accessibility.
4. Restore to isolated environment.
5. Validate checksum and application consistency.
6. Record point and restore duration. Compare gap and downtime with objectives only after end-to-end validation.
7. Update backup controls.

## 46. Runbook — cross-cloud regional failover

1. Declare DR and obtain authorized incident command approval.
2. Confirm failure domain and recovery dependency readiness.
3. For this single-writer model freeze competing automation and fence writes at the storage or database layer. Prove the former writer and delayed workers cannot commit. DNS changes alone cannot fence a writer. Stay read-only if proof is unavailable.
4. Validate recovery infrastructure, keys, registry, identity, independent monitoring and platform bootstrap with application writes held.
5. Restore or catch up data. Verify the last contiguous commit, application integrity, signed release, read-only probes and TLS. Obtain explicit approval for the data gap before promoting exactly one writer. Record any objective breach.
6. Shift traffic gradually and check cached DNS, existing sessions, queues and regional probes. Halt on adverse signals. Once recovery accepts writes, use Section 47 before reversing direction.
7. Verify client write/read behavior, data integrity and audit coverage. Measure the gap and full downtime against the objectives.
8. Issue an approved incident update with impact, evidence, outstanding risks and next update time.

## 47. Runbook — controlled failback

1. Confirm original region health and approved window.
2. Reconcile stateful data and select authoritative writer.
3. Keep the former primary isolated from clients and replicate recovery writes back to it. Stop on conflicting histories.
4. Quiesce and fence the recovery writer. Verify final replay, invariant checks and no in-flight writes before promoting the original site.
5. Shift traffic gradually with SLO checks.
6. Verify no split-brain, backlog or data divergence.
7. Close incident with documented recovery measurements.

## 48. Evidence template

~~~text
Incident/change ID:
Provider, region, cluster, environment:
Service and owner:
GitLab MR / image digest / Argo CD revision:
Metrics, logs, traces and audit sources:
SLI numerator, denominator, objective:
Error budget and alert timestamps:
Affected dependencies and failure domain:
Backup recovery point and integrity checksum:
Writer fencing and failover decision:
Traffic shift and certificate validation:
UTC disruption, detection, declaration, cutover and client recovery:
Observed gap and downtime versus objectives, client SLO and exceptions:
Cost, communication timeline and approvals:
RCA and preventive action owner:
~~~

Never include secret values, bearer tokens, privileged kubeconfigs or private keys.

## 49. Scored operational readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| Metrics, logs, traces and audit | 20 | Coverage and correlation |
| SLIs, SLOs and actionable alerts | 20 | Burn-rate tests |
| Fleet and GitOps observability | 15 | Drift and release tracing |
| Backup and data integrity | 20 | Isolated verified restore |
| Failover and failback | 15 | Fencing, RPO/RTO |
| Incident command and FinOps | 10 | Timeline, approvals, cost |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: undetected user outage, missing required audit evidence, unverified data restore, concurrent writable primaries, failed recovery dependencies or unapproved traffic cutover.

## 50. Final acceptance checklist

- [ ] EKS, AKS and GKE telemetry sources inventoried.
- [ ] Metrics, logs, traces and audit correlation tested.
- [ ] High-cardinality metric labels controlled.
- [ ] Provider-local alerts remain functional independently.
- [ ] User-facing SLIs and SLOs approved.
- [ ] Multi-window burn alerts tested.
- [ ] GitOps revisions correlated with service health.
- [ ] Regional synthetic checks deployed.
- [ ] Application-consistent backup restored in isolation.
- [ ] Recovery cluster provisioned from reviewed IaC.
- [ ] Identity, secrets, registry and DNS dependencies validated.
- [ ] Writer fencing and controlled failover rehearsed.
- [ ] Failback and data reconciliation tested.
- [ ] RPO/RTO measured against approved objectives.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Six production runbooks validated.
- [ ] Readiness assessment signed off.

## 51. Knowledge check

1. Why should critical alerting remain available locally in each cloud?
2. What makes an SLI user-facing rather than infrastructure-facing?
3. How is SLO error-budget burn rate calculated?
4. Why does a healthy Argo CD Application not prove service availability?
5. What is the difference between cloud audit and Kubernetes API audit?
6. Why can metric label cardinality cause operational cost spikes?
7. What makes a backup application-consistent?
8. Why must a primary writer be fenced during failover?
9. Why can DNS cutover exceed the configured TTL?
10. How do you demonstrate actual RPO and RTO during a drill?

## 52. References

- [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [PromQL rate and increase](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [PromQL set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Prometheus Operator API](https://prometheus-operator.dev/docs/api-reference/api/)
- [Collector configuration](https://opentelemetry.io/docs/collector/configuration/)
- [Collector resiliency](https://opentelemetry.io/docs/collector/resiliency/)
- [Disaster recovery objectives](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Histogram thresholds](https://prometheus.io/docs/practices/histograms/)
- [Avoiding missing metrics](https://prometheus.io/docs/practices/instrumentation/)

- [OpenTelemetry documentation](https://opentelemetry.io/docs/)
- [Prometheus alerting](https://prometheus.io/docs/alerting/latest/overview/)
- [Google SRE workbook](https://sre.google/workbook/table-of-contents/)
- [AWS CloudWatch](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/WhatIsCloudWatch.html)
- [AWS CloudTrail](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html)
- [Azure Monitor](https://learn.microsoft.com/azure/azure-monitor/)
- [Google Cloud Monitoring](https://docs.cloud.google.com/monitoring/docs)
- [Google Cloud Audit Logs](https://docs.cloud.google.com/logging/docs/audit)
- [Argo CD monitoring](https://argo-cd.readthedocs.io/en/stable/operator-manual/metrics/)
- [Kubernetes observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [Kubernetes Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [GitLab CI/CD](https://docs.gitlab.com/ci/)

---

[← Previous · 083](083-multicloud-workload-identity-secrets-network-security-policy-enforcement.md) · [GitOps index](../README.md) · [Next · 085 →](085-multicloud-gitops-enterprise-operations-reliability-disaster-recovery-capstone.md)
