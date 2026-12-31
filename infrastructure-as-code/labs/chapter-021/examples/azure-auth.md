# Azure authentication review

Use approved managed identity or workload federation. Identify the authentication method used by each AzureRM configuration. Compare its tenant, subscription, effective principal and RBAC scope with the approved deployment record. When using Azure CLI authentication, inspect the CLI context with `az account show`. A different provider identity can be active under CI.

Check backend access separately. Keep tokens and client secrets out of Git, state inputs and logs. Stop on a mismatch. No cloud login or deployment is required for the offline exercise.
