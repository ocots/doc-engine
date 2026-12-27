"""The local server of ./build serve: it serves a site, builds it again when a file changes and
reloads the open pages. What to build is given by build.py."""

from __future__ import annotations

import errno
import http.server
import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import console
import host
import site_resources
from host import BuildError, say, step, tr

# What `serve` watches, with the resources of the site (site_resources.py).
WATCHED = ["build.toml", "content", "views", "tools/views", "data", "code/experiments",
           "render/_quarto.yml", "render/_slides.yml",
           *host.LOCAL_STYLES,
           "render/_quarto-review.yml", "tools/render", "render/ocots-style", "render/style.toml",
           "render/assets", "tools/assembler", "tools/tikz2svg.sh", "tools/lean", "lean",
           "conventions"]


RELOAD = """<script>
(function () {  // added by ./build serve: reload when the site has been rebuilt
  var seen = null;
  setInterval(function () {
    fetch("/__build/version").then(function (r) { return r.text(); }).then(function (v) {
      if (seen === null) seen = v; else if (v !== seen) location.reload();
    }).catch(function () {});
  }, 700);
})();
</script>"""


class Server:
    def __init__(self, root: Path, port: int):
        self.version = 0
        server = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=str(root), **kw)

            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/__build/version":
                    return self.reply(str(server.version).encode(), "text/plain")
                path = self.path.split("?", 1)[0].split("#", 1)[0]
                if path.endswith("/"):
                    path += "index.html"
                file = root / path.lstrip("/")
                if file.suffix == ".html" and file.is_file():
                    html = file.read_text(encoding="utf-8")
                    html = html.replace("</body>", RELOAD + "</body>", 1)
                    return self.reply(html.encode("utf-8"), "text/html; charset=utf-8")
                return super().do_GET()

            def reply(self, body: bytes, ctype: str):
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def end_headers(self):
                self.send_header("Cache-Control", "no-store")
                super().end_headers()

        self.httpd, self.port = self.bind(Handler, port)

    @staticmethod
    def bind(handler, port: int, tries: int = 20):
        """The server on PORT, or on the next free port: another ./build serve may still run."""
        for p in range(port, port + tries):
            try:
                return http.server.ThreadingHTTPServer(("127.0.0.1", p), handler), p
            except OSError as e:
                if e.errno not in (errno.EADDRINUSE, errno.EACCES):
                    raise
        raise BuildError(f"ports {port} to {port + tries - 1} are all in use: --port N")

    def start(self):
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


def snapshot() -> dict[str, float]:
    files = [f for rel in WATCHED for f in host.files_under(rel)] + site_resources.watched()
    return {str(f): f.stat().st_mtime for f in files}


def open_url(url: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", url], check=False)
    elif sys.platform.startswith("linux"):
        subprocess.run(["xdg-open", url], check=False)
    else:
        os.startfile(url)  # type: ignore[attr-defined]  # Windows


# The servers started by ./build serve in this checkout: one file each, <which>.json.
SERVERS = host.INTERNAL / "serve"


def running_servers() -> dict[str, dict]:
    """The servers of this checkout still running, by name (review, site)."""
    found = {}
    for f in sorted(SERVERS.glob("*.json")) if SERVERS.exists() else []:
        info = json.loads(f.read_text())
        cmd = subprocess.run(["ps", "-p", str(info["pid"]), "-o", "command="],
                             capture_output=True, text=True, check=False).stdout
        if "serve" in cmd:
            found[f.stem] = info
        else:  # gone without cleaning up (a closed terminal)
            f.unlink()
    return found


def stop(only: str | None = None) -> list[int]:
    """Stop the servers of this checkout (./build serve) and free their ports."""
    ports = []
    for name, info in running_servers().items():
        if only and name != only:
            continue
        pid = info["pid"]
        os.kill(pid, signal.SIGINT)  # as Ctrl-C: it closes its port
        for _ in range(30):
            time.sleep(0.1)
            if subprocess.run(["ps", "-p", str(pid)], capture_output=True, check=False).returncode != 0:
                break
        else:
            os.kill(pid, signal.SIGTERM)
        (SERVERS / f"{name}.json").unlink(missing_ok=True)
        step(tr("./build serve {name} stopped (port {port} freed)", name=name, port=info["port"]))
        ports.append(info["port"])
    return ports


def serve(which: str, root: Path, build: Callable[[], object], port: int,
          open_browser: bool) -> None:
    """Serve the folder ROOT of a site (WHICH: review or site) at once (the port is taken before
    the build), BUILD it, then again on every change; the open pages reload."""
    # the same server of this checkout, started earlier: replaced, its port reused
    for freed in stop(which):
        port = freed
    root.mkdir(parents=True, exist_ok=True)
    server = Server(root, port)
    server.start()
    SERVERS.mkdir(parents=True, exist_ok=True)
    pidfile = SERVERS / f"{which}.json"
    pidfile.write_text(json.dumps({"pid": os.getpid(), "port": server.port}))
    url = f"http://localhost:{server.port}/"
    what = tr("the review build") if which == "review" else tr("the site as published")
    if server.port != port:
        say(tr("port {port} is in use (another ./build serve still running?): "
               "port {other} instead", port=port, other=server.port))
    step(tr("{what} · {url} · Ctrl-C to stop", what=what, url=url))

    def now_is(text: str) -> str:
        return f"{time.strftime('%H:%M:%S')}  {text}"

    def rebuild() -> bool:
        try:
            build()
            server.version += 1
            host.REPORT.give_warnings()
            console.ok("\n" + now_is("✓ " + tr("up to date ({time})", time=host.REPORT.duration(
                time.time() - host.REPORT.started))))
            return True
        except BuildError as e:
            host.REPORT.give_warnings(stopped=True)
            console.error(f"{e} ({tr('the browser shows the last good build')})")
            return False

    try:
        before = snapshot()  # before the build: a file saved while it runs is built next
        rebuild()
        host.REPORT.compact = True
        if open_browser:
            open_url(url)
        while True:
            time.sleep(0.5)
            now = snapshot()
            if now == before:
                continue
            time.sleep(0.3)  # let an editor finish writing
            now = snapshot()
            changed = sorted(set(now) ^ set(before) | {f for f in now if before.get(f) != now[f]})
            before = now
            shown = ", ".join(str(Path(f).relative_to(host.ROOT)) for f in changed[:3])
            step("\n" + now_is(tr("changed: {files}",
                                   files=shown + (" …" if len(changed) > 3 else ""))))
            host.REPORT.restart()
            rebuild()
    except KeyboardInterrupt:
        step("\n" + tr("Stopped"))
    finally:
        server.httpd.shutdown()
        server.httpd.server_close()
        if pidfile.exists() and json.loads(pidfile.read_text())["pid"] == os.getpid():
            pidfile.unlink()
