variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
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
variable "subnet_ids" {
  type     = map(string)
  nullable = false
  validation {
    condition = try(
      length(var.subnet_ids) == 2 && contains(keys(var.subnet_ids), "primary") &&
      contains(keys(var.subnet_ids), "secondary") &&
      length(distinct(values(var.subnet_ids))) == 2 &&
      alltrue([for id in values(var.subnet_ids) : trimspace(id) != ""]), false
    )
    error_message = "Supply exactly two distinct nonblank subnet IDs under primary and secondary."
  }
}
variable "replicas" {
  type     = number
  nullable = false
  validation {
    condition     = var.replicas >= 1 && var.replicas <= 12 && floor(var.replicas) == var.replicas
    error_message = "replicas must be an integer from 1 through 12"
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
variable "release" {
  type     = string
  nullable = false
  validation {
    condition     = can(regex("^v[0-9]+$", var.release))
    error_message = "release must be v1, v2, etc"
  }
}
