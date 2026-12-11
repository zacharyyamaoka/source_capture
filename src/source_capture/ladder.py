"""The fetch ladder: get a document's bytes by every legitimate route before giving up, and say what was tried.

    from source_capture.ladder import fetch_ladder, Fetched, Blocked, NotFound

    outcome = fetch_ladder("mjbots/fdcanusb@eb2c369:hw/enclosure/fdcanusb_20200122")   # a repo directory, every file
    outcome = fetch_ladder(product_url, model="AD60-G10-D14")                           # a page, alternates checked

The ladder is declarative: `LADDER` is an ordered tuple of rungs, each a plain function `(target, Context) -> outcome
or None` (None: the rung does not apply), and `fetch_ladder` runs them top to bottom, recording every attempt
(rung, URL, result, reason) on the outcome. The rungs:

1. **github**: a GitHub `blob|raw|tree` link, a bare `owner/repo@ref:path` reference or a gist becomes
   raw.githubusercontent.com (a file) or the contents API (a directory, every file, recursively, under a size cap),
   pinned to the commit sha. GitLab `-/blob/` and Bitbucket `src/` links become their raw URLs. A repository file is
   read from its raw URL, never from its web page, so after this rung the plain and browser rungs are skipped.
2. **plain**: the polite fetcher (`source_capture.fetch`), with `robots="local"` by default (robots.txt advisory and
   logged; honest User-Agent, one request a second per host and the refused hosts kept).
3. **browser**: a real headless-browser render (`source_capture.levels.capture`), only for a page the plain fetch got
   as an empty JS shell, never for a bot wall.
4. **alternates**: the same document elsewhere: the same path on the maker's other domains (robotparts makers.toml,
   plus `SIBLING_DOMAINS`), a Wayback Machine snapshot, and a file of the same name in the maker's GitHub orgs. Each
   one is checked to name `model` when a model is given.
5. **user_chrome**: only when the ladder so far ended on a bot wall and nothing fetched it: the page (or a file URL)
   is read in the user's own Chrome through a Claude in Chrome sub-agent (`source_capture.user_chrome`). A challenge
   seen there is never touched (Blocked), a file behind a sign-in is `Blocked("needs sign-in")`. Off with
   `user_chrome=False` or `SOURCE_CAPTURE_USER_CHROME=0`.

A bot wall (`source_capture.botwall`) is `Blocked(reason="bot wall: …")`: the browser rung is skipped (rendering a
challenge is running it) and the ladder goes straight to the alternates, then to the user's own Chrome.

Outcomes: `Fetched`, `Blocked(reason, tried)`, `NotFound(tried)`. WHY no fourth outcome that asks a person to save a
file (Zach, 2026-12-10, /rate bad: "I don't want to have to manually do anything. the AI should be able to find it
itself."): when every route fails, the fact is found elsewhere or left unstated with the reason.
"""

from __future__ import annotations

import dataclasses
import ipaddress
import json
import os
import pathlib
import re
import shutil
import subprocess
import tomllib
import urllib.parse
from typing import Callable

from .botwall import visible_text
from .cache import Cache
from .fetch import ANY_MEDIA_TYPE, BotWall, FetchError, FetchRefused, Fetcher, normalize_url, refused_reason

MAX_TREE_FILES = 500
MAX_TREE_BYTES = 256 * 1024 * 1024
# Sister stores and mirrors a maker's own makers.toml row does not list (measured 2026-12-10: the AD60-G10-D14 page
# behind omc-stepperonline.com's Cloudflare deny is served by stepperonline.ca and .co.uk at the same path + ".html").
SIBLING_DOMAINS: dict[str, tuple[str, ...]] = {
    "omc-stepperonline.com": ("stepperonline.ca", "stepperonline.co.uk"),
}
SHA = re.compile(r"[0-9a-f]{40}")


# --- outcomes -----------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Attempt:
    rung: str             # github | plain | browser | alternates | user_chrome
    url: str
    result: str           # fetched | blocked | not_found | error | thin | skipped
    reason: str


@dataclasses.dataclass(frozen=True)
class File:
    url: str              # what was asked for (the pinned raw URL for a repository file)
    final_url: str
    sha256: str
    media_type: str
    path: pathlib.Path    # the stored bytes (source_capture's store, by sha256)
    name: str = ""        # a repository file's path in the repository


@dataclasses.dataclass(frozen=True)
class Fetched:
    target: str
    via: str              # the rung that got it
    files: tuple[File, ...]
    tried: tuple[Attempt, ...] = ()
    note: str = ""        # e.g. "pinned to <sha>", "on the maker's sibling domain"

    @property
    def file(self) -> File:
        return self.files[0]


@dataclasses.dataclass(frozen=True)
class Blocked:
    """The document exists but every route to it is closed (a bot wall, a refused host); never worked around."""
    target: str
    reason: str
    tried: tuple[Attempt, ...] = ()


@dataclasses.dataclass(frozen=True)
class NotFound:
    target: str
    tried: tuple[Attempt, ...] = ()

    @property
    def reason(self) -> str:
        return "; ".join(f"{a.rung} {a.url}: {a.reason}" for a in self.tried if a.result != "skipped") or "nothing applied"


Outcome = Fetched | Blocked | NotFound


@dataclasses.dataclass
class Context:
    fetcher: Fetcher
    model: str | None = None
    makers: dict | None = None                     # robotparts makers.toml, parsed
    search_code: Callable[[str, str], list[str]] | None = None   # (file name, org) -> GitHub blob URLs
    github_api: Callable[[str], object] | None = None   # "/repos/o/r/contents/p?ref=x" -> parsed JSON (gh CLI)
    browser: bool = True
    user_chrome: object | None = None              # a user_chrome.UserChrome, or None: the rung is off
    log: Callable[[str], None] = lambda message: None
    state: dict = dataclasses.field(default_factory=dict)   # what earlier rungs found (a wall, a thin page)


# --- the github rung -----------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class RepoRef:
    host: str             # github | gitlab | bitbucket | gist
    owner: str
    repo: str
    ref: str
    path: str
    kind: str             # file | dir | unknown


GITHUB_LINK = re.compile(r"^https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+)/(blob|raw|tree)/([^/]+)/?(.*)$")
RAW_GITHUB = re.compile(r"^https?://raw\.githubusercontent\.com/([\w.-]+)/([\w.-]+)/([^/]+)/(.+)$")
BARE_REF = re.compile(r"^(?:https?://(?:www\.)?github\.com/|github:)?([\w.-]+)/([\w.-]+?)(?:\.git)?\s*@\s*"
                      r"([\w.-]+)\s*(?::|\s+|/)\s*(\S.*)$")
GIST = re.compile(r"^https?://gist\.github(?:usercontent)?\.com/(?:([\w.-]+)/)?([0-9a-f]{8,})")
GITLAB = re.compile(r"^https?://gitlab\.com/(.+?)/-/(?:blob|raw)/([^/]+)/(.+)$")
BITBUCKET = re.compile(r"^https?://bitbucket\.org/([\w.-]+)/([\w.-]+)/(?:src|raw)/([^/]+)/(.+)$")


def parse_repo_ref(target: str) -> RepoRef | None:
    """A repository file or directory named by a link or a bare `owner/repo@ref:path` reference, or None."""
    text = target.strip()
    if match := GITHUB_LINK.match(text):
        owner, repo, mode, ref, path = match.groups()
        return RepoRef("github", owner, repo, ref, path.strip("/"), "dir" if mode == "tree" else "file")
    if match := RAW_GITHUB.match(text):
        owner, repo, ref, path = match.groups()
        return RepoRef("github", owner, repo, ref, path, "file")
    if match := GIST.match(text):
        return RepoRef("gist", match.group(1) or "", match.group(2), "", "", "dir")
    if match := GITLAB.match(text):
        project, ref, path = match.groups()
        return RepoRef("gitlab", project, "", ref, path, "file")
    if match := BITBUCKET.match(text):
        owner, repo, ref, path = match.groups()
        return RepoRef("bitbucket", owner, repo, ref, path, "file")
    if not text.startswith(("http://", "https://")) or text.startswith("https://github.com/"):
        if match := BARE_REF.match(text):
            owner, repo, ref, path = match.groups()
            path = path.strip()
            return RepoRef("github", owner, repo, ref, path.strip("/"), "dir" if path.endswith("/") else "unknown")
    return None


def raw_url(ref: RepoRef, sha: str, path: str | None = None) -> str:
    path = urllib.parse.quote(path if path is not None else ref.path)
    if ref.host == "gitlab":
        return f"https://gitlab.com/{ref.owner}/-/raw/{sha}/{path}"
    if ref.host == "bitbucket":
        return f"https://bitbucket.org/{ref.owner}/{ref.repo}/raw/{sha}/{path}"
    return f"https://raw.githubusercontent.com/{ref.owner}/{ref.repo}/{sha}/{path}"


def contents_url(ref: RepoRef, sha: str, path: str) -> str:
    return (f"https://api.github.com/repos/{ref.owner}/{ref.repo}/contents/{urllib.parse.quote(path)}"
            f"?ref={urllib.parse.quote(sha)}")


def _json(context: Context, url: str, *, refresh: bool = False):
    fetched = context.fetcher.fetch(url, refresh=refresh)
    return json.loads(context.fetcher.cache.read(fetched.sha256))


def _api(context: Context, path: str, *, refresh: bool = False):
    """GitHub REST API JSON: through the signed-in `gh` CLI when there is one (5000 requests an hour, not 60 per IP:
    the unauthenticated limit is shared by every agent on this machine and was spent on 2026-12-10), else the polite
    fetcher."""
    if context.github_api is not None:
        try:
            return context.github_api(path)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            context.log(f"gh api {path}: {error}; falling back to the unauthenticated API")
    return _json(context, "https://api.github.com" + path, refresh=refresh)


def gh_api(path: str):
    """`gh api <path>` as parsed JSON; raises when gh is missing, signed out or the API answers an error."""
    if not shutil.which("gh"):
        raise OSError("gh is not installed")
    run = subprocess.run(["gh", "api", path.lstrip("/")], capture_output=True, text=True, timeout=60)
    if run.returncode != 0:
        raise ValueError((run.stderr or run.stdout).strip()[:300])
    return json.loads(run.stdout)


def _store(context: Context, url: str, name: str = "") -> File:
    got = context.fetcher.fetch(url)
    return File(url=got.url, final_url=got.final_url, sha256=got.sha256, media_type=got.media_type,
                path=context.fetcher.cache.source_path(got.sha256), name=name)


def _pin(context: Context, ref: RepoRef, tried: list[Attempt]) -> str:
    """The full commit sha of `ref.ref` (a branch, tag or short sha), else the ref as given."""
    if ref.host != "github" or SHA.fullmatch(ref.ref):
        return ref.ref
    path = f"/repos/{ref.owner}/{ref.repo}/commits/{urllib.parse.quote(ref.ref)}"
    url = "https://api.github.com" + path
    try:
        sha = _api(context, path, refresh=True)["sha"]   # WHY refresh: a branch moves; the pin must be today's
    except (FetchRefused, FetchError, ValueError, KeyError, TypeError) as error:
        tried.append(Attempt("github", url, "error", f"could not pin {ref.ref} to a commit ({error}); using it as given"))
        return ref.ref
    tried.append(Attempt("github", url, "fetched", f"{ref.ref} is commit {sha}"))
    return sha


def github_rung(target: str, context: Context) -> Outcome | None:
    ref = parse_repo_ref(target)
    if ref is None:
        return None
    context.state["repository"] = True
    tried: list[Attempt] = []
    try:
        if ref.host == "gist":
            listing = _api(context, f"/gists/{ref.repo}")
            sha = (listing.get("history") or [{}])[0].get("version", "")
            files = []
            for name, entry in sorted(listing.get("files", {}).items()):
                url = entry["raw_url"]
                files.append(_store(context, url, name))
                tried.append(Attempt("github", url, "fetched", f"gist file {name}"))
            return Fetched(target, "github", tuple(files), tuple(tried), f"gist {ref.repo} at {sha or 'its latest'}")
        sha = _pin(context, ref, tried)
        if ref.kind in ("file", "unknown") or ref.host != "github":
            url = raw_url(ref, sha)
            try:
                file = _store(context, url, ref.path)
            except FetchError as error:
                if ref.kind != "unknown" or error.status != 404:
                    raise
                tried.append(Attempt("github", url, "not_found", "no file at this path: listing it as a directory"))
            else:
                tried.append(Attempt("github", url, "fetched", f"raw file at {sha}"))
                return Fetched(target, "github", (file,), tuple(tried), f"pinned to {sha}")
        files = _tree(context, ref, sha, ref.path, tried)
        if not files:
            return NotFound(target, tuple(tried + [Attempt("github", contents_url(ref, sha, ref.path), "not_found",
                                                           "the directory holds no files")]))
        return Fetched(target, "github", tuple(files), tuple(tried), f"pinned to {sha}, {len(files)} files")
    except BotWall as wall:
        return Blocked(target, f"bot wall: {wall}", tuple(tried + [Attempt("github", target, "blocked", str(wall))]))
    except FetchRefused as refused:
        return Blocked(target, str(refused), tuple(tried + [Attempt("github", target, "blocked", str(refused))]))
    except FetchError as error:
        result = "not_found" if error.status in (404, 410) else "error"
        return NotFound(target, tuple(tried + [Attempt("github", target, result, str(error))]))


def _tree(context: Context, ref: RepoRef, sha: str, path: str, tried: list[Attempt], budget=None) -> list[File]:
    """Every file under `path` (or the one file `path` names), recursively, within MAX_TREE_FILES / MAX_TREE_BYTES."""
    budget = budget if budget is not None else {"files": MAX_TREE_FILES, "bytes": MAX_TREE_BYTES}
    url = contents_url(ref, sha, path)
    listing = _api(context, url.removeprefix("https://api.github.com"))
    tried.append(Attempt("github", url, "fetched", f"contents of {path or '/'} at {sha}"))
    entries = [listing] if isinstance(listing, dict) else listing
    files: list[File] = []
    for entry in sorted(entries, key=lambda item: item.get("path", "")):
        if entry.get("type") == "dir":
            files += _tree(context, ref, sha, entry["path"], tried, budget)
        elif entry.get("type") == "file":
            size = int(entry.get("size") or 0)
            if budget["files"] <= 0 or size > budget["bytes"]:
                tried.append(Attempt("github", entry["path"], "skipped",
                                     f"over the tree cap ({MAX_TREE_FILES} files, {MAX_TREE_BYTES} bytes)"))
                continue
            budget["files"] -= 1
            budget["bytes"] -= size
            file_url = raw_url(ref, sha, entry["path"])
            files.append(_store(context, file_url, entry["path"]))
            tried.append(Attempt("github", file_url, "fetched", f"{size} bytes"))
    return files


# --- the plain rung ------------------------------------------------------------------------------------
def looks_like_js_shell(data: bytes) -> bool:
    """An HTML page with next to no text that its scripts are meant to fill in (not a wall: that is checked first)."""
    markup = data[:2 * 1024 * 1024].decode("utf-8", errors="replace")
    text = visible_text(markup)
    return len(text) < 200 and len(re.findall(r"(?i)<script\b", markup)) >= 1


def plain_rung(target: str, context: Context) -> Outcome | None:
    if not target.startswith(("http://", "https://")) or context.state.get("repository"):
        return None
    url = normalize_url(target)
    try:
        file = _store(context, url)
    except BotWall as wall:
        context.state["wall"] = str(wall)
        return Blocked(target, f"bot wall: {wall}", (Attempt("plain", url, "blocked", str(wall)),))
    except FetchRefused as refused:
        return Blocked(target, str(refused), (Attempt("plain", url, "blocked", str(refused)),))
    except FetchError as error:
        result = "not_found" if error.status in (404, 410) else "error"
        return NotFound(target, (Attempt("plain", url, result, str(error)),))
    if file.media_type == "text/html" and looks_like_js_shell(file.path.read_bytes()):
        context.state["thin"] = file
        return NotFound(target, (Attempt("plain", url, "thin", "an empty page its scripts fill in: render it"),))
    return Fetched(target, "plain", (file,), (Attempt("plain", url, "fetched", file.media_type),))


# --- the browser rung ----------------------------------------------------------------------------------
def browser_rung(target: str, context: Context) -> Outcome | None:
    if "thin" not in context.state or context.state.get("wall"):
        return None
    url = normalize_url(target)
    from .resolver import browser_available

    if not context.browser or not browser_available():
        return NotFound(target, (Attempt("browser", url, "skipped", "the capture extra (headless browser) is not "
                                         "installed: pip install 'source-capture[capture]'"),))
    from .levels import capture

    try:
        captured = capture(url, ("html",), cache=context.fetcher.cache, fetcher=context.fetcher, log=context.log)
    except (FetchRefused, FetchError) as error:
        return NotFound(target, (Attempt("browser", url, "error", str(error)),))
    cache = context.fetcher.cache
    file = File(url, captured.final_url, captured.sha256, "text/html", cache.source_path(captured.sha256))
    from .botwall import bot_wall_reason

    wall = bot_wall_reason(200, {}, file.path.read_bytes())
    if wall:
        return Blocked(target, f"bot wall: {wall}", (Attempt("browser", url, "blocked", wall),))
    return Fetched(target, "browser", (file,), (Attempt("browser", url, "fetched", "rendered in headless Chromium"),))


# --- the alternates rung -------------------------------------------------------------------------------
def default_makers() -> dict:
    """robotparts' makers.toml ($ROBOTPARTS_ROOT, else ~/robotparts), or {} when there is none."""
    root = pathlib.Path(os.environ.get("ROBOTPARTS_ROOT") or pathlib.Path.home() / "robotparts")
    path = root / "makers.toml"
    try:
        return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _registrable(host: str) -> str:
    return host[4:] if host.startswith("www.") else host


def maker_of(url: str, makers: dict) -> dict | None:
    host = _registrable((urllib.parse.urlparse(url).hostname or "").lower())
    for row in (makers or {}).values():
        if isinstance(row, dict) and any(host == d or host.endswith("." + d) for d in row.get("domains", ())):
            return row
    return None


def sibling_urls(url: str, makers: dict | None) -> list[str]:
    """The same path on the maker's other domains: makers.toml first, then SIBLING_DOMAINS. Pure."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    base = _registrable(host)
    domains: list[str] = []
    row = maker_of(url, makers or {})
    for domain in (row or {}).get("domains", ()):
        domains.append(domain)
    for domain, siblings in SIBLING_DOMAINS.items():
        if base == domain or base.endswith("." + domain):
            domains += list(siblings)
    www = host.startswith("www.")
    urls = []
    for domain in dict.fromkeys(domains):
        if domain == base or base.endswith("." + domain) or "github" in domain:
            continue
        urls.append(urllib.parse.urlunsplit((parts.scheme, ("www." if www else "") + domain, parts.path, parts.query, "")))
    return urls


def wayback_query(url: str) -> str:
    return "https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe="")


def names_model(file: File, model: str | None) -> bool | None:
    """Does the document print `model`? None when no model was given. Case, spaces and dashes are ignored."""
    if not model:
        return None
    want = re.sub(r"[^0-9a-z]", "", model.lower())
    data = file.path.read_bytes()
    if file.media_type == "application/pdf" and shutil.which("pdftotext"):
        try:
            text = subprocess.run(["pdftotext", "-q", str(file.path), "-"], capture_output=True, timeout=60).stdout
            data = text or data
        except (OSError, subprocess.SubprocessError):
            pass
    text = data.decode("utf-8", errors="replace")
    if file.media_type == "text/html":
        text = visible_text(text)
    return want in re.sub(r"[^0-9a-z]", "", text.lower()) or want in re.sub(r"[^0-9a-z]", "", file.final_url.lower())


def gh_search_code(file_name: str, org: str) -> list[str]:
    """GitHub code search for a file of this name in `org`, through the signed-in `gh` CLI (blob URLs), else []."""
    if not shutil.which("gh"):
        return []
    try:
        run = subprocess.run(["gh", "api", "-X", "GET", "search/code", "-f", f"q=filename:{file_name} org:{org}",
                              "--jq", ".items[].html_url"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line for line in run.stdout.splitlines() if line.startswith("https://github.com/")][:5]


def is_local_host(url: str) -> bool:
    """A loopback or private-network address: it has no sibling domain, mirror or Wayback snapshot."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".test")):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private or address.is_link_local


def alternates_rung(target: str, context: Context) -> Outcome | None:
    if not target.startswith(("http://", "https://")) or context.state.get("repository") or is_local_host(target):
        return None
    if refused_reason(target):   # WHY: a refused host (McMaster, Nexar) is refused through a mirror or Wayback too
        return None
    tried: list[Attempt] = []
    walls: list[str] = []

    def take(url: str, why: str) -> Fetched | None:
        try:
            file = _store(context, url)
        except BotWall as wall:
            walls.append(str(wall))
            tried.append(Attempt("alternates", url, "blocked", f"{why}: bot wall: {wall}"))
            return None
        except (FetchRefused, FetchError) as error:
            status = getattr(error, "status", None)
            tried.append(Attempt("alternates", url, "not_found" if status in (404, 410) else "error", f"{why}: {error}"))
            return None
        named = names_model(file, context.model)
        if named is False:
            tried.append(Attempt("alternates", url, "error", f"{why}: does not name {context.model}"))
            return None
        checked = f"names {context.model}" if named else "model not checked (none given)"
        tried.append(Attempt("alternates", url, "fetched", f"{why}; {checked}"))
        return Fetched(target, "alternates", (file,), (), f"{why} ({checked})")

    url = normalize_url(target)
    for sibling in sibling_urls(url, context.makers):
        if got := take(sibling, "the same path on the maker's sibling domain"):
            return dataclasses.replace(got, tried=tuple(tried))
    try:
        answer = _json(context, wayback_query(url), refresh=True)   # WHY refresh: "no snapshot" is not forever
        closest = (answer.get("archived_snapshots") or {}).get("closest") or {}
    except (FetchRefused, FetchError, ValueError) as error:
        closest = {}
        tried.append(Attempt("alternates", wayback_query(url), "error", f"Wayback Machine lookup: {error}"))
    if closest.get("available") and closest.get("timestamp"):
        snapshot = f"https://web.archive.org/web/{closest['timestamp']}id_/{url}"
        if got := take(snapshot, f"Wayback Machine snapshot of {closest['timestamp']}"):
            return dataclasses.replace(got, tried=tuple(tried))
    elif not any(a.url == wayback_query(url) for a in tried):
        tried.append(Attempt("alternates", wayback_query(url), "not_found", "the Wayback Machine has no snapshot"))
    name = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1])
    row = maker_of(url, context.makers or {}) or {}
    if "." in name and context.search_code is not None:
        for org in row.get("github_orgs", ()):
            for blob in context.search_code(name, org):
                ref = parse_repo_ref(blob)
                if ref is None:
                    continue
                if got := take(raw_url(ref, ref.ref), f"{name} in the maker's GitHub org {org}"):
                    return dataclasses.replace(got, tried=tuple(tried))
            tried.append(Attempt("alternates", f"github.com/{org}", "not_found", f"no file named {name}"))
    if walls:
        return Blocked(target, f"bot wall on every alternate: {walls[0]}", tuple(tried))
    if not tried:
        tried.append(Attempt("alternates", url, "not_found", "no alternate source known"))
    return NotFound(target, tuple(tried))


# --- the user_chrome rung -----------------------------------------------------------------------------
def user_chrome_rung(target: str, context: Context) -> Outcome | None:
    """The last resort: read the page in the user's own Chrome, only after a bot wall left everything else Blocked."""
    if (context.user_chrome is None or not context.state.get("walled") or context.state.get("repository")
            or not target.startswith(("http://", "https://")) or is_local_host(target) or refused_reason(target)):
        return None
    from .user_chrome import looks_like_file

    url = normalize_url(target)
    if looks_like_file(url):
        return context.user_chrome.fetch(None, files=(url,), cache=context.fetcher.cache)
    return context.user_chrome.fetch(url, cache=context.fetcher.cache)


def default_user_chrome(log=None):
    """The user's-Chrome engine, or None when `SOURCE_CAPTURE_USER_CHROME` is 0/off/false (tests, CI)."""
    if os.environ.get("SOURCE_CAPTURE_USER_CHROME", "").strip().lower() in ("0", "off", "false", "no"):
        return None
    from .user_chrome import UserChrome

    return UserChrome(log=log or (lambda message: None))


# --- the runner ----------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Rung:
    name: str
    step: Callable[[str, Context], Outcome | None]


LADDER: tuple[Rung, ...] = (Rung("github", github_rung), Rung("plain", plain_rung), Rung("browser", browser_rung),
                            Rung("alternates", alternates_rung), Rung("user_chrome", user_chrome_rung))


def fetch_ladder(target: str, *, model: str | None = None, cache: Cache | None = None, fetcher: Fetcher | None = None,
                 robots: str = "local", makers: dict | None = None, search_code=gh_search_code, github_api=gh_api,
                 browser: bool = True, user_chrome=True,
                 ladder: tuple[Rung, ...] = LADDER, log=None) -> Outcome:
    """Run `ladder` on `target` (a URL or a bare repository reference) until one rung fetches it.

    `user_chrome`: True (the default engine, unless SOURCE_CAPTURE_USER_CHROME=0), False, or a `UserChrome`."""
    log = log or (lambda message: None)
    if user_chrome is True:
        user_chrome = default_user_chrome(log)
    elif user_chrome is False:
        user_chrome = None
    if fetcher is None:
        fetcher = Fetcher(cache or Cache(), media_types=ANY_MEDIA_TYPE, robots=robots, log=log)
    context = Context(fetcher=fetcher, model=model, makers=default_makers() if makers is None else makers,
                      search_code=search_code, github_api=github_api, browser=browser,
                      user_chrome=user_chrome, log=log)
    tried: list[Attempt] = []
    blocked: Blocked | None = None
    for rung in ladder:
        outcome = rung.step(target, context)
        if outcome is None:
            tried.append(Attempt(rung.name, target, "skipped", _why_skipped(rung.name, context, target)))
            continue
        tried += outcome.tried
        if isinstance(outcome, Fetched):
            return dataclasses.replace(outcome, tried=tuple(tried))
        if isinstance(outcome, Blocked) and outcome.reason.startswith("bot wall"):
            context.state["walled"] = True
        # WHY the user_chrome rung's reason wins: it is the last word ("needs sign-in", "no Chrome ready").
        if isinstance(outcome, Blocked) and (blocked is None or rung.name == "user_chrome"):
            blocked = outcome
    if blocked is not None:
        return Blocked(target, blocked.reason, tuple(tried))
    return NotFound(target, tuple(tried))


def _why_skipped(rung: str, context: Context, target: str = "") -> str:
    if rung == "browser" and context.state.get("wall"):
        return "a bot wall is never rendered or retried around"
    if rung == "alternates" and refused_reason(target):
        return "a refused host is not read through a mirror or an archive either"
    if rung in ("plain", "browser", "alternates") and context.state.get("repository"):
        return "a repository file is read from its raw URL, not its web page"
    if rung == "browser":
        return "the plain fetch was not an empty JS page"
    if rung == "user_chrome":
        if context.user_chrome is None:
            return "off (user_chrome=False or SOURCE_CAPTURE_USER_CHROME=0)"
        if refused_reason(target):
            return "a refused host is not read in the user's browser either"
        return "only after a bot wall left every other rung Blocked"
    return "does not apply"


def describe(outcome: Outcome) -> list[str]:
    """One line for the outcome, then one per attempt (the CLI prints this)."""
    if isinstance(outcome, Fetched):
        head = [f"fetched via {outcome.via}: {len(outcome.files)} file(s)" + (f" — {outcome.note}" if outcome.note else "")]
        head += [f"  {file.name or file.final_url}  {file.media_type}  {file.path}" for file in outcome.files]
    elif isinstance(outcome, Blocked):
        head = [f"blocked: {outcome.reason}"]
    else:
        head = ["not found"]
    return head + [f"  tried {a.rung:10} {a.result:9} {a.url}  {a.reason}" for a in outcome.tried]
