variable "environment" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Use dev, staging or prod."
  }
}
variable "owner" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner required"
  }
}
variable "change_ticket" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.change_ticket)) > 0
    error_message = "change ticket required"
  }
}
variable "vpc_cidr" {
  type     = string
  nullable = false
  validation {
    condition     = contains(["10.80.0.0/16", "10.85.0.0/16", "10.90.0.0/16"], var.vpc_cidr)
    error_message = "Use a reviewed lab VPC allocation."
  }
}
variable "az_names" {
  type     = list(string)
  nullable = false
  validation {
    condition     = var.az_names == tolist(["us-east-1a", "us-east-1b"])
    error_message = "Use the ordered lab AZ pair."
  }
}
variable "subnets" {
  type = map(object({
    cidr = string
    az   = string
    tier = string
  }))
  nullable = false
  validation {
    condition     = try(alltrue([for s in values(var.subnets) : can(cidrhost(s.cidr, 0)) && contains(["public", "application", "database"], s.tier)]), false)
    error_message = "valid subnet CIDRs and tiers required"
  }
}
variable "flow_logs_enabled" {
  type     = bool
  nullable = false
}
variable "s3_endpoint_enabled" {
  type     = bool
  nullable = false
}
variable "database_public_ingress" {
  type     = bool
  nullable = false
}
