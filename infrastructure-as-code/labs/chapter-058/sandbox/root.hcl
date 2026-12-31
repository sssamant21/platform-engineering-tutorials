locals {
  meta      = read_terragrunt_config(find_in_parent_folders("environment.hcl")).locals
  unit_path = path_relative_to_include()
}
generate "backend" {
  path      = "backend.tf"
  if_exists = "overwrite_terragrunt"
  contents  = <<EOF
terraform {
  backend "local" {
    path = "${get_env("LAB_STATE_DIR")}/${local.unit_path}/terraform.tfstate"
  }
}
EOF
}
inputs = {
  environment = local.meta.environment
  owner       = "platform"
}
