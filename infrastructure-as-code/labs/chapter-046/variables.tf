variable "environment" {
  nullable = false
  type     = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "project_id" {
  nullable = false
  type     = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "valid GCP project ID required"
  }
}
variable "project_number" {
  nullable = false
  type     = string
  validation {
    condition     = can(regex("^[0-9]{6,15}$", var.project_number))
    error_message = "valid numeric GCP project number required"
  }
}
variable "region" {
  nullable = false
  type     = string
  validation {
    condition     = contains(["us-central1", "us-east1", "us-east4", "us-west1"], var.region)
    error_message = "approved region required"
  }
}
variable "owner" {
  nullable = false
  type     = string
  validation {
    condition     = can(regex("^[a-z0-9_-]{1,63}$", var.owner))
    error_message = "Use a nonempty lowercase ASCII owner label up to 63 characters."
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
variable "billing_reviewed" {
  nullable = false
  type     = bool
}
variable "org_policy_reviewed" {
  nullable = false
  type     = bool
}
variable "service_apis_reviewed" {
  nullable = false
  type     = bool
}
variable "quota_reviewed" {
  nullable = false
  type     = bool
}
variable "wif_enabled" {
  nullable = false
  type     = bool
}
variable "static_service_account_key_used" {
  nullable = false
  type     = bool
}
variable "least_privilege_reviewed" {
  nullable = false
  type     = bool
}
variable "gcs_state_private" {
  nullable = false
  type     = bool
}
variable "gcs_state_versioning" {
  nullable = false
  type     = bool
}
variable "gcs_state_encrypted" {
  nullable = false
  type     = bool
}
variable "gcs_state_locking" {
  nullable = false
  type     = bool
}
variable "audit_logs_enabled" {
  nullable = false
  type     = bool
}
variable "budget_alerts_enabled" {
  nullable = false
  type     = bool
}
variable "security_approved" {
  nullable = false
  type     = bool
}
