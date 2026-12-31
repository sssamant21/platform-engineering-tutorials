output "contract" {
  value = {
    id          = terraform_data.application.id
    environment = var.environment
    database_id = terraform_data.application.output.database_id
    owner       = terraform_data.application.output.owner
  }
}
