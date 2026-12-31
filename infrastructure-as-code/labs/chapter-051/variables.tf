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
    condition     = can(regex("^[a-z0-9_-]{1,63}$", var.owner))
    error_message = "Use a valid ASCII owner label."
  }
}
variable "change_ticket" {
  nullable = false
  type     = string
}
variable "context_verified" {
  nullable = false
  type     = bool
}
variable "api_healthy" {
  nullable = false
  type     = bool
}
variable "provider_pinned" {
  nullable = false
  type     = bool
}
variable "state_isolated" {
  nullable = false
  type     = bool
}
variable "short_lived_identity" {
  nullable = false
  type     = bool
}
variable "namespace_isolated" {
  nullable = false
  type     = bool
}
variable "rbac_least_privilege" {
  nullable = false
  type     = bool
}
variable "network_default_deny" {
  nullable = false
  type     = bool
}
variable "dns_egress_reviewed" {
  nullable = false
  type     = bool
}
variable "quota_enabled" {
  nullable = false
  type     = bool
}
variable "pod_security_enforced" {
  nullable = false
  type     = bool
}
variable "wildcard_cluster_admin" {
  nullable = false
  type     = bool
}
variable "default_service_account_used" {
  nullable = false
  type     = bool
}
variable "image_digest_pinned" {
  nullable = false
  type     = bool
}
variable "readiness_probe" {
  nullable = false
  type     = bool
}
variable "pdb_reviewed" {
  nullable = false
  type     = bool
}
variable "resource_requests" {
  nullable = false
  type     = bool
}
variable "db_connection_pool_reviewed" {
  nullable = false
  type     = bool
}
variable "stateful_backup_tested" {
  nullable = false
  type     = bool
}
variable "secret_payload_in_state" {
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
