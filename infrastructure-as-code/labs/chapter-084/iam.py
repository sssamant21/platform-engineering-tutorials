"""One synthetic preview permission. This is not an AWS policy interpreter."""

EXPECTED = dict(
    environment="lab",
    principal="ci-lab",
    resource="arn:aws:s3:::iac-lab-state/lab/terraform.tfstate",
    actions=["s3:GetObject"],
    passrole=False,
)


def assess(policy):
    if (
        not isinstance(policy, dict)
        or policy.get("passrole") is not False
        or policy != EXPECTED
    ):
        return ["expected read-only preview for the designated state object"]
    return []
