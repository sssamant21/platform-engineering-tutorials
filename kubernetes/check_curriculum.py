"""Offline Kubernetes curriculum audit. Run with Python 3.12 and the dependencies in QUALITY-AUDIT.md."""
import ast
import copy
import re
import subprocess
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

import kubernetes_validate as kv
import yaml
from markdown_it import MarkdownIt

root = Path(__file__).resolve().parent
parser = MarkdownIt("commonmark").enable("table")
counts = Counter()
urls = set()
chapters = sorted((root / "chapters").glob("*.md"))
files = [root / name for name in ("README.md", "MASTER-PLAN.md", "PROGRESS-TRACKER.md", "QUALITY-AUDIT.md")]
errors = []


def require(ok, detail):
    if not ok:
        errors.append(detail)


def anchors(path):
    for h in re.findall(r"^#{1,6} (.+)$", path.read_text(encoding="utf-8"), re.M):
        yield re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")


def schema(obj, location):
    try:
        kv.validate(obj, "1.34.0", strict=True)
        counts["strict schema"] += 1
    except kv.SchemaNotFoundError:
        counts["outside schema set"] += 1
    except Exception as exc:
        errors.append(f"{location} {str(exc).splitlines()[0]}")


def merge_patch(base, patch):
    # Only the named-container merge used by the two Chapter 039 examples.
    for key, value in patch.items():
        if isinstance(value, dict):
            merge_patch(base.setdefault(key, {}), value)
        elif key == "containers":
            for item in value:
                match, = [c for c in base[key] if c["name"] == item["name"]]
                merge_patch(match, item)
        else:
            base[key] = value


require(len(chapters) == 105, "chapter count")
for path in files + chapters:
    text = path.read_text(encoding="utf-8")
    links = []
    is_chapter = path in chapters
    if is_chapter:
        number = chapters.index(path) + 1
        prefix = f"{number:03}"
        require(path.name.startswith(prefix + "-") and text.startswith("# Chapter " + prefix + " — "), path.name)
        title = text.splitlines()[0][2:]
        for index in files[:2]:
            require(f"[{title}](chapters/{path.name})" in index.read_text(encoding="utf-8"), (index, title))
        require(f"| {prefix} | {(number-1)//5+1} | {title.split(' — ',1)[1]} | " in files[2].read_text(encoding="utf-8"), title)
    require(len(re.findall(r"^\x60\x60\x60", text, re.M)) % 2 == 0, path.name)
    for token in parser.parse(text):
        for child in token.children or []:
            if child.type not in ("link_open", "image"):
                continue
            href = child.attrGet("href") or child.attrGet("src")
            links.append(href)
            if href.startswith("https://"):
                if is_chapter:
                    urls.add(href)
                continue
            name, _, fragment = unquote(href).partition("#")
            target = path.parent / name if name else path
            require(target.is_file() and (not fragment or fragment in anchors(target)), (path.name, href))
            counts["internal links"] += 1
        if token.type != "fence" or not is_chapter:
            continue
        tag, code = token.info.strip(), token.content
        where = f"{path.name} line {token.map[0]+1}"
        counts[tag] += 1
        if tag == "bash":
            subprocess.run(["bash", "-n"], input=code, text=True, check=True)
        if tag == "python":
            ast.parse(code, filename=where)
        if tag != "yaml":
            continue
        for obj in yaml.safe_load_all(code):
            if not isinstance(obj, dict) or not {"kind", "apiVersion"} <= obj.keys():
                counts["other YAML"] += 1
                continue
            if prefix == "039" and obj["kind"] == "Deployment":
                if "selector" in obj["spec"]:
                    base = obj
                else:
                    merged = copy.deepcopy(base)
                    merge_patch(merged, obj)
                    require(merged["spec"]["selector"]["matchLabels"] == merged["spec"]["template"]["metadata"]["labels"], where)
                    obj = merged
                    counts["patches checked with base"] += 1
            schema(obj, where)
    if is_chapter:
        require(any(x.startswith("https://") for x in links), (prefix, "references"))
        require("../README.md" in links, (prefix, "index"))
        for neighbor in (number-2, number):
            if 0 <= neighbor < len(chapters):
                require(chapters[neighbor].name in links, (prefix, "neighbor", neighbor+1))
    if path in files[:3]:
        order = [x for x in links if x.startswith("chapters/")]
        require(order == ["chapters/"+p.name for p in chapters], (path.name, "order"))
    if is_chapter and prefix == "105":
        exercises = re.split(r"^## \d+\. Exercise ", text, flags=re.M)[1:]
        maxima = []
        for i, exercise in enumerate(exercises, 1):
            points = int(re.search(r"\((\d+) points\)", exercise)[1])
            require(points == sum(map(int, re.findall(r"^- \*\*(\d+) point", exercise, re.M))), i)
            maxima.append(points)
        require(len(maxima) == 16 and sum(maxima) == 100, "assessment totals")
        require(tuple(maxima) == ast.literal_eval(re.search(r"^MAXIMA = (.+)", text, re.M)[1]), "calculator limits")
        groups = re.findall(r"^\| [^|]+ \| ([0-9, ]+) \| (\d+) \|$", text, re.M)
        seen = []
        for group, limit in groups:
            ids = list(map(int, group.split(",")))
            seen.extend(ids)
            require(sum(maxima[i-1] for i in ids) == int(limit), group)
        require(len(groups) == 9 and sorted(seen) == list(range(1, 17)), "domain coverage")

print(dict(counts), "distinct chapter URLs", len(urls))
if errors:
    raise SystemExit(str(errors))
print("PASS")
