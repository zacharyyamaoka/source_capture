# Contract

What goes in, what comes out, and what it refuses. Anything a caller may rely on is written here; anything not
written here may change.

```mermaid
flowchart LR
    in(["a Source or a URL or a path<br/>+ CaptureConfig: keep · root · out · refresh · offline"]) --> sc["capture(source, config)"]
    sel(["a selector string<br/>or one of the eight"]) --> parse["parse / compact / to_location"]
    sc --> out(["Resolved: source · where · directory<br/>missing · notes · captured"])
    sc -->|"nothing stored, nothing live"| un(["Unavailable: every place tried, and why"])
    sc -->|"a browser level without the extra"| bu(["BrowserUnavailable"])
    parse --> loc(["compact string · contract §2 Location"])
    parse -->|"cannot address that kind"| unc(["Unconvertible"])
```

## In

- **A source**: a `Source` (from `Source.from_url`, `from_file`, `from_text`, `from_bundle` or `from_dict`), or a
  plain string — an http(s) URL or a local path.
- **A `CaptureConfig`** (optional): `keep` — the levels to keep, of `link`, `html`, `snapshot`, `pdf`, `single`,
  `archive` (`link` is always kept; a PDF or an image has one level, its own bytes); `root` — the store; `out` —
  where the kept levels go (also searched first); `refresh` — ask live even when a stored copy exists; `offline` —
  never ask live.
- **A selector** (to `parse` or build): the eight in `source_capture.selectors` — `TextQuote`, `TextPosition`,
  `XPath`, `Css`, `TableCell`, `Note`, `PageBox`, `Page` — each with a compact string form.

## Out

- `capture(source, config)` → **`Resolved`**: `source` (saved: `.path` is the primary bytes, `.stored` the other kept
  levels), `where` (`saved` | `file` | `stored` | `live`), `directory`, `missing` (levels asked for that this copy
  does not hold), `notes` (what failed on the way), `captured` (the measured levels, when the browser ran just now).
- `Source.capture(config)` → the saved **`Source`**, so it chains.
- `Source.to_dict()` → a source-highlighter CONTRACT §5 Reference `source` (`url`, `media_type`, `sha256`, `stored`,
  `retrieved_at`), plus `kind`, `path`, `title`. `Source.from_dict` reads it back.
- `selector.compact()` / `parse(text)` round-trip; `selector.to_location(kind)` → the contract §2 Location dict.
- `check(source, previous=…)` → a status entry: `status` (`live`, `deviated`, `link-only`, `unreachable`, `dead`),
  `label`, `why`, `failures`, `fallback` (the best stored copy: html → snapshot → archive → pdf) and `links` (the
  original URL and that copy).
- Bytes on disk: a bundle directory per page (`source.json` + one file set per kept level, see
  [the levels](levels.md)), content-addressed by sha256 in the store.

## Refuses (and says why)

- **`Unavailable`** — no stored copy and no live bytes. `.tried` lists every place looked and why it failed;
  `.refused` is True when the live request was not made at all (robots.txt, a refused host) rather than made and
  failed.
- **`BrowserUnavailable`** (an `ImportError`) — `keep` asks for a level only the browser builds and the `capture`
  extra is not installed. Only an explicit config raises it; `Source.capture()` with no config shrinks to `html`.
- **`FetchRefused`** (from the `Fetcher` itself) — robots.txt says no, or the host is never fetched (McMaster-Carr,
  Octopart/Nexar). Through `capture` it surfaces as `Unavailable` with `.refused` True.
- **`ValueError`** — `refresh` and `offline` together; `from_url` given something that is neither a URL nor an
  absolute path; `from_text` given a media type that is not text.
- **`Unconvertible`** (a `ValueError`) — a selector that cannot address a source of that kind, or cannot be pinned in
  that source's text.
