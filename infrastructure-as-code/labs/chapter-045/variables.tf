variable "environment" {
  nullable = false
  type     = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "subscription_id" {
  nullable = false
  type     = string
  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "valid Azure subscription UUID required"
  }
}
variable "location" {
  nullable = false
  type     = string
  validation {
    condition     = contains(["eastus", "eastus2", "centralus", "westus2"], var.location)
    error_message = "approved location required"
  }
}
variable "owner" {
  nullable = false
  type     = string
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner required"
  }
}
variable "change_ticket" {
  nullable = false
  type     = string
  validation {
    condition     = length(trimspace(var.change_ticket)) > 0
    error_message = "change ticket required"
  }
}
variable "postgresql_private" {
  nullable = false
  type     = bool
}
variable "postgresql_tls" {
  nullable = false
  type     = bool
}
variable "postgresql_ha" {
  nullable = false
  type     = bool
}
variable "sql_private" {
  nullable = false
  type     = bool
}
variable "storage_private" {
  nullable = false
  type     = bool
}
variable "storage_versioning" {
  nullable = false
  type     = bool
}
variable "encryption_enabled" {
  nullable = false
  type     = bool
}
variable "key_vault_purge_protection" {
  nullable = false
  type     = bool
}
variable "backup_enabled" {
  nullable = false
  type     = bool
}
variable "pitr_enabled" {
  nullable = false
  type     = bool
}
variable "restore_drill_tested" {
  nullable = false
  type     = bool
}
variable "rpo_minutes" {
  nullable = false
  type     = number
  validation {
    condition     = var.rpo_minutes >= 0 && var.rpo_minutes <= 60 && floor(var.rpo_minutes) == var.rpo_minutes
    error_message = "RPO must be between 0 and 60 minutes"
  }
}
variable "rto_minutes" {
  nullable = false
  type     = number
  validation {
    condition     = var.rto_minutes > 0 && var.rto_minutes <= 240 && floor(var.rto_minutes) == var.rto_minutes
    error_message = "RTO must be between 1 and 240 minutes"
  }
}
variable "diagnostics_enabled" {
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

variable "sql_tls" {
  type     = bool
  nullable = false
}
variable "postgresql_retention_days" {
  type     = number
  nullable = false
  validation {
    condition     = var.postgresql_retention_days >= 7 && var.postgresql_retention_days <= 35 && floor(var.postgresql_retention_days) == var.postgresql_retention_days
    error_message = "Select 7 to 35 whole days of PostgreSQL retention."
  }
}
