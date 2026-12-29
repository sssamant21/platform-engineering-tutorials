"""Check the course offline. Requires markdown-it-py and Python 3.12."""
import ast
import csv
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urldefrag

from markdown_it import MarkdownIt

root = Path(__file__).resolve().parents[1]
parser = MarkdownIt("commonmark").enable(["table", "strikethrough"])
external = Counter()
links = {}
blocks = 0
files = 0


def require(ok, message):
    if not ok:
        raise ValueError(message)


def published(path):
    return not any(part.startswith(".") for part in path.relative_to(root).parts)


def check_python(source, path):
    compile(source, str(path), "exec")
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if isinstance(node, (ast.Module, ast.ClassDef)):
            names = [
                item.name for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name.startswith("test_")
            ]
            require(len(names) == len(set(names)), f"Duplicate test in {path}")


for path in sorted(filter(published, root.rglob("*.py"))):
    check_python(path.read_bytes(), path)
    files += 1

for path in sorted(filter(published, root.rglob("*.md"))):
    links[path] = []
    tokens = parser.parse(path.read_text(encoding="utf-8"))
    require(sum(t.type == "heading_open" and t.tag == "h1" for t in tokens) == 1, path)
    for token in tokens:
        if token.type == "fence" and token.info.strip() == "python":
            check_python(token.content, path)
            blocks += 1
        for item in token.children or []:
            if item.type not in ("link_open", "image"):
                continue
            url = item.attrGet("href") or item.attrGet("src")
            if url.startswith("https://"):
                external[url] += 1
                continue
            name, anchor = urldefrag(unquote(url))
            target = (path.parent / name).resolve() if name else path
            require(target.is_relative_to(root) and target.exists(), (path, url))
            if anchor:
                # The course uses simple, unique Part N heading fragments.
                headings = re.findall(r"^#+ (.*)$", target.read_text(encoding="utf-8"), re.M)
                require(anchor in [h.lower().replace(" ", "-") for h in headings], (path, url))
            links[path].append(target)

index = root / "README.md"
lessons = sorted(root.glob("??-*/*.md"))
labs = sorted(root.glob("??-*/labs/*.md"))
require(len(lessons) == len(labs) == 120, "Expected 120 lessons and 120 labs")
for i, (lesson, lab) in enumerate(zip(lessons, labs), 1):
    for page in (lesson, lab):
        require(page.name.startswith(f"{i:03}-") and page in links[index], page)
    require(lab in links[lesson] and lesson in links[lab] and index in links[lesson], lesson)
    if i < len(lessons):
        require(lessons[i] in links[lesson], f"Missing next lesson in {lesson}")

with Path(__file__).with_name("references.csv").open(encoding="utf-8", newline="") as stream:
    recorded = {row["url"]: int(row["uses"]) for row in csv.DictReader(stream)}
require(dict(external) == recorded, "Review changed URLs and update references.csv")
print(f"{len(links)} pages, {sum(map(len, links.values()))} local links, "
      f"{len(external)} distinct references, {external.total()} citations")
print(f"Compiled {files} Python files and {blocks} Python blocks")

# Check coverage of the recorded review. Running this does not refresh the evidence.
with Path(__file__).with_name("claims.csv").open(encoding="utf-8", newline="") as stream:
    claims = list(csv.DictReader(stream))
with Path(__file__).with_name("lab-results.csv").open(encoding="utf-8", newline="") as stream:
    results = list(csv.DictReader(stream))
ids = [p.name[:3] for p in lessons]
require([row["Chapter"] for row in results] == ids, "Missing or duplicate lab result")
for scope in ("Example", "Boundary or procedure"):
    require([r["Chapter"] for r in claims if r["Scope"] == scope] == ids, scope)
for row in claims:
    require(row["Chapter"] in ids and row["Official reference"].startswith("https://")
            and row["Find in source"] and row["Checked behavior or caveat"], row)
print(f"Recorded evidence for {len(claims)} claims and {len(results)} lab suites")
