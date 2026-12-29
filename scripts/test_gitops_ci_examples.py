"""Run selected lesson snippets only from a trusted checkout on isolated Linux."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
from xml.etree import ElementTree as ET
import yaml
from check_gitops_examples import ROOT, blocks


def run(body, ok=True, **overrides):
    env = dict(PATH=os.environ["PATH"], HOME=os.getcwd(), CI_JOB_ID="42",
               CI_COMMIT_SHA="a"*40, CI_PIPELINE_ID="501", CI_RUNNER_ID="12345")
    env.update(overrides)
    result = subprocess.run(["bash", "-ec", body], text=True, capture_output=True,
                            env={k:v for k,v in env.items() if v is not None}, timeout=20)
    if (result.returncode == 0) != ok:
        raise AssertionError((body, result.stdout, result.stderr))


def write(path, data=""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


def script(job):
    return "\n".join(job["script"])


def check(n):
    chapter, = ROOT.glob(f"*/{n:03}-*.md")
    fragments = list(blocks(chapter))
    py = [s for _, lang, s in fragments if lang == "python"]
    configs = [yaml.safe_load(s) for _, lang, s in fragments
               if lang == "yaml" and ("workflow:" in s or "gitlabUrl:" in s)]
    root, = [c for c in configs if "workflow" in c and "merge_request_event" in str(c)
             and any(j in c for j in ("unit_tests", "smoke_tests", "check_metadata"))
             and "stages" in c and "syntax_check" not in c]
    if n == 13:
        write("inspect_config.py", py[0])
        write("file", "mode=training\n")
        env = dict(LAB_OVERRIDE="project-level", LAB_REGION="project-region",
                   LAB_CONFIG_FILE="file", LAB_PRIVATE_MARKER="synthetic",
                   LAB_JOB_SCOPE="global-default")
        command = "python inspect_config.py"
        verify = script(root["check_metadata"])
        run(command, **env)
        run(verify, **env)
        for line in ("Validation incomplete\n", "Synthetic configuration checks passed\n"):
            write("reports/summary.txt", line+"Synthetic configuration checks passed\n")
            run(verify, False, **env)
        for key in ("LAB_PRIVATE_MARKER", "LAB_CONFIG_FILE", "LAB_REGION", "LAB_OVERRIDE"):
            run(command, False, **dict(env, **{key:""}))
            run(verify, False, **env)
        return

    if n in (16,17):
        before = "\n".join(root["default"]["before_script"])
        stub = 'id() { echo 1000; }\n' if n == 17 else ""
        run(stub+before)
        run(stub+before, False, CI_RUNNER_ID="67890")
        run(stub+before, False, CI_JOB_ID="")
        if n == 17:
            run('id() { echo 0; }\n'+before, False)
            values, = [c for c in configs if "gitlabUrl" in c]
            k = tomllib.loads(values["runners"]["config"])["runners"][0]["kubernetes"]
            assert not k["automount_service_account_token"] and not k["privileged"]
            assert k["service_account"] != values["serviceAccount"]["name"]
            assert not values["rbac"]["clusterWideAccess"]
            assert all("*" not in row[k] for row in values["rbac"]["rules"]
                       for k in ("apiGroups","resources","verbs"))
    test, = [s for s in py if "unittest.TestCase" in s]
    method = re.search(r"    def (test_\w+)\(self\):", test)[0]
    module = {11:"calculator",12:"math_service",14:"calculator",15:"service",
              16:"smoke",17:"runner",18:"calculator",19:"service",20:"service"}[n]
    for d in ("src","tests","scripts"):
        write(f"{d}/__init__.py")
    if n not in (16,17):
        write(f"src/{module}.py",py[0])
    if n in (14,15,19,20):
        reporter, = [s for s in py if "ElementTree" in s]
        write("scripts/run_tests.py",reporter)
    unit = script(root["smoke_tests" if n == 16 else "unit_tests"])
    for variant in (method, '    @unittest.skip("fixture")\n'+method,
                    method+'\n        self.fail("fixture")', method.replace('test_', 'removed_'),
                    '    @unittest.expectedFailure\n'+method+'\n        self.fail("fixture")'):
        write(f"tests/test_{module}.py",test.replace(method,variant))
        report = Path("reports/junit.xml")
        report.unlink(missing_ok=True)
        run(unit, variant == method)
        if n in (14,15,19,20):
            xml = ET.parse(report).getroot()
            count = sum(int(xml.get(k, 0)) for k in ("failures", "errors", "skipped"))
            if variant != method:
                assert count > 0
            else:
                assert int(xml.get("tests")) == 3 and count == 0
    if n in (16,17):
        return
    child = n in (18,20)
    if child:
        trigger = root["child_pipeline"]
        assert trigger["trigger"]["strategy"] == "mirror"
        assert {x["job"] for x in trigger["needs"]} == ({"lint","unit_tests","policy"} | ({"security_sentinel"} if n==20 else set()))
        root, = [c for c in configs if "child_verify" in c]
        run(script(root["child_contract"]))
    prefix = "child_" if child else ""
    make = script(root[prefix+"package"])
    gate = root[prefix+"verify"]
    assert gate["needs"] == [{"job":prefix+"package","artifacts":True}]
    verify = script(gate)
    if n != 11:
        write("scripts/package.py",py[-2])
        write("scripts/verify.py",py[-1])
        run(make, False, CI_PIPELINE_ID=None)
        run(make, False, CI_COMMIT_SHA=" ")
    run(make)
    # Copy only declared paths to a clean verification workspace.
    for folder in ("src", "scripts"):
        shutil.copytree(folder, Path("receiver") / folder)
    package = root[prefix+"package"]
    os.chdir("receiver")
    run(verify, False)
    for path in package["artifacts"]["paths"]:
        target = Path(path)
        assert not target.is_absolute() and target.parts[0] == "dist" and ".." not in target.parts
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path("..") / target, target)
    run(verify)
    if n != 11:
        run(verify, False, CI_PIPELINE_ID=None)
        run(verify, False, CI_PIPELINE_ID="500")
        run(verify, False, CI_COMMIT_SHA="b"*40)
        path = Path("dist/manifest.json")
        original = path.read_text()
        for field in ('"commit":"other"', '"pipeline":"other"', '"extra":true'):
            write(path, "{"+field+","+original[1:])
            run(verify, False)
        write(path, original)
    source = Path(f"src/{module}.py")
    source.rename("original")
    source.symlink_to("../original")
    run(verify, False)
    source.unlink()
    source.write_text("different")
    run(verify, False)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cwd = Path.cwd()
    for n in range(11,21):
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                check(n)
                print(f"{n:03} passed")
            finally:
                os.chdir(cwd)
