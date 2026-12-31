variables {
  environment        = "dev"
  replicas           = 2
  backup_enabled     = true
  encryption_enabled = true
  network = {
    schema_version = 1
    id             = "demo-network"
    environment    = "dev"
    cidr           = "10.42.0.0/24"
    owner          = "platform"
  }
}

run "omitted_settings" {
  command = plan
  assert {
    condition     = terraform_data.database.input.settings.monitoring_enabled && terraform_data.database.input.settings.maintenance_window == "sun-03:00"
    error_message = "Unexpected settings defaults."
  }
}

run "null_settings_object" {
  command = plan
  variables {
    settings = null
  }
  assert {
    condition     = terraform_data.database.input.settings.monitoring_enabled && terraform_data.database.input.settings.maintenance_window == "sun-03:00"
    error_message = "A null settings object must select the non-null default."
  }
}

run "preserve_explicit_false" {
  command = plan
  variables {
    settings = { monitoring_enabled = false }
  }
  assert {
    condition     = !terraform_data.database.input.settings.monitoring_enabled && terraform_data.database.input.settings.maintenance_window == "sun-03:00"
    error_message = "An explicit false must survive default expansion."
  }
}

run "null_attribute_and_override" {
  command = plan
  variables {
    settings = {
      monitoring_enabled = null
      maintenance_window = "mon-05:00"
    }
  }
  assert {
    condition     = terraform_data.database.input.settings.monitoring_enabled && terraform_data.database.input.settings.maintenance_window == "mon-05:00"
    error_message = "Expected monitoring default and caller window."
  }
}

run "reject_fractional_replicas" {
  command = plan
  variables {
    replicas = 1.5
  }
  expect_failures = [var.replicas]
}

run "reject_future_network_schema" {
  command = plan
  variables {
    network = {
      schema_version = 2
      id             = "demo-network"
      environment    = "dev"
      cidr           = "10.42.0.0/24"
      owner          = "platform"
    }
  }
  expect_failures = [terraform_data.database]
}

run "reject_null_network_id" {
  command = plan
  variables {
    network = {
      schema_version = 1
      id             = null
      environment    = "dev"
      cidr           = "10.42.0.0/24"
      owner          = "platform"
    }
  }
  expect_failures = [var.network]
}

run "verify_local_contract" {
  command = apply
  assert {
    condition     = output.contract.schema_version == 1 && output.contract.network_id == "demo-network" && output.contract.replicas == 2 && output.contract.environment == "dev"
    error_message = "The database contract no longer matches its consumer."
  }
}
