variable "design" {
  type     = any
  nullable = false
}
module "service" {
  source  = "./modules/service"
  request = var.design
}
output "proposal" {
  value = module.service.proposal
}
