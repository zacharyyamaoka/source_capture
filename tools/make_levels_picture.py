"""Build docs/assets/capture-levels.png: the at-a-glance picture of a capture — a link in, a saved Source with its capture levels
out — from a REAL capture (this package's code, headless Chromium, a local page served from 127.0.0.1).

WHY a real capture, not a drawing (Zach, 2026-12-10: "aim to have a hero video/image/diagram on each home page that
really at a glance tells you what you want to see"; package standard: every picture shows the real thing). The left
panel is the stored snapshot.jpg with boxes from snapshot.json; the right is the folder the capture wrote, measured.

Run (needs the `capture` extra + chromium; SingleFile for the `single` level, skipped if missing):
    uv run --extra test --group docs python tools/make_levels_picture.py
"""

from __future__ import annotations

import http.server
import json
import tempfile
import threading
from functools import partial
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

from source_capture import CaptureConfig, Source, capture  # noqa: E402
from source_capture.levels import human  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "docs" / "assets" / "capture-levels.png"
HIGHLIGHT = ("rated", "torque", "peak")
ORANGE, INK, MUTED = "#e8590c", "#1f2328", "#6b7280"

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>AK80-9 actuator</title>
<link rel="stylesheet" href="style.css"></head><body><h1>AK80-9 actuator</h1>
<p>A quasi-direct-drive actuator for legged robots: quiet, light and back-drivable. Motor, 9:1 planetary gearbox and
driver in one housing.</p>
<table><tr><th>Parameter</th><th>Value</th></tr><tr><td>Rated torque</td><td>9 Nm</td></tr>
<tr><td>Peak torque</td><td>22 Nm</td></tr><tr><td>Rated speed</td><td>390 rpm</td></tr>
<tr><td>Weight</td><td>485 g</td></tr><tr><td>Gear ratio</td><td>9:1</td></tr></table>
<p>Rated torque is held continuously at 48 V without active cooling.</p></body></html>"""
STYLE = ("body{font:18px/1.5 sans-serif;margin:32px;max-width:620px;color:#222} h1{color:#1a3a6b}"
         "table{border-collapse:collapse} td,th{border:1px solid #999;padding:4px 12px} th{background:#eef2f8}")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run_capture(site: Path):
    (site / "style.css").write_text(STYLE)
    (site / "ak80-9.html").write_text(PAGE)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/ak80-9.html"
    root = site / "store"
    try:
        for keep in (("html", "snapshot", "pdf", "single", "archive"), ("html", "snapshot", "pdf", "archive")):
            try:
                return url, capture(Source.from_url(url, title="AK80-9"),
                                    CaptureConfig(keep=keep, root=root, out=root / "ak80-9", refresh=True))
            except Exception as error:  # SingleFile not installed: the picture shows the other levels
                print(f"keep={keep} failed ({error}); trying without single")
        raise SystemExit("capture failed")
    finally:
        server.shutdown()


def main() -> None:
    url, resolved = run_capture(Path(tempfile.mkdtemp()))
    source = resolved.source
    snapshot = Path(source.stored["snapshot"])
    words = json.loads(snapshot.with_name("snapshot.json").read_text())
    image = Image.open(snapshot).convert("RGB")
    crop_h = min(image.height, 500)
    crop = image.crop((0, 0, min(image.width, 640), crop_h))

    figure = plt.figure(figsize=(12, 5.4), dpi=110)
    figure.patch.set_facecolor("white")
    left = figure.add_axes([0.01, 0.02, 0.50, 0.82])
    left.imshow(crop)
    left.set_axis_off()
    boxed = 0
    for text, _xpath, _ordinal, x0, y0, x1, y1, *_parts in words["words"]:
        x, y = x0 * image.width, y0 * image.height
        if y > crop_h:
            continue
        hot = text.strip(".,:").lower() in HIGHLIGHT
        left.add_patch(Rectangle((x, y), (x1 - x0) * image.width, (y1 - y0) * image.height, fill=False,
                                 edgecolor=ORANGE if hot else "#4c8bf5", linewidth=2 if hot else 0.6,
                                 alpha=1 if hot else 0.7))
        boxed += 1
    figure.text(0.01, 0.935, "1 · a link in:  Source.from_url(url).capture(keep=…)", family="monospace", fontsize=13, color=INK,
                weight="bold")
    figure.text(0.01, 0.885, f"the stored snapshot: {len(words['words'])} words, each with its box "
                f"(orange: 'rated', 'torque', 'peak')", fontsize=10, color=MUTED)

    right = figure.add_axes([0.54, 0.03, 0.45, 0.83])
    right.set_axis_off()
    right.set_xlim(0, 1)
    right.set_ylim(0, 1)
    right.add_patch(FancyBboxPatch((0.0, 0.0), 1.0, 1.0, boxstyle="round,pad=0,rounding_size=0.03",
                                   facecolor="#f6f8fa", edgecolor="#d0d7de"))
    right.text(0.04, 0.93, "2 · a saved Source out", fontsize=14, weight="bold", color=INK)
    rows = [("origin", url.replace("http://", "")), ("kind", f"{source.kind}  ({source.media_type})"),
            ("sha256", source.sha256[:16] + "…"), ("retrieved_at", source.retrieved_at)]
    y = 0.84
    for key, value in rows:
        right.text(0.04, y, key, family="monospace", fontsize=9.5, color=MUTED)
        right.text(0.30, y, value, family="monospace", fontsize=9.5, color=INK)
        y -= 0.055
    y -= 0.03
    right.text(0.04, y, "capture levels kept, on disk (measured)", fontsize=11, weight="bold", color=INK)
    y -= 0.07
    sizes = {level.name: level for level in resolved.captured.levels}
    for name in resolved.captured.kept:
        level = sizes[name]
        right.add_patch(FancyBboxPatch((0.04, y - 0.018), 0.92, 0.058, boxstyle="round,pad=0,rounding_size=0.01",
                                       facecolor="white", edgecolor="#d0d7de"))
        right.text(0.07, y, name, family="monospace", fontsize=10.5, weight="bold", color=ORANGE)
        right.text(0.27, y, " + ".join(level.files), family="monospace", fontsize=9.5, color=INK)
        right.text(0.93, y, human(level.bytes) if level.bytes is not None else "—", family="monospace",
                   fontsize=9.5, color=INK, ha="right")
        y -= 0.075
    right.text(0.04, 0.04, "Local first: the next capture of this URL reads these files, no request.",
               fontsize=9, color=MUTED, style="italic")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUT, facecolor="white")
    with Image.open(OUT) as png:  # WHY quantize: keep the picture small (< ~200 KB) for the docs site
        png.convert("RGB").quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(OUT, optimize=True)
    print(f"{OUT} {OUT.stat().st_size // 1024} KB · kept {', '.join(resolved.captured.kept)} · {boxed} boxes drawn")


if __name__ == "__main__":
    main()
