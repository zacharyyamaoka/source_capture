"""A local site on 127.0.0.1 (`http.server`): robots.txt allows everything except /private/. Nothing here touches the
network. The page and its sub-resources are markdownify's tests/test_capture.py site, moved with the code."""

import gzip
import http.server
import threading

import pytest

PAGE = b"""<!doctype html>
<html><head><meta charset="utf-8"><title>AK80-9 test page</title>
<link rel="stylesheet" href="/style.css"></head>
<body>
<header><nav><a href="/">Home</a> <a href="/products">Products</a></nav></header>
<main>
<h1>AK80-9 actuator</h1>
<p>Rated torque <b>9</b>Nm at 48&nbsp;V, quiet and light.</p>
<table id="specs"><tr><th>Parameter</th><th>Value</th></tr>
<tr><td>Rated torque</td><td>9 Nm</td></tr>
<tr><td>Peak torque</td><td>18 Nm</td></tr></table>
<div class="spacer"></div>
<p><img src="/pic.png" alt="Front view of the actuator" loading="lazy" width="120" height="80"></p>
<p id="bottom">Bottom line text</p>
</main>
<script src="/app.js"></script>
</body></html>
"""
STYLE = b"body{font:16px/1.4 sans-serif;margin:24px;color:#111;background:#fff} .spacer{height:1600px} " \
        b"table{border-collapse:collapse} td,th{border:1px solid #888;padding:4px 10px}"
APP = b"document.body.insertAdjacentHTML('beforeend', '<p id=added>Added by script</p>');"
# A 2x2 red PNG.
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000002000000020802000000fdd49a73000000164944415478"
                    "9c63f8cfc0f01f0418c0ffff0300ff0bfe01e3bd6e1c0000000049454e44ae426082")
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
STEP = b"ISO-10303-21;\nHEADER;\nFILE_NAME('part.step');\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"


class Site(http.server.BaseHTTPRequestHandler):
    hits: list[str] = []
    changing = b"<!doctype html><title>v1</title><p>version one</p>"

    def log_message(self, *args):
        pass

    def do_GET(self):
        Site.hits.append(self.path)
        routes = {"/page": (PAGE, "text/html; charset=utf-8"), "/style.css": (STYLE, "text/css"),
                  "/app.js": (APP, "application/javascript"), "/pic.png": (PNG, "image/png"),
                  "/doc.pdf": (PDF, "application/octet-stream"),
                  "/part.step": (STEP, "application/octet-stream"),
                  "/changing": (Site.changing, "text/html"),
                  "/robots.txt": (b"User-agent: *\nDisallow: /private/\n", "text/plain"),
                  "/hop": (b"<!doctype html><title>hop</title><p>Moving on</p>"
                           b"<script>setTimeout(() => location.replace('/page'), 50)</script>", "text/html")}
        if self.path == "/old":
            self.send_response(302)
            self.send_header("Location", "/page")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path not in routes:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body, content_type = routes[self.path]
        encoding = None
        if self.path == "/style.css":   # gzip on the wire: the archive must store it decoded, and say so
            body, encoding = gzip.compress(body), "gzip"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="session")
def site():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


class FakeTime:
    """A clock that only moves when the fetcher sleeps (source-highlighter's tests/test_check.py)."""

    def __init__(self, start: float):
        self.now = start

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(autouse=True)
def _no_user_chrome(monkeypatch):
    """WHY: the user_chrome rung opens a tab in Zach's real Chrome; no test reaches it unless it injects a fake."""
    monkeypatch.setenv("SOURCE_CAPTURE_USER_CHROME", "0")
