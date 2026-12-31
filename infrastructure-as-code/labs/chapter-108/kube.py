"""Render two disposable training namespaces. No Kubernetes API calls."""

import json
from tenant_gate import TENANTS


def objects(tenant):
    if tenant not in TENANTS:
        raise ValueError("unknown tenant")
    ns = tenant + "-stage"

    def item(kind, name, api="v1", **fields):
        meta = dict(name=name)
        if kind != "Namespace":
            meta["namespace"] = ns
        return dict(apiVersion=api, kind=kind, metadata=meta, **fields)

    space = item("Namespace", ns)
    space["metadata"]["labels"] = {
        "pod-security.kubernetes.io/enforce": "restricted",
        "pod-security.kubernetes.io/enforce-version": "v1.34",
    }
    rbac = "rbac.authorization.k8s.io/v1"
    return [
        space,
        item("ServiceAccount", "observer", automountServiceAccountToken=False),
        item("ConfigMap", "status", data=dict(owner=tenant)),
        item(
            "Role",
            "read-status",
            rbac,
            rules=[
                dict(
                    apiGroups=[""],
                    resources=["configmaps"],
                    resourceNames=["status"],
                    verbs=["get"],
                )
            ],
        ),
        item(
            "RoleBinding",
            "read-status",
            rbac,
            subjects=[dict(kind="ServiceAccount", name="observer", namespace=ns)],
            roleRef=dict(
                apiGroup="rbac.authorization.k8s.io", kind="Role", name="read-status"
            ),
        ),
        item(
            "ResourceQuota",
            "budget",
            spec=dict(
                hard={"pods": "8", "requests.cpu": "2", "requests.memory": "4Gi"}
            ),
        ),
        item(
            "NetworkPolicy",
            "deny-by-default",
            "networking.k8s.io/v1",
            spec=dict(podSelector={}, policyTypes=["Ingress", "Egress"]),
        ),
    ]


def render():
    return dict(
        apiVersion="v1", kind="List", items=[obj for t in TENANTS for obj in objects(t)]
    )


if __name__ == "__main__":
    print(json.dumps(render(), indent=2))
