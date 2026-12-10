"""Where a source lives, abstracted away: given a `Source`, return its bytes on this disk.

Local first, then live, else say why (never silently):

1. the Source's own saved path, if the file is still there;
2. a local file origin, read and hashed (`Source.from_file`);
3. a stored copy of the URL — in `config.out`, then in the store (`config.root`) — holding every level `keep` asks for;
4. the live URL, politely (robots.txt, one request per second per host, refused hosts never asked), stored by sha256:
   through the headless browser when `keep` asks for more than the delivered bytes, else one plain request;
5. a stored copy that holds the bytes but not every level asked for, when the live fetch failed (`missing` says which);
6. the fetch ladder's alternates (`source_capture.ladder`: the maker's sibling domains, the Wayback Machine, the
   maker's GitHub org), when the live fetch failed or met a bot wall;
7. otherwise `Unavailable`, whose message lists every place tried and why each failed. `.outcome` is "blocked" (a bot
   wall or a refusal: never worked around) or "not_found".

A GitHub/GitLab/Bitbucket file link is read from its raw URL pinned to the commit (the ladder's github rung), never
from its web page.

WHY the stored copy wins over live by default (Zach, 2026-12-10: "local-first/live fallback"): a cited source must
read the same tomorrow, and asking a site again for bytes already held is a request the politeness rules exist to
avoid. `CaptureConfig(refresh=True)` asks live anyway; whether live still matches is `source_capture.check`'s job.
"""

from __future__ import annotations

import dataclasses
import json
import pathlib
from dataclasses import replace

from .source import Source

from .cache import Cache
from .config import CaptureConfig
from .fetch import FetchError, FetchRefused, Fetcher, normalize_url
from .levels import LEVEL_FILES, Captured, Level

IS_URL = ("http://", "https://")


class Unavailable(Exception):
    """No stored copy and no live bytes. `.tried` lists (where, why) for every attempt; `.refused` is True when the
    live request was not made at all (robots.txt, a refused host) rather than made and failed."""

    def __init__(self, origin: str, tried: list[tuple[str, str]], *, refused: bool = False):
        self.origin, self.tried, self.refused = origin, list(tried), refused
        self.outcome = "blocked" if refused or any("bot wall" in why for _where, why in tried) else "not_found"
        super().__init__(f"{origin}: not available — " + "; ".join(f"{where}: {why}" for where, why in tried))


class BrowserUnavailable(ImportError):
    """`keep` asks for a level only the headless browser builds, and the `capture` extra is not installed.
    WHY an ImportError: callers that fall back to a lighter capture (`Source.capture()` with no config) already catch it."""


@dataclasses.dataclass(frozen=True)
class Resolved:
    source: Source                      # saved: .path is the primary bytes, .stored the other kept levels
    where: str                          # "saved" | "file" | "stored" | "live" | "alternate"
    directory: pathlib.Path | None      # the bundle directory (None for a file read in place)
    missing: tuple[str, ...] = ()       # levels asked for that this copy does not hold
    notes: tuple[str, ...] = ()         # attempts that failed on the way here, and why
    captured: Captured | None = None    # the measured levels, when the browser captured it just now


def browser_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
        import wacz  # noqa: F401
        import warcio  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        return False
    return True


def held_levels(directory: pathlib.Path) -> tuple[str, ...]:
    """The capture levels whose files are all present in `directory`."""
    return tuple(name for name, files in LEVEL_FILES.items()
                 if name == "html" and _primary(directory) is not None
                 or name != "html" and all((directory / file).is_file() for file in files))


def resolve(source: Source | str, config: CaptureConfig | None = None, *, log=None) -> Resolved:
    config = config or CaptureConfig()
    source = source if isinstance(source, Source) else (
        Source.from_url(source) if source.startswith(IS_URL) else Source.from_url(str(pathlib.Path(source).resolve())))
    tried: list[tuple[str, str]] = []

    if source.is_saved:
        if pathlib.Path(source.path).is_file():
            return Resolved(source=source, where="saved", directory=pathlib.Path(source.path).parent)
        tried.append(("saved path", f"{source.path} is gone"))
    if not source.origin.startswith(IS_URL):
        path = pathlib.Path(source.origin)
        if path.is_file():
            read = replace(Source.from_file(path), title=source.title or path.stem)
            return Resolved(source=read, where="file", directory=None, notes=_notes(tried))
        tried.append(("local file", f"{path} does not exist"))
        raise Unavailable(source.origin, tried)

    url = normalize_url(source.origin)
    cache = Cache(config.root)
    partial = None
    if not config.refresh:
        for directory in _stored_candidates(url, config, cache):
            held = held_levels(directory)
            if "html" not in held:
                continue
            missing = _missing(config, directory)
            found = Resolved(source=_from_bundle(directory, source), where="stored", directory=directory,
                             missing=missing, notes=_notes(tried))
            if not missing:
                return found
            partial = partial or found
        tried.append(("stored copy", f"none with {', '.join(config.keep)} under {config.out or cache.root}"
                      if partial else f"none under {config.out or cache.root}"))
    if config.offline:
        if partial is not None:
            return replace(partial, notes=_notes(tried + [("live", "not asked (offline)")]))
        tried.append(("live", "not asked (offline)"))
        raise Unavailable(source.origin, tried)

    from . import ladder

    repo = ladder.parse_repo_ref(url)
    if repo is not None and repo.kind == "file":
        outcome = ladder.fetch_ladder(url, cache=cache, robots=config.robots, ladder=ladder.LADDER[:1], log=log)
        if isinstance(outcome, ladder.Fetched):
            return Resolved(source=_from_bundle(cache.bundle_dir(outcome.file.sha256), source), where="live",
                            directory=cache.bundle_dir(outcome.file.sha256), notes=_notes(tried + [
                                ("github", f"read from {outcome.file.url} ({outcome.note})")]))
        tried += [(f"{a.rung} {a.url}", a.reason) for a in outcome.tried]
        raise Unavailable(source.origin, tried, refused=isinstance(outcome, ladder.Blocked))
    try:
        return _live(source, url, config, cache, tried, log)
    except BrowserUnavailable:
        if partial is not None:
            return replace(partial, notes=_notes(tried + [("live", "the browser extra is not installed")]))
        raise
    except (FetchRefused, FetchError) as error:
        tried.append(("live", str(error)))
        if partial is not None:
            return replace(partial, notes=_notes(tried))
        outcome = ladder.fetch_ladder(url, cache=cache, robots=config.robots, ladder=(ladder.Rung(
            "alternates", ladder.alternates_rung),), log=log)
        tried += [(f"{a.rung} {a.url}", a.reason) for a in outcome.tried if a.result != "skipped"]
        if isinstance(outcome, ladder.Fetched):
            directory = cache.bundle_dir(outcome.file.sha256)
            return Resolved(source=_from_bundle(directory, source), where="alternate", directory=directory,
                            notes=_notes(tried))
        raise Unavailable(source.origin, tried, refused=isinstance(error, FetchRefused)) from error


def _live(source: Source, url: str, config: CaptureConfig, cache: Cache, tried, log) -> Resolved:
    fetcher = Fetcher(cache, log=log or (lambda message: None), robots=config.robots)
    if config.needs_browser and source.kind == "html":
        if not browser_available():
            raise BrowserUnavailable(f"keep={','.join(config.keep)} needs the headless browser: "
                                     "pip install 'source-capture[capture]' && playwright install chromium")
        from .levels import capture

        try:
            captured = capture(url, config.keep, config.out, cache=cache, log=log, fetcher=fetcher)
        except FetchRefused as refused:
            if "is not a web page" not in str(refused):
                raise
            tried.append(("browser", str(refused)))   # a PDF behind an .html-looking URL: fetch it plainly below
        else:
            directory = captured.directory
            if "html" not in captured.kept:
                raise FetchError(f"kept {', '.join(captured.kept)} only: no source.<ext> to read "
                                 f"(add html to keep for the bytes)")
            return Resolved(source=_from_bundle(directory, source), where="live", directory=directory,
                            notes=_notes(tried), captured=captured)
    fetched = fetcher.fetch(url, refresh=config.refresh)
    directory = cache.bundle_dir(fetched.sha256)
    if config.out is not None and config.out.resolve() != directory.resolve():
        config.out.mkdir(parents=True, exist_ok=True)
        primary = cache.source_path(fetched.sha256)
        (config.out / primary.name).write_bytes(primary.read_bytes())
        (config.out / "source.json").write_bytes((directory / "source.json").read_bytes())
        directory = config.out
    missing = _missing(config, directory)
    return Resolved(source=_from_bundle(directory, source), where="stored" if fetched.from_cache else "live",
                    directory=directory, missing=missing, notes=_notes(tried))


def _stored_candidates(url: str, config: CaptureConfig, cache: Cache):
    if config.out is not None and (config.out / "source.json").is_file():
        record = json.loads((config.out / "source.json").read_text(encoding="utf-8"))
        if any(retrieval.get("url") == url for retrieval in record.get("retrievals", [])):
            yield config.out
    latest = cache.latest_retrieval(url)
    if latest is not None:
        yield cache.bundle_dir(latest[0])


def _missing(config: CaptureConfig, directory: pathlib.Path) -> tuple[str, ...]:
    """Levels asked for and not held. Only a web page has levels beyond its bytes: a PDF's or an image's bytes are
    the whole of it, so for them `keep` is met by the bytes alone."""
    record = json.loads((directory / "source.json").read_text(encoding="utf-8"))
    if record.get("media_type") != "text/html":
        return ()
    held = held_levels(directory)
    return tuple(name for name in config.keep if name not in held)


def _from_bundle(directory: pathlib.Path, asked: Source) -> Source:
    return replace(Source.from_bundle(directory), origin=asked.origin, title=asked.title)


def _primary(directory: pathlib.Path) -> pathlib.Path | None:
    from .cache import source_file

    return source_file(directory) if directory.is_dir() else None


def _notes(tried) -> tuple[str, ...]:
    return tuple(f"{where}: {why}" for where, why in tried)


def stored_levels(directory: pathlib.Path) -> list[Level]:
    """The size table of a copy already on disk: each level held and its bytes, measured now."""
    levels = []
    for name, files in LEVEL_FILES.items():
        paths = [directory / "source.json"] if name == "link" else (
            [_primary(directory)] if name == "html" else [directory / file for file in files])
        if all(path is not None and path.is_file() for path in paths):
            levels.append(Level(name, tuple(path.name for path in paths), sum(path.stat().st_size for path in paths)))
    return levels
