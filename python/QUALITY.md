# Python course quality report

Reviewed December 29, 2026 · [Course directory](README.md) · [Reference inventory](quality/references.csv)

**Ready for editorial review as a Markdown course.** The beginner route can be followed from Chapter 001 through Chapter 120. The optional engineering labs include simulations and procedures that need their own environments. This review covers the Python track and its entry in the repository directory.

## Evidence

| Check | Result |
|---|---|
| Course structure | All 12 parts, 120 chapters and 120 lab guides appear in the directory. All 119 forward links resolve. Each chapter links to its lab and each lab links back. |
| Markdown | Parsed 289 pages with one top-level heading each. All 1,660 local link occurrences resolve, including the part anchors. |
| Markdown references | 127 linked citations, 85 distinct URLs. All retrieved successfully and all 11 URL fragments matched a destination ID or name. |
| Syntax | Compiled 104 Python files including the checker and 646 Python code blocks. |
| Worked examples | Ran each opening program in Chapters 003–120 in a fresh temporary directory. All 118 matched the printed result after trimming outer whitespace. Chapters 001 and 002 cover first steps and installation. |
| Regression | All 90 tests in ten general projects and 1,473 tests in the Chapter 085–120 lab projects passed on CPython 3.12.16 on Linux. The community library demonstration also matched its transcript. |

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

- Parsed 62 YAML, 48 JSON, 9 JSON Lines, 12 TOML and 7 INI blocks. All 209 Bash blocks passed `bash -n`. These checks leave command execution and platform schema validation separate.
- Inspected 56 workflow templates. The 36 with working directories resolved against the checkout. The other 20 assume materialized lab sources. The 180 Python filename references resolved in those respective locations. Some templates deliberately stop until adapted. No workflow was enabled.
- Checked 1,893 standard-library import occurrences and bound arguments for 2,289 statically resolvable calls against local Python signatures. This excludes dynamic calls and unsupported signatures. Binding does not check argument values or return types.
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

The script checks the two review inventories for chapter coverage, duplicate test names, structure, local links, Python syntax and changes to the citation inventory. It does not execute lesson code or contact external sites. To refresh the inventory, retrieve each linked page, confirm the title and any fragment against the response, review its relevance and record the destination and usage count in the CSV. The inventory covers explicit Markdown references. Sample endpoints and tool configuration values are outside that count.

## Before release

- Review the draft changes and preview navigation on the intended publishing platform. No Python site was deployed or tested in a live browser.
- Check setup instructions on native Windows and macOS before claiming cross-platform validation.
- Treat source relevance as spot-checked. Reachability alone cannot establish every technical claim in the specialist material. Verify provider-specific steps against the chosen versions and run integration, recovery and load exercises in authorized environments before relying on them operationally.
