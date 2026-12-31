"""Exercise a local GitHub Pages checkout, served only on loopback."""
import argparse
import asyncio
import json
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from lxml import html
from playwright.async_api import Error, async_playwright

COUNTS = {"kubernetes": 105, "openshift": 18, "gitops": 100, "python": 120, "infrastructure-as-code": 120}
SCRIPT = Path(__file__).with_name("check.js").read_text()
CLIPBOARD = """Object.defineProperty(navigator, 'clipboard', {value: {
  writeText: async text => {
    if (window.rejectCopy) throw new Error('denied');
    window.copiedText = text;
  }
}});"""


def inventory(root):
    pages = {"/index.html": {}, "/copyright.html": {"course": "rights"}}
    for course, count in COUNTS.items():
        home = f"/{course}/index.html"
        tree = html.parse(str(root / home[1:]))
        paths = [urljoin(home, href) for href in tree.xpath('//*[@data-lesson]/descendant::a[1]/@href')]
        if len(paths) != count or len(set(paths)) != count:
            raise ValueError(f"{course} expected {count} unique lessons")
        pages[home] = dict(course=course, count=count, next=paths[-1])
        for i, path in enumerate(paths):
            num = f"{i+1:03}"
            if not path.startswith(f"/{course}/") or not Path(path).name.startswith(num+"-"):
                raise ValueError(f"Unexpected chapter {path} at {num}")
            pages[path] = dict(course=course, number=num, previous=paths[i-1] if i else None,
                               next=paths[i+1] if i+1 < count else None)
    ids = {}
    for path in pages:
        doc = html.parse(str(root / path[1:]))
        for link in doc.xpath('//a/@href | //link[@rel="stylesheet"]/@href | //script/@src | //img/@src'):
            url = urlsplit(urljoin(path, link))
            if url.scheme or url.netloc:
                continue
            target = root / unquote(url.path).lstrip("/")
            if target.is_dir():
                target /= "index.html"
            if not target.is_file():
                raise ValueError(f"{path} missing {link}")
            if url.fragment and target.suffix == ".html":
                if target not in ids:
                    ids[target] = set(html.parse(str(target)).xpath('//@id | //a/@name'))
                if unquote(url.fragment) not in ids[target]:
                    raise ValueError(f"{path} missing anchor {link}")
    return pages


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


async def run(args):
    pages = inventory(args.site)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(args.site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    results = args.output
    results.mkdir(parents=True, exist_ok=True)
    (results / "checks.jsonl").write_text("")
    queue = list(pages)
    failures = []
    async with async_playwright() as pw:
        opts = {}
        if os.getenv("BROWSER_BINARY"):
            opts["executable_path"] = os.environ["BROWSER_BINARY"]
        browser = await getattr(pw, args.engine).launch(**opts)
        print(args.engine, browser.version, len(pages), flush=True)

        async def worker():
            page = await browser.new_page()
            await page.add_init_script(CLIPBOARD)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            while queue:
                path = queue.pop(0)
                errors.clear()
                try:
                    await page.goto(base+path, timeout=25000)
                    for width in (1440, 390):
                        await page.set_viewport_size({"width": width, "height": 900})
                        issues = await page.evaluate(SCRIPT, dict(pages[path], width=width))
                        errors.extend(f"{width}: {issue}" for issue in issues)
                except Exception as e:
                    errors.append(str(e)[:600])
                record = {"path": path, "errors": errors.copy(), "engine": args.engine, "version": browser.version}
                with (results / "checks.jsonl").open("a") as stream:
                    print(json.dumps(record), file=stream)
                print("FAIL" if errors else "PASS", path, *errors, flush=True)
                if errors:
                    failures.append(path)
                    if page.is_closed():
                        raise RuntimeError(f"Browser closed on {path}")
                    if len(failures) <= 5:
                        try:
                            name = Path(path).stem[:70] + str(len(failures)) + ".png"
                            await page.screenshot(path=results / name, timeout=5000)
                        except Error as exc:
                            print("Screenshot unavailable", path, str(exc)[:180], flush=True)
            await page.close()

        await asyncio.gather(*(worker() for _ in range(args.workers)))
        await browser.close()
    server.shutdown()
    print(f"{len(pages)-len(failures)}/{len(pages)} pages passed")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", choices=["chromium", "firefox", "webkit"])
    parser.add_argument("--site", type=Path, default=Path("site"))
    parser.add_argument("--output", type=Path, default=Path("results"))
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    asyncio.run(run(parser.parse_args()))
