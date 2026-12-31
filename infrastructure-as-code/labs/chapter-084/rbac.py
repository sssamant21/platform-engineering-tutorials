"""One binding in isolation. Additional grants in a cluster are out of scope."""

EXPECTED = dict(
    namespace="demo-security",
    service_account="app-reader",
    resource="configmaps",
    resource_name="app-settings",
    verbs=["get"],
    cluster_scope=False,
    automount_token=False,
)


def assess(binding):
    if (
        not isinstance(binding, dict)
        or binding.get("cluster_scope") is not False
        or binding.get("automount_token") is not False
        or binding != EXPECTED
    ):
        return ["expected named ConfigMap reader with automount disabled"]
    return []


def permits(binding, *, namespace, subject, verb, resource, name, api_group):
    return not assess(binding) and (
        namespace,
        subject,
        verb,
        resource,
        name,
        api_group,
    ) == (
        "demo-security",
        "system:serviceaccount:demo-security:app-reader",
        "get",
        "configmaps",
        "app-settings",
        "",
    )
