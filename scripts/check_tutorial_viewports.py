"""Check an exported site with Playwright Chromium. Serve it on loopback only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import os
import sys

from playwright.sync_api import sync_playwright


CHECK = """width => {
    const all = selector => Array.from(document.querySelectorAll(selector));
    const errors = [];
    for (const details of all("details")) details.open = true;
    if (document.documentElement.scrollWidth > width + 1 || innerWidth !== width)
        errors.push("page overflow");
    if (all("h1").length !== 1 || !all("nav a").length || !document.styleSheets.length)
        errors.push("missing heading, navigation or styles");
    for (const link of all('nav a, footer a, aside a[href^="#"]')) {
        const r = link.getBoundingClientRect();
        if (!r.width || !r.height || r.left < -1 || r.right > width + 1)
            errors.push("hidden or out-of-bounds link " + link.textContent);
        if (link.hash && link.pathname === location.pathname &&
            !document.getElementById(decodeURIComponent(link.hash.slice(1))))
            errors.push("missing target " + link.hash);
    }
    for (const element of all("img, pre, table")) {
        const r = element.getBoundingClientRect();
        if (!r.width || !r.height) errors.push("invisible " + element.tagName);
        if (element.tagName === "IMG" &&
            (!element.complete || !element.naturalWidth || !element.alt))
            errors.push("image " + element.src);
        let box = element;
        while (box !== document.body &&
               !["auto", "scroll"].includes(getComputedStyle(box).overflowX))
            box = box.parentElement;
        if (box === document.body) {
            if (r.left < -1 || r.right > width + 1 || element.scrollWidth > element.clientWidth + 2)
                errors.push("uncontained " + element.tagName);
            continue;
        }
        const bounds = box.getBoundingClientRect();
        if (bounds.right > width + 1 || bounds.left < -1)
            errors.push("outside viewport " + element.tagName);
        box.scrollLeft = box.scrollWidth;
        if (box.scrollLeft + box.clientWidth < box.scrollWidth - 1)
            errors.push("cannot reach end of " + element.tagName);
        box.scrollLeft = 0;
    }
    return errors;
}"""


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def chapters(site):
    for track, count in [("gitops", 100), ("kubernetes", 105), ("openshift", 18)]:
        folder = "*" if track == "gitops" else "chapters"
        paths = sorted((site / track).glob(folder + "/[0-9][0-9][0-9]-*.html"))
        if sorted(int(path.name[:3]) for path in paths) != list(range(1, count + 1)):
            raise ValueError(f"Check {track} chapter inventory")
        yield from (path.relative_to(site).as_posix() for path in paths)


def run(site):
    errors = []
    paths = list(chapters(site))
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        prefix = "platform-engineering-tutorials"
        (Path(tmp) / prefix).symlink_to(site, target_is_directory=True)
        factory = lambda *args: Handler(*args, directory=tmp)
        with ThreadingHTTPServer(("127.0.0.1", 0), factory) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                root = f"http://127.0.0.1:{server.server_port}/{prefix}/"
                browser = pw.chromium.launch(executable_path=os.getenv("GITOPS_CHROMIUM") or None)
                page = browser.new_page()
                page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(root) else r.abort())
                session = page.context.new_cdp_session(page)
                for path in paths:
                    response = page.goto(root + path)
                    if response is None or response.status != 200:
                        raise RuntimeError(path)
                    for w, h in [(1440, 900), (390, 844), (320, 740)]:
                        session.send("Emulation.setDeviceMetricsOverride", dict(
                            width=w, height=h, mobile=w < 850, deviceScaleFactor=1))
                        session.send("Emulation.setTouchEmulationEnabled", {"enabled": w < 850})
                        page.evaluate("() => new Promise(r => requestAnimationFrame(() => r()))")
                        issues = page.evaluate(CHECK, w)
                        if issues:
                            errors.append((path, w, issues))
                browser.close()
            finally:
                server.shutdown()
    if errors:
        raise RuntimeError(errors)
    print(f"{len(paths)} chapters passed at three viewport sizes")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
