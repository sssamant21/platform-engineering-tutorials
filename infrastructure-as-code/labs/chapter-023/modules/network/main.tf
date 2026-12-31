resource "terraform_data" "contract" {
  input = {
    schema_version = 1
    environment    = var.environment
    primary        = lookup(var.subnet_ids, "primary", null)
    secondary      = lookup(var.subnet_ids, "secondary", null)
  }
  lifecycle {
    precondition {
      condition = try(
        var.subnet_ids["primary"] == "subnet-lab-${var.environment}-a" &&
        var.subnet_ids["secondary"] == "subnet-lab-${var.environment}-b", false
      )
      error_message = "The subnet pair must belong to the selected lab environment."
    }
  }
}
