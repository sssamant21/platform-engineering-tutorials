"""Synthetic decisions only. Exercise safe, degraded, and expired recovery evidence."""

from capstone_gate import ROOT, read, validate
from delivery import Delivery, STAGES, TARGETS


def simulate(scenario):
    if scenario not in ("healthy", "lag", "fencing", "audit"):
        raise ValueError("unknown exercise")

    def load(name):
        return read((ROOT / name).read_bytes())

    evidence = load("fixtures/safe.json")
    if validate(evidence, load("policy.json")):
        raise RuntimeError("release denied")
    drill = load("fixtures/dr-safe.json")
    d = Delivery()
    for target in TARGETS:
        for stage in STAGES:
            metrics = dict(samples=2000, errors=4, p99_ms=180, lag_minutes=2)
            ready = drill.copy()
            passed = True
            if target == "azure":
                if scenario == "lag" and stage == "health":
                    metrics["lag_minutes"] = 8
                if scenario == "fencing" and stage == "promote":
                    ready["fencing_verified"] = False
                if scenario == "audit" and stage == "audit":
                    passed = False
            try:
                d.advance(
                    target,
                    stage,
                    passed=passed,
                    artifact=evidence["artifact_digest"],
                    approval=target + "-review-01",
                    dr=ready,
                    metrics=metrics,
                )
            except PermissionError:
                return d, (target, stage)
    return d, None


if __name__ == "__main__":
    for scenario in ("healthy", "lag", "fencing", "audit"):
        d, stop = simulate(scenario)
        print(scenario, "promoted", d.promoted, "stop", stop)
