import copy, unittest
from pipeline import Pipeline, STAGES
from native import inspect_plan


def before(stage=None):
    p = Pipeline()
    for s in STAGES:
        if stage == s:
            break
        p.advance(s, True, review="r1")
    return p


class PipelineTests(unittest.TestCase):
    def test_success(self):
        self.assertEqual(before().completed, STAGES)

    def test_skip(self):
        with self.assertRaises(ValueError):
            before("plan").advance("policy", True, review="r1")

    def test_repeat(self):
        with self.assertRaises(ValueError):
            before("policy").advance("plan", True, review="r1")

    def test_extra(self):
        for s in [None, "destroy"]:
            with self.assertRaises(ValueError):
                before().advance(s, True, review="r1")

    def test_all_denials(self):
        for s in STAGES:
            with self.subTest(stage=s):
                p = before(s)
                with self.assertRaises(PermissionError):
                    p.advance(s, False, review="r1")
                with self.assertRaises(RuntimeError):
                    p.advance(s, True, review="r1")
                self.assertEqual("apply" in p.completed, s in ("health", "audit"))

    def test_stale(self):
        for s in ["revalidate", "apply"]:
            with self.assertRaises(PermissionError):
                before(s).advance(s, True, review="r2")

    def test_implicit(self):
        with self.assertRaises(PermissionError):
            before("approval").advance("approval", review="r1")

    def test_nonbool(self):
        for v in [1, "yes", "false"]:
            with self.assertRaises(PermissionError):
                before("approval").advance("approval", v, review="r1")

    def test_empty_review(self):
        with self.assertRaises(PermissionError):
            Pipeline().advance("static", True, review=" ")


DOC = {'format_version': '1.2',
 'terraform_version': '1.14.4',
 'variables': {'environment': {'value': 'lab'}},
 'resource_changes': [{'address': 'terraform_data.metadata',
                       'mode': 'managed',
                       'type': 'terraform_data',
                       'name': 'metadata',
                       'provider_name': 'terraform.io/builtin/terraform',
                       'change': {'actions': ['create'],
                                  'before': None,
                                  'after': {'input': {'environment': 'lab',
                                                      'owner': 'sre-dbre'},
                                            'triggers_replace': None},
                                  'after_unknown': {'id': True,
                                                    'input': {},
                                                    'output': True},
                                  'before_sensitive': False,
                                  'after_sensitive': {'input': {}, 'output': {}}}}],
 'output_changes': {'environment': {'actions': ['create'],
                                    'before': None,
                                    'after_unknown': True,
                                    'before_sensitive': False,
                                    'after_sensitive': False}},
 'checks': [{'address': {'kind': 'var',
                         'name': 'environment',
                         'to_display': 'var.environment'},
             'status': 'pass',
             'instances': [{'address': {'to_display': 'var.environment'},
                            'status': 'pass'}]}],
 'applyable': True,
 'complete': True,
 'errored': False}


class PlanTests(unittest.TestCase):
    def test_reject_wrong_type(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        r.update(type="other")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_wrong_provider(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        r.update(provider_name="other")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_wrong_name(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        r.update(name="other")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_extra_index(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        r.update(index=0)
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_moved(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        r.update(previous_address="terraform_data.old")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_nested(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        r.update(module_address="module.other")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_import(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        c.update(importing={"id":"other"})
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_unexpected_unknown(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        c["after_unknown"]["input"].update(owner=True)
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_trigger(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        c["after"].update(triggers_replace=["other"])
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_missing_complete(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d.pop("complete")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_missing_error_status(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d.pop("errored")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_non_applyable(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d.update(applyable=False)
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_failed_check(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d["checks"][0].update(status="fail")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_unexpected_drift(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d.update(resource_drift=[{}])
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_action_invocation(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d.update(action_invocations=[{}])
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_wrong_variables(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d["variables"]["environment"].update(value="prod")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_extra_output(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d["output_changes"].update(extra={})
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_reject_format(self):
        d = copy.deepcopy(DOC)
        r = d["resource_changes"][0]
        c = r["change"]
        d.update(format_version="1.99")
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")

    def test_create(self):
        inspect_plan(DOC, "1.14.4")

    def test_actions(self):
        for actions in [
            ["delete", "create"],
            ["create", "delete"],
            ["delete"],
            ["forget"],
            ["update"],
            ["read"],
            ["unknown"],
            [],
        ]:
            d = copy.deepcopy(DOC)
            d["resource_changes"][0]["change"]["actions"] = actions
            with self.assertRaises(RuntimeError):
                inspect_plan(d, "1.14.4")

    def test_version(self):
        with self.assertRaises(RuntimeError):
            inspect_plan(DOC, "1.11.4")

    def test_extra_resource(self):
        with self.assertRaises(RuntimeError):
            inspect_plan(
                dict(DOC, resource_changes=DOC["resource_changes"] * 2), "1.14.4"
            )

    def test_invalid_status(self):
        for opts in [
            dict(complete=False),
            dict(errored=True),
            dict(deferred_changes=[{}]),
            dict(format_version="2.0"),
        ]:
            with self.assertRaises(RuntimeError):
                inspect_plan(dict(DOC, **opts), "1.14.4")

    def test_target(self):
        d = copy.deepcopy(DOC)
        d["resource_changes"][0]["change"]["after"]["input"]["environment"] = "prod"
        with self.assertRaises(RuntimeError):
            inspect_plan(d, "1.14.4")


if __name__ == "__main__":
    unittest.main()
