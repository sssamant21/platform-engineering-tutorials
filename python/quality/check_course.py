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
    body, heading, reading = lesson.read_text(encoding="utf-8").partition(
        "\n## Official references and further reading\n")
    citations = re.findall(r"\[(\d+)\]\[doc-(\d+)\]", body)
    entries = re.findall(r"^(\d+)\. .+? — \[.+?\]\[doc-(\d+)\]$", reading, re.M)
    definitions = re.findall(r"^\[doc-(\d+)\]: (https://\S+)$", reading, re.M)
    numbers = [str(j + 1) for j in range(len(definitions))]
    require(heading and re.search(r"\(\[\d+\]\[doc-\d+\]", body), lesson)
    require(entries == list(zip(numbers, numbers)) and set(citations) <= set(entries), lesson)
    require([n for n, url in definitions] == numbers, lesson)
    require(len({url for n, url in definitions}) == len(numbers), lesson)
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

# Check the actual footer order, including transitions between parts.
for i, page in enumerate(lessons):
    footer = page.read_text(encoding="utf-8").splitlines()[-1]
    destinations = []
    for token in parser.parse(footer):
        for item in token.children or []:
            if item.type == "link_open":
                name, anchor = urldefrag(item.attrGet("href"))
                destinations.append(((page.parent / name).resolve(), anchor))
    expected = [(index, f"part-{i // 10 + 1}")]
    if i:
        expected.insert(0, (lessons[i - 1], ""))
    following = (lessons[i + 1] if i < 119
                 else page.parent / "community-library" / "README.md")
    expected.append((following, ""))
    require(destinations == expected, f"Wrong chapter navigation in {page}")

# Every Markdown page should be reachable from the course directory.
visited, pending = set(), [index]
while pending:
    page = pending.pop()
    if page not in visited:
        visited.add(page)
        pending.extend(target for target in links[page] if target in links)
require(visited == set(links), f"Orphan pages: {set(links) - visited}")

# Check section locations and account for citations in all review registers.
quality = root / "quality"
parts = set()
locations = set()
section_refs = Counter()
lines = {}
for register in sorted(quality.glob("*.csv")):
    with register.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        part = re.fullmatch(r"File within Part (\d+)", header[2])
        if not part:
            continue
        number = int(part[1])
        require(1 <= number <= 12 and number not in parts, register)
        parts.add(number)
        folder = lessons[(number - 1) * 10].parent
        first = header.index("Source 1")
        for row in reader:
            require(len(row) == len(header) and row[first], (register, reader.line_num))
            chapter, kind, name, line, topic = row[:5]
            target = (folder / name).resolve()
            require(target.is_relative_to(folder) and target.is_file(), target)
            require(chapter in ids and (int(chapter) - 1) // 10 + 1 == number, chapter)
            if kind in ("Lesson", "Lab"):
                pages = lessons if kind == "Lesson" else labs
                require(target == pages[int(chapter) - 1], (register, name, chapter))
            if target not in lines:
                lines[target] = target.read_text(encoding="utf-8").splitlines()
            key = (target, int(line))
            require(key not in locations and 0 < key[1] <= len(lines[target]), key)
            require(topic and topic in lines[target][key[1] - 1], (key, topic))
            locations.add(key)
            section_refs.update(url for url in row[first:] if url)
require(parts == set(range(1, 13)), "Missing part register")
for page in lessons + labs:
    for token in parser.parse(page.read_text(encoding="utf-8")):
        if token.type == "heading_open" and token.tag == "h2":
            require((page, token.map[0] + 1) in locations, (page, token.map))

claim_refs = Counter(row["Official reference"] for row in claims)
with (quality / "source-audit.csv").open(encoding="utf-8", newline="") as stream:
    inventory = list(csv.DictReader(stream))
urls = set(external) | set(claim_refs) | set(section_refs)
require(len(inventory) == len(urls) and {r["URL"] for r in inventory} == urls,
        "Refresh source-audit.csv for missing or duplicate URLs")
for row in inventory:
    url = row["URL"]
    require(url.startswith("https://") and row["Retrieval"] and row["Page or source"], url)
    for field, counts in (("Markdown uses", external), ("Claim references", claim_refs),
                          ("Section references", section_refs)):
        require(int(row[field]) == counts[url], (url, field))
print(f"Verified {len(visited)} reachable pages, {len(locations)} register entries "
      f"and usage counts for {len(urls)} URLs")

# Compare scoped statements and their resolved URLs with the editorial record.
with (quality / "citation-checks.csv").open(encoding="utf-8", newline="") as stream:
    checks = list(csv.DictReader(stream))
record = Counter()
for row in checks:
    require(row["Find in source"].strip(), row)
    record[(row["Chapter"], row["Section"], row["Number"], row["URL"],
            row["Statement"])] += 1
require(set(r["Chapter"] for r in checks) == set(ids), "Missing citation coverage")
for lesson in lessons:
    body, reading = lesson.read_text(encoding="utf-8").split(
        "\n## Official references and further reading\n")
    targets = dict(re.findall(r"^\[doc-(\d+)\]: (https://\S+)$", reading, re.M))
    for section in re.split(r"(?m)(?=^## )", body)[1:]:
        name = section.splitlines()[0][3:].strip()
        for line in section.splitlines():
            start = 0
            for marker in re.finditer(r" \(\[(\d+)\]\[doc-\d+\]\)", line):
                number = marker[1]
                key = (lesson.name[:3], name, number, targets[number],
                       line[start:marker.start()].strip())
                require(record[key] > 0, key)
                record[key] -= 1
                start = marker.end()
require(not any(record.values()), "Unmatched entries in citation-checks.csv")
print(f"Matched {len(checks)} inline statements with the citation register")
