"""The last rung of the fetch ladder: read a page (or a file it links) in Zach's own Chrome, through Claude in Chrome.

    from source_capture.user_chrome import UserChrome

    got = UserChrome().fetch(page_url, files=(datasheet_pdf_url,), cache=cache)   # Fetched | Blocked | NotFound

A `claude -p --chrome` sub-agent (Sonnet, never Haiku) opens the URL in a NEW tab of the user's real, signed-in Chrome
(the tab lands in Claude's MCP tab group; no window is fronted), writes the page text to a file, lists the download
links, saves any requested file through the page's own `fetch()` as a browser download, and closes the tab. The
account is the first one whose Chrome profile has the extension ready (`chrome-keepalive.py --status`), personal first.

WHY this rung exists (Zach, 2026-12-10): pages like omc-stepperonline.com's AD60-G10-D14 answer curl and headless
Chromium with a Cloudflare 403, yet load normally in his own browser. A page view in the user's own browser, as the
user, is not pretending to be anyone; it is the honest last resort after every automated route ended Blocked.

WHY it still never touches a bot wall (`source_capture.botwall`): if Chrome shows a challenge, CAPTCHA, "verify you
are human" or "Access denied", the sub-agent stops without clicking (its click and form tools are disallowed) and the
rung returns `Blocked` with what it saw; the returned text is also run through the bot-wall detector. A file behind
a sign-in is `Blocked(reason="needs sign-in")`: it never signs in.

WHY one at a time (a lock) and last: every call opens a tab in the browser Zach is using.

The sub-process is injectable (`UserChrome(runner=..., status=...)`), so tests run without Chrome.
"""

from __future__ import annotations

import contextlib
import dataclasses
import fcntl
import html
import json
import os
import pathlib
import re
import secrets
import subprocess
import tempfile
import time
import urllib.parse
from typing import Callable

from .botwall import bot_wall_reason
from .cache import Cache, iso_z, utc_now

MODEL = "claude-sonnet-5-5"   # WHY: never Haiku (Zach, 2026-10-04); Sonnet is the cheapest lane
PREFERRED_ACCOUNT = "personal"
KEEPALIVE = pathlib.Path.home() / "claude-multi-account-setup" / "linux" / "chrome-keepalive.py"
PAGE_TIMEOUT_S = 300
FILE_TIMEOUT_S = 180          # added per requested file
DOWNLOAD_WAIT_S = 60
CHROME_TOOLS = ("mcp__claude-in-chrome__tabs_context_mcp", "mcp__claude-in-chrome__tabs_create_mcp",
                "mcp__claude-in-chrome__navigate", "mcp__claude-in-chrome__get_page_text",
                "mcp__claude-in-chrome__javascript_tool", "mcp__claude-in-chrome__tabs_close_mcp")
# WHY disallowed, not just "don't" in the prompt: the sub-agent cannot click, type or upload, so it cannot touch a
# challenge even by mistake.
DISALLOWED_TOOLS = ("mcp__claude-in-chrome__computer", "mcp__claude-in-chrome__form_input",
                    "mcp__claude-in-chrome__file_upload", "mcp__claude-in-chrome__upload_image",
                    "mcp__claude-in-chrome__find", "mcp__claude-in-chrome__browser_batch")
FILE_EXTENSIONS = re.compile(r"(?i)\.(pdf|step|stp|igs|iges|stl|dxf|dwg|zip|7z|rar|x_t|sldprt|3mf|xlsx?|docx?)$")
SIGN_IN = re.compile(r"(?i)\b(log ?in|sign ?in|register)\b[^.]{0,40}\b(to )?(download|view|access)|"
                     r"please (log ?in|sign ?in)|login required|members only")

Runner = Callable[[list[str], dict, float], subprocess.CompletedProcess]
Status = Callable[[], str]


def looks_like_file(url: str) -> bool:
    """A link to a document file (PDF, STEP, ...) rather than a page."""
    return bool(FILE_EXTENSIONS.search(urllib.parse.urlsplit(url).path))


# --- which account ------------------------------------------------------------------------------------------
def keepalive_status() -> str:
    """`chrome-keepalive.py --status` output (one line per account), or "" when it cannot run."""
    if not KEEPALIVE.is_file():
        return ""
    try:
        return subprocess.run(["python3", str(KEEPALIVE), "--status"], capture_output=True, text=True,
                              timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def ready_account(status_text: str, prefer: str = PREFERRED_ACCOUNT) -> str | None:
    """The account to use: `prefer` when its Chrome is ready, else the first ready one, else None. Pure.

    A line is `name  email  profile  state`, columns padded with two or more spaces; only the state exactly "ready"
    counts ("ready, profile not loaded" has no running extension to talk to)."""
    ready = []
    for line in status_text.splitlines():
        fields = re.split(r"\s{2,}", line.strip())
        if len(fields) >= 2 and fields[-1].strip() == "ready":
            ready.append(fields[0].split()[0])
    if prefer in ready:
        return prefer
    return ready[0] if ready else None


def config_dir(account: str) -> pathlib.Path:
    return pathlib.Path.home() / f".claude-{account}"


def downloads_dir() -> pathlib.Path:
    """Where Chrome saves downloads: the XDG download directory, else ~/Downloads."""
    try:
        found = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=10).stdout.strip()
        if found and pathlib.Path(found).is_dir():
            return pathlib.Path(found)
    except (OSError, subprocess.SubprocessError):
        pass
    return pathlib.Path.home() / "Downloads"


def run_claude(argv: list[str], env: dict, timeout: float) -> subprocess.CompletedProcess:
    return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


@contextlib.contextmanager
def one_at_a_time():
    """A machine-wide lock: one Chrome fetch at a time, whatever the cache root."""
    base = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
    with open(base / "source-capture-user-chrome.lock", "a+") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


# --- the prompt ---------------------------------------------------------------------------------------------
LINKS_JS = ("JSON.stringify([...document.querySelectorAll('a[href]')].map(a => ({text: (a.innerText || '').trim()"
            ".slice(0, 120), url: a.href})).filter(l => /\\.(pdf|step|stp|igs|iges|stl|dxf|dwg|zip|7z|x_t|3mf)(\\?|#|$)/i"
            ".test(l.url) || /download|datasheet|manual|drawing|cad|3d model|step file/i.test(l.text)).slice(0, 100))")


def save_js(file_url: str, save_as: str) -> str:
    """The page-side script that fetches one file with the browser's own session and saves it as a download."""
    return ("(async () => { try { const r = await fetch(" + json.dumps(file_url) + ", {credentials: 'include'});"
            " const type = r.headers.get('content-type') || ''; const blob = await r.blob();"
            " if (!r.ok || type.includes('text/html')) { const text = type.includes('text/html') ?"
            " (await blob.text()).replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ').slice(0, 1500) : '';"
            " return JSON.stringify({ok: false, status: r.status, type, url: r.url, text}); }"
            " const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = "
            + json.dumps(save_as) + "; document.body.appendChild(a); a.click(); a.remove();"
            " return JSON.stringify({ok: true, status: r.status, type, bytes: blob.size, url: r.url}); }"
            " catch (error) { return JSON.stringify({ok: false, error: String(error)}); } })()")


def build_prompt(page_url: str | None, files: list[tuple[str, str]], out_dir: pathlib.Path) -> str:
    """The sub-agent's instructions. `files` are (file URL, the download name to save it under)."""
    page = out_dir / "page.txt"
    result = out_dir / "result.json"
    steps = [
        "You fetch one web page for an automated document pipeline, in the user's own Chrome. Work only through the "
        "Claude in Chrome tools. First load them in ONE call: ToolSearch with query "
        f"\"select:{','.join(CHROME_TOOLS)}\". Do not load or use any other browser tool.",
        "",
        "HARD RULE: if at any point the page shows a Cloudflare challenge, a CAPTCHA, \"verify you are human\", "
        "\"checking your browser\", \"Just a moment...\", \"Access denied\" or any other bot check, do NOT click, type, "
        "wait it out or interact with it in any way. Stop, close the tab you opened, and record status \"wall\" with "
        "what you saw. Never sign in, never fill a form, never accept a dialog. Never bring a window to the front.",
        "",
        "Steps:",
        "1. Call tabs_context_mcp (createIfEmpty true) once, then tabs_create_mcp to open a NEW tab. Use only that tab.",
    ]
    if page_url:
        steps += [
            f"2. navigate that tab to: {page_url}",
            "3. get_page_text on it. Then javascript_tool: "
            "JSON.stringify({title: document.title, url: location.href}) for the title and final URL.",
            f"4. Write the page text exactly as get_page_text returned it (no summary, no edits) to the file {page} "
            "with the Write tool.",
            f"5. javascript_tool, to list the download links: {LINKS_JS}",
        ]
    for index, (file_url, save_as) in enumerate(files, start=1):
        origin = "{0.scheme}://{0.netloc}/".format(urllib.parse.urlsplit(file_url))
        steps += [
            f"F{index}. File {file_url}: open a NEW tab for it (one file per tab) and navigate it to "
            + (f"the page above ({page_url}). " if page_url else f"the file URL itself, {file_url} . ")
            + "If that shows a bot check, apply the HARD RULE to this file only. Then run this with javascript_tool "
            f"and keep its JSON answer:\n{save_js(file_url, save_as)}\n"
            "   If its answer has ok true, the file is saved: record status \"saved\", close the tab and do nothing "
            "more for this file (do not open the file URL).\n"
            f"   If it answers an error like 'Failed to fetch' (the file is on another origin), navigate the same tab "
            f"to the file URL itself, {file_url}, as a reader clicking the link would. If Chrome shows the file (a "
            "PDF viewer), run the same script there; if Chrome downloads it instead, record status \"saved\" with "
            "answer {\"ok\": true, \"navigated\": true}. If it shows a bot check, apply the HARD RULE to this file "
            "only. If the answer or the page asks to log in or sign in, record status \"needs_sign_in\" for this "
            "file (never sign in). If ok is true the browser saved the file as a download; record status "
            "\"saved\". Close the tab.",
        ]
    steps += [
        "",
        f"Last: close every tab you opened (tabs_close_mcp), then write {result} with the Write tool, as JSON:",
        "The top-level status is about the PAGE only (a file's wall or sign-in goes in that file's own entry):",
        '{"status": "ok" | "wall" | "error", "saw": "<one line: what the page showed>", "title": "...", '
        '"final_url": "...", "links": [{"text": "...", "url": "..."}], '
        '"files": [{"url": "...", "status": "saved" | "needs_sign_in" | "wall" | "error", "saw": "<one line>", '
        '"answer": <the JSON the script returned>}]}',
        "Reply with one line: the status.",
    ]
    return "\n".join(steps)


# --- the rung's engine --------------------------------------------------------------------------------------
@dataclasses.dataclass
class UserChrome:
    runner: Runner = run_claude
    status: Status = keepalive_status
    downloads: Callable[[], pathlib.Path] = downloads_dir
    model: str = MODEL
    log: Callable[[str], None] = lambda message: None

    def fetch(self, page_url: str | None, *, files: tuple[str, ...] | list[str] = (), cache: Cache):
        """Read `page_url` (or None: files only) and save each of `files`, in the user's Chrome; one ladder outcome."""
        from .ladder import Attempt, Blocked, Fetched, File, NotFound   # WHY lazy: ladder imports this module

        target = page_url or files[0]
        account = ready_account(self.status())
        if account is None:
            reason = "no Chrome with Claude extension ready"
            return Blocked(target, reason, (Attempt("user_chrome", target, "blocked", reason),))
        if "haiku" in self.model.lower():
            raise ValueError("never Haiku: use claude-sonnet-5-5")
        token = secrets.token_hex(4)
        names = [(url, f"source-capture-{token}-{index}-{_basename(url)}") for index, url in enumerate(files, 1)]
        with one_at_a_time(), tempfile.TemporaryDirectory(prefix="source-capture-chrome-") as scratch:
            out_dir = pathlib.Path(scratch)
            prompt = build_prompt(page_url, names, out_dir)
            argv = ["claude", "-p", "--chrome", "--model", self.model, "--permission-mode", "bypassPermissions",
                    "--disallowedTools", *DISALLOWED_TOOLS, "--", prompt]
            env = {key: value for key, value in os.environ.items() if key not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
            env["CLAUDE_CONFIG_DIR"] = str(config_dir(account))
            timeout = (PAGE_TIMEOUT_S if page_url else 60) + FILE_TIMEOUT_S * len(files)
            started = time.time()
            self.log(f"user_chrome: reading {target} in the {account} account's Chrome (one tab, closed after)")
            try:
                run = self.runner(argv, env, timeout)
            except subprocess.TimeoutExpired:
                return NotFound(target, (Attempt("user_chrome", target, "error",
                                                 f"the Chrome sub-agent took over {timeout:.0f} s"),))
            except OSError as error:
                return NotFound(target, (Attempt("user_chrome", target, "error", f"could not start claude: {error}"),))
            try:
                result = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                tail = ((run.stdout or "") + (run.stderr or "")).strip()[-300:]
                return NotFound(target, (Attempt("user_chrome", target, "error",
                                                 f"the Chrome sub-agent wrote no result (exit {run.returncode}): {tail}"),))
            text = (out_dir / "page.txt").read_text(encoding="utf-8", errors="replace") \
                if (out_dir / "page.txt").is_file() else ""
            via = f"read in the user's own Chrome (account {account})"
            tried: list[Attempt] = []
            stored: list[File] = []

            if page_url:
                saw = str(result.get("saw") or "")
                wall = None
                if result.get("status") == "wall":
                    wall = saw or "a bot check in the user's Chrome"
                else:
                    wall = bot_wall_reason(200, {}, _as_html(str(result.get("title") or ""), text).encode())
                if wall:
                    reason = f"bot wall: {wall} (seen in the user's Chrome; not touched)"
                    return Blocked(target, reason, (Attempt("user_chrome", page_url, "blocked", reason),))
                if result.get("status") != "ok" or not text.strip():
                    return NotFound(target, (Attempt("user_chrome", page_url, "error",
                                                     f"no page text ({result.get('status')}): {saw}"),))
                stored.append(_put(cache, text.encode("utf-8"), "text/plain", page_url,
                                   str(result.get("final_url") or page_url), via, "page.txt", keyed=False))
                links = result.get("links") or []
                stored.append(_put(cache, json.dumps(links, indent=1, ensure_ascii=False).encode("utf-8"),
                                   "application/json", page_url, str(result.get("final_url") or page_url), via,
                                   "links.json", keyed=False))
                tried.append(Attempt("user_chrome", page_url, "fetched", f"{via}; {len(text)} characters, "
                                                                         f"{len(links)} download links"))

            reports = {str(entry.get("url")): entry for entry in result.get("files") or [] if isinstance(entry, dict)}
            blocked_reason = ""
            for file_url, save_as in names:
                entry = reports.get(file_url, {})
                answer = entry.get("answer") if isinstance(entry.get("answer"), dict) else {}
                said = f"{entry.get('saw') or ''} {answer.get('text') or ''}"
                # WHY the download first: a file the page's own fetch saved is the file, whatever the sub-agent saw
                # afterwards (2026-12-10: it saved the AD60 PDF, then opened the file URL and hit a challenge there).
                saved = self._take_download(save_as, started, wait=bool(answer.get("ok"))) if answer.get("ok") else None
                if saved is not None:
                    self._store_download(saved, answer, file_url, via, cache, stored, tried)
                    continue
                if entry.get("status") == "needs_sign_in" or (not answer.get("ok") and SIGN_IN.search(said)):
                    blocked_reason = blocked_reason or "needs sign-in"
                    tried.append(Attempt("user_chrome", file_url, "blocked", "needs sign-in (never signed in)"))
                    continue
                if entry.get("status") == "wall":
                    blocked_reason = blocked_reason or f"bot wall: {entry.get('saw') or 'a bot check'}"
                    tried.append(Attempt("user_chrome", file_url, "blocked", f"bot wall: {entry.get('saw')}"))
                    continue
                saved = self._take_download(save_as, started, wait=entry.get("status") == "saved" and not answer.get("ok")) or (
                    self._take_download(_basename(file_url), started, wait=False) if answer.get("navigated") else None)
                if saved is None:
                    tried.append(Attempt("user_chrome", file_url, "error",
                                         f"no download arrived ({entry.get('status') or 'not reported'}: {said.strip()})"))
                    continue
                self._store_download(saved, answer, file_url, via, cache, stored, tried)

            if stored:
                return Fetched(target, "user_chrome", tuple(stored), tuple(tried), via)
            if blocked_reason:
                return Blocked(target, blocked_reason, tuple(tried))
            return NotFound(target, tuple(tried))

    @staticmethod
    def _store_download(saved: pathlib.Path, answer: dict, file_url: str, via: str, cache: Cache, stored: list,
                        tried: list) -> None:
        from .fetch import media_type_of
        from .ladder import Attempt

        data = saved.read_bytes()
        media_type = media_type_of(str(answer.get("type") or ""), data)
        stored.append(_put(cache, data, media_type, file_url, str(answer.get("url") or file_url), via,
                           _basename(file_url)))
        saved.unlink()   # WHY: our own uniquely named download; the store keeps the bytes
        tried.append(Attempt("user_chrome", file_url, "fetched", f"{via}; {len(data)} bytes, {media_type}"))

    def _take_download(self, save_as: str, started: float, wait: bool = True) -> pathlib.Path | None:
        """The finished download `save_as` (Chrome may add " (1)"), waiting up to DOWNLOAD_WAIT_S for it."""
        folder = self.downloads()
        stem, dot, extension = save_as.rpartition(".")
        deadline = time.time() + (DOWNLOAD_WAIT_S if wait else 5)
        while True:
            for candidate in sorted(folder.glob(f"{glob_escape(stem or save_as)}*")):
                if candidate.suffix == ".crdownload" or not candidate.is_file():
                    continue
                if candidate.stat().st_mtime >= started - 5:
                    return candidate
            if time.time() > deadline:
                return None
            time.sleep(1)


def glob_escape(text: str) -> str:
    return re.sub(r"([*?\[])", r"[\1]", text)


def _basename(url: str) -> str:
    name = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]) or "file"
    return re.sub(r"[^\w.-]+", "_", name)[:120]


def _as_html(title: str, text: str) -> str:
    return f"<html><head><title>{html.escape(title)}</title></head><body>{html.escape(text)}</body></html>"


def _put(cache: Cache, data: bytes, media_type: str, url: str, final_url: str, via: str, name: str,
         *, keyed: bool = True):
    """Store bytes with a retrieval record. A file's record is keyed by its URL (a later plain fetch finds the same
    bytes); the page text and link list are keyed `user_chrome:<url>#<name>` so they never stand in for the page."""
    from .ladder import File

    key = url if keyed else f"user_chrome:{url}#{name}"
    sha256 = cache.put(data, media_type, {"url": key, "final_url": final_url, "retrieved_at": iso_z(utc_now()),
                                          "via": via, "method": "user_chrome"})
    return File(url=url, final_url=final_url, sha256=sha256, media_type=media_type,
                path=cache.source_path(sha256), name=name)
