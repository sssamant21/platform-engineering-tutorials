# Governance audit — 2027-01-01 (Eastern Time)

## Scope and decision

Pinned source revision: [`4d2b79cf7dac29e231c7e73e272761f24c742228`](https://github.com/sssamant21/platform-engineering-tutorials/commit/4d2b79cf7dac29e231c7e73e272761f24c742228). Live Pages data was retrieved directly, separately from source verification. The deployment content is not asserted to be generated at the pinned main commit: governance-only commits do not require a rebuild. Platform root build-info refers specifically to the older OpenShift build.

**Publication and internal links: PASS. Overall audit: follow-up required for unverified external links and missing direct policy links on supplemental pages.** No tutorial content, deployment configuration, or branch protection settings changed.

| Check | Result |
|---|---:|
| Baseline reading pages | 463/463 |
| Supplemental lab and runbook pages (outside PE chapter baseline) | 276/276 |
| Homepages and policy pages | 7/7 |
| Total directly verified reading/support pages | 746/746 |
| Unique internal destinations | 1346; all HTTP 200 |
| Distinct internal link fragment targets | 11273; all resolved |
| Baseline pages with direct copyright link | 463/463 |
| External destinations sourced from this repository | 4052 |
| External HTTP reachable | 1150 |
| External exact Git tree verified (not HTTP) | 1768 |
| External unverified | 1134 |
| Confirmed broken external endpoints | 0 |

The combined audit totals 1,305 baseline pages, 276 supplemental pages, 15 home/policy pages, 2,838 internal destinations, 38,930 distinct anchor targets and 5,902 external endpoints (deduplicated across both repositories; per-repository counts overlap). External: 2,108 reachable via HTTP, 1,895 verified against exact pinned Git trees, 1,899 unverified. No confirmed 404/410. Of the unverified, 1,384 had transport failures, 511 HTTP 403, two HTTP 429 and two HTTP 503 at the final recorded attempt; 710 carried historical reachable evidence but not current verification. Every unique endpoint has a recorded disposition; HTTP initial attempt on 4,007 non-tree endpoints, transport retry on 2,679 and a second overlapping retrieval stream with 400 completed before stopping. A bounded 155 transient retries remained uncompleted. Counts are not legal or originality certification.

## Findings

- Required `Tutorial attribution check` remains enabled on main. Latest pinned main run passed; see [controls.json](controls.json). CODEOWNERS and copyright policy present. Force pushes and deletion unchecked. Administrator bypass retained; mandatory independent approval deferred, consistent with owner decision.
- 276 supplemental pages (OpenShift 18 labs + 18 runbooks, Python 120 labs, IaC 120 labs) return HTTP 200 but have no direct copyright-policy link. Recommend consistent direct links on these pages, without implying that missing navigation itself is infringement.
- All 463 baseline chapters present and retained, and all include a direct copyright-policy link; live policy visibly credits Inter.
- No source changes since CODEOWNERS implementation; from the preceding verified publication baseline, repository changes are governance-only. No newly changed tutorial prose or lab source to compare. Existing unchanged material not re-certified.

## Evidence

- [live-routes.csv](live-routes.csv): exact per-route status, title, content SHA-256, page structure, copyright link presence (false on the policy page itself is expected). Scope columns distinguish baseline, supplemental and support.
- [internal-links.csv](internal-links.csv): per-destination HTTP outcome plus distinct anchor counts; aliases are handled by observed final URLs. The retry is reconciled before counts.
- [controls.json](controls.json): pinned source and status-check identifiers, exact review digests, and controls.
- [external-links-01.csv](external-links-01.csv), [external-links-02.csv](external-links-02.csv), [external-links-03.csv](external-links-03.csv), [external-links-04.csv](external-links-04.csv), [external-links-05.csv](external-links-05.csv): unique endpoints with current evidence classification, method, status, prior/retry status and an example source plus source count. Historical DPE outcome is not substituted for current evidence.

## Method and limits

Inventory from the DPE live device-check manifest and PE course homepages' data-lesson entries; the prior PE verified chapter list separates supplemental resources. Static HTML GET, lxml anchor extraction, deduplicated URL resolution, actual GET for internal destinations, HEAD for external URLs with GET on method/error statuses 404/410/405/501. Transport failures were retried with connection close and a bounded time budget; permanent-looking denials remain unverified, not broken. Exact Git trees obtained recursively for pinned repository refs and checked for path/type existence; external URL fragments were not validated. The audit includes HTML links, not all CSS/JS/image asset requests or interactive browser testing. No live labs, code execution, database/cloud/cluster operations, independent legal review, comprehensive new external-corpus similarity search, or production certification. Static HTTP and title/structure verification is not browser visual verification. Copyright/attribution declarations are evidence, not proof of ownership or permission.

Next: retry 1,899 currently unverified unique external endpoints from an authorized network, review content changes when introduced, address PE missing direct policy links, and retain ongoing weekly governance evidence.

