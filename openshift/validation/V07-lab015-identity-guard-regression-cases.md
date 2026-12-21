# V07 — Lab 015 identity-guard regression cases

**Scope:** [Lab 015](../labs/015-recovery-read-only-readiness-audit.md), Bash and PowerShell. This is a **test design**, not executed test evidence. No real OpenShift cluster, credentials, or kubeconfig may be used.

## Isolation and prerequisites

- Execute only in a disposable process with an empty HOME, no inherited KUBECONFIG (or a deliberately nonexistent synthetic path where the harness calls for it), and a PATH that resolves `oc` to a strict local mock. For PowerShell, explicitly shadow `oc` with a mock function in the isolated process and verify command resolution before execution.
- Mock only these commands: `whoami`, `config current-context`, `config view --minify -o jsonpath={.clusters[0].cluster.server}`, `version`, five `auth can-i` checks, and five corresponding `get` reads. Reject and log all other invocations.
- Set the approved expected server to `https://api.test.invalid:6443`, expected context and expected principal to independently supplied synthetic values; make the mock return exact matches for the positive case. Never obtain the expected value from the same mock kubeconfig.
- Capture ordered mock calls, exit status, stderr, and assertion results outside the repository; redact context and infrastructure identifiers before publishing.

## Test matrix

| Case | Injected condition | Required observation |
| --- | --- | --- |
| A | Expected server, context or principal missing | Nonzero exit/throw; zero `oc` calls |
| B | `whoami` fails or returns wrong, empty or multiple principals | Only local context/endpoint checks and identity lookup; no version/auth/resource calls |
| C | Current-context lookup fails or differs | Stop; no server/version/auth/resource calls |
| D | API-server lookup fails or returns empty | Stop; no version/auth/resource calls |
| E | API server differs from independently approved value | Stop; no version/auth/resource calls |
| F | `oc version` fails | Stop; no authorization or resource reads |
| G | All five permissions return exact `yes` with exit 0 | Exactly five expected `get` reads, in documented order |
| H | One permission returns exact `no` with exit 1 | Skip only the corresponding resource read; do not elevate |
| I | Authorization returns an error or ambiguous output | No corresponding resource read; final nonzero status, never treat as `yes` |
| J | A permitted `get` fails | Capture failed read; **do not report overall runtime PASS** |
| K | Mock receives an unrecognized or mutating command | Fail test; record violation; no real `oc` fallback |
| L | PowerShell `oc` mock returns nonzero but writes `yes` | Must not treat failed authorization as valid permission |

## Acceptance rules

A test suite PASS requires every intended case to be discovered and executed, no unexpected skips, no unmocked `oc` calls, and correct command ordering. An exit code of zero alone is insufficient. Only exact `no` with exit 1 skips a resource. Ambiguous or inconsistent output (even with exit 0) and other nonzero authorization failures mark ERROR and cause final nonzero status. Unexpected PowerShell invocation errors terminate immediately. The lab attempts each independent check; failed reads also cause final nonzero status. **Record every skipped or unknown resource as an evidence gap**; a successful shell exit is not proof of full readiness.

**Implementation contract:** Both example shells capture native authorization exit status and require exact `yes` with exit 0. Case L and its Bash counterpart are present in the mock suites. Actual per-shell status belongs in the tracker; a written case does not establish runtime PASS.

## Approval and next action

Inspect the existing mock-based regression tests, extend uncovered cases and run them in a credential-isolated checkout and record actual PASS/FAIL/SKIP. Review against the installed OCP version and Red Hat's [4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22). No snapshot, restore, privileged escalation, or production change is authorized by this document. Independent platform/security review and a separately approved recovery rehearsal remain required.
