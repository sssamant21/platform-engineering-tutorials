locals {
  observed = trimspace(file("${path.module}/marker.txt"))
}

resource "terraform_data" "record" {
  input = local.observed
}

output "observed" {
  value = local.observed
}
