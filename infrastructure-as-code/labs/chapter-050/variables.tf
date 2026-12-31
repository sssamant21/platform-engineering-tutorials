variable "environment" {
  nullable = false
  type     = string
}
variable "project_id" {
  nullable = false
  type     = string
}
variable "region" {
  nullable = false
  type     = string
}
variable "owner" {
  nullable = false
  type     = string
  validation {
    condition     = can(regex("^[a-z0-9_-]{1,63}$", var.owner))
    error_message = "Use a valid ASCII owner label."
  }
}
variable "change_ticket" {
  nullable = false
  type     = string
}
variable "db_ha" {
  nullable = false
  type     = bool
}
variable "db_pitr" {
  nullable = false
  type     = bool
}
variable "db_backup_enabled" {
  nullable = false
  type     = bool
}
variable "db_restore_tested" {
  nullable = false
  type     = bool
}
variable "db_private_connectivity" {
  nullable = false
  type     = bool
}
variable "db_public_ingress" {
  nullable = false
  type     = bool
}
variable "db_connection_pool_reviewed" {
  nullable = false
  type     = bool
}
variable "db_replication_reviewed" {
  nullable = false
  type     = bool
}
variable "storage_public_access_prevention" {
  nullable = false
  type     = bool
}
variable "storage_uniform_access" {
  nullable = false
  type     = bool
}
variable "storage_versioning" {
  nullable = false
  type     = bool
}
variable "storage_retention_reviewed" {
  nullable = false
  type     = bool
}
variable "storage_lifecycle_reviewed" {
  nullable = false
  type     = bool
}
variable "storage_encrypted" {
  nullable = false
  type     = bool
}
variable "storage_recovery_tested" {
  nullable = false
  type     = bool
}
variable "kms_enabled" {
  nullable = false
  type     = bool
}
variable "kms_recovery_tested" {
  nullable = false
  type     = bool
}
variable "kms_service_agent_reviewed" {
  nullable = false
  type     = bool
}
variable "workload_identity" {
  nullable = false
  type     = bool
}
variable "static_keys" {
  nullable = false
  type     = bool
}
variable "secret_payload_in_state" {
  nullable = false
  type     = bool
}
variable "private_dns_reviewed" {
  nullable = false
  type     = bool
}
variable "monitoring_enabled" {
  nullable = false
  type     = bool
}
variable "audit_logs_enabled" {
  nullable = false
  type     = bool
}
variable "dr_runbook_tested" {
  nullable = false
  type     = bool
}
variable "rpo_rto_measured" {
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

variable "project_number" {
  type     = string
  nullable = false
}

variable "loss_seconds" {
  type     = number
  nullable = false
  validation {
    condition     = var.loss_seconds == floor(var.loss_seconds) && var.loss_seconds >= 0 && var.loss_seconds <= 900
    error_message = "Provide whole seconds between 0 and 900."
  }
}

variable "outage_seconds" {
  type     = number
  nullable = false
  validation {
    condition     = var.outage_seconds == floor(var.outage_seconds) && var.outage_seconds >= 1 && var.outage_seconds <= 3600
    error_message = "Provide whole seconds between 1 and 3600."
  }
}
