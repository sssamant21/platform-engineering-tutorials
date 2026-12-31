locals {
  zone_index = { for zone in toset([for z in var.zones : try(lower(trimspace(z)), "")]) : zone => "enabled" if zone != "" }
  database = {
    engine         = var.database_options.engine
    encrypted      = var.db_encrypted
    backup_enabled = var.db_backup_enabled
    replica_count  = var.db_replicas
  }
  production_safe = var.environment != "prod" || (
    local.database.encrypted && local.database.backup_enabled &&
    local.database.replica_count >= 2 && trimspace(var.change_ticket) != "CHG-DEMO-DEFAULT"
  )
  metadata = {
    environment   = var.environment
    service       = var.service
    owner         = var.owner
    replicas      = var.replicas
    zones         = local.zone_index
    tags          = var.tags
    database      = local.database
    change_ticket = var.change_ticket
  }
}

resource "terraform_data" "input_contract" {
  input = local.metadata

  lifecycle {
    precondition {
      condition     = local.production_safe
      error_message = "Production requires encryption, backups, two or more database replicas and a non-default ticket."
    }
  }
}
