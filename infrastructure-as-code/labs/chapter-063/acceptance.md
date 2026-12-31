# Chapter 063 — Advanced Ansible Execution Acceptance

**Status: NOT ACCEPTED.** Authored tests and playbooks require execution evidence.

| Domain | Max | Evidence | Reviewer |
|---|---:|---|---|
| Execution architecture, serial/forks/strategy | 20 | Pending | Pending |
| Delegation, retries, async and handlers | 15 | Pending | Pending |
| Error handling, rescue and failure containment | 20 | Pending | Pending |
| Security, inventory and change controls | 15 | Pending | Pending |
| Automated tests and negative injection | 15 | Pending | Pending |
| SRE/DBRE game days, runbooks and recovery | 15 | Pending | Pending |

Pass >=85/100 with no critical findings. Submit real playbook logs, first/second-run changed counts, failure injection proof, test output and DBRE sign-off.

## Local evidence to retain

Record the engine version, exact inventory, both recaps, delegated read results and the event sequence for an injected failure. Run `bash run-preflight.sh` and retain the policy, recovery, async cleanup and simulated approval results. The intentionally failing play should leave the second alias untouched. A successful policy check alone earns no live operational sign-off.

Track remote transport, real load balancing, service readiness, quorum and recovery drills separately.
