variable "design" {
  type = object({
    primary         = string
    recovery        = string
    interval        = number
    copy_delay      = number
    bootstrap       = number
    platform        = number
    data            = number
    validation      = number
    independent_key = bool
  })
  nullable = false
  validation {
    condition = try(alltrue([
      for n in [var.design.interval, var.design.copy_delay, var.design.bootstrap, var.design.platform, var.design.data, var.design.validation] :
      n >= 0 && floor(n) == n
    ]) && var.design.interval > 0 && var.design.validation > 0, false)
    error_message = "Invalid minutes."
  }
  validation {
    condition     = try(var.design.primary == "site-a" && var.design.recovery == "site-b" && var.design.independent_key == true, false)
    error_message = "Invalid recovery domain."
  }
}

locals {
  gap     = try(var.design.interval + var.design.copy_delay, null)
  elapsed = try(var.design.bootstrap + max(var.design.platform, var.design.data) + var.design.validation, null)
}

output "estimate" {
  value = { gap = local.gap, elapsed = local.elapsed }
  precondition {
    condition     = try(local.gap <= 15 && local.elapsed <= 60, false)
    error_message = "Exceeds recovery budget."
  }
}
