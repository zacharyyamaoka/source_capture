# System

The parts and how data flows through them, at a glance: many ways in, one `Source` out, local first and live as the
fallback. Drawn by hand from `source.py` and `resolver.py`; keep it true when they change.

<!-- --8<-- [start:diagram] -->
```mermaid
flowchart TB
  in(["Ways in: Source.from_url (a link, no network)<br/>· from_file · from_text · from_bundle"])
  in --> s1
  subgraph resolve ["capture(source, CaptureConfig): local first"]
    s1{"1 · saved path?<br/>2 · a local file?"}
    s1 -->|"no: a URL"| s3{"3 · a stored copy<br/>with every level in keep?"}
    s3 -->|"no, or refresh"| s4["4 · live, politely<br/>robots.txt · 1 req/s per host"]
    s4 -->|"keep = html only"| fetch["Fetcher<br/>one request, no browser"]
    s4 -->|"snapshot, pdf, single, archive"| browser["one headless Chromium visit<br/>builds every level, measures it"]
    s4 -->|"failed"| s5{"5 · a stored copy<br/>missing some levels?"}
    s5 -->|no| un(["Unavailable<br/>every place tried, and why"])
  end
  fetch --> store
  browser --> store
  s3 -->|yes| store
  s5 -->|yes| store
  store[("the store on disk<br/>bundles/sha256/ or out/")]
  store --> resolved
  s1 -->|yes| resolved
  resolved(["Resolved: source · where · missing · notes"]) --> src(["a saved Source<br/>.path · .sha256 · .stored levels"])
  src --> readers["read it: .text(), .read_bytes()<br/>address into it: selectors (PageBox, TextQuote, …)"]
  src -.->|"check(): live · deviated · dead"| status["status + the stored fallback"]
  readers -.-> highlighter[("source-highlighter")]
  readers -.-> others[("datasheet-extractor · markdownify · robotparts")]
```
<!-- --8<-- [end:diagram] -->

Solid arrows are this package; dotted arrows hand off to the packages built on it ([used by](graph.md)).
`CaptureConfig(offline=True)` stops before step 4; `refresh=True` skips step 3.

## The parts

| Part | Job | Code |
|---|---|---|
| `Source` | what a source is: origin, kind, sha256, saved path, the other levels kept; frozen, JSON round-trip | `src/source_capture/source.py` |
| Selectors | an address into a source: `TextQuote`, `TextPosition`, `XPath`, `Css`, `TableCell`, `Note`, `PageBox`, `Page`; compact strings `parse` reads back | `src/source_capture/selectors.py` |
| `CaptureConfig` | what to keep (`keep`), where (`root`, `out`), `refresh` / `offline` | `src/source_capture/config.py` |
| Resolver | the lookup order above; returns `Resolved` or raises `Unavailable` | `src/source_capture/resolver.py` |
| Fetcher | the polite request: robots.txt, pacing per host, refused hosts, redirects re-checked | `src/source_capture/fetch.py` |
| Levels | one headless visit builds every level, measures it, keeps what was asked | `src/source_capture/levels.py`, `browser.py`, `snapshot.py`, `archive.py`, `single.py` |
| Store | content-addressed bundles by sha256, retrievals per URL, locks across processes | `src/source_capture/cache.py` |
| Status | is it still there? `live`, `deviated`, `link-only`, `unreachable`, `dead`, with the stored fallback | `src/source_capture/status.py` |
| Replay | opens a stored `source.wacz` offline and diffs it against `snapshot.jpg` | `src/source_capture/replay.py` |
| CLI | `source-capture URL --keep …` (prints the size table), `source-capture check`, `install-singlefile` | `src/source_capture/cli.py` |
