output "network_contract" {
  value = module.network.contract
}
output "database_contract" {
  value = module.database.contract
}
output "application_contract" {
  value = terraform_data.application.output
}

output "review_contract" {
  description = "Fictional v1 metadata for the offline policy exercise."
  value = {
    schema_version  = module.database.contract.schema_version
    source_type     = "module-output"
    source_identity = "lab-root/v1"
    environment     = module.database.contract.environment
    owner           = module.database.contract.owner
    change_ticket   = terraform_data.application.output.change_ticket
    subnets         = module.database.contract.network
    database = {
      name           = module.database.contract.name
      backup_enabled = module.database.contract.backup_enabled
      encrypted      = module.database.contract.encrypted
    }
  }
}
