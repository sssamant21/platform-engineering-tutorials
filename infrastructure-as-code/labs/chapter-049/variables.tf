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
    error_message = "Use a valid ASCII owner label."
  }
}
variable "change_ticket" {
  nullable = false
  type     = string
}
variable "mig_regional" {
  nullable = false
  type     = bool
}
variable "mig_autohealing" {
  nullable = false
  type     = bool
}
variable "mig_autoscaling" {
  nullable = false
  type     = bool
}
variable "vm_shielded" {
  nullable = false
  type     = bool
}
variable "vm_public_ip" {
  nullable = false
  type     = bool
}
variable "vm_os_login" {
  nullable = false
  type     = bool
}
variable "gke_private_nodes" {
  nullable = false
  type     = bool
}
variable "gke_private_endpoint_reviewed" {
  nullable = false
  type     = bool
}
variable "gke_workload_identity" {
  nullable = false
  type     = bool
}
variable "gke_network_policy" {
  nullable = false
  type     = bool
}
variable "gke_release_channel_reviewed" {
  nullable = false
  type     = bool
}
variable "gke_pdb_reviewed" {
  nullable = false
  type     = bool
}
variable "gke_autoscaling_reviewed" {
  nullable = false
  type     = bool
}
variable "static_service_account_keys" {
  nullable = false
  type     = bool
}
variable "app_ingress_tls" {
  nullable = false
  type     = bool
}
variable "app_health_checks" {
  nullable = false
  type     = bool
}
variable "app_image_digest_pinned" {
  nullable = false
  type     = bool
}
variable "app_secret_payload_in_state" {
  nullable = false
  type     = bool
}
variable "db_private_connectivity_reviewed" {
  nullable = false
  type     = bool
}
variable "db_connection_pooling_reviewed" {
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
variable "rollback_tested" {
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

variable "project_number" {
  type     = string
  nullable = false
}
