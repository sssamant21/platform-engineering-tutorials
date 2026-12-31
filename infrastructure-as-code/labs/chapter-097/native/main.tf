variable "cost_tags" {
  type = object({
    owner       = string
    cost_center = string
    application = string
    environment = string
    managed_by  = string
  })
  nullable = false
  validation {
    condition     = alltrue([for v in values(var.cost_tags) : try(length(trimspace(v)) > 0, false)])
    error_message = "Required metadata cannot be blank."
  }
  validation {
    condition     = try(contains(["payments", "analytics"], var.cost_tags.cost_center), false)
    error_message = "Direct workload requires a registered team."
  }
}

variable "shared_weights" {
  type     = map(number)
  nullable = false
  validation {
    condition = keys(var.shared_weights) == tolist(["analytics", "payments"]) && alltrue([
      for v in values(var.shared_weights) : try(v > 0 && floor(v) == v, false)
    ])
    error_message = "Require both teams and positive integer weights."
  }
}

output "allocation" {
  value = { tags = var.cost_tags, weights = var.shared_weights }
}
