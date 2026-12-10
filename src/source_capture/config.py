"""CaptureConfig — what to save of a source, and where (Zach, 2026-12-10: "choose at what fidelity you are gonna save
it as … and choose the location")."""

from __future__ import annotations

import dataclasses
import pathlib

from .levels import DEFAULT_KEEP, parse_keep


@dataclasses.dataclass(frozen=True)
class CaptureConfig:
    """keep: the capture levels to keep (markdownify CONTRACT §2.1): link, html, snapshot, pdf, single, archive.
        `link` is always kept. For a PDF or an image the bytes themselves are the one level.
    root: the local store (default `$SOURCE_CAPTURE_CACHE`, `$MARKDOWNIFY_CACHE`, else ~/.cache/markdownify).
    out: where the kept levels go (default: the store's `bundles/<sha256>/`). Also searched first for a stored copy.
    refresh: skip stored copies and fetch live (the stored copies stay).
    offline: stored copies only; never touch the network.
    robots: "obey" (default) or "local": robots.txt advisory, logged not blocking, for local on-demand use (Zach,
        2026-12-10). Refused hosts, the honest User-Agent and the pace per host hold either way.
    """

    keep: tuple[str, ...] = DEFAULT_KEEP
    root: pathlib.Path | None = None
    out: pathlib.Path | None = None
    refresh: bool = False
    offline: bool = False
    robots: str = "obey"

    def __post_init__(self) -> None:
        object.__setattr__(self, "keep", parse_keep(",".join(self.keep)))
        for name in ("root", "out"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, pathlib.Path(value).expanduser())
        if self.refresh and self.offline:
            raise ValueError("CaptureConfig: refresh (always live) and offline (never live) contradict each other")

    @property
    def needs_browser(self) -> bool:
        """Any level beyond the delivered bytes needs the headless browser (the `capture` extra)."""
        return any(name not in ("link", "html") for name in self.keep)
