"""Run reviewed CI training jobs locally in disposable directories.

Use an isolated, non-root Python 3.12 environment with Bash and PyYAML.
This executes Python and shell examples from the checkout. Review changes
to the lessons first. Temporary workspaces do not provide a sandbox.
"""

import sys
import tempfile
import subprocess
import os
import shutil
import hashlib
import tarfile
import io
import xml.etree.ElementTree as ET
import collections
import json
from pathlib import Path
import re
import yaml
from check_gitops_ci import ROOT, pipelines, needs, examples

F = {int(p.name[:3]): p for p in ROOT.glob("*/[0-9][0-9][0-9]-*.md")}


def blocks(n):
    text = F[n].read_text(encoding="utf8")
    for m in re.finditer(r"^```(\w+)\n(.*?)^```$", text, re.S | re.M):
        yield text[: m.start()].count("\n") + 1, m[1], m[2]


def main():
    if not __debug__ or sys.version_info[:2] != (3, 12) or os.geteuid() == 0:
        raise SystemExit("Use non-root Python 3.12 without -O")
    counts = collections.Counter()
    for n in range(11, 21):
        with tempfile.TemporaryDirectory(dir="/tmp") as t:
            d = Path(t)
            root = d / "repo"
            root.mkdir()

            def put(path, text):
                if Path(path).is_absolute() or ".." in Path(path).parts:
                    raise ValueError(path)
                f = root / path
                f.parent.mkdir(exist_ok=True, parents=True)
                f.write_text(text)

            put("README.md", "demo\n")
            if n in (15, 20):
                put("docs/RUNBOOK.md", "training\n")
            for k, l, s in blocks(n):
                if l == "python":
                    put(
                        re.search(
                            r"`([a-z_/]+\.py)`", F[n].read_text().splitlines()[k - 3]
                        )[1],
                        s,
                    )
                if l == "bash" and "git clone " in s:
                    for name in re.findall(r"\w+/__init__.py", s):
                        put(name, "")
                if l == "yaml" and "workflow:" in s and "parent_pipeline" not in s:
                    put(".gitlab-ci.yml", s)
                if n in (18, 20) and l == "yaml":
                    if (
                        ".parent_rules:" in s
                        or s.startswith(".validation_rules:\n  rules:")
                        and ".python_base:" in s
                    ):
                        put("ci/common.yml", s)
                    if s.startswith("lint:"):
                        put("ci/validation.yml", s)
                    if "parent_pipeline" in s:
                        put("ci/child.yml", s)
            (d / "file").write_text("mode=training\n")
            env = dict(
                PATH=os.environ["PATH"],
                HOME=t,
                CI_COMMIT_SHA="a" * 40,
                CI_PIPELINE_ID="411",
                CI_RUNNER_ID="12345",
                CI_JOB_ID="82",
                CI_PIPELINE_SOURCE="merge_request_event",
                CI_DEFAULT_BRANCH="main",
            )
            if n == 13:
                env.update(
                    LAB_REGION="project-region",
                    LAB_PRIVATE_MARKER="synthetic-test-441",
                    LAB_OVERRIDE="project-level",
                    LAB_CONFIG_FILE=str(d / "file"),
                )

            def run(name, job, good=True, mut=None, override=None, mode="negative"):
                work = d / "job"
                shutil.rmtree(work, ignore_errors=True)
                shutil.copytree(root, work)
                for dep, enabled in needs(job).items():
                    if enabled and (d / dep).exists():
                        shutil.copytree(d / dep, work, dirs_exist_ok=True)
                if mut:
                    mut(work)
                commands = job.get("before_script", []) + job["script"]
                settings = {**job.get("variables", {}), **env, **(override or {})}
                a = subprocess.run(
                    [
                        "bash",
                        "--noprofile",
                        "--norc",
                        "-eo",
                        "pipefail",
                        "-c",
                        "\n".join(commands),
                    ],
                    env=settings,
                    cwd=work,
                    text=True,
                    capture_output=True,
                    timeout=12,
                )
                if (a.returncode == 0) != good:
                    raise ValueError(
                        (n, name, a.returncode, a.stdout[-200:], a.stderr[-300:])
                    )
                assert "synthetic-test-441" not in a.stdout + a.stderr
                counts[mode] += 1
                if (
                    job.get("artifacts", {}).get("reports", {}).get("junit")
                    and name == "unit_tests"
                ):
                    x = ET.parse(work / "reports/junit.xml").getroot()
                    if good:
                        assert len(x.findall("testcase")) == 3
                    else:
                        assert (
                            x.findall(".//failure")
                            or x.findall(".//error")
                            or x.findall(".//skipped")
                        )
                    counts["reports"] += 1
                if good:
                    for path in job.get("artifacts", {}).get("paths", []):
                        if Path(path).is_absolute() or ".." in Path(path).parts:
                            raise ValueError(path)
                        dest = d / name / path
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(work / path, dest)
                return a.stdout

            for child, (cfg, jobs) in enumerate(pipelines(n)):
                if child:
                    env.update(
                        CI_PIPELINE_ID="412", CI_PIPELINE_SOURCE="parent_pipeline"
                    )
                for name, j in jobs.items():
                    if "script" not in j:
                        continue
                    run(name, j, mode="baseline")
                    if name in ("unit_tests", "smoke_tests"):
                        testfile = next((root / "tests").glob("test_*.py")).relative_to(
                            root
                        )
                        for method in ("missing", "skipped", "failure"):

                            def edit(w):
                                f = w / testfile
                                s = f.read_text()
                                r = {
                                    "missing": "    def gone_",
                                    "skipped": '    @unittest.skip("fixture")\n    def test_',
                                    "failure": "    def test_",
                                }[method]
                                if method == "failure":
                                    s = re.sub(
                                        r"(    def test_\w+\(self\).*?:\n)",
                                        r'\1        self.fail("fixture")\n',
                                        s,
                                        count=1,
                                    )
                                else:
                                    s = s.replace("    def test_", r, 1)
                                f.write_text(s)

                            run(name, j, False, edit, mode="test failures")
                    if name in ("runner_info", "runner_environment"):
                        run(name, j, False, override={"CI_RUNNER_ID": "0"})
                    if name in ("policy", "policy_check"):
                        run(name, j, False, lambda w: (w / "README.md").unlink())
                    if name in (
                        "security_check",
                        "security_sentinel",
                        "policy",
                    ) and n in (12, 15, 18, 19, 20):
                        if not (n == 20 and name == "policy"):
                            run(
                                name,
                                j,
                                False,
                                lambda w: (w / "src/bad.py").write_text(
                                    "# DEMO_FORBIDDEN_MARKER_123"
                                ),
                            )
                    if name in ("verify", "child_verify"):
                        run(
                            name,
                            j,
                            False,
                            lambda w: shutil.rmtree(w / "dist"),
                            mode="artifact failures",
                        )
                        run(
                            name,
                            j,
                            False,
                            lambda w: next((w / "dist").glob("*.gz")).write_bytes(
                                b"bad"
                            ),
                            mode="artifact failures",
                        )
                        if n != 11:
                            run(
                                name,
                                j,
                                False,
                                override={"CI_PIPELINE_ID": "411" if child else "412"},
                                mode="artifact failures",
                            )
                            run(
                                name,
                                j,
                                False,
                                override={"CI_COMMIT_SHA": "b" * 40},
                                mode="artifact failures",
                            )
                            run(
                                name,
                                j,
                                False,
                                lambda w: (w / "dist/SHA256SUMS").write_text("changed"),
                                mode="artifact failures",
                            )

                            def mismatch(w):
                                path = w / "dist/demo-app.tar.gz"
                                with tarfile.open(path, "w:gz") as tar:
                                    for f in sorted((w / "src").glob("*.py")):
                                        info = tarfile.TarInfo("src/" + f.name)
                                        info.size = 1
                                        tar.addfile(info, io.BytesIO(b"X"))
                                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                                (w / "dist/SHA256SUMS").write_text(
                                    digest + "  " + path.name + "\n"
                                )
                                m = w / "dist/manifest.json"
                                data = json.loads(m.read_text())
                                data["sha256"] = digest
                                m.write_text(json.dumps(data))

                            run(name, j, False, mismatch, mode="artifact failures")
                    if name == "child_contract":
                        run(
                            name,
                            j,
                            False,
                            lambda w: next(
                                x
                                for x in (w / "src").glob("*.py")
                                if x.name != "__init__.py"
                            ).write_text('raise ValueError("fixture")'),
                        )
                    if name == "docs_check":
                        run(
                            name,
                            j,
                            False,
                            lambda w: (w / "README.md").write_text("  "),
                            mode="advisory",
                        )
                    if name == "check_precedence":
                        for key in (
                            "LAB_CONFIG_FILE",
                            "LAB_REGION",
                            "LAB_OVERRIDE",
                            "LAB_PRIVATE_MARKER",
                            "CI_COMMIT_SHA",
                            "CI_PIPELINE_ID",
                        ):
                            run(name, j, False, override={key: ""})
                        for extra in (
                            "mode=training\n\n",
                            "mode=wrong",
                            "mode=training\r\n",
                            "mode=training",
                        ):
                            (d / "file").write_bytes(extra.encode())
                            run(
                                name,
                                j,
                                extra in ("mode=training\r\n", "mode=training"),
                                mode="file variants",
                            )
                        for snippet in examples(n):
                            if snippet.startswith("check_protected_scope:"):
                                extra = yaml.safe_load(snippet)["check_protected_scope"]
                                for mr in (True, False):
                                    for present in (True, False):
                                        vals = (
                                            {}
                                            if mr
                                            else dict(
                                                CI_PIPELINE_SOURCE="push",
                                                CI_COMMIT_BRANCH="main",
                                                CI_COMMIT_REF_PROTECTED="true",
                                            )
                                        )
                                        if present:
                                            vals["LAB_PROTECTED_ONLY"] = "fixture"
                                        run(
                                            "scope",
                                            extra,
                                            mr != present,
                                            override=vals,
                                            mode="scope checks",
                                        )
                            if snippet.startswith("check_staging_scope:"):
                                for key, v in yaml.safe_load(snippet).items():
                                    for present in (True, False):
                                        run(
                                            "scope",
                                            v,
                                            present == (key == "check_staging_scope"),
                                            override=(
                                                {"LAB_ENV_LABEL": "staging-only"}
                                                if present
                                                else {}
                                            ),
                                            mode="scope checks",
                                        )
            for snippet in examples(n):
                if snippet.startswith(("cache_demo:", "scope_check:")):
                    doc = yaml.safe_load(snippet)
                    if "scope_check" in doc:
                        for value in ("project-level", "job-level"):
                            run(
                                "scope_check",
                                doc["scope_check"],
                                value == "project-level",
                                override={"LAB_OVERRIDE": value},
                                mode="override",
                            )
                    cache = doc.get("cache_demo", doc.get("cache_check"))
                    assert "Marker absent" in run("cache", cache, mode="cache")
                    cachepath = cache["cache"]["paths"][0]
                    shutil.copytree(d / "job" / cachepath, root / cachepath)
                    assert "Marker present" in run("cache", cache, mode="cache")
                if (
                    snippet.startswith("stages: [validate]")
                    and "trusted_identity_example:" in snippet
                ):
                    job = yaml.safe_load(snippet)["trusted_identity_example"]
                    run("presence", job, False, mode="token presence")
                    run(
                        "presence",
                        job,
                        override={"CLOUD_ID_TOKEN": "synthetic"},
                        mode="token presence",
                    )
            print(f"Chapter {n:03} passed")
    print(dict(counts))


if __name__ == "__main__":
    main()
