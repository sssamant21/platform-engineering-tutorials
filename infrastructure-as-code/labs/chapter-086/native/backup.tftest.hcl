run "default_retention" {
  command = plan
  assert {
    condition     = terraform_data.backup.input.retention_days == 14
    error_message = "Unexpected default retention."
  }
}

run "minimum" {
  command = plan
  variables {
    retention_days = 7
  }
  assert {
    condition     = terraform_data.backup.input.retention_days == 7
    error_message = "The lower boundary must be accepted."
  }
}

run "below_minimum" {
  command = plan
  variables {
    retention_days = 6
  }
  expect_failures = [var.retention_days]
}

run "fractional" {
  command = plan
  variables {
    retention_days = 7.5
  }
  expect_failures = [var.retention_days]
}
