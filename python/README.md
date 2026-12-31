# Python programming

**Author and Maintainer — Surendra Samant**

[Copyright and licensing](../COPYRIGHT.md)

Learn Python by building small programs, predicting their output and testing changes. Start with a reading log and finish with a [community library](12-enterprise-capstones/community-library/README.md) that can recover its records from a backup. No experience in systems administration is required.

Each numbered link opens the source for the sentence just before it. The quality report includes a searchable citation register with terms to find in each source. Look under **Official references and further reading** for the publisher and page title. The additional reading covers related topics and lab tools. Sample thresholds, scores and fictional records belong to the exercises.

## Choose a route

- **New to Python?** [Start your reading log](01-python-fundamentals/001-introduction-to-python.md) and [set up Python](01-python-fundamentals/002-python-installation-vscode-git-virtual-environments.md). Use any text editor. Chapters 003–009 introduce page counts, decisions, loops, text, collections and input. Finish with the [reading report and five practice cases](01-python-fundamentals/010-python-fundamentals-system-health-checker-capstone.md).
- **General programming** · Follow the opening examples in Chapters 003–120. For standalone examples, save each one separately as `practice.py`, run `python practice.py` and compare the output. Keep the named project files together for Chapters 025–030. Use Python 3.12 with pip and SQLite support. Chapter 027 reads pip’s package metadata. If `python -m pip --version` fails, return to the environment setup in Chapter 002. The Chapter 061–070 reading goal project uses pytest and lists its installation steps in the project folder. Later exercises introduce testing, concurrency and databases. The examples use fictional data.
- **Applied practice** · Each chapter links to an optional extended lab. Many use site reliability engineering (SRE), database reliability engineering (DBRE) or software delivery (DevOps) scenarios. A health check classifies a measurement, telemetry means recorded observations, and a threshold is a boundary for a decision.
- **Specializations** · Chapters 081–120 start with local exercises. Pick a topic or build the library project in Part 12. The longer labs have separate prerequisites. Use isolated environments for any real service, paid resource or operation that changes data.

Part 1 uses syntax available since 3.10. That release has reached end of life. Choose a supported Python release for new installations. Use Python 3.12 for the full course. Chapter 057 uses `asyncio.TaskGroup`, introduced in Python 3.11.

On Windows use `py -3` and on macOS or Linux use `python3` if needed outside a virtual environment. Within one, use its interpreter. Run examples as scripts with assertions enabled. See the [Python tutorial](https://docs.python.org/3.12/tutorial/) and [virtual environments guide](https://docs.python.org/3.12/library/venv.html).

## Course directory

- [001–010 · Getting started](#part-1)
- [011–020 · Collections and algorithms](#part-2)
- [021–030 · Functions, modules and packages](#part-3)
- [031–040 · Object-oriented design](#part-4)
- [041–050 · Files, errors and configuration](#part-5)
- [051–060 · Typing, iterators and concurrency](#part-6)
- [061–070 · Testing and debugging](#part-7)
- [071–080 · APIs, networking and databases](#part-8)
- [081–090 · Automation and reliability](#part-9)
- [091–100 · Kubernetes and cloud platforms](#part-10)
- [101–110 · Security and performance](#part-11)
- [111–120 · Applied projects](#part-12)

## Part 1

**Getting started**

| Chapter | Practice | Extended lab |
|---|---|---|
| [001 · Introduction to Python](01-python-fundamentals/001-introduction-to-python.md) | Print a greeting | [Lab 001](01-python-fundamentals/labs/001-introduction-lab.md) |
| [002 · Setup and virtual environments](01-python-fundamentals/002-python-installation-vscode-git-virtual-environments.md) | Check your interpreter | [Lab 002](01-python-fundamentals/labs/002-python-development-environment-lab.md) |
| [003 · Syntax, Variables and Basic Data Types](01-python-fundamentals/003-python-syntax-variables-basic-data-types.md) | Count pages | [Lab 003](01-python-fundamentals/labs/003-python-types-capacity-check-lab.md) |
| [004 · Operators, Expressions and Type Conversion](01-python-fundamentals/004-operators-expressions-type-conversion.md) | Pack boxes | [Lab 004](01-python-fundamentals/labs/004-resource-headroom-calculator-lab.md) |
| [005 · Conditional Statements and Decision Making](01-python-fundamentals/005-conditional-statements-decision-making.md) | Choose a ticket | [Lab 005](01-python-fundamentals/labs/005-alert-classification-engine-lab.md) |
| [006 · Loops, Iteration and Control Flow](01-python-fundamentals/006-loops-iteration-control-flow.md) | Total reading time | [Lab 006](01-python-fundamentals/labs/006-multi-node-health-check-lab.md) |
| [007 · Strings and Text Processing](01-python-fundamentals/007-strings-text-processing.md) | Clean a title | [Lab 007](01-python-fundamentals/labs/007-sre-log-parsing-lab.md) |
| [008 · Lists, Tuples, Sets and Dictionaries](01-python-fundamentals/008-lists-tuples-sets-dictionaries.md) | Count distinct choices | [Lab 008](01-python-fundamentals/labs/008-sre-inventory-reconciliation-lab.md) |
| [009 · User Input, Output and Formatting](01-python-fundamentals/009-user-input-output-formatting.md) | Format a receipt | [Lab 009](01-python-fundamentals/labs/009-sre-cli-report-generator-lab.md) |
| [010 · Fundamentals project](01-python-fundamentals/010-python-fundamentals-system-health-checker-capstone.md) | Build a reading report | [Lab 010](01-python-fundamentals/labs/010-system-health-checker-capstone-lab.md) |

## Part 2

**Collections and algorithms**

Use the reading club examples in order or run each one independently. Save one Python block at a time as `club.py` and run `python club.py`. The text block below each program shows what to expect. The optional labs explore the same ideas with engineering data.

| Chapter | Practice | Extended lab |
|---|---|---|
| [011 · Advanced List Operations and Comprehensions](02-data-types-algorithms/011-advanced-list-operations-comprehensions.md) | Select reading days | [Lab 011](02-data-types-algorithms/labs/011-fleet-metrics-transformation-lab.md) |
| [012 · Advanced Dictionaries, Sets and Data Modeling](02-data-types-algorithms/012-advanced-dictionaries-sets-data-modeling.md) | Compare book requests | [Lab 012](02-data-types-algorithms/labs/012-configuration-drift-inventory-lab.md) |
| [013 · Tuples, NamedTuples, Dataclasses and Structured Records](02-data-types-algorithms/013-tuples-namedtuples-dataclasses-structured-records.md) | Describe a loan | [Lab 013](02-data-types-algorithms/labs/013-typed-infrastructure-inventory-lab.md) |
| [014 · Stacks, Queues and Deques](02-data-types-algorithms/014-stacks-queues-deques-operational-workflows.md) | Undo a request | [Lab 014](02-data-types-algorithms/labs/014-incident-queue-priority-dispatcher-lab.md) |
| [015 · Sorting, Searching and Algorithmic Complexity](02-data-types-algorithms/015-sorting-searching-algorithmic-complexity.md) | Find qualifying books | [Lab 015](02-data-types-algorithms/labs/015-latency-sorting-search-lab.md) |
| [016 · Recursion, Iteration and Recursive Data Structures](02-data-types-algorithms/016-recursion-iteration-recursive-data-structures.md) | Visit nested shelves | [Lab 016](02-data-types-algorithms/labs/016-configuration-tree-analyzer-lab.md) |
| [017 · Hashing, Lookup Tables and Deduplication](02-data-types-algorithms/017-hashing-lookup-tables-deduplication.md) | Detect repeated requests | [Lab 017](02-data-types-algorithms/labs/017-sre-event-deduplication-lab.md) |
| [018 · Iterators, Generators and Lazy Data Processing](02-data-types-algorithms/018-iterators-generators-lazy-data-processing.md) | Read sessions lazily | [Lab 018](02-data-types-algorithms/labs/018-sre-streaming-log-analyzer-lab.md) |
| [019 · Algorithmic Patterns: Two Pointers, Sliding Windows and Frequency Maps](02-data-types-algorithms/019-two-pointers-sliding-windows-frequency-maps.md) | Track rolling totals | [Lab 019](02-data-types-algorithms/labs/019-rolling-sre-error-rate-lab.md) |
| [020 · Collections and algorithms project](02-data-types-algorithms/020-sre-telemetry-analyzer-capstone.md) | Choose the next book | [Lab 020](02-data-types-algorithms/labs/020-sre-telemetry-analyzer-capstone-lab.md) |

## Part 3

**Functions, modules and packages**

Chapters 021–024 introduce functions through reading-club exercises. In Chapters 025–030, keep the same project folder as you turn a daily reading goal into an installed command. You can also [run the completed planner](03-functions-modules-packages/reading-project/README.md) directly.

| Chapter | Practice | Extended lab |
|---|---|---|
| [021 · Functions as Reusable Interfaces: Parameters, Return Values and Contracts](03-functions-modules-packages/021-functions-reusable-interfaces-parameters-returns-contracts.md) | Plan a week of reading | [Lab 021](03-functions-modules-packages/labs/021-sre-alert-classification-functions-lab.md) |
| [022 · Function Scope, Closures and Higher-Order Functions](03-functions-modules-packages/022-function-scope-closures-higher-order-functions.md) | Make a goal checker | [Lab 022](03-functions-modules-packages/labs/022-sre-policy-factory-callback-lab.md) |
| [023 · Lambda Expressions, map, filter, reduce and Functional Composition](03-functions-modules-packages/023-lambda-map-filter-reduce-functional-composition.md) | Count words in titles | [Lab 023](03-functions-modules-packages/labs/023-functional-sre-telemetry-pipeline-lab.md) |
| [024 · Decorators and functools](03-functions-modules-packages/024-decorators-functools-reusable-operational-instrumentation.md) | Decorate a summary | [Lab 024](03-functions-modules-packages/labs/024-instrumented-sre-probe-lab.md) |
| [025 · Modules, Imports and Package Organization](03-functions-modules-packages/025-python-modules-imports-package-organization.md) | Create the readclub package | [Lab 025](03-functions-modules-packages/labs/025-packaged-sre-health-classifier-lab.md) |
| [026 · Virtual Environments, Dependency Management and Reproducible Builds](03-functions-modules-packages/026-virtual-environments-dependency-management-reproducible-builds.md) | Check your environment | [Lab 026](03-functions-modules-packages/labs/026-reproducible-sre-wheel-build-lab.md) |
| [027 · Packaging, Publishing and Artifact Supply-Chain Security](03-functions-modules-packages/027-python-packaging-publishing-artifact-supply-chain-security.md) | Build the first wheel | [Lab 027](03-functions-modules-packages/labs/027-sre-artifact-provenance-packaging-lab.md) |
| [028 · Project Configuration, Environment Variables and Secrets Hygiene](03-functions-modules-packages/028-python-project-configuration-environment-variables-secrets-hygiene.md) | Set a default duration | [Lab 028](03-functions-modules-packages/labs/028-layered-sre-configuration-secrets-hygiene-lab.md) |
| [029 · Command-line interfaces with argparse](03-functions-modules-packages/029-python-cli-design-argparse-operational-user-experience.md) | Parse a command | [Lab 029](03-functions-modules-packages/labs/029-operational-sre-cli-argparse-lab.md) |
| [030 · Functions and packaging project](03-functions-modules-packages/030-functions-modules-packaging-production-ready-sre-cli-capstone.md) | Install the reading planner | [Lab 030](03-functions-modules-packages/labs/030-production-ready-sre-cli-capstone-lab.md) |

## Part 4

**Object-oriented design**

Follow a library from its first book to a working lending system. Each chapter begins with an independent example. The [completed library project](04-object-oriented-programming/library-project/README.md) includes a runnable program and 16 tests. The engineering labs are optional.

| Chapter | Practice | Extended lab |
|---|---|---|
| [031 · Classes, Objects and Encapsulation](04-object-oriented-programming/031-python-classes-objects-encapsulation.md) | Track a book’s state | [Lab 031](04-object-oriented-programming/labs/031-object-oriented-sre-dbre-monitoring-lab.md) |
| [032 · Instance Methods, Class Methods, Static Methods and Object Lifecycle](04-object-oriented-programming/032-instance-class-static-methods-object-lifecycle.md) | Create a library card | [Lab 032](04-object-oriented-programming/labs/032-sre-dbre-probe-factories-lifecycle-lab.md) |
| [033 · Inheritance, Method Overriding and `super()`](04-object-oriented-programming/033-inheritance-method-overriding-super.md) | Extend a loan | [Lab 033](04-object-oriented-programming/labs/033-inheritance-sre-dbre-health-adapters-lab.md) |
| [034 · Polymorphism, Duck Typing and Protocol-Based Design](04-object-oriented-programming/034-polymorphism-duck-typing-protocol-based-design.md) | Print different labels | [Lab 034](04-object-oriented-programming/labs/034-protocol-based-sre-dbre-adapters-lab.md) |
| [035 · Abstract Base Classes, Interfaces and Composition Patterns](04-object-oriented-programming/035-abstract-base-classes-interfaces-composition-patterns.md) | Choose a lending policy | [Lab 035](04-object-oriented-programming/labs/035-composable-sre-dbre-health-service-lab.md) |
| [036 · Dataclasses, Properties and Python Object Models](04-object-oriented-programming/036-dataclasses-properties-python-object-models.md) | Calculate pages remaining | [Lab 036](04-object-oriented-programming/labs/036-immutable-sre-dbre-telemetry-object-models-lab.md) |
| [037 · Magic Methods, Dunder Protocols and Operator Overloading](04-object-oriented-programming/037-magic-methods-dunder-protocols-operator-overloading.md) | Combine two shelves | [Lab 037](04-object-oriented-programming/labs/037-python-object-protocols-sre-dbre-metrics-lab.md) |
| [038 · Iterators, Generators and Lazy Object-Oriented Pipelines](04-object-oriented-programming/038-iterators-generators-lazy-object-oriented-pipelines.md) | Filter a catalog lazily | [Lab 038](04-object-oriented-programming/labs/038-streaming-sre-dbre-telemetry-pipeline-lab.md) |
| [039 · Context Managers, Resource Management and Exception-Safe Operations](04-object-oriented-programming/039-context-managers-resource-management-exception-safe-operations.md) | Return a reading-room loan | [Lab 039](04-object-oriented-programming/labs/039-exception-safe-sre-dbre-resource-management-lab.md) |
| [040 · Object-oriented project](04-object-oriented-programming/040-object-oriented-sre-dbre-production-capstone.md) | Build a lending library | [Lab 040](04-object-oriented-programming/labs/040-object-oriented-sre-dbre-production-capstone-lab.md) |

## Part 5

**Files, errors and configuration**

Turn a CSV of current loans into a JSON report. Run the independent examples in order or [start with the project and its eight tests](05-files-exceptions-logging-configuration/loan-report/README.md). The engineering sections and labs are optional.

| Chapter | Practice | Extended lab |
|---|---|---|
| [041 · Files, Paths and Filesystem Operations](05-files-exceptions-logging-configuration/041-files-paths-filesystem-operations.md) | Rename a draft on paper | [Lab 041](05-files-exceptions-logging-configuration/labs/041-safe-filesystem-atomic-sre-report-lab.md) |
| [042 · File Formats, CSV, JSON and Structured Data Processing](05-files-exceptions-logging-configuration/042-file-formats-csv-json-structured-data-processing.md) | Read quoted fields | [Lab 042](05-files-exceptions-logging-configuration/labs/042-structured-sre-dbre-telemetry-ingestion-lab.md) |
| [043 · Exceptions, Custom Errors and Resilient Failure Handling](05-files-exceptions-logging-configuration/043-python-exceptions-custom-errors-resilient-failure-handling.md) | Handle an invalid count | [Lab 043](05-files-exceptions-logging-configuration/labs/043-resilient-sre-dbre-probe-retry-lab.md) |
| [044 · Logging, Structured Logs and Operational Observability](05-files-exceptions-logging-configuration/044-python-logging-structured-logs-operational-observability.md) | Capture a log | [Lab 044](05-files-exceptions-logging-configuration/labs/044-structured-logging-correlation-sre-dbre-lab.md) |
| [045 · Configuration Management and Environment Variables](05-files-exceptions-logging-configuration/045-python-configuration-management-environment-variables.md) | Layer preferences | [Lab 045](05-files-exceptions-logging-configuration/labs/045-configuration-precedence-secrets-drift-sre-dbre-lab.md) |
| [046 · Command-Line Arguments and argparse for Operations](05-files-exceptions-logging-configuration/046-python-command-line-arguments-argparse-operations.md) | Offer a switch | [Lab 046](05-files-exceptions-logging-configuration/labs/046-production-style-sre-dbre-argparse-cli-lab.md) |
| [047 · Regular Expressions and Operational Text Parsing](05-files-exceptions-logging-configuration/047-python-regular-expressions-operational-text-parsing.md) | Extract references | [Lab 047](05-files-exceptions-logging-configuration/labs/047-regex-operational-log-parser-sre-dbre-lab.md) |
| [048 · Dates, Times, Time Zones and Scheduling Fundamentals](05-files-exceptions-logging-configuration/048-python-dates-times-time-zones-scheduling-fundamentals.md) | Calculate a return date | [Lab 048](05-files-exceptions-logging-configuration/labs/048-dst-safe-maintenance-windows-scheduling-sre-dbre-lab.md) |
| [049 · Serialization, Data Validation and Configuration Integration](05-files-exceptions-logging-configuration/049-python-serialization-data-validation-configuration-integration.md) | Check a record | [Lab 049](05-files-exceptions-logging-configuration/labs/049-safe-serialization-configuration-contract-sre-dbre-lab.md) |
| [050 · File processing project](05-files-exceptions-logging-configuration/050-files-exceptions-logging-configuration-production-capstone.md) | Report overdue books | [Lab 050](05-files-exceptions-logging-configuration/labs/050-integrated-files-exceptions-logging-configuration-sre-dbre-capstone-lab.md) |

## Part 6

**Typing, iterators and concurrency**

Use Python 3.11 or later for this part. Save each example in its own script. Compare a simple loop with worker pools in the [reading club project](06-advanced-python-typing-concurrency/reading-lists/README.md). The optional labs use synthetic data.

| Chapter | Practice | Extended lab |
|---|---|---|
| [051 · Advanced Python Type Hints, Protocols and Static Analysis](06-advanced-python-typing-concurrency/051-advanced-python-type-hints-protocols-static-analysis.md) | Annotate a function | [Lab 051](06-advanced-python-typing-concurrency/labs/051-typed-sre-dbre-telemetry-analyzer-lab.md) |
| [052 · Iterators, Generators and Streaming Data Pipelines](06-advanced-python-typing-concurrency/052-python-iterators-generators-streaming-data-pipelines.md) | Read a prefix | [Lab 052](06-advanced-python-typing-concurrency/labs/052-streaming-sre-dbre-telemetry-pipeline-lab.md) |
| [053 · Decorators, Closures and Operational Instrumentation](06-advanced-python-typing-concurrency/053-python-decorators-closures-operational-instrumentation.md) | Reuse calculated values | [Lab 053](06-advanced-python-typing-concurrency/labs/053-decorators-closures-instrumentation-sre-dbre-lab.md) |
| [054 · Context Managers and Resource Lifecycle Management](06-advanced-python-typing-concurrency/054-python-context-managers-resource-lifecycle-management.md) | Guarantee cleanup | [Lab 054](06-advanced-python-typing-concurrency/labs/054-context-managers-resource-lifecycle-sre-dbre-lab.md) |
| [055 · Threading, Locks and Concurrent I/O](06-advanced-python-typing-concurrency/055-python-threading-locks-concurrent-io.md) | Share a counter | [Lab 055](06-advanced-python-typing-concurrency/labs/055-threading-locks-concurrent-io-sre-dbre-lab.md) |
| [056 · Multiprocessing and Process Pools](06-advanced-python-typing-concurrency/056-python-multiprocessing-process-pools.md) | Map work across processes | [Lab 056](06-advanced-python-typing-concurrency/labs/056-multiprocessing-process-pools-sre-dbre-lab.md) |
| [057 · AsyncIO and Asynchronous I/O](06-advanced-python-typing-concurrency/057-python-asyncio-asynchronous-io.md) | Await two results | [Lab 057](06-advanced-python-typing-concurrency/labs/057-asyncio-asynchronous-io-sre-dbre-lab.md) |
| [058 · AsyncIO Queues, Backpressure and Streaming Pipelines](06-advanced-python-typing-concurrency/058-python-asyncio-queues-backpressure-streaming-pipelines.md) | Bound a queue | [Lab 058](06-advanced-python-typing-concurrency/labs/058-asyncio-queues-backpressure-streaming-sre-dbre-lab.md) |
| [059 · Advanced AsyncIO Synchronization and Resilient Concurrency](06-advanced-python-typing-concurrency/059-python-advanced-asyncio-synchronization-resilient-concurrency.md) | Limit concurrency | [Lab 059](06-advanced-python-typing-concurrency/labs/059-advanced-asyncio-synchronization-sre-dbre-lab.md) |
| [060 · Concurrency project](06-advanced-python-typing-concurrency/060-advanced-python-concurrency-capstone.md) | Count titles across files | [Lab 060](06-advanced-python-typing-concurrency/labs/060-advanced-python-concurrency-capstone-sre-dbre-lab.md) |

## Part 7

**Testing and debugging**

Begin with the short examples. Use the [reading goal project](07-testing-debugging-code-quality/reading-goal/README.md) for setup and eleven tests. Save each worked example separately. The optional engineering labs use their own directories and dependencies. The introductory SQLite exercise runs without Docker.

| Chapter | Practice | Extended lab |
|---|---|---|
| [061 · Testing Foundations with unittest and pytest](07-testing-debugging-code-quality/061-python-testing-foundations-unittest-pytest.md) | Test a boundary | [Lab 061](07-testing-debugging-code-quality/labs/061-testing-foundations-unittest-pytest-sre-dbre-lab.md) |
| [062 · Mocking, Test Doubles and Dependency Injection](07-testing-debugging-code-quality/062-python-mocking-test-doubles-dependency-injection.md) | Replace an external call | [Lab 062](07-testing-debugging-code-quality/labs/062-mocking-test-doubles-dependency-injection-sre-dbre-lab.md) |
| [063 · Test Fixtures, Parameterization and Coverage Engineering](07-testing-debugging-code-quality/063-python-test-fixtures-parameterization-coverage-engineering.md) | Check multiple inputs | [Lab 063](07-testing-debugging-code-quality/labs/063-fixtures-parameterization-coverage-sre-dbre-lab.md) |
| [064 · Property-Based Testing and Hypothesis](07-testing-debugging-code-quality/064-python-property-based-testing-hypothesis.md) | Check a property | [Lab 064](07-testing-debugging-code-quality/labs/064-property-based-testing-hypothesis-sre-dbre-lab.md) |
| [065 · Integration Testing and Testcontainers](07-testing-debugging-code-quality/065-python-integration-testing-testcontainers.md) | Test a database round trip | [Lab 065](07-testing-debugging-code-quality/labs/065-integration-testing-testcontainers-sre-dbre-lab.md) |
| [066 · Debugging, Profiling and Diagnostics](07-testing-debugging-code-quality/066-python-debugging-profiling-diagnostics.md) | Measure a function | [Lab 066](07-testing-debugging-code-quality/labs/066-debugging-profiling-diagnostics-sre-dbre-lab.md) |
| [067 · Logging, Structured Diagnostics and Observability Testing](07-testing-debugging-code-quality/067-python-logging-structured-diagnostics-observability-testing.md) | Inspect diagnostics | [Lab 067](07-testing-debugging-code-quality/labs/067-structured-logging-observability-sre-dbre-lab.md) |
| [068 · Static Analysis, Linting and Code Quality Automation](07-testing-debugging-code-quality/068-python-static-analysis-linting-code-quality-automation.md) | Inspect syntax | [Lab 068](07-testing-debugging-code-quality/labs/068-static-analysis-linting-code-quality-sre-dbre-lab.md) |
| [069 · Security Testing and Dependency Auditing](07-testing-debugging-code-quality/069-python-security-testing-dependency-auditing.md) | Reject an unexpected value | [Lab 069](07-testing-debugging-code-quality/labs/069-security-testing-dependency-auditing-sre-dbre-lab.md) |
| [070 · Testing project](07-testing-debugging-code-quality/070-testing-debugging-code-quality-capstone.md) | Catch a reading goal bug | [Lab 070](07-testing-debugging-code-quality/labs/070-testing-debugging-code-quality-capstone-sre-dbre-lab.md) |

## Part 8

**APIs, networking and databases**

Use Python 3.11 or later. The introductory examples lead to a [local HTTP and SQLite catalog](08-apis-networking-databases/catalog/README.md). It uses only the standard library. Keep the advanced PostgreSQL exercises in separate disposable databases.

| Chapter | Practice | Extended lab |
|---|---|---|
| [071 · HTTP Fundamentals, REST APIs and Reliable API Clients](08-apis-networking-databases/071-python-http-fundamentals-rest-apis-reliable-api-clients.md) | Encode a query | [Lab 071](08-apis-networking-databases/labs/071-reliable-http-api-client-sre-dbre-lab.md) |
| [072 · HTTP Authentication, API Security and Production Client Patterns](08-apis-networking-databases/072-python-http-authentication-api-security-production-client-patterns.md) | Inspect request metadata | [Lab 072](08-apis-networking-databases/labs/072-secure-http-authentication-api-client-sre-dbre-lab.md) |
| [073 · HTTP Requests, Sessions, Pagination and Resilient API Integrations](08-apis-networking-databases/073-python-http-requests-sessions-pagination-resilient-api-integrations.md) | Combine pages | [Lab 073](08-apis-networking-databases/labs/073-resilient-http-sessions-pagination-sre-dbre-lab.md) |
| [074 · Async HTTP Clients and Concurrent API Operations](08-apis-networking-databases/074-python-async-http-clients-concurrent-api-operations.md) | Simulate two responses | [Lab 074](08-apis-networking-databases/labs/074-async-http-concurrency-sre-dbre-lab.md) |
| [075 · Socket Programming, DNS and Network Troubleshooting](08-apis-networking-databases/075-python-socket-programming-dns-network-troubleshooting.md) | Interpret an address | [Lab 075](08-apis-networking-databases/labs/075-tcp-udp-dns-tls-network-troubleshooting-sre-dbre-lab.md) |
| [076 · Database Connectivity and Connection Pooling Fundamentals](08-apis-networking-databases/076-python-database-connectivity-connection-pooling-fundamentals.md) | Bind a parameter | [Lab 076](08-apis-networking-databases/labs/076-database-connectivity-pooling-transactions-sre-dbre-lab.md) |
| [077 · PostgreSQL Transactions, Isolation and Reliable Database Operations](08-apis-networking-databases/077-python-postgresql-transactions-isolation-reliable-database-operations.md) | Undo a change | [Lab 077](08-apis-networking-databases/labs/077-postgresql-transactions-isolation-reliability-sre-dbre-lab.md) |
| [078 · Database Query Performance, Batching and Streaming Results](08-apis-networking-databases/078-python-database-query-performance-batching-streaming-results.md) | Read a batch | [Lab 078](08-apis-networking-databases/labs/078-postgresql-query-performance-batching-streaming-sre-dbre-lab.md) |
| [079 · Database Migrations, Schema Evolution and Operational Automation](08-apis-networking-databases/079-python-database-migrations-schema-evolution-operational-automation.md) | Evolve a schema | [Lab 079](08-apis-networking-databases/labs/079-alembic-schema-migrations-expand-contract-sre-dbre-lab.md) |
| [080 · APIs, Networking and Databases Production Integration Capstone](08-apis-networking-databases/080-python-apis-networking-databases-production-integration-capstone.md) | Import a catalog | [Lab 080](08-apis-networking-databases/labs/080-apis-networking-databases-production-integration-capstone-sre-dbre-lab.md) |

## Part 9

**Automation and reliability**

Work with local data before exploring the optional engineering labs. Finish with a [photo organizer](09-devops-sre-automation/photo-plan/README.md) that previews changes without moving files.

| Chapter | Practice | Extended lab |
|---|---|---|
| [081 · Infrastructure Automation, CLI Design and Operational Workflows](09-devops-sre-automation/081-python-infrastructure-automation-cli-design-operational-workflows.md) | Preview a rename | [Lab 081](09-devops-sre-automation/labs/081-safe-infrastructure-cli-automation-sre-devops-dbre-lab.md) |
| [082 · Operating System, Process and Service Automation](09-devops-sre-automation/082-python-operating-system-process-service-automation.md) | Check a child process | [Lab 082](09-devops-sre-automation/labs/082-os-process-service-automation-sre-devops-dbre-lab.md) |
| [083 · Scheduling, Background Jobs and Reliable Task Automation](09-devops-sre-automation/083-python-scheduling-background-jobs-reliable-task-automation.md) | Avoid duplicate reminders | [Lab 083](09-devops-sre-automation/labs/083-scheduling-background-jobs-reliable-task-automation-sre-dbre-lab.md) |
| [084 · Configuration Management, Secrets and Environment Automation](09-devops-sre-automation/084-python-configuration-management-secrets-environment-automation.md) | Choose a language | [Lab 084](09-devops-sre-automation/labs/084-configuration-secrets-environment-automation-sre-dbre-lab.md) |
| [085 · Cloud Infrastructure Automation with AWS, Azure and GCP](09-devops-sre-automation/085-python-cloud-infrastructure-automation-aws-azure-gcp.md) | Compare supplier records | [Lab 085](09-devops-sre-automation/labs/085-multicloud-inventory-automation-sre-devops-dbre-lab.md) |
| [086 · Kubernetes and Container Automation](09-devops-sre-automation/086-python-kubernetes-container-automation.md) | Print only missing copies | [Lab 086](09-devops-sre-automation/labs/086-kubernetes-container-automation-sre-devops-dbre-lab.md) |
| [087 · Infrastructure Monitoring, Metrics and Alert Automation](09-devops-sre-automation/087-python-infrastructure-monitoring-metrics-alert-automation.md) | Count late returns | [Lab 087](09-devops-sre-automation/labs/087-infrastructure-monitoring-metrics-alert-automation-sre-dbre-lab.md) |
| [088 · Incident Response, Diagnostics and Automated Remediation](09-devops-sre-automation/088-python-incident-response-diagnostics-automated-remediation.md) | Suggest a recovery step | [Lab 088](09-devops-sre-automation/labs/088-incident-response-diagnostics-remediation-sre-dbre-lab.md) |
| [089 · Reliability Engineering, SLO Automation and Operational Readiness](09-devops-sre-automation/089-python-reliability-engineering-slo-automation-operational-readiness.md) | Measure on-time delivery | [Lab 089](09-devops-sre-automation/labs/089-slo-reliability-operational-readiness-sre-dbre-lab.md) |
| [090 · DevOps/SRE Automation Production Capstone](09-devops-sre-automation/090-python-devops-sre-automation-production-capstone.md) | Group photos by month | [Lab 090](09-devops-sre-automation/labs/090-devops-sre-automation-production-capstone-lab.md) |

## Part 10

**Kubernetes and cloud platforms**

Practice with local lists and dictionaries. The [stock report](10-kubernetes-cloud-platform-engineering/stock-report/README.md) combines records from two simulated suppliers. Cloud access is optional.

| Chapter | Practice | Extended lab |
|---|---|---|
| [091 · Kubernetes API and Cloud-Native Platform Engineering](10-kubernetes-cloud-platform-engineering/091-python-kubernetes-api-cloud-native-platform-engineering.md) | Find open courses | [Lab 091](10-kubernetes-cloud-platform-engineering/labs/091-kubernetes-api-cloud-native-sre-dbre-lab.md) |
| [092 · Kubernetes Controllers, Operators and Reconciliation Automation](10-kubernetes-cloud-platform-engineering/092-python-kubernetes-controllers-operators-reconciliation-automation.md) | Reconcile a mailing list | [Lab 092](10-kubernetes-cloud-platform-engineering/labs/092-kubernetes-controllers-operators-reconciliation-sre-dbre-lab.md) |
| [093 · Kubernetes Deployment, GitOps and Release Automation](10-kubernetes-cloud-platform-engineering/093-python-kubernetes-deployment-gitops-release-automation.md) | Keep the last good draft | [Lab 093](10-kubernetes-cloud-platform-engineering/labs/093-kubernetes-gitops-release-sre-dbre-lab.md) |
| [094 · AWS Infrastructure and Cloud Operations Automation](10-kubernetes-cloud-platform-engineering/094-python-aws-infrastructure-cloud-operations-automation.md) | Follow a page token | [Lab 094](10-kubernetes-cloud-platform-engineering/labs/094-aws-infrastructure-cloud-operations-sre-dbre-lab.md) |
| [095 · Azure Infrastructure and Cloud Operations Automation](10-kubernetes-cloud-platform-engineering/095-python-azure-infrastructure-cloud-operations-automation.md) | Check calendar permissions | [Lab 095](10-kubernetes-cloud-platform-engineering/labs/095-azure-infrastructure-cloud-operations-sre-dbre-lab.md) |
| [096 · Google Cloud Infrastructure and Operations Automation](10-kubernetes-cloud-platform-engineering/096-python-google-cloud-infrastructure-operations-automation.md) | Keep scanning after an empty page | [Lab 096](10-kubernetes-cloud-platform-engineering/labs/096-gcp-infrastructure-operations-sre-dbre-lab.md) |
| [097 · Multi-Cloud Infrastructure Inventory and Governance](10-kubernetes-cloud-platform-engineering/097-python-multi-cloud-infrastructure-inventory-governance.md) | Keep both stores’ records | [Lab 097](10-kubernetes-cloud-platform-engineering/labs/097-multi-cloud-inventory-governance-sre-dbre-lab.md) |
| [098 · Multi-Cloud Observability and Incident Automation](10-kubernetes-cloud-platform-engineering/098-python-multi-cloud-observability-incident-automation.md) | Compare delivery times | [Lab 098](10-kubernetes-cloud-platform-engineering/labs/098-multi-cloud-observability-incident-sre-dbre-lab.md) |
| [099 · Cloud Platform Security, Secrets and Compliance Automation](10-kubernetes-cloud-platform-engineering/099-python-cloud-platform-security-secrets-compliance-automation.md) | Check article visibility | [Lab 099](10-kubernetes-cloud-platform-engineering/labs/099-cloud-security-secrets-compliance-sre-dbre-lab.md) |
| [100 · Cloud-Native Platform Engineering Production Capstone](10-kubernetes-cloud-platform-engineering/100-python-cloud-native-platform-engineering-production-capstone.md) | Report missing stock | [Lab 100](10-kubernetes-cloud-platform-engineering/labs/100-cloud-native-platform-engineering-production-capstone-lab.md) |

## Part 11

**Security and performance**

Work with invented data and the standard library. The [text importer](11-production-security-performance/text-import/README.md) measures word counting while keeping the message out of its output.

| Chapter | Practice | Extended lab |
|---|---|---|
| [101 · Production Security Architecture and Secure Coding](11-production-security-performance/101-python-production-security-architecture-secure-coding.md) | Validate an export choice | [Lab 101](11-production-security-performance/labs/101-production-security-secure-coding-sre-dbre-lab.md) |
| [102 · Identity, Authentication and Authorization for Production Systems](11-production-security-performance/102-python-identity-authentication-authorization-production-systems.md) | Decide who may edit | [Lab 102](11-production-security-performance/labs/102-identity-authentication-authorization-sre-dbre-lab.md) |
| [103 · Secrets Management, Encryption and Key Lifecycle Automation](11-production-security-performance/103-python-secrets-management-encryption-key-lifecycle-automation.md) | Keep a placeholder out of messages | [Lab 103](11-production-security-performance/labs/103-secrets-encryption-key-lifecycle-sre-dbre-lab.md) |
| [104 · Security Auditing, Compliance Automation and Policy-as-Code](11-production-security-performance/104-python-security-auditing-compliance-automation-policy-as-code.md) | Distinguish refusal from missing consent | [Lab 104](11-production-security-performance/labs/104-security-auditing-compliance-policy-as-code-sre-dbre-lab.md) |
| [105 · Secure Software Supply Chain and Dependency Risk Automation](11-production-security-performance/105-python-secure-software-supply-chain-dependency-risk-automation.md) | Compare package versions | [Lab 105](11-production-security-performance/labs/105-secure-software-supply-chain-dependency-risk-sre-dbre-lab.md) |
| [106 · Application Performance Profiling and Optimization](11-production-security-performance/106-python-application-performance-profiling-optimization.md) | Measure equivalent work | [Lab 106](11-production-security-performance/labs/106-application-performance-profiling-optimization-sre-dbre-lab.md) |
| [107 · High-Performance Concurrency, Async and Parallel Processing](11-production-security-performance/107-python-high-performance-concurrency-async-parallel-processing.md) | Preserve message order | [Lab 107](11-production-security-performance/labs/107-high-performance-concurrency-async-parallel-processing-sre-dbre-lab.md) |
| [108 · Production Observability, Tracing and Reliability Engineering](11-production-security-performance/108-python-production-observability-tracing-reliability-engineering.md) | Find an unfinished checkout | [Lab 108](11-production-security-performance/labs/108-production-observability-tracing-reliability-sre-dbre-lab.md) |
| [109 · Resilience Engineering, Fault Injection and Chaos Testing](11-production-security-performance/109-python-resilience-engineering-fault-injection-chaos-testing.md) | Stop after three attempts | [Lab 109](11-production-security-performance/labs/109-resilience-engineering-fault-injection-chaos-sre-dbre-lab.md) |
| [110 · Production Security, Performance and Reliability Capstone](11-production-security-performance/110-python-production-security-performance-reliability-capstone.md) | Count without printing content | [Lab 110](11-production-security-performance/labs/110-production-security-performance-reliability-capstone-sre-dbre-lab.md) |

## Part 12

**Applied projects**

Build a [community library](12-enterprise-capstones/community-library/README.md) with Python and SQLite. The opening examples are independent. The final project includes a runnable demonstration and 12 tests. The engineering capstones are optional.

| Chapter | Practice | Extended lab |
|---|---|---|
| [111 · Enterprise Python SRE/DBRE Capstone Architecture and Project Foundations](12-enterprise-capstones/111-enterprise-python-sre-dbre-capstone-architecture-project-foundations.md) | Separate a rule from the catalog | [Lab 111](12-enterprise-capstones/labs/111-enterprise-python-architecture-project-foundations-sre-dbre-lab.md) |
| [112 · Enterprise Python API Services, Contracts and Data Access Integration](12-enterprise-capstones/112-enterprise-python-api-services-contracts-data-access-integration.md) | Validate a reservation | [Lab 112](12-enterprise-capstones/labs/112-enterprise-python-api-contracts-data-access-sre-dbre-lab.md) |
| [113 · Enterprise Python Event-Driven Workers, Kafka Integration and Reliable Data Pipelines](12-enterprise-capstones/113-enterprise-python-event-driven-workers-kafka-reliable-data-pipelines.md) | Count one return once | [Lab 113](12-enterprise-capstones/labs/113-event-driven-kafka-reliable-pipelines-sre-dbre-lab.md) |
| [114 · Enterprise Python Data Pipeline Orchestration, CDC Reconciliation and Recovery](12-enterprise-capstones/114-enterprise-python-data-pipeline-orchestration-cdc-reconciliation-recovery.md) | Resume a catalog update | [Lab 114](12-enterprise-capstones/labs/114-data-pipeline-orchestration-cdc-reconciliation-recovery-sre-dbre-lab.md) |
| [115 · Enterprise Python Observability, SLOs, Incident Response and Reliability Operations](12-enterprise-capstones/115-enterprise-python-observability-slos-incident-response-reliability-operations.md) | Measure successful reservations | [Lab 115](12-enterprise-capstones/labs/115-enterprise-observability-slo-incident-response-sre-dbre-lab.md) |
| [116 · Enterprise Python Security, Compliance and Disaster Recovery Operations](12-enterprise-capstones/116-enterprise-python-security-compliance-disaster-recovery-operations.md) | Restore and compare every record | [Lab 116](12-enterprise-capstones/labs/116-enterprise-security-compliance-disaster-recovery-sre-dbre-lab.md) |
| [117 · Enterprise Python Capacity Planning, Performance Engineering and FinOps Capstone](12-enterprise-capstones/117-enterprise-python-capacity-planning-performance-finops-capstone.md) | Estimate storage growth | [Lab 117](12-enterprise-capstones/labs/117-capacity-performance-finops-sre-dbre-lab.md) |
| [118 · Enterprise Python Multi-Region High Availability, Failover and Recovery Capstone](12-enterprise-capstones/118-enterprise-python-multi-region-high-availability-failover-recovery-capstone.md) | Check the second branch | [Lab 118](12-enterprise-capstones/labs/118-multi-region-ha-failover-recovery-sre-dbre-lab.md) |
| [119 · Enterprise Python Production Readiness, Chaos Engineering and Reliability Acceptance Capstone](12-enterprise-capstones/119-enterprise-python-production-readiness-chaos-reliability-acceptance-capstone.md) | Keep the reservation on failure | [Lab 119](12-enterprise-capstones/labs/119-production-readiness-chaos-reliability-acceptance-sre-dbre-lab.md) |
| [120 · Enterprise Python Final SRE/DevOps/DBRE Capstone, Operational Assessment and Curriculum Completion](12-enterprise-capstones/120-enterprise-python-final-sre-devops-dbre-capstone-operational-assessment.md) | Recover a return history | [Lab 120](12-enterprise-capstones/labs/120-enterprise-final-platform-sre-dbre-assessment-lab.md) |

See the [quality report](QUALITY.md) for the checks and limitations of this edition and the [publication history](STATUS.md) for the original milestones. Publication and live integration testing are separate.
