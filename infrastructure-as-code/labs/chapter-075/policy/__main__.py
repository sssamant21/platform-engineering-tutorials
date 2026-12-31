from pulumi_policy import PolicyPack, StackValidationPolicy, EnforcementLevel


def validate(args, report_violation):
    targets = [r for r in args.resources if r.resource_type == "iac:lab:Target"]
    if (
        len(targets) != 1
        or targets[0].name not in ("aws", "azure", "gcp")
        or not targets[0].urn.startswith(
            f"urn:pulumi:dev-{targets[0].name}::iac-ch075-pulumi::"
        )
    ):
        report_violation("CH075_TARGET_MISMATCH")


PolicyPack(
    name="chapter075",
    policies=[
        StackValidationPolicy(
            name="stack-target",
            description="Require one matching lab target.",
            enforcement_level=EnforcementLevel.MANDATORY,
            validate=validate,
        )
    ],
)
