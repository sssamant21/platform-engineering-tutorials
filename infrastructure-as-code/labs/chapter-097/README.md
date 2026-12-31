# Chapter 097 — IaC Cost Allocation, Showback, Chargeback and Shared Platform Cost Models

Requires Python 3.10+ and Bash. Run `bash run-preflight.sh`.

**118 Python tests passed locally. Run `bash run-plan.sh terraform` and `bash run-plan.sh tofu` for eight local plan cases each.**

- `ledger_gate.py`: exact synthetic billing scope, pinned source bytes, ownership, USD amortized basis, line deduplication, freshness, shared weights
- `allocate.py`: deterministic integer-cent allocation, largest-remainder rounding, explicit unallocated bucket
- `reconcile.py`: checks totals and independently recomputes recipient entries using SQLite 3.25+
- `chargeback_gate.py`: advice-only HOLD/QUARANTINE/READY_FOR_REVIEW, no financial transfer
- `fixtures/`: safe/unsafe billing ledger and change gate

The showback exercise uses simulated principals. Local approval names are fixture values. No native cloud billing export, real Kubernetes metering, database allocation, finance settlement or SRE/DBRE production acceptance executed.
