# GitOps release verification

The December 29, 2026 audit compared source `61e18a7` with Pages `2390912`. All 121 rebuilt GitOps files matched their published Git blob IDs, including 103 HTML pages, 16 SVG diagrams, the stylesheet and the citation inventory. This comparison covers the Pages branch. It does not establish the public CDN state. The new Chapter 019 clarification and additional checker rules in this review are separate from that comparison.

## Regression results

| Area | Observed result |
|---|---|
| Structure | 100 chapter titles, 20 modules, 939 internal Markdown links including 298 footer links, 287 explicit chapter labels checked. No duplicate rendered IDs. |
| Static checks | 602 Bash, 391 YAML, 119 Python and 30 JSON blocks passed the repository checks. GitLab reference tags received composition checks. The Helm template needs a rendering tool. The additional checker rejects repeated scalar keys with identical tags and spelling. Three malformed fixtures failed as expected. |
| Examples | 85 tests in 20 foundational suites passed using the repository block extractor in isolation. Delivery fixtures included 14 mock build flows and seven rollout cases. Capstone decision checks included all 1,024 score combinations. |
| Dependencies | Inspected 218 CI job mappings in 58 chapters. The 16 dependencies outside the individual blocks occur in Chapters 012, 016, 018, 019, 020 and 087. Review the surrounding pipeline, included files and the trusted collector. Run GitLab CI Lint on the expanded configuration before execution. |
| Sources | All 1,595 chapter citation occurrences matched the inventory of 591 URLs. The web reader returned content for 579. GitHub confirmed ten files and sampled two directories. This measures retrieval, not claim accuracy or fragment behavior. All 126 historical commit targets in the supporting reports resolved. |
| Combined preview | The local checker validated 313 HTML pages, 12,152 internal link and asset references, 356 HTTP files and four directory routes. Kubernetes and OpenShift inputs were unchanged. The GitOps preview included 445 scrollable tables and 16 parseable SVGs. |

## Outstanding checks

The supplemental GitLab chart index, Runner 0.96.0 archive and Argo CD 10.20.14 archive could not be retrieved in this pass. Recheck versions and checksums before use. The local Chromium launcher lacked its executable. Repeat the mobile and desktop checks in [the publication guide](GITOPS-PAGES.md) on a browser-equipped runner. This pass did not repeat the full native schema, Helm, provider or Prometheus suites. The [readiness report](gitops/READINESS.md) records the earlier evidence and operational limitations. Live cloud, cluster, recovery and independent acceptance remain open.
