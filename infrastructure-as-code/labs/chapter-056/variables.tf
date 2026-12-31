variable "environment" {
  nullable = false
  type     = string
}
variable "root_name" {
  nullable = false
  type     = string
}
variable "backend_key" {
  nullable = false
  type     = string
}
variable "owner" {
  nullable = false
  type     = string
}
variable "change_ticket" {
  nullable = false
  type     = string
}
variable "tofu_version_pinned" {
  nullable = false
  type     = bool
}
variable "terraform_version_inventoried" {
  nullable = false
  type     = bool
}
variable "provider_versions_pinned" {
  nullable = false
  type     = bool
}
variable "module_sources_reviewed" {
  nullable = false
  type     = bool
}
variable "state_format_reviewed" {
  nullable = false
  type     = bool
}
variable "backend_compatibility_reviewed" {
  nullable = false
  type     = bool
}
variable "plan_parity_reviewed" {
  nullable = false
  type     = bool
}
variable "state_backup_verified" {
  nullable = false
  type     = bool
}
variable "restore_tested" {
  nullable = false
  type     = bool
}
variable "exclusive_writer" {
  nullable = false
  type     = bool
}
variable "lock_owner_verified" {
  nullable = false
  type     = bool
}
variable "lineage_serial_recorded" {
  nullable = false
  type     = bool
}
variable "backend_encrypted" {
  nullable = false
  type     = bool
}
variable "rollback_documented" {
  nullable = false
  type     = bool
}
variable "concurrent_writers" {
  nullable = false
  type     = bool
}
variable "oidc_short_lived" {
  nullable = false
  type     = bool
}
variable "ci_executor_pinned" {
  nullable = false
  type     = bool
}
variable "policy_gate_enabled" {
  nullable = false
  type     = bool
}
variable "drift_reviewed" {
  nullable = false
  type     = bool
}
variable "secret_state_prohibited" {
  nullable = false
  type     = bool
}
variable "environment_isolated" {
  nullable = false
  type     = bool
}
variable "destructive_actions_blocked" {
  nullable = false
  type     = bool
}
variable "dbre_approved" {
  nullable = false
  type     = bool
}
variable "security_approved" {
  nullable = false
  type     = bool
}
variable "change_approved" {
  nullable = false
  type     = bool
}
variable "slo_baseline_recorded" {
  nullable = false
  type     = bool
}
variable "incident_drill_completed" {
  nullable = false
  type     = bool
}
variable "monitoring_enabled" {
  nullable = false
  type     = bool
}
variable "unapproved_destroy" {
  nullable = false
  type     = bool
}
