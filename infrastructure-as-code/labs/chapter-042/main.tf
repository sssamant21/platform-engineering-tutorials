locals {
  subscriptions = {
    dev     = "22222222-2222-4222-8222-222222222222"
    staging = "44444444-4444-4444-8444-444444444444"
    prod    = "33333333-3333-4333-8333-333333333333"
  }
  approved_vnet    = lookup({ dev = "10.42.0.0/16", staging = "10.62.0.0/16", prod = "10.52.0.0/16" }, var.environment, "10.0.0.0/16")
  approved_subnets = [cidrsubnet(local.approved_vnet, 6, 0), cidrsubnet(local.approved_vnet, 8, 4), cidrsubnet(local.approved_vnet, 8, 5), cidrsubnet(local.approved_vnet, 8, 6)]
  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Owner       = var.owner
  }
  subnet_cidrs = [var.aks_subnet_cidr, var.app_subnet_cidr, var.endpoint_subnet_cidr, var.database_subnet_cidr]
}
resource "terraform_data" "vnet_contract" {
  input = {
    subscription_id = var.subscription_id
    location        = var.location
    vnet_cidr       = var.vnet_cidr
    subnet_cidrs    = local.subnet_cidrs
    tags            = local.tags
  }
  lifecycle {
    precondition {
      condition     = var.subscription_id == lookup(local.subscriptions, var.environment, "") && var.vnet_cidr == local.approved_vnet && local.subnet_cidrs == local.approved_subnets
      error_message = "Use the approved subscription, VNet and four exact IPAM allocations for this exercise."
    }
  }
}
resource "terraform_data" "security_contract" {
  input = {
    nsg_reviewed = var.nsg_reviewed
    udr_reviewed = var.udr_reviewed
    vnet_id      = terraform_data.vnet_contract.id
  }
  lifecycle {
    precondition {
      condition     = (var.nsg_reviewed && var.udr_reviewed)
      error_message = "lab NSG and UDR require review"
    }
  }
}
resource "terraform_data" "private_connectivity_contract" {
  input = {
    private_endpoint_enabled        = var.private_endpoint_enabled
    private_dns_linked              = var.private_dns_linked
    database_subnet_delegated       = var.database_subnet_delegated
    public_database_access_disabled = var.public_database_access_disabled
    security_id                     = terraform_data.security_contract.id
  }
  lifecycle {
    precondition {
      condition     = (var.private_endpoint_enabled && var.private_dns_linked && var.database_subnet_delegated && var.public_database_access_disabled)
      error_message = "lab requires reviewed private connectivity and no public database access"
    }
  }
}
resource "terraform_data" "observability_contract" {
  input = {
    flow_logs_enabled = var.flow_logs_enabled
    change_ticket     = var.change_ticket
    connectivity_id   = terraform_data.private_connectivity_contract.id
  }
  lifecycle {
    precondition {
      condition     = var.flow_logs_enabled
      error_message = "lab requires network observability"
    }
  }
}
