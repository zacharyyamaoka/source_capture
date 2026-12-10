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
checks = [("page unchanged", check(stored))]
(site / "spec.html").write_text("<!doctype html><title>v2</title><p>Rated torque 10 Nm</p>")
checks.append(("page edited", check(stored)))
checks.append(("link, nothing stored", check(Source.from_url(url))))
(site / "spec.html").unlink()                                       # now it answers 404
checks.append(("page gone (404)", check(stored)))
server.shutdown()
for number, (what, entry) in enumerate(checks, 1):
    print(f"{number}.", entry["label"], end="")
    print(f" · fall back to {entry['fallback']['level']} {Path(entry['fallback']['path']).name}" if number == 4 else "")

# %%
# The four checks as a status board, drawn from the returned entries: the `status` word `check` gave (its `label` is
# the sentence printed above), and the stored copy it offers to fall back on (none for a link never captured).
import matplotlib.pyplot as plt

colors = {"live": "#2f9e44", "deviated": "#f08c00", "link-only": "#868e96"}   # unreachable / dead: red
figure, axes = plt.subplots(figsize=(6.4, 4))
axes.set_axis_off()
axes.set_xlim(0, 10)
axes.set_ylim(0, len(checks))
for row, (what, entry) in enumerate(checks):
    y = len(checks) - 1 - row
    status = entry["status"]
    axes.text(0.1, y + 0.5, what, va="center", fontsize=14, color="#212529")
    axes.add_patch(plt.Rectangle((4.4, y + 0.14), 3.6, 0.72, color=colors.get(status, "#e03131")))
    axes.text(6.2, y + 0.5, status, ha="center", va="center", fontsize=15, fontweight="bold", color="white")
    fallback = entry["fallback"]
    axes.text(8.2, y + 0.5, f"↩ {fallback['level']}" if fallback else "no copy", va="center", fontsize=13,
              color="#495057" if fallback else "#adb5bd")
figure.tight_layout()
