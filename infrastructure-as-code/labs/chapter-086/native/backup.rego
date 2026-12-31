package chapter086

import rego.v1

default allow := false

allow if {
	is_array(input.resource_changes)
	count(input.resource_changes) == 1
	r := input.resource_changes[0]
	r.address == "terraform_data.backup"
	r.mode == "managed"
	r.type == "terraform_data"
	r.change.actions == ["create"]
	r.change.after.input.environment == "lab"
	days := r.change.after.input.retention_days
	is_number(days)
	days >= 7
	floor(days) == days
}
