# When a download fails

```mermaid
flowchart LR
    T[target: URL or owner/repo@ref:path] --> G{github rung<br/>repository link?}
    G -- yes --> R[raw.githubusercontent.com / contents API<br/>pinned to the commit sha] --> F[Fetched]
    G -- no --> P[plain: polite fetch<br/>robots advisory under local]
    P -- bytes --> F
    P -- empty JS page --> B[browser: headless render] --> F
    P -- bot wall --> W[Blocked: bot wall<br/>never rendered or retried] --> A
    P -- 404 / error --> A[alternates: sibling domains,<br/>Wayback, maker GitHub org<br/>each must name the model]
    B -- fails --> A
    A -- found --> F
    A -- none --> X[Blocked or NotFound<br/>with every attempt]
```

--8<-- "README.md:failed-downloads"

## From Python

```python
from source_capture import Blocked, Fetched, NotFound, fetch_ladder

outcome = fetch_ladder("https://github.com/mjbots/fdcanusb/blob/eb2c369/hw/ref/tcan334.pdf")
if isinstance(outcome, Fetched):
    print(outcome.via, outcome.note, [file.path for file in outcome.files])
else:                                  # Blocked or NotFound: say why, look elsewhere, keep going
    print(type(outcome).__name__, [(a.rung, a.result, a.reason) for a in outcome.tried])
```

`resolve()` / `Source.capture()` use the same pieces: a repository file link is read from its pinned raw URL, and a
live failure tries the alternates before `Unavailable` (whose `.outcome` is `"blocked"` or `"not_found"`).

## What GitHub costs

Directory listings and commit pins use the REST API through the signed-in `gh` CLI when there is one (5000 requests
an hour); without it the unauthenticated API allows 60 an hour per IP, shared by every agent on the machine. File bytes
always come from raw.githubusercontent.com, which has no such limit.
