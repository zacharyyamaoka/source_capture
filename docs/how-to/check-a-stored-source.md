# Check a stored source against live

```mermaid
flowchart LR
    s(["a Source + the previous entry"]) --> c["check(source, previous=…)"]
    c -->|"same sha256"| live(["live"])
    c -->|"different bytes"| dev(["deviated"])
    c -->|"no sha256 stored"| lo(["link-only"])
    c -->|"failed, fewer than 3 a day apart"| un(["unreachable (n of 3)"])
    c -->|"failed 3 times, a day apart"| dead(["dead"])
    c --> fb["always: both links + the stored copy to fall back on"]
```

```python
from source_capture import Source, check

entry = check(Source.from_bundle("example"), previous=None)   # `previous`: this source's entry from an earlier check
print(entry["status"], entry["label"], entry["fallback"], entry["links"])
```

`check` answers in source-highlighter's CONTRACT §6 words:

| status | means |
|---|---|
| `live` | reachable, and the same sha256 as the cited copy |
| `deviated` | reachable, but the bytes differ from the cited copy |
| `link-only` | reachable, but nothing was stored to compare with (the Source has no sha256) |
| `unreachable` | failed fewer than three times a day apart (`unreachable (n of 3)`); a robots.txt refusal is `not checked` and never counts |
| `dead` | failed three times, each at least a day after the last counted one (InternetArchiveBot's rule) |

It always returns both links and the stored copy to fall back on (html → snapshot → archive → pdf). Pass the previous
entry back as `previous=` so failures accumulate toward `dead`; from the shell, `source-capture check TARGET
--history history.json` keeps that file for you.

The *quote*-level check (is the cited text still found exactly once) stays in
[source-highlighter](https://github.com/zacharyyamaoka/source-highlighter), which needs its location resolver for it.
A worked run against a local site: [gallery 05](../gallery/plot_05_check.md).
