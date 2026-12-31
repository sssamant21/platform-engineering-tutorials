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
variable "namespace_owner_verified" {
  nullable = false
  type     = bool
}
variable "quota_enabled" {
  nullable = false
  type     = bool
}
variable "limitrange_enabled" {
  nullable = false
  type     = bool
}
variable "psa_restricted" {
  nullable = false
  type     = bool
}
variable "namespace_deletion_protected" {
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
variable "rbac_scoped_rolebindings" {
  nullable = false
  type     = bool
}
variable "effective_permissions_tested" {
  nullable = false
  type     = bool
}
variable "token_automount_disabled" {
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
variable "default_deny_ingress" {
  nullable = false
  type     = bool
}
variable "default_deny_egress" {
  nullable = false
  type     = bool
}
variable "dns_egress_explicit" {
  nullable = false
  type     = bool
}
variable "database_egress_scoped" {
  nullable = false
  type     = bool
}
variable "cni_enforcement_tested" {
  nullable = false
  type     = bool
}
variable "broad_egress" {
  nullable = false
  type     = bool
}
variable "audit_logs_enabled" {
  nullable = false
  type     = bool
}
variable "monitoring_enabled" {
  nullable = false
  type     = bool
}
variable "tenant_cost_labels" {
  nullable = false
  type     = bool
}
variable "backup_reviewed" {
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
