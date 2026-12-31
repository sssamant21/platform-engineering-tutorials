"""Optional local schema validation using kubernetes-validate."""

from kubernetes_validate import validate
from kube import render

if __name__ == "__main__":
    items = render()["items"]
    for obj in items:
        version = validate(obj, desired_version="1.34.0", strict=True)
        if not str(version).startswith("1.34"):
            raise ValueError("unexpected schema")
    print(len(items), "objects validated against Kubernetes", version)
