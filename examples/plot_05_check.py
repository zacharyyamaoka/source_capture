"""
05 · Is it still there? Check a stored source against live
==========================================================

`check` answers in source-highlighter's CONTRACT §6 words: `live` (same sha256), `deviated` (the bytes changed),
`link-only` (nothing stored to compare), `unreachable (n of 3)` and `dead` (three failures a day apart). It always
returns the stored copy to fall back on. Here the local site changes its page between two checks, then is gone (404).
"""

import http.server
import tempfile
import threading
from functools import partial
from pathlib import Path

from source_capture import CaptureConfig, Source, capture, check

site = Path(tempfile.mkdtemp())
(site / "spec.html").write_text("<!doctype html><title>v1</title><p>Rated torque 9 Nm</p>")

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/spec.html"

stored = capture(Source.from_url(url), CaptureConfig(keep=("html",), root=site / "store")).source
print("1.", check(stored)["label"])
(site / "spec.html").write_text("<!doctype html><title>v2</title><p>Rated torque 10 Nm</p>")
print("2.", check(stored)["label"])
print("3.", check(Source.from_url(url))["label"])
(site / "spec.html").unlink()                                       # now it answers 404
entry = check(stored)
print("4.", entry["label"], "· fall back to", entry["fallback"]["level"], Path(entry["fallback"]["path"]).name)
server.shutdown()
