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
variable "cluster_context_verified" {
  nullable = false
  type     = bool
}
variable "state_isolated" {
  nullable = false
  type     = bool
}
variable "cni_enforced" {
  nullable = false
  type     = bool
}
variable "csi_ready" {
  nullable = false
  type     = bool
}
variable "observability_ready" {
  nullable = false
  type     = bool
}
variable "capacity_reviewed" {
  nullable = false
  type     = bool
}
variable "dedicated_service_accounts" {
  nullable = false
  type     = bool
}
variable "rbac_least_privilege" {
  nullable = false
  type     = bool
}
variable "psa_restricted" {
  nullable = false
  type     = bool
}
variable "default_deny_network" {
  nullable = false
  type     = bool
}
variable "dns_db_egress_scoped" {
  nullable = false
  type     = bool
}
variable "quotas_enforced" {
  nullable = false
  type     = bool
}
variable "secrets_excluded_from_state" {
  nullable = false
  type     = bool
}
variable "wildcard_cluster_admin" {
  nullable = false
  type     = bool
}
variable "provider_chart_pinned" {
  nullable = false
  type     = bool
}
variable "chart_provenance_reviewed" {
  nullable = false
  type     = bool
}
variable "crd_staged" {
  nullable = false
  type     = bool
}
variable "single_gitops_owner" {
  nullable = false
  type     = bool
}
variable "rollout_tested" {
  nullable = false
  type     = bool
}
variable "pdb_reviewed" {
  nullable = false
  type     = bool
}
variable "rollback_tested" {
  nullable = false
  type     = bool
}
variable "competing_reconciler" {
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
variable "game_day_completed" {
  nullable = false
  type     = bool
}
variable "audit_logs_enabled" {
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
variable "unapproved_pvc_delete" {
  nullable = false
  type     = bool
}
