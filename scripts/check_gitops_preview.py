"""Check the combined site under its project URL prefix, with optional browser tests."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import urlopen
from urllib.parse import urljoin
from tempfile import TemporaryDirectory
import os
import sys


def layouts(root, pages):
    from playwright.sync_api import sync_playwright
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("GITOPS_CHROMIUM") or None)
        page = browser.new_page()
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(root) else route.abort())
        for path in pages:
            res = page.goto(urljoin(root, path))
            if res.status != 200:
                raise RuntimeError(path)
            for width in (390, 1440):
                page.set_viewport_size({"width": width, "height": 920})
                ok = page.evaluate("""() => document.querySelectorAll("h1").length === 1
                    && document.documentElement.scrollWidth <= innerWidth
                    && Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)""")
                if not ok:
                    failures.append((path, width))
        browser.close()
    if failures:
        raise RuntimeError(failures)
    print(f"{len(pages)*2} browser checks passed")


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(site, browser=False):
    with TemporaryDirectory() as tmp:
        name = "platform-engineering-tutorials"
        (Path(tmp) / name).symlink_to(site, target_is_directory=True)
        with ThreadingHTTPServer(("127.0.0.1", 0), lambda *args: Handler(*args, directory=tmp)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            root = f"http://127.0.0.1:{server.server_port}/{name}/"
            try:
                files = [p for p in site.rglob("*") if p.is_file() and ".git" not in p.parts]
                for p in files:
                    path = p.relative_to(site).as_posix()
                    with urlopen(urljoin(root, path), timeout=10) as response:
                        if response.status != 200 or response.read() != p.read_bytes():
                            raise RuntimeError(path)
                for track in ("", "kubernetes/", "openshift/", "gitops/"):
                    with urlopen(root + track, timeout=10) as response:
                        if response.read() != (site / track / "index.html").read_bytes():
                            raise RuntimeError(track)
                print(f"{len(files)} HTTP files and four directory routes passed")
                if browser:
                    layouts(root, [p.relative_to(site).as_posix() for p in files if p.suffix == ".html"])
            finally:
                server.shutdown()


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), "--browser" in sys.argv[2:])

