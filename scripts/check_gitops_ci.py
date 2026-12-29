"""Check the specific training pipelines in Chapters 011–020. Never execute lesson code."""

from copy import deepcopy
import re
import tomllib

import yaml

from check_gitops_foundations import ROOT, EVENTS, decide, require


def examples(n):
    (file,) = ROOT.glob(f"*/{n:03}-*.md")
    return re.findall(
        r"^```yaml\n(.*?)^```$", file.read_text(encoding="utf8"), re.M | re.S
    )


def merge(left, right):
    result = deepcopy(left)
    for key, value in right.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def pipelines(n):
    # Resolve only the two local include paths used by the complete labs.
    docs = [yaml.safe_load(s) for s in examples(n) if "!reference" not in s]
    roots = [d for d in docs if "workflow" in d]
    if n == 11:
        roots = [d for d in roots if "verify" in d]
    require(len(roots) == (2 if n in (18, 20) else 1), n)
    files = {}
    if n in (18, 20):
        (files["ci/common.yml"],) = [
            d
            for d in docs
            if ".python_base" in d
            and (".validation_rules" in d or ".parent_rules" in d)
        ]
        (files["ci/validation.yml"],) = [
            d for d in docs if "lint" in d and "policy" in d
        ]
    return [expand(root, files) for root in roots]


def expand(root, files):
    cfg = {}
    for entry in root.get("include", []):
        cfg = merge(cfg, files[entry["local"]])
    cfg = merge(cfg, root)

    def resolve(name, visited=()):
        require(name not in visited, ("inheritance cycle", name))
        job = cfg[name]
        parents = job.get("extends", [])
        result = {}
        for parent in [parents] if isinstance(parents, str) else parents:
            result = merge(result, resolve(parent, visited + (name,)))
        return merge(result, job)

    jobs = {}
    for name in cfg:
        if name.startswith(".") or name in {
            "include",
            "stages",
            "variables",
            "default",
            "workflow",
        }:
            continue
        job = resolve(name)
        if "trigger" not in job:
            for key, value in cfg.get("default", {}).items():
                job.setdefault(key, value)
        job["variables"] = merge(cfg.get("variables", {}), job.get("variables", {}))
        jobs[name] = job
    return cfg, jobs


def needs(job):
    return {x: True for x in job.get("needs", []) if isinstance(x, str)} | {
        x["job"]: x.get("artifacts", True)
        for x in job.get("needs", [])
        if isinstance(x, dict)
    }


def graph(cfg, jobs):
    for name, job in jobs.items():
        stage = cfg["stages"].index(job["stage"])
        require("dependencies" not in job, name)
        for dep in needs(job):
            require(
                dep in jobs and cfg["stages"].index(jobs[dep]["stage"]) < stage,
                (name, dep),
            )
        if "trigger" in job:
            require(
                job["trigger"]
                == {"include": [{"local": "ci/child.yml"}], "strategy": "mirror"},
                name,
            )
        if name in {"verify", "child_verify", "check_metadata"}:
            source = {
                "verify": "package",
                "child_verify": "child_package",
                "check_metadata": "check_precedence",
            }[name]
            require(needs(job).get(source) and jobs[source]["artifacts"]["paths"], name)
    # Every blocking predecessor must reach the terminal job via explicit needs.
    (last,) = [name for name, job in jobs.items() if job["stage"] == cfg["stages"][-1]]
    seen = set()

    def visit(name):
        if name not in seen:
            seen.add(name)
            for dep in needs(jobs[name]):
                visit(dep)

    visit(last)
    require(seen == {name for name in jobs if name != "docs_check"}, seen)
    for name, job in jobs.items():
        require(job.get("allow_failure", False) is (name == "docs_check"), name)


def main():
    total = edges = decisions = 0
    for n in range(11, 21):
        for child, (cfg, jobs) in enumerate(pipelines(n)):
            graph(cfg, jobs)
            total += len(jobs)
            edges += sum(len(needs(j)) for j in jobs.values())
            for event in EVENTS:
                expected = (
                    event[0] == "parent_pipeline"
                    if child
                    else (
                        event[0] == "merge_request_event"
                        or event[:2] == ("push", "main")
                    )
                )
                admitted = decide(cfg["workflow"]["rules"], event) != "never"
                require(admitted == expected, (n, event))
                decisions += 1
                if admitted:
                    for name, job in jobs.items():
                        if "rules" in job:
                            require(
                                decide(job["rules"], event) == "on_success",
                                (n, event, name),
                            )
            if n in (16, 17, 20):
                tag = {16: "training-docker", 17: "ci-training-k8s", 20: "ci-training"}[
                    n
                ]
                for job in jobs.values():
                    if "script" in job:
                        require(
                            job["tags"] == [tag]
                            and "CI_RUNNER_ID" in job["before_script"][0],
                            n,
                        )
    (values,) = [yaml.safe_load(s) for s in examples(17) if s.startswith("gitlabUrl:")]
    rbac = values["rbac"]
    require(rbac["create"] and not rbac["clusterWideAccess"] and rbac["rules"], rbac)
    for rule in rbac["rules"]:
        require(rule["apiGroups"] == [""], rule)
        for key in ("verbs", "resources"):
            require(rule[key] and "*" not in rule[key], rule)
    executor = tomllib.loads(values["runners"]["config"])["runners"][0]["kubernetes"]
    require(
        executor["service_account"] == "ci-training-job"
        and values["serviceAccount"]["name"] == "ci-training-manager",
        executor,
    )
    for key in (
        "privileged",
        "allow_privilege_escalation",
        "automount_service_account_token",
    ):
        require(executor[key] is False, key)
    print(total, "jobs,", edges, "needs edges,", decisions, "workflow cases passed")


if __name__ == "__main__":
    main()
