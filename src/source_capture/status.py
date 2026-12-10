"""Is a source still where it was, and still the same bytes? The source-level half of source-highlighter's CONTRACT §6
check, extracted 2026-12-10 from `source-highlighter/src/source_highlighter/check.py` (its failure history, the
three-checks-a-day-apart rule and the status words are unchanged).

WHY the check lives here and the quote check stays in source-highlighter: whether a URL still answers, and with the
cited bytes, is about where a source lives — this package's one job — and every consumer of a stored copy needs it
(Markdownify's bundles, robotparts' datasheets), not only the highlighter. Whether a *quote* is still found exactly
once on a changed page needs the highlighter's location resolver in a browser, so a `deviated` here means "the bytes
changed"; the highlighter can still find the quote and call the Reference live.

Statuses (Wikipedia's `url-status` words, CONTRACT §6):

| status        | means                                                                                         |
|---------------|-----------------------------------------------------------------------------------------------|
| `live`        | reachable, and the same sha256 as the cited copy                                              |
| `deviated`    | reachable, but the bytes differ from the cited copy                                           |
| `link-only`   | reachable, but nothing was stored to compare with (the Source has no sha256)                  |
| `unreachable` | failed, fewer than three times a day apart (label `unreachable (n of 3)`); or robots.txt / a refused host said no (label `not checked`, never counted) |
| `dead`        | failed three times, each at least a day after the last counted one (InternetArchiveBot's rule) |

`fallback` is always the best stored copy to show instead, in CONTRACT §6's order html → snapshot → archive → pdf,
and `links` always both the original URL and that dated copy (Robust Links / Perma.cc practice).
"""

from __future__ import annotations

import hashlib
import pathlib
import time
from datetime import UTC, datetime
from typing import Any

from source_msgs import Source

from .cache import Cache
from .fetch import FetchError, FetchRefused, Fetcher, media_type_of

DEAD_AFTER = 3
# WHY a day between counted failures: "three checks spread over time" (InternetArchiveBot) is about outages, not
# retries — three failures inside one bad hour say nothing about whether the page is gone.
FAILURE_SPACING_S = 24 * 3600
# CONTRACT §6: the stored copy shown when the live page is not an exact match.
FALLBACK_ORDER = ("html", "snapshot", "archive", "pdf")


def iso_z(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch_of(iso: str) -> float:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp()


def day(iso: str | None) -> str:
    return (iso or "")[:10]


def failures_after(previous: dict | None, now: float) -> list[str]:
    """This failure added to the earlier ones, counted only when spread FAILURE_SPACING_S apart."""
    history = list((previous or {}).get("failures") or [])
    if not history or now - epoch_of(history[-1]) >= FAILURE_SPACING_S:
        history.append(iso_z(now))
    return history


def fallback(source: Source) -> tuple[str, str] | None:
    """(level, path) of the best stored copy, in CONTRACT §6's order, or None when nothing is stored."""
    held = dict(source.stored)
    if source.path and source.kind == "html":
        held["html"] = source.path
    for level in FALLBACK_ORDER:
        if level in held and pathlib.Path(held[level]).is_file():
            return level, held[level]
    if source.path and pathlib.Path(source.path).is_file():
        return source.kind, source.path    # a PDF or image: its own bytes are the copy
    return None


def check(source: Source, *, previous: dict | None = None, fetcher: Fetcher | None = None,
          now: float | None = None) -> dict[str, Any]:
    """The status of one source today. `previous` is this source's entry from an earlier check (its failure
    history counts toward dead). A local file is checked on disk.

    Without a `fetcher`, today's bytes go to a scratch store that is deleted afterwards. WHY: a check wants today's
    bytes and keeps nothing; storing a changed page is `resolve(..., CaptureConfig(refresh=True))`'s decision."""
    if fetcher is None and source.origin.startswith(("http://", "https://")):
        import tempfile

        with tempfile.TemporaryDirectory(prefix="source-capture-check-") as scratch:
            return check(source, previous=previous, fetcher=Fetcher(Cache(scratch)), now=now)
    now = time.time() if now is None else now
    since = day(source.retrieved_at)
    stored = fallback(source)
    entry: dict[str, Any] = {"checked_at": iso_z(now), "url": source.origin,
                             "fallback": {"level": stored[0], "path": stored[1]} if stored else None,
                             "links": [source.origin] + ([stored[1]] if stored else [])}
    body, media_type, failure, refused = None, None, None, None
    if source.origin.startswith(("http://", "https://")):
        try:
            fetched = fetcher.fetch(source.origin, refresh=True)
            body = fetcher.cache.read(fetched.sha256)
            media_type, entry["http_status"] = fetched.media_type, fetched.status
        except FetchRefused as error:
            refused = str(error)
        except FetchError as error:
            failure = str(error)
            if getattr(error, "status", None) is not None:
                entry["http_status"] = error.status
    else:
        path = pathlib.Path(source.origin)
        if path.is_file():
            body = path.read_bytes()
            media_type = media_type_of(None, body)
        else:
            failure = f"{path} is missing"

    if refused:
        entry.update(status="unreachable", label="not checked", why=refused,
                     failures=list((previous or {}).get("failures") or []))
    elif failure:
        failures = failures_after(previous, now)
        dead = len(failures) >= DEAD_AFTER
        entry.update(status="dead" if dead else "unreachable",
                     label="page unreachable" if dead else f"unreachable ({len(failures)} of {DEAD_AFTER})",
                     why=f"{failure}; failed on {', '.join(day(when) for when in failures)}", failures=failures)
    else:
        live_sha = hashlib.sha256(body).hexdigest()
        entry.update(failures=[], live_sha256=live_sha, media_type=media_type)
        if source.sha256 is None:
            entry.update(status="link-only", label="nothing stored; can't compare",
                         why="reachable, but no sha256 was cited to compare with")
        elif live_sha == source.sha256:
            entry.update(status="live", label=f"live · unchanged since {since}" if since else "live · unchanged",
                         why="byte-identical to the cited copy (same sha256)")
        else:
            entry.update(status="deviated", label=f"page changed since {since}" if since else "page changed",
                         why="the live bytes' sha256 no longer matches the cited one")
    return entry
