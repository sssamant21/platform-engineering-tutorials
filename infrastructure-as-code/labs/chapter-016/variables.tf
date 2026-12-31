variable "environment" {
  type     = string
  default  = "dev"
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "service" {
  type     = string
  default  = "patient-api"
  nullable = false
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]*$", var.service))
    error_message = "service must use lowercase letters, digits and hyphens"
  }
}
variable "owner" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner must not be blank"
  }
}
variable "replicas" {
  type     = number
  default  = 2
  nullable = false
  validation {
    condition     = var.replicas >= 1 && var.replicas <= 12 && floor(var.replicas) == var.replicas
    error_message = "replicas must be an integer from 1 to 12"
  }
}
variable "zones" {
  type     = list(string)
  default  = ["a", "b"]
  nullable = false
  validation {
    condition = try(
      length(var.zones) > 0 &&
      alltrue([for z in var.zones : trimspace(z) != ""]) &&
      length(distinct([for z in var.zones : lower(trimspace(z))])) == length(var.zones),
      false
    )
    error_message = "Supply nonblank, unique zones after trimming and lowercasing."
  }
}
variable "tags" {
  type     = map(string)
  nullable = false
  default = {
    cost_center = "demo"
    managed_by  = "terraform"
  }
}
variable "database_options" {
  type = object({
    engine = optional(string, "postgres")
  })
  default  = {}
  nullable = false
  validation {
    condition     = trimspace(var.database_options.engine) != ""
    error_message = "Supply a nonblank engine name."
  }
}
variable "change_ticket" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.change_ticket)) > 0
    error_message = "change_ticket is required"
  }
}
variable "db_replicas" {
  type     = number
  default  = 1
  nullable = false
  validation {
    condition     = var.db_replicas >= 0 && floor(var.db_replicas) == var.db_replicas
    error_message = "db_replicas must be a nonnegative integer"
  }
}
variable "db_encrypted" {
  type     = bool
  default  = true
  nullable = false
}
variable "db_backup_enabled" {
  type     = bool
  default  = true
  nullable = false
}
