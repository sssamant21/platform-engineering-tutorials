"""Check the course offline. Requires markdown-it-py and Python 3.12."""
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


for path in sorted(filter(published, root.rglob("*.py"))):
    compile(path.read_bytes(), str(path), "exec")
    files += 1

for path in sorted(filter(published, root.rglob("*.md"))):
    links[path] = []
    tokens = parser.parse(path.read_text(encoding="utf-8"))
    require(sum(t.type == "heading_open" and t.tag == "h1" for t in tokens) == 1, path)
    for token in tokens:
        if token.type == "fence" and token.info.strip() == "python":
            compile(token.content, str(path), "exec")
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
