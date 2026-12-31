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

variable "budget_cents" {
  type     = number
  nullable = false
  validation {
    condition     = var.budget_cents > 0 && floor(var.budget_cents) == var.budget_cents
    error_message = "Budget must be positive whole cents."
  }
}

variable "thresholds" {
  type     = list(number)
  nullable = false
  validation {
    condition     = var.thresholds == tolist([50, 80, 100])
    error_message = "Use the approved threshold sequence."
  }
}

output "proposal" {
  value = { tags = var.cost_tags, thresholds = var.thresholds, budget_cents = var.budget_cents }
}
