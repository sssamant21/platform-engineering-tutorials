"""Offline Kubernetes curriculum audit. Run with Python 3.12 and the dependencies in QUALITY-AUDIT.md."""
import ast
import copy
import re
import subprocess
from collections import Counter
from functools import cache
from pathlib import Path
from urllib.parse import unquote

import kubernetes_validate as kv
import yaml
import promql_parser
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


def heading_id(label):
    return re.sub(r"[^\w -]", "", label.lower()).replace(" ", "-")


# Use parsed headings so sample reports inside fences cannot satisfy a link.
def headings(tokens):
    for opening, body in zip(tokens, tokens[1:]):
        if opening.type == "heading_open":
            yield opening.tag, heading_id("".join(child.content for child in body.children))


@cache
def anchors(path):
    return {anchor for _, anchor in headings(parser.parse(path.read_text(encoding="utf-8")))}


reports = sorted(root.glob("REVIEW-*.md"))
inventory = root / "REFERENCE-AUDIT.md"
section_targets = []
section_links = []
references = {}
chapter_citations = set()
section_sources = {}
audit_claims = []
citation = re.compile(r"\[(R[0-9]{3})\]\((https://[^)]+)\)")
section_row = re.compile(r"^\| \[.*?\]\((chapters/(\d{3})-[^#]+#[^)]+)\)")
linked_reports = set()


def schema(obj, location):
    try:
        for version in ("1.34.0", "1.37.0"):
            kv.validate(obj, version, strict=True)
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


# Only model the matchLabels and numeric port subset used in these four labs.
# No Service translation, external policies or real packet delivery are simulated.
def selected(selector, labels):
    if selector.keys() - {"matchLabels"}:
        raise ValueError(selector)
    return selector.get("matchLabels", {}).items() <= labels.items()


def permits(policies, src, dst, port, protocol="TCP"):
    for direction, subject, peer, key in (("Ingress", dst, src, "from"), ("Egress", src, dst, "to")):
        namespace, labels = subject
        other, remote = peer
        ns_labels = {"kubernetes.io/metadata.name": other}
        if other == "ch030-client":
            ns_labels["access-group"] = "approved"
        relevant = [p["spec"] for p in policies if p["metadata"]["namespace"] == namespace
                    and direction in p["spec"]["policyTypes"] and selected(p["spec"]["podSelector"], labels)]
        if not relevant:
            continue
        allowed = False
        for spec in relevant:
            for rule in spec.get(direction.lower(), []):
                if {"protocol": protocol, "port": port} not in rule["ports"]:
                    continue
                for target in rule[key]:
                    local = (selected(target["namespaceSelector"], ns_labels)
                             if "namespaceSelector" in target else namespace == other)
                    if local and selected(target["podSelector"], remote):
                        allowed = True
        if not allowed:
            return False
    return True


def check_isolation(prefix, text):
    policies = []
    if prefix in ("026", "030"):
        for block in re.findall(r"^@'\n(apiVersion: networking.k8s.io/v1\n.*?)^'@", text, re.M | re.S):
            policies.extend(yaml.safe_load_all(block))
        for item in policies:
            for version in ("1.34.0", "1.37.0"):
                kv.validate(item, version, strict=True)
            counts["embedded policies"] += 1
    else:
        for block in re.findall(r"^```yaml\n(.*?)^```", text, re.M | re.S):
            policies.extend(p for p in yaml.safe_load_all(block) if p.get("kind") == "NetworkPolicy")
    require(len(policies) == {"026": 1, "030": 8, "093": 4, "095": 4}[prefix], prefix)

    def test(expected, src, dst, port, rules=policies, protocol="TCP"):
        require(permits(rules, src, dst, port, protocol) == expected, (prefix, src, dst, port, protocol))
        counts["policy cases"] += 1

    dns = ("kube-system", {"k8s-app": "kube-dns"})
    if prefix == "026":
        client = ("ch026", {})
        server = ("ch026", {"app": "crossnode-web"})
        test(True, client, server, 80, [])
        test(False, client, server, 80)
        test(True, client, ("ch026", {"app": "other"}), 80)
    elif prefix == "030":
        baseline, = re.findall(r"^@'\n(apiVersion: v1\nkind: Namespace.*?)^'@", text, re.M | re.S)
        resources = list(yaml.safe_load_all(baseline))
        namespace, = [obj for obj in resources if obj["kind"] == "Namespace"
                      and obj["metadata"]["name"] == "ch030-client"]
        require(namespace["metadata"]["labels"]["access-group"] == "approved", "client namespace label")
        api = ("ch030-app", {"app": "api"})
        for role in ("allowed", "blocked", "internal"):
            client = ("ch030-app" if role == "internal" else "ch030-client", {"role": role})
            for size, expected in [(0, True), (2, False), (4, False), (6, role == "allowed"), (8, role != "blocked")]:
                test(expected, client, api, 80, policies[:size])
            test(False, client, api, 81)
            for proto in ("TCP", "UDP"):
                test(False, client, dns, 53, policies[:2], proto)
                test(True, client, dns, 53, policies[0:4], proto)
    else:
        alpha, beta = (f"ch{prefix}-{team}" for team in ("alpha", "beta"))
        for source in (alpha, beta):
            for destination in (alpha, beta):
                test(source == destination, (source, {"app": "client"}), (destination, {"app": "server"}), 8080)
        client = (alpha, {"app": "client"})
        test(False, client, (alpha, {"app": "server"}), 8081)
        for proto in ("TCP", "UDP"):
            test(True, client, dns, 53, protocol=proto)
            test(False, client, (beta, dns[1]), 53, protocol=proto)


plan = files[1].read_text(encoding="utf-8")
require(len(re.findall(r"^### Part ", plan, re.M)) == 21, "part count")
require(len(chapters) == 105, "chapter count")
require(len(reports) == 11, "expected eleven review reports")
labs = sorted(root.glob("LAB-*.md"))
pages = files + chapters + reports + [inventory] + labs
require(len(pages) == 132, "page count")
require([p.name for p in labs] == [p.name.replace("REVIEW-", "LAB-") for p in reports], "lab batches")
require(set(pages) == set(root.glob("*.md")) | set(chapters), "unindexed curriculum page")
for path in pages:
    text = path.read_text(encoding="utf-8")
    links = []
    is_chapter = path in chapters
    if is_chapter:
        number = chapters.index(path) + 1
        prefix = f"{number:03}"
        require(path.name.startswith(prefix + "-") and text.startswith("# Chapter " + prefix + " — "), path.name)
        if prefix in ("026", "030", "093", "095"):
            check_isolation(prefix, text)
        title = text.splitlines()[0][2:]
        part = (number-1)//5 + 1
        label = re.search(r"Part[:* ]*(\d+)(?: — |:\*\* )([^*·|(]+)", text.splitlines()[2])
        require(label and int(label[1]) == part and
                f"### Part {part:02} — {label[2].strip()} (Chapters {5*part-4:03}–{5*part:03})" in plan,
                (prefix, "part number, title or range"))
        for index in files[:2]:
            require(f"[{title}](chapters/{path.name})" in index.read_text(encoding="utf-8"), (index, title))
        require(f"| {prefix} | {(number-1)//5+1} | {title.split(' — ',1)[1]} | " in files[2].read_text(encoding="utf-8"), title)
    require(len(re.findall(r"^\x60\x60\x60", text, re.M)) % 2 == 0, path.name)
    tokens = parser.parse(text)
    if is_chapter:
        section_ids = list(headings(tokens))
        require(len({slug for _, slug in section_ids}) == len(section_ids), (prefix, "duplicate heading ID"))
        section_targets.extend(f"chapters/{path.name}#{slug}" for tag, slug in section_ids if tag == "h2")
    if path in labs:
        start, end = map(int, path.stem.split("-")[1:])
        rows = re.findall(r"^\| (\d{3})(?: · [^|]+)? \| (.+) \|$", text, re.M)
        require([int(n) for n, _ in rows] == list(range(start, end+1)), (path, "lab coverage"))
        require(all(row.strip(" |") for _, row in rows), (path, "empty lab evidence"))
        counts["lab rows"] += len(rows)
    if path in reports or path == files[3]:
        for line in text.splitlines():
            match = section_row.match(line)
            if not match:
                continue
            anchor, chapter = match.groups()
            sources = set(citation.findall(line))
            if path in reports:
                section_sources[anchor] = sources
            elif re.match(r"^\| \[\d{3}\]", line):
                require(line.startswith(f"| [{chapter}]("), ("wrong claim chapter", anchor))
                audit_claims.append((chapter, anchor, sources))
    if path in reports:
        for ref_id, destination in re.findall(r"\[(R[0-9]{3})\]\((https://[^)]+)\)", text):
            require(references.setdefault(ref_id, destination) == destination, (path, ref_id, "conflicting source"))
    for token in tokens:
        for child in token.children or []:
            if child.type not in ("link_open", "image"):
                continue
            href = child.attrGet("href") or child.attrGet("src")
            links.append(href)
            if href.startswith("https://"):
                if is_chapter:
                    urls.add(href)
                    chapter_citations.add((prefix, href))
                continue
            name, _, fragment = unquote(href).partition("#")
            target = path.parent / name if name else path
            if path in reports and name.startswith("chapters/"):
                section_links.append(unquote(href))
            else:
                require(target.is_file() and (not fragment or fragment in anchors(target)), (path.name, href))
            if path == files[3]:
                linked_reports.add(target)
            counts["internal links"] += 1
        if token.type != "fence" or not is_chapter:
            continue
        tag, code = token.info.strip(), token.content
        where = f"{path.name} line {token.map[0]+1}"
        counts[tag] += 1
        if tag == "promql":
            promql_parser.parse(code)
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

require(counts["lab rows"] == 105, "expected 105 lab evidence rows")
require(set(reports + labs + [inventory]) <= linked_reports, "quality audit must link all reports")
require(len(set(section_targets)) == len(section_targets), "duplicate chapter section anchor")
if section_links != section_targets:
    missing = Counter(section_targets) - Counter(section_links)
    extra = Counter(section_links) - Counter(section_targets)
    errors.append(f"Review links differ in order or coverage. Missing {missing}, extra {extra}")
# A URL cited by a chapter must be mapped within that chapter. Reports may
# also draw on additional sources from elsewhere in the curriculum.
mapped = {(Path(anchor).name[:3], url) for anchor, refs in section_sources.items() for _, url in refs}
require(chapter_citations <= mapped, ("unmapped chapter citations", sorted(chapter_citations - mapped)))
require([n for n, _, _ in audit_claims] == [p.name[:3] for p in chapters], "claim order or coverage")
for n, anchor, sources in audit_claims:
    require(sources and sources <= section_sources.get(anchor, set()), ("claim source mismatch", anchor))
    require(all((n, url) in chapter_citations for _, url in sources), ("missing chapter source", n))
print("Indexed claims", len(audit_claims), "chapter/URL pairs", len(chapter_citations),
      "sections with sources", sum(bool(refs) for refs in section_sources.values()))
require(set(references.values()) == urls, "review references differ from chapter destinations")
# IDs are stable across redirects. Only these reviewed pairs may share a URL.
aliases = {
    "R041": "R137",
    "R044": "R143",
    "R245": "R248",
    "R251": "R331",
    "R397": "R441",
    "R436": "R315",
    "R457": "R462",
    "R473": "R481",
    "R478": "R479",
    "R480": "R482",
    "R496": "R498",
}
require(set(references) == {f"R{i:03}" for i in range(1, 586)}, "incomplete reference IDs")
for alias, primary in aliases.items():
    require(references.get(alias) == references.get(primary), (alias, primary, "reference alias changed"))
require(len(references) - len(aliases) == len(urls), "unexpected duplicate reference destination")
print("Pages", len(pages))
print("Reviewed sections", len(section_targets), "reports", len(reports))
print(dict(counts), "distinct chapter URLs", len(urls))
if errors:
    raise SystemExit(str(errors))
print("PASS")
