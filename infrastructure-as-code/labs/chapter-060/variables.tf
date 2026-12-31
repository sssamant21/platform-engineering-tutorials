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

variable "terraform_baseline_recorded" {
  nullable = false
  type     = bool
}

variable "provider_versions_pinned" {
  nullable = false
  type     = bool
}

variable "module_revisions_pinned" {
  nullable = false
  type     = bool
}

variable "schema_compatibility_reviewed" {
  nullable = false
  type     = bool
}

variable "migration_rehearsed" {
  nullable = false
  type     = bool
}

variable "rollback_documented" {
  nullable = false
  type     = bool
}

variable "backend_keys_unique" {
  nullable = false
  type     = bool
}

variable "backend_encrypted" {
  nullable = false
  type     = bool
}

variable "backend_lock_verified" {
  nullable = false
  type     = bool
}

variable "lineage_serial_recorded" {
  nullable = false
  type     = bool
}

variable "state_backup_verified" {
  nullable = false
  type     = bool
}

variable "isolated_restore_tested" {
  nullable = false
  type     = bool
}

variable "exclusive_writer" {
  nullable = false
  type     = bool
}

variable "concurrent_writers" {
  nullable = false
  type     = bool
}

variable "dag_acyclic" {
  nullable = false
  type     = bool
}

variable "dependency_outputs_reviewed" {
  nullable = false
  type     = bool
}

variable "prod_mock_outputs_disabled" {
  nullable = false
  type     = bool
}

variable "bounded_parallelism" {
  nullable = false
  type     = bool
}

variable "partial_failure_runbook" {
  nullable = false
  type     = bool
}

variable "gitops_single_writer" {
  nullable = false
  type     = bool
}

variable "competing_orchestrators" {
  nullable = false
  type     = bool
}

variable "oidc_short_lived" {
  nullable = false
  type     = bool
}

variable "native_plan_adapter_reviewed" {
  nullable = false
  type     = bool
}

variable "plan_policy_enabled" {
  nullable = false
  type     = bool
}

variable "immutable_artifacts" {
  nullable = false
  type     = bool
}

variable "environment_approvals" {
  nullable = false
  type     = bool
}

variable "untrusted_pr_prod_access" {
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

variable "pitr_verified" {
  nullable = false
  type     = bool
}

variable "rpo_rto_measured" {
  nullable = false
  type     = bool
}

variable "slo_monitored" {
  nullable = false
  type     = bool
}

variable "incident_game_day" {
  nullable = false
  type     = bool
}

variable "unapproved_destroy" {
  nullable = false
  type     = bool
}
