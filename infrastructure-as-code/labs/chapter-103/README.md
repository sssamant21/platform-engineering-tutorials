# Chapter 103 — Single-writer recovery lab

Use Bash and Python 3.10+ with SQLite. From this directory run `bash run-preflight.sh`. Optional provider-free checks are `bash run-plan.sh terraform` and `bash run-plan.sh tofu`.

- The component in failover_gate.py checks typed readiness inputs. Use rehearsal.py for the complete exercise.
- Run `python3 rehearsal.py fixtures/safe.json` for the successful replay. The unsafe fixture should exit 1 with a fencing denial.
- The shared SQLite database is temporary. Every simulated client uses the same write function. Anyone able to bypass that function or edit the database directly falls outside the model.
- The fixture represents a completed incident. Its dates, identifiers, observer, votes, score and approvals are synthetic. These helpers have no production authorization role.

See the [chapter](../../chapters/103-iac-cross-region-disaster-recovery-orchestration-failover-fencing-split-brain-prevention.md) and the [live acceptance checklist](acceptance.md).
