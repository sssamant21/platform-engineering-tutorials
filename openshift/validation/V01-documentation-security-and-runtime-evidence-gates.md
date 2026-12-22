# V01 — Documentation, Security and Runtime Evidence Gates

**Scope:** OpenShift administration Chapters 001–018, labs and runbooks. **Baseline:** OCP 4.22; recheck against the actual cluster minor release. **Status:** Scoped source/static, reference-topic and offline navigation QA completed; educational documentation release **AUTHORIZED** by repository owner; actual merge and Pages activation must be verified separately. Native PowerShell 7.6.6 parser and synthetic mock execution on Linux passed; Windows/macOS runtime behavior remains unverified. The repository owner directed deferral of independent review and live cluster execution for educational publication only (2026-12-21), then explicitly authorized publication with the documented limitations and OpenShift-only Pages. Production approvals, real runtime evidence and access to blocked live Red Hat URLs remain open; Pages was disabled at pre-release inspection; verify activation separately. See the dated [progress tracker](../PROGRESS-TRACKER.md).

## Review procedure (non-disruptive)

1. Inventory exactly one chapter and one matching lab for each number 001–018; record any missing/duplicate names. Runbook names may be descriptive rather than numbered. Check all chapter, lab, runbook, README and tracker relative links against the actual branch tree.
2. Inspect every fenced command for shell portability, required namespace, minimum RBAC verbs, resource scope, and OCP version-specific behavior. PowerShell examples must not assume Bash environment variables, grep, sed or Unix redirection.
3. Confirm each lab names the cluster/version preflight, access prerequisites, expected healthy output, expected authorization errors, evidence fields, stop conditions and escalation. Avoid assuming cluster-admin access for a read-only exercise.
4. Search for potentially sensitive examples: kubeconfig contents, bearer tokens, credentials, Secret YAML/data, cluster identifiers, customer records and support archives. Never publish real values.
5. Classify operations: **R** read-only API observation; **W** creates/changes resources; **D** destructive, recovery or disruption. Verify W/D commands are isolated or approval-only, have named owners, maintenance impact, explicit rollback feasibility and independent signoff.
6. Validate official Red Hat documentation references for the deployed version; verify especially upgrade path support, etcd restore, SCC admission, OLM and MachineConfig changes. A plausible command is not evidence that it was executed.
7. Record real-cluster test results only after authorized execution in an isolated cluster; record source/static and mock tests separately. Include sanitized version, environment, command, timestamp, expected/actual output, negative-case result, reviewer and issue reference.

## Risk-focused sampling order

| Priority | Scope | Specific concern | Required reviewer |
| --- | --- | --- | --- |
| P0 | 014 upgrade, 015 recovery, 017 stateful HA | Unsupported rollback/restore assumptions; data consistency and quorum | Platform + DBRE |
| P0 | 010 RBAC/SCC, 018 governance | Overprivileged commands; credential disclosure; unapproved break-glass | Platform security |
| P1 | 005 Machine API, 011 OLM/MCP | Drain/rollout/InstallPlan disruption and topology applicability | Platform SRE |
| P1 | 008 CSI/PVC, 009 networking | Storage attachment and route failure diagnosis | Storage/network owner |
| P2 | 001–004, 006–007, 012–013, 016 | Evidence quality, diagnostics and command portability | Platform SRE |

## Publication-readiness decision register

This is the release-control register; [the progress tracker](../PROGRESS-TRACKER.md) holds dated execution evidence, [V02](V02-offline-link-audit-execution.md) holds link/rendering evidence, and [V24](V24-technical-review-priority-matrix.md) identifies reviewer assignments by discipline. A PASS is limited to the stated evidence scope. PARTIAL means some cases executed and others remain open; BLOCKED means a needed capability or evidence source is unavailable; NOT RUN means no attempt performed. PENDING means a decision or review has not been obtained.

| Gate | Accountability | State at 2026-12-21 review | Required evidence before release |
| --- | --- | --- | --- |
| Repository provenance and nonduplicate scope | Maintainer | PASS (remote tree and inventory only) | Exact draft head, current main and merge-base tree; all paths allowed; one canonical chapter, lab and runbook per number; repeat after any new commit or base movement |
| Editorial, command/manifest static review | Platform + security | PASS (scoped source/static only) | Actual offline suite results, reviewed limitations, no unresolved known blockers; independent command semantics still open |
| Reference topics and source destinations | Documentation maintainer | PASS (topic/source evidence only) | V02 records 116 distinct canonical destinations with topic/source evidence; 24 returned HTTP 200, 92 Red Hat destinations were blocked/timed out. Retry on approved network; do not claim direct accessibility |
| Local navigation/rendering | Documentation maintainer | PASS (static, publication-shaped local HTML and loopback routing only) | V02 records local paths/anchors and served bytes; actual browser layout and deployed route/theme remain unverified |
| Credential-isolated Bash mocks | Platform test owner | PASS (synthetic scenarios only) | Lab 015 and V05 Bash assertions and exit codes at reviewed revision; synthetic stubs never prove OCP API semantics |
| Native PowerShell parsing and mocks | Platform test owner | PASS (Linux PowerShell 7.6.6 synthetic mocks/parser; all 55 prior skips resolved) | Dated tracker records both V52 PowerShell suites, secondary Lab 015 suite, parser and full discovery: 212 PASS, zero skips/failures after fixture repair. Reverify changed snippets; Windows/macOS and real CLI behavior are outside this evidence. |
| Actual OCP 4.22 CLI/admission and isolated labs | Platform + application + security + DBRE | DEFERRED for educational release; NOT RUN (0/18) | Each of the 18 labs on authorized disposable targets, expected/actual and negative cases, cleanup verification; applicable supported topology/driver/operator release recorded; unavailable feature or unsafe rehearsal requires explicit disposition |
| Independent content and safety review | Named reviewers in V24 | DEFERRED for educational release; NOT PERFORMED | File/line issues and resolution; signed platform/security approval plus application/DBRE/storage/network owner review where applicable; no self-approval |
| Environment-specific production acceptance | Platform/app/security/DBRE/change authority | PENDING (no approval or production execution) | Chapter 018 decision record scoped to intended service/environment, approved SLO and evidence age, risk, tested recovery and stop conditions; distinct change approval for any actual production action |
| External live URL accessibility | Documentation maintainer | PARTIAL (33/165 HTTP 200, 132 Red Hat blocked/timed out; 3/3 external fragments verified); accepted for educational release | Topic/source evidence is not direct HTTP evidence; maintain disclosure and retry from an approved reachable network |
| Actual publication configuration and preview | Repository maintainer | LOCAL PREVIEW PASS; OpenShift-only Pages authorized, activation pending verification | At pre-release inspection has_pages=false; expected hosted path HTTP 404. Use dedicated generated-only branch root; never publish main/root or another track. Verify actual setting/site after activation. |
| Educational promotion to main | Repository maintainer | AUTHORIZED (educational only; actual merge to be verified) | User accepted documented direct-link limitation and deferred live labs/independent review; reverify exact PR head/main and publish GitHub Markdown plus separately scoped OpenShift-only Pages. No production approval conferred |
| Production-ready promotion or operational use | Platform/app/security/DBRE/change authority | HOLD / NOT APPROVED | All original independent review, isolated runtime, environment-specific acceptance and change gates remain mandatory |

### Evidence handoff and revalidation

For each gate, attach a protected sanitized record with exact source SHA, base SHA where relevant, check/tool version, UTC start/end, environment classification, reviewer, expected and actual outcome, exit or decision, exception owner/expiry, and artifact reference. Location or artifact names alone are not evidence. A skipped test, missing permission or unavailable feature cannot be marked PASS. Do not put kubeconfig, access tokens, protected internal URLs, support bundles or customer data in GitHub.

Reviewers may inspect and comment on the draft now; this is not a request to mark it ready or merge. Use the risk matrix to assign work and record findings. When a finding changes commands, examples, references, scope, security or operational semantics, rerun the affected checks and the relevant regression suites, then refresh approval on the exact revision. If main changes, recheck the merge base and both tree/path comparisons before considering reconciliation; no force-push or automatic merge. A documentation-only evidence change does not execute a lab or carry forward a real-cluster approval that was never granted.

### Publication preview and approval boundary

A Pages site can publish from a configured branch or workflow; see [GitHub's publishing source documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site). Pre-release repository metadata explicitly reported `has_pages=false` and public visibility; the expected OpenShift path returns HTTP 404. The connector rejects the Pages-settings endpoint (400), unauthenticated direct Pages API returns 404, and no committed `.github/workflows/` files exist at the inspected head. Do not select the main branch root as publishing source: it would encompass other repository tracks. GitHub's branch-source folder options are root or `/docs`, not `/openshift`. The owner explicitly authorized a hosted OpenShift-only site. Use the dedicated `openshift-pages` generated artifact branch, root publishing source, with `.nojekyll`, a minimal site-root index and only `openshift/` outputs. No workflows or other source tracks are changed; no automation for updating the branch. Verify the selected branch and served site before claiming activation. The publication-shaped local preview is not a deployed Pages build or browser layout test.

### Educational release decision (2026-12-21)

The repository owner explicitly requested completing validation except live cluster execution and external review and documenting those limitations. This is an approved scope deferral for a learning/reference publication, not PASS evidence or a waiver of any operational/production gate. Deferred: all 18 live labs (none executed) and independent content/security/DBRE/platform review (none performed); record owner as repository maintainer, re-open prior to any production certification or if later validation is requested. Windows/macOS native behavior remains unverified; Linux PowerShell mock/static execution only. Production approvals are not applicable to educational publication and remain mandatory for real changes. The owner subsequently explicitly authorized publishing with the documented limitations and enabling GitHub Pages for OpenShift only on 2026-12-21. This authorizes an explicit PR merge and scoped Pages activation, not auto-merge or other repository publication. Record observed main and Pages branch SHAs and verified activation separately. Preserve the learner-visible scope warning. Do not imply Red Hat certification, independent approval or production-tested runbook status.

## Read-only preflight examples

For either Bash or PowerShell, use the manual endpoint, context and expected-principal preflight in [Lab 018](../labs/018-governance-production-acceptance-read-only-audit.md). Check exact permission and exit status individually before each read. A named resource requires `get`; a collection requires `list`. A denial or ambiguous answer is evidence, not a reason to elevate privilege. Do not print kubeconfig or credentials.

## Next validation increment

Publish the authorized educational revision, verify source merge and the dedicated generated-only site branch, and check the live site after activation when the administrator session is available. Retain V24 and isolated lab requirements for production validation; stop on changed head or scope. No automatic updates, cluster operations or other-track deployment.
