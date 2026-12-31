variable "design" {
  type = object({
    tenant      = string
    environment = string
    kind        = string
    principal   = string
    namespace   = string
    key_alias   = string
    state_key   = string
  })
  nullable = false
  validation {
    condition     = try(contains(["orders", "billing"], var.design.tenant) && var.design.environment == "stage" && contains(["web", "postgres"], var.design.kind), false)
    error_message = "Unknown staging target."
  }
}
locals {
  d  = var.design
  ns = try("${local.d.tenant}-stage", null)
}
output "scope" {
  value = var.design
  precondition {
    condition     = try(local.d.principal == "${local.ns}-operator" && local.d.namespace == local.ns && local.d.key_alias == "${local.ns}-key" && local.d.state_key == "${local.d.tenant}/stage/${local.d.kind}/terraform.tfstate", false)
    error_message = "Tenant binding mismatch."
  }
}
