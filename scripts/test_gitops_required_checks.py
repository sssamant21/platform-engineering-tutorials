"""Offline checks of trusted Chapters 001–010. Run in an isolated Linux checkout."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import yaml
from check_gitops_examples import ROOT, blocks


def examples(n, language):
    chapter, = ROOT.glob(f"*/{n:03}-*.md")
    return [body for _, kind, body in blocks(chapter) if kind == language]


def one(n, fragment):
    body, = [s for s in examples(n, "bash") if fragment in s]
    return body


def write(path, contents):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(contents, encoding="utf-8")


def run(body, ok=True, **extra):
    env = dict(PATH=os.environ["PATH"], HOME=os.getcwd(), GIT_CONFIG_NOSYSTEM="1",
               GIT_ALLOW_PROTOCOL="file", LC_ALL="C", **extra)
    r = subprocess.run(["bash", "-ec", body], capture_output=True, text=True,
                       env=env, timeout=15)
    if (r.returncode == 0) != ok:
        raise AssertionError((body, r.stdout, r.stderr))
    return r.stdout.strip()


def required(n):
    source, test, *rest = examples(n, "python")
    name = "calculator" if n < 8 else "app"
    write("src/__init__.py", "")
    write("tests/__init__.py", "")
    write(f"src/{name}.py", source)
    job = yaml.safe_load(examples(n, "yaml")[-1 if n in (4, 10) else 0])
    command = "\n".join(job["unit_tests"]["script"])
    method = "test_health" if name == "app" else "test_add"
    signature = f"    def {method}(self):"
    if signature not in test:
        raise AssertionError(method)
    failure = signature + '\n        self.fail("fixture")'
    for change in (signature, failure, '    @unittest.skip("fixture")\n' + signature,
                   '    @unittest.expectedFailure\n' + failure,
                   signature.replace(method, "missing")):
        write(f"tests/test_{name}.py", test.replace(signature, change))
        run(command, change == signature)
    if n == 4:
        cmd = "\n".join(job["compile_python"]["script"])
        for ending in (b"", b"\n", b"\r\n", b"\nmode=other", b" ", b"\n\n"):
            Path("config").write_bytes(b"mode=training" + ending)
            run(cmd, ending in (b"", b"\n", b"\r\n"),
                LAB_RELEASE_CHANNEL="development", LAB_CONFIG="config")
    if n == 5:
        _, make, verify = rest
        write("make.py", make)
        write("verify.py", verify)
        identity = dict(CI_PIPELINE_ID="23", CI_COMMIT_SHA="a" * 40)
        run("python make.py && python verify.py", **identity)
        path = Path("dist/release-manifest.json")
        write(path, '{"pipeline_id":"wrong",' + path.read_text()[1:])
        run("python verify.py", False, **identity)


def recover(n):
    branch = {2: "health-documentation", 8: "health-version", 10: "ch010-governance"}[n]
    push = one(n, "git push -u origin revert/" + branch)
    run("git init -q -b main && git config user.name Lab && git config user.email lab@example.invalid")
    write("README.md", "initial")
    if n != 2:
        source, test, *rest = examples(n, "python")
        write("src/app.py", source)
        write("tests/test_app.py", test)
        write("src/__init__.py", "")
        write("tests/__init__.py", "")
        if n == 10:
            write("security/check.py", rest[0])
            write("CODEOWNERS", "fixture")
            write(".gitlab-ci.yml", "fixture")
    run("git add . && git commit -qm baseline && git clone -q --bare . ../origin.git && git remote add origin ../origin.git")
    baseline = run("git rev-parse HEAD")
    run("echo change >> README.md && git commit -qam change")
    target = run("git rev-parse HEAD")
    pull = next(s for s in examples(n, "bash") if "main_tip=" in s)
    guard = "git pull --ff-only origin main" + pull.split("git pull --ff-only origin main", 1)[1].split('test "$main_tip" = "$fetched_tip"', 1)[0] + 'test "$main_tip" = "$fetched_tip"'
    run(guard, False)
    run(f"git switch -qc revert/{branch} && git revert --no-edit HEAD")
    env = dict(baseline=baseline, docs_tip=baseline, target=target)
    for mutation in ("echo extra >> README.md", "git add README.md",
                     "git restore --staged --worktree README.md && touch extra"):
        run(mutation)
        run(push, False, **env)
    if run("git ls-remote --heads origin 'refs/heads/revert/*'"):
        raise AssertionError("Unexpected remote update")
    Path("extra").unlink()
    run(push, **env)


def run_case(n):
    if n == 1:
        create = one(1, "labctl create namespace")
        stub = """labctl() {
    if [[ $1 == create ]]; then
        echo "$3" >> attempts
        [[ $3 != demo-test ]]
    fi
}
"""
        run(stub + create, False)
        if Path("attempts").read_text().splitlines() != ["demo-dev", "demo-test"]:
            raise AssertionError("Continued after denial")
    if n in (3, 4, 5, 8, 10):
        required(n)
    if n == 6:
        scope = {"__name__": "test"}
        exec(examples(n, "python")[0], scope)
        compare = scope["compare_members"]
        row = {"id": 1, "access_level": 20}
        if compare([row], [dict(row, access_level=30)])["different_level"] != [1]:
            raise AssertionError("Expected a grant difference")
        for invalid in ({}, [None], [{}], [row, row], [dict(row, id=True)]):
            try:
                compare(invalid, [])
            except ValueError:
                continue
            raise AssertionError(invalid)
    if n == 7:
        Path("client").mkdir()
        os.chdir("client")
        probe = one(7, "check_training_tag()")
        run("git init -q -b main && git config user.name Lab && git config user.email lab@example.invalid && git commit -qm initial --allow-empty && git clone -q --bare . ../tags.git && git remote add origin ../tags.git")
        run("git --git-dir=../tags.git tag unrelated")
        write("../tags.git/hooks/pre-receive", "#!/bin/sh\nexit 1\n")
        Path("../tags.git/hooks/pre-receive").chmod(0o700)
        output = run(probe, False)
        if "Tag absent" not in output or run("git tag"):
            raise AssertionError("Tag probe cleanup or tag following")
    if n in (9, 10):
        Path("security").mkdir()
        marker = one(n, 'open("xb")')
        run(marker)
        file = Path("security/lab-marker.txt")
        write(file, "preserve")
        run(marker, False)
        if file.read_text() != "preserve":
            raise AssertionError("Marker overwritten")
    if n in (2, 8, 10):
        Path("recovery").mkdir()
        os.chdir("recovery")
        recover(n)


if __name__ == "__main__":
    start = Path.cwd()
    for n in range(1, 11):
        with TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                run_case(n)
                print(f"{n:03} passed")
            finally:
                os.chdir(start)
