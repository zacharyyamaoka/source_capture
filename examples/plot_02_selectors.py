"""
02 · Name a place in it: the eight selectors
============================================

A selector is an address into a source. Text-anchored (`TextQuote`, `TextPosition`, `XPath`, `Css`, `TableCell`,
`Note`) and geometry-anchored (`PageBox`, `Page`). Each has a compact string, the form a caller stores, that `parse`
reads back, and the contract §2 Location dict it stands for.
"""

from source_capture import Css, Note, Page, PageBox, TableCell, TextPosition, TextQuote, XPath, parse

for selector, kind in [
    (TextQuote("9 Nm", prefix="Rated torque ", suffix=" Peak"), "html"),
    (TextPosition(840, 846), "text"),
    (PageBox(2, 0.61, 0.40, 0.07, 0.02), "pdf"),
    (Page(33), "pdf"),
    (XPath("/html/body/main/table[1]/tr[2]/td[2]"), "html"),
    (Css("table#specs td"), "html"),
    (TableCell(2, 2), "html"),
    (Note(heading="Pricing"), "text"),
]:
    compact = selector.compact()
    print(f"{type(selector).__name__:12} {compact}")
    print(f"{'':12} → {selector.to_location(kind)}   parse() round-trips: {parse(compact) == selector}")

# %%
# Geometry-anchored selectors, drawn where they point. The fixture datasheet's measured boxes
# (`j60-joint.locations.json`) become `PageBox`es; each is stored as its compact string, and what is drawn is
# `parse(compact)` of that string on page 2 of the fixture PDF, rendered with PDFium.
import json
from pathlib import Path

import matplotlib.pyplot as plt
import pypdfium2

fixtures = Path("tests/fixtures") if Path("tests/fixtures").is_dir() else Path("../tests/fixtures")
measured = json.loads((fixtures / "j60-joint.locations.json").read_text())
stored = [PageBox(measurement["page"], measurement["box"][0], measurement["box"][1], measurement["box"][2] - measurement["box"][0], measurement["box"][3] - measurement["box"][1],
                  id=measurement["id"], label=measurement["label"]).compact() for measurement in measured]
boxes = [parse(compact) for compact in stored]
for compact in stored:
    print(compact)

page = pypdfium2.PdfDocument(fixtures / "j60-joint.pdf")[boxes[0].page - 1]
image = page.render(scale=2).to_pil()
left, right, top, bottom = 0.08, 0.92, 0.07, 0.44   # the spec table's top rows, cropped to 16:10
figure, axes = plt.subplots(figsize=(6.4, 4))
axes.imshow(image.crop((int(left * image.width), int(top * image.height), int(right * image.width),
                        int(bottom * image.height))))
axes.set_axis_off()
for box in boxes:
    x, y = (box.x - left) * image.width, (box.y - top) * image.height
    below = box.id == "peak-torque-label"     # the middle label goes under its box, clear of its neighbours
    axes.add_patch(plt.Rectangle((x - 4, y - 4), box.w * image.width + 8, box.h * image.height + 8,
                                 fill=False, edgecolor="#ff922b", linewidth=3))
    axes.annotate(box.label, (x + box.w * image.width / 2, y + box.h * image.height + 4 if below else y - 4),
                  xytext=(0, -24 if below else 12), textcoords="offset points", ha="center", fontsize=12, fontweight="bold", color="#ff922b",
                  bbox=dict(boxstyle="round,pad=0.2", facecolor="#212529", edgecolor="none"))
figure.tight_layout()
