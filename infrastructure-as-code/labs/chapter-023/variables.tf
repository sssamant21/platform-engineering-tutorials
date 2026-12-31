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
    error_message = "owner is required"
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
variable "database_backup_enabled" {
  type     = bool
  nullable = false
}
variable "database_encrypted" {
  type     = bool
  nullable = false
}
