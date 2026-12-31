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
}
variable "owner" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner required"
  }
}
