# Kubernetes curriculum quality audit

**25 December 2026 · 105 chapters · 21 parts · Draft PR #3**

**Recommendation — Suitable for educational release as a reviewed draft with the limitations below.** Full operational qualification and independent acceptance remain open. No publication, production approval or candidate qualification follows from this audit.

The audit started at [675fcfc](https://github.com/sssamant21/platform-engineering-tutorials/commit/675fcfc06a54112fbd59537a8b2df282698cd98e). Scope includes the repository entry point and the Kubernetes track. OpenShift content and deployment workflows are outside this review. The [validation tracker](PROGRESS-TRACKER.md) records chapter-level evidence and outstanding work.

## Findings and repairs

- Added consistent previous, index and next navigation with appropriate first and last chapter boundaries. Replaced plain-text transitions in Chapters 038–066. Linked all roadmap entries and aligned titles for Chapters 001, 030 and 031 with their lessons.
- Updated Gateway API, External Secrets, AWS Load Balancer Controller and EKS guide destinations in Chapters 029, 037, 078 and 080.
- Identified four Helm templates in Chapters 038 and 040 as Go templates. The two Chapter 039 strategic merge patches need their base Deployment. Checking those patches as complete objects would report missing selectors incorrectly.
- Checked the final capstone dependencies across Chapters 101–105. The static web probe and PostgreSQL transaction probe are separate. The database reference design needs three eligible zones. A canary placement check cannot qualify a control-plane upgrade. The assessment preserves these distinctions.

## Regression results

| Check | Result | Boundary |
|---|---|---|
| Curriculum and navigation | 105 numbered headings in sequence, 21 parts, three matching chapter lists, 715 internal links resolved | Local Markdown paths and linked heading fragments, before site generation |
| External references | 585 distinct chapter HTTPS destinations screened | Page retrieval or upstream project files, including redirect checks. No claim of permanent availability or fresh verification of every technical assertion |
| YAML | 202 standalone blocks parsed | 219 strict Kubernetes 1.34 schema checks including two base-plus-patch checks. 29 objects outside the schema set and 35 other YAML documents received parsing only |
| Shell and Python | 40 Bash syntax checks and 13 Python syntax checks passed | Syntax checks do not execute lab commands |
| Final assessment | 16 exercises, nine domains, 100 points, 2,424 synthetic decision cases passed | No candidate was assessed |
| Code preservation | All 105 chapters retained their fenced example bodies | Only template language labels changed within fences |

The external screen covered chapter links, excluding URLs embedded in executable examples. For GitHub pages unavailable to the web reader, project files were retrieved directly from the Traefik chart, Kubernetes autoscaler and CloudNativePG repositories. The two stable PyTorch links were followed to versioned help pages. This is a destination screen, not a browser test of every anchor or a source-by-source technical certification.

## Repeat the offline checks

Run from the repository root with Python 3.12 and Bash in a disposable environment. The [checker](check_curriculum.py) parses Markdown, checks the curriculum and internal links, checks assessment allocations, parses YAML and Python, validates recognized Kubernetes objects and invokes Bash in syntax-only mode. The schema target is a regression baseline, not a deployment recommendation.

```bash
python -m pip install markdown-it-py==4.4.0 PyYAML==6.0.3 kubernetes-validate==1.37.0
python kubernetes/check_curriculum.py
```

The external screen, fenced-body comparison and exhaustive scoring run were separate audit steps. The checker reports documents outside its schema set and performs a limited named-container merge only for the two Chapter 039 examples. It does not render Helm or Kustomize, contact cloud accounts or execute chapter code.

## Release conditions and open work

1. Keep the draft status, lab safety boundaries, cloud cost warnings and evidence limitations visible. All 105 first content reviews are recorded. Zero chapters have final lab acceptance.
2. Before claiming runtime qualification, execute outstanding Windows and PowerShell workflows, render charts and overlays, validate vendor CRDs and test the documented cluster, network, storage, security, recovery and upgrade paths. The 1,555 PowerShell fences were inventoried. This audit did not rerun them all. SQL, PromQL and Mermaid execution or rendering were not requalified across the series.
3. Obtain independent review and record exceptions against exact revisions. A prior isolated test applies only to its recorded environment.
4. Before a public release, review the generated website, navigation, links and preservation of existing site routes. Obtain release approval separately. Verify live URLs after deployment.
