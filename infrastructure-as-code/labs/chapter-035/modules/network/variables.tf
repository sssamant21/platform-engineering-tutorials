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
    error_message = "valid CIDR required"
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
variable "labels" {
  type = object({
    team        = optional(string, "platform")
    cost_center = optional(string, "sandbox")
  })
  default  = {}
  nullable = false
}
