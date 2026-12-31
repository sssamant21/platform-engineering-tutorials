package iac.security

import rego.v1

default allow := false

allow if {
	is_object(input)
	count(input) == 6
	input.environment == "staging"
	input.source_signed == true
	input.plan_digest_verified == true
	input.state_encrypted == true
	input.destructive_changes == 0
	is_array(input.actions)
	count(input.actions) > 0
	every action in input.actions {
		action in {["create"], ["update"], ["read"], ["no-op"]}
	}
}
