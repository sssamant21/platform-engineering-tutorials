# Chapter 068 — Azure Bicep Operations Runbooks

## R1 Preflight
Verify tenant, subscription, resource group, caller, module pins, Azure Policy, locks, quotas and approvals.

## R2 What-if
Inspect additions, modifications, deletes, unresolved expressions and secure parameters.

## R3 RBAC
Inspect identity, token, role assignment and scope. Avoid broad Owner grants.

## R4 Policy/lock
Identify denying policy or lock, review remediation and owner-approved exception.

## R5 Partial deployment
Inspect ARM deployment operations, preserve evidence, reconcile resource graph.

## R6 DBRE stateful change
Validate PITR, backups, replicas, SLO and restore evidence before Azure SQL/PostgreSQL changes.

## R7 Secret incident
Revoke/rotate, restrict CI logs, audit Key Vault and federated identity.

## R8 Drift
Compare deployed resources to Bicep/Git, reconcile through reviewed what-if.

## R9 FinOps
Review storage, disks, SKUs, retention, tags and orphaned assets.

## R10 Post-change
Verify Azure Monitor, Activity Log, backups, security and handover.

## Evidence for a storage change

1. Bind the request to the caller, tenant, subscription, resource group, deployment name, revision, module, compiler and parameter digests. Review resource IDs in the preview.
2. For public network or Shared Key changes, identify all readers and writers. Verify private DNS resolution and an authorized data-plane read from an intended network before cutover. A successful ARM operation alone is insufficient.
3. On failure, pause promotion and inspect both deployment records. Preserve correlation IDs, failed provider operations and actual resource state. Reconcile a fresh preview with the approved baseline.
4. Separate configuration repair from data recovery. Confirm the relevant recovery mechanism covers the lost object, container or account. Restore to an isolated target when appropriate, verify data and application health and obtain owner approval before cutover.
