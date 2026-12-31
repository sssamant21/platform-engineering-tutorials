# Target the network alone. Computed attributes are populated during apply.
mock_provider "terraform" {}

run "mocked_network_contract" {
  command = apply
  module {
    source = "./modules/network"
  }
  variables {
    environment = "dev"
    cidr        = "10.44.0.0/24"
    owner       = "platform-sre"
  }
  override_resource {
    target = terraform_data.network
    values = {
      id = "mock-network-034"
      output = {
        environment = "dev"
        cidr        = "10.44.0.0/24"
        owner       = "platform-sre"
        labels = {
          team        = "platform"
          cost_center = "sandbox"
        }
      }
    }
  }
  assert {
    condition     = output.contract.id == "mock-network-034" && output.contract.cidr == "10.44.0.0/24"
    error_message = "Expected the overridden network contract."
  }
}
