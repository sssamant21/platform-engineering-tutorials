# Python curriculum status

## General Python route · December 29, 2026

The [course directory](README.md) lists all 120 chapters and all 120 lab guides. The publication notes below describe the original engineering course.

Local checks used CPython 3.12 on Linux.

- Ran all three Chapter 001 programs and compared the output of all 118 opening examples in Chapters 003–120 with their stated results.
- Extracted the source and tests from the first ten lab guides into a fresh virtual environment. All 94 tests passed after the fundamentals revision.
- Ran unittest discovery separately in each of the 36 project directories for Chapters 085–120. All 1,473 tests passed in the final local regression run, including the Chapter 097 Azure ID checks.
- Checked relative Markdown link destinations and compiled the Python files and fenced Python examples. Compilation alone does not verify behavior.

### Fundamentals review · Chapters 001–010

The [section review](quality/fundamentals.csv) maps 152 lesson sections and 102 lab sections to 60 distinct source URLs. Each row identifies the topic, evidence type and relevant documentation. Runtime checks establish the sample behavior. Thresholds, exercise choices and scoring rules belong to the course. The sources describe underlying APIs and tools. A section entry does not establish independent proof of every sentence.

On Linux with CPython 3.12.16, ran all 79 lesson blocks and extracted the 20 lab Python blocks into isolated project folders. All 94 tests passed. Checked the eight opening outputs in 003–010, the six-line capstone transcript and its five summary cases. Verified the documented CLI exit sequences and ran 54 additional checks including invalid inputs, malformed files, missing paths, threshold rounding and alternate reading sessions. The additional checks overlap some lab scenarios and are excluded from the course test count.

Verified virtual environment creation, activation, direct interpreter invocation, pip discovery, Git staging and ignore behavior in temporary projects. Parsed the project TOML. Windows, macOS, OS package installation and VS Code were reviewed from documentation only. No infrastructure was contacted by the lab programs.

Corrections cover Python release support, the two Chapter 001 scripts, project-relative paths, exact integer capacity comparisons, missing data precedence, generator timing, UTC log parsing, stable set displays, service identifiers and Boolean page counts. The JSON labs assume small local fixtures. A critical report and an argument error can both return status 2. Check for a valid report before interpreting the alert.

### Collections and algorithms review · Chapters 011–020

The [section review](quality/collections.csv) covers 160 lesson sections and 98 lab sections with 37 distinct source URLs. The register links language behavior to Python 3.12 documentation and implementation details to CPython source. The algorithm costs follow from the operations in each example, with bounded comparisons, keys and numeric sizes unless indicated. The lab thresholds, grading criteria and operational recommendations are local teaching choices.

On Linux with CPython 3.12.16, ran all 72 Python lesson blocks independently. The ten opening examples and ten follow-up examples matched their output. Extracted ten standalone exercises from the lab guides, compiled the applications, ran 15 CLI examples including the intentional drift and depth-limit exits, and passed all 178 unit tests. All 63 invalid-input CLI checks returned usage errors with empty stdout. These include incomplete records, repeated IDs, invalid thresholds, excessive retained state and malformed data. These counts overlap previous course checks.

In 200 seeded rounds (seed 1120), compared duplicate-preserving intersection with Counter intersection, rolling sums with direct slices, six nearest ranks with ceiling calculations and iterative preorder paths with a recursive reference. Compared rolling error counts with independent scans using integer tenths of seconds. Verified all five vote summaries.

**Window correction.** With events at 0.1 and 0.4 seconds and a 0.3-second window, direct floating-point subtraction incorrectly discarded the first event. Chapters 019 and 020 now use rational comparisons of decimal spellings. Existing boundary tests also cover 0.4001 seconds, where the first event must expire. This cannot restore precision lost during input conversion. The capstone limits total retained events across all services and reports each window at its own last event time.

The earlier pass also exercised a 1,201-node in-memory chain and a batch of 1,000 occurrences of one identity. JSON decoding has separate limits. Native Windows and macOS behavior, live ingestion, recovery and production performance remain unverified.

### Functions, packages and CLI review · Chapters 021–030

The [section register](quality/functions.csv) maps 168 lesson sections, 118 lab sections and two [reading planner](03-functions-modules-packages/reading-project/README.md) sections to references and review methods. Sources cover language and tool behavior. Thresholds, exit codes 3–5, deployment policies and assessment criteria belong to the examples.

On Linux with CPython 3.12.16, ran 57 lesson Python blocks in their intended contexts and checked three TOML blocks. All ten opening outputs matched. All 289 extended lab tests and three planner tests passed. Checked 31 lab command invocations and 20 installed planner cases. Verified the rounding rule for 15,531 combinations of 0–500 pages and 1–31 days. The updated labs reject oversized retry delays, incorrectly typed manifest fields and abbreviated options in the two operational CLIs.

Built six wheels locally with preinstalled build requirements and isolation disabled. Installed both planner versions and the wheels for labs 025, 026, 027 and 030 offline. Tested outside the project trees, including an upgrade from 0.1.0 to 0.2.0. All four lab environments passed `pip check`. Chapter 027 used `python -m build --no-isolation`, created a source distribution, built the wheel from it and verified the local manifest. The earlier pass recorded 40 lab invocations. Counts from the two passes overlap.

PowerShell, macOS, online resolution, isolated build dependency downloads, registry publication, independent publisher verification and live deployment procedures remain untested.

### Object-oriented programming review · Chapters 031–040

The [section register](quality/objects.csv) covers 153 lesson sections, 97 lab sections and two lending library guide sections. Python documentation and typing specifications support the language and library behavior. The lab thresholds, preview sizes, scoring and operational procedures are local design choices.

On Linux with CPython 3.12.16, ran all 51 lesson blocks, including the two Chapter 037 imports from the lab. All ten opening outputs matched. All 332 lab tests and 16 library project tests passed. The project output matched the walkthrough. The 100 lab CLI runs included repeated fixtures, missing files, malformed inputs, invalid encodings, preview boundaries and two large runs. These overlap earlier checks. Mypy 2.5.0 with `--check-untyped-defs` passed on 20 lab implementation and CLI files plus `library_demo.py` after correcting 25 findings. This check excludes tests and permits dynamic types.

Chapters 038 and 040 each processed 100,000 synthetic rows with 40,000 healthy, 20,000 warning and 40,000 critical observations and five preview items. Checked both readers at 4,096, 4,097 and 100,000 decoded characters. These checks verify the read limit and counts without measuring peak memory. Exercised all eight Chapter 040 lab scenarios, including adapter failure, sink failure and cleanup order. The lending library assumes one user and stores data in memory. Windows, macOS, live services and deployment runbooks remain untested.

### Files, errors and configuration review · Chapters 041–050

The [section register](quality/files.csv) covers 143 lesson sections, 91 lab sections and the overdue report project guide. References describe Python behavior, formats and operational guidance. File limits, alert thresholds and exit codes are choices made in these exercises.

On Linux with CPython 3.12.16, all 29 lesson blocks ran and all 20 introductory outputs matched. The ten labs passed 482 tests and the loan report passed eight. Mypy 2.5.0 with `--check-untyped-defs` passed on the 15 lab implementation and CLI files plus the loan report. This permits dynamic types and excludes tests.

Ran the 19 documented lab CLI invocations plus 72 additional CLI checks covering invalid inputs, output formats, digest consistency and loan report behavior. Chapter 046 accepts CSV only for `check`. Chapters 046 and 047 use status 2 for critical results as well as parser usage errors. Chapter 050 successfully published a local report with one warning and two critical observations.

Additional Linux checks covered the New York fall-back hour, duplicate keys, large numbers, malformed CSV and bounded JSON Lines reads. Simulated pre-replacement failures preserved earlier reports and left no pending files. Checked the capstone's retry causes, handler cleanup and input/output collisions. These are synthetic checks in private directories. Windows, macOS, live services, crash durability and hostile filesystem races remain unverified.

### Typing and concurrency review · Chapters 051–060

The [section register](quality/concurrency.csv) covers 151 lesson sections, 72 lab sections and three reading club guide sections. Python documentation and typing specifications describe API behavior. The tutorial chooses the worker limits, deadlines, thresholds and runbook procedures.

On CPython 3.12.16 on Linux, all 47 lesson scripts ran and the 20 introductory outputs matched. All 521 lab tests, nine lab CLI examples and eight reading club tests passed. The project returned identical reports for one through four workers. Another 31 CLI checks covered batch sizes, invalid timeouts and malformed files.

Mypy 2.5.0 passed on all ten implementation modules and the reading club program after correcting 11 diagnostics. Chapter 051 and the project used strict mode with Python 3.10 as the analysis target. Other lab modules used `--check-untyped-defs`. Pyright 1.1.414 also passed on `typed_ops.py` in strict mode. Both tools rejected a deliberately incompatible reader in a separate negative test.

Chapter 052 processed 100,000 events in batches of 100 and rejected an extra record. Chapter 054 checked SQLite rollback separately from closure and preserved input and prior report bytes on simulated replacement failure. Spawned pool results matched direct computation. The 100-event queue and 40-event capstone produced stable sorted results for worker/queue settings 1/1, 3/2 and 4/16. Injected reader and CPU worker failures, cancellation, timeouts and missing acknowledgements were tested locally. No pending child tasks, active child processes or additional threads remained at the end of the combined cleanup check.

The environment denied the local socket required by `forkserver`. Only `spawn` was verified for the explicit process-pool start methods. Windows, macOS, other Python runtimes, free-threaded execution, production throughput under CPU quotas and live services remain unverified.

### Testing and code quality review · Chapters 061–070

The [section register](quality/testing.csv) maps 145 lesson sections, 93 lab sections and three reading-goal sections to 71 official sources. The sources describe API behavior. Alert thresholds, scoring, release rules and recovery decisions are training policies. Review of a runbook does not certify a deployment.

On Linux with CPython 3.12.16, ran 25 lesson blocks separately and matched all ten opening outputs. Seven deliberate changes to separate lesson copies each caused one expected test failure. The altered comparison in 068 still passed Ruff and strict mypy. The ten extracted suites passed 299 tests. Five more Chapter 065 cases skipped without Docker. Counts exclude repeated runs and nested subtests. Tools shared an isolated environment with pytest 9.2.0, pytest-cov 7.1.0, coverage 7.18.1 and Hypothesis 6.179.0.

- **061–063** — The mock now exercises the lookup in main, including a sanitized overflow failure. Combined statement and branch coverage reached 98% for 061. Malformed targets fail before any read in 062. File reads in 063 stop after 65,537 bytes to detect oversized input. The single-test run exited 1 at 26.72% coverage. All 42 tests together covered 88 statements and 28 branches under the supplied exclusions.
- **064–065** — Exercised JSON round trips, ordering and the state machine. The SQLite file round trip passed. With startup mocked, Psycopg parsed the Testcontainers 4.13.3 URL. Three simulated failures checked Redis client closure. The workflow guard rejected skipped tests and accepted a synthetic five-case success report. Real container startup, second-connection visibility, Redis TTL and teardown still require Docker.
- **066–067** — Inspected synthetic inputs in pdb, ran cProfile and tracemalloc, and observed a scheduled traceback. Checked allowed fields, canary suppression, invalid IDs and context propagation. No live exporter was used.
- **068–070** — Ruff 0.14.14 and strict mypy 1.20.2 passed on configured targets. Three local pre-commit hooks passed in an isolated Git repository. Bandit reported no medium or high findings in the 069 and 070 application files. pip-audit reported no known vulnerabilities for both lab requirement sets and the reading project at review time. Ranges can resolve differently later. The capstone now checks twelve boundary subcases and the exact counter keys.
- **Reading goal** — 11 tests passed with all 18 statements and six branches covered. Changing >= to > in a scratch copy failed only the equality case among the three boundary examples. The debugger showed count 2 and expected True.

Parsed six workflow templates and checked shell syntax. Hosted CI, repository protection, secret scanning, Windows and macOS were outside the executed checks. The workflow templates require the specified files and working directories before use.

### APIs, networking and databases · Chapters 071–080

The [section register](quality/networking.csv) covers 159 lesson sections, 104 lab sections and two catalog exercises. It links to 124 distinct official references. Protocol and library behavior comes from those references. Retry budgets, grading thresholds and release decisions are course policies. Runbooks were reviewed as procedures.

On Linux with CPython 3.12.16, all 20 beginner transcripts matched and the Chapter 077 locking helper returned 1000. All **174 distinct lab tests passed** including 23 PostgreSQL cases that skip by default. The catalog passed eight separate tests. A repeated page stopped the catalog before printing rows. The lab directories shared a virtual environment with Requests 2.34.2, HTTPX 0.29.0, SQLAlchemy 2.1.10, Psycopg 3.3.11 and Alembic 1.20.1.

- **071–073** — Loopback checks exercised status handling, cursor loops, body limits and rejected content encodings. Both urllib clients bypassed a synthetic proxy and rejected a truncated body containing valid JSON. Ruff lint and formatting passed for 071 and 072. Bandit reported no medium or high findings for the 072 application.
- **074–075** — Verified concurrency limits, failure cleanup, cancellation, TCP framing, UDP timeouts, localhost address filtering and TLS context settings. No external resolver or certificate behavior was certified.
- **076–077** — Verified compound lookup keys, pool exhaustion and recovery. Direct Psycopg and pooled SQLAlchemy both returned 42. Two connections showed the difference between Read Committed and Repeatable Read. Concurrent duplicate transfers changed balances once. Additional contention exercises reproduced deadlock 40P01 and serialization failure 40001.
- **078** — Exercised EXPLAIN ANALYZE with buffers, COPY, statement cancellation, early cursor closure and rollback across batches. Executed the six diagnostic queries in 077 and 078. These are functional checks without production throughput targets.
- **079–080** — Ran migration and backfill tests including zero and negative keys. Restored the schema after teardown, built the index concurrently and verified validity and definition. The capstone rolled back a real constraint failure in SQLite. The PostgreSQL smoke test upgraded, inserted and read back a row. Separate checks confirmed exact replay, conflicting payload rejection and export.

PostgreSQL 16.2 ran on loopback with temporary credentials and separate disposable databases for 076–080. The server was stopped after testing. Parsed ten workflow templates, checked shell syntax and verified the required files in extracted directories. Hosted runners, native Windows and macOS, remote TLS and OAuth providers, packet capture, failover, ambiguous commit recovery and production-scale load were outside the executed checks.

### Automation and reliability · Chapters 081–090

The [section register](quality/automation.csv) maps 160 lesson sections, 94 lab sections, 30 project README sections and the photo planner to 96 distinct documentation URLs. The register separates source review, course policy and local execution. It covers sections, not individual assertions or live certification.

On Linux with CPython 3.12.16, all ten worked outputs matched, 258 lab tests and eight photo-planner tests passed, and the planner printed the expected transcript. The 32 local command checks included 30 CLI invocations, an environment override and a loopback exporter with a successful scrape. Ten workflow examples parsed and their shell syntax and referenced inputs were checked locally.

The scheduler rechecks the lease with a fresh timestamp and unique attempt ID. Configuration drift still reports an endpoint change without printing its value. Google Cloud inventory lists direct children of the specified organization. Kubernetes checks distinguish a terminating Pod and a rollout with extra replicas. The incident labs reject expired approvals, recognize duplicate writes and stop on malformed prior markers. The capstone rejects conflicting execution modes. At 99% with one failure in 100, Chapter 089 has a burn rate of 1 and Chapter 090 pauses at zero budget.

Cloud and Kubernetes checks used SDK interfaces, stubs, fake objects and dry runs. Docker used fixtures. The Prometheus listener ran on loopback and OpenTelemetry used an in-memory reader. No live infrastructure, secret rotation, production paging or remediation, real cron/DST transition, hosted CI, Windows or macOS run was performed.

### Kubernetes and cloud concepts · Chapters 091–100

The [section register](quality/cloud-platform.csv) covers 148 lesson sections, 98 lab sections, 48 standalone README sections and the stock-report project. Its 140 documentation URLs support the underlying APIs and concepts. Thresholds, approval simulations and operational scenarios are course choices. A section entry does not certify every statement or environment.

All ten introductory programs matched their expected outputs on Linux with CPython 3.12.16. All 387 lab tests, 17 offline CLI scenarios and eight stock-report tests passed. The stock report distinguished zero stock from a timed-out supplier. Four abbreviated live flags were rejected. Parsed one CRD and three Role examples, checked permissions and required fields, and checked ten workflow templates for YAML, shell syntax and referenced files.

- **091–093** checked Pod readiness gates, replica counts during surge, controller status, Lease scope, Git sync versus health and canary decisions. Kubernetes client list parameters were checked with a mocked response.
- **094–096** exercised AWS STS, EC2, EKS and RDS through Botocore stubs. Azure VM and AKS list operations and Google Compute and GKE responses used mocked SDK methods. The Azure and Google Cloud client construction examples ran. Verified the separate MetricsClient and LogsQueryClient imports with azure-monitor-querymetrics 1.0.0 and azure-monitor-query 2.0.0. Checked scope mismatch and incomplete coverage.
- **097–100** checked Azure ID normalization, partial snapshots, trace identifiers, synthetic approval expiry and SLO aggregation. Duplicate counts do not inflate traffic. Contradictory samples and mixed services stop the calculation.

No real cluster admission, GitOps synchronization, provider authentication or authorization, cloud inventory, telemetry ingestion, credential rotation, production changes or hosted CI were exercised. Windows and macOS remain untested.

### Security, performance and reliability · Chapters 101–110

The [section register](quality/security-performance.csv) covers 160 lesson sections, 92 lab sections, 49 project README sections and the text importer. It maps 302 entries to 185 distinct source URLs. These are section-level checks. The sources document APIs, standards and guidance. Local policy thresholds and exercise decisions are examples.

On Linux with CPython 3.12.16, all ten opening outputs matched. Both additional snippets ran locally. The ten lab suites passed 442 tests, the importer passed eight tests and 17 offline commands ran, including process workers and incomplete evidence scenarios. Ten workflow examples passed local YAML, referenced-file and shell syntax checks.

- **101–105** checked environment labels, role and scope restrictions, simulated self-approval, expiry with and without a supplied clock, and stale evidence. Report fingerprints now include coverage. Git object IDs and artifact checksums have separate validation rules.
- **106–107** ran cProfile and read the saved profile in pstats. Verified existing tracemalloc sessions remain active, task batches have bounded submission, and serial, thread and process results agree for the sample inputs.
- **108–110** parsed three separate PromQL expressions with promql-parser 0.12.0. The OpenTelemetry snippet had no remote exporter. Tested trace identifier validity, missing traffic, nested windows, retry timing and the release hold for missing or incorrectly typed evidence.

The project uses synthetic identities, metadata, advisories and incident scenarios. No live identity verification, secret or key rotation, external audit, package vulnerability scan, artifact signing, remote telemetry, production load test or fault injection was performed. Hosted CI, Windows, macOS and free-threaded Python remain untested.

### Enterprise capstones and community library · Chapters 111–120

The [capstone register](quality/capstones.csv) maps 171 lesson sections, 68 lab sections, 39 project README sections, three community library sections and seven library functions to 85 distinct source URLs. The 288 entries record section-level review. Product documentation supports the underlying behavior. Scores, age limits and simulated service contracts are local teaching choices.

All ten opening examples matched. The ten CI templates passed local YAML, path, permission and shell syntax checks. Three separate Chapter 115 PromQL queries parsed successfully. No live series were queried.

- Chapters 111–114 cover connection budgets, create and update responses, publication acknowledgement, next-offset commits and reconciliation of both sinks.
- Chapters 115–118 cover fractional request rates, nested windows, authorization expiry, complete latency samples and ambiguous votes. Recovery targets are distinguished from observations.
- Chapters 119–120 cover evidence freshness, tenant-scoped administration and the difference between a weighted score with critical controls and nine mandatory binary gates.

The general route now has worked examples through Chapter 120. The [community library](12-enterprise-capstones/community-library/README.md) passed 12 tests and the seven-line demo matched its expected output. After restoring a temporary SQLite backup the demo rejected a replayed return and compared every record in all three tables.

Ran 475 tests and 18 CLI examples in the ten engineering capstones. Checked exact error-budget boundaries, conflicting replays, checkpoint progression after a sink failure, invalid recovery evidence, missing caller identity and extra warehouse records. Chapter 120’s healthy simulation scored 100 and the failure simulation scored 45. Both reported zero production changes. These are simulator results only. External identity, hosted workflows, production services, staging load, chaos, failover and real restore drills remain unverified.

### Course-wide local regression

The December 29 rerun passed 4,021 tests. Five Chapter 065 Docker tests were skipped. The total includes 23 PostgreSQL integration tests on an isolated loopback server. The separate Chapter 080 migration and readback check also passed. The local Markdown preview reached all 289 pages. The consolidated source audit covers 691 URLs. See the quality report for the scope, methods and remaining limits. These counts supersede earlier snapshots below.

All 120 chapters and their 120 lab guides are linked from the course directory. Ran 1,473 tests across the 36 standalone engineering labs in Chapters 085–120 and 90 tests in ten general projects. These totals include the Chapter 111–120 tests above. The earlier embedded lab results are recorded by part. Compiled the Python files and fenced Python snippets and checked relative Markdown destinations. A destination check does not verify the contents of an external reference or rendered page.

The detailed content pass covers 120 of 120 chapters. The draft remains under review. Hosted CI, native Windows and macOS runs, remaining live integrations, production load and recovery drills, external reference review and publication acceptance remain separate.

## Original publication record · October 19, 2026

- Planned: **120 chapters**
- Published: **120 chapters**
- Remaining: **0 chapters**
- Published labs: **120**
- Next: **Post-publication validation, repository audit and operational acceptance**

A chapter is complete only after its tutorial, hands-on lab and validation steps are published. Chapters 001–120 contain labs and validation checklists; execution on the learner's machine is still required.


## Completed parts
- Part 01 — Python Fundamentals: **10/10**
- Part 02 — Data Types, Collections and Algorithms: **10/10**
- Part 03 — Functions, Modules and Packages: **10/10** (complete)

Chapter 020: [Tutorial](02-data-types-algorithms/020-sre-telemetry-analyzer-capstone.md) · [Capstone lab](02-data-types-algorithms/labs/020-sre-telemetry-analyzer-capstone-lab.md). Automated test code and acceptance checks are published; execution is not yet independently verified.

Chapter 021: [Tutorial](03-functions-modules-packages/021-functions-reusable-interfaces-parameters-returns-contracts.md) · [Hands-on lab](03-functions-modules-packages/labs/021-sre-alert-classification-functions-lab.md). Includes 26 tests; local execution is pending.

Chapter 022: [Tutorial](03-functions-modules-packages/022-function-scope-closures-higher-order-functions.md) · [Hands-on lab](03-functions-modules-packages/labs/022-sre-policy-factory-callback-lab.md). Includes 26 tests; local execution is pending.

Chapter 023: [Tutorial](03-functions-modules-packages/023-lambda-map-filter-reduce-functional-composition.md) · [Hands-on lab](03-functions-modules-packages/labs/023-functional-sre-telemetry-pipeline-lab.md). Includes 30 tests; local execution is pending.

Chapter 024: [Tutorial](03-functions-modules-packages/024-decorators-functools-reusable-operational-instrumentation.md) · [Hands-on lab](03-functions-modules-packages/labs/024-instrumented-sre-probe-lab.md). Includes 26 tests; local execution is pending.

Chapter 025: [Tutorial](03-functions-modules-packages/025-python-modules-imports-package-organization.md) · [Hands-on lab](03-functions-modules-packages/labs/025-packaged-sre-health-classifier-lab.md). Includes 27 tests; local execution is pending.

Chapter 026: [Tutorial](03-functions-modules-packages/026-virtual-environments-dependency-management-reproducible-builds.md) · [Hands-on lab](03-functions-modules-packages/labs/026-reproducible-sre-wheel-build-lab.md). Includes 20 tests; local execution is pending.

Chapter 027: [Tutorial](03-functions-modules-packages/027-python-packaging-publishing-artifact-supply-chain-security.md) · [Hands-on lab](03-functions-modules-packages/labs/027-sre-artifact-provenance-packaging-lab.md). Includes 24 tests; local execution is pending. No registry publication was performed.

Chapter 028: [Tutorial](03-functions-modules-packages/028-python-project-configuration-environment-variables-secrets-hygiene.md) · [Hands-on lab](03-functions-modules-packages/labs/028-layered-sre-configuration-secrets-hygiene-lab.md). Includes 30 tests; local execution is pending. No real secrets were accessed.

Chapter 029: [Tutorial](03-functions-modules-packages/029-python-cli-design-argparse-operational-user-experience.md) · [Hands-on lab](03-functions-modules-packages/labs/029-operational-sre-cli-argparse-lab.md). Includes 30 tests; local execution is pending. CLI is read-only and offline.

Chapter 030: [Tutorial](03-functions-modules-packages/030-functions-modules-packaging-production-ready-sre-cli-capstone.md) · [Capstone lab](03-functions-modules-packages/labs/030-production-ready-sre-cli-capstone-lab.md). Includes 45 tests, 100-point assessment and safety runbooks; local execution is pending. Part 03 complete.

- Part 04 — Object-Oriented Programming: **10/10** (complete)

Chapter 031: [Tutorial](04-object-oriented-programming/031-python-classes-objects-encapsulation.md) · [Hands-on lab](04-object-oriented-programming/labs/031-object-oriented-sre-dbre-monitoring-lab.md). Includes 30 unit tests; local execution pending.

Chapter 032: [Tutorial](04-object-oriented-programming/032-instance-class-static-methods-object-lifecycle.md) · [Hands-on lab](04-object-oriented-programming/labs/032-sre-dbre-probe-factories-lifecycle-lab.md). Includes 32 unit tests; local execution pending.

Chapter 033: [Tutorial](04-object-oriented-programming/033-inheritance-method-overriding-super.md) · [Hands-on lab](04-object-oriented-programming/labs/033-inheritance-sre-dbre-health-adapters-lab.md). Includes 32 unit tests; local execution pending.

Chapter 034: [Tutorial](04-object-oriented-programming/034-polymorphism-duck-typing-protocol-based-design.md) · [Hands-on lab](04-object-oriented-programming/labs/034-protocol-based-sre-dbre-adapters-lab.md). Includes 32 unit tests; local execution pending.

Chapter 035: [Tutorial](04-object-oriented-programming/035-abstract-base-classes-interfaces-composition-patterns.md) · [Hands-on lab](04-object-oriented-programming/labs/035-composable-sre-dbre-health-service-lab.md). Includes 32 unit tests; local execution pending.

Chapter 036: [Tutorial](04-object-oriented-programming/036-dataclasses-properties-python-object-models.md) · [Hands-on lab](04-object-oriented-programming/labs/036-immutable-sre-dbre-telemetry-object-models-lab.md). Includes 32 unit tests; local execution pending.

Chapter 037: [Tutorial](04-object-oriented-programming/037-magic-methods-dunder-protocols-operator-overloading.md) · [Hands-on lab](04-object-oriented-programming/labs/037-python-object-protocols-sre-dbre-metrics-lab.md). Includes 32 unit tests; local execution pending.

Chapter 038: [Tutorial](04-object-oriented-programming/038-iterators-generators-lazy-object-oriented-pipelines.md) · [Hands-on lab](04-object-oriented-programming/labs/038-streaming-sre-dbre-telemetry-pipeline-lab.md). Includes 32 unit tests; local execution pending.

Chapter 039: [Tutorial](04-object-oriented-programming/039-context-managers-resource-management-exception-safe-operations.md) · [Hands-on lab](04-object-oriented-programming/labs/039-exception-safe-sre-dbre-resource-management-lab.md). Includes 32 unit tests; local execution pending.

Chapter 040: [Tutorial](04-object-oriented-programming/040-object-oriented-sre-dbre-production-capstone.md) · [Capstone lab](04-object-oriented-programming/labs/040-object-oriented-sre-dbre-production-capstone-lab.md). Integrated synthetic project, automated tests and 100-point acceptance assessment; local execution pending. Part 04 complete.

- Part 05 — Files, Exceptions, Logging and Configuration: **10/10 (complete)** (in progress)

Chapter 041: [Tutorial](05-files-exceptions-logging-configuration/041-files-paths-filesystem-operations.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/041-safe-filesystem-atomic-sre-report-lab.md). 35 unit tests executed in Linux sandbox: PASS; Windows execution pending.

Chapter 042: [Tutorial](05-files-exceptions-logging-configuration/042-file-formats-csv-json-structured-data-processing.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/042-structured-sre-dbre-telemetry-ingestion-lab.md). Includes automated tests; local execution pending.

Chapter 043: [Tutorial](05-files-exceptions-logging-configuration/043-python-exceptions-custom-errors-resilient-failure-handling.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/043-resilient-sre-dbre-probe-retry-lab.md). 46-test authoring implementation passed Linux sandbox; published variant local execution pending.

Chapter 044: [Tutorial](05-files-exceptions-logging-configuration/044-python-logging-structured-logs-operational-observability.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/044-structured-logging-correlation-sre-dbre-lab.md). 40 automated tests passed in Linux authoring sandbox; learner platform verification pending.

Chapter 045: [Tutorial](05-files-exceptions-logging-configuration/045-python-configuration-management-environment-variables.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/045-configuration-precedence-secrets-drift-sre-dbre-lab.md). 50 automated tests executed successfully in Linux authoring sandbox; learner platform verification pending.

Chapter 046: [Tutorial](05-files-exceptions-logging-configuration/046-python-command-line-arguments-argparse-operations.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/046-production-style-sre-dbre-argparse-cli-lab.md). 50 automated tests passed in Linux authoring sandbox; published-version platform verification pending.

Chapter 047: [Tutorial](05-files-exceptions-logging-configuration/047-python-regular-expressions-operational-text-parsing.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/047-regex-operational-log-parser-sre-dbre-lab.md). 50 automated tests published; execution not yet verified.

Chapter 048: [Tutorial](05-files-exceptions-logging-configuration/048-python-dates-times-time-zones-scheduling-fundamentals.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/048-dst-safe-maintenance-windows-scheduling-sre-dbre-lab.md). 50 automated tests published; execution not yet verified.

Chapter 049: [Tutorial](05-files-exceptions-logging-configuration/049-python-serialization-data-validation-configuration-integration.md) · [Hands-on lab](05-files-exceptions-logging-configuration/labs/049-safe-serialization-configuration-contract-sre-dbre-lab.md). Automated tests published; execution not yet verified.

Chapter 050: [Tutorial](05-files-exceptions-logging-configuration/050-files-exceptions-logging-configuration-production-capstone.md) · [Hands-on capstone lab](05-files-exceptions-logging-configuration/labs/050-integrated-files-exceptions-logging-configuration-sre-dbre-capstone-lab.md). Automated tests and incident simulations published; execution pending.

## Part 06 — Advanced Python, Typing and Concurrency
- Published: **10/10** (Chapters 051–060) — complete
- [Chapter 051 tutorial](06-advanced-python-typing-concurrency/051-advanced-python-type-hints-protocols-static-analysis.md) · [Chapter 051 lab](06-advanced-python-typing-concurrency/labs/051-typed-sre-dbre-telemetry-analyzer-lab.md)
- 40 local unit tests passed; strict mypy/pyright checks pending.

Chapter 052: [Tutorial](06-advanced-python-typing-concurrency/052-python-iterators-generators-streaming-data-pipelines.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/052-streaming-sre-dbre-telemetry-pipeline-lab.md). Automated tests published; execution pending.

Chapter 053: [Tutorial](06-advanced-python-typing-concurrency/053-python-decorators-closures-operational-instrumentation.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/053-decorators-closures-instrumentation-sre-dbre-lab.md). Unit tests published; execution pending.

Chapter 054: [Tutorial](06-advanced-python-typing-concurrency/054-python-context-managers-resource-lifecycle-management.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/054-context-managers-resource-lifecycle-sre-dbre-lab.md). Automated tests published; execution pending.

Chapter 055: [Tutorial](06-advanced-python-typing-concurrency/055-python-threading-locks-concurrent-io.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/055-threading-locks-concurrent-io-sre-dbre-lab.md). Automated tests published; execution pending.

Chapter 056: [Tutorial](06-advanced-python-typing-concurrency/056-python-multiprocessing-process-pools.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/056-multiprocessing-process-pools-sre-dbre-lab.md). Automated tests and spawn-pool smoke tests published; execution pending.

Chapter 057: [Tutorial](06-advanced-python-typing-concurrency/057-python-asyncio-asynchronous-io.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/057-asyncio-asynchronous-io-sre-dbre-lab.md). Python 3.11+; automated tests published, execution pending.

Chapter 058: [Tutorial](06-advanced-python-typing-concurrency/058-python-asyncio-queues-backpressure-streaming-pipelines.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/058-asyncio-queues-backpressure-streaming-sre-dbre-lab.md). Python 3.11+; automated tests published, execution pending.

Chapter 059: [Tutorial](06-advanced-python-typing-concurrency/059-python-advanced-asyncio-synchronization-resilient-concurrency.md) · [Hands-on lab](06-advanced-python-typing-concurrency/labs/059-advanced-asyncio-synchronization-sre-dbre-lab.md). Tests published; execution pending.

Chapter 060: [Capstone tutorial](06-advanced-python-typing-concurrency/060-advanced-python-concurrency-capstone.md) · [Executable SRE/DBRE lab](06-advanced-python-typing-concurrency/labs/060-advanced-python-concurrency-capstone-sre-dbre-lab.md). Part 06 publication complete. Automated tests and acceptance execution pending.

## Part 07 — Testing, Debugging and Code Quality
Published: **10/10** (Chapters 061–070) — **Part 07 complete**.

Chapter 061: [Tutorial](07-testing-debugging-code-quality/061-python-testing-foundations-unittest-pytest.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/061-testing-foundations-unittest-pytest-sre-dbre-lab.md). unittest and pytest suites published; execution and coverage verification pending.

Chapter 062: [Tutorial](07-testing-debugging-code-quality/062-python-mocking-test-doubles-dependency-injection.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/062-mocking-test-doubles-dependency-injection-sre-dbre-lab.md). Tests published; execution pending.

Chapter 063: [Tutorial](07-testing-debugging-code-quality/063-python-test-fixtures-parameterization-coverage-engineering.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/063-fixtures-parameterization-coverage-sre-dbre-lab.md). Tests and coverage acceptance criteria published; execution pending.

Chapter 064: [Tutorial](07-testing-debugging-code-quality/064-python-property-based-testing-hypothesis.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/064-property-based-testing-hypothesis-sre-dbre-lab.md). Tests published; execution pending.

Chapter 065: [Tutorial](07-testing-debugging-code-quality/065-python-integration-testing-testcontainers.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/065-integration-testing-testcontainers-sre-dbre-lab.md). Tests published; Docker integration execution pending.

Chapter 066: [Tutorial](07-testing-debugging-code-quality/066-python-debugging-profiling-diagnostics.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/066-debugging-profiling-diagnostics-sre-dbre-lab.md). Tests and diagnostics published; execution pending.

Chapter 067: [Tutorial](07-testing-debugging-code-quality/067-python-logging-structured-diagnostics-observability-testing.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/067-structured-logging-observability-sre-dbre-lab.md). Tests published; execution pending.

Chapter 068: [Tutorial](07-testing-debugging-code-quality/068-python-static-analysis-linting-code-quality-automation.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/068-static-analysis-linting-code-quality-sre-dbre-lab.md). Ruff, mypy, pre-commit and automated tests published; execution pending.

Chapter 069: [Tutorial](07-testing-debugging-code-quality/069-python-security-testing-dependency-auditing.md) · [Hands-on lab](07-testing-debugging-code-quality/labs/069-security-testing-dependency-auditing-sre-dbre-lab.md). Security scans and tests published; execution pending.

Chapter 070: [Tutorial](07-testing-debugging-code-quality/070-testing-debugging-code-quality-capstone.md) · [Enterprise capstone lab](07-testing-debugging-code-quality/labs/070-testing-debugging-code-quality-capstone-sre-dbre-lab.md). Part 07 content published; tests, SAST, SCA and CI execution pending.

## Part 08 — APIs, Networking and Databases
- Published: **10/10** (Chapters 071–080)
- Chapter 071 — Python HTTP Fundamentals, REST APIs and Reliable API Clients: [Tutorial](08-apis-networking-databases/071-python-http-fundamentals-rest-apis-reliable-api-clients.md) · [Hands-on lab](08-apis-networking-databases/labs/071-reliable-http-api-client-sre-dbre-lab.md). Local HTTP integration tests published; execution pending. Chapter title established when Part 08 began because the prior master curriculum named only the part.

- Chapter 072 — Python HTTP Authentication, API Security and Production Client Patterns: [Tutorial](08-apis-networking-databases/072-python-http-authentication-api-security-production-client-patterns.md) · [Hands-on lab](08-apis-networking-databases/labs/072-secure-http-authentication-api-client-sre-dbre-lab.md). Synthetic loopback authentication and integration tests published; execution pending. OAuth 2.0 and TLS are conceptual, not live provider integrations.

- Chapter 073 — Python HTTP Requests, Sessions, Pagination and Resilient API Integrations: [Tutorial](08-apis-networking-databases/073-python-http-requests-sessions-pagination-resilient-api-integrations.md) · [Hands-on lab](08-apis-networking-databases/labs/073-resilient-http-sessions-pagination-sre-dbre-lab.md). Session, pagination, retry and breaker integration tests published; execution pending. Production jitter, Retry-After parsing and TLS remain follow-up extensions.

- Chapter 074 — Python Async HTTP Clients and Concurrent API Operations: [Tutorial](08-apis-networking-databases/074-python-async-http-clients-concurrent-api-operations.md) · [Hands-on lab](08-apis-networking-databases/labs/074-async-http-concurrency-sre-dbre-lab.md). Async HTTP integration tests and incident exercises published; execution pending. Distributed rate limiting and bounded queue remain extension exercises.

- Chapter 075 — Python Socket Programming, DNS and Network Troubleshooting: [Tutorial](08-apis-networking-databases/075-python-socket-programming-dns-network-troubleshooting.md) · [Hands-on lab](08-apis-networking-databases/labs/075-tcp-udp-dns-tls-network-troubleshooting-sre-dbre-lab.md). TCP/UDP/DNS/TLS policy tests and incident exercises published; execution pending. Live TLS and packet capture remain optional extensions.

- Chapter 076 — Python Database Connectivity and Connection Pooling Fundamentals: [Tutorial](08-apis-networking-databases/076-python-database-connectivity-connection-pooling-fundamentals.md) · [Hands-on lab](08-apis-networking-databases/labs/076-database-connectivity-pooling-transactions-sre-dbre-lab.md). SQLAlchemy/SQLite executable tests and optional PostgreSQL/psycopg profile published; execution pending. PostgreSQL-specific behavior requires separately authorized integration testing.

- Chapter 077 — Python PostgreSQL Transactions, Isolation and Reliable Database Operations: [Tutorial](08-apis-networking-databases/077-python-postgresql-transactions-isolation-reliable-database-operations.md) · [Hands-on lab](08-apis-networking-databases/labs/077-postgresql-transactions-isolation-reliability-sre-dbre-lab.md). psycopg 3 integration suite and guided isolation/deadlock simulations published; execution pending. Live tests require an explicitly approved disposable PostgreSQL database.

- Chapter 078 — Python Database Query Performance, Batching and Streaming Results: [Tutorial](08-apis-networking-databases/078-python-database-query-performance-batching-streaming-results.md) · [Hands-on lab](08-apis-networking-databases/labs/078-postgresql-query-performance-batching-streaming-sre-dbre-lab.md). psycopg 3 EXPLAIN, batch insert, COPY, named cursor and timeout integration tests published; execution pending. Requires an explicitly approved disposable PostgreSQL database.

- Chapter 079 — Python Database Migrations, Schema Evolution and Operational Automation: [Tutorial](08-apis-networking-databases/079-python-database-migrations-schema-evolution-operational-automation.md) · [Hands-on lab](08-apis-networking-databases/labs/079-alembic-schema-migrations-expand-contract-sre-dbre-lab.md). Alembic revisions, SQLite smoke tests and optional disposable PostgreSQL migration tests published; execution pending. PostgreSQL online DDL and lock drills are guided exercises.

- Chapter 080 — Python APIs, Networking and Databases Production Integration Capstone: [Tutorial](08-apis-networking-databases/080-python-apis-networking-databases-production-integration-capstone.md) · [Hands-on lab](08-apis-networking-databases/labs/080-apis-networking-databases-production-integration-capstone-sre-dbre-lab.md). Async HTTP loopback integration, SQLAlchemy transactions, Alembic migrations and optional psycopg PostgreSQL smoke profile published; runtime and CI validation pending. **Part 08 complete: 10/10 chapters published.**

## Part 09 — DevOps, SRE and Automation
- Published: **10/10** (Chapters 081–090) — **Part 09 complete**
- Chapter 081 — Python Infrastructure Automation, CLI Design and Operational Workflows: [Tutorial](09-devops-sre-automation/081-python-infrastructure-automation-cli-design-operational-workflows.md) · [Hands-on lab](09-devops-sre-automation/labs/081-safe-infrastructure-cli-automation-sre-devops-dbre-lab.md). argparse, safe subprocess, dry-run, idempotent atomic file reconciliation, JSON logging and retry tests published; execution pending.

- Chapter 082 — Python Operating System, Process and Service Automation: [Tutorial](09-devops-sre-automation/082-python-operating-system-process-service-automation.md) · [Hands-on lab](09-devops-sre-automation/labs/082-os-process-service-automation-sre-devops-dbre-lab.md). psutil monitoring, safe filesystem automation, subprocess lifecycle and health-check tests published; execution pending. Production service-manager integrations remain guided exercises.

- Chapter 083 — Python Scheduling, Background Jobs and Reliable Task Automation: [Tutorial](09-devops-sre-automation/083-python-scheduling-background-jobs-reliable-task-automation.md) · [Hands-on lab](09-devops-sre-automation/labs/083-scheduling-background-jobs-reliable-task-automation-sre-dbre-lab.md). sched, asyncio, APScheduler 3.x, SQLite job ledger, lease handling and retry tests published; runtime validation pending. Distributed fencing and production failover are guided design topics.

- Chapter 084 — Python Configuration Management, Secrets and Environment Automation: [Tutorial](09-devops-sre-automation/084-python-configuration-management-secrets-environment-automation.md) · [Hands-on lab](09-devops-sre-automation/labs/084-configuration-secrets-environment-automation-sre-dbre-lab.md). TOML/YAML, environment and CLI precedence, Pydantic v2 validation, synthetic secrets, redacted fingerprints and configuration incident tests published; runtime and CI execution pending.

- Chapter 085 — Python Cloud Infrastructure Automation with AWS, Azure and GCP: [Tutorial](09-devops-sre-automation/085-python-cloud-infrastructure-automation-aws-azure-gcp.md) · [Hands-on lab](09-devops-sre-automation/labs/085-multicloud-inventory-automation-sre-devops-dbre-lab.md) · [Standalone code](09-devops-sre-automation/labs/085/README.md). boto3, Azure Resource Management and GCP Resource Manager v3 read-only inventory adapters, offline fake SDKs, 17 automated test cases, pagination, partial-result safeguards, dry-run and optional live SDK mode published. Runtime/CI and live cloud validation pending.

- Chapter 086 — Python Kubernetes and Container Automation: [Tutorial](09-devops-sre-automation/086-python-kubernetes-container-automation.md) · [Hands-on lab](09-devops-sre-automation/labs/086-kubernetes-container-automation-sre-devops-dbre-lab.md) · [Standalone code](09-devops-sre-automation/labs/086/README.md). Kubernetes Python client, Docker SDK, Pod/Deployment pagination and readiness, fake watch events, 20 offline tests, dry-run and optional live read-only inventory published. Runtime/CI and cluster/Docker validation pending; live watch reconnect and rate limiting are guided exercises.

- Chapter 087 — Python Infrastructure Monitoring, Metrics and Alert Automation: [Tutorial](09-devops-sre-automation/087-python-infrastructure-monitoring-metrics-alert-automation.md) · [Hands-on lab](09-devops-sre-automation/labs/087-infrastructure-monitoring-metrics-alert-automation-sre-dbre-lab.md) · [Standalone code](09-devops-sre-automation/labs/087/README.md). Prometheus Python client exporter, OpenTelemetry SDK demo, psutil host sampling, threshold/hysteresis/deduplication, SLO error budgets and 24 offline tests published. Local prototype passed 24 tests; committed code and live exporters/CI require separate validation.

- Chapter 090 — Python DevOps/SRE Automation Production Capstone: [Tutorial](09-devops-sre-automation/090-python-devops-sre-automation-production-capstone.md) · [Hands-on lab](09-devops-sre-automation/labs/090-devops-sre-automation-production-capstone-lab.md) · [Standalone code](09-devops-sre-automation/labs/090/README.md). Integrated synthetic inventory, monitoring, SLO budgets, burn rates, incident correlation, readiness, simulated approval, sandbox-only idempotent marker and JSONL audit. Offline tests and production incident drills published; committed runtime/CI validation pending. Part 09 completed (10/10).

## Part 10 — Kubernetes, AWS, Azure and GCP
Published: **10/10** (Chapters 091–100; Part 10 complete). Chapter 091 — [Kubernetes API and Cloud-Native Platform Engineering](10-kubernetes-cloud-platform-engineering/091-python-kubernetes-api-cloud-native-platform-engineering.md) · [Hands-on lab](10-kubernetes-cloud-platform-engineering/labs/091-kubernetes-api-cloud-native-sre-dbre-lab.md) · [Executable code](10-kubernetes-cloud-platform-engineering/labs/091/README.md). Offline fake-client inventory, pagination, watch replay, retry, rollout health and optional read-only Kubernetes SDK adapter. Committed runtime tests, CI and live cluster validation pending.

- Chapter 092 — [Python Kubernetes Controllers, Operators and Reconciliation Automation](10-kubernetes-cloud-platform-engineering/092-python-kubernetes-controllers-operators-reconciliation-automation.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/092-kubernetes-controllers-operators-reconciliation-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/092/README.md). Custom-resource plans, fake API, deduplicating queue, synthetic watch/relist, lease fencing, finalizer holds, bounded retries, offline tests and incident simulations published. Runtime/CI and live Kubernetes validation pending.

- Chapter 093 — [Python Kubernetes Deployment, GitOps and Release Automation](10-kubernetes-cloud-platform-engineering/093-python-kubernetes-deployment-gitops-release-automation.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/093-kubernetes-gitops-release-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/093/README.md). Immutable image digest, Git revision drift, rollout health, canary error/latency gates, simulated approval and rollback proposals, 33 offline automated tests, incident simulations and 100-point assessment. Local development copy passed 33 tests; committed runtime/CI and live Kubernetes/GitOps validation pending.

- Chapter 094 — [Python AWS Infrastructure and Cloud Operations Automation](10-kubernetes-cloud-platform-engineering/094-python-aws-infrastructure-cloud-operations-automation.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/094-aws-infrastructure-cloud-operations-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/094/README.md). boto3 IAM/STS, EC2/EKS/RDS, CloudWatch monitoring design, inventory, pagination, capacity, cost proxy, simulated approval, dry-run, offline tests and optional read-only boto3 adapter. Committed runtime/CI and live AWS validation pending.

- Chapter 095 — [Python Azure Infrastructure and Cloud Operations Automation](10-kubernetes-cloud-platform-engineering/095-python-azure-infrastructure-cloud-operations-automation.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/095-azure-infrastructure-cloud-operations-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/095/README.md). Microsoft Entra ID, managed identities, VM/AKS/PostgreSQL inventory design, Azure Monitor, capacity and cost checks, dry-run approval, offline tests and optional read-only Azure SDK adapter. Runtime/CI and live Azure validation pending.

- Chapter 096 — [Python Google Cloud Infrastructure and Operations Automation](10-kubernetes-cloud-platform-engineering/096-python-google-cloud-infrastructure-operations-automation.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/096-gcp-infrastructure-operations-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/096/README.md). IAM/ADC, Workload Identity, Compute/GKE/Cloud SQL inventory design, Cloud Monitoring, capacity, cost proxy, dry-run approval, offline tests and optional read-only GCP SDK adapter. Runtime/CI and live GCP validation pending.

- Chapter 097 — [Python Multi-Cloud Infrastructure Inventory and Governance](10-kubernetes-cloud-platform-engineering/097-python-multi-cloud-infrastructure-inventory-governance.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/097-multi-cloud-inventory-governance-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/097/README.md). AWS/Azure/GCP normalized resource models, identity and scope, ownership/tagging, snapshot drift, compliance, capacity, FinOps, bounded pagination, dry-run advisory approvals and offline automated tests. Runtime/CI and live cloud integrations pending.

- Chapter 098 — [Python Multi-Cloud Observability and Incident Automation](10-kubernetes-cloud-platform-engineering/098-python-multi-cloud-observability-incident-automation.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/098-multi-cloud-observability-incident-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/098/README.md). AWS CloudWatch/Azure Monitor/GCP Monitoring integration design, OpenTelemetry, normalized telemetry, SLO/error-budget checks, alert deduplication, incident correlation, advisory approval gates, dry-run and 36 offline tests. Equivalent local tests passed; committed CI and live cloud integration pending.

- Chapter 099 — [Python Cloud Platform Security, Secrets and Compliance Automation](10-kubernetes-cloud-platform-engineering/099-python-cloud-platform-security-secrets-compliance-automation.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/099-cloud-security-secrets-compliance-sre-dbre-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/099/README.md). AWS IAM/Secrets Manager, Azure Entra ID/Key Vault, GCP IAM/Secret Manager, Kubernetes Secrets, workload identities, metadata-only inventory, policy-as-code, rotation advisory, independent approval, audit, dry-run and 36 automated offline tests. Equivalent local implementation passed 36 tests; exact committed CI and live provider validation pending.

- **Part 10 complete — Chapters 091–100 (10/10 published).** Publication milestone only; live integration and production validation remain pending.
- Chapter 100 — [Python Cloud-Native Platform Engineering Production Capstone](10-kubernetes-cloud-platform-engineering/100-python-cloud-native-platform-engineering-production-capstone.md) · [SRE/DBRE lab](10-kubernetes-cloud-platform-engineering/labs/100-cloud-native-platform-engineering-production-capstone-lab.md) · [Executable project](10-kubernetes-cloud-platform-engineering/labs/100/README.md). Kubernetes/GitOps, AWS/Azure/GCP inventory, SLOs, incidents, IAM/secrets, capacity, FinOps, approval-gated advisory automation, dry-run, idempotency, 51 offline tests and a 100-point assessment. Equivalent local tests passed; exact committed revision, CI and live cloud integrations remain pending.

## Part 11 — Production Security and Performance

- **Published: 10/10 (Chapters 101–110); Part 11 complete.**
- Chapter 101 — [Python Production Security Architecture and Secure Coding](11-production-security-performance/101-python-production-security-architecture-secure-coding.md) · [SRE/DBRE lab](11-production-security-performance/labs/101-production-security-secure-coding-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/101/README.md). Threat modeling, OWASP, strict input validation, authorization model, supply-chain integrity, secrets redaction, advisory approvals, incident simulations and automated tests. Exact committed test execution, CI and production security review pending.

- Chapter 102 — [Python Identity, Authentication and Authorization for Production Systems](11-production-security-performance/102-python-identity-authentication-authorization-production-systems.md) · [SRE/DBRE lab](11-production-security-performance/labs/102-identity-authentication-authorization-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/102/README.md). OAuth 2.0, OIDC, JWT verification architecture, RBAC/ABAC, tenant isolation, AWS/Azure/GCP/Kubernetes workload identity, approval, replay and redacted audit. Offline policy engine and automated tests published; exact committed execution, CI, live identity-provider integration and production security review pending.

- Chapter 103 — [Python Secrets Management, Encryption and Key Lifecycle Automation](11-production-security-performance/103-python-secrets-management-encryption-key-lifecycle-automation.md) · [SRE/DBRE lab](11-production-security-performance/labs/103-secrets-encryption-key-lifecycle-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/103/README.md). Cryptography, envelope encryption, TLS, AWS KMS/Secrets Manager, Azure Key Vault, GCP Cloud KMS/Secret Manager, Kubernetes Secrets, metadata-only rotation policy, approval, incident simulations and automated tests. Runtime execution, CI, real cryptographic and provider integration validation pending.

- Chapter 104 — [Python Security Auditing, Compliance Automation and Policy-as-Code](11-production-security-performance/104-python-security-auditing-compliance-automation-policy-as-code.md) · [SRE/DBRE lab](11-production-security-performance/labs/104-security-auditing-compliance-policy-as-code-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/104/README.md). CIS/NIST/SOC 2 illustrative mappings, AWS/Azure/GCP/Kubernetes audit evidence architecture, Python policy-as-code, freshness/completeness, compliance drift, SHA-256 evidence reports, expiring exceptions, approval-gated advisory automation, incident simulations and automated tests. Exact committed execution, CI, signed evidence and live integrations pending.

- Chapter 105 — [Python Secure Software Supply Chain and Dependency Risk Automation](11-production-security-performance/105-python-secure-software-supply-chain-dependency-risk-automation.md) · [SRE/DBRE lab](11-production-security-performance/labs/105-secure-software-supply-chain-dependency-risk-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/105/README.md). Python dependency pinning, SBOM/SLSA/provenance architecture, synthetic vulnerability assessment, artifact hash checks, GitHub Actions security, approval gates, incident simulations and automated tests. Exact committed test execution, CI, live vulnerability scanning, valid CycloneDX/SPDX output and signature verification pending.

- Chapter 106 — [Python Application Performance Profiling and Optimization](11-production-security-performance/106-python-application-performance-profiling-optimization.md) · [SRE/DBRE lab](11-production-security-performance/labs/106-application-performance-profiling-optimization-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/106/README.md). cProfile, tracemalloc, py-spy design, benchmarking, interpolated p50/p95/p99, asyncio/threads, synthetic latency/CPU/memory incidents, PostgreSQL/Elasticsearch/MongoDB/Kubernetes performance runbooks and automated tests. Exact committed execution, CI and live workload validation pending.

- Chapter 107 — [Python High-Performance Concurrency, Async and Parallel Processing](11-production-security-performance/107-python-high-performance-concurrency-async-parallel-processing.md) · [SRE/DBRE lab](11-production-security-performance/labs/107-high-performance-concurrency-async-parallel-processing-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/107/README.md). Threading, multiprocessing, asyncio, concurrent.futures, GIL/free-threaded builds, synchronization, backpressure, cancellation, resource limits, synthetic benchmarking and PostgreSQL/Elasticsearch/MongoDB/Kafka/Kubernetes incident simulations. Automated test source published; exact committed execution, CI and production validation pending.

- Chapter 108 — [Python Production Observability, Tracing and Reliability Engineering](11-production-security-performance/108-python-production-observability-tracing-reliability-engineering.md) · [SRE/DBRE lab](11-production-security-performance/labs/108-production-observability-tracing-reliability-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/108/README.md). OpenTelemetry/OTLP architecture, distributed trace graph validation, structured logging, Prometheus metrics, RED/USE, SLI/SLO/error budgets, burn rates, synthetic incident correlation and PostgreSQL/Elasticsearch/MongoDB/Kafka/Kubernetes runbooks. Test source published; exact committed execution, CI, real exporters and production acceptance pending.

- Chapter 109 — [Python Resilience Engineering, Fault Injection and Chaos Testing](11-production-security-performance/109-python-resilience-engineering-fault-injection-chaos-testing.md) · [SRE/DBRE lab](11-production-security-performance/labs/109-resilience-engineering-fault-injection-chaos-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/109/README.md). Retry/backoff/jitter, circuit breakers, bulkheads, timeout and error-budget policies, offline chaos safety simulation, incident exercises and automated tests. Exact committed execution, CI and live integration validation pending.

- Chapter 110 — [Python Production Security, Performance and Reliability Capstone](11-production-security-performance/110-python-production-security-performance-reliability-capstone.md) · [SRE/DBRE lab](11-production-security-performance/labs/110-production-security-performance-reliability-capstone-sre-dbre-lab.md) · [Executable project](11-production-security-performance/labs/110/README.md). Integrates Chapters 101–109: identity, secrets, compliance, supply-chain metadata, p99 profiling budgets, concurrency limits, SLOs, retries, redaction and advisory release gates. Automated tests published; exact committed execution, CI, security review and production integration validation pending. Part 11 complete.

- Part 12 — Enterprise Capstone Projects: **10/10** chapters published; 0 remaining.

- Chapter 111 — [Enterprise Python SRE/DBRE Capstone Architecture and Project Foundations](12-enterprise-capstones/111-enterprise-python-sre-dbre-capstone-architecture-project-foundations.md) · [Complete SRE/DBRE lab](12-enterprise-capstones/labs/111-enterprise-python-architecture-project-foundations-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/111/README.md). Architecture, API/worker boundaries, PostgreSQL/Elasticsearch/MongoDB/Redis/Kafka/Kubernetes patterns, security, capacity, SLOs, offline simulator and automated tests. Exact committed execution, CI, live integration and production acceptance pending.

- Chapter 112 — [Enterprise Python API Services, Contracts and Data Access Integration](12-enterprise-capstones/112-enterprise-python-api-services-contracts-data-access-integration.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/112-enterprise-python-api-contracts-data-access-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/112/README.md). REST contracts, validation, role gates, idempotency, PostgreSQL optimistic revisions/pool limits, Elasticsearch search, MongoDB documents, Redis TTL, timeout budgets, telemetry, offline tests and incident runbooks. Exact committed execution, CI, live integration and production acceptance pending.

- Chapter 113 — [Enterprise Python Event-Driven Workers, Kafka Integration and Reliable Data Pipelines](12-enterprise-capstones/113-enterprise-python-event-driven-workers-kafka-reliable-data-pipelines.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/113-event-driven-kafka-reliable-pipelines-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/113/README.md). Kafka partitions/offsets, in-memory outbox, CDC architecture, idempotent consumer model, simulated DLQ, backpressure, retries, lag/SLO, automated tests and incident runbooks. Exact committed execution, CI, live Kafka/CDC and production acceptance pending.

- Chapter 114 — [Enterprise Python Data Pipeline Orchestration, CDC Reconciliation and Recovery](12-enterprise-capstones/114-enterprise-python-data-pipeline-orchestration-cdc-reconciliation-recovery.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/114-data-pipeline-orchestration-cdc-reconciliation-recovery-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/114/README.md). Workflow DAGs, PostgreSQL/MongoDB CDC, Kafka integration, Elasticsearch/Snowflake projections, checkpointing, replay, reconciliation, backfills, automated tests and incident runbooks. Exact committed execution, CI, live integration and production acceptance pending.

- Chapter 115 — [Enterprise Python Observability, SLOs, Incident Response and Reliability Operations](12-enterprise-capstones/115-enterprise-python-observability-slos-incident-response-reliability-operations.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/115-enterprise-observability-slo-incident-response-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/115/README.md). OTel architecture, RED/USE, structured logs, traces, SLO/error budgets, burn alerts, incident correlation, on-call workflows, automated tests and runbooks. Exact committed execution, CI, live telemetry integration and production acceptance pending.

- Chapter 116 — [Enterprise Python Security, Compliance and Disaster Recovery Operations](12-enterprise-capstones/116-enterprise-python-security-compliance-disaster-recovery-operations.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/116-enterprise-security-compliance-disaster-recovery-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/116/README.md). IAM/RBAC, workload identity, secrets metadata, encryption, supply chain, compliance evidence, backup verification, RPO/RTO, disaster recovery gates, automated tests and runbooks. Exact committed execution, CI, live restore drills and production acceptance pending.

- Chapter 117 — [Enterprise Python Capacity Planning, Performance Engineering and FinOps Capstone](12-enterprise-capstones/117-enterprise-python-capacity-planning-performance-finops-capstone.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/117-capacity-performance-finops-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/117/README.md). Python profiling, workload/CPU/memory/IOPS forecasting, Kubernetes scaling, database connections/storage, load-test SLOs, FinOps attribution, automated tests and incident runbooks. Exact committed execution, CI, live load testing and production acceptance pending.

- Chapter 118 — [Enterprise Python Multi-Region High Availability, Failover and Recovery Capstone](12-enterprise-capstones/118-enterprise-python-multi-region-high-availability-failover-recovery-capstone.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/118-multi-region-ha-failover-recovery-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/118/README.md). Multi-region HA, leader/quorum/fencing concepts, split-brain prevention, PostgreSQL/MongoDB/Kafka/Elasticsearch/Redis/Snowflake DR, RPO/RTO, synthetic chaos, automated tests and runbooks. Exact committed execution, CI, staging DR drills and production acceptance pending.

- Chapter 119 — [Enterprise Python Production Readiness, Chaos Engineering and Reliability Acceptance Capstone](12-enterprise-capstones/119-enterprise-python-production-readiness-chaos-reliability-acceptance-capstone.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/119-production-readiness-chaos-reliability-acceptance-sre-dbre-lab.md) · [Executable project](12-enterprise-capstones/labs/119/README.md). Architecture reviews, deployment gates, OTel/SLO/error budgets, security, capacity, backup/DR, synthetic chaos planning, 40 incident scenarios, automated tests, runbooks and 100-point acceptance. Exact committed execution, CI, staging chaos drills and production acceptance pending.

- Chapter 120 — [Enterprise Python Final SRE/DevOps/DBRE Capstone, Operational Assessment and Curriculum Completion](12-enterprise-capstones/120-enterprise-python-final-sre-devops-dbre-capstone-operational-assessment.md) · [SRE/DBRE lab](12-enterprise-capstones/labs/120-enterprise-final-platform-sre-dbre-assessment-lab.md) · [Executable project](12-enterprise-capstones/labs/120/README.md). End-to-end offline API/event/CDC/Kafka-like simulator, PostgreSQL/MongoDB source architecture, Elasticsearch/Snowflake reconciliation, Redis/Kubernetes design, security, SLOs, capacity, DR, 40 incidents, automated tests, runbooks and final 100-point acceptance. Exact committed execution, CI, staging integration and production acceptance pending.

## Current review

See the [quality report](QUALITY.md) for the latest checks and remaining limits. The milestones above record authoring history. They do not establish deployment or production acceptance.
