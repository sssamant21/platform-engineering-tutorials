# Chapter 091 — IaC Observability Architecture, Telemetry, SLOs and Operational Dashboards

Requires Python 3.10+ and Bash. Run `bash run-preflight.sh`.

**120 local Python tests passed. Run the Prometheus tests separately with `promtool check rules rules.yml` and `promtool test rules rules.test.yml`. All 14 scenarios passed with promtool 2.53.3.**

- `telemetry_gate.py`: exact synthetic target, 30 claimed controls, 12 required metric families, freshness, RPO/RTO and SLO claims
- `slo_engine.py`: real numeric request-based availability, error budget and burn-rate calculations
- `cardinality_gate.py`: real arithmetic for static label-cardinality estimates and high-cardinality label rejection
- `dashboard_gate.py`: synthetic coverage and freshness checks for eight dashboard sections
- `fixtures/`: safe/unsafe synthetic evidence and dashboard example

End-to-end OpenTelemetry Collector, Prometheus/Grafana, cloud, Kubernetes, GitOps and DBRE recovery validation **not executed**. A passing fixture is not proof of operational telemetry or SLO attainment.
