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
