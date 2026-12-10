"""
03 · Capture a page: local first, live as the fallback
======================================================

`keep=("html",)` saves the bytes one polite request gets — no browser. The second capture of the same URL finds the
stored copy and never asks the site again. `offline=True` never asks at all, and says where it looked.

The "site" is a local `http.server` serving the committed fixture page, so this runs offline.
"""

import http.server
import tempfile
import threading
from functools import partial
from pathlib import Path

from source_capture import CaptureConfig, Source, Unavailable, capture

fixtures = Path("tests/fixtures") if Path("tests/fixtures").is_dir() else Path("../tests/fixtures")

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(fixtures.resolve())))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/cubemars-ak80-9.html"

config = CaptureConfig(keep=("html",), root=Path(tempfile.mkdtemp()))   # a scratch store for this example
first = capture(Source.from_url(url, title="AK80-9"), config)
print(first.where, first.source.kind, first.source.sha256[:12], Path(first.source.path).name)

again = capture(Source.from_url(url), config)                              # local first: no request this time
print(again.where, again.source.sha256 == first.source.sha256)

try:
    capture(Source.from_url(url.replace("ak80-9", "never-seen")), CaptureConfig(root=config.root, offline=True))
except Unavailable as error:
    for where, why in error.tried:
        print(f"tried {where}: {why.replace(str(config.root), '<store>')}")
server.shutdown()
