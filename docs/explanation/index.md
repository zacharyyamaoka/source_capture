# Explanation

The why behind the package:

- [Scope](scope.md) — what it does, and what it leaves to other packages.
- [System](system.md) — the parts and how a link becomes a saved Source, as one diagram.
- [Domain model](domain-model.md) — the types it speaks, generated from the code.
- [Contract](contract.md) — what goes in, what comes out, what it refuses.
- [The levels](levels.md) — how much of a web page to keep, and what each level costs.
- [Where it looks, and why it is polite](where-it-looks.md) — local first, live as the fallback; the store; robots.txt and pacing.
- [Release gate](release-gate.md) — every promise in the API, one test each; green → tag.
- [Decisions](../peps/index.md) — the forks it took and why.
- [Built on · Used by](graph.md) — where it sits among the other packages.

**Could migrate here:** source-highlighter's `fetch.py` and the source-level half of its `check.py`. robotparts'
`tools/ingestor/fetch.py` + `cache.py` (the older copy Markdownify's were adapted from) stay separate on purpose: their
cache layout, image acceptance, user agent and field names differ, and robotparts' stored records depend on them.

**Where it came from:** `Source` and the selectors moved in from
[source_msgs](https://github.com/zacharyyamaoka/source_msgs) (archived; its tags v0.1/v0.2 still install) in v0.3,
2026-12-10. The capture code was extracted 2026-12-10 from Markdownify's `fetch.py`, `cache.py`, `capture*.py` and
source-highlighter's `check.py` (same author, MIT). SingleFile (AGPL-3.0) runs unmodified as its own process.
