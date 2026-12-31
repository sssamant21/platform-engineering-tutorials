variable "run_id" {
  type = string
  validation {
    condition     = can(regex("^iac087-[a-z0-9]+$", var.run_id))
    error_message = "A lab-specific run ID is required."
  }
}

resource "terraform_data" "lease" {
  input = var.run_id
}

output "owner_run" {
  value = terraform_data.lease.output
}
