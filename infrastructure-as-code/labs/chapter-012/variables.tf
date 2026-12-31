variable "environment" {
  type     = string
  default  = "staging"
  nullable = false

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }
}

variable "services" {
  type = map(object({
    owner = string
    tier  = string
  }))
  nullable = false
  default = {
    api    = { owner = "platform-sre", tier = "frontend" }
    worker = { owner = "data-sre", tier = "backend" }
  }
  validation {
    condition = length(var.services) > 0 && alltrue([
      for k, v in var.services : try(
        length(k) > 0 && k == trimspace(k) &&
        length(trimspace(v.owner)) > 0 && length(trimspace(v.tier)) > 0,
        false
      )
    ])
    error_message = "Provide at least one service with a nonblank key without surrounding spaces, a nonblank owner and a nonblank tier."
  }
}
