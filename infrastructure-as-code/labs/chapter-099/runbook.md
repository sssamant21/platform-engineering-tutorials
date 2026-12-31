# Chapter 099 — Operational response

### R01 — AWS EC2/EKS rightsizing and capacity

Service SRE compares peak demand with surviving node capacity. Stop consolidation on rising queues, restore the approved pool size and repeat load and drain tests.

### R02 — AWS RDS/Aurora storage and DBRE safety

DBRE checks storage latency and restore throughput. Suspend tier changes when recovery targets fail. Retain the source and validate a restored copy before cutover. Do not assume an in-place storage decrease is available.

### R03 — AWS Savings Plans and RI utilization

FinOps pauses renewal, reconciles eligible hourly usage with benefits and models the remaining term. Finance reviews unused fees and signs off on the revised forecast.

### R04 — Azure VM/AKS reservations and savings plans

The Azure owner maps each VM and node pool to region, SKU and benefit scope. Replay a move or shutdown, then compare effective rates before selecting a commitment.

### R05 — GCP Compute/GKE committed-use discounts

The billing owner checks the discount model and project sharing. Reconstruct covered usage after GKE scaling and reconcile the benefit to the export before renewal.

### R06 — Kubernetes autoscaling, requests and limits

Platform SRE checks pending pods, CPU throttling and HPA metrics. Restore prior requests if scaling regresses. Repeat a node drain with topology constraints in place.

### R07 — GPU, Spot and capacity reservations

The batch owner measures interruption cost and checkpoint age. Redirect critical work to approved stable capacity and verify restart time and job deadlines.

### R08 — PostgreSQL/MongoDB/Redis stateful rightsizing

DBRE checks write lag, working set, eviction and memory pressure. Stop downsizing on saturation and restore capacity. Verify failover, data integrity and recovery from backup.

### R09 — Kafka/MSK/Elasticsearch/OpenSearch retention and storage

Streaming and search owners inspect in-sync replicas, shard placement and disk growth. Freeze lifecycle changes until the data owner confirms retention. Test replay and query completeness.

### R10 — Snowflake warehouse credits and query economics

Analytics engineering compares completed queries, credits, queue time and resume frequency. Include the 60-second minimum each time compute is provisioned. Reverse scheduling changes if freshness suffers.

### R11 — Network, storage, backup and observability lifecycle

Storage and security owners inventory required copies and audit windows. Suspend expiration on a gap, test retrieval and confirm that savings include transfer and recovery charges.

### R12 — FinOps change approval, rollback, audit and acceptance

The change owner binds evidence to the reviewed revision. Incident command coordinates rollback for regressions. Finance reconciles normalized outcomes after billing closes and records residual risks.
