"""
03 · Capture a page: local first, live as the fallback
======================================================

`keep=("html",)` saves the bytes one polite request gets — no browser. The second capture of the same URL finds the
stored copy and never asks the site again. `offline=True` never asks at all, and says where it looked.

The "site" is a local `http.server` serving the committed fixture page, so this runs offline. Below the printout: the
same three calls drawn — for each, the places it looked in order, which one answered and why the others did not.
"""

import http.server
import tempfile
import threading
from functools import partial
from pathlib import Path

import matplotlib.pyplot as plt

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
    missed = error
    for where, why in error.tried:
        print(f"tried {where}: {why.replace(str(config.root), '<store>')}")
server.shutdown()

# %%
# The three calls as a picture, drawn from what they returned: each `Resolved.notes` / `Unavailable.tried` entry is
# a place looked at that did not answer (grey); `Resolved.where` is the place that did (green).
steps = ["stored copy", "live"]                        # a URL skips "saved path" and "local file"
answered = {"stored": "stored copy", "live": "live"}
calls = [("1st capture", first.where, dict(note.split(": ", 1) for note in first.notes)),
         ("2nd capture", again.where, dict(note.split(": ", 1) for note in again.notes)),
         ("offline, unseen URL", None, dict(missed.tried))]
figure, axes = plt.subplots(figsize=(6.4, 4))
for row, (label, where, tried) in enumerate(calls):
    y = len(calls) - 1 - row
    for column, step in enumerate(steps):
        if where is not None and answered.get(where) == step:
            color, text = "#2f9e44", f"answered\n({where})"
        elif step in tried:
            why = tried[step]
            color, text = "#adb5bd", "none stored" if why.startswith("none") else why.replace(" (", "\n(")
        else:
            color, text = "#f1f3f5", "not\nreached"
        axes.add_patch(plt.Rectangle((column + 0.05, y + 0.1), 0.9, 0.8, color=color))
        axes.text(column + 0.5, y + 0.5, text, ha="center", va="center", fontsize=13,
                  color="white" if color == "#2f9e44" else "#212529")
    if where is None:
        axes.text(len(steps) + 0.05, y + 0.5, "→ Unavailable", va="center", fontsize=12, color="#c92a2a")
axes.set_xlim(0, len(steps) + 0.9)
axes.set_ylim(0, len(calls))
axes.set_xticks([column + 0.5 for column in range(len(steps))], steps)
axes.xaxis.tick_top()
axes.set_yticks([len(calls) - 0.5 - row for row in range(len(calls))], [label.replace(", ", ",\n") for label, *_ in calls])
axes.tick_params(length=0, labelsize=12)
for side in axes.spines.values():
    side.set_visible(False)
figure.tight_layout()
