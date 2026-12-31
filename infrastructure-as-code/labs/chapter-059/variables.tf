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
variable "graph_acyclic" {
  nullable = false
  type     = bool
}

variable "output_contracts_reviewed" {
  nullable = false
  type     = bool
}

variable "upstream_state_verified" {
  nullable = false
  type     = bool
}

variable "mock_outputs_disabled_prod" {
  nullable = false
  type     = bool
}

variable "failure_domains_separated" {
  nullable = false
  type     = bool
}

variable "bounded_parallelism" {
  nullable = false
  type     = bool
}

variable "graph_reviewed" {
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

variable "toolchain_pinned" {
  nullable = false
  type     = bool
}

variable "module_revisions_pinned" {
  nullable = false
  type     = bool
}

variable "oidc_short_lived" {
  nullable = false
  type     = bool
}

variable "plan_artifact_reviewed" {
  nullable = false
  type     = bool
}

variable "native_plan_adapter_reviewed" {
  nullable = false
  type     = bool
}

variable "environment_approval_required" {
  nullable = false
  type     = bool
}

variable "untrusted_pr_prod_access" {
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
