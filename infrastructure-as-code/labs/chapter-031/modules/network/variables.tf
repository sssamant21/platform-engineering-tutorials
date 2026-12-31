variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "cidr" {
  type     = string
  nullable = false
  validation {
    condition     = can(cidrhost(var.cidr, 0))
    error_message = "cidr must be valid"
  }
}
variable "owner" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner must not be empty"
  }
}
