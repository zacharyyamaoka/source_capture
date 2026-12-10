# Where it looks, and why it is polite

## Local first, live as the fallback

In order:

1. the Source's own saved path;
2. a local file origin;
3. a stored copy of the URL in `out`, then in the store, holding every level asked for;
4. the live URL, politely, stored by sha256;
5. a stored copy missing some levels, when live failed (`Resolved.missing` says which);
6. otherwise `Unavailable`, listing every place tried and why.

`CaptureConfig(refresh=True)` asks live anyway; `offline=True` never does.

## The store

`$SOURCE_CAPTURE_CACHE`, else `$MARKDOWNIFY_CACHE`, else `~/.cache/markdownify` — the same store Markdownify always
used, so everything it ever fetched is found local-first. Text saved by `Source.from_text` goes to
`$SOURCE_MSGS_CACHE`, else `~/.cache/source-msgs`: Sources made before the v0.3 move record absolute paths there.

## Polite, always

robots.txt honoured, at most one request per second per host (across processes), McMaster-Carr and Octopart/Nexar
never fetched, each redirect hop re-checked. A robots.txt refusal is reported as `refused` — the request was not made
— and a status check calls it `not checked`, never a failure toward `dead`.
