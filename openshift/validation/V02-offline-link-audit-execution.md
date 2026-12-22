# V02 — Offline Markdown Link Audit Execution and Evidence

**Scope:** `openshift/` only; no cluster connection, credentials, production changes, or Kubernetes track edits. **Status:** Executed offline; see the dated evidence in this worksheet and tracker. Direct external HTTP audit attempted (partial); publication-shaped local preview passed; actual hosted Pages unavailable. See final dated evidence.

## Prerequisites

- Checkout of the *existing* open draft PR #2 head, `docs/openshift-ch010-security-governance`, with the complete repository tree (including `kubernetes/README.md` for cross-track link resolution).
- Python 3.9 or later, Git, and read access to the repository. No pip packages required.
- Verify the current PR head SHA and save it with the evidence. Do not treat an older checkout as current.

## Linux / macOS (from repository root)

```sh
git status --short
git rev-parse HEAD
python3 -m unittest discover -s openshift/validation -p 'test_*.py' -v
python3 openshift/validation/check_relative_links.py --root openshift --check-fragments
```

## Windows PowerShell (from repository root)

```powershell
git status --short
git rev-parse HEAD
py -3 -m unittest discover -s openshift/validation -p 'test_*.py' -v
py -3 openshift/validation/check_relative_links.py --root openshift --check-fragments
```

The unittest discovery command must report the number of tests actually discovered at the checked-out commit. Do **not** use a fixed expected count: additional regression modules and cases have been added since this procedure was first drafted. Verify the discovered module list against `openshift/validation/test_*.py` at the same SHA, and record the actual tests run, skipped, failed and errored. This is an execution requirement, **not** a claim that any tests have passed. The link audit prints the number of Markdown files scanned, local links checked and missing targets. Exit code 0 means the checker found no missing local *file targets or approximate ATX heading fragments within its supported syntax*, not that every Markdown link is valid. Exit code 1 means one or more missing targets; exit code 2 means invalid root. For PowerShell, inspect `$LASTEXITCODE` immediately after each Python invocation.

## Evidence and failure triage

Record UTC timestamp, exact PR head SHA, Python version, OS, both commands and exit codes, unittest summary, Markdown-file count, local-link count, missing-target count, and sanitized failure paths. Keep raw command output out of the repository until reviewed for internal paths or secrets. For each missing link, check whether it is a genuine path defect, a case-sensitive path mismatch, or a cross-track link that requires the repository root to be present. Correct only confirmed defects, then rerun both checks at the **new** commit SHA.

The count is a moving baseline: compare against the test files at the exact checked-out SHA rather than assuming 17 forever. Capture `python3 -m unittest discover` (or `py -3` on Windows) output and ensure discovery did not silently skip either module. The `--root openshift` argument limits Markdown discovery to this track; a relative link to `../kubernetes/README.md` still resolves against the full checkout, so the sibling `kubernetes/` directory must exist, but it must not be edited.

If checkout fails (for example DNS or GitHub connectivity), record the exact error. A connector snapshot may substitute for this offline check only when every OpenShift blob and every referenced local cross-track target is retrieved at the same immutable head and verified against its Git tree. Missing targets or mismatched hashes block that check. Do not infer a pass from partial source retrieval or authored tests.

## Known coverage limitations

This lightweight checker does **not** certify URL availability, rendered fragments/headings, HTML links, shortcut reference links, every nested Markdown construct, or Red Hat 4.22 command semantics. It may produce false negatives and false positives for unsupported Markdown. External documentation and command safety need separate review. A complete pass is **documentation QA only**, not lab-tested, independently reviewed, or production-approved.

## Acceptance

1. Record actual PASS, FAIL and SKIP counts at a recorded SHA. Skipped runtime-dependent suites remain open validation gates.
2. Complete checkout or verified scoped snapshot used; zero *confirmed* broken local file targets, with exceptions documented.
3. Any fixes committed on the existing draft PR branch and rerun at its new head.
4. Independent review of unresolved links and known parser limitations.

Related: [V01 validation gates](V01-documentation-security-and-runtime-evidence-gates.md), [progress tracker](../PROGRESS-TRACKER.md).

## 2026-12-21 — Reference destination and rendered navigation audit

Pinned source: `681983bd82fad4cd35e11f2abbcf129f0e5b0c2b` (existing draft PR #2); 92 OpenShift blobs and eight read-only linked Kubernetes blobs matched the Git tree. Only OpenShift sources are edited. The original 118 distinct HTTP(S) URLs were enumerated from actual Markdown links in chapters, labs and runbooks, excluding command examples and the historical tracker. Browser-independent external retrieval initially returned 74 topic/product pages (including one incorrect API label/destination), 37 product-index rewrites and seven errors. Direct HTTPS probing with certificate verification in this executor returned HTTP 403 for a Red Hat URL; this is not evidence of a broken public destination. Search retrieval is not equivalent to a live authenticated browser or HTTP status check.

The audit normalizes 35 original URLs to version-specific destinations, consolidating two already-referenced destinations (118 → 116 distinct). Localized Red Hat navigation is intentional where retrieval returned the English topic text. Six additional original URLs had exact 4.22 topic evidence in the official search index even though direct retrieval rewrote to the product index. The release-4.22 `oc auth can-i` implementation was retrieved through the GitHub connector, not through a browser; the connector blob confirms the denied authorization exit path. The upstream Kubernetes CSI fragment has matching section content but its exact live browser anchor remains untested. Supplementary upstream and database documentation is not a promise of installed-version compatibility.

**Evidence categories (116 final distinct URLs):** 98 topic retrievals (including localized fallback and verified CSI section text), 5 official monitoring contents clicks, 12 exact official search-index destinations (6 replacements and 6 retained), 1 GitHub source-blob retrieval. All have topic/source evidence; none has been asserted as fully direct-HTTP/browser-verified. The general OCP 4.22 landing page is intentionally retained. Exact HTTP redirect/fragment behavior, publication-renderer differences and external URL availability must still be checked in an approved network environment.

### Exceptions and corrections

IDs below are the original URLs' lexically sorted positions, not tests or chapter numbers. This records each originally rewritten/errored destination and the two topic/language corrections; the remaining originally retrieved URLs were retained.

| ID | Initial result | Follow-up evidence | Final destination | Topic |
| --- | --- | --- | --- | --- |
| 6 | retrieval error | official 4.22 monitoring table of contents click | `https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/configure-monitoring_specifying_how_a_service_is_monitored` | Specifying how a service is monitored |
| 7 | retrieval error | official 4.22 monitoring table of contents click | `https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/discover-monitoring_understanding_the_monitoring_stack` | Understanding the monitoring stack |
| 8 | retrieval error | official 4.22 monitoring table of contents click | `https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/observe-monitoring_querying_metrics_for_user_defined_projects_with_mon_dashboard` | Querying metrics for user-defined projects with monitoring dashboard |
| 9 | retrieval error | official 4.22 monitoring table of contents click | `https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/observe-monitoring_searching_alerts_silences_and_alerting_rules` | Searching alerts, silences and alerting rules |
| 10 | retrieval error | official 4.22 monitoring table of contents click | `https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.22/secure-monitoring_granting_users_permission_to_configure_monitoring_for_user_defined_projects` | Granting users permission to configure monitoring for user-defined projects |
| 12 | index rewrite | official indexed exact topic | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/architecture/architecture` | OpenShift Container Platform architecture |
| 13 | index rewrite | official search index; direct retrieval rewrote to product index | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/networking_operators/index` | Networking Operators (Cluster Network Operator) |
| 14 | index rewrite | official indexed exact topic | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/ovn-kubernetes_network_plugin/about-ovn-kubernetes` | About the OVN-Kubernetes network plugin |
| 15 | index rewrite | official search index; direct retrieval rewrote to product index | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html-single/storage/index` | Storage (non-graceful node shutdown / out-of-service taint) |
| 16 | index rewrite | official indexed exact topic | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/web_console/web-console` | Accessing the web console |
| 17 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/architecture/architecture-installation` | Chapter 3. Installation and update |
| 18 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/building_applications/deployments` | Chapter 7. Deployments |
| 19 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/building_applications/projects` | Chapter 2. Projects |
| 20 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/cli_tools/openshift-cli-oc` | Chapter 2. OpenShift CLI (oc) |
| 21 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/config_apis/clusterversion-config-openshift-io-v1` | Chapter 7. ClusterVersion [config.openshift.io/v1] |
| 22 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/config_apis/config-apis` | Chapter 1. Config APIs |
| 23 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/extensions/architecture` | Chapter 2. Architecture |
| 24 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/ingress_and_load_balancing/routes` | Chapter 1. Routes |
| 25 | index rewrite | official indexed exact topic | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/machine-config-index` | Machine configuration overview |
| 26 | index rewrite | official search index; direct retrieval rewrote to product index | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_configuration/machine-config-node-disruption_machine-configs-configure` | Using node disruption policies to minimize disruption from machine config changes |
| 27 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/machine_management/applying-autoscaling` | Chapter 7. Applying autoscaling to an OpenShift Container Platform cluster |
| 28 | index rewrite | official indexed exact topic | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/machine_management/overview-of-machine-management` | Overview of machine management |
| 29 | index rewrite | official search index; direct retrieval rewrote to product index | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/metadata_apis/metadata-apis` | Metadata APIs (Event) |
| 30 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/network_apis/network-apis` | Chapter 1. Network APIs |
| 31 | index rewrite | official search index; direct retrieval rewrote to product index | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/networking_overview/index` | Networking overview |
| 32 | index rewrite | official search index; direct retrieval rewrote to product index | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/node_apis/node-v1` | Node [v1] (nodeInfo) |
| 33 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/controlling-pod-placement-onto-nodes-scheduling` | Chapter 4. Controlling pod placement onto nodes (scheduling) |
| 34 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/overview-of-nodes` | Chapter 1. Overview of nodes |
| 35 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/nodes/working-with-nodes` | Chapter 6. Working with nodes |
| 36 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/nodes/working-with-pods` | Chapter 2. Working with pods |
| 38 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operators/operator-reference` | Chapter 6. Cluster Operators reference |
| 39 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/operators/understanding-operators` | Chapter 2. Understanding Operators |
| 41 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/security_and_compliance/seccomp-profiles` | Chapter 17. Configuring seccomp profiles |
| 42 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/security_apis/serviceaccount-v1` | Chapter 10. ServiceAccount [v1] |
| 44 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/gathering-cluster-data` | Chapter 5. Gathering data about your cluster |
| 45 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/troubleshooting` | Chapter 7. Troubleshooting |
| 46 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/validation_and_troubleshooting/validating-an-installation` | Chapter 1. Validating an installation |
| 47 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/schedule_and_quota_apis/appliedclusterresourcequota-quota-openshift-io-v1` | Chapter 2. AppliedClusterResourceQuota [quota.openshift.io/v1] |
| 48 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/disconnected_environments/updating-a-cluster-in-a-disconnected-environment` | Chapter 12. Updating a cluster in a disconnected environment |
| 49 | retrieval error | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/schedule_and_quota_apis/schedule-and-quota-apis` | Chapter 1. Schedule and quota APIs |
| 50 | topic mismatch / language | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage_apis/volumesnapshotcontent-snapshot-storage-k8s-io-v1` | Chapter 15. VolumeSnapshotContent [snapshot.storage.k8s.io/v1] |
| 51 | index rewrite | topic retrieval (localized navigation) | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/support/getting-support` | Chapter 3. Getting support |
| 52 | index rewrite | topic retrieval and SNO recovery text | `https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/performing-a-cluster-update` | Performing a cluster update |
| 53 | index rewrite | official indexed exact topic | `https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/web_console/using-dashboard-to-get-cluster-info` | Using the OpenShift Container Platform dashboard to get cluster information |
| 93 | topic mismatch / language | topic retrieval (localized navigation) | `https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/storage_apis/persistentvolume-v1` | Chapter 5. PersistentVolume [v1] |
| 95 | retrieval error | GitHub connector; blob 3b5261c2596819c34c4913b5943975ac28aec953; browser retrieval unavailable | `https://github.com/openshift/oc/blob/release-4.22/vendor/k8s.io/kubectl/pkg/cmd/auth/cani.go` | release-4.22 kubectl can-i implementation |

The original indexed storage guide explicitly covers non-graceful node shutdown; the new single-node update citation explicitly describes the unsupported etcd recovery case. Neither is authorization to perform recovery, detach volumes or downgrade a cluster. See Chapters 008, 014 and 015 for the respective owner and approval gates.



### Rendered navigation evidence

For the offline preview, Pandoc 3.1.11.1 was invoked as `pandoc --from=gfm --to=html5 <source.md>` separately for every OpenShift Markdown file and the eight pinned local Kubernetes targets. A local standard-library HTML parser collected each rendered anchor href and element ID, decoded URL paths/fragments, resolved relative targets against the source directory (directory links resolve to README.md), and checked Markdown fragments against their target's rendered IDs. Both rendering and parsing ran with an empty disposable HOME and allowlisted PATH; no network assets or actual Pages deployment were used.

Final execution: 77 OpenShift Markdown pages rendered, 1265 local anchor references (including 917 fragment checks), zero unresolved targets, zero render warnings; exit 0. The separate static checker reported 511 local links and 169 approximate heading fragments, zero unresolved; exit 0. Counts differ because the renderer recognizes additional Markdown syntax, including automatic links and reference links; these are not two independent live-site tests. No actual browser layout, asset loading, published-site routing or GitHub Pages theme/Jekyll processing was tested.


## 2026-12-21 — Educational publication preparation: direct HTTP and preview

Pinned OpenShift draft source `4b09502ffdc11199c17a13b273dd1c7f453f10be`; main `d6df882b7dd64c8ef1998d1d7a689f8ed5cd7f7b`. All 93 OpenShift blobs matched the tree. Inventory extracted distinct HTTPS hrefs from the rendered 77 Markdown pages, including historical validation/track references; only public documentation and GitHub URLs were requested. HTTP GET followed up to eight redirects with a 30 s timeout, checked response status and HTML title, and checked each fragment against `id`/`name` in the returned HTML. No authentication, credentials, cluster access, or external reviewer contact.

| Scope | Distinct HTTPS URLs | HTTP 200 | HTTP 403 | Timeout (curl exit 28, no HTTP code) |
| --- | ---: | ---: | ---: | ---: |
| Chapters, labs and runbooks | 116 | 24 | 84 | 8 |
| All rendered OpenShift pages including evidence | 165 | 33 | 108 | 24 |

All 132 non-200 URLs target `docs.redhat.com`; 403 pages report `Site Unavailable`. None returned a conclusive missing-document 404; do not classify 403/timeouts as broken destinations or as a PASS. All 33 non-Red-Hat URLs returned 200, three redirects observed, all three external fragment targets verified, no empty/404 title among successful fetches. Existing version-specific topic/source evidence for all 116 canonical URLs remains intact (see previous matrix). Web retrieval independently reached the official OCP 4.22 product index and exact localized topics for update preparation, control plane backup/restore, OADP and RBAC; three English topic URLs were rewritten to the product index by retrieval. This is corroboration, not direct HTTP reachability or universal browser validation. Retain topic-exact localized canonical links; recheck on an approved network or obtain explicit educational release disposition.

Public repository metadata reports `has_pages=false`, visibility public; direct GET of the expected project Pages OpenShift directory returns HTTP 404. No committed workflow; connector Pages-settings endpoint rejected (400), unauthenticated Pages API 404. No actual Pages configuration or deployment was performed. The only scoped publication candidate with no repository-wide change is GitHub Markdown via explicitly authorized PR promotion. A hosted OpenShift-only Pages site needs separate scope approval.

Publication-shaped local preview: Pandoc 3.1.11.1 standalone GFM HTML, source Markdown links converted to relative `.html`, README mapped to `index.html` beneath `/platform-engineering-tutorials/openshift/`; cross-track links converted to pinned GitHub source URLs (18 links, eight read-only targets, no copied Kubernetes material); nine linked Python source files copied as inert downloads. Added an educational/not-production-certified banner to every preview page. No remote assets. Parsed all 77 pages and checked local href targets and IDs: 1263 local references, 918 fragments, zero unresolved and zero render warnings; exit 0. Temporary HTTP server bound only to loopback returned exact bytes for all 86 files (77 HTML + nine Python) and HTTP 200 for the directory landing page; exit 0. The browser executable could not start (missing Chromium binary); no browser layout/theme or deployed Pages result claimed. No generated HTML committed; existing chapters remain canonical.


## 2026-12-21 — OpenShift-only publishing source authorization

After the candidate checks, the owner explicitly authorized educational publication with the recorded limitations (live cluster labs and independent review deferred; direct Red Hat HTTP limitation accepted) and an OpenShift-only Pages site. The generated site branch `openshift-pages` is the approved source; publish its root with `.nojekyll`, a minimal root entry and only the rendered OpenShift pages plus linked inert source files. Retain `main/openshift/` as the canonical source only; do not include or copy sibling track content. Cross-track hyperlinks reference immutable GitHub source paths. A local build and a published website are separate; verify the branch, Pages configuration and live HTTP response before making a hosted-availability claim. No ongoing workflow or source-root deployment is authorized.
