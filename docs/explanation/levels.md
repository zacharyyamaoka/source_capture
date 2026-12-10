# The levels (fidelity)

One headless-browser visit builds every level and measures it; the ones you keep stay, the rest are deleted. The size
is this page's, measured, not an average (Zach, 2026-10-29: "provide all the options and then provide the estimate of
the storage size, so then the user can pick").

| level | files | what it gives |
|---|---|---|
| `link` | `source.json` | where and when (always kept: the record of the rest) |
| `html` | `source.html` | the main document's bytes exactly as delivered |
| `snapshot` | `snapshot.jpg` + `snapshot.json` | the full page as a JPEG + every visible word's box on it |
| `pdf` | `snapshot.pdf` | the browser's print of the page |
| `single` | `single.html` | the rendered page as one self-contained HTML file (SingleFile; a second visit) |
| `archive` | `source.wacz` | every response of the visit, replayable offline (WARC in WACZ) |

For scale, Markdownify's capture trial (2026-11-05) measured a shop page (CubeMars AK80-9) at html 167 KB, snapshot
1.5 MB, pdf 5.2 MB, archive 6.1 MB, single 3.6 MB
([trial](https://github.com/zacharyyamaoka/markdownify/blob/main/docs/research/2026-11-05-capture-trial.md)).
A PDF or an image has one level: its own bytes. `keep` of just `html` never starts a browser (one polite request).

The levels are markdownify CONTRACT §2.1's; new ones are out of scope. See them measured on a small page in
[gallery 04](../gallery/plot_04_levels_snapshot.md).
