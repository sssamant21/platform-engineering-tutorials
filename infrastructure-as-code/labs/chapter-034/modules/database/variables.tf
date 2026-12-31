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
}
variable "replicas" {
  type     = number
  nullable = false
  validation {
    condition     = var.replicas >= 1 && floor(var.replicas) == var.replicas
    error_message = "positive integer replicas required"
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
