import copy, json, unittest
from pathlib import Path
from capstone_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/capstone-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/capstone-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "capstone-policy.json").read_text())


class CapstoneGateTests(unittest.TestCase):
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

    def test_foundation_cluster_context_verified(self):
        self.bad(lambda m: m["foundation"].update(cluster_context_verified=False))

    def test_foundation_state_isolated(self):
        self.bad(lambda m: m["foundation"].update(state_isolated=False))

    def test_foundation_cni_enforced(self):
        self.bad(lambda m: m["foundation"].update(cni_enforced=False))

    def test_foundation_csi_ready(self):
        self.bad(lambda m: m["foundation"].update(csi_ready=False))

    def test_foundation_observability_ready(self):
        self.bad(lambda m: m["foundation"].update(observability_ready=False))

    def test_foundation_capacity_reviewed(self):
        self.bad(lambda m: m["foundation"].update(capacity_reviewed=False))

    def test_no_foundation(self):
        self.bad(lambda m: m.pop("foundation"))

    def test_security_dedicated_service_accounts(self):
        self.bad(lambda m: m["security"].update(dedicated_service_accounts=False))

    def test_security_rbac_least_privilege(self):
        self.bad(lambda m: m["security"].update(rbac_least_privilege=False))

    def test_security_psa_restricted(self):
        self.bad(lambda m: m["security"].update(psa_restricted=False))

    def test_security_default_deny_network(self):
        self.bad(lambda m: m["security"].update(default_deny_network=False))

    def test_security_dns_db_egress_scoped(self):
        self.bad(lambda m: m["security"].update(dns_db_egress_scoped=False))

    def test_security_quotas_enforced(self):
        self.bad(lambda m: m["security"].update(quotas_enforced=False))

    def test_security_secrets_excluded_from_state(self):
        self.bad(lambda m: m["security"].update(secrets_excluded_from_state=False))

    def test_no_security(self):
        self.bad(lambda m: m.pop("security"))

    def test_delivery_provider_chart_pinned(self):
        self.bad(lambda m: m["delivery"].update(provider_chart_pinned=False))

    def test_delivery_chart_provenance_reviewed(self):
        self.bad(lambda m: m["delivery"].update(chart_provenance_reviewed=False))

    def test_delivery_crd_staged(self):
        self.bad(lambda m: m["delivery"].update(crd_staged=False))

    def test_delivery_single_gitops_owner(self):
        self.bad(lambda m: m["delivery"].update(single_gitops_owner=False))

    def test_delivery_rollout_tested(self):
        self.bad(lambda m: m["delivery"].update(rollout_tested=False))

    def test_delivery_pdb_reviewed(self):
        self.bad(lambda m: m["delivery"].update(pdb_reviewed=False))

    def test_delivery_rollback_tested(self):
        self.bad(lambda m: m["delivery"].update(rollback_tested=False))

    def test_no_delivery(self):
        self.bad(lambda m: m.pop("delivery"))

    def test_operations_backup_tested(self):
        self.bad(lambda m: m["operations"].update(backup_tested=False))

    def test_operations_restore_tested(self):
        self.bad(lambda m: m["operations"].update(restore_tested=False))

    def test_operations_rpo_rto_measured(self):
        self.bad(lambda m: m["operations"].update(rpo_rto_measured=False))

    def test_operations_game_day_completed(self):
        self.bad(lambda m: m["operations"].update(game_day_completed=False))

    def test_operations_audit_logs_enabled(self):
        self.bad(lambda m: m["operations"].update(audit_logs_enabled=False))

    def test_operations_security_approved(self):
        self.bad(lambda m: m["operations"].update(security_approved=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_change_approved(self):
        self.bad(lambda m: m["operations"].update(change_approved=False))

    def test_no_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_wildcard_cluster_admin(self):
        self.bad(lambda m: m["security"].update(wildcard_cluster_admin=True))

    def test_competing_reconciler(self):
        self.bad(lambda m: m["delivery"].update(competing_reconciler=True))

    def test_unapproved_destroy(self):
        self.bad(lambda m: m["operations"].update(unapproved_destroy=True))

    def test_unapproved_pvc_delete(self):
        self.bad(lambda m: m["operations"].update(unapproved_pvc_delete=True))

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
        self.bad_plan(
            lambda p: p["resource_changes"][0].update(
                type="kubernetes_persistent_volume_claim_v1"
            )
        )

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
                after={"input": {"wildcard_cluster_admin": True}}
            )
        )

    def test_unsafe_only(self):
        self.assertTrue(validate(UNSAFE, PLAN, POLICY))

    def test_cross_cluster(self):
        self.bad(
            lambda m: m.update(
                cluster_name="wrong", state_namespace="iac-prod-wrong-capstone-prod"
            )
        )

    def test_reserved(self):
        self.bad(
            lambda m: m.update(
                namespace="kube-system",
                state_namespace="iac-prod-sample-iac-prod-055-kube-system",
            )
        )

    def test_boundary(self):
        m = copy.deepcopy(SAFE)
        m["operations"].update(
            bad_seconds=2592,
            within_300ms=9500,
            recovered_through=1735724700,
            verified_at=1735729200,
        )
        self.assertEqual(validate(m, PLAN, POLICY), [])

    def test_budget(self):
        self.bad(lambda m: m["operations"].update(bad_seconds=2593))

    def test_calendar(self):
        for days in (28, 29, 30, 31):
            m = copy.deepcopy(SAFE)
            limit = days * 86400 // 1000
            m["operations"].update(month_days=days, bad_seconds=limit)
            self.assertEqual(validate(m, PLAN, POLICY), [])
            m["operations"]["bad_seconds"] += 1
            self.assertTrue(validate(m, PLAN, POLICY))

    def test_month(self):
        self.bad(lambda m: m["operations"].update(month_days=32))

    def test_fast(self):
        self.bad(lambda m: m["operations"].update(within_300ms=9499))

    def test_impossible(self):
        self.bad(lambda m: m["operations"].update(within_300ms=10001))

    def test_missing(self):
        self.bad(lambda m: m["operations"].pop("latency_samples"))

    def test_empty_samples(self):
        self.bad(lambda m: m["operations"].update(latency_samples=0))

    def test_telemetry(self):
        self.bad(lambda m: m["operations"].update(telemetry_complete=False))

    def test_fence(self):
        self.bad(lambda m: m["operations"].update(writer_fenced=False))

    def test_integrity(self):
        self.bad(lambda m: m["operations"].update(integrity_passed=False))

    def test_wal(self):
        self.bad(lambda m: m["operations"].update(wal_continuous=False))

    def test_rpo(self):
        self.bad(lambda m: m["operations"].update(recovered_through=1735724699))

    def test_rto(self):
        self.bad(lambda m: m["operations"].update(verified_at=1735729201))

    def test_reverse(self):
        self.bad(lambda m: m["operations"].update(verified_at=1735725599))

    def test_impossible_point(self):
        self.bad(lambda m: m["operations"].update(recovered_through=1735725601))

    def test_dual(self):
        self.bad(lambda m: m["delivery"].update(reconcilers=["argocd", "terraform"]))

    def test_hpa(self):
        self.bad(lambda m: m["delivery"].update(replica_owner="terraform"))

    def test_chart(self):
        self.bad(lambda m: m["delivery"].update(chart_version="*"))

    def test_zones(self):
        self.bad(lambda m: m["foundation"].update(healthy_zones=1))

    def test_pool(self):
        self.bad(lambda m: m["foundation"].update(pool=11))

    def test_drain(self):
        self.bad(lambda m: m["foundation"].update(draining=2))

    def test_type(self):
        self.bad(lambda m: m["foundation"].update(processes=True))

    def test_policy_limit(self):
        self.assertTrue(validate(SAFE, PLAN, dict(POLICY, db_app_limit=500)))

    def test_duplicated_key(self):
        from capstone_gate import unique

        with self.assertRaises(ValueError):
            unique([("a", 1), ("a", 2)])

    def test_initial_plan(self):
        from capstone_gate import DEV, FIELDS, plan_errors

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
            if r["address"] != "terraform_data.foundation_contract":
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
        self.assertTrue(plan_errors(dict(p, checks=[{"status": "unknown"}]), True))
        self.assertTrue(plan_errors(dict(p, terraform_version="0.0.0"), True))
        unknowns = p["resource_changes"][0]["change"]["after_unknown"]["input"]
        unknowns["owner"] = True
        self.assertTrue(plan_errors(p, True))
        del unknowns["owner"]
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
 "get deployments.apps,"*) [[ $4 == capstone-sandbox && $CASE != denied ]] || exit 1 ;;
 "rollout status") [[ $3 == deployment/api && $5 == capstone-sandbox && $CASE != stalled ]] || exit 1 ;;
 "get service")
   [[ "$*" == "get service api -n capstone-sandbox -o json" ]] || exit 8
   if [[ $CASE == publish ]]; then echo '{"spec":{"publishNotReadyAddresses":true}}'
   else echo '{"spec":{}}'; fi ;;
 "get endpointslices.discovery.k8s.io")
   [[ $4 == kubernetes.io/service-name=api && $6 == capstone-sandbox && $8 == json && $CASE != unavailable ]] || exit 1
   ready=true serving=true terminating=false
   case "$CASE" in
     empty) echo '{"items":[]}'; exit 0 ;;
     unready) ready=false ;;
     draining) terminating=true ;;
     stopped) serving=false ;;
     unknown) ready=null ;;
   esac
   printf '{"items":[{"endpoints":[]},{"endpoints":[{"addresses":["192.0.2.1"],"conditions":{"ready":%s,"serving":%s,"terminating":%s}}]}]}\n' "$ready" "$serving" "$terminating" ;;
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
                ["bash", ROOT / "examples/platform-readonly-diagnostics.sh.example"],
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


    def test_endpoint_empty(self):
        self.probe("empty")

    def test_endpoint_publish(self):
        self.probe("publish")

    def test_endpoint_draining(self):
        self.probe("draining")

    def test_endpoint_unready(self):
        self.probe("unready")

    def test_endpoint_stopped(self):
        self.probe("stopped")

    def test_endpoint_unknown(self):
        self.probe("unknown")


if __name__ == "__main__":
    unittest.main()
