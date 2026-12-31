"""Add the author line after exporting the Pages site. Run before browser checks."""
import argparse
from pathlib import Path
from urllib.parse import unquote, urlsplit

from lxml import html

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
        raw = page.read_bytes().decode("utf-8")
        line = f'<div data-author-credit style="margin-top:14px;color:#9ae8ed;font:500 15px/1.5 Inter,Arial,sans-serif">{CREDIT}</div>'
        if raw.count(marker) != 1 or raw.count(CREDIT) > 1:
            raise ValueError(page)
        if marker + line in raw:
            continue
        if "data-author-credit" in raw or CREDIT in raw:
            raise ValueError(f"Review existing credit in {page}")
        updates[page] = raw.replace(marker, marker + line)
    for page, text in updates.items():
        page.write_bytes(text.encode("utf-8"))
    print(f"{len(paths)} checked, {len(updates)} updated")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    add_credit(parser.parse_args().site.resolve())
