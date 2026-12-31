output "contract" {
  value = {
    id          = terraform_data.network.id
    cidr        = terraform_data.network.output.cidr
    environment = var.environment
    owner       = terraform_data.network.output.owner
  }
}
