output "contract" {
  value = {
    schema_version = 1
    owner          = var.owner
    id             = terraform_data.application.id
    environment    = var.environment
    database_id    = terraform_data.application.output.database_id
  }
}
