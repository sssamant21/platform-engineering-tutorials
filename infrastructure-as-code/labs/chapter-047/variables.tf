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
variable "vpc_custom_mode" {
  nullable = false
  type     = bool
}
variable "subnet_cidr" {
  nullable = false
  type     = string
}
variable "pod_cidr" {
  nullable = false
  type     = string
}
variable "services_cidr" {
  nullable = false
  type     = string
}
variable "private_google_access" {
  nullable = false
  type     = bool
}
variable "firewall_restricted" {
  nullable = false
  type     = bool
}
variable "firewall_logging" {
  nullable = false
  type     = bool
}
variable "ssh_public_ingress" {
  nullable = false
  type     = bool
}
variable "database_public_ingress" {
  nullable = false
  type     = bool
}
variable "cloud_nat_enabled" {
  nullable = false
  type     = bool
}
variable "private_service_connect_reviewed" {
  nullable = false
  type     = bool
}
variable "cloud_dns_reviewed" {
  nullable = false
  type     = bool
}
variable "hybrid_routes_reviewed" {
  nullable = false
  type     = bool
}
variable "vpc_flow_logs_enabled" {
  nullable = false
  type     = bool
}
variable "monitoring_enabled" {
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
