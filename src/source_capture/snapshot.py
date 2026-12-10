"""The `snapshot` capture level's words (markdownify CONTRACT §2.1, §3.3): every visible word's box as the browser
measured it, stored beside `snapshot.jpg`. The writing half of Markdownify's `capture_snapshot.py`, extracted
2026-12-10; attaching boxes to a conversion and checking them stay in Markdownify (they need its converter).

`snapshot.json` (compact; one row per measured word):

    {"schema": "markdownify/snapshot@0", "image": "snapshot.jpg", "width": <px>, "height": <px>,
     "css_width": …, "css_height": …, "xpaths": ["/html/body/…", …],
     "words":  [[text, xpath_index, ordinal, x0, y0, x1, y1(, parts)], …],   # boxes 0–1 of the image, top-left
     "images": [[alt, xpath_index, x0, y0, x1, y1], …]}               # <img alt>: the converter writes alt text

`parts`, only for a word written across several text nodes ("<b>9</b>Nm"): [[characters, box or null], …] per node.

How a converter word finds its box (`attach`): its grounding's `source_range` names the inventory word(s) it came
from, exactly; each inventory word's key is its xpath and its ordinal among that xpath's words, which the browser's
walk (`source_capture.browser`) computes the same way; the key gives the measured box. WHY keys and not text: the
xpath + offset is already exact, while a text match on CubeMars would pin a spec cell to one of the menu's many
copies of the same model name. Only where the page's scripts changed the DOM (so a key's text no longer agrees) does
a word fall back to the order of the text: runs of at least `MIN_RUN` equal words in the same order.

A markdown word covering part of a source word gets the boxes of the text nodes it covers (`parts`), and inside a
node its share of the width by character count (WHY: one box per text node is what the browser measured;
per-character boxes would triple snapshot.json for the rare partial word).
"""

from __future__ import annotations

import io
import json

# WHY the schema keeps Markdownify's name: every snapshot.json already written says it, and readers match on it.
SCHEMA = "markdownify/snapshot@0"
IMAGE_NAME = "snapshot.jpg"
WORDS_NAME = "snapshot.json"
DIGITS = 5          # 0–1 coordinates to 1e-5: a fifth of a pixel on a 20 000 px tall page


# --- writing ----------------------------------------------------------------------------------------------------
def words_file(measured: dict, image_jpeg: bytes) -> dict:
    """snapshot.json's content from the browser's walk and the screenshot it describes."""
    from PIL import Image

    with Image.open(io.BytesIO(image_jpeg)) as image:
        width, height = image.size
    xpaths: dict[str, int] = {}

    def number(xpath: str) -> int:
        return xpaths.setdefault(xpath, len(xpaths))

    def scaled(box) -> list[float]:
        x0, y0, x1, y1 = box
        return [round(min(max(x0 / width, 0.0), 1.0), DIGITS), round(min(max(y0 / height, 0.0), 1.0), DIGITS),
                round(min(max(x1 / width, 0.0), 1.0), DIGITS), round(min(max(y1 / height, 0.0), 1.0), DIGITS)]

    # WHY divide CSS px by image px: the context runs at device_scale_factor 1, so one CSS px is one image px; the
    # page's own size is recorded too, so a screenshot Chromium cropped (> 16 384 px wide, say) shows up as a mismatch.
    words = []
    for text, xpath, ordinal, box, *parts in measured["words"]:
        row = [text, number(xpath), ordinal, *scaled(box)]
        if parts:
            row.append([[characters, scaled(part) if part else None] for characters, part in parts[0]])
        words.append(row)
    images = [[alt, number(xpath), *scaled(box)] for alt, xpath, box in measured["images"]]
    return {"schema": SCHEMA, "image": IMAGE_NAME, "width": width, "height": height,
            "css_width": measured["css_width"], "css_height": measured["css_height"], "walked": measured["walked"],
            "xpaths": list(xpaths), "words": words, "images": images}


def dump(content: dict) -> bytes:
    return json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


