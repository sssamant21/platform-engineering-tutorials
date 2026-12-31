variable "environment" {
  type     = string
  default  = "staging"
  nullable = false

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be dev, staging or prod."
  }
}

variable "service" {
  type     = string
  default  = "patient-api"
  nullable = false

  validation {
    condition     = can(regex("^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$", var.service))
    error_message = "Use 1 to 63 lowercase letters, digits or hyphens. Start with a letter and end with a letter or digit."
  }
}

variable "owner" {
  type     = string
  default  = "platform-sre"
  nullable = false

  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "Owner must not be empty."
  }
}

variable "replicas" {
  type     = number
  default  = 3
  nullable = false

  validation {
    condition     = var.replicas >= 0 && var.replicas <= 20 && floor(var.replicas) == var.replicas
    error_message = "Replicas must be an integer between 0 and 20."
  }
}

variable "zones" {
  type     = list(string)
  default  = ["A", "B"]
  nullable = false

  validation {
    condition = (
      length(var.zones) > 0 &&
      alltrue([for z in var.zones : try(trimspace(z), "") != ""]) &&
      length(distinct([for z in var.zones : try(lower(trimspace(z)), "")])) == length(var.zones)
    )
    error_message = "Supply at least one zone. Each must be nonblank, non-null and unique after trimming and lowercasing."
  }
}
