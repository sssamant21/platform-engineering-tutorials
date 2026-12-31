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
variable "network" {
  type = object({
    schema_version = number
    environment    = string
    primary        = string
    secondary      = string
  })
  nullable = false
}
variable "backup_enabled" {
  type     = bool
  nullable = false
}
variable "encrypted" {
  type     = bool
  nullable = false
}
