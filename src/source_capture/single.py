"""The `single` capture level (markdownify CONTRACT §2.1): the rendered page saved by SingleFile's stock CLI
(`single-file-cli`, pinned in `source_capture/singlefile/package.json`) as one self-contained HTML file — CSS, images and fonts inlined, scripts removed, and a
CSP that blocks every fetch — so it renders offline with nothing beside it. A display copy, like snapshot.jpg:
`source.html` stays the bytes values cite.

WHY a second visit, built only when asked: SingleFile drives a browser of its own, so this level costs the site a
second page view, where every other level comes free from the one visit `source_capture.browser` makes. It goes through
the same gate first (`Fetcher.permit`: refused hosts, robots.txt, one request per second per host), it never contacts
a refused host from inside the page (`--blocked-url-pattern`), and it identifies itself with the visit's own user
agent. What it cannot do is re-check a frame's or a redirect's robots.txt inside the page, as the main visit does.

WHY a separate process: SingleFile is AGPL-3.0; run unmodified as its own program, its output files are ours.

Extracted from Markdownify's `src/markdownify/capture_single.py` (2026-12-10). What changed: where SingleFile's node
project lives (`tool_dir()`), so an installed wheel — not only a checkout — can find or install it.
"""

from __future__ import annotations

import dataclasses
import os
import pathlib
import shutil
import re
import subprocess
import time

from . import browser as capture_browser
from .fetch import REFUSED_HOSTS, Fetcher

NODE = "/usr/bin/node"  # WHY absolute (from markdownify.html): the first `node` on this machine's PATH is an old balena copy

FILE_NAME = "single.html"
PINNED = pathlib.Path(__file__).resolve().parent / "singlefile"    # package.json + pnpm-lock.yaml, shipped in the wheel
CLI_PATH = pathlib.Path("node_modules") / "single-file-cli" / "single-file-node.js"
TIMEOUT_S = 300                 # SingleFile's own load and capture limits are 60 s each; this only stops a hang


@dataclasses.dataclass
class Saved:
    path: pathlib.Path
    seconds: float
    version: str
    warnings: list[str]


def user_dir() -> pathlib.Path:
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return pathlib.Path(base) / "source_capture" / "singlefile"


def tool_dir() -> pathlib.Path:
    """Where SingleFile's node project is installed: $SOURCE_CAPTURE_SINGLEFILE, else beside this module (a checkout
    that ran `pnpm install` there), else the per-user directory `install()` fills. The first that holds the CLI wins."""
    configured = os.environ.get("SOURCE_CAPTURE_SINGLEFILE")
    if configured:
        return pathlib.Path(configured).expanduser()
    for candidate in (PINNED, user_dir()):
        if (candidate / CLI_PATH).is_file():
            return candidate
    return user_dir()


def install(log=print) -> pathlib.Path:
    """`source-capture install-singlefile`: the pinned single-file-cli (package.json + lockfile) into user_dir()."""
    target = user_dir()
    target.mkdir(parents=True, exist_ok=True)
    for name in ("package.json", "pnpm-lock.yaml"):
        shutil.copyfile(PINNED / name, target / name)
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise RuntimeError("pnpm is not on PATH (https://pnpm.io/installation)")
    subprocess.run([pnpm, "install", "--frozen-lockfile", "--dir", str(target)], check=True)
    log(f"SingleFile {version(target)} installed in {target}")
    return target


def version(tool: pathlib.Path | None = None) -> str:
    import json

    cli = (tool or tool_dir()) / CLI_PATH
    return json.loads((cli.parent / "package.json").read_text(encoding="utf-8"))["version"]


def save(url: str, out: pathlib.Path, fetcher: Fetcher, *, user_agent: str, log=None) -> Saved:
    """Visit `url` with SingleFile (after `fetcher.permit`) and write the page to `out`."""
    from playwright.sync_api import sync_playwright

    log = log or (lambda message: None)
    tool = tool_dir()
    cli = tool / CLI_PATH
    if not cli.is_file():
        raise RuntimeError(f"SingleFile is not installed in {tool}: run `source-capture install-singlefile`")
    url = fetcher.permit(url)
    with sync_playwright() as playwright:
        chromium = playwright.chromium.executable_path   # the browser the main visit used, not a second download
    blocked = [rf"^https?://([^/]*\.)?{re.escape(domain)}(:\d+)?/" for domain in REFUSED_HOSTS]
    command = [NODE, str(cli), url, str(out), "--browser-executable-path", chromium,
               "--browser-width", str(capture_browser.VIEWPORT["width"]),
               "--browser-height", str(capture_browser.VIEWPORT["height"]), "--user-agent", user_agent,
               "--filename-conflict-action", "overwrite"]
    for pattern in blocked:
        command += ["--blocked-url-pattern", pattern]
    started = time.perf_counter()
    run = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_S, check=False, cwd=tool)
    seconds = time.perf_counter() - started
    if run.returncode != 0 or not out.is_file():
        raise RuntimeError(f"SingleFile failed ({run.returncode}) on {url}: {(run.stderr or run.stdout)[-2000:]}")
    warnings = [line.strip() for line in (run.stdout + run.stderr).splitlines() if line.strip()]
    log(f"capture: SingleFile saved {url} in {seconds:.1f} s ({out.stat().st_size} bytes)")
    return Saved(path=out, seconds=seconds, version=version(tool), warnings=warnings)
