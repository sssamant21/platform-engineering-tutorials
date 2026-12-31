# Chapter 098 — Forecast and budget governance architecture

**Source:** protected IaC, AWS CUR/Data Exports, Azure Cost Management, GCP Billing BigQuery.

**Integrity:** immutable provider raw source, owner, currency, cost basis, UTC usage date, freshness, deduplication, missing-day UNKNOWN.

**Intelligence:** rolling historical baseline, seasonality, forecasts, backtests, anomaly thresholds and finance reconciliation.

**Control:** budget policy, owner notification, alert receipt, incident escalation, human-reviewed optimization proposals.

**Safety:** no destructive cloud change; preserve DBRE backup, RPO/RTO, capacity, data correctness and SLO.

**Boundary:** synthetic offline fixtures; native billing, paging and DBRE acceptance pending.

The lab uses a frozen UTC clock, exact arithmetic and a fixed October budget. The receipt is a teaching fixture. Production requires independently authenticated delivery evidence. The separate native plans validate inputs only.
