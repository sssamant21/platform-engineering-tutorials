"""Invented records only. No native evidence, credentials or deployment."""
from dataclasses import replace
from final_gate import FinalEvidence, Record, Signoff, review, subject

BASE = FinalEvidence(
    assessment_id="FINAL-120", tenant="tenant-a", authorized_tenant="tenant-a",
    environment="stage", evidence_verified=True, labs_executed=True, architecture=True,
    identity_and_isolation=True, iac_state_and_drift=True, delivery_and_gitops=True,
    policy_and_supply_chain=True, observability_slos=True, incident_and_rollback=True,
    disaster_recovery=True, cost_and_capacity=True, dbre_integrity=True,
    databases_in_scope=True, security_signoff=True, sre_signoff=True, dbre_signoff=True,
    critical_findings=0, unapproved_high_findings=0)
MARKS = dict(design=19, build=28, operate=19, recover=19, audit=9)
RECORDS = tuple(Record(i, "FINAL-120", "tenant-a", "stage", "orders-stage-v1",
                       f"EXAMPLE-{i}", f"Chapter {i} synthetic evidence, revision 1", i, True, True) for i in range(116, 120))


def examples_only(e, marks, records):
    binding = subject(e, marks, records)
    return tuple(Signoff(role, user, binding, 119, 125, False, True)
                 for role, user in (("security", "jo"), ("sre", "sam"), ("dbre", "dana")))


if __name__ == "__main__":
    approvals = examples_only(BASE, MARKS, RECORDS)
    print("Complete example", review(BASE, MARKS, RECORDS, approvals))
    print("Missing audit", review(BASE, MARKS, RECORDS[:-1], approvals))
    print("Revoked review", review(BASE, MARKS, RECORDS,
                                    approvals[:2] + (replace(approvals[2], revoked=True),)))
    for label, e, marks in [
        ("Phase shortfall", BASE, dict(MARKS, build=23)),
        ("Missing GitOps", replace(BASE, delivery_and_gitops=False), MARKS),
        ("Critical finding", replace(BASE, critical_findings=1), MARKS),
    ]:
        print(label, review(e, marks, RECORDS, examples_only(e, marks, RECORDS)))
