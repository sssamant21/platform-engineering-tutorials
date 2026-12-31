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
    error_message = "owner cannot be blank"
  }
}
variable "zones" {
  type     = list(string)
  nullable = false
  validation {
    condition     = try(length(var.zones) > 0 && length(var.zones) <= 3 && length(distinct(var.zones)) == length(var.zones) && alltrue([for z in var.zones : contains(["a", "b", "c"], z)]), false)
    error_message = "zones must be unique values from a, b, c (1–3 zones)"
  }
}
variable "services" {
  type = map(object({
    replicas = number
    enabled  = bool
    tier     = string
  }))
  nullable = false
  validation {
    condition = try(
      length(var.services) <= 10 && anytrue([for v in var.services : v.enabled]) &&
      alltrue([for k, v in var.services :
        can(regex("^[a-z][a-z0-9-]*$", k)) && v.enabled != null &&
        v.replicas >= 1 && v.replicas <= 12 && floor(v.replicas) == v.replicas &&
        trimspace(v.tier) != ""
      ]), false
    )
    error_message = "Supply up to ten lowercase service keys, boolean flags, nonblank tiers, integer replicas 1–12 and at least one enabled service."
  }
}

variable "tags" {
  validation {
    condition     = alltrue([for value in var.tags : value != null])
    error_message = "Supply non-null tag values."
  }
  type     = map(string)
  default  = { managed_by = "terraform" }
  nullable = false
}
