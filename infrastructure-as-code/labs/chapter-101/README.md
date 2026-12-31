# Chapter 101 — Recovery rehearsal

Use Bash and Python 3.10+ with sqlite3. From this folder run `bash run-preflight.sh`. The exercise creates temporary local databases and removes them on exit. No credentials are needed.

- `python3 restore.py` exercises a SQLite backup, independent restore and write check.
- `python3 rehearsal.py fixtures/safe.json` expects REVIEW_READY.
- `python3 rehearsal.py fixtures/unsafe.json` expects NO_GO and exit 1.
- `bash run-plan.sh terraform` and `bash run-plan.sh tofu` check a provider-free design in separate temporary directories.

The simulation accepts UTC timestamps ending in Z or +00:00, with up to six fractional digits. Generic targets are nonnegative integer minutes capped at 5,256,000 for this lab. The integrated contract fixes the two objectives at 15 and 60 minutes. Its simulated review clock is October 19, 2026 at 13:30 UTC.

The supplied score and identities are fictional inputs. The script checks the threshold and expected names. Independent reviewers must calculate the rubric and authenticate approvals for real drills. The [chapter](../../chapters/101-iac-disaster-recovery-foundations-rpo-rto-backup-architecture-recovery-design.md) explains the calculation and [evidence checklist](acceptance.md).
