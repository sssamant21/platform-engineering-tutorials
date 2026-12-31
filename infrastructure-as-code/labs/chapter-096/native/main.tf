variable "tags" {
  type = object({
    owner       = string
    environment = string
    cost_center = string
    application = string
    managed_by  = string
  })
  nullable = false
  validation {
    condition = alltrue([
      for v in values(var.tags) : try(length(trimspace(v)) > 0, false)
    ])
    error_message = "Each required tag must have a nonblank value."
  }
  validation {
    condition     = try(contains(["data", "platform"], lower(trimspace(var.tags.cost_center))), false)
    error_message = "Select a registered cost center."
  }
}

variable "optional_tags" {
  type    = map(string)
  default = {}
}

locals {
  required = { for k, v in var.tags : k => try(lower(trimspace(v)), "") }
}

output "effective_tags" {
  value = merge(var.optional_tags, local.required)
}
