locals {
  subscriptions = {
    dev     = "22222222-2222-4222-8222-222222222222"
    staging = "44444444-4444-4444-8444-444444444444"
    prod    = "33333333-3333-4333-8333-333333333333"
  }
  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Owner       = var.owner
  }
}
resource "terraform_data" "compute_contract" {
  input = {
    subscription_id    = var.subscription_id
    location           = var.location
    node_vm_size       = var.node_vm_size
    node_count         = var.node_count
    availability_zones = var.availability_zones
    tags               = local.tags
  }
  lifecycle {
    precondition {
      condition     = lookup(local.subscriptions, var.environment, "") == var.subscription_id
      error_message = "Use the approved exercise subscription."
    }
    precondition {
      condition     = contains(["Standard_D4s_v5", "Standard_D8s_v5", "Standard_D4ds_v5"], var.node_vm_size)
      error_message = "Use an exercise SKU."
    }
    precondition {
      condition     = length(var.availability_zones) >= 2 && length(var.availability_zones) <= var.node_count && length(distinct(var.availability_zones)) == length(var.availability_zones) && alltrue([for z in var.availability_zones : contains(["1", "2", "3"], z)])
      error_message = "Select distinct valid exercise zones with sufficient nodes."
    }
    precondition {
      condition     = (var.node_count >= (var.environment == "prod" ? 3 : 2))
      error_message = "Use three or more nodes for prod and at least two elsewhere."
    }
  }
}
resource "terraform_data" "aks_contract" {
  input = {
    aks_private_cluster       = var.aks_private_cluster
    workload_identity_enabled = var.workload_identity_enabled
    oidc_issuer_enabled       = var.oidc_issuer_enabled
    acr_private               = var.acr_private
    compute_id                = terraform_data.compute_contract.id
  }
  lifecycle {
    precondition {
      condition     = (var.aks_private_cluster && var.workload_identity_enabled && var.oidc_issuer_enabled && var.acr_private)
      error_message = "lab AKS requires private API, OIDC, workload identity and private ACR"
    }
  }
}
resource "terraform_data" "application_contract" {
  input = {
    image_digest_pinned     = var.image_digest_pinned
    pdb_enabled             = var.pdb_enabled
    autoscaling_enabled     = var.autoscaling_enabled
    private_database_access = var.private_database_access
    aks_id                  = terraform_data.aks_contract.id
  }
  lifecycle {
    precondition {
      condition     = (var.image_digest_pinned && var.pdb_enabled && var.autoscaling_enabled && var.private_database_access)
      error_message = "lab applications require digest pinning, PDB, autoscaling and private DB"
    }
  }
}
resource "terraform_data" "operations_contract" {
  input = {
    diagnostics_enabled = var.diagnostics_enabled
    upgrade_reviewed    = var.upgrade_reviewed
    change_ticket       = var.change_ticket
    application_id      = terraform_data.application_contract.id
  }
  lifecycle {
    precondition {
      condition     = (var.diagnostics_enabled && var.upgrade_reviewed)
      error_message = "lab requires diagnostics and upgrade review"
    }
  }
}
