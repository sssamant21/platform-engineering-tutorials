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
variable "backend_isolated" {
  nullable = false
  type     = bool
}

variable "backend_encrypted" {
  nullable = false
  type     = bool
}

variable "locking_verified" {
  nullable = false
  type     = bool
}

variable "lineage_recorded" {
  nullable = false
  type     = bool
}

variable "serial_recorded" {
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

variable "concurrent_writers" {
  nullable = false
  type     = bool
}

variable "provider_source_pinned" {
  nullable = false
  type     = bool
}

variable "provider_version_pinned" {
  nullable = false
  type     = bool
}

variable "lockfile_reviewed" {
  nullable = false
  type     = bool
}

variable "schema_compatibility_reviewed" {
  nullable = false
  type     = bool
}

variable "registry_trusted" {
  nullable = false
  type     = bool
}

variable "auth_short_lived" {
  nullable = false
  type     = bool
}

variable "unexpected_replacement" {
  nullable = false
  type     = bool
}

variable "module_sources_pinned" {
  nullable = false
  type     = bool
}

variable "module_contract_tested" {
  nullable = false
  type     = bool
}

variable "input_output_reviewed" {
  nullable = false
  type     = bool
}

variable "address_migrations_reviewed" {
  nullable = false
  type     = bool
}

variable "transitive_deps_reviewed" {
  nullable = false
  type     = bool
}

variable "module_rollback_tested" {
  nullable = false
  type     = bool
}

variable "plan_policy_enabled" {
  nullable = false
  type     = bool
}

variable "native_plan_adapter_reviewed" {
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
