terraform {
  required_version = "= 1.11.5"
}
variable "environment" { type = string }
variable "unit_path" { type = string }
variable "owner" { type = string }
resource "terraform_data" "network" {
  input = {
    environment = var.environment
    owner       = var.owner
    unit_path   = var.unit_path
  }
  lifecycle {
    precondition {
      condition     = contains(["dev", "staging"], var.environment) && var.unit_path == "${var.environment}/network"
      error_message = "Network metadata must match the lab unit path."
    }
  }
}
output "network_id" { value = terraform_data.network.id }
output "network_environment" { value = terraform_data.network.output.environment }
