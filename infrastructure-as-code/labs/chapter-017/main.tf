locals {
  canonical_service = lower(trimspace(var.service))
  is_production     = var.environment == "prod"
  active_services   = { for name, spec in var.services : name => spec if try(spec.enabled == true, false) }
  service_names     = keys(local.active_services)
  tags              = merge(var.tags, { environment = var.environment, owner = var.owner, application = local.canonical_service })
  workload_records = {
    for name, spec in local.active_services : name => {
      name     = format("%s-%s-%s", local.canonical_service, var.environment, name)
      tier     = spec.tier
      replicas = spec.replicas
      tags     = local.tags
    }
  }
}

resource "terraform_data" "service" {
  for_each = local.workload_records
  input    = each.value

  lifecycle {
    precondition {
      condition     = !local.is_production || each.value.replicas >= 3
      error_message = "An enabled production service requires at least three replicas."
    }
  }
}

resource "terraform_data" "audit" {
  input = {
    environment   = var.environment
    service_names = local.service_names
    service_count = length(local.service_names)
    owner         = var.owner
    network_cidr  = var.network_cidr
  }
  depends_on = [terraform_data.service]
}
