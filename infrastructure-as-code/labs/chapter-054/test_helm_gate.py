import copy, json, unittest
from pathlib import Path
from helm_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/helm-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/helm-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "helm-policy.json").read_text())


class HelmGateTests(unittest.TestCase):
    def bad(self, fn):
        m = copy.deepcopy(SAFE)
        fn(m)
        self.assertTrue(validate(m, PLAN, POLICY))

    def bad_plan(self, fn):
        p = copy.deepcopy(PLAN)
        fn(p)
        self.assertTrue(validate(SAFE, p, POLICY))

    def test_safe(self):
        self.assertEqual(validate(SAFE, PLAN, POLICY), [])

    def test_unsafe(self):
        self.assertTrue(validate(UNSAFE, DESTRUCTIVE, POLICY))

    def test_destructive(self):
        self.assertTrue(validate(SAFE, DESTRUCTIVE, POLICY))

    def test_environment(self):
        self.bad(lambda m: m.update(environment="invalid"))

    def test_cluster_name(self):
        self.bad(lambda m: m.update(cluster_name="BAD"))

    def test_namespace(self):
        self.bad(lambda m: m.update(namespace="BAD"))

    def test_owner(self):
        self.bad(lambda m: m.update(owner=""))

    def test_ticket(self):
        self.bad(lambda m: m.update(change_ticket=""))

    def test_state_namespace(self):
        self.bad(lambda m: m.update(state_namespace="iac-dev"))

    def test_supply_provider_pinned(self):
        self.bad(lambda m: m["supply"].update(provider_pinned=False))

    def test_supply_chart_version_pinned(self):
        self.bad(lambda m: m["supply"].update(chart_version_pinned=False))

    def test_supply_repository_verified(self):
        self.bad(lambda m: m["supply"].update(repository_verified=False))

    def test_supply_image_digest_pinned(self):
        self.bad(lambda m: m["supply"].update(image_digest_pinned=False))

    def test_supply_chart_render_reviewed(self):
        self.bad(lambda m: m["supply"].update(chart_render_reviewed=False))

    def test_supply_chart_rbac_reviewed(self):
        self.bad(lambda m: m["supply"].update(chart_rbac_reviewed=False))

    def test_supply_chart_hooks_reviewed(self):
        self.bad(lambda m: m["supply"].update(chart_hooks_reviewed=False))

    def test_no_supply(self):
        self.bad(lambda m: m.pop("supply"))

    def test_release_crd_staged(self):
        self.bad(lambda m: m["release"].update(crd_staged=False))

    def test_release_rollout_health_checked(self):
        self.bad(lambda m: m["release"].update(rollout_health_checked=False))

    def test_release_rollback_tested(self):
        self.bad(lambda m: m["release"].update(rollback_tested=False))

    def test_release_pdb_reviewed(self):
        self.bad(lambda m: m["release"].update(pdb_reviewed=False))

    def test_release_secrets_excluded_from_state(self):
        self.bad(lambda m: m["release"].update(secrets_excluded_from_state=False))

    def test_no_release(self):
        self.bad(lambda m: m.pop("release"))

    def test_gitops_owner_registry(self):
        self.bad(lambda m: m["gitops"].update(owner_registry=False))

    def test_gitops_single_reconciler(self):
        self.bad(lambda m: m["gitops"].update(single_reconciler=False))

    def test_gitops_drift_reviewed(self):
        self.bad(lambda m: m["gitops"].update(drift_reviewed=False))

    def test_gitops_handoff_documented(self):
        self.bad(lambda m: m["gitops"].update(handoff_documented=False))

    def test_gitops_policy_gate_enabled(self):
        self.bad(lambda m: m["gitops"].update(policy_gate_enabled=False))

    def test_no_gitops(self):
        self.bad(lambda m: m.pop("gitops"))

    def test_operations_audit_logs_enabled(self):
        self.bad(lambda m: m["operations"].update(audit_logs_enabled=False))

    def test_operations_monitoring_enabled(self):
        self.bad(lambda m: m["operations"].update(monitoring_enabled=False))

    def test_operations_backup_tested(self):
        self.bad(lambda m: m["operations"].update(backup_tested=False))

    def test_operations_rpo_rto_measured(self):
        self.bad(lambda m: m["operations"].update(rpo_rto_measured=False))

    def test_operations_security_approved(self):
        self.bad(lambda m: m["operations"].update(security_approved=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_change_approved(self):
        self.bad(lambda m: m["operations"].update(change_approved=False))

    def test_no_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_unapproved_uninstall(self):
        self.bad(lambda m: m["release"].update(unapproved_uninstall=True))

    def test_unapproved_crd_delete(self):
        self.bad(lambda m: m["release"].update(unapproved_crd_delete=True))

    def test_competing_reconciler(self):
        self.bad(lambda m: m["gitops"].update(competing_reconciler=True))

    def test_unapproved_destroy(self):
        self.bad(lambda m: m["operations"].update(unapproved_destroy=True))

    def test_environment_label(self):
        self.bad(lambda m: m["labels"].update(environment="dev"))

    def test_owner_label(self):
        self.bad(lambda m: m["labels"].update(owner=""))

    def test_managedby_label(self):
        self.bad(lambda m: m["labels"].update(**{"managed-by": "manual"}))

    def test_no_labels(self):
        self.bad(lambda m: m.pop("labels"))

    def test_delete(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(actions=["delete"])
        )

    def test_replace(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(
                actions=["create", "delete"]
            )
        )

    def test_invalid_action(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(actions=["destroy"])
        )

    def test_unapproved_type(self):
        self.bad_plan(lambda p: p["resource_changes"][0].update(type="helm_release"))

    def test_missing_plan(self):
        self.assertTrue(validate(SAFE, {}, POLICY))

    def test_invalid_manifest(self):
        self.assertTrue(validate([], PLAN, POLICY))

    def test_fail_open_policy(self):
        p = copy.deepcopy(POLICY)
        p["deny_destructive_actions"] = False
        self.assertTrue(validate(SAFE, PLAN, p))

    def test_noop_allowed(self):
        p = copy.deepcopy(PLAN)
        p["resource_changes"][0]["change"]["actions"] = ["no-op"]
        self.assertEqual(validate(SAFE, p, POLICY), [])

    def test_empty(self):
        self.bad_plan(lambda p: p.update(resource_changes=[]))

    def test_errored(self):
        self.bad_plan(lambda p: p.update(errored=True))

    def test_partial(self):
        self.bad_plan(lambda p: p.update(complete=False))

    def test_duplicate(self):
        self.bad_plan(
            lambda p: p["resource_changes"].__setitem__(1, p["resource_changes"][0])
        )

    def test_extra(self):
        self.bad_plan(
            lambda p: p["resource_changes"][0]["change"].update(
                after={"input": {"unapproved_uninstall": True}}
            )
        )

    def test_unsafe_only(self):
        self.assertTrue(validate(UNSAFE, PLAN, POLICY))

    def test_cross_cluster(self):
        self.bad(
            lambda m: m.update(
                cluster_name="wrong", state_namespace="iac-prod-wrong-platform-prod"
            )
        )

    def test_reserved(self):
        self.bad(
            lambda m: m.update(
                namespace="kube-system",
                state_namespace="iac-prod-sample-iac-prod-054-kube-system",
            )
        )

    def test_chart_range(self):
        self.bad(lambda m: m["supply"].update(chart_version="*"))

    def test_provider(self):
        self.bad(lambda m: m["supply"].update(provider_version="latest"))

    def test_crd(self):
        self.bad(lambda m: m["supply"].update(crds=["unexpected"]))

    def test_hooks(self):
        self.bad(lambda m: m["supply"].update(hooks=["pre-delete"]))

    def test_binding(self):
        self.bad(lambda m: m["supply"].update(cluster_roles=["*"]))

    def test_privileged(self):
        self.bad(lambda m: m["release"].update(privileged=True))

    def test_pvc(self):
        self.bad(lambda m: m["release"].update(delete_pvc=True))

    def test_secret(self):
        self.bad(lambda m: m["release"].update(values={"password": "dummy"}))

    def test_dual_owner(self):
        self.bad(lambda m: m["gitops"].update(reconcilers=["terraform", "flux"]))

    def test_orphan(self):
        self.bad(lambda m: m["gitops"].update(reconcilers=[]))

    def test_argo(self):
        self.bad(lambda m: m["gitops"].update(argo_sync=True))

    def test_flux(self):
        self.bad(lambda m: m["gitops"].update(flux_active=True))

    def test_restore(self):
        self.bad(lambda m: m["operations"].update(restore_verified=False))

    def test_empty_render(self):
        from helm_gate import render_ok

        self.assertFalse(render_ok("1.0.0", b""))

    def test_duplicated_key(self):
        from helm_gate import unique

        with self.assertRaises(ValueError):
            unique([("a", 1), ("a", 2)])

    def test_initial_plan(self):
        from helm_gate import DEV, FIELDS, plan_errors

        p = copy.deepcopy(PLAN)
        p.update(terraform_version="1.12.2", checks=[{"status": "pass"}] * 5)
        p["variables"] = {k: {"value": v} for k, v in DEV.items()}
        for r in p["resource_changes"]:
            inputs = {k: DEV[k] for k in FIELDS[r["address"]]}
            inputs["labels"] = SAFE["labels"] | {
                "environment": "dev",
                "owner": DEV["owner"],
            }
            unknown = {"labels": {}}
            if r["address"] != "terraform_data.supply_contract":
                unknown["dependency"] = True
            r.update(
                name=r["address"].split(".")[1],
                provider_name="terraform.io/builtin/terraform",
                change={
                    "before": None,
                    "actions": ["create"],
                    "after": {"input": inputs, "triggers_replace": None},
                    "after_unknown": {"id": True, "output": True, "input": unknown},
                },
            )
        self.assertEqual(plan_errors(p, True), [])
        for mutation in (
            lambda x: x.update(name="unexpected"),
            lambda x: x.update(index=0),
            lambda x: x.update(module_address="module.other"),
            lambda x: x["change"].update(generated_config="unexpected"),
            lambda x: x["change"].pop("before"),
            lambda x: x["change"]["after"].update(triggers_replace=["changed"]),
            lambda x: x["change"]["after_unknown"]["input"].update(owner=True),
        ):
            candidate = copy.deepcopy(p)
            mutation(candidate["resource_changes"][0])
            self.assertTrue(plan_errors(candidate, True))
        self.assertTrue(plan_errors(dict(p, checks=p["checks"][:-1]), True))
        for r in p["resource_changes"]:
            inputs = r["change"]["after"]["input"]
            for key, value in list(inputs.items()):
                inputs[key] = None
                self.assertTrue(plan_errors(p, True), key)
                inputs[key] = value


class ObserverTests(unittest.TestCase):
    def probe(self, case):
        import tempfile, subprocess, os, hashlib

        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "config"
            f.write_text("mock")
            k = Path(tmp) / "kubectl"
            k.write_text(r"""#!/bin/bash
[[ "$1" == "--kubeconfig=$KUBE_FILE" && "$2" == --context=sandbox && "$3" == --request-timeout=75s ]] || exit 8
shift 3
case "$1 $2" in
"config view")
 if [[ "$*" == *insecure* ]]; then
   if [[ $CASE == insecure ]]; then echo true; fi
 elif [[ $CASE == server ]]; then echo https://other.invalid
 else echo https://sandbox.invalid; fi ;;
"auth whoami") if [[ $CASE == user ]]; then echo other; else echo observer; fi ;;
"get --raw=/readyz") if [[ $CASE == unhealthy ]]; then exit 7; else echo ok; fi ;;
 "get configmap") [[ $3 == platform-review-marker && $5 == platform-sandbox && $CASE != denied ]] || exit 1 ;;
*) exit 9 ;;
esac
""")
            k.chmod(0o700)
            h = Path(tmp) / "helm"
            h.write_text(r"""#!/bin/bash
[[ "$*" == "--kubeconfig $KUBE_FILE --kube-context sandbox --namespace platform-sandbox history platform-review --output json" ]] || exit 2
[[ $CASE != unavailable ]] || exit 3
if [[ $CASE == empty ]]; then echo '[]'; exit 0; fi
status=deployed
[[ $CASE != stalled ]] || status=pending-upgrade
printf '[{"revision":1,"status":"%s","chart":"platform-marker-1.0.0"}]' "$status"
""")
            h.chmod(0o700)
            env = dict(
                PATH=tmp + ":" + os.environ["PATH"],
                CASE=case,
                KUBE_FILE=str(f),
                EXPECTED_KUBE_CONTEXT="wrong" if case == "context" else "sandbox",
                EXPECTED_SERVER="https://sandbox.invalid",
                EXPECTED_USER="observer",
                EXPECTED_FILE_SHA256=(
                    hashlib.sha256(b"mock").hexdigest() if case != "hash" else "wrong"
                ),
            )
            if case == "override":
                env["HELM_KUBEAPISERVER"] = "https://other.invalid"
            r = subprocess.run(
                ["bash", ROOT / "examples/helm-readonly-diagnostics.sh.example"],
                env=env,
                capture_output=True,
            )
            self.assertEqual(r.returncode == 0, case == "ok", r.stderr)

    def test_approved(self):
        self.probe("ok")

    def test_wrong_context(self):
        self.probe("context")

    def test_wrong_server(self):
        self.probe("server")

    def test_wrong_user(self):
        self.probe("user")

    def test_bad_tls(self):
        self.probe("insecure")

    def test_untrusted_file(self):
        self.probe("hash")

    def test_unhealthy(self):
        self.probe("unhealthy")

    def test_stalled(self):
        self.probe("stalled")

    def test_denied(self):
        self.probe("denied")

    def test_empty_history(self):
        self.probe("empty")

    def test_override(self):
        self.probe("override")

    def test_history(self):
        self.probe("unavailable")


if __name__ == "__main__":
    unittest.main()
