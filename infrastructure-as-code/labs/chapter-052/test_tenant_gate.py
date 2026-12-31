import copy, json, unittest
from pathlib import Path
from tenant_gate import validate

ROOT = Path(__file__).parent
SAFE = json.loads((ROOT / "fixtures/tenant-safe.json").read_text())
UNSAFE = json.loads((ROOT / "fixtures/tenant-unsafe.json").read_text())
PLAN = json.loads((ROOT / "fixtures/plan-safe.json").read_text())
DESTRUCTIVE = json.loads((ROOT / "fixtures/plan-destructive.json").read_text())
POLICY = json.loads((ROOT / "tenant-policy.json").read_text())


class TenantGateTests(unittest.TestCase):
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

    def test_namespace_namespace_owner_verified(self):
        self.bad(
            lambda m: m["namespace_controls"].update(namespace_owner_verified=False)
        )

    def test_namespace_quota_enabled(self):
        self.bad(lambda m: m["namespace_controls"].update(quota_enabled=False))

    def test_namespace_limitrange_enabled(self):
        self.bad(lambda m: m["namespace_controls"].update(limitrange_enabled=False))

    def test_namespace_psa_restricted(self):
        self.bad(lambda m: m["namespace_controls"].update(psa_restricted=False))

    def test_namespace_namespace_deletion_protected(self):
        self.bad(
            lambda m: m["namespace_controls"].update(namespace_deletion_protected=False)
        )

    def test_no_namespace(self):
        self.bad(lambda m: m.pop("namespace"))

    def test_rbac_dedicated_service_accounts(self):
        self.bad(lambda m: m["rbac"].update(dedicated_service_accounts=False))

    def test_rbac_rbac_least_privilege(self):
        self.bad(lambda m: m["rbac"].update(rbac_least_privilege=False))

    def test_rbac_rbac_scoped_rolebindings(self):
        self.bad(lambda m: m["rbac"].update(rbac_scoped_rolebindings=False))

    def test_rbac_effective_permissions_tested(self):
        self.bad(lambda m: m["rbac"].update(effective_permissions_tested=False))

    def test_rbac_token_automount_disabled(self):
        self.bad(lambda m: m["rbac"].update(token_automount_disabled=False))

    def test_no_rbac(self):
        self.bad(lambda m: m.pop("rbac"))

    def test_network_default_deny_ingress(self):
        self.bad(lambda m: m["network"].update(default_deny_ingress=False))

    def test_network_default_deny_egress(self):
        self.bad(lambda m: m["network"].update(default_deny_egress=False))

    def test_network_dns_egress_explicit(self):
        self.bad(lambda m: m["network"].update(dns_egress_explicit=False))

    def test_network_database_egress_scoped(self):
        self.bad(lambda m: m["network"].update(database_egress_scoped=False))

    def test_network_cni_enforcement_tested(self):
        self.bad(lambda m: m["network"].update(cni_enforcement_tested=False))

    def test_no_network(self):
        self.bad(lambda m: m.pop("network"))

    def test_operations_audit_logs_enabled(self):
        self.bad(lambda m: m["operations"].update(audit_logs_enabled=False))

    def test_operations_monitoring_enabled(self):
        self.bad(lambda m: m["operations"].update(monitoring_enabled=False))

    def test_operations_tenant_cost_labels(self):
        self.bad(lambda m: m["operations"].update(tenant_cost_labels=False))

    def test_operations_backup_reviewed(self):
        self.bad(lambda m: m["operations"].update(backup_reviewed=False))

    def test_operations_dbre_approved(self):
        self.bad(lambda m: m["operations"].update(dbre_approved=False))

    def test_operations_security_approved(self):
        self.bad(lambda m: m["operations"].update(security_approved=False))

    def test_operations_change_approved(self):
        self.bad(lambda m: m["operations"].update(change_approved=False))

    def test_no_operations(self):
        self.bad(lambda m: m.pop("operations"))

    def test_wildcard_cluster_admin(self):
        self.bad(lambda m: m["rbac"].update(wildcard_cluster_admin=True))

    def test_default_service_account_used(self):
        self.bad(lambda m: m["rbac"].update(default_service_account_used=True))

    def test_broad_egress(self):
        self.bad(lambda m: m["network"].update(broad_egress=True))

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
        self.bad_plan(
            lambda p: p["resource_changes"][0].update(type="kubernetes_namespace_v1")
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
                cluster_name="wrong", state_namespace="iac-prod-wrong-payments-prod"
            )
        )

    def test_reserved(self):
        self.bad(
            lambda m: m.update(
                namespace="kube-system",
                state_namespace="iac-prod-sample-iac-prod-052-kube-system",
            )
        )

    def test_cross_namespace_subject(self):
        self.bad(lambda m: m["rbac"].update(subject_namespace="orders-prod"))

    def test_wildcard(self):
        self.bad(lambda m: m["rbac"].update(verbs=["*"]))

    def test_secrets(self):
        self.bad(lambda m: m["rbac"].update(resources=["deployments", "secrets"]))

    def test_default(self):
        self.bad(lambda m: m["rbac"].update(subject="default"))

    def test_db_scope(self):
        self.bad(lambda m: m["network"].update(db_cidr="0.0.0.0/0"))

    def test_db_port(self):
        self.bad(lambda m: m["network"].update(db_port=8080))

    def test_dns_scope(self):
        self.bad(lambda m: m["network"].update(dns_namespace="other"))

    def test_dns_tcp(self):
        self.bad(lambda m: m["network"].update(dns_ports=["UDP/53"]))

    def test_missing_controls(self):
        self.bad(lambda m: m.pop("namespace_controls"))

    def test_cpu(self):
        self.bad(lambda m: m["namespace_controls"].update(peak_pods=9))

    def test_memory(self):
        self.bad(lambda m: m["namespace_controls"].update(request_memory_mi=513))

    def test_pod_limit(self):
        self.bad(
            lambda m: m["namespace_controls"].update(peak_pods=11, request_cpu_m=100)
        )

    def test_bad_count(self):
        self.bad(lambda m: m["namespace_controls"].update(peak_pods=True))

    def test_headroom(self):
        m = copy.deepcopy(SAFE)
        m["namespace_controls"]["peak_pods"] = 7
        self.assertEqual(validate(m, PLAN, POLICY), [])

    def test_duplicated_key(self):
        from tenant_gate import unique

        with self.assertRaises(ValueError):
            unique([("a", 1), ("a", 2)])

    def test_initial_plan(self):
        from tenant_gate import DEV, FIELDS, plan_errors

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
            if r["address"] != "terraform_data.namespace_contract":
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
[[ "$1" == "--kubeconfig=$KUBE_FILE" && "$2" == --context=sandbox && "$3" == --request-timeout=10s ]] || exit 8
shift 3
case "$1 $2" in
"config view")
 if [[ "$*" == *insecure* ]]; then
   if [[ $CASE == insecure ]]; then echo true; fi
 elif [[ $CASE == server ]]; then echo https://other.invalid
 else echo https://sandbox.invalid; fi ;;
"auth whoami") if [[ $CASE == user ]]; then echo other; else echo system:serviceaccount:payments-sandbox:app-observer; fi ;;
"get --raw=/readyz") if [[ $CASE == unhealthy ]]; then exit 7; else echo ok; fi ;;
"auth can-i")
 if [[ $4 == deployments.apps && $6 == payments-sandbox && $CASE != denied ]]; then echo yes
 elif [[ $4 == deployments.apps && $6 == orders-sandbox && $CASE == cross ]]; then echo yes
 elif [[ "$3:$4" == "$CASE" ]]; then echo yes
 elif [[ "$CASE" == timeout ]]; then exit 1
 else echo no; exit 1; fi ;;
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
                EXPECTED_USER="system:serviceaccount:payments-sandbox:app-observer",
                EXPECTED_FILE_SHA256=(
                    hashlib.sha256(b"mock").hexdigest() if case != "hash" else "wrong"
                ),
            )
            r = subprocess.run(
                ["bash", ROOT / "examples/kubernetes-tenant-diagnostics.sh.example"],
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

    def test_cross_tenant(self):
        self.probe("cross")

    def test_secret_watch(self):
        self.probe("watch:secrets")

    def test_probe_error(self):
        self.probe("timeout")

    def test_read_denied(self):
        self.probe("denied")

    def test_secret_list(self):
        self.probe("list:secrets")

    def test_secret_read(self):
        self.probe("get:secrets")

    def test_pod_create(self):
        self.probe("create:pods")

    def test_binding(self):
        self.probe("create:rolebindings.rbac.authorization.k8s.io")

    def test_cluster_binding(self):
        self.probe("create:clusterrolebindings.rbac.authorization.k8s.io")

    def test_deletion(self):
        self.probe("delete:namespaces")


if __name__ == "__main__":
    unittest.main()
