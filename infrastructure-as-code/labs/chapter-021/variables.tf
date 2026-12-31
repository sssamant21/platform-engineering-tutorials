variable "environment" {
  type     = string
  default  = "dev"
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod"
  }
}
variable "owner" {
  type     = string
  default  = "platform-sre"
  nullable = false
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner must be nonempty"
  }
}
variable "identity_reference" {
  type     = string
  default  = "oidc://platform/terraform-lab"
  nullable = false
  validation {
    condition     = var.identity_reference == "oidc://platform/terraform-lab"
    error_message = "Use the fictional offline lab reference only."
  }
}
