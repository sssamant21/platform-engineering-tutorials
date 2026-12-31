variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "database" {
  type = object({
    schema_version     = number
    id                 = string
    environment        = string
    network_id         = string
    replicas           = number
    backup_enabled     = bool
    encryption_enabled = bool
  })
  nullable = false
  validation {
    condition = try(
      length(trimspace(var.database.id)) > 0 &&
      contains(["dev", "staging", "prod"], var.database.environment) &&
      length(trimspace(var.database.network_id)) > 0 &&
      var.database.replicas >= 1 &&
      floor(var.database.replicas) == var.database.replicas &&
      var.database.backup_enabled != null &&
      var.database.encryption_enabled != null &&
      (var.database.environment != "prod" || (var.database.replicas >= 3 && var.database.backup_enabled && var.database.encryption_enabled)),
      false
    )
    error_message = "Invalid database contract. Check required fields and environment controls."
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
