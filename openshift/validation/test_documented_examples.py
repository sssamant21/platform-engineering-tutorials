"""Offline syntax and selected manifest-contract checks, never cluster execution.

Bash/sh syntax checks run in parse mode with an allowlisted environment and disposable
home. One named Chapter 010 runbook block is executed against a synthetic oc only.
Named placeholder substitution happens in memory, not in the docs. YAML
requires PyYAML; absence is an explicit skip, not an admission result.
"""
import json
import os
import shutil
import shlex
import re
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

from powershell_test_environment import powershell_test_environment

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"<([A-Za-z][A-Za-z0-9-]*)>")
OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})([^\n]*)$")


def examples():
    """Read fenced examples from the canonical sets and validation protocols."""
    for folder in ("chapters", "labs", "runbooks", "validation"):
        for path in sorted((ROOT / folder).glob("*.md")):
            marker = None
            for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if marker is None:
                    match = OPEN.fullmatch(line)
                    if not match:
                        continue
                    marker = match[1]
                    info = match[2].strip().split()
                    language = info[0].lower() if info else ""
                    start = line_no
                    body = []
                elif re.fullmatch(r" {0,3}" + re.escape(marker[0]) + r"{" + str(len(marker)) + r",}[ \t]*", line):
                    yield path, start, language, "\n".join(body) + "\n"
                    marker = None
                else:
                    body.append(line)
            if marker is not None:
                raise AssertionError(f"Unclosed fence: {path}:{start}")


def parse_shell(shell, body, home):
    flags = ["--noprofile", "--norc", "-n"] if shell == "/bin/bash" else ["-n"]
    return subprocess.run(
        [shell, *flags], input=body, text=True, capture_output=True,
        env={"HOME": home, "PATH": "/usr/bin:/bin", "LANG": "C"},
        cwd=home, timeout=10, check=False,
    )


if yaml is not None:
    class UniqueKeyLoader(yaml.SafeLoader):
        """Reject duplicate YAML mapping keys instead of silently overwriting."""

        def construct_mapping(self, node, deep=False):
            self.flatten_mapping(node)
            result = {}
            for key_node, value_node in node.value:
                key = self.construct_object(key_node, deep=deep)
                if key in result:
                    raise ValueError(f"duplicate YAML key: {key!r}")
                result[key] = self.construct_object(value_node, deep=deep)
            return result


def manifests():
    result = {}
    for path, line, language, body in examples():
        if language != "yaml":
            continue
        for obj in yaml.load_all(body, Loader=UniqueKeyLoader):
            if not isinstance(obj, dict):
                raise AssertionError(f"Not a manifest: {path}:{line}")
            key = (obj["kind"], obj["metadata"]["name"])
            if key in result:
                raise AssertionError(f"Duplicate example manifest: {key}")
            result[key] = obj
    return result


class DocumentedExamples(unittest.TestCase):
    @unittest.skipUnless(Path("/bin/bash").is_file() and Path("/bin/sh").is_file(), "POSIX shell parsers unavailable")
    def test_shell_template_syntax(self):
        shells = [(p, n, lang, body) for p, n, lang, body in examples() if lang in ("bash", "sh")]
        self.assertTrue(shells, "No shell examples discovered")
        with tempfile.TemporaryDirectory() as home:
            for path, line, language, body in shells:
                normalized = PLACEHOLDER.sub(lambda m: "example-" + m[1], body)
                for shell in ("/bin/bash", "/bin/sh") if language == "sh" else ("/bin/bash",):
                    with self.subTest(path=path.name, line=line, parser=shell):
                        result = parse_shell(shell, normalized, home)
                        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(Path("/bin/bash").is_file(), "Bash parser unavailable")
    def test_shell_parser_rejects_incomplete_syntax(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertNotEqual(parse_shell("/bin/bash", "if true; then\n", home).returncode, 0)

    def test_storage_named_evidence_pairs_and_resize_schema(self):
        # Source contract only. No oc invocation, API discovery or admission.
        lab = ROOT / "labs/008-persistent-storage-read-only-audit.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "bash"]
        self.assertEqual(len(blocks), 1, "Expected one canonical storage evidence block")
        lines = [shlex.split(line) for line in blocks[0].splitlines() if line.strip()]
        expected = [
            ("persistentvolumeclaims", "persistentvolumeclaim", "claim-name", True),
            ("persistentvolumes", "persistentvolume", "pv-name", False),
            ("storageclasses.storage.k8s.io", "storageclass", "storageclass-name", False),
            ("pods", "pod", "pod-name", True),
            ("volumeattachments.storage.k8s.io", "volumeattachment", "attachment-name", False),
            ("volumesnapshots.snapshot.storage.k8s.io", "volumesnapshot", "snapshot-name", True),
            ("volumesnapshotcontents.snapshot.storage.k8s.io", "volumesnapshotcontent", "content-name", False),
        ]
        self.assertEqual(len(lines), 2 * len(expected))
        projections = {}
        for i, (resource, alias, name, namespaced) in enumerate(expected):
            with self.subTest(resource=resource):
                scope = ["-n", "<namespace>"] if namespaced else []
                self.assertEqual(lines[2*i], ["oc", "auth", "can-i", "get", resource + "/<" + name + ">", *scope])
                read = lines[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", alias, "<" + name + ">", *scope, "-o"])
                self.assertTrue(read[-1].startswith("custom-columns="))
                fields = set(read[-1].removeprefix("custom-columns=").split(","))
                self.assertFalse(any("volumeHandle" in field or "snapshotHandle" in field for field in fields))
                projections[resource] = fields
        pvc = projections["persistentvolumeclaims"]
        self.assertTrue({"REQUEST:.spec.resources.requests.storage",
                         "CAPACITY:.status.capacity.storage",
                         "RESIZE:.status.allocatedResourceStatuses.storage",
                         "MODE:.spec.volumeMode"}.issubset(pvc))
        self.assertIn("UID:.metadata.uid", pvc)
        self.assertTrue({"CLAIM_NS:.spec.claimRef.namespace", "CLAIM:.spec.claimRef.name",
                         "CLAIM_UID:.spec.claimRef.uid"}.issubset(projections["persistentvolumes"]))
        self.assertIn("UID:.metadata.uid", projections["pods"])
        self.assertIn("UID:.metadata.uid", projections["volumesnapshots.snapshot.storage.k8s.io"])
        self.assertTrue({"SNAP_NS:.spec.volumeSnapshotRef.namespace", "SNAP:.spec.volumeSnapshotRef.name",
                         "SNAP_UID:.spec.volumeSnapshotRef.uid"}.issubset(
                             projections["volumesnapshotcontents.snapshot.storage.k8s.io"]))
        self.assertIn("READY:.status.readyToUse", projections["volumesnapshots.snapshot.storage.k8s.io"])
        self.assertIn("POLICY:.spec.deletionPolicy", projections["volumesnapshotcontents.snapshot.storage.k8s.io"])

    def test_network_selected_evidence_pairs_and_fields(self):
        # Source contract only: neither JSONPath execution nor oc authorization.
        lab = ROOT / "labs/009-network-service-route-read-only-audit.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "bash"]
        self.assertEqual(len(blocks), 1)
        lines = [shlex.split(line) for line in blocks[0].splitlines() if line.strip()]
        scope = ["-n", "<project>"]
        expected = [
            ("get", "services/<service-name>", ["service", "<service-name>"], [],
             (".spec.selector", ".spec.publishNotReadyAddresses", ".spec.ports[*]",
              ".protocol", ".port", ".targetPort")),
            ("list", "endpointslices.discovery.k8s.io", ["endpointslices.discovery.k8s.io"],
             ["-l", "kubernetes.io/service-name=<service-name>"],
             (".items[*]", ".ports[*]", ".protocol", ".port", ".endpoints[*]",
              ".addresses", ".conditions.ready", ".conditions.serving", ".conditions.terminating",
              ".targetRef.kind", ".targetRef.namespace", ".targetRef.name", ".targetRef.uid")),
            ("get", "routes.route.openshift.io/<route-name>", ["routes.route.openshift.io", "<route-name>"], [],
             (".spec.host", ".spec.port.targetPort", ".spec.tls.termination",
              ".spec.tls.insecureEdgeTerminationPolicy", ".spec.to.name", ".spec.to.weight",
              ".spec.alternateBackends[*]", ".status.ingress[*]", ".routerName",
              ".routerCanonicalHostname", ".conditions[*]", ".type", ".status", ".reason")),
        ]
        self.assertEqual(len(lines), 2 * len(expected))
        for i, (verb, resource, read, filters, fields) in enumerate(expected):
            with self.subTest(resource=resource):
                self.assertEqual(lines[2*i], ["oc", "auth", "can-i", verb, resource, *scope])
                command = lines[2*i+1]
                self.assertEqual(command[:-1], ["oc", "get", *read, *scope, *filters, "-o"])
                self.assertTrue(command[-1].startswith("jsonpath="))
                for field in fields:
                    self.assertIn("{" + field + "}" if "[*]" not in field else "{range " + field + "}", command[-1])
                self.assertEqual(command[-1].count("{range "), command[-1].count("{end}"))
                if resource.startswith("routes."):
                    self.assertNotRegex(command[-1], r"\.spec\.tls(?:\}|\.(?:key|certificate|caCertificate|destinationCACertificate)\})")

    def test_named_network_and_security_optional_projections(self):
        # Static exact scope and output contracts, not native oc execution.
        network = ROOT / "chapters/009-ovn-kubernetes-services-routes-and-ingress.md"
        security = ROOT / "runbooks/rbac-scc-serviceaccount-access-triage.md"
        blocks = {p: [body for path, _, lang, body in examples()
                      if path == p and lang in {"bash", "sh"} and marker in body]
                  for p, marker in [(network, "ingresscontrollers.operator.openshift.io"),
                                    (security, "clusterrolebindings.rbac.authorization.k8s.io")]}
        for p, bodies in blocks.items():
            self.assertEqual(len(bodies), 1, str(p))
        n = [shlex.split(row) for row in blocks[network][0].splitlines() if row.strip()]
        self.assertEqual(n[:2], [
            ["oc", "auth", "can-i", "get", "network.config.openshift.io/cluster"],
            ["oc", "get", "network.config.openshift.io", "cluster", "-o",
             "custom-columns=CONFIGURED:.spec.networkType,OBSERVED:.status.networkType"]])
        self.assertEqual(n[2], ["oc", "auth", "can-i", "get",
                               "ingresscontrollers.operator.openshift.io/<controller-name>",
                               "-n", "openshift-ingress-operator"])
        self.assertEqual(n[3][:-1], ["oc", "get", "ingresscontrollers.operator.openshift.io",
                                    "<controller-name>", "-n", "openshift-ingress-operator", "-o"])
        self.assertEqual(set(re.findall(r"\{(?:range )?(\.[^}]+)\}", n[3][-1])),
                         {".metadata.name", ".metadata.generation", ".status.observedGeneration",
                          ".spec.replicas", ".status.availableReplicas",
                          ".spec.domain", ".status.domain", ".spec.endpointPublishingStrategy.type",
                          ".status.endpointPublishingStrategy.type",
                          ".status.conditions[*]", ".type", ".status", ".reason", ".lastTransitionTime"})
        self.assertEqual(len(n), 4)
        r = [shlex.split(row) for row in blocks[security][0].splitlines() if row.strip()]
        self.assertEqual(r, [
            ["oc", "auth", "can-i", "get", "clusterrolebindings.rbac.authorization.k8s.io/<binding-name>"],
            ["oc", "get", "clusterrolebindings.rbac.authorization.k8s.io", "<binding-name>", "-o",
             "custom-columns=NAME:.metadata.name,UID:.metadata.uid,ROLE_KIND:.roleRef.kind,ROLE:.roleRef.name"],
            ["oc", "auth", "can-i", "get", "securitycontextconstraints.security.openshift.io/<scc-name>"],
            ["oc", "get", "securitycontextconstraints.security.openshift.io", "<scc-name>", "-o",
             "custom-columns=NAME:.metadata.name,PRIORITY:.priority,PRIVILEGED:.allowPrivilegedContainer,HOSTNETWORK:.allowHostNetwork,HOSTPID:.allowHostPID,HOSTIPC:.allowHostIPC,HOSTDIR:.allowHostDirVolumePlugin,UID_STRATEGY:.runAsUser.type,SELINUX_STRATEGY:.seLinuxContext.type,DROP_CAPS:.requiredDropCapabilities[*],SECCOMP:.seccompProfiles[*],USERNS:.userNamespaceLevel"],
            ["oc", "auth", "can-i", "use", "securitycontextconstraints.security.openshift.io/<scc-name>", "-n", "<namespace>"]])
        for number in ("009", "011"):
            for path in (ROOT / "labs").glob(number + "-*.md"):
                self.assertNotRegex(path.read_text(encoding="utf-8"),
                                    r"`oc get (?:clusterversion version|clusteroperator(?:s| <operator-name>)?)`")

    def test_olm_machineconfig_named_scopes_and_fields(self):
        # Static contract only: no JSONPath renderer, oc authorization or API calls.
        lab = ROOT / "labs/011-olm-machineconfig-read-only-audit.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "bash"]
        self.assertEqual(len(blocks), 1)
        lines = [shlex.split(line) for line in blocks[0].splitlines() if line.strip()]
        conditions = {".status.conditions[*]", ".type", ".status", ".reason"}
        v1_conditions = conditions | {".observedGeneration"}
        expected = [
            ("subscriptions.operators.coreos.com", "subscription-name", "operator-namespace",
             {".spec.name", ".spec.channel", ".spec.installPlanApproval", ".status.currentCSV",
              ".status.installedCSV", ".status.installPlanRef.name", ".status.installPlanRef.namespace",
              ".spec.source", ".spec.sourceNamespace"} | conditions),
            ("clusterserviceversions.operators.coreos.com", "csv-name", "operator-namespace",
             {".spec.version", ".status.phase", ".status.reason", r".metadata.annotations.olm\.targetNamespaces"}),
            ("installplans.operators.coreos.com", "installplan-name", "plan-namespace",
             {".spec.approval", ".spec.approved", ".spec.clusterServiceVersionNames",
              ".status.phase"} | conditions),
            ("catalogsources.operators.coreos.com", "catalog-source-name", "catalog-namespace",
             {".status.connectionState.lastObservedState"}),
            ("clusterextensions.olm.operatorframework.io", "extension-name", None,
             {".metadata.generation", ".spec.namespace", ".spec.serviceAccount.name",
              ".spec.source.sourceType", ".spec.source.catalog.packageName",
              ".spec.source.catalog.channels", ".spec.source.catalog.version",
              ".spec.source.catalog.upgradeConstraintPolicy", ".status.install.bundle.version"} | v1_conditions),
            ("clustercatalogs.olm.operatorframework.io", "cluster-catalog-name", None,
             {".metadata.generation", ".spec.availabilityMode"} | v1_conditions),
            ("machineconfigpools.machineconfiguration.openshift.io", "pool-name", None,
             {".metadata.generation", ".status.observedGeneration", ".spec.paused",
              ".spec.maxUnavailable", ".spec.configuration.name", ".status.configuration.name",
              ".status.machineCount", ".status.updatedMachineCount", ".status.readyMachineCount",
              ".status.unavailableMachineCount", ".status.degradedMachineCount"} | conditions),
            ("nodes", "node-name", None,
             {r".metadata.annotations.machineconfiguration\.openshift\.io/currentConfig",
              r".metadata.annotations.machineconfiguration\.openshift\.io/desiredConfig",
              r".metadata.annotations.machineconfiguration\.openshift\.io/state",
              ".spec.unschedulable"} | conditions),
        ]
        self.assertEqual(len(lines), 2 * len(expected))
        for i, (resource, name, namespace, fields) in enumerate(expected):
            with self.subTest(resource=resource):
                scope = ["-n", "<" + namespace + ">"] if namespace else []
                self.assertEqual(lines[2*i], ["oc", "auth", "can-i", "get",
                                             resource + "/<" + name + ">", *scope])
                query = lines[2*i+1]
                self.assertEqual(query[:-1], ["oc", "get", resource, "<" + name + ">", *scope, "-o"])
                self.assertTrue(query[-1].startswith("jsonpath="))
                # Exact allowlisted field references, avoiding whole CRs, raw
                # condition messages, embedded manifests, and credentials.
                self.assertEqual(set(re.findall(r"\{(?:range )?(\.[^{}]+)\}", query[-1])), fields)
                self.assertEqual(query[-1].count("{range "), query[-1].count("{end}"))

    def test_monitoring_selected_evidence_pairs_and_bounded_logs(self):
        # Source contract: does not execute oc, render JSONPath or query metrics.
        lab = ROOT / "labs/012-observability-read-only-evidence.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "bash"]
        self.assertEqual(len(blocks), 1)
        lines = [shlex.split(line) for line in blocks[0].splitlines() if line.strip()]
        ns = ["-n", "<namespace>"]
        platform = ["-n", "openshift-monitoring"]
        pairs = [
            ("get", "clusterversions.config.openshift.io/version", ["clusterversion", "version"], [],
             (".status.desired.version",)),
            ("get", "clusteroperators.config.openshift.io/monitoring", ["clusteroperator", "monitoring"], [],
             (".status.conditions[*]", ".type", ".status", ".reason")),
            ("list", "pods", ["pods"], platform,
             (".metadata.name", ".status.containerStatuses[*].ready", ".status.containerStatuses[*].restartCount")),
            ("get", "pods/<pod-name>", ["pod", "<pod-name>"], ns,
             (".metadata.uid", ".status.containerStatuses[*].name", ".status.containerStatuses[*].ready")),
            ("list", "events.events.k8s.io", ["events.events.k8s.io"], ns,
             (".regarding.uid", ".eventTime", ".series.lastObservedTime", ".series.count",
              ".deprecatedLastTimestamp", ".deprecatedCount", ".reason", ".type")),
            ("get", "servicemonitors.monitoring.coreos.com/<monitor-name>",
             ["servicemonitors.monitoring.coreos.com", "<monitor-name>"], ns,
             (".spec.selector", ".spec.endpoints[*].port", ".spec.endpoints[*].path", ".spec.endpoints[*].scheme")),
            ("get", "services/<service-name>", ["service", "<service-name>"], ns,
             (".metadata.labels", ".spec.ports[*].name", ".spec.ports[*].targetPort")),
        ]
        self.assertEqual(len(lines), 2 * len(pairs) + 2)
        for i, (verb, resource, target, scope, fields) in enumerate(pairs):
            with self.subTest(resource=resource):
                self.assertEqual(lines[2*i], ["oc", "auth", "can-i", verb, resource, *scope])
                read = lines[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", *target, *scope, "-o"])
                output = read[-1]
                self.assertTrue(output.startswith(("custom-columns=", "jsonpath=")))
                for field in fields:
                    self.assertIn(field, output)
                self.assertNotRegex(output, r"\.(?:note|message|authorization|bearerToken|basicAuth|tlsConfig|env|volumes)\b")
        self.assertEqual(lines[-2], ["oc", "auth", "can-i", "get", "pods/<pod-name>", "--subresource=log", *ns])
        self.assertEqual(lines[-1], ["oc", "logs", "pod/<pod-name>", *ns, "-c", "<container-name>",
                                     "--since=10m", "--tail=100", "--limit-bytes=32768", "--timestamps=true"])

    def test_capacity_exact_scopes_and_reconciliation_fields(self):
        # Source-only contract. No live oc, API discovery, metrics or JSONPath execution.
        lab = ROOT / "labs/013-capacity-pressure-read-only-audit.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "sh"]
        self.assertEqual(len(blocks), 3)
        lines = [shlex.split(line) for body in blocks
                 for line in body.splitlines() if line.strip()]
        project = ["-n", "<project>"]
        machine = ["-n", "<machine-api-project>"]
        pairs = [
            ("get", "nodes/<node-name>", ["node", "<node-name>"], [], [],
             (".status.allocatable.cpu", ".status.allocatable.memory", ".status.allocatable.ephemeral-storage",
              ".status.allocatable.pods", ".spec.unschedulable", ".status.conditions[*]")),
            ("list", "pods", ["pods"], project, ["--field-selector=status.phase=Pending"],
             (".spec.nodeName", ".status.phase")),
            ("get", "pods/<pod-name>", ["pod", "<pod-name>"], project, [],
             (".metadata.uid", ".spec.nodeName", ".spec.overhead", ".spec.resources.requests",
              ".spec.containers[*]", ".resources.requests", ".resources.limits",
              ".spec.initContainers[*]", ".restartPolicy", ".status.conditions[*]")),
            ("list", "events.events.k8s.io", ["events.events.k8s.io"], project, [],
             (".regarding.uid", ".eventTime", ".series.lastObservedTime", ".deprecatedLastTimestamp", ".reason")),
            ("get", "poddisruptionbudgets.policy/<pdb-name>", ["poddisruptionbudgets.policy", "<pdb-name>"], project, [],
             (".metadata.generation", ".status.observedGeneration", ".status.disruptionsAllowed",
              ".status.currentHealthy", ".status.desiredHealthy", ".status.expectedPods")),
            ("get", "horizontalpodautoscalers.autoscaling/<hpa-name>", ["horizontalpodautoscalers.v2.autoscaling", "<hpa-name>"], project, [],
             (".metadata.generation", ".status.observedGeneration", ".spec.scaleTargetRef.apiVersion", ".spec.scaleTargetRef.kind",
              ".spec.scaleTargetRef.name", ".spec.minReplicas", ".spec.maxReplicas", ".status.currentReplicas",
              ".status.desiredReplicas", ".spec.metrics[*]", ".status.currentMetrics[*]", ".resource.target.averageUtilization",
              ".containerResource.target.averageUtilization", ".resource.current.averageUtilization",
              ".containerResource.current.averageUtilization", ".status.lastScaleTime",
              ".spec.behavior.scaleDown.stabilizationWindowSeconds", ".status.conditions[*]")),
            ("get", "deployments.apps/<deployment-name>", ["deployment", "<deployment-name>"], project, [],
             (".metadata.generation", ".status.observedGeneration", ".spec.replicas", ".status.readyReplicas",
              ".status.availableReplicas")),
            ("get", "nodes.metrics.k8s.io/<node-name>", ["nodes.metrics.k8s.io", "<node-name>"], [], [],
             (".timestamp", ".window", ".usage.cpu", ".usage.memory")),
            ("get", "pods.metrics.k8s.io/<pod-name>", ["pods.metrics.k8s.io", "<pod-name>"], project, [],
             (".timestamp", ".window", ".containers[*]", ".usage.cpu", ".usage.memory")),
            ("get", "clusterautoscalers.autoscaling.openshift.io/<cluster-autoscaler>",
             ["clusterautoscalers.autoscaling.openshift.io", "<cluster-autoscaler>"], [], [],
             (".spec.resourceLimits.maxNodesTotal", ".spec.resourceLimits.cores.max", ".spec.resourceLimits.memory.max",
              ".spec.podPriorityThreshold", ".spec.scaleDown.enabled", ".spec.scaleDown.cordonNodeBeforeTerminating",
              ".spec.scaleDown.utilizationThreshold", ".spec.scaleDown.unneededTime")),
            ("get", "machineautoscalers.autoscaling.openshift.io/<machine-autoscaler>",
             ["machineautoscalers.autoscaling.openshift.io", "<machine-autoscaler>"], machine, [],
             (".spec.minReplicas", ".spec.maxReplicas", ".spec.scaleTargetRef.apiVersion",
              ".spec.scaleTargetRef.kind", ".spec.scaleTargetRef.name")),
            ("get", "machinesets.machine.openshift.io/<machineset-name>", ["machinesets.machine.openshift.io", "<machineset-name>"], machine, [],
             (".metadata.generation", ".status.observedGeneration", ".spec.replicas", ".status.replicas",
              ".status.readyReplicas", ".status.availableReplicas")),
        ]
        self.assertEqual(len(lines), 2 * len(pairs))
        for i, (verb, resource, target, scope, filters, fields) in enumerate(pairs):
            with self.subTest(resource=resource):
                self.assertEqual(lines[2*i], ["oc", "auth", "can-i", verb, resource, *scope])
                read = lines[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", *target, *scope, *filters, "-o"])
                output = read[-1]
                self.assertTrue(output.startswith(("custom-columns=", "jsonpath=")))
                for field in fields:
                    self.assertIn(field, output)
                if output.startswith("jsonpath="):
                    self.assertEqual(output.count("{range "), output.count("{end}"))
                self.assertNotRegex(output, r"\.(?:message|note|providerSpec|addresses|env|volumes|annotations)\b")

    def test_upgrade_scope_and_selected_evidence(self):
        # Source-only contract; neither oc nor JSONPath rendering is executed.
        lab = ROOT / "labs/014-upgrade-read-only-preflight.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "sh"]
        self.assertEqual(len(blocks), 2)
        commands = [shlex.split(line) for body in blocks
                    for line in body.splitlines() if line.strip()]
        ns = ["-n", "<project>"]
        pairs = [
            ("get", "clusterversions.config.openshift.io/version",
             ["clusterversions.config.openshift.io", "version"], [], "jsonpath=",
             {".metadata.generation", ".status.observedGeneration", ".spec.channel",
              ".spec.desiredUpdate.version", ".spec.desiredUpdate.image",
              ".status.desired.version", ".status.desired.image", ".status.history[*]",
              ".version", ".image", ".state", ".verified", ".startedTime", ".completionTime",
              ".status.conditions[*]", ".type", ".status", ".reason", ".lastTransitionTime",
              ".status.availableUpdates[*]", ".status.conditionalUpdates[*]",
              ".release.version", ".release.image", ".conditions[*]", ".risks[*]", ".name"}),
            ("list", "clusteroperators.config.openshift.io", ["clusteroperators.config.openshift.io"],
             [], "jsonpath=", {".items[*]", ".metadata.name", ".status.conditions[*]",
                                 ".type", ".status", ".reason", ".lastTransitionTime"}),
            ("list", "machineconfigpools.machineconfiguration.openshift.io",
             ["machineconfigpools.machineconfiguration.openshift.io"], [], "jsonpath=",
             {".items[*]", ".metadata.name", ".metadata.generation", ".status.observedGeneration",
              ".spec.paused", ".spec.configuration.name", ".status.configuration.name",
              ".status.machineCount", ".status.readyMachineCount", ".status.updatedMachineCount",
              ".status.degradedMachineCount", ".status.unavailableMachineCount",
              ".status.conditions[*]", ".type", ".status", ".reason"}),
            ("list", "nodes", ["nodes"], [], "jsonpath=",
             {".items[*]", ".metadata.name", ".status.nodeInfo.kubeletVersion", ".spec.unschedulable",
              ".status.conditions[*]", ".type", ".status", ".reason"}),
            ("list", "pods", ["pods"], ns, "custom-columns=",
             {".metadata.name", ".spec.nodeName", ".status.phase",
              ".status.containerStatuses[*].ready", ".status.containerStatuses[*].restartCount"}),
            ("list", "poddisruptionbudgets.policy", ["poddisruptionbudgets.policy"], ns, "custom-columns=",
             {".metadata.name", ".metadata.generation", ".status.observedGeneration",
              ".status.disruptionsAllowed", ".status.currentHealthy", ".status.desiredHealthy",
              ".status.expectedPods"}),
            ("list", "events.events.k8s.io", ["events.events.k8s.io"], ns, "custom-columns=",
             {".regarding.uid", ".eventTime", ".series.lastObservedTime",
              ".deprecatedLastTimestamp", ".reason", ".type"}),
        ]
        self.assertEqual(len(commands), 2 * len(pairs))
        for i, (verb, resource, target, scope, mode, fields) in enumerate(pairs):
            with self.subTest(resource=resource):
                self.assertEqual(commands[2*i], ["oc", "auth", "can-i", verb, resource, *scope])
                read = commands[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", *target, *scope, "-o"])
                output = read[-1]
                self.assertTrue(output.startswith(mode))
                if mode == "jsonpath=":
                    actual = set(re.findall(r"\{(?:range )?(\.[^{}]+)\}", output))
                    self.assertEqual(output.count("{range "), output.count("{end}"))
                else:
                    actual = {column.split(":", 1)[1] for column in output[len(mode):].split(",")}
                self.assertEqual(actual, fields)
        cv = commands[1][-1]
        # The nested ranges must keep risk and recommendation rows attached to
        # their parent release, not zip separate arrays from multiple reads.
        self.assertRegex(cv, r"\{range \.status\.conditionalUpdates\[\*\]\}.*"
                             r"\{\.release\.version\}.*\{\.release\.image\}.*"
                             r"\{range \.conditions\[\*\]\}.*\{end\}.*"
                             r"\{range \.risks\[\*\]\}.*\{end\}\{end\}$")

    def test_incident_scope_and_selected_evidence(self):
        # Source-only contract, not live authorization or JSONPath rendering.
        lab = ROOT / "labs/016-incident-read-only-triage.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "sh"]
        self.assertEqual(len(blocks), 4)
        self.assertEqual([shlex.split(line) for line in blocks[0].splitlines()],
                         [["oc", "config", "current-context"],
                          ["oc", "config", "view", "--minify", "-o",
                           "jsonpath={.clusters[0].cluster.server}"]])
        self.assertEqual([shlex.split(line) for line in blocks[1].splitlines()],
                         [["oc", "whoami"], ["oc", "version"]])
        commands = [shlex.split(line) for body in blocks[2:]
                    for line in body.splitlines() if line.strip()]
        ns = ["-n", "example-project"]
        pairs = [
            ("get", "clusteroperators.config.openshift.io/example-operator",
             ["clusteroperators.config.openshift.io", "example-operator"], [], "jsonpath=",
             {".metadata.name", ".status.conditions[*]", ".type", ".status",
              ".reason", ".lastTransitionTime"}),
            ("get", "machineconfigpools.machineconfiguration.openshift.io/example-pool",
             ["machineconfigpools.machineconfiguration.openshift.io", "example-pool"], [],
             "custom-columns=", {".metadata.generation", ".status.observedGeneration",
              ".spec.paused", ".spec.configuration.name", ".status.configuration.name",
              ".status.machineCount", ".status.readyMachineCount", ".status.updatedMachineCount",
              ".status.degradedMachineCount", ".status.unavailableMachineCount"}),
            ("get", "nodes/example-node", ["nodes", "example-node"], [], "jsonpath=",
             {".metadata.name", ".spec.unschedulable", ".status.conditions[*]", ".type",
              ".status", ".reason", ".lastHeartbeatTime", ".lastTransitionTime"}),
            ("get", "leases.coordination.k8s.io/example-node",
             ["leases.coordination.k8s.io", "example-node"], ["-n", "kube-node-lease"],
             "custom-columns=", {".metadata.name", ".spec.renewTime", ".spec.leaseDurationSeconds"}),
            ("list", "pods", ["pods"], ns, "custom-columns=",
             {".metadata.name", ".metadata.uid", ".spec.nodeName", ".status.phase",
              ".status.containerStatuses[*].ready", ".status.containerStatuses[*].restartCount"}),
            ("get", "pods/example-pod", ["pods", "example-pod"], ns, "jsonpath=",
             {".metadata.uid", ".spec.nodeName", ".status.phase", ".status.conditions[*]",
              ".type", ".status", ".reason", ".lastTransitionTime", ".status.initContainerStatuses[*]",
              ".name", ".ready", ".restartCount", ".state.waiting.reason", ".state.terminated.reason",
              ".status.containerStatuses[*]", ".lastState.terminated.exitCode",
              ".lastState.terminated.reason"}),
            ("list", "events.events.k8s.io", ["events.events.k8s.io"], ns, "custom-columns=",
             {".regarding.uid", ".regarding.kind", ".eventTime", ".series.lastObservedTime",
              ".series.count", ".deprecatedLastTimestamp", ".deprecatedCount", ".reason", ".type"}),
        ]
        self.assertEqual(len(commands), 2 * len(pairs))
        for i, (verb, resource, target, scope, mode, fields) in enumerate(pairs):
            with self.subTest(resource=resource):
                self.assertEqual(commands[2*i], ["oc", "auth", "can-i", verb, resource, *scope])
                read = commands[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", *target, *scope, "-o"])
                output = read[-1]
                self.assertTrue(output.startswith(mode))
                if mode == "jsonpath=":
                    actual = set(re.findall(r"\{(?:range )?(\.[^{}]+)\}", output))
                    self.assertEqual(output.count("{range "), output.count("{end}"))
                else:
                    actual = {column.split(":", 1)[1] for column in output[len(mode):].split(",")}
                self.assertEqual(actual, fields)
        for target in (
            "014-upgrade-read-only-preflight.md#procedure",
            "009-network-service-route-read-only-audit.md#selected-field-evidence-pairs",
            "008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization",
            "012-observability-read-only-evidence.md",
        ):
            self.assertIn(target, lab.read_text(encoding="utf-8"))

    def test_stateful_scope_and_rollout_evidence(self):
        # Source-only: no oc invocation, JSONPath evaluation or database access.
        lab = ROOT / "labs/017-stateful-ha-read-only-audit.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "sh"]
        self.assertEqual(len(blocks), 4)
        self.assertEqual([shlex.split(line) for line in blocks[0].splitlines()],
                         [["oc", "config", "current-context"],
                          ["oc", "config", "view", "--minify", "-o",
                           "jsonpath={.clusters[0].cluster.server}"]])
        self.assertEqual([shlex.split(line) for line in blocks[1].splitlines()],
                         [["oc", "whoami"], ["oc", "version"]])
        commands = [shlex.split(line) for body in blocks[2:]
                    for line in body.splitlines() if line.strip()]
        ns = ["-n", "example-project"]
        pairs = [
            ("statefulsets.apps", "example-statefulset", ns, "custom-columns=",
             {".metadata.name", ".metadata.uid", ".metadata.generation", ".status.observedGeneration",
              ".spec.replicas", ".status.replicas", ".status.readyReplicas", ".status.availableReplicas",
              ".status.updatedReplicas", ".status.currentRevision", ".status.updateRevision",
              ".spec.updateStrategy.type", ".spec.updateStrategy.rollingUpdate.partition",
              ".spec.updateStrategy.rollingUpdate.maxUnavailable", ".spec.podManagementPolicy",
              ".spec.minReadySeconds", ".spec.ordinals.start",
              ".spec.persistentVolumeClaimRetentionPolicy.whenDeleted",
              ".spec.persistentVolumeClaimRetentionPolicy.whenScaled"}),
            ("poddisruptionbudgets.policy", "example-pdb", ns, "jsonpath=",
             {".metadata.name", ".metadata.generation", ".status.observedGeneration",
              ".status.currentHealthy", ".status.desiredHealthy", ".status.expectedPods",
              ".status.disruptionsAllowed", ".spec.minAvailable", ".spec.maxUnavailable",
              ".spec.unhealthyPodEvictionPolicy", ".spec.selector", ".status.conditions[*]",
              ".type", ".status", ".reason", ".lastTransitionTime"}),
            ("pods", "example-pod", ns, "jsonpath=",
             {".metadata.uid", ".spec.nodeName", ".status.phase",
              r".metadata.annotations.openshift\.io/scc", ".metadata.ownerReferences[*]",
              ".apiVersion", ".kind", ".name", ".uid", ".controller",
              ".status.conditions[*]", ".type", ".status", ".reason"}),
            ("nodes", "example-node", [], "custom-columns=",
             {".metadata.name", r".metadata.labels.topology\.kubernetes\.io/zone",
              r".metadata.labels.topology\.kubernetes\.io/region", ".spec.unschedulable"}),
        ]
        self.assertEqual(len(commands), 2 * len(pairs))
        for i, (resource, name, scope, mode, fields) in enumerate(pairs):
            with self.subTest(resource=resource):
                self.assertEqual(commands[2*i],
                                 ["oc", "auth", "can-i", "get", f"{resource}/{name}", *scope])
                read = commands[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", resource, name, *scope, "-o"])
                output = read[-1]
                self.assertTrue(output.startswith(mode))
                if mode == "jsonpath=":
                    actual = set(re.findall(r"\{(?:range )?(\.[^{}]+)\}", output))
                    self.assertEqual(output.count("{range "), output.count("{end}"))
                else:
                    actual = {column.split(":", 1)[1] for column in output[len(mode):].split(",")}
                self.assertEqual(actual, fields)
        # Keep owner reference fields tied to the same owner row.
        self.assertRegex(commands[5][-1], r"\{range \.metadata\.ownerReferences\[\*\]\}.*"
                         r"\{\.apiVersion\}.*\{\.kind\}.*\{\.name\}.*\{\.uid\}.*"
                         r"\{\.controller\}.*\{end\}")
        for target in (
            "016-incident-read-only-triage.md#project-workload-and-event-follow-up",
            "008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization",
            "013-capacity-pressure-read-only-audit.md",
        ):
            self.assertIn(target, lab.read_text(encoding="utf-8"))

    def test_governance_scope_and_audit_evidence(self):
        # Source contract only; no actual authorization, API, log collection or
        # JSONPath execution. Other domains use their canonical reviewed pairs.
        lab = ROOT / "labs/018-governance-production-acceptance-read-only-audit.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "sh"]
        self.assertEqual(len(blocks), 3)
        self.assertEqual([shlex.split(line) for line in blocks[0].splitlines()],
                         [["oc", "config", "current-context"],
                          ["oc", "config", "view", "--minify", "-o",
                           "jsonpath={.clusters[0].cluster.server}"]])
        self.assertEqual([shlex.split(line) for line in blocks[1].splitlines()],
                         [["oc", "whoami"], ["oc", "version"]])
        commands = [shlex.split(line) for line in blocks[2].splitlines() if line.strip()]
        pairs = [
            ("apiservers.config.openshift.io",
             {".metadata.generation", ".spec.audit.profile",
              ".spec.audit.customRules[*]", ".profile"}),
            ("kubeapiservers.operator.openshift.io",
             {".metadata.generation", ".status.observedGeneration",
              ".status.latestAvailableRevision", ".status.nodeStatuses[*]",
              ".nodeName", ".currentRevision", ".targetRevision",
              ".lastFailedRevision", ".lastFailedReason", ".status.conditions[*]",
              ".type", ".status", ".reason", ".lastTransitionTime"}),
        ]
        self.assertEqual(len(commands), 2 * len(pairs))
        for i, (resource, fields) in enumerate(pairs):
            with self.subTest(resource=resource):
                self.assertEqual(commands[2*i],
                                 ["oc", "auth", "can-i", "get", f"{resource}/cluster"])
                read = commands[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", resource, "cluster", "-o"])
                output = read[-1]
                self.assertTrue(output.startswith("jsonpath="))
                self.assertEqual(output.count("{range "), output.count("{end}"))
                actual = set(re.findall(r"\{(?:range )?(\.[^{}]+)\}", output))
                self.assertEqual(actual, fields)
        # Ordered rules and each node's revisions must stay in their own rows.
        self.assertRegex(commands[1][-1],
                         r"\{range \.spec\.audit\.customRules\[\*\]\}.*\{\.profile\}.*\{end\}$")
        self.assertRegex(commands[3][-1],
                         r"\{range \.status\.nodeStatuses\[\*\]\}.*\{\.nodeName\}.*"
                         r"\{\.currentRevision\}.*\{\.targetRevision\}.*"
                         r"\{\.lastFailedRevision\}.*\{\.lastFailedReason\}.*\{end\}")
        for target in (
            "014-upgrade-read-only-preflight.md#procedure",
            "016-incident-read-only-triage.md#platform-and-compute-follow-up",
            "016-incident-read-only-triage.md#project-workload-and-event-follow-up",
            "008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization",
            "009-network-service-route-read-only-audit.md#selected-field-evidence-pairs",
            "013-capacity-pressure-read-only-audit.md",
            "010-security-rbac-scc-read-only-audit.md#selected-field-evidence-pairs",
            "012-observability-read-only-evidence.md",
            "015-recovery-read-only-readiness-audit.md",
            "017-stateful-ha-read-only-audit.md",
        ):
            self.assertIn(target, lab.read_text(encoding="utf-8"))

    def test_canonical_chapter_editorial_navigation(self):
        # README is the canonical chapter/lab/runbook mapping.
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        mapping = re.findall(
            r"\]\((chapters/(\d{3})-[^)]+\.md)\) \| "
            r"\[[^\]]+\]\((labs/[^)]+\.md)\) \| "
            r"\[[^\]]+\]\((runbooks/[^)]+\.md)\)", readme)
        self.assertEqual([item[1] for item in mapping],
                         [f"{n:03}" for n in range(1, 19)])
        self.assertEqual({chapter for chapter, _, _, _ in mapping},
                         {p.relative_to(ROOT).as_posix()
                          for p in (ROOT / "chapters").rglob("*.md")})
        for directory, mapped in (
            ("labs", [lab for _, _, lab, _ in mapping]),
            ("runbooks", [runbook for _, _, _, runbook in mapping]),
        ):
            # A unique README link is not enough: fail on unlinked duplicates
            # or orphaned canonical files, not just missing mapped targets.
            self.assertEqual(len(set(mapped)), 18)
            self.assertEqual(set(mapped), {
                p.relative_to(ROOT).as_posix()
                for p in (ROOT / directory).rglob("*.md")
            }, directory)
        for chapter, number, lab, runbook in mapping:
            with self.subTest(chapter=chapter):
                source = (ROOT / chapter).read_text(encoding="utf-8")
                header = source.split("\n## ", 1)[0]
                self.assertTrue(header.startswith(f"# Chapter {number} — "))
                self.assertEqual(re.findall(r"^\*\*([^*]+):\*\* .+$", header, re.M),
                                 ["Audience", "Duration", "Baseline", "Status"])
                self.assertIn("OpenShift Container Platform 4.22", header)
                self.assertIn("Educational release; authorized for documentation publication only.", header)
                self.assertIn("real-cluster validation, independent review and production approval pending", header)
                self.assertIn(f"[Lab {number}](../{lab}) · [Runbook](../{runbook}) · "
                              "[Learning path](../README.md)", header)
                self.assertTrue((ROOT / lab).is_file())
                self.assertTrue((ROOT / runbook).is_file())
                self.assertTrue(Path(lab).name.startswith(f"{number}-"))
                self.assertTrue((ROOT / lab).read_text(encoding="utf-8")
                                .startswith(f"# Lab {number} — "))
                self.assertTrue((ROOT / runbook).read_text(encoding="utf-8")
                                .startswith("# Runbook — "))
                self.assertEqual(len(re.findall(r"^## Learning objectives.*$", source, re.M)), 1)
                self.assertEqual(len(re.findall(r"^## References$", source, re.M)), 1)
                self.assertIn("https://docs.redhat.com/en/documentation/openshift_container_platform/4.22",
                              source.split("## References\n", 1)[1])

    def test_foundational_health_and_machine_scoped_examples(self):
        # Source-only: never run oc, and prohibit broad output in the repaired sets.
        for number, runbook, resource, name, namespace, fields in (
            ("001", "cluster-health-triage.md", "clusterversions.config.openshift.io",
             "version", [], "GEN:.metadata.generation,OBSERVED:.status.observedGeneration,DESIRED:.status.desired.version"),
            ("005", "machine-api-node-triage.md", "machines.machine.openshift.io",
             "example-machine", ["-n", "openshift-machine-api"],
             "NAME:.metadata.name,UID:.metadata.uid,PHASE:.status.phase,NODE:.status.nodeRef.name"),
        ):
            chapter, = (ROOT / "chapters").glob(f"{number}-*.md")
            lab, = (ROOT / "labs").glob(f"{number}-*.md")
            paths = {chapter, lab, ROOT / "runbooks" / runbook}
            blocks = [body for path, _, lang, body in examples()
                      if path == chapter and lang == "sh"]
            self.assertEqual(len(blocks), 1)
            self.assertEqual([shlex.split(line) for line in blocks[0].splitlines() if line.strip()],
                             [["oc", "auth", "can-i", "get", f"{resource}/{name}", *namespace],
                              ["oc", "get", resource, name, *namespace,
                               "-o", f"custom-columns={fields}"]])
            for path in paths:
                source = path.read_text(encoding="utf-8")
                self.assertNotRegex(source, r"oc get [^\n`]*(?: --all-namespaces| -A\b| -o (?:wide|yaml|json)\b)")
                self.assertNotRegex(source, r"oc describe [A-Za-z]")
            self.assertIn("#3-read-only-", lab.read_text(encoding="utf-8"))
            self.assertIn("#3-read-only-", (ROOT / "runbooks" / runbook).read_text(encoding="utf-8"))

    def test_repaired_diagnostic_sets_no_broad_reads(self):
        # Source-only regression. Inspect actual command lines, not prose
        # discussing why legacy reads are prohibited. Covers -n before verbs.
        runbooks = {
            "002": "cli-login-context-rbac-triage.md",
            "009": "ovn-service-route-dns-ingress-triage.md",
            "010": "rbac-scc-serviceaccount-access-triage.md",
            "011": "olm-machineconfig-triage.md",
            "003": "node-runtime-and-machineconfigpool-triage.md",
            "004": "clusteroperator-cvo-degraded-triage.md",
            "006": "workload-deployment-triage.md",
            "007": "project-quota-limitrange-triage.md",
            "008": "pvc-csi-storage-triage.md",
        }
        paths = set()
        for number, runbook in runbooks.items():
            paths.update((ROOT / "chapters").glob(f"{number}-*.md"))
            paths.update((ROOT / "labs").glob(f"{number}-*.md"))
            paths.add(ROOT / "runbooks" / runbook)
        self.assertEqual(len(paths), 3 * len(runbooks))
        for path, offset, lang, body in examples():
            if path not in paths or lang not in {"bash", "sh", "powershell"}:
                continue
            for row in body.splitlines():
                if not row.lstrip().startswith("oc "):
                    continue
                args = shlex.split(row)
                with self.subTest(path=path.name, line=offset, command=row):
                    self.assertNotIn("describe", args)
                    self.assertNotIn("-A", args)
                    self.assertNotIn("--all-namespaces", args)
                    self.assertNotIn("--show-labels", args)
                    self.assertFalse(any(a.startswith("--sort-by=") for a in args))
                    for flag in ("-o", "--output"):
                        if flag in args:
                            self.assertNotIn(args[args.index(flag) + 1], {"wide", "yaml", "json"})
                    self.assertFalse(any(a in {"-o=wide", "-o=yaml", "-o=json",
                                               "--output=wide", "--output=yaml", "--output=json"} for a in args))
        for path in paths:
            source = path.read_text(encoding="utf-8")
            self.assertNotRegex(source, r"`oc (?:-n [^`]+? )?describe ")
            self.assertNotRegex(source, r"`oc (?:-n [^`]+? )?get [^`\n]+ -o (?:wide|yaml|json)`")

    def test_node_runtime_named_projection(self):
        chapter = ROOT / "chapters/003-ocp-control-plane-rhcos-crio-and-nodes.md"
        blocks = [body for path, _, lang, body in examples() if path == chapter and lang == "sh"]
        self.assertEqual(len(blocks), 1)
        self.assertEqual([shlex.split(line) for line in blocks[0].splitlines() if line.strip()],
                         [["oc", "auth", "can-i", "get", "nodes/example-node"],
                          ["oc", "get", "nodes", "example-node", "-o",
                           "custom-columns=NAME:.metadata.name,OS:.status.nodeInfo.osImage,RUNTIME:.status.nodeInfo.containerRuntimeVersion,KUBELET:.status.nodeInfo.kubeletVersion,KERNEL:.status.nodeInfo.kernelVersion"]])

    def test_project_quota_scoped_projection_pairs(self):
        lab = ROOT / "labs/007-project-quota-and-limitrange-audit.md"
        lines = [shlex.split(line) for path, _, lang, body in examples()
                 if path == lab and lang == "sh" for line in body.splitlines() if line.strip()]
        expected = [
            ("get", "namespaces", "example-project", [],
             "custom-columns=NAME:.metadata.name,UID:.metadata.uid,PHASE:.status.phase"),
            ("list", "resourcequotas", "", ["-n", "example-project"],
             "custom-columns=NAME:.metadata.name,DESIRED:.spec.hard,HARD:.status.hard,USED:.status.used,SCOPES:.spec.scopes[*],SCOPE_NAMES:.spec.scopeSelector.matchExpressions[*].scopeName"),
            ("list", "limitranges", "", ["-n", "example-project"],
             None),
            ("list", "networkpolicies.networking.k8s.io", "", ["-n", "example-project"],
             "custom-columns=NAME:.metadata.name,TYPES:.spec.policyTypes[*]"),
            ("list", "appliedclusterresourcequotas.quota.openshift.io", "", ["-n", "example-project"],
             "custom-columns=NAME:.metadata.name"),
            ("get", "appliedclusterresourcequotas.quota.openshift.io", "example-shared-quota", ["-n", "example-project"],
             "custom-columns=NAME:.metadata.name,HARD:.status.total.hard,USED:.status.total.used"),
        ]
        self.assertEqual(len(lines), 2 * len(expected))
        for i, (verb, resource, name, scope, projection) in enumerate(expected):
            with self.subTest(resource=resource, verb=verb):
                target = f"{resource}/{name}" if name else resource
                self.assertEqual(lines[2*i], ["oc", "auth", "can-i", verb, target, *scope])
                read = lines[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", resource, *([name] if name else []), *scope, "-o"])
                if projection is not None:
                    self.assertEqual(read[-1], projection)
                else:
                    self.assertTrue(read[-1].startswith("jsonpath={range .items[*]}"))
                    self.assertEqual(set(re.findall(r"{(\.[^{}]+)}", read[-1])),
                                     {".metadata.name", ".type", ".min", ".max", ".default",
                                      ".defaultRequest", ".maxLimitRequestRatio"})
                self.assertNotIn(".status.namespaces", read[-1])
                self.assertNotIn(".spec.selector", read[-1])

    def test_disposable_workload_selected_read_pairs(self):
        lab = ROOT / "labs/006-disposable-deployment-lifecycle.md"
        blocks = [body for path, _, lang, body in examples()
                  if path == lab and lang == "bash" and
                  "custom-columns=UID:.metadata.uid,GEN:" in body]
        self.assertEqual(len(blocks), 1)
        lines = [shlex.split(line) for line in blocks[0].splitlines() if line.strip()]
        spec = [("get", "deployments.apps", "ocp-lab-006", []),
                ("list", "replicasets.apps", "", ["-l", "app.kubernetes.io/name=ocp-lab-006"]),
                ("list", "pods", "", ["-l", "app.kubernetes.io/name=ocp-lab-006"]),
                ("get", "services", "ocp-lab-006", []),
                ("list", "events.events.k8s.io", "", [])]
        self.assertEqual(len(lines), 2 * len(spec))
        for i, (verb, resource, name, flags) in enumerate(spec):
            with self.subTest(resource=resource):
                target = f"{resource}/{name}" if name else resource
                self.assertEqual(lines[2*i], ["oc", "auth", "can-i", verb, target, "-n", "$LAB_NS"])
                read = lines[2*i+1]
                self.assertEqual(read[:-1], ["oc", "get", resource, *([name] if name else []),
                                             "-n", "$LAB_NS", *flags, "-o"])
                self.assertTrue(read[-1].startswith("custom-columns="))
                self.assertNotIn(".message", read[-1])
                self.assertNotIn(".note", read[-1])
                self.assertNotIn(".spec.template", read[-1])
                self.assertNotIn(".env", read[-1])

    def test_rbac_powershell_interpolation_and_scope(self):
        # Source guard, not a substitute for native PowerShell execution.
        source = next(body for path, _, lang, body in examples()
                      if path.name == "rbac-scc-serviceaccount-access-triage.md" and lang == "powershell")
        self.assertIn("$ErrorActionPreference = 'Stop'", source)
        self.assertIn('$AuthExit = $LASTEXITCODE', source)
        self.assertIn('$Allowed -isnot [string] -or $Allowed -cne "yes"', source)
        self.assertIn('oc auth can-i get "pods/$Pod" -n $Ns', source)
        self.assertIn('oc get pod $Pod -n $Ns', source)
        self.assertNotIn('oc describe pod', source)
        self.assertNotIn('$Resource:', source)

    def test_rbac_named_evidence_pairs(self):
        # Match scopes and selected fields in both published shell variants.
        lab = ROOT / "labs/010-security-rbac-scc-read-only-audit.md"
        blocks = {language: body for path, _, language, body in examples()
                  if path == lab and language in ("bash", "powershell")}
        self.assertEqual(set(blocks), {"bash", "powershell"})
        projections = {}
        for language, body in blocks.items():
            ns, dep, pod, sa = (("$NS", "$DEPLOY", "$POD", "$SA") if language == "bash"
                                else ("$Namespace", "$Deployment", "$Pod", "$ServiceAccount"))
            expected = [
                ("get", "deployments.apps/" + dep, ["deployment", dep, "-n", ns],
                 (".spec.template.spec.serviceAccountName", ".spec.template.spec.automountServiceAccountToken",
                  "openshift\\.io/required-scc", ".spec.template.spec.hostUsers")),
                ("get", "pods/" + pod, ["pod", pod, "-n", ns],
                 (".spec.serviceAccountName", ".spec.automountServiceAccountToken",
                  "openshift\\.io/scc", "openshift\\.io/required-scc", ".spec.hostUsers",
                  "serviceAccountToken.audience")),
                ("get", "serviceaccounts/" + sa, ["serviceaccount", sa, "-n", ns],
                 (".automountServiceAccountToken",)),
                ("get", "namespaces/" + ns, ["namespace", ns],
                 ("pod-security\\.kubernetes\\.io/enforce",
                  "pod-security\\.kubernetes\\.io/enforce-version",
                  "pod-security\\.kubernetes\\.io/warn", "pod-security\\.kubernetes\\.io/audit",
                  "security\\.openshift\\.io/scc\\.podSecurityLabelSync")),
                ("list", "rolebindings.rbac.authorization.k8s.io",
                 ["rolebindings.rbac.authorization.k8s.io", "-n", ns], (".roleRef.kind", ".roleRef.name")),
            ]
            commands = [shlex.split(line) for line in body.splitlines() if line.startswith("oc ")]
            self.assertEqual(len(commands), 2 * len(expected))
            projections[language] = []
            for i, (verb, resource, read, fields) in enumerate(expected):
                scope = [] if resource.startswith("namespaces/") else ["-n", ns]
                self.assertEqual(commands[2*i], ["oc", "auth", "can-i", verb, resource] + scope)
                self.assertEqual(commands[2*i+1][:-1], ["oc", "get"] + read + ["-o"])
                projection = commands[2*i+1][-1]
                self.assertTrue(projection.startswith("custom-columns="))
                for field in fields:
                    self.assertIn(field, projection)
                self.assertNotRegex(projection, r"\\.secrets|\\.env|\\.data|\\.token(?:,|$)")
                projections[language].append(projection)
        self.assertEqual(projections["bash"], projections["powershell"])

    @unittest.skipUnless(Path("/bin/bash").is_file(), "Bash unavailable")
    def test_rbac_named_pod_mock_gate(self):
        # Only the pinned Bash block and a synthetic oc executable are run.
        # No inherited environment, kubeconfig, network, or real oc in PATH.
        source = next(body for path, _, lang, body in examples()
                      if path.name == "rbac-scc-serviceaccount-access-triage.md" and lang == "bash")
        mock = """#!/bin/sh
case "$*" in
  'auth can-i get pods/your-pod -n your-namespace')
    printf '%s\\n' auth >> "$MOCK_LOG"
    printf '%s\\n' "$MOCK_ANSWER"
    exit "$MOCK_AUTH_EXIT";;
  'get pod your-pod -n your-namespace -o custom-columns='*)
    printf '%s\\n' read >> "$MOCK_LOG"
    exit "$MOCK_READ_EXIT";;
  *) printf '%s\\n' unexpected >> "$MOCK_LOG"; exit 99;;
esac
"""
        cases = [
            ("yes", 0, 0, 0, ["auth", "read"]),
            ("no", 1, 0, 1, ["auth"]),
            ("no", 0, 0, 1, ["auth"]),
            ("yes", 1, 0, 1, ["auth"]),
            ("yes extra", 0, 0, 1, ["auth"]),
            ("yes\n", 0, 0, 1, ["auth"]),
            ("yes\nno", 0, 0, 1, ["auth"]),
            ("yes", 0, 1, 1, ["auth", "read"]),
        ]
        for answer, auth_rc, read_rc, expected_rc, expected_calls in cases:
            with self.subTest(answer=answer, auth_rc=auth_rc, read_rc=read_rc):
                with tempfile.TemporaryDirectory(prefix="ocp-ch010-mock-") as home:
                    exe = Path(home) / "oc"
                    log = Path(home) / "calls"
                    exe.write_text(mock)
                    exe.chmod(0o700)
                    result = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", source],
                                            cwd=home, capture_output=True, text=True, timeout=10,
                                            env={"PATH": home, "HOME": home, "LANG": "C",
                                                 "MOCK_LOG": str(log), "MOCK_ANSWER": answer,
                                                 "MOCK_AUTH_EXIT": str(auth_rc), "MOCK_READ_EXIT": str(read_rc)})
                    self.assertEqual(result.returncode, expected_rc, result.stderr)
                    self.assertEqual(log.read_text().splitlines(), expected_calls)

    def test_powershell_environment_windows_allowlist(self):
        with tempfile.TemporaryDirectory() as home:
            parent = {"systemroot": r"C:\Windows", "PATH": "unsafe-parent",
                      "USERPROFILE": "real-user", "KUBECONFIG": "sentinel",
                      "AWS_SECRET_ACCESS_KEY": "sentinel", "HTTP_PROXY": "sentinel"}
            if os.name == "nt":
                parent["systemroot"] = os.environ["SystemRoot"]
            pwsh = Path(home) / "pwsh.exe"
            env = powershell_test_environment(home, pwsh, windows=True, parent=parent)
            self.assertEqual(env["SystemRoot"], parent["systemroot"])
            self.assertEqual(env["PSModulePath"], str(pwsh.parent.resolve() / "Modules"))
            for name in ("PATH", "HOME", "USERPROFILE", "TMPDIR", "TMP", "TEMP",
                         "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME",
                         "XDG_DATA_HOME", "XDG_CACHE_HOME"):
                self.assertEqual(env[name], str(Path(home).resolve()))
            self.assertTrue(set(env).isdisjoint({"KUBECONFIG", "AWS_SECRET_ACCESS_KEY",
                                                "HTTP_PROXY"}))
            self.assertEqual(set(env) - {"SystemRoot"},
                             set(powershell_test_environment(home, pwsh, windows=False,
                                                             parent=parent)))

    def test_powershell_environment_rejects_missing_or_relative_systemroot(self):
        with tempfile.TemporaryDirectory() as home:
            for parent in ({}, {"SystemRoot": ""}, {"SystemRoot": "relative"}):
                with self.subTest(parent=parent):
                    with self.assertRaisesRegex(RuntimeError, "SystemRoot"):
                        powershell_test_environment(home, Path(home) / "pwsh.exe",
                                                    windows=True, parent=parent)

    def test_powershell_environment_child_does_not_inherit_sentinels(self):
        # This executes only a fixed local Python probe, not PowerShell or oc.
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as home:
            with patch.dict(os.environ, {"KUBECONFIG": "synthetic",
                                         "AZURE_CLIENT_SECRET": "synthetic",
                                         "HTTPS_PROXY": "synthetic"}):
                env = powershell_test_environment(home, Path(home) / "pwsh")
                result = subprocess.run(
                    [sys.executable, "-I", "-S", "-c",
                     "import os; assert not any(k in os.environ for k in "
                     "('KUBECONFIG','AZURE_CLIENT_SECRET','HTTPS_PROXY')); "
                     "assert os.environ['HOME'] == os.environ['USERPROFILE']"],
                    env=env, cwd=home, capture_output=True, encoding="utf-8",
                    timeout=10, check=False,
                )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(env["PATH"], str(Path(home).resolve()))

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 parser unavailable")
    def test_powershell_template_syntax(self):
        # The only executed script is this fixed parser driver. The Markdown
        # examples are read as strings and NEVER invoked.
        pwsh = str(Path(shutil.which("pwsh")).resolve())
        driver = (
            "$ErrorActionPreference = 'Stop'; "
            "$source = [IO.File]::ReadAllText($env:EXAMPLE_SOURCE); "
            "$tokens = $null; $errors = $null; "
            "$null = [System.Management.Automation.Language.Parser]::ParseInput("
            "$source,[ref]$tokens,[ref]$errors); "
            "if ($errors.Count -gt 0) { "
            "$errors | ForEach-Object { [Console]::Error.WriteLine($_.ErrorId) }; exit 2 }; exit 0"
        )
        with tempfile.TemporaryDirectory(prefix="ocp-ps-parser-") as home:
            source_path = Path(home) / "parse-only.txt"
            env = powershell_test_environment(home, pwsh)
            env["EXAMPLE_SOURCE"] = str(source_path)

            def parse(body):
                source_path.write_text(body, encoding="utf-8")
                return subprocess.run(
                    [pwsh, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", driver],
                    env=env, cwd=home, capture_output=True, encoding="utf-8", timeout=30,
                    check=False,
                )

            # Both controls must pass before any template is counted as parsed.
            self.assertEqual(parse('Write-Output "example"').returncode, 0)
            self.assertEqual(parse('if (').returncode, 2)
            blocks = [(p, n, body) for p, n, lang, body in examples() if lang == "powershell"]
            self.assertTrue(blocks, "No PowerShell examples discovered")
            for path, line, body in blocks:
                with self.subTest(path=path.name, line=line):
                    normalized = PLACEHOLDER.sub(lambda m: "example-" + m[1], body)
                    result = parse(normalized)
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_json_examples(self):
        found = [json.loads(body) for _, _, lang, body in examples() if lang == "json"]
        self.assertTrue(found)
        for obj in found:
            self.assertIsInstance(obj, dict)


@unittest.skipIf(yaml is None, "PyYAML unavailable; manifest checks not run")
class ExampleManifestContracts(unittest.TestCase):
    def test_duplicate_key_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate YAML key"):
            yaml.load("spec:\n  x: 1\n  x: 2\n", Loader=UniqueKeyLoader)

    def test_manifest_inventory(self):
        objects = manifests()
        expected = {
            ("Deployment", "ocp-lab-006"): "apps/v1",
            ("Service", "ocp-lab-006"): "v1",
            ("ResourceQuota", "training-compute-budget"): "v1",
            ("LimitRange", "training-container-bounds"): "v1",
            ("Role", "training-deployment-reader"): "rbac.authorization.k8s.io/v1",
            ("RoleBinding", "training-deployment-reader"): "rbac.authorization.k8s.io/v1",
        }
        self.assertEqual(set(objects), set(expected))
        for key, version in expected.items():
            with self.subTest(manifest=key):
                self.assertEqual(objects[key]["apiVersion"], version)
                # Namespace is selected by the separately approved command.
                self.assertNotIn("namespace", objects[key]["metadata"])

    def test_disposable_workload_security_and_routing(self):
        objects = manifests()
        deployment = objects["Deployment", "ocp-lab-006"]["spec"]
        service = objects["Service", "ocp-lab-006"]["spec"]
        pod = deployment["template"]["spec"]
        labels = deployment["template"]["metadata"]["labels"]
        self.assertEqual(deployment["selector"]["matchLabels"], labels)
        self.assertEqual(service["selector"], labels)
        self.assertEqual(service["type"], "ClusterIP")
        self.assertIs(pod["automountServiceAccountToken"], False)
        self.assertIs(pod.get("hostUsers"), False, "restricted-v3 template requires hostUsers: false")
        self.assertIs(pod["securityContext"]["runAsNonRoot"], True)
        self.assertEqual(pod["securityContext"]["seccompProfile"]["type"], "RuntimeDefault")
        for key in ("hostNetwork", "hostPID", "hostIPC"):
            self.assertFalse(pod.get(key, False))
        self.assertFalse(any("hostPath" in volume for volume in pod.get("volumes", [])))
        container, = pod["containers"]
        security = container["securityContext"]
        self.assertIs(security["allowPrivilegeEscalation"], False)
        self.assertFalse(security.get("privileged", False))
        self.assertEqual(security["capabilities"]["drop"], ["ALL"])
        self.assertFalse(security["capabilities"].get("add"))
        # The teaching image is deliberately non-deployable before approval.
        self.assertTrue(container["image"].endswith("@sha256:REPLACE_WITH_APPROVED_DIGEST"))
        port, = container["ports"]
        self.assertEqual(service["ports"][0]["targetPort"], port["containerPort"])
        self.assertEqual(container["readinessProbe"]["httpGet"]["port"], port["containerPort"])

    def test_role_binding_least_privilege(self):
        objects = manifests()
        role = objects["Role", "training-deployment-reader"]
        binding = objects["RoleBinding", "training-deployment-reader"]
        self.assertEqual(role["rules"], [
            {"apiGroups": ["apps"], "resources": ["deployments"], "verbs": ["get", "list"]}
        ])
        self.assertEqual(binding["roleRef"], {
            "apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": role["metadata"]["name"]
        })
        self.assertEqual(binding["subjects"], [
            {"kind": "ServiceAccount", "name": "app-reader", "namespace": "training-project"}
        ])

    def test_quota_and_limitrange_teaching_contract(self):
        objects = manifests()
        quota = objects["ResourceQuota", "training-compute-budget"]["spec"]["hard"]
        self.assertEqual(quota, {"requests.cpu": "2", "requests.memory": "4Gi",
                                 "limits.cpu": "4", "limits.memory": "8Gi", "pods": "10"})
        bounds, = objects["LimitRange", "training-container-bounds"]["spec"]["limits"]
        # Literal values underpin the Lab 007 admission reasoning; not a
        # general-purpose Kubernetes resource.Quantity parser.
        self.assertEqual(bounds, {"type": "Container", "min": {"cpu": "50m", "memory": "64Mi"},
                                  "max": {"cpu": "1", "memory": "1Gi"},
                                  "defaultRequest": {"cpu": "100m", "memory": "128Mi"},
                                  "default": {"cpu": "500m", "memory": "512Mi"}})


if __name__ == "__main__":
    unittest.main()
