output "contract" {
  value = {
    schema_version = 1
    id             = terraform_data.network.id
    environment    = var.environment
    cidr           = terraform_data.network.output.cidr
    owner          = terraform_data.network.output.owner
  }
}
