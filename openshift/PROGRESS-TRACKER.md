# OpenShift Administration — Progress and Validation

**Status key:** Planned · Drafted (documentation exists) · Scoped source/static reviewed (chapter-level technical, safety and applicable code review; see dated evidence) · Lab verified (real isolated cluster) · Production-approved.

**Current milestone — 2026-12-21:** 18/18 chapter sets scoped source/static reviewed; all chapters cite OCP 4.22. Chapter 008 now distinguishes controller/node expansion, actual snapshot readiness and fenced node recovery; named read projections reviewed. Canonical external references: 73 distinct targets with direct/indexed/connector evidence; direct HTTP/rendered checks incomplete. Local link audit: 336 paths and 74 ordinary heading fragments, zero unresolved in static checking. Offline regression discovery: 132 PASS, 53 SKIP (52 PowerShell mock cases and one parser case), 0 FAIL. 123 shell templates and selected six YAML/one JSON examples have static checks. Independent review, actual PowerShell parsing/mock execution, isolated cluster tests, production approvals and publication remain pending. PR #2 stays draft; automation remains stopped.

| Chapter | Documentation | Real-cluster validation | Independent review | Production-approved |
| --- | --- | --- | --- | --- |
| 001 — OCP architecture and health | Scoped source/static reviewed | Not run | Pending | No |
| 002 — CLI, console and access | Scoped source/static reviewed | Not run | Pending | No |
| 003 — Control plane and nodes | Scoped source/static reviewed | Not run | Pending | No |
| 004 — Cluster Operators and CVO | Scoped source/static reviewed | Not run | Pending | No |
| 005 — Machines and node operations | Scoped source/static reviewed | Not run | Pending | No |
| 006 — Workload lifecycle | Scoped source/static reviewed | Not run | Pending | No |
| 007 — Projects and quotas | Scoped source/static reviewed | Not run | Pending | No |
| 008 — Storage | Scoped source/static reviewed | Not run | Pending | No |
| 009 — Networking and ingress | Scoped source/static reviewed | Not run | Pending | No |
| 010 — Security and RBAC | Scoped source/static reviewed | Not run | Pending | No |
| 011 — OLM and MachineConfig | Scoped source/static reviewed | Not run | Pending | No |
| 012 — Monitoring and logging | Scoped source/static reviewed | Not run | Pending | No |
| 013 — Capacity and autoscaling | Scoped source/static reviewed | Not run | Pending | No |
| 014 — Upgrade procedures | Scoped source/static reviewed | Not run | Pending | No |
| 015 — Backup and recovery | Scoped source/static reviewed | Not run | Pending | No |
| 016 — Incident response | Scoped source/static reviewed | Not run | Pending | No |
| 017 — Stateful workload operations | Scoped source/static reviewed | Not run | Pending | No |
| 018 — Governance and acceptance | Scoped source/static reviewed | Not run | Pending | No |

## Evidence policy

For each executed lab, record OCP exact version, cluster type (sanitized), time, namespace, commands, expected versus actual results, and reviewer. Store secrets nowhere in this repo. Runtime checks on a real cluster have **not** been performed as part of this initial track setup.

## Chapter 002 documentation milestone

Chapter, read-only lab and CLI/RBAC triage runbook drafted and cross-linked. Commands reviewed against the official OCP 4.22 CLI and web-console documentation. **No cluster runtime test, independent approval or production certification performed.**

## Chapter 003 documentation milestone

Chapter 003, read-only node/control-plane inventory lab and node runtime/MachineConfigPool triage runbook drafted and cross-linked. Reviewed against the official Red Hat OCP 4.22 RHCOS architecture and node overview documentation. **No cluster runtime execution, independent approval or production certification performed.**

## Chapter 004 documentation milestone

Chapter 004, read-only ClusterVersion/ClusterOperator lab and degraded-Operator triage runbook drafted. Technical condition semantics checked against Red Hat OCP 4.22 update and validation documentation. **No live cluster test, independent review, or production certification performed.**

## Chapter 005 documentation milestone

Chapter 005, read-only Machine API/Node inventory lab and MachineSet/node triage runbook drafted and linked. Includes topology applicability, Machine/Node mapping, production drain decision gates, stateful Kafka/PostgreSQL/Redis safeguards, expected errors and evidence templates. **No live cluster test, independent review or production certification performed.**

## Chapter 006 documentation milestone

Chapter 006, disposable deployment lab, and workload triage runbook drafted. The lab is explicitly non-production, requires a preapproved image digest, RBAC, restricted-SCC compatibility, resource controls and targeted cleanup. **No live cluster runtime test, independent review or production approval performed.**

## Chapter 007 documentation milestone

Chapter 007, read-only project governance lab and quota/LimitRange admission triage runbook drafted and cross-linked. Includes admission-control examples, tenant-isolation boundaries, policy-change approval and rollback caveats. **No live OCP runtime execution, independent review or production certification performed.**

## Chapter 008 documentation milestone

Chapter 008, read-only PV/PVC/StorageClass/CSI audit lab and storage incident triage runbook drafted and linked. Includes binding-versus-mount distinction, WaitForFirstConsumer, topology, multi-attach risks, stateful database safeguards, and escalation evidence. **No live OCP runtime execution, independent review or production certification performed.**

## Chapter 009 documentation milestone

Chapter 009, a read-only Service/EndpointSlice/Route audit lab, and a network/DNS/ingress triage runbook were drafted and linked. Guidance was checked against Red Hat OCP 4.22 OVN-Kubernetes, Networking Operators and networking overview documentation. Distinguishes backend readiness, external/internal DNS, Route admission, Ingress Operator and OVN network layers. **No live OCP execution, independent review or production certification performed.**

## Chapter 010 documentation milestone

Chapter 010, read-only RBAC/SCC/ServiceAccount audit and security access triage runbook drafted and linked. Reviewed command patterns and SCC visibility caveat against Red Hat OCP 4.22 authentication and authorization/RBAC documentation. **No live OCP execution, independent security review or production certification performed.**

## Chapter 011 documentation milestone

Chapter 011, read-only OLM/MCP audit lab and Operator/MachineConfig triage runbook drafted. Differentiates OLM add-ons from platform ClusterOperators, documents InstallPlan manual approval, CSV conditions, MCP rollout safeguards and stateful-service risks. **No live execution, independent review or production approval performed.**

## Chapter 012 documentation milestone

Chapter 012, read-only observability evidence lab, and monitoring/alert/log triage runbook drafted and linked. Includes OpenShift platform monitoring versus optional user-workload monitoring, logging deployment caveats, least-privilege checks, event retention limitations, sanitized evidence, and approval/rollback gates. **No live OCP execution, independent technical review or production approval performed.**

## Chapter 013 documentation milestone

Chapter 013, read-only capacity/scheduling lab and autoscaling triage runbook drafted. Covers allocatable versus requested capacity, node pressure, topology-aware scheduling, autoscaler applicability and stateful-workload change gates. **No live OCP execution, independent review or production certification performed.**

## Chapter 014 documentation milestone

Chapter 014 upgrade planning and gates, read-only preflight lab, and CVO/MCP upgrade triage runbook drafted and linked. No upgrade commands executed. OCP 4.22 is the documentation baseline; version-specific support path must be rechecked before any real change. **Live cluster testing, independent review and production approval remain pending.**

## Chapter 015 documentation milestone

Chapter 015, read-only recovery readiness lab, and etcd backup/recovery triage runbook drafted. Distinguishes etcd control-plane state from PV and database data, backup artifacts, quorum-loss escalation, RPO/RTO evidence and approval gates. **No cluster runtime execution, backup inspection, restore rehearsal, independent review or production approval performed.**

## Chapter 016 documentation milestone

Chapter 016, read-only incident triage lab and production-safety incident runbook drafted. Covers API availability, Degraded Operators, NotReady nodes, route errors, evidence hygiene, least privilege, stateful workload escalation and approval gates. **No live cluster execution, independent review or production certification performed.**

## Chapter 017 documentation milestone

Chapter 017, read-only stateful HA audit lab and incident runbook drafted and cross-linked. Covers database-native quorum versus Kubernetes readiness, CSI/PVC topology, PDB voluntary eviction limits, PostgreSQL/Kafka/MongoDB/Redis owner boundaries, fencing and irreversible-change safeguards. **No live OCP execution, independent technical review, database-native validation or production approval performed.**

## Chapter 018 documentation milestone

Chapter 018 enterprise governance and production acceptance, read-only audit lab, and change-gates runbook drafted and linked. Ownership matrix, least-privilege audit, acceptance evidence, rollback feasibility and stateful-workload approvals included. **All 18 chapters are now drafted; none is lab-verified, independently reviewed or production-approved.** Next: comprehensive Markdown/link, command, version-specific and safety review followed by authorized isolated runtime validation.

## V01 documentation and safety validation

[Validation gate plan](validation/V01-documentation-security-and-runtime-evidence-gates.md) drafted. This establishes chapter inventory, relative-link, command semantics, secrets, change-risk classification and runtime evidence requirements, prioritizing upgrades, etcd recovery, stateful HA and RBAC/SCC. **The comprehensive checks have not yet been executed; no independent review, live cluster testing or production approval is implied.** Next: perform branch-wide link inventory and resolve verified findings.

## V01 incremental link review — 2026-11-17

**Verified fix:** Chapter 015's Kubernetes fundamentals cross-track link incorrectly used `../../../kubernetes/README.md` from `openshift/chapters/`, which resolves above the repository root. Corrected to `../../kubernetes/README.md`; the target `kubernetes/README.md` was independently fetched from the active branch. The Chapter 015 link target was verified by repository path inspection, not a full Markdown link crawler. No Kubernetes files were changed.

**Scope and limits:** One confirmed relative-link defect fixed; complete branch-wide relative-link and external URL audits are **still pending**. Chapter 015 backup/recovery text was inspected for safety; this is **not** an independent OCP 4.22 command certification or a runtime restore test. All 18 chapters remain drafted only; no lab-tested or production-approved status is conferred.

**Next:** Scan every `openshift/` Markdown file for relative links and fenced commands; record file counts, broken targets and corrected links. Prioritize Chapters 014/015/017 version-specific and safety review, then authorized isolated lab evidence.

## V01 incremental RBAC semantic review — 2026-11-17

**Verified correction:** Chapter 017's Bash and PowerShell preflight previously used `oc auth can-i get pods` immediately before `oc get pods,statefulsets,pdb` (collection queries). Changed both to `oc auth can-i list pods` and documented that StatefulSets, PodDisruptionBudgets, nodes and StorageClasses also require separate `list` permissions. This corrects a least-privilege diagnostic mismatch; `get` on a named object is not equivalent to `list` on a collection. Chapter 017's changed file was committed on the existing draft PR branch.

**Review scope:** Manually inspected Chapters 014, 015 and 017 for safety wording, cross-track references and diagnostic authorization semantics. This was targeted textual review, **not** a full command certification, complete link crawl, OCP cluster test or independent review. Chapter 017 remains Drafted; no runtime or production approval status changes.

**Next:** Review labs/runbooks for the same `get` versus `list` mismatch; continue complete relative-link inventory and version-specific Red Hat 4.22 validation. Record real isolated cluster evidence only after authorized execution.

## V01 stateful HA lab RBAC follow-up — 2026-11-17

Reviewed Lab 017 against the Chapter 017 collection-query permission correction. Added explicit `list` checks for StatefulSets, PVCs, PDBs and events in Bash and PowerShell, distinguished cluster-scoped node/StorageClass permissions, and documented the `get` check for describing a named PDB. A `no` response requires skipping that read rather than elevating privileges. This is a documentation-only semantic review; commands were not executed against a cluster. Runbook 017 was inspected and already uses `list pods` for its collection preflight, but broader per-resource permission auditing remains pending. Full repository-wide audit, independent review and production approval remain pending.

## V01 stateful HA runbook authorization review — 2026-11-18

Corrected the Chapter 017 runbook's read-only collection workflow: previously it checked only `list pods` before querying pods, StatefulSets, PVCs, PDBs and events. It now requires independent `list` authorization for each namespace-scoped resource, separately checks cluster-scoped nodes and StorageClasses, and uses individually gated queries with Bash and PowerShell namespace syntax. Named-object `get` is distinguished from collection `list`; `no` means skip the query without privilege escalation. This is a **documentation-only** semantic correction, not live OCP execution or an independent security review. Full link audit, OCP 4.22 command review, isolated runtime evidence and production approval remain pending.

## V01 incident runbook least-privilege review — 2026-11-18

Reviewed Runbook 016's collection queries. Replaced the generic `oc auth can-i` instruction with resource-specific `list` checks for ClusterVersion, ClusterOperators, nodes, MCPs, pods, events, Routes, Services and EndpointSlices; added Linux/PowerShell preflight, separate named-object `get` guidance, expected failures and explicit skip/escalate behavior. Removed the combined multi-resource query so each read can be individually authorized. **Documentation-only semantic review**; no OCP cluster access, runtime execution, independent certification or production approval. Full Markdown link and command audits remain pending.

## V01 upgrade runbook RBAC review — 2026-11-18

Reviewed the Chapter 014 upgrade/CVO/MCP triage runbook and corrected a least-privilege gap: previously, cluster-wide reads of ClusterVersion, ClusterOperators, MachineConfigPools, nodes and events were shown without resource-specific authorization checks. Added Bash and PowerShell preflights, named ClusterVersion `get` versus collection `list` distinctions, an optional cluster-wide events gate, expected errors, evidence sanitization and stop-on-denial behavior. Commit `082f5c9f1907dc3f8959f938cea86bf21991784f`. Documentation-only review; no `oc` commands were run against an OCP cluster. Full Markdown link audit, exact OCP 4.22 command certification, isolated lab execution, independent review and production approval remain pending. Next: inspect Chapter 014 lab and other runbooks for authorization consistency, then conduct repository-wide link validation.

## V01 Chapter 014 upgrade lab authorization consistency — 2026-11-18

Corrected Lab 014 to gate each ClusterVersion (named `get`), ClusterOperator (`list`), MachineConfigPool (`list`) and node (`list`) read with matching least-privilege authorization. Explicitly handles `no`/`Forbidden`, avoids privilege escalation, includes PowerShell applicability and warns against sharing unredacted ClusterVersion JSON. Documentation-only review and commit `ebe959ecae73d1eb5dad31ab696e9432b01e5e28`; **no live cluster execution**. All 18 chapters remain Drafted; full link crawl, OCP 4.22 version-specific command verification, isolated lab evidence, independent review and production approval remain pending.

## V01 incident lab authorization consistency — 2026-11-18

Reviewed Lab 016 against the already-corrected incident-response runbook. Corrected an unsafe mismatch where only pods, nodes and ClusterOperators had permission preflights, while ClusterVersion, MachineConfigPools and events were also queried. The lab now checks separate collection `list` permissions for all six resources, gates each query on its own `yes`, distinguishes named-object `get` from `list`, and supplies explicit Bash and PowerShell namespace syntax, failure interpretation, evidence hygiene and change-approval boundaries. Commit evidence is in the draft PR branch. **Documentation-only validation:** no OCP cluster commands were run; no independent technical review or production approval. Remaining: full repository-wide Markdown link audit, version-specific command verification, isolated runtime tests and independent review.

## V01 Chapter 015 recovery lab authorization review — 2026-11-18

Corrected Lab 015's RBAC semantics: the previous `get clusterversion` preflight did not match its collection read, and Infrastructure/cluster was queried without a permission check. The lab now uses named-resource `get` for ClusterVersion/version and Infrastructure/cluster, `list` for ClusterOperators and nodes, individually gated reads, and explicit Bash/PowerShell workflows. Unauthorized/indeterminate checks skip reads without privilege escalation. Commit `80b5e7b29b393d02b0311cab9ba061e70a0f1a73`. **Documentation-only review:** no cluster execution, snapshot access, recovery test, independent review, or production approval. Next: inspect Chapter 015 runbook and remaining labs; complete the repository-wide link audit and OCP 4.22 command verification.

## V01 Chapter 015 recovery runbook RBAC review — 2026-11-18

Reviewed the etcd backup/recovery readiness triage runbook. Replaced unguarded collection reads with explicit, resource-specific authorization preflight: named `clusterversion/version` requires `get`, ClusterOperators and nodes require `list`. Added Bash and PowerShell examples, manual gating, expected `yes`/`no` and `Forbidden` handling, skip-without-elevation policy, and sensitive evidence handling. Commit `80a25e3f6b5b4c84df62298f21858af8c5c5a5d1`. **Documentation-level semantic review only**; no OpenShift API access, cluster execution, snapshot inspection, backup/restore test, independent technical review or production approval. Next: repository-wide Markdown link audit and version-specific OCP 4.22 command review, then isolated authorized lab validation.

## V01 validation-plan RBAC preflight correction — 2026-11-18

Corrected the V01 validation gate plan's Bash and PowerShell examples from `oc auth can-i get clusteroperators` to `oc auth can-i list clusteroperators`, matching the intended collection inventory (`oc get clusteroperators`). Named-object `get` requires a separate check. This is a documentation-level semantic correction only, not a completed repository-wide link audit, OCP 4.22 certification, runtime lab execution, independent review or production approval. Next: inventory and check all relative Markdown links across `openshift/` and record reproducible evidence.

## V01 reproducible local-link audit tooling — 2026-11-18

Added `validation/check_relative_links.py` (commit `32e30e74687c8bd0c959c744e016867a9e4e03f4`) to check relative Markdown link target existence under `openshift/` using Python standard library only. Run from repository root with `python openshift/validation/check_relative_links.py` (Windows: `py -3 openshift/validation/check_relative_links.py`). The script scans `.md` files, skips fenced code, excludes external URLs and fragments, reports missing paths and exits nonzero on failure. It is read-only and does not contact a cluster or network. **Tool authored and committed; full checkout execution and verified branch-wide findings remain pending** because no repository checkout was available in this run. Inline HTML links, reference-style Markdown links, anchors and external URL status are outside this initial checker scope. A targeted inspection of README and Chapters 014/015/017 link references was performed, not a full audit. Next: run the checker on a fresh checkout, fix actual broken links, extend coverage to reference links and verify Red Hat 4.22-sensitive commands; preserve independent review and lab-test gates.

## V01 reference-style link checker extension — 2026-11-18

Extended `validation/check_relative_links.py` to resolve explicitly defined reference-style Markdown links (`[text][id]` with preceding `[id]: path` definitions), in addition to inline links. This is an incremental static-analysis enhancement, **not** a complete Markdown parser: forward-declared references, collapsed/shortcut references, HTML links, anchors and external URL status are not yet covered. The full repository audit could not be executed in this environment because the GitHub checkout was unavailable (network DNS resolution failure); no pass/fail result is asserted. The changed file was committed on the existing draft PR branch. Next: obtain a complete checkout, run the checker, add regression fixtures, address actual broken targets and expand reference handling. No OCP runtime tests or production changes were performed.

## V01 reference-link parser repair and regression fixtures — 2026-11-18

Identified a static-analysis defect in `validation/check_relative_links.py`: the reference-definition and reference-use regular expressions contained doubled backslashes in raw strings, so actual reference links were not recognized. Corrected both expressions and added a two-pass definition collection that resolves forward-declared references while ignoring fenced definitions. Added `validation/test_check_relative_links.py` with offline cases for preceding/following definitions, missing targets and fenced definitions. Commits `6f8f5c645966a342ea860c3f90a9a207015f91fe` and `4706b99f822f9438266b360d4c7def734b1c5947`.

**Verification boundary:** GitHub accepted the commits; full checkout and Python test execution were blocked by DNS resolution to github.com in this runtime. The test file is authored but not executed, and no branch-wide link pass is claimed. The checker still does not validate HTML links, anchors, external URLs, or collapsed/shortcut references. Next: execute `python -m unittest discover -s openshift/validation -p 'test_*.py'` and `python openshift/validation/check_relative_links.py` in a complete checkout; record counts and fix confirmed defects. No OCP cluster execution, independent review or production approval.

## V01 collapsed-reference parser follow-up — 2026-11-18

Extended the read-only Markdown link validator to recognize collapsed reference links (`[label][]`) by resolving their label from the link text. Added offline regression cases for valid and missing collapsed-reference targets. This is a targeted source-level correction only: tests and the full branch-wide audit must be executed against a checkout before any pass can be claimed. External URLs, fragment anchors, shortcut references, and complete Markdown parsing remain outside current coverage. No OCP cluster execution, independent review, or production approval occurred.

## V01 reference-label normalization review — 2026-11-18

Corrected the offline Markdown link auditor to normalize case and runs of whitespace in reference labels, consistent with Markdown reference-label matching. Added one regression case covering mixed-case and multi-space labels; the suite now contains six test methods. Commits `78a29ff3f5aa09aa092d3b9155bf0cb6e99ef2ef` and `4b9d5c74806160cb0c837a3476dbe1b734d31bb8`. GitHub source retrieval verified both changes. Full checkout again failed because the runtime could not resolve github.com, so **neither the six-test suite nor the full branch link audit was executed**. No live OCP cluster testing, independent technical review or production approval. Next: execute `python -m unittest discover -s openshift/validation -p 'test_*.py'` and `python openshift/validation/check_relative_links.py` from a complete checkout; fix confirmed failures before version-specific command review.


## V01 duplicate-reference definition handling — 2026-11-18

Corrected the offline Markdown checker so the **first** definition of a normalized reference label wins; subsequent duplicate definitions no longer silently override it. Added a regression fixture with a valid first definition and broken duplicate second definition. Commits `66e323da7e1f15343e3b20483a3b856397b02f79` and `3affe28bc2b456d3869c4299c7840740bd1c2b3a`. The suite now has seven authored test cases. This is source-level validation only: neither tests nor a full repository audit have been executed in this run. No cluster testing, independent approval, or production certification.

Next: execute the seven regression tests and branch-wide link audit in a complete checkout; resolve actual failures and verify version-sensitive OCP 4.22 guidance.

## V01 inline-code false-positive correction — 2026-11-18

The local-link checker now ignores Markdown links inside single-backtick inline code spans while retaining real inline and reference links on the same line. Added one offline regression case (eight authored tests total). **Not yet executed:** the regression suite and complete branch-wide audit, because a repository checkout was unavailable due to DNS resolution. The change is a limited static-analysis improvement, not a complete Markdown parser: multi-backtick spans, HTML, anchors and external URL verification remain out of scope. No cluster commands or production operations were executed. Next: execute tests on a full checkout, fix confirmed link failures and continue OCP 4.22 review.

## V01 multi-backtick code-span link audit correction — 2026-11-18

Updated the read-only Markdown link checker to exclude matched single- and multi-backtick inline code spans while preserving navigable links elsewhere on the line. Unmatched delimiters remain visible for audit rather than silently suppressing links. Added two regression cases (ten authored tests total), covering multi-backtick spans and unmatched delimiters. Commits `5a588d395320e3f878a334119bbb9f3c9087422d` and `ddfae34dc6124e13284f1c3f0f0920078891556c`.

**Validation boundary:** GitHub accepted the changes; no full checkout-based Python test execution or branch-wide Markdown audit is claimed. This is a targeted source-level correction, not a complete CommonMark parser. HTML links, fragment anchors and external URL checks remain pending. No OpenShift cluster operations, independent review or production approval were performed.

**Next:** Run `python -m unittest discover -s openshift/validation -p 'test_*.py'` and `python openshift/validation/check_relative_links.py` from a complete checkout, record actual results, correct confirmed failures and review OCP 4.22-sensitive commands.

## V01 inline-code boundary regression — 2026-11-18

Static review found that deleting a matched backtick span without a separator could join adjacent text into a synthetic Markdown link. The checker now inserts a space where the span was removed; an eleventh offline regression case covers the boundary. Commits: `64ca518fe0e1159b1936536a6883cbf37a88602a`, `db058e4225941335e7f534a454ad1473272affac`. GitHub source updates are committed; Python tests and the complete link audit remain **unexecuted** because a complete checkout is unavailable (GitHub DNS resolution failed). No cluster access, production change, independent review or certification. Next: run the eleven regression cases and branch-wide audit from a complete checkout, record results and address real failures.


## V02 offline link-audit execution protocol — 2026-11-18

Added [V02 reproducible execution and evidence protocol](validation/V02-offline-link-audit-execution.md) with Linux/PowerShell commands, expected exit statuses, commit-SHA evidence requirements, limitations and escalation when checkout fails. A full GitHub checkout was attempted in this run but failed with `Could not resolve host: github.com`; **the 11 authored tests and full link audit have not been executed**. This is a documented QA procedure, not a passing result. Next: execute tests and the full checkout audit when network access is available; fix confirmed failures, then independently review OCP 4.22 commands and production safety.

## V01 Chapter 010 RBAC read authorization review — 2026-11-18

Corrected Chapter 010 namespace read preflights to distinguish `list` for RoleBindings, ServiceAccounts and pods from named Deployment `get`; added separate cluster-scope checks for ClusterRoleBindings and SCCs. Each read must be skipped on `no` or `Forbidden`; `who-can` may require additional authorization. Commits `afda288513e5dbf350abbae36c98c49778822e62` and `3757b947470fe0084c6d6dcc730e0aee7fde3ea2`. **Documentation-only review:** no OCP runtime test, full link audit, independent security approval or production certification. Next: execute offline regression tests and branch-wide link audit, then validate command semantics against OCP 4.22 documentation.

## V01 Chapter 010 security lab RBAC consistency — 2026-11-18

Corrected Lab 010's previously unguarded ServiceAccount and pod collection reads. The Linux/macOS and PowerShell examples now check `list` for RoleBindings, ServiceAccounts and pods, and `get` for the named Deployment (`--resource-name`). Each read is conditional on its own authorization result; denied or inconclusive checks are skipped without privilege escalation. Commit `79b0706dd437b73c1f6518bdc5077ae64477b9a0`. **Documentation-level semantic correction only:** no cluster commands executed; offline regression suite, full link audit, OCP 4.22 command verification, independent review and production approval remain pending.


## V01 Markdown fence indentation correction — 2026-11-18

Source inspection found the offline link checker treated four-space-indented backtick runs as fenced-code delimiters because its regex allowed arbitrary leading whitespace. Markdown fences permit at most three leading spaces; a four-space-indented line is indented code and must not toggle fence state. Restricted the detector to zero through three spaces and added two offline regression cases for four-space indentation and valid three-space fences. Commits `4bc6ee84760d4f3f9c8df4cc3366efa6a1b22e23` and `dbad7aadc38eb71fc2e4965706a370872632c41c`. **Source-level correction only:** the full regression suite and branch-wide link audit remain unexecuted, and no live cluster testing or production approval is claimed. Next: execute the tests and full audit on a complete checkout, then continue OCP 4.22 command/security review.

## V01 indented-code audit correction — 2026-11-18

Static review found that four-space and tab-indented code examples were still scanned for navigable links and reference definitions, potentially producing false missing-link findings or treating example definitions as real links. The read-only checker now skips these lines in both passes; two regression cases were added (13 authored tests in the currently retrieved test file). Commits `0675fd4124ba20b5100ec8201b98b768628e51e2` and `ff280ff946b3656586b5b3e146a93be6bca05c46`. **Not runtime-validated:** checkout again failed with `Could not resolve host: github.com`; the regression suite and full branch audit remain unexecuted. This limited checker does not implement complete Markdown block nesting or validate external URLs/fragments. No cluster operations or production approvals. Next: execute the suite and full audit on a complete checkout, fix confirmed failures, then continue OCP 4.22 security review.

## V01 fenced-code closing marker correction — 2026-11-18

Static review identified a false-positive risk: a line such as \`\`\`python inside an already-open fenced block is not a valid closing fence, but the audit previously closed the block and scanned subsequent code examples as links. The checker now closes a fence only when no non-whitespace text follows the delimiter; added one offline regression fixture (14 authored tests). Commits `67076ad88a71f34a4ce8e5096fb5247e518b550b` and `9c7692830c17f1ac60efb83124f0029f996a24d1`. **Tests and complete branch audit have not been executed:** this environment cannot resolve github.com for checkout. Source changes are not proof of passing validation. No cluster commands, production changes, independent review or certification. Next: run all 14 tests and full link audit from a complete checkout, then continue OCP 4.22 command review.


## V01 Chapter 010 named-resource authorization consistency — 2026-11-19

Reviewed Chapter 010 against its read-only Lab 010. The chapter's `oc auth can-i get deployments` preflight did not specify the Deployment being queried, whereas the lab correctly used `--resource-name`. Scoped the chapter's `get` authorization check to the named Deployment and clarified that this check is not a collection `list` grant. Commit `8021e7c9e604bfacad17e47b4428c158a3390aa9`. **Documentation-level semantic consistency review only**; no OpenShift cluster access or command execution, independent review or production approval. All 18 chapters remain drafted. Next: execute the offline Markdown regression suite and branch-wide link audit, then verify sensitive OCP 4.22 commands against official documentation and conduct authorized isolated lab tests.

## V01 Chapter 010 security runbook RBAC alignment — 2026-11-18

Corrected the RBAC/SCC/ServiceAccount incident runbook's earlier mismatch: it checked `get pods` but then ran unguarded collection reads of RoleBindings, ServiceAccounts and events, plus a named pod description. Added per-resource `list` preflights, named-pod `get` with `--resource-name`, explicit Bash and PowerShell workflows, cluster-scoped security-admin gates, skip-on-denial and evidence sanitization. Clarified that `use` SCC authorization is not equivalent to workload SCC admission. Commit `6618cbc23fa2b83b2a6e0ddb08dde1a8b2a86984`. **Documentation-only review:** no cluster access, executed `oc` validation, independent security approval or production certification. The 14 authored link regression tests and branch-wide link audit remain unexecuted; exact OCP 4.22 runtime behavior remains to be verified on an authorized isolated cluster.

## V01 invalid backtick-fence opening correction — 2026-11-18

Static review identified that the Markdown checker accepted an opening backtick fence whose info string itself contains a backtick (invalid under CommonMark), potentially hiding a real broken link. Both reference-definition and link-scanning passes now reject that opening marker; one regression test was authored. Commits `72036f70e347128deb2c56beac225087443fdf81` and `4edf5f0d7dd7e5ee99137856b2ba33e0733111dd`. There are now **17 authored unittest cases** across `test_check_relative_links.py` (15) and `test_fence_indentation.py` (2). **Not executed:** tests and full branch audit because direct GitHub checkout remains blocked by DNS resolution. GitHub source inspection and commits are not proof of test success. No cluster access, independent review or production approval. Next: execute the 17 tests and full audit from a complete checkout, then review version-sensitive OCP 4.22 operational guidance.


## V02 offline audit instructions reconciliation — 2026-11-19

Updated `validation/V02-offline-link-audit-execution.md` to reflect the 17 currently authored regression cases across two test modules (instead of the stale 11-case count), require checking discovery against the exact checkout SHA, and clarify that the audit scans only `openshift/` while resolving sibling Kubernetes links from a complete checkout without modifying Kubernetes content. Commit `9b8e0d0a36d4074f1443f0f6cadc04a41755089d`. **Documentation-only correction:** local Git checkout still fails with `Could not resolve host: github.com`; regression execution and full link audit remain blocked. No OCP cluster access, lab test, independent approval or production certification. Next: run the suite and full audit when checkout connectivity is restored, then address confirmed failures and continue version-specific technical review.


## V03 high-risk operational change review matrix — 2026-11-19

Added [V03 high-risk change review matrix](validation/V03-high-risk-change-review-matrix.md) covering upgrade, etcd recovery, MachineConfig, OLM, storage/stateful HA and RBAC/SCC change gates. It distinguishes permitted read-only evidence from approval-only actions, requires backup/fencing/version/topology checks and named independent signoffs, and explicitly rejects downgrade as an assumed upgrade rollback. Commit `4c10fa3cda19a25f7e5d12f2d37303b595593900`. **Drafted only:** no OCP cluster access, no command execution, no official release-specific command certification, no independent review or production approval. Next: run the 17 authored offline tests and link audit from a complete checkout; independently review high-risk runbooks against Red Hat 4.22 documentation and collect isolated lab evidence.


## V04 upgrade and etcd recovery evidence worksheet — 2026-11-19

Added [V04 upgrade and etcd recovery evidence worksheet](validation/V04-upgrade-etcd-recovery-evidence-worksheet.md), with least-privilege read-only preflights, version/upgrade-path gates, restore-rehearsal evidence, stop conditions, approval requirements and a reusable acceptance record. Commit `533d2a1da25af68ed715dc3a1b7c776244829cfb`. **Draft only:** no cluster execution, no verified restore, no Red Hat 4.22 command certification, no independent approval. A full Git checkout still fails with DNS resolution error; 17 offline tests and the full link audit remain pending. Next: run tests and audit from a complete checkout; verify OCP 4.22 release-specific recovery/upgrade guidance and collect isolated lab evidence.


## V04 named ClusterVersion read authorization correction — 2026-11-19

Corrected the V04 worksheet's `oc auth can-i get clusterversions.config.openshift.io` to check the specific `version` object using `--resource-name=version`, matching `oc get clusterversion version -o json`. Clarified that the inventory of `oc` commands is not a block to execute unconditionally: run each read only after its matching permission check succeeds. Commit `f64e82f30e9c7722cbb8b5250e8a41e92b450e68`. **Documentation-level RBAC review only**; no `oc` commands, Python tests, full link audit or isolated cluster restore were executed. Independent review and production approval remain pending. Next: execute 17 authored offline tests and branch-wide link audit from a complete checkout, then verify OCP 4.22 upgrade/recovery procedures against authoritative release-specific guidance.

## V04 executable authorization-gated diagnostic examples — 2026-11-19

Replaced the V04 worksheet's potentially misleading ungated inventory of `oc get` commands with separate Bash and Windows PowerShell examples. Each ClusterVersion (named `version`), ClusterOperator, node and MachineConfigPool read now runs only after an exact `yes` from its matching `oc auth can-i` check. Denied/inconclusive checks are skipped; failures require escalation. Removed default raw JSON collection to reduce inadvertent metadata exposure and documented context verification, output redaction and command failure boundaries. Commit `4b9f7edc69337e110912924e91d53fbdafcb603a`. **Documentation-only change:** no `oc` execution, runtime verification, independent review or production approval. The 17 authored offline tests and complete link audit remain pending. Next: execute the offline tests/audit and verify release-specific OCP 4.22 operational commands on an authorized isolated cluster.

## V04 authentication and cluster-context fail-closed review — 2026-11-19

Updated the V04 upgrade/etcd evidence worksheet to abort on failed `oc whoami`, require a verified active context against approved cluster inventory, and fail closed if `oc config current-context` fails in Bash or PowerShell. Added explicit warning that successful `can-i` authorization is not proof that the subsequent API read succeeds. Commits `2deb0eebeb14fe96861ac67b66a6c1ee05974f7f` and `9c51a8dfa052e209c06fbe51466c51ab03ea6224`. **Documentation-only safety correction**: no `oc` execution or independent review. Direct `git ls-remote` failed due to `Could not resolve host: github.com`; the 17 authored Python regression tests and complete link audit remain unexecuted. Next: run offline tests and branch-wide audit from a complete checkout, then conduct authorized OCP 4.22 version-specific command review and isolated lab validation.

## V04 enforce approved kube context — 2026-11-19

Corrected the Bash and PowerShell V04 diagnostic examples to require `EXPECTED_CONTEXT` from approved cluster inventory and fail closed on missing/mismatched active context. Previously the examples printed the context but relied on manual comparison without enforcing it. Commit `9f1ae412feac89eed707840dd488670a4316ab2d`. **Source review only:** no cluster execution, regression-suite execution, link audit or independent certification. Next: validate these scripts in an isolated authorized environment and execute the offline regression/link suite.


## V04 pin approved API endpoint — 2026-11-19

Reviewed the V04 read-only preflight and found that checking only a kubeconfig context name cannot reliably identify the intended cluster because context names are local labels. Added required `EXPECTED_SERVER` matching against the active kubeconfig API endpoint in both Bash and PowerShell, with fail-closed behavior for missing, empty or mismatched endpoints. The check does not display the endpoint or replace TLS trust and independent inventory verification. Worksheet commit `551513df9424aae1a06e812199ca838f2fdda07e`. **Source-level review only:** no OpenShift cluster access, shell execution, 17-test regression suite, complete link audit, independent approval or production certification. Next: test both preflight scripts in an isolated environment and run the full offline validation suite.


## V05 isolated identity-guard regression matrix — 2026-11-19

Added [V05 mock-oc identity-guard regression matrix](validation/V05-isolated-identity-guard-regression-matrix.md) with 12 fail-closed, authorization-gating and read-failure scenarios for both Bash and PowerShell, including an explicit no-real-cluster boundary and sanitized evidence requirements. Document commit `16d80c8ef39c8b9e1344f7970e9d3b295b184e84`. **Drafted only:** the scenarios have not been executed, and neither 17 existing Python regression tests nor the full link audit has been completed. Next: implement/run mock tests from a complete checkout and independently review V04 against Red Hat 4.22 before authorized isolated OCP checks.

## V05 offline identity-guard test implementation (2026-11-19)

Added [`tests/test_v05_bash_identity_guard.py`](tests/test_v05_bash_identity_guard.py): nine isolated Bash scenarios using a mock `oc` executable, temporary HOME/KUBECONFIG/PATH and invocation-log assertions. These cover V05 I01–I07, plus all-authorized and all-denied reads. The tests extract the Bash example directly from the V04 worksheet; they do not invoke a real cluster. **Authored only: tests have not been executed or independently reviewed.** Run from the repository root with `python -m unittest discover -s openshift/tests -p 'test_v05_bash_identity_guard.py' -v` on Linux with Bash and Python 3. PowerShell coverage, mixed RBAC, failed reads and full regression execution remain pending. Do not interpret mock passes as production approval.

## V05 Bash negative-path expansion and V04 failed-read correction — 2026-11-19

Expanded `tests/test_v05_bash_identity_guard.py` from nine to thirteen authored tests, adding failed/ambiguous authorization, mixed resource permissions and failed authorized reads. Tightened the mock `oc config view` argument match. Corrected V04 Bash and PowerShell examples to terminate with a nonzero status on failed version queries or authorized diagnostic reads rather than continuing and potentially implying a healthy result. Commits `4d9692e2376200aadc41d2807049624cd931f7fe` and `73a429c663e0bfdb724e61912050904ae1f5ff77`. **Source-level correction only: the thirteen tests have not been executed in this run**, and PowerShell mock coverage, the original 17-test suite, full link audit, isolated OCP 4.22 checks and independent review remain pending. Next: execute the test harness in a complete checkout, inspect failures, and implement PowerShell scenarios without real cluster credentials.

## V05 PowerShell isolated mock coverage — 2026-11-19

Added [`tests/test_v05_powershell_identity_guard.py`](tests/test_v05_powershell_identity_guard.py) with eight authored PowerShell 7 scenarios. The harness extracts the actual V04 PowerShell block and shadows `oc` with a session-local function; it uses a nonexistent kubeconfig and a temporary invocation log. Cases include allowed/denied reads, missing or mismatched context/server, authentication failure, version failure and failed authorized reads. Commit `3419d854751b3233f1975dce6a756dd4134f7d1d`. **Authored, not executed or independently reviewed.** Run with `python -m unittest discover -s openshift/tests -p 'test_v05_powershell_identity_guard.py' -v` on a host with `pwsh` 7; absent PowerShell results in skips, not passes. Existing Bash tests, original 17-test suite, full link audit, isolated OCP checks and production approval remain pending. Next: execute both V05 suites and resolve actual failures; expand remaining scenario coverage.

## V05 Bash fail-closed exit-status assertion hardening — 2026-11-19

Reviewed the 13-case Bash mock-`oc` harness and found that seven identity rejection scenarios asserted only that no `oc get` occurred, without asserting a nonzero process exit. A script could silently return success while skipping all reads and still satisfy those tests. Updated `tests/test_v05_bash_identity_guard.py` to require a nonzero exit for missing expected context/server, failed authentication/context/server lookup, and mismatched context/server. Commit `80be65e5135d5c9d40e170ceada2a65f8b9c44a3`. **Source-level test correction only; no test execution or cluster access.** Next: execute the Bash and PowerShell suites plus the original 17 tests on a complete checkout, record actual PASS/FAIL/SKIP evidence, and complete the link audit. All 18 chapters remain drafted; independent review and production approval pending.

## V05 PowerShell authorization error handling — 2026-11-19

Corrected the V04 PowerShell diagnostic example so a nonzero `oc auth can-i` exit stops evidence collection rather than being silently reported as a denied/skipped read. An explicit `no` still skips without escalation. Added a ninth PowerShell mock test for authorization API errors, asserting nonzero exit, only one authorization attempt, and no resource reads. Commits `68294b9918455cd2b54423092fda9c7e17159c2a` and `102d8a5a10d455e946e7a635796e2343f14e5fb6`. **Source review only; tests not executed.** Bash currently skips failed authorization checks and requires separate follow-up for parity. Offline test execution, full link audit, isolated OCP 4.22 verification and independent review remain pending. All 18 chapters remain drafted, not production-approved.

## V05 Bash authorization-error fail-closed parity — 2026-11-19

Revised V04 Bash authorization checks for all four resources: a nonzero `oc auth can-i` result now stops immediately, explicit `no` skips, and any other response fails closed. Updated the existing V05 Bash mock assertions to require nonzero exit and no reads on failed or ambiguous authorization, with only one attempted check. **Source-level change only; no regression execution, cluster testing, link audit or independent approval claimed.** Next: execute offline Bash/PowerShell and original Python suites, record actual evidence, then independently review OCP 4.22 semantics.

## V05 PowerShell ambiguous authorization fail-closed correction — 2026-11-19

Source review found that the V04 PowerShell example treated any successful `oc auth can-i` response other than `yes` as a denial, including unexpected or malformed output. Updated all four resource gates to distinguish explicit `yes` (read), explicit `no` (skip), and any other response (throw/stop). Worksheet commit `28fedd0f624da705cac7e1d692ba407b6ef54f81`. **Source-only review:** no PowerShell regression execution, real OCP cluster access, independent review or production approval. Next: add a PowerShell mock test for ambiguous authorization, run all offline suites, and complete the link audit.

## V05 PowerShell ambiguous authorization regression — 2026-11-19

Added an isolated mock `oc auth can-i` response of `maybe` and a tenth PowerShell test requiring nonzero exit, exactly one authorization attempt and zero resource reads. Commit `ff94ef5dcb057896e257d3131601ca3a3959ad6d`. **Authored, not executed:** no PowerShell runtime test, cluster access, complete Markdown link audit, independent review or production approval. Next: run Bash (13), PowerShell (10) and existing offline validation tests from a complete checkout, capture actual PASS/FAIL/SKIP evidence, and correct confirmed failures. All 18 chapters remain drafted, not certified.

## V05 Bash mock regression review — 2026-11-19

Reviewed the actual V04 diagnostic order and corrected the failed-read test: when `oc get nodes` (third resource read) fails, the script must stop after **three** reads and must not query MachineConfigPools. The prior test incorrectly expected four reads, which would reward continuing after failure. Added `FAIL_VERSION` mock handling and a fourteenth Bash test requiring a failed `oc version` to stop before any authorization or resource read. Commit `2fff24ca32965f8a4139afbdebf89632c6a4d9c6`. **Source-level review only; no test execution claimed.** Pending: execute 14 Bash, 10 PowerShell and earlier regression tests in an isolated environment; record PASS/FAIL/SKIP, audit links, perform authorized OCP 4.22 checks and independent review. All 18 chapters remain drafted, not production-approved.

## V06 isolated regression execution protocol — 2026-11-19

Added [V06 execution and evidence protocol](validation/V06-offline-regression-execution-protocol.md) for separate Bash (14 authored), PowerShell (10 authored) and earlier offline unittest suites, including dependency checks, honest SKIP/BLOCKED classification, sanitized evidence, exit-code recording and production-readiness gates. Commit `e82e05abfcf9c116533850f0f4d86700b34f9fe5`. **Documentation authored only:** tests have not been executed; no cluster access, complete link audit or independent approval is claimed. Next: execute offline tests from a clean checkout, capture evidence, fix failures, then review version-specific OCP 4.22 guidance.

## V06 protocol correctness follow-up — 2026-11-19

Corrected the offline execution protocol to **run** `check_relative_links.py` rather than only display its `--help` interface. Clarified that unsetting `KUBECONFIG` alone is unsafe because a real client can fall back to the default home-directory kubeconfig; prescribed a nonexistent kubeconfig path in a disposable environment and harness-only execution. The link auditor's own source was inspected to confirm its documented read-only entry point. **Documentation correction only:** the regression suites and link auditor were not executed in this run. Runtime validation, independent review and production approval remain pending.

## V06 offline regression evidence template — 2026-11-19

Added [V06 blank evidence record](validation/V06-offline-regression-evidence-template.md) with exact commands, per-suite PASS/FAIL/ERROR/SKIP and exit-code fields, runner identity/isolation checks, failure triage, evidence sanitization and independent approval gates. Commit `62717d3d5dd9bf43b8734bc4f5cfc451985f903d`. **Template authored only; no suites or link audit executed.** Local Git checkout remains blocked by DNS; no real cluster access or production approval. Next: run the existing offline suites on a clean checkout and populate this record with genuine results.


## V06 PowerShell mock command allowlist — 2026-11-20

Reviewed the ten-case V05 PowerShell identity-guard harness. Replaced its narrow destructive-command denylist with a strict mock invocation allowlist covering only `whoami`, context/server inspection, `version`, `auth can-i` and `get`. This makes unexpected commands fail the harness assertion even if not included in the former denylist. Commit `ecba0caeddf98f1b85340200f687e44ea932b842`. **Source-level change only:** no PowerShell suite execution, OCP cluster test or independent approval. Next: run all offline suites and the link audit in a credential-isolated checkout, recording genuine results and investigating failures.

## V06 Bash diagnostic command allowlist — 2026-11-20

Strengthened `tests/test_v05_bash_identity_guard.py` to reject any command outside the exact expected identity, context, API endpoint, version, RBAC and four resource-read invocations. This closes a gap in the previous prefix-only assertion, which could accept unintended `oc get` resources or broadened authorization queries. Commit `24f56e231bc22195cf4d474b45a4f49c43d1b9bf` on the existing draft PR branch. **Source-level verification only:** checkout and offline test execution were blocked by DNS resolution to GitHub in this runtime. The 14 Bash, 10 PowerShell and earlier regression suites, complete link audit, isolated OCP 4.22 lab tests and independent approval remain pending. No production cluster accessed.


## V06 PowerShell exact-command allowlist review — 2026-11-20

Corrected a source-level regression harness gap: the PowerShell test previously accepted arbitrary `auth can-i *` and `get *` commands despite describing a strict allowlist. It now checks exact expected identity, context, endpoint, version, four authorization checks and four read-only resource queries, matching the Bash test's command scope. This detects unexpected resource reads and broadened RBAC checks in mock execution. **Source-level review and GitHub write verification only; offline tests have not been executed, and OCP runtime validation and independent approval remain pending.**

## V06 mock-only runner preflight — 2026-11-20

Added explicit Bash/Git Bash and PowerShell 7 disposable kubeconfig isolation preflights to the [V06 execution protocol](validation/V06-offline-regression-execution-protocol.md). Clarified that isolation alone does not prove safety: the harness must intercept every `oc` call, and uncertain interception is BLOCKED rather than executed. No real `oc` preflight is allowed. **Documentation reviewed and committed, not executed.** All offline test suites, link audit, isolated OCP 4.22 runtime validation and independent approval remain pending.


## V06 PowerShell preflight coverage increment — 2026-11-20

Added two **authored, not executed** PowerShell regression cases for a missing expected API server and a failed server lookup. Both require a nonzero exit and no authorization checks or resource reads. Tightened the mock server lookup to match the exact expected `oc config view --minify -o jsonpath={.clusters[0].cluster.server}` command instead of a wildcard. PowerShell V05 suite now has **12 authored tests**; Bash suite remains at **14 authored tests**. GitHub source/commit verification is not runtime execution. **Pending:** execute the suites offline with sanitized PASS/FAIL/SKIP evidence, link audit, isolated OCP 4.22 validation, and independent review. No production approval.

## V06 PowerShell fail-closed ordering regressions — 2026-11-20

Strengthened the version-failure regression to require exactly one version query and **zero subsequent RBAC checks or resource reads**. Added an explicit four-denial scenario asserting all four authorization checks occur without any resource reads, and a failed-context-lookup scenario asserting that server lookup, RBAC checks and resource reads never occur. Commit `f5c54b17b2b04be8a97d88ae4ce295a5559f9e5a`. PowerShell suite now contains **14 authored tests** (including an intentionally overlapping denied-read assertion for ordering coverage); Bash suite remains **14 authored tests**. **Source-only change, not executed:** no runtime PASS, link-audit PASS, OCP 4.22 lab result, independent review or production approval claimed. Next: run offline suites in a credential-isolated checkout and record actual outcomes before further test expansion.


## V06 offline test result integrity gate — 2026-11-20

Reviewed the V06 execution protocol for false-positive validation reporting. Added mandatory reconciliation of `unittest` discovered test counts and skip counts with the pinned source revision; a zero-test discovery is **BLOCKED**, and an entirely skipped PowerShell suite is **SKIP**, never PASS even with exit code zero. Documented immediate shell exit-code capture for Bash and PowerShell and explicitly classified unavailable checkouts as **BLOCKED / NOT RUN**. Current authored expectations: **14 Bash and 14 PowerShell** identity-guard tests, subject to recount at execution SHA. Commit `2d6cb8c7b1db4e9cd2d34e912c5495fb6a159daa`. GitHub checkout attempted during this review but failed DNS resolution for `github.com`; no offline suites, Markdown auditor, or cluster tests were executed. No independent review or production approval. Next: obtain a complete isolated checkout, run the suites, reconcile counts and sanitized evidence, and correct actual failures.

## V06 offline evidence capture correction — 2026-11-20

Clarified that piping test output through `tee` can mask failures; added Bash and PowerShell examples that capture output outside the repository and preserve native exit codes, with explicit treatment of missing `Ran N tests` summaries and raw-log sanitization. This is documentation-level protocol hardening, **not** test execution. The 14 Bash and 14 PowerShell authored tests, other offline regression suites, full Markdown audit, isolated OCP 4.22 validation and independent technical approval remain pending.

## V06 Bash evidence formatting correction — 2026-11-20

Reviewed the executable Bash evidence-capture example and corrected a double-escaped `printf` newline that would print a literal `\n` rather than a line break. Commit `8760dea34067cad0df13d7cf510c36f475356f36`. This is a verified source-level correction, **not** evidence that regression suites ran. The 14 Bash and 14 PowerShell authored tests, other offline suites, Markdown audit, isolated OCP 4.22 runtime validation and independent review remain pending. Next: obtain a credential-isolated checkout and execute all offline checks, preserving actual exit codes and test counts.

## V06 PowerShell ordered-command assertions — 2026-11-20

Strengthened the existing 14-case PowerShell identity-guard suite: the authorized-read scenario now checks the **complete ordered 12-command trace**, not just a count of four reads; the explicit-denial scenario now checks the **ordered four RBAC queries** and absence of resource reads. This closes a false-positive gap where an unexpected or missing diagnostic step could still satisfy the previous count-only assertions. Commit `5935f5ab89ef057367717a2f97047ea835ddfce6`. **Authored and GitHub-source-verified only**; local Git checkout still cannot resolve `github.com`, so no test suites or link auditor were executed. All 18 chapters remain drafted, not lab-tested or production-approved. Next: execute offline regression suites in a credential-isolated checkout and reconcile actual counts, exits and skips.


## V07 — Recovery acceptance evidence gates (2026-11-20)

Added [V07 etcd and stateful recovery acceptance worksheet](validation/V07-etcd-and-stateful-recovery-acceptance.md) covering version/topology compatibility, snapshot/static-resource pairing, app data boundaries, restore integrity, RPO/RTO, security approvals, stop conditions and independent acceptance. **Documentation drafted only; no backup, restore, offline suite, live OCP test or independent review executed.** All 18 chapters remain drafted and not production-approved.

## V07 — Measured recovery evidence template (2026-11-20)

Extended the existing V07 worksheet with an isolated-rehearsal timestamp template, per-service RPO/RTO definitions, NOT MEASURABLE handling, and an explicit change-control boundary. Commit `c7a31345059d5af51cf3b1cf196ee4b2e480d597`. **Source authored only; no recovery exercise, runtime test, independent review, or production approval performed.** Next: execute credential-isolated offline suites, then obtain version-specific independent recovery review.

## V07 Chapter 015 recovery lab identity safety review — 2026-11-20

Corrected Lab 015's read-only preflight to fail closed before any resource authorization or reads when `oc whoami`, current-context, API server lookup, or `oc version` fails. Bash requires `EXPECTED_API_SERVER` and PowerShell requires `$ExpectedApiServer`, both sourced from a separately approved non-secret cluster record; an empty or mismatched API URL stops the lab. Do not publish the URL in shared evidence. Commit `b4ffcf06e06f29c60d0dbd977d3ff1ed89847011`. **Source-level documentation review only**; neither shell was executed against an OpenShift cluster and no test PASS, independent review or production approval is claimed. Next: run isolated mock-based preflight regression tests, check PowerShell/Bash failure handling, then complete offline suite and link audit.

## V07 Lab 015 identity guard regression design — 2026-11-20

Corrected literal escaped newline formatting in Lab 015's identity/RBAC guidance and added [isolated Lab 015 regression cases](validation/V07-lab015-identity-guard-regression-cases.md). The 12-case matrix covers identity lookup, context/server/version failure, authorization denial/ambiguity, unexpected commands, failed reads and PowerShell nonzero exit with misleading output. It flags that the current examples do not explicitly check every authorization exit status and must not be considered fully fail-closed or recovery-ready without mock-based execution. **Documentation and test-design only; no tests or OCP commands executed.** Next: implement and execute mock tests in a credential-isolated checkout, record actual evidence, and correct confirmed failures. Independent review and production approval remain pending.

## V07 Lab 015 authorization/read failure reporting — 2026-11-20

Updated [Lab 015](labs/015-recovery-read-only-readiness-audit.md) to inspect authorization command exit codes in both Bash and PowerShell, distinguish explicit denial (SKIP) from failed authorization (UNKNOWN/ERROR), and surface failed resource reads as incomplete evidence rather than successful readiness. Commit `dd3f775b520e34ad0cf977473e47221c325ca9f8`. **GitHub source change only:** neither shell nor any mock tests were executed; the PowerShell helper's output and parameter binding and Bash status propagation require isolated regression verification. A SKIP still prevents full recovery-readiness certification. No cluster tests, independent approval or production certification. Next: implement the 12-case V07 mock suite, run it offline, fix confirmed failures, then audit links and OCP 4.22-specific recovery semantics.

## V07 Lab 015 PowerShell argument binding and evidence-output correction — 2026-11-20

Reviewed the current Lab 015 Bash/PowerShell helper source. Replaced ambiguous positional PowerShell array arguments with explicit `-PermissionArgs` and `-ReadArgs`, suppressed potentially unsanitized resource output from the status helper, and made Bash authorization arguments an explicit fixed array (no `eval`). Commit `010c35366101fc16894b27b1ec3bc197de48b1b3`. **Source change verified by GitHub re-fetch; no offline mock execution, cluster lab, link audit, independent review or production approval performed.** Next: execute mock regression cases, verify PowerShell native command exit status and Bash SKIP/ERROR propagation, and capture sanitized actual results.

## V07 Lab 015 offline source-contract regression checks — 2026-11-20

Added `validation/test_lab015_readiness_contract.py` (commit `85b95e1623554f0a097b717014be8b0295728061`), seven Python standard-library `unittest` cases checking identity-preflight order, authorization failure handling, four resource/permission pairs and absence of selected mutating/credential-exposing commands in the Bash and PowerShell lab examples. Run with `python -m unittest discover -s openshift/validation -p 'test_lab015_readiness_contract.py' -v` (Windows: `py -3 -m unittest discover -s openshift/validation -p 'test_lab015_readiness_contract.py' -v`). These are **static source-contract tests only**, not executable mocked `oc` tests, complete semantic analysis or cluster validation. **No tests were executed in this GitHub-only editing session.** Next: run these seven tests in an isolated checkout, implement mocked exit-code/argument tests, run the previously authored Bash/PowerShell suites, and record actual evidence before any validation status changes.

## V07 Lab 015 output-redaction source correction — 2026-11-20

Corrected the Bash read helper to suppress successful resource output (`>/dev/null`), matching PowerShell behavior, and documented that stderr may still contain sensitive infrastructure identifiers. Added an eighth static source-contract check for Bash output suppression. **GitHub source changes only; tests were not executed.** Mocked `oc` exit-code tests, full offline suites, link audit, isolated OCP 4.22 validation and independent security approval remain pending. Do not share raw terminal transcripts or claim recovery readiness from these checks.

## V07 Lab 015 isolated Bash mock harness — 2026-11-20

Added [test_lab015_bash_mock.py](validation/test_lab015_bash_mock.py) with six Python `unittest` cases that execute the Bash lab snippet against a temporary fake `oc` on PATH. Scenarios: authorized reads, identity failure, API-server mismatch, four explicit RBAC denials, authorization command failure, and resource-read failure. Mock command traces verify that preflight failures do not reach resource reads, denials skip reads, and errors mark the audit incomplete. The harness needs Python 3 and Bash; it does not contact a cluster or require credentials. Run `python -m unittest discover -s openshift/validation -p 'test_lab015_bash_mock.py' -v` in a credential-isolated checkout. **Authored and GitHub-source-verified only; no local execution or PASS asserted.** PowerShell mock execution, the earlier regression suites, Markdown audit, isolated OCP 4.22 tests, and independent approval remain pending. Next: execute this suite and fix observed failures before extending PowerShell parity.

## V07 Lab 015 PowerShell mock harness — 2026-11-20

Added [test_lab015_powershell_mock.py](validation/test_lab015_powershell_mock.py) with six isolated PowerShell 7 mock cases: successful read-only checks, identity failure, API-server mismatch, RBAC denial, authorization failure, and resource-read failure. The harness shadows `oc` with a PowerShell function, records arguments to a temporary file, and does not require credentials or a cluster. Execute with `python -m unittest discover -s openshift/validation -p 'test_lab015_powershell_mock.py' -v`; hosts without `pwsh` skip. **Authored only; not executed or certified.** Validate on Windows PowerShell 5.1 separately, then run all offline suites and record genuine PASS/FAIL/SKIP evidence before any readiness claim.

## V07 Lab 015 version-preflight mock coverage — 2026-11-20

Extended both existing isolated Lab 015 mock suites with a `version_fail` scenario (mock exit 13), asserting a nonzero script result, exactly one version check, no subsequent authorization or resource reads, and the expected STOP diagnostic. Bash and PowerShell now each define seven mock scenarios (14 total). This verifies a test *expectation in source*, not an executed PASS: **no test execution or OCP cluster access occurred in this GitHub editing session**. Next: run the suites in a credential-isolated checkout, record individual PASS/FAIL/SKIP outcomes, investigate failures, then run the earlier offline checks and Markdown link audit. Independent review and production approval remain pending.

## V07 Lab 015 mock subprocess credential-isolation correction — 2026-11-20

Reviewed both seven-case Lab 015 mock harnesses and found that they inherited the parent process environment wholesale. That could expose `KUBECONFIG`, cloud credentials, proxy secrets or other tokens to test subprocesses even though `oc` was mocked. Changed the Bash harness to use a minimal PATH (`temporary fake oc` plus system default paths), temporary HOME/TMPDIR and no inherited credentials; changed the PowerShell harness to use an explicit environment allowlist (PATH plus temporary HOME/USERPROFILE/TMP/XDG_CONFIG_HOME and mock-only variables). The PowerShell host executable remains explicitly resolved, and both harnesses continue to target a fake `oc`. Commits `95c5bb3d292cb59b5be1f0423773f6c706f1fce6` and `c98e693b88053087b44b85e913361e1db28d2571`. **GitHub source changes only; no subprocess test execution or PASS claimed.** A local checkout was blocked by DNS resolution of github.com; independently verify Bash/PowerShell startup with the restricted environment and run all 14 mock cases before treating isolation as validated. The PowerShell PATH is inherited to permit host startup, so test execution should still occur in a controlled isolated runner with no real cluster credentials. No OCP cluster access, independent review or production approval occurred.

## V07 Lab 015 Bash mock credential-inheritance guard — 2026-11-20

Added a Bash mock regression case that plants synthetic `KUBECONFIG`, `AWS_SECRET_ACCESS_KEY`, and `OC_TRACE` variables in the parent process while running the isolated Lab 015 helper. The fake `oc` now exits 97 if kubeconfig or AWS secret variables reach it, so a future accidental environment inheritance fails the success scenario. Commits `09ee8340591c734d6ec0715bae1b9235eea9746e` and `78a16d20880fa82ebecbf3177066b834de6f0a2c`. Bash mock coverage is now eight cases; PowerShell remains seven (15 combined). **Tests authored and source-verified on GitHub, not executed; no PASS claimed.** Next: execute mock suites in a credential-isolated checkout, fix failures, add PowerShell environment leakage assertion, audit links and obtain independent review. No live OCP cluster access or production approval.

## V07 Lab 015 PowerShell mock credential-inheritance guard — 2026-11-20

Added an eighth PowerShell mock case using synthetic parent `KUBECONFIG`, `AWS_SECRET_ACCESS_KEY`, and `AZURE_CLIENT_SECRET` values. The fake `oc` throws if these variables reach its subprocess; the new case expects all four read-only resource checks to complete without leakage. PowerShell mock coverage is now eight cases, matching eight Bash cases (16 authored scenarios total). Source change committed as `d2d063768f6026f613ab15a15a28010d5671cfff`. **Not executed:** no PASS/FAIL claim, no real cluster access. Next: execute both isolated mock suites, verify restricted PowerShell startup and fail-path behavior, then perform link/security audits and independent OCP 4.22 review. Production approval remains pending.

## V07 Lab 015 Bash output and command safety regression additions — 2026-11-20

Added two Bash mock scenarios in `validation/test_lab015_bash_mock.py`: successful diagnostics must not expose the mocked identity, context or version in stdout, and every observed `oc` invocation must match a restricted read-only command allowlist. Bash coverage is now **10 authored scenarios**, PowerShell remains **8** (18 combined). Commit `355ae8fa2776420ba016f0bd0e582539072acf18`. **Not executed:** the local GitHub checkout failed DNS resolution (`Could not resolve host: github.com`), so these checks are authored/source-reviewed only, not PASS. Run the suites in a clean isolated checkout, inspect genuine failures, and record evidence before upgrading any validation status. Independent OCP 4.22 review and production approval remain pending.


## V07 Lab 015 Bash resource-output assertion repair — 2026-11-20

Corrected a false-negative in `validation/test_lab015_bash_mock.py`: the fake `oc get` previously returned an empty payload, so the existing output-suppression test could pass even if the lab printed fetched resources. The fake now emits `SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT` for successful resource reads, and the test asserts this marker is absent from both stdout and stderr. This strengthens an existing test without adding a duplicate scenario. Commit `202340f37a9d8d385130ecb26c7d6da9e9f76add`. **Status: authored, not executed** because the local GitHub checkout still fails DNS resolution; no PASS, live OCP validation or production approval claimed. Next: execute all 18 Bash/PowerShell mock scenarios in an isolated checkout, preserve sanitized results, and fix confirmed failures.

## V07 Lab 015 PowerShell resource-output regression — 2026-11-20

Updated `validation/test_lab015_powershell_mock.py` so successful fake `oc get` calls return a synthetic `SENTINEL_CLUSTER_RESOURCE_PAYLOAD_DO_NOT_EMIT` marker. Added a ninth PowerShell scenario asserting that neither stdout nor stderr contains the marker, closing the analogous false-negative already corrected in Bash. Commit `5db86b12ced9a8621fe9b500c147396dea59df11`. **19 authored mock scenarios total (10 Bash, 9 PowerShell); not executed and no PASS claimed.** Next: execute suites in a credential-isolated checkout, record sanitized results, audit links and seek independent OCP 4.22 review. No production approval.

## V07 Lab 015 offline execution protocol — 2026-11-21

Added [Lab 015 offline execution and evidence plan](validation/LAB-015-OFFLINE-EXECUTION-PLAN.md), with credential-free prerequisites, Bash/PowerShell 7 commands, genuine PASS/FAIL/ERROR/SKIP recording, security-stop conditions, and independent-approval boundaries. Commit `36bc58887ef1dccd1efb65e7c0968a950964b6c7`. **Documentation-only change; 19 mock scenarios remain authored but not executed.** Next: run both suites on an isolated runner and record actual sanitized evidence; then address failures and perform OCP 4.22 cluster validation under separate authorization.

## V07 Lab 015 PowerShell command allowlist regression — 2026-11-21

Added an offline PowerShell mock regression that compares the successful Lab 015 `oc` command trace against an exact twelve-command read-only allowlist (identity, context, API server, version, four authorization checks and four resource reads). It also explicitly rejects common state-changing command prefixes. This complements the existing Bash command-safety coverage and raises the authored Lab 015 mock count to **20** (10 Bash, 10 PowerShell). **GitHub source committed; test not executed**: no PowerShell runtime PASS/FAIL evidence or live cluster validation is asserted. Next: execute both isolated suites and record sanitized PASS/FAIL/SKIP evidence, then address any failures. Independent review and production approval remain pending.

## V07 draft PR scope and release-gate reconciliation — 2026-11-21

PR #1 was merged; the active validation branch is `docs/openshift-ch010-security-governance` in draft PR #2. Although PR #2 was originally titled for Chapter 010, it now contains subsequent Chapter 011–018 drafts and validation work. Review the **entire current PR diff**, not just Chapter 010, before considering merge. Do not interpret a green GitHub mergeability flag as technical acceptance.

**Current evidence boundary:** All 18 chapters are documentation-drafted; none is cluster-lab-verified, independently technically approved, or production-certified. The Chapter 015 Bash/PowerShell mock scenarios are *authored*, not runtime-passed. No live cluster, backup restoration, upgrade, node drain or stateful failover was performed for this milestone.

**Pre-merge checklist:** (1) enumerate changed paths and confirm they are confined to `openshift/` (except any explicitly approved minimal root README link); (2) run local Markdown relative-link and security scans with recorded command, environment and exit status; (3) execute isolated Bash and PowerShell mock harnesses, capturing per-case PASS/FAIL/SKIP and sanitized evidence; (4) verify OCP 4.22-sensitive commands and APIs against official Red Hat documentation; (5) obtain independent platform/security review of RBAC/SCC, upgrade, etcd and stateful-HA procedures. Any failed gate blocks promotion of the relevant procedure to production-approved status. Do not merge automatically.

**Next:** Execute the existing Chapter 015 mock suites in a credential-isolated checkout; attach sanitized, reproducible evidence and repair observed failures before adding further scenarios.

## V08 PR #2 changed-path inventory — 2026-11-21

GitHub PR changed-file inventory inspected against the active draft PR #2 (head: `docs/openshift-ch010-security-governance`, base: `main`). **71 changed paths** were returned; **all 71 are under `openshift/`**, with no root README, `kubernetes/`, or other repository paths changed. The changed-path list contains **17 chapter Markdown paths (002–018)** with no repeated exact path; Chapter 001 belongs to merged PR #1. This is a **GitHub metadata/source-scope check only**, not an offline checkout audit, a semantic duplicate-content review, a Markdown-link PASS, a security scan, or a runtime test. The PR remains draft and unmerged.

**Next validation gate:** execute the existing link/security checks and Lab 015 Bash/PowerShell mock suites in a clean credential-isolated checkout; record real commands, environment, exit codes and sanitized per-case evidence. A source-only inventory must not be reported as runtime validation or production certification.

## V08 — Markdown link-checker regression fixture correction (2026-11-21)

Corrected `validation/test_check_relative_links.py` so the invalid backtick-fence info-string scenario writes three actual Markdown lines instead of literal `\\n` sequences. This makes the intended regression meaningful: the invalid opener must not hide a missing link on the following line. Source inspection and GitHub commit verification completed; **the Python test suite and repository-wide link audit have not been executed in this run**. Next: run `python -m unittest discover -s openshift/validation -p 'test_*.py'` in a clean checkout, record actual results, and fix any failures before claiming V08 PASS. No OCP cluster was accessed.


## V01 link-validator regression coverage — 2026-11-21

Added two offline regression fixtures for percent-encoded local filenames with query/fragment suffixes and tilde-fenced code containing a mismatched backtick fence. These protect against false missing-link reports and accidental suppression of a broken link after a valid fence closes. Test changes committed as `65369f52edfc785f250ac774d8f8a03524f23e26`. The GitHub checkout remains unavailable in this execution environment (DNS resolution of github.com failed), so these tests were **authored but not executed**; neither the full link audit nor a runtime PASS is claimed. Next: run Python unittest discovery and the complete relative-link audit in a credential-isolated checkout, record genuine results and fix confirmed defects. OCP cluster testing and independent approval remain pending.


## V01 missing-target URL normalization regression — 2026-11-21

Added two offline regression cases for **missing** percent-encoded Markdown targets with query/fragment suffixes, covering both inline links and reference definitions. These complement the existing valid-target fixture and guard against false PASS when URL decoration obscures an absent local file. Source authored and committed as `60abf9e047e7437702a126c7d1f0aa157223713c`. **Not executed:** the local checkout still cannot resolve github.com; no Python unittest, full link audit, OCP cluster validation or production approval is claimed. Next: run Python unittest discovery and the full offline link checker in a clean credential-isolated checkout, record exit codes and sanitized output, and correct any confirmed failures.


## V01 absolute-path portability regression — 2026-11-21

Corrected `validation/check_relative_links.py` to reject absolute filesystem paths (POSIX and Windows drive paths) as nonportable local Markdown targets, even when the target exists on the executing host. Added a temporary-directory regression proving an existing absolute target must fail. This does not prohibit intentional relative links to the sibling `kubernetes/` learning path. GitHub source commits: `9fc88276fee166278fed4600188d890460d79588`, `76b1c202c82e91317d18e1ad34af9e1ca86f25ea`. **Source change only, not runtime-verified**: the checkout still fails GitHub DNS resolution; execute Python unittest discovery and the complete link audit in a clean isolated checkout before recording PASS. No OCP cluster accessed or production approval granted.

## V07 Windows-path link audit hardening — 2026-11-21

Corrected the Markdown link validator so Windows drive-letter paths (for example `C:/private/secret.md`) are not mistaken for external URL schemes and silently skipped. Added an offline regression test asserting an absolute-local-path failure. Preserved legitimate relative cross-track references such as `../kubernetes/` by removing an overrestrictive audit-root containment check during the same review. Changes are committed to the existing draft PR branch. **Validation: source changes and GitHub commits verified; Python test execution not performed because local GitHub checkout fails DNS resolution.** No OCP cluster access, independent review or production approval occurred. Next: run offline Python tests and complete the link audit with genuine evidence.

## V08 — Credential-isolated offline validation execution checklist (2026-11-21)

Added [offline execution checklist](validation/OFFLINE-EXECUTION-CHECKLIST.md) documenting clean-checkout identity, credential isolation, Python unittest execution, discovery of current Chapter 015 mock-suite entry points, real exit-code evidence, PASS/FAIL/SKIP/NOT RUN distinctions and escalation gates. This is **documentation only**. The local GitHub checkout still fails DNS resolution, so Python and Bash/PowerShell suites, repository-wide Markdown link audit, isolated OCP 4.22 runtime testing and independent approval remain **NOT RUN/PENDING**. Next: execute in a credential-isolated environment, preserve sanitized evidence and correct confirmed defects. No production changes or merges.


## V01 link containment hardening — 2026-11-21

Corrected the offline Markdown link checker to reject relative paths that resolve outside the permitted repository boundary, even when the target exists on the host. The default `openshift/` audit permits cross-track references to sibling `kubernetes/` within the repository, without modifying Kubernetes files. Added a regression fixture for an existing out-of-root file. Commits: `bcf0483`, `bcc9016`, `a888a59`. **GitHub source/commit verification only:** Python tests and full link audit have not been executed, and no cluster or production testing is claimed. Next: execute unittest discovery and complete the link audit from a credential-isolated checkout, review any failures, then run Chapter 015 offline mock suites.

## V01 repository-boundary guard syntax repair — 2026-11-21

Inspected the actual draft branch validator and found literal `\\n` sequences embedded inside the Python comment/guard block. This caused the intended `repository_root` assignment and boundary check to be swallowed by a comment, leaving `if not resolved.exists()` outside the intended guard and making path-escape protection ineffective. Replaced the literal escape sequences with actual newlines in `validation/check_relative_links.py` (commit `39720745fe2bbe4b1667f4ae653b7322f4e6ce34`). This is a source-level correction verified through GitHub content inspection; **Python compilation, regression execution, full Markdown audit, isolated cluster tests and independent review are still pending**. Next: run `python -m unittest discover -s openshift/validation -p 'test_*.py'` and `python openshift/validation/check_relative_links.py` in a complete isolated checkout; capture exit codes and sanitize evidence before marking any checks passed.

## V01 path-containment regression expansion — 2026-11-21

Added two offline Python regression cases for (1) a symlink inside the audit root that resolves to a real file outside the repository boundary and (2) a legitimate relative reference from `openshift/` to the existing sibling `kubernetes/` track. The symlink test skips on hosts without symlink creation permissions. These cases protect both security containment and allowed cross-track navigation; they do **not** alter Kubernetes content. Commit: `9cfa411aba3165b8538f6877024c6bbadd4e1558`.

**Execution status:** Test source committed; neither case has been executed. The isolated runner cannot resolve `github.com` for a complete checkout. Python compilation, regression discovery, full Markdown link audit, Chapter 015 Bash/PowerShell mock scenarios, live OCP 4.22 validation, and independent production approval remain pending. Next: run the existing offline suites in a credential-isolated full checkout and record sanitized command/exit-code evidence; fix observed failures before promotion.


## Offline link audit regression extension — 2026-11-21

Added two unexecuted Python regression scenarios for percent-encoded parent traversal (`%2e%2e/`) and encoded absolute paths (`%2F`). Both assert that local-link validation rejects nonportable or out-of-bound targets. GitHub source was committed; local Python execution, full link audit, Chapter 015 mock suites, OCP 4.22 cluster validation, and independent technical approval remain pending. Do not report PASS until actual exit codes and sanitized logs are captured.

## V01 file-URI link audit hardening — 2026-11-21

Identified a source-level bypass: the Markdown link validator treated `file:` links as external schemes, allowing host-local file URIs to escape the portable-link audit. Updated `validation/check_relative_links.py` to reject `file:` URLs explicitly, including mixed-case schemes. Added two regression fixtures: an existing local file referenced by `Path.as_uri()` and a mixed-case `FiLe:` URI. Source changes committed on the existing draft PR branch. **Not executed:** Python compilation, regression tests, repository-wide link audit, Chapter 015 mock suites and isolated OCP 4.22 runtime validation. These remain NOT RUN, not PASS. No production access or approval. Next: execute offline suites in a complete credential-isolated checkout, capture genuine exit codes, correct failures and obtain independent review.

## V01 unsafe Markdown URI scheme review — 2026-11-21

Source inspection identified that the link checker skipped executable or embedded URI schemes (`javascript:`, `data:`, `vbscript:`) as if they were ordinary external documentation links. The checker now rejects these schemes as well as `file:` URIs; existing file-URI tests were updated for the revised diagnostic and a parameterized regression case was added. Source changes committed to the existing draft PR branch. **Validation boundary:** GitHub source/commit inspection only; Python tests and the full Markdown audit were NOT RUN, and the new cases are not reported as passing. Next: execute unittest discovery and the complete audit in a credential-isolated checkout; repair any failures before review. No live cluster access, production approval or merge.

## V01 reference-style unsafe URI regression — 2026-11-21

Added an offline Python regression case for a mixed-case `javascript:` destination defined *after* its reference-style Markdown use. This checks that reference-definition resolution reaches the same unsafe-scheme rejection as inline links. Test source committed as `8277bea284876509519ec4342ed5270a86bd5890`; source was reviewed through the GitHub connector. **Not executed:** local GitHub checkout still fails DNS resolution, so no Python test PASS, complete Markdown audit PASS, Chapter 015 mock-suite PASS or OCP cluster validation is claimed. Next: execute unittest discovery and the full link audit on a credential-isolated runner, capture exit codes, fix observed failures and obtain independent technical review. All 18 chapters remain drafted only; PR #2 remains draft and unmerged.

## V02 execution-procedure accuracy review — 2026-11-21

Inspected the current draft PR #2 and the V02 offline link-audit procedure. Found a stale hard-coded expectation of **17** regression tests even though the suite has expanded; removed the fixed count and now require discovery totals, module inventory, and actual PASS/FAIL/SKIP evidence at the exact checked-out SHA. GitHub repository inspection and the documentation correction were performed; **no Python tests or branch-wide Markdown audit were executed** because the local Git checkout failed with `Could not resolve host: github.com`. No cluster was accessed. Next: obtain a complete credential-isolated checkout, execute the suites, record exit codes, and correct verified failures. All 18 chapters remain drafted, not independently reviewed or production-approved.

## V01 encoded unsafe-scheme audit correction — 2026-11-21

Source review identified that percent-encoded URI scheme prefixes (for example `%6Aavascript:` and `%66ile:`) bypassed the explicit unsafe-scheme rejection and were interpreted as local link paths. The validator now percent-decodes the scheme check before applying the existing blocklist, and a three-case regression fixture covers encoded `javascript:`, `file:` and `data:` links. Commits: `b37d628`, `c70b157`. **Verification:** GitHub source writes only; Python regression suite, complete Markdown audit, Chapter 015 mock suites, OCP 4.22 isolated lab and independent technical approval remain **NOT RUN/PENDING**. Local `git ls-remote` failed with DNS resolution error (exit 128). Next: run full tests in a complete credential-isolated checkout and record real exit codes. No production operations, Kubernetes edits, or merge.

## Chapter 014 upgrade eligibility safety review — 2026-11-21

Reviewed the existing upgrade chapter and added read-only evidence fields for CVO channel, desired update, status/history/conditions, available versus conditional updates, and generation freshness. Added explicit NO-GO criteria for degraded Operators/MCPs, unresolved conditional risks, missing stateful recovery evidence and absent approvals. Chapter commit: `6ce1ca5832302408fa047bd31d4200cb53c91dd9`. **Validation:** GitHub source review and commit only; no OCP cluster access, Python execution, isolated lab validation or independent sign-off. Next: run credential-isolated offline suites and obtain version-specific Red Hat technical review of the Chapter 014 update eligibility rules before acceptance.


## V05 isolated stateful HA acceptance protocol — 2026-11-22

Added [V05 stateful HA failure-injection acceptance](validation/V05-stateful-ha-failure-injection-acceptance.md) for Chapter 017. Defines prerequisite topology, least-privilege read-only preflights, database-native quorum/fencing and data-integrity acceptance, five test-only failure scenarios, stop conditions, measurable RPO/RTO, evidence and independent signoff. Commit `6a467a9280a9daa3920dd66953336938245cd6db`. **Protocol drafted only:** no failure injection, OCP cluster access, tests, independent review or production approval. Offline Python regressions and full link audit remain pending. Next: execute the offline suites with actual exit codes; validate V05 in an authorized isolated OCP lab after owner approval.

## V08 offline command reproducibility review — 2026-11-22

Reviewed the actual `validation/check_relative_links.py` entry point and updated `validation/OFFLINE-EXECUTION-CHECKLIST.md` with explicit Bash/PowerShell link-audit commands, real exit-code capture, audit scope and limits, and corrected Bash `printf` newline formatting. Final checklist commit: `40d079017f871caf1877c9851fa746f3a1c99c0e`. **GitHub source verification only.** An attempted local `git ls-remote` failed because `github.com` could not be resolved, so full-checkout Python tests, Markdown link audit, Chapter 015 mock tests, isolated OCP 4.22 tests and independent approval remain **NOT RUN**. Next: execute both offline suites in a credential-isolated checkout, record actual exit codes, and correct confirmed failures. No Kubernetes files, cluster resources or production systems changed.


## V08 offline credential-isolation safety correction — 2026-11-22

Updated `validation/OFFLINE-EXECUTION-CHECKLIST.md` to clarify that unsetting `KUBECONFIG` does not prevent fallback to the default home-directory kubeconfig. Offline mock execution now requires an isolated disposable account/container with an empty home, no cloud credentials or production network access, plus source inspection for real CLI/network fallthrough. If isolation cannot be established, mark mock execution **BLOCKED / NOT RUN** and limit work to static review. GitHub-hosted documentation edit only; local Git clone failed DNS resolution, and no Python, Bash, PowerShell, cluster or mock runtime validation was executed. All 18 chapters remain Drafted and unapproved.


## V08 nested URI-encoding regression review — 2026-11-22

Reviewed the Markdown link audit and identified that a single URL-decoding pass could miss double-encoded unsafe URI schemes. Updated `validation/check_relative_links.py` to decode nested percent-encoding before the unsafe-scheme policy check, and added two isolated regression fixtures for encoded JavaScript and file URIs. Source commits: `ab55e767bbaffa9060d6bf6a8dd882b55fa4e865`, `16232ae772f92c8ba9a0e1a14d82c9ab0cd0da14`. **GitHub source change only; regression suite and full link audit NOT RUN.** Remaining: execute tests in an isolated checkout, inspect results and review bounded-decoding behavior; no cluster execution or production approval.

## V08 empty-scan fail-closed review — 2026-11-22

Static source review identified that a valid but empty audit directory previously returned zero failures and therefore exit 0, potentially reporting PASS for an incomplete checkout or wrong `--root`. The link checker now records a failure when no Markdown files are found; an offline regression test covers this case. **Status: committed source change only; test execution and full Markdown audit NOT RUN.** Run the credential-isolated Python suite and link audit with real exit codes before treating this correction as validated. No cluster operations or production approval.

## V08 PR change-boundary verification gate — 2026-11-22

Updated `validation/OFFLINE-EXECUTION-CHECKLIST.md` to require a fresh `origin/main...HEAD` changed-path inventory, `git diff --check`, explicit scope enforcement (`openshift/` plus minimal root README navigation only), and fail-closed reporting if fetching the PR target fails. This is a documentation-only checklist improvement. The local checkout attempt failed with GitHub DNS resolution (git exit 128); no diff audit, Python tests, link audit, mock tests or OCP runtime checks were executed. All 18 chapters remain Drafted; independent review and production approval remain pending.

## V09 GitHub remote PR scope inspection — 2026-11-22

[Read-only remote compare evidence](validation/V09-github-pr-scope-inspection.md) records 73 changed paths, all under `openshift/`, for `main...docs/openshift-ch010-security-governance` at inspection. The branch was 337 commits ahead and one commit behind `main` (diverged); this is a **remote filename-scope PASS only**, not a local whitespace/content review or test result. Local diff/whitespace checks, Python/link/mock suites, isolated cluster validation and independent approval remain **NOT RUN**. Refresh the comparison before acceptance and reconcile branch divergence without auto-merging.

## V10 branch divergence review — 2026-11-22

Added [V10 branch divergence and safe reconciliation review](validation/V10-branch-divergence-review.md) after inspecting GitHub remote comparison of `main...docs/openshift-ch010-security-governance`: **339 ahead, 1 behind, 74 changed paths, all under `openshift/`** at inspection time. Remote changed-path scope passed, but branch divergence remains unresolved. No rebase, force-push, merge or cluster action was performed. **NOT RUN:** local whitespace/content checks, Python regressions, full Markdown audit, Chapter 015 Bash/PowerShell mocks, isolated OCP 4.22 labs and independent technical approval. Next: inspect the main-only commit and reconcile only after review; execute isolated offline suites and record real exit codes. All 18 chapters remain drafted, not production-certified.

## V11 main-only merge commit inspection — 2026-11-22

[Read-only V11 evidence](validation/V11-main-only-merge-commit-review.md) identifies the single main-only commit as the PR #1 merge commit `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. GitHub's reverse comparison reported one main-only commit with no changed files; this is consistent with already-present initial OpenShift content but **does not certify conflict-free branch reconciliation**. Before the V11 documentation commit, the PR branch was 341 ahead and 1 behind `main`. No merge, rebase, force-push, local Git execution, Python/link/mock suite, OCP cluster test or independent approval occurred. Next: verify actual trees and parentage in an isolated checkout, then run offline suites with recorded exit codes. All 18 chapters remain drafted and not production-certified.

## V12 executable PR path-scope gate — 2026-11-22

Added [`validation/check_pr_scope.py`](validation/check_pr_scope.py) and documented its use in the offline checklist. It fails closed on missing Git refs, an empty comparison and paths outside `openshift/` or root `README.md`; root README changes require manual review. **Status: source committed; script NOT EXECUTED, no PASS claimed.** The operator must freshly fetch and verify the target branch; the script cannot prove base freshness or review file contents. Python regressions, full Markdown audit, Chapter 015 mocks, isolated OCP 4.22 testing and independent approval remain pending. All 18 chapters remain drafted.

## V13 PR scope gate regression coverage — 2026-11-22

Added [`validation/test_pr_scope.py`](validation/test_pr_scope.py) with six isolated unittest cases for allowed OpenShift paths, forbidden Kubernetes and unrelated paths, root README manual-review hold, empty-diff blocking, and Git failure blocking. Git is mocked; tests are designed to run without kubeconfig, cloud credentials, network or OCP cluster access. Commit `c4855617dc42695cbd2967548767d3125953ee8c`. **Status: committed and source-verification pending; tests NOT RUN.** Run the credential-isolated unittest suite and Markdown audit with real exit codes, review failures, and retain independent technical approval gates. All 18 chapters remain drafted only.

## V14 cross-track rename safety fix — 2026-11-22

Reviewed the PR path-scope checker and identified a rename-detection bypass: Git's default rename detection can report only the destination of a move, concealing a deleted `kubernetes/` source when a file moves into `openshift/`. The checker now uses `git diff --no-renames --name-only -z` so the source deletion and destination addition are both visible. Added an offline mocked regression asserting `--no-renames` is passed and that a simulated cross-track move blocks approval (exit 1). **Code and test are committed; regression execution remains NOT RUN.** The check is limited to changed-path scope, not content security or production certification.

**Next:** Run credential-isolated Python unit tests and full Markdown link audit with recorded exit codes; verify branch reconciliation and seek independent technical review. All 18 chapters remain drafted only.


## V15 PR scope gate executable-path correction — 2026-11-22

Static GitHub source review found a critical regression in `validation/check_pr_scope.py`: literal `\\n` characters inside a comment accidentally commented out the `names = run_git(...)` assignment. The checker would therefore raise `UnboundLocalError` when evaluating `names` rather than performing the intended diff inspection; this exception was outside its fail-closed handler. Replaced the escaped sequences with actual newlines, restoring `git diff --no-renames --name-only -z` execution. Code commit: `93e8c9444adeea82cdbd2fc63011c6dc5976c4be`. **Validation:** GitHub source inspection and post-commit retrieval only. Local `git ls-remote` still fails DNS resolution; no Python regression suite, full Markdown audit, shell mock, or OCP cluster test was executed. Next: run credential-isolated tests with actual exit codes and add a direct test of the real diff path; all 18 chapters remain drafted, not production-approved.

## V16 offline PR scope gate — 2026-11-22

Added a fail-closed **clean-working-tree** prerequisite to `validation/check_pr_scope.py` using `git status --porcelain=v1 --untracked-files=all`. Previously the checker could PASS a committed PR diff while local uncommitted or untracked changes were present, potentially misleading a reviewer about the checkout under inspection. Added an isolated mocked regression case for dirty-checkout rejection; existing fake Git responses now account for the status probe. **Source committed; Python regression execution NOT RUN** because GitHub DNS resolution prevents a full local checkout. The mock tests require local execution before claiming PASS. No OCP runtime tests, independent review or production approval.

Next: restore an isolated clean checkout, run `python -m unittest discover -s openshift/validation -p 'test_pr_scope.py' -v`, capture exit code and evidence; then run remaining offline suites and inspect branch divergence.

## V17 disposable real-Git scope integration coverage — 2026-11-22

Added [`validation/test_pr_scope_git_integration.py`](validation/test_pr_scope_git_integration.py), a three-case integration suite using temporary local Git repositories rather than mocked Git calls. It checks an allowed OpenShift-only change, a real cross-track `git mv` from `kubernetes/` into `openshift/`, and rejection of an untracked file. Tests configure only a disposable local Git identity, require no cluster or network access, and do not alter the repository checkout. **Source committed; integration suite NOT EXECUTED, so no PASS claimed.** Execute from an isolated checkout with `python -m unittest discover -s openshift/validation -p 'test_pr_scope_git_integration.py' -v` and retain actual exit codes. Continue Python unit tests, Markdown link checks, Chapter 015 shell mocks, branch reconciliation, isolated OCP 4.22 testing, and independent review before approval.


## V18 real-Git scope-gate coverage — 2026-11-22

Expanded the disposable-repository integration suite from three to six cases: OpenShift-only PASS; cross-track rename BLOCK; untracked file BLOCK; root README manual-review HOLD; staged tracked edit BLOCK; and empty commit comparison BLOCK. Source was committed and fetched back from GitHub. **No tests were executed in this run; no runtime PASS or production approval is claimed.** GitHub comparison still reports the development branch behind main by one merge commit; reconciliation, actual offline execution with exit codes, Markdown audit, shell mocks, isolated OCP 4.22 tests, and independent review remain pending. Next: execute the six real-Git tests and Python regression suite in a credential-isolated checkout; record failures and only then update validation status.


## V19 real-Git regression boundary extensions — 2026-11-22

Expanded `validation/test_pr_scope_git_integration.py` from six to eight disposable-repository tests. New cases require the scope checker to reject (1) an unstaged tracked-file modification and (2) a missing Git base reference. Existing coverage still includes allowed OpenShift changes, cross-track renames, untracked files, staged edits, root README manual-review holds, and empty comparisons. Commits: `27b6ecb8d42e656e44b68396340cf1a145ec6c2a`, `0ec0a5108796b4ff7ddbf63aad47aa7db720e292`. **Validation: source committed and fetched back; tests NOT EXECUTED.** Run offline unit and real-Git integration suites with recorded exit codes; then Markdown link audit, shell mocks, branch reconciliation, isolated OCP 4.22 labs and independent review. All 18 chapters remain drafted, not production-certified.

## V20 Git path delimiter regression coverage — 2026-11-22

Added two disposable real-Git integration tests for legal filenames containing embedded newlines: one under `openshift/` must PASS and one under `kubernetes/` must BLOCK. This specifically checks that `git diff --name-only -z` parsing does not split filenames at line breaks or hide prohibited paths. Integration test definitions now total **10**. Commit: `702df2a324c906f68f0c19e0204fd562e4c5e0fa`. **Validation: GitHub source write and readback only; tests NOT EXECUTED.** The GitHub hostname remains unresolvable from the isolated container, so a complete checkout and genuine test exit codes are still unavailable. Next: run Python unit and real-Git suites, record outputs, then audit Markdown links, Chapter 015 shell mocks, reconcile branch divergence and seek independent OCP technical review. All 18 chapters remain drafted, not production-certified.


## V21 disposable Git scope smoke — 2026-11-22

Five isolated Git/Python smoke scenarios produced expected exit codes (allowed OpenShift change, prohibited cross-track rename, prohibited newline filename, README manual-review hold, and dirty working tree). The checker was manually transcribed from GitHub-fetched source because local GitHub DNS resolution failed; **this is not an authenticated repository checkout or full test-suite PASS**. One initial fixture setup error was corrected and rerun. See [V21 evidence](validation/V21-disposable-git-scope-smoke-results.md). Ten committed integration tests, Python unit tests, Markdown audits, shell mocks, cluster tests and independent review remain pending. No chapter certification or production approval is implied.

## V22 real-Git scope boundary cases — 2026-11-22

Added two disposable real-Git integration cases: executing the scope gate from a repository subdirectory must BLOCK, and comparing against a valid but unrelated Git history must BLOCK. The unrelated-history fixture explicitly clears the tracked checkout to avoid a false-positive dirty-tree rejection. Integration cases now total **12**. Commits: `ea2b733c967b72525cf462559aefc1685531ba7f`, `40a24d6dd155ca67623b9b5383d23b6495bc4610`. **Source committed, not executed**; no integration PASS claimed. Continue full credential-isolated Python suite execution with exit-code evidence, Markdown audits, Chapter 015 shell mocks, branch reconciliation, isolated OCP 4.22 labs, and independent review. All 18 chapters remain drafted, not production-certified.


## V23 remote-scope and offline acceptance gates — 2026-11-22

Added [V23 evidence and execution plan](validation/V23-offline-test-execution-and-branch-gates.md) after confirming PR #1 merged and PR #2 remains open/draft. Remote GitHub compare returned **80 changed paths, all under openshift/**, branch **372 ahead / 1 behind** main before this update. Local `git ls-remote` failed with **exit 128 (GitHub DNS resolution)**. V23 records Bash/PowerShell offline suite commands, separate exit-code requirements, branch reconciliation, and independent review gates. **No Python tests, Markdown audits, Chapter 015 mocks, OCP labs or production changes were executed.** All 18 chapters remain Drafted, not certified.

## V24 risk-prioritized independent review — 2026-11-22

Added [V24 technical review priority matrix](validation/V24-technical-review-priority-matrix.md) to focus review on existing Chapters 010, 014, 015, MachineConfig, storage/stateful HA, incident operations, and access/networking. Includes evidence statuses, explicit stop/escalation triggers, safe read-only baseline and approval gates. **This is a review plan, not executed testing or independent approval.** All 18 chapters remain drafted. Next: perform source/command audit and offline test execution with recorded evidence; reconcile the draft PR branch and obtain independent OCP 4.22 review.


## V25 — V24 authorization-gate correction (2026-11-22)

**Static review correction committed:** The V24 review matrix previously checked `get clusterversions` but then performed a collection read, and omitted an RBAC preflight for `oc get mcp`. The baseline now uses `get clusterversions.config.openshift.io/version`, `list clusteroperators.config.openshift.io`, and `list machineconfigpools.machineconfiguration.openshift.io`, each paired with its intended read. Added explicit manual gating and stop-on-`no`/error instructions. Verified the updated GitHub file via post-commit readback. **No CLI execution, OCP cluster testing, independent review or production approval performed.** Next: audit Chapter 015 and Lab 015 authorization semantics and execute the offline regression suites against a verified checkout with actual exit codes.


## V26 — Chapter 015 recovery readiness authorization parity (2026-11-22)

**Static review correction committed:** Lab 015 previously checked ClusterVersion, ClusterOperators, nodes and Infrastructure but omitted MachineConfigPools even though Chapter 015 explicitly includes `oc get mcp` in its recovery readiness baseline. Added matching `list machineconfigpools.machineconfiguration.openshift.io` preflight and collection read in both Bash and PowerShell, plus an explicit MCP evidence field. A denied/unsupported check remains an evidence gap, not a health PASS. This is a documentation/command review only: **no Bash/PowerShell mock execution, OCP cluster access, recovery testing, independent approval or production action performed**. Next: run isolated cross-platform shell mocks and complete Chapter 015 runbook permission audit; then execute full offline regressions and reconcile the draft PR branch.


## V27 — Chapter 015 recovery runbook authorization parity (2026-11-22)

**Static correction committed:** Added explicit trusted API-server identity comparison and stop-on-mismatch guidance before reads; aligned runbook preflights with Lab 015 for named ClusterVersion and Infrastructure (`get`) and ClusterOperator, node and MachineConfigPool collections (`list`) in Bash and PowerShell. Clarified that `can-i` must exit successfully and return exactly `yes`, and that failed/skipped resource reads are evidence gaps, not health PASS. **No shell mock execution, cluster access, recovery action, independent approval or production validation performed.** Next: run isolated Lab 015 Bash/PowerShell mocks and complete offline regression suites with captured exit codes; reconcile draft PR branch divergence and obtain independent technical review.


## V28 — Chapter 015 mock acceptance specification (2026-11-23)

Added [V28 Chapter 015 recovery-readiness mock acceptance matrix](validation/V28-ch015-recovery-mock-acceptance.md) with twelve synthetic positive/negative scenarios for trusted API identity, named-object versus collection RBAC, fail-closed `can-i` checks, failed reads, missing prerequisites and evidence sanitization. Explicitly prohibits live `oc` access, production writes and recovery-script execution. **Specification only: no Bash/PowerShell mocks, Python suites, OCP cluster tests or independent reviews were executed.** Next: implement and run isolated cross-platform mocks from the committed lab/runbook sources with recorded exit codes, then reconcile the draft PR branch and complete technical review.


## V29 — Chapter 015 Bash mock harness drafted (2026-11-23)

Added [`tests/test_ch015_bash_mock.py`](tests/test_ch015_bash_mock.py), a five-scenario disposable `oc` mock suite that extracts the Bash procedure from the committed Lab 015 Markdown (rather than testing a manually retyped substitute). Covers full authorized read-only flow, API identity mismatch, MCP RBAC denial, nonzero `can-i` despite `yes`, and resource-read failure. The harness confines `oc` to a temporary executable and logs synthetic invocations; it never invokes a real cluster. **Committed and source-readback verified, but test execution and actual exit-code evidence remain pending.** PowerShell parity, the remaining V28 scenarios, full Python regressions, independent review, and OCP lab validation remain pending. All 18 chapters are drafted, not production-approved.

## V30 — Lab 015 legacy mock-suite synchronization (2026-11-23)

The existing `openshift/validation/test_lab015_bash_mock.py` retained assertions for **four** authorization/resource reads after the Lab 015 procedure added the fifth MachineConfigPool check. Updated the successful, sanitized-output, denied, error and credential-isolation test expectations to **five** reads/checks where applicable. This is a **static test-maintenance correction only**; the Bash suite was not executed in this run, and no PASS is claimed. The newer `openshift/tests/test_ch015_bash_mock.py` remains separate and requires real execution. PowerShell parity, credential-isolated regression execution, Markdown auditing, and independent OCP technical review remain pending. No live cluster was contacted.


## V31 — Chapter 015 mock credential-isolation hardening (2026-11-23)

**Static test-hardening change:** The newer `openshift/tests/test_ch015_bash_mock.py` previously inherited the parent process PATH, potentially allowing external executables or environment-dependent behavior during a disposable test. Its subprocess now uses an allowlisted environment with a temporary HOME/TMPDIR, an isolated mock-first PATH, and no inherited kubeconfig or cloud credentials. Added a regression case with synthetic parent credential variables. The companion `openshift/validation/test_lab015_bash_mock.py` already used an allowlisted environment. **GitHub commit and source readback only; neither suite was executed and no runtime PASS is claimed.** Next: run both Bash suites in a verified checkout with exit-code evidence, extend PowerShell parity, execute the remaining offline regressions, reconcile branch divergence, and obtain independent review. No OCP cluster or production resources were accessed.

## V32 — Chapter 015 Bash mock coverage extension (2026-11-23)

Added two synthetic negative scenarios to `tests/test_ch015_bash_mock.py`: missing approved API-server identity must stop before authorization/resource reads; and denial of every authorization must result in five explicit SKIPs with zero resource reads. Added a Bash-availability skip guard for hosts without Bash. The suite now defines **eight** cases. **GitHub commit/readback only; these tests have not been executed**, so no runtime PASS is claimed. PowerShell parity, full regression execution, branch reconciliation and independent review remain pending. No cluster access or production action occurred.

## V33 — Chapter 015 PowerShell mock parity drafted (2026-11-23)

Added `openshift/tests/test_ch015_powershell_mock.py`, extracting the actual PowerShell block from Lab 015 and running it against a shadowed in-process `oc` function with isolated environment variables. Five synthetic cases cover authorized reads, API mismatch, missing approved API identity, universal authorization denial, and MCP read failure. The suite skips if PowerShell 7 (`pwsh`) is unavailable. **GitHub commit and source readback only: no PowerShell execution, real cluster access, independent review, or production approval occurred.** Next: run both Bash suites and this PowerShell suite in an authenticated checkout, capture exit codes, resolve any test failures, complete security/Markdown audits and reconcile the draft PR branch.

## V34 — Chapter 015 PowerShell authorization parity extension (2026-11-23)

Extended `openshift/tests/test_ch015_powershell_mock.py` from five to seven synthetic cases. Added a nonzero `oc auth can-i` exit even when stdout says `yes` (must fail closed without the MCP read), and an explicit MCP `no` response (must skip only that read). The tests still extract the committed Lab 015 PowerShell procedure and do not invoke a real `oc` executable. **GitHub source update only; no PowerShell runtime execution, cluster validation or independent approval is claimed.** Next: execute both Bash suites and the PowerShell suite in an isolated checkout, record exit codes, fix any failures, and reconcile the draft PR branch.

## V35 — Chapter 015 PowerShell credential-isolation regression (2026-11-23)

Added an eighth synthetic scenario to `tests/test_ch015_powershell_mock.py`: inject sentinel `KUBECONFIG`, `AWS_SECRET_ACCESS_KEY` and `AZURE_CLIENT_SECRET` in the parent process, then require the isolated PowerShell child to reject any inherited credential variables before running the Lab 015 procedure. This complements the existing Bash credential-isolation case. **GitHub source change only, not an executed test PASS**; PowerShell/Bash suites, full offline regressions, cluster lab validation and independent review remain pending. No production access or recovery operation performed. Next: execute all mocks with recorded exit codes in a verified checkout and reconcile branch divergence.

## V36 — Chapter 015 ambiguous PowerShell authorization regression (2026-11-23)

Added a ninth synthetic case to `tests/test_ch015_powershell_mock.py`: an authorization command that exits zero but prints `maybe` must not authorize the MachineConfigPool read. This protects the exact-`yes` requirement and avoids treating unexpected API/CLI output as approval. **GitHub source commit only; no mock execution or cluster validation was performed.** Pending: run both Bash suites and both PowerShell suites with recorded exit codes, complete full offline regression and link/security audits, reconcile the divergent draft branch, and obtain independent technical approval. All 18 chapters remain drafted only; no production action or merge performed.


## V37 — Legacy Chapter 015 PowerShell mock parity correction (2026-11-23)

Reviewed `validation/test_lab015_powershell_mock.py` against the committed Lab 015 PowerShell procedure. The older suite still asserted four authorization checks/resource reads and a 12-command allowlist, although the lab now performs five gated resource reads, including MachineConfigPools. Updated success, denial, credential-isolation, payload-suppression and read-error counts to five; added exact MCP authorization/read commands and changed the allowlist count to 14. Commit `fffeaab24b06651be0ba9737b5f13e11d65eb9ed`. **Source-level correction committed, not runtime-tested.** The older mock's broad `PATH` inheritance and scenario behavior require further isolation review. Run all Chapter 015 Bash and PowerShell suites with actual exit codes and skips, then audit remaining legacy assertions; no OCP cluster access, independent approval or production certification has occurred.

## V38 — Legacy Chapter 015 PowerShell PATH isolation (2026-11-23)

Reviewed `validation/test_lab015_powershell_mock.py` after V37. Replaced inherited parent `PATH` with a controlled search path derived from the resolved PowerShell executable directory and the Python platform default path. This reduces exposure to user-supplied executables or wrappers in parent PATH while keeping PowerShell 7 invocation explicit. The subprocess continues to receive an explicit environment without parent Kubernetes/cloud credential variables. **Source-level hardening committed only; no Bash or PowerShell suite was executed and no OCP cluster was accessed.** Next: execute all Chapter 015 mock suites with recorded exit codes on a verified checkout, inspect actual failure behavior and complete independent review and branch reconciliation.

## V39 — Legacy PowerShell fail-closed authorization coverage (2026-11-23)

Extended `validation/test_lab015_powershell_mock.py` with two synthetic authorization regressions: `oc auth can-i` printing `yes` with nonzero exit must not permit resource reads, and an ambiguous `maybe` result must not permit reads. The legacy suite now defines 12 test methods. The assertions inspect traced mock commands, not real cluster data. Source committed as `d4dfe6d704c1ca23bb3d946510602034a7a66077`. **Not executed:** no PowerShell 7 or Bash runtime evidence was collected; no live OCP cluster testing, independent technical review or production approval. Next: execute all Chapter 015 suites in an isolated checkout, capture exit codes and investigate failures; reconcile branch divergence before review. No merge or production action.

## V40 — Targeted MachineConfigPool authorization regression (2026-11-23)

Extended the legacy Chapter 015 PowerShell mock (`validation/test_lab015_powershell_mock.py`) with a targeted `mcp_denied` scenario. The new assertion requires five authorization checks, four permitted resource reads, no MachineConfigPool read, and one explicit SKIP. This distinguishes a resource-specific denial from a global denial and protects the least-privilege partial-results workflow. Source change committed as `985fd1981befe9e27539dc4105b3809251900d95`. **Validation status: source inspection only; actual PowerShell/Bash execution, exit-code evidence, live OCP testing, full regression, and independent review remain pending.** No production operations or merge performed. Next: run both Chapter 015 PowerShell suites and Bash suites in an isolated checkout and reconcile branch divergence.


## V41 — Chapter 015 Bash credential-isolation assertion strengthened (2026-11-23)

Reviewed `tests/test_ch015_bash_mock.py`: the synthetic parent-credential test previously checked successful resource reads but the fake `oc` did not inspect inherited credential variables, so the test could pass even if credential isolation regressed. The fake `oc` now exits 97 and reports an error when `KUBECONFIG`, `AWS_SECRET_ACCESS_KEY`, or `AZURE_CLIENT_SECRET` reaches its environment; the regression injects all three synthetic variables in the parent. This makes the existing test capable of detecting a real leak. Source committed as `07a978343735d1fe39f7a4b8c6238363f10b9c50`. **Static review and GitHub source readback only**; no Bash/PowerShell test execution, live OCP cluster validation, independent technical review, or production approval. Next: execute all Chapter 015 suites with exit-code evidence, resolve failures, review other mock blind spots, and reconcile PR #2 branch divergence. No merge or production action.


## V42 — Chapter 015 offline execution evidence gates — 2026-11-23

Added [the offline execution and evidence protocol](validation/V42-ch015-offline-execution-and-evidence-protocol.md), covering branch/SHA pinning, fake-`oc` isolation, Bash and PowerShell 7 inventory, eight positive/negative authorization and credential-leak scenarios, explicit exit-code recording, and failure escalation. This is an **execution plan**, not test execution. The local GitHub checkout remains blocked by DNS resolution; no Bash/PowerShell mock suite, real OCP cluster, snapshot or recovery test was executed in this run. **Next:** obtain a disposable checkout, inventory all existing Chapter 015 test harnesses, run them with captured exit codes and sanitized evidence, then review any failures and reconcile the draft branch against `main`. No production approval or independent review is implied.


## V43 — Legacy Bash mock Azure credential isolation (2026-11-23)

Reviewed `validation/test_lab015_bash_mock.py` against the V42 offline evidence protocol. The legacy fake `oc` checked inherited `KUBECONFIG` and `AWS_SECRET_ACCESS_KEY` but omitted `AZURE_CLIENT_SECRET`; its parent-credential test also omitted the Azure sentinel. Updated the mock to reject all three nonempty sensitive variables (exit 97) and injected a synthetic Azure sentinel into the existing parent-environment regression. Source change committed as `1a8689c792ee1094dbdb73d4597d436731e39554`. **Validation:** GitHub source inspection and committed update only; the test suite has not been executed, so no PASS is claimed. Chapter 015 Bash and PowerShell suites, isolated OCP lab validation, independent review, and production approval remain pending. PR #2 remains unmerged; `main`/branch divergence requires reconciliation. Next: execute all four Chapter 015 mock harnesses with recorded exit codes, investigate actual failures, then review safety and links.


## V44 — Targeted MCP denial regression assertion correction (2026-11-23)

Reviewed `tests/test_ch015_bash_mock.py` and corrected `test_m05_denied_mcp_skips_read`: the previous `assertNotIn("get machineconfigpools", calls)` checked an exact list element and could miss a MachineConfigPool read with additional CLI flags. The regression now checks command prefixes and asserts five authorization checks with exactly four other resource reads. Source commit `f568b690dce5a6a4d6d3fdcdb83452069894b44d`. **Validation: static inspection and GitHub commit only, not executed test evidence.** Pending: execute all four Chapter 015 mock suites in a verified isolated checkout, capture exit codes, resolve failures, reconcile the draft branch and obtain independent technical review. No OCP cluster access, production changes, or merge.


## V45 — Chapter 015 Bash MCP error-path assertion hardening (2026-11-23)

Reviewed `tests/test_ch015_bash_mock.py` after V44. The `test_m08_nonzero_yes_fails_closed` and `test_m10_resource_read_failure` checks still compared `get machineconfigpools` to an exact logged command, potentially missing a resource read with extra CLI arguments. Replaced both with prefix-aware assertions so the denial regression detects any MCP read and the read-error regression confirms the MCP read actually occurred. Source commit `bdba7ba1c965b25504a03fc52b45cb64e5578365`. **Validation:** GitHub source-level inspection and commit only; no Bash/PowerShell suite was executed and no OCP cluster accessed. Next: execute all four Chapter 015 mock suites in a disposable isolated checkout with recorded exit codes, investigate failures, reconcile draft PR #2 with `main`, and obtain independent technical review. No production approval or merge.


## V46 — Legacy Bash exact-command regression gate (2026-11-23)

Reviewed `validation/test_lab015_bash_mock.py` and found the command safety assertion accepted any `get ...` or `auth can-i ...` invocation, which could mask newly introduced resource reads. Replaced it with the 14 exact expected `oc` invocations from the committed Chapter 015 Bash lab, with count, set equality, and duplicate detection. Source commit `4b082ea6275d071992a36d4292aa85bde1cca450`. **Validation:** source comparison and GitHub write/readback only; actual Bash/PowerShell execution remains pending. Next: run four mock suites in an isolated checkout with exit codes, address failures, reconcile branch divergence, and obtain independent review. No live cluster access, production changes, or merge.

## V47 — Four-suite offline execution inventory (2026-11-23)

Verified the existence and documented exact repository-root unittest invocations for all four Chapter 015 mock suites (current and legacy Bash/PowerShell) in [V42 execution protocol](validation/V42-ch015-offline-execution-and-evidence-protocol.md). Added explicit zero-test and unittest-skip handling, SHA-256 evidence requirements, and mock-only environment safety gates. Protocol commit `e99f06a54d083ae99588def47a9293827fa992ed`. **Validation:** GitHub file readback and documentation update only; no actual mock execution, cluster test, independent review, or production approval. Next: execute four suites in a disposable isolated checkout, record exit codes and failures, reconcile draft PR #2 against `main`. No merge or Kubernetes path changes.

## V51 — Bash version output suppression (2026-11-23)

Static comparison of Lab 015 with `validation/test_lab015_bash_mock.py` identified a concrete mismatch: the Bash `oc version` emitted stdout, while the existing regression requires the synthetic version payload to be absent. Redirected stdout to `/dev/null`, preserving the nonzero exit guard and matching PowerShell's output suppression. Source commit `93e703ae28a284bcc8e75c3bd883505bde32f0f8`. GitHub readback verified; no runtime PASS claimed. All four mock suites, isolated cluster validation, independent review and production approval remain pending. PR #1 merged; PR #2 open draft. Next: execute existing suites and record actual results. No production access or merge.

## V52 — Legacy PowerShell mock syntax correction (2026-12-13)

Inspected PR #1 (merged), PR #2 (open draft), main and pinned draft head `cb59d6c0e5006c445de8e95dcc2cdbfb26347cf6`, including master plan and tracker. PR #2 listed 86 changed paths, all under `openshift/`. Corrected invalid Python import `from unittest.mock import patch.dict` to `from unittest.mock import patch` in `validation/test_lab015_powershell_mock.py`, preserving the existing `patch.dict` context manager and explicit child environment. Commit `ae853ba902930652952817a38774d50cf736def1`; source readback matched. Static correction only: no runtime exit codes or mock PASS results collected. Next: retrieve pinned lab and all four suites into an isolated runtime, inspect and execute with recorded exit codes and skips. Independent review, isolated OCP testing and production approvals remain pending. No production operations or merge.


## V52 — PowerShell diagnostic stream correction (2026-12-15)

Reverified PR #1 merged and PR #2 open draft at 1ee3b25c94cf3288c8506f3217a3c67ea49c551f. Static inspection of Lab 015 and the legacy PowerShell suite found that SKIP diagnostics were captured in the status array instead of reaching the operator. Changed the diagnostic to Write-Host while retaining the SKIP return value; commit `6a1daf74a96587ea07dc131f9fd65a07f875f996`. Chapter 010 SCC correction at `1ee3b25c94cf3288c8506f3217a3c67ea49c551f` also remains source-only evidence. No mock runtime exit codes collected in this run; all four suites, isolated cluster validation, independent review and production approval remain pending. No production operations or merge.


## V52 — Chapter 015 recovery eligibility review (2026-12-15)

Verified PR #1 merged and PR #2 open draft at `3fd0c11a561f366146aa6843c796f64c60282be3`; reviewed main and draft master plan/tracker. Chapter 015 now specifies identical z-stream restore eligibility, paired backup artifacts, topology-specific recovery, initial certificate rotation and off-peak backup timing, and platform/application/DBRE/security ownership. Source commit `88126263a62c45f9970021b2a52a27c4e8c40d7a`; pinned readback matched. Reference: [OCP 4.22 etcd](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/etcd/backing-up-and-restoring-etcd-data). No mock execution or exit codes collected; all four suites and independent/isolated cluster/production gates remain pending. No production operations or merge.


## V52 — First manual NEXT: OCP 4.22 authorization syntax and actual offline regression results (2026-12-16)

**Pinned baseline:** `45819999e06b59b1238b066ce998a5d3b3aceb25` (PR #1 merged; PR #2 open draft; 86 changed paths, all under openshift/). MASTER-PLAN and PROGRESS-TRACKER retrieved from main and draft. Retrieved all 85 other changed files via GitHub connector; inspected all occurrences of the unsupported named-resource flag in these files and corrected live examples and matching assertions to `resource/name`. Historical tracker entries are retained as history. Verified [Red Hat OCP 4.22 CLI documentation](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/cli_tools/openshift-cli-oc) and the [release-4.22 vendored CLI implementation](https://github.com/openshift/oc/blob/release-4.22/vendor/k8s.io/kubectl/pkg/cmd/auth/cani.go): ordinary denial returns exit 1 with stdout beginning with no, while successful authorization returns yes and exit 0. Exact no/exit 1 now skips; reason/evaluation detail with nonzero exit is incomplete, never permission. The Bash triage gate now requires successful exit plus exact yes, and PowerShell requires a single exact yes. Fixed missing Bash case-arm terminators in the V04 worksheet; added explicit child environments and credential sentinel regressions to V05. Updated the Lab 015 source contract from four to five reads (including MCP) and added denial/syntax assertions. Updated mock denial exits and added evaluation-detail tests.

**Pre-change runtime evidence:** five original source files were retrieved at the pinned SHA, local Git blob IDs matched connector SHA values. Both Bash suites passed (8 + 10, exit 0 each); PowerShell suites skipped (9 + 13, exit 0 but no executed PASS). The original source contract failed one of nine tests (exit 1: stale four-read expectation). During candidate testing V05 Bash failed five tests due to missing case-arm terminators; fixed and reran.

**Final candidate results:** Linux, Python 3.13.5 (/usr/bin/python3), GNU Bash 5.2.37, no pwsh found. Each suite invoked with `env -i PATH=/usr/bin:/bin HOME=<isolated-home> TMPDIR=<isolated-tmp> PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s <suite-directory> -p <suite-filename> -v`. Only inspected mock procedures executed; no real oc or cluster credentials, API calls or production operations. Final source content hashes below identify the precise candidate tested before commit.

| Suite | Pass | Fail | Skip | Actual exit |
| --- | ---: | ---: | ---: | ---: |
| tests/test_ch015_bash_mock.py | 9 | 0 | 0 | 0 |
| validation/test_lab015_bash_mock.py | 10 | 0 | 0 | 0 |
| tests/test_ch015_powershell_mock.py | 0 | 0 | 10 | 0 (all skipped) |
| validation/test_lab015_powershell_mock.py | 0 | 0 | 13 | 0 (all skipped) |
| validation/test_lab015_readiness_contract.py (static) | 10 | 0 | 0 | 0 |
| tests/test_v05_bash_identity_guard.py | 15 | 0 | 0 | 0 |
| tests/test_v05_powershell_identity_guard.py | 0 | 0 | 15 | 0 (all skipped) |

**Total:** 34 Bash/mock PASS, 10 static PASS, 38 PowerShell SKIP, 0 final failures. V52 Lab 015 four-suite subset: 19 PASS, 23 SKIP of 42 discovered tests. Zero exit on all-skipped suites is NOT a PASS. Lab 015 real cluster execution and recovery remain not run.

SHA-256 of tested files:

```text
c3aea66ea8a5757aaf309e62ca61a582987d3a4a1e59f79f8b6e31e0b08ce586  openshift/labs/015-recovery-read-only-readiness-audit.md
d6f6914a128fe6cbf686522f06dd4d90ee6cff74ae6b7c242d2c450d0aa5f33a  openshift/validation/V04-upgrade-etcd-recovery-evidence-worksheet.md
45af134e4e6840815c6f8e3a8c5c5717223f837f8fbf1ed7d0079c04d3e03178  openshift/tests/test_ch015_bash_mock.py
429c74f8f618d3327f71c80166a6fdb104a9066926356d12834b08b763dcacfb  openshift/tests/test_ch015_powershell_mock.py
fca2e52155f7d9411a20d9753238b52997f11e7f759109f00c4f3908fec0c773  openshift/tests/test_v05_bash_identity_guard.py
d1e738adc7df5bcd8d210715f52e1e70df58b4e1ead31b39b842a67f0b34692a  openshift/tests/test_v05_powershell_identity_guard.py
5687895e7025c2f0a65864081361215358dbb9fdfca3ae908484e54f5e734d80  openshift/validation/test_lab015_bash_mock.py
9f91b2e0c0199af29cccc590d552656eb21de5a57ccd1465894c42f11ade547f  openshift/validation/test_lab015_powershell_mock.py
ce65df9bac1a62170cf5197c80e76795240351f3af40e53c6a8cb8976974ca2a  openshift/validation/test_lab015_readiness_contract.py
````

**Targeted chapter review:** 010 RBAC/SCC named-resource authorization and runbook gate; 014 upgrade preflight and worksheet; 015 recovery readiness audit and harnesses; 016 incident named-resource check. These are partial content/code corrections, not full chapter acceptance. All 18 remain drafted pending complete content/code/link/security acceptance. Remaining: PowerShell 7 execution in an isolated runtime; other offline checks and full chapter-by-chapter acceptance including unchanged Chapter 001; independent review, isolated OCP testing and production approval are separately pending. Manual NEXT mode; no automatic merge or publication yet.


## 2026-12-16 — Manual NEXT: foundations and daily administration (001–006)

Reviewed the existing six chapter/lab/runbook sets (18 documents) at pinned PR #2 head `cb7e67fff34edf6bda63b3072819b3fdb729de60`; changed these in place. No duplicate chapters. Scope remains openshift/ only.

| Chapter | Content and code corrections | Acceptance status |
| --- | --- | --- |
| 001 Architecture and health | Named vs collection RBAC, separate metrics scope, topology/quorum, ownership, SLO and backup boundaries | Source review and static checks; live lab pending |
| 002 CLI/console/access | Correct list permissions, local kubeconfig context recovery, API authorization vs console navigation | Source review and static checks; PowerShell/live lab pending |
| 003 Control plane/RHCOS/CRI-O | Control plane OS, per-resource and namespace checks, config and recovery boundaries | Source review and static checks; live lab pending |
| 004 CVO/Operators | Named ClusterVersion and Operator authorization, minor-update safety, catastrophic recovery vs unsupported downgrade | Source review and static checks; live lab pending |
| 005 Machine API | Fixed cross-track link, topology-aware absence vs failure, nodeRef mapping, PDB limits | Source review and static checks; live lab pending |
| 006 Workload lifecycle | Replace apply with create-only, separate admission/create, preflight and UID-based ownership evidence, scoped cleanup and restricted workload settings | YAML and Bash static checks; admission/rollout/cleanup untested |

**Evidence:** Offline review on pinned candidate, no oc command executed: 18 Markdown documents scanned; 55 Bash fenced blocks checked with `bash -n` after substituting angle-bracket placeholders (zero syntax errors); two YAML blocks parsed with PyYAML; 14 structural assertions passed (API versions, names, selectors, port mapping, internal Service, non-root/seccomp/token/capability settings, digest placeholder, resources and namespace scoping); 34 relative Markdown link occurrences checked, including five distinct cross-track targets fetched at the pinned ref. Static checker exit **0**. One PowerShell block identified, not parsed/executed. These are not CLI behavior, cluster admission, or actual recovery results. The Lab 006 image/port/probe need actual approved values; UID check is not atomic, so exclusive namespace ownership remains required. Final prose-only changes clarified the catastrophic recovery exception and supplied references; code blocks remained unchanged.

**Version-specific review references:** [OCP 4.22 architecture/installation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/architecture/architecture-installation), [CLI reference](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/cli_tools/openshift-cli-oc), [Machine management](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/overview-of-machine-management), [update preparation](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster), [etcd same-z-stream restriction](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/postinstallation_configuration/post-install-cluster-tasks), [seccomp](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/security_and_compliance/seccomp-profiles). Some legacy English 4.22 documentation URLs redirect to Red Hat's consolidated index; full external link/anchor validation is still a publication gate.

**Next manual milestone:** review Chapters 007–012 and corresponding source examples/labs/runbooks; then 013–018, full navigation/link review, isolated PowerShell mock execution if available, independent review and separately approved isolated OCP tests. Prior V52 results remain 19 PASS/23 SKIP (Lab 015 subset); no new runtime evidence for V52 in this batch. Keep PR #2 draft; no merge or publication and no production operations.


## 2026-12-16 — Manual NEXT: enterprise operations (007–012)

Reviewed six existing chapter/lab/runbook sets (18 documents) against the pinned PR #2 head `38debee1f6147a4d3b30a5be812a7f0ba4dcb3cc`. Two related Chapter/Lab 006 prose-only corrections clarify restricted-v3 user namespaces. No duplicate chapters, no changes outside openshift/.

| Chapter | Corrections | Acceptance status |
| --- | --- | --- |
| 007 project governance | Distinguish namespace from multi-project quota, authorization gates, safe create-only server dry run (no persistence), capacity vs quota | Source and static review; live admission pending |
| 008 persistent storage | Reclaim/expansion/topology, optional snapshot/attachment API checks, backup vs replication/etcd, DBRE ownership and thresholds | Source and static review; isolated cluster pending |
| 009 network/ingress | Separate router backend object relationships from packet path, TLS mode/secret-safe field output, named RBAC, cross-track link fix | Source and static review; real DNS/traffic pending |
| 010 RBAC/SCC | Direct OIDC distinction, restricted-v3, corrected quoting, narrow illustrative Role/RoleBinding, exact yes+exit 0 gates | Source, static and Bash mock tests; PowerShell and actual admission pending |
| 011 OLM/MCO | Distinguish classic OLM v0 and v1 extensions, cluster-scoped catalog/extension API, namespace least privilege, rollout/failure domain/recovery boundaries | Source and static review; actual reconciliation pending |
| 012 observability | Scoped object/metrics/log authorization, discovery vs absence, SLOs and freshness, missing-series distinction | Source and static review; metrics/alerts runtime pending |

**Actual execution:** Offline only (local Python with PyYAML 6.0.3; no pwsh on PATH). Static checker exit 0: 18 Markdown documents, 33 Bash/sh fenced blocks parsed with bash -n after placeholder substitution (zero syntax errors); 3 YAML blocks (4 resource documents), 19 manifest structural assertions passed; 39 relative Markdown link occurrences resolved, five distinct non-batch targets fetched at pinned head. Two PowerShell blocks identified but not parsed or executed. Two Chapter/Lab 006 follow-through changes are prose only (no code changed). No real oc or credential access, no API admission or workload execution. YAML assertions are not Kubernetes admission/schema validation.

**Credential-isolated mock execution:** Extracted and inspected the existing Chapter 010 security runbook Bash permission gate; invoked via /bin/bash with an explicit mock-only oc first on PATH, fresh temporary HOME, nonexistent KUBECONFIG and sanitized environment. Mock checks validate matching per-resource access gates, not identity/real authorization. Each case exit 0; five PASS, zero fail: exact yes (4 reads), selective grant (2 intended reads), no/exit 1 (0 reads), yes/exit 7 (0 reads), malformed multiline response/exit 0 (0 reads). No actual cluster credentials. PowerShell counterpart remains unexecuted. Previous V52 evidence unchanged: 19 PASS/23 SKIP for Lab 015 four-suite subset.

**Version-specific sources:** [OCP 4.22 quotas](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/building_applications/quotas), [persistent storage](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage), [expansion](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/storage/expanding-persistent-volumes), [Routes](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/ingress_and_load_balancing/routes), [SCC](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/managing-pod-security-policies), [external OIDC](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/authentication_and_authorization/external-auth), [OLM v1 architecture](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/extensions/architecture), [Monitoring 4.22 user-workload metrics](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/html/configuring_user_workload_monitoring/configuring-metrics-uwm). Some 4.22 English URLs redirect to a consolidated index; full external-link/anchor verification still pending.

**Progress:** 12/18 chapter sets received scoped source/static review; this is not independent sign-off, lab completion, production certification or publication readiness. Next manual milestone: Chapters 013–018, followed by cross-track navigation/links, remaining offline suites including PowerShell when available, independent review and isolated cluster tests under separate authorization. No merge or publication; no automation restarted.

## 2026-12-21 — Manual NEXT: capacity and autoscaling (013)

Reviewed the three existing Chapter 013 documents at pinned PR #2 head `529c654a17a1db7c0a9d3ab4a8433425123bd4a7`: [chapter](chapters/013-capacity-resource-pressure-and-autoscaling.md), [lab](labs/013-capacity-pressure-read-only-audit.md), [runbook](runbooks/capacity-scheduling-autoscaling-triage.md). Corrected list versus named-get RBAC, added individual manual authorization gates for namespace policies, optional metrics and machine autoscaler reads, restricted lab to an authorized isolated cluster, and noted secondary describe requests and tenant-data exposure. Distinguished admission rejection, initial scheduling, assigned Pending pods and voluntary disruption/PDB limits. Added worked allocatable/requests and failure-domain example, HPA utilization math and conditions, Machine API applicability, global limits including control plane, pool constraints, storage/quorum and ownership/SLO-based change gates. No new chapter, no external-track edits.

**Actual offline checks:** Python subprocess invoked `/bin/bash -n` on all four fenced shell blocks after replacing angle-bracket placeholders; exit 0, 26 CLI lines, 12 manual authorization/read pairs structurally checked and manually reviewed for matching verbs/scope. Seven arithmetic comparisons for the illustrative worked examples passed, mutation-line pattern scan passed, 14 relative link occurrences resolved against seven distinct targets fetched at the pinned head. All three committed document contents were re-fetched and matched the reviewed candidate. These are syntax, arithmetic, and source/link checks only; no actual `oc`, API admission, cluster scaling, metrics, PowerShell parser, or workload/recovery execution. Manual gate instructions are not an automated enforcement mechanism. Previous V52 mock counts are unchanged; no new mock execution claimed. No cluster credentials used.

**Version-specific references checked:** [OCP 4.22 machine autoscaling](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/applying-autoscaling), [node resources](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-nodes), [pods/HPA/PDB](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/working-with-pods), [Autoscale APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/pdf/autoscale_apis/index), [validation and troubleshooting](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/pdf/validation_and_troubleshooting/index). Indexed 4.22 passages supported the corrections; some HTML links redirect to a consolidated index, so full external link/anchor check remains pending.

**Progress:** 13/18 chapter sets scoped source/static review (Chapters 001–013); all 18 drafted. Chapter 013 remains not lab verified, independently reviewed or production-approved. Next manual milestone: Chapter 014 update gates and supported recovery versus unsupported downgrade; then 015–018, final navigation/external links, pending PowerShell/mock checks, independent review and separately authorized isolated cluster testing. No merge, publication, production operations or automation restart.

## 2026-12-21 — Manual NEXT: upgrade gates and recovery (014)

Reviewed [Chapter 014](chapters/014-upgrade-planning-gates-and-post-checks.md), [Lab 014](labs/014-upgrade-read-only-preflight.md) and [upgrade triage runbook](runbooks/upgrade-cvo-mcp-triage.md) at pinned PR #2 head `532ae71f1d494b47fcc877351bfb37639b27a5c2`. Clarified supported graph/channel semantics, sequential minor edges and Control Plane Only/canary boundaries; distinguished recommended versus conditional candidates, stale generations, desired release versus newest Completed/Partial history, CVO conditions and MCP pause/count checks. Added isolated read-only preflight, named-get versus list checks, exact yes/exit-0 manual gates, scoped events/pod/PDB reads and read-only CLI/console recommendation caveats (missing alert checks). Expanded dependency and MHC handling plans, stateful quorum/storage and service-specific SLO gates, authorization and steady-state/post-check ownership. Explicitly documented unsupported OCP in-place downgrade versus supported blocker/forward recovery and exceptional last-resort version-matched etcd restore under Support guidance, separate from application/PV/database backup. No production procedure executed, no duplicate chapter or external-track edits.

**Actual offline evidence:** Python checker exit 0, five fenced Bash/sh blocks parsed with `/bin/bash -n` (30 CLI lines; placeholder substitution, all syntax checks passed); one PowerShell block (7 CLI lines) inspected for read-only command allowlist, not parsed or executed because `pwsh` was absent. One fenced synthetic ClusterVersion JSON excerpt parsed; six scenario consistency assertions passed (generation, completed history, target, candidate uniqueness and conditional risk); not API schema/admission or actual release graph validation. All fenced CLI lines matched a read-only allowlist, not a runtime authorization test. 19 relative link occurrences resolved against 11 distinct targets fetched at the pinned revision. Final versions of all three committed documents re-fetched and matched the candidate. No `oc`, real cluster, upgrade, backup or restore run; no credentials accessed; V52 mock results unchanged. Manual RBAC gate instructions are not automated enforcement.

**Version-specific references checked:** [OCP 4.22 understanding updates](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/understanding-openshift-updates-1), [preparing to update](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster), [performing updates](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/performing-a-cluster-update), [ClusterVersion API](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/config_apis/clusterversion-config-openshift-io-v1), [MCP status](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/observability/machine_configuration/machine-config-creating-custom-mcp), [disconnected updates](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/pdf/disconnected_environments/updating-a-cluster-in-a-disconnected-environment), [control-plane backup/restore](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore). Version-specific indexed source passages reviewed; repository-wide external link/anchor verification is still a separate gate.

**Progress:** 14/18 chapter sets received scoped source/static review (001–014); 18/18 drafted, none independently approved or lab verified. Next manual milestone: Chapter 015 platform/application recovery, including existing credential-isolated suites where feasible; then 016–018 and final navigation/external-link and offline regression checks. Keep PR #2 draft; no automated continuation, merge, publication, or production operations; isolated cluster validation and independent approval remain pending.

## 2026-12-21 — Manual NEXT: recovery and Lab 015 security regression (015)

**Pinned baseline:** `cd7fdbf122fbd99ec08b6b5043d410eff57cf2ac`; PR #1 merged, PR #2 open draft, main and plan/tracker inspected. Reviewed existing [Chapter 015](chapters/015-etcd-backup-platform-and-application-recovery.md), [Lab 015](labs/015-recovery-read-only-readiness-audit.md) and [recovery runbook](runbooks/etcd-backup-recovery-readiness-triage.md). Clarified control-plane/etcd versus OADP/PV/database-native and external dependency protection, quorum and topology-specific recovery, exact matching z-stream and artifact pair, protected off-cluster retention/key archive separation, first certificate rotation/IO timing, OCP 4.22 automated backup Technology Preview boundary, unsupported downgrade versus Support-directed recovery, SNO update-recovery limitation, distinct RPO/RTO and owner-specific acceptance. Added fictional timing calculation, decision cases and scope-specific SLO, security and DBRE escalation/acceptance gates. No recovery commands introduced into the lab.

**Security defect and correction:** The prior script ran `oc whoami` before checking the approved endpoint, which could issue an identity request to an unintended API server; original tests only prohibited authorization/resource queries after mismatch. Both Bash and PowerShell now require an independently approved HTTPS endpoint, locally inspect context/server and fail on empty/mismatched values before network-bearing identity/version/authorization/resource lookups. PowerShell rejects non-single-string endpoint/context output. Tests assert exact local-only command trace on mismatch, initial successful call order, empty context, non-HTTPS expected endpoint and malformed/multiple output where applicable. Dedicated trusted stable kubeconfig, TLS settings and separate principal confirmation remain necessary; this helper is not an atomic binding or certificate/identity verifier. Any SKIP is an evidence gap even with exit 0. No real credentials or cluster operations.

**Actual validation:** Retrieved six original files through GitHub connector at baseline; computed Git blob IDs matched the retrieved SHA values. Reviewed all four mock harnesses + lab + source-contract code before executing. Linux Python 3.13.5, Bash 5.2.37, no `pwsh`. Outer tests invoked with env allowlist `PATH=/usr/bin:/bin`, disposable HOME/TMPDIR, PYTHONNOUSERSITE=1, PYTHONDONTWRITEBYTECODE=1. Confirmed no real `oc` on controlled PATH; child environments use fake oc executable/functions only, and sentinel variables test noninheritance. Baseline four mock suites reproduced 19 PASS, 23 SKIP, all exits 0; static contract 10 PASS, exit 0. Negative control: strengthened mismatch regression against previous lab **exit 1**, one failed test, trace contained premature `whoami`; corrected candidate passed the same case.

| Final candidate suite | Pass | Fail | Skip | Actual exit |
| --- | ---: | ---: | ---: | ---: |
| tests/test_ch015_bash_mock.py | 13 | 0 | 0 | 0 |
| validation/test_lab015_bash_mock.py | 10 | 0 | 0 | 0 |
| tests/test_ch015_powershell_mock.py | 0 | 0 | 14 | 0 (all skipped) |
| validation/test_lab015_powershell_mock.py | 0 | 0 | 13 | 0 (all skipped) |
| validation/test_lab015_readiness_contract.py (static) | 10 | 0 | 0 | 0 |

**Current four-suite subset:** 23 mock PASS, 27 SKIP of 50 discovered, zero final failures; 10 static contract PASS separately. PowerShell source and harness Python syntax inspected but PowerShell parser and runtime not run. Earlier V52 V05 counts are historical and were not rerun here. Offline static checks: two Bash fences `bash -n` exit 0, one PowerShell fence unparsed, five Python AST parses, eight timing arithmetic/comparison assertions passed, 13 relative link occurrences resolved against seven distinct targets fetched at baseline. All eight committed candidate contents re-fetched and matched. Source-contract/mock tests do not validate real cluster, authorization, backup retrieval, disaster recovery, or data consistency. No production approvals.

SHA-256 of reviewed/tested candidate files (not of the tracker's later commit):

```text
0fcf99601ef80714be7ff22f90f0f9f7a01bf2aac4b53d1427c5219fbd213f8d openshift/chapters/015-etcd-backup-platform-and-application-recovery.md
9d5646e9be030ef2bd4c38d984a150ce3003b6eb9a618db5331df5f650830005 openshift/labs/015-recovery-read-only-readiness-audit.md
28205b2225837281723cbc66200c5ef5efc985be315fec17f3b161878e271fff openshift/runbooks/etcd-backup-recovery-readiness-triage.md
e76dac0c687299b0dae38f4b08804ef28b12bfb1c85e87256cd1730ca0792aca openshift/tests/test_ch015_bash_mock.py
8e4f599ce334a73b6cce6243ebcff1d1b5a6acab3a52372f84583b620f45f9ad openshift/validation/test_lab015_bash_mock.py
e2bc73860dd6d15c253840b6d1d3c784843b1f2e8b7a56ef2d8fa70c3e1ac1a3 openshift/tests/test_ch015_powershell_mock.py
0a414a72708af1e69a46f5faa9d82649f3d0f82795b38bfcc78603a81a4eef02 openshift/validation/test_lab015_powershell_mock.py
0d3157bc4fd17cdfb6f1d4410db05641ccb2aba13d00785f99350c234acdfb2b openshift/validation/test_lab015_readiness_contract.py
```

**Version-specific sources checked:** [OCP 4.22 etcd backup/recovery and Technology Preview](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/etcd/backing-up-and-restoring-etcd-data), [control-plane recovery and same-z-stream](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore), [OADP application backup and restore](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/backup_and_restore/oadp-application-backup-and-restore), [update preparation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster), [update guide (SNO update recovery)](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/pdf/updating_clusters/index), [Day 2 backup workflow](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/postinstallation_configuration/post-install-cluster-tasks). Indexed 4.22 documentation passages used; repository-wide external URL and anchor verification still pending.

**Progress:** 15/18 chapter sets received scoped source/static review (001–015); 18/18 drafted; no real-cluster or independent/production certification. Next manual milestone: 016 incident response, then 017 stateful operations and 018 governance; final consistency/navigation/reference audit and remaining PowerShell tests when feasible, independent review and separately authorized isolated cluster validation. No merge/publication, no automation restart, no external-track modifications.

## 2026-12-21 — Manual NEXT: incident response and cluster failure triage (016)

**Pinned baseline:** `9163bd35152dd72d22b3586790ea3bf29aa228ae`; PR #1 merged, PR #2 open draft, main and plan/tracker inspected. Reviewed and edited the existing [Chapter 016](chapters/016-incident-response-and-cluster-failure-triage.md), [Lab 016](labs/016-incident-read-only-triage.md) and [incident runbook](runbooks/cluster-incident-response-triage.md) in place. No duplicate chapters or changes outside OpenShift.

**Findings/corrections:** The previous lab, chapter and runbook placed network-bearing identity/version requests before a verified target and allowed reads on text `yes` without requiring exit 0. Added independent HTTPS endpoint/context comparison using local-only `oc config` observations before any API request; identity/version must then match expectations. This is a manual, non-atomic gate, not a principal/TLS verifier or script. Dedicated trusted stable kubeconfig and authorized TLS/identity are prerequisites; live learning exercises isolated non-production only. Replaced ClusterVersion collection list with exact named get, paired each read with its exact resource/verb/name/namespace check; removed ungated cluster-wide events and automatic supplementary describe reads. Added targeted Route primary backend and admission status, Service, EndpointSlice selector/readiness and PVC checks; never dump raw Routes (TLS material). Distinguished API connectivity/authentication/RBAC, CVO and component convergence, node conditions versus infrastructure failure, ingress versus backend and admission versus scheduling. Added illustrative service-error burn calculation, 503 tabletop, environment-dependent SLO windows and stop criteria, evidence custody, platform/app/security/DBRE/change-approval ownership, support collection resource creation and sensitivity, and acceptance criteria. Unsupported version downgrade and last-resort supported disaster recovery are separate; etcd cluster object state is not application/PV/database backup.

**Actual offline validation:** Python static checker exit 0; five fenced sh blocks parsed by `/bin/bash -n` (28 CLI lines, all passed); 12 manual authorization/read pairs checked for matching verb, resource/name, namespace and gate placement. Read-only command allowlist, absence of global event reads/TLS bypass, endpoint-before-identity command order and two synthetic SLO arithmetic assertions checked (24/1,200 = 2%; 2%/0.1% = 20×). Twelve relative link occurrences resolve to seven distinct targets at the baseline revision. No PowerShell runtime/parser available (`pwsh` absent); shared commands reviewed for cross-shell quoting, not tested in PowerShell. No `oc` invoked, real credentials used, API/cluster contacted, support bundle collected, production change or recovery performed. Three edited documents re-fetched at `0f7f6864dbbfe27c4aa10ef10adc4db89441a3e9` and exactly matched the tested candidates. V52 mock results unchanged/not rerun here: 23 Bash mock PASS, 27 PowerShell SKIP, 10 static contract PASS (Chapter 015 evidence above); Chapter 016 has manual checks and tabletop, not a new mock suite.

Reviewed version-specific indexed Red Hat 4.22 passages for [support collection](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data), [CLI tools](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/cli_tools/index), [architecture](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/architecture/index), [node conditions](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling), [Routes](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/ingress_and_load_balancing/routes), [network APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/network_apis/network-apis), [Ingress Operator](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/networking_operators/configuring-ingress), [update preparation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster) and [control-plane backup/recovery](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore). Direct support-page retrieval redirected to the 4.22 documentation index; full external URL/anchor verification remains pending.

**Progress:** 16/18 chapter sets received scoped source/static review (001–016); 18/18 drafted; no real-cluster testing or independent/production certification. Next manual milestone: 017 stateful services (Kafka, PostgreSQL, Redis), then 018 governance and final repository-wide consistency/reference/navigation and remaining PowerShell checks. Keep PR #2 draft, no auto-merge/publication or hourly automation. Independent review, authorized isolated cluster testing and production approvals remain pending.

## 2026-12-21 — Manual NEXT: stateful services, HA and data safety (017)

**Pinned baseline:** `9636caa383e2b236fd11eddc8969c4f4ae2623ad`; PR #1 merged, PR #2 open draft, main and plan/tracker inspected. Reviewed and edited existing [Chapter 017](chapters/017-stateful-services-ha-and-data-safety.md), [Lab 017](labs/017-stateful-ha-read-only-audit.md) and [stateful HA triage runbook](runbooks/stateful-workload-ha-triage.md) in place.

**Findings/corrections:** Previous examples contacted the API before local endpoint verification, used combined collection reads with incomplete permissions, required text `yes` without native exit status and used non-name-specific checks for named describe. Corrected all three docs to use one canonical manual lab preflight: independently approved HTTPS endpoint/context checked locally before identity/version, exact expected principal, individual permission/read pairs with exact name/namespace and exit 0 + yes, field-selected reads and least-privilege handoff. Live learning exercises isolated non-production only; no real cluster credentials or database login. Added distinct StatefulSet/Operator, placement/failure-domain, CSI topology, WaitForFirstConsumer, RWO/RWOP versus database fencing, claim retention and reclaim policy, PDB generation/selector/allowed disruptions and unhealthy pod eviction considerations. Clarified PostgreSQL WAL/sync policy and promotion boundaries, Kafka metadata quorum versus partition ISR/acks, MongoDB voting versus data-bearing and write concern, Redis Sentinel versus Cluster and asynchronous replication. Added synthetic maintenance no-go and ISR cases; workload-specific SLO/monitoring, environment threshold and approval, platform/storage/app/DBRE/Security/change ownership and acceptance. Supported OCP update recovery differs from unsupported downgrade; etcd is cluster metadata protection, not application/PV/database backup; database restore/PITR and supported product recovery separate. No production operation or duplicate chapter.

**Actual offline validation:** Python static checker exit 0; five sh fences parsed with `/bin/bash -n` (30 CLI lines) passed; 13 individual permission/read pairs verified verb/resource/name/namespace, local-target ordering and basic command allowlist; six illustrative arithmetic/comparison assertions (majority, surviving votes, PDB budget and minimum ISR) passed. Thirteen relative link occurrences resolve to eight distinct pinned targets. PowerShell `pwsh` absent; shared command quoting reviewed, not parsed or executed in PowerShell. Three changed documents re-fetched at `86f25b2b524c6cd1d70e1f199f099c37637bf21e` and exactly matched tested candidates. No API calls, `oc` commands executed, production credentials, database operations, cluster changes or failovers. V52 mock suite evidence unchanged/not rerun: 23 Bash mock PASS, 27 PowerShell SKIP and 10 static contract PASS from Chapter 015. New Chapter 017 checks are static/tabletop, not runtime, API schema/admission, database HA or recovery validation.

**Sources:** Version-specific indexed Red Hat OCP 4.22 [persistent storage](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage), [configuring storage](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/storage/configuring-persistent-storage), [nodes/PDB](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/observability/nodes/index), [scheduling](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling), [authentication/authorization and SCC](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/authentication_and_authorization/index) consulted; supplementary Kubernetes [StatefulSet](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) and [PDB selector](https://kubernetes.io/docs/tasks/run-application/configure-pdb/) references plus official PostgreSQL, Apache Kafka, MongoDB and Redis documentation for database semantics. Product-specific versions/support matrices depend on deployed environment; universal compatibility is not asserted. Full external URL/anchor and discovery checks still pending.

**Progress:** 17/18 chapter sets received scoped source/static review (001–017); 18/18 drafted; zero real-cluster/independent/production certification. Next manual milestone: Chapter 018 governance and production acceptance, then repository-wide navigation, external-reference and consistency audit and remaining PowerShell runtime checks when possible. Keep PR #2 draft; no merge, publication or automation restart; isolated cluster and independent review/production approvals pending.

## 2026-12-21 — Manual NEXT: enterprise governance and production acceptance (018)

**Pinned baseline:** `66cdfc51be985fd3754b043c48edbd591c94c116`; PR #1 merged, PR #2 open draft, main, master plan, tracker inspected. Reviewed and updated the existing [Chapter 018](chapters/018-enterprise-governance-and-production-acceptance.md), [Lab 018](labs/018-governance-production-acceptance-read-only-audit.md) and [production acceptance runbook](runbooks/production-acceptance-and-change-gates.md) in place. Corrected the broken Kubernetes reference path. No other track changes or duplicate chapter.

**Findings/corrections:** The previous lab sent identity queries before independently verifying the HTTPS endpoint, mistakenly checked get rather than list for resource collections, and the runbook inferred multiple resource permissions from a single Operator check. Replaced unsafe/ambiguous placeholder and repeated commands with canonical isolated non-production/tabletop lab: locally compare exact independently approved context/HTTPS endpoint before API calls, then expected principal/version; distinct exact named get for ClusterVersion singleton, per-resource collection list for Operators, nodes, pools and approved-project pods/PVCs; optional exact named Operator condition read; each check requires exit 0 and unambiguous yes. This is a manual, non-atomic gate, not authentication or trusted TLS validation; no privilege escalation, credential access or support collection. Clarified service and platform SLOs, environment-specific thresholds, evidence freshness, ownership/decision rights (platform, application, Security, DBRE, business/data, change authority), separate verification vs authorization, required and optional evidence, bounded conditional exceptions, no-go and escalation steps, safe closure, and publication vs production acceptance. Explicitly separated supported update recovery from unsupported OCP downgrade; etcd restore is exceptional version/topology-specific DR, not application/PV/DB backup. Added illustrative SLI/freshness and RPO/RTO decision with actual arithmetic and separate integrity criteria; no real environment approval or recovery implied.

**Actual offline validation:** Python checker exit 0; five sh blocks parsed by `/bin/bash -n` (18 CLI lines), seven individually gated permission/read pairs checked for exact verb/resource/name/namespace, endpoint-before-identity ordering, command allowlist, eight synthetic assertions (error proportion, threshold, freshness, time differences, RPO/RTO and no-go) passed. Eighteen relative link occurrences resolve to 12 distinct targets at pinned baseline. PowerShell `pwsh` unavailable: shared quoting inspected, not runtime parsed/executed. Re-fetched all three committed documents at `9f28da76d4848f524634b685216d519cd08e60c3` with exact candidate match. No actual `oc` run, cluster/network requests to a cluster, real credentials, production operations, recovery, or admin approvals. V52 suites unchanged/not rerun here (23 Bash mock PASS, 27 PowerShell SKIP, 10 static contract PASS separately from Chapter 015). Chapter 018 evidence is source/static/tabletop only, not runtime validation.

**Version-specific sources consulted:** Indexed Red Hat 4.22 [config APIs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/config_apis/config-apis), [RBAC and SCC](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/authentication_and_authorization/index), [support data collection](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data), [update preparation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster), [control-plane DR](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore), [MCP status](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/observability/machine_configuration/machine-config-creating-custom-mcp) and [monitoring stack](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22). External URL and anchor sweep still not completed.

**Current progress:** 18/18 chapter sets scoped content/static reviewed (001–018); 18/18 drafted; real cluster validation 0/18, independent review 0/18 and production-approved 0/18 based on tracked evidence. Top summary updated to distinguish these levels. Next manual milestone: repository-wide quality audit at actual PR head: enumerate exactly 18 canonical chapter/lab/runbook sets; scope and duplicate checks, internal/external links and anchors, navigation, cross-chapter consistency and safety, remaining offline regression including V52 PowerShell if possible. Preserve draft PR #2 and require independent review, authorized isolated tests and production approvals; no publication/auto-merge, production operations or automation restart.


## 2026-12-21 — Manual NEXT: repository-wide offline quality audit

**Pinned input:** PR #2 open draft at `e204b9812dc6c02217eaefc9821365e465784402`, PR #1 merged, main at `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`; inspected master plan and tracker. Pinned Git tree enumerated 90 OpenShift blobs (18 chapter, 18 lab, 18 runbook, three top-level Markdown, four test and 29 validation files). All 89 existing PR changed paths are in `openshift/`. Retrieved all 90 via GitHub connector, verified Git blob hashes and materialized a disposable local source snapshot (not a clean Git checkout); eight existing cross-track reference targets read only for link validation. No duplicate chapters or edits outside scope.

**Corrections:** Reordered README navigation into ascending chapters 001–018 and associated lab/runbook links; corrected the ClusterOperator 4.22 reference and centralized approved-target/least-privilege guidance. V04 previously called `oc whoami` before checking context and API endpoint. Both shell examples now compare independently approved context and HTTPS endpoint via local config before the first API-bearing call; reject mismatch or ambiguous results, confirm authentication before version and individual permission/read pairs. This mock-oriented helper is not principal/TLS attestation; use the canonical manual lab's expected-principal gate before real operations. Updated Bash/PowerShell regressions and V05 design matrix. Replaced redundant unsafe preparation blocks in V01, V05 stateful, V07 recovery and V24 with canonical manually gated lab references. Corrected one link-checker test fixture in which the intended actual Markdown link was mistakenly inline code. No real credentials, actual cluster CLI or production actions.

**Observed evidence:** GNU Bash 5.2.37, Python 3.13.5, Git 2.56.1; fresh sanitized environment and mock `oc` only, isolated HOME/TMPDIR/PATH, no real `oc` or `pwsh` available. Baseline link checker: 77 Markdown files, 282 local links, 0 missing, exit 0. Baseline `openshift/tests` discovery: 57 tests, 28 PASS, 29 SKIP, exit 0; validation discovery: 88 tests, 74 PASS, 13 SKIP, one FAIL, exit 1 (fixture above). Negative control: strengthened V05 Bash tests against original V04, 17 cases, five FAIL, exit 1 (wrong endpoint/context, non-HTTPS/multiline and API call order). Corrected snapshot: `python3 -m unittest discover -s openshift/tests -p 'test_*.py'` 61 cases, 30 PASS, 31 SKIP, exit 0; corresponding validation discovery 88 cases, 75 PASS, 13 SKIP, exit 0. Total 149 discovered, 105 PASS, 44 SKIP, 0 FAIL. These counts include mock and static/integration tests, not 105 live tests. V05 Bash: 17/17 pass in corrected discovery; V05 PowerShell: 17 skipped. Four original V52 suites were included in the discovery runs; PowerShell execution remains unavailable. All 13 Python AST parses passed; V04 Bash fence parsed with `bash -n`, exit 0. README contains 18 ascending chapter/lab/runbook rows, matching chapter/lab IDs. Candidate relative-link scan: 77 Markdown, 289 links, zero missing, exit 0 before this tracker entry; final scan repeated with tracker. A heading-slug heuristic checked 28 internal Markdown fragments without unresolved targets; it is not a rendered GitHub/GitHub Pages anchor test.

**Limitations and next milestone:** Complete external reference/anchor verification (version-specific indexed Red Hat 4.22 sources consulted; not a full link crawl), remaining cross-chapter access-preflight consistency, and shell/code review as needed. Re-run PowerShell on a credential-isolated runtime; production gates remain independent platform/security/DBRE/app review, approved isolated-cluster validation and named environment-specific approvals with evidence. The update recovery boundary is supported recovery under Red Hat guidance, not unsupported downgrade; etcd protection is not application, PV or database backup. Retain PR #2 draft: no publication, merge, automatic scheduling or production operations. No certification asserted.

## 2026-12-21 — Manual NEXT: cross-chapter access safety and external reference audit

**Pinned input:** PR #2 draft head `46681c33b1db40eec34d80eb323901ee3b5cffa2`; PR #1 merged, main at `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. Inspected master plan and tracker; local disposable source snapshot matched all 90 OpenShift Git blob hashes. All 89 pre-existing changed PR paths were in `openshift/`. Reviewed all 54 canonical chapter/lab/runbook documents for access-preflight patterns and external references; no duplicate chapter and no cross-track edits.

**Corrections:** Reused the [Lab 016 manual target gate](labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) instead of allowing earlier examples to invoke API identity queries before confirming context and endpoint. Independently obtain approved HTTPS endpoint/context/principal/version; inspect local kubeconfig settings first, stop on mismatch/failure, confirm principal before the server-version query, then apply exact per-resource authorization. Initial interactive login is itself a network request, so independently validate destination and TLS trust before login; repeat the gate after context switches. Lab 006 additionally verifies the explicitly approved disposable namespace against the environment variable; Lab 012 includes the missing namespace pod list authorization and named ClusterVersion check. Labs are isolated non-production only; runbook incident access requires separate approval. The manual gate does not prove TLS trust, authenticate the principal by itself, or prevent concurrent kubeconfig changes. Lab 015/V04 script coverage remains mock-focused; no claim of automation-level identity attestation. Supported update recovery is not unsupported version downgrade, and etcd backup is not application/PV/database protection. Chapter 015 now records Red Hat's OADP 1.6/OCP 4.22 compatibility listing and the limits of whole-cluster and control-plane recovery with OADP.

**External references:** 73 distinct HTTP(S) links in the 54 canonical documents attempted via web retrieval. Initial results: 24 direct topic/index pages (including three localized Red Hat pages), 43 redirects and six unavailable/error responses; redirects or retrieval errors are not proof of a broken HTTP link. Corrected seven historical or malformed URL patterns: Cluster Operators reference, observability overview, Machine configuration, node scheduling/PDB guidance, web console, Networking Operators index and control-plane recovery (replaced the obsolete etcd-only path). Removed redundant references to the same control-plane chapter. 70 unique URLs remain; all 18 chapters contain version-specific Red Hat 4.22 references. On the corrected inventory: 25 direct web topic/index pages (24 retained and one confirmed replacement), one additional release-4.22 GitHub source file retrieved through the connector (verified the can-i output/exit handling in source), 35 exact indexed 4.22 topic results despite direct redirects or inaccessible rendering (including three replacement targets), and nine still without exact direct/indexed confirmation. The Kubernetes CSI fragment was retrieved and its relevant section found, but no rendered-anchor browser test was performed. Search-index evidence does not establish live HTTP status or every anchor. Nine remaining exact URL targets to verify (paths relative to the Red Hat documentation 4.22 base, not asserted broken):

- `html-single/authentication_and_authorization/index`
- `html-single/networking_overview/index`
- `html/architecture/architecture-rhcos`
- `html/authentication_and_authorization/using-rbac`
- `html/monitoring/index`
- `html/nodes/index`
- `html/storage/expanding-persistent-volumes`
- `html/storage/index`
- `html/storage/understanding-persistent-storage`

**Actual offline checks:** Added three static manual-preflight contract tests in the existing validation directory; negative control against the pinned baseline failed as expected (3 test cases, 71 assertion/subtest failures, exit 1), corrected snapshot 3/3 PASS, exit 0. Refreshed credential-isolated discovery: `openshift/tests` 61 total, 30 PASS, 31 SKIP, exit 0; `openshift/validation` 91 total, 78 PASS, 13 SKIP, exit 0. Total 152 discovered, 108 PASS, 44 SKIP, 0 FAIL; includes static/mock and local integration tests, **not live OCP tests**. All 14 Python files parsed with AST; 77 Markdown files, 331 internal links, zero missing (exit 0 before this entry; final scan repeated). Heading-slug heuristic checked 71 local fragments, zero unresolved before this entry. No actual `oc` binary, PowerShell runtime, credentials, cluster API request, mutation or production operation. PowerShell test cases remain skipped. No independent review or production certification.

**Next manual milestone:** Complete remaining exact external HTTP/anchor checks if retrieval permits (or record explicitly deferred URLs and accepted evidence limits). Continue final code/example consistency review with shell parsing and safe manifest checks; run remaining PowerShell tests on an isolated mock runtime when available. Approved isolated cluster tests, independent platform/security/app/DBRE reviewers and environment-specific change approvals remain release gates. Keep PR #2 draft; no production work, merge, publication or automation restart.

## 2026-12-21 — Manual NEXT: fenced code and manifest contracts, remaining references

**Pinned input:** PR #2 draft head `1baf9889e5e16e415cd372db8992c7237a6e49b7`. PR #1 merged; main at `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. Inspected PRs, master plan and tracker; retrieved source snapshot verified against all 91 OpenShift Git blob hashes; existing PR diff contained 90 paths exclusively under `openshift/`.

**Example correctness and safety:** Reviewed five YAML fences (six objects) and one synthetic JSON fence across the 54 canonical documents plus validation protocols. Lab 006's Deployment now explicitly includes `spec.template.spec.hostUsers: false` to meet restricted-v3's user-namespace requirement and retains token automount off, non-root, RuntimeDefault, no privilege escalation and dropped capabilities. Chapter 006 aligns with the template; platform/security must verify SCC/runtime/namespace compatibility and app owner verifies image/probe compatibility. Recheck target, exact permissions and absence/UID ownership before changes and cleanup. The approved image digest is deliberately a placeholder; successful Deployment dry-run is not evidence of Pod admission or Service reachability. No privilege elevation bypass. Added the common placeholder/non-runnable-template warning, corrected the master plan Cluster Operators reference, and documented optional parser dependencies.

**External reference evidence:** The nine previously unconfirmed English URLs again redirected to the product index in web retrieval. Replaced them with relevant official 4.22 topics: RHCOS, authentication overview, RBAC, nodes overview, networking overview, persistent storage and expansion; reused the existing SCC topic where appropriate. The monitoring overview replacement is supported by an exact 4.22 search-index result, not direct topic retrieval. The new localized Red Hat pages were directly retrieved with English topic headings/body. Canonical distinct Markdown HTTP(S) links fell from 70 to 68 (nine removed, seven added; deduplication/reuse); of these, 31 have direct web topic/index retrieval, one release-4.22 source file has connector retrieval, and 36 have exact indexed results with direct rendering not established, counting retained evidence from the previous pass. No remaining canonical target lacks all three forms of evidence. This is not a browser HTTP status certification or a rendered-anchor audit.

**Observed offline evidence:** Bash 5.2.37, Python 3.13.5, Git 2.47.3, PyYAML 6.0.2; sanitized disposable HOME/TMPDIR, restricted PATH, no real `oc`, `kubectl`, `pwsh` or inherited credentials. No cluster requests. Inventory: 85 Bash and 37 sh fenced templates, 14 PowerShell fences, five YAML fences, one JSON fence, two text fences. Raw Bash parse: 46 syntax failures, all associated with named angle-bracket placeholders (51 shell fences contained placeholders); after substitution restricted to the in-memory parser input, 122/122 Bash parses and 37/37 POSIX sh parses passed. No example command was executed. The existing PowerShell fences are not parser-validated here. Added `validation/test_documented_examples.py`: eight cases covering shell parse mode/negative syntax, JSON, YAML duplicate-key rejection and selected manifest contracts (inventory, security, selector/port consistency, least-privilege RBAC and teaching quota/LimitRange constants). Against the previous pinned snapshot: seven PASS, one expected FAIL for absent hostUsers, exit 1. Corrected snapshot: eight PASS, exit 0. No Kubernetes/OpenShift API schema validation or real admission is implied.

**Regression discovery (corrected snapshot):** `python -m unittest discover -s openshift/tests -p 'test_*.py'`: 61 discovered, 30 PASS, 31 SKIP, exit 0. `python -m unittest discover -s openshift/validation -p 'test_*.py'`: 99 discovered, 86 PASS, 13 SKIP, exit 0. Combined 160 discovered, 116 PASS, 44 SKIP, 0 FAIL. All 15 Python sources parsed with AST. Four V52 original suites included; PowerShell cases skipped for missing runtime. Counts are mock/static/local Git integration results, not live OCP verification. Local link checker: 77 Markdown files, 333 internal links, zero missing, exit 0 after this entry.

**Next manual milestone:** Credential-isolated PowerShell parser/mock execution (44 skipped cases), direct external browser/HTTP and rendered anchor checks for indexed-only sources, and independent publication-gate review. Preserve approved isolated-cluster tests and platform/app/security/DBRE ownership and approvals as separate gates before promotion. No production operations, merge, publication, automation restart or certification.


## 2026-12-21 — Manual NEXT: recovery identity guard and PowerShell source review

**Pinned input:** PR #2 open draft head `c1becf230049f9006f7a481f364b194abc77730c`; PR #1 merged; main `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. Inspected actual PR files (92, exclusively OpenShift), master plan and tracker. Retrieved 92 OpenShift blobs by pinned commit through the GitHub connector; all matched their Git blob SHA. Eight existing Kubernetes link targets were retrieved into a disposable snapshot for local-link checking only; no Kubernetes changes.

**Corrections:** Source review found that Lab 015 verified server equality but only checked whether the context was nonempty and identity query succeeded; V04 also checked identity lookup success rather than principal equality. Both Bash and PowerShell helpers now require independently approved context, HTTPS API endpoint and principal; local context/endpoint checks precede any API query, and the reported principal must match before version/authorization/resource reads. Missing or mismatched expected values, empty/multiline unexpected identities and failed lookups stop. Explicit tenant/cluster approval, independently verified TLS trust and a protected stable kubeconfig remain prerequisites; this is not identity attestation and cannot prevent concurrent credential/config changes. Existing V05 PowerShell success-trace assertion incorrectly expected whoami before local config checks; corrected the assertion (source-only, runtime unavailable). PowerShell standalone helpers disable native nonzero-exit error promotion where supported to preserve explicit exit-status classification. Reviewed 14 fenced PowerShell blocks; fixed the unbraced variable before a colon in the RBAC triage example, changed named pod describe to a selected-field named get to avoid implicit related reads, and report read failures. Added a parser-only regression using the native PowerShell parser (no example invocation), with positive and negative controls; skipped here. Updated stale V07 sequence/five-read/exit-status guidance, V05 cases, Lab 015 execution plan and master plan's supported update recovery wording. Relevant references: Red Hat OCP 4.22 CLI tools, release-4.22 authorization implementation already in Lab 015, Microsoft PowerShell parser and native error-handling references in the offline checklist.

**Negative controls on original pinned source:** New principal test subsets for Lab 015 and V04 each discovered two tests and failed (four failed assertions including three subtests each, exit 1 for each suite), confirming the previously missing fail-closed checks. Static comparison contract and targeted RBAC PowerShell source contract each failed on the original snapshot (one test, exit 1 each). Corrected source passes the executable Bash/static suites. This does not establish PowerShell runtime behavior.

**Actual evidence:** GNU Bash 5.2.37, Python 3.13.5, Git 2.47.3, PyYAML 6.0.2. Empty disposable HOME/TMPDIR, restricted PATH, sanitized environment with no real `oc`, `kubectl` or `pwsh`; no actual cluster requests, credentials, or operations. No local pwsh/.NET PowerShell installation or cached package found; GitHub/Microsoft package host DNS lookup returned no address in the execution environment. No unverified installation attempted. Corrected discovery: `python -m unittest discover -s openshift/tests -p 'test_*.py'` 71 discovered, 35 PASS, 36 SKIP, exit 0. `python -m unittest discover -s openshift/validation -p 'test_*.py'` 104 discovered, 89 PASS, 15 SKIP, exit 0. Combined 175 discovered, 124 PASS, 51 SKIP, 0 FAIL; 50 skipped mock scenarios + one parser case covering 14 PowerShell fences. Includes 122 Bash-normalized template parses, 37 POSIX sh parses, selected manifest/JSON checks and local Git integration; not cluster API validation. All 15 Python files AST parsed. Local link audit 77 Markdown files, 333 links, zero missing, exit 0. Prior 68 canonical external targets remain unchanged; no new direct HTTP/anchor certification. Additional official Microsoft references in validation checklist only.

**Publication decision:** PR review listing returned zero submitted reviews; combined commit status returned no status entries (not CI success). Chapter 018 governance and production acceptance runbook retain separate publication and production approval boundaries. Keep draft, with actual isolated PowerShell parser/mock tests, independent platform/security/app/DBRE review, approved isolated OCP lab evidence, environment-specific SLO/RPO/RTO gates and named change approvals outstanding. Supported update recovery is not unsupported downgrade; etcd state protection is not separate application/PV/database protection. No auto-merge, publication, production operations, certification or automation restart. Next manual milestone: complete the PowerShell-only tests on a trusted credential-isolated runtime, and direct external/rendered-link checks where available before independent release review.


## 2026-12-21 — Manual NEXT: publication navigation and high-risk reference retrieval

**Pinned input:** PR #2 open draft at `4887dcd3a5d16cca85adc65c1ebe35022e91f971`; PR #1 merged, main `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. Reviewed master plan and tracker; verified the disposable snapshot against all 92 OpenShift Git blob hashes. Existing PR diff: 92 paths, all under `openshift/`; no submitted reviews. No changes to Kubernetes or other tracks.

**Navigation regression:** Extended the existing read-only relative link checker with optional `--check-fragments`, preserving default path-only behavior. The static ATX heading approximation covers same-file/cross-file Markdown and reference destinations, punctuation, percent-decoding and duplicate-heading suffixes; it ignores fenced/indented code headings. Added four tests covering positive and negative cases plus non-Markdown/external scope. Complex markup, custom HTML anchors and Setext headings require rendered/manual checks; this is not a GitHub or Pages renderer. Updated the offline checklist and master-plan content gate. Targeted link checker regression: 37 tests, 37 PASS, exit 0. Track audit: 77 Markdown files, 333 local paths, 72 local heading fragments, zero unresolved, exit 0.

**Official 4.22 references:** Directly retrieved the monitoring overview at the existing English URL. Replaced seven English topic URLs with directly retrieved localized Red Hat URLs (French navigation for update preparation, update procedure, update concepts, Ingress Operator, storage configuration; German navigation for control-plane backup/restore; Italian navigation for OADP application backup/restore). Topics and documentation version remain 4.22; topic bodies are English. Updated existing references, not historical tracker entries. Direct retrieval corroborates relevant topic content but is not production approval or a browser HTTP-status/anchor guarantee. The seccomp topic remains supported by indexed 4.22 evidence; direct retrieval redirected or was unavailable. Canonical distinct external URLs remain 68. Initial localized topic retrieval for control-plane and OADP in French failed; German and Italian alternatives were directly retrieved. Supported update recovery remains distinct from unsupported version downgrade, and etcd recovery is not PV/application/database backup.

**Observed offline evidence:** Python 3.13.5, sanitized disposable HOME/TMPDIR, restricted PATH, no inherited credentials or real API calls. `python -m unittest discover -s openshift/tests -p 'test_*.py'`: 71 discovered, 35 PASS, 36 SKIP, exit 0. `python -m unittest discover -s openshift/validation -p 'test_*.py'`: 108 discovered, 93 PASS, 15 SKIP, exit 0. Combined 179 discovered, 128 PASS, 51 SKIP, 0 FAIL; the skipped cases comprise 50 PowerShell mock scenarios and one native parser case. Static/mock/local integration evidence is not real-cluster validation. No trusted PowerShell runtime or cluster CLI available. No merge, production operations, publication, independent approval or certification.

**Next manual milestone:** Run the remaining PowerShell-only cases in a trusted credential-isolated environment, independently review all 18 scoped chapter sets and high-risk recovery/security flows, and verify rendered navigation and outstanding direct external targets. Platform, application, security and DBRE owners retain isolated cluster test, environment-specific service objectives/recovery targets, and named change approval gates before publication. Keep PR #2 draft; automation remains stopped.


## 2026-12-21 — Manual NEXT: recovery authorization result classification

**Pinned input:** PR #2 open draft at `c4ef3cafbf9348783366bdf73f5b4122363c0d99`; PR #1 merged, main `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. Reviewed master plan/tracker and verified all 92 OpenShift Git blob SHAs against the disposable snapshot. PR diff 92 paths, exclusively OpenShift; zero submitted reviews.

**Defect and correction:** Lab 015 previously treated a zero-exit malformed authorization response (e.g. empty, multiple lines, unexpected case, extra whitespace, or `no` with exit 0) as a SKIP and could finish with exit 0. V04 also accepted zero-exit `no` as a normal denial. The pinned release-4.22 `oc` authorization implementation (source blob `3b5261c2596819c34c4913b5943975ac28aec953`, linked in Lab 015) prints `yes` for allowed, and `no` (possibly with reason/evaluation detail) and exit 1 for denied. Both helpers now permit reads only on exact `yes` plus exit 0, classify exact `no` plus exit 1 as a denied SKIP, and treat other results as incomplete/nonzero. Lab 015 can continue independent checks but marks the final audit nonzero; V04 stops immediately. PowerShell scripts now explicitly stop on engine/invocation errors, while native nonzero-exit promotion stays disabled where supported to preserve audited exit handling. Removed the V05 PowerShell test wrapper's preconfigured stop preference so it tests the document's own behavior; added synthetic invocation-error scenarios. This PowerShell behavior is source-reviewed only. Neither successful query nor explicit denial proves backup health; verify the actual OCP release separately in the existing manual target gate. Updated the existing case matrices and checklist to run both discovery directories; no duplicated chapters.

**Negative controls (original source with revised assertions):** Lab 015 Chapter Bash suite: 16 cases discovered, six failing subtests for malformed zero-exit results, exit 1; validation Bash suite: 12 discovered, one expected failure, exit 1; static contract suite: 12 discovered, two failed subtest assertions for absent PowerShell stop preferences, exit 1. V04 zero-exit denial test: one expected failure, exit 1. This demonstrates the prior behavior; PowerShell runtime negative controls are still pending.

**Corrected actual evidence:** Python 3.13.5; disposable HOME/TMPDIR, restricted PATH, explicit synthetic mock environments, no real cluster credentials or CLI requests. Targeted original four suite invocations:

| Suite | Actual discovery | Exit | Runtime evidence |
| --- | --- | --- | --- |
| `openshift/tests/test_ch015_bash_mock.py` | 16 PASS | 0 | Bash + fake oc |
| `openshift/validation/test_lab015_bash_mock.py` | 12 PASS | 0 | Bash + fake oc |
| `openshift/tests/test_ch015_powershell_mock.py` | 16 SKIP | 0 | pwsh absent |
| `openshift/validation/test_lab015_powershell_mock.py` | 15 SKIP | 0 | pwsh absent |

Full `python -m unittest discover -s openshift/tests -p 'test_*.py'`: 73 discovered, 36 PASS, 37 SKIP, exit 0. Full `python -m unittest discover -s openshift/validation -p 'test_*.py'`: 111 discovered, 95 PASS, 16 SKIP, exit 0. Total **184 discovered, 131 PASS, 53 SKIP, 0 FAIL**. Skips are 52 PowerShell mock cases and one native parser case. All 77 Markdown files, 333 local paths and 72 ordinary ATX heading fragments passed the static audit, exit 0. No new external URL validation claimed. `pwsh`, `dotnet` and `oc` are absent; package/public GitHub DNS resolution returned no address. No installation from untrusted sources was attempted. These static/mock/local integration results are not real OCP 4.22 validation.

**Next manual milestone:** Run native PowerShell parser and all 52 mock cases on a trusted, credential-isolated runtime, with explicit denial/ambiguity/invocation-error evidence and no cluster access; seek independent technical review and approved isolated-cluster tests separately. Keep supported cluster update recovery distinct from unsupported downgrade, and etcd state distinct from app/database backups. Platform/app/security/DBRE owners must sign off environment-specific SLO/RPO/RTO, failure-domain and change gates. No automation restart, publication, auto-merge, production operations or certification.


## 2026-12-21 — Manual NEXT: Chapter 008 storage resize, snapshot and fencing gates

**Pinned input:** PR #2 open draft at `5db43c3c146c1cdaeda43bed295c126ad1bc8078`; PR #1 merged, main `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. Reviewed master plan/tracker, verified all 92 OpenShift Git blob SHAs via connector on a fresh disposable snapshot, and retrieved eight pre-existing Kubernetes link targets by their pinned blob hashes for the navigation check only. Existing PR diff: 92 paths under OpenShift; zero submitted reviews. No Kubernetes files modified in the branch.

**Technical corrections:** Chapter 008 now separates static/dynamic provisioning, scheduler-aware `WaitForFirstConsumer` from a scheduler bypass, requested/PV/PVC capacity from node/filesystem usability, and controller/node resize status. The actual 4.22 PVC API field is plural `status.allocatedResourceStatuses.storage`; the expansion guide uses less precise wording. A feasible reduced target for a failed expansion is not shrinking an already expanded volume; separate high-risk recovery and tested data-protection gates apply. Snapshot object/bound content/readiness and actual content deletion policy are separate from database restore evidence. The generic Red Hat snapshot procedure assumes no pod uses the source PVC; a database-aware online workflow needs its own supported consistency contract. The runbook explicitly holds on unknown physical/virtual power and writer-fencing state after node loss, even if Kubernetes reports NotReady. The supported 4.22 out-of-service-taint recovery concept is documented without mutation commands; platform/storage and DBRE must prove isolation, with application SLO and security/change approvals. No claim that etcd recovery or snapshot existence recovers application/database contents; unsupported version downgrade remains excluded.

**References:** Direct 4.22 topic retrieval: PVC API (exact plural field), CSI volume snapshot guide (English body on French navigation), dynamic provisioning (English body on French navigation) plus previously linked expansion guide. Direct upstream StorageClass topic for scheduler-bypass behavior, supplementary to the version-specific Red Hat references. Chapter 10 of the 4.22 Storage guide (non-graceful shutdown) had exact indexed topic evidence but direct English retrieval redirected to the product index; localized attempts were unavailable. Added five distinct canonical external targets (four direct topic retrieval, one indexed-only); total 73. Direct retrieval does not certify every HTTP status/rendered anchor.

**Code/reference contracts:** Existing Lab 008 now documents seven independently gated named authorization/read pairs (PVC, PV, StorageClass, pod, VolumeAttachment, VolumeSnapshot and VolumeSnapshotContent) with selected fields only, correct namespaced/cluster-scoped distinctions, illustrative capacity mismatch and explicit evidence gaps. Added one source-regression test in the existing example validation suite for exact matching permissions/resources/scopes and selected fields including the plural resize status and snapshot content policy. Negative control: revised test on old lab, one expected failure (exit 1); corrected lab, one PASS (exit 0). No example CLI command executed; no OpenShift API schema or output behavior certification.

**Actual offline evidence:** Python 3.13.5, GNU Bash 5.2.37, Git 2.47.3, PyYAML 6.0.2. Disposable HOME/TMPDIR, restricted PATH, no inherited credentials, no real oc/kubectl/pwsh/dotnet in PATH. Full `python -m unittest discover -s openshift/tests -p 'test_*.py'`: 73 discovered, 36 PASS, 37 SKIP, exit 0. Full `python -m unittest discover -s openshift/validation -p 'test_*.py'`: 112 discovered, 96 PASS, 16 SKIP, exit 0. Combined **185 discovered, 132 PASS, 53 SKIP, 0 FAIL**. 86 Bash and 37 sh templates (123 Bash-normalized syntax checks and 37 POSIX sh checks), 14 PowerShell templates (native parser case skipped), five YAML fences/selected six objects and one JSON example; 15 Python sources parsed. Static local link/heading audit: 77 Markdown files, 336 local paths, 74 ordinary ATX heading fragments, zero unresolved, exit 0. Mock/static/local integration only; no real cluster or production operation.

**Next manual milestone:** Actual PowerShell parser and 52 mock cases remain blocked on a trusted isolated runtime; independently review the chapter sets and approve isolated tests, including stateful expansion/restore/fencing where applicable, with platform/storage/app/security/DBRE ownership and environment-specific thresholds and change gates. Rendered navigation and remaining direct URL evidence remain outstanding. Keep existing PR #2 draft; no merge, publication, production operations, automation restart or certification.
