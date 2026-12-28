# GitOps publication readiness

**2026-12-28 · 100 chapters · 20 modules**

**Decision — ready for editorial and staging-site review.** The source checks passed. Keep the tutorials on the review branch until publication is approved. The repository landing page lists Kubernetes and OpenShift. GitOps still needs site integration and a preview build that preserves both existing tracks. No production system, live lab or individual graduation is certified by this audit.

[Curriculum](README.md) · [Chapter evidence](VALIDATION.md) · [Reference inventory](references.csv)

## Scope and corrections

The audit covers the GitOps track at baseline `9e78dfc72daa1c6f8e156f6fbb08cf6ed9568132` plus the corrections in this change. It does not regrade the other tracks.

- Linked all 20 modules from the index and matched the Chapter 005 title to its full heading. Every chapter now links to the index and its available neighbors. Added contextual chapter links and formatted example endpoints and service identities as code to prevent unintended links.
- Clarified the boundaries between branch-tracking demonstrations, pinned capstone releases, shared demo environments and dedicated recovery fixtures. The shared release contract uses the same chart inputs, named Service port, probes and workload identity across Chapters 096–098.
- Updated the Argo CD resource health references in Chapters 036 and 039, the OpenFeature introduction in Chapter 059 and the Gateway API introduction in Chapters 073 and 078.
- Checked selected technical claims against upstream documentation, including GitLab direct push permissions, Terraform provider locks, Argo CD Helm release names, Kubernetes eviction limits, PostgreSQL writer isolation and multi-window SLO alerts. This was a targeted consistency review. The URL inventory does not establish claim-by-claim support.

## Reproducible offline checks

Run `python gitops/check_gitops.py` from the repository root with Python 3.11 or later, Pandoc 3, Bash, lxml and PyYAML. The checker renders Markdown locally and parses examples without running tutorial workloads. It verifies the external URL inventory against rendered links without sending network requests.

| Check | Result |
|---|---|
| Index and tracker | 100 unique files, matching first headings and reviewed rows |
| Chapter navigation | 298 footer destinations, including 100 index returns and 198 adjacent chapter links |
| Local targets | All Markdown paths and internal fragments resolved in the Pandoc GFM render |
| Bash | 595 blocks passed syntax checks |
| Python | 118 parsed, including two Chapter 008 method fragments in class context |
| JSON | 30 parsed, including the Chapter 033 object member in a wrapper |
| YAML | 391 parsed, including composition of the Chapter 018 GitLab-specific tag |
| Helm | Chapter 097’s Go template excluded from raw YAML parsing. Native rendering remains pending |

These checks do not perform cluster admission, provider validation, GitLab CI Lint, browser testing or semantic validation of every code language. Pandoc output can differ from the deployed site.

## Additional regression evidence

Separately ran the reviewed Python examples from Chapters 093–100 in an isolated local process. Verified the Chapter 096 project rules against the Chapter 097 Application with a synthetic commit. Substituted fixture values into the Deployment and Service, ran the Chapter 097 verifier and compared the Deployment with Chapter 098. The staging report advanced to review while fresh and stopped after expiry.

- Rechecked 3,600 capacity combinations and all 512 category combinations in each of Chapters 095 and 100.
- Rechecked all 1,024 final gate combinations. The Chapter 099 timeline passed at a two-minute recovery gap and blocked graduation at seven minutes against a five-minute target.

## Reference coverage

The final chapters contain 1,403 external link occurrences across 576 distinct URLs. The inventory records the check method for each URL. Source retrieval is a point-in-time check. It does not test every browser redirect, external anchor or version-specific behavior.

| Method | Distinct URLs | Limitation |
|---|---:|---|
| Web reader | 560 | Retrieved source content, including replacement destinations |
| GitHub file | 10 | Retrieved the referenced file at its specified ref through GitHub |
| GitHub directory sample | 2 | Confirmed one representative child file per directory |
| Provider source | 4 | Registry pages returned a JavaScript shell. Checked corresponding upstream provider documentation instead |

## Remaining publication gates

1. Build a private preview with GitOps in the landing page and site navigation. Check all chapter routes, module anchors, code blocks, diagrams and links in the actual site renderer. Check existing Kubernetes and OpenShift routes for regressions.
2. Review the per-chapter limitations in the tracker. Verify native tools, provider and controller versions, delegated identity, admission, secret rotation, paging, canary rollback, data restore, writer fencing and regional recovery in approved environments. Keep unexecuted items explicitly pending.
3. Obtain editorial and publication approval for the exact revision and any accepted limitations. Deploy only after approval, then verify the published routes. Keep operational acceptance separate from publication.
