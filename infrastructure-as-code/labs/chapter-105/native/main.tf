variable "design" {
  type = object({
    environment         = string
    source              = string
    target              = string
    copy_interval       = number
    copy_delay          = number
    detect_and_fence    = number
    bootstrap           = number
    restore             = number
    validate            = number
    isolated            = bool
    independent_key     = bool
    automatic_promotion = bool
  })
  nullable = false
  validation {
    condition     = var.design.environment == "staging" && var.design.source == "east" && var.design.target == "west"
    error_message = "Invalid recovery scope."
  }
  validation {
    condition     = var.design.isolated == true && var.design.independent_key == true && var.design.automatic_promotion == false
    error_message = "Unsafe recovery policy."
  }
  validation {
    condition     = try(alltrue([for n in [var.design.copy_interval, var.design.copy_delay, var.design.detect_and_fence, var.design.bootstrap, var.design.restore, var.design.validate] : n > 0 && floor(n) == n]), false)
    error_message = "Invalid timing."
  }
}
locals {
  gap     = try(var.design.copy_interval + var.design.copy_delay, null)
  elapsed = try(var.design.detect_and_fence + var.design.bootstrap + var.design.restore + var.design.validate, null)
}
output "estimate" {
  value = { gap = local.gap, elapsed = local.elapsed }
  precondition {
    condition     = try(local.gap <= 15 && local.elapsed <= 60, false)
    error_message = "Exceeds recovery budget."
  }
}
