"""A local graph with separate data and ordering dependencies."""

import re
import pulumi
from pulumi_command import local, Provider


class LabService(pulumi.ComponentResource):
    def __init__(
        self, name: str, *, provider: Provider, protect_primary: bool = True, opts=None
    ):
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", name):
            raise ValueError("invalid service name")
        if not isinstance(provider, Provider) or type(protect_primary) is not bool:
            raise TypeError("expected a command provider and Boolean protection")
        options = pulumi.ResourceOptions.merge(
            opts, pulumi.ResourceOptions(providers={"command": provider})
        )
        super().__init__("iac:lab:Service", name, None, options)
        self.primary = local.Command(
            name + "-primary",
            create="printf primary-ready",
            opts=pulumi.ResourceOptions(parent=self, protect=protect_primary),
        )
        self.audit = local.Command(
            name + "-audit",
            create="printf audit-ready",
            opts=pulumi.ResourceOptions(parent=self),
        )
        self.monitor = local.Command(
            name + "-monitor",
            create='test "$TARGET" = primary-ready && printf healthy',
            environment={"TARGET": self.primary.stdout},
            opts=pulumi.ResourceOptions(parent=self, depends_on=[self.audit]),
        )
        self.health = self.monitor.stdout
        self.register_outputs({"health": self.health})
