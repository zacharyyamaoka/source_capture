"""
04 · Pick the fidelity: what each level costs
=============================================

One headless-browser visit builds every level and measures it; the ones you keep stay, the rest are deleted. The table
is this page's sizes, measured, not an average. The page is a small one written by the example and served
from 127.0.0.1. Below the table: the kept `snapshot` level — the full page as a JPEG, with
every visible word's box on it (`snapshot.json`), a few drawn on top.
"""

import http.server
import json
import subprocess
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from PIL import Image

from source_capture import CaptureConfig, Source, capture, size_table

# Playwright's browser is a separate download; this is a no-op when it is already there (a fresh CI clone has none).
subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)

# A small page with a stylesheet, so the archive has more than one response to keep.
site = Path(tempfile.mkdtemp())
(site / "style.css").write_text("body{font:18px/1.5 sans-serif;margin:32px;max-width:640px} td,th{border:1px solid #999;padding:4px 10px}")
(site / "spec.html").write_text("""<!doctype html><html><head><meta charset="utf-8"><title>AK80-9 actuator</title>
<link rel="stylesheet" href="style.css"></head><body><h1>AK80-9 actuator</h1>
<p>A quasi-direct-drive actuator for legged robots: quiet, light and back-drivable.</p>
<table><tr><th>Parameter</th><th>Value</th></tr><tr><td>Rated torque</td><td>9 Nm</td></tr>
<tr><td>Peak torque</td><td>18 Nm</td></tr><tr><td>Rated speed</td><td>390 rpm</td></tr></table>
<p>Rated torque is held continuously at 48 V without active cooling.</p></body></html>""")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/spec.html"

root = site / "store"
resolved = capture(Source.from_url(url), CaptureConfig(keep=("html", "snapshot"), root=root, out=root / "ak80-9"))
server.shutdown()
print(resolved.where, sorted(resolved.source.stored))
print(size_table(resolved.captured, dry_sizes=False))

# %%
# The snapshot, with the boxes `snapshot.json` measured for "Rated" and "torque" drawn on it. Each word row is
# `[text, xpath_index, ordinal, x0, y0, x1, y1]`, the box as fractions of the image, top-left origin.
snapshot = Path(resolved.source.stored["snapshot"])
words = json.loads(snapshot.with_name("snapshot.json").read_text())
image = Image.open(snapshot)
crop = image.crop((0, 0, min(image.width, 760), min(image.height, 420)))
figure, axes = plt.subplots(figsize=(7.6, 4.2))
axes.imshow(crop)
axes.set_axis_off()
for text, _xpath, _ordinal, x0, y0, x1, y1, *_parts in words["words"]:
    if text.strip(".,:").lower() in ("rated", "torque"):
        x, y = x0 * image.width, y0 * image.height
        axes.add_patch(Rectangle((x, y), (x1 - x0) * image.width, (y1 - y0) * image.height,
                                 fill=False, edgecolor="#e8590c", linewidth=2))
figure.tight_layout()
