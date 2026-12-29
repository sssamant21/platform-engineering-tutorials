"""Build a separate GitOps preview. Requires Python 3.11+, lxml, Pandoc 3 and Graphviz.
Run from repository root against an export of openshift-pages (without .git):
python scripts/build_gitops_pages.py ../pages ../preview "$(git rev-parse HEAD)"
Review the resulting index.html and gitops/ overlay. This script never deploys.
"""
from pathlib import Path
from html import escape
from urllib.parse import urlsplit, unquote
import json
import re
import shutil
import subprocess
import sys
from lxml import html
from prepare_tutorial_layout import CSS, apply

REPO = "https://github.com/sssamant21/platform-engineering-tutorials"
TRACK = Path("gitops")


def diagram(source, target):
    """Translate the simple labelled TD edges used by the course. Reject new syntax."""
    lines = source.strip().splitlines()
    if lines.pop(0).strip() != "flowchart TD":
        raise ValueError("Unsupported diagram")
    node = r'(\w+)(?:\[([^\]]+)\])?'
    graph = ['digraph flow {', 'graph [bgcolor="white",pad=.15,ranksep=.42];',
             'node [shape=box,style="rounded,filled",color="#24766c",fillcolor="#edf8f6",fontcolor="#102947",fontname="sans-serif",margin=".18,.10"];',
             'edge [color="#43678b",fontname="sans-serif",fontsize=12,arrowsize=.7];']
    for line in lines:
        match = re.fullmatch(node + r'\s+-->(?:\|([^|]+)\|)?\s+' + node, line.strip())
        if not match:
            raise ValueError(line)
        a, x, label, b, y = match.groups()
        for name, text in ((a, x), (b, y)):
            if text:
                graph.append(f'{name} [label={json.dumps(text.strip(chr(34)))}];')
        tag = json.dumps((label or "").strip('"'))
        graph.append(f'{a} -> {b} [label={tag}];')
    subprocess.run(["dot", "-Tsvg", "-o", str(target)], input="\n".join(graph + ["}"]),
                   text=True, check=True)


def render(path, out, revision):
    rel = path.relative_to(TRACK)
    prefix = "../" * (len(rel.parts) - 1)
    root = prefix + "../"
    dest = out / ("index.html" if rel.name == "README.md" else rel.with_suffix(".html"))
    dest.parent.mkdir(exist_ok=True, parents=True)
    raw = subprocess.check_output(["pandoc", "-f", "gfm", "-t", "html", "--wrap=none",
                                   "--no-highlight", str(path)]).decode()
    doc = html.fragment_fromstring(raw, create_parent="div")
    title = escape(doc.xpath("./h1")[0].text_content())
    for link in doc.xpath(".//a[@href]"):
        ref = urlsplit(link.get("href"))
        if not ref.scheme and ref.path.endswith(".md"):
            link.set("href", ref._replace(path=ref.path[:-3].removesuffix("README") +
                     ("index" if ref.path.endswith("README.md") else "") + ".html").geturl())
    for table in doc.xpath(".//table"):
        wrap = html.Element("div", {"class": "scroll", "tabindex": "0", "role": "region",
                                   "aria-label": "Scrollable table"})
        table.getparent().replace(table, wrap)
        wrap.append(table)
    for i, pre in enumerate(doc.xpath('.//pre[@class="mermaid"]'), 1):
        filename = f"flow-{rel.name[:3]}-{i}.svg"
        diagram(pre.text_content(), out / filename)
        figure = html.Element("figure")
        figure.append(html.Element("img", src=prefix + filename, alt="Flowchart with text equivalent below"))
        details = html.Element("details")
        details.append(html.fromstring("<summary>Diagram text</summary>"))
        pre.getparent().replace(pre, figure)
        details.append(pre)
        figure.append(details)
    for pre in doc.xpath(".//pre"):
        pre.set("tabindex", "0")
    heads = doc.xpath("./h3[@id]" if rel.name == "README.md" else "./h2[@id]")
    toc = "".join(f'<a href="#{escape(h.get("id"))}">{escape(h.text_content())}</a>' for h in heads)
    body = html.tostring(doc, encoding="unicode")
    source = f"{REPO}/blob/{revision}/gitops/{rel.as_posix()}"
    dest.write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="{prefix}style.css"></head>
<body><header><nav><a href="{root}index.html">Platform Engineering</a>
<a href="{prefix}index.html">GitOps</a><a href="{root}kubernetes/">Kubernetes</a>
<a href="{root}openshift/">OpenShift</a></nav></header>
<div class="layout"><aside><b>On this page</b>{toc}</aside>
<main><div class="kicker">GitOps · Enterprise learning path</div>
<p class="notice">Use isolated labs. Live testing and independent approval remain open.
<a href="{prefix}READINESS.html">Review coverage</a></p>
{body}<footer><a href="{prefix}index.html">All 100 chapters</a> ·
<a href="{prefix}VALIDATION.html">Validation tracker</a> ·
<a href="{source}">Markdown source</a></footer></main></div></body></html>""", encoding="utf-8")


def validate(site, base):
    pages = {}
    for p in site.rglob("*.html"):
        doc = html.fromstring(p.read_bytes().decode())
        pages[p] = doc
        if len(doc.xpath("//h1")) != 1:
            raise ValueError(f"Unexpected heading count in {p}")
    links = 0
    errors = []
    for p, doc in pages.items():
        for href in doc.xpath("//a/@href|//img/@src|//link/@href"):
            u = urlsplit(href)
            if u.scheme or u.netloc:
                continue
            dest = (p.parent / unquote(u.path)).resolve() if u.path else p
            if dest.is_dir():
                dest /= "index.html"
            if (not dest.is_relative_to(site) or not dest.is_file() or
                    (u.fragment and dest in pages and not pages[dest].xpath(
                        '//*[@id=$id or @name=$id]', id=unquote(u.fragment)))):
                errors.append((p.name, href))
            links += 1
    if errors:
        raise ValueError((len(errors), errors[:12]))
    for track, count in [("kubernetes/chapters", 105), ("openshift/chapters", 18), ("gitops", 100)]:
        folder = site / track
        chapters = sorted(p for p in pages if p.is_relative_to(folder) and re.match(r"^\d{3}-", p.name))
        if sorted(int(p.name[:3]) for p in chapters) != list(range(1, count + 1)):
            raise ValueError(f"Check {track} inventory")
        index = site / track.split("/")[0] / "index.html"
        hrefs = {(index.parent / unquote(urlsplit(h).path)).resolve()
                 for h in pages[index].xpath("//a/@href")}
        if set(chapters) - hrefs:
            raise ValueError(f"Missing links from {index}")
    for name in ("kubernetes", "openshift"):
        def inventory(folder):
            return {p.relative_to(folder): p.read_bytes() for p in (folder/name).rglob("*") if p.is_file()}
        if inventory(site) != inventory(base):
            raise ValueError(f"Unexpected change to {name}")
    print(f"Verified {len(pages)} HTML files, {links} internal links and assets, 223 chapters")


def main():
    base, site = (Path(p).resolve() for p in sys.argv[1:3])
    revision = sys.argv[3]
    if not re.fullmatch("[a-f0-9]{40}", revision) or site.is_relative_to(base) or site.exists():
        raise ValueError("Use a full revision and a fresh destination outside the Pages export")
    shutil.copytree(base, site, ignore=shutil.ignore_patterns(".git", "gitops"))
    out = site / "gitops"
    out.mkdir()
    shutil.copyfile(TRACK / "references.csv", out / "references.csv")
    style = (base / "kubernetes/style.css").read_text(encoding="utf-8")
    (out / "style.css").write_text(style.removesuffix(CSS) + """
figure{margin:1rem 0}figure img{margin:1rem auto;height:auto}
pre:focus,.scroll:focus{outline:3px solid #00766f;outline-offset:2px}
blockquote{margin:1rem 0;padding:0 1rem;border-left:4px solid #087269}
""", encoding="utf-8")
    for path in sorted(TRACK.rglob("*.md")):
        render(path, out, revision)
    apply(site, gitops_only=True)
    landing = site / "index.html"
    page = landing.read_text(encoding="utf-8")
    section = """<section id="gitops"><h2>Enterprise GitOps</h2>
<p>100 chapters across 20 modules covering GitLab CI/CD, Helm, Argo CD, cloud platforms, observability and disaster recovery.</p>
<p><a href="gitops/">Open the GitOps learning path</a> · <a href="gitops/READINESS.html">Readiness report</a></p>
<aside><strong>Educational reference.</strong> Offline checks passed. Live lab qualification and independent assessment remain open.</aside></section>"""
    page = re.sub(r'<section id="gitops">.*?</section>', '', page, flags=re.S)
    if page.count("</main>") != 1:
        raise ValueError("Review the landing page structure")
    landing.write_text(page.replace("</main>", section + "</main>"), encoding="utf-8")
    validate(site, base)


if __name__ == "__main__":
    main()

