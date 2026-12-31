locals {
  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Owner       = var.owner
  }
  subnet_azs = distinct([for s in values(var.subnets) : s.az])
  offsets = {
    public_a = 0
    public_b = 1
    app_a    = 10
    app_b    = 11
    db_a     = 20
    db_b     = 21
  }
  tiers = {
    public = "public"
    app    = "application"
    db     = "database"
  }
  database_subnets = [for name, s in var.subnets : name if s.tier == "database"]
}

resource "terraform_data" "vpc_contract" {
  input = {
    cidr          = var.vpc_cidr
    environment   = var.environment
    change_ticket = var.change_ticket
    tags          = local.tags
  }
  lifecycle {
    precondition {
      condition     = lookup({ dev = "10.80.0.0/16", staging = "10.85.0.0/16", prod = "10.90.0.0/16" }, var.environment, "") == var.vpc_cidr
      error_message = "No matching environment allocation in this exercise."
    }
    precondition {
      condition     = toset(keys(var.subnets)) == toset(keys(local.offsets)) && length(local.subnet_azs) == 2
      error_message = "Expected six named subnets across two zones."
    }
  }
}

resource "terraform_data" "subnet_contract" {
  for_each = var.subnets
  input = {
    name     = each.key
    cidr     = each.value.cidr
    az       = each.value.az
    tier     = each.value.tier
    vpc_cidr = terraform_data.vpc_contract.output.cidr
  }
  lifecycle {
    precondition {
      condition     = contains(var.az_names, each.value.az)
      error_message = "subnet AZ must be declared"
    }
    precondition {
      condition = try(
        each.value.cidr == cidrsubnet(var.vpc_cidr, 8, local.offsets[each.key]) &&
        each.value.tier == local.tiers[split("_", each.key)[0]] &&
        each.value.az == var.az_names[endswith(each.key, "_a") ? 0 : 1],
        false
      )
      error_message = "Subnet CIDR, zone or tier differs from the lab allocation."
    }
  }
}

resource "terraform_data" "routing_contract" {
  input = {
    public_default_route      = "internet-gateway"
    application_default_route = "same-az-nat"
    database_default_route    = "none"
    s3_endpoint_enabled       = var.s3_endpoint_enabled
    subnet_ids                = [for s in terraform_data.subnet_contract : s.id]
  }
}

resource "terraform_data" "security_contract" {
  input = {
    flow_logs_enabled       = var.flow_logs_enabled
    database_public_ingress = var.database_public_ingress
    database_subnets        = local.database_subnets
    database_ingress        = { source_group = "application", protocol = "tcp", port = 5432 }
  }
  lifecycle {
    precondition {
      condition     = (var.flow_logs_enabled && var.s3_endpoint_enabled && !var.database_public_ingress && length(local.database_subnets) >= 2)
      error_message = "lab requires flow logs, S3 endpoint, private DB and multi-AZ DB subnets"
    }
  }
}
