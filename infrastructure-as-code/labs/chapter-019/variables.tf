variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "service" {
  type     = string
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
    error_message = "owner cannot be blank"
  }
}
variable "change_ticket" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.change_ticket)) > 0
    error_message = "change_ticket cannot be blank"
  }
}
variable "replicas" {
  type     = number
  nullable = false
  validation {
    condition     = var.replicas >= 1 && var.replicas <= 12 && floor(var.replicas) == var.replicas
    error_message = "replicas must be an integer between 1 and 12"
  }
}
variable "display_name" {
  type    = string
  default = null
}
variable "backup_enabled" {
  type     = bool
  nullable = false
}
variable "encryption_enabled" {
  type     = bool
  nullable = false
}
variable "deletion_protection" {
  type     = bool
  nullable = false
}
variable "database" {
  type = object({
    engine         = optional(string, "postgres")
    backup_enabled = optional(bool)
    replicas       = optional(number)
  })
  default  = {}
  nullable = false
  validation {
    condition = trimspace(var.database.engine) != "" && (var.database.replicas == null ? true : (
      var.database.replicas >= 1 && var.database.replicas <= 12 &&
      floor(var.database.replicas) == var.database.replicas
    ))
    error_message = "Use a nonblank database engine and an integer replica count from 1 to 12 when supplied."
  }
}

variable "network_cidr" {
  type     = string
  nullable = false
  validation {
    condition = try(
      can(regex("^(10[.]|172[.](1[6-9]|2[0-9]|3[01])[.]|192[.]168[.])", var.network_cidr)) &&
      tonumber(split("/", var.network_cidr)[1]) >= (startswith(var.network_cidr, "10.") ? 8 : startswith(var.network_cidr, "172.") ? 12 : 16) &&
      format("%s/%d", cidrhost(var.network_cidr, 0), tonumber(split("/", var.network_cidr)[1])) == var.network_cidr,
      false
    )
    error_message = "Use a canonical IPv4 network wholly within an RFC 1918 block."
  }
}
