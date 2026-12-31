variable "design" {
  type = object({
    environment     = string
    source          = string
    target          = string
    source_writable = bool
    target_writable = bool
    route           = string
    max_lag         = number
    auto_promote    = bool
  })
  nullable = false
  validation {
    condition     = var.design.environment == "staging" && var.design.source == "east" && var.design.target == "west"
    error_message = "Invalid scope."
  }
  validation {
    condition     = var.design.auto_promote == false && var.design.max_lag == 15
    error_message = "Unsafe policy."
  }
}

output "intent" {
  value = var.design.route
  precondition {
    condition = try(
      (var.design.source_writable && !var.design.target_writable && var.design.route == "east") ||
      (!var.design.source_writable && var.design.target_writable && var.design.route == "west") ||
    (!var.design.source_writable && !var.design.target_writable && var.design.route == "none"), false)
    error_message = "Conflicting writer intent."
  }
}
