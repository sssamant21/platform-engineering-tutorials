run "reject_zero_replicas" {
  command = plan
  variables {
    environment        = "dev"
    owner              = "platform-sre"
    network_cidr       = "10.44.0.0/24"
    database_replicas  = 0
    backup_enabled     = true
    encryption_enabled = true
    change_ticket      = "CHG-TEST-034"
  }
  expect_failures = [var.database_replicas]
}

run "reject_invalid_cidr" {
  command = plan
  variables {
    environment        = "dev"
    owner              = "platform-sre"
    network_cidr       = "not-a-cidr"
    database_replicas  = 2
    backup_enabled     = true
    encryption_enabled = true
    change_ticket      = "CHG-TEST-034"
  }
  expect_failures = [var.network_cidr]
}

run "reject_prod_without_backup" {
  command = plan
  module {
    source = "./modules/database"
  }
  variables {
    environment        = "prod"
    replicas           = 3
    backup_enabled     = false
    encryption_enabled = true
    network = {
      schema_version = 1
      id             = "net-demo"
      environment    = "prod"
      cidr           = "10.44.0.0/24"
      owner          = "platform"
    }
  }
  expect_failures = [terraform_data.database]
}

run "reject_prod_underreplicated" {
  command = plan
  module {
    source = "./modules/database"
  }
  variables {
    environment        = "prod"
    replicas           = 1
    backup_enabled     = true
    encryption_enabled = true
    network = {
      schema_version = 1
      id             = "net-demo"
      environment    = "prod"
      cidr           = "10.44.0.0/24"
      owner          = "platform"
    }
  }
  expect_failures = [terraform_data.database]
}

run "reject_prod_without_encryption" {
  command = plan
  module {
    source = "./modules/database"
  }
  variables {
    environment        = "prod"
    replicas           = 3
    backup_enabled     = true
    encryption_enabled = false
    network = {
      schema_version = 1
      id             = "net-demo"
      environment    = "prod"
      cidr           = "10.44.0.0/24"
      owner          = "platform"
    }
  }
  expect_failures = [terraform_data.database]
}
