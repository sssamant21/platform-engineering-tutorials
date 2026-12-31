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
}

variable "target_nodes" {
  type     = number
  nullable = false
  validation {
    condition     = floor(var.target_nodes) == var.target_nodes && var.target_nodes >= 2 && var.target_nodes <= 10
    error_message = "Invalid fleet size."
  }
}

locals {
  # Ten identical nodes at 60% peak memory. One target node is unavailable.
  peak_units = 10 * 60
}

output "proposal" {
  value = { tags = var.cost_tags, target_nodes = var.target_nodes }
  precondition {
    condition     = local.peak_units <= (var.target_nodes - 1) * 80
    error_message = "Insufficient failover headroom."
  }
}
