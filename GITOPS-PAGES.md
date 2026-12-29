# GitOps Pages integration

The [combined preview](https://github.com/sssamant21/platform-engineering-tutorials/tree/5baf3f2403a6f6c4ce002adeb11ada9d75b3c001) adds GitOps alongside Kubernetes and OpenShift. It is a static GitHub branch snapshot, separate from the public site. This supplements the earlier [source audit](gitops/READINESS.md). The original baseline subsequently shipped through [PR #6](https://github.com/sssamant21/platform-engineering-tutorials/pull/6). See the [final cross-chapter audit](gitops/READINESS.md#final-cross-chapter-audit) for the later review candidate. The inputs and results below describe the original preview.

## Inputs and scope

- GitOps content revision `129b016a22bcfa42215c6c6fe75f24e7f709bb78`
- Pages base `openshift-pages` at `fee69b55c2ab10bdb7294c5b132ecd88ee96a8e7`
- Source baseline `main` at `e442e9be0a0a3c882e185750ea802cb968a7f682`
- Generated candidate `5baf3f2403a6f6c4ce002adeb11ada9d75b3c001`

The candidate modifies the landing page and adds 121 files under gitops/. It retains the OpenShift build metadata and both existing track directories. Existing track navigation still goes through the platform home page. The GitOps headers link to both tracks. The template reuses the Kubernetes stylesheet and renders the course's 16 flowcharts as local SVGs with expandable source text.

## Verification on 2026-12-28

| Track | Chapters | HTML pages | Result |
|---|---:|---:|---|
| Kubernetes | 105 | 132 | 147 files byte-identical to the snapshot |
| OpenShift | 18 | 77 | 86 files byte-identical to the snapshot |
| GitOps | 100 | 103 | All chapters, curriculum index, tracker and readiness report |
| Platform home | — | 1 | All three tracks linked |
| **Total** | **223** | **313** | **12,003 local links and asset references resolved** |

The build checked each chapter against its own index, one main heading per HTML file, relative destinations and HTML fragments. A loopback HTTP server returned matching content for 356 files and four directory routes under the project prefix. All 30 SVG assets parsed. All 122 changed files matched the candidate commit. No existing track path changed in the Git diff.

Chromium was unavailable during the original preview. The later review candidate passed mobile and desktop layout checks. The optional GITOPS_CHROMIUM environment variable selects a local Chromium executable for the browser test. The reference inventory and live lab limitations remain in the [GitOps tracker](gitops/VALIDATION.md).

## Rebuild and check

Use a clean source checkout, a trusted Pages export, Python 3.11+, lxml, PyYAML, Pandoc 3 and Graphviz. The original preview used Pandoc 3.1.11.1. Use fresh sibling directories. For an exact preview, use the listed content revision for source links. For an approved publication, use the merged source revision and latest Pages base.

```bash
set -euo pipefail
git fetch origin openshift-pages
mkdir ../pages-base
git archive origin/openshift-pages | tar -x -C ../pages-base
python gitops/check_gitops.py
python scripts/build_gitops_pages.py ../pages-base ../pages-preview "$(git rev-parse HEAD)"
python scripts/check_gitops_preview.py ../pages-preview
```

With Playwright for Python and its Chromium browser installed, run the additional checks for missing images, page width and heading count at 390 and 1440 pixels.

```bash
python scripts/check_gitops_preview.py ../pages-preview --browser
```

Inspect representative tables, source links, code scrolling and diagram readability. This builder writes only a new output directory. It does not deploy. After approval, refresh against the latest site and review only index.html and gitops/ for publication. Preserve .nojekyll and unrelated site files. Verify the published revision, all three track indexes and chapter routes after deployment. For rollback, revert the specific site publication commit without overwriting later track updates.

## Responsive layout checks

The GitOps builder applies the diagram layout to newly rendered chapters. After rebuilding Kubernetes or OpenShift, run the layout preparation on a separate combined export before publishing. Review the diff to ensure only intended tracks changed. The preparation step is safe to repeat.

```bash
python scripts/prepare_tutorial_layout.py ../pages-preview
python scripts/check_gitops_preview.py ../pages-preview
python scripts/check_tutorial_viewports.py ../pages-preview
```

Use Playwright for Python with Chromium installed or set GITOPS_CHROMIUM to its executable. The viewport check serves the export on loopback and inspects all 223 chapter pages at 1440 × 900, 390 × 844 and 320 × 740 CSS pixels. It expands details, checks visible navigation and anchors, and scrolls tables, code and diagrams to their horizontal limit. Inspect representative diagrams and navigation manually as well. After deployment compare the live responses with the approved export, including stylesheets and SVGs. Browser emulation does not cover physical devices or all browser engines.
