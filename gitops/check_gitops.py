"""Offline checks for the GitOps track. Run with Python 3.11+, Pandoc 3, Bash, lxml and PyYAML."""
import ast
import collections
import csv
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

from lxml import html
import yaml

def check_yaml_keys(node, visited):
    # Inspect the original mapping before PyYAML can overwrite a repeated key.
    # Visit aliased nodes once and leave merge semantics to the YAML processor.
    if node is None or id(node) in visited:
        return
    visited.add(id(node))
    if isinstance(node, yaml.MappingNode):
        keys = set()
        for key, value in node.value:
            if isinstance(key, yaml.ScalarNode):
                identity = key.tag, key.value
                if identity in keys:
                    raise ValueError(f"Duplicate YAML key {key.value!r} at block line {key.start_mark.line + 1}")
                keys.add(identity)
            check_yaml_keys(value, visited)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            check_yaml_keys(item, visited)


ROOT = Path(__file__).resolve().parent
if not __debug__:
    raise RuntimeError("Run without -O so assertions remain enabled")
index = ROOT / "README.md"
tracker = ROOT / "VALIDATION.md"
rows = re.findall(r"^\| \[(\d{3})\]\((.*?)\) \| Reviewed and corrected \|", tracker.read_text(encoding="utf8"), re.M)
assert [int(n) for n, _ in rows] == list(range(1, 101))
paths = {int(n): ROOT / path for n, path in rows}
assert len(set(paths.values())) == 100
documents = {}
counts = collections.Counter()
references = collections.defaultdict(set)
chapter_ids = {path: f"Ch{n:03}" for n, path in paths.items()}

for path in [index, tracker, ROOT / "READINESS.md", *paths.values()]:
    raw = path.read_text(encoding="utf8")
    result = subprocess.run(["pandoc", "-f", "gfm", "-t", "html", "--no-highlight", "--wrap=none"],
                            input=raw, capture_output=True, text=True, check=True)
    doc = html.fragment_fromstring(result.stdout, create_parent="div")
    documents[path] = doc
    if path not in paths.values():
        continue
    for pre in doc.xpath("//pre[code]"):
        lang = pre.get("class", "")
        code = pre[0].text_content()
        try:
            if lang == "bash":
                subprocess.run(["bash", "--noprofile", "--norc", "-n"], input=code,
                               text=True, check=True, env={"PATH": "/usr/bin:/bin"})
            elif lang == "python":
                if path == paths[8] and code.startswith("    def test_health("):
                    code = "class HealthTests:\n" + code
                ast.parse(code)
            elif lang == "json":
                if path == paths[33] and code.startswith('"platform-common":'):
                    code = "{" + code + "}"
                json.loads(code)
            elif lang == "yaml":
                if path == paths[97] and code.startswith("{{- if"):
                    counts["helm_template_excluded"] += 1
                    continue
                for node in yaml.compose_all(code, Loader=yaml.SafeLoader):
                    check_yaml_keys(node, set())
                if not (path == paths[18] and "!reference" in code):
                    list(yaml.safe_load_all(code))
            else:
                continue
            counts[lang] += 1
        except Exception as exc:
            raise ValueError(f"{path.name}: {lang} block starting {code[:65]}") from exc

for path, doc in documents.items():
    ids = doc.xpath("//@id")
    assert len(ids) == len(set(ids)), f"Duplicate anchor in {path}"
    for anchor in doc.xpath("//a[@href]"):
        target = urlsplit(anchor.get("href"))
        if target.scheme or target.netloc:
            continue
        chapter = re.match(r"([0-9]{3})-", Path(unquote(target.path)).name)
        label = re.search(r"\b(?:chapter|ch\.?)\s*([0-9]{3})\b", anchor.text_content(), re.I)
        if chapter and label:
            assert chapter[1] == label[1], (path, anchor.text_content(), target.path)
            counts["chapter labels"] += 1
    for link in doc.xpath("//a/@href|//img/@src"):
        u = urlsplit(link)
        if u.scheme in ("http", "https"):
            if path in paths.values():
                references[link].add(chapter_ids[path])
                counts["citations"] += 1
            continue
        assert not u.scheme and not u.netloc, (path, link)
        dest = (path.parent / unquote(u.path)).resolve() if u.path else path
        if dest == ROOT / "references.csv" and dest.is_file():
            continue
        assert dest in documents, (path, link)
        assert not u.fragment or unquote(u.fragment) in documents[dest].xpath("//@id"), (path, link)
        counts["internal"] += 1

for n, path in paths.items():
    doc = documents[path]
    titles = doc.xpath("./h1")
    assert len(titles) == 1 and titles[0].text_content().startswith(f"Chapter {n:03}"), path
    entry = documents[index].xpath("//a[@href=$href]", href=path.relative_to(ROOT).as_posix())
    assert len(entry) == 1 and "Chapter " + entry[0].text_content() == titles[0].text_content(), path
    expected = ([paths[n-1]] if n > 1 else []) + [index] + ([paths[n+1]] if n < 100 else [])
    last = doc.xpath("./p")[-1].xpath(".//a/@href")
    assert [(path.parent / url).resolve() for url in last] == expected, path
    counts["footer"] += len(expected)

assert len(documents[index].xpath('//a[starts-with(@href,"#module-")]')) == 20
with (ROOT / "references.csv").open(encoding="utf8") as source:
    inventory = list(csv.DictReader(source))
assert set(references) == {row["url"] for row in inventory} and len(inventory) == len(references)
for row in inventory:
    assert sorted(references[row["url"]]) == row["chapters"].split(), row["url"]
report = documents[ROOT / "READINESS.md"]
evidence = report.xpath('//h2[@id="chapter-source-review"]/following-sibling::table[1]/tbody/tr')
assert len(evidence) == len(paths), "Expected one source review row per chapter"
for n, row in enumerate(evidence, 1):
    chapter, source = row.xpath(".//a/@href")
    assert chapter == paths[n].relative_to(ROOT).as_posix(), (n, chapter)
    assert chapter_ids[paths[n]] in references.get(source, set()), (n, source)
print("100 chapters, 20 modules,", len(references), "distinct external chapter URLs", dict(counts))
