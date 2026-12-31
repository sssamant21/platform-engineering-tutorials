from pulumi_policy import PolicyPack, StackValidationPolicy, EnforcementLevel


def validate(args, report_violation):
    names = [r.name for r in args.resources if r.resource_type == "iac:lab:Release"]
    if names != ["lab-approved"]:
        report_violation("CH074_EXPECTED_APPROVED_RELEASE")


PolicyPack(
    name="chapter074",
    policies=[
        StackValidationPolicy(
            name="approved-release",
            description="Require exactly one approved lab release component.",
            enforcement_level=EnforcementLevel.MANDATORY,
            validate=validate,
        )
    ],
)
