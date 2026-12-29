"""Offline regression checks for the specific GitLab examples in Chapters 002–010.

Requires Python 3.11+ and PyYAML. Only the equality expressions and literal
ownership paths used by these fixtures are supported. No lesson code runs.
"""
from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[1] / "gitops"
EVENTS = [
    ("merge_request_event", "", "false"),
    ("push", "main", "true"),
    ("push", "main", "false"),
    ("push", "feature", "false"),
    ("push", "", "true"),  # tag
    ("schedule", "main", "true"),
    ("web", "main", "true"),
    ("api", "main", "true"),
    ("parent_pipeline", "main", "true"),
]


def require(value, detail):
    if not value:
        raise ValueError(detail)


def decide(rules, event):
    source, branch, protected = event
    values = {"CI_PIPELINE_SOURCE": source, "CI_COMMIT_BRANCH": branch,
              "CI_COMMIT_REF_PROTECTED": protected, "CI_DEFAULT_BRANCH": "main"}
    for rule in rules:
        require(set(rule) <= {"if", "when"}, rule)
        matches = True
        if "if" in rule:
            for term in rule["if"].split(" && "):
                match = re.fullmatch(r'\$(\w+) == (?:\$(\w+)|"([^"]*)")', term)
                require(match, term)
                name, other, literal = match.groups()
                expected = values[other] if other else literal
                matches &= values[name] == expected
        if matches:
            return rule.get("when", "on_success")
    return "never"


def ownership(text):
    # One root-relative file or directory and one group per entry.
    section = None
    rules = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            require(re.fullmatch(r"\[\w+\]", line), line)
            section = line[1:-1]
            continue
        require(section and re.fullmatch(r"/[\w./-]+\s+@[\w/-]+", line), line)
        prefix, group = line.split()
        rules.setdefault(section, []).append((prefix, group))

    def required(path):
        owners = {}
        for name, entries in rules.items():
            for prefix, group in entries:
                if path == prefix or (prefix.endswith("/") and path.startswith(prefix)):
                    owners[name] = group
        return owners

    return required


def main():
    counts = {"normal": 0, "manual": 0, "package": 0}
    paths = 0
    for chapter in range(2, 11):
        file, = ROOT.glob(f"*/{chapter:03}-*.md")
        source = file.read_text(encoding="utf8")
        for block in re.findall(r"^```yaml\n(.*?)^```$", source, re.S | re.M):
            data = yaml.safe_load(block)
            if "workflow" in data:
                rules, kind = data["workflow"]["rules"], "normal"
            elif chapter == 2:
                rules, kind = data["validate_docs"]["rules"], "normal"
            elif chapter == 3:
                rules, kind = data["rules"], "package"
            elif chapter == 4:
                job = data["release_metadata"]
                require(job["allow_failure"] is False, job)
                rules, kind = job["rules"], "manual"
            else:
                require(chapter == 10 and data.get("applicationName") == "demo-app", data)
                continue
            counts[kind] += 1
            for index, event in enumerate(EVENTS):
                if kind == "manual":
                    expected = "manual" if index == 1 else "never"
                else:
                    allowed = (1, 2) if kind == "package" else (0, 1, 2)
                    expected = "on_success" if index in allowed else "never"
                require(decide(rules, event) == expected, (chapter, event, rules))
        for block in re.findall(r"^```text\n(\[Platform\]\n.*?)^```$", source, re.S | re.M):
            resolve = ownership(block)
            platform = {"Platform": "@platform-reviewers"}
            cases = {"/CODEOWNERS": platform, "/.gitlab-ci.yml": platform, "/README.md": {}}
            if "[Production]" in block:
                cases.update({"/environments/dev/app.yaml": platform,
                              "/environments/prod/app.yaml": dict(platform, Production="@release-approvers"),
                              "/argocd/projects/demo.yaml": platform})
            else:
                cases["/security/check.py"] = {"Security": "@security-reviewers"}
            for path, expected in cases.items():
                require(resolve(path) == expected, (chapter, path, expected))
                paths += 1
    require(counts == {"normal": 10, "package": 1, "manual": 1}, counts)
    require(paths == 20, paths)
    print(sum(counts.values()) * len(EVENTS), "event decisions and", paths, "ownership paths passed")


if __name__ == "__main__":
    main()
