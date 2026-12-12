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
    A -- none, after a bot wall --> C[user_chrome: the page in the user's own Chrome<br/>Claude in Chrome sub-agent, new tab, one at a time]
    A -- none, no wall --> X[Blocked or NotFound<br/>with every attempt]
    C -- page text + links, files --> F
    C -- challenge seen / needs sign-in /<br/>no Chrome ready --> X
```

A failed download is never handed to a person. `source-capture fetch <target>` (or `source_capture.fetch_ladder`)
climbs a ladder of legitimate routes and records every attempt:

1. **github**: a GitHub `blob`/`tree`/`raw` link, a bare `owner/repo@ref:path` or a gist is read from
   raw.githubusercontent.com (a file) or the contents API (a directory, every file, recursively), pinned to the full
   commit sha. GitLab and Bitbucket file links go to their raw URLs. The repository's web page is never the source.
2. **plain**: the polite fetcher, `robots="local"` by default (robots.txt advisory and logged; honest User-Agent, one
   request a second per host, refused hosts kept).
3. **browser**: a headless render, only for a page the plain fetch got as an empty JS shell.
4. **alternates**: the same path on the maker's other domains (robotparts `makers.toml`, plus sister stores), a
   Wayback Machine snapshot, a file of the same name in the maker's GitHub orgs; each must name `--model`.
5. **user_chrome**: last resort, only after a bot wall left every rung above Blocked: a `claude -p --chrome` sub-agent
   (Sonnet) opens the page in a new tab of the user's own Chrome (the first account whose extension is ready,
   personal first), saves its text and download links, can save a linked file through the page's own `fetch()`, and
   closes the tab. One at a time. A challenge seen there is never touched (Blocked), a file behind a sign-in is
   `Blocked("needs sign-in")`. Off with `--no-user-chrome` or `SOURCE_CAPTURE_USER_CHROME=0`.

A **bot wall** (Cloudflare deny or challenge, CAPTCHA, JS cookie challenge) is `Blocked("bot wall: …")`: never
solved, rendered, proxied or retried under another identity; the ladder goes to the alternates, then to the user's
own Chrome, where an ordinary page load is the whole rung. The outcome is
`Fetched`, `Blocked(reason, tried)` or `NotFound(tried)`; when it is not `Fetched`, find the fact in another source or
leave it unstated with the reason.

```bash
source-capture fetch "mjbots/fdcanusb@eb2c369:hw/enclosure/fdcanusb_20200122"
source-capture fetch https://www.omc-stepperonline.com/…-ad60-g10-d14 --model AD60-G10-D14
```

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

## The user's own Chrome (last rung)

Measured 2026-12-10: the AD60-G10-D14 page on www.omc-stepperonline.com answers curl and headless Chromium with a
Cloudflare 403, and its datasheet host files.omc-stepperonline.com does too; in the user's own Chrome the page loads
with no challenge. So after a bot wall, and only then, the ladder runs one `claude -p --chrome --model
claude-sonnet-5-5` sub-agent (about 40-60 s) on the first account `chrome-keepalive.py --status` lists as `ready`
(personal first). It opens a new tab in Claude's tab group (no window is fronted), writes the page text and the
download links, and closes the tab. The page is stored as `page.txt` plus `links.json`.

A file it links is saved the honest way a reader would: the page's own `fetch()` with the browser's session, handed to
Chrome as a download under a unique name, moved into the store and deleted from Downloads. Ask for it from Python:

```python
from source_capture.cache import Cache
from source_capture.user_chrome import UserChrome

got = UserChrome().fetch(page_url, files=("https://files.omc-stepperonline.com/AD60-G10-D14_Full_Datasheet.pdf",),
                         cache=Cache())
```

(a file URL as the ladder's target goes the same way). The hard rules: the sub-agent's click, type and form tools are
disabled; a challenge, CAPTCHA, "verify you are human" or "Access denied" in Chrome ends it as `Blocked("bot wall:
… seen in the user's Chrome; not touched")`, and the returned text is run through the bot-wall detector as well; a
file behind "Log in to download" is `Blocked("needs sign-in")`; no ready Chrome is `Blocked("no Chrome with Claude
extension ready")`. Tests never reach it (`SOURCE_CAPTURE_USER_CHROME=0` in `tests/conftest.py`); the live smoke test
runs with `SOURCE_CAPTURE_LIVE_CHROME=1 uv run --extra test pytest -s -k live_ad60_through`.

## What GitHub costs

Directory listings and commit pins use the REST API through the signed-in `gh` CLI when there is one (5000 requests
an hour); without it the unauthenticated API allows 60 an hour per IP, shared by every agent on the machine. File bytes
always come from raw.githubusercontent.com, which has no such limit.
