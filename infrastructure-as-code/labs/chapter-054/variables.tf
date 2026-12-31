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
variable "provider_pinned" {
  nullable = false
  type     = bool
}
variable "chart_version_pinned" {
  nullable = false
  type     = bool
}
variable "repository_verified" {
  nullable = false
  type     = bool
}
variable "image_digest_pinned" {
  nullable = false
  type     = bool
}
variable "chart_render_reviewed" {
  nullable = false
  type     = bool
}
variable "chart_rbac_reviewed" {
  nullable = false
  type     = bool
}
variable "chart_hooks_reviewed" {
  nullable = false
  type     = bool
}
variable "crd_staged" {
  nullable = false
  type     = bool
}
variable "rollout_health_checked" {
  nullable = false
  type     = bool
}
variable "rollback_tested" {
  nullable = false
  type     = bool
}
variable "pdb_reviewed" {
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
variable "unapproved_crd_delete" {
  nullable = false
  type     = bool
}
variable "owner_registry" {
  nullable = false
  type     = bool
}
variable "single_reconciler" {
  nullable = false
  type     = bool
}
variable "drift_reviewed" {
  nullable = false
  type     = bool
}
variable "handoff_documented" {
  nullable = false
  type     = bool
}
variable "policy_gate_enabled" {
  nullable = false
  type     = bool
}
variable "competing_reconciler" {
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
variable "backup_tested" {
  nullable = false
  type     = bool
}
variable "rpo_rto_measured" {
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
