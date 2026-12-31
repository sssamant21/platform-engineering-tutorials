import copy, json, unittest
from pathlib import Path
from workload_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/workload-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/workload-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "workload-policy.json").read_text())


class WorkloadGateTests(unittest.TestCase):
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

    def test_workload_immutable_image(self):
        self.bad(lambda m: m["workload"].update(immutable_image=False))

    def test_workload_readiness_probe(self):
        self.bad(lambda m: m["workload"].update(readiness_probe=False))

    def test_workload_liveness_probe(self):
        self.bad(lambda m: m["workload"].update(liveness_probe=False))

    def test_workload_startup_probe(self):
        self.bad(lambda m: m["workload"].update(startup_probe=False))

    def test_workload_resource_requests(self):
        self.bad(lambda m: m["workload"].update(resource_requests=False))

    def test_workload_pdb_reviewed(self):
        self.bad(lambda m: m["workload"].update(pdb_reviewed=False))

    def test_workload_hpa_pool_capacity_reviewed(self):
        self.bad(lambda m: m["workload"].update(hpa_pool_capacity_reviewed=False))

    def test_workload_graceful_shutdown(self):
        self.bad(lambda m: m["workload"].update(graceful_shutdown=False))

    def test_no_workload(self):
        self.bad(lambda m: m.pop("workload"))

    def test_storage_stateful_operator_reviewed(self):
        self.bad(lambda m: m["storage"].update(stateful_operator_reviewed=False))

    def test_storage_pvc_reclaim_reviewed(self):
        self.bad(lambda m: m["storage"].update(pvc_reclaim_reviewed=False))

    def test_storage_csi_topology_reviewed(self):
        self.bad(lambda m: m["storage"].update(csi_topology_reviewed=False))

    def test_storage_snapshot_policy_reviewed(self):
        self.bad(lambda m: m["storage"].update(snapshot_policy_reviewed=False))

    def test_storage_backup_tested(self):
        self.bad(lambda m: m["storage"].update(backup_tested=False))

    def test_storage_restore_tested(self):
        self.bad(lambda m: m["storage"].update(restore_tested=False))

    def test_storage_rpo_rto_measured(self):
        self.bad(lambda m: m["storage"].update(rpo_rto_measured=False))

    def test_no_storage(self):
        self.bad(lambda m: m.pop("storage"))

    def test_helm_provider_pinned(self):
        self.bad(lambda m: m["helm"].update(provider_pinned=False))

    def test_helm_chart_version_pinned(self):
        self.bad(lambda m: m["helm"].update(chart_version_pinned=False))

    def test_helm_image_digest_pinned(self):
        self.bad(lambda m: m["helm"].update(image_digest_pinned=False))

    def test_helm_crd_staged(self):
        self.bad(lambda m: m["helm"].update(crd_staged=False))

    def test_helm_chart_rbac_reviewed(self):
        self.bad(lambda m: m["helm"].update(chart_rbac_reviewed=False))

    def test_helm_gitops_ownership_defined(self):
        self.bad(lambda m: m["helm"].update(gitops_ownership_defined=False))

    def test_helm_secrets_excluded_from_state(self):
        self.bad(lambda m: m["helm"].update(secrets_excluded_from_state=False))

    def test_no_helm(self):
        self.bad(lambda m: m.pop("helm"))

    def test_operations_audit_logs_enabled(self):
        self.bad(lambda m: m["operations"].update(audit_logs_enabled=False))

    def test_operations_monitoring_enabled(self):
        self.bad(lambda m: m["operations"].update(monitoring_enabled=False))

    def test_operations_rollback_tested(self):
        self.bad(lambda m: m["operations"].update(rollback_tested=False))

    def test_operations_dr_runbook_tested(self):
        self.bad(lambda m: m["operations"].update(dr_runbook_tested=False))

    def test_operations_security_approved(self):
        self.bad(lambda m: m["operations"].update(security_approved=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_change_approved(self):
        self.bad(lambda m: m["operations"].update(change_approved=False))

    def test_no_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_unapproved_uninstall(self):
        self.bad(lambda m: m["helm"].update(unapproved_uninstall=True))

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
                cluster_name="wrong", state_namespace="iac-prod-wrong-app-prod"
            )
        )

    def test_reserved(self):
        self.bad(
            lambda m: m.update(
                namespace="kube-system",
                state_namespace="iac-prod-sample-iac-prod-053-kube-system",
            )
        )

    def test_latest(self):
        self.bad(lambda m: m["workload"].update(image="demo:latest"))

    def test_no_surge(self):
        self.bad(lambda m: m["workload"].update(surge=0))

    def test_unavailable(self):
        self.bad(lambda m: m["workload"].update(max_unavailable=1))

    def test_pool(self):
        self.bad(lambda m: m["workload"].update(pool_size=9))

    def test_draining(self):
        self.bad(lambda m: m["workload"].update(draining=4))

    def test_bool(self):
        self.bad(lambda m: m["workload"].update(processes=True))

    def test_boundary(self):
        m = copy.deepcopy(SAFE)
        m["workload"]["draining"] = 3
        m["storage"].update(loss_seconds=900, outage_seconds=3600)
        self.assertEqual(validate(m, PLAN, POLICY), [])

    def test_rpo(self):
        self.bad(lambda m: m["storage"].update(loss_seconds=901))

    def test_rto(self):
        self.bad(lambda m: m["storage"].update(outage_seconds=3601))

    def test_integrity(self):
        self.bad(lambda m: m["storage"].update(integrity_passed=False))

    def test_scale_down(self):
        self.bad(lambda m: m["storage"].update(whenScaled="Delete"))

    def test_delete_claim(self):
        self.bad(lambda m: m["storage"].update(whenDeleted="Delete"))

    def test_delete_volume(self):
        self.bad(lambda m: m["storage"].update(pv_reclaim="Delete"))

    def test_snapshot(self):
        self.bad(lambda m: m["storage"].update(snapshot_deletion="Delete"))

    def test_chart_range(self):
        self.bad(lambda m: m["helm"].update(version="*"))

    def test_owner_conflict(self):
        self.bad(lambda m: m["helm"].update(owner="two"))

    def test_inline_secret(self):
        self.bad(lambda m: m["helm"].update(password="dummy"))

    def test_privileged(self):
        self.bad(lambda m: m["helm"].update(privileged=True))

    def test_duplicated_key(self):
        from workload_gate import unique

        with self.assertRaises(ValueError):
            unique([("a", 1), ("a", 2)])

    def test_initial_plan(self):
        from workload_gate import DEV, FIELDS, plan_errors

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
            if r["address"] != "terraform_data.workload_contract":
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
 "get deployments.apps,"*) [[ $4 == iac-helm-sandbox && $CASE != denied ]] || exit 1 ;;
 "rollout status") [[ $3 == deployment/web && $5 == iac-helm-sandbox && $CASE != stalled ]] || exit 1 ;;
 "get endpointslices.discovery.k8s.io") [[ $6 == iac-helm-sandbox && $CASE != unavailable ]] || exit 1 ;;
*) exit 9 ;;
esac
""")
            k.chmod(0o700)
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
            r = subprocess.run(
                ["bash", ROOT / "examples/kubernetes-readonly-diagnostics.sh.example"],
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

    def test_endpoints(self):
        self.probe("unavailable")


if __name__ == "__main__":
    unittest.main()
