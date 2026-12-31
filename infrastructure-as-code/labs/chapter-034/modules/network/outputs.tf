output "contract" {
  value = {
    schema_version = 1
    owner          = var.owner
    id             = terraform_data.network.id
    environment    = var.environment
    cidr           = terraform_data.network.output.cidr
  }
}
