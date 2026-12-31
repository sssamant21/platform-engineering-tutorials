variable "environment" {
  nullable = false
  type     = string
}
variable "cluster_name" {
  nullable = false
  type     = string
}
variable "namespace" {
  nullable = false
  type     = string
}
variable "owner" {
  nullable = false
  type     = string
  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9_-]{0,61}[a-z0-9])?$", var.owner))
    error_message = "Use a valid ASCII owner label."
  }
}
variable "change_ticket" {
  nullable = false
  type     = string
}
variable "immutable_image" {
  nullable = false
  type     = bool
}
variable "readiness_probe" {
  nullable = false
  type     = bool
}
variable "liveness_probe" {
  nullable = false
  type     = bool
}
variable "startup_probe" {
  nullable = false
  type     = bool
}
variable "resource_requests" {
  nullable = false
  type     = bool
}
variable "pdb_reviewed" {
  nullable = false
  type     = bool
}
variable "hpa_pool_capacity_reviewed" {
  nullable = false
  type     = bool
}
variable "graceful_shutdown" {
  nullable = false
  type     = bool
}
variable "stateful_operator_reviewed" {
  nullable = false
  type     = bool
}
variable "pvc_reclaim_reviewed" {
  nullable = false
  type     = bool
}
variable "csi_topology_reviewed" {
  nullable = false
  type     = bool
}
variable "snapshot_policy_reviewed" {
  nullable = false
  type     = bool
}
variable "backup_tested" {
  nullable = false
  type     = bool
}
variable "restore_tested" {
  nullable = false
  type     = bool
}
variable "rpo_rto_measured" {
  nullable = false
  type     = bool
}
variable "provider_pinned" {
  nullable = false
  type     = bool
}
variable "chart_version_pinned" {
  nullable = false
  type     = bool
}
variable "image_digest_pinned" {
  nullable = false
  type     = bool
}
variable "crd_staged" {
  nullable = false
  type     = bool
}
variable "chart_rbac_reviewed" {
  nullable = false
  type     = bool
}
variable "gitops_ownership_defined" {
  nullable = false
  type     = bool
}
variable "secrets_excluded_from_state" {
  nullable = false
  type     = bool
}
variable "unapproved_uninstall" {
  nullable = false
  type     = bool
}
variable "audit_logs_enabled" {
  nullable = false
  type     = bool
}
variable "monitoring_enabled" {
  nullable = false
  type     = bool
}
variable "rollback_tested" {
  nullable = false
  type     = bool
}
variable "dr_runbook_tested" {
  nullable = false
  type     = bool
}
variable "security_approved" {
  nullable = false
  type     = bool
}
variable "dbre_approved" {
  nullable = false
  type     = bool
}
variable "change_approved" {
  nullable = false
  type     = bool
}
variable "unapproved_destroy" {
  nullable = false
  type     = bool
}
