# Python course quality report

Reviewed December 29, 2026 · [Course directory](README.md) · [Reference inventory](quality/references.csv)

**Ready for editorial review as a Markdown course.** The beginner route can be followed from Chapter 001 through Chapter 120. The optional engineering labs include simulations and procedures that need their own environments. This review covers the Python track and its entry in the repository directory.

## Evidence

| Check | Result |
|---|---|
| Course structure | All 12 parts, 120 chapters and 120 lab guides appear in the directory. All 119 forward links resolve. Each chapter links to its lab and each lab links back. |
| Markdown | Parsed 289 pages with one top-level heading each. All 1,648 local link occurrences resolve, including the part anchors. |
| External references | 127 linked citations, 85 distinct URLs. All retrieved successfully and all 11 URL fragments matched a destination ID or name. |
| Syntax | Compiled 104 Python files including the checker and 646 Python code blocks. |
| Worked examples | Ran each opening program in Chapters 003–120 in a fresh temporary directory. All 118 matched the printed result after trimming outer whitespace. Chapters 001 and 002 cover first steps and installation. |
| Regression | All 90 tests in ten general projects and 1,471 tests in the Chapter 085–120 lab projects passed on CPython 3.12.16 on Linux. The community library demonstration also matched its transcript. |

The regression used separate temporary project copies, unittest discovery and pytest for the reading goal project. Counts overlap earlier chapter reviews. Tests embedded only in Markdown are outside this regression count.

## Corrections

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

The script checks structure, local links, Python syntax and changes to the citation inventory. It does not execute lesson code or contact external sites. To refresh the inventory, retrieve each linked page, confirm the title and any fragment against the response, review its relevance and record the destination and usage count in the CSV. The inventory covers explicit Markdown references. Sample endpoints and tool configuration values are outside that count.

## Before release

- Review the draft changes and preview navigation on the intended publishing platform. No Python site was deployed or tested in a live browser.
- Check setup instructions on native Windows and macOS before claiming cross-platform validation.
- Treat source relevance as spot-checked. Reachability alone cannot establish every technical claim in the specialist material. Verify provider-specific steps against the chosen versions and run integration, recovery and load exercises in authorized environments before relying on them operationally.
