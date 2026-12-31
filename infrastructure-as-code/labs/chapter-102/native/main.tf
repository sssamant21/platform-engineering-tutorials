variable "design" {
  type = object({
    interval        = number
    copy_delay      = number
    retention_days  = number
    locked          = bool
    independent_key = bool
    source_account  = string
    target_account  = string
    source_region   = string
    target_region   = string
  })
  nullable = false
  validation {
    condition = try(alltrue([
      for n in [var.design.interval, var.design.copy_delay, var.design.retention_days] :
      n > 0 && floor(n) == n
    ]) && var.design.copy_delay <= 10, false)
    error_message = "Invalid backup timing."
  }
  validation {
    condition     = try(var.design.source_account == "app-102" && var.design.target_account == "vault-102" && var.design.source_region == "us-east-1" && var.design.target_region == "us-west-2" && var.design.independent_key == true, false)
    error_message = "Invalid recovery domain."
  }
  validation {
    condition     = try(var.design.locked == true && var.design.retention_days >= 30, false)
    error_message = "Invalid lock policy."
  }
}

output "estimate" {
  value = try(var.design.interval + var.design.copy_delay, null)
  precondition {
    condition     = try(var.design.interval + var.design.copy_delay <= 30, false)
    error_message = "Exceeds recovery budget."
  }
}
