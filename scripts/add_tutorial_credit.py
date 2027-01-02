"""Add the author line after exporting the Pages site. Run before browser checks."""
import argparse
from os.path import relpath
from pathlib import Path
from urllib.parse import unquote, urlsplit

from lxml import html
from policy_links import add_supplemental_links, check

CREDIT = "Author and Maintainer — Surendra Samant"
TRACKS = {"kubernetes": 105, "openshift": 18, "gitops": 100, "python": 120,
          "infrastructure-as-code": 120}


def add_credit(site):
    paths = {site / "index.html": "</h1>"}
    for track, expected in TRACKS.items():
        home = site / track / "index.html"
        paths[home] = "</h1>"
        lessons = html.parse(str(home)).xpath('//*[@data-lesson]/descendant::a[1]/@href')
        if len(set(lessons)) != expected or len(lessons) != expected:
            raise ValueError(f"Check the directory for {track}")
        for href in lessons:
            page = (home.parent / unquote(urlsplit(href).path)).resolve()
            if not page.is_relative_to(home.parent) or page.suffix != ".html" or page in paths:
                raise ValueError(href)
            paths[page] = '<div id="lesson-title" tabindex="-1"></div>'
    updates = {}
    for page, marker in paths.items():
        original = raw = page.read_bytes().decode("utf-8")
        line = f'<div data-author-credit style="margin-top:14px;color:#9ae8ed;font:500 15px/1.5 Inter,Arial,sans-serif">{CREDIT}</div>'
        if raw.count(marker) != 1 or raw.count(CREDIT) > 1:
            raise ValueError(page)
        if marker + line not in raw:
            if "data-author-credit" in raw or CREDIT in raw:
                raise ValueError(f"Review existing credit in {page}")
            raw = raw.replace(marker, marker + line)
        if marker != "</h1>":
            href = Path(relpath(site / "copyright.html", page.parent)).as_posix()
            fallback = (f'<noscript><a data-rights style="color:#9ae8ed;text-decoration:underline" '
                        f'href="{href}">Copyright and licensing</a></noscript>')
            if line + fallback not in raw:
                if "<noscript><a data-rights" in raw:
                    raise ValueError(f"Review existing policy link in {page}")
                raw = raw.replace(line, line + fallback)
        if raw != original:
            updates[page] = raw
    for page, text in updates.items():
        page.write_bytes(text.encode("utf-8"))
    print(f"{len(paths)} checked, {len(updates)} updated")
    print(f"{add_supplemental_links(site)} supplemental policy links restored")
    report = check(site)
    if not report["pass"]:
        raise ValueError("\n".join(report["errors"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    add_credit(parser.parse_args().site.resolve())
