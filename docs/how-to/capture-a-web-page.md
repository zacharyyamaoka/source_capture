# Capture a web page

The method `Source.capture(config)` returns the saved `Source`, so it chains:

```python
from source_capture import CaptureConfig, PageBox, Source, parse

src = Source.from_url("https://example.com/").capture(CaptureConfig(keep=("html", "snapshot")))  # a saved Source
box = parse("page=2&xywh=percent:61,40,7,2")          # == PageBox(2, 0.61, 0.40, 0.07, 0.02); box.compact() back
src.highlight(box).show("box")                         # needs source-highlighter; nothing else here does
```

The function `capture(source, config)` returns the full `Resolved` record (where it came from, levels missing, notes):

```python
from pathlib import Path

from source_capture import CaptureConfig, Source, capture, size_table

config = CaptureConfig(keep=("html", "snapshot"), out=Path("example"))
first = capture(Source.from_url("https://example.com/", title="Example"), config)
print(first.where, first.source.kind, first.source.sha256[:12], sorted(first.source.stored))
print(size_table(first.captured, dry_sizes=False))

again = capture(Source.from_url("https://example.com/"), config)   # local first: no request this time
print(again.where, again.source.sha256 == first.source.sha256)
```

Real output (2026-12-10):

```text
live html 25ddf2c883e0 ['snapshot']
level     files                         bytes     size                                           kept
link      source.json                     973    973 B                                           kept
html      source.html                     577    577 B  400 B gzipped                            kept
snapshot  snapshot.jpg + snapshot.json  67282  67.3 KB  1280×800 px, 133 words boxed             kept
pdf       snapshot.pdf                  91704  91.7 KB                                           deleted
single    single.html                                —  a second visit; --keep single builds it  not built
archive   source.wacz                    6584   6.6 KB  2 responses, 2.5 KB of bodies            deleted
every level built 167.1 KB; kept link, html, snapshot: 68.8 KB
stored True
```

What it saved, drawn (all six levels kept, on a small local page — `tools/make_levels_picture.py`): the snapshot with every
word's box from `snapshot.json`, and the folder's files.

<figure markdown>
![A captured page's snapshot with its word boxes beside the capture levels on disk](../assets/capture-levels.png)
</figure>

The same from the shell:

```bash
source-capture https://example.com/ --keep html,snapshot --out example
source-capture https://example.com/ --dry-sizes          # measure every level, keep nothing
source-capture check example                              # still there? still the same bytes?
```

`keep` of just `html` never starts a browser (one polite request). With no config and no `capture` extra installed,
`Source.capture()` shrinks to that; an explicit config never shrinks — it raises `BrowserUnavailable`.
`CaptureConfig(refresh=True)` asks live anyway; `offline=True` never does. Which levels to keep:
[the levels](../explanation/levels.md); where it looks first: [where it looks](../explanation/where-it-looks.md).
