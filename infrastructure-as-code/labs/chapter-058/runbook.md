# Chapter 058 — Terragrunt SRE/DBRE Runbooks

## Preflight
Review toolchain and module pins, include hierarchy, account/region, backend keys, locks, encrypted backups, restore evidence and DBRE/Security approval.

## Graph failure
Stop downstream applies, identify missing output or cycle, repair upstream contracts and re-plan.

## Backend collision
Freeze all writers, capture state lineage/serial and CI audit, reconcile authoritative state before any migration.

## Partial graph apply
Inventory successful units and actual resources, isolate failed unit, resume only after approved plan.

## Database incident
Deny unapproved replacement; validate PITR and snapshots, control connection storms and coordinate DBRE.

## Secret incident
Revoke identities, rotate leaked secrets, audit generated files, backend and CI logs.

## Region DR
Restore encrypted state to isolated backend, validate resource IDs and RPO/RTO, authorize cutover.

## Post-change
Verify drift, SLO, database connectivity, backup success, cost and sign-off.

## Handoff after a collision or partial run

Freeze scheduled, retry and manual writers. Record the fully resolved backend location, bucket owner, workspace, object versions, lineage, serial and known resource IDs for every affected unit. Preserve restricted snapshots. Changing the key alone can make existing resources appear absent. Stop on an unexpected create.

Reconcile completed and failed units against actual inventory. Recheck the upstream outputs and health probes, discard stale downstream plans and obtain fresh approval. Resume only the necessary units. A state restore cannot recover lost database transactions.

## Valid network ID from the wrong environment

Stop downstream execution. Compare the resolved dependency path, upstream state location and network owner with the approved account, region and environment. Check whether an update was already applied. If only planned, discard affected plans, repair the mapping and review new plans for both units. If applied, involve DBRE and networking owners, verify reachability and data exposure, and reconcile actual attachments before approving recovery. Keep raw state and identifiers in restricted evidence storage.
