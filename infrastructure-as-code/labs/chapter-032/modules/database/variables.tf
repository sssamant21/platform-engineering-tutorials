variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "network" {
  type = object({
    schema_version = number
    id             = string
    environment    = string
    cidr           = string
    owner          = string
  })
  nullable = false
  validation {
    condition = try(
      length(trimspace(var.network.id)) > 0 &&
      contains(["dev", "staging", "prod"], var.network.environment) &&
      length(trimspace(var.network.owner)) > 0 &&
      can(cidrhost(var.network.cidr, 0)),
      false
    )
    error_message = "Invalid network contract. Check required fields and environment controls."
  }
}
variable "replicas" {
  type     = number
  nullable = false
  validation {
    condition     = var.replicas >= 1 && floor(var.replicas) == var.replicas
    error_message = "replicas must be positive integer"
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
variable "settings" {
  type = object({
    maintenance_window = optional(string, "sun-03:00")
    monitoring_enabled = optional(bool, true)
  })
  default  = {}
  nullable = false
}
