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
variable "terragrunt_version_pinned" {
  nullable = false
  type     = bool
}

variable "tofu_version_pinned" {
  nullable = false
  type     = bool
}

variable "include_paths_reviewed" {
  nullable = false
  type     = bool
}

variable "parent_local_scope_reviewed" {
  nullable = false
  type     = bool
}

variable "environment_inputs_explicit" {
  nullable = false
  type     = bool
}

variable "module_source_pinned" {
  nullable = false
  type     = bool
}

variable "effective_config_reviewed" {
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

variable "state_backup_verified" {
  nullable = false
  type     = bool
}

variable "restore_tested" {
  nullable = false
  type     = bool
}

variable "account_region_isolated" {
  nullable = false
  type     = bool
}

variable "concurrent_writers" {
  nullable = false
  type     = bool
}

variable "graph_acyclic" {
  nullable = false
  type     = bool
}

variable "dependency_outputs_reviewed" {
  nullable = false
  type     = bool
}

variable "mock_outputs_disabled_prod" {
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

variable "promotions_approved" {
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

variable "policy_gate_enabled" {
  nullable = false
  type     = bool
}

variable "drift_reviewed" {
  nullable = false
  type     = bool
}

variable "slo_monitored" {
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

variable "unapproved_destroy" {
  nullable = false
  type     = bool
}
