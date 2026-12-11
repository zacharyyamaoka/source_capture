"""`source-capture <url|path> --keep html,snapshot --out DIR`: save a source locally and print the size of every level.

Also `source-capture check <url|path|bundle-dir>` (is it still there, still the same bytes),
`source-capture fetch <url|owner/repo@ref:path>` (the fetch ladder: every legitimate route, every attempt printed) and
`source-capture install-singlefile` (the pinned SingleFile CLI the `single` level runs).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

from .cache import display_path
from .levels import DEFAULT_KEEP, LEVELS, human


def _capture(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="source-capture",
        description="Save a source locally, local first: a stored copy holding every level asked for is used as is; "
        "otherwise the live URL is fetched politely (robots.txt, one request per second per host) and stored by "
        "sha256. A web page with levels beyond html is captured in one headless-browser visit: every level is built "
        "and its size printed, the chosen ones kept and the rest deleted (markdownify CONTRACT §2.1). The exception "
        "is single: SingleFile drives its own browser, a second visit, made only when single is kept or on --dry-sizes.")
    parser.add_argument("target", help="an http(s) URL or a local file")
    parser.add_argument("--keep", default=",".join(DEFAULT_KEEP),
                        help=f"comma-separated levels to keep, of {', '.join(LEVELS)} (default: %(default)s; "
                        "link — source.json — is always kept)")
    parser.add_argument("--out", type=pathlib.Path, help="write the kept levels here instead of the store "
                        "(<root>/bundles/<sha256>/)")
    parser.add_argument("--root", type=pathlib.Path, help="the local store (default $SOURCE_CAPTURE_CACHE, "
                        "$MARKDOWNIFY_CACHE, else ~/.cache/markdownify)")
    parser.add_argument("--refresh", action="store_true", help="fetch live even when a stored copy exists")
    parser.add_argument("--offline", action="store_true", help="stored copies only; never touch the network")
    parser.add_argument("--robots", choices=("obey", "local"), default="obey", help="local: robots.txt is advisory "
                        "(logged, not blocking) for local on-demand use; refused hosts and the pace still hold")
    parser.add_argument("--dry-sizes", action="store_true", help="a web page: visit, measure and print every level's "
                        "size, keep nothing (single included, so this makes the second visit too)")
    arguments = parser.parse_args(argv)

    from .config import CaptureConfig
    from .fetch import FetchError, FetchRefused
    from .levels import capture, main_report, parse_keep
    from .resolver import BrowserUnavailable, Unavailable, resolve, stored_levels

    try:
        config = CaptureConfig(keep=parse_keep(arguments.keep), root=arguments.root, out=arguments.out,
                               refresh=arguments.refresh, offline=arguments.offline, robots=arguments.robots)
    except ValueError as error:
        parser.error(str(error))
    log = lambda message: print(message, file=sys.stderr)  # noqa: E731
    if arguments.dry_sizes:
        from .cache import Cache

        try:
            captured = capture(arguments.target, config.keep, dry_sizes=True, cache=Cache(config.root), log=log)
        except (FetchRefused, FetchError) as error:
            print(f"source-capture: {arguments.target}: {error}", file=sys.stderr)
            return 1
        main_report(captured, True)
        return 0 if captured.archive_check is None or captured.archive_check["ok"] else 1
    try:
        resolved = resolve(arguments.target, config, log=log)
    except (Unavailable, BrowserUnavailable) as error:
        print(f"source-capture: {error}", file=sys.stderr)
        return 1
    for note in resolved.notes:
        print(f"note: {note}", file=sys.stderr)
    if resolved.captured is not None:
        main_report(resolved.captured, False)
        return 0 if resolved.captured.archive_check is None or resolved.captured.archive_check["ok"] else 1
    print(f"{resolved.source.origin}  ({resolved.where})")
    if resolved.directory is not None:
        levels = stored_levels(resolved.directory)
        rows = [(level.name, " + ".join(level.files), str(level.bytes), human(level.bytes)) for level in levels]
        widths = [max(len(row[column]) for row in rows) for column in range(4)]
        for row in rows:
            print(f"{row[0].ljust(widths[0])}  {row[1].ljust(widths[1])}  {row[2].rjust(widths[2])}  {row[3].rjust(widths[3])}")
        print(f"held {human(sum(level.bytes for level in levels))}"
              + (f"; missing {', '.join(resolved.missing)}" if resolved.missing else ""))
        print(display_path(resolved.directory))
    else:
        print(f"{resolved.source.path}  {resolved.source.size} B  {human(resolved.source.size)}")
    return 0


def _check(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="source-capture check",
        description="Is the source still there, and still the cited bytes? live, deviated, link-only, unreachable "
        "(n of 3) or dead (three failures a day apart). Prints JSON; --history carries the failure history.")
    parser.add_argument("target", help="an http(s) URL, a local file, or a bundle directory (its source.json)")
    parser.add_argument("--history", type=pathlib.Path, help="a JSON file of earlier results by URL; read, then "
                        "updated with this one")
    arguments = parser.parse_args(argv)

    from .source import Source

    from .status import check

    target = pathlib.Path(arguments.target)
    if target.is_dir():
        source = Source.from_bundle(target)
    elif arguments.target.startswith(("http://", "https://")):
        source = Source.from_url(arguments.target)
    else:
        source = Source.from_file(target)
    history = json.loads(arguments.history.read_text(encoding="utf-8")) if arguments.history and arguments.history.is_file() else {}
    result = check(source, previous=history.get(source.origin))
    if arguments.history:
        history[source.origin] = result
        arguments.history.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _fetch(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="source-capture fetch",
        description="Get a document by every legitimate route (the fetch ladder): a repository file or directory from its "
        "raw URL at a pinned commit, a plain polite fetch, a headless render of an empty JS page, then alternate sources "
        "(the maker's sibling domains, the Wayback Machine, the maker's GitHub org), and last, after a bot wall, the page "
        "in the user's own Chrome (Claude in Chrome). A bot wall is never worked around. "
        "Prints the outcome (fetched / blocked / not found) and every attempt; exit 0 only when fetched.")
    parser.add_argument("target", help="an http(s) URL, a GitHub blob/tree/raw link or owner/repo@ref:path")
    parser.add_argument("--model", help="the exact model an alternate source must name (e.g. AD60-G10-D14)")
    parser.add_argument("--root", type=pathlib.Path, help="the local store (default: as for capture)")
    parser.add_argument("--robots", choices=("obey", "local"), default="local", help="default: %(default)s")
    parser.add_argument("--json", action="store_true", help="print the outcome as JSON")
    parser.add_argument("--no-user-chrome", action="store_true",
                        help="never fall back to reading the page in the user's own Chrome (the last rung)")
    arguments = parser.parse_args(argv)

    import dataclasses

    from .cache import Cache
    from .ladder import Fetched, describe, fetch_ladder

    outcome = fetch_ladder(arguments.target, model=arguments.model, cache=Cache(arguments.root),
                           robots=arguments.robots, user_chrome=not arguments.no_user_chrome,
                           log=lambda message: print(message, file=sys.stderr))
    if arguments.json:
        record = {"outcome": type(outcome).__name__, **dataclasses.asdict(outcome)}
        print(json.dumps(record, indent=2, ensure_ascii=False, default=str))
    else:
        print("\n".join(describe(outcome)))
    return 0 if isinstance(outcome, Fetched) else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "check":
        return _check(argv[1:])
    if argv and argv[0] == "fetch":
        return _fetch(argv[1:])
    if argv and argv[0] == "install-singlefile":
        from .single import install

        install()
        return 0
    return _capture(argv)


if __name__ == "__main__":
    sys.exit(main())
