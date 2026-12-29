"""Execute selected unit-test pairs from trusted Chapters 001–030 in temporary trees."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from check_gitops_examples import blocks


def run(n, module, source, tests, fixtures):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)

        def write(path, body):
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")

        if module:
            write(module.replace(".", "/") + ".py", source)
        if module == "policy.evaluate":
            write("policy/environments.json", fixtures[0])
            if n == 24:
                write("evidence/release-approved.json", fixtures[1])
            else:
                write("evidence/approved.json", fixtures[1])
                write("evidence/rejected.json", fixtures[2])
        write("tests/test_lesson.py", tests)
        result = subprocess.run(
            [sys.executable, "-E", "-s", "-m", "unittest", "discover", "-s", "tests"],
            cwd=root, env={"CI_JOB_ID": "1234", "HOME": tmp},
            text=True, capture_output=True, timeout=25,
        )
        count = re.search(r"Ran ([1-9][0-9]*) tests? in", result.stderr)
        if result.returncode or not count or "skipped=" in result.stderr:
            raise RuntimeError(f"Chapter {n:03} {module}\n{result.stderr}")
        return int(count[1])


def main():
    track = Path(__file__).resolve().parents[1] / "gitops"
    suites = cases = 0
    for n in range(1, 31):
        path, = track.glob(f"*/{n:03}-*.md")
        fragments = list(blocks(path))
        fixtures = [s for _, lang, s in fragments if lang == "json"]
        previous = ""
        for _, lang, snippet in fragments:
            if lang != "python":
                continue
            if "unittest.TestCase" in snippet:
                match = re.search(r"^from ((?:src|policy)\.\w+) import", snippet, re.M)
                module = match[1] if match else None
                cases += run(n, module, previous, snippet, fixtures)
                suites += 1
            previous = snippet
    if suites != 20:
        raise RuntimeError(f"Review changed suite inventory ({suites})")
    print(f"{suites} suites, {cases} tests passed")


if __name__ == "__main__":
    main()
