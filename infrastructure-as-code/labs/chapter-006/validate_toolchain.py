"""Local version probes for a trusted workstation and PATH."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Group, display name, fixed argument, version banner, lab minimum.
TOOLS = {
    "git": ("required", "Git", "--version", r"git version ", (0, 0)),
    "python3": ("required", "Python", "--version", r"Python ", (3, 9)),
    "terraform": ("iac_engines", "Terraform", "version", r"Terraform v", (1, 5)),
    "tofu": ("iac_engines", "OpenTofu", "version", r"OpenTofu v", (1, 5)),
    "code": ("optional", "VS Code", "--version", r"", (0, 0)),
    "ansible": ("optional", "Ansible", "--version", r"ansible (?:\[core )?", (0, 0)),
}


def valid(item, group=None):
    if not isinstance(item, dict) or set(item) - {"command", "args", "name"}:
        return False
    cmd = item.get("command")
    if not isinstance(cmd, str) or cmd not in TOOLS:
        return False
    expected, name, arg, _, _ = TOOLS[cmd]
    return ((group is None or group == expected) and item.get("name") == name
            and item.get("args", [arg]) == [arg])


def check_tool(item, which=shutil.which, runner=subprocess.run):
    if not valid(item):
        return False, "invalid version probe"
    cmd = item["command"]
    _, _, arg, prefix, minimum = TOOLS[cmd]
    try:
        binary = sys.executable if cmd == "python3" else which(cmd)
        if not binary:
            return False, "not found in PATH"
        if not Path(binary).is_absolute():
            return False, "expected an absolute executable path"
        result = runner([binary, arg], capture_output=True, text=True, timeout=8, check=False)
        if result.returncode:
            return False, f"version command returned {result.returncode}"
        banner = result.stdout.strip() or result.stderr.strip()
        match = re.match(prefix + r"([0-9]{1,8})[.]([0-9]{1,8})[.]([0-9]{1,8})(?=$|[\s.\]+-])", banner)
        if not match:
            return False, "unrecognized version output"
        if tuple(map(int, match.groups()[:2])) < minimum:
            return False, "below lab minimum"
        return True, ".".join(match.groups())
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
        return False, type(exc).__name__


def audit(manifest, checker=check_tool):
    groups = ("required", "optional", "iac_engines")
    if not isinstance(manifest, dict) or set(manifest) != set(groups):
        return ["expected required, optional and iac_engines groups"], []
    seen = set()
    for group in groups:
        if not isinstance(manifest[group], list):
            return [f"{group} must be a list"], []
        for item in manifest[group]:
            if not valid(item, group) or item["command"] in seen:
                return [f"invalid or duplicate probe in {group}"], []
            seen.add(item["command"])
    if not {"git", "python3"} <= seen or not manifest["iac_engines"]:
        return ["declare Git, Python and at least one IaC engine"], []

    errors, notes = [], []
    engine_ok = False
    for group in groups:
        for item in manifest[group]:
            ok, detail = checker(item)
            status = "PASS" if ok else "WARN"
            if not ok and group == "required":
                status = "FAIL"
                errors.append(f"required tool unavailable: {item['name']}")
            if group == "iac_engines" and ok:
                engine_ok = True
            notes.append((status, item["name"], detail))
    if not engine_ok:
        errors.append("at least one IaC engine (Terraform/OpenTofu) is required")
    return errors, notes


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field")
    return obj


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 validate_toolchain.py workstation-manifest.json")
        return 1
    try:
        manifest = json.loads(Path(argv[1]).read_text(encoding="utf-8"),
                              object_pairs_hook=unique_fields)
    except (OSError, ValueError, RecursionError):
        print("FAIL: unreadable or invalid manifest")
        return 1
    errors, notes = audit(manifest)
    for status, name, detail in notes:
        print(f"{status}: {name}: {detail}")
    for error in errors:
        print(f"FAIL: {error}")
    if errors:
        return 1
    print("PASS: local version probes only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
