variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "release" {
  type     = string
  nullable = false
  validation {
    condition     = can(regex("^v[0-9]+$", var.release))
    error_message = "release must look like v1 or v2"
  }
}
variable "replicas" {
  type     = number
  nullable = false
  validation {
    condition     = var.replicas >= 1 && floor(var.replicas) == var.replicas
    error_message = "replicas must be a positive integer"
  }
}
variable "backup_enabled" {
  type     = bool
  nullable = false
}
variable "encryption_enabled" {
  type     = bool
  nullable = false
}
variable "deletion_protection" {
  type     = bool
  nullable = false
}
variable "owner" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner required"
  }
}
variable "change_ticket" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.change_ticket)) > 0
    error_message = "change ticket required"
  }
}
