"""source_capture: a source's location abstracted away — URL, local file or stored copy — saved locally at a chosen
fidelity (the capture levels), local first, live as the fallback."""

__version__ = "0.1.0"

from .cache import Cache  # noqa: E402
from .status import check, fallback  # noqa: E402
from .config import CaptureConfig  # noqa: E402
from .fetch import FetchError, FetchRefused, Fetcher  # noqa: E402
from .levels import DEFAULT_KEEP, LEVELS, Captured, Level, size_table  # noqa: E402
from .resolver import BrowserUnavailable, Resolved, Unavailable, resolve, stored_levels  # noqa: E402


def capture(source, config: CaptureConfig | None = None, *, log=None) -> Resolved:
    """`resolve`, by the verb Zach used: `source_capture.capture(Source.from_url(url), CaptureConfig(keep=...))`."""
    return resolve(source, config, log=log)


__all__ = ["BrowserUnavailable", "Cache", "CaptureConfig", "Captured", "DEFAULT_KEEP", "FetchError", "FetchRefused",
           "Fetcher", "LEVELS", "Level", "Resolved", "Unavailable", "capture", "check", "fallback", "resolve",
           "size_table", "stored_levels"]
