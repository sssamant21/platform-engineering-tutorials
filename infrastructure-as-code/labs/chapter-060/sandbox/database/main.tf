terraform {
  required_version = "= 1.11.5"
}
variable "environment" { type = string }
variable "unit_path" { type = string }
variable "owner" { type = string }
variable "ready" { type = bool }
variable "network_environment" { type = string }
variable "network_id" { type = string }
variable "contract_version" { type = string }
resource "terraform_data" "database" {
  input = {
    contract_version    = var.contract_version
    environment         = var.environment
    owner               = var.owner
    unit_path           = var.unit_path
    network_environment = var.network_environment
    network_id          = var.network_id
    ready               = var.ready
  }
  lifecycle {
    precondition {
      condition     = contains(["dev", "staging"], var.environment) && var.unit_path == "${var.environment}/database" && var.network_environment == var.environment
      error_message = "Network and database environments must match."
    }
    precondition {
      condition     = var.ready && length(trimspace(var.network_id)) > 0
      error_message = "Lab readiness approval missing."
    }
  }
}
