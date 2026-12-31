"""Compare installed Terraform/OpenTofu CLI with an approved manifest."""
import re
import shutil
import subprocess
import sys
from validate_toolchain import VERSION, load_manifest, validate

BANNER = re.compile(rf"(Terraform|OpenTofu) v({VERSION})")
ENGINES = {"terraform": "Terraform", "tofu": "OpenTofu"}


def parse_version(output, engine=None):
    lines = output.splitlines()
    if not lines:
        return None
    match = BANNER.fullmatch(lines[0].strip())
    if not match or (engine is not None and match[1] != ENGINES.get(engine)):
        return None
    if any(re.match(r"(?:Terraform|OpenTofu) v", line.strip()) for line in lines[1:]):
        return None
    return match[2]


def compare(expected, output, engine="terraform"):
    found = parse_version(output, engine)
    return found is not None and found == expected, found


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 check_cli.py toolchain.json")
        return 1
    try:
        data = load_manifest(argv[1])
        if validate(data):
            print("FAIL: invalid manifest. Run validate_toolchain.py for details.")
            return 1
        engine = data["engine"]
        expected = data["cli_version"]
        if engine not in ("terraform", "tofu"):
            raise ValueError("unsupported engine")
        binary = shutil.which(engine)
        if not binary:
            print(f"FAIL: {engine} not found in PATH")
            return 1
        proc = subprocess.run([binary, "version"], capture_output=True, text=True, timeout=10, check=False)
        if proc.returncode != 0:
            print(f"FAIL: {engine} version command returned {proc.returncode}")
            return 1
        match, actual = compare(expected, proc.stdout, engine)
        print(f"{'PASS' if match else 'FAIL'}: {engine} expected={expected} actual={actual or 'unknown'}")
        return 0 if match else 1
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired) as exc:
        print(f"FAIL: {type(exc).__name__}")
        return 1

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
