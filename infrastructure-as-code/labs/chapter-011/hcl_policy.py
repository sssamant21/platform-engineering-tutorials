"""Small style checks for the lab's simple native HCL subset."""
import re
import sys
from pathlib import Path

REQUIRED = ("versions.tf", "variables.tf", "main.tf", "outputs.tf")
SECRET = re.compile(r'(?i)^(?:password|secret|access_key|secret_key|api_token)$')
TOKEN = re.compile(
    r'"(?:[^"\\]|\\.)*"|#[^\n]*|//[^\n]*|/\*.*?\*/|[\w-]+|[^\s]', re.S
)


def inspect_source(name, text):
    errors = []
    tokens = [t for t in TOKEN.findall(text) if not t.startswith(("#", "//", "/*"))]
    tokens += [""] * 3
    depth = variables = 0
    block = None
    typed = version = False
    for i, token in enumerate(tokens[:-3]):
        a, b = tokens[i+1:i+3]
        if depth == 0:
            if token == "variable" and a.startswith('"') and b == "{":
                block = "variable"
                variables += 1
                typed = False
            elif token == "terraform" and a == "{":
                block = "terraform"
        if depth == 1 and a == "=":
            if block == "variable" and token == "type" and b not in ("", "}", "any"):
                typed = True
            if block == "terraform" and token == "required_version" and b.startswith('"') and b[1:-1].strip():
                version = True
        if SECRET.fullmatch(token) and a == "=" and b.startswith('"') and len(b) > 2:
            errors.append(f"{name}: apparent hard-coded credential")
        if token == "{":
            depth += 1
        elif token == "}":
            depth -= 1
            if depth == 0:
                if block == "variable" and not typed:
                    errors.append(f"{name}: untyped variable")
                block = None
    if depth != 0:
        errors.append(f"{name}: unbalanced braces")
    if name == "versions.tf" and not version:
        errors.append("versions.tf: missing required_version")
    if name == "variables.tf" and not variables:
        errors.append("variables.tf: no variables")
    return errors


def validate(root):
    root = Path(root)
    errors = [f"missing {name}" for name in REQUIRED if not (root / name).is_file()]
    for path in sorted(root.glob("*.tf")):
        errors.extend(inspect_source(path.name, path.read_text(encoding="utf-8")))
    return errors


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 hcl_policy.py <root>")
        return 1
    try:
        errors = validate(argv[1])
    except (OSError, UnicodeError):
        print("DENY: unreadable or invalid UTF-8 source")
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: educational HCL source checks only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
