variable "retention_days" {
  type    = number
  default = 14

  validation {
    condition     = var.retention_days >= 7 && floor(var.retention_days) == var.retention_days
    error_message = "Use at least seven whole days for this exercise."
  }
}

resource "terraform_data" "backup" {
  input = {
    environment    = "lab"
    retention_days = var.retention_days
  }
}
