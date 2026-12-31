locals {
  accounts = {
    dev     = "111122223333"
    staging = "777788889999"
    prod    = "444455556666"
  }
  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Owner       = var.owner
  }
}

resource "terraform_data" "identity_contract" {
  input = {
    account_id    = var.aws_account_id
    oidc_subject  = var.oidc_subject
    oidc_audience = var.oidc_audience
    short_lived   = true
    tags          = local.tags
  }
  lifecycle {
    precondition {
      condition     = lookup(local.accounts, var.environment, "") == var.aws_account_id
      error_message = "Account and environment do not match."
    }
    precondition {
      condition     = var.oidc_subject == "repo:example-org/platform-infra:environment:${var.environment}"
      error_message = "Unexpected OIDC repository or environment."
    }
  }
}

resource "terraform_data" "kms_contract" {
  input = {
    rotation_enabled     = var.kms_rotation_enabled
    deletion_window_days = var.kms_deletion_window_days
    environment          = var.environment
  }
  lifecycle {
    precondition {
      condition     = (var.kms_rotation_enabled && var.kms_deletion_window_days >= 14)
      error_message = "lab requires KMS rotation and at least 14-day deletion window"
    }
  }
}

resource "terraform_data" "secrets_contract" {
  input = {
    secret_values_in_state = false
    rotation_enabled       = var.secret_rotation_enabled
    kms_contract_id        = terraform_data.kms_contract.id
  }
  lifecycle {
    precondition {
      condition     = var.secret_rotation_enabled
      error_message = "lab requires secret rotation"
    }
  }
}

resource "terraform_data" "audit_contract" {
  input = {
    change_ticket        = var.change_ticket
    cloudtrail_enabled   = var.cloudtrail_enabled
    identity_contract_id = terraform_data.identity_contract.id
    secrets_contract_id  = terraform_data.secrets_contract.id
  }
  lifecycle {
    precondition {
      condition     = var.cloudtrail_enabled
      error_message = "lab requires CloudTrail"
    }
  }
}
