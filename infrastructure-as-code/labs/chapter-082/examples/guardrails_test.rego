package iac.security

import rego.v1

sample := {"environment": "staging", "source_signed": true, "plan_digest_verified": true, "state_encrypted": true, "destructive_changes": 0, "actions": [["update"]]}

test_update if allow with input as sample
test_unsigned if not allow with input as object.union(sample, {"source_signed": false})
test_missing if not allow with input as object.remove(sample, {"actions"})
test_empty if not allow with input as object.union(sample, {"actions": []})
test_replace if not allow with input as object.union(sample, {"actions": [["delete", "create"]]})
test_create_before_destroy if not allow with input as object.union(sample, {"actions": [["create", "delete"]]})
