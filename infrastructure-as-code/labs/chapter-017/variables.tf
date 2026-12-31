variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Use dev, staging or prod."
  }
}

variable "service" {
  type     = string
  nullable = false
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]*$", var.service))
    error_message = "Start with a lowercase letter and use lowercase letters, digits and hyphens."
  }
}

variable "owner" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "Supply an owner."
  }
}

variable "services" {
  type     = map(object({ replicas = number, enabled = bool, tier = string }))
  nullable = false
  validation {
    condition = try(
      anytrue([for v in var.services : v.enabled]) &&
      alltrue([for k, v in var.services :
        can(regex("^[a-z][a-z0-9-]*$", k)) && v.enabled != null &&
        trimspace(v.tier) != "" && v.replicas >= 1 &&
        v.replicas <= 12 && floor(v.replicas) == v.replicas
      ]), false
    )
    error_message = "Use lowercase keys, boolean flags, nonblank tiers, integer replicas 1–12 and at least one enabled service."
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

variable "tags" {
  validation {
    condition     = alltrue([for value in var.tags : value != null])
    error_message = "Supply non-null tag values."
  }
  type     = map(string)
  nullable = false
  default  = { managed_by = "terraform" }
}
