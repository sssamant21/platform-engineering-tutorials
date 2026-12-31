terraform {
  required_version = "= 1.11.5"
}
variable "environment" { type = string }
variable "unit_path" { type = string }
variable "owner" { type = string }
resource "terraform_data" "network" {
  lifecycle {
    precondition {
      condition     = contains(["dev", "staging"], var.environment) && var.unit_path == "${var.environment}/network"
      error_message = "Network metadata must match the lab unit path."
    }
    precondition {
      condition     = var.healthy
      error_message = "Lab network health check failed."
    }
  }
  input = {
    environment = var.environment
    owner       = var.owner
    unit_path   = var.unit_path
  }
}
output "network_id" { value = terraform_data.network.id }
variable "healthy" {
  type    = bool
  default = true
}
output "contract_version" { value = "v1" }
output "network_environment" { value = terraform_data.network.output.environment }
