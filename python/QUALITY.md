# Python course quality report

Reviewed December 29, 2026 · [Course directory](README.md) · [Reference inventory](quality/references.csv)

**Educational release with the limitations below.** The beginner route can be followed from Chapter 001 through Chapter 120. The optional engineering labs include simulations and procedures that need their own environments. This review covers the Python track and its entry in the repository directory.

## Evidence

| Check | Result |
|---|---|
| Course structure | All 12 parts, 120 chapters and 120 lab guides appear in the directory. All 119 consecutive chapter pairs have working forward and backward links. Every footer returns to the correct part. Each chapter links to its lab and each lab links back. |
| Markdown | Rendered 289 pages locally with one top-level heading each. All 2,021 local link occurrences resolve, including the part anchors. |
| Markdown references | 4,635 external links including reading lists, covering 691 distinct URLs. Verified all 13 fragment targets. |
| Syntax | Compiled 104 Python files including the checker and 646 Python code blocks. |
| Worked examples | Ran each opening program in Chapters 003–120 in a fresh temporary directory. All 118 matched the printed result after trimming outer whitespace. Also ran all three Chapter 001 programs and checked Chapter 002 virtual environment isolation on Linux. |
| Regression | The rerun on Linux with CPython 3.12.16 passed 3,931 lab tests across 120 chapters and 90 tests across ten general projects. Five Docker tests were skipped. The community library demonstration also matched its transcript. |

## Consolidated reference and navigation audit

The [source audit](quality/source-audit.csv) covers 691 distinct URLs across Markdown citations, the claim register and all 12 part registers. The three count columns record occurrences in each source. Some URLs appear in multiple inventories. Examples of API endpoints, package indexes in installation commands and URLs used as test data are outside this citation count.

- Checked web sources using multiple retrieval methods because some publishers block automated requests. Used the IETF Datatracker for RFC 8725. Verified four CPython implementation files at the 3.12 branch through GitHub. Located the intended topics for all 13 fragment references across the combined inventories. The audit did not test browser scrolling.
- Replaced a redirect with the direct SPDX 2.3.1 page and used the accessible English UK version of Microsoft Learn’s circuit breaker guidance. Retrieval establishes access at review time. It does not establish support for every sentence.
- Matched 3,309 register entries against file paths, line numbers and section or function names. Verified coverage of every second-level lesson and lab heading. A register entry can cover multiple technical statements.
- Rendered all 289 pages locally with Markdown tables enabled. Checked 120 chapter and lab pairings in directory rows, both directions across part boundaries, all footer destinations and reachability from the course directory. The local preview does not simulate the final website theme, browser layout or mobile behavior.

## How to trace an inline citation

The [current citation register](quality/citation-checks.csv) pairs each of the 1,621 numbered citations with its chapter, section, statement, URL and a term to find on that page. Search for the term and read its surrounding paragraph or API entry. Numbers are local to each chapter. Unnumbered links to tutorials and downloads remain separate.

The [placement review](quality/citation-review.csv) tracks all 3,907 numbered links in source revision 91febbf. Of those, 1,604 now have a narrower statement in the same section, 1,149 point to a source used elsewhere in the chapter and 1,154 are retained only as additional reading. The original number identifies the old reference, so several old placements can lead to one current statement. A change in placement does not by itself indicate an incorrect technical statement.

The review used section registers, source text, API names and automated matching to identify relevant passages. The checker verifies citation placement and URLs against the register. A matching term alone cannot prove a technical assertion. The review does not certify every surrounding sentence, reproduce every configuration or validate a complete operational procedure. The numbered references support the behavior described immediately before each number. Exercise thresholds, simulated outcomes, approval gates and recovery sequences require separate evaluation in the intended environment.

## Claim review and runtime evidence

The [claim register](quality/claims.csv) contains **263 checks across all 120 chapters**, with 103 distinct source URLs. Filter by chapter and use the last column to locate the relevant section or term. Every chapter has an example check and a boundary or procedure check. Additional rows document specific corrections. The source explains the underlying behavior. Project policies and local test observations are identified through the examples and regression results. The URL counts for the register and Markdown overlap.

This is a targeted review. A chapter with two checks can contain many more statements. Source coverage remains incomplete for specialist sections, including provider configuration, access policies, recovery and incident procedures. A successful parse or local test does not verify those claims.

| Test group | Passed | Skipped |
|---|---:|---:|
| Extracted lab suites 001–084 | 2,458 | 5 |
| Standalone lab suites 085–120 | 1,473 | 0 |
| General projects | 90 | 0 |
| **Total** | **4,021** | **5** |

See the [lab results](quality/lab-results.csv) for the runner and count per chapter. Counts use test cases, excluding subtests and duplicate runs. They overlap prior reviews. The extracted lab suites ran in separate directories. Project tests used temporary copies. The five Chapter 065 Docker tests for PostgreSQL and Redis were skipped. Chapters 077–079 include 23 successful PostgreSQL cases against a disposable PostgreSQL 16.2 instance on loopback. The Chapter 080 migration smoke test also returned its expected canary row.

### Configuration and procedure checks

- Parsed 62 YAML, 48 JSON, 9 JSON Lines, 12 TOML and 7 INI blocks. All 209 Bash and eight sh blocks passed `bash -n`. Six PromQL expressions parsed without querying a server. These checks leave command execution and platform schema validation separate.
- Inspected 56 workflow templates. The 36 with working directories resolved against the checkout. The other 20 assume materialized lab sources. The 180 Python filename references resolved in those respective locations. Some templates deliberately stop until adapted. No workflow was enabled.
- An earlier review checked 1,893 standard-library import occurrences and bound arguments for 2,289 statically resolvable calls against local Python signatures. This excludes dynamic calls and unsupported signatures. Binding does not check argument values or return types. The final regression reran the suites and did not recount the signature sample.
- Chapter 076 used SQLAlchemy 2.1.10 and SQLite with a forced QueuePool. Holding seven connections exhausted a five-plus-two pool. An eighth timed out using a shortened test wait, then all seven were returned. Chapter 085 used a mocked AWS session and a real botocore Config. No provider requests were sent.

## Corrections

- Distinguished per-lookup space from index storage, tuple immutability from nested object state, and JSON Lines from a single JSON document. Corrected three sample file labels.
- Fixed Chapter 046 so list and object values supplied as engine names yield the documented input error instead of an unhandled exception. Added the missing fiftieth test.
- Corrected coroutine creation, cancellation, grouped failures and queue limits in Chapters 057–059 and 074.
- Corrected SQLAlchemy engine option names, made the AWS three-attempt limit explicit, and clarified when cloud calls may be replayed. Replaced invalid Bash PID placeholders in the profiling lab.
- Restored two shadowed tests by giving distinct names to the rollout and reconciliation checks in Chapter 093 and to negative-cost and total-cost checks in Chapter 100. The checker now detects repeated test names within a class or module.

- Added the Python track to the repository directory, continued the example sequence after Chapter 079 and restored missing return links in Labs 041–119.
- Aligned introductory links with Python 3.12 and clarified the runtime needed for structured concurrency.
- Linked Chapter 072 to the RFC Editor copy of RFC 6750 after an automated request to the IETF page returned 403. The original opened via a second route.
- Matched the references in Chapters 084, 094, 100, 101, 105 and 108 to the dictionary, set and exception behavior used in the exercises.

## Repeat the offline check

In a fresh Python 3.12 virtual environment, run these commands from the repository root.

```sh
python -m pip install markdown-it-py==4.4.0
python python/quality/check_course.py
```

The script checks chapter coverage, duplicate test names, structure, two-way navigation, page reachability, Python syntax, register locations and URL usage counts. It does not execute lesson code or contact external sites. To refresh the inventory, retrieve each linked page, confirm the title and any fragment against the response, review its relevance and record the destination and usage count in the CSV. The Markdown inventory covers explicit links. Update the combined audit when citations change in any register. Sample endpoints and tool configuration values are outside that count.

## Before release

- Review the draft changes and preview navigation on the intended publishing platform. No Python site was deployed or tested in a live browser.
- Check setup instructions on native Windows and macOS before claiming cross-platform validation.
- Treat source relevance as spot-checked. Reachability alone cannot establish every technical claim in the specialist material. Verify provider-specific steps against the chosen versions and run integration, recovery and load exercises in authorized environments before relying on them operationally.
