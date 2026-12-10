"""
01 · Make a Source
==================

Many entry points, one frozen type. A link is only a link (no network) until `.capture()` reads its bytes; a file on
disk is read and hashed as itself; text in memory is saved content-addressed so it can be cited like a file.
"""

import os
import tempfile
from pathlib import Path

from source_capture import Source

os.environ["SOURCE_MSGS_CACHE"] = tempfile.mkdtemp()  # where from_text saves; a scratch folder for this example
fixtures = Path("tests/fixtures") if Path("tests/fixtures").is_dir() else Path("../tests/fixtures")

link = Source.from_url("https://example.com/datasheet.pdf", title="A datasheet")
pdf = Source.from_file(fixtures / "j60-joint.pdf")
note = Source.from_text("# Pricing\n\nThe AK80-9 is $329.", title="A note")

for source in (link, pdf, note):
    print(f"{source.kind:5} saved={source.is_saved!s:5} {source.media_type:16} {(source.sha256 or '—')[:12]:12} {source.title}")

print(pdf.to_dict()["media_type"], Source.from_dict(pdf.to_dict()) == pdf)  # round-trips as a CONTRACT §5 `source`

# %%
# The three Sources as a picture, drawn from the objects above: what kind each is, its media type, whether its bytes
# are saved, and its id (the first characters of its sha256; a link has none until it is captured).
import matplotlib.pyplot as plt

columns = ["kind", "media type", "saved", "id (sha256)"]
figure, axes = plt.subplots(figsize=(6.4, 4))
axes.set_axis_off()
axes.set_xlim(0, 4)
axes.set_ylim(0, 4)
for column, name in enumerate(columns):
    axes.text(column + 0.5, 3.55, name, ha="center", va="center", fontsize=13, color="#495057")
for row, source in enumerate((link, pdf, note)):
    y = 2.5 - row
    cells = [source.kind, source.media_type.split(";")[0], "yes" if source.is_saved else "no",
             source.sha256[:8] if source.sha256 else "—"]
    axes.add_patch(plt.Rectangle((0.03, y - 0.42), 3.94, 0.84, color="#e7f5ff" if source.is_saved else "#f1f3f5"))
    for column, text in enumerate(cells):
        saved_cell = column == 2
        axes.text(column + 0.5, y + 0.12, text, ha="center", va="center", fontsize=15 if not saved_cell else 16,
                  fontweight="bold" if saved_cell else "normal",
                  color=("#2f9e44" if source.is_saved else "#868e96") if saved_cell else "#212529",
                  family="monospace" if column == 3 else None)
    axes.text(0.12, y - 0.27, source.title, ha="left", va="center", fontsize=11, color="#495057", style="italic")
figure.tight_layout()
