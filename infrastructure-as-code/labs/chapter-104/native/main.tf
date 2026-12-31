variable "design" {
  type = object({
    environment      = string
    cluster          = string
    namespace        = string
    targets          = list(string)
    fault            = string
    duration_seconds = number
    stop_switch      = bool
    auto_start       = bool
  })
  nullable = false
  validation {
    condition     = var.design.environment == "staging" && var.design.cluster == "isolated-104" && var.design.namespace == "orders-dr"
    error_message = "Invalid scope."
  }
  validation {
    condition     = var.design.targets == tolist(["orders-0"]) && var.design.fault == "dependency-delay"
    error_message = "Unexpected targets or fault."
  }
  validation {
    condition     = try(var.design.duration_seconds > 0 && floor(var.design.duration_seconds) == var.design.duration_seconds && var.design.duration_seconds <= 30 && var.design.stop_switch == true && var.design.auto_start == false, false)
    error_message = "Unsafe drill."
  }
}
output "intent" {
  value = var.design
}
