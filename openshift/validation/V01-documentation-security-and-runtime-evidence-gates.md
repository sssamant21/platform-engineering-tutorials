# V01 — Documentation, Security and Runtime Evidence Gates

**Scope:** OpenShift administration Chapters 001–018, labs and runbooks. **Baseline:** OCP 4.22; recheck against the actual cluster minor release. **Status:** Scoped source/static, reference-topic and offline navigation QA completed; release remains **HOLD**. Native PowerShell 7.6.6 parser and synthetic mock execution on Linux passed; Windows/macOS runtime behavior remains unverified. Independent review, isolated cluster runtime, live external URL/rendering verification and approvals remain open. See the dated [progress tracker](../PROGRESS-TRACKER.md).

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
| Reference topics and source destinations | Documentation maintainer | PASS (topic/source evidence only) | V02 records 116 distinct destinations; revalidate installed versions and exact HTTP redirects/anchors on approved network |
| Local navigation/rendering | Documentation maintainer | PASS (static and local GFM-like HTML only) | Local link/fragment and preview audit; rendered deployment paths separately tested |
| Credential-isolated Bash mocks | Platform test owner | PASS (synthetic scenarios only) | Lab 015 and V05 Bash assertions and exit codes at reviewed revision; synthetic stubs never prove OCP API semantics |
| Native PowerShell parsing and mocks | Platform test owner | PASS (Linux PowerShell 7.6.6 synthetic mocks/parser; all 55 prior skips resolved) | Dated tracker records both V52 PowerShell suites, secondary Lab 015 suite, parser and full discovery: 212 PASS, zero skips/failures after fixture repair. Reverify changed snippets; Windows/macOS and real CLI behavior are outside this evidence. |
| Actual OCP 4.22 CLI/admission and isolated labs | Platform + application + security + DBRE | NOT RUN | Each of the 18 labs on authorized disposable targets, expected/actual and negative cases, cleanup verification; applicable supported topology/driver/operator release recorded; unavailable feature or unsafe rehearsal requires explicit disposition |
| Independent content and safety review | Named reviewers in V24 | PENDING (no independent PR reviews) | File/line issues and resolution; signed platform/security approval plus application/DBRE/storage/network owner review where applicable; no self-approval |
| Environment-specific production acceptance | Platform/app/security/DBRE/change authority | PENDING (no approval or production execution) | Chapter 018 decision record scoped to intended service/environment, approved SLO and evidence age, risk, tested recovery and stop conditions; distinct change approval for any actual production action |
| Actual publication configuration and preview | Repository maintainer | BLOCKED/UNVERIFIED | Inspect Pages publishing source, configuration, build/publish permission and visibility; preview exact accepted revision without deploying; check route/asset/anchor behavior, relative links, external destination availability and draft warning |
| Promotion to main and publication | Repository maintainer + designated approvers | HOLD | All required gates satisfied, actual PR head and diff reverified, approved publication method and rollback of documentation release; explicit human authorization to merge/deploy |

### Evidence handoff and revalidation

For each gate, attach a protected sanitized record with exact source SHA, base SHA where relevant, check/tool version, UTC start/end, environment classification, reviewer, expected and actual outcome, exit or decision, exception owner/expiry, and artifact reference. Location or artifact names alone are not evidence. A skipped test, missing permission or unavailable feature cannot be marked PASS. Do not put kubeconfig, access tokens, protected internal URLs, support bundles or customer data in GitHub.

Reviewers may inspect and comment on the draft now; this is not a request to mark it ready or merge. Use the risk matrix to assign work and record findings. When a finding changes commands, examples, references, scope, security or operational semantics, rerun the affected checks and the relevant regression suites, then refresh approval on the exact revision. If main changes, recheck the merge base and both tree/path comparisons before considering reconciliation; no force-push or automatic merge. A documentation-only evidence change does not execute a lab or carry forward a real-cluster approval that was never granted.

### Publication preview and approval boundary

A Pages site can publish from a configured branch or workflow; inspect the actual settings using [GitHub's publishing source documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site). There were no committed `.github/workflows/` files in the inspected draft tree and the connector rejected the read-only Pages-settings request (HTTP 400, unsupported route). This does not establish that Pages is disabled or that a branch is safe to push. No settings or workflows were changed. The repository maintainer must confirm source branch/folder, existing site/visibility and build implications; a repository-wide Pages setup could expose or alter other tracks and is outside the current OpenShift-only change scope. Use an isolated offline/staged build of the accepted revision with the intended base path before any separately approved deployment. Check the landing page, every chapter/lab/runbook link, local heading navigation, cross-track links, external references and absence of sensitive evidence; save sanitized build logs and preview URLs. If publishing later requires changes outside `openshift/`, obtain explicit scope approval first.

Publication readiness is a repository decision and production authorization is environment-specific. Neither implies the other. Preserve prominent draft/validation limitations on every chapter and the index; never describe the learning path as certified. This project's current release policy keeps PR #2 draft until the required independent review, isolated testing and approval evidence exists. Do not deploy a public site or modify any other track to bypass a blocked gate.

## Read-only preflight examples

For either Bash or PowerShell, use the manual endpoint, context and expected-principal preflight in [Lab 018](../labs/018-governance-production-acceptance-read-only-audit.md). Check exact permission and exit status individually before each read. A named resource requires `get`; a collection requires `list`. A denial or ambiguous answer is evidence, not a reason to elevate privilege. Do not print kubeconfig or credentials.

## Next validation increment

Provide the independent reviewers with the pinned draft, V24 matrix and sanitized evidence, then run native PowerShell and isolated OCP cases only in their separately authorized environments. Repository maintainer must verify actual Pages settings and preview behavior before any publication decision. Do not relax the gate because of a missing executor or an unverified external URL.
