package chapter086

import rego.v1

preview(actions, env, days) := {"resource_changes": [{"address": "terraform_data.backup", "mode": "managed", "type": "terraform_data", "change": {"actions": actions, "after": {"input": {"environment": env, "retention_days": days}}}}]}

test_minimum if allow with input as preview(["create"], "lab", 7)
test_short if not allow with input as preview(["create"], "lab", 6)
test_fraction if not allow with input as preview(["create"], "lab", 7.5)
test_unknown if not allow with input as preview(["create"], "lab", null)
test_wrong_type if not allow with input as preview(["create"], "lab", "7")
test_target if not allow with input as preview(["create"], "prod", 14)
test_empty if not allow with input as {"resource_changes": []}
test_missing if not allow with input as {}
test_delete if not allow with input as preview(["delete"], "lab", 14)
test_replace if not allow with input as preview(["delete", "create"], "lab", 14)
test_reverse if not allow with input as preview(["create", "delete"], "lab", 14)

test_extra if {
	r := preview(["create"], "lab", 14).resource_changes[0]
	not allow with input as {"resource_changes": [r, r]}
}
