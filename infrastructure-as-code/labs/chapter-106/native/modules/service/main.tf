variable "request" {
  type = object({
    team        = string
    service     = string
    environment = string
    region      = string
    tier        = string
    database    = bool
    version     = string
    monthly_usd = number
  })
  nullable = false
  validation {
    condition     = try(contains(["dev", "stage"], var.request.environment) && var.request.monthly_usd >= 0 && floor(var.request.monthly_usd) == var.request.monthly_usd, false)
    error_message = "Invalid environment or amount."
  }
}

locals {
  catalog = {
    payments-api = { team = "checkout", region = "us-east-1", tier = "critical", database = true, version = "2.3.1", budget = 10000, cost_center = "cc-410" }
    search-ui    = { team = "discovery", region = "us-west-2", tier = "standard", database = false, version = "1.4.0", budget = 2000, cost_center = "cc-510" }
  }
  r      = var.request
  c      = try(local.catalog[local.r.service], null)
  prefix = try(join("/", [local.r.environment, local.r.team, local.r.service, local.r.region]), null)
}

output "proposal" {
  value = try({
    namespace      = join("-", [local.r.team, local.r.service, local.r.environment])
    state_key      = "${local.prefix}/terraform.tfstate"
    identity       = "plan-${local.r.environment}-${local.r.team}-${local.r.service}"
    cost_center    = local.c.cost_center
    dbre_required  = local.c.database
    monthly_usd    = local.r.monthly_usd
    module_version = local.c.version
  }, null)
  precondition {
    condition     = try(local.r.team == local.c.team && local.r.region == local.c.region && local.r.tier == local.c.tier && local.r.database == local.c.database && local.r.version == local.c.version && local.r.monthly_usd <= local.c.budget, false)
    error_message = "Catalog mismatch or budget exceeded."
  }
}
