variable "design" {
  type = object({
    service     = string
    environment = string
    region      = string
    template    = string
    replicas    = number
  })
  nullable = false
  validation {
    condition     = try(contains(["dev", "stage"], var.design.environment) && floor(var.design.replicas) == var.design.replicas && var.design.replicas >= 2 && var.design.replicas <= 6, false)
    error_message = "Invalid environment or replicas."
  }
}
locals {
  d = var.design
  catalog = {
    orders-api = { team = "orders-team", cost_center = "CC-100", region = "us-east-1", template = "v1.2.3", db = true, budget = 5000 }
    search-ui  = { team = "discovery", cost_center = "CC-510", region = "us-west-2", template = "v1.4.0", db = false, budget = 2000 }
  }
  e       = try(local.catalog[local.d.service], null)
  monthly = try(local.e.db ? 1000 + 1000 * local.d.replicas : 400 * local.d.replicas, null)
}
output "proposal" {
  value = try({
    service       = local.d.service
    environment   = local.d.environment
    team          = local.e.team
    region        = local.e.region
    template      = local.e.template
    replicas      = local.d.replicas
    monthly_usd   = local.monthly
    cost_center   = local.e.cost_center
    state_key     = "${local.d.environment}/${local.e.team}/${local.d.service}/terraform.tfstate"
    dbre_required = local.e.db
  }, null)
  precondition {
    condition     = try(local.d.region == local.e.region && local.d.template == local.e.template && (!local.e.db || local.d.replicas >= 3) && local.monthly <= local.e.budget, false)
    error_message = "Catalog or budget violation."
  }
}
