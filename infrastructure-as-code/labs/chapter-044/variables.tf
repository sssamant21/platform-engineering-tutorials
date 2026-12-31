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
variable "node_vm_size" {
  nullable = false
  type     = string
}
variable "node_count" {
  nullable = false
  type     = number
  validation {
    condition     = var.node_count >= 1 && var.node_count <= 20 && floor(var.node_count) == var.node_count
    error_message = "node_count must be an integer between 1 and 20"
  }
}
variable "availability_zones" {
  nullable = false
  type     = list(string)
}
variable "aks_private_cluster" {
  nullable = false
  type     = bool
}
variable "workload_identity_enabled" {
  nullable = false
  type     = bool
}
variable "oidc_issuer_enabled" {
  nullable = false
  type     = bool
}
variable "acr_private" {
  nullable = false
  type     = bool
}
variable "image_digest_pinned" {
  nullable = false
  type     = bool
}
variable "pdb_enabled" {
  nullable = false
  type     = bool
}
variable "autoscaling_enabled" {
  nullable = false
  type     = bool
}
variable "private_database_access" {
  nullable = false
  type     = bool
}
variable "diagnostics_enabled" {
  nullable = false
  type     = bool
}
variable "upgrade_reviewed" {
  nullable = false
  type     = bool
}
