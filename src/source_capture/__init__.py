"""source_capture: Raw in, Source out (Zach, 2026-12-10). A source's location abstracted away — URL, local file or
stored copy — saved locally at a chosen fidelity (the capture levels), local first, live as the fallback.

    from source_capture import CaptureConfig, PageBox, Source, parse

    src = Source.from_url(url).capture(CaptureConfig(keep=("html", "snapshot")))   # the method: chains, returns Source
    resolved = capture(Source.from_url(url), CaptureConfig(keep=("html",)))        # the function: returns Resolved
    parse("page=2&xywh=percent:61,40,7,2") == PageBox(2, 0.61, 0.40, 0.07, 0.02)  # a selector: an address into it

`Source` and the location selectors (formerly the source_msgs package, archived 2026-12-10) live here. The core is
stdlib only; the browser levels are the `capture` extra. Highlighting is built on top, in source-highlighter.
"""

__version__ = "0.4.0"

# WHY source first: resolver and status import it, and it imports nothing of this package at module level
# (Source.capture imports the resolver lazily), so there is no import cycle.
from .source import KINDS, FrozenDict, Source, cache_root, kind_of, sniff_media_type  # noqa: E402
from .selectors import (  # noqa: E402
    SELECTORS,
    Css,
    Note,
    Page,
    PageBox,
    Selector,
    TableCell,
    TextPosition,
    TextQuote,
    Unconvertible,
    XPath,
    as_selector,
    from_location,
    parse,
)
from .cache import Cache  # noqa: E402
from .status import check, fallback  # noqa: E402
from .config import CaptureConfig  # noqa: E402
from .fetch import BotWall, FetchError, FetchRefused, Fetcher  # noqa: E402
from .levels import DEFAULT_KEEP, LEVELS, Captured, Level, size_table  # noqa: E402
from .resolver import BrowserUnavailable, Resolved, Unavailable, resolve, stored_levels  # noqa: E402
from .ladder import Blocked, Fetched, NotFound, fetch_ladder  # noqa: E402


def capture(source, config: CaptureConfig | None = None, *, log=None) -> Resolved:
    """`resolve`, by the verb Zach used: `source_capture.capture(Source.from_url(url), CaptureConfig(keep=...))`.
    The function form returns the full `Resolved` record; `Source.capture(config)` returns just the saved Source."""
    return resolve(source, config, log=log)


__all__ = ["Blocked", "BotWall", "Fetched", "NotFound", "fetch_ladder", "BrowserUnavailable", "Cache", "CaptureConfig", "Captured", "Css", "DEFAULT_KEEP", "FetchError",
           "FetchRefused", "Fetcher", "FrozenDict", "KINDS", "LEVELS", "Level", "Note", "Page", "PageBox", "Resolved",
           "SELECTORS", "Selector", "Source", "TableCell", "TextPosition", "TextQuote", "Unavailable", "Unconvertible",
           "XPath", "as_selector", "cache_root", "capture", "check", "fallback", "from_location", "kind_of", "parse",
           "resolve", "size_table", "sniff_media_type", "stored_levels"]
