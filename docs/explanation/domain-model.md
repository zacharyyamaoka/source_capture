# Domain model

The types this package speaks, with their fields and functions: first as Python stubs (what you'd type
to use them; bodies are `...`), then as blocks. Both are drawn
from the code on every docs build (`tools/mkdocs_hooks/domain_model.py`), so they can't drift. Arrows: `<|--` the
other type is a kind of this one, `-->` a field holds the other type, `..>` a function or method returns it. Boxes
group the types by module.

**What they mean, and how one becomes the next:**

- **`Source`** is a cited source and what was saved of it. It starts as a link (`from_url`: `sha256` and `path` are
  None) or already saved (`from_file`, `from_text`, `from_bundle`). `capture()` turns a link into a saved Source:
  `path` is the primary bytes, `stored` the other levels kept (snapshot, pdf, single, archive → their paths).
- **`CaptureConfig`** says what to keep of it (`keep`: the capture levels) and where (`root`, `out`).
- **`Resolved`** is the full answer of `capture(source, config)`: the saved `source`, `where` it came from (`saved`,
  `file`, `stored`, `live`), the levels still `missing`, the `notes` on the way. **`Unavailable`** is the no-answer,
  listing everywhere it looked. **`Captured`** + **`Level`** are a live browser visit's measured levels (the size table).
- **Selectors** (`TextQuote`, `PageBox`, …) are addresses into a saved Source's bytes; `parse` reads their compact
  string form, `to_location(kind)` gives the contract dict. A highlighter takes a Source plus selectors.

<!-- domain-model — generated from the public API (Griffe) at build time -->
