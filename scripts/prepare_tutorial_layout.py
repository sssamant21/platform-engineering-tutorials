"""Run on a fresh Pages export after generating a track, before checking links."""
from pathlib import Path
import re
import sys

CSS = """
/* Chapter navigation and readable diagrams */
@media screen and (max-width:850px){
  .layout>aside:has(a){display:block;position:static;max-height:10rem;overflow:auto;
    padding:.6rem 1rem;background:#f2f7fb;border-left:3px solid #087269;
    margin-bottom:1.4rem;scrollbar-gutter:stable}
  .layout>aside a{padding:.45rem 0;margin:0;line-height:1.45;text-decoration:underline}
  nav a{padding:.35rem 0}
}
.diagram-view{overflow-x:auto;max-width:100%;background:white;border:1px solid #cbd8e2}
.diagram-view img{width:var(--drawing);max-width:none;min-width:0;margin:0 auto;height:auto}
.diagram-caption{font-size:.9rem;color:#3f5872;margin:1rem 0 .5rem}
.diagram-view:focus-visible,aside a:focus-visible,pre:focus-visible{outline:3px solid #00766f;outline-offset:-3px}
@media print{.diagram-view img{max-width:100%}.diagram-caption{display:none}}
"""
OC = """
<style>
.chapter-links{border-top:1px solid #bbc8d4;margin-top:2em;padding-top:1em;
 display:flex;flex-wrap:wrap;justify-content:space-between;gap:.8em}
.chapter-links a{padding:.5em 0}
pre:focus-visible,table:focus-visible{outline:3px solid #00766f;outline-offset:-3px}
@media screen and (max-width:600px){body{font-size:1rem}nav a{line-height:2}}
</style>
"""


def diagram(m, page):
    src = m[1]
    svg = (page.parent / src).read_text()
    width = float(re.search(r'viewBox="[^ ]+ [^ ]+ ([^ ]+)', svg)[1])
    pixels = round(width * (4 / 3 if page.parent.name != 'chapters' else 1))
    return (f'<p class="diagram-caption"><a href="{src}">Open diagram</a>'
            ' · Scroll sideways if needed.</p>'
            f'<div class="diagram-view" tabindex="0" role="region" aria-label="Flowchart" '
            f'style="--drawing:{pixels}px">{m[0]}</div>')


def apply(site, *, gitops_only=False):
    for track in (('gitops',) if gitops_only else ('kubernetes', 'gitops')):
        css = site / track / 'style.css'
        if '/* Chapter navigation and readable diagrams */' not in css.read_text():
            with css.open('a') as f:
                f.write(CSS)
        for page in (site / track).glob('*/[0-9][0-9][0-9]-*.html'):
            s = page.read_text()
            if 'class="diagram-view"' in s:
                continue
            changed = re.sub(r'<img [^>]*src="(\.\./flow[0-9-]+\.svg)"[^>]*>',
                             lambda m: diagram(m, page), s)
            if changed != s:
                page.write_text(changed)
    if gitops_only:
        return
    pages = sorted((site / 'openshift/chapters').glob('[0-9][0-9][0-9]-*.html'))
    for i, page in enumerate(pages):
        s = page.read_text()
        if 'class="chapter-links"' in s:
            continue
        links = ['<a href="../index.html">All chapters</a>']
        if i:
            links.insert(0, f'<a href="{pages[i-1].name}">← Previous {i:03}</a>')
        if i+1 < len(pages):
            links.append(f'<a href="{pages[i+1].name}">Next {i+2:03} →</a>')
        nav = '<nav class="chapter-links" aria-label="Chapters">' + ''.join(links) + '</nav>'
        s = s.replace('</head>', OC + '</head>').replace('</body>', nav + '</body>')
        s = re.sub(r'<(pre|table)\b(?![^>]*tabindex=)',r'<\1 tabindex="0"',s)
        page.write_text(s)


if __name__ == '__main__':
    apply(Path(sys.argv[1]))
