"""./build phone: what makes a page of the built site wider than the screen of a phone.

A formula, a table or a figure that is too wide makes the whole page scroll sideways. This opens
every page of render/_site/ in a headless Chrome, in a frame 390 wide by 844 high, and reports
the page, the nearest label and the width of what goes beyond. An element that scrolls inside its
own box is accepted, and so is one that a box clips.

The pages are served by a small local server, which also gets the results: a page of the
browser loads each of them in a frame, measures it and posts what it found. No driver is needed,
only a Chrome (the variable CHROME, or the one the machine has). Without one the command says that
it was skipped: never that the pages passed.
"""

from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import console
import host
from host import BuildError, step, tr

WIDTH, HEIGHT = 390, 844  # a phone, as `site.md` (WEB20) says
SETTLE_MS = 1500  # after the load: the formulas and the scripts of the page
PAGE_SECONDS = 20  # what the browser may take for a page
CHROME_MACOS = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PATH = "/__phone__/"

# The page that the browser opens. It loads each page in a frame of the width of a phone (so that
# the media queries answer for that width), waits for it to settle, and posts what is too wide.
HARNESS = """<!doctype html>
<meta charset="utf-8">
<title>phone</title>
<body>
<script>
const PAGES = %(pages)s, W = %(width)d, H = %(height)d, SETTLE = %(settle)d, LIMIT = %(limit)d;
const CLIPS = ["auto", "scroll", "hidden", "clip"];
const post = (path, body) => fetch("%(path)s" + path, {method: "POST", body: JSON.stringify(body)});
const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));

function labelOf(el, doc) {  // the label of the block that holds it, else the last heading before it
  for (let n = el; n && n !== doc.body; n = n.parentElement) if (/^[a-z]+:/.test(n.id)) return n.id;
  let found = "";
  for (const h of doc.querySelectorAll("h1[id], h2[id], h3[id], h4[id]")) {
    if (h.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) found = h.id; else break;
  }
  return found;
}

function clipped(el, doc) {  // a box that scrolls or clips it: it does not make the page wider
  for (let n = el.parentElement; n && n !== doc.body && n !== doc.documentElement; n = n.parentElement)
    if (CLIPS.includes(doc.defaultView.getComputedStyle(n).overflowX)) return true;
  return false;
}

function tooWide(doc) {
  const root = doc.documentElement, limit = root.clientWidth, win = doc.defaultView;
  const width = Math.max(root.scrollWidth, doc.body ? doc.body.scrollWidth : 0);
  if (width <= limit + 1) return {width, offenders: []};
  const style = (el) => win.getComputedStyle(el);
  const every = [...doc.body.querySelectorAll("*")].filter((el) => {
    const r = el.getBoundingClientRect();
    return (r.width > 0 || r.height > 0) && !clipped(el, doc) && style(el).position !== "fixed";
  });
  // a box that goes beyond the screen: the outermost one, not what is inside it
  const boxes = every.filter((el) => el.getBoundingClientRect().right > limit + 1);
  const wide = new Set(boxes);
  const outer = boxes.filter((el) => {
    for (let n = el.parentElement; n; n = n.parentElement) if (wide.has(n)) return false;
    return true;
  });
  // a box that fits, whose content goes beyond: a title or a paragraph that cannot break. The
  // innermost one, and not what contains a box already found
  const inside = every.filter((el) => style(el).overflowX === "visible" && el.scrollWidth > el.clientWidth + 1
    && el.getBoundingClientRect().left + el.scrollWidth > limit + 1 && !wide.has(el));
  const content = inside.filter((el) => !outer.some((b) => el.contains(b))
    && !inside.some((other) => other !== el && el.contains(other)));
  return {width, offenders: [...outer, ...content].slice(0, 8).map((el) => ({
    label: labelOf(el, doc), tag: el.tagName.toLowerCase(),
    right: Math.round(Math.max(el.getBoundingClientRect().right, el.getBoundingClientRect().left + el.scrollWidth)),
    width: Math.round(el.getBoundingClientRect().width),
    text: el.textContent.trim().replace(/\\s+/g, " ").slice(0, 40)}))};
}

async function measure(page) {
  const frame = document.createElement("iframe");
  frame.setAttribute("sandbox", "allow-same-origin allow-scripts");  // the page cannot leave the frame
  frame.style.cssText = `width:${W}px;height:${H}px;border:0;display:block`;
  document.body.append(frame);
  try {
    await Promise.race([
      new Promise((ok) => { frame.onload = ok; frame.src = "/" + page; }),
      wait(LIMIT).then(() => { throw new Error("did not load"); })]);
    await wait(SETTLE);
    return {page, ...tooWide(frame.contentDocument)};
  } catch (e) {
    return {page, error: String(e)};
  } finally {
    frame.remove();
  }
}

(async () => {
  for (const page of PAGES) await post("result", await measure(page));
  await post("done", {});
})();
</script>
"""


def find_browser() -> str | None:
    """Chrome: the variable CHROME, then the usual names, then the place on macOS."""
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in ("google-chrome", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    return CHROME_MACOS if Path(CHROME_MACOS).exists() else None


def pages(site: Path, word: str | None = None) -> list[str]:
    """The pages of a built site, from its root, those whose path contains `word` if it is given."""
    found = sorted(p.relative_to(site).as_posix() for p in site.rglob("*.html")
                   if "site_libs" not in p.parts and not any(x.startswith(".") for x in p.parts))
    return [p for p in found if not word or word in p]


class Collector(http.server.ThreadingHTTPServer):
    """The site, the page of the browser and what it posts."""

    def __init__(self, site: Path, page_list: list[str]):
        self.results: list[dict] = []
        self.finished = threading.Event()
        names = json.dumps(page_list).replace("</", "<\\/")  # inside a script
        harness = (HARNESS % {"pages": names, "width": WIDTH, "height": HEIGHT,
                              "settle": SETTLE_MS, "limit": PAGE_SECONDS * 1000,
                              "path": PATH}).encode()
        server = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(site), **kw)

            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.split("?", 1)[0] == PATH + "harness.html":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(harness)))
                    self.end_headers()
                    self.wfile.write(harness)
                else:
                    super().do_GET()

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.path == PATH + "result":
                    server.results.append(json.loads(body))
                elif self.path == PATH + "done":
                    server.finished.set()
                self.send_response(204)
                self.end_headers()

        super().__init__(("127.0.0.1", 0), Handler)


def measure(site: Path, page_list: list[str], browser: str) -> list[dict]:
    """What the browser found on each page: {page, width, offenders}, or {page, error}."""
    server = Collector(site, page_list)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as profile:
        flags = ["--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                 "--no-default-browser-check", f"--user-data-dir={profile}",
                 *(["--no-sandbox"] if os.environ.get("CI") or (hasattr(os, "geteuid") and os.geteuid() == 0)
                   else [])]  # a container or a runner has no sandbox to offer
        url = f"http://127.0.0.1:{server.server_port}{PATH}harness.html"
        process = subprocess.Popen([browser, *flags, url], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        try:
            done = server.finished.wait(len(page_list) * PAGE_SECONDS + 30)
        finally:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
            server.shutdown()
            server.server_close()
    if not done:
        raise BuildError(tr("the browser did not finish: {n} of {total} pages measured",
                            n=len(server.results), total=len(page_list)))
    return server.results


def report(results: list[dict]) -> int:
    """Say what was found; the number of pages that are too wide or could not be measured."""
    bad = 0
    for r in sorted(results, key=lambda r: r["page"]):
        if r.get("error"):
            bad += 1
            console.error(f"✗ {r['page']}: " + tr("could not be measured ({error})", error=r["error"]),
                          prefix=False)
        elif r["offenders"]:
            bad += 1
            console.error(f"✗ {r['page']}: " + tr("{width} px wide, the screen is {screen}",
                                                   width=r["width"], screen=WIDTH), prefix=False)
            for o in r["offenders"]:
                console.info(f"    {o['label'] or '-'}  <{o['tag']}> "
                             + tr("reaches {right} px", right=o["right"])
                             + (f"  “{o['text']}”" if o["text"] else ""), prefix=False)
    return bad


def run(word: str | None = None) -> None:
    """Measure the pages of render/_site/, or those whose path contains `word`."""
    site = host.RENDER / "_site"
    if not site.is_dir():
        raise BuildError(tr("no built site (render/_site): ./build site first"))
    browser = find_browser()
    if not browser:
        console.warning(tr("skipped: no browser found (CHROME: the path of Chrome)"))
        return
    chosen = pages(site, word)
    if not chosen:
        raise BuildError(tr("no page of render/_site contains '{word}'", word=word)
                         if word else tr("no page in render/_site"))
    step(tr("phone: {n} pages, {width} px wide", n=len(chosen), width=WIDTH))
    bad = report(measure(site, chosen, browser))
    if bad:
        raise BuildError(tr("{bad} of {n} pages are wider than a phone or could not be measured",
                            bad=bad, n=len(chosen)))
    console.ok("✓ " + tr("no page is wider than a phone ({n} pages)", n=len(chosen)))
