# Scope

What this package does, and what it leaves to others. Moved here from the README (Zach, 2026-12-11: "really slim it
down... most of the stuff should be in the documentation"); the docs home includes the marked section.

```mermaid
flowchart LR
    in(["a URL, a local file<br/>or a stored copy"]) --> sc["source_capture<br/>Source · selectors · capture · check"]
    sc --> out(["a Source saved on this disk<br/>at the levels you keep"])
    sc -.->|"out of scope"| md["markdownify<br/>to markdown, find words"]
    sc -.->|"out of scope"| hl["source-highlighter<br/>draw highlights, check quotes"]
```

<!-- --8<-- [start:scope] -->
**In scope:**

- **`Source`** (what a source is) and the **eight location selectors** (an address into one), stdlib only. They moved
  in from [source_msgs](https://github.com/zacharyyamaoka/source_msgs) (archived; its tags v0.1/v0.2 still install)
  in v0.3.
- **Getting a source's bytes onto this disk**, local first, live as the fallback, at the
  [levels](https://zacharyyamaoka.github.io/source_capture/explanation/levels/) you keep, with each level's size
  measured on that page.
- **Checking a stored source against live** at the byte level: `live`, `deviated`, `link-only`, `unreachable`, `dead`.

**Out of scope, and where to look instead:**

- Converting a source to markdown, or finding words in it — [markdownify](https://github.com/zacharyyamaoka/markdownify)
  (`Source.to_markdown()` is gone since v0.3).
- Drawing highlights, or checking that a cited *quote* is still there — [source-highlighter](https://github.com/zacharyyamaoka/source-highlighter).
- Crawling: one source at a time, on request. New capture levels: the six are markdownify CONTRACT §2.1's.
<!-- --8<-- [end:scope] -->
