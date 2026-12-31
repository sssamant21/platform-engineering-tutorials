locals {
  enabled_services = { for name, svc in var.services : name => svc if try(svc.enabled == true, false) }
  sorted_zones     = sort(distinct(var.zones))
  workload_rows = flatten([
    for name, svc in local.enabled_services : [
      for zone in local.sorted_zones : {
        key         = format("%s@%s", name, zone)
        name        = name
        zone        = zone
        tier        = svc.tier
        replicas    = svc.replicas
        environment = var.environment
        tags        = merge(var.tags, { environment = var.environment, owner = var.owner })
      }
    ]
  ])
  workloads     = { for row in local.workload_rows : row.key => row }
  is_production = var.environment == "prod"
}
resource "terraform_data" "workload" {
  for_each = local.workloads
  input    = each.value

  lifecycle {
    precondition {
      condition     = !local.is_production || each.value.replicas >= 3
      error_message = "Each enabled production workload requires at least three replicas."
    }
  }
}
resource "terraform_data" "audit" {
  input = {
    environment   = var.environment
    owner         = var.owner
    change_ticket = var.change_ticket
    workload_keys = keys(local.workloads)
    database      = var.database
  }
  depends_on = [terraform_data.workload]
  lifecycle {
    precondition {
      condition = !local.is_production || (
        var.database.replicas >= 3 && var.database.backup_enabled &&
        var.database.encrypted && var.database.deletion_protection
      )
      error_message = "Production requires at least three database replicas, backups, encryption and deletion protection."
    }
  }
}
