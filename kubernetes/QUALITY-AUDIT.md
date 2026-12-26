# Kubernetes curriculum quality audit

**26 December 2026 · 105 chapters · 21 parts · Educational draft**

**Recommendation — Ready for release review.** All chapters completed documentation review. None has final lab acceptance. Use disposable environments and obtain authorization before provisioning infrastructure, incurring cloud charges or testing failures. The [progress tracker](PROGRESS-TRACKER.md) keeps lab acceptance separate from editorial progress.

## Section reports

The [reviewed chapter snapshot](https://github.com/sssamant21/platform-engineering-tutorials/tree/9c6a8d12f17ef96349747b55f09b8eab702cdce2/kubernetes) contains the following reports. Each lists corrections, checks, limitations and links to the chapter sections. Local denotes exercise design, assessment rules or other course material. Start with the [chapter index](README.md) or [master plan](MASTER-PLAN.md).

| Chapters | Topics | Section links |
|---|---|---:|
| [001–010](REVIEW-001-010.md) | Fundamentals and installation | 154 |
| [011–020](REVIEW-011-020.md) | API resources and workloads | 198 |
| [021–030](REVIEW-021-030.md) | Scheduling and networking | 215 |
| [031–040](REVIEW-031-040.md) | Storage and configuration | 161 |
| [041–050](REVIEW-041-050.md) | Security and node operations | 167 |
| [051–060](REVIEW-051-060.md) | Availability and monitoring | 168 |
| [061–070](REVIEW-061-070.md) | Troubleshooting and autoscaling | 194 |
| [071–080](REVIEW-071-080.md) | Recovery and Amazon EKS | 201 |
| [081–090](REVIEW-081-090.md) | Azure AKS and Google GKE | 205 |
| [091–100](REVIEW-091-100.md) | GitOps and platform operations | 210 |
| [101–105](REVIEW-101-105.md) | Capstones and assessment | 126 |

## Lab evidence and publication readiness

The [lab records](PROGRESS-TRACKER.md#lab-records) cover all 105 chapters in 11 batches. The course remains an educational draft. No chapter has full operational acceptance.

| Evidence | Decision |
|---|---|
| [Networking](LAB-021-030.md) and [tenant governance](LAB-091-100.md) | Chapters 026, 030, 093 and 095 observed successful requests where isolation was expected. The lab networks lacked policy enforcement. Repeat both allowed and denied traffic tests with an enforcing CNI before accepting isolation. |
| [Fundamentals](LAB-001-010.md), [workloads](LAB-011-020.md), [storage](LAB-031-040.md) and [security](LAB-041-050.md) | Retain the Linux lab substitutions and the outstanding Windows, storage, identity and upgrade checks in the published records. |
| [Monitoring](LAB-051-060.md) and [scaling](LAB-061-070.md) | Chapter 058 recorded both firing and resolution at a local receiver. External delivery and receiver outages remain open. Chapters 066 and 070 recovered to one Ready replica. |
| [Recovery and EKS](LAB-071-080.md) and [AKS and GKE](LAB-081-090.md) | Keep local volume checks separate from live CSI, Velero and managed cloud validation. |
| [Capstones](LAB-101-105.md) | The latest batch used offline models. The earlier PostgreSQL run below is separate evidence. Live capstone execution and independent assessment remain open. |

The 26 December source audit rendered 132 Kubernetes Markdown pages locally, including the 11 lab records. All three chapter lists matched, all 1,999 section links followed the chapter order and all 585 distinct HTTPS destinations matched the review inventory. Local links and fragments resolved. The audit also parsed 202 YAML blocks, checked Bash and Python syntax and repeated the capstone checks. It did not refresh external HTTP results or rerun strict Kubernetes schemas.

## Regression results from 25 December

| Area | Evidence and limits |
|---|---|
| Navigation | Three ordered chapter lists and 21 parts. The roadmap and chapter headers now use consistent part names. Part 16 covers EKS. AKS begins in Part 17. All 1,999 second-level chapter headings are indexed once in order, excluding examples inside code fences. |
| Sources | All 585 distinct destinations across 1,347 chapter citations appear in the report series. This verifies the mapping. See below for retrieval dates and changes. |
| YAML | 202 standalone blocks. 219 objects passed strict checks against both 1.34 and 1.37 schemas, including two Chapter 039 patches merged with their base. Another 29 objects outside the schema sets and 35 other documents received parsing only in this regression. See the reports for separate vendor checks. |
| Commands | PowerShell 7.4.19 parsed 1,558 blocks on Linux. Bash syntax checks passed for 40 blocks and Python parsing passed for 13. These checks do not execute commands. |
| Monitoring and diagrams | Prometheus 3.5.0 promtool accepted 64 expressions wrapped as recording rules. Mermaid 11 rendered 14 diagrams to SVG in headless Chromium. Production metric availability and values depend on the installation. |
| Database | The final batch exercised 19 SQL blocks on PostgreSQL 18.7 with two streaming standbys and a separate point-in-time restore. CloudNativePG orchestration remains untested. |
| Assessment | 16 exercises across nine domains total 100 points. The scorer was checked across every total with both readiness states and with missing or invalid evidence. No candidate was assessed. |

## Local website rehearsal from 25 December

A local preview used the existing Pages stylesheet and navigation shell with a Markdown renderer and newly rendered SVGs. It contained 105 chapters, four navigation and audit pages, 11 review reports and the original reference inventory. All 121 pages loaded in Chromium at 390 and 1,440 pixels with one main title, no page-level horizontal overflow and no missing images. All 5,662 local link and asset references checked from the Kubernetes pages and the root landing page resolved. The OpenShift files matched the existing Pages snapshot byte for byte. These results apply to the preview. Public deployment and live verification remain pending.

The expanded source checker resolved 2,741 internal links including the report series. Four deliberate errors in a temporary copy triggered the expected failures for a broken section link, a duplicate heading, a mismatched part title and a conflicting reference ID. The review also disambiguated repeated headings in Chapters 035 and 088.

## Reference follow-up

The [26 December recheck](REFERENCE-AUDIT.md#26-december-2026-recheck) covered the 585 published reference destinations. It replaced 64 redirects with verified direct links. Eleven destinations already appeared in other citations. The updated chapters therefore use 574 distinct URLs and the section reports retain all 585 IDs. The earlier counts below describe the original checks.

### Earlier retrieval history

The [original destination inventory](REFERENCE-AUDIT.md#destination-inventory) preserves the earlier URLs, line numbers and HTTP results. On 25 December 2026 a web reader retrieved the two previously unresolved Chapter 043 manual pages for [mount information](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html) and [process status](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html). Direct access may vary by network.

Ten destinations changed since that inventory. R156 now links directly to the NVIDIA installation guide. R048–R055 and R190 now use CloudNativePG 1.31 documentation and its v1.31.0 schema. Use the section reports for the current links. The retrieval evidence spans the review series. A simultaneous fresh HTTP check of every destination was outside this final regression.

## Repeat the offline checks

Run from the repository root with Python 3.12 and Bash in a disposable environment.

```bash
python -m pip install markdown-it-py==4.4.0 PyYAML==6.0.3 kubernetes-validate==1.37.0
python kubernetes/check_curriculum.py
python kubernetes/check_capstones.py
```

The [checker](check_curriculum.py) checks navigation, report coverage, reference identifiers, syntax of Bash and Python examples, YAML schemas and assessment allocations. The [capstone checker](check_capstones.py) tests assessment behavior and offline models. Run it only after reviewing the embedded Python. PowerShell, Prometheus, diagram, live database and website tests are separate. The schema versions are regression baselines. Always validate against the target cluster and installed APIs.

## Release checklist

- Keep draft notices, evidence limits and cost warnings visible. Obtain release approval before publishing.
- Include all 132 Markdown pages and both linked Python checkers, preserve the existing OpenShift routes and check the generated site again at the exact deployment revision. Verify public routes after deployment.
- For operational acceptance, run the remaining Windows, Kubernetes, network, storage, provider, controller, recovery and upgrade workflows in authorized disposable environments. Record versions and cleanup evidence. Resolve outstanding batch limitations, especially network isolation in Chapters 026, 030, 093 and 095.
- Obtain independent technical review before marking chapters complete.
