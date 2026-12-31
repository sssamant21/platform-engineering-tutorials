"""Exercise the real component with synthetic provider responses."""

import asyncio
import unittest
import pulumi
from pulumi.runtime import Mocks, set_mocks, test
from pulumi_command import Provider, local
from components import LabService


class LabMocks(Mocks):
    def new_resource(self, args):
        state = dict(args.inputs)
        if args.typ == "command:local:Command":
            if args.name.endswith("-monitor"):
                state["stdout"] = "observed-" + state["environment"]["TARGET"]
            else:
                state["stdout"] = args.name
        return ("mock-" + args.name, state)

    def call(self, args):
        raise AssertionError("unexpected invoke")


def setUpModule():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    unittest.addModuleCleanup(asyncio.set_event_loop, None)
    unittest.addModuleCleanup(loop.close)
    set_mocks(LabMocks(), project="iac-ch072-pulumi", stack="dev", preview=False)


class ComponentTests(unittest.TestCase):
    def test_types(self):
        self.assertTrue(issubclass(LabService, pulumi.ComponentResource))
        self.assertTrue(issubclass(local.Command, pulumi.CustomResource))
        self.assertTrue(issubclass(Provider, pulumi.ProviderResource))

    def test_missing_provider(self):
        with self.assertRaises(TypeError):
            LabService("demo", provider=None)

    def test_invalid_name(self):
        with self.assertRaises(ValueError):
            LabService("../bad", provider=None)

    @test
    def test_protection_type(self):
        with self.assertRaises(TypeError):
            LabService("demo", provider=Provider("bad-flag"), protect_primary="false")

    @test
    def test_ids(self):
        s = LabService("ids", provider=Provider("for-ids"))
        return pulumi.Output.all(s.primary.id, s.audit.id, s.monitor.id).apply(
            lambda ids: self.assertEqual(
                ids, ["mock-ids-primary", "mock-ids-audit", "mock-ids-monitor"]
            )
        )

    @test
    def test_data_flow(self):
        s = LabService("example", provider=Provider("for-data"))
        return s.health.apply(
            lambda value: self.assertEqual(value, "observed-example-primary")
        )

    @test
    def test_independent_instances(self):
        services = [
            LabService(n, provider=Provider("provider-" + n)) for n in ("east", "west")
        ]
        return pulumi.Output.all(*(s.health for s in services)).apply(
            lambda values: self.assertEqual(
                values, ["observed-east-primary", "observed-west-primary"]
            )
        )


if __name__ == "__main__":
    unittest.main()
