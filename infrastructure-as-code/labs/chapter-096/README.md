# Chapter 096 — IaC Cost Observability, Cloud Billing Data, Tagging and FinOps Fundamentals

Requires Python 3.10+ and Bash. Run `bash run-preflight.sh`.

**111 Python tests passed locally. Run `bash run-tags.sh terraform` and `bash run-tags.sh tofu` for five local plan cases each.**

- `billing_gate.py`: synthetic exact billing scope, source digest, export freshness, provider, USD amortized basis, tags and duplicate rejection
- `allocate.py`: integer microdollar ledger, diagnostic unallocated spend and deterministic shared-cent allocation
- `anomaly.py`: completeness-aware spend classification (UNKNOWN/OK/REVIEW)
- `optimization.py`: advice-only reliability and DBRE-safe cost change classification
- `fixtures/`: safe/unsafe synthetic billing exports and staging optimization

The separate `bridge.py` example checks a synthetic billed invoice. No live AWS CUR, Azure Cost Management, GCP BigQuery billing export, IaC, Kubernetes or DBRE rightsizing validation was executed. Synthetic billing fixtures are not provider invoice evidence.
