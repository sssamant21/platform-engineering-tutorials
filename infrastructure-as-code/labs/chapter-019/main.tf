locals {
  is_production = var.environment == "prod"
  display_label = coalesce(try(trimspace(var.display_name), ""), var.service)
  db_backup     = var.database.backup_enabled == null ? var.backup_enabled : var.database.backup_enabled
  db_replicas   = var.database.replicas == null ? var.replicas : var.database.replicas
  record = {
    environment   = var.environment
    service       = var.service
    display_label = local.display_label
    owner         = var.owner
    change_ticket = var.change_ticket
    replicas      = var.replicas
    network_cidr  = var.network_cidr
    database = {
      engine              = var.database.engine
      backup_enabled      = local.db_backup
      replicas            = local.db_replicas
      encryption_enabled  = var.encryption_enabled
      deletion_protection = var.deletion_protection
    }
  }
}

resource "terraform_data" "defensive_contract" {
  input = local.record
  lifecycle {
    precondition {
      condition = !local.is_production || (
        var.replicas >= 3 && var.database.replicas != null && local.db_replicas >= 3 &&
        var.backup_enabled && var.database.backup_enabled == true &&
        var.encryption_enabled && var.deletion_protection
      )
      error_message = "Production requires explicit service and database counts of 3 or more, both backup flags true, encryption and deletion protection."
    }
  }
}
