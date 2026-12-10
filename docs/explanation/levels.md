# The levels (fidelity)

```mermaid
flowchart LR
  url(["a web page URL"]) --> visit["one headless Chromium visit<br/>(levels.capture)"]
  url -->|"keep = link, html only"| plain["one polite request<br/>no browser"]
  visit --> link["link · source.json<br/>where + when"]
  visit --> html["html · source.html<br/>the bytes as delivered"]
  visit --> snap["snapshot · snapshot.jpg + .json<br/>the page + every word's box"]
  visit --> pdf["pdf · snapshot.pdf<br/>the browser's print"]
  visit --> arch["archive · source.wacz<br/>every response, replayable"]
  visit -.->|"a second visit, only if kept"| single["single · single.html<br/>SingleFile"]
  plain --> link
  plain --> html
  link & html & snap & pdf & arch & single --> keep{"in keep?"}
  keep -->|yes| disk[("kept on disk")]
  keep -->|no| gone["deleted<br/>(its size still reported)"]
```

From least to most of the page: `link` is a pointer, `html` the bytes, `snapshot` what a reader saw, `pdf` a print of
it, `single` the rendered page as one file, `archive` the whole visit. What a kept set looks like on disk, measured on
a small page (the [home](../index.md) picture, made by `tools/make_hero.py`):

<figure markdown>
![The stored snapshot of a small page with every word boxed, beside the six capture levels kept on disk with their sizes](../assets/hero.png)
</figure>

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
